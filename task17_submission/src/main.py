"""任务17 统一入口：读取 → 分类 → 归档 → 检索，一键运行完整流程。

用法：
    python main.py                       # 正常样本全流程
    python main.py --with-anomalies      # 注入异常样本（损坏文件/未知类别/无答案）验证
    python main.py --config <path>       # 指定配置文件

原则：失败可见、来源可查、人工复核。所有异常登记到 failed_files.csv 与汇总 JSON。
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from common import (  # noqa: E402
    Checkpoint,
    Config,
    PipelineLogger,
    UnknownCategoryError,
    load_config,
    write_csv,
    write_json,
)
from stages import (  # noqa: E402
    stage_archive,
    stage_classify,
    stage_read,
    stage_retrieve,
    write_stage_products,
)

PROJECT_ROOT = HERE.parent
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "pipeline_config.json"


def inject_anomalies(cfg: Config, logger: PipelineLogger) -> list[dict[str, str]]:
    """向源目录注入三类异常样本，返回注入记录。

    - 损坏文件：一个 bytes 里含非法 UTF-8 序列的 .md，读阶段应报 CorruptFileError。
    - 未知类别：一个正常 .md，但分类表中不存在的文件名 → 归入待人工。
    - 无答案：由检索阶段的 Q3（预测2027营收）触发，不注入文件。
    """
    src = cfg.source_dir
    injected: list[dict[str, str]] = []

    corrupt = src / "_ANOMALY_corrupt.md"
    corrupt.write_bytes(b"\xff\xfe\x00\x81\x82 garbled bytes \xc3\x28")
    injected.append({"type": "损坏文件", "path": str(corrupt), "expected": "读取阶段登记失败清单并继续"})

    unknown = src / "_ANOMALY_unknown_category.md"
    unknown.write_text("# 未知类别样例\n本文件不在任务5分类表中，用于验证待人工分流。\n", encoding="utf-8")
    injected.append({"type": "未知类别", "path": str(unknown), "expected": "归入 其他/待人工 并记录 reason"})

    injected.append({"type": "无答案", "path": "(检索阶段 Q3)", "expected": "相似度低于阈值，明确说明资料不足"})

    logger.log("0_注入异常", "OK", "anomaly_samples", len(injected), types=", ".join(x["type"] for x in injected))
    return injected


def cleanup_anomalies(cfg: Config) -> None:
    """仅删除由本程序注入的 _ANOMALY_ 前缀文件，不碰用户原始样本。"""
    src = cfg.source_dir
    for p in src.glob("_ANOMALY_*"):
        if p.is_file():
            p.unlink()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="任务17 端到端工程流水线")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="配置文件路径")
    parser.add_argument("--with-anomalies", action="store_true", help="注入异常样本验证三类异常处理")
    parser.add_argument("--keep-anomalies", action="store_true", help="验证后保留异常样本文件")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config, PROJECT_ROOT)
    cfg.output_root.mkdir(parents=True, exist_ok=True)

    logger = PipelineLogger(cfg.log_file, cfg.raw["logging"]["level"])
    checkpoint = Checkpoint(
        cfg.checkpoint_file,
        enabled=bool(cfg.raw["checkpoint"]["enabled"]),
    )

    run_mode = "正常+异常" if args.with_anomalies else "正常"
    logger.log("0_启动", "OK", f"mode={run_mode}", 0, config=str(args.config))

    injected: list[dict[str, str]] = []
    if args.with_anomalies:
        injected = inject_anomalies(cfg, logger)

    try:
        read_rows, read_fail = stage_read(cfg, logger)
        classify_rows, classify_fail = stage_classify(cfg, logger, read_rows, read_fail)
        archive_rows, archive_fail, archive_stats = stage_archive(cfg, logger, classify_rows, checkpoint)
        retrieve_rows, retrieve_fail, retrieve_stats = stage_retrieve(cfg, logger)

        all_failures = read_fail + [f for f in classify_fail if f not in read_fail] + archive_fail + retrieve_fail

        write_stage_products(cfg, {
            "read": read_rows,
            "classify": classify_rows,
            "archive": archive_rows,
            "retrieve": retrieve_rows,
        })
        write_csv(
            cfg.output_root / "failed_files.csv",
            all_failures,
            ["kind", "message", "source", "detail", "timestamp"],
        )

        summary = {
            "task": "task17_pipeline",
            "run_mode": run_mode,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "config": str(args.config),
            "stages": {
                "1_读取": {"files": len(read_rows), "failures": len(read_fail)},
                "2_分类": {"files": len(classify_rows), "failures": len(classify_fail) - len(read_fail)},
                "3_归档": archive_stats,
                "4_检索": retrieve_stats,
            },
            "failure_summary": {
                "corrupt_file": sum(1 for f in all_failures if f["kind"] == "corrupt_file"),
                "unknown_category": sum(1 for f in all_failures if f["kind"] == "unknown_category"),
                "no_answer": sum(1 for f in all_failures if f["kind"] == "no_answer"),
                "total": len(all_failures),
            },
            "checkpoint": {
                "enabled": checkpoint.enabled,
                "processed_files": len(checkpoint.processed),
                "state_file": str(cfg.checkpoint_file),
            },
            "injected_anomalies": injected,
            "log_file": str(cfg.log_file),
            "status": "passed",
        }
        write_json(cfg.output_root / "pipeline_summary.json", summary)
        write_json(cfg.output_root / "pipeline_log_records.json", logger.records)

        print("\n=== 流水线完成 ===")
        for stage, stat in summary["stages"].items():
            print(f"  {stage}: {stat}")
        print(f"  异常登记: {summary['failure_summary']}")
        print(f"  断点状态: 已处理 {summary['checkpoint']['processed_files']} 份")
        print(f"  汇总: {cfg.output_root / 'pipeline_summary.json'}")
        return 0
    finally:
        if args.with_anomalies and not args.keep_anomalies:
            cleanup_anomalies(cfg)


if __name__ == "__main__":
    raise SystemExit(main())
