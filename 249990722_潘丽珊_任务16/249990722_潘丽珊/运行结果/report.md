# 任务16 分类模型封装 运行报告

生成时间：2026-12-07
任务来源：教师提供的微信文章《从零开始编写一个 MCP Server》+ SKILL 模板

## 1. MCP 体验（试用现成 MCP 工具）

按教师教程复现最小 FastMCP Server，并用标准 MCP 客户端连接调用。

- Server：`MCP体验程序/task16_mcp_server.py`，注册 `add`（加法）和 `greet`（问候）两个工具，stdio 传输。
- Client：`MCP体验程序/task16_mcp_client.py`，用 `ClientSession + stdio_client` 连接，完成握手、工具发现、工具调用。
- 结果：
  - 工具发现：`add`、`greet` 两个工具，含名称、描述、参数 JSON Schema。
  - `add(7, 5)` → `12`
  - `greet(任务16)` → `你好，任务16！`
- 记录：`运行结果/mcp_experience.json`

**MCP 能做什么、如何被调用、工具与代码的关系**：
MCP（Model Context Protocol）为大模型连接外部工具提供标准接口。本例中开发者用 `@mcp.tool()` 装饰普通 Python 函数（`add`/`greet`），FastMCP 负责协议初始化、能力协商和 JSON-RPC 消息处理，并根据类型注解生成参数 JSON Schema。客户端通过 stdio 拉起 server 进程，先握手，再 `list_tools` 发现工具，最后 `call_tool` 传入参数调用——**工具本身是真实函数，MCP 只是统一的发现与调用协议**。客户端是否调用工具取决于其能力与流程，不由 server 决定。

## 2. Skill 改写（资料归档 SKILL）

基于 SKILL 模板编写 `finance-doc-archiver`，复用任务5分类表做归档，不重新分类。

- 位置：`资料归档SKILL/finance-doc-archiver/SKILL.md`
- 字段：
  - `name`：`finance-doc-archiver`（技能标识）
  - `description`：说明何时使用（归档脱敏金融文档、按类别整理、验证步骤与工具对应）
  - `steps`：6 步——读取分类表、筛选有效类别、校验源文件、按类别归档、写归档清单、写运行日志
- 真实执行工具：`资料归档SKILL/finance-doc-archiver/scripts/archive_tool.py`，每个 step 对应一个函数。

## 3. 运行验证（公开样本）

用公开脱敏样本目录 `data_md_desensitized` 运行 SKILL（limit=0，即归档全部）。

| 指标 | 结果 |
|---|---:|
| 分类表总行数 | 65 |
| 有效类别行数（财务票据/合同协议/征信流水/证照身份） | 41 |
| 源目录找到文件 | 41 |
| 跳过（缺失） | 0 |
| 实际归档 | 41 |
| 类别分布 | 征信流水类 16、财务票据类 12、合同协议类 7、证照身份类 6 |
| 状态 | passed |

产物：
- `运行结果/archive/archive_manifest.csv`：归档清单（41 行，file_id / 文件名 / 类别 / 目标路径 / 字节数）
- `运行结果/archive/archive_run_log.json`：运行日志（计数、跳过原因、输入输出路径）
- `运行结果/archive/step_tool_mapping.json`：SKILL 步骤 ↔ 真实函数 ↔ 产物的对应表

## 4. skill 步骤与真实工具执行的关系

SKILL 是"说明文件"，不是"真实执行工具"。它告诉客户端：这个技能做什么、什么时候用、按哪几步做；真正的动作由 `资料归档SKILL/finance-doc-archiver/scripts/archive_tool.py` 里的函数完成。`step_tool_mapping.json` 把两者一一对应：

| SKILL step | 真实函数 | 产物 |
|---|---|---|
| 1 读取分类表 | `read_classification_csv` | （计数见运行日志） |
| 2 筛选有效类别 | `filter_valid_categories` | （计数见运行日志） |
| 3 校验源文件 | `check_source_files` | skipped 列表 |
| 4 按类别归档 | `archive_files` | 按类别子目录中的文档 |
| 5 写归档清单 | `write_manifest` | `archive_manifest.csv` |
| 6 写运行日志 | `write_run_log` | `archive_run_log.json` |

核查方法：清点 `archive_manifest.csv` 行数 = 运行日志 `archived_count` = 41；按映射表核对每一步产物存在。

## 5. 高阶（选做）与说明

- **错误处理（已实现并实测）**：`archive_tool.py` 用 `ArchiveInputError` + main 统一捕获，把输入错误转成"可理解中文报错 + 退出码 2 + 无 traceback"。覆盖 7 类错误：路径为空、分类表不存在、源目录不存在、CSV 缺必需列、limit 负数、limit 非整数、输出路径不是目录（另含文件复制失败）；单个源文件缺失只记 skipped 不中断。
- 实测：验证脚本 `校验脚本/task16_error_handling_check.py` 用子进程真实调用工具，注入上述错误 + 1 个正常对照，检查返回码、关键词、无 traceback，结果 **8/8 通过**，记录见 `运行结果/archive/error_handling_check.json`。
- 自主智能体（普及）：OpenClaw、Hermes Agent、DeerFlow 等属于自主智能体范畴，本任务仅作了解，未展开实现。
- 复用关系：归档分类沿用任务5的 `task5_dictionary_auto.csv`，与任务10–15 的语料口径一致。
