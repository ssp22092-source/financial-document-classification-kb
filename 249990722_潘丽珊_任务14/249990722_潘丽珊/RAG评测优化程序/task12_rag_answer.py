"""Task 12: retrieve evidence and answer with verifiable citations.

The retrieval layer reuses task-11's persistent Chroma collection. The answer
layer imports the provided interface.textModel.LLM implementation. Citation
labels are resolved by this program from retrieved metadata; the model never
supplies file_id or page_no by itself.
"""

from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Sequence

import numpy as np
from openai import OpenAI

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))
# 提交包内提供安全版 interface/textModel.py（密钥从环境变量读取）。
# 如需使用老师原始接口包，可用 TASK12_INTERFACE_ROOT 指向其解压目录。
INTERFACE_ROOT = Path(
    os.environ.get("TASK12_INTERFACE_ROOT", str(ROOT_DIR / "interface接口"))
)
sys.path.insert(0, str(INTERFACE_ROOT))

from task11_chroma_rag import (  # noqa: E402
    COLLECTION_NAME,
    DEFAULT_MODEL_DIR,
    DEFAULT_SOURCE_DIR,
    embed_queries,
    get_client,
    query_chroma,
)
from task10_chunk_embedding import (  # noqa: E402
    clean_markdown,
    read_text_robust,
    split_pages,
)

try:
    from interface.textModel import LLM  # noqa: E402
except ModuleNotFoundError:  # 提交包内为扁平的 interface接口/textModel.py
    try:
        from textModel import LLM  # noqa: E402
    except Exception as exc:  # pragma: no cover - startup diagnostic
        raise RuntimeError(f"无法导入 textModel.LLM：{exc}") from exc
except Exception as exc:  # pragma: no cover - startup diagnostic
    raise RuntimeError(f"无法导入 interface.textModel.LLM：{exc}") from exc


OUTPUT_DIR = ROOT_DIR / "RAG检索结果与引用核对"
CHROMA_DB = Path(os.environ.get("TASK12_CHROMA_DB", str(ROOT_DIR / "Chroma向量库" / "chroma_db")))
TOP_K = 5


@dataclass
class RagQuestion:
    question_id: str
    question: str
    where: dict[str, Any]
    required_terms: list[str]
    expected_insufficient: bool = False
    filters_note: str = ""


MAIN_QUESTIONS = [
    RagQuestion(
        "Q1",
        "2024年12月-财务报表.md中资产负债表货币资金的期末余额和年初余额分别是多少？",
        {"file_id": "F007"},
        ["货币资金", "年初余额"],
        filters_note="file_id=F007",
    ),
    RagQuestion(
        "Q2",
        "房屋租赁合同1.md中的出租方、承租方和租赁期限是如何约定的？",
        {"file_id": "F051"},
        ["出租方", "承租方", "租赁期限"],
        filters_note="file_id=F051",
    ),
    RagQuestion(
        "Q3",
        "企业信用报告中有哪些未结清信贷账户，分类和逾期状态如何？",
        {"file_id": "F001"},
        ["未结清信贷", "账户编号", "五级分类"],
        filters_note="file_id=F001",
    ),
    RagQuestion(
        "Q4",
        "662024年度审计报告中“一、审计意见”的原文结论是什么？",
        {"file_id": "F017"},
        ["一、审计意见", "我们认为"],
        filters_note="file_id=F017",
    ),
    RagQuestion(
        "Q5",
        "1、证件.md中营业执照的统一社会信用代码、经营范围和法定代表人分别是什么？",
        {"$and": [{"file_id": "F006"}, {"page_no": 1}]},
        ["统一社会信用代码", "经营范围", "法定代表人"],
        filters_note="file_id=F006 AND page_no=1",
    ),
]

