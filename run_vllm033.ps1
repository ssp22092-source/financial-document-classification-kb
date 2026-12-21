$ErrorActionPreference = "Stop"

$distro = "Ubuntu"
$command = "cd /mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs && bash ./start_vllm033_existing_ubuntu.sh"

Write-Host "Starting vLLM inside WSL distribution: $distro"
& wsl.exe -d $distro -- bash -lc $command
if ($LASTEXITCODE -ne 0) {
    throw "vLLM exited with code $LASTEXITCODE. Check vllm_033.log."
}
