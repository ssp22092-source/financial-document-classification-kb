"""Minimal OpenAI-compatible client used by task 7/8.

The API key is read from a local config file or command-line arguments and is
never written to the evaluation outputs.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from openai import OpenAI


class LLMClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 120.0,
        disable_thinking: bool = True,
    ) -> None:
        if not base_url:
            raise ValueError("base_url 不能为空")
        if not api_key:
            raise ValueError("api_key 不能为空")
        if not model:
            raise ValueError("model 不能为空")

        self.model = model
        self.disable_thinking = disable_thinking
        self.client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=timeout,
            max_retries=0,
        )

    @classmethod
    def from_config(
        cls,
        config_path: str | Path,
        profile: str,
        *,
        model_override: str | None = None,
        timeout: float = 120.0,
        disable_thinking: bool = True,
    ) -> "LLMClient":
        path = Path(config_path)
        config = json.loads(path.read_text(encoding="utf-8-sig"))
        profiles = config.get("profiles", {})
        if profile not in profiles or not isinstance(profiles[profile], dict):
            available = ", ".join(k for k, v in profiles.items() if isinstance(v, dict))
            raise ValueError(f"配置中找不到 profile={profile!r}，可用值：{available}")

        llm = profiles[profile].get("llm", {})
        if not isinstance(llm, dict):
            raise ValueError(f"profile={profile!r} 缺少 llm 配置")

        return cls(
            base_url=str(llm.get("base_url", "")).strip(),
            api_key=str(llm.get("api_key", "")).strip(),
            model=str(model_override or llm.get("model", "")).strip(),
            timeout=timeout,
            disable_thinking=disable_thinking,
        )

    @classmethod
    def from_values(
        cls,
        *,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 120.0,
        disable_thinking: bool = True,
    ) -> "LLMClient":
        return cls(
            base_url=base_url,
            api_key=api_key,
            model=model,
            timeout=timeout,
            disable_thinking=disable_thinking,
        )

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.0,
        max_tokens: int = 500,
        extra_body: dict[str, Any] | None = None,
    ) -> str:
        request_extra = dict(extra_body or {})
        if self.disable_thinking:
            request_extra.setdefault(
                "chat_template_kwargs",
                {"enable_thinking": False},
            )

        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            extra_body=request_extra or None,
        )
        message = response.choices[0].message
        content = message.content
        if not content:
            reasoning = getattr(message, "reasoning_content", None)
            suffix = f"；仅有推理内容，长度={len(reasoning)}" if reasoning else ""
            raise ValueError(f"模型未返回最终 content{suffix}")
        return content.strip()

    def list_models(self) -> list[str]:
        return [item.id for item in self.client.models.list().data]