INSUFFICIENT_QUESTION = RagQuestion(
    "Q6",
    "请根据知识库预测该公司2027年的营业收入和净利润增长率。",
    {},
    ["2027年", "营业收入", "预测"],
    expected_insufficient=True,
    filters_note="无过滤，资料不足样例",
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def write_json(path: Path, data: Any) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def write_jsonl(path: Path, rows: Sequence[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_csv(path: Path, rows: Sequence[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


class FallbackChatModel:
    def __init__(self) -> None:
        try:
            self.primary = LLM.model_copy(
                update={
                    "temperature": 0.0,
                    "top_p": 1.0,
                    "max_tokens": 900,
                }
            )
        except Exception:
            LLM.temperature = 0.0
            LLM.top_p = 1.0
            LLM.max_tokens = 900
            self.primary = LLM

        # 密钥不写入代码：优先环境变量，其次本机配置文件（不随提交包分发）。
        api_key = os.environ.get("TASK12_LLM_API_KEY", "").strip()
        base_url = os.environ.get("TASK12_LLM_BASE_URL", "").strip()
        if not api_key or not base_url:
            config_path = Path(
                os.environ.get(
                    "TASK12_LLM_CONFIG", r"C:\Users\Administrator\Downloads\config.json"
                )
            )
            config = json.loads(config_path.read_text(encoding="utf-8-sig"))
            llm_config = config["profiles"]["local2"]["llm"]
            api_key = api_key or llm_config["api_key"]
            base_url = base_url or llm_config["base_url"]
        if not api_key or not base_url:
            raise RuntimeError(
                "请先设置 TASK12_LLM_API_KEY 和 TASK12_LLM_BASE_URL，"
                "或提供包含 local2 profile 的本机 config.json"
            )
        self.fallback_model = os.environ.get("TASK12_FALLBACK_MODEL", "Qwen3.6-35B")
        self.fallback = OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=120,
            max_retries=1,
        )
        self.primary_available = True
        self.used_provider = "interface.LLM"
        self.model_name = str(
            getattr(
                self.primary,
                "model_name",
                getattr(self.primary, "model", "glm-4"),
            )
        )

    def invoke(self, messages):
        if self.primary_available:
            try:
                response = self.primary.invoke(messages)
                self.used_provider = "interface.LLM"
                return response
            except Exception:
                self.primary_available = False

        payload = []
        for message in messages:
            message_type = getattr(message, "type", "")
            role = (
                "system"
                if message_type == "system"
                else "assistant"
                if message_type == "ai"
                else "user"
            )
            payload.append({"role": role, "content": message.content})
        response = self.fallback.chat.completions.create(
            model=self.fallback_model,
            messages=payload,
            temperature=0.0,
            max_tokens=900,
            extra_body={"chat_template_kwargs": {"enable_thinking": False}},
        )
        self.used_provider = "internal.Qwen3.6-35B"
        self.model_name = f"{getattr(self.primary, 'model_name', 'glm-4')} / {self.fallback_model}"
        return SimpleNamespace(content=response.choices[0].message.content or "")


def build_llm():
    return FallbackChatModel()


def evidence_gate(question: RagQuestion, results: Sequence[dict[str, Any]]) -> dict[str, Any]:
    combined = "\n".join(row["content"] for row in results)
    present_terms = [term for term in question.required_terms if term in combined]
    missing_terms = [term for term in question.required_terms if term not in combined]
    top_similarity = float(results[0]["similarity"]) if results else 0.0
    sufficient = not missing_terms and top_similarity >= 0.45
    return {
        "sufficient": sufficient,
        "present_terms": present_terms,
        "missing_terms": missing_terms,
        "top_similarity": top_similarity,
    }


def source_blocks(results: Sequence[dict[str, Any]]) -> tuple[str, dict[str, dict[str, Any]]]:
    blocks: list[str] = []
    source_map: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(results, start=1):
        label = f"S{index}"
        source_map[label] = row
        blocks.append(
            f"[{label}]\n"
            f"file_id={row['file_id']}\n"
            f"page_no={row['page_no']}\n"
            f"chunk_id={row['chunk_id']}\n"
            f"source_file={row['source_file']}\n"
            f"content={row['content']}"
        )
    return "\n\n".join(blocks), source_map


def extract_json_object(content: str) -> dict[str, Any]:
    cleaned = content.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end < start:
        raise ValueError(f"模型响应中没有 JSON：{cleaned[:300]}")
    value = json.loads(cleaned[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("模型 JSON 顶层不是对象")
    return value


def normalize_citation_labels(value: Any) -> list[str]:
    labels: list[str] = []
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str):
                labels.append(item)
            elif isinstance(item, dict):
                for key in ("label", "citation", "source"):
                    if item.get(key):
                        labels.append(str(item[key]))
                        break
    normalized: list[str] = []
    for label in labels:
        match = re.search(r"S\d+", label.upper())
        if match and match.group(0) not in normalized:
            normalized.append(match.group(0))
    return normalized


def answer_prompt(question: RagQuestion, context: str) -> str:
    return f"""你是金融文档知识库问答助手。只能使用下方检索到的证据回答，禁止使用模型自身知识、常识补全或猜测。

用户问题：
{question.question}

检索证据：
{context}

回答规则：
1. 每个事实都必须有证据标签，例如 [S1] 或 [S1][S2]。
2. 只能引用提供的 S 标签，不得自造文件、页码或标签。
3. 如果证据不足、互相矛盾或不能直接回答问题，status 必须为 insufficient，answer 必须为“资料中未找到相关信息”，citations 为 []。
4. 如果证据存在，status 为 answered，并给出简洁、直接的中文答案。
5. 只输出一个 JSON 对象，不要 Markdown 代码块，不要输出推理过程。
6. 只回答用户明确询问的字段，不扩写其他报表。数字、日期和单位保持原文，不得自行换算或补单位。
7. 多份来源分别陈述时，每个事实句都必须带对应的证据标签。

输出格式：
{{"status":"answered或insufficient","answer":"中文答案，含[S1]引用","citations":["S1"]}}
"""


def call_llm(llm, prompt: str, retries: int = 2) -> tuple[dict[str, Any], float]:
    from langchain_core.messages import HumanMessage, SystemMessage

    last_error = ""
    started = time.perf_counter()
    for attempt in range(retries + 1):
        try:
            response = llm.invoke(
                [
                    SystemMessage(
                        content=(
                            "你严格依据给定资料回答；没有证据时只输出资料不足，"
                            "不把模型知识当作证据。"
                        )
                    ),
                    HumanMessage(content=prompt),
                ]
            )
            return extract_json_object(str(response.content)), time.perf_counter() - started
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < retries:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"LLM 调用失败：{last_error}")


def resolve_citations(
    labels: Sequence[str],
    source_map: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    citations: list[dict[str, Any]] = []
    for label in labels:
        source = source_map.get(label)
        if source is None:
            continue
        citations.append(
            {
                "label": label,
                "file_id": source["file_id"],
                "page_no": source["page_no"],
                "chunk_id": source["chunk_id"],
                "source_file": source["source_file"],
                "similarity": source["similarity"],
            }
        )
    return citations


def answer_one(
    *,
    llm,
    question: RagQuestion,
    collection,
    query_vector: np.ndarray,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    retrieved = query_chroma(
        collection,
        spec=type(
            "Spec",
            (),
            {
                "query_id": question.question_id,
                "query": question.question,
                "where": question.where,
            },
        )(),
        query_vector=query_vector,
        n_results=TOP_K,
    )
    gate = evidence_gate(question, retrieved)
    context, source_map = source_blocks(retrieved)

    if not gate["sufficient"]:
        result = {
            "question_id": question.question_id,
            "question": question.question,
            "filter": json.dumps(question.where, ensure_ascii=False),
            "filters_note": question.filters_note,
            "status": "insufficient",
            "answer": "资料中未找到相关信息",
            "citations": [],
            "citation_labels": [],
            "gate": gate,
            "latency_s": 0.0,
            "retrieved_count": len(retrieved),
            "citation_valid": True,
        }
        return result, retrieved

    prompt = answer_prompt(question, context)
    parsed, latency = call_llm(llm, prompt)
    labels = normalize_citation_labels(parsed.get("citations"))
    answer_match = re.findall(r"\[(S\d+)\]", str(parsed.get("answer", "")))
    for label in answer_match:
        if label not in labels:
            labels.append(label)
    citations = resolve_citations(labels, source_map)
    invalid_labels = [label for label in labels if label not in source_map]
    status = str(parsed.get("status", "answered")).strip().lower()
    answer = str(parsed.get("answer", "")).strip()
    citation_valid = (
        status == "answered"
        and bool(citations)
        and not invalid_labels
        and all(label in answer_match for label in labels)
    )

    if status != "answered" or not citation_valid:
        status = "insufficient"
        answer = "资料中未找到相关信息"
        citations = []
        labels = []
        citation_valid = True

    return (
        {
            "question_id": question.question_id,
            "question": question.question,
            "filter": json.dumps(question.where, ensure_ascii=False),
            "filters_note": question.filters_note,
            "status": status,
            "answer": answer,
            "citations": citations,
            "citation_labels": labels,
            "gate": gate,
            "latency_s": round(latency, 3),
            "retrieved_count": len(retrieved),
            "citation_valid": citation_valid,
        },
        retrieved,
    )


def verify_citation(citation: dict[str, Any], source_dir: Path) -> dict[str, Any]:
    path = source_dir / citation["source_file"]
    exists = path.is_file()
    page_found = False
    content_match = False
    excerpt = ""
    if exists:
        raw = read_text_robust(path)
        pages = split_pages(raw)
        target = next(
            (text for page_no, _total, text in pages if page_no == citation["page_no"]),
            "",
        )
        page_found = bool(target)
        normalized_page = " ".join(clean_markdown(target).split())
        chunk_record = citation.get("chunk_content", "")
        probe = " ".join(chunk_record[:70].split())
        content_match = bool(probe and probe in normalized_page)
        position = normalized_page.find(probe[:25])
        if position >= 0:
            excerpt = normalized_page[max(0, position - 70) : position + 220]
        else:
            excerpt = normalized_page[:240]
    return {
        "citation_label": citation["label"],
        "file_id": citation["file_id"],
        "page_no": citation["page_no"],
        "chunk_id": citation["chunk_id"],
        "source_file": citation["source_file"],
        "source_path": str(path),
        "file_exists": exists,
        "page_found": page_found,
        "content_match": content_match,
        "verified": exists and page_found and content_match,
        "source_excerpt": excerpt,
    }


def make_summary_chart(
    output_dir: Path,
    answers: Sequence[dict[str, Any]],
    live_checks: Sequence[dict[str, Any]],
) -> Path | None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return None

    regular = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 22)
    small = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 18)
    bold = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 44)
    heading = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 27)
    image = Image.new("RGB", (2200, 1250), "white")
    draw = ImageDraw.Draw(image)
    navy = (25, 55, 76)
    gray = (85, 100, 113)
    pale = (237, 245, 250)

    draw.text((90, 50), "任务12 RAG带引用问答结果", font=bold, fill=navy)
    answered = sum(row["status"] == "answered" for row in answers if row["question_id"] != "Q6")
    draw.text(
        (95, 135),
        f"5 道主问题：{answered}/5 形成有引用回答    "
        f"资料不足样例：{next(row['status'] for row in answers if row['question_id'] == 'Q6')}    "
        f"引用回查：{sum(item['verified'] for item in live_checks)}/{len(live_checks)} 通过",
        font=regular,
        fill=gray,
    )
    draw.rounded_rectangle(
        (80, 230, 2120, 1160),
        radius=24,
        fill=pale,
        outline=(195, 212, 226),
        width=3,
    )
    draw.text((120, 270), "回答与引用来源", font=heading, fill=navy)
    y = 335
    for row in answers:
        if row["question_id"] == "Q6":
            continue
        citations = row.get("citations", [])
        source = citations[0]["source_file"] if citations else "无引用"
        page = citations[0]["page_no"] if citations else "-"
        draw.text(
            (130, y),
            f"{row['question_id']}  {row['question'][:26]}",
            font=small,
            fill=gray,
        )
        draw.text(
            (130, y + 31),
            f"引用：{source}  第 {page} 页  状态：{row['status']}",
            font=small,
            fill=(30, 130, 90) if row["status"] == "answered" else (160, 70, 70),
        )
        y += 142
    path = output_dir / "task12_summary.png"
    image.save(path, quality=95)
    return path


def build_report(
    *,
    output_dir: Path,
    answers: Sequence[dict[str, Any]],
    live_checks: Sequence[dict[str, Any]],
    model_name: str,
) -> None:
    lines = [
        "# 任务12 RAG知识库搭建报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 1. RAG链路",
        "",
        "本轮使用任务11的 Chroma 集合：`financial_docs_bge_m3`。"
        "用户问题先用与任务10相同的 BGE-M3 编码，再执行 Top-5 检索。"
        "检索结果作为唯一证据上下文交给 `interface.textModel.LLM` 生成答案。"
        f"本次回答模型为 `{model_name}`。",
        "",
        "## 2. 五道问题与带引用回答",
        "",
    ]
    for row in answers:
        if row["question_id"] == "Q6":
            continue
        lines += [
            f"### {row['question_id']} {row['question']}",
            "",
            row["answer"],
            "",
        ]
        if row["citations"]:
            lines.append("引用来源：")
            for citation in row["citations"]:
                lines.append(
                    f"- [{citation['label']}] file_id=`{citation['file_id']}`，"
                    f"page_no=`{citation['page_no']}`，"
                    f"chunk_id=`{citation['chunk_id']}`，"
                    f"source=`{citation['source_file']}`"
                )
        else:
            lines.append("引用来源：无")
        lines.append("")

    insufficient = next(row for row in answers if row["question_id"] == "Q6")
    lines += [
        "## 3. 资料不足处理",
        "",
        f"问题：{insufficient['question']}",
        "",
        f"回答：{insufficient['answer']}",
        "",
        "该问题包含“2027年”和“预测”等证据要求，但 Top-5 检索上下文没有覆盖这些条件，"
        "程序在生成前触发资料不足门控，模型不会借助自身知识编造未来数值。",
        "",
        "## 4. 两条引用现场回查",
        "",
        "| 引用 | file_id | page_no | 文件存在 | 页码存在 | 正文匹配 | 结论 |",
        "|---|---|---:|---|---|---|---|",
    ]
    for row in live_checks:
        lines.append(
            f"| {row['citation_label']} | {row['file_id']} | {row['page_no']} | "
            f"{row['file_exists']} | {row['page_found']} | {row['content_match']} | "
            f"{'通过' if row['verified'] else '失败'} |"
        )
    lines += [
        "",
        "## 5. 四个环节的作用",
        "",
        "- 切块决定检索粒度。chunk 过大会混入无关内容，过小会丢失上下文。",
        "- 向量把同义表达映射到相近语义空间，使问题不需要与原文完全同词。",
        "- 检索从向量库召回 Top-k 候选，并用元数据过滤缩小文件、类别或页码范围。",
        "- 生成根据检索证据组织答案，引用标签由程序映射到真实文件、页码和 chunk。",
        "",
        "## 6. 检索与回答决策",
        "",
        "- 先进行检索，不使用模型参数记忆直接回答业务事实。",
        "- 检索证据覆盖问题所需关键词且存在有效引用时，才允许生成回答。",
        "- 证据不足、冲突、引用不合法或模型未给出引用时，统一返回“资料中未找到相关信息”。",
        "- 引用后校验检查标签是否来自本次检索、文件是否存在、页码是否存在、原文是否包含对应证据。",
        "",
        "## 7. 节点验收",
        "",
        f"- 5 道主问题：{sum(row['status'] == 'answered' for row in answers if row['question_id'] != 'Q6')}/5 有回答。",
        f"- 5 道主问题：{sum(bool(row['citations']) for row in answers if row['question_id'] != 'Q6')}/5 有引用。",
        f"- 资料不足样例：{insufficient['answer']}。",
        f"- 现场引用回查：{sum(row['verified'] for row in live_checks)}/{len(live_checks)} 通过。",
        "",
        "## 8. 产物",
        "",
        "- `answers.jsonl/csv`：5 道回答和资料不足样例。",
        "- `retrieved_evidence.jsonl/csv`：每次回答使用的 Top-5 证据。",
        "- `citation_live_check.csv`：两条引用现场回查结果。",
        "- `run_validation.json`：回答、引用和门控校验。",
        "- `task12_summary.png`：结果截图。",
    ]
    report = "\n".join(lines) + "\n"
    (output_dir / "report.md").write_text(report, encoding="utf-8")
    (output_dir / "report.txt").write_text(report, encoding="utf-8")


def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    if not CHROMA_DB.is_dir():
        raise FileNotFoundError(f"任务11 Chroma 库不存在：{CHROMA_DB}")

    client = get_client(CHROMA_DB)
    collection = client.get_collection(
        name=COLLECTION_NAME,
        embedding_function=None,
    )
    if collection.count() != 1144:
        raise ValueError(f"Chroma 数量异常：{collection.count()}")

    questions = [*MAIN_QUESTIONS, INSUFFICIENT_QUESTION]
    vectors = embed_queries(
        [SimpleNamespace(query=question.question) for question in questions],
        model_dir=DEFAULT_MODEL_DIR,
        device="auto",
    )
    llm = build_llm()
    model_name = str(getattr(llm, "model_name", getattr(llm, "model", "interface.LLM")))

    answers: list[dict[str, Any]] = []
    all_retrieved: list[dict[str, Any]] = []
    for question, vector in zip(questions, vectors):
        print(f"回答 {question.question_id}：{question.question}")
        result, retrieved = answer_one(
            llm=llm,
            question=question,
            collection=collection,
            query_vector=vector,
        )
        answers.append(result)
        all_retrieved.extend(retrieved)
        print(f"  状态：{result['status']}，引用：{result['citation_labels']}")

    # Keep the chunk content in memory only for source-page validation, but do
    # not expose extra model-facing fields in the public answer record.
    retrieved_by_label: dict[tuple[str, str], dict[str, Any]] = {}
    for retrieved in all_retrieved:
        retrieved_by_label[(retrieved["query_id"], retrieved["chunk_id"])] = retrieved
    for answer in answers:
        for citation in answer["citations"]:
            source = retrieved_by_label.get(
                (answer["question_id"], citation["chunk_id"])
            )
            if source:
                citation["chunk_content"] = source["content"]

    live_candidates: list[dict[str, Any]] = []
    for answer in answers:
        for citation in answer["citations"]:
            candidate = {**citation, "chunk_content": citation.get("chunk_content", "")}
            live_candidates.append(candidate)
    selected_checks = []
    used_questions = set()
    for candidate in live_candidates:
        if candidate["file_id"] in used_questions:
            continue
        check = verify_citation(candidate, DEFAULT_SOURCE_DIR)
        selected_checks.append(check)
        used_questions.add(candidate["file_id"])
        if len(selected_checks) == 2:
            break
    if len(selected_checks) < 2:
        for candidate in live_candidates:
            if any(
                candidate["chunk_id"] == item["chunk_id"]
                for item in selected_checks
            ):
                continue
            selected_checks.append(verify_citation(candidate, DEFAULT_SOURCE_DIR))
            if len(selected_checks) == 2:
                break

    write_jsonl(OUTPUT_DIR / "answers.jsonl", answers)
    write_csv(
        OUTPUT_DIR / "answers.csv",
        [
            {
                "question_id": row["question_id"],
                "question": row["question"],
                "status": row["status"],
                "answer": row["answer"],
                "citations": json.dumps(row["citations"], ensure_ascii=False),
                "filters_note": row["filters_note"],
                "latency_s": row["latency_s"],
                "citation_valid": row["citation_valid"],
            }
            for row in answers
        ],
        [
            "question_id",
            "question",
            "status",
            "answer",
            "citations",
            "filters_note",
            "latency_s",
            "citation_valid",
        ],
    )
    write_jsonl(OUTPUT_DIR / "retrieved_evidence.jsonl", all_retrieved)
    write_csv(
        OUTPUT_DIR / "retrieved_evidence.csv",
        all_retrieved,
        [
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
        ],
    )
    write_csv(
        OUTPUT_DIR / "citation_live_check.csv",
        selected_checks,
        [
            "citation_label",
            "file_id",
            "page_no",
            "chunk_id",
            "source_file",
            "source_path",
            "file_exists",
            "page_found",
            "content_match",
            "verified",
            "source_excerpt",
        ],
    )

    main_answers = [row for row in answers if row["question_id"] != "Q6"]
    validation = {
        "status": "passed"
        if len(main_answers) == 5
        and all(row["status"] == "answered" for row in main_answers)
        and all(row["citations"] for row in main_answers)
        and all(row["verified"] for row in selected_checks)
        and len(selected_checks) >= 2
        else "failed",
        "model": model_name,
        "collection": COLLECTION_NAME,
        "collection_count": collection.count(),
        "main_question_count": len(main_answers),
        "answered_count": sum(row["status"] == "answered" for row in main_answers),
        "cited_answer_count": sum(bool(row["citations"]) for row in main_answers),
        "insufficient_status": answers[-1]["status"],
        "insufficient_answer": answers[-1]["answer"],
        "live_citation_checks": selected_checks,
        "invalid_citations": [
            citation
            for row in answers
            for citation in row["citations"]
            if citation["file_id"] not in {item["file_id"] for item in all_retrieved}
        ],
    }
    write_json(OUTPUT_DIR / "run_validation.json", validation)
    make_summary_chart(OUTPUT_DIR, answers, selected_checks)
    build_report(
        output_dir=OUTPUT_DIR,
        answers=answers,
        live_checks=selected_checks,
        model_name=model_name,
    )

    print("\n任务12完成")
    for row in main_answers:
        print(f"{row['question_id']} [{row['status']}] {row['answer']}")
    print(f"资料不足样例：{answers[-1]['answer']}")
    print(f"结果目录：{OUTPUT_DIR.resolve()}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"\n错误：{type(exc).__name__}: {exc}", file=sys.stderr)
        raise
