# 任务14 RAG评测与优化：运行说明

## 唯一变量

```text
Top-k: 5 -> 12
```

其余条件固定：BGE-M3 查询向量、Chroma collection、512 字符切块、
80 字符重叠、元数据过滤条件、回答 Prompt、回答模型和 temperature=0。
两组回答在同一个 Python 进程中顺序执行，使用同一组查询向量和同一个
模型实例，避免换模型或重建索引带来的混杂因素。

## 一键运行（推荐）

```powershell
powershell -ExecutionPolicy Bypass -File RAG评测优化程序/run_task14.ps1
```

`run_task14_offline.py` 会先把 `Chroma向量库/chroma_db` 复制到 `%TEMP%`
下的纯 ASCII 路径再检索（本机 HNSW 索引无法从中文路径加载），并默认
使用 `--skip-ragas` 复用仓库中已保存的 RAGAS 非 LLM 指标结果。

如需重新请求大模型并重新计算 RAGAS，可去掉 `--skip-ragas`，并设置：

- `TASK12_LLM_API_KEY`：回答模型接口密钥
- `TASK12_LLM_BASE_URL`：回答模型接口地址
- `TASK14_LLM_CONFIG`：备用本机 `config.json` 路径（含 local2 profile）
- `TASK14_MODEL_DIR`：本地 BGE-M3 模型目录

所有密钥只从环境变量或本机配置文件读取，提交包中不含明文密钥。

## 输出目录

结果写入 `评测结果/`，包含：

- `baseline_answers.csv` / `improved_answers.csv`：两版逐题回答
- `baseline_evaluation.csv` / `improved_evaluation.csv`：逐题正确性与错误归因
- `comparison.csv` / `error_distribution.csv`：前后对比与三类错误分布
- `cost_comparison.csv`：耗时、调用次数与上下文规模（高阶成本维度）
- `ragas_baseline_per_question.csv` / `ragas_improved_per_question.csv`
- `ragas_summary.json`：RAGAS 0.4.4 非 LLM 上下文指标
- `task6_dataset_snapshot.csv`：任务6数据集快照
- `node6_acceptance.md`：节点6验收记录
- `reference_notes.md`：RAGAS 链接、版本与框架比较
- `task14_summary.png`：综合结果截图
- `report.md`：完整测评报告（同时复制到包根目录）

## 依赖

见 `requirements_task14.txt`；Python 解释器使用 `hi/work/task11_venv`。
