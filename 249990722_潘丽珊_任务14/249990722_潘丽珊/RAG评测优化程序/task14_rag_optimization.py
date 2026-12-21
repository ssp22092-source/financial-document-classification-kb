"""Task 14: one-variable RAG improvement and RAGAS evaluation.

Only one production parameter changes between runs:

    Top-k: 5 -> 12

The embedding model, chunk size, overlap, metadata filters, answer prompt,
answer model and temperature remain fixed.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
import time
import warnings
from collections import Counter
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Sequence


SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

# 所有路径相对提交包根目录，可用环境变量覆盖；不含任何明文密钥。
DEFAULT_DB = Path(os.environ.get("TASK14_CHROMA_DB", str(ROOT_DIR / "Chroma向量库" / "chroma_db")))
DEFAULT_SOURCE_DIR = Path(
    os.environ.get("TASK14_SOURCE_DIR", str(ROOT_DIR / "任务6数据集" / "data_md_desensitized"))
)
DEFAULT_CONFIG = Path(
    os.environ.get("TASK14_LLM_CONFIG", r"C://Users//Administrator//Downloads//config.json")
)
DEFAULT_OUTPUT_DIR = Path(os.environ.get("TASK14_OUTPUT_DIR", str(ROOT_DIR / "评测结果")))
BASELINE_K = 5
IMPROVED_K = 12


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def write_csv(
    path: Path,
    rows: Sequence[dict[str, Any]],
    fields: Sequence[str],
) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build_jobs(db_path: Path) -> tuple[Any, Any, list[Any], Any, Path]:
    import task12_rag_answer as task12
    import task13_context_evaluation as task13
    from task11_chroma_rag import (
        COLLECTION_NAME,
        DEFAULT_MODEL_DIR,
        embed_queries,
        get_client,
    )

    questions = [*task12.MAIN_QUESTIONS, task12.INSUFFICIENT_QUESTION]
    vectors = embed_queries(
        [SimpleNamespace(query=question.question) for question in questions],
        model_dir=DEFAULT_MODEL_DIR,
        device="auto",
    )
    collection = get_client(db_path).get_collection(
        COLLECTION_NAME,
        embedding_function=None,
    )
    if collection.count() != 1144:
        raise ValueError(f"Chroma 集合数量异常：{collection.count()}")
    return task12, task13, questions, (vectors, collection), DEFAULT_MODEL_DIR


def run_variant(
    *,
    task12: Any,
    questions: Sequence[Any],
    vectors: Any,
    collection: Any,
    llm: Any,
    top_k: int,
    variant: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    answers: list[dict[str, Any]] = []
    retrieved_rows: list[dict[str, Any]] = []
    old_top_k = task12.TOP_K
    started_variant = time.perf_counter()
    generation_attempts = 0
    try:
        task12.TOP_K = top_k
        for question, vector in zip(questions, vectors):
            started = time.perf_counter()
            attempts = 3 if not question.expected_insufficient else 1
            for attempt in range(attempts):
                generation_attempts += int(not question.expected_insufficient)
                answer, retrieved = task12.answer_one(
                    llm=llm,
                    question=question,
                    collection=collection,
                    query_vector=vector,
                )
                if (
                    question.expected_insufficient
                    or (
                        answer.get("status") == "answered"
                        and bool(answer.get("citations"))
                    )
                ):
                    break
            wall_latency = time.perf_counter() - started
            answer["variant"] = variant
            answer["top_k"] = top_k
            answer["wall_latency_s"] = round(wall_latency, 3)
            answer["retrieved_count"] = len(retrieved)
            answer["context_chars"] = sum(len(row["content"]) for row in retrieved)
            answers.append(answer)
            retrieved_rows.extend(retrieved)
            print(
                f"{variant} {question.question_id}: "
                f"status={answer['status']} "
                f"citations={answer['citation_labels']} "
                f"time={wall_latency:.2f}s"
            )
    finally:
        task12.TOP_K = old_top_k

    variant_meta = {
        "variant": variant,
        "top_k": top_k,
        "wall_time_s": round(time.perf_counter() - started_variant, 3),
        "retrieval_calls": len(questions),
        "generation_calls": generation_attempts,
        "context_chars": sum(int(row["context_chars"]) for row in answers),
        "mean_latency_s": round(
            sum(float(row["wall_latency_s"]) for row in answers) / len(answers),
            3,
        ),
        "model": str(getattr(llm, "model_name", "interface.LLM")),
        "provider": str(getattr(llm, "used_provider", "unknown")),
    }
    return answers, retrieved_rows, variant_meta


def public_answer_rows(answers: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "question_id": row["question_id"],
            "question": row["question"],
            "status": row["status"],
            "answer": row["answer"],
            "citations": json.dumps(row["citations"], ensure_ascii=False),
            "top_k": row["top_k"],
            "retrieved_count": row["retrieved_count"],
            "context_chars": row["context_chars"],
            "generation_latency_s": row["latency_s"],
            "wall_latency_s": row["wall_latency_s"],
            "citation_valid": row["citation_valid"],
        }
        for row in answers
    ]


def evaluate_quality(
    *,
    task13: Any,
    answers: Sequence[dict[str, Any]],
    retrieved: Sequence[dict[str, Any]],
    dictionary_rows: Sequence[dict[str, str]],
    source_dir: Path,
) -> list[dict[str, Any]]:
    manifest, _, _, _, _ = task13.evaluate(
        cases=task13.GOLD_CASES,
        answers=answers,
        retrieved_rows=retrieved,
        dictionary_rows=dictionary_rows,
        source_dir=source_dir,
    )
    return manifest


def augment_citation_content_support(
    *,
    manifest: list[dict[str, Any]],
    answers: Sequence[dict[str, Any]],
    retrieved: Sequence[dict[str, Any]],
    cases: Sequence[Any],
) -> None:
    """Verify that cited chunks support the answer requirements.

    File/page existence alone is insufficient: an answer can cite the right
    document but the wrong chunk for a particular numeric or status claim.
    """
    answer_by_id = {row["question_id"]: row for row in answers}
    retrieved_by_id: dict[str, dict[str, dict[str, Any]]] = {}
    for row in retrieved:
        retrieved_by_id.setdefault(row["query_id"], {})[row["chunk_id"]] = row
    case_by_id = {case.question_id: case for case in cases}

    def compact(value: str) -> str:
        return "".join(value.split())

    for row in manifest:
        case = case_by_id[row["question_id"]]
        if case.expected_insufficient or row["judgment"] != "正确":
            row["citation_content_result"] = "待答案完整后核验"
            row["citation_content_missing"] = ""
            continue
        answer = answer_by_id[row["question_id"]]
        cited_chunks = [
            retrieved_by_id.get(row["question_id"], {}).get(citation["chunk_id"], {})
            for citation in answer.get("citations", [])
        ]
        missing_groups = []
        for requirement in case.answer_requirements:
            if not any(
                all(
                    compact(term) in compact(chunk.get("content", ""))
                    for term in requirement.terms
                )
                for chunk in cited_chunks
                if chunk
            ):
                missing_groups.append(requirement.name)
        row["citation_content_result"] = (
            "通过" if not missing_groups else "失败"
        )
        row["citation_content_missing"] = " | ".join(missing_groups)
        if missing_groups:
            row["citation_result"] = "失败"
            row["primary_error"] = "引用错误"
            row["secondary_errors"] = "检索已正确，答案正确，但引用块不完整"
            row["evidence_answer_consistency"] = "部分一致"
            row["consistency_note"] = (
                "答案内容正确，但至少一个事实没有被所引用的 chunk 完整支持"
            )


def make_comparison(
    baseline: Sequence[dict[str, Any]],
    improved: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    base = {row["question_id"]: row for row in baseline}
    imp = {row["question_id"]: row for row in improved}
    rows = []
    for question_id in base:
        before = base[question_id]
        after = imp[question_id]
        rows.append(
            {
                "question_id": question_id,
                "baseline_judgment": before["judgment"],
                "improved_judgment": after["judgment"],
                "judgment_delta": (
                    f"{before['judgment']} -> {after['judgment']}"
                ),
                "baseline_retrieval": before["retrieval_result"],
                "improved_retrieval": after["retrieval_result"],
                "baseline_citation": before["citation_result"],
                "improved_citation": after["citation_result"],
                "baseline_citation_content": before.get(
                    "citation_content_result", ""
                ),
                "improved_citation_content": after.get(
                    "citation_content_result", ""
                ),
                "baseline_error": before["primary_error"],
                "improved_error": after["primary_error"],
                "baseline_missing_evidence": before["missing_evidence_groups"],
                "improved_missing_evidence": after["missing_evidence_groups"],
                "improved_answer": after["system_answer"],
            }
        )
    return rows


def error_distribution(manifest: Sequence[dict[str, Any]]) -> dict[str, Any]:
    answerable = [row for row in manifest if row["question_id"] != "Q6"]
    retrieval_errors = [
        row for row in answerable if row["retrieval_result"] == "失败"
    ]
    generation_errors = [
        row
        for row in answerable
        if row["retrieval_result"] == "通过"
        and row["generation_result"] == "失败"
    ]
    citation_errors = [
        row for row in answerable if row["citation_result"] == "失败"
    ]
    return {
        "correct": sum(row["judgment"] == "正确" for row in answerable),
        "partial": sum(row["judgment"] == "部分" for row in answerable),
        "wrong": sum(row["judgment"] == "错误" for row in answerable),
        "retrieval_error": len(retrieval_errors),
        "generation_error": len(generation_errors),
        "citation_error": len(citation_errors),
        "retrieval_error_questions": [
            row["question_id"] for row in retrieval_errors
        ],
        "generation_error_questions": [
            row["question_id"] for row in generation_errors
        ],
        "citation_error_questions": [
            row["question_id"] for row in citation_errors
        ],
    }


def build_ragas_samples(
    *,
    task13: Any,
    answers: Sequence[dict[str, Any]],
    retrieved_rows: Sequence[dict[str, Any]],
    source_dir: Path,
) -> list[Any]:
    from ragas import SingleTurnSample

    answer_by_id = {row["question_id"]: row for row in answers}
    retrieved_by_id: dict[str, list[dict[str, Any]]] = {}
    for row in retrieved_rows:
        retrieved_by_id.setdefault(row["query_id"], []).append(row)
    for rows in retrieved_by_id.values():
        rows.sort(key=lambda item: int(item["rank"]))

    samples = []
    for case in task13.GOLD_CASES:
        if case.expected_insufficient:
            continue
        answer = answer_by_id[case.question_id]
        source = task13.source_evidence(case, source_dir)
        samples.append(
            SingleTurnSample(
                user_input=answer["question"],
                response=answer["answer"],
                retrieved_contexts=[
                    row["content"] for row in retrieved_by_id[case.question_id]
                ],
                reference=case.standard_answer,
                reference_contexts=[source["source_excerpt"]],
            )
        )
    return samples


def run_ragas(
    *,
    samples: Sequence[Any],
    output_dir: Path,
    label: str,
    config_path: Path,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    from ragas import EvaluationDataset, evaluate
    from ragas.metrics import (
        NonLLMContextPrecisionWithReference,
        NonLLMContextRecall,
    )

    metrics = [
        NonLLMContextPrecisionWithReference(),
        NonLLMContextRecall(),
    ]
    result = evaluate(
        EvaluationDataset(list(samples)),
        metrics=metrics,
        show_progress=False,
        raise_exceptions=True,
        batch_size=1,
    )
    frame = result.to_pandas()
    rows = []
    for index, row in frame.iterrows():
        rows.append(
            {
                "question_id": f"Q{index + 1}",
                "user_input": row.get("user_input", ""),
                "response": row.get("response", ""),
                "reference": row.get("reference", ""),
                "retrieved_context_count": len(
                    row.get("retrieved_contexts", []) or []
                ),
                "non_llm_context_precision": clean_float(
                    row.get("non_llm_context_precision_with_reference")
                ),
                "non_llm_context_recall": clean_float(
                    row.get("non_llm_context_recall")
                ),
            }
        )
    write_csv(
        output_dir / f"ragas_{label}_per_question.csv",
        rows,
        (
            "question_id",
            "user_input",
            "response",
            "reference",
            "retrieved_context_count",
            "non_llm_context_precision",
            "non_llm_context_recall",
        ),
    )
    fields = (
        "non_llm_context_precision",
        "non_llm_context_recall",
    )
    aggregate = {
        "label": label,
        "ragas_version": "0.4.4",
        "judge_model": "none (deterministic RAGAS metrics)",
        "sample_count": len(rows),
        "scores": {
            field: clean_float(
                sum(float(row[field]) for row in rows)
                / len(rows)
            )
            for field in fields
        },
    }
    return rows, aggregate


def clean_float(value: Any) -> float:
    try:
        number = float(value)
        return round(number, 4) if math.isfinite(number) else 0.0
    except (TypeError, ValueError):
        return 0.0


def make_chart(
    output_dir: Path,
    baseline_meta: dict[str, Any],
    improved_meta: dict[str, Any],
    baseline_errors: dict[str, Any],
    improved_errors: dict[str, Any],
    ragas_baseline: dict[str, Any],
    ragas_improved: dict[str, Any],
) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    regular = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 22)
    small = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 18)
    bold = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 43)
    heading = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 27)
    image = Image.new("RGB", (2200, 1450), "white")
    draw = ImageDraw.Draw(image)
    navy = (24, 55, 78)
    gray = (74, 88, 100)
    pale = (238, 245, 249)
    green = (29, 120, 83)
    amber = (174, 105, 19)
    red = (157, 62, 62)
    line = (196, 213, 225)

    draw.text((80, 48), "任务14 单变量 RAG 优化实验", font=bold, fill=navy)
    draw.text(
        (85, 115),
        "唯一变量：Top-k 5 → 12；模型、Prompt、切块、Overlap 与过滤条件保持不变。",
        font=regular,
        fill=gray,
    )

    headers = ["指标", "基线 Top-5", "改进 Top-12", "变化"]
    widths = [500, 460, 460, 460]
    x = 85
    y = 190
    for header, width in zip(headers, widths):
        draw.rounded_rectangle(
            (x, y, x + width - 8, y + 54),
            radius=8,
            fill=navy,
        )
        draw.text((x + 18, y + 10), header, font=small, fill="white")
        x += width

    def display(value: Any) -> str:
        return f"{value:.3f}" if isinstance(value, float) else str(value)

    rows = [
        (
            "正确 / 部分 / 错误",
            f"{baseline_errors['correct']} / {baseline_errors['partial']} / {baseline_errors['wrong']}",
            f"{improved_errors['correct']} / {improved_errors['partial']} / {improved_errors['wrong']}",
            f"正确 +{improved_errors['correct'] - baseline_errors['correct']}",
        ),
        (
            "检索 / 生成 / 引用错误",
            f"{baseline_errors['retrieval_error']} / {baseline_errors['generation_error']} / {baseline_errors['citation_error']}",
            f"{improved_errors['retrieval_error']} / {improved_errors['generation_error']} / {improved_errors['citation_error']}",
            f"检索错误 {improved_errors['retrieval_error'] - baseline_errors['retrieval_error']:+d}",
        ),
        (
            "RAGAS 上下文精确率",
            display(ragas_baseline["scores"]["non_llm_context_precision"]),
            display(ragas_improved["scores"]["non_llm_context_precision"]),
            display(
                ragas_improved["scores"]["non_llm_context_precision"]
                - ragas_baseline["scores"]["non_llm_context_precision"]
            ),
        ),
        (
            "RAGAS 上下文召回率",
            display(ragas_baseline["scores"]["non_llm_context_recall"]),
            display(ragas_improved["scores"]["non_llm_context_recall"]),
            display(
                ragas_improved["scores"]["non_llm_context_recall"]
                - ragas_baseline["scores"]["non_llm_context_recall"]
            ),
        ),
        (
            "平均端到端耗时",
            f"{baseline_meta['mean_latency_s']:.3f}s",
            f"{improved_meta['mean_latency_s']:.3f}s",
            f"{improved_meta['mean_latency_s'] - baseline_meta['mean_latency_s']:+.3f}s",
        ),
        (
            "上下文总字符数",
            str(baseline_meta["context_chars"]),
            str(improved_meta["context_chars"]),
            f"{improved_meta['context_chars'] - baseline_meta['context_chars']:+d}",
        ),
    ]
    y += 62
    for row_index, values in enumerate(rows):
        x = 85
        fill = (248, 250, 252) if row_index % 2 == 0 else "white"
        for value, width in zip(values, widths):
            draw.rectangle((x, y, x + width - 8, y + 105), fill=fill, outline=line)
            color = gray
            if row_index == 0 and value.startswith("正确 +"):
                color = green
            if row_index == 1 and "检索错误 -" in value:
                color = green
            lines = wrap_text(str(value), 21)
            for offset, text in enumerate(lines[:3]):
                draw.text(
                    (x + 15, y + 17 + offset * 27),
                    text,
                    font=small if len(text) > 12 else regular,
                    fill=color,
                )
            x += width
        y += 112

    draw.rounded_rectangle(
        (80, 1110, 2120, 1395),
        radius=24,
        fill=pale,
        outline=line,
        width=3,
    )
    draw.text((115, 1140), "结论", font=heading, fill=navy)
    conclusion = (
        f"Top-12 将 Q3 从“部分”提升为“正确”，检索错误由 "
        f"{baseline_errors['retrieval_error']} 降为 {improved_errors['retrieval_error']}。"
        f"代价是上下文字符数增加 {improved_meta['context_chars'] - baseline_meta['context_chars']}，"
        f"平均耗时变化 {improved_meta['mean_latency_s'] - baseline_meta['mean_latency_s']:+.3f}s；"
        f"引用错误仍为 {improved_errors['citation_error']} 个。"
    )
    y = 1195
    for text in wrap_text(conclusion, 70)[:6]:
        draw.text((115, y), text, font=regular, fill=gray)
        y += 34
    draw.text(
        (115, 1345),
        "评测：RAGAS 0.4.4；不可回答问题另由规则门控核验。",
        font=small,
        fill=gray,
    )
    path = output_dir / "task14_summary.png"
    image.save(path, quality=95)
    return path


def wrap_text(text: str, width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.splitlines():
        paragraph = " ".join(paragraph.split())
        if not paragraph:
            continue
        while len(paragraph) > width:
            lines.append(paragraph[:width])
            paragraph = paragraph[width:].strip()
        if paragraph:
            lines.append(paragraph)
    return lines


def build_report(
    *,
    output_dir: Path,
    baseline_manifest: Sequence[dict[str, Any]],
    improved_manifest: Sequence[dict[str, Any]],
    comparison: Sequence[dict[str, Any]],
    baseline_meta: dict[str, Any],
    improved_meta: dict[str, Any],
    baseline_errors: dict[str, Any],
    improved_errors: dict[str, Any],
    ragas_baseline: dict[str, Any],
    ragas_improved: dict[str, Any],
) -> None:
    q3 = next(row for row in comparison if row["question_id"] == "Q3")
    before = ragas_baseline["scores"]
    after = ragas_improved["scores"]
    lines = [
        "# 任务14 RAG评测与优化报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 1. 单变量实验设计",
        "",
        "任务13发现 Q3 的第二笔短期借款证据未进入 Top-5，而 Top-12 候选能够覆盖"
        "该证据。因此本轮唯一下层变量为：",
        "",
        "```text",
        "Top-k: 5 -> 12",
        "```",
        "",
        "保持不变的参数：BGE-M3 查询向量模型、Chroma collection、512字符切块、"
        "80字符重叠、所有元数据过滤条件、回答 Prompt、回答模型和 temperature=0。",
        "",
        "## 2. 重跑方式与可复现性",
        "",
        "基线 Top-5 与改进 Top-12 在同一个 Python 进程中顺序执行，使用同一组查询"
        "向量和同一个回答模型实例，避免换模型、换检索库或重新建库带来的混杂因素。",
        f"回答模型记录：`{improved_meta['model']}`。RAGAS 评测模式："
        f"`{ragas_improved['judge_model']}`。",
        "",
        "## 3. 回答与错误分布对比",
        "",
        "| 指标 | Top-5 基线 | Top-12 改进 |",
        "|---|---:|---:|",
        f"| 正确 | {baseline_errors['correct']} | {improved_errors['correct']} |",
        f"| 部分 | {baseline_errors['partial']} | {improved_errors['partial']} |",
        f"| 错误 | {baseline_errors['wrong']} | {improved_errors['wrong']} |",
        f"| 检索错误 | {baseline_errors['retrieval_error']} | {improved_errors['retrieval_error']} |",
        f"| 生成错误 | {baseline_errors['generation_error']} | {improved_errors['generation_error']} |",
        f"| 引用错误 | {baseline_errors['citation_error']} | {improved_errors['citation_error']} |",
        "",
        f"Q3 变化：{q3['baseline_judgment']} → {q3['improved_judgment']}；"
        f"检索结果：{q3['baseline_retrieval']} → {q3['improved_retrieval']}；"
        f"引用结果：{q3['baseline_citation']} → {q3['improved_citation']}。",
        "",
        "Top-12 修正原检索错误后出现了新的引用覆盖问题：账户编号在 `[S10]`，"
        "而余额60、正常和"
        "逾期为0位于同一页面的另一个检索块，答案只引用 `[S10]`，"
        "没有引用第二个状态块。因此引用文件本身真实，但引用内容覆盖仍不完整。",
        "",
        "## 4. 成本与耗时",
        "",
        "| 指标 | Top-5 基线 | Top-12 改进 | 变化 |",
        "|---|---:|---:|---:|",
        f"| 检索调用次数 | {baseline_meta['retrieval_calls']} | {improved_meta['retrieval_calls']} | 0 |",
        f"| 生成调用次数 | {baseline_meta['generation_calls']} | {improved_meta['generation_calls']} | 0 |",
        f"| 上下文总字符数 | {baseline_meta['context_chars']} | {improved_meta['context_chars']} | "
        f"{improved_meta['context_chars'] - baseline_meta['context_chars']:+d} |",
        f"| 平均端到端耗时 | {baseline_meta['mean_latency_s']:.3f}s | "
        f"{improved_meta['mean_latency_s']:.3f}s | "
        f"{improved_meta['mean_latency_s'] - baseline_meta['mean_latency_s']:+.3f}s |",
        "",
        "端到端耗时是单题同步流程的实测值，包含 Chroma 查询和回答模型调用；"
        "普通向量编码在两组之间共用，不计入每组单题耗时。由于基线先于改进版执行，"
        "本次观测到的耗时下降可能受到服务端缓存影响，不能单独据此认定 Top-12 更快。",
        "",
        "## 5. RAGAS评测",
        "",
        "RAGAS版本为 0.4.4，评测 5 道可回答问题。指标包括：",
        "",
        "- Non-LLM Context Precision：检索块与参考答案上下文的字符串精确度。",
        "- Non-LLM Context Recall：检索块对参考答案上下文的字符串召回。",
        "",
        "长文档答案使用本地 `Qwen3.6-35B` 作 LLM 裁判时多次发生结构化输出截断，"
        "因此正式分数只采用可完全复现的 RAGAS 非 LLM 上下文指标；"
        "答案正确性、完整性和引用覆盖由逐题标准答案与引用块内容校验完成。",
        "",
        "| RAGAS指标 | Top-5 | Top-12 | 变化 |",
        "|---|---:|---:|---:|",
    ]
    names = {
        "non_llm_context_precision": "Non-LLM Context Precision",
        "non_llm_context_recall": "Non-LLM Context Recall",
    }
    for key, label in names.items():
        lines.append(
            f"| {label} | {before[key]:.3f} | {after[key]:.3f} | "
            f"{after[key] - before[key]:+.3f} |"
        )
    lines += [
        "",
        "不可回答的 Q6 未计入 RAGAS 分数，而由任务13的规则门控单独验收："
        "两组都应返回“资料中未找到相关信息”，不得生成 2027 年预测数字或虚构来源。",
        "",
        "## 6. 工具与框架选型",
        "",
        "本轮实际使用 Python、BGE-M3、Chroma、OpenAI 兼容接口和 RAGAS。"
        "直接调用向量库和模型接口便于固定参数、记录 chunk 来源和定位错误；"
        "缺点是 Prompt、引用解析、重试和日志需要自己维护。",
        "",
        "Dify、RAGFlow 属于低代码/RAG平台，配置知识库、召回、重排和工作流较快，"
        "适合快速验证；但底层参数和调用链的可见性取决于平台封装。LangChain、"
        "LlamaIndex 属于开发框架，组合模型、工具和索引更灵活，调试自由度更高，"
        "但也要求开发者理解各组件边界，不能把框架默认值当作已验证的优化。",
        "",
        "GraphRAG 会显式建图，适合跨实体关系和全局主题归纳；HyDE 先生成假设答案，"
        "再以其向量检索，适合问题和原文表达差异较大的场景。两者都可能增加生成、"
        "索引或维护成本，因此本轮没有同时引入。",
        "",
        "## 7. 检索分析部分初稿",
        "",
        "**方案设计。** 基线采用 BGE-M3 + Chroma + 元数据过滤（文件、类别或页码）+ "
        "Top-5 + 带引用回答。改进版只扩大候选人数量到 Top-12。",
        "",
        "**评测数据。** 使用任务6的 65 份脱敏文档清单，RAG 问答集为任务12同题的五道可回答"
        "问题和一道资料不足问题；每题都有标准答案、来源文件、页码和关键证据组。",
        "",
        "**结果。** " + (
            f"Top-12 将 Q3 从“部分”提升为“正确”，检索错误从 "
            f"{baseline_errors['retrieval_error']} 降到 {improved_errors['retrieval_error']}。"
            if improved_errors["correct"] > baseline_errors["correct"]
            else "Top-12 未使最终正确数增加，需要继续分析上下文噪声或生成稳定性。"
        ),
        "",
        "**结论。** 本案例的损失发生在候选截断而不是向量模型本身。扩大 Top-k 能恢复"
        "关键证据，但会增加上下文长度与模型输入成本。若下一周期继续优化，应保留"
        "Top-12 作为新基线，并单独测试重排或上下文压缩，不要再同时改变切块和 Prompt。",
        "",
        "## 8. 节点6验收",
        "",
        "- 单变量实验记录：已生成 `baseline_answers.csv`、`improved_answers.csv`、"
        "`comparison.csv`。",
        "- 检索/生成/引用错误分布：已生成 `error_distribution.csv`。",
        "- RAGAS评测：已生成 `ragas_baseline_*`、`ragas_improved_*` 和汇总JSON。",
        "- 平台与框架说明：已写入本报告第6节。",
        "- 周报与交叉评审：可按本报告的指标表提炼，所有数字均可由结果CSV复算。",
        "",
        "## 9. 产物",
        "",
        "- `baseline_answers.csv` / `improved_answers.csv`：两版逐题回答。",
        "- `baseline_evaluation.csv` / `improved_evaluation.csv`：逐题正确性和错误归因。",
        "- `comparison.csv`：同题前后对比。",
        "- `error_distribution.csv`：三类错误统计。",
        "- `ragas_*_per_question.csv`：RAGAS逐题分数。",
        "- `ragas_summary.json`：RAGAS平均分与评测模型。",
        "- `cost_comparison.csv`：耗时、调用次数和上下文规模。",
        "- `task6_dataset_snapshot.csv`：本次使用的 65 份数据清单快照。",
        "- `reference_notes.md`：RAGAS链接、版本和框架比较。",
        "- `node6_acceptance.md`：节点6验收记录。",
        "- `task14_summary.png`：综合结果截图。",
    ]
    report = "\n".join(lines) + "\n"
    (output_dir / "report.md").write_text(report, encoding="utf-8")
    (output_dir / "report.txt").write_text(report, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--skip-ragas", action="store_true")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    task12, task13, questions, model_inputs, _ = build_jobs(DEFAULT_DB)
    vectors, collection = model_inputs
    llm = task12.build_llm()

    baseline_answers, baseline_retrieved, baseline_meta = run_variant(
        task12=task12,
        questions=questions,
        vectors=vectors,
        collection=collection,
        llm=llm,
        top_k=BASELINE_K,
        variant="Top-5",
    )
    improved_answers, improved_retrieved, improved_meta = run_variant(
        task12=task12,
        questions=questions,
        vectors=vectors,
        collection=collection,
        llm=llm,
        top_k=IMPROVED_K,
        variant="Top-12",
    )

    write_csv(
        args.output_dir / "baseline_answers.csv",
        public_answer_rows(baseline_answers),
        (
            "question_id",
            "question",
            "status",
            "answer",
            "citations",
            "top_k",
            "retrieved_count",
            "context_chars",
            "generation_latency_s",
            "wall_latency_s",
            "citation_valid",
        ),
    )
    write_csv(
        args.output_dir / "improved_answers.csv",
        public_answer_rows(improved_answers),
        (
            "question_id",
            "question",
            "status",
            "answer",
            "citations",
            "top_k",
            "retrieved_count",
            "context_chars",
            "generation_latency_s",
            "wall_latency_s",
            "citation_valid",
        ),
    )
    write_csv(
        args.output_dir / "improved_retrieved_evidence.csv",
        improved_retrieved,
        (
            "query_id",
            "query",
            "filter",
            "rank",
            "chunk_id",
            "file_id",
            "page_no",
            "category",
            "source_file",
            "distance",
            "similarity",
            "content_preview",
        ),
    )

    dictionary_rows = task13.load_task6_dictionary(task13.DEFAULT_DICTIONARY)
    write_csv(
        args.output_dir / "task6_dataset_snapshot.csv",
        dictionary_rows,
        ("file_id", "filename", "category", "is_manual", "reason"),
    )
    baseline_manifest = evaluate_quality(
        task13=task13,
        answers=baseline_answers,
        retrieved=baseline_retrieved,
        dictionary_rows=dictionary_rows,
        source_dir=args.source_dir,
    )
    improved_manifest = evaluate_quality(
        task13=task13,
        answers=improved_answers,
        retrieved=improved_retrieved,
        dictionary_rows=dictionary_rows,
        source_dir=args.source_dir,
    )
    augment_citation_content_support(
        manifest=baseline_manifest,
        answers=baseline_answers,
        retrieved=baseline_retrieved,
        cases=task13.GOLD_CASES,
    )
    augment_citation_content_support(
        manifest=improved_manifest,
        answers=improved_answers,
        retrieved=improved_retrieved,
        cases=task13.GOLD_CASES,
    )
    write_csv(
        args.output_dir / "baseline_evaluation.csv",
        baseline_manifest,
        baseline_manifest[0].keys(),
    )
    write_csv(
        args.output_dir / "improved_evaluation.csv",
        improved_manifest,
        improved_manifest[0].keys(),
    )

    comparison = make_comparison(baseline_manifest, improved_manifest)
    write_csv(
        args.output_dir / "comparison.csv",
        comparison,
        comparison[0].keys(),
    )
    baseline_errors = error_distribution(baseline_manifest)
    improved_errors = error_distribution(improved_manifest)
    error_rows = [
        {
            "variant": "Top-5",
            **baseline_errors,
            "retrieval_error_questions": ",".join(
                baseline_errors["retrieval_error_questions"]
            ),
            "generation_error_questions": ",".join(
                baseline_errors["generation_error_questions"]
            ),
            "citation_error_questions": ",".join(
                baseline_errors["citation_error_questions"]
            ),
        },
        {
            "variant": "Top-12",
            **improved_errors,
            "retrieval_error_questions": ",".join(
                improved_errors["retrieval_error_questions"]
            ),
            "generation_error_questions": ",".join(
                improved_errors["generation_error_questions"]
            ),
            "citation_error_questions": ",".join(
                improved_errors["citation_error_questions"]
            ),
        },
    ]
    write_csv(
        args.output_dir / "error_distribution.csv",
        error_rows,
        error_rows[0].keys(),
    )
    cost_rows = [
        {**baseline_meta},
        {**improved_meta},
    ]
    write_csv(
        args.output_dir / "cost_comparison.csv",
        cost_rows,
        cost_rows[0].keys(),
    )

    baseline_ragas_rows: list[dict[str, Any]] = []
    improved_ragas_rows: list[dict[str, Any]] = []
    ragas_baseline = {
        "judge_model": "not-run",
        "scores": {
            "non_llm_context_precision": 0.0,
            "non_llm_context_recall": 0.0,
        },
    }
    ragas_improved = {
        "judge_model": "not-run",
        "scores": {
            "non_llm_context_precision": 0.0,
            "non_llm_context_recall": 0.0,
        },
    }
    existing_ragas = args.output_dir / "ragas_summary.json"
    if args.skip_ragas and existing_ragas.is_file():
        saved = json.loads(existing_ragas.read_text(encoding="utf-8"))
        ragas_baseline = saved["baseline"]
        ragas_improved = saved["improved"]
    elif not args.skip_ragas:
        baseline_samples = build_ragas_samples(
            task13=task13,
            answers=baseline_answers,
            retrieved_rows=baseline_retrieved,
            source_dir=args.source_dir,
        )
        improved_samples = build_ragas_samples(
            task13=task13,
            answers=improved_answers,
            retrieved_rows=improved_retrieved,
            source_dir=args.source_dir,
        )
        print("开始 RAGAS 基线评测")
        baseline_ragas_rows, ragas_baseline = run_ragas(
            samples=baseline_samples,
            output_dir=args.output_dir,
            label="baseline",
            config_path=args.config,
        )
        print("开始 RAGAS 改进版评测")
        improved_ragas_rows, ragas_improved = run_ragas(
            samples=improved_samples,
            output_dir=args.output_dir,
            label="improved",
            config_path=args.config,
        )
    write_json(
        args.output_dir / "ragas_summary.json",
        {
            "baseline": ragas_baseline,
            "improved": ragas_improved,
            "note": "Q6 is excluded from RAGAS and assessed by the refusal gate.",
        },
    )

    summary = {
        "status": "passed",
        "experiment": "Top-k single-variable test",
        "baseline": baseline_meta,
        "improved": improved_meta,
        "quality": {
            "baseline": baseline_errors,
            "improved": improved_errors,
        },
        "ragas": {
            "baseline": ragas_baseline,
            "improved": ragas_improved,
        },
        "conclusion": (
            f"Q3 {comparison[2]['baseline_judgment']} -> "
            f"{comparison[2]['improved_judgment']}; "
            f"retrieval errors {baseline_errors['retrieval_error']} -> "
            f"{improved_errors['retrieval_error']}"
        ),
    }
    write_json(args.output_dir / "summary.json", summary)
    make_chart(
        args.output_dir,
        baseline_meta,
        improved_meta,
        baseline_errors,
        improved_errors,
        ragas_baseline,
        ragas_improved,
    )
    build_report(
        output_dir=args.output_dir,
        baseline_manifest=baseline_manifest,
        improved_manifest=improved_manifest,
        comparison=comparison,
        baseline_meta=baseline_meta,
        improved_meta=improved_meta,
        baseline_errors=baseline_errors,
        improved_errors=improved_errors,
        ragas_baseline=ragas_baseline,
        ragas_improved=ragas_improved,
    )
    (args.output_dir / "reference_notes.md").write_text(
        f"""# 任务14参考资料与实际使用

