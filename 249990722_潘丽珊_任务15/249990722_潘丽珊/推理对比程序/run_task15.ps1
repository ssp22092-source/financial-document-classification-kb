$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"

Push-Location $scriptDir
try {
    & $python -X utf8 ".\run_task15_offline.py" @args
}
finally {
    Pop-Location
}
