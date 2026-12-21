"""老师提供的 interface.textModel.LLM 的安全兼容版本。

原课程 interface.zip 中的 textModel.py 把 API Key 明文写在源码里；
本提交包不复制明文密钥，改为从环境变量读取：
  TASK12_LLM_API_KEY   大模型接口密钥
  TASK12_LLM_BASE_URL  大模型接口地址（默认智谱 OpenAI 兼容端点）
  TASK12_LLM_MODEL     模型名（默认 glm-4）
未设置密钥时对象仍可创建，但调用会失败，任务12脚本会自动切到
FallbackChatModel（Qwen3.6-35B / OpenAI 兼容接口）。
"""

import os

from langchain_openai import ChatOpenAI

LLM = ChatOpenAI(
    temperature=0.95,
    top_p=0.8,
    model=os.environ.get("TASK12_LLM_MODEL", "glm-4"),
    openai_api_key=os.environ.get("TASK12_LLM_API_KEY") or "not-configured",
    openai_api_base=os.environ.get(
        "TASK12_LLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4/"
    ),
)


if __name__ == "__main__":
    print(LLM.invoke("你好"))
