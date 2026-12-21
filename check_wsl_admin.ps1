#Requires -RunAsAdministrator
$ErrorActionPreference = "Stop"
$logPath = Join-Path $PSScriptRoot "wsl_admin_check.log"
Start-Transcript -Path $logPath -Force
try {
    Write-Host "Administrator identity: $(whoami)"
    & wsl.exe --status
    & wsl.exe --list --verbose
    $listExit = $LASTEXITCODE
    Write-Host "wsl --list exit code: $listExit"

    & wsl.exe -d Ubuntu -u root -- bash -lc "echo WSL_OK; whoami; uname -a; command -v nvidia-smi || true; nvidia-smi || true"
    $ubuntuExit = $LASTEXITCODE
    Write-Host "Ubuntu check exit code: $ubuntuExit"
}
finally {
    Stop-Transcript
}
