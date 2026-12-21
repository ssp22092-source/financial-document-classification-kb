# Windows 原生 Ollama 备用方案

vLLM 已完成安装，但在当前 RTX 5060 Ti 的 WSL 环境中两次停在模型加载阶段。
为避免继续调试深度学习运行时，改用 Windows 原生 Ollama。

在管理员 PowerShell 中执行：

```powershell
cd "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\install_ollama_admin.ps1"
```

脚本会：

- 通过 winget 安装 Ollama；
- 启动本地服务；
- 下载 `qwen2.5:3b`；
- 调用 OpenAI 兼容接口进行测试。

完成后服务地址为：

```text
http://127.0.0.1:11434/v1
```

日志保存在：

```text
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs\ollama_setup.log
```
