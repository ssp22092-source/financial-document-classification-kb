# 任务12运行说明（提交包内）

本程序复用任务11的 Chroma 向量库，调用“检索证据 → 组织上下文 → 生成带引用回答”的最小 RAG 链路。

## 目录对应关系

- 程序：`RAG检索问答程序/task12_rag_answer.py`
- Chroma 库：`Chroma向量库/chroma_db`（collection `financial_docs_bge_m3`，1144 条）
- 模型接口：`interface接口/textModel.py`（老师提供接口的安全兼容版）
- 输出：`RAG检索结果与引用核对/`

上述路径已写入脚本，无需额外参数。提交包内不再包含任务10原始向量数据；查询编码直接使用本地 BGE-M3 模型权重（与任务10/11一致）。

## 运行

```powershell
# 1. 安装依赖
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe -m pip install -r RAG检索问答程序/requirements_task12.txt

# 2. 设置接口密钥（不要写进代码或提交包）
$env:TASK12_LLM_API_KEY = "<接口key>"
$env:TASK12_LLM_BASE_URL = "https://open.bigmodel.cn/api/paas/v4/"
$env:TASK12_LLM_MODEL = "glm-4"

# 3. 运行
powershell -ExecutionPolicy Bypass -File RAG检索问答程序/run_task12.ps1
```

也可以通过 PyCharm 运行项「任务12_RAG问答」直接执行。

若主接口不可用，程序自动切换到 `TASK12_FALLBACK_MODEL`（默认 Qwen3.6-35B）的 OpenAI 兼容接口，并把实际模型写入 `run_validation.json` 和报告。若两种方式都未配置密钥，程序会明确报错而不是编造答案。

## 关于老师提供的 interface.zip

课程附件 `interface.zip` 中的 `textModel.py`、`tableModel.py`、`imageModel.py`、`intentRecognition.py` 含明文 API Key。为符合“不提交密钥”的安全要求，本提交包**未复制原始 zip**，只提供 `interface接口/textModel.py` 的安全兼容版：从环境变量读取密钥，逻辑与老师接口一致。如需使用原始接口，可自行从课程平台下载解压，并设置 `TASK12_INTERFACE_ROOT` 指向解压后的 `interface` 目录。

## 输出文件

- `RAG检索结果与引用核对/answers.csv/jsonl`：5 道主问题 + 1 道资料不足样例
- `RAG检索结果与引用核对/retrieved_evidence.csv/jsonl`：每次回答使用的 Top-5 证据
- `RAG检索结果与引用核对/citation_live_check.csv`：两条引用现场回查
- `RAG检索结果与引用核对/run_validation.json`：回答、引用、门控校验
- `RAG检索结果与引用核对/task12_summary.png`：结果截图
- `任务12_RAG知识库搭建报告.md`：完整文字报告

## 五、Chroma 路径说明

本机 Chroma/HNSW 无法从含中文的路径加载索引。请运行 `RAG检索问答程序/run_task12_offline.py`（或 PyCharm 运行项「任务12_RAG问答」），它会先把 `Chroma向量库/chroma_db` 复制到纯 ASCII 临时路径再检索；结果仍写回中文成果目录。
