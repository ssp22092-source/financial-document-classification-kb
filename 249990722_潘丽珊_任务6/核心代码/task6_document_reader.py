"""
任务6：数据识别应用 —— 多源异构文档统一读取脚本
================================================================
功能：
  1) 调用 python-docx 读取 Word(.docx)
  2) 调用 openpyxl 读取 Excel(.xlsx/.xls)
  3) 调用 PyMuPDF(fitz) 读取文档型 PDF；文本层极短的扫描件/图片型 PDF
     自动走内网多模态大模型 OCR 兜底（parse_to_md）
  4) 独立图片文件(.jpg/.jpeg/.png) 走内网大模型读图
  5) 生成统一 Document 记录（file_id/page_no/source/status/text_length/format）
     与读取失败清单，逐条一一对应

合规说明：
  - API 密钥不写死在代码里，按 TASK6_OCR_API_KEY / TASK6_OCR_BASE_URL 环境变量读取；
    未设置环境变量时，可回退到 Downloads/config.json 的 local2 profile（仅本机读取）。
  - 企业材料只走内网大模型地址，不外传公网。

环境：Python 3.8+ / PyMuPDF / python-docx / openpyxl
"""

from __future__ import annotations

import base64
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF
from docx import Document as DocxDocument
import openpyxl

try:
    from openai import OpenAI
except ImportError:  # 无 openai 包时仅影响 OCR，不影响文本直读
    OpenAI = None  # type: ignore


# ==================== 配置 ====================
HERE = Path(__file__).resolve().parent
SUBMISSION = HERE.parent
DATA_DIR = Path(os.environ.get(
    "TASK6_DATA_DIR",
    r"C:\Users\Administrator\Downloads\data_src_1\data_src_1",
))
SUCCESS_CSV = SUBMISSION / "结果截图与清单" / "document_records.csv"
FAILURE_CSV = SUBMISSION / "结果截图与清单" / "read_failures.csv"

# 图片型资料判定阈值：文本层字符数低于该值视为扫描件/图片页
MIN_TEXT_LEN = 10


def _load_llm_config() -> tuple[str, str]:
    """读取内网大模型地址和密钥：环境变量优先，回退本机 config.json，均不写死。"""
    api_key = os.environ.get("TASK6_OCR_API_KEY", "").strip()
    base_url = os.environ.get("TASK6_OCR_BASE_URL", "").strip()
    if api_key and base_url:
        return base_url, api_key

    cfg_path = Path(os.environ.get(
        "TASK6_CONFIG_JSON",
        r"C:\Users\Administrator\Downloads\config.json",
    ))
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        llm = cfg.get("profiles", {}).get("local2", {}).get("llm", {})
        base_url = base_url or str(llm.get("base_url", "")).strip()
        api_key = api_key or str(llm.get("api_key", "")).strip()
    if not base_url or not api_key:
        print("[ WARN ] 未配置 OCR 接口，图片型资料将登记为 OCR 不可用失败。")
    return base_url, api_key


BASE_URL, API_KEY = _load_llm_config()
ocr_client = (
    OpenAI(base_url=BASE_URL, api_key=API_KEY, timeout=180.0)
    if (OpenAI and BASE_URL and API_KEY)
    else None
)

success_records: list[dict[str, Any]] = []
failure_records: list[dict[str, Any]] = []


def _ok(file_id: str, source: str, page_no: Any, text_length: int, fmt: str) -> None:
    success_records.append({
        "file_id": file_id, "page_no": page_no, "source": source,
        "status": "success", "text_length": text_length, "format": fmt,
    })


def _fail(file_id: str, source: str, page_no: Any, reason: str) -> None:
    failure_records.append({
        "file_id": file_id, "source": source, "page_no": page_no,
        "error_reason": reason,
    })


def _ocr_image_bytes(img_bytes: bytes, file_type: str = "image") -> str:
    """内网多模态大模型读图：传纯 base64（去掉 data:image/... 前缀）。"""
    if ocr_client is None:
        raise RuntimeError("OCR 接口未配置（TASK6_OCR_API_KEY / TASK6_OCR_BASE_URL）")
    b64 = base64.b64encode(img_bytes).decode("utf-8")
    payload = {
        "action": "file_parse", "mode": "sync",
        "file_type": file_type,
        "file_name": "page.jpg" if file_type == "pdf" else "image.jpg",
        "model_name": "ocr",
    }
    response = ocr_client.chat.completions.create(
        model="parse_to_md",
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": json.dumps(payload, ensure_ascii=False)},
                {"type": "image_url", "image_url": {"url": b64}},
            ],
        }],
    )
    return (response.choices[0].message.content or "").strip()


