# Reset WSL GPU-PV state and retry vLLM

The vLLM UVA issue was fixed with:

```bash
VLLM_USE_V2_MODEL_RUNNER=0
```

vLLM then entered the normal V1 model runner but stopped during weight loading.
This matches a known WSL GPU-PV state issue where restarting only WSL does not
recover the host-side GPU device.

Run this script from an Administrator PowerShell:

```powershell
cd "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\reset_gpu_launch_vllm_admin.ps1"
```

The screen may briefly flicker while Windows restarts the NVIDIA display
device. The script shuts down WSL first, resets the GPU device, checks
`nvidia-smi` inside Ubuntu, and starts vLLM again.

Logs:

```text
gpu_reset_vllm.log
vllm_027.log
```
