"""任务3主程序：对5份示例执行 JSON 类型判断，生成结果与二维评估表。

用法：
    python src/run_task3.py

输出（写到 ../task3_run）：
    - classification_results.json  5份示例的结构化判断结果
    - evaluation_2d.csv            格式/事实二维评估表
    - failures.json                失败清单（逐条原因，无静默丢弃）
    - report.md                    结果说明
"""

from __future__ import annotations

import csv
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent          # 结构化llm_client与提示词v1/
SUBMISSION = HERE.parent                        # 潘丽珊_249990722/
RUN = SUBMISSION / "5份示例的JSON类型判断结果"
sys.path.insert(0, str(HERE))

from structured_llm_client import StructuredLLMClient, ALLOWED_CATEGORIES  # noqa: E402

DATA_ROOT = Path(r"C:\Users\Administrator\Downloads\分类结果(2)\分类结果")
CONFIG_JSON = Path(r"C:\Users\Administrator\Downloads\config.json")
PROFILE = "local2"
# 配置里的 model=deepseek-v4-flash 在当前服务端不存在；实测可用模型为 Qwen3.6-35B
MODEL_OVERRIDE = "Qwen3.6-35B"
PROMPT_FILE = HERE / "prompt_v1.txt"

# 5份示例：4份类别明确 + 1份 Mock 占位（应判未知，用于演示事实维度）
SAMPLES = [
    {"file_id": "F001", "rel": "01-征信报告/个人征信（详版）/sui_236303471613784064.md", "expected": "01-征信报告"},
    {"file_id": "F002", "rel": "03-财务报告/财务报表（合并报表）/sui_230214724466257920.md", "expected": "03-财务报告"},
    {"file_id": "F003", "rel": "05-经营证照/营业执照/228811905829572608.md", "expected": "05-经营证照"},
    {"file_id": "F004", "rel": "07-审计报告/审计报告/sui_235955514435203072.md", "expected": "07-审计报告"},
    {"file_id": "F005", "rel": "11-未知/未知/230518155539312640.md", "expected": "11-未知"},
]


def read_prompt() -> str:
    """提取 prompt_v1.txt 中 system prompt 部分（去掉文档头说明）。"""
    text = PROMPT_FILE.read_text(encoding="utf-8")
    marker = "你是银行资料文档分类器"
    idx = text.find(marker)
    return text[idx:].strip() if idx >= 0 else text.strip()


def main() -> int:
    RUN.mkdir(parents=True, exist_ok=True)
    prompt = read_prompt()
    client = StructuredLLMClient.from_config(
        CONFIG_JSON, PROFILE, prompt, model_override=MODEL_OVERRIDE,
        max_retries=2, timeout=180, use_response_format=False, disable_thinking=True,
    )

    records = []
    for sample in SAMPLES:
        path = DATA_ROOT / sample["rel"]
        content = path.read_text(encoding="utf-8", errors="ignore") if path.is_file() else ""
        result = client.classify(
            file_id=sample["file_id"],
            filename=path.name,
            content=content,
            expected_category=sample["expected"],
        )
        rec = result.as_dict()
        rec["filename"] = path.name
        rec["source_rel"] = sample["rel"]
        # 事实正确 = 格式合法 且 类别与人工判断一致
        rec["fact_matches_human"] = (
            rec["format_valid"] and rec["category"] == rec["expected_category"]
        )
        records.append(rec)
        print(
            f"{sample['file_id']} {path.name}: "
            f"category={rec['category']} expect={rec['expected_category']} "
            f"format={rec['format_valid']} fact={rec['fact_valid']} "
            f"match={rec['fact_matches_human']} attempts={rec['attempts']}"
        )

    # 落盘 JSON 结果
    (RUN / "classification_results.json").write_text(
        json.dumps({
            "task": "task3_classification",
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "profile": PROFILE,
            "model": client.model,
            "prompt_version": "v1",
            "records": records,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 二维评估表
    with (RUN / "evaluation_2d.csv").open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["file_id", "文件名", "预期类别(人工)", "模型类别", "JSON格式合法", "格式错误",
                    "事实判断正确", "事实错误", "与人工一致", "重试次数", "失败原因"])
        for r in records:
            w.writerow([r["file_id"], r["filename"], r["expected_category"], r["category"],
                        r["format_valid"], r["format_error"], r["fact_valid"], r["fact_error"],
                        r["fact_matches_human"], r["attempts"], r["failure_reason"]])

    # 失败清单（逐条原因，无静默丢弃）
    client.save_failures(RUN / "失败清单.json")

    # 统计
    fmt_ok = sum(1 for r in records if r["format_valid"])
    fact_ok = sum(1 for r in records if r["fact_matches_human"])
    report = [
        "# 任务3 五份示例 JSON 类型判断结果",
        f"生成时间：{datetime.now().isoformat(timespec='seconds')}",
        f"模型：{client.model}（profile={PROFILE}）｜提示词：v1（Few-shot，{len(prompt)} 字）",
        "",
        "## 结果概览",
        f"- 示例数：{len(records)}",
        f"- JSON 格式合法：{fmt_ok}/{len(records)}",
        f"- 事实判断正确（与人工一致）：{fact_ok}/{len(records)}",
        f"- 失败清单：{len(client.failures)} 条（见 失败清单.json）",
        "",
        "## 逐份结果",
    ]
    for r in records:
        report.append(
            f"- **{r['file_id']} {r['filename']}**：category={r['category']}（预期 {r['expected_category']}），"
            f"status={r['status']}，格式合法={r['format_valid']}，事实正确={r['fact_matches_human']}，"
            f"重试={r['attempts']}"
        )
        report.append(f"  - reason：{r['reason']}")
    report += [
        "",
        "## 说明",
        "- 格式合法：JSON 可解析、字段齐全、类型正确、status 取值合法。",
        "- 事实正确：category 属于统一类别集合且与人工标注一致（两者分开记录，互不等价）。",
        "- 失败不静默丢弃：解析/校验失败经有限重试后写入 failures.json，逐条登记原因。",
    ]
    (RUN / "report.md").write_text("\n".join(report) + "\n", encoding="utf-8")

    print(f"\n格式合法 {fmt_ok}/{len(records)}，事实正确 {fact_ok}/{len(records)}，失败 {len(client.failures)} 条")
    print(f"结果：{RUN / 'classification_results.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
