$ErrorActionPreference = "Stop"

$Python = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"
$Script = Join-Path $PSScriptRoot "task12_rag_answer.py"

& $Python $Script
