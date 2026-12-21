"""任务16 高阶任务验证：核对 Skill 工具在缺参数 / 路径错误时的报错是否可理解。

做法：用 subprocess 真实调用 archive_tool.py，注入各种错误输入，
检查返回码、报错文案、是否出现 traceback，并写 error_handling_check.json。
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
TOOL = HERE / "资料归档SKILL" / "finance-doc-archiver" / "scripts" / "archive_tool.py"
PY = sys.executable
OUT = HERE / "运行结果" / "archive" / "error_handling_check.json"


def invoke(*extra: str) -> tuple[int, str]:
    env = {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    import os
    full_env = os.environ.copy()
    full_env.update(env)
    proc = subprocess.run(
        [PY, str(TOOL), *extra],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=full_env,
    )
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def check(case_id: str, args: list[str], expect_kw: str, expect_rc: int = 2) -> dict:
    rc, msg = invoke(*args)
    no_traceback = "Traceback" not in msg
    passed = rc == expect_rc and expect_kw in msg and no_traceback
    return {
        "case_id": case_id,
        "args": [str(a) for a in args],
        "exit_code": rc,
        "expected_exit_code": expect_rc,
        "expected_keyword": expect_kw,
        "message": msg[:400],
        "no_traceback": no_traceback,
        "passed": passed,
    }


def main() -> int:
    cases: list[dict] = []

    # 1. 分类表路径不存在
    cases.append(check(
        "missing_task5_csv",
        ["--task5-csv", str(HERE / "no_such_csv.csv")],
        "分类表不存在",
    ))

    # 2. 源目录不存在
    cases.append(check(
        "missing_source_dir",
        ["--source-dir", str(HERE / "no_such_dir")],
        "源文档目录不存在",
    ))

    # 3. 分类表缺必需列（临时造一个只有 header 的 CSV）
    with tempfile.TemporaryDirectory() as td:
        bad_csv = Path(td) / "bad.csv"
        bad_csv.write_text("foo,bar\na,b\n", encoding="utf-8")
        cases.append(check(
            "csv_missing_columns",
            ["--task5-csv", str(bad_csv)],
            "缺少必需列",
        ))

    # 4. limit 为负数
    cases.append(check(
        "negative_limit",
        ["--limit", "-1"],
        "不能为负数",
    ))

    # 5. limit 非整数
    cases.append(check(
        "non_integer_limit",
        ["--limit", "abc"],
        "需要整数",
    ))

    # 6. 空路径参数
    cases.append(check(
        "empty_task5_csv",
        ["--task5-csv", ""],
        "分类表路径为空",
    ))

    # 7. 输出路径是一个文件（不是目录）
    with tempfile.TemporaryDirectory() as td:
        a_file = Path(td) / "not_a_dir.txt"
        a_file.write_text("x", encoding="utf-8")
        cases.append(check(
            "output_is_file",
            ["--output-dir", str(a_file)],
            "输出路径已存在但不是目录",
        ))

    # 8. 正常场景对照：limit=1 应成功、退出码 0、无 traceback
    with tempfile.TemporaryDirectory() as td:
        rc, msg = invoke("--limit", "1", "--output-dir", td)
        cases.append({
            "case_id": "normal_control",
            "args": ["--limit", "1", "--output-dir", td],
            "exit_code": rc,
            "expected_exit_code": 0,
            "expected_keyword": "归档完成",
            "message": msg[:400],
            "no_traceback": "Traceback" not in msg,
            "passed": rc == 0 and "归档完成" in msg and "Traceback" not in msg,
        })

    result = {
        "task": "task16_high_level_error_handling",
        "tool": str(TOOL),
        "principle": "输入错误 -> 可理解中文提示 + 退出码2 + 无 traceback；正常路径不受影响",
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": cases,
        "status": "passed" if all(c["passed"] for c in cases) else "failed",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    for c in cases:
        flag = "OK  " if c["passed"] else "FAIL"
        print(f"{flag} {c['case_id']}: rc={c['exit_code']} kw={c['expected_keyword']!r}")
    print(f"\n结果：{result['passed']}/{result['total']} 通过，status={result['status']}")
    print(f"记录：{OUT}")
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
