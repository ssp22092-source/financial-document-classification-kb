#Requires -RunAsAdministrator
$ErrorActionPreference = "Stop"
$logPath = Join-Path $PSScriptRoot "gpu_reset_vllm.log"

Start-Transcript -Path $logPath -Force
try {
    Write-Host "Stopping WSL before resetting the GPU device."
    & wsl.exe --shutdown
    Start-Sleep -Seconds 5

    $enumOutput = (& pnputil.exe /enum-devices /class Display /connected | Out-String)
    Write-Host $enumOutput
    $match = [regex]::Match(
        $enumOutput,
        "Instance ID:\s+(PCI\\VEN_10DE[^\r\n]+)"
    )
    if (-not $match.Success) {
        throw "Could not find the NVIDIA PCI display device."
    }
    $instanceId = $match.Groups[1].Value.Trim()

    Write-Host "Restarting display device: $instanceId"
    & pnputil.exe /restart-device $instanceId
    if ($LASTEXITCODE -ne 0) {
        throw "pnputil failed to restart the display device with exit code $LASTEXITCODE."
    }
    Start-Sleep -Seconds 10

    Write-Host "Checking NVIDIA access inside Ubuntu."
    & wsl.exe -d Ubuntu -u root -- bash -lc "nvidia-smi"
    if ($LASTEXITCODE -ne 0) {
        throw "NVIDIA access is unavailable inside Ubuntu after the device reset."
    }

    Write-Host "Starting vLLM with the verified WSL2 UVA workaround."
    $command = "cd /mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs && bash ./start_vllm027_existing_ubuntu.sh"
    & wsl.exe -d Ubuntu -- bash -lc $command
    if ($LASTEXITCODE -ne 0) {
        throw "vLLM exited with code $LASTEXITCODE. Check vllm_027.log."
    }
}
finally {
    Stop-Transcript
}
