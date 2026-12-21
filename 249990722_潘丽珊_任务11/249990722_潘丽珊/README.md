# 任务11：词向量库应用 —— 提交包（249990722_潘丽珊）

按任务要求提交：Chroma 本地库（可重新加载验证）、检索程序与结果记录、5 个问题的检索证据核对记录、top-k 参数说明；并完成 RRF 混合检索与纯向量检索对比（进阶选做）。

## 一、目录结构

```text
249990722_潘丽珊/
├── Chroma本地库与检索程序/
│   ├── task11_chroma_rag.py       # 核心程序：建库 / 独立进程重载 / 检索 / RRF / 证据核对
│   ├── task10_chunk_embedding.py  # 任务10切块与本地 BGE-M3 编码依赖
│   ├── requirements_task11.txt    # 依赖清单
│   ├── run_task11.ps1            # 一键运行：建库 + 另一个进程重载查询
│   └── README_task11.md          # 详细运行步骤与输出文件说明
├── 任务10向量数据/
│   ├── chunks.jsonl / chunks.csv  # 1144 个 chunk，含 file_id/page_no/chunk_id 等字段
│   ├── vectors.npy                # 1144×1024 BGE-M3 向量
│   ├── embedding_manifest.json    # 数据来源、切块与模型记录
│   └── report.md / validation_report.json 等
├── 检索结果与重载验证/
│   ├── chroma_db/                 # Chroma 持久化库（collection: financial_docs_bge_m3）
│   ├── build_validation.json      # 建库校验：1144 条、1024 维、cosine
│   ├── reload_validation.json     # 独立进程重载校验：重新打开库并完成 5 次查询
│   └── query_results.csv/jsonl    # 5 个问题的 Top-5 检索结果（含来源、页码、相似度）
├── 5个问题证据核对/
│   ├── evidence_check.csv/jsonl   # Top-3 逐条回原件核对：来源文件、页码、关键词
│   └── task11_summary.png         # 汇总截图（佐证）
├── 检索进阶RRF对比/
│   ├── rrf_comparison.csv         # 向量排名、BM25 排名、RRF 融合排名逐条对照
│   ├── rrf_ranked.jsonl           # RRF 融合后的完整排序结果
│   └── rrf_summary.csv            # Top-5 相关数汇总
├── 简答题答案_词向量佐证.md        # 章节测验“提交词向量佐证?”可直接引用的答案
└── 任务11词向量库应用报告.md       # 完整文字说明
```

## 二、运行方式（Python 3.8+）

```powershell
# 1. 安装依赖（按本机虚拟环境路径调整）
python -m venv --system-site-packages ..\work\task11_venv
..\work\task11_venv\Scripts\python.exe -m pip install -r Chroma本地库与检索程序/requirements_task11.txt

# 2. 一键运行：先建库，再另起一个进程重载并查询（脚本已自动带上任务10数据与输出目录参数）
powershell -ExecutionPolicy Bypass -File Chroma本地库与检索程序/run_task11.ps1

# 3. 分步运行（必须在两个独立进程中执行，才能证明本地库可恢复）
python Chroma本地库与检索程序/task11_chroma_rag.py --mode build --reset --task10-dir "任务10向量数据" --output-dir "检索结果与重载验证"
python Chroma本地库与检索程序/task11_chroma_rag.py --mode query --task10-dir "任务10向量数据" --output-dir "检索结果与重载验证"
```

`run_task11.ps1` 和 README_task11.md 中的 Python 路径为本机 `hi/work/task11_venv`，换机运行时改为自己的解释器即可。查询文本使用与任务10相同的本地 BGE-M3 权重编码（CLS + L2 归一化），无需公网 embedding 服务。

## 三、核心结果

- Chroma collection `financial_docs_bge_m3`：**1144 条 / 1024 维 / cosine**；元数据含 `chunk_id、file_id、page_no、category、source_file`，与任务10字段一致。
- 建库与查询分属两个进程：查询进程重新打开 `chroma_db`，恢复 collection 后完成检索，`reload_validation.json` 状态为 `passed`。
- 5 个问题 Top-5 检索：Top-1 **5/5 相关**；逐条回原件核对来源文件与页码，结果见 `evidence_check.csv`。
- Q2 按 `category`、Q3 按 `file_id`、Q5 按 `page_no` 做元数据过滤。
- 进阶对比：RRF 用 `1/(60+rank)` 融合 Chroma 向量排名与 BM25 2/3-gram 排名；Top-5 相关数纯向量 9/25、混合检索 10/25（差异不大，不默认 RRF 更优）。

## 四、合规与密钥

打包内容不含 API Key；任务10的 embedding 后端说明仅记录“教师 BGE-M3 服务 403，改用同权重本地模型”，未写入任何密钥。企业文档仅在本地处理。

## 五、Chroma 路径说明

本机 Chroma/HNSW 无法从含中文的路径加载索引。请用 `249990722_潘丽珊/Chroma本地库与检索程序/run_task11_offline.py`（PyCharm 运行项「任务11_一键复跑」）复跑：它会在纯 ASCII 临时目录完成建库和独立进程重载查询，再把结果同步回中文成果目录。
