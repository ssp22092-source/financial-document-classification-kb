#Requires -RunAsAdministrator
$ErrorActionPreference = "Stop"
$launcherLog = Join-Path $PSScriptRoot "vllm_027_launcher.log"
$logLinux = "/mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs/vllm_027.log"

Start-Transcript -Path $launcherLog -Force
try {
Write-Host "Stopping the stalled WSL process and releasing GPU memory."
& wsl.exe --shutdown
Start-Sleep -Seconds 3

$command = @"
set -e
exec > >(tee -a '$logLinux') 2>&1
echo "[1/4] Creating Python environment"
if [ ! -x /root/.venvs/vllm027/bin/python ]; then
  python3.12 -m venv /root/.venvs/vllm027
fi
source /root/.venvs/vllm027/bin/activate
echo "[2/4] Installing vLLM 0.27.1"
python -m pip install --upgrade pip
python -m pip install "vllm==0.27.1" --extra-index-url https://download.pytorch.org/whl/cu130
echo "[3/4] Checking CUDA and vLLM"
python -c "import vllm, torch; print('vLLM:', vllm.__version__); print('Torch:', torch.__version__); print('CUDA:', torch.cuda.is_available())"
export HF_ENDPOINT=https://hf-mirror.com
export HF_HUB_DISABLE_TELEMETRY=1
export VLLM_USE_FLASHINFER_SAMPLER=0
export VLLM_USE_V2_MODEL_RUNNER=0
export NCCL_P2P_DISABLE=1
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
echo "[4/4] Starting vLLM server"
vllm serve Qwen/Qwen2.5-3B-Instruct \
  --served-model-name Qwen2.5-3B-Instruct \
  --host 0.0.0.0 \
  --port 8000 \
  --max-model-len 8192 \
  --max-num-seqs 1 \
  --gpu-memory-utilization 0.80 \
  --dtype bfloat16 \
  --attention-backend TRITON_ATTN \
  --disable-custom-all-reduce \
  --enforce-eager
"@

Write-Host "Installing vLLM 0.27.1 in /root/.venvs/vllm027 and starting the server."
Write-Host "Keep this window open. Log: vllm_027.log"
& wsl.exe -d Ubuntu -u root -- bash -lc $command
if ($LASTEXITCODE -ne 0) {
    throw "vLLM 0.27.1 setup failed with exit code $LASTEXITCODE. Check vllm_027.log."
}
}
finally {
    Stop-Transcript
}
