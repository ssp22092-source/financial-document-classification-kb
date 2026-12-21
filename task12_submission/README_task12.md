# 任务12运行说明

任务12复用本目录中的 Chroma 库 `task11_run/chroma_db`，并通过
`C:\Users\Administrator\Downloads\interface\interface\textModel.py`
中的 `LLM` 接口生成带引用回答。

如果 `interface.textModel.LLM` 返回余额不足或临时不可用，程序会自动切换到
`Qwen3.6-35B` 的 OpenAI 兼容接口继续回答，实际模型会写入报告。

## 运行

一键运行：

```powershell
cd C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs\task12_submission
powershell -ExecutionPolicy Bypass -File .\run_task12.ps1
```

也可以在 PyCharm Terminal 中直接执行：

```powershell
cd C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs\task12_submission
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe task12_rag_answer.py
```

## 结果

- `task12_run/answers.csv/jsonl`：5 道回答和资料不足样例
- `task12_run/retrieved_evidence.csv/jsonl`：回答使用的检索证据
- `task12_run/citation_live_check.csv`：两条引用现场回查
- `task12_run/run_validation.json`：引用、回答和门控校验
- `task12_run/report.md`：完整报告
- `task12_run/task12_summary.png`：结果截图
