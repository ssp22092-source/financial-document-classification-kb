#Requires -RunAsAdministrator
$ErrorActionPreference = "Stop"
$logPath = Join-Path $PSScriptRoot "wsl_install.log"

Start-Transcript -Path $logPath -Force
try {
    Write-Host "Installing WSL and Ubuntu. This may require a reboot."
    & wsl.exe --install --no-distribution --web-download
    if ($LASTEXITCODE -ne 0) {
        throw "WSL component installation failed with exit code $LASTEXITCODE"
    }

    $installed = (& wsl.exe --list --quiet 2>$null | ForEach-Object { $_.Trim() }) -join "`n"
    if ($installed -notmatch '(?m)^Ubuntu') {
        & wsl.exe --install -d Ubuntu --web-download
        $ubuntuExit = $LASTEXITCODE
        if ($ubuntuExit -ne 0) {
            Write-Warning "Ubuntu registration returned $ubuntuExit. A following 'already exists' result is safe; do not uninstall the distro."
        }
    }
    else {
        Write-Host "Ubuntu is already registered; skipping duplicate installation."
    }
    Write-Host "WSL installation step completed. If Windows requires a restart, reboot and run resume_vllm_admin.ps1."
}
finally {
    Stop-Transcript
}
