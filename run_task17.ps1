# 任务17 一键运行：端到端流水线（读取→分类→归档→检索）+ 异常验证
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

$PY = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"

Write-Host "=== 1/2 正常样本全流程 ==="
& $PY task17_pipeline.py

Write-Host "=== 2/2 异常样本全流程（注入三类异常）==="
& $PY task17_pipeline.py --with-anomalies

Write-Host "=== 任务17完成，产物在 task17_run\ 与 task17_submission\output\ ==="
