$ErrorActionPreference = "Stop"

$Python = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"
$Script = Join-Path $PSScriptRoot "task12_rag_answer.py"

# 推荐先在终端设置密钥（不要把密钥写进任何提交文件）：
#   $env:TASK12_LLM_API_KEY = "<接口key>"
#   $env:TASK12_LLM_BASE_URL = "https://open.bigmodel.cn/api/paas/v4/"
# 未设置时程序会回退读取本机 Downloads/config.json 的 local2 profile。

& $Python $Script
