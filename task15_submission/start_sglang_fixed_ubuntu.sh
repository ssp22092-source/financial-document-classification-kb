#!/usr/bin/env bash
set -euo pipefail

VENV_DIR="${VENV_DIR:-$HOME/.venvs/sglang100}"
MODEL_ID="${MODEL_ID:-Qwen/Qwen2.5-3B-Instruct}"
LOG_FILE="/mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs/sglang.log"
LOCAL_MODEL_DIR="${LOCAL_MODEL_DIR:-$HOME/models/Qwen2.5-3B-Instruct}"

source "$VENV_DIR/bin/activate"

export HF_ENDPOINT=https://hf-mirror.com
export HF_HUB_DISABLE_TELEMETRY=1
export HF_HUB_DISABLE_SSL_VERIFICATION=1
export TOKENIZERS_PARALLELISM=false

echo "Ensuring a complete local Qwen model snapshot."
python -c "from huggingface_hub import snapshot_download; snapshot_download('Qwen/Qwen2.5-3B-Instruct', local_dir='$LOCAL_MODEL_DIR', max_workers=4)"

export SITE_PACKAGES="$VENV_DIR/lib/python3.12/site-packages"
export CUDA_HOME="$SITE_PACKAGES/nvidia/cu13"
export CC=gcc
export LIBRARY_PATH="/usr/lib/wsl/lib:${LIBRARY_PATH:-}"
export LD_LIBRARY_PATH="$CUDA_HOME/lib:${LD_LIBRARY_PATH:-}"
export NVCC_APPEND_FLAGS="-DCCCL_DISABLE_CTK_COMPATIBILITY_CHECK"
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy

mkdir -p "$CUDA_HOME/lib64"
if [ -e "$CUDA_HOME/lib/libcudart.so.13" ]; then
  ln -sfn "$CUDA_HOME/lib/libcudart.so.13" "$CUDA_HOME/lib64/libcudart.so"
  ln -sfn "$CUDA_HOME/lib/libcudart.so.13" "$CUDA_HOME/lib64/libcudart.so.13"
fi

sglang serve \
  --model-path "$LOCAL_MODEL_DIR" \
  --served-model-name Qwen2.5-3B-Instruct \
  --host 0.0.0.0 \
  --port 30000 \
  --context-length 8192 \
  --max-running-requests 1 \
  --mem-fraction-static 0.80 \
  --attention-backend triton \
  --sampling-backend pytorch \
  --disable-prefill-cuda-graph 2>&1 | tee "$LOG_FILE"
