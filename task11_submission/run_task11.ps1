$ErrorActionPreference = "Stop"

$Python = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"
$Script = Join-Path $PSScriptRoot "task11_chroma_rag.py"

Write-Host "Step 1: build Chroma database"
& $Python $Script --mode build --reset

Write-Host "Step 2: reload in a separate process and run retrieval"
& $Python $Script --mode query
