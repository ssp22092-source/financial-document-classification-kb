"""
任务9：分类评测2 —— 按分类结果自动归档 + 归档日志核查
================================================================
把任务8的分类结果落地为可追溯、可核查的归档目录结构。

三条底线（必须核查留痕）：
  1) 源目录只读：归档采用复制，不移动、不修改源文件；
  2) 未覆盖原件：目标文件与源文件逐一比对哈希，确保原件完整；
  3) 无静默漏件：输入数 = 成功归档数 + 待人工数 + 失败数，逐条对账。

处理逻辑：
  - 按预测类别创建目标目录（企业/类别两级中的类别级，企业维度以 file_id 归属记录）；
  - 文件名用 file_id 命名，冲突时追加 _file_id 后缀；
  - 预测为“未知”或状态为 manual_review 的样本进入“待人工/”并登记原因；
  - 复制抛异常的样本进入“待人工/”并登记失败原因。

用法：
  python task9_archive.py              # 真实归档
  python task9_archive.py --dry-run    # 只打印操作，不执行（高阶）
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SUBMISSION = HERE.parent
DATA_ROOT = Path(os.environ.get(
    "TASK9_DATA_ROOT", r"C:\Users\Administrator\Downloads\data1\data1"))
TASK8_RUN = SUBMISSION.parent / "任务8_分类评测1" / "评测结果"
MANIFEST = TASK8_RUN / "sample_manifest.csv"
PREDICTIONS = TASK8_RUN / "predictions_rule.csv"

ARCHIVE_ROOT = SUBMISSION / "归档结果" / "archive"
MANUAL_DIR = SUBMISSION / "待人工清单" / "待人工"
LOG_PATH = SUBMISSION / "归档结果" / "archive_log.json"
ARCHIVE_CSV = SUBMISSION / "归档结果" / "archive_result.csv"
MANUAL_CSV = SUBMISSION / "待人工清单" / "待人工清单.csv"
CHECK_JSON = SUBMISSION / "核查记录" / "核查记录.json"
DRYRUN_JSON = SUBMISSION / "核查记录" / "dry_run.json"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _unique_target(folder: Path, file_id: str, suffix: str) -> Path:
    """命名冲突时追加 file_id 后缀，避免覆盖。"""
    base = f"{file_id}{suffix}"
    target = folder / base
    if not target.exists():
        return target
    return folder / f"{file_id}_{file_id}{suffix}"


def run(dry_run: bool = False) -> int:
    manifest = _read_csv(MANIFEST)
    preds = {row["file_id"]: row for row in _read_csv(PREDICTIONS)}
    total_input = len(manifest)

    if not dry_run:
        ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
        MANUAL_DIR.mkdir(parents=True, exist_ok=True)

    archived: list[dict[str, Any]] = []
    manual: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []
    operations: list[str] = []

    for row in manifest:
        file_id = row["file_id"]
        rel = row["relative_path"]
        src = DATA_ROOT / rel
        pred = preds.get(file_id, {})
        category = pred.get("category", "未知") or "未知"
        status = pred.get("status", "ok")
        reason = pred.get("reason", "")

        if not src.is_file():
            failures.append({
                "file_id": file_id, "source": rel,
                "reason": "源文件不存在，无法复制",
            })
            continue

        # 未知 / 待复核 -> 待人工
        if category == "未知" or status == "manual_review":
            target = _unique_target(MANUAL_DIR, file_id, src.suffix)
            manual.append({
                "file_id": file_id, "source": rel, "target": str(target),
                "predicted_category": category, "status": status,
                "reason": reason or "预测为未知或需人工复核",
                "disposition": "进入待人工目录，由人工判定后重新归档",
            })
            operations.append(f"[MANUAL] {rel} -> 待人工/{target.name}")
            if not dry_run:
                shutil.copy2(src, target)
            continue

        # 正常归档：按预测类别建目录，file_id 命名
        dest_dir = ARCHIVE_ROOT / category
        if not dry_run:
            dest_dir.mkdir(parents=True, exist_ok=True)
        target = _unique_target(dest_dir, file_id, src.suffix)
        src_hash = _sha256(src)
        operations.append(f"[COPY] {rel} -> {category}/{target.name}")
        if dry_run:
            archived.append({
                "file_id": file_id, "source": rel, "target": str(target),
                "predicted_category": category, "src_sha256": src_hash,
            })
            continue
        try:
            shutil.copy2(src, target)
            dst_hash = _sha256(target)
            archived.append({
                "file_id": file_id, "source": rel, "target": str(target),
                "predicted_category": category, "src_sha256": src_hash,
                "dst_sha256": dst_hash, "hash_match": src_hash == dst_hash,
                "reason": reason,
            })
        except Exception as exc:  # noqa: BLE001
            mtarget = _unique_target(MANUAL_DIR, file_id, src.suffix)
            shutil.copy2(src, mtarget)
            failures.append({
                "file_id": file_id, "source": rel,
                "reason": f"复制失败已转入待人工: {exc}",
            })

    manual_count = len(manual) + len(failures)
    success_count = len(archived)
    log = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "dry_run": dry_run,
        "input_count": total_input,
        "success_archived": success_count,
        "manual_count": manual_count,
        "failure_count": len(failures),
        "balance": f"{total_input} = {success_count} + {manual_count} + {len(failures)}",
        "balanced": total_input == success_count + manual_count + len(failures),
        "category_distribution": dict(Counter(a["predicted_category"] for a in archived)),
    }

    if dry_run:
        DRYRUN_JSON.parent.mkdir(parents=True, exist_ok=True)
        DRYRUN_JSON.write_text(json.dumps(
            {**log, "operations": operations}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[DRY-RUN] 输入 {total_input}，计划归档 {success_count}，"
              f"待人工 {manual_count}，失败 {len(failures)}")
        print(f"  操作清单: {DRYRUN_JSON}")
        return 0

    # 写日志与清单
    LOG_PATH.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    with ARCHIVE_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        cols = ["file_id", "source", "target", "predicted_category",
                "reason", "hash_match"]
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(archived)
    with MANUAL_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        cols = ["file_id", "source", "target", "predicted_category",
                "status", "reason", "disposition"]
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(manual)
        for f in failures:
            w.writerow({**f, "disposition": "复制失败，已登记原因待人工处理"})

    # 核查三条底线
    # 1) 源目录只读：核对每个源文件仍存在且哈希与归档前一致
    source_intact = all(
        (DATA_ROOT / a["source"]).is_file()
        and _sha256(DATA_ROOT / a["source"]) == a["src_sha256"]
        for a in archived
    )
    # 2) 未覆盖原件：归档副本与源文件哈希一致（原件未被改写）
    no_overwrite = all(a.get("hash_match", False) for a in archived)
    # 3) 无静默漏件：数量对账 + 每个输入 file_id 都有归属
    archived_ids = {a["file_id"] for a in archived}
    manual_ids = {m["file_id"] for m in manual}
    fail_ids = {f["file_id"] for f in failures}
    all_ids = archived_ids | manual_ids | fail_ids
    no_silent_drop = (
        log["balanced"]
        and len(all_ids) == total_input
        and not (archived_ids & manual_ids)
        and not (archived_ids & fail_ids)
    )
    check = {
        "generated_at": log["generated_at"],
        "source_readonly": source_intact,
        "no_overwrite_original": no_overwrite,
        "no_silent_drop": no_silent_drop,
        "balance": log["balance"],
        "source_count": total_input,
        "archived_count": success_count,
        "manual_count": manual_count,
        "failure_count": len(failures),
        "all_checks_passed": source_intact and no_overwrite and no_silent_drop,
        "note": "源目录只读=复制后源文件哈希不变；未覆盖原件=副本与原件哈希一致；"
                "无静默漏件=输入数对账平衡且每个file_id恰好归属一类。",
    }
    CHECK_JSON.write_text(json.dumps(check, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=" * 55)
    print(f"输入 {total_input} | 归档 {success_count} | 待人工 {manual_count} | 失败 {len(failures)}")
    print(f"对账: {log['balance']} -> {'平衡' if log['balanced'] else '不平衡'}")
    print(f"核查: 源只读={source_intact} 未覆盖={no_overwrite} 无漏件={no_silent_drop}")
    print(f"结果: {ARCHIVE_ROOT}")
    return 0 if check["all_checks_passed"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="任务9 分类结果自动归档")
    parser.add_argument("--dry-run", action="store_true",
                        help="只打印计划操作，不实际复制（高阶）")
    args = parser.parse_args()
    try:
        return run(dry_run=args.dry_run)
    except Exception as exc:  # noqa: BLE001
        print(f"错误：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
