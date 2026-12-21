"""任务3 失败路径验证：证明失败不静默丢弃，失败清单逐条记录原因。

做法：用一个故意错误的模型名触发 BadRequestError，有限重试后写入失败清单。
同时用一个"返回非法 JSON"的伪客户端验证格式/事实校验分开记录。

输出：../task3_run/failure_path_verification.json
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

HERE = Path(__file__).resolve().parent          # 结构化llm_client与提示词v1/
RUN = HERE.parent / "5份示例的JSON类型判断结果"
from structured_llm_client import StructuredLLMClient, ClassifyResult  # noqa: E402

PROMPT = "你是分类器，只输出JSON：{\"file_id\":\"..\",\"category\":\"..\",\"reason\":\"..\",\"status\":\"ok\"}"


def check_retry_and_failure_log() -> dict[str, Any]:
    """用不存在的模型触发异常，验证有限重试 + 失败登记。"""
    client = StructuredLLMClient(
        base_url="http://10.8.76.143:8080/v1", api_key="local",
        model="__NO_SUCH_MODEL__", system_prompt=PROMPT,
        max_retries=2, timeout=30, use_response_format=False, disable_thinking=True,
    )
    r = client.classify("F-ERR", "error_case.md", "触发失败路径", "01-征信报告")
    return {
        "case": "无效模型名触发调用异常",
        "attempts": r.attempts,
        "format_valid": r.format_valid,
        "fact_valid": r.fact_valid,
        "failure_reason": r.failure_reason[:200],
        "failure_logged": len(client.failures) == 1,
        "failure_record": client.failures[0] if client.failures else {},
        "passed": r.attempts == 3 and not r.success and len(client.failures) == 1
                  and bool(r.failure_reason),
    }


def check_validation_dimensions() -> dict[str, Any]:
    """用桩数据验证 format/fact 两维度独立判定。"""
    client = StructuredLLMClient(
        base_url="http://127.0.0.1:1/v1", api_key="x", model="stub",
        system_prompt=PROMPT, max_retries=0,
    )
    cases = []

    # 情况1：JSON合法但类别非法 -> 格式合法、事实不合法
    fmt, fact, fe, fae = client._validate(
        {"file_id": "F1", "category": "99-乱写类别", "reason": "有证据", "status": "ok"}, "F1"
    )
    cases.append({
        "case": "JSON合法但类别不在统一集合", "format_valid": fmt, "fact_valid": fact,
        "format_error": fe, "fact_error": fae,
        "passed": fmt is True and fact is False and "不在统一类别集合" in fae,
    })

    # 情况2：缺字段 -> 格式不合法
    fmt, fact, fe, fae = client._validate(
        {"file_id": "F2", "category": "01-征信报告"}, "F2"
    )
    cases.append({
        "case": "缺少reason和status字段", "format_valid": fmt, "fact_valid": fact,
        "format_error": fe, "fact_error": fae,
        "passed": fmt is False and "缺少字段 reason" in fe and "缺少字段 status" in fe,
    })

    # 情况3：完全正确
    fmt, fact, fe, fae = client._validate(
        {"file_id": "F3", "category": "01-征信报告", "reason": "含信贷记录", "status": "ok"}, "F3"
    )
    cases.append({
        "case": "字段齐全且类别合法", "format_valid": fmt, "fact_valid": fact,
        "passed": fmt is True and fact is True,
    })

    return {"case": "格式/事实二维校验独立判定", "cases": cases,
            "passed": all(c["passed"] for c in cases)}


def main() -> int:
    retry = check_retry_and_failure_log()
    validation = check_validation_dimensions()
    result = {
        "task": "task3_failure_path_verification",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "principle": "失败不静默丢弃：有限重试 + 逐条登记原因；格式合法与事实正确分开记录",
        "checks": {"有限重试与失败清单": retry, "格式事实二维校验": validation},
        "passed": retry["passed"] and validation["passed"],
    }
    RUN.mkdir(parents=True, exist_ok=True)
    out = RUN / "失败路径验证.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"有限重试与失败清单: {'PASS' if retry['passed'] else 'FAIL'} "
          f"(attempts={retry['attempts']}, logged={retry['failure_logged']})")
    print(f"格式事实二维校验: {'PASS' if validation['passed'] else 'FAIL'} "
          f"({sum(1 for c in validation['cases'] if c['passed'])}/{len(validation['cases'])})")
    print(f"总状态: {'passed' if result['passed'] else 'failed'}")
    print(f"记录: {out}")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
