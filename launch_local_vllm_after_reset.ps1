#Requires -RunAsAdministrator
$ErrorActionPreference = "Stop"
$logPath = Join-Path $PSScriptRoot "vllm_after_gpu_reset.log"

Start-Transcript -Path $logPath -Force
try {
    Write-Host "Starting Ubuntu and vLLM 0.27.1 after the GPU reset."
    $command = "cd /mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs && bash ./start_vllm027_existing_ubuntu.sh"
    & wsl.exe -d Ubuntu -- bash -lc $command
    if ($LASTEXITCODE -ne 0) {
        throw "vLLM exited with code $LASTEXITCODE. Check vllm_027.log."
    }
}
finally {
    Stop-Transcript
}
