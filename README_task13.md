# 任务13：上下文优化与错误归因

## 作用

读取任务12的 6 条问答结果，以任务6的 65 份文档清单和原始 Markdown 为依据，
逐题核验标准答案、系统回答、Top-5 证据、引用和类别元数据，并把错误定位到
检索、生成或引用环节。

## PyCharm 运行配置

```text
Script path:
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs\task13_context_evaluation.py

Parameters:
--probe-topk

Working directory:
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs

Python interpreter:
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe
```

如果只需要离线复核已有任务12结果，把 Parameters 留空即可。

## 输出

运行后生成 `task13_run`：

- `evaluation_manifest.csv`：逐题标准答案、系统回答、判定和归因。
- `evidence_audit.csv`：关键证据组在 Top-k 中的位置。
- `citation_audit.csv`：引用文件、页码和 chunk 校验。
- `classification_audit.csv`：任务6类别与 RAG 元数据类别核对。
- `task6_dataset_snapshot.csv`：本次使用的 65 份任务6文档清单快照。
- `topk_probe.csv`：Top-20 候选扫描及最小 Top-k 探测。
- `case_q3_source_evidence.png`：失败案例的答案/原文证据截图。
- `task13_summary.png`：总体结果截图。
- `report.md`：完整实验报告。
