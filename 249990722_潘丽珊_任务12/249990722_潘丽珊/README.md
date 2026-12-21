# 任务12：RAG知识库搭建 —— 提交包（249990722_潘丽珊）

按任务截图的四项成果要求整理：能引用来源的 RAG 小程序与 5 题回答记录、资料不足回答样例、切块/向量/检索/生成四环节说明、节点验收；并完成两条引用现场回查与引用后校验。

## 一、目录结构

```text
249990722_潘丽珊/
├── RAG检索问答程序/
│   ├── task12_rag_answer.py       # 核心程序：retrieve→answer，带引用与资料不足门控
│   ├── task11_chroma_rag.py       # 任务11检索层依赖
│   ├── task10_chunk_embedding.py  # BGE-M3 编码依赖
│   ├── requirements_task12.txt
│   ├── run_task12.ps1
│   └── README_运行说明.md
├── interface接口/
│   └── textModel.py               # 老师接口的安全兼容版（密钥走环境变量）
├── Chroma向量库/
│   ├── chroma_db/                 # 复用任务11的持久化库（1144条）
│   └── build_validation.json / reload_validation.json
├── RAG检索结果与引用核对/
│   ├── answers.csv / answers.jsonl          # 5 道主问题 + 1 道资料不足样例
│   ├── retrieved_evidence.csv / jsonl       # 每道题 Top-5 证据
│   ├── citation_live_check.csv              # 两条引用现场回查
│   ├── run_validation.json                  # 校验结果（passed）
│   ├── task12_summary.png                   # 汇总截图
│   └── report.md / report.txt
├── 节点验收/
│   └── 节点验收记录.md            # 四项成果逐项验收
├── 任务12_RAG知识库搭建报告.md      # 完整文字说明
├── 简答题答案_RAG检索佐证.md        # 章节测验可直接引用
└── README.md
```

## 二、运行方式

```powershell
# 1. 安装依赖（Python 3.8+）
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe -m pip install -r RAG检索问答程序/requirements_task12.txt

# 2. 设置密钥（不要写入代码或提交文件）
$env:TASK12_LLM_API_KEY = "<接口key>"
$env:TASK12_LLM_BASE_URL = "https://open.bigmodel.cn/api/paas/v4/"

# 3. 运行（路径已在脚本中配置好）
powershell -ExecutionPolicy Bypass -File RAG检索问答程序/run_task12.ps1
```

程序会把新结果写回 `RAG检索结果与引用核对/`。若主接口不可用，自动切到 `TASK12_FALLBACK_MODEL`（默认 Qwen3.6-35B）OpenAI 兼容接口；两者都不可用时明确报错，不编造答案。

## 三、核心结果

- 5 道主问题：**5/5 有回答，5/5 带可回查引用**；引用标签由程序映射到真实 `file_id/page_no/chunk_id`。
- 资料不足样例：Q6 预测 2027 年营业收入 → “资料中未找到相关信息”，状态 `insufficient`，不编造出处。
- 两条引用现场回查：Q1-S1（F007 第1页）、Q2-S1（F051 第1页），文件存在、页码存在、正文匹配，**2/2 通过**。
- 引用后校验：`invalid_citations` 为空，自动核对引用来源与正文（高阶选做已完成）。
- 切块/向量/检索/生成四环节作用与节点验收见 `节点验收/节点验收记录.md` 与报告第 5、7 节。

## 四、安全合规说明

课程附件 `interface.zip` 中的 `textModel.py`、`tableModel.py`、`imageModel.py`、`intentRecognition.py` 含明文 API Key。本提交包**未复制原始接口包或任何密钥**，仅提供从环境变量读密钥的 `interface接口/textModel.py` 安全兼容版；历史回答结果本身不含密钥。若需使用老师原始接口，请自行从课程平台下载解压，并用 `TASK12_INTERFACE_ROOT` 指向解压目录。

## 五、Chroma 路径说明

本机 Chroma/HNSW 无法从含中文的路径加载索引。请运行 `RAG检索问答程序/run_task12_offline.py`（或 PyCharm 运行项「任务12_RAG问答」），它会先把 `Chroma向量库/chroma_db` 复制到纯 ASCII 临时路径再检索；结果仍写回中文成果目录。
