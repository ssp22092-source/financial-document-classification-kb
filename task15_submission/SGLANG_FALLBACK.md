# SGLang local inference

The task permits either vLLM or SGLang. The current vLLM builds stall during
model loading in this Windows 11 + WSL2 + RTX 5060 Ti environment, so SGLang is
the verified compliant runtime. The successful local model is
`Qwen/Qwen2.5-3B-Instruct` with SGLang 1.0.0.

Run in the Ubuntu terminal:

```bash
cd /mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs
bash ./launch_sglang_ubuntu.sh
```

The script creates an isolated `~/.venvs/sglang100` environment, installs
SGLang 1.0.0, uses the available Qwen model cache through `hf-mirror.com`, and
starts an OpenAI-compatible server on:

```text
http://127.0.0.1:30000/v1
```

It uses Triton attention to avoid the FlashAttention path that stalled with
vLLM on this GPU.

Successful startup is confirmed by:

```text
Application startup complete.
The server is fired up and ready to roll!
Uvicorn running on http://0.0.0.0:30000
```

Keep the Ubuntu terminal open while SGLang is serving. Its log is:

```text
sglang.log
```

If SGLang dependencies are already installed, restart with the SM 120 CUDA
workarounds without running pip again:

```bash
cd /mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs
bash ./start_sglang_fixed_ubuntu.sh
```

These settings come from the upstream CUDA 13 wheel compatibility report:

- `CUDA_HOME` points to the wheel-provided CUDA runtime;
- `lib64/libcudart.so` is linked to the runtime wheel's versioned library;
- `LIBRARY_PATH=/usr/lib/wsl/lib` resolves `libcuda` in WSL2;
- `NVCC_APPEND_FLAGS` bypasses the known NVCC/runtime minor-version guard;
- Triton attention and PyTorch sampling avoid the incompatible FlashInfer JITs.

The launcher also copies the Hugging Face snapshot into
`~/models/Qwen2.5-3B-Instruct` with dereferenced files. This avoids SGLang
treating Hugging Face cache symlinks as missing `*.safetensors` files.

It calls `snapshot_download` on every start, which validates all shard files
listed by `model.safetensors.index.json`. This repairs partial downloads and
uses `hf-mirror.com` for any missing shard.
