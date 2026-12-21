#Requires -RunAsAdministrator
$ErrorActionPreference = "Stop"

$ubuntu = "Ubuntu"
& wsl.exe -d $ubuntu -u root -- bash -lc "test -x /root/.venvs/vllm/bin/vllm"
if ($LASTEXITCODE -ne 0) {
    throw "vLLM is not installed in /root/.venvs/vllm. Run resume_vllm_admin.ps1 first."
}

Write-Host "Stopping a previous vLLM server process if present."
& wsl.exe -d $ubuntu -u root -- bash -lc "for pid in `$(pgrep -f '/root/.venvs/vllm/bin/python.*vllm serve' || true); do kill -TERM `$pid 2>/dev/null || true; done; sleep 2; for pid in `$(pgrep -f '/root/.venvs/vllm/bin/python.*vllm serve' || true); do kill -KILL `$pid 2>/dev/null || true; done"

$logLinux = "/mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs/vllm_service.log"
$command = @"
export HF_ENDPOINT=https://hf-mirror.com
export HF_HUB_DISABLE_TELEMETRY=1
export VLLM_ATTENTION_BACKEND=TRITON_ATTN
export VLLM_USE_FLASHINFER_SAMPLER=0
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
source /root/.venvs/vllm/bin/activate
vllm serve Qwen/Qwen2.5-3B-Instruct \
  --served-model-name Qwen2.5-3B-Instruct \
  --host 0.0.0.0 \
  --port 8000 \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.80 \
  --dtype bfloat16 \
  --attention-backend TRITON_ATTN \
  --enforce-eager 2>&1 | tee '$logLinux'
"@

Write-Host "Starting local vLLM using https://hf-mirror.com"
Write-Host "Keep this window open while the model is running."
& wsl.exe -d $ubuntu -u root -- bash -lc $command
