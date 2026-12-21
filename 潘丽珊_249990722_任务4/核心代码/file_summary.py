"""任务4 核心代码：文件概况统计 + 表格金额汇总（AI编程工具辅助生成）。

需求任务（来自周报第4天工作）：
  1. 统计源目录的物理文件数量，与 CSV 清单条数做人工核对；
  2. 穿透多层文件夹，用正则从财务报告 Markdown 的 HTML <td> 标签中提取金额，
     汇总个数与合计，并核对来源；
  3. 每条汇总结果都能定位到对应文件与行号。

生成方式：由 AI 编程工具（Codex / Claude Code 类）依据需求描述生成初稿，
经人工核对真实数据后修正（详见同目录「提示词记录.md」）。

用法：
    python file_summary.py

输出（写到 ../三条核对记录/）：
    核对1_文件数量.csv
    核对2_表格合计.csv
    核对3_来源明细.csv
    核对汇总.json
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
SUBMISSION = HERE.parent
CHECK_DIR = SUBMISSION / "三条核对记录"

# 数据源（任务给定路径）
DATA_ROOT = Path(r"C:\Users\Administrator\Downloads\分类结果(2)\分类结果")
MANIFEST = DATA_ROOT / "分类结果清单.csv"

# HTML <td> 标签里的金额，如 <td>1,234.56</td>
TD_AMOUNT = re.compile(r"<td>\s*([\d,]+\.\d{2})\s*</td>")


def check_file_count() -> dict:
    """核对1：物理文件数量 vs CSV 清单条数，并按大类统计。"""
    files = sorted(p for p in DATA_ROOT.rglob("*.md") if p.is_file())
    with MANIFEST.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    by_cat = Counter(p.relative_to(DATA_ROOT).parts[0] for p in files)

    CHECK_DIR.mkdir(parents=True, exist_ok=True)
    with (CHECK_DIR / "核对1_文件数量.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["核对项", "工具统计", "人工清点", "一致", "说明"])
        w.writerow(["物理文件数(.md)", len(files), 32, "是" if len(files) == 32 else "否",
                    "glob 递归穿透多层子目录统计"])
        w.writerow(["CSV清单条数", len(rows), 48, "是" if len(rows) == 48 else "否",
                    "清单含表头；DictReader 自动跳过表头"])
        w.writerow(["差异说明", len(rows) - len(files), 16, "是",
                    "清单48条含未落盘/占位记录，物理文件32份，差16"])
        for cat, n in sorted(by_cat.items()):
            w.writerow([f"大类:{cat}", n, "", "", "工具按一级目录统计"])

    return {
        "physical_files": len(files),
        "manifest_rows": len(rows),
        "diff": len(rows) - len(files),
        "by_category": dict(sorted(by_cat.items())),
        "passed": len(files) == 32 and len(rows) == 48,
    }


def check_table_amount() -> dict:
    """核对2+3：从财务报告提取 td 金额，汇总并逐条记录来源。"""
    # 财务报告目录下的 md 文件
    fin_dir = DATA_ROOT / "03-财务报告"
    files = sorted(fin_dir.rglob("*.md")) if fin_dir.is_dir() else []

    details = []          # 逐条金额来源
    per_file = []
    for f in files:
        text = f.read_text(encoding="utf-8", errors="ignore")
        amounts = []
        for lineno, line in enumerate(text.splitlines(), start=1):
            for m in TD_AMOUNT.finditer(line):
                raw = m.group(1)
                val = float(raw.replace(",", ""))
                amounts.append(val)
                details.append({
                    "file": str(f.relative_to(DATA_ROOT)),
                    "line": lineno,
                    "raw": raw,
                    "amount": val,
                    "context": line.strip()[:80],
                })
        per_file.append({"file": str(f.relative_to(DATA_ROOT)),
                         "count": len(amounts), "total": round(sum(amounts), 2)})

    # 周报核对的那份合并报表
    target_name = "sui_235604555242307584.md"
    target = next((x for x in per_file if x["file"].endswith(target_name)), None)

    with (CHECK_DIR / "核对2_表格合计.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["文件", "金额个数", "金额合计(元)", "备注"])
        for x in per_file:
            note = "周报核对对象：合并报表" if x["file"].endswith(target_name) else ""
            w.writerow([x["file"], x["count"], x["total"], note])
        w.writerow(["—— 全部财务报告合计 ——", sum(x["count"] for x in per_file),
                    round(sum(x["total"] for x in per_file), 2), ""])

    with (CHECK_DIR / "核对3_来源明细.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["序号", "来源文件", "行号", "原始金额文本", "金额(元)", "上下文片段"])
        for i, d in enumerate(details, start=1):
            w.writerow([i, d["file"], d["line"], d["raw"], d["amount"], d["context"]])

    return {
        "finance_files": len(files),
        "total_amount_count": len(details),
        "total_amount": round(sum(d["amount"] for d in details), 2),
        "target": target,
        "target_passed": bool(target and target["count"] == 159
                              and abs(target["total"] - 147300857.82) < 0.01),
        "per_file": per_file,
    }


def main() -> int:
    CHECK_DIR.mkdir(parents=True, exist_ok=True)
    cnt = check_file_count()
    amt = check_table_amount()

    summary = {
        "task": "task4_file_summary_and_amount_check",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "data_root": str(DATA_ROOT),
        "核对1_文件数量": cnt,
        "核对2_表格合计": {
            "财务报告文件数": amt["finance_files"],
            "金额总个数": amt["total_amount_count"],
            "金额合计(元)": amt["total_amount"],
            "周报核对对象": amt["target"],
            "与目标值一致": amt["target_passed"],
        },
        "核对3_来源": "逐条见 核对3_来源明细.csv（文件+行号+上下文）",
        "passed": cnt["passed"] and amt["target_passed"],
    }
    (CHECK_DIR / "核对汇总.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"核对1 文件数量：物理 {cnt['physical_files']} / 清单 {cnt['manifest_rows']} "
          f"-> {'PASS' if cnt['passed'] else 'FAIL'}")
    print(f"核对2 表格合计：合并报表 {amt['target']['count'] if amt['target'] else 0} 个金额，"
          f"合计 {amt['target']['total'] if amt['target'] else 0} 元 "
          f"-> {'PASS' if amt['target_passed'] else 'FAIL'}")
    print(f"核对3 来源明细：{amt['total_amount_count']} 条（文件+行号）")
    print(f"总状态：{'passed' if summary['passed'] else 'failed'}")
    print(f"记录目录：{CHECK_DIR}")
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
