# 任务17一键运行：正常全流程 + 异常验证 + 断点续跑验证
$ErrorActionPreference = "Stop"
$ROOT = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -Path (Join-Path $ROOT "工程代码")

$PY = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"

Write-Host "=== 1/3 正常样本全流程（读取->分类->归档->检索）==="
& $PY -X utf8 "src/main.py"

Write-Host "=== 2/3 注入三类异常验证（损坏/未知类别/无答案，自动清理）==="
& $PY -X utf8 "src/main.py" --with-anomalies

Write-Host "=== 3/3 断点续跑验证（已处理文件应 SKIP_RESUME）==="
& $PY -X utf8 "src/main.py"

Write-Host "=== 任务17完成，结果在 工程代码/output/ 与 工程代码/logs/pipeline.log ==="
