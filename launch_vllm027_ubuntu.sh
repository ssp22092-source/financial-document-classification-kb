#!/usr/bin/env bash
set -euo pipefail

VLLM_VERSION="${VLLM_VERSION:-0.27.1}"
MODEL_ID="${MODEL_ID:-Qwen/Qwen2.5-3B-Instruct}"
VENV_DIR="${VENV_DIR:-$HOME/.venvs/vllm027}"
LOG_FILE="/mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs/vllm_027.log"

unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HF_HUB_DISABLE_TELEMETRY=1
export VLLM_USE_FLASHINFER_SAMPLER=0
export VLLM_USE_V2_MODEL_RUNNER=0

echo "[1/4] Creating Python environment: $VENV_DIR"
python3.12 -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"

echo "[2/4] Installing vLLM $VLLM_VERSION"
python -m pip install --upgrade pip
python -m pip install "vllm==$VLLM_VERSION" \
  --extra-index-url https://download.pytorch.org/whl/cu130

echo "[3/4] Checking CUDA and vLLM"
python -c "import vllm, torch; print('vLLM:', vllm.__version__); print('Torch:', torch.__version__); print('CUDA:', torch.cuda.is_available())"

echo "[4/4] Starting vLLM"
vllm serve "$MODEL_ID" \
  --served-model-name Qwen2.5-3B-Instruct \
  --host 0.0.0.0 \
  --port 8000 \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.80 \
  --dtype bfloat16 \
  --attention-backend TRITON_ATTN \
  --enforce-eager 2>&1 | tee "$LOG_FILE"
