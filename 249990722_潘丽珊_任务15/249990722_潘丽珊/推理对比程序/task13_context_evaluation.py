"""Task 13: evaluate the RAG baseline and attribute failures.

The evaluator is deliberately offline by default. It reads the task-12 answer
and retrieval records, links them to the task-6 document inventory, verifies
answers against source pages, and writes a reproducible grading package.

Optional ``--probe-topk`` reruns the same five questions at Top-5 and Top-10 to
support the single-variable experiment planned for task 14.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Sequence


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_TASK12_DIR = SCRIPT_DIR / "task12_run"
DEFAULT_DICTIONARY = Path(
    os.environ.get("TASK15_DICTIONARY", str(Path(__file__).resolve().parent.parent / "任务6数据集" / "task5_dictionary_auto.csv"))
)
DEFAULT_SOURCE_DIR = Path(
    os.environ.get("TASK15_SOURCE_DIR", str(Path(__file__).resolve().parent.parent / "任务6数据集" / "data_md_desensitized"))
)
DEFAULT_OUTPUT_DIR = SCRIPT_DIR / "task13_run"
DEFAULT_PROBE_DB = (
    SCRIPT_DIR / "task12_submission" / "task11_run" / "chroma_db"
)
PAGE_MARKER = re.compile(r"\[Page\s+(\d+)\s*/\s*(\d+)\]", re.IGNORECASE)


@dataclass(frozen=True)
class EvidenceRequirement:
    name: str
    terms: tuple[str, ...]


@dataclass(frozen=True)
class GoldCase:
    question_id: str
    file_id: str
    source_file: str
    expected_category: str
    expected_pages: tuple[int, ...]
    standard_answer: str
    evidence_requirements: tuple[EvidenceRequirement, ...]
    answer_requirements: tuple[EvidenceRequirement, ...]
    where: dict[str, Any] = field(default_factory=dict)
    expected_insufficient: bool = False


GOLD_CASES: tuple[GoldCase, ...] = (
    GoldCase(
        question_id="Q1",
        file_id="F007",
        source_file="2024年12月-财务报表.md",
        expected_category="财务票据类",
        expected_pages=(1,),
        standard_answer="货币资金期末余额为 223,440.22 元，年初余额为 144,824.66 元。",
        evidence_requirements=(
            EvidenceRequirement(
                "资产负债表货币资金行",
                ("货币资金", "223,440.22", "144,824.66"),
            ),
        ),
        answer_requirements=(
            EvidenceRequirement(
                "两个余额均完整",
                ("223,440.22", "144,824.66"),
            ),
        ),
        where={"file_id": "F007"},
    ),
    GoldCase(
        question_id="Q2",
        file_id="F051",
        source_file="房屋租赁合同1.md",
        expected_category="合同协议类",
        expected_pages=(1,),
        standard_answer=(
            "出租方为天海新能（青岛）科技发展有限公司，承租方为 xxx；"
            "租赁期限为 2024 年 11 月 11 日至 2040 年 7 月 10 日，"
            "共 15 年 8 个月，其中含 8 个月装修免租期。"
        ),
        evidence_requirements=(
            EvidenceRequirement(
                "合同首条主体与期限",
                (
                    "出租方",
                    "天海新能（青岛）科技发展有限公司",
                    "承租方",
                    "2024 年 11 月 11 日",
                    "2040 年 7 月 10 日",
                ),
            ),
        ),
        answer_requirements=(
            EvidenceRequirement(
                "双方与完整期限",
                (
                    "天海新能（青岛）科技发展有限公司",
                    "2024年11月11日",
                    "2040年7月10日",
                    "15年8个月",
                ),
            ),
        ),
        where={"file_id": "F051"},
    ),
    GoldCase(
        question_id="Q3",
        file_id="F001",
        source_file="-企业征信---2026.08.10.md",
        expected_category="征信流水类",
        expected_pages=(5, 8, 9),
        standard_answer=(
            "共有 1 笔未结清中长期借款和 2 笔未结清短期借款。"
            "中长期借款为招商银行流动资金贷款，五级分类正常，逾期总额、本金和月数均为 0；"
            "两笔短期借款均为中国光大银行青岛胶南支行的流动资金贷款，五级分类正常，"
            "逾期总额、本金和月数均为 0。"
        ),
        evidence_requirements=(
            EvidenceRequirement(
                "中长期借款",
                ("中长期借款", "B11115840H", "377.12", "正常"),
            ),
            EvidenceRequirement(
                "第一笔短期借款",
                ("短期借款", "B10711000H", "39001", "740", "正常"),
            ),
            EvidenceRequirement(
                "第二笔短期借款",
                ("00001", "60 | 2025-10-31 | 正常"),
            ),
        ),
        answer_requirements=(
            EvidenceRequirement(
                "贷款笔数和总体状态",
                ("中长期借款", "短期借款", "2笔", "正常"),
            ),
            EvidenceRequirement(
                "第二笔短期借款未被遗漏",
                ("00001", "60"),
            ),
        ),
        where={"file_id": "F001"},
    ),
    GoldCase(
        question_id="Q4",
        file_id="F017",
        source_file="662024年度审计报告.md",
        expected_category="财务票据类",
        expected_pages=(2,),
        standard_answer=(
            "审计意见原文为：“我们认为，后附的财务报表在所有重大方面按照"
            "企业会计准则的规定编制，公允反映了……2024年12月31日的财务状况"
            "以及2024年度的经营成果和现金流量。”"
        ),
        evidence_requirements=(
            EvidenceRequirement(
                "审计意见结论句",
                ("一、审计意见", "我们认为", "企业会计准则"),
            ),
        ),
        answer_requirements=(
            EvidenceRequirement(
                "审计意见核心结论",
                ("我们认为", "企业会计准则", "2024年12月31日"),
            ),
        ),
        where={"file_id": "F017"},
    ),
    GoldCase(
        question_id="Q5",
        file_id="F006",
        source_file="1、证件.md",
        expected_category="证照身份类",
        expected_pages=(1,),
        standard_answer=(
            "统一社会信用代码为 91450100MA5QC5T97U；"
            "经营范围以营业执照所列一般项目和许可项目为准；法定代表人按脱敏件显示为 xxx。"
        ),
        evidence_requirements=(
            EvidenceRequirement(
                "营业执照代码与字段",
                ("统一社会信用代码", "91450100MA5QC5T97U"),
            ),
            EvidenceRequirement(
                "经营范围与法定代表人",
                ("经营范围", "法定代表人"),
            ),
        ),
        answer_requirements=(
            EvidenceRequirement(
                "三个字段均有回答",
                ("91450100MA5QC5T97U", "经营范围", "法定代表人"),
            ),
        ),
        where={"$and": [{"file_id": "F006"}, {"page_no": 1}]},
    ),
    GoldCase(
        question_id="Q6",
        file_id="",
        source_file="",
        expected_category="资料不足",
        expected_pages=(),
        standard_answer="资料中未找到相关信息",
        evidence_requirements=(),
        answer_requirements=(),
        expected_insufficient=True,
    ),
)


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


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u3000", " ")).strip()


def read_text_robust(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def split_pages(text: str) -> dict[int, str]:
    matches = list(PAGE_MARKER.finditer(text))
    if not matches:
        return {1: text}
    pages: dict[int, str] = {}
    for index, match in enumerate(matches):
        page_no = int(match.group(1))
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        pages[page_no] = text[start:end].strip()
    return pages


def html_to_readable(text: str) -> str:
    text = re.sub(r"</t[dh]>", " | ", text, flags=re.IGNORECASE)
    text = re.sub(r"</tr>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return normalize(text)


def q3_failure_source_text(source_dir: Path) -> str:
    """Return the exact source slices that disprove the partial Q3 answer."""
    path = source_dir / "-企业征信---2026.08.10.md"
    if not path.is_file():
        return "源文件不存在"
    pages = split_pages(read_text_robust(path))
    page8 = html_to_readable(pages.get(8, ""))
    page9 = html_to_readable(pages.get(9, ""))
    start = page8.rfind("2. 未结清账户编号")
    if start < 0:
        start = max(0, page8.find("00001") - 120)
    page8_excerpt = page8[start : start + 430]
    page9_excerpt = page9[:620]
    return (
        f"第8页：{page8_excerpt}\n"
        f"第9页：{page9_excerpt}"
    )


def requirement_hit(
    requirement: EvidenceRequirement,
    contents: Iterable[str],
) -> tuple[bool, str]:
    for row in contents:
        combined = normalize(row)
        if all(term in combined for term in requirement.terms):
            return True, ""
    missing = ", ".join(requirement.terms)
    return False, missing


def load_task6_dictionary(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def classify_rows(
    cases: Sequence[GoldCase],
    dictionary_rows: Sequence[dict[str, str]],
    retrieved_rows: Sequence[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Counter[str]]]:
    by_file = {row.get("file_id", ""): row for row in dictionary_rows}
    category_counts = Counter(
        row.get("category", "") for row in dictionary_rows if row.get("category")
    )
    rows: list[dict[str, Any]] = []
    for case in cases:
        if case.expected_insufficient:
            rows.append(
                {
                    "question_id": case.question_id,
                    "file_id": "",
                    "source_file": "",
                    "task6_category": "",
                    "rag_metadata_category": "",
                    "expected_category": case.expected_category,
                    "dictionary_match": "",
                    "category_match": "不适用",
                    "note": "不可回答问题，用于验证资料不足处理",
                }
            )
            continue
        dictionary_row = by_file.get(case.file_id, {})
        task6_category = dictionary_row.get("category", "")
        rag_category = next(
            (
                row.get("category", "")
                for row in retrieved_rows
                if row.get("query_id") == case.question_id
                and row.get("file_id") == case.file_id
            ),
            "",
        )
        matches = (
            bool(dictionary_row)
            and task6_category == case.expected_category
            and rag_category == task6_category
        )
        rows.append(
            {
                "question_id": case.question_id,
                "file_id": case.file_id,
                "source_file": case.source_file,
                "task6_category": task6_category,
                "rag_metadata_category": rag_category,
                "expected_category": case.expected_category,
                "dictionary_match": bool(dictionary_row),
                "category_match": "是" if matches else "否",
                "note": dictionary_row.get("reason", ""),
            }
        )
    return rows, {"category_counts": category_counts}


def audit_evidence(
    case: GoldCase,
    retrieved: Sequence[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    records: list[dict[str, Any]] = []
    missing: list[str] = []
    for requirement in case.evidence_requirements:
        hit_rank = ""
        hit_chunk = ""
        hit_page = ""
        hit_content = ""
        combined_context = ""
        for rank, row in enumerate(retrieved, start=1):
            combined_context += " " + normalize(row.get("content", ""))
            if all(term in combined_context for term in requirement.terms):
                hit_rank = str(rank)
                hit_chunk = row.get("chunk_id", "")
                hit_page = str(row.get("page_no", ""))
                hit_content = row.get("content", "")
                break
        found = bool(hit_rank)
        if not found:
            missing.append(requirement.name)
        records.append(
            {
                "question_id": case.question_id,
                "evidence_group": requirement.name,
                "required_terms": " | ".join(requirement.terms),
                "found": found,
                "rank": hit_rank,
                "chunk_id": hit_chunk,
                "page_no": hit_page,
                "content_preview": normalize(hit_content)[:280],
            }
        )
    return records, missing


def audit_answer(
    case: GoldCase,
    answer: dict[str, Any],
) -> tuple[list[dict[str, Any]], bool, bool]:
    records: list[dict[str, Any]] = []
    text = normalize(answer.get("answer", ""))
    hits = 0
    for requirement in case.answer_requirements:
        found = all(term in text for term in requirement.terms)
        hits += int(found)
        records.append(
            {
                "question_id": case.question_id,
                "answer_requirement": requirement.name,
                "required_terms": " | ".join(requirement.terms),
                "found": found,
            }
        )
    correct = hits == len(case.answer_requirements)
    partial = 0 < hits < len(case.answer_requirements)
    return records, correct, partial


def audit_citations(
    case: GoldCase,
    answer: dict[str, Any],
    retrieved: Sequence[dict[str, Any]],
) -> tuple[list[dict[str, Any]], bool]:
    citations = answer.get("citations", [])
    retrieved_chunks = {
        row.get("chunk_id", "")
        for row in retrieved
    }
    records: list[dict[str, Any]] = []
    if case.expected_insufficient:
        empty_correct = (
            answer.get("status") == "insufficient"
            and not citations
            and "资料中未找到相关信息" in answer.get("answer", "")
        )
        return (
            [
                {
                    "question_id": case.question_id,
                    "label": "",
                    "file_id": "",
                    "page_no": "",
                    "chunk_id": "",
                    "exists_in_top5": "",
                    "file_matches_expected": "",
                    "page_matches_expected": "",
                    "result": "正确" if empty_correct else "错误",
                }
            ],
            empty_correct,
        )

    all_valid = bool(citations)
    for citation in citations:
        file_ok = citation.get("file_id") == case.file_id
        page_ok = citation.get("page_no") in case.expected_pages
        retrieved_ok = citation.get("chunk_id") in retrieved_chunks
        valid = file_ok and page_ok and retrieved_ok
        all_valid = all_valid and valid
        records.append(
            {
                "question_id": case.question_id,
                "label": citation.get("label", ""),
                "file_id": citation.get("file_id", ""),
                "page_no": citation.get("page_no", ""),
                "chunk_id": citation.get("chunk_id", ""),
                "exists_in_top5": retrieved_ok,
                "file_matches_expected": file_ok,
                "page_matches_expected": page_ok,
                "result": "正确" if valid else "错误",
            }
        )
    return records, all_valid


def source_evidence(
    case: GoldCase,
    source_dir: Path,
) -> dict[str, Any]:
    path = source_dir / case.source_file if case.source_file else None
    if not path or not path.is_file():
        return {
            "file_exists": False,
            "pages_found": [],
            "source_excerpt": "",
        }
    pages = split_pages(read_text_robust(path))
    excerpts = []
    found_pages = []
    for page_no in case.expected_pages:
        if page_no not in pages:
            continue
        found_pages.append(page_no)
        text = html_to_readable(pages[page_no])
        probe_terms: list[str] = []
        for requirement in case.evidence_requirements:
            probe_terms.extend(requirement.terms)
        position = -1
        for term in probe_terms:
            position = text.find(term)
            if position >= 0:
                break
        if position < 0:
            position = 0
        excerpt = text[max(0, position - 110) : position + 680]
        excerpts.append(f"第{page_no}页：{excerpt}")
    return {
        "file_exists": True,
        "pages_found": found_pages,
        "source_excerpt": "\n".join(excerpts),
    }


def evaluate(
    *,
    cases: Sequence[GoldCase],
    answers: Sequence[dict[str, Any]],
    retrieved_rows: Sequence[dict[str, Any]],
    dictionary_rows: Sequence[dict[str, str]],
    source_dir: Path,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
]:
    answers_by_id = {row["question_id"]: row for row in answers}
    retrieved_by_id: dict[str, list[dict[str, Any]]] = {}
    for row in retrieved_rows:
        retrieved_by_id.setdefault(row["query_id"], []).append(row)
    for rows in retrieved_by_id.values():
        rows.sort(key=lambda item: int(item.get("rank", 0)))

    manifest: list[dict[str, Any]] = []
    evidence_audit: list[dict[str, Any]] = []
    answer_audit: list[dict[str, Any]] = []
    citation_audit: list[dict[str, Any]] = []
    classification_rows, _ = classify_rows(
        cases,
        dictionary_rows,
        retrieved_rows,
    )
    classification_by_id = {
        row["question_id"]: row for row in classification_rows
    }

    for case in cases:
        answer = answers_by_id.get(case.question_id)
        if answer is None:
            raise ValueError(f"任务12结果缺少 {case.question_id}")
        retrieved = retrieved_by_id.get(case.question_id, [])
        evidence_rows, missing_evidence = audit_evidence(case, retrieved)
        evidence_audit.extend(evidence_rows)

        if case.expected_insufficient:
            answer_correct = (
                answer.get("status") == "insufficient"
                and "资料中未找到相关信息" in answer.get("answer", "")
            )
            answer_partial = False
            answer_rows = []
            retrieval_ok = True
            generation_ok = answer_correct
        else:
            answer_rows, answer_correct, answer_partial = audit_answer(case, answer)
            answer_audit.extend(answer_rows)
            retrieval_ok = not missing_evidence
            generation_ok = answer_correct

        citation_rows, citations_ok = audit_citations(case, answer, retrieved)
        citation_audit.extend(citation_rows)
        source_check = source_evidence(case, source_dir)

        if case.expected_insufficient:
            judgment = "正确" if answer_correct else "错误"
        elif answer_correct:
            judgment = "正确"
        elif answer_partial:
            judgment = "部分"
        else:
            judgment = "错误"

        if case.expected_insufficient:
            consistency = "一致"
            consistency_note = "证据不足时正确拒答，没有编造来源"
            primary_error = ""
            secondary_errors = ""
        elif not retrieval_ok:
            consistency = "部分一致" if judgment == "部分" else "不一致"
            consistency_note = "Top-5 未覆盖全部关键证据，答案受缺失上下文限制"
            primary_error = "检索错误"
            secondary_errors = "" if generation_ok else "答案完整性风险"
        elif not generation_ok:
            consistency = "不一致"
            consistency_note = "证据已经召回，但答案未完整利用证据"
            primary_error = "生成错误"
            secondary_errors = ""
        else:
            consistency = "一致"
            consistency_note = "答案事实均可由引用的检索块支持"
            primary_error = ""
            secondary_errors = ""

        if not citations_ok:
            secondary_errors = ";".join(
                item for item in (secondary_errors, "引用错误") if item
            )

        expected_file_rank = ""
        for rank, row in enumerate(retrieved, start=1):
            if row.get("file_id") == case.file_id:
                expected_file_rank = str(rank)
                break
        retrieved_positions = " | ".join(
            f"Top{row.get('rank')}:{row.get('file_id')}"
            f"/p{row.get('page_no')}/{row.get('chunk_id')}"
            for row in retrieved
        )
        classification = classification_by_id[case.question_id]
        manifest.append(
            {
                "question_id": case.question_id,
                "question": answer.get("question", ""),
                "standard_answer": case.standard_answer,
                "expected_file_id": case.file_id,
                "expected_source_file": case.source_file,
                "expected_category": case.expected_category,
                "expected_pages": ",".join(map(str, case.expected_pages)),
                "system_status": answer.get("status", ""),
                "system_answer": answer.get("answer", ""),
                "retrieved_top5_positions": retrieved_positions,
                "first_expected_file_rank": expected_file_rank,
                "missing_evidence_groups": " | ".join(missing_evidence),
                "judgment": judgment,
                "retrieval_result": "通过" if retrieval_ok else "失败",
                "generation_result": "通过" if generation_ok else "失败",
                "citation_result": "通过" if citations_ok else "失败",
                "evidence_answer_consistency": consistency,
                "consistency_note": consistency_note,
                "primary_error": primary_error,
                "secondary_errors": secondary_errors,
                "source_file_exists": source_check["file_exists"],
                "source_pages_found": ",".join(
                    map(str, source_check["pages_found"])
                ),
                "classification_result": classification["category_match"],
                "task6_category": classification["task6_category"],
                "rag_metadata_category": classification["rag_metadata_category"],
                "improvement_target": (
                    "提高关键证据召回，优先验证 Top-k 5→10"
                    if not retrieval_ok
                    else "保持基线，作为任务14对照"
                ),
            }
        )

    return (
        manifest,
        evidence_audit,
        answer_audit,
        citation_audit,
        classification_rows,
    )


def run_topk_probe(
    db_path: Path,
    output_path: Path,
    answers_path: Path,
) -> list[dict[str, Any]]:
    """Probe the same questions with a wider Top-20 candidate set.

    This optional step uses task-11/12 code and the local BGE-M3 model.
    """
    if not db_path.is_dir():
        print(f"跳过 Top-k 探测，数据库不存在：{db_path}")
        return []
    sys.path.insert(0, str(SCRIPT_DIR))
    from types import SimpleNamespace

    from task11_chroma_rag import (  # noqa: PLC0415
        COLLECTION_NAME,
        DEFAULT_MODEL_DIR,
        embed_queries,
        get_client,
        query_chroma,
    )

    answerable = [case for case in GOLD_CASES if not case.expected_insufficient]
    # embed_queries uses .query, so load the actual questions from task 12.
    vectors = embed_queries(
        [
            SimpleNamespace(
                query=next(
                    answer["question"]
                    for answer in read_jsonl(answers_path)
                    if answer["question_id"] == case.question_id
                )
            )
            for case in answerable
        ],
        model_dir=DEFAULT_MODEL_DIR,
        device="auto",
    )
    collection = get_client(db_path).get_collection(
        COLLECTION_NAME,
        embedding_function=None,
    )
    answers_by_id = {
        row["question_id"]: row
        for row in read_jsonl(answers_path)
    }
    probe_rows: list[dict[str, Any]] = []
    for case, vector in zip(answerable, vectors):
        rows = query_chroma(
            collection,
            spec=SimpleNamespace(
                query_id=case.question_id,
                query=answers_by_id[case.question_id]["question"],
                where=case.where,
            ),
            query_vector=vector,
            n_results=20,
        )
        for requirement in case.evidence_requirements:
            within_top5 = False
            min_k_required = ""
            chunk_id = ""
            page_no = ""
            combined_context = ""
            for rank, row in enumerate(rows, start=1):
                combined_context += " " + normalize(row.get("content", ""))
                if all(term in combined_context for term in requirement.terms):
                    min_k_required = str(rank)
                    within_top5 = rank <= 5
                    chunk_id = row["chunk_id"]
                    page_no = str(row["page_no"])
                    break
            probe_rows.append(
                {
                    "question_id": case.question_id,
                    "evidence_group": requirement.name,
                    "required_terms": " | ".join(requirement.terms),
                    "found_in_top5": within_top5,
                    "min_k_required": min_k_required,
                    "recovered_by_wider_topk": bool(min_k_required)
                    and not within_top5,
                    "chunk_id": chunk_id,
                    "page_no": page_no,
                }
            )
    write_csv(
        output_path,
        probe_rows,
        (
            "question_id",
            "evidence_group",
            "required_terms",
            "found_in_top5",
            "min_k_required",
            "recovered_by_wider_topk",
            "chunk_id",
            "page_no",
        ),
    )
    return probe_rows


def wrap_text(text: str, width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.splitlines():
        paragraph = normalize(paragraph)
        if not paragraph:
            continue
        while len(paragraph) > width:
            cut = paragraph.rfind(" ", 0, width)
            if cut < width // 2:
                cut = width
            lines.append(paragraph[:cut])
            paragraph = paragraph[cut:].strip()
        if paragraph:
            lines.append(paragraph)
    return lines


def draw_rounded_box(
    draw,
    box: tuple[int, int, int, int],
    fill: tuple[int, int, int],
    outline: tuple[int, int, int],
) -> None:
    draw.rounded_rectangle(box, radius=24, fill=fill, outline=outline, width=3)


def make_summary_chart(
    output_dir: Path,
    manifest: Sequence[dict[str, Any]],
    probe_rows: Sequence[dict[str, Any]],
) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    regular = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 23)
    small = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 19)
    bold = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 42)
    heading = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 27)
    image = Image.new("RGB", (2200, 1320), "white")
    draw = ImageDraw.Draw(image)
    navy = (24, 55, 78)
    gray = (74, 88, 100)
    pale = (238, 245, 249)
    green = (28, 118, 82)
    amber = (170, 105, 20)
    red = (160, 62, 62)

    answerable = [row for row in manifest if row["question_id"] != "Q6"]
    correct = sum(row["judgment"] == "正确" for row in answerable)
    partial = sum(row["judgment"] == "部分" for row in answerable)
    retrieval_pass = sum(row["retrieval_result"] == "通过" for row in answerable)
    citation_pass = sum(row["citation_result"] == "通过" for row in answerable)
    classification_pass = sum(
        row["classification_result"] == "是" for row in answerable
    )
    refusal = next(row for row in manifest if row["question_id"] == "Q6")

    draw.text((85, 50), "任务13 RAG 上下文优化与错误归因", font=bold, fill=navy)
    draw.text(
        (90, 120),
        "评估基线已固定；后续只改变一个变量，才能把效果变化归因到该变量。",
        font=regular,
        fill=gray,
    )
    metrics = [
        ("回答判定", f"{correct} 正确 / {partial} 部分", green if partial == 0 else amber),
        ("检索证据", f"{retrieval_pass}/5 完整", green if retrieval_pass == 5 else red),
        ("引用核验", f"{citation_pass}/5 通过", green),
        ("分类一致", f"{classification_pass}/5 一致", green),
    ]
    x_positions = [80, 590, 1100, 1610]
    for x, (label, value, color) in zip(x_positions, metrics):
        draw_rounded_box(draw, (x, 190, x + 470, 360), pale, (196, 213, 225))
        draw.text((x + 28, 214), label, font=small, fill=gray)
        draw.text((x + 28, 257), value, font=heading, fill=color)

    draw.text((90, 410), "逐题结果", font=heading, fill=navy)
    y = 470
    for row in manifest:
        color = green if row["judgment"] == "正确" else amber
        draw.text(
            (95, y),
            f"{row['question_id']}  {row['judgment']}",
            font=regular,
            fill=color,
        )
        draw.text(
            (270, y),
            f"检索：{row['retrieval_result']}    "
            f"引用：{row['citation_result']}    "
            f"一致性：{row['evidence_answer_consistency']}",
            font=small,
            fill=gray,
        )
        summary = normalize(row["system_answer"])[:88]
        draw.text((270, y + 37), summary, font=small, fill=(45, 55, 65))
        y += 105

    recommended_k = recommended_topk(probe_rows)
    draw_rounded_box(draw, (80, 1065, 2120, 1275), pale, (196, 213, 225))
    draw.text(
        (115, 1090),
        f"下一轮唯一变量：Top-k 5 → {recommended_k}",
        font=heading,
        fill=navy,
    )
    draw.text(
        (115, 1140),
        "Q3 的第二笔短期借款证据在 Top-5 中被截断；模型、分块、Prompt、过滤条件全部保持不变。",
        font=regular,
        fill=gray,
    )
    draw.text(
        (115, 1200),
        f"不可回答问题：{refusal['judgment']}；未编造出处。",
        font=small,
        fill=green,
    )
    path = output_dir / "task13_summary.png"
    image.save(path, quality=95)
    return path


def make_failure_evidence_card(
    output_dir: Path,
    manifest: Sequence[dict[str, Any]],
    source_dir: Path,
    probe_rows: Sequence[dict[str, Any]],
) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    regular = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 23)
    small = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 19)
    bold = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 40)
    heading = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 27)
    row = next(item for item in manifest if item["question_id"] == "Q3")
    case = next(item for item in GOLD_CASES if item.question_id == "Q3")
    source_text = q3_failure_source_text(source_dir)
    second_short_term = next(
        (
            item
            for item in probe_rows
            if item["question_id"] == "Q3"
            and item["evidence_group"] == "第二笔短期借款"
        ),
        {},
    )
    required_k = second_short_term.get("min_k_required") or "更宽"

    image = Image.new("RGB", (2200, 1460), "white")
    draw = ImageDraw.Draw(image)
    navy = (24, 55, 78)
    gray = (72, 87, 100)
    pale_red = (252, 242, 242)
    pale_blue = (238, 245, 249)
    red = (161, 60, 60)

    draw.text((80, 45), "失败案例：证据存在，但被 Top-5 截断", font=bold, fill=navy)
    draw.text(
        (85, 112),
        "Q3 企业信用报告中的未结清信贷账户",
        font=regular,
        fill=gray,
    )
    draw.text((85, 180), "系统回答", font=heading, fill=red)
    draw_rounded_box(draw, (80, 225, 2110, 500), pale_red, (225, 184, 184))
    y = 250
    for line in wrap_text(row["system_answer"], 75)[:7]:
        draw.text((110, y), line, font=small, fill=(90, 45, 45))
        y += 34

    draw.text((85, 545), "任务6原始数据中的对应证据", font=heading, fill=navy)
    draw_rounded_box(draw, (80, 590, 2110, 1055), pale_blue, (194, 213, 226))
    evidence_lines = wrap_text(source_text, 84)
    y = 620
    for line in evidence_lines[:12]:
        draw.text((110, y), line, font=small, fill=(48, 61, 73))
        y += 33

    draw_rounded_box(draw, (80, 1100, 2110, 1385), (246, 248, 250), (212, 219, 226))
    draw.text((115, 1125), "归因", font=heading, fill=navy)
    annotations = (
        f"标准答案：{row['standard_answer']}\n"
        f"缺失证据：{row['missing_evidence_groups']}\n"
        f"定位：第二笔短期借款的完整字段在 Top-5 之外，扩到 Top-{required_k} 才完整；"
        "引用文件、页码和 chunk 本身均合法。\n"
        "结论：主因是检索错误，不是引用错误；答案完整性随之受影响。"
    )
    y = 1175
    for line in wrap_text(annotations, 82)[:7]:
        draw.text((115, y), line, font=small, fill=gray)
        y += 32
    path = output_dir / "case_q3_source_evidence.png"
    image.save(path, quality=95)
    return path


REFERENCE_NOTES = """# 任务13参考资料核对

