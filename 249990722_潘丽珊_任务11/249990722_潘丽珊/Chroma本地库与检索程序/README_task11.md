# 任务11运行说明（提交包内）

任务11使用任务10的 `chunks.jsonl`、`vectors.npy` 和 `embedding_manifest.json`。提交包中：

- 本脚本位于 `Chroma本地库与检索程序/`
- 任务10数据位于上一级 `任务10向量数据/`
- 输出位于上一级 `检索结果与重载验证/`

因此下方命令都必须带 `--task10-dir` 和 `--output-dir` 参数。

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
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe task11_chroma_rag.py --mode build --reset --task10-dir ..\任务10向量数据 --output-dir ..\检索结果与重载验证
```

## 2. 独立进程重载并检索

```powershell
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe task11_chroma_rag.py --mode query --task10-dir ..\任务10向量数据 --output-dir ..\检索结果与重载验证
```

第二条命令必须单独执行。它会重新打开 `检索结果与重载验证/chroma_db`，验证本地持久化数据可以恢复，然后完成 5 个问题、Top-k 和元数据过滤查询。

## 输出文件

- `检索结果与重载验证/chroma_db`：Chroma 持久化库
- `检索结果与重载验证/build_validation.json`：建库校验
- `检索结果与重载验证/reload_validation.json`：重载校验
- `检索结果与重载验证/query_results.csv`：Top-k 查询结果
- `5个问题证据核对/evidence_check.csv`：5 个问题证据核对
- `检索进阶RRF对比/rrf_comparison.csv`：向量与 RRF 混合检索对比
- `5个问题证据核对/task11_summary.png`：汇总截图
- `任务11词向量库应用报告.md`（上一级）：完整报告

## 五、Chroma 路径说明

本机 Chroma/HNSW 无法从含中文的路径加载索引。请用 `249990722_潘丽珊/Chroma本地库与检索程序/run_task11_offline.py`（PyCharm 运行项「任务11_一键复跑」）复跑：它会在纯 ASCII 临时目录完成建库和独立进程重载查询，再把结果同步回中文成果目录。
