# 任务11运行说明

任务11使用任务10的 `chunks.jsonl`、`vectors.npy` 和 `embedding_manifest.json`。

提交目录已经包含运行所需的 `task10_chunk_embedding.py` 和 `task10_run`，
无需再从其他目录复制。

如果任务专用环境不存在，先把 `..\work\task11_venv` 改为自己的虚拟环境路径，再执行：

```powershell
python -m venv --system-site-packages ..\work\task11_venv
..\work\task11_venv\Scripts\python.exe -m pip install -r requirements_task11.txt
```

## 一键运行

```powershell
powershell -ExecutionPolicy Bypass -File .\run_task11.ps1
```

该脚本会先建库，再启动第二个 Python 进程完成重载和查询。

## 1. 建库

```powershell
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe task11_chroma_rag.py --mode build --reset
```

## 2. 独立进程重载并检索

```powershell
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe task11_chroma_rag.py --mode query
```

第二条命令必须单独执行。它会重新打开 `task11_run/chroma_db`，验证本地持久化数据可以恢复，然后完成 5 个问题、Top-k 和元数据过滤查询。

## 输出文件

- `task11_run/chroma_db`：Chroma 持久化库
- `task11_run/build_validation.json`：建库校验
- `task11_run/reload_validation.json`：重载校验
- `task11_run/query_results.csv`：Top-k 查询结果
- `task11_run/evidence_check.csv`：5 个问题证据核对
- `task11_run/rrf_comparison.csv`：向量与 RRF 混合检索对比
- `task11_run/task11_summary.png`：汇总截图
- `task11_run/report.md`：完整报告
