# 任务16：分类模型封装 — 提交说明

学号姓名：249990722 潘丽珊

把已实现的分类/归档能力封装为可复用的 SKILL 资产，并完成现成 MCP 的体验与核对。本提交包包含三项成果：MCP 体验记录、经修改并运行的 SKILL、SKILL 步骤与真实工具的对应关系，以及节点7验收和高阶错误处理实测。

## 目录结构

```
249990722_潘丽珊/
├── README.md                          # 本文件
├── 简答题答案_提交MCP对应代码.md       # 章节测验：提交 MCP 对应代码
├── 任务16_分类模型封装报告.md          # 汇总报告
├── MCP体验程序/
│   ├── task16_mcp_server.py           # 最小 FastMCP Server（add / greet）
│   ├── task16_mcp_client.py           # MCP 客户端：发现 + 调用工具，写体验记录
│   └── requirements_task16.txt        # 依赖
├── 资料归档SKILL/
│   └── finance-doc-archiver/
│       ├── SKILL.md                   # SKILL：name / description / steps（6 步）
│       └── scripts/archive_tool.py    # SKILL 的真实执行工具（6 个函数）
├── 校验脚本/
│   ├── task16_verify.py               # 最终校验：SKILL/映射/清单/日志一致性
│   └── task16_error_handling_check.py # 高阶：错误处理 8 场景实测
├── 运行结果/
│   ├── mcp_experience.json            # ① 经过试用的 MCP 记录
│   ├── archive/                       # ② SKILL 运行结果（41 份归档 + 清单 + 日志 + 映射 + 错误处理）
│   ├── node7_acceptance.md            # ④ 节点7验收记录
│   └── report.md / report.txt         # 运行报告
└── 依赖数据/
    ├── task5_dictionary_auto.csv      # 任务5分类表（65 行）
    └── data_md_desensitized/          # 65 份脱敏样本 Markdown（自包含）
```

## 运行方式

用任务11虚拟环境（Python 3.12.10），在提交包根目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File MCP体验程序/run_task16.ps1
```

或分步：

```powershell
$PY = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"
& $PY MCP体验程序/task16_mcp_client.py
& $PY 资料归档SKILL/finance-doc-archiver/scripts/archive_tool.py --limit 0
& $PY 校验脚本/task16_error_handling_check.py
& $PY 校验脚本/task16_verify.py
```

所有路径均相对提交包根目录，可用环境变量 `TASK16_TASK5_CSV` / `TASK16_SOURCE_DIR` / `TASK16_OUTPUT_DIR` 覆盖；代码中无明文密钥。

## 四项成果对应

| 任务要求 | 对应文件 |
|---|---|
| ① 经过试用的 MCP 记录 | `运行结果/mcp_experience.json`（握手 + 发现 add/greet + 调用 2 次） |
| ② 经修改并运行验证的 SKILL 及结果 | `资料归档SKILL/finance-doc-archiver/SKILL.md` + `运行结果/archive/`（41 份，status=passed） |
| ③ skill 步骤与真实工具执行关系 | `运行结果/archive/step_tool_mapping.json`（6 步 ↔ 6 函数 ↔ 产物） |
| ④ 节点7验收 | `运行结果/node7_acceptance.md` |
| 高阶（选做）错误处理实测 | `校验脚本/task16_error_handling_check.py` + `运行结果/archive/error_handling_check.json`（8/8） |

## 已验证结果

- MCP：工具发现 2 个（add/greet），`add(7,5)=12`、`greet(任务16)=你好，任务16！`
- SKILL：分类表 65 行 → 有效 41 → 源目录 41 → 归档 41（limit=0 全部），skipped=0
- 类别分布：征信流水 16 / 财务票据 12 / 合同协议 7 / 证照身份 6
- 产物一致：`archive_manifest.csv` 41 行 = `archive_run_log.json` archived_count 41
- 高阶错误处理：8/8 通过，输入错误给中文提示 + 退出码2 + 无 traceback
- 最终校验 `task16_verify.py`：全部通过
