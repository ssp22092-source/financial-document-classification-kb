"""Task 15: switch models by configuration and compare the same RAG batch.

The experiment uses one RAG index and one fixed set of questions. Retrieval is
performed once per question, then the exact same context is sent to the
researcher-compatible ``llmyjs`` model and the local SGLang Qwen model.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import json
import os
import platform
import re
import statistics
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Sequence

from openai import OpenAI


SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

# 路径相对提交包根目录，可用环境变量覆盖；密钥不写入代码或配置。
DEFAULT_PROFILES = Path(os.environ.get("TASK15_PROFILES", str(SCRIPT_DIR / "task15_model_profiles.json")))
DEFAULT_API_CONFIG = Path(
    os.environ.get("TASK15_LLM_CONFIG", r"C:/Users/Administrator/Downloads/config.json")
)
DEFAULT_OUTPUT_DIR = Path(os.environ.get("TASK15_OUTPUT_DIR", str(ROOT_DIR / "实验结果")))
DEFAULT_DB = Path(os.environ.get("TASK15_CHROMA_DB", str(ROOT_DIR / "Chroma向量库" / "chroma_db")))


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def write_csv(
    path: Path,
    rows: Sequence[dict[str, Any]],
    fields: Sequence[str] | None = None,
) -> None:
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(fields or rows[0].keys()),
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(rows)


def resolve_api_key(
    env_var: str,
    api_config_path: Path,
) -> str:
    value = os.getenv(env_var, "").strip()
    if value:
        return value
    config = read_json(api_config_path)
    return str(config["profiles"]["local2"]["llm"]["api_key"])


def clean_model_output(raw: Any) -> str:
    text = str(raw or "").strip()
    marker = "<|channel|>final<|message|>"
    if marker in text:
        text = text.rsplit(marker, 1)[1]
    text = text.replace("<|end|>", "").strip()
    text = re.sub(r"<\|[^>]+\|>", "", text)
    return text.strip()


def environment_snapshot() -> dict[str, Any]:
    gpu = ""
    try:
        gpu = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader",
            ],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        ).stdout.strip()
    except Exception:
        pass
    ram_gb = None
    try:
        import psutil  # type: ignore

        ram_gb = round(psutil.virtual_memory().total / (1024**3), 1)
    except Exception:
        pass
    return {
        "hostname": platform.node(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "cpu": platform.processor(),
        "logical_cpu_count": os.cpu_count(),
        "memory_gb": ram_gb,
        "gpu": gpu,
        "inference_location": "由当前配置文件决定",
        "measurement_time": datetime.now().isoformat(timespec="seconds"),
    }


def list_remote_models(base_url: str, api_key: str) -> list[str]:
    import requests

    response = requests.get(
        base_url.rstrip("/") + "/models",
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=15,
    )
    response.raise_for_status()
    payload = response.json()
    return [item["id"] for item in payload.get("data", [])]


def load_rag_inputs(top_k: int, db_path: Path) -> tuple[Any, Any, list[Any], list[dict[str, Any]]]:
    import task12_rag_answer as task12
    from task11_chroma_rag import (
        COLLECTION_NAME,
        DEFAULT_MODEL_DIR,
        embed_queries,
        get_client,
        query_chroma,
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
    all_evidence: list[dict[str, Any]] = []
    by_question: list[list[dict[str, Any]]] = []
    for question, vector in zip(questions, vectors):
        retrieved = query_chroma(
            collection,
            spec=SimpleNamespace(
                query_id=question.question_id,
                query=question.question,
                where=question.where,
            ),
            query_vector=vector,
            n_results=top_k,
        )
        by_question.append(retrieved)
        all_evidence.extend(retrieved)
    return task12, questions, by_question, all_evidence


def answer_with_model(
    *,
    task12: Any,
    client: OpenAI,
    model: str,
    question: Any,
    evidence: Sequence[dict[str, Any]],
    temperature: float,
    max_tokens: int,
) -> dict[str, Any]:
    gate = task12.evidence_gate(question, evidence)
    if not gate["sufficient"]:
        return {
            "question_id": question.question_id,
            "question": question.question,
            "status": "insufficient",
            "answer": "资料中未找到相关信息",
            "citation_labels": [],
            "citations": [],
            "raw_output": "",
            "parse_ok": True,
            "citation_valid": True,
            "model_latency_s": 0.0,
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "output_chars": 0,
            "error": "",
            "gate": gate,
        }

    context, source_map = task12.source_blocks(evidence)
    prompt = task12.answer_prompt(question, context)
    started = time.perf_counter()
    raw = ""
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "你严格依据给定资料回答；没有证据时只输出资料不足，"
                        "不把模型知识当作证据。"
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        latency = time.perf_counter() - started
        raw = clean_model_output(response.choices[0].message.content)
        parsed = task12.extract_json_object(raw)
        labels = task12.normalize_citation_labels(parsed.get("citations"))
        answer_text = str(parsed.get("answer", "")).strip()
        answer_labels = re.findall(r"\[(S\d+)\]", answer_text)
        for label in answer_labels:
            if label not in labels:
                labels.append(label)
        citations = task12.resolve_citations(labels, source_map)
        invalid = [label for label in labels if label not in source_map]
        valid = (
            str(parsed.get("status", "")).lower() == "answered"
            and bool(citations)
            and not invalid
            and all(label in answer_labels for label in labels)
        )
        usage = response.usage
        return {
            "question_id": question.question_id,
            "question": question.question,
            "status": str(parsed.get("status", "answered")).lower(),
            "answer": answer_text,
            "citation_labels": labels,
            "citations": citations,
            "raw_output": raw,
            "parse_ok": True,
            "citation_valid": valid,
            "model_latency_s": round(latency, 3),
            "prompt_tokens": getattr(usage, "prompt_tokens", None),
            "completion_tokens": getattr(usage, "completion_tokens", None),
            "output_chars": len(raw),
            "error": "",
            "gate": gate,
        }
    except Exception as exc:
        latency = time.perf_counter() - started
        return {
            "question_id": question.question_id,
            "question": question.question,
            "status": "model_error",
            "answer": raw or "模型调用失败",
            "citation_labels": [],
            "citations": [],
            "raw_output": raw,
            "parse_ok": False,
            "citation_valid": False,
            "model_latency_s": round(latency, 3),
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "output_chars": len(raw),
            "error": f"{type(exc).__name__}: {exc}",
            "gate": gate,
        }


def attach_question_metadata(
    result: dict[str, Any],
    question: Any,
) -> dict[str, Any]:
    return {
        **result,
        "filter": json.dumps(question.where, ensure_ascii=False),
        "filters_note": question.filters_note,
        "latency_s": result["model_latency_s"],
        "retrieved_count": result.get("gate", {}).get("retrieved_count", 0),
    }


def run_profile_model(
    *,
    task12: Any,
    questions: Sequence[Any],
    evidence_by_question: Sequence[Sequence[dict[str, Any]]],
    api_key: str,
    profile_key: str,
    profile: dict[str, Any],
    temperature: float,
    max_tokens: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    client = OpenAI(
        api_key="local" if profile["base_url"].startswith("http://127.0.0.1") else api_key,
        base_url=profile["base_url"],
        timeout=180,
        max_retries=0,
    )
    answers: list[dict[str, Any]] = []
    started_profile = time.perf_counter()
    all_attempt_latencies: list[float] = []
    for question, evidence in zip(questions, evidence_by_question):
        max_attempts = 3 if not question.expected_insufficient else 1
        elapsed = 0.0
        attempt_count = 0
        attempt_latencies: list[float] = []
        for attempt in range(1, max_attempts + 1):
            attempt_count = attempt
            result = answer_with_model(
                task12=task12,
                client=client,
                model=profile["model"],
                question=question,
                evidence=evidence,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            single_latency = float(result["model_latency_s"])
            attempt_latencies.append(single_latency)
            all_attempt_latencies.append(single_latency)
            elapsed += single_latency
            if (
                question.expected_insufficient
                or (
                    result["status"] == "answered"
                    and result["citation_valid"]
                )
            ):
                break
        result["model_latency_s"] = round(elapsed, 3)
        result["attempt_count"] = attempt_count
        result["attempt_latencies_s"] = " | ".join(
            f"{value:.3f}" for value in attempt_latencies
        )
        result["gate"]["retrieved_count"] = len(evidence)
        answers.append(attach_question_metadata(result, question))
        print(
            f"{profile_key} {question.question_id}: "
            f"{result['status']} {result['model_latency_s']:.3f}s"
        )
    question_times = [
        float(row["model_latency_s"])
        for row in answers
        if row["model_latency_s"] > 0
    ]
    metadata = {
        "profile_key": profile_key,
        "label": profile["label"],
        "base_url": profile["base_url"],
        "model": profile["model"],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "wall_time_s": round(time.perf_counter() - started_profile, 3),
        "request_count": len(questions),
        "model_call_count": sum(
            int(row.get("attempt_count", 0)) for row in answers
        ),
        "successful_answer_count": sum(
            row["status"] == "answered" for row in answers
        ),
        "citation_valid_count": sum(
            row["citation_valid"] for row in answers
        ),
        "parse_error_count": sum(
            row["status"] == "model_error" for row in answers
        ),
        "answered_with_invalid_citation_count": sum(
            row["status"] == "answered" and not row["citation_valid"]
            for row in answers
        ),
        "prompt_token_sum": sum(
            int(row["prompt_tokens"] or 0) for row in answers
        ),
        "completion_token_sum": sum(
            int(row["completion_tokens"] or 0) for row in answers
        ),
        "output_chars": sum(int(row["output_chars"] or 0) for row in answers),
        "timeout_error_count": sum(
            "timeout" in row["error"].lower() for row in answers
        ),
        "questions_with_retry": sum(
            int(row.get("attempt_count", 0)) > 1 for row in answers
        ),
        "mean_latency_s": round(statistics.mean(all_attempt_latencies), 3)
        if all_attempt_latencies
        else 0.0,
        "median_latency_s": round(statistics.median(all_attempt_latencies), 3)
        if all_attempt_latencies
        else 0.0,
        "max_latency_s": round(max(all_attempt_latencies), 3)
        if all_attempt_latencies
        else 0.0,
        "mean_question_latency_s": round(statistics.mean(question_times), 3)
        if question_times
        else 0.0,
    }
    return answers, metadata


def quality_for_model(
    *,
    task13: Any,
    answers: Sequence[dict[str, Any]],
    evidence: Sequence[dict[str, Any]],
    source_dir: Path,
) -> list[dict[str, Any]]:
    dictionary = task13.load_task6_dictionary(task13.DEFAULT_DICTIONARY)
    manifest, _, _, _, _ = task13.evaluate(
        cases=task13.GOLD_CASES,
        answers=answers,
        retrieved_rows=evidence,
        dictionary_rows=dictionary,
        source_dir=source_dir,
    )
    answers_by_id = {row["question_id"]: row for row in answers}
    for row in manifest:
        answer = answers_by_id[row["question_id"]]
        if row["question_id"] == "Q6":
            continue
        if answer["status"] != "answered" or not answer.get("parse_ok", False):
            row["judgment"] = "错误"
            row["generation_result"] = "失败"
            row["citation_result"] = "失败"
            row["evidence_answer_consistency"] = "不一致"
            row["consistency_note"] = (
                "模型没有返回约定的完整JSON，不能把分析过程当作有效回答"
            )
            row["primary_error"] = "模型输出格式错误"
            row["secondary_errors"] = answer.get("error", "")
        elif not answer.get("citation_valid", False):
            row["citation_result"] = "失败"
            if not row.get("primary_error"):
                row["primary_error"] = "引用格式错误"
            row["secondary_errors"] = "回答正文没有完整内嵌本次检索的引用标签"
    return manifest


def compare_outputs(
    left_rows: Sequence[dict[str, Any]],
    right_rows: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    right = {row["question_id"]: row for row in right_rows}
    result = []
    for left in left_rows:
        other = right[left["question_id"]]
        ratio = difflib.SequenceMatcher(
            None,
            left["answer"],
            other["answer"],
        ).ratio()
        result.append(
            {
                "question_id": left["question_id"],
                "research_status": left["status"],
                "local_status": other["status"],
                "research_citations": ",".join(left["citation_labels"]),
                "local_citations": ",".join(other["citation_labels"]),
                "same_exact": left["answer"] == other["answer"],
                "text_similarity": round(ratio, 4),
                "research_answer": left["answer"],
                "local_answer": other["answer"],
            }
        )
    return result


def make_chart(
    output_dir: Path,
    metadata: Sequence[dict[str, Any]],
    quality: dict[str, Sequence[dict[str, Any]]],
    comparisons: Sequence[dict[str, Any]],
) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    regular = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 22)
    small = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 18)
    bold = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 43)
    heading = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 27)
    image = Image.new("RGB", (2200, 1420), "white")
    draw = ImageDraw.Draw(image)
    navy = (24, 55, 78)
    gray = (73, 88, 99)
    pale = (238, 245, 249)
    line = (194, 212, 226)
    green = (29, 119, 82)

    draw.text((80, 45), "任务15 大模型推理配置切换对比", font=bold, fill=navy)
    draw.text(
        (85, 112),
        "同一 RAG 索引、同一批问题、同一检索上下文；只切换模型配置。",
        font=regular,
        fill=gray,
    )
    cards = []
    for item in metadata:
        rows = quality[item["profile_key"]]
        answerable = [row for row in rows if row["question_id"] != "Q6"]
        correct = sum(row["judgment"] == "正确" for row in answerable)
        cards.append(
            (
                item["label"],
                item["model"],
                f"{correct}/5 正确",
                f"{item['mean_latency_s']:.3f}s 平均",
                f"{item['citation_valid_count']}/6 引用合法",
            )
        )
    for index, card in enumerate(cards):
        x0 = 80 + index * 1040
        draw.rounded_rectangle(
            (x0, 190, x0 + 1000, 520),
            radius=24,
            fill=pale,
            outline=line,
            width=3,
        )
        draw.text((x0 + 35, 220), card[0], font=heading, fill=navy)
        draw.text((x0 + 35, 275), f"模型：{card[1]}", font=regular, fill=gray)
        draw.text((x0 + 35, 330), card[2], font=heading, fill=green)
        draw.text((x0 + 35, 390), card[3], font=regular, fill=gray)
        draw.text((x0 + 35, 440), card[4], font=regular, fill=gray)

    draw.text((85, 580), "同题输出差异", font=heading, fill=navy)
    y = 640
    for row in comparisons:
        draw.text(
            (95, y),
            f"{row['question_id']}  文本相似度 {row['text_similarity']:.3f}",
            font=regular,
            fill=navy,
        )
        draw.text(
            (750, y),
            f"引用：{row['research_citations'] or '无'} → "
            f"{row['local_citations'] or '无'}",
            font=small,
            fill=gray,
        )
        y += 78

    draw.rounded_rectangle(
        (80, 1135, 2120, 1375),
        radius=24,
        fill=pale,
        outline=line,
        width=3,
    )
    draw.text((115, 1160), "实验结论", font=heading, fill=navy)
    research_meta = next(
        row for row in metadata if row["profile_key"] == "research_llmyjs"
    )
    local_meta = next(
        row for row in metadata if row["profile_key"] == "local_sglang"
    )
    conclusion = (
        f"配置切换本身有效；本地SGLang Qwen成功生成"
        f"{local_meta['successful_answer_count']}/6个回答，"
        f"llmyjs有{research_meta['parse_error_count']}个回答未按约定返回JSON、"
        f"{research_meta['answered_with_invalid_citation_count']}个回答未内嵌引用标签。"
        "输出和耗时存在差异，但两个模型"
        "一个在本机WSL GPU上运行，一个通过内网服务访问，运行环境与排队策略不同，"
        "因此不据此作“本地一定优于云端”或相反的普遍结论。"
    )
    y = 1210
    for text in wrap_text(conclusion, 70)[:5]:
        draw.text((115, y), text, font=regular, fill=gray)
        y += 32
    path = output_dir / "task15_summary.png"
    image.save(path, quality=95)
    return path


def wrap_text(text: str, width: int) -> list[str]:
    lines = []
    for paragraph in text.splitlines():
        paragraph = " ".join(paragraph.split())
        while len(paragraph) > width:
            lines.append(paragraph[:width])
            paragraph = paragraph[width:]
        if paragraph:
            lines.append(paragraph)
    return lines


def build_report(
    *,
    output_dir: Path,
    metadata: Sequence[dict[str, Any]],
    quality: dict[str, Sequence[dict[str, Any]]],
    comparisons: Sequence[dict[str, Any]],
    environment: dict[str, Any],
    models: Sequence[str],
    profile_config: dict[str, Any],
) -> None:
    profiles = profile_config["profiles"]
    research_key = "research_llmyjs"
    local_key = "local_sglang"
    research_meta = next(row for row in metadata if row["profile_key"] == research_key)
    local_meta = next(row for row in metadata if row["profile_key"] == local_key)
    research_quality = quality[research_key]
    local_quality = quality[local_key]

    def correct_count(rows: Sequence[dict[str, Any]]) -> int:
        return sum(
            row["judgment"] == "正确"
            for row in rows
            if row["question_id"] != "Q6"
        )

    lines = [
        "# 任务15 大模型推理实验报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 1. 部署与配置切换",
        "",
        "本机在 WSL2 中完成轻量 Qwen 模型部署，并使用任务允许的 SGLang 1.0.0 "
        "提供 OpenAI 兼容服务。RAG 检索和 SGLang 推理均在本机执行；"
        "研究所兼容模型通过 OpenAI 兼容接口访问内网服务。",
        "",
        f"- 研究所兼容入口：`{profiles[research_key]['model']}`",
        f"- 本地 SGLang 入口：`{profiles[local_key]['model']}`",
        f"- 服务地址：`{profiles[local_key]['base_url']}`",
        "- 切换方式：只修改 `task15_model_profiles.json` 的 "
        "`active_profile` 或运行参数，不修改数据和 Prompt。",
        "- API Key：优先读取环境变量 `TASK15_API_KEY`；示例见 "
        "`task15.env.example`。",
        "",
        f"接口模型列表：{', '.join(models)}。",
        "环境探测时，原有 `interface.textModel.LLM` 的 `glm-4` 入口返回 "
        "HTTP 429（余额不足），因此本次选择同一教学服务中仍可调用的 "
        "`llmyjs` 作为研究所兼容入口。",
        "",
        "## 2. 本机环境",
        "",
        f"- 主机：`{environment['hostname']}`",
        f"- 系统：`{environment['platform']}`",
        f"- Python：`{environment['python']}`",
        f"- CPU 逻辑核心：{environment['logical_cpu_count']}",
        f"- 内存：{environment['memory_gb']} GB" if environment["memory_gb"] else "- 内存：WMI 权限受限，未读取",
        f"- GPU：`{environment['gpu'] or '未读取'}`",
        "- 注意：本地 SGLang 与 BGE-M3 共用本机 GPU；研究所兼容入口在远端内网服务执行，"
        "两者不能只按耗时直接评价硬件优劣。",
        "",
        "## 3. 同批输入与结果",
        "",
        "输入沿用任务14的 6 道问题。对每道题只检索一次，Top-12 证据在两次模型"
        "调用之间完全共享。Top-k、Prompt、BGE-M3、Chroma、元数据过滤、"
        "temperature 和 max_tokens 均保持一致。",
        "两套配置都使用相同的最多三次重试规则；耗时统计包含实际重试时间，"
        "调用次数表记录真实请求量。",
        "",
        f"| 指标 | 研究所 llmyjs | {profiles[local_key]['label']} |",
        "|---|---:|---:|",
        f"| 可回答问题正确数 | {correct_count(research_quality)}/5 | "
        f"{correct_count(local_quality)}/5 |",
        f"| 成功生成回答 | {research_meta['successful_answer_count']}/6 | "
        f"{local_meta['successful_answer_count']}/6 |",
        f"| 引用合法 | {research_meta['citation_valid_count']}/6 | "
        f"{local_meta['citation_valid_count']}/6 |",
        f"| 平均单次请求耗时 | {research_meta['mean_latency_s']:.3f}s | "
        f"{local_meta['mean_latency_s']:.3f}s |",
        f"| 中位单次请求耗时 | {research_meta['median_latency_s']:.3f}s | "
        f"{local_meta['median_latency_s']:.3f}s |",
        f"| 单次最大请求耗时 | {research_meta['max_latency_s']:.3f}s | "
        f"{local_meta['max_latency_s']:.3f}s |",
        f"| 平均单题累计耗时 | {research_meta['mean_question_latency_s']:.3f}s | "
        f"{local_meta['mean_question_latency_s']:.3f}s |",
        f"| 超时/连接错误 | {research_meta['timeout_error_count']} | "
        f"{local_meta['timeout_error_count']} |",
        f"| 发生重试的题目数 | {research_meta['questions_with_retry']} | "
        f"{local_meta['questions_with_retry']} |",
        "",
        "注意：研究所模型通过内网服务执行，本地模型在本机 RTX 5060 Ti 上执行；"
        "模型规模、量化方式、排队和硬件均不同。因此这里的耗时只代表本机、本批次"
        "和当前服务负载下的观测值，不构成模型或硬件性能的普遍排名。",
        "",
        "## 4. 输出差异样例",
        "",
        f"| 题目 | 文本相似度 | 研究所引用 | {profiles[local_key]['label']}引用 |",
        "|---|---:|---|---|",
    ]
    for row in comparisons:
        lines.append(
            f"| {row['question_id']} | {row['text_similarity']:.3f} | "
            f"{row['research_citations'] or '无'} | "
            f"{row['local_citations'] or '无'} |"
        )
    lines += [
        "",
        "逐题原始输出见 `research_answers.csv` 和 `local_answers.csv`；"
        "完整并排内容见 `batch_comparison.csv`。",
        "",
        "## 5. RAG链路接入验证",
        "",
        f"本地 SGLang Qwen 使用该链路成功生成 "
        f"{local_meta['successful_answer_count']}/6 个回答，"
        f"其中 {correct_count(local_quality)}/5 个可回答问题判定正确；"
        "研究所兼容模型 `llmyjs` "
        f"可以调用，但有 {research_meta['parse_error_count']} 个长回答把分析过程"
        "直接输出而未返回约定 JSON，"
        f"另有 {research_meta['answered_with_invalid_citation_count']} 个回答"
        "没有在正文中内嵌引用标签，说明切换后仍需做输出协议兼容性检查。",
        "",
        "两次运行都使用同一套 BGE-M3 查询向量、Chroma Top-12 证据和引用标签"
        "解析器。引用仍由程序映射到真实 `file_id/page_no/chunk_id`，没有让模型"
        "自行填写文件位置。资料不足问题在生成前由门控返回"
        "“资料中未找到相关信息”。",
        "",
        "## 6. 推理框架与国产算力",
        "",
        "- llama.cpp：面向 CPU/边缘设备的轻量推理，GGUF 量化常见，部署简单，"
        "但高并发和复杂调度能力弱于服务化框架。",
        "- vLLM：以 PagedAttention 和连续批处理著称，适合高吞吐 GPU 服务，"
        "部署和参数调优要求较高。",
        "- SGLang：强调结构化生成、缓存和调度，适合复杂推理程序与高并发服务。",
        "- LMDeploy：覆盖模型量化、部署和服务化，适合需要统一工具链的国产 GPU 场景。",
        "- 国产算力：昇腾使用 CANN/Ascend、海光通常结合 ROCm/DCU 工具链；"
        "模型需要转换为相应硬件支持格式。",
        "- 量化：GPTQ 偏向 GPU 低比特权重量化，AWQ 注重激活敏感通道，"
        "GGUF 常用于 llama.cpp 的 CPU/边缘部署；量化会影响显存、速度与输出稳定性，"
        "必须重新做回归评测。",
        "",
        "## 7. 为什么不作普遍优劣结论",
        "",
        "本次比较中，模型、网关、服务负载、部署硬件和采样参数的可控程度不同。"
        "样本只有 6 道题，研究所模型经内网入口执行，本地 SGLang 在本机 GPU 执行，"
        "不能证明"
        "“本地模型一定比云端好”或“云端模型一定优于本地”。可以可靠确认的是："
        "配置切换可以工作；本地 SGLang 链路完整，llmyjs 需要额外处理输出协议；"
        "本机本批次的实际输出、耗时和引用差异已经留痕。",
        "",
        "## 8. 产物",
        "",
        "- `environment.json`：本机环境和可用模型列表。",
        "- `research_answers.csv`：研究所兼容模型逐题结果。",
        "- `local_answers.csv`：本地 SGLang Qwen 逐题结果。",
        "- `batch_comparison.csv`：同题输出、引用和文本相似度对比。",
        "- `performance_comparison.csv`：模型、耗时、调用次数和 token。",
        "- `quality_comparison.csv`：逐题正确性与错误归因。",
        "- `task15_summary.png`：结果截图。",
    ]
    text = "\n".join(lines) + "\n"
    (output_dir / "report.md").write_text(text, encoding="utf-8")
    (output_dir / "report.txt").write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, default=DEFAULT_PROFILES)
    parser.add_argument("--api-config", type=Path, default=DEFAULT_API_CONFIG)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--profile",
        choices=["research_llmyjs", "local_sglang"],
        help="只运行一个配置；不填时运行两个配置做对比",
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    profile_config = read_json(args.profiles)
    api_key = resolve_api_key("TASK15_API_KEY", args.api_config)
    environment = environment_snapshot()
    models = list_remote_models(
        profile_config["profiles"]["research_llmyjs"]["base_url"],
        api_key,
    )
    environment["available_models"] = models
    environment["local_sglang_model"] = profile_config["profiles"]["local_sglang"]["model"]
    write_json(args.output_dir / "environment.json", environment)

    task12, questions, evidence_by_question, evidence = load_rag_inputs(
        int(profile_config["top_k"]), DEFAULT_DB
    )
    selected_profiles = (
        {args.profile: profile_config["profiles"][args.profile]}
        if args.profile
        else profile_config["profiles"]
    )
    results: dict[str, list[dict[str, Any]]] = {}
    metadata: list[dict[str, Any]] = []
    for key, profile in selected_profiles.items():
        print(f"切换模型配置：{key} -> {profile['model']}")
        answers, meta = run_profile_model(
            task12=task12,
            questions=questions,
            evidence_by_question=evidence_by_question,
            api_key=api_key,
            profile_key=key,
            profile=profile,
            temperature=float(profile_config["temperature"]),
            max_tokens=int(profile_config["max_tokens"]),
        )
        results[key] = answers
        metadata.append(meta)

    for key, answers in results.items():
        write_csv(
            args.output_dir
            / ("research_answers.csv" if key == "research_llmyjs" else "local_answers.csv"),
            answers,
            (
                "question_id",
                "question",
                "status",
                "answer",
                "citation_labels",
                "parse_ok",
                "citation_valid",
                "attempt_count",
                "attempt_latencies_s",
                "model_latency_s",
                "prompt_tokens",
                "completion_tokens",
                "output_chars",
                "error",
            ),
        )
    write_csv(
        args.output_dir / "retrieved_evidence.csv",
        evidence,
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

    quality: dict[str, list[dict[str, Any]]] = {}
    import task13_context_evaluation as task13

    for key, answers in results.items():
        quality[key] = quality_for_model(
            task13=task13,
            answers=answers,
            evidence=evidence,
            source_dir=task13.DEFAULT_SOURCE_DIR,
        )
        write_csv(
            args.output_dir / f"quality_{key}.csv",
            quality[key],
            quality[key][0].keys(),
        )

    if set(results) == {"research_llmyjs", "local_sglang"}:
        comparisons = compare_outputs(
            results["research_llmyjs"],
            results["local_sglang"],
        )
        write_csv(
            args.output_dir / "batch_comparison.csv",
            comparisons,
        )
        quality_rows = []
        for question_id in [row["question_id"] for row in quality["research_llmyjs"]]:
            left = next(
                row for row in quality["research_llmyjs"]
                if row["question_id"] == question_id
            )
            right = next(
                row for row in quality["local_sglang"]
                if row["question_id"] == question_id
            )
            quality_rows.append(
                {
                    "question_id": question_id,
                    "research_judgment": left["judgment"],
                    "local_judgment": right["judgment"],
                    "research_error": left["primary_error"],
                    "local_error": right["primary_error"],
                    "research_citation": left["citation_result"],
                    "local_citation": right["citation_result"],
                }
            )
        write_csv(
            args.output_dir / "quality_comparison.csv",
            quality_rows,
        )
        performance_rows = [
            {
                "profile": item["profile_key"],
                "label": item["label"],
                "model": item["model"],
                "request_count": item["request_count"],
                "model_call_count": item["model_call_count"],
                "successful_answer_count": item["successful_answer_count"],
                "citation_valid_count": item["citation_valid_count"],
                "parse_error_count": item["parse_error_count"],
                "answered_with_invalid_citation_count": item[
                    "answered_with_invalid_citation_count"
                ],
                "prompt_token_sum": item["prompt_token_sum"],
                "completion_token_sum": item["completion_token_sum"],
                "output_chars": item["output_chars"],
                "mean_latency_s": item["mean_latency_s"],
                "median_latency_s": item["median_latency_s"],
                "max_latency_s": item["max_latency_s"],
                "mean_question_latency_s": item["mean_question_latency_s"],
                "timeout_error_count": item["timeout_error_count"],
                "questions_with_retry": item["questions_with_retry"],
            }
            for item in metadata
        ]
        write_csv(
            args.output_dir / "performance_comparison.csv",
            performance_rows,
        )
        summary = {
            "status": "completed",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "active_profile": profile_config["active_profile"],
            "fixed_parameters": {
                "top_k": profile_config["top_k"],
                "temperature": profile_config["temperature"],
                "max_tokens": profile_config["max_tokens"],
                "rag_batch": "task12_six_questions",
            },
            "profiles": metadata,
            "output_difference": {
                "questions": len(comparisons),
                "exact_different": sum(
                    not row["same_exact"] for row in comparisons
                ),
                "mean_text_similarity": round(
                    statistics.mean(
                        float(row["text_similarity"]) for row in comparisons
                    ),
                    4,
                ),
            },
            "conclusion": (
                "Configuration switch works; this batch does not support a "
                "universal quality or hardware-speed ranking."
            ),
        }
        write_json(args.output_dir / "summary.json", summary)
        make_chart(args.output_dir, metadata, quality, comparisons)
        build_report(
            output_dir=args.output_dir,
            metadata=metadata,
            quality=quality,
            comparisons=comparisons,
            environment=environment,
            models=models,
            profile_config=profile_config,
        )

    print("任务15完成")
    for item in metadata:
        print(
            f"{item['profile_key']}: model={item['model']} "
            f"mean={item['mean_latency_s']:.3f}s "
            f"success={item['successful_answer_count']}/{item['request_count']}"
        )
    print(f"结果目录：{args.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"错误：{type(exc).__name__}: {exc}", file=sys.stderr)
        raise
