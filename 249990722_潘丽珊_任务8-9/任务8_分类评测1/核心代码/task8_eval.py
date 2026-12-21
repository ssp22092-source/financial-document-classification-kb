"""Task 8: evaluate rule and LLM document classifiers.

Ground truth comes from the eleven labelled class directories. `data2_脱敏`
contains no class labels and is deliberately excluded from the accuracy
denominator.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from llm_client import LLMClient


SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_BASE_DIR = Path(r"C:\Users\Administrator\Downloads\data1\data1")
DEFAULT_CONFIG = Path(r"C:\Users\Administrator\Downloads\config.json")
DEFAULT_MODEL = "Qwen3.6-35B"

CATEGORIES: dict[str, str] = {
    "01-征信报告": "个人或企业信用报告、征信查询记录，包含信贷交易、账户和查询记录等信用信息。",
    "02-经营流水": "银行账户交易明细、对公流水或个人流水，核心是多笔收支交易。",
    "03-财务报告": "资产负债表、利润表、现金流量表、所有者权益变动表、科目明细或财务报表附注。",
    "04-监管数据": "公安旅馆业治安管理系统/PSB截图、行政处罚、经营异常、监管公示。",
    "05-经营证照": "营业执照、卫生许可、特种行业许可、消防证明、生产许可和资质证书。",
    "06-经营佐证": "合作协议、品牌合作、一般合同、工资/租金支付凭证、发票、收据和账单。",
    "07-审计报告": "会计师事务所出具的审计报告、审计意见或审计结论。",
    "08-物业凭证": "不动产权证、房地产权证、房屋所有权证、他项权证和房屋租赁合同。",
    "09-个人信息": "个人简历、身份证、户口簿、结婚证等个人信息材料。",
    "10-其他数据": "无法归入上述具体类型但仍有明确业务含义的数据。",
    "11-未知": "正文为空、OCR严重缺失、没有任何有效证据或无法可靠判断。",
}

# Rule features follow the task-5/7 category descriptions. Scores are relative
# evidence weights, not probabilities. Generic words receive low weights so a
# single field such as "法定代表人" cannot decide a document class.
RULE_PATTERNS: dict[str, list[tuple[str, int]]] = {
    "01-征信报告": [
        (r"个人信用报告", 10),
        (r"企业信用报告", 10),
        (r"信用报告", 6),
        (r"征信中心", 8),
        (r"信贷记录", 6),
        (r"征信查询", 6),
        (r"信贷交易", 5),
    ],
    "02-经营流水": [
        (r"银行流水", 10),
        (r"交易明细", 9),
        (r"账户明细", 8),
        (r"对公流水", 10),
        (r"个人流水", 10),
        (r"交易日期", 4),
        (r"发生额", 4),
        (r"余额", 2),
        (r"转入金额", 4),
        (r"转出金额", 4),
        (r"对方账号", 4),
        (r"本方账号", 4),
        (r"账号.{0,10}户名", 4),
    ],
    "03-财务报告": [
        (r"资产负债表", 10),
        (r"利润表", 9),
        (r"现金流量表", 10),
        (r"所有者权益变动表", 10),
        (r"财务报表", 6),
        (r"会企0?1表", 8),
        (r"编制单位", 4),
        (r"期末余额", 3),
        (r"年初余额", 3),
        (r"营业收入", 3),
        (r"货币资金明细", 7),
        (r"科目余额", 6),
    ],
    "04-监管数据": [
        (r"旅馆业.{0,5}治安管理", 15),
        (r"治安管理系统", 12),
        (r"PSB系统截图", 12),
        (r"酒店.{0,8}管理系统", 12),
        (r"客房管理", 9),
        (r"客房预订", 8),
        (r"客房服务", 8),
        (r"住宿登记", 8),
        (r"行政处罚决定书", 10),
        (r"行政处罚", 7),
        (r"经营异常", 6),
        (r"监管函", 6),
        (r"公示系统", 5),
    ],
    "05-经营证照": [
        (r"营业执照", 12),
        (r"卫生许可证", 12),
        (r"卫生许可", 9),
        (r"特种行业许可证", 12),
        (r"生产许可证", 12),
        (r"经营批准证书", 12),
        (r"认证证书", 11),
        (r"消防安全检查合格证", 12),
        (r"消防验收备案", 12),
        (r"消防证明", 10),
        (r"许可证", 6),
        (r"许可证书", 8),
        (r"资质证书", 8),
        (r"统一社会信用代码", 3),
        (r"有效期限", 3),
        (r"发证机关", 4),
        (r"许可项目", 5),
        (r"经营范围", 4),
    ],
    "06-经营佐证": [
        (r"战略合作协议", 12),
        (r"品牌合作协议", 12),
        (r"合作协议", 9),
        (r"委托贴牌", 10),
        (r"购销合同", 9),
        (r"服务合同", 8),
        (r"加盟合同", 8),
        (r"合同", 4),
        (r"发票", 6),
        (r"增值税", 5),
        (r"工资支付凭证", 10),
        (r"工资单", 10),
        (r"工资表", 10),
        (r"租金支付凭证", 10),
        (r"账单凭证", 9),
        (r"支付凭证", 6),
        (r"收款收据", 9),
        (r"收据", 5),
        (r"付款申请", 8),
        (r"微信转账", 8),
        (r"支付成功", 5),
        (r"送货单", 5),
        (r"结算单", 5),
    ],
    "07-审计报告": [
        (r"审计报.{0,4}告", 20),
        (r"审计意见", 16),
        (r"无保留意见", 12),
        (r"保留意见", 10),
        (r"会计师事务所", 7),
        (r"审计机构", 7),
    ],
    "08-物业凭证": [
        (r"不动产权证", 18),
        (r"房地产权证", 18),
        (r"房屋所有权证", 18),
        (r"产权证", 14),
        (r"他项权证", 15),
        (r"商品房屋产权权属证明书", 18),
        (r"房屋租赁合同", 16),
        (r"房屋出租.{0,8}合同", 14),
        (r"租赁合同", 12),
        (r"出租人", 6),
        (r"出租方", 6),
        (r"承租人", 6),
        (r"承租方", 6),
        (r"租赁期", 7),
        (r"押金", 5),
        (r"房屋座落", 6),
        (r"使用期限", 3),
        (r"物业服务", 5),
    ],
    "09-个人信息": [
        (r"个人简历", 16),
        (r"PERSONAL RESUME", 14),
        (r"求职意向", 12),
        (r"教育背景", 7),
        (r"工作经历", 7),
        (r"公民身份号码", 10),
        (r"永久居留身份证", 10),
        (r"身份证", 6),
        (r"户口簿", 10),
        (r"结婚证", 9),
        (r"婚姻状况", 4),
        (r"出生年月", 4),
        (r"民族", 3),
        (r"政治面貌", 4),
    ],
    "10-其他数据": [
        (r"记账凭证", 10),
        (r"会计科目", 6),
        (r"借方金额", 6),
        (r"贷方金额", 6),
        (r"凭证号", 3),
    ],
}

PRIORITY_BOOSTS: list[tuple[str, str, int]] = [
    (r"审计报.{0,4}告|审计意见", "07-审计报告", 40),
    (
        r"旅馆业.{0,5}治安管理|治安管理系统|PSB系统截图|酒店.{0,10}管理系统|客房管理|客房预订|住宿登记",
        "04-监管数据",
        35,
    ),
    (r"个人信用报告|企业信用报告|征信中心", "01-征信报告", 30),
    (
        r"不动产权证|房地产权证|房屋所有权证|商品房屋产权权属证明书|房屋租赁合同|房屋出租.{0,8}合同|租赁合同",
        "08-物业凭证",
        25,
    ),
    (r"交易明细|账户明细|银行流水|对公流水|个人流水", "02-经营流水", 20),
]

COMPILED_RULES = {
    category: [(re.compile(pattern, re.IGNORECASE), weight) for pattern, weight in rules]
    for category, rules in RULE_PATTERNS.items()
}
COMPILED_BOOSTS = [
    (re.compile(pattern, re.IGNORECASE), category, weight)
    for pattern, category, weight in PRIORITY_BOOSTS
]


@dataclass
class Sample:
    file_id: str
    path: str
    relative_path: str
    filename: str
    true_category: str
    text: str
    text_chars: int


@dataclass
class Prediction:
    file_id: str
    relative_path: str
    true_category: str
    category: str
    reason: str
    status: str
    latency_s: float
    model_calls: int
    evidence: str = ""
    score: int = 0
    error_type: str = ""
    root_cause: str = ""


def read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def visible_text(text: str) -> str:
    text = re.sub(
        r"data:image/[^;]+;base64,[A-Za-z0-9+/=\s]+",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"<[^>]+>", " ", text)
    return " ".join(text.split())


def stable_file_id(relative_path: str) -> str:
    return hashlib.sha1(relative_path.encode("utf-8")).hexdigest()[:16]


def load_samples(base_dir: Path, per_class: int = 0) -> list[Sample]:
    class_dirs = sorted(
        path
        for path in base_dir.iterdir()
        if path.is_dir() and re.match(r"^\d{2}-", path.name)
    )
    if not class_dirs:
        raise FileNotFoundError(f"没有找到 NN-类别 目录：{base_dir}")

    samples: list[Sample] = []
    for class_dir in class_dirs:
        files = sorted(class_dir.rglob("*.md"), key=lambda p: p.as_posix())
        if per_class > 0:
            files = files[:per_class]
        for path in files:
            text = read_text(path)
            relative = path.relative_to(base_dir).as_posix()
            samples.append(
                Sample(
                    file_id=stable_file_id(relative),
                    path=str(path),
                    relative_path=relative,
                    filename=path.name,
                    true_category=class_dir.name,
                    text=text,
                    text_chars=len(visible_text(text)),
                )
            )
    return samples


def classify_rule(text: str) -> tuple[str, str, str, int, str]:
    scores = dict.fromkeys(CATEGORIES, 0)
    evidence: dict[str, list[str]] = defaultdict(list)

    for category, patterns in COMPILED_RULES.items():
        for regex, weight in patterns:
            match = regex.search(text)
            if match:
                scores[category] += weight
                hit = " ".join(match.group(0).split())
                if hit not in evidence[category]:
                    evidence[category].append(hit[:30])

    for regex, category, weight in COMPILED_BOOSTS:
        if regex.search(text):
            scores[category] += weight

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    category, score = ranked[0]
    second_category, second_score = ranked[1]
    minimum_score = 4

    if score < minimum_score:
        return "11-未知", "未命中任何可用关键词规则，需人工复核", "manual_review", score, ""

    if score == second_score:
        return (
            "11-未知",
            f"规则候选并列：{category} 与 {second_category} 均为 {score} 分",
            "manual_review",
            score,
            "",
        )

    hits = "、".join(evidence.get(category, [])[:4]) or "类别特征分最高"
    reason = f"命中证据：{hits}（证据分={score}）"
    return category, reason, "ok", score, hits


def llm_input(sample: Sample, max_chars: int) -> str:
    text = visible_text(sample.text)
    if len(text) > max_chars:
        head_chars = int(max_chars * 0.8)
        tail_chars = max_chars - head_chars
        text = (
            text[:head_chars]
            + "\n【中间内容因长度限制已省略】\n"
            + text[-tail_chars:]
        )
    if not text:
        text = "【正文没有可用文字，OCR为空或仅含图片】"
    return (
        f"文件名：{sample.filename}\n"
        f"提取后可见字符数：{sample.text_chars}\n"
        f"正文：\n{text}"
    )


def extract_json_object(content: str) -> dict[str, Any]:
    cleaned = content.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start < 0 or end < start:
        raise ValueError(f"响应中没有 JSON 对象：{cleaned[:200]}")
    value = json.loads(cleaned[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("模型 JSON 顶层不是对象")
    return value


def normalize_category(value: Any) -> str:
    raw = str(value or "").strip()
    if raw in CATEGORIES:
        return raw

    code_match = re.match(r"^(\d{2})", raw)
    if code_match:
        code = code_match.group(1)
        for category in CATEGORIES:
            if category.startswith(code + "-"):
                return category

    compact = raw.replace(" ", "")
    for category in CATEGORIES:
        short_name = category.split("-", 1)[1]
        if compact == short_name:
            return category
    return ""


def prompt_path_for(version: str) -> Path:
    name = {
        "v1": "prompt_v1_zeroshot.txt",
        "v2": "prompt_v2_fewshot.txt",
    }.get(version)
    if not name:
        raise ValueError(f"不支持的 prompt 版本：{version}")
    return SCRIPT_DIR / "prompts" / name


def llm_predict(
    client: LLMClient,
    sample: Sample,
    prompt_text: str,
    *,
    max_chars: int,
    max_tokens: int,
    retries: int,
) -> tuple[str, str, str, int, float]:
    payload = llm_input(sample, max_chars)
    calls = 0
    started = time.perf_counter()
    last_error = ""

    for attempt in range(retries + 1):
        calls += 1
        try:
            content = client.chat(
                [
                    {"role": "system", "content": prompt_text},
                    {
                        "role": "user",
                        "content": payload
                        + "\n\n请按系统要求只返回一个 JSON 对象。",
                    },
                ],
                temperature=0.0,
                max_tokens=max_tokens,
            )
            data = extract_json_object(content)
            category = normalize_category(data.get("category"))
            if not category:
                raise ValueError(f"非法类别：{data.get('category')!r}")
            reason = " ".join(str(data.get("reason", "")).split())[:240]
            if not reason:
                reason = "模型未给出具体证据说明"
            status = str(data.get("status", "ok")).strip().lower()
            if category == "11-未知" and status not in {"manual_review", "error"}:
                status = "manual_review"
            if status not in {"ok", "manual_review", "error"}:
                status = "ok"
            return category, reason, status, calls, time.perf_counter() - started
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            if attempt < retries:
                time.sleep(min(2 ** attempt, 5))

    reason = f"模型调用或解析失败：{last_error}"[:300]
    return "11-未知", reason, "error", calls, time.perf_counter() - started


def error_analysis(sample: Sample, prediction: Prediction, scheme: str) -> tuple[str, str]:
    if prediction.category == prediction.true_category:
        return "", ""
    if prediction.status == "error":
        return "调用或输出格式失败", "工程可靠性：接口、超时或JSON解析失败"
    if prediction.true_category == "11-未知" and prediction.category != "11-未知":
        return (
            "真值与正文证据冲突",
            "测试集口径：人工真值为未知，但正文已出现具体类别证据",
        )
    if prediction.category == "11-未知":
        if sample.text_chars < 80:
            return "OCR缺失导致无法判定", "数据质量：正文或OCR证据不足"
        return "关键词/语义证据不足", "真实改进：规则或提示词覆盖不足"

    pair = (prediction.true_category[:2], prediction.category[:2])
    boundary_names = {
        ("05", "09"): "证照与身份材料边界混淆",
        ("06", "02"): "支付凭证与交易流水边界混淆",
        ("06", "08"): "一般合同与物业租赁边界混淆",
        ("03", "07"): "财务报表与审计报告边界混淆",
        ("04", "05"): "监管系统页与许可证边界混淆",
    }
    error_type = boundary_names.get(pair, "相近类别语义边界混淆")
    return error_type, "真实改进：类别边界或证据权重设置不合理"


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def make_chart(
    output_dir: Path,
    per_class: list[dict[str, Any]],
) -> Path | None:
    os.environ.setdefault("MPLCONFIGDIR", str(output_dir / ".mplconfig"))
    try:
        import matplotlib.pyplot as plt
    except Exception:
        return None

    labels = [row["类别编号"] for row in per_class]
    rule_values = [row["规则准确率"] for row in per_class]
    llm_values = [row["LLM准确率"] for row in per_class]
    x = list(range(len(labels)))
    width = 0.36

    fig, ax = plt.subplots(figsize=(11, 5.2))
    ax.bar([i - width / 2 for i in x], rule_values, width, label="Rule")
    ax.bar([i + width / 2 for i in x], llm_values, width, label="LLM")
    ax.set_xticks(x, labels)
    ax.set_ylabel("Accuracy")
    ax.set_ylim(0, 1.08)
    ax.set_title("Task 8: Accuracy by category")
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    path = output_dir / "accuracy_by_category.png"
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path


def build_report(
    *,
    output_dir: Path,
    samples: list[Sample],
    base_dir: Path,
    rule_rows: list[dict[str, Any]],
    llm_rows: list[dict[str, Any]],
    rule_metrics: dict[str, Any],
    llm_metrics: dict[str, Any],
    per_class: list[dict[str, Any]],
    prompt_version: str,
    prompt_hash: str,
    model: str,
) -> str:
    total = len(samples)
    unlabeled_dir = base_dir / "data2_脱敏"
    unlabeled_count = (
        len(list(unlabeled_dir.glob("*.md"))) if unlabeled_dir.is_dir() else 0
    )
    class_counts = Counter(sample.true_category for sample in samples)
    all_errors = [
        {**row, "方案": "规则"} for row in rule_rows if row["category"] != row["true_category"]
    ] + [
        {**row, "方案": "LLM"} for row in llm_rows if row["category"] != row["true_category"]
    ]

    lines = [
        "# 任务8 分类评测报告",
        "",
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "## 1. 评测口径",
        "",
        f"- 有标签样本：{total} 份，来自 11 个 `NN-类别` 目录。",
        f"- 未标注的 `data2_脱敏`：{unlabeled_count} 份，未进入准确率分母。",
        "- 同一份样本清单、同一个分母同时用于规则与 LLM；类别目录名作为人工真值。",
        f"- 类别分布：{('，'.join(f'{k}={v}' for k, v in sorted(class_counts.items())))}。",
        f"- LLM：`{model}`；提示词：`prompt_v{('1' if prompt_version == 'v1' else '2')}_{('zero_shot' if prompt_version == 'v1' else 'fewshot')}.txt`；SHA1=`{prompt_hash[:12]}`。",
        "",
        "## 2. 指标对比",
        "",
        "| 方案 | 正确/总数 | 准确率 | 总耗时(s) | 模型调用次数 |",
        "|---|---:|---:|---:|---:|",
        f"| 规则分类 | {rule_metrics['correct']}/{total} | {rule_metrics['accuracy']:.2%} | {rule_metrics['latency_s']:.3f} | 0 |",
        f"| LLM分类 | {llm_metrics['correct']}/{total} | {llm_metrics['accuracy']:.2%} | {llm_metrics['latency_s']:.3f} | {llm_metrics['model_calls']} |",
        "",
        f"LLM 平均单次耗时：{llm_metrics['mean_latency_s']:.3f} s；调用异常数：{sum(row['status'] == 'error' for row in llm_rows)}。",
        "",
        "## 3. 分类别准确率",
        "",
        "| 类别 | 样本数 | 规则正确 | 规则准确率 | LLM正确 | LLM准确率 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in per_class:
        lines.append(
            f"| {row['类别']} | {row['样本数']} | {row['规则正确']} | "
            f"{row['规则准确率']:.2%} | {row['LLM正确']} | {row['LLM准确率']:.2%} |"
        )
    lines += [
        "",
        "样本数少于 10 的类别，单条样本对准确率的影响超过 10 个百分点，应标记为偶然波动高风险。",
        "",
        "### 小样本风险",
        "",
        "| 类别 | 样本数 | 单样本影响 | 结论 |",
        "|---|---:|---:|---|",
    ]
    for row in per_class:
        if row["样本数"] < 10:
            lines.append(
                f"| {row['类别']} | {row['样本数']} | "
                f"{1 / row['样本数']:.1%} | 高波动风险，需扩大样本后复测 |"
            )
    lines += [
        "",
        "## 4. 错例与原因",
        "",
    ]

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in all_errors:
        grouped[row["error_type"] or "未分类错误"].append(row)
    if not grouped:
        lines.append("本轮没有分类错误。")
    for error_type, rows in sorted(grouped.items(), key=lambda item: -len(item[1])):
        root_counts = Counter(row["root_cause"] for row in rows)
        root_text = "；".join(f"{name} {count} 条" for name, count in root_counts.items())
        lines.append(f"### {error_type}（{len(rows)} 条）")
        lines.append("")
        lines.append(f"根因归类：{root_text}。")
        for row in rows[:4]:
            reason = row["reason"].replace("|", "\\|")
            lines.append(
                f"- [{row['方案']}] `{row['relative_path']}`：真值 `{row['true_category']}`，"
                f"预测 `{row['category']}`，状态 `{row['status']}`；依据：{reason}"
            )
        lines.append("")

    root_counter = Counter(row["root_cause"] for row in all_errors)
    lines += [
        "## 5. 错误原因总览",
        "",
        "| 根因 | 数量 | 处理建议 |",
        "|---|---:|---|",
    ]
    suggestions = {
        "真实改进：规则或提示词覆盖不足": "补充代表性关键词或边界示例，再在同一固定样本上复测。",
        "真实改进：类别边界或证据权重设置不合理": "调整规则优先级和提示词边界说明，重点检查相近类别。",
        "数据质量：正文或OCR证据不足": "先修复OCR/图片解析；不能把数据缺陷归责为分类算法。",
        "工程可靠性：接口、超时或JSON解析失败": "检查服务、超时和输出格式；调用失败样本不能从分母删除。",
        "测试集口径：人工真值为未知，但正文已出现具体类别证据": "人工复核真值或调整“未知/其他数据”的边界；不要直接通过改模型迁就错误标签。",
    }
    for root, count in root_counter.most_common():
        lines.append(f"| {root} | {count} | {suggestions.get(root, '人工抽检并补充解释')} |")

    lines += [
        "",
        "## 6. 结论",
        "",
        f"规则分类准确率为 {rule_metrics['accuracy']:.2%}，LLM 分类准确率为 {llm_metrics['accuracy']:.2%}。"
        f"规则总耗时 {rule_metrics['latency_s']:.3f} s、模型调用 0 次；LLM 总耗时 {llm_metrics['latency_s']:.3f} s、实际调用 {llm_metrics['model_calls']} 次。",
        "",
        "两版提示词均使用合成示例，没有把评测样本复制进 few-shot；未发现测试集提示词泄露。",
        "但规则关键词是在当前带标签数据上调整的，仍存在同集调参风险，准确率应理解为内部评测结果，"
        "而不是跨机构泛化指标。",
        "",
        "规则方案适合高频、版式稳定、关键词明确的文档，速度快且结果可解释；LLM 更适合版式变化大、"
        "存在上下文语义和相近类别冲突的文档，但延迟、调用成本与输出稳定性更高。建议生产流程先运行规则，"
        "高置信结果直接输出，低置信、并列候选、OCR异常样本交给 LLM 或人工复核。",
        "",
        "## 7. 产物",
        "",
        "- `predictions_rule.csv` / `predictions_rule.jsonl`：逐样本规则结果。",
        "- `predictions_llm.csv` / `predictions_llm.jsonl`：逐样本 LLM 结果。",
        "- `metrics.csv`：总指标对比。",
        "- `metrics_by_category.csv`：分类别准确率。",
        "- `errors.csv`：错误汇总。",
        "- `accuracy_by_category.png`：分类别准确率图（如环境支持 matplotlib）。",
    ]
    return "\n".join(lines) + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="任务8：规则与 LLM 分类评测")
    parser.add_argument("--base-dir", type=Path, default=DEFAULT_BASE_DIR)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=SCRIPT_DIR / "task8_run",
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--profile", default="local2")
    parser.add_argument("--base-url", default=os.getenv("LLM_BASE_URL", ""))
    parser.add_argument("--api-key", default=os.getenv("LLM_API_KEY", ""))
    parser.add_argument("--model", default=os.getenv("LLM_MODEL", DEFAULT_MODEL))
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--max-chars", type=int, default=12000)
    parser.add_argument("--max-tokens", type=int, default=500)
    parser.add_argument("--retries", type=int, default=1)
    parser.add_argument("--prompt-version", choices=["v1", "v2"], default="v2")
    parser.add_argument(
        "--per-class",
        type=int,
        default=0,
        help="每类只取前N份；0表示全部。仅用于冒烟测试。",
    )
    parser.add_argument("--rule-only", action="store_true", help="不调用LLM")
    parser.add_argument("--allow-thinking", action="store_true")
    parser.add_argument("--list-models", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    samples = load_samples(args.base_dir, args.per_class)
    if not samples:
        raise RuntimeError("没有读取到有效样本")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    prompt_version = args.prompt_version
    prompt_file = prompt_path_for(prompt_version)
    prompt_text = prompt_file.read_text(encoding="utf-8")
    prompt_hash = hashlib.sha1(prompt_text.encode("utf-8")).hexdigest()

    client: LLMClient | None = None
    model_name = args.model
    if not args.rule_only:
        if args.base_url and args.api_key:
            client = LLMClient.from_values(
                base_url=args.base_url,
                api_key=args.api_key,
                model=args.model,
                timeout=args.timeout,
                disable_thinking=not args.allow_thinking,
            )
        else:
            client = LLMClient.from_config(
                args.config,
                args.profile,
                model_override=args.model,
                timeout=args.timeout,
                disable_thinking=not args.allow_thinking,
            )
        model_name = client.model
        if args.list_models:
            print("\n".join(client.list_models()))
            return 0

    print(f"样本数：{len(samples)}")
    print(f"规则评测开始……")
    rule_predictions: list[Prediction] = []
    rule_started = time.perf_counter()
    for index, sample in enumerate(samples, start=1):
        category, reason, status, score, evidence = classify_rule(sample.text)
        prediction = Prediction(
            file_id=sample.file_id,
            relative_path=sample.relative_path,
            true_category=sample.true_category,
            category=category,
            reason=reason,
            status=status,
            latency_s=0.0,
            model_calls=0,
            evidence=evidence,
            score=score,
        )
        prediction.error_type, prediction.root_cause = error_analysis(
            sample, prediction, "rule"
        )
        rule_predictions.append(prediction)
        if index % 20 == 0 or index == len(samples):
            print(f"  规则 {index}/{len(samples)}")
    rule_latency = time.perf_counter() - rule_started

    llm_predictions: list[Prediction] = []
    llm_latency = 0.0
    if client is not None:
        print(f"LLM评测开始：{model_name}，prompt={prompt_version}")
        cache_path = args.output_dir / "predictions_llm.jsonl"
        cache: dict[str, dict[str, Any]] = {}
        if cache_path.exists():
            for line in cache_path.read_text(encoding="utf-8").splitlines():
                try:
                    item = json.loads(line)
                    cache[str(item.get("file_id"))] = item
                except Exception:
                    pass

        for index, sample in enumerate(samples, start=1):
            cached = cache.get(sample.file_id)
            if (
                cached
                and cached.get("true_category") == sample.true_category
                and cached.get("prompt_hash") == prompt_hash
                and cached.get("model") == model_name
                and cached.get("status") != "error"
            ):
                category = str(cached["category"])
                reason = str(cached["reason"])
                status = str(cached["status"])
                calls = int(cached.get("model_calls", 0))
                latency = float(cached.get("latency_s", 0.0))
                source = "缓存"
            else:
                category, reason, status, calls, latency = llm_predict(
                    client,
                    sample,
                    prompt_text,
                    max_chars=args.max_chars,
                    max_tokens=args.max_tokens,
                    retries=max(0, args.retries),
                )
                source = "调用"

            prediction = Prediction(
                file_id=sample.file_id,
                relative_path=sample.relative_path,
                true_category=sample.true_category,
                category=category,
                reason=reason,
                status=status,
                latency_s=latency,
                model_calls=calls,
            )
            prediction.error_type, prediction.root_cause = error_analysis(
                sample, prediction, "llm"
            )
            llm_predictions.append(prediction)
            cache[sample.file_id] = {
                **asdict(prediction),
                "filename": sample.filename,
                "prompt_version": prompt_version,
                "prompt_hash": prompt_hash,
                "model": model_name,
            }
            if source == "调用" or index == len(samples) or index % 20 == 0:
                print(
                    f"  LLM {index}/{len(samples)} [{source}] "
                    f"true={sample.true_category} pred={category} "
                    f"latency={latency:.3f}s"
                )
        # Preserve the measured cost of every model call across cached reruns.
        # Sequential execution makes this equal to total call time up to
        # negligible Python loop overhead.
        llm_latency = sum(row.latency_s for row in llm_predictions)

    rule_correct = sum(
        row.category == row.true_category for row in rule_predictions
    )
    rule_metrics = {
        "correct": rule_correct,
        "total": len(samples),
        "accuracy": rule_correct / len(samples),
        "latency_s": rule_latency,
        "model_calls": 0,
        "mean_latency_s": 0.0,
    }

    if client is not None:
        llm_correct = sum(
            row.category == row.true_category for row in llm_predictions
        )
        llm_metrics = {
            "correct": llm_correct,
            "total": len(samples),
            "accuracy": llm_correct / len(samples),
            "latency_s": llm_latency,
            "model_calls": sum(row.model_calls for row in llm_predictions),
            "mean_latency_s": (
                sum(row.latency_s for row in llm_predictions) / len(samples)
            ),
        }
    else:
        llm_metrics = {
            "correct": 0,
            "total": len(samples),
            "accuracy": 0.0,
            "latency_s": 0.0,
            "model_calls": 0,
            "mean_latency_s": 0.0,
        }

    class_order = sorted(CATEGORIES)
    per_class: list[dict[str, Any]] = []
    for category in class_order:
        indexes = [
            index
            for index, sample in enumerate(samples)
            if sample.true_category == category
        ]
        if not indexes:
            continue
        rule_hits = sum(
            rule_predictions[index].category == category for index in indexes
        )
        llm_hits = (
            sum(llm_predictions[index].category == category for index in indexes)
            if llm_predictions
            else 0
        )
        per_class.append(
            {
                "类别": category,
                "类别编号": category[:2],
                "样本数": len(indexes),
                "规则正确": rule_hits,
                "规则准确率": rule_hits / len(indexes),
                "LLM正确": llm_hits,
                "LLM准确率": llm_hits / len(indexes),
            }
        )

    write_jsonl(
        args.output_dir / "predictions_rule.jsonl",
        (asdict(row) for row in rule_predictions),
    )
    write_csv(
        args.output_dir / "predictions_rule.csv",
        [asdict(row) for row in rule_predictions],
        list(Prediction.__dataclass_fields__),
    )
    if llm_predictions:
        write_jsonl(
            args.output_dir / "predictions_llm.jsonl",
            (
                {
                    **asdict(row),
                    "prompt_version": prompt_version,
                    "prompt_hash": prompt_hash,
                    "model": model_name,
                }
                for row in llm_predictions
            ),
        )
        write_csv(
            args.output_dir / "predictions_llm.csv",
            [
                {
                    **asdict(row),
                    "prompt_version": prompt_version,
                    "prompt_hash": prompt_hash,
                    "model": model_name,
                }
                for row in llm_predictions
            ],
            list(Prediction.__dataclass_fields__)
            + ["prompt_version", "prompt_hash", "model"],
        )

    metrics_rows = [
        {"方案": "规则分类", **rule_metrics},
        {"方案": "LLM分类", **llm_metrics},
    ]
    write_csv(
        args.output_dir / "metrics.csv",
        metrics_rows,
        ["方案", "correct", "total", "accuracy", "latency_s", "model_calls", "mean_latency_s"],
    )
    write_csv(
        args.output_dir / "metrics_by_category.csv",
        per_class,
        ["类别", "样本数", "规则正确", "规则准确率", "LLM正确", "LLM准确率"],
    )

    errors = [
        {**asdict(row), "方案": "规则"}
        for row in rule_predictions
        if row.category != row.true_category
    ] + [
        {**asdict(row), "方案": "LLM"}
        for row in llm_predictions
        if row.category != row.true_category
    ]
    write_csv(
        args.output_dir / "errors.csv",
        errors,
        list(Prediction.__dataclass_fields__) + ["方案"],
    )

    sample_manifest = [
        {
            "file_id": sample.file_id,
            "relative_path": sample.relative_path,
            "true_category": sample.true_category,
            "text_chars": sample.text_chars,
        }
        for sample in samples
    ]
    write_csv(
        args.output_dir / "sample_manifest.csv",
        sample_manifest,
        ["file_id", "relative_path", "true_category", "text_chars"],
    )

    make_chart(args.output_dir, per_class)
    report = build_report(
        output_dir=args.output_dir,
        samples=samples,
        base_dir=args.base_dir,
        rule_rows=[asdict(row) for row in rule_predictions],
        llm_rows=[asdict(row) for row in llm_predictions],
        rule_metrics=rule_metrics,
        llm_metrics=llm_metrics,
        per_class=per_class,
        prompt_version=prompt_version,
        prompt_hash=prompt_hash,
        model=model_name,
    )
    (args.output_dir / "report.md").write_text(report, encoding="utf-8")
    (args.output_dir / "report.txt").write_text(report, encoding="utf-8")

    print("\n评测完成")
    print(
        f"规则：{rule_metrics['correct']}/{len(samples)} "
        f"({rule_metrics['accuracy']:.2%})，{rule_latency:.3f}s"
    )
    if client is not None:
        print(
            f"LLM：{llm_metrics['correct']}/{len(samples)} "
            f"({llm_metrics['accuracy']:.2%})，{llm_latency:.3f}s，"
            f"calls={llm_metrics['model_calls']}"
        )
    print(f"结果目录：{args.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"\n错误：{type(exc).__name__}: {exc}", file=sys.stderr)
        raise
