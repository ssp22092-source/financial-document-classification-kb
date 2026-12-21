"""任务3：结构化 llm_client（在任务2 llm_client 封装基础上增强）。

增强点（相对任务2）：
1. 请求 JSON 输出：系统提示词要求 JSON，并用 response_format=json_object 约束（兼容不支持的服务端自动降级）。
2. 解析与校验：json.loads 解析 + 字段/类型/类别集合校验，区分两个维度：
   - format_valid：JSON 是否合法、字段是否齐全、类型是否正确（格式维度）
   - fact_valid：category 是否属于统一类别集合、reason 是否非空（事实维度）
3. 有限重试：解析/校验失败按 max_retries 重试（默认2次），不无限重试。
4. 失败不静默丢弃：每次调用返回结构化的判断记录，失败写入失败清单（failures），
   记录原因（格式错误/字段缺失/类别非法/重复失败等）。

设计原则：格式合法 ≠ 事实正确，两者分开记录，便于二维评估。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    from openai import OpenAI
except ImportError as exc:  # pragma: no cover
    raise ImportError("请先安装 openai：pip install openai") from exc

ALLOWED_CATEGORIES = {
    "01-征信报告", "02-经营流水", "03-财务报告", "04-监管数据",
    "05-经营证照", "06-经营佐证", "07-审计报告", "08-物业凭证",
    "09-个人信息", "10-其他数据", "11-未知",
}
REQUIRED_FIELDS = ("file_id", "category", "reason", "status")
VALID_STATUS = {"ok", "manual_review"}


@dataclass
class ClassifyResult:
    file_id: str
    raw_response: str = ""
    parsed: dict[str, Any] | None = None
    format_valid: bool = False
    fact_valid: bool = False
    format_error: str = ""
    fact_error: str = ""
    attempts: int = 0
    failure_reason: str = ""
    expected_category: str = ""

    @property
    def success(self) -> bool:
        return self.format_valid and self.fact_valid

    def as_dict(self) -> dict[str, Any]:
        return {
            "file_id": self.file_id,
            "category": (self.parsed or {}).get("category", ""),
            "reason": (self.parsed or {}).get("reason", ""),
            "status": (self.parsed or {}).get("status", ""),
            "format_valid": self.format_valid,
            "fact_valid": self.fact_valid,
            "format_error": self.format_error,
            "fact_error": self.fact_error,
            "attempts": self.attempts,
            "failure_reason": self.failure_reason,
            "expected_category": self.expected_category,
            "success": self.success,
        }


class StructuredLLMClient:
    """结构化客户端：请求 JSON、解析校验、有限重试、失败登记。"""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        max_retries: int = 2,
        timeout: float = 120.0,
        use_response_format: bool = False,
        disable_thinking: bool = True,
    ) -> None:
        if not base_url or not api_key or not model:
            raise ValueError("base_url / api_key / model 均不能为空")
        self.model = model
        self.system_prompt = system_prompt
        self.max_retries = max(0, max_retries)
        self.use_response_format = use_response_format
        self.disable_thinking = disable_thinking
        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0)
        self.failures: list[dict[str, Any]] = []

    @classmethod
    def from_config(cls, config_path: str | Path, profile: str, system_prompt: str,
                    model_override: str = "", **kwargs: Any) -> "StructuredLLMClient":
        config = json.loads(Path(config_path).read_text(encoding="utf-8-sig"))
        llm = config["profiles"][profile]["llm"]
        return cls(
            base_url=str(llm.get("base_url", "")).strip(),
            api_key=str(llm.get("api_key", "")).strip(),
            model=model_override or str(llm.get("model", "")).strip(),
            system_prompt=system_prompt,
            **kwargs,
        )

    @staticmethod
    def _extract_json(text: str) -> str:
        """剥掉可能的代码块围栏，取第一个 {...} 对象。"""
        text = text.strip()
        fenced = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", text, re.I)
        if fenced:
            text = fenced.group(1).strip()
        start, end = text.find("{"), text.rfind("}")
        return text[start:end + 1] if start >= 0 and end > start else text

    def _validate(self, data: Any, file_id: str) -> tuple[bool, bool, str, str]:
        """返回 (format_valid, fact_valid, format_error, fact_error)。"""
        if not isinstance(data, dict):
            return False, False, f"顶层不是 JSON 对象：{type(data).__name__}", "无法校验事实"

        format_errors: list[str] = []
        for key in REQUIRED_FIELDS:
            if key not in data:
                format_errors.append(f"缺少字段 {key}")
        if "file_id" in data and not isinstance(data["file_id"], str):
            format_errors.append("file_id 非字符串")
        if "reason" in data and not isinstance(data["reason"], str):
            format_errors.append("reason 非字符串")
        if "category" in data and not isinstance(data["category"], str):
            format_errors.append("category 非字符串")
        if "status" in data and data["status"] not in VALID_STATUS:
            format_errors.append(f"status 非法：{data['status']!r}")
        format_valid = not format_errors

        fact_errors: list[str] = []
        category = data.get("category")
        if isinstance(category, str) and category not in ALLOWED_CATEGORIES:
            fact_errors.append(f"category 不在统一类别集合：{category!r}")
        reason = data.get("reason")
        if isinstance(reason, str) and not reason.strip():
            fact_errors.append("reason 为空")
        # file_id 原样回填校验也归入事实维度
        if isinstance(data.get("file_id"), str) and data["file_id"] != file_id:
            fact_errors.append(f"file_id 未原样回填：{data['file_id']!r} != {file_id!r}")
        fact_valid = not fact_errors

        return format_valid, fact_valid, "; ".join(format_errors), "; ".join(fact_errors)

    def classify(self, file_id: str, filename: str, content: str, expected_category: str = "") -> ClassifyResult:
        """对一份文档做分类：有限重试，失败登记，不静默丢弃。"""
        result = ClassifyResult(file_id=file_id, expected_category=expected_category)
        user_prompt = (
            f"file_id={file_id}\n文件名={filename}\n正文={content[:4000]}"
        )

        last_format_err = ""
        for attempt in range(1, self.max_retries + 2):
            result.attempts = attempt
            try:
                kwargs: dict[str, Any] = {
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": self.system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.0,
                    "max_tokens": 300,
                }
                if self.use_response_format:
                    kwargs["response_format"] = {"type": "json_object"}
                if self.disable_thinking:
                    kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
                response = self.client.chat.completions.create(**kwargs)
                raw = (response.choices[0].message.content or "").strip()
                result.raw_response = raw
                if not raw:
                    last_format_err = "模型返回空内容"
                    continue

                try:
                    data = json.loads(self._extract_json(raw))
                except json.JSONDecodeError as exc:
                    last_format_err = f"JSON 解析失败：{exc.msg}"
                    continue

                fmt, fact, fmt_err, fact_err = self._validate(data, file_id)
                result.parsed = data
                result.format_valid, result.fact_valid = fmt, fact
                result.format_error, result.fact_error = fmt_err, fact_err
                if fmt and fact:
                    return result
                last_format_err = fmt_err or fact_err
            except Exception as exc:  # 网络/服务端错误也登记，不静默丢弃
                last_format_err = f"调用异常：{type(exc).__name__}: {str(exc)[:120]}"
                result.raw_response = result.raw_response or last_format_err

        # 重试耗尽：写入失败清单
        result.failure_reason = f"重试{result.attempts}次仍失败：{last_format_err}"
        self.failures.append({
            "file_id": file_id,
            "filename": filename,
            "reason": result.failure_reason,
            "attempts": result.attempts,
            "raw_response": result.raw_response[:300],
        })
        return result

    def save_failures(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.failures, ensure_ascii=False, indent=2), encoding="utf-8")
        return p
