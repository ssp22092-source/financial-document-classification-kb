#Requires -RunAsAdministrator
$ErrorActionPreference = "Stop"
$logPath = Join-Path $PSScriptRoot "vllm_setup_launcher.log"

$wslConfigSource = Join-Path $PSScriptRoot ".wslconfig"
$wslConfigTarget = Join-Path $env:USERPROFILE ".wslconfig"
$needsRestart = $false
if (Test-Path -LiteralPath $wslConfigTarget) {
    $currentConfig = Get-Content -Raw -LiteralPath $wslConfigTarget
    $newConfig = Get-Content -Raw -LiteralPath $wslConfigSource
    if ($currentConfig -ne $newConfig) {
        $backup = "$wslConfigTarget.backup-$((Get-Date).ToString('yyyyMMddHHmmss'))"
        Copy-Item -LiteralPath $wslConfigTarget -Destination $backup
        Copy-Item -LiteralPath $wslConfigSource -Destination $wslConfigTarget -Force
        $needsRestart = $true
    }
}
else {
    Copy-Item -LiteralPath $wslConfigSource -Destination $wslConfigTarget -Force
    $needsRestart = $true
}
Write-Host "WSL mirrored-network configuration: $wslConfigTarget"

if ($needsRestart) {
    & wsl.exe --shutdown
    Start-Sleep -Seconds 2
}

$ubuntu = "Ubuntu"
& wsl.exe -d $ubuntu -u root -- bash -lc "echo WSL_OK"
if ($LASTEXITCODE -ne 0) {
    $rawList = (& wsl.exe --list --quiet 2>$null | Out-String)
    $cleanList = $rawList.Replace([string][char]0, "")
    $match = [regex]::Match($cleanList, "(?im)^\s*(Ubuntu[^\r\n]*)")
    if ($match.Success) {
        $ubuntu = $match.Groups[1].Value.Trim()
    }
    else {
        throw "Ubuntu could not be started directly. Open Ubuntu from the Start menu once, complete its first-run setup, then run this script again. WSL list output: $cleanList"
    }
}

Start-Transcript -Path $logPath -Force
try {
    Write-Host "Using WSL distribution: $ubuntu"
    & wsl.exe -d $ubuntu -u root -- bash -lc "echo WSL_OK; uname -a; command -v nvidia-smi; nvidia-smi"
    if ($LASTEXITCODE -ne 0) {
        throw "Ubuntu or WSL GPU check failed. Run 'wsl --update' and reboot Windows if required."
    }

    $setupLinux = "/mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs/setup_vllm_ubuntu.sh"
    $logLinux = "/mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs/vllm_setup.log"
    $bashCommand = "set -o pipefail; sed -i 's/\r$//' '$setupLinux'; bash '$setupLinux' 2>&1 | tee '$logLinux'"
    & wsl.exe -d $ubuntu -u root -- bash -lc $bashCommand
    if ($LASTEXITCODE -ne 0) {
        throw "The vLLM setup command failed. Check vllm_setup.log."
    }
    Write-Host "The vLLM installation completed and the server process has exited."
    Write-Host "Installation log: $logLinux"
    Write-Host "OpenAI-compatible endpoint: http://127.0.0.1:8000/v1"
}
finally {
    Stop-Transcript
}
