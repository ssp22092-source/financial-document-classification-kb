$ErrorActionPreference = "Stop"

$Python = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"
$Script = Join-Path $PSScriptRoot "task11_chroma_rag.py"
$Task10Dir = Join-Path $PSScriptRoot "..\任务10向量数据"
$OutputDir = Join-Path $PSScriptRoot "..\检索结果与重载验证"

Write-Host "Step 1: build Chroma database"
& $Python $Script --mode build --reset --task10-dir $Task10Dir --output-dir $OutputDir

Write-Host "Step 2: reload in a separate process and run retrieval"
& $Python $Script --mode query --task10-dir $Task10Dir --output-dir $OutputDir
