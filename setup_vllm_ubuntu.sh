#!/usr/bin/env bash
set -euo pipefail

# WSL NAT mode cannot use a proxy bound to Windows localhost. Mirrored
# networking is configured by .wslconfig; clearing stale variables also keeps
# package managers from trying an unreachable 127.0.0.1 proxy.
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HF_HUB_DISABLE_TELEMETRY=1
export VLLM_ATTENTION_BACKEND=TRITON_ATTN
export VLLM_USE_FLASHINFER_SAMPLER=0

MODEL_ID="${MODEL_ID:-Qwen/Qwen2.5-3B-Instruct}"
SERVICE_PORT="${SERVICE_PORT:-8000}"
VENV_DIR="${VENV_DIR:-$HOME/.venvs/vllm}"

if [ "$(id -u)" -eq 0 ]; then
  SUDO=()
else
  SUDO=(sudo)
fi

echo "[1/5] Checking NVIDIA access from WSL"
if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "nvidia-smi was not found. Update the Windows NVIDIA driver before continuing." >&2
  exit 1
fi
nvidia-smi

echo "[2/5] Installing system packages"
"${SUDO[@]}" apt-get update
"${SUDO[@]}" apt-get install -y python3.12 python3.12-venv python3-pip curl git

echo "[3/5] Creating Python environment: $VENV_DIR"
python3.12 -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"
python -m pip install --upgrade pip setuptools wheel

echo "[4/5] Installing vLLM and downloading through $HF_ENDPOINT"
python -m pip install vllm --extra-index-url https://download.pytorch.org/whl/cu130
python -c "import vllm, torch; print('vLLM:', vllm.__version__); print('CUDA available:', torch.cuda.is_available())"

echo "[5/5] Launching OpenAI-compatible vLLM service"
echo "Model: $MODEL_ID"
echo "URL: http://127.0.0.1:$SERVICE_PORT/v1"
echo "The first start downloads the model and may take several minutes."
exec vllm serve "$MODEL_ID" \
  --host 0.0.0.0 \
  --port "$SERVICE_PORT" \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.80 \
  --dtype bfloat16 \
  --attention-backend TRITON_ATTN \
  --enforce-eager
