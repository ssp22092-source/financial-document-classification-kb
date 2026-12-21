# 任务14：RAG评测与优化

## 单变量

```text
Top-k: 5 -> 12
```

其余条件固定：BGE-M3、Chroma、512字符切块、80字符重叠、过滤条件、
回答Prompt、回答模型和 temperature=0。

## PyCharm 配置

```text
Script path:
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs\task14_rag_optimization.py

Parameters:
留空

Working directory:
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs

Python interpreter:
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe
```

完整运行会重跑两版问答并执行 RAGAS。若只想从已有任务数据重建流程，
可使用 `--skip-ragas`；如果目录中已有 `ragas_summary.json`，脚本会复用该评测结果。

压缩包同时包含任务十至十三所依赖的 Python 模块。运行前仍需保证本地
BGE-M3 模型和 Chroma 数据库处于默认路径，或按脚本文档调整路径。

## 输出

结果保存在 `task14_run`，包括：

- `baseline_answers.csv` / `improved_answers.csv`
- `baseline_evaluation.csv` / `improved_evaluation.csv`
- `comparison.csv`
- `error_distribution.csv`
- `cost_comparison.csv`
- `ragas_baseline_per_question.csv`
- `ragas_improved_per_question.csv`
- `ragas_summary.json`
- `task6_dataset_snapshot.csv`
- `reference_notes.md`
- `node6_acceptance.md`
- `task14_summary.png`
- `report.md`
