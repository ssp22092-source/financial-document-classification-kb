#Requires -RunAsAdministrator
$ErrorActionPreference = "Stop"
$logPath = Join-Path $PSScriptRoot "ollama_setup.log"

Start-Transcript -Path $logPath -Force
try {
    Write-Host "Stopping the stalled WSL vLLM process to free GPU memory."
    & wsl.exe --shutdown
    Start-Sleep -Seconds 3

    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) {
        $wingetCandidate = Get-ChildItem "C:\Program Files\WindowsApps" -Filter winget.exe -Recurse -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if (-not $wingetCandidate) {
            throw "winget.exe was not found."
        }
        $wingetPath = $wingetCandidate.FullName
    }
    else {
        $wingetPath = $winget.Source
    }

    Write-Host "Installing Ollama through winget."
    & $wingetPath install --id Ollama.Ollama --exact --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "winget returned $LASTEXITCODE. Checking whether Ollama is already installed."
    }

    $ollamaCandidates = @(
        "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe",
        "$env:ProgramFiles\Ollama\ollama.exe"
    )
    $ollamaExe = $ollamaCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $ollamaExe) {
        $cmd = Get-Command ollama.exe -ErrorAction SilentlyContinue
        if ($cmd) {
            $ollamaExe = $cmd.Source
        }
    }
    if (-not $ollamaExe) {
        throw "Ollama installation completed but ollama.exe was not found."
    }

    $endpointReady = $false
    try {
        Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/version" -TimeoutSec 5 | Out-Null
        $endpointReady = $true
    }
    catch {
        $endpointReady = $false
    }

    if (-not $endpointReady) {
        Write-Host "Starting Ollama server."
        Start-Process -FilePath $ollamaExe -ArgumentList "serve" -WindowStyle Hidden
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 1
            try {
                Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/version" -TimeoutSec 3 | Out-Null
                $endpointReady = $true
                break
            }
            catch {
            }
        }
    }
    if (-not $endpointReady) {
        throw "Ollama server did not become ready on port 11434."
    }

    Write-Host "Pulling Qwen2.5 3B. The first download can take several minutes."
    & $ollamaExe pull qwen2.5:3b
    if ($LASTEXITCODE -ne 0) {
        throw "Ollama model pull failed with exit code $LASTEXITCODE."
    }

    Write-Host "Installed models:"
    & $ollamaExe list

    $body = @{
        model = "qwen2.5:3b"
        messages = @(
            @{ role = "user"; content = "Explain RAG in one sentence." }
        )
        stream = $false
    } | ConvertTo-Json -Depth 10
    $response = Invoke-RestMethod `
        -Uri "http://127.0.0.1:11434/v1/chat/completions" `
        -Method Post `
        -ContentType "application/json" `
        -Body $body `
        -TimeoutSec 300
    Write-Host "Test response:"
    Write-Host $response.choices[0].message.content
    Write-Host "OpenAI-compatible endpoint: http://127.0.0.1:11434/v1"
}
finally {
    Stop-Transcript
}