def process_docx(file_path: Path, file_id: str) -> None:
    """Word：python-docx 读取段落 + 表格文本。"""
    try:
        doc = DocxDocument(str(file_path))
        text_length = sum(len(p.text.strip()) for p in doc.paragraphs)
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    text_length += len(cell.text.strip())
        _ok(file_id, file_path.name, 1, text_length, "docx")
        print(f"  [OK] Word: {file_path.name} ({text_length} chars)")
    except Exception as exc:  # noqa: BLE001
        _fail(file_id, file_path.name, "", f"Word读取失败: {exc}")


def process_xlsx(file_path: Path, file_id: str) -> None:
    """Excel：openpyxl 按 Sheet 逐表统计文本量。"""
    try:
        wb = openpyxl.load_workbook(str(file_path), data_only=True)
        for idx, sheet_name in enumerate(wb.sheetnames):
            sheet = wb[sheet_name]
            text_length = sum(
                len(str(cell))
                for row in sheet.iter_rows(values_only=True)
                for cell in row
                if cell is not None
            )
            _ok(file_id, file_path.name, f"Sheet_{idx + 1}", text_length, "xlsx")
        print(f"  [OK] Excel: {file_path.name} ({len(wb.sheetnames)} sheets)")
    except Exception as exc:  # noqa: BLE001
        _fail(file_id, file_path.name, "", f"Excel读取失败: {exc}")


def process_pdf(file_path: Path, file_id: str) -> None:
    """PDF：文本层直读；文本极短的扫描件/图片页走大模型 OCR 兜底。"""
    try:
        doc = fitz.open(str(file_path))
        for page_num in range(len(doc)):
            page = doc.load_page(page_num)
            text = page.get_text().strip()
            if len(text) >= MIN_TEXT_LEN:
                _ok(file_id, file_path.name, page_num + 1, len(text), "pdf")
                continue

            # 图片型 PDF：渲染成 JPEG 后走内网大模型读图
            print(f"  [OCR] 图片型PDF -> 大模型读图: {file_path.name} 第{page_num + 1}页")
            try:
                pix = page.get_pixmap(dpi=120, colorspace=fitz.csRGB)
                img_bytes = pix.tobytes("jpeg", jpg_quality=80)
                ocr_text = _ocr_image_bytes(img_bytes, file_type="image")
                if len(ocr_text) > MIN_TEXT_LEN:
                    _ok(file_id, file_path.name, page_num + 1, len(ocr_text), "pdf_ocr")
                else:
                    raise ValueError("OCR返回文本过短")
            except Exception as ocr_err:  # noqa: BLE001
                _fail(file_id, file_path.name, page_num + 1,
                      f"图片PDF，OCR兜底失败: {ocr_err}")
    except Exception as exc:  # noqa: BLE001
        _fail(file_id, file_path.name, "", f"PDF文件损坏: {exc}")


def process_image(file_path: Path, file_id: str) -> None:
    """独立图片文件：走内网大模型读图（file_type=image）。"""
    try:
        raw = file_path.read_bytes()
        ocr_text = _ocr_image_bytes(raw, file_type="image")
        if len(ocr_text) > MIN_TEXT_LEN:
            _ok(file_id, file_path.name, 1, len(ocr_text), "image_ocr")
            print(f"  [OK] 图片读图: {file_path.name} ({len(ocr_text)} chars)")
        else:
            raise ValueError("图片识别返回文本过短")
    except Exception as exc:  # noqa: BLE001
        _fail(file_id, file_path.name, 1, f"图片读图失败: {exc}")


def main() -> int:
    if not DATA_DIR.exists():
        print(f"[ERROR] 找不到数据目录: {DATA_DIR}")
        return 1

    success_records.clear()
    failure_records.clear()
    counter = 1
    print(f"[START] 扫描数据目录: {DATA_DIR}")

    for root, _dirs, files in os.walk(DATA_DIR):
        for name in sorted(files):
            path = Path(root) / name
            file_id = f"F{counter:03d}"
            lower = name.lower()
            if lower.endswith(".docx"):
                process_docx(path, file_id)
            elif lower.endswith((".xlsx", ".xls")):
                process_xlsx(path, file_id)
            elif lower.endswith(".pdf"):
                process_pdf(path, file_id)
            elif lower.endswith((".jpg", ".jpeg", ".png")):
                process_image(path, file_id)  # 图片型资料走大模型读图
            else:
                print(f"  [SKIP] 不支持的格式: {name}")
                continue
            counter += 1

    SUCCESS_CSV.parent.mkdir(parents=True, exist_ok=True)
    with SUCCESS_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=[
            "file_id", "page_no", "source", "status", "text_length", "format"])
        writer.writeheader()
        writer.writerows(success_records)
    with FAILURE_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=[
            "file_id", "source", "page_no", "error_reason"])
        writer.writeheader()
        writer.writerows(failure_records)

    print("\n" + "=" * 50)
    print(f"[DONE] 扫描文件 {counter - 1} 个")
    print(f"  成功记录 {len(success_records)} 条 -> {SUCCESS_CSV.name}")
    print(f"  失败记录 {len(failure_records)} 条 -> {FAILURE_CSV.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
