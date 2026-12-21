$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"

Push-Location $root
try {
    & $python -X utf8 ".\task14_rag_optimization.py"
}
finally {
    Pop-Location
}
