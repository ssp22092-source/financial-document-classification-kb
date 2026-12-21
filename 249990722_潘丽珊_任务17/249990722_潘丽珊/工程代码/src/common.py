"""任务17 公共能力：配置加载、日志、异常分类、断点状态。

设计原则：失败可见、来源可查、人工复核。
- 配置外置：所有路径/参数来自 config/pipeline_config.json，不硬编码；密钥走环境变量。
- 日志：关键步骤记录时间、状态、耗时、来源，落盘 logs/pipeline.log。
- 异常分级：CorruptFileError / UnknownCategoryError / NoAnswerError，均登记而非静默丢弃。
"""

from __future__ import annotations

import csv
import json
import os
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator


# ---------- 异常类型：三类异常场景 ----------
class PipelineError(Exception):
    """流水线可恢复异常基类：登记后继续，不中断整条流程。"""

    kind = "pipeline_error"

    def __init__(self, message: str, *, source: str = "", detail: str = ""):
        super().__init__(message)
        self.message = message
        self.source = source
        self.detail = detail
        self.timestamp = datetime.now().isoformat(timespec="seconds")

    def as_record(self) -> dict[str, str]:
        return {
            "kind": self.kind,
            "message": self.message,
            "source": self.source,
            "detail": self.detail,
            "timestamp": self.timestamp,
        }


class CorruptFileError(PipelineError):
    """损坏文件：读取异常。"""

    kind = "corrupt_file"


class UnknownCategoryError(PipelineError):
    """未知类别：不在有效类别集合内。"""

    kind = "unknown_category"


class NoAnswerError(PipelineError):
    """无答案：证据不足，明确说明资料不足，不编造出处。"""

    kind = "no_answer"


# ---------- 配置加载 ----------
@dataclass
class Config:
    project_root: Path
    raw: dict[str, Any]

    def resolve(self, value: str) -> Path:
        """路径解析：$PROJECT_ROOT/xxx 和普通相对路径都相对项目根；绝对路径原样返回。"""
        if value.startswith("$PROJECT_ROOT"):
            rest = value[len("$PROJECT_ROOT"):].lstrip("\\/")
            return self.project_root / rest
        p = Path(value)
        if p.is_absolute():
            return p
        return self.project_root / p

    @property
    def source_dir(self) -> Path:
        return self.resolve(self.raw["paths"]["source_dir"])

    @property
    def classification_csv(self) -> Path:
        return self.resolve(self.raw["paths"]["classification_csv"])

    @property
    def chroma_db(self) -> Path:
        return self.resolve(self.raw["paths"]["chroma_db"])

    @property
    def model_dir(self) -> Path:
        # 模型权重体积大，不随包携带：优先环境变量 TASK17_MODEL_DIR，回退配置路径。
        env = os.environ.get("TASK17_MODEL_DIR")
        if env and env.strip():
            return Path(env)
        return self.resolve(self.raw["paths"]["model_dir"])

    @property
    def output_root(self) -> Path:
        return self.resolve(self.raw["output_root"])

    @property
    def valid_categories(self) -> list[str]:
        return self.raw["categories"]["valid"]

    @property
    def unknown_category(self) -> str:
        return self.raw["categories"]["unknown"]

    @property
    def log_file(self) -> Path:
        return self.resolve(self.raw["logging"]["log_file"])

    @property
    def checkpoint_file(self) -> Path:
        return self.resolve(self.raw["checkpoint"]["state_file"])


def load_config(config_path: Path, project_root: Path) -> Config:
    if not config_path.is_file():
        raise FileNotFoundError(f"配置文件不存在：{config_path}")
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    return Config(project_root=project_root, raw=raw)


# ---------- 日志 ----------
class PipelineLogger:
    """关键步骤日志：时间、阶段、状态、耗时、来源，落盘 + 内存留痕。"""

    def __init__(self, log_file: Path, level: str = "INFO"):
        self.log_file = log_file
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self.level = level
        self.records: list[dict[str, Any]] = []
        # 每次运行清空日志文件，保证本次记录干净
        self.log_file.write_text("", encoding="utf-8")

    def log(self, stage: str, status: str, source: str = "", elapsed_ms: int = 0, **extra: Any) -> None:
        rec = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "stage": stage,
            "status": status,
            "elapsed_ms": elapsed_ms,
            "source": source,
        }
        rec.update(extra)
        self.records.append(rec)
        line = (
            f"{rec['timestamp']} | {stage:<12} | {status:<8} | "
            f"{elapsed_ms:>6}ms | {source}"
        )
        if extra:
            line += " | " + json.dumps(extra, ensure_ascii=False)
        with self.log_file.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        print(line)

    @contextmanager
    def step(self, stage: str, source: str = "") -> Iterator[dict[str, Any]]:
        """上下文管理器：自动记录耗时与成功/失败状态。"""
        info: dict[str, Any] = {}
        start = time.perf_counter()
        try:
            yield info
        except PipelineError as exc:
            elapsed = int((time.perf_counter() - start) * 1000)
            self.log(stage, exc.kind.upper(), source, elapsed, message=exc.message, detail=exc.detail)
            info["error"] = exc.as_record()
        except Exception as exc:  # 未预期异常同样可见
            elapsed = int((time.perf_counter() - start) * 1000)
            self.log(stage, "UNEXPECTED", source, elapsed, error=f"{type(exc).__name__}: {exc}")
            info["error"] = {"kind": "unexpected", "message": f"{type(exc).__name__}: {exc}", "source": source}
        else:
            elapsed = int((time.perf_counter() - start) * 1000)
            # 阶段内已自行记录特殊状态（如 SKIP_RESUME / 异常已登记）时，不再重复打 OK
            if not info.get("skip_auto_log"):
                status = info.pop("status_override", "OK")
                self.log(stage, status, source, elapsed, **info)


# ---------- 断点状态：高阶任务 ----------
class Checkpoint:
    """记录已处理文件（file_id + 大小 + 修改时间），归档完成后可跳过已处理文件。"""

    def __init__(self, path: Path, enabled: bool = True):
        self.path = path
        self.enabled = enabled
        self.processed: dict[str, dict[str, Any]] = {}
        if enabled and path.is_file():
            try:
                self.processed = json.loads(path.read_text(encoding="utf-8")).get("processed", {})
            except (json.JSONDecodeError, OSError):
                self.processed = {}

    def is_processed(self, file_id: str, stat_signature: str) -> bool:
        if not self.enabled:
            return False
        rec = self.processed.get(file_id)
        return bool(rec and rec.get("signature") == stat_signature)

    def mark(self, file_id: str, stat_signature: str, target: str) -> None:
        if not self.enabled:
            return
        self.processed[file_id] = {
            "signature": stat_signature,
            "target": target,
            "processed_at": datetime.now().isoformat(timespec="seconds"),
        }

    def save(self) -> None:
        if not self.enabled:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(
                {"processed": self.processed, "updated_at": datetime.now().isoformat(timespec="seconds")},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )


def signature_of(path: Path) -> str:
    """文件签名：大小 + 修改时间，用于判断源文件是否变化。"""
    stat = path.stat()
    return f"{stat.st_size}:{int(stat.st_mtime)}"


# ---------- 通用写文件 ----------
def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
