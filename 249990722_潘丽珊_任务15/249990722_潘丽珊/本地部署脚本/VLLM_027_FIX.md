# vLLM RTX 50 series compatibility fix

The initial installation used vLLM 0.34.0 and stopped at model loading on an
RTX 5060 Ti (SM 120). A matching upstream compatibility report states that
vLLM 0.28.0 and 0.29.0 can freeze during startup on RTX 50-series hardware,
while 0.27.1 works:

https://github.com/vllm-project/vllm/issues/54237

Run the following in an Administrator PowerShell:

```powershell
cd "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\launch_vllm027_admin.ps1"
```

The script creates a separate `/root/.venvs/vllm027` environment, so the
existing vLLM 0.34.0 environment is not destroyed. It stops the stalled WSL
process, installs vLLM 0.27.1, and starts `Qwen/Qwen2.5-3B-Instruct` with
Triton attention and eager mode.

Keep the Administrator PowerShell window open while waiting for:

```text
Application startup complete.
Uvicorn running on http://0.0.0.0:8000
```

If the Windows launcher exits without creating `vllm_027.log`, run the setup
directly inside the Ubuntu terminal instead:

```bash
cd /mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs
bash ./launch_vllm027_ubuntu.sh
```

This avoids a Windows PowerShell to WSL invocation issue. Keep the Ubuntu
terminal open while vLLM is serving requests.

## UVA fix for WSL2

The WSL2 run exposed `RuntimeError: UVA is not available`. This is a known
vLLM V2 model-runner issue on WSL2. The supported escape hatch is:

```bash
export VLLM_USE_V2_MODEL_RUNNER=0
```

After vLLM 0.27.1 has been installed, restart it directly with:

```bash
cd /mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs
bash ./start_vllm027_existing_ubuntu.sh
```

Do not close the Ubuntu window while vLLM is serving requests.
