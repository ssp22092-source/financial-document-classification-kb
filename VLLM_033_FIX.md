# vLLM 0.33.0 WSL2 Blackwell fix

Upstream testing shows that vLLM 0.33.0 works on WSL2 with an RTX 50-series
Blackwell GPU. Its V2 model runner falls back to device memory when pinned/UVA
memory is unavailable:

https://github.com/vllm-project/vllm/issues/50239

Run this in the Ubuntu terminal:

```bash
cd /mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs
bash ./launch_vllm033_ubuntu.sh
```

The script creates a separate `~/.venvs/vllm033` environment and uses the
already downloaded Qwen model cache when available. It keeps the V2 runner so
its UVA fallback remains active, while explicitly selecting Triton attention
and eager mode to avoid the FlashAttention path that stalled on this machine.

Keep the Ubuntu window open while the service runs. The log is:

```text
vllm_033.log
```

If vLLM 0.33.0 is already installed, start it without running pip again:

```bash
cd /mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs
bash ./start_vllm033_existing_ubuntu.sh
```
