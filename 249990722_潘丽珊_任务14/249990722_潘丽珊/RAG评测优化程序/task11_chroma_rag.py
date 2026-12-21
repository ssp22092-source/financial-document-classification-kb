"""Task 11: persist task-10 vectors in Chroma and run retrieval.

Usage:
  python task11_chroma_rag.py --mode build --reset
  python task11_chroma_rag.py --mode query

The build and query modes should be run as separate processes so the query run
proves that Chroma restores the collection from local disk.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import shutil
import sys
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from task10_chunk_embedding import (  # noqa: E402
    LocalBGEM3Backend,
    clean_markdown,
    read_text_robust,
    split_pages,
)

DEFAULT_TASK10_DIR = SCRIPT_DIR / "task10_run"
DEFAULT_OUTPUT_DIR = SCRIPT_DIR / "task11_run"
DEFAULT_SOURCE_DIR = Path(os.environ.get("TASK14_SOURCE_DIR", str(Path(__file__).resolve().parent.parent / "任务6数据集" / "data_md_desensitized")))
DEFAULT_MODEL_DIR = Path(os.environ.get("TASK14_MODEL_DIR", r"E://financial_document_project//models//bge-m3"))
COLLECTION_NAME = "financial_docs_bge_m3"
EXPECTED_DIMENSION = 1024


@dataclass
class QuerySpec:
    query_id: str
    query: str
    where: dict[str, Any]
    expected_sources: list[str]
    expected_page_no: int | None
    expected_keywords: list[str]


QUERIES = [
    QuerySpec(
        "Q1",
        "2024年12月资产负债表的期末余额和年初余额",
        {},
        ["2024年12月-财务报表.md", "662024年度审计报告.md"],
        None,
        ["资产负债表", "年末余额", "年初余额"],
    ),
    QuerySpec(
        "Q2",
        "房屋租赁合同中的出租方、承租方和租赁期限",
        {"category": "合同协议类"},
        ["房屋租赁合同1.md", "房屋租赁合同2.md"],
        1,
        ["出租方", "承租方", "租赁期限"],
    ),
    QuerySpec(
        "Q3",
        "企业信用报告中的未结清信贷和信贷记录",
        {"file_id": "F001"},
        ["-企业征信---2026.08.10.md"],
        None,
        ["未结清信贷", "信贷记录"],
    ),
    QuerySpec(
        "Q4",
        "审计意见中，我们认为后附财务报表在所有重大方面按照企业会计准则规定编制",
        {"category": "财务票据类"},
        ["662024年度审计报告.md"],
        None,
        ["审计意见", "我们认为", "企业会计准则"],
    ),
    QuerySpec(
        "Q5",
        "营业执照的统一社会信用代码、经营范围和法定代表人",
        {"page_no": 1},
        ["1、证件.md", "mmexport1790147005955.md"],
        1,
        ["统一社会信用代码", "经营范围", "法定代表人"],
    ),
]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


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


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def get_client(db_path: Path):
    import chromadb
    from chromadb.config import Settings

    db_path.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(
        path=str(db_path),
        settings=Settings(anonymized_telemetry=False),
    )


def load_task10_data(task10_dir: Path) -> tuple[list[dict[str, Any]], np.ndarray, dict[str, Any]]:
    chunks_path = task10_dir / "chunks.jsonl"
    vectors_path = task10_dir / "vectors.npy"
    manifest_path = task10_dir / "embedding_manifest.json"
    validation_path = task10_dir / "validation_report.json"
    for path in (chunks_path, vectors_path, manifest_path, validation_path):
        if not path.is_file():
            raise FileNotFoundError(f"任务10文件不存在：{path}")

    chunks = read_jsonl(chunks_path)
    vectors = np.load(vectors_path)
    manifest = read_json(manifest_path)
    validation = read_json(validation_path)
    if len(chunks) != len(vectors):
        raise ValueError(f"chunk 数 {len(chunks)} 与向量数 {len(vectors)} 不一致")
    if vectors.ndim != 2 or vectors.shape[1] != EXPECTED_DIMENSION:
        raise ValueError(f"向量维度异常：{vectors.shape}")
    if validation.get("status") != "passed":
        raise ValueError("任务10向量校验未通过")
    return chunks, vectors.astype(np.float32), manifest


def build_database(
    *,
    task10_dir: Path,
    output_dir: Path,
    reset: bool,
) -> None:
    chunks, vectors, manifest = load_task10_data(task10_dir)
    db_path = output_dir / "chroma_db"
    if reset and db_path.exists():
        shutil.rmtree(db_path)
        print(f"已清理旧数据库目录：{db_path}")
    client = get_client(db_path)

    if reset:
        try:
            client.delete_collection(COLLECTION_NAME)
            print(f"已删除旧 collection：{COLLECTION_NAME}")
        except Exception:
            pass

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={
            "hnsw:space": "cosine",
            "model": "BGE-M3",
            "dimension": EXPECTED_DIMENSION,
            "task": "task11",
        },
        embedding_function=None,
    )

    existing_count = collection.count()
    if existing_count and not reset:
        raise RuntimeError(
            f"collection 已有 {existing_count} 条记录；重建请加 --reset"
        )

    ids = [str(chunk["chunk_id"]) for chunk in chunks]
    documents = [str(chunk["content"]) for chunk in chunks]
    metadatas = []
    for chunk in chunks:
        metadatas.append(
            {
                "chunk_id": str(chunk["chunk_id"]),
                "file_id": str(chunk["file_id"]),
                "page_no": int(chunk["page_no"]),
                "page_total": int(chunk.get("page_total", chunk["page_no"])),
                "category": str(chunk["category"]),
                "source_file": str(chunk["source_file"]),
                "chunk_index_in_page": int(chunk.get("chunk_index_in_page", 0)),
                "vector_index": int(chunk.get("vector_index", 0)),
                "char_count": int(chunk.get("char_count", len(chunk["content"]))),
            }
        )

    started = time.perf_counter()
    batch_size = 256
    for start in range(0, len(chunks), batch_size):
        end = min(start + batch_size, len(chunks))
        collection.add(
            ids=ids[start:end],
            embeddings=vectors[start:end].tolist(),
            documents=documents[start:end],
            metadatas=metadatas[start:end],
        )
        print(f"  写入 {end}/{len(chunks)}")
    elapsed = time.perf_counter() - started

    count = collection.count()
    if count != len(chunks):
        raise ValueError(f"Chroma 写入数量 {count} 与 chunk 数 {len(chunks)} 不一致")
    sample = collection.get(
        ids=[ids[0], ids[-1]],
        include=["documents", "metadatas"],
    )
    if len(sample.get("ids", [])) != 2:
        raise ValueError("Chroma 抽样读取失败")

    validation = {
        "status": "passed",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "pid": os.getpid(),
        "collection_name": COLLECTION_NAME,
        "db_path": str(db_path.resolve()),
        "collection_count": count,
        "task10_chunk_count": len(chunks),
        "vector_dimension": int(vectors.shape[1]),
        "vector_dtype": str(vectors.dtype),
        "distance_space": "cosine",
        "write_batches": math.ceil(len(chunks) / batch_size),
        "write_seconds": round(elapsed, 3),
        "sample_ids": sample.get("ids", []),
        "task10_manifest": manifest,
        "input_hashes": {
            "chunks_jsonl_sha256": sha256_file(task10_dir / "chunks.jsonl"),
            "vectors_npy_sha256": sha256_file(task10_dir / "vectors.npy"),
        },
    }
    write_json(output_dir / "build_validation.json", validation)
    write_json(output_dir / "source_manifest.json", validation["input_hashes"])
    print(f"Chroma 建库完成：{count} 条，耗时 {elapsed:.3f}s")


def normalize_rows(matrix: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return (matrix / np.where(norms == 0, 1.0, norms)).astype(np.float32)


def embed_queries(
    queries: Sequence[QuerySpec],
    *,
    model_dir: Path,
    device: str,
) -> np.ndarray:
    backend = LocalBGEM3Backend(
        model_path=model_dir,
        device=device,
        max_length=1024,
    )
    vectors = backend.embed(
        [query.query for query in queries],
        batch_size=5,
        progress=False,
    )
    return normalize_rows(vectors)


def query_chroma(
    collection,
    *,
    spec: QuerySpec,
    query_vector: np.ndarray,
    n_results: int,
) -> list[dict[str, Any]]:
    kwargs: dict[str, Any] = {
        "query_embeddings": [query_vector.tolist()],
        "n_results": n_results,
        "include": ["documents", "metadatas", "distances"],
    }
    if spec.where:
        kwargs["where"] = spec.where
    result = collection.query(**kwargs)
    ids = result.get("ids", [[]])[0]
    documents = result.get("documents", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    rows: list[dict[str, Any]] = []
    for rank, (chunk_id, content, metadata, distance) in enumerate(
        zip(ids, documents, metadatas, distances),
        start=1,
    ):
        similarity = 1.0 - float(distance)
        rows.append(
            {
                "query_id": spec.query_id,
                "query": spec.query,
                "filter": json.dumps(spec.where, ensure_ascii=False),
                "rank": rank,
                "chunk_id": str(chunk_id),
                "file_id": str(metadata["file_id"]),
                "page_no": int(metadata["page_no"]),
                "category": str(metadata["category"]),
                "source_file": str(metadata["source_file"]),
                "distance": round(float(distance), 6),
                "similarity": round(similarity, 6),
                "content": str(content),
                "content_preview": str(content)[:260].replace("\n", " "),
            }
        )
    return rows


def source_page_text(source_dir: Path, source_file: str, page_no: int) -> str:
    path = source_dir / source_file
    if not path.is_file():
        return ""
    raw = read_text_robust(path)
    pages = split_pages(raw)
    for current_page, _total, page_text in pages:
        if current_page == page_no:
            return clean_markdown(page_text)
    if page_no == 1:
        return clean_markdown(raw)
    return ""


def evidence_excerpt(content: str, keywords: Sequence[str]) -> str:
    for keyword in keywords:
        position = content.find(keyword)
        if position >= 0:
            start = max(0, position - 90)
            end = min(len(content), position + 190)
            return " ".join(content[start:end].split())
    return " ".join(content[:260].split())


def evaluate_evidence(
    row: dict[str, Any],
    spec: QuerySpec,
    source_dir: Path,
) -> dict[str, Any]:
    content = row["content"]
    source_text = source_page_text(
        source_dir,
        row["source_file"],
        row["page_no"],
    )
    source_ok = row["source_file"] in spec.expected_sources
    page_ok = (
        spec.expected_page_no is None
        or int(row["page_no"]) == int(spec.expected_page_no)
    )
    chunk_hits = [keyword for keyword in spec.expected_keywords if keyword in content]
    source_hits = [keyword for keyword in spec.expected_keywords if keyword in source_text]
    source_has_all_evidence = all(
        keyword in source_text for keyword in spec.expected_keywords
    )
    relevant = (
        source_ok
        and page_ok
        and source_has_all_evidence
        and bool(chunk_hits)
    )

    if relevant:
        reason = "来源文件、页码和原始正文证据均匹配"
    elif not source_ok:
        reason = "结果来源文件不是该问题的预期文档"
    elif not page_ok:
        reason = "结果页码与原件的证据页不一致"
    elif not source_has_all_evidence:
        reason = "原始正文没有同时包含问题所需的全部关键证据"
    elif not chunk_hits:
        reason = "命中 chunk 没有包含问题所需的关键证据"
    else:
        reason = "其他证据不一致"

    return {
        **row,
        "expected_sources": " | ".join(spec.expected_sources),
        "expected_page_no": spec.expected_page_no if spec.expected_page_no is not None else "",
        "source_file_exists": bool(source_text),
        "source_file_match": source_ok,
        "page_match": page_ok,
        "chunk_keyword_hits": " | ".join(chunk_hits),
        "source_keyword_hits": " | ".join(source_hits),
        "relevant": "相关" if relevant else "不相关",
        "relevance_reason": reason,
        "evidence_excerpt": evidence_excerpt(source_text or content, spec.expected_keywords),
    }


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for sequence in re.findall(r"[\u4e00-\u9fff]+|[a-zA-Z0-9_]+", text.lower()):
        if re.fullmatch(r"[\u4e00-\u9fff]+", sequence):
            if len(sequence) == 1:
                tokens.append(sequence)
            else:
                tokens.extend(sequence[index : index + 2] for index in range(len(sequence) - 1))
                if len(sequence) >= 4:
                    tokens.extend(
                        sequence[index : index + 3]
                        for index in range(len(sequence) - 2)
                    )
        else:
            tokens.append(sequence)
    return tokens


def metadata_matches(chunk: dict[str, Any], where: dict[str, Any]) -> bool:
    for key, value in where.items():
        if chunk.get(key) != value:
            return False
    return True


def bm25_rank(
    *,
    query: str,
    chunks: Sequence[dict[str, Any]],
    where: dict[str, Any],
    limit: int = 20,
) -> list[tuple[dict[str, Any], float]]:
    candidates = [chunk for chunk in chunks if metadata_matches(chunk, where)]
    corpus_tokens = [tokenize(str(chunk["content"])) for chunk in candidates]
    query_tokens = tokenize(query)
    if not candidates or not query_tokens:
        return []

    doc_freq = Counter(token for tokens in corpus_tokens for token in set(tokens))
    average_length = sum(len(tokens) for tokens in corpus_tokens) / len(corpus_tokens)
    k1 = 1.5
    b = 0.75
    scored: list[tuple[dict[str, Any], float]] = []
    for chunk, tokens in zip(candidates, corpus_tokens):
        frequencies = Counter(tokens)
        length_norm = 1 - b + b * (len(tokens) / max(average_length, 1))
        score = 0.0
        for term in query_tokens:
            frequency = frequencies.get(term, 0)
            if not frequency:
                continue
            doc_count = doc_freq.get(term, 0)
            idf = math.log(1 + (len(candidates) - doc_count + 0.5) / (doc_count + 0.5))
            score += idf * (
                frequency * (k1 + 1)
                / (frequency + k1 * length_norm)
            )
        if score > 0:
            scored.append((chunk, score))
    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[:limit]


def rrf_fusion(
    *,
    spec: QuerySpec,
    collection,
    query_vector: np.ndarray,
    chunks: Sequence[dict[str, Any]],
    source_dir: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    vector_rows = query_chroma(
        collection,
        spec=spec,
        query_vector=query_vector,
        n_results=20,
    )
    lexical = bm25_rank(
        query=spec.query,
        chunks=chunks,
        where=spec.where,
        limit=20,
    )
    vector_rank = {
        row["chunk_id"]: index
        for index, row in enumerate(vector_rows, start=1)
    }
    lexical_rank = {
        str(chunk["chunk_id"]): index
        for index, (chunk, _score) in enumerate(lexical, start=1)
    }
    chunk_by_id = {str(chunk["chunk_id"]): chunk for chunk in chunks}

    fused_rows: list[dict[str, Any]] = []
    for chunk_id in set(vector_rank) | set(lexical_rank):
        chunk = chunk_by_id[chunk_id]
        score = 0.0
        if chunk_id in vector_rank:
            score += 1.0 / (60 + vector_rank[chunk_id])
        if chunk_id in lexical_rank:
            score += 1.0 / (60 + lexical_rank[chunk_id])
        fused_rows.append(
            {
                "query_id": spec.query_id,
                "query": spec.query,
                "filter": json.dumps(spec.where, ensure_ascii=False),
                "chunk_id": chunk_id,
                "file_id": str(chunk["file_id"]),
                "page_no": int(chunk["page_no"]),
                "category": str(chunk["category"]),
                "source_file": str(chunk["source_file"]),
                "content": str(chunk["content"]),
                "rrf_score": score,
                "vector_rank": vector_rank.get(chunk_id, ""),
                "bm25_rank": lexical_rank.get(chunk_id, ""),
            }
        )
    fused_rows.sort(key=lambda row: row["rrf_score"], reverse=True)

    comparison: list[dict[str, Any]] = []
    for method, rows in (
        ("vector_only", vector_rows[:5]),
        ("hybrid_rrf", fused_rows[:5]),
    ):
        for rank, row in enumerate(rows, start=1):
            checked = evaluate_evidence(
                {
                    **row,
                    "distance": row.get("distance", ""),
                    "similarity": row.get("similarity", ""),
                    "content_preview": row["content"][:260].replace("\n", " "),
                },
                spec,
                source_dir,
            )
            comparison.append(
                {
                    "query_id": spec.query_id,
                    "query": spec.query,
                    "method": method,
                    "rank": rank,
                    "chunk_id": row["chunk_id"],
                    "file_id": row["file_id"],
                    "page_no": row["page_no"],
                    "category": row["category"],
                    "source_file": row["source_file"],
                    "score": row.get("similarity", row.get("rrf_score")),
                    "vector_rank": row.get("vector_rank", ""),
                    "bm25_rank": row.get("bm25_rank", ""),
                    "relevant": checked["relevant"],
                    "relevance_reason": checked["relevance_reason"],
                }
            )
    return fused_rows, comparison


def make_summary_chart(
    output_dir: Path,
    *,
    collection_count: int,
    evidence_rows: Sequence[dict[str, Any]],
    reload_info: dict[str, Any],
) -> Path | None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return None

    font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
    bold_path = Path(r"C:\Windows\Fonts\msyhbd.ttc")
    regular = ImageFont.truetype(str(font_path), 25)
    small = ImageFont.truetype(str(font_path), 20)
    title_font = ImageFont.truetype(str(bold_path), 45)
    heading_font = ImageFont.truetype(str(bold_path), 28)

    image = Image.new("RGB", (2200, 1250), "white")
    draw = ImageDraw.Draw(image)
    navy = (25, 55, 76)
    blue = (54, 106, 145)
    pale = (236, 244, 250)
    gray = (90, 104, 117)

    draw.text((90, 50), "任务11 Chroma 向量库与检索结果", font=title_font, fill=navy)
    metrics = [
        ("collection", COLLECTION_NAME),
        ("向量记录", str(collection_count)),
        ("向量维度", str(EXPECTED_DIMENSION)),
        ("重载验证", "通过" if reload_info.get("reloaded") else "失败"),
        ("查询数量", str(len(QUERIES))),
    ]
    y = 145
    for label, value in metrics:
        draw.text((95, y), f"{label}：{value}", font=regular, fill=gray)
        y += 48

    draw.rounded_rectangle(
        (80, 430, 2120, 1160),
        radius=24,
        fill=pale,
        outline=(198, 214, 228),
        width=3,
    )
    draw.text((120, 462), "5 个问题的 Top-1 证据核对", font=heading_font, fill=navy)
    header_y = 525
    draw.text((135, header_y), "问题与来源文件", font=small, fill=navy)
    draw.text((1530, header_y), "页码", font=small, fill=navy)
    draw.text((1670, header_y), "相似度", font=small, fill=navy)
    draw.text((1870, header_y), "核对", font=small, fill=navy)
    row_y = 585
    seen = set()
    for row in evidence_rows:
        if int(row["rank"]) != 1 or row["query_id"] in seen:
            continue
        seen.add(row["query_id"])
        query_text = row["query"][:40] + ("…" if len(row["query"]) > 40 else "")
        source_text = row["source_file"][:32] + ("…" if len(row["source_file"]) > 32 else "")
        draw.text((135, row_y), f"{row['query_id']}  {query_text}", font=small, fill=gray)
        draw.text((175, row_y + 36), f"来源：{source_text}", font=small, fill=gray)
        draw.text((1530, row_y), str(row["page_no"]), font=small, fill=gray)
        draw.text((1670, row_y), f"{float(row['similarity']):.4f}", font=small, fill=gray)
        draw.text(
            (1870, row_y),
            row["relevant"],
            font=small,
            fill=(30, 130, 90) if row["relevant"] == "相关" else (170, 65, 65),
        )
        row_y += 108

    path = output_dir / "task11_summary.png"
    image.save(path, quality=95)
    return path


def query_database(
    *,
    task10_dir: Path,
    output_dir: Path,
    source_dir: Path,
    model_dir: Path,
    device: str,
    top_k: int,
) -> None:
    chunks, _vectors, _manifest = load_task10_data(task10_dir)
    db_path = output_dir / "chroma_db"
    client = get_client(db_path)
    collection = client.get_collection(
        name=COLLECTION_NAME,
        embedding_function=None,
    )
    collection_count = collection.count()
    if collection_count != len(chunks):
        raise ValueError(
            f"重载 collection 数量 {collection_count} 与任务10 chunk 数 {len(chunks)} 不一致"
        )

    started_pid = os.getpid()
    query_vectors = embed_queries(
        QUERIES,
        model_dir=model_dir,
        device=device,
    )

    all_rows: list[dict[str, Any]] = []
    evidence_rows: list[dict[str, Any]] = []
    fused_rows_all: list[dict[str, Any]] = []
    comparison_rows: list[dict[str, Any]] = []

    for spec, vector in zip(QUERIES, query_vectors):
        rows = query_chroma(
            collection,
            spec=spec,
            query_vector=vector,
            n_results=top_k,
        )
        all_rows.extend(rows)
        for row in rows[:3]:
            evidence_rows.append(evaluate_evidence(row, spec, source_dir))
        fused_rows, comparison = rrf_fusion(
            spec=spec,
            collection=collection,
            query_vector=vector,
            chunks=chunks,
            source_dir=source_dir,
        )
        fused_rows_all.extend(fused_rows[:10])
        comparison_rows.extend(comparison)

    write_jsonl(output_dir / "query_results.jsonl", all_rows)
    write_csv(
        output_dir / "query_results.csv",
        all_rows,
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
            "content",
            "content_preview",
        ],
    )
    write_jsonl(output_dir / "evidence_check.jsonl", evidence_rows)
    write_csv(
        output_dir / "evidence_check.csv",
        evidence_rows,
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
            "similarity",
            "expected_sources",
            "expected_page_no",
            "source_file_exists",
            "source_file_match",
            "page_match",
            "chunk_keyword_hits",
            "source_keyword_hits",
            "relevant",
            "relevance_reason",
            "evidence_excerpt",
            "content_preview",
        ],
    )
    write_jsonl(output_dir / "rrf_ranked.jsonl", fused_rows_all)
    write_csv(
        output_dir / "rrf_comparison.csv",
        comparison_rows,
        [
            "query_id",
            "query",
            "method",
            "rank",
            "chunk_id",
            "file_id",
            "page_no",
            "category",
            "source_file",
            "score",
            "vector_rank",
            "bm25_rank",
            "relevant",
            "relevance_reason",
        ],
    )

    top1_rows = [row for row in evidence_rows if int(row["rank"]) == 1]
    relevant_top1 = sum(row["relevant"] == "相关" for row in top1_rows)
    reload_info = {
        "status": "passed",
        "pid": started_pid,
        "reloaded": True,
        "collection_name": COLLECTION_NAME,
        "db_path": str(db_path.resolve()),
        "collection_count": collection_count,
        "query_count": len(QUERIES),
        "top_k": top_k,
        "top1_relevant": relevant_top1,
        "top1_total": len(top1_rows),
        "queried_at": datetime.now().isoformat(timespec="seconds"),
    }
    write_json(output_dir / "reload_validation.json", reload_info)

    rrf_summary = []
    for spec in QUERIES:
        for method in ("vector_only", "hybrid_rrf"):
            hits = sum(
                row["relevant"] == "相关"
                for row in comparison_rows
                if row["query_id"] == spec.query_id and row["method"] == method
            )
            rrf_summary.append(
                {
                    "query_id": spec.query_id,
                    "method": method,
                    "relevant_in_top5": hits,
                    "total": 5,
                }
            )
    write_csv(
        output_dir / "rrf_summary.csv",
        rrf_summary,
        ["query_id", "method", "relevant_in_top5", "total"],
    )

    make_summary_chart(
        output_dir,
        collection_count=collection_count,
        evidence_rows=evidence_rows,
        reload_info=reload_info,
    )
    build_report(
        output_dir=output_dir,
        collection_count=collection_count,
        top_k=top_k,
        evidence_rows=evidence_rows,
        rrf_summary=rrf_summary,
    )
    print(
        f"检索完成：collection={collection_count}，"
        f"top1相关={relevant_top1}/{len(top1_rows)}"
    )
    print(f"结果目录：{output_dir.resolve()}")


def build_report(
    *,
    output_dir: Path,
    collection_count: int,
    top_k: int,
    evidence_rows: Sequence[dict[str, Any]],
    rrf_summary: Sequence[dict[str, Any]],
) -> None:
    top1 = [row for row in evidence_rows if int(row["rank"]) == 1]
    relevant_count = sum(row["relevant"] == "相关" for row in top1)
    vector_top5_relevant = sum(
        row["relevant_in_top5"]
        for row in rrf_summary
        if row["method"] == "vector_only"
    )
    hybrid_top5_relevant = sum(
        row["relevant_in_top5"]
        for row in rrf_summary
        if row["method"] == "hybrid_rrf"
    )
    lines = [
        "# 任务11 词向量库应用报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 1. Chroma 本地库",
        "",
        f"- Collection：`{COLLECTION_NAME}`",
        f"- 向量记录：{collection_count}",
        f"- 向量维度：{EXPECTED_DIMENSION}",
        "- 距离度量：cosine，查询结果中的 similarity = 1 - cosine distance。",
        "- 元数据字段与任务10一致：`chunk_id、file_id、page_no、category、source_file`。",
        "- 建库与查询使用两个独立进程，查询进程重新打开本地数据库后恢复集合并完成检索。",
        "",
        "## 2. 检索设置",
        "",
        f"- 每次返回 Top-{top_k} 个 chunk。",
        "- Q2 使用类别过滤，Q3 使用 file_id 过滤，Q5 使用 page_no=1 过滤。",
        "- 每条结果保留 chunk 正文、来源文件、页码、文件名、类别、距离和相似度。",
        "- 查询文本由与任务10相同的本地 BGE-M3 权重编码，使用 CLS 表示和 L2 归一化。",
        "",
        "## 3. 五个问题的 Top-1 证据",
        "",
        "| 问题 | 查询 | 来源 | 页码 | 相似度 | 核对 |",
        "|---|---|---|---:|---:|---|",
    ]
    for row in top1:
        lines.append(
            f"| {row['query_id']} | {row['query']} | {row['source_file']} | "
            f"{row['page_no']} | {float(row['similarity']):.4f} | {row['relevant']} |"
        )
    lines += [
        "",
        f"Top-1 相关结果：{relevant_count}/{len(top1)}。",
        "",
        "## 4. 证据核对说明",
        "",
        "逐个结果重新读取来源 Markdown，并检查来源文件、来源页码和关键词证据。"
        "不相关结果如果不是预期来源，或所在页码没有出现问题所需信息，则不能仅凭向量分数判定为正确。",
        "",
        "完整 Top-3 核对记录见 `evidence_check.csv`。",
        "",
        "## 5. RRF 混合检索对比",
        "",
        "| 查询 | 方法 | Top-5 相关数 |",
        "|---|---|---:|",
    ]
    for row in rrf_summary:
        lines.append(
            f"| {row['query_id']} | {row['method']} | "
            f"{row['relevant_in_top5']}/{row['total']} |"
        )
    lines += [
        "",
        "RRF 使用 `1/(60+rank)` 融合 Chroma 向量排名和 BM25 关键词排名。"
        "具体排名、两路名次和来源见 `rrf_comparison.csv`。",
        "",
        f"本次 5 个问题的向量检索 Top-1 共 {relevant_count}/5 通过证据核对。"
        f"Top-5 范围内，纯向量检索共得到 {vector_top5_relevant}/25 条证据相关结果，"
        f"RRF 混合检索得到 {hybrid_top5_relevant}/25 条。"
        "两者差异不大，混合检索仍需要针对查询意图、字段权重和重复文档继续调整，"
        "不能默认 RRF 一定优于纯向量检索。",
        "",
        "## 6. Top-k 的含义",
        "",
        "Top-k 表示按相似度返回前 k 个候选 chunk。k 越小，结果更集中但可能漏掉证据；"
        "k 越大，召回更充分，但无关文本和后续阅读成本增加。任务11 使用 Top-5，"
        "并通过来源、页码和关键词复核，避免把高相似度误当成正确答案。",
        "",
        "## 7. 检索进阶方法",
        "",
        "- FAISS 适合本地大规模向量索引，部署简单、速度高。",
        "- Chroma 集成元数据和持久化方便，适合课程项目和中小规模知识库。",
        "- Milvus、Qdrant 适合服务化、大规模并发和更复杂的过滤条件。",
        "- BM25 擅长关键词和编号匹配，可与向量召回结合。",
        "- RRF 不需要训练权重，按排名融合多路检索结果。",
        "- Rerank 对查询与候选文本做交叉编码，精度更高但计算更慢。",
        "- 元数据过滤可以先缩小文件、类别或页码范围，减少无关候选。",
        "",
        "## 8. 任务产物",
        "",
        "- `chroma_db/`：Chroma 持久化数据库。",
        "- `build_validation.json`：建库数量、维度和抽样验证。",
        "- `reload_validation.json`：独立进程重载和查询验证。",
        "- `query_results.csv/jsonl`：5 个问题的 Top-k 结果。",
        "- `evidence_check.csv/jsonl`：Top-3 原件证据核对。",
        "- `rrf_comparison.csv`：向量检索与 RRF 混合检索对比。",
        "- `task11_summary.png`：结果截图。",
    ]
    report = "\n".join(lines) + "\n"
    (output_dir / "report.md").write_text(report, encoding="utf-8")
    (output_dir / "report.txt").write_text(report, encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="任务11 Chroma 向量库应用")
    parser.add_argument("--mode", choices=["build", "query"], required=True)
    parser.add_argument("--task10-dir", type=Path, default=DEFAULT_TASK10_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR)
    parser.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--reset", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if args.mode == "build":
        build_database(
            task10_dir=args.task10_dir,
            output_dir=args.output_dir,
            reset=args.reset,
        )
    else:
        query_database(
            task10_dir=args.task10_dir,
            output_dir=args.output_dir,
            source_dir=args.source_dir,
            model_dir=args.model_dir,
            device=args.device,
            top_k=args.top_k,
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"\n错误：{type(exc).__name__}: {exc}", file=sys.stderr)
        raise
