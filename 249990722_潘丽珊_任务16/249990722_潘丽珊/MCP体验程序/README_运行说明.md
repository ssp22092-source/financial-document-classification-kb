# 运行说明（任务16）

## 环境

- Python：任务11虚拟环境 `hi/work/task11_venv`（Python 3.12.10）
- 依赖：`mcp>=1.28,<2`、`httpx`、`pydantic`（见 `requirements_task16.txt`）
- 无需联网、无需密钥；数据已随包提供。

## 一键运行

在提交包根目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File MCP体验程序/run_task16.ps1
```

依次完成：① MCP 体验（client 拉起 server 并调用工具）；② 归档 SKILL（--limit 0 归档全部 41 份）；③ 高阶错误处理实测；④ 最终校验。结果写入 `运行结果/`。

## 分步运行

```powershell
$PY = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"

# ① MCP 体验：client 通过 stdio 拉起 task16_mcp_server.py
& $PY MCP体验程序/task16_mcp_client.py

# ② 归档 SKILL：用任务5分类表归档全部样本
& $PY 资料归档SKILL/finance-doc-archiver/scripts/archive_tool.py --limit 0

# ③ 高阶：错误处理实测（8 个场景）
& $PY 校验脚本/task16_error_handling_check.py

# ④ 最终校验
& $PY 校验脚本/task16_verify.py
```

## 换机 / 换数据

脚本默认读取提交包内 `依赖数据/`。若要使用本机其他路径，设置环境变量即可，无需改代码：

```powershell
$env:TASK16_TASK5_CSV = "D:\your\task5_dictionary_auto.csv"
$env:TASK16_SOURCE_DIR = "D:\your\data_md_desensitized"
$env:TASK16_OUTPUT_DIR = "D:\your\运行结果"
```

## MCP 如何接入 WorkBuddy

`task16_mcp_server.py` 已在 WorkBuddy 的 `~/.workbuddy/mcp.json` 中注册为 `task16-demo-mcp`（stdio，command 指向 task11_venv 的 python.exe，args 指向该 server 脚本）。启动后可见 `add`、`greet` 两个工具。
