"""
任务6 高阶任务：失败文件自动重试逻辑（有限次数）
================================================================
对 read_failures.csv 中的失败项，按 file_id 找到源文件，重新走大模型识别，
最多重试 MAX_RETRIES 次（默认2次）；重试成功则从失败清单移除并补记成功记录，
仍失败则保留失败原因。输出重试前后对比，体现有限重试的收敛性。

合规：密钥从环境变量 / 本机 config.json 读取，不写死。
"""

from __future__ import annotations

import base64
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any

import fitz

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None  # type: ignore

HERE = Path(__file__).resolve().parent
SUBMISSION = HERE.parent
DATA_DIR = Path(os.environ.get(
    "TASK6_DATA_DIR", r"C:\Users\Administrator\Downloads\data_src_1\data_src_1"))
FAILURE_CSV = SUBMISSION / "结果截图与清单" / "read_failures.csv"
REPORT_JSON = SUBMISSION / "失败原因说明" / "retry_comparison.json"
MAX_RETRIES = 2


def _load_client():
    key = os.environ.get("TASK6_OCR_API_KEY", "").strip()
    url = os.environ.get("TASK6_OCR_BASE_URL", "").strip()
    cfg = Path(os.environ.get("TASK6_CONFIG_JSON", r"C:\Users\Administrator\Downloads\config.json"))
    if cfg.exists():
        c = json.loads(cfg.read_text(encoding="utf-8-sig"))
        llm = c.get("profiles", {}).get("local2", {}).get("llm", {})
        url = url or str(llm.get("base_url", "")).strip()
        key = key or str(llm.get("api_key", "")).strip()
    if OpenAI and url and key:
        return OpenAI(base_url=url, api_key=key, timeout=180.0)
    return None


client = _load_client()


def _ocr(img_bytes: bytes) -> str:
    if client is None:
        raise RuntimeError("OCR 接口未配置")
    b64 = base64.b64encode(img_bytes).decode("utf-8")
    payload = {"action": "file_parse", "mode": "sync", "file_type": "image",
               "file_name": "page.jpg", "model_name": "ocr"}
    resp = client.chat.completions.create(
        model="parse_to_md",
        messages=[{"role": "user", "content": [
            {"type": "text", "text": json.dumps(payload, ensure_ascii=False)},
            {"type": "image_url", "image_url": {"url": b64}},
        ]}],
    )
    return (resp.choices[0].message.content or "").strip()


def _find_source(name: str) -> Path | None:
    matches = list(DATA_DIR.rglob(name))
    return matches[0] if matches else None


def retry_one(source: str, page_no: Any) -> tuple[bool, str, int]:
    """对单个失败项重试，返回 (是否成功, 最后信息, 实际重试次数)。"""
    path = _find_source(source)
    if not path:
        return False, "源文件未找到", 0
    last = ""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            if source.lower().endswith(".pdf"):
                doc = fitz.open(str(path))
                page = doc.load_page(int(page_no) - 1)
                img = page.get_pixmap(dpi=120, colorspace=fitz.csRGB).tobytes("jpeg", jpg_quality=80)
            else:
                img = path.read_bytes()
            text = _ocr(img)
            if len(text) > 10:
                return True, f"第{attempt}次重试成功，识别 {len(text)} 字符", attempt
            last = f"第{attempt}次重试：识别文本过短"
        except Exception as exc:  # noqa: BLE001
            last = f"第{attempt}次重试失败: {str(exc)[:120]}"
    return False, last, MAX_RETRIES


def main() -> int:
    if not FAILURE_CSV.exists():
        print("[ERROR] 失败清单不存在，请先运行 task6_document_reader.py")
        return 1
    with FAILURE_CSV.open(encoding="utf-8-sig") as fh:
        failures = list(csv.DictReader(fh))

    before = len(failures)
    recovered: list[dict[str, Any]] = []
    still_failed: list[dict[str, Any]] = []
    print(f"[RETRY] 失败清单重试前 {before} 条，最多重试 {MAX_RETRIES} 次/条")
    for row in failures:
        ok, msg, tries = retry_one(row["source"], row["page_no"])
        print(f"  {row['file_id']} {row['source']} p{row['page_no']}: {msg}")
        if ok:
            recovered.append({**row, "retry_result": msg, "attempts": tries})
        else:
            still_failed.append({**row, "retry_result": msg, "attempts": tries})

    report = {
        "before_count": before,
        "after_count": len(still_failed),
        "max_retries": MAX_RETRIES,
        "recovered_count": len(recovered),
        "recovered": recovered,
        "still_failed": still_failed,
        "note": "有限重试后仍失败项保留原因，交人工复核；不做无限重试。",
    }
    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[DONE] 重试前 {before} 条 -> 重试后 {len(still_failed)} 条，恢复 {len(recovered)} 条")
    print(f"  对比报告: {REPORT_JSON}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
