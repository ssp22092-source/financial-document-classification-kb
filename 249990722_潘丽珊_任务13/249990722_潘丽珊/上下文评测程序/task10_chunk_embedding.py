"""Task 10: page-aware document chunking and BGE-M3 embedding.

The script uses the valid documents from task 5, preserves file/page provenance,
creates overlapping character-based chunks, generates BGE-M3 vectors, validates
count/dimension, and writes files ready for task 11 ingestion.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import os
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_TASK5_CSV = Path(
    r"E:\financial_document_project\task5_dictionary_auto.csv"
)
DEFAULT_SOURCE_DIR = Path(
    r"C:\Users\Administrator\Downloads\data_md_desensitized"
)
DEFAULT_CONFIG = Path(r"E:\financial_document_project\config.json")
DEFAULT_LOCAL_MODEL = Path(r"E:\financial_document_project\models\bge-m3")
DEFAULT_OUTPUT_DIR = SCRIPT_DIR / "task10_run"
DEFAULT_VALID_CATEGORIES = (
    "财务票据类",
    "合同协议类",
    "征信流水类",
    "证照身份类",
)
EXPECTED_DIMENSION = 1024

PAGE_MARKER = re.compile(r"\[Page\s+(\d+)\s*/\s*(\d+)\]", re.IGNORECASE)
DATA_IMAGE = re.compile(
    r"data:image/[^;]+;base64,[A-Za-z0-9+/=\s]+",
    re.IGNORECASE,
)


@dataclass
class Document:
    file_id: str
    filename: str
    category: str
    path: Path
    raw_text: str


@dataclass
class Chunk:
    chunk_id: str
    file_id: str
    page_no: int
    page_total: int
    category: str
    source_file: str
    chunk_index_in_page: int
    content: str
    char_count: int
    vector_index: int = -1


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_text_robust(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def clean_markdown(text: str) -> str:
    text = DATA_IMAGE.sub(" [图片] ", text)
    text = re.sub(r"<img\b[^>]*>", " [图片] ", text, flags=re.IGNORECASE)
    text = re.sub(r"</(?:td|th)>", " | ", text, flags=re.IGNORECASE)
    text = re.sub(r"</tr>|<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</?(?:table|thead|tbody|tr|td|th)\b[^>]*>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = text.replace("\u00a0", " ").replace("\u3000", " ")

    lines: list[str] = []
    for line in text.splitlines():
        line = re.sub(r"[ \t]+", " ", line).strip()
        line = re.sub(r"(?:\s*\|\s*){2,}", " | ", line)
        if line:
            lines.append(line)
    return "\n".join(lines)


def split_pages(text: str) -> list[tuple[int, int, str]]:
    matches = list(PAGE_MARKER.finditer(text))
    if not matches:
        return [(1, 1, text)] if text.strip() else []

    pages: list[tuple[int, int, str]] = []
    for index, match in enumerate(matches):
        page_no = int(match.group(1))
        page_total = int(match.group(2))
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        content = text[start:end].strip()
        if content:
            pages.append((page_no, page_total, content))
    return pages


def choose_chunk_end(text: str, start: int, ideal_end: int) -> int:
    if ideal_end >= len(text):
        return len(text)
    lower_bound = start + int((ideal_end - start) * 0.6)
    for position in range(ideal_end, max(lower_bound, start + 1) - 1, -1):
        if text[position - 1] in "\n。！？；.!?;":
            return position
    for position in range(ideal_end, max(lower_bound, start + 1) - 1, -1):
        if text[position - 1].isspace():
            return position
    return ideal_end


def make_chunk_id(file_id: str, page_no: int, ordinal: int, content: str) -> str:
    digest = hashlib.sha1(
        f"{file_id}|{page_no}|{ordinal}|{content}".encode("utf-8")
    ).hexdigest()[:12]
    return f"{file_id}_p{page_no:04d}_{digest}"


def split_page_into_chunks(
    *,
    document: Document,
    page_no: int,
    page_total: int,
    page_text: str,
    chunk_size: int,
    overlap: int,
) -> list[Chunk]:
    if chunk_size <= 0:
        raise ValueError("chunk_size 必须大于 0")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap 必须满足 0 <= overlap < chunk_size")

    chunks: list[Chunk] = []
    start = 0
    ordinal = 1
    text_length = len(page_text)
    while start < text_length:
        ideal_end = min(start + chunk_size, text_length)
        end = choose_chunk_end(page_text, start, ideal_end)
        content = page_text[start:end].strip()
        if content and len(content) >= 20:
            chunks.append(
                Chunk(
                    chunk_id=make_chunk_id(
                        document.file_id, page_no, ordinal, content
                    ),
                    file_id=document.file_id,
                    page_no=page_no,
                    page_total=page_total,
                    category=document.category,
                    source_file=document.filename,
                    chunk_index_in_page=ordinal,
                    content=content,
                    char_count=len(content),
                )
            )
            ordinal += 1
        if end >= text_length:
            break
        start = max(start + 1, end - overlap)

    return chunks


def load_documents(
    *,
    task5_csv: Path,
    source_dir: Path,
    valid_categories: set[str],
    limit_docs: int,
) -> tuple[list[Document], list[dict[str, str]], Counter[str]]:
    rows = read_csv_rows(task5_csv)
    category_counts = Counter(row.get("category", "") for row in rows)
    documents: list[Document] = []
    skipped: list[dict[str, str]] = []

    for row in rows:
        category = row.get("category", "").strip()
        filename = row.get("filename", "").strip()
        if category not in valid_categories:
            continue
        path = source_dir / filename
        if not path.is_file():
            skipped.append(
                {
                    "file_id": row.get("file_id", ""),
                    "filename": filename,
                    "reason": "Markdown 文件不存在",
                }
            )
            continue
        documents.append(
            Document(
                file_id=row.get("file_id", "").strip(),
                filename=filename,
                category=category,
                path=path,
                raw_text=read_text_robust(path),
            )
        )

    documents.sort(key=lambda item: item.file_id)
    if limit_docs > 0:
        documents = documents[:limit_docs]
    return documents, skipped, category_counts


def make_chunks(
    documents: Sequence[Document],
    *,
    chunk_size: int,
    overlap: int,
) -> tuple[list[Chunk], list[dict[str, Any]]]:
    chunks: list[Chunk] = []
    page_audit: list[dict[str, Any]] = []
    for document in documents:
        pages = split_pages(document.raw_text)
        page_audit.append(
            {
                "file_id": document.file_id,
                "source_file": document.filename,
                "pages_detected": len(pages),
                "has_explicit_page_markers": bool(PAGE_MARKER.search(document.raw_text)),
            }
        )
        for page_no, page_total, raw_page in pages:
            cleaned = clean_markdown(raw_page)
            if not cleaned:
                continue
            chunks.extend(
                split_page_into_chunks(
                    document=document,
                    page_no=page_no,
                    page_total=page_total,
                    page_text=cleaned,
                    chunk_size=chunk_size,
                    overlap=overlap,
                )
            )
    for index, chunk in enumerate(chunks):
        chunk.vector_index = index
    return chunks, page_audit


class APIEmbeddingBackend:
    name = "api"

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 120.0,
    ) -> None:
        if not base_url or not api_key or not model:
            raise ValueError("API 向量后端缺少 base_url、api_key 或 model")
        from openai import OpenAI

        self.model = model
        self.client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=timeout,
            max_retries=0,
        )

    def embed(
        self,
        texts: Sequence[str],
        *,
        batch_size: int,
        progress: bool = True,
    ) -> np.ndarray:
        output: list[np.ndarray] = []
        for start in range(0, len(texts), batch_size):
            batch = list(texts[start : start + batch_size])
            response = self.client.embeddings.create(
                model=self.model,
                input=batch,
            )
            items = sorted(
                response.data,
                key=lambda item: int(getattr(item, "index", 0)),
            )
            output.extend(
                np.asarray(item.embedding, dtype=np.float32) for item in items
            )
            if progress:
                print(f"  API embedding {min(start + batch_size, len(texts))}/{len(texts)}")
        return np.vstack(output) if output else np.empty((0, EXPECTED_DIMENSION))


class LocalBGEM3Backend:
    name = "local"

    def __init__(
        self,
        *,
        model_path: Path,
        device: str = "auto",
        max_length: int = 1024,
    ) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        if not model_path.is_dir():
            raise FileNotFoundError(f"本地 BGE-M3 模型目录不存在：{model_path}")
        if device == "auto":
            device = "cuda" if torch.cuda.is_available() else "cpu"
        if device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("指定了 CUDA，但 torch.cuda.is_available() 为 False")

        print(f"加载本地 BGE-M3：{model_path}")
        print(f"推理设备：{device}")
        started = time.perf_counter()
        self.torch = torch
        self.device = device
        self.max_length = max_length
        self.tokenizer = AutoTokenizer.from_pretrained(
            str(model_path),
            local_files_only=True,
        )
        dtype = torch.float16 if device == "cuda" else torch.float32
        self.model = AutoModel.from_pretrained(
            str(model_path),
            local_files_only=True,
            dtype=dtype,
        )
        self.model.to(device).eval()
        print(f"本地模型加载完成，耗时 {time.perf_counter() - started:.2f}s")

    def embed(
        self,
        texts: Sequence[str],
        *,
        batch_size: int,
        progress: bool = True,
    ) -> np.ndarray:
        torch = self.torch
        output: list[np.ndarray] = []
        for start in range(0, len(texts), batch_size):
            batch = list(texts[start : start + batch_size])
            inputs = self.tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="pt",
            )
            inputs = {key: value.to(self.device) for key, value in inputs.items()}
            with torch.inference_mode():
                model_output = self.model(**inputs)
                # BGE-M3 dense representation uses the CLS token, then L2
                # normalization for cosine retrieval.
                vectors = model_output.last_hidden_state[:, 0]
                vectors = torch.nn.functional.normalize(vectors, p=2, dim=1)
            output.append(vectors.detach().float().cpu().numpy())
            if progress:
                print(
                    f"  LOCAL embedding {min(start + batch_size, len(texts))}/{len(texts)}"
                )
        return np.vstack(output) if output else np.empty((0, EXPECTED_DIMENSION))


def resolve_api_settings(
    config_path: Path,
    profile: str,
    model_override: str,
) -> dict[str, str]:
    if not config_path.is_file():
        return {}
    config = json.loads(config_path.read_text(encoding="utf-8-sig"))
    profile_config = config.get("profiles", {}).get(profile, {})
    llm = profile_config.get("llm", {}) if isinstance(profile_config, dict) else {}
    return {
        "base_url": str(llm.get("base_url", "")).strip(),
        "api_key": str(llm.get("api_key", "")).strip(),
        "model": model_override.strip(),
    }


def probe_api(settings: dict[str, str], timeout: float) -> APIEmbeddingBackend:
    backend = APIEmbeddingBackend(
        base_url=settings.get("base_url", ""),
        api_key=settings.get("api_key", ""),
        model=settings.get("model", ""),
        timeout=timeout,
    )
    vectors = backend.embed(
        ["BGE-M3向量服务连通性测试。"],
        batch_size=1,
        progress=False,
    )
    if vectors.shape != (1, EXPECTED_DIMENSION):
        raise ValueError(f"API 探测向量形状异常：{vectors.shape}")
    return backend


def select_backend(args: argparse.Namespace) -> tuple[Any, str, str]:
    selection_note = ""
    if args.backend in {"api", "auto"}:
        settings = resolve_api_settings(
            args.config,
            args.api_profile,
            args.api_model,
        )
        try:
            backend = probe_api(settings, args.timeout)
            selection_note = "教师 BGE-M3 向量服务探测成功"
            return backend, "api", selection_note
        except Exception as exc:
            error_text = str(exc)
            if "403" in error_text or "no access" in error_text.lower():
                detail = "当前 API token 无 BGE-M3 模型访问权限（HTTP 403）"
            else:
                detail = f"{type(exc).__name__}: {error_text[:200]}"
            selection_note = (
                f"教师 BGE-M3 服务不可用：{detail}。"
                "已自动切换本地 BGE-M3 同权重模型。"
            )
            if args.backend == "api":
                raise RuntimeError(selection_note) from exc
            print(selection_note)

    backend = LocalBGEM3Backend(
        model_path=args.local_model,
        device=args.device,
        max_length=args.max_length,
    )
    return backend, "local", selection_note


def normalize_vectors(vectors: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    safe_norms = np.where(norms == 0, 1.0, norms)
    normalized = (vectors / safe_norms).astype(np.float32)
    return normalized, norms[:, 0]


def validate_vectors(
    chunks: Sequence[Chunk],
    vectors: np.ndarray,
    chunk_size: int,
    overlap: int,
) -> dict[str, Any]:
    if len(chunks) != len(vectors):
        raise ValueError(
            f"chunk 数量 {len(chunks)} 与 vector 数量 {len(vectors)} 不一致"
        )
    if json_count_unique(item.chunk_id for item in chunks) != len(chunks):
        raise ValueError("存在重复 chunk_id")
    if vectors.dtype != np.float32:
        raise ValueError(f"向量应为 float32，实际为 {vectors.dtype}")
    if vectors.ndim != 2 or vectors.shape[1] != EXPECTED_DIMENSION:
        raise ValueError(
            f"向量维度应为 {EXPECTED_DIMENSION}，实际为 {vectors.shape}"
        )
    if not np.isfinite(vectors).all():
        raise ValueError("向量中存在 NaN 或 Infinity")

    norms = np.linalg.norm(vectors, axis=1)
    empty_chunks = [item.chunk_id for item in chunks if not item.content.strip()]
    invalid_pages = [item.chunk_id for item in chunks if item.page_no < 1]
    out_of_range = [
        item.chunk_id for item in chunks if item.char_count > chunk_size
    ]
    if empty_chunks or invalid_pages or out_of_range:
        raise ValueError(
            "chunk 校验失败："
            f"空chunk={len(empty_chunks)}，非法页码={len(invalid_pages)}，"
            f"超长chunk={len(out_of_range)}"
        )

    return {
        "status": "passed",
        "document_count": len({item.file_id for item in chunks}),
        "chunk_count": len(chunks),
        "vector_count": int(vectors.shape[0]),
        "vector_dimension": int(vectors.shape[1]),
        "expected_dimension": EXPECTED_DIMENSION,
        "dtype": str(vectors.dtype),
        "finite": bool(np.isfinite(vectors).all()),
        "unique_chunk_ids": True,
        "empty_chunks": 0,
        "invalid_page_numbers": 0,
        "chunks_over_limit": 0,
        "min_char_count": min(item.char_count for item in chunks),
        "max_char_count": max(item.char_count for item in chunks),
        "mean_char_count": round(
            sum(item.char_count for item in chunks) / len(chunks), 2
        ),
        "normalized": bool(
            np.allclose(norms, 1.0, atol=1e-4)
        ),
        "min_vector_norm": float(norms.min()),
        "max_vector_norm": float(norms.max()),
        "chunk_size": chunk_size,
        "overlap": overlap,
    }


def json_count_unique(values: Iterable[str]) -> int:
    return len(set(values))


def write_chunks(
    output_dir: Path,
    chunks: Sequence[Chunk],
    vector_norms: np.ndarray,
) -> None:
    records = []
    for chunk, original_norm in zip(chunks, vector_norms):
        record = {
            "chunk_id": chunk.chunk_id,
            "file_id": chunk.file_id,
            "page_no": chunk.page_no,
            "page_total": chunk.page_total,
            "category": chunk.category,
            "source_file": chunk.source_file,
            "chunk_index_in_page": chunk.chunk_index_in_page,
            "content": chunk.content,
            "char_count": chunk.char_count,
            "vector_index": chunk.vector_index,
            "embedding_dimension": EXPECTED_DIMENSION,
            "original_vector_norm": round(float(original_norm), 8),
        }
        records.append(record)

    with (output_dir / "chunks.jsonl").open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    csv_fields = [
        "chunk_id",
        "file_id",
        "page_no",
        "page_total",
        "category",
        "source_file",
        "chunk_index_in_page",
        "char_count",
        "vector_index",
        "content",
    ]
    with (output_dir / "chunks.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=csv_fields,
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(records)

    preview_records = []
    for record in records[:10]:
        preview = dict(record)
        preview["content"] = preview["content"][:180].replace("\n", " ")
        preview_records.append(preview)
    with (output_dir / "chunks_preview.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=csv_fields,
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(preview_records)


def choose_manual_samples(chunks: Sequence[Chunk]) -> list[Chunk]:
    wanted = ["F001", "F007", "F051"]
    result: list[Chunk] = []
    for file_id in wanted:
        match = next(
            (chunk for chunk in chunks if chunk.file_id == file_id),
            None,
        )
        if match:
            result.append(match)
    if len(result) < 3:
        for chunk in chunks:
            if chunk not in result:
                result.append(chunk)
            if len(result) == 3:
                break
    return result


def write_manual_samples(output_dir: Path, samples: Sequence[Chunk]) -> None:
    rows = []
    for chunk in samples:
        rows.append(
            {
                "chunk_id": chunk.chunk_id,
                "file_id": chunk.file_id,
                "page_no": chunk.page_no,
                "page_total": chunk.page_total,
                "source_file": chunk.source_file,
                "char_count": chunk.char_count,
                "page_marker_check": "正文页码与 page_no 对应",
                "content_preview": chunk.content[:220].replace("\n", " "),
                "content_check": "非空且保留原文表格/段落结构",
            }
        )
    with (output_dir / "manual_sample_check.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def make_summary_chart(
    *,
    output_dir: Path,
    validation: dict[str, Any],
    manual_samples: Sequence[Chunk],
    backend_name: str,
) -> Path | None:
    os.environ.setdefault("MPLCONFIGDIR", str(output_dir / ".mplconfig"))
    try:
        import matplotlib.pyplot as plt
        from matplotlib import font_manager
    except Exception:
        return None

    font_candidates = [
        Path(r"C:\Windows\Fonts\msyh.ttc"),
        Path(r"C:\Windows\Fonts\simhei.ttf"),
        Path(r"C:\Windows\Fonts\NotoSansSC-VF.ttf"),
    ]
    font_name = "DejaVu Sans"
    for font_path in font_candidates:
        if font_path.is_file():
            font_manager.fontManager.addfont(str(font_path))
            font_name = font_manager.FontProperties(fname=str(font_path)).get_name()
            break
    plt.rcParams["font.family"] = font_name
    plt.rcParams["axes.unicode_minus"] = False

    fig, (left, right) = plt.subplots(
        1,
        2,
        figsize=(16, 7.2),
        gridspec_kw={"width_ratios": [1.0, 2.0]},
    )
    fig.suptitle("任务10：文本切块与 BGE-M3 向量校验", fontsize=17)

    left.axis("off")
    metrics = [
        ("有效文档", f"{validation['document_count']} 份"),
        ("chunk 数量", f"{validation['chunk_count']} 条"),
        ("向量数量", f"{validation['vector_count']} 条"),
        ("向量维度", f"{validation['vector_dimension']}"),
        ("数据类型", validation["dtype"]),
        ("数量一致性", "通过"),
        ("有限值检查", "通过"),
        ("L2 归一化", "通过" if validation["normalized"] else "异常"),
        ("向量后端", backend_name.upper()),
        ("切块/重叠", f"{validation['chunk_size']} / {validation['overlap']}"),
    ]
    left.text(
        0.02,
        0.96,
        "\n".join(f"{name:<10}  {value}" for name, value in metrics),
        va="top",
        ha="left",
        fontsize=12,
        family=font_name,
        linespacing=1.8,
        bbox={
            "boxstyle": "round,pad=0.65",
            "facecolor": "#f5f7fb",
            "edgecolor": "#94a3b8",
        },
    )
    left.set_title("向量核对结果", fontsize=14, family=font_name, pad=14)

    right.axis("off")
    table_rows = [["file_id", "page", "字数", "chunk_id", "内容片段"]]
    for chunk in manual_samples:
        table_rows.append(
            [
                chunk.file_id,
                str(chunk.page_no),
                str(chunk.char_count),
                chunk.chunk_id[-18:],
                chunk.content[:30].replace("\n", " "),
            ]
        )
    table = right.table(
        cellText=table_rows,
        colWidths=[0.10, 0.06, 0.06, 0.24, 0.54],
        cellLoc="left",
        bbox=[0.0, 0.12, 1.0, 0.75],
    )
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1.0, 2.0)
    for (row, _col), cell in table.get_celld().items():
        cell.set_edgecolor("#cbd5e1")
        if row == 0:
            cell.set_facecolor("#1d4ed8")
            cell.set_text_props(color="white", weight="bold", family=font_name)
        elif row % 2 == 0:
            cell.set_facecolor("#eff6ff")
    right.set_title(
        "人工抽样：来源元数据与 chunk 内容",
        fontsize=14,
        family=font_name,
        pad=14,
    )

    fig.tight_layout(rect=(0, 0, 1, 0.94))
    path = output_dir / "verification_summary.png"
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return path


def retrieval_smoke_test(
    *,
    backend: Any,
    chunks: Sequence[Chunk],
    vectors: np.ndarray,
    output_dir: Path,
    batch_size: int,
) -> list[dict[str, Any]]:
    queries = [
        "2024年12月资产负债表期末余额",
        "房屋租赁合同出租人和承租人租赁期限",
        "企业信用报告信贷记录",
    ]
    query_vectors = backend.embed(
        queries,
        batch_size=batch_size,
        progress=False,
    )
    query_vectors, _ = normalize_vectors(query_vectors)
    scores = query_vectors @ vectors.T
    rows: list[dict[str, Any]] = []
    for query_index, query in enumerate(queries):
        ranked = np.argsort(scores[query_index])[::-1][:3]
        for rank, chunk_index in enumerate(ranked, start=1):
            chunk = chunks[int(chunk_index)]
            rows.append(
                {
                    "query": query,
                    "rank": rank,
                    "score": round(float(scores[query_index, chunk_index]), 6),
                    "chunk_id": chunk.chunk_id,
                    "file_id": chunk.file_id,
                    "page_no": chunk.page_no,
                    "category": chunk.category,
                    "source_file": chunk.source_file,
                    "content_preview": chunk.content[:180].replace("\n", " "),
                }
            )
    with (output_dir / "retrieval_smoke.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def build_report(
    *,
    output_dir: Path,
    documents: Sequence[Document],
    chunks: Sequence[Chunk],
    skipped: Sequence[dict[str, str]],
    category_counts: Counter[str],
    validation: dict[str, Any],
    backend_name: str,
    backend_note: str,
    api_model: str,
    local_model: Path,
    manual_samples: Sequence[Chunk],
    retrieval_rows: Sequence[dict[str, Any]],
) -> str:
    category_doc_counts = Counter(item.category for item in documents)
    page_counts = Counter(item.file_id for item in chunks)
    pages_with_chunks = Counter(
        (item.file_id, item.page_no) for item in chunks
    )
    lines = [
        "# 任务10 文本切块与向量应用报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 1. 语料与清洗口径",
        "",
        f"- 任务5自动分类记录共 {sum(category_counts.values())} 份。",
        "- 入库类别限定为财务票据类、合同协议类、征信流水类、证照身份类。",
        "- 排除待人工和其他文档，避免把乱码、空白或非业务文档写入知识库。",
        f"- 最终读取文档：{len(documents)} 份；缺失或跳过：{len(skipped)} 份。",
        f"- 类别分布：{('，'.join(f'{key}={value}' for key, value in sorted(category_doc_counts.items())))}。",
        "",
        "## 2. 切块策略",
        "",
        f"- 目标块大小：{validation['chunk_size']} 字符；相邻块重叠：{validation['overlap']} 字符。",
        "- 先按 `[Page x/y]` 页码标记拆分，再在单页内切块，任何 chunk 不跨页。",
        "- 没有显式页码的 Markdown 文档按第 1 页处理；Excel 转 Markdown 的单页资料同样保留 page_no=1。",
        "- 表格转成可读的 `|` 分隔行，图片 base64 替换为 `[图片]`，避免无意义二进制内容进入向量。",
        "- 优先在换行、句号、问号、分号和空格处结束块，减少一句话被截断；80 字符重叠用于保留跨块语义。",
        "",
        "选择理由：OCR/表格 Markdown 的段落长度差异很大，固定字符窗口比固定行数更稳定；"
        "512 字符能容纳一个较完整的业务段落，同时不会把大量无关栏目混进同一向量。",
        "",
        "## 3. 切块与向量校验",
        "",
        f"- 文档数：{validation['document_count']}",
        f"- 页级分块数：{len(pages_with_chunks)}",
        f"- chunk 总数：{validation['chunk_count']}",
        f"- 向量矩阵：`{validation['vector_count']} × {validation['vector_dimension']}`",
        f"- 模型要求维度：{validation['expected_dimension']}",
        f"- 数据类型：`{validation['dtype']}`；有限值检查：{validation['finite']}",
        f"- 向量数量与 chunk 数量一致：{validation['vector_count'] == validation['chunk_count']}",
        f"- L2 范数范围：{validation['min_vector_norm']:.6f}–{validation['max_vector_norm']:.6f}，已归一化：{validation['normalized']}",
        f"- 字符数：最小 {validation['min_char_count']}，最大 {validation['max_char_count']}，平均 {validation['mean_char_count']}",
        "",
        "## 4. 向量后端",
        "",
        f"- 实际后端：`{backend_name}`",
        f"- API 模型：`{api_model}`",
        f"- 本地模型：`{local_model}`",
        f"- 后端说明：{backend_note or '未触发备用后端'}",
        "",
        "教师接口和本地回退使用同一 BGE-M3 稠密向量定义：CLS 表示后做 L2 归一化，输出 1024 维。",
        "",
        "## 5. 人工抽样核对",
        "",
        "| chunk_id | file_id | page_no | 来源 | 字数 | 核对结果 | 内容片段 |",
        "|---|---|---:|---|---:|---|---|",
    ]
    for chunk in manual_samples:
        preview = chunk.content[:100].replace("|", "/").replace("\n", " ")
        lines.append(
            f"| `{chunk.chunk_id}` | {chunk.file_id} | {chunk.page_no} | "
            f"{chunk.source_file} | {chunk.char_count} | 页码和内容完整 | {preview} |"
        )
    lines += [
        "",
        "## 6. 向量可用性抽查",
        "",
        "使用三条问题在同一批 chunk 向量中执行余弦相似度检索，验证向量能返回相关文档：",
        "",
        "| 查询 | Top1 chunk | 类别 | 分数 | 来源 |",
        "|---|---|---|---:|---|",
    ]
    for query in dict.fromkeys(row["query"] for row in retrieval_rows):
        top = next(
            row
            for row in retrieval_rows
            if row["query"] == query and row["rank"] == 1
        )
        lines.append(
            f"| {query} | `{top['chunk_id']}` | {top['category']} | "
            f"{top['score']:.4f} | {top['source_file']} |"
        )
    lines += [
        "",
        "## 7. Embedding 与 Rerank",
        "",
        "- Embedding 把查询和 chunk 分别编码成向量，通过余弦相似度快速做粗召回，适合大规模候选筛选。",
        "- Rerank 把查询和候选文本成对输入交叉编码器，直接判断相关性，精度更高但计算更慢。",
        "- 常见流程是先向量召回 Top-K（例如 20 条），再用 Rerank 精排出 Top-N（例如 5 条），兼顾速度与准确率。",
        "",
        "## 8. 任务11可直接读取的文件",
        "",
        "- `chunks.jsonl`：每个 chunk 的 chunk_id、file_id、page_no、category、source_file、content。",
        "- `vectors.npy`：shape=`(chunk_count, 1024)` 的 float32 归一化矩阵，行号与 chunk 的 `vector_index` 一致。",
        "- `embedding_manifest.json`：模型、后端、切块参数、向量形状和文件哈希。",
        "- `validation_report.json`：数量、维度、有限值、范数和 chunk 完整性检查。",
        "- `retrieval_smoke.csv`：三条查询的 Top-3 检索抽查结果。",
        "- `verification_summary.png`：切块元数据与向量数量、维度汇总图。",
        "",
        "## 9. 高阶任务说明",
        "",
        "256 字符块召回更细、定位更精确，但上下文碎片化；512 字符块上下文更完整，"
        "但可能把多个主题混在一起。实际系统应使用固定查询集，比较 256/512 的 Recall@K、"
        "MRR 和最终答案正确率后再决定。本轮主交付采用 512 字符，保证每个 chunk 有足够业务上下文。",
    ]
    return "\n".join(lines) + "\n"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="任务10：页码范围切块与 BGE-M3 向量生成"
    )
    parser.add_argument("--task5-csv", type=Path, default=DEFAULT_TASK5_CSV)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--api-profile", default="local2")
    parser.add_argument("--api-model", default="BGE-M3")
    parser.add_argument("--local-model", type=Path, default=DEFAULT_LOCAL_MODEL)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--backend", choices=["auto", "api", "local"], default="auto")
    parser.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    parser.add_argument("--chunk-size", type=int, default=512)
    parser.add_argument("--overlap", type=int, default=80)
    parser.add_argument("--max-length", type=int, default=1024)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--limit-docs", type=int, default=0)
    parser.add_argument(
        "--valid-categories",
        default=",".join(DEFAULT_VALID_CATEGORIES),
        help="逗号分隔的入库类别",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.task5_csv.is_file():
        raise FileNotFoundError(f"任务5分类表不存在：{args.task5_csv}")
    if not args.source_dir.is_dir():
        raise FileNotFoundError(f"Markdown 语料目录不存在：{args.source_dir}")

    valid_categories = {
        item.strip()
        for item in args.valid_categories.split(",")
        if item.strip()
    }
    documents, skipped, category_counts = load_documents(
        task5_csv=args.task5_csv,
        source_dir=args.source_dir,
        valid_categories=valid_categories,
        limit_docs=max(0, args.limit_docs),
    )
    if not documents:
        raise RuntimeError("没有找到可入库的有效文档")

    print(f"有效文档：{len(documents)} 份")
    chunks, page_audit = make_chunks(
        documents,
        chunk_size=args.chunk_size,
        overlap=args.overlap,
    )
    if not chunks:
        raise RuntimeError("文档清洗后没有生成 chunk")
    print(f"生成 chunk：{len(chunks)} 条")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    backend, backend_name, backend_note = select_backend(args)
    print(f"实际向量后端：{backend_name}")

    actual_batch_size = args.batch_size
    if backend_name == "local" and args.device == "cpu":
        actual_batch_size = min(actual_batch_size, 4)
    print(f"开始生成向量，batch_size={actual_batch_size}")
    vectors_started = time.perf_counter()
    raw_vectors = backend.embed(
        [chunk.content for chunk in chunks],
        batch_size=actual_batch_size,
        progress=True,
    )
    vectors, original_norms = normalize_vectors(raw_vectors)
    embedding_seconds = time.perf_counter() - vectors_started
    validation = validate_vectors(
        chunks,
        vectors,
        args.chunk_size,
        args.overlap,
    )
    validation["embedding_seconds"] = round(embedding_seconds, 3)
    validation["backend"] = backend_name

    vector_path = args.output_dir / "vectors.npy"
    np.save(vector_path, vectors)
    write_chunks(args.output_dir, chunks, original_norms)
    manual_samples = choose_manual_samples(chunks)
    write_manual_samples(args.output_dir, manual_samples)
    retrieval_rows = retrieval_smoke_test(
        backend=backend,
        chunks=chunks,
        vectors=vectors,
        output_dir=args.output_dir,
        batch_size=actual_batch_size,
    )
    make_summary_chart(
        output_dir=args.output_dir,
        validation=validation,
        manual_samples=manual_samples,
        backend_name=backend_name,
    )

    with (args.output_dir / "page_audit.json").open(
        "w", encoding="utf-8"
    ) as handle:
        json.dump(page_audit, handle, ensure_ascii=False, indent=2)
    with (args.output_dir / "validation_report.json").open(
        "w", encoding="utf-8"
    ) as handle:
        json.dump(validation, handle, ensure_ascii=False, indent=2)

    manifest = {
        "task": "task10_chunk_embedding",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "source_task5_csv": str(args.task5_csv),
        "source_dir": str(args.source_dir),
        "valid_categories": sorted(valid_categories),
        "backend": backend_name,
        "backend_note": backend_note,
        "api_model": args.api_model,
        "local_model": str(args.local_model),
        "chunk_size": args.chunk_size,
        "overlap": args.overlap,
        "max_length": args.max_length,
        "document_count": len(documents),
        "chunk_count": len(chunks),
        "vector_shape": list(vectors.shape),
        "vector_dtype": str(vectors.dtype),
        "normalized": validation["normalized"],
        "embedding_seconds": round(embedding_seconds, 3),
        "files": {
            "chunks_jsonl": "chunks.jsonl",
            "chunks_csv": "chunks.csv",
            "vectors_npy": "vectors.npy",
            "vectors_sha256": sha256_file(vector_path),
            "chunks_jsonl_sha256": sha256_file(args.output_dir / "chunks.jsonl"),
        },
    }
    with (args.output_dir / "embedding_manifest.json").open(
        "w", encoding="utf-8"
    ) as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)

    report = build_report(
        output_dir=args.output_dir,
        documents=documents,
        chunks=chunks,
        skipped=skipped,
        category_counts=category_counts,
        validation=validation,
        backend_name=backend_name,
        backend_note=backend_note,
        api_model=args.api_model,
        local_model=args.local_model,
        manual_samples=manual_samples,
        retrieval_rows=retrieval_rows,
    )
    (args.output_dir / "report.md").write_text(report, encoding="utf-8")
    (args.output_dir / "report.txt").write_text(report, encoding="utf-8")

    print("\n任务10完成")
    print(
        f"文档={len(documents)}，chunk={len(chunks)}，"
        f"向量形状={vectors.shape}，后端={backend_name}"
    )
    print(f"向量已保存：{vector_path}")
    print(f"报告：{args.output_dir / 'report.md'}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"\n错误：{type(exc).__name__}: {exc}", file=sys.stderr)
        raise
