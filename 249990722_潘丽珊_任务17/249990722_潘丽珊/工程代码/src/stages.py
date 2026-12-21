"""任务17 四个阶段：读取 → 分类 → 归档 → 检索。

统一数据接口：每阶段产出 list[dict]，字段在 STAGE_FIELDS 约定，便于中间结果可查。
异常统一以 PipelineError 子类的 as_record() 登记到失败清单，不中断流程。
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any

from common import (
    Checkpoint,
    Config,
    CorruptFileError,
    NoAnswerError,
    PipelineLogger,
    UnknownCategoryError,
    signature_of,
    write_csv,
    write_json,
)

# 统一数据接口：各阶段中间结果字段约定
STAGE_FIELDS = {
    "read": ["file_id", "filename", "source_path", "char_count", "page_count", "status"],
    "classify": ["file_id", "filename", "category", "is_manual", "reason", "source_path", "status"],
    "archive": ["file_id", "filename", "category", "target_path", "bytes", "status"],
    "retrieve": ["query_id", "query", "rank", "chunk_id", "file_id", "page_no", "category", "similarity", "content_preview"],
}

ENCODINGS = ("utf-8-sig", "gb18030", "utf-8", "gbk")


def read_text_robust(path: Path) -> str:
    """按候选编码逐个尝试读取，全部失败则判定为损坏文件。"""
    last: Exception | None = None
    for enc in ENCODINGS:
        try:
            return path.read_text(encoding=enc)
        except (UnicodeDecodeError, LookupError) as exc:
            last = exc
    raise CorruptFileError(
        f"文件无法按任一编码解码（{', '.join(ENCODINGS)}）",
        source=path.name,
        detail=f"{type(last).__name__}: {last}" if last else "未知解码错误",
    )


# ---------- 阶段1：读取（任务6） ----------
def stage_read(cfg: Config, logger: PipelineLogger) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    source_dir = cfg.source_dir
    rows: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    if not source_dir.is_dir():
        raise FileNotFoundError(f"源文档目录不存在：{source_dir}")

    for path in sorted(source_dir.glob("*.md")):
        with logger.step("1_读取", path.name) as info:
            try:
                text = read_text_robust(path)
                if not text.strip():
                    raise CorruptFileError("文件内容为空", source=path.name, detail="读取后字符数为 0")
                page_count = text.count("[Page ") or 1
                rows.append({
                    "file_id": path.stem[:8],  # 临时 id，分类阶段用分类表覆盖
                    "filename": path.name,
                    "source_path": str(path),
                    "char_count": len(text),
                    "page_count": page_count,
                    "status": "read",
                    "_text": text,
                })
                info["chars"] = len(text)
            except CorruptFileError as exc:
                failures.append(exc.as_record())
                info["status_override"] = exc.kind.upper()  # 日志标 CORRUPT_FILE，失败可见
                info["message"] = exc.message
    return rows, failures


# ---------- 阶段2：分类（任务7 + 任务5分类表） ----------
def stage_classify(
    cfg: Config, logger: PipelineLogger, read_rows: list[dict[str, Any]], read_failures: list[dict[str, str]]
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    csv_path = cfg.classification_csv
    if not csv_path.is_file():
        raise FileNotFoundError(f"分类表不存在：{csv_path}")

    # 以分类表为准（任务5/任务7的分类结果已固化在表中）
    class_map: dict[str, dict[str, str]] = {}
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            class_map[row["filename"].strip()] = row

    by_name = {r["filename"]: r for r in read_rows}
    rows: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = list(read_failures)
    valid = set(cfg.valid_categories)

    # 已读取的文件：按分类表取类别；表中无记录 = 未知类别（进入待人工）
    for filename, src in by_name.items():
        with logger.step("2_分类", filename) as info:
            meta = class_map.get(filename)
            if meta is None:
                exc = UnknownCategoryError(
                    "分类表中无此文件，归入待人工",
                    source=filename,
                    detail="未在 task5_dictionary_auto.csv 中找到记录",
                )
                failures.append(exc.as_record())
                category, is_manual, reason = cfg.unknown_category, "待人工", exc.message
                info["fallback"] = cfg.unknown_category
                info["status_override"] = exc.kind.upper()  # 日志标 UNKNOWN_CATEGORY
                info["message"] = exc.message
            else:
                category = meta.get("category", "").strip()
                is_manual = meta.get("is_manual", "").strip()
                reason = meta.get("reason", "").strip()
                if category not in valid:
                    exc = UnknownCategoryError(
                        f"未知类别：{category or '(空)'}",
                        source=filename,
                        detail=f"有效类别集合：{', '.join(valid)}",
                    )
                    failures.append(exc.as_record())
                    category = cfg.unknown_category
                    is_manual = "待人工"
                    info["fallback"] = cfg.unknown_category
                    info["status_override"] = exc.kind.upper()
                    info["message"] = exc.message
                else:
                    info["category"] = category
            rows.append({
                "file_id": (meta or {}).get("file_id", "") or src["file_id"],
                "filename": filename,
                "category": category,
                "is_manual": is_manual,
                "reason": reason,
                "source_path": src["source_path"],
                "status": "classified",
            })

    # 分类表里有、但未读取的文件（可能是损坏文件）：登记缺失来源
    for filename, meta in class_map.items():
        if filename not in by_name and not any(f.get("source") == filename for f in read_failures):
            exc = UnknownCategoryError(
                "分类表记录的文件在源目录缺失",
                source=filename,
                detail="源目录中不存在该文件（可能已移走）",
            )
            failures.append(exc.as_record())

    return rows, failures


# ---------- 阶段3：归档（任务9） ----------
def stage_archive(
    cfg: Config,
    logger: PipelineLogger,
    classify_rows: list[dict[str, Any]],
    checkpoint: Checkpoint,
) -> tuple[list[dict[str, Any]], list[dict[str, str]], dict[str, Any]]:
    output_root = cfg.output_root
    archive_root = output_root / "archive"
    rows: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    skipped_existing = 0

    for item in classify_rows:
        filename = item["filename"]
        with logger.step("3_归档", filename) as info:
            source = Path(item["source_path"])
            if not source.is_file():
                exc = CorruptFileError("源文件不存在，无法归档", source=filename, detail=str(source))
                failures.append(exc.as_record())
                continue
            sig = signature_of(source)
            file_id = item["file_id"] or "NA"
            if checkpoint.is_processed(file_id, sig):
                skipped_existing += 1
                info["skipped"] = "checkpoint_hit"
                info["skip_auto_log"] = True
                rows.append({
                    "file_id": file_id, "filename": filename, "category": item["category"],
                    "target_path": checkpoint.processed[file_id]["target"], "bytes": source.stat().st_size,
                    "status": "skipped_resume",
                })
                logger.log("3_归档", "SKIP_RESUME", filename, 0, reason="断点命中，跳过已处理文件")
                continue

            category_dir = (archive_root / item["category"])
            category_dir.mkdir(parents=True, exist_ok=True)
            target = category_dir / f"{file_id}_{filename}"
            try:
                import shutil
                shutil.copy2(source, target)
            except OSError as exc:
                fail = CorruptFileError("归档复制失败", source=filename, detail=f"{type(exc).__name__}: {exc}")
                failures.append(fail.as_record())
                continue
            checkpoint.mark(file_id, sig, str(target))
            info["category"] = item["category"]
            rows.append({
                "file_id": file_id, "filename": filename, "category": item["category"],
                "target_path": str(target), "bytes": target.stat().st_size, "status": "archived",
            })

    checkpoint.save()
    stats = {"archived": sum(1 for r in rows if r["status"] == "archived"), "skipped_resume": skipped_existing}
    return rows, failures, stats


# ---------- 阶段4：检索（任务12） ----------
def stage_retrieve(
    cfg: Config, logger: PipelineLogger
) -> tuple[list[dict[str, Any]], list[dict[str, str]], dict[str, Any]]:
    """复用任务10的 BGE-M3 向量矩阵做 numpy 余弦检索，相似度低于阈值判为"无答案"。

    离线可复现：查询用同一份 BGE-M3 权重编码，与任务10文档向量同空间。
    （任务11 的 Chroma 库当前为空，故直接用任务10落盘的 vectors.npy。）
    """
    import json as _json
    import numpy as np

    project_root = Path(__file__).resolve().parents[1]  # task17_submission
    outputs_dir = project_root.parent  # outputs（task11_chroma_rag 在此）
    sys.path.insert(0, str(outputs_dir))
    from task11_chroma_rag import QuerySpec, embed_queries  # noqa: E402

    task10_dir = cfg.resolve(cfg.raw["paths"]["task10_dir"])
    vec_path = task10_dir / "vectors.npy"
    chunk_path = task10_dir / "chunks.jsonl"
    if not vec_path.is_file() or not chunk_path.is_file():
        raise FileNotFoundError(f"任务10向量/块数据缺失：{vec_path} / {chunk_path}")

    matrix = np.load(vec_path)  # (1144, 1024), L2 归一化
    chunks = [_json.loads(line) for line in chunk_path.open(encoding="utf-8")]

    rcfg = cfg.raw["retrieval"]
    top_k = int(rcfg["top_k"])
    min_sim = float(rcfg["min_similarity"])
    device = rcfg.get("device", "cpu")

    specs = [
        QuerySpec(q["query_id"], q["query"], q.get("where", {}), [], None, [])
        for q in rcfg["questions"]
    ]
    q_vectors = embed_queries(specs, model_dir=cfg.model_dir, device=device)

    all_rows: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    answers: list[dict[str, Any]] = []
    prompt_template = (project_root / "prompts" / "retrieval_prompt.txt").read_text(encoding="utf-8")

    for (qcfg, spec), qvec in zip(zip(rcfg["questions"], specs), q_vectors):
        with logger.step("4_检索", spec.query_id) as info:
            sims = matrix @ qvec  # 两边都已 L2 归一化，点积即余弦相似度
            order = np.argsort(-sims)[:top_k]
            hits = []
            for rank, idx in enumerate(order, start=1):
                c = chunks[int(idx)]
                hits.append({
                    "rank": rank,
                    "chunk_id": c["chunk_id"],
                    "file_id": c["file_id"],
                    "page_no": c["page_no"],
                    "category": c["category"],
                    "similarity": round(float(sims[idx]), 6),
                    "content_preview": c["content"][:260].replace("\n", " "),
                })
                all_rows.append({
                    "query_id": spec.query_id, "query": spec.query, "rank": rank,
                    "chunk_id": c["chunk_id"], "file_id": c["file_id"], "page_no": c["page_no"],
                    "category": c["category"], "similarity": round(float(sims[idx]), 6),
                    "content_preview": c["content"][:260].replace("\n", " "),
                })
            best = hits[0]["similarity"] if hits else 0.0
            info["best_similarity"] = best
            info["top1_source"] = f"{hits[0]['file_id']}:p{hits[0]['page_no']}" if hits else ""

            # 证据门控：相似度达标 且 Top-K 正文含全部 required_terms，才算有答案
            required = qcfg.get("required_terms", [])
            evidence_text_all = " ".join(h["content_preview"] for h in hits)
            missing_terms = [t for t in required if t not in evidence_text_all]
            info["missing_terms"] = missing_terms
            if best < min_sim or missing_terms:
                reason = []
                if best < min_sim:
                    reason.append(f"最佳相似度 {best:.4f} < 阈值 {min_sim}")
                if missing_terms:
                    reason.append(f"证据缺少关键词：{', '.join(missing_terms)}")
                exc = NoAnswerError(
                    "资料不足，无法回答",
                    source=spec.query_id,
                    detail="；".join(reason),
                )
                failures.append(exc.as_record())
                answers.append({
                    "query_id": spec.query_id, "query": spec.query, "status": "no_answer",
                    "answer": "资料不足，无法回答：提供的资料中没有与问题直接对应的证据。",
                    "source": spec.query_id, "best_similarity": best,
                    "prompt_preview": prompt_template[:80],
                })
                info["skip_auto_log"] = True
                logger.log("4_检索", "NO_ANSWER", spec.query_id, 0, reason=exc.detail)
            else:
                evidence_text = "\n".join(
                    f"[{h['rank']}] {h['file_id']} p{h['page_no']}: {h['content_preview']}" for h in hits
                )
                answers.append({
                    "query_id": spec.query_id, "query": spec.query, "status": "answered",
                    "answer": f"依据检索证据作答（最佳相似度 {best:.4f}），来源：" +
                              ", ".join(f"{h['file_id']}:p{h['page_no']}" for h in hits),
                    "source": spec.query_id, "best_similarity": best,
                    "prompt_preview": prompt_template.format(query=spec.query, evidence=evidence_text)[:200],
                })

    stats = {
        "queries": len(specs),
        "answered": sum(1 for a in answers if a["status"] == "answered"),
        "no_answer": sum(1 for a in answers if a["status"] == "no_answer"),
        "min_similarity": min_sim,
        "vector_source": f"{vec_path.name} ({matrix.shape[0]}×{matrix.shape[1]})",
    }
    write_json(cfg.output_root / "retrieval_answers.json", answers)
    return all_rows, failures, stats


def write_stage_products(cfg: Config, products: dict[str, list[dict[str, Any]]]) -> None:
    """各阶段中间结果落盘，保证中间结果可查。"""
    out = cfg.output_root
    for stage, rows in products.items():
        clean = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]
        write_csv(out / f"{stage}_result.csv", clean, STAGE_FIELDS[stage])
