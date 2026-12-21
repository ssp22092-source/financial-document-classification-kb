"""任务16 资料归档 SKILL 的真实执行工具。

复用任务5分类表，把脱敏金融文档按类别归档，生成清单和日志。
SKILL.md 的每个 step 对应本文件的一个函数，映射见 step_tool_mapping.json。

高阶任务（选做）：缺参数 / 路径错误时给出可理解的中文报错，不抛 traceback，
由 ArchiveInputError + main 的统一捕获实现。
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

VALID_CATEGORIES = ("财务票据类", "合同协议类", "征信流水类", "证照身份类")
REQUIRED_COLUMNS = ("filename", "category")
ROOT = Path(__file__).resolve().parents[3]
DEFAULT_TASK5 = Path(
    os.environ.get("TASK16_TASK5_CSV", str(ROOT / "依赖数据" / "task5_dictionary_auto.csv"))
)
DEFAULT_SOURCE = Path(
    os.environ.get("TASK16_SOURCE_DIR", str(ROOT / "依赖数据" / "data_md_desensitized"))
)
DEFAULT_OUTPUT = Path(
    os.environ.get("TASK16_OUTPUT_DIR", str(ROOT / "运行结果" / "archive"))
)

STEP_FUNCTIONS = {
    "1_读取分类表": "read_classification_csv",
    "2_筛选有效类别": "filter_valid_categories",
    "3_校验源文件": "check_source_files",
    "4_按类别归档": "archive_files",
    "5_写归档清单": "write_manifest",
    "6_写运行日志": "write_run_log",
}


class ArchiveInputError(Exception):
    """面向用户的输入错误：main 捕获后打印友好中文提示，不输出 traceback。"""


def _valid_limit(value: str) -> int:
    """--limit 的 argparse 校验器：只接受 >=0 的整数，0 表示全部。"""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"--limit 需要整数，收到：{value!r}") from None
    if number < 0:
        raise argparse.ArgumentTypeError(f"--limit 不能为负数（收到 {number}），0 表示全部")
    return number


def read_classification_csv(path: Path) -> list[dict[str, str]]:
    if not str(path).strip():
        raise ArchiveInputError("分类表路径为空，请通过 --task5-csv 指定 CSV 文件。")
    if not path.exists():
        raise ArchiveInputError(
            f"分类表不存在：{path}\n  请检查路径拼写，或用 --task5-csv 指定正确文件。"
        )
    if not path.is_file():
        raise ArchiveInputError(f"分类表路径不是文件：{path}")
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
            fieldnames = reader.fieldnames or []
    except UnicodeDecodeError:
        raise ArchiveInputError(f"分类表编码错误（需 UTF-8 / UTF-8-SIG）：{path}") from None
    except OSError as exc:
        raise ArchiveInputError(f"分类表读取失败：{path}（{exc}）") from None
    if not rows:
        raise ArchiveInputError(f"分类表为空或没有数据行：{path}")
    missing = [col for col in REQUIRED_COLUMNS if col not in fieldnames]
    if missing:
        raise ArchiveInputError(
            f"分类表缺少必需列：{', '.join(missing)}；实际列：{', '.join(fieldnames)}"
        )
    return rows


def filter_valid_categories(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    return [row for row in rows if row.get("category", "").strip() in VALID_CATEGORIES]


def check_source_files(
    rows: list[dict[str, str]], source_dir: Path
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    if not str(source_dir).strip():
        raise ArchiveInputError("源文档目录为空，请通过 --source-dir 指定目录。")
    if not source_dir.exists():
        raise ArchiveInputError(
            f"源文档目录不存在：{source_dir}\n  请检查路径拼写，或用 --source-dir 指定正确目录。"
        )
    if not source_dir.is_dir():
        raise ArchiveInputError(f"源文档路径不是目录：{source_dir}")
    found, skipped = [], []
    for row in rows:
        source = source_dir / row["filename"].strip()
        if source.is_file():
            found.append({**row, "source_path": str(source)})
        else:
            skipped.append(
                {"file_id": row.get("file_id", ""), "filename": row["filename"], "reason": "源文件不存在"}
            )
    return found, skipped


def archive_files(found: list[dict[str, str]], output_dir: Path, limit: int) -> list[dict]:
    archived: list[dict] = []
    selected = found[:limit] if limit > 0 else found
    for row in selected:
        category = row["category"].strip()
        target_dir = output_dir / category
        target_dir.mkdir(parents=True, exist_ok=True)
        file_id = row.get("file_id", "NA").strip() or "NA"
        target = target_dir / f"{file_id}_{row['filename'].strip()}"
        try:
            shutil.copy2(row["source_path"], target)
        except OSError as exc:
            raise ArchiveInputError(f"复制文件失败：{row['source_path']} → {target}（{exc}）") from None
        archived.append(
            {
                "file_id": file_id,
                "filename": row["filename"].strip(),
                "category": category,
                "is_manual": row.get("is_manual", ""),
                "target_path": str(target),
                "bytes": target.stat().st_size,
            }
        )
    return archived


def write_manifest(output_dir: Path, archived: list[dict]) -> Path:
    path = output_dir / "archive_manifest.csv"
    fields = ["file_id", "filename", "category", "is_manual", "target_path", "bytes"]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(archived)
    return path


def write_run_log(output_dir: Path, log: dict) -> Path:
    path = output_dir / "archive_run_log.json"
    path.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def write_step_mapping(output_dir: Path) -> Path:
    mapping = [
        {
            "step": step,
            "function": func,
            "product": (
                "archive_manifest.csv" if step.startswith("5")
                else "archive_run_log.json" if step.startswith("6")
                else "（见运行日志 counters）"
            ),
        }
        for step, func in STEP_FUNCTIONS.items()
    ]
    path = output_dir / "step_tool_mapping.json"
    path.write_text(
        json.dumps({"skill": "finance-doc-archiver", "mapping": mapping}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def _path_arg(raw: str, label: str) -> Path:
    """把字符串参数转成 Path；空字符串给出精确中文报错（Path('') 会变成 '.'，需先判空）。"""
    if not raw.strip():
        raise ArchiveInputError(f"{label}路径为空，请通过命令行参数指定有效路径。")
    return Path(raw)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="任务16：按任务5分类表归档金融文档")
    parser.add_argument("--task5-csv", default=str(DEFAULT_TASK5), help="任务5分类表 CSV 路径")
    parser.add_argument("--source-dir", default=str(DEFAULT_SOURCE), help="脱敏文档目录")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT), help="归档输出目录")
    parser.add_argument("--limit", type=_valid_limit, default=0, help="归档数量，0 表示全部（默认全部）")
    return parser.parse_args()


def run(args: argparse.Namespace) -> int:
    # 先把原始字符串转成 Path 并判空，再进入各步骤
    args.task5_csv = _path_arg(args.task5_csv, "分类表")
    args.source_dir = _path_arg(args.source_dir, "源文档目录")
    args.output_dir = _path_arg(args.output_dir, "输出目录")

    if args.output_dir.exists() and not args.output_dir.is_dir():
        raise ArchiveInputError(f"输出路径已存在但不是目录：{args.output_dir}")
    try:
        args.output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ArchiveInputError(f"无法创建输出目录：{args.output_dir}（{exc}）") from None

    rows = read_classification_csv(args.task5_csv)
    valid = filter_valid_categories(rows)
    found, skipped = check_source_files(valid, args.source_dir)
    archived = archive_files(found, args.output_dir, args.limit)
    manifest = write_manifest(args.output_dir, archived)
    mapping = write_step_mapping(args.output_dir)

    log = {
        "task": "task16_archive_skill",
        "skill": "finance-doc-archiver",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "inputs": {
            "task5_csv": str(args.task5_csv),
            "source_dir": str(args.source_dir),
            "output_dir": str(args.output_dir),
            "limit": args.limit,
        },
        "counters": {
            "classification_rows": len(rows),
            "valid_category_rows": len(valid),
            "source_files_found": len(found),
            "skipped_count": len(skipped),
            "archived_count": len(archived),
        },
        "category_distribution": dict(Counter(item["category"] for item in archived)),
        "skipped": skipped,
        "products": {
            "archive_manifest": str(manifest),
            "step_tool_mapping": str(mapping),
        },
        "status": "passed",
    }
    write_run_log(args.output_dir, log)

    print(f"归档完成：分类表 {len(rows)} 行 → 有效 {len(valid)} → 归档 {len(archived)} 份")
    print(f"清单：{manifest}")
    print(f"日志：{args.output_dir / 'archive_run_log.json'}")
    return 0


def main() -> int:
    try:
        args = parse_args()
        return run(args)
    except ArchiveInputError as exc:
        # 高阶任务：把输入错误转成可理解的一行/两行中文提示，退出码 2，不抛 traceback
        print(f"[归档失败] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