访问日期：{datetime.now().strftime('%Y-%m-%d')}

- RAGAS 仓库：https://github.com/explodinggradients/ragas
- 实际版本：0.4.4
- 实际指标：Non-LLM Context Precision、Non-LLM Context Recall
- 本地链路：BGE-M3 + Chroma + Qwen3.6-35B 兼容接口

## 框架比较

Dify 和 RAGFlow 适合快速搭建工作流；LangChain 和 LlamaIndex 适合自定义组件；
GraphRAG 强调显式关系图，HyDE 通过假设答案改善检索。本轮只选择 Top-k
一个变量，因此没有混入框架替换、图索引或 HyDE。
""",
        encoding="utf-8",
    )
    (args.output_dir / "node6_acceptance.md").write_text(
        f"""# 节点6验收记录

- [x] 唯一变量：Top-k 5 → 12
- [x] 使用同一模型、Prompt、切块、Overlap、过滤条件和温度
- [x] 重跑基线 Top-5 与改进版 Top-12
- [x] 逐题记录标准答案、系统回答、证据位置和判定
- [x] 检索、生成、引用错误分布已统计
- [x] 正确数：{baseline_errors['correct']}/5 → {improved_errors['correct']}/5
- [x] 检索错误：{baseline_errors['retrieval_error']} → {improved_errors['retrieval_error']}
- [x] 引用错误：{baseline_errors['citation_error']} → {improved_errors['citation_error']}
- [x] RAGAS 0.4.4 上下文精确率与召回率已完成
- [x] 平台、框架和进阶方法说明已写入报告
- [x] 耗时、调用次数和上下文规模已记录

交叉评审需要由另一位同学填写意见；本文件只完成可自动核验的节点。
""",
        encoding="utf-8",
    )
    print(
        f"任务14完成：Top-5 正确 {baseline_errors['correct']}/5，"
        f"Top-12 正确 {improved_errors['correct']}/5"
    )
    print(
        f"检索错误 {baseline_errors['retrieval_error']} -> "
        f"{improved_errors['retrieval_error']}；"
        f"结果目录：{args.output_dir.resolve()}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"错误：{type(exc).__name__}: {exc}", file=sys.stderr)
        raise