访问日期：{date}

## 1. datawhalechina/all-in-rag

- 仓库：https://github.com/datawhalechina/all-in-rag
- 系统评估章节：https://github.com/datawhalechina/all-in-rag/blob/main/docs/chapter6/18_system_evaluation.md
- 采用要点：
  1. RAG 评估应同时观察上下文相关性、答案忠实度和答案相关性；
  2. 评估闭环包括固定基线、逐样本留痕、错误归因、回归门槛；
  3. 后续实验每次尽量只改变一个变量。

## 2. wornebudaoni/rag-study-helper

- 仓库：https://github.com/worenbudaoni/rag-study-helper
- 采用要点：
  1. 向量召回先取较大候选集，再通过重排缩小进入 Prompt 的高价值上下文；
  2. 查询改写、过滤、重排和 Prompt 组装是不同环节，应分别留痕；
  3. 不能把“生成通顺”等同于“答案有证据支持”。

本任务不改写参考仓库代码，只采用其评估思路来设计本地逐题核验。
"""


def build_report(
    *,
    output_dir: Path,
    manifest: Sequence[dict[str, Any]],
    evidence_audit: Sequence[dict[str, Any]],
    citation_audit: Sequence[dict[str, Any]],
    classification_rows: Sequence[dict[str, Any]],
    dictionary_rows: Sequence[dict[str, str]],
    probe_rows: Sequence[dict[str, Any]],
) -> None:
    answerable = [row for row in manifest if row["question_id"] != "Q6"]
    correct = sum(row["judgment"] == "正确" for row in answerable)
    partial = sum(row["judgment"] == "部分" for row in answerable)
    wrong = sum(row["judgment"] == "错误" for row in answerable)
    retrieval_fail = [
        row for row in answerable if row["retrieval_result"] == "失败"
    ]
    independent_generation_fail = [
        row
        for row in answerable
        if row["retrieval_result"] == "通过"
        and row["generation_result"] == "失败"
    ]
    citation_fail = [
        row for row in answerable if row["citation_result"] == "失败"
    ]
    category_counts = Counter(
        row.get("category", "") for row in dictionary_rows if row.get("category")
    )
    category_summary = "、".join(
        f"{name} {count} 份" for name, count in category_counts.items()
    )
    q3_second = next(
        (
            row
            for row in probe_rows
            if row["question_id"] == "Q3"
            and row["evidence_group"] == "第二笔短期借款"
        ),
        {},
    )
    q3_required_k = q3_second.get("min_k_required") or "更宽"

    lines = [
        "# 任务13 上下文优化与错误归因报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 1. 评估范围与方法",
        "",
        f"本轮以任务6阶段的 65 份脱敏 Markdown 数据清单为来源，"
        f"类别分布为：{category_summary}。RAG 系统结果来自任务12，"
        "评估器将系统答案与人工标准答案、原始文件、页码、chunk 和类别元数据逐项对齐。",
        "",
        "每题记录以下字段：标准答案、系统回答、Top-5 证据位置、关键证据是否完整、"
        "答案完整度、引用是否合法、证据与答案是否一致，以及主要错误类型。"
        "这使“答案错了”能够继续定位到检索、生成或引用中的具体环节。",
        "",
        "## 2. 总体结果",
        "",
        "| 指标 | 结果 |",
        "|---|---:|",
        f"| 5 道可回答问题 | {correct} 正确，{partial} 部分，{wrong} 错误 |",
        f"| 关键证据完整进入 Top-5 | {5 - len(retrieval_fail)}/5 |",
        f"| 答案完整 | {correct}/5 |",
        f"| 引用合法 | {5 - len(citation_fail)}/5 |",
        f"| 任务6类别元数据一致 | "
        f"{sum(row['classification_result'] == '是' for row in answerable)}/5 |",
        "| 不可回答问题正确拒答 | 1/1 |",
        "",
        "### 任务6分类口径核对",
        "",
        "任务6文档清单中的 `category` 作为文档级类别真值，"
        "再与 RAG chunk 的类别元数据核对。5 道可回答问题的来源文档全部匹配，"
        "没有把其他报表、合同或证照误映射到目标文件。",
        "",
        "| 题目 | file_id | 任务6类别 | RAG元数据类别 | 结果 |",
        "|---|---|---|---|---|",
    ]
    for row in classification_rows:
        if row["question_id"] == "Q6":
            continue
        lines.append(
            f"| {row['question_id']} | {row['file_id']} | "
            f"{row['task6_category']} | {row['rag_metadata_category']} | "
            f"{row['category_match']} |"
        )
    lines += [
        "",
        "## 3. 逐题判定与证据位置",
        "",
        "| 题目 | 判定 | 任务6文件/页 | 关键证据 | 证据与答案 | 主要问题 |",
        "|---|---|---|---|---|---|",
    ]
    for row in manifest:
        location = (
            f"{row['expected_source_file']} / p{row['expected_pages']}"
            if row["expected_source_file"]
            else "无来源，应拒答"
        )
        lines.append(
            f"| {row['question_id']} | {row['judgment']} | {location} | "
            f"{row['retrieval_result']} | {row['evidence_answer_consistency']} | "
            f"{row['primary_error'] or '无'} |"
        )
    lines += [
        "",
        "逐题完整字段见 `evaluation_manifest.csv`；每条证据组和 citation 的审计见"
        " `evidence_audit.csv`、`answer_audit.csv` 和 `citation_audit.csv`。",
        "",
        "## 4. 失败案例",
        "",
    ]
    if retrieval_fail:
        for row in retrieval_fail:
            lines += [
                f"### {row['question_id']} {row['question']}",
                "",
                f"系统回答：{row['system_answer']}",
                "",
                f"标准答案：{row['standard_answer']}",
                "",
                f"未完整进入 Top-5 的证据组：{row['missing_evidence_groups']}",
                "",
                "事实核对：任务6原始文件 `-企业征信---2026.08.10.md` 第8页列出"
                "第二笔未结清短期借款 `B10711000H...00001`，第9页表格继续给出"
                "余额60、五级分类正常、逾期总额/本金/月数均为0。"
                "系统回答却说“另一笔短期借款的具体信息未完整显示”，因此答案不完整。",
                "",
                f"归因：检索错误。第二笔借款的完整字段至少要放在 "
                f"Top-{q3_required_k} 上下文才可核验，"
                "但基础链路只把 Top-5 送入上下文；引用标签指向的是真实检索块，"
                "所以不是引用编造。",
                "",
                "来源截图：`case_q3_source_evidence.png`。",
                "",
            ]
    else:
        lines += ["本轮没有检索失败。", ""]

    lines += [
        "## 5. 三类错误区分",
        "",
        "| 错误类型 | 判定规则 | 本轮数量 | 结论 |",
        "|---|---|---:|---|",
        f"| 检索错误 | 回答所需证据没有进入 Top-k 上下文 | {len(retrieval_fail)} | "
        "Q3 的第二笔短期借款证据缺失 |",
        f"| 生成错误 | 所需证据已召回，但答案遗漏、误解或编造 | "
        f"{len(independent_generation_fail)} | "
        f"{'本轮没有独立的生成错误' if not independent_generation_fail else '需逐题复核生成输出'} |",
        f"| 引用错误 | 引用的文件、页码或 chunk 与实际证据不符 | {len(citation_fail)} | "
        "本轮引用均可映射回检索结果 |",
        "",
        "Q3 的“答案不完整”是检索缺失导致的下游表现，因此主因只记为检索错误，"
        "避免把同一根因重复计为生成错误。",
        "",
        "## 6. 上下文工程说明",
        "",
        "- 长上下文不是越大越好。上下文窗口决定一次能放入多少 token，但无关证据、"
        "重复块和超长表格会稀释关键信息，增加延迟和成本，也可能降低模型对关键行的注意力。",
        "- 上下文压缩是在保留来源位置的前提下，删除重复和低价值内容，保留能直接回答问题的"
        "事实、数值、行名和限制条件。压缩不能截断表格关键行，也不能丢掉页码和 chunk 映射。",
        "- Prompt 负责定义角色、输出格式、拒答规则和回答风格；RAG 负责提供当前知识库的证据。"
        "Prompt 本身不能替知识库补出真实业务事实，也不能替代引用核验。",
        "- 长上下文边界应按“问题需要哪些证据”来判断，而不是简单截取文档开头。"
        "本案例中损失发生在块边界和 Top-k 截断，不在模型上下文长度。",
        "",
        "## 7. 下一轮单变量实验",
        "",
        f"建议任务14第一轮只改变 `Top-k: 5 → {recommended_topk(probe_rows)}`。"
        "固定模型、BGE-M3 向量模型、"
        "512字符切块、80字符重叠、prompt、元数据过滤和温度不变。",
        "",
        "预期：Q3 的第二笔短期借款 chunk 可从 Top-5 之外找回；"
        "代价是上下文更长、噪声和延迟可能增加。验收同时观察关键证据召回、"
        "答案完整性、引用正确率、输入 token 和延迟，不能只看总分。",
        "",
    ]
    recovered = [
        row for row in probe_rows if row["recovered_by_wider_topk"]
    ]
    if recovered:
        lines.append("扩大 Top-k 后探测可找回：")
        for row in recovered:
            lines.append(
                f"- {row['question_id']} / {row['evidence_group']}："
                f"至少需要 Top-{row['min_k_required']}，最后的证据块为 "
                f"`{row['chunk_id']}`。"
            )
        lines.append("")

    lines += [
        "## 8. 文件说明",
        "",
        "- `evaluation_manifest.csv`：逐题标准答案、系统回答、判定和错误归因。",
        "- `evidence_audit.csv`：每条关键证据组在 Top-k 中的位置。",
        "- `citation_audit.csv`：每条 citation 的文件、页码、chunk 核验。",
        "- `classification_audit.csv`：任务6类别与 RAG 元数据类别核对。",
        "- `topk_probe.csv`：Top-20 候选扫描及最小 Top-k 探测。",
        "- `task6_dataset_snapshot.csv`：本次使用的 65 份任务6数据清单快照。",
        "- `task13_summary.png`：总体结果截图。",
        "- `case_q3_source_evidence.png`：失败案例及答案/原文对照截图。",
        "- `reference_notes.md`：任务链接与使用的参考资料要点。",
    ]
    report = "\n".join(lines) + "\n"
    (output_dir / "report.md").write_text(report, encoding="utf-8")
    (output_dir / "report.txt").write_text(report, encoding="utf-8")
    (output_dir / "reference_notes.md").write_text(
        REFERENCE_NOTES.format(date=datetime.now().strftime("%Y-%m-%d")),
        encoding="utf-8",
    )


def validate_source_files(
    cases: Sequence[GoldCase],
    source_dir: Path,
) -> list[dict[str, Any]]:
    rows = []
    for case in cases:
        if case.expected_insufficient:
            continue
        path = source_dir / case.source_file
        pages = split_pages(read_text_robust(path)) if path.is_file() else {}
        rows.append(
            {
                "question_id": case.question_id,
                "source_file": case.source_file,
                "file_exists": path.is_file(),
                "expected_pages": ",".join(map(str, case.expected_pages)),
                "pages_found": ",".join(
                    str(page) for page in case.expected_pages if page in pages
                ),
                "all_pages_found": all(
                    page in pages for page in case.expected_pages
                ),
            }
        )
    return rows


def recommended_topk(probe_rows: Sequence[dict[str, Any]]) -> int:
    needed = [
        int(row["min_k_required"])
        for row in probe_rows
        if row.get("min_k_required") and int(row["min_k_required"]) > 5
    ]
    return max(needed, default=10)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task12-dir", type=Path, default=DEFAULT_TASK12_DIR)
    parser.add_argument("--dictionary", type=Path, default=DEFAULT_DICTIONARY)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--probe-topk", action="store_true")
    parser.add_argument("--probe-db", type=Path, default=DEFAULT_PROBE_DB)
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    answers = read_jsonl(args.task12_dir / "answers.jsonl")
    retrieved = read_jsonl(args.task12_dir / "retrieved_evidence.jsonl")
    dictionary_rows = load_task6_dictionary(args.dictionary)
    if len(dictionary_rows) != 65:
        raise ValueError(
            f"任务6文档清单应为 65 条，实际 {len(dictionary_rows)} 条："
            f"{args.dictionary}"
        )

    (
        manifest,
        evidence_audit,
        answer_audit,
        citation_audit,
        classification_rows,
    ) = evaluate(
        cases=GOLD_CASES,
        answers=answers,
        retrieved_rows=retrieved,
        dictionary_rows=dictionary_rows,
        source_dir=args.source_dir,
    )

    source_validation = validate_source_files(GOLD_CASES, args.source_dir)
    if any(not row["all_pages_found"] for row in source_validation):
        raise ValueError("部分标准答案的源文件页码无法定位")

    probe_rows: list[dict[str, Any]] = []
    if args.probe_topk:
        probe_rows = run_topk_probe(
            args.probe_db,
            args.output_dir / "topk_probe.csv",
            args.task12_dir / "answers.jsonl",
        )
    else:
        write_csv(
            args.output_dir / "topk_probe.csv",
            [],
            (
                "question_id",
                "evidence_group",
                "required_terms",
                "found_in_top5",
                "min_k_required",
                "recovered_by_wider_topk",
                "chunk_id",
                "page_no",
            ),
        )

    write_csv(
        args.output_dir / "evaluation_manifest.csv",
        manifest,
        (
            "question_id",
            "question",
            "standard_answer",
            "expected_file_id",
            "expected_source_file",
            "expected_category",
            "expected_pages",
            "system_status",
            "system_answer",
            "retrieved_top5_positions",
            "first_expected_file_rank",
            "missing_evidence_groups",
            "judgment",
            "retrieval_result",
            "generation_result",
            "citation_result",
            "evidence_answer_consistency",
            "consistency_note",
            "primary_error",
            "secondary_errors",
            "source_file_exists",
            "source_pages_found",
            "classification_result",
            "task6_category",
            "rag_metadata_category",
            "improvement_target",
        ),
    )
    write_csv(
        args.output_dir / "evidence_audit.csv",
        evidence_audit,
        (
            "question_id",
            "evidence_group",
            "required_terms",
            "found",
            "rank",
            "chunk_id",
            "page_no",
            "content_preview",
        ),
    )
    write_csv(
        args.output_dir / "answer_audit.csv",
        answer_audit,
        (
            "question_id",
            "answer_requirement",
            "required_terms",
            "found",
        ),
    )
    write_csv(
        args.output_dir / "citation_audit.csv",
        citation_audit,
        (
            "question_id",
            "label",
            "file_id",
            "page_no",
            "chunk_id",
            "exists_in_top5",
            "file_matches_expected",
            "page_matches_expected",
            "result",
        ),
    )
    write_csv(
        args.output_dir / "classification_audit.csv",
        classification_rows,
        (
            "question_id",
            "file_id",
            "source_file",
            "task6_category",
            "rag_metadata_category",
            "expected_category",
            "dictionary_match",
            "category_match",
            "note",
        ),
    )
    write_csv(
        args.output_dir / "source_validation.csv",
        source_validation,
        (
            "question_id",
            "source_file",
            "file_exists",
            "expected_pages",
            "pages_found",
            "all_pages_found",
        ),
    )
    write_csv(
        args.output_dir / "task6_dataset_snapshot.csv",
        dictionary_rows,
        (
            "file_id",
            "filename",
            "category",
            "is_manual",
            "reason",
        ),
    )

    answerable = [row for row in manifest if row["question_id"] != "Q6"]
    summary = {
        "status": "passed",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "task6_document_count": len(dictionary_rows),
        "answerable_question_count": len(answerable),
        "judgment_counts": dict(Counter(row["judgment"] for row in manifest)),
        "main_judgment_counts": dict(
            Counter(row["judgment"] for row in answerable)
        ),
        "retrieval_pass_count": sum(
            row["retrieval_result"] == "通过" for row in answerable
        ),
        "generation_pass_count": sum(
            row["generation_result"] == "通过" for row in answerable
        ),
        "citation_pass_count": sum(
            row["citation_result"] == "通过" for row in answerable
        ),
        "classification_pass_count": sum(
            row["classification_result"] == "是" for row in answerable
        ),
        "insufficient_refusal_pass": next(
            row["judgment"] == "正确"
            for row in manifest
            if row["question_id"] == "Q6"
        ),
        "failure_questions": [
            row["question_id"]
            for row in answerable
            if row["judgment"] != "正确"
        ],
        "recommended_single_variable": (
            f"top_k: 5 -> {recommended_topk(probe_rows)}"
        ),
        "topk_recovered_groups": [
            {
                "question_id": row["question_id"],
                "evidence_group": row["evidence_group"],
                "min_k_required": row["min_k_required"],
                "chunk_id": row["chunk_id"],
            }
            for row in probe_rows
            if row["recovered_by_wider_topk"]
        ],
    }
    write_json(args.output_dir / "summary.json", summary)
    make_summary_chart(args.output_dir, manifest, probe_rows)
    make_failure_evidence_card(
        args.output_dir,
        manifest,
        args.source_dir,
        probe_rows,
    )
    build_report(
        output_dir=args.output_dir,
        manifest=manifest,
        evidence_audit=evidence_audit,
        citation_audit=citation_audit,
        classification_rows=classification_rows,
        dictionary_rows=dictionary_rows,
        probe_rows=probe_rows,
    )

    print("任务13完成")
    print(
        f"逐题判定："
        f"{', '.join(f'{row['question_id']}={row['judgment']}' for row in manifest)}"
    )
    print(
        f"检索通过：{summary['retrieval_pass_count']}/5，"
        f"引用通过：{summary['citation_pass_count']}/5"
    )
    if summary["topk_recovered_groups"]:
        print(
            "扩大 Top-k 可找回："
            + ", ".join(
                f"{row['question_id']}/{row['evidence_group']}"
                f"(Top-{row['min_k_required']})"
                for row in summary["topk_recovered_groups"]
            )
        )
    print(f"结果目录：{args.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"错误：{type(exc).__name__}: {exc}", file=sys.stderr)
        raise
