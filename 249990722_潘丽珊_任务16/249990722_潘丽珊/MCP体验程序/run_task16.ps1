# 任务16一键运行：MCP体验 + 归档SKILL + 高阶错误处理 + 最终校验
$ErrorActionPreference = "Stop"
$ROOT = Split-Path -Parent $PSScriptRoot
Set-Location -Path $ROOT

$PY = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"

Write-Host "=== 1/4 MCP 体验：client 连接 server 并调用工具 ==="
& $PY "MCP体验程序/task16_mcp_client.py"

Write-Host "=== 2/4 归档 SKILL：用任务5分类表归档全部 41 份（--limit 0）==="
& $PY "资料归档SKILL/finance-doc-archiver/scripts/archive_tool.py" --limit 0

Write-Host "=== 3/4 高阶任务：错误处理实测（8 个场景）==="
& $PY "校验脚本/task16_error_handling_check.py"

Write-Host "=== 4/4 最终校验 ==="
& $PY "校验脚本/task16_verify.py"

Write-Host "=== 任务16完成，产物在 运行结果/ ==="
