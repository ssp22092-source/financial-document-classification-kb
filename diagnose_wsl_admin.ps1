#Requires -RunAsAdministrator
$ErrorActionPreference = "Continue"
$logPath = Join-Path $PSScriptRoot "wsl_diagnostic.log"

Start-Transcript -Path $logPath -Force
try {
    Write-Host "=== Identity ==="
    whoami

    Write-Host "=== WSL status ==="
    & wsl.exe --status
    Write-Host "exit=$LASTEXITCODE"

    Write-Host "=== WSL distributions ==="
    & wsl.exe --list --all --verbose
    Write-Host "exit=$LASTEXITCODE"

    Write-Host "=== Current-user registry distributions ==="
    Get-ChildItem "HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss" -ErrorAction SilentlyContinue |
        ForEach-Object {
            Get-ItemProperty $_.PSPath |
                Select-Object DistributionName,BasePath,Version,Flags
        } | Format-List

    Write-Host "=== Ubuntu AppX packages ==="
    Get-AppxPackage -AllUsers |
        Where-Object { $_.Name -match "Ubuntu|Debian|Linux" } |
        Select-Object Name,PackageFullName,Version,Status,InstallLocation |
        Format-List

    Write-Host "=== Ubuntu command aliases ==="
    Get-Command ubuntu,ubuntu2404,ubuntu22.04,ubuntu.exe,ubuntu2404.exe -ErrorAction SilentlyContinue |
        Select-Object Name,CommandType,Source |
        Format-List

    Write-Host "=== App execution aliases ==="
    Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WindowsApps" -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match "ubuntu|debian" } |
        Select-Object Name,FullName,Length,LinkType,Target |
        Format-List

    Write-Host "=== Optional features ==="
    foreach ($feature in @("Microsoft-Windows-Subsystem-Linux","VirtualMachinePlatform")) {
        Get-WindowsOptionalFeature -Online -FeatureName $feature |
            Select-Object FeatureName,State |
            Format-List
    }

    Write-Host "=== Pending reboot ==="
    $pending = @(
        "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
        "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired"
    ) | Where-Object { Test-Path $_ }
    if ($pending) {
        $pending
    }
    else {
        Write-Host "No standard pending-reboot marker found."
    }
}
finally {
    Stop-Transcript
}
