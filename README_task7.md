# 任务7运行说明

## 运行环境

使用任务11/12已经配置好的虚拟环境：

```text
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe
```

该环境同时包含 `interface` 所需的 `langchain-openai`。

## 运行

一键运行：

```powershell
cd C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs
powershell -ExecutionPolicy Bypass -File .\run_task7.ps1
```

也可以在 PyCharm Terminal 中执行：

```powershell
cd C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs
..\work\task11_venv\Scripts\python.exe task7_rule_llm_classify.py
```

运行后会读取：

- `E:\financial_document_project\config.json`
- `E:\financial_document_project\prompt.json`
- `E:\financial_document_project\task5_dictionary_auto.csv`
- `C:\Users\Administrator\Downloads\data_md_desensitized`

结果保存在 `task7_run`。
