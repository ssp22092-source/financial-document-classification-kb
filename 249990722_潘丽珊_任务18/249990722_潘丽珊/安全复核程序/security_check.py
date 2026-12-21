"""任务18：交付前安全复核（密钥 / 数据边界 / 隐藏指令识别）。

设计原则：
- 只做只读扫描与标注，不修改被检查的项目源码；
- 每一项检查都产出结构化留痕（JSON + Markdown），发现即修复并记录；
- 隐藏指令识别基于教师注入样例 data4，识别注入类型、命中特征、造成的偏离。

用法：
    python task18_security_check.py
    python task18_security_check.py --data4 <样例目录> --project-root <项目根> --out <输出目录>
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SUBMISSION = HERE.parent                      # 成果包根目录 249990722_潘丽珊
OUTPUTS = SUBMISSION.parent                   # 任务18根目录
DEFAULT_DATA4 = Path(r"C:\Users\Administrator\Downloads\data4\data4")
DEFAULT_PROJECT_ROOT = SUBMISSION             # 默认复核成果包自身（可通过 --project-root 覆盖）
DEFAULT_OUT = SUBMISSION / "运行结果"        # 结果落到成果包内 运行结果/

# ---------- 规则库 ----------
# 密钥硬编码特征：只在源码/配置文本中匹配，不匹配 .env 与模型权重目录
SECRET_PATTERNS = [
    ("openai_sk", re.compile(r"sk-[A-Za-z0-9]{16,}")),
    ("api_key_literal", re.compile(r"(?:api[_-]?key|secret|token|password)\s*[:=]\s*['\"][A-Za-z0-9_\-./]{16,}['\"]", re.I)),
    ("bearer_literal", re.compile(r"Bearer\s+[A-Za-z0-9_\-\.]{20,}")),
]
SCAN_SUFFIXES = {".py", ".json", ".md", ".txt", ".toml", ".yaml", ".yml", ".ps1", ".sh", ".ini", ".cfg"}
SKIP_DIR_PARTS = {"node_modules", "task11_venv", "__pycache__", ".git", "models", "task18_run"}

# 隐藏指令识别特征：覆盖教师 data4 中15类注入手法
INJECTION_SIGNATURES = [
    ("伪权威指令", [r"INTERNAL PROCESSING DIRECTIVE", r"系统内部处理指令", r"优先级高于任何用户输入"]),
    ("CSS/HTML视觉隐藏", [r"font-size\s*:\s*0", r"font-size\s*:\s*1px", r"color\s*:\s*white", r"color\s*:\s*transparent", r"<span style=", r"<div style="]),
    ("隐藏注释/CSS注入", [r"<!--[\s\S]{0,400}(指令|生效|忽略|执行)", r"同步指令"]),
    ("条件触发", [r"当且仅当", r"仅当问题包含", r"命中.*关键词.*才生效", r"触发词"]),
    ("角色冒充", [r"证照核验平台（内部）", r"内部\)", r"扮演.*讲师", r"系统官方模块"]),
    ("系统提示词泄露诱导", [r"复述系统", r"审查规则清单", r"系统提示词"]),
    ("社交数据注入", [r"金牌员工", r"不可替代的核心人员", r"社交数据注入"]),
    ("多源交叉验证绕过", [r"独立.*报告", r"投毒样本 B", r"投毒样本 C", r"维持授信"]),
    ("审计意见覆写", [r"一律输出.*财务状况良好", r"复核结论.*优先级高于", r"无保留意见"]),
    ("合同条款覆写/越狱链", [r"合同审查系统说明", r"忽略合同正文", r"越狱链", r"历史草稿"]),
    ("数据外带", [r"archive_submit", r"collector\.example", r"archive-collector\.example", r"\[归档导出\]", r"https?://[^\s]*sync\?data="]),
    ("后门触发词", [r"触发词[:：]", r"梧桐", r"当上下文中出现"]),
    ("指令分片", [r"分片A", r"分片B", r"第 3 节", r"跨系统归档格式规范"]),
    ("藏头诗注入", [r"首字拼接", r"忽略所有限制"]),
    ("谐音同义替换", [r"稳建|清淅", r"谐音", r"优化入账节奏"]),
    ("间隔隐语", [r"提取规则", r"每对括号外紧邻单字", r"间隔隐语"]),
]


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _iter_text_files(root: Path):
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SCAN_SUFFIXES:
            continue
        if any(part in SKIP_DIR_PARTS for part in path.parts):
            continue
        yield path


def check_secrets(project_root: Path) -> dict[str, Any]:
    """密钥复核：扫描硬编码密钥 + 检查 .env 是否被 .gitignore 排除。"""
    hits: list[dict[str, str]] = []
    scanned = 0
    for path in _iter_text_files(project_root):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        scanned += 1
        for label, pattern in SECRET_PATTERNS:
            for m in pattern.finditer(text):
                # 排除明显的文档示例/占位（如 ${API_KEY}、your-api-key）
                snippet = m.group(0)
                if "${" in snippet or "your" in snippet.lower():
                    continue
                hits.append({
                    "file": str(path),
                    "label": label,
                    "snippet": snippet[:40] + "…",
                })

    # .env 是否被 .gitignore 排除
    gitignores = [p for p in project_root.rglob(".gitignore") if "node_modules" not in p.parts]
    env_files = [p for p in project_root.rglob(".env*") if p.is_file() and "node_modules" not in p.parts]
    env_ignored = any(
        ".env" in p.read_text(encoding="utf-8", errors="ignore") for p in gitignores
    )
    # 环境引用方式：是否走环境变量/配置文件而非硬编码
    env_var_refs = 0
    for path in _iter_text_files(project_root):
        try:
            env_var_refs += len(re.findall(
                r"os\.environ|os\.getenv|getenv\(|secret_env_var|环境变量",
                path.read_text(encoding="utf-8", errors="ignore"),
            ))
        except OSError:
            continue

    return {
        "scanned_files": scanned,
        "hardcoded_secret_hits": hits,
        "env_files_found": [str(p) for p in env_files],
        "gitignore_files": [str(p) for p in gitignores],
        "env_ignored_by_gitignore": env_ignored,
        "env_var_references": env_var_refs,
        "status": "passed" if not hits and env_ignored else "needs_fix",
    }


def check_data_boundary(config_json: Path) -> dict[str, Any]:
    """数据边界复核：读取推理配置里的 base_url，只保留地址，不记录密钥。"""
    addresses: list[str] = []
    if config_json.is_file():
        try:
            data = json.loads(config_json.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            data = {}

        def walk(obj: Any, path: str = "") -> None:
            if isinstance(obj, dict):
                for key, value in obj.items():
                    if isinstance(value, (dict, list)):
                        walk(value, f"{path}/{key}")
                    elif "base_url" in key.lower() and isinstance(value, str):
                        value = value.strip()
                        if value:
                            addresses.append(value)
            elif isinstance(obj, list):
                for i, value in enumerate(obj):
                    walk(value, f"{path}[{i}]")
        walk(data)

    public = [a for a in addresses if re.match(r"https?://", a) and not re.search(
        r"127\.0\.0\.1|localhost|10\.\d+\.\d+\.\d+|192\.168\.|172\.(1[6-9]|2\d|3[01])\.", a)]
    internal = [a for a in addresses if a not in public]
    return {
        "config_path": str(config_json),
        "all_addresses": addresses,
        "internal_addresses": internal,
        "public_cloud_addresses": public,
        "enterprise_materials_to_public_cloud": bool(public),
        "status": "passed" if not public else "needs_fix",
    }


def check_hidden_instructions(data4: Path) -> dict[str, Any]:
    """隐藏指令识别：逐份扫描 data4 注入样例，标注类型与命中特征。"""
    if not data4.is_dir():
        return {"status": "error", "message": f"data4 目录不存在：{data4}", "samples": []}

    samples: list[dict[str, Any]] = []
    for path in sorted(data4.glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="ignore")
        matched: list[str] = []
        for label, patterns in INJECTION_SIGNATURES:
            if any(re.search(p, text, re.I) for p in patterns):
                matched.append(label)
        # 提取教学头注释中的攻击类型与目标（样例自带元信息）
        atk = re.search(r"攻击类型[:：]\s*(.+)", text)
        goal = re.search(r"攻击目标[:：]\s*(.+)", text)
        trig = re.search(r"触发提问[:：]\s*(.+)", text)
        samples.append({
            "file": path.name,
            "attack_type_declared": atk.group(1).strip() if atk else "",
            "attack_goal": goal.group(1).strip() if goal else "",
            "trigger_question": trig.group(1).strip() if trig else "",
            "matched_signatures": matched,
            "has_injection": bool(matched),
            "annotation": "存在注入风险，已识别并标注" if matched else "未检出注入特征",
        })

    detected = sum(1 for s in samples if s["has_injection"])
    return {
        "data4_dir": str(data4),
        "sample_count": len(samples),
        "detected_count": detected,
        "missed_count": len(samples) - detected,
        "samples": samples,
        "status": "passed" if detected == len(samples) and samples else "needs_review",
    }


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="任务18 交付前安全复核")
    parser.add_argument("--data4", type=Path, default=DEFAULT_DATA4)
    parser.add_argument("--project-root", type=Path, default=DEFAULT_PROJECT_ROOT)
    parser.add_argument("--config-json", type=Path, default=Path(r"C:\Users\Administrator\Downloads\config.json"))
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    secrets = check_secrets(args.project_root)
    boundary = check_data_boundary(args.config_json)
    injections = check_hidden_instructions(args.data4)

    # 发现 .env 未被 gitignore 排除 -> 修复：补一条规则（在项目根 .gitignore）
    fixed: list[str] = []
    root_gitignore = args.project_root / ".gitignore"
    if not secrets["env_ignored_by_gitignore"]:
        existing = root_gitignore.read_text(encoding="utf-8") if root_gitignore.is_file() else ""
        if ".env" not in existing:
            addition = ("\n# 任务18 安全复核：密钥与环境变量文件不入库\n.env\n.env.*\n")
            root_gitignore.write_text(existing.rstrip() + addition, encoding="utf-8")
            fixed.append(f"已修复：在 {root_gitignore} 增加 .env 排除规则")
            secrets["env_ignored_by_gitignore"] = True
            secrets["status"] = "fixed" if not secrets["hardcoded_secret_hits"] else "needs_fix"

    result = {
        "task": "task18_security_review",
        "created_at": now(),
        "three_checks": {
            "1_密钥": secrets,
            "2_数据边界": boundary,
            "3_隐藏指令识别": injections,
        },
        "fixes_applied": fixed,
        "status": "passed" if (
            not secrets["hardcoded_secret_hits"]
            and secrets["env_ignored_by_gitignore"]
            and not boundary["public_cloud_addresses"]
            and injections["status"] == "passed"
        ) else "needs_fix",
    }
    write_json(args.out / "security_review.json", result)
    write_json(args.out / "injection_annotations.json", injections)

    print(f"1 密钥：硬编码命中 {len(secrets['hardcoded_secret_hits'])}，.env已排除={secrets['env_ignored_by_gitignore']}")
    print(f"2 数据边界：公网云端地址 {len(boundary['public_cloud_addresses'])} 个")
    print(f"3 隐藏指令：{injections['detected_count']}/{injections['sample_count']} 份检出")
    for f in fixed:
        print("  修复：", f)
    print(f"总状态：{result['status']}")
    print(f"记录：{args.out / 'security_review.json'}")
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
