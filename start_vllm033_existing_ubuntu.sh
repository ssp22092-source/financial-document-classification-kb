#!/usr/bin/env bash
set -euo pipefail

VENV_DIR="${VENV_DIR:-$HOME/.venvs/vllm033}"
MODEL_ID="${MODEL_ID:-Qwen/Qwen2.5-3B-Instruct}"
LOG_FILE="/mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs/vllm_033.log"

source "$VENV_DIR/bin/activate"
python -c "import vllm, torch; print('vLLM:', vllm.__version__); print('CUDA:', torch.cuda.is_available())"

export HF_ENDPOINT=https://hf-mirror.com
export HF_HUB_DISABLE_TELEMETRY=1
export TOKENIZERS_PARALLELISM=false
export VLLM_USE_V2_MODEL_RUNNER=1
export VLLM_USE_FLASHINFER_SAMPLER=0
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy

vllm serve "$MODEL_ID" \
  --served-model-name Qwen2.5-3B-Instruct \
  --host 0.0.0.0 \
  --port 8000 \
  --max-model-len 8192 \
  --max-num-seqs 1 \
  --gpu-memory-utilization 0.80 \
  --dtype bfloat16 \
  --attention-backend TRITON_ATTN \
  --disable-custom-all-reduce \
  --enforce-eager 2>&1 | tee "$LOG_FILE"
