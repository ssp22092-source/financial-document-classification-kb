# 任务13运行说明（提交包内）

本程序离线读取任务12的问答与检索记录，以任务6的 65 份文档清单和原始 Markdown 为依据，逐题核验标准答案、系统回答、证据位置、引用和类别元数据，并做检索/生成/引用三类错误归因。

## 目录对应关系

- 程序：`上下文评测程序/task13_context_evaluation.py`
- 任务12结果：`任务12问答结果/answers.jsonl`、`retrieved_evidence.jsonl`
- 任务6数据集：`任务6数据集/task5_dictionary_auto.csv`（65 份清单）
- Chroma 库：`Chroma向量库/chroma_db`（用于 `--probe-topk` 探测）
- 原始 Markdown：`C:\Users\Administrator\Downloads\data_md_desensitized`（本机任务6数据源，换机时用 `--source-dir` 指定）
- 输出：`评测结果与截图/`

以上路径已写入 `run_task13.ps1`，无需手动传参；换机时只需修改脚本中的 `--source-dir`。

注意：本机 Chroma/HNSW 不能从含中文的路径加载索引。`run_task13.ps1` 会先把 `Chroma向量库/chroma_db` 复制到系统临时目录下的纯 ASCII 路径，再把该路径传给 `--probe-db`；结果仍写回中文成果目录。已用此方式复跑验证，`summary.json` 为 `passed`。

## 运行

```powershell
# 1. 安装依赖（本任务只需标准库，离线模式不调用大模型）
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe -m pip install -r 上下文评测程序/requirements_task13.txt

# 2. 一键运行（含 Top-k 探测）
powershell -ExecutionPolicy Bypass -File 上下文评测程序/run_task13.ps1
```

也可在 PyCharm 用运行项「任务13_上下文评测」执行。若不重跑探测，可去掉 `--probe-topk` 只做离线复核。

## 输出文件（写入 `评测结果与截图/`）

- `evaluation_manifest.csv`：逐题标准答案、系统回答、判定与错误归因
- `evidence_audit.csv`：关键证据组在 Top-k 中的位置
- `citation_audit.csv` / `answer_audit.csv`：引用与答案审计
- `classification_audit.csv`：任务6类别与 RAG 元数据类别核对
- `task6_dataset_snapshot.csv`：65 份任务6文档清单快照
- `topk_probe.csv`：Top-20 候选扫描及最小 Top-k 探测
- `case_q3_source_evidence.png`：失败案例答案/原文证据截图
- `task13_summary.png`：总体结果截图
- `report.md` / `summary.json`：完整报告与指标
