---
name: finance-doc-archiver
description: 把脱敏金融文档按任务5分类表的类别归档到目录，生成归档清单与运行日志。当用户要求对 data_md_desensitized 样本做资料归档、按类别整理文档、或验证 SKILL 步骤与工具执行对应关系时使用。
metadata:
  short-description: 按任务5分类表归档金融文档
---

# 资料归档 Skill（任务16）

将脱敏金融 Markdown 文档，依据任务5分类表（`task5_dictionary_auto.csv`）的类别，归档到按类别命名的子目录，并生成可核验的归档清单与日志。复用任务5的分类结果，不重新分类。

## 输入

- `--task5-csv`：任务5分类表路径，默认 `../依赖数据/task5_dictionary_auto.csv`（可用环境变量 `TASK16_TASK5_CSV` 覆盖）
- `--source-dir`：脱敏文档目录，默认 `../依赖数据/data_md_desensitized`（可用环境变量 `TASK16_SOURCE_DIR` 覆盖）
- `--output-dir`：归档输出目录，默认 `../运行结果/archive`（可用环境变量 `TASK16_OUTPUT_DIR` 覆盖）
- `--limit`：只归档前 N 份（0 表示全部），默认 0 即归档全部 41 份

## 步骤（steps）

1. **读取分类表**：用 UTF-8-SIG 读取 CSV，保留 file_id / filename / category / is_manual / reason。
2. **筛选有效类别**：只保留财务票据类、合同协议类、征信流水类、证照身份类；排除"待人工"和"其他"。
3. **校验源文件**：按 filename 到 source-dir 找文件，缺失的记入 skipped，不中断。
4. **按类别归档**：在 output-dir 下按类别建子目录，把文件复制过去，文件名保留 file_id 前缀。
5. **写归档清单**：`archive_manifest.csv` 记录 file_id、filename、category、目标路径、字节数。
6. **写运行日志**：`archive_run_log.json` 记录各步骤计数、跳过原因、输入输出路径，供核对。

## 核对方法

SKILL 的每一步都对应 `scripts/archive_tool.py` 中的一个函数，运行后查看 `../运行结果/archive/step_tool_mapping.json` 可看到"步骤 → 函数 → 产物"的一一对应关系；`archive_manifest.csv` 的行数应等于 `archive_run_log.json` 中 `archived_count`。

## 错误处理（高阶，已实现并实测）

参数或路径错误时，脚本给出**可理解的中文报错 + 退出码 2 + 无 traceback**，不静默失败。覆盖：路径为空、分类表/源目录不存在、CSV 缺必需列、limit 为负数或非整数、输出路径不是目录、文件复制失败。单个源文件缺失只记入 skipped，继续处理其余文件。实测记录见 `../运行结果/archive/error_handling_check.json`（8/8 通过，含正常场景对照）。
