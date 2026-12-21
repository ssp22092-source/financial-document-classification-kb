# 本地 vLLM 安装说明

## 当前拦截原因

当前 Codex 会话没有 Windows 管理员权限，`wsl --install` 和 Windows `sudo` 均无法提升。
安装 WSL 必须由管理员 PowerShell 执行一次。

## 第一步：以管理员身份安装 WSL

在开始菜单搜索 PowerShell，右键选择“以管理员身份运行”，然后执行：

```powershell
Set-ExecutionPolicy -Scope Process Bypass
cd "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs"
.\install_wsl_ubuntu.ps1
```

如果系统要求重启，完整重启电脑后再次以管理员身份执行同一脚本。

如果出现 `Wsl/InstallDistro/ERROR_ALREADY_EXISTS`，说明发行版已经存在，
不要删除或重装。关闭该提示后直接执行续装脚本：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\resume_vllm_admin.ps1
```

该脚本会自动配置 WSL 镜像网络，并保存已有 `.wslconfig` 的备份。
安装过程会在当前管理员 PowerShell 中持续显示；服务启动后请保持该窗口开启。

## 第二步：启动 Ubuntu

从开始菜单打开 Ubuntu，完成用户名和密码初始化，然后执行：

```bash
sudo apt update
sudo apt install -y dos2unix
dos2unix "/mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs/setup_vllm_ubuntu.sh"
chmod +x "/mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs/setup_vllm_ubuntu.sh"
"/mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs/setup_vllm_ubuntu.sh"
```

脚本会：

- 检查 WSL 中的 NVIDIA GPU；
- 安装 Python 3.12；
- 创建 `~/.venvs/vllm`；
- 安装最新 vLLM 与 CUDA 13 依赖；
- 下载 `Qwen/Qwen2.5-3B-Instruct`；
- 在 `http://127.0.0.1:8000/v1` 启动 OpenAI 兼容服务。

## 第三步：从 Windows 测试

如果 vLLM 已安装但官方 Hugging Face 地址不可达，使用国内镜像启动模型，
不需要重新安装 vLLM：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_vllm_model_admin.ps1
```

服务运行期间不要关闭该管理员 PowerShell 窗口。

另开一个普通 PowerShell：

```powershell
cd "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs"
.\test_local_vllm.ps1
```

## 任务十五切换配置

服务测试通过后，在 `task15_model_profiles.json` 增加：

```json
"local_vllm": {
  "label": "本地vLLM Qwen",
  "model": "Qwen/Qwen2.5-3B-Instruct",
  "base_url": "http://127.0.0.1:8000/v1"
}
```

然后只切换到该配置运行，不修改 RAG 数据和 Prompt。

## 注意事项

- vLLM 官方 wheel 是 Linux 包，原生 Windows Python 不能直接安装。
- 首次启动需要下载数 GB 模型，耗时取决于网络。
- 16GB 显存建议先使用 3B 级模型；不要直接启动 35B 全精度模型。
- WSL 安装和重启属于系统级操作，安装脚本必须由你本人在 UAC 弹窗中确认。
