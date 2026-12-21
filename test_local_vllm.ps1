param(
    [string]$BaseUrl = "http://127.0.0.1:8000/v1",
    [string]$Model = "Qwen/Qwen2.5-3B-Instruct"
)

$ErrorActionPreference = "Stop"
$models = Invoke-RestMethod -Uri "$BaseUrl/models" -TimeoutSec 20
$models | ConvertTo-Json -Depth 5

$body = @{
    model = $Model
    messages = @(
        @{ role = "user"; content = "Explain RAG in one sentence." }
    )
    temperature = 0
    max_tokens = 100
} | ConvertTo-Json -Depth 10

$response = Invoke-RestMethod `
    -Uri "$BaseUrl/chat/completions" `
    -Method Post `
    -ContentType "application/json" `
    -Body $body `
    -TimeoutSec 180

$response.choices[0].message.content
