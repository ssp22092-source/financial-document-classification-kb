"""任务16最终校验：SKILL 格式、步骤映射、清单与日志一致性。"""

import csv
import json
import re
from pathlib import Path

root = Path(__file__).resolve().parents[1]
skill = (root / "资料归档SKILL" / "finance-doc-archiver" / "SKILL.md").read_text(encoding="utf-8")

name = re.search(r"^name:\s*(\S+)", skill, re.M)
desc = re.search(r"^description:\s*(\S+)", skill, re.M)
steps = re.findall(r"^\d+\.\s+\*\*", skill, re.M)
assert name and desc, "SKILL frontmatter 缺少 name/description"
assert len(steps) == 6, f"SKILL steps 应为 6，实际 {len(steps)}"
print("SKILL name =", name.group(1))
print("SKILL description 存在 =", True)
print("SKILL steps 数 =", len(steps))

mapping = json.loads((root / "运行结果" / "archive" / "step_tool_mapping.json").read_text(encoding="utf-8"))
log = json.loads((root / "运行结果" / "archive" / "archive_run_log.json").read_text(encoding="utf-8"))
rows = list(csv.DictReader((root / "运行结果" / "archive" / "archive_manifest.csv").open(encoding="utf-8-sig")))

assert len(mapping["mapping"]) == 6, "映射步数不为 6"
assert len(rows) == log["counters"]["archived_count"] == 41, "清单行数与日志 archived_count 不一致（应为 41）"
assert log["status"] == "passed", "运行状态非 passed"
assert log["inputs"]["limit"] == 0, "limit 应为 0（全部）"

eh = json.loads((root / "运行结果" / "archive" / "error_handling_check.json").read_text(encoding="utf-8"))
assert eh["status"] == "passed" and eh["passed"] == eh["total"] == 8, "高阶错误处理实测未全过"

exp = json.loads((root / "运行结果" / "mcp_experience.json").read_text(encoding="utf-8"))
assert [t["name"] for t in exp["tools_discovered"]] == ["add", "greet"], "MCP 工具发现异常"
assert exp["tool_calls"][0]["result"] == ["12"], "add 调用结果异常"

print("映射步数 =", len(mapping["mapping"]))
print("清单行数 =", len(rows), "| 日志 archived_count =", log["counters"]["archived_count"], "| limit =", log["inputs"]["limit"])
print("高阶错误处理 =", f"{eh['passed']}/{eh['total']}", eh["status"])
print("MCP 工具 =", [t["name"] for t in exp["tools_discovered"]])
print("MCP 调用结果 =", [c["result"] for c in exp["tool_calls"]])
print("全部校验通过")
