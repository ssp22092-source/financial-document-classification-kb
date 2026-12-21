# 任务17 工程日志与工程搭建 运行报告

生成时间：2026-12-08
环境：task11_venv（Python 3.12.10）、Windows 11、BGE-M3 本地模型、任务10向量矩阵
实训课时：4 课时

## 1. 任务目标与完成情况

| 目标 | 完成情况 |
|---|---|
| 整合读取、分类、归档、检索流程 | 已用统一入口 `工程代码/src/main.py` 串成端到端流水线 |
| 处理损坏文件、未知类别、无答案，失败可见、来源可查 | 三类异常均实现，登记 `failed_files.csv` 与日志，实测通过 |
| 规范项目目录、日志与配置，不增加新主线技术 | 采用 src/data/output/logs/prompts/scripts/config 结构；配置外置；日志含时间/状态/耗时/来源 |

## 2. 流程整合（任务6→7→9→12）

统一入口 `工程代码/src/main.py` 依次调用四个阶段，每阶段产出统一的 `list[dict]` 中间结果并落盘 CSV，保证中间结果可查：

| 阶段 | 来源任务 | 实现 | 中间产物 |
|---|---|---|---|
| 1 读取 | 任务6 | `stages.py::stage_read`，多编码稳健解码 | `read_result.csv` |
| 2 分类 | 任务7（复用任务5分类表） | `stages.py::stage_classify` | `classify_result.csv` |
| 3 归档 | 任务9 | `stages.py::stage_archive` | `archive_result.csv` + 按类别目录 |
| 4 检索 | 任务12 | `stages.py::stage_retrieve`，BGE-M3 + 余弦相似度 | `retrieve_result.csv`、`retrieval_answers.json` |

统一数据接口字段在 `stages.py::STAGE_FIELDS` 约定；目录约定集中在 `config/pipeline_config.json`。

## 3. 异常场景处理

三类异常继承 `PipelineError`，统一 `as_record()` 登记（kind/message/source/detail/timestamp），不中断流程：

| 异常 | 识别 | 处置 | 日志状态 |
|---|---|---|---|
| 损坏文件 | 四种编码均失败或内容为空 | 登记失败清单，继续处理其余 | `CORRUPT_FILE` |
| 未知类别 | 表中无记录或类别不在有效集合 | 归入「其他/待人工」+ 记 reason | `UNKNOWN_CATEGORY` |
| 无答案 | 相似度 < 0.45 或证据缺关键词 | 明确说明资料不足，不编造出处 | `NO_ANSWER` |

详细识别与处置逻辑见 `异常处理说明.md`。

## 4. 工程规范

- **目录**：`工程代码/` 下分 `src`（源码）、`data`（异常样本）、`output`（运行结果）、`logs`（日志）、`prompts`（提示词）、`scripts`（工程入口）、`config`（配置）。
- **日志**：`logs/pipeline.log` 每行含「时间 | 阶段 | 状态 | 耗时ms | 来源 | 附加信息」，异常状态可见。
- **配置**：路径、类别、检索阈值、日志、断点开关全部外置到 `config/pipeline_config.json`；密钥走环境变量 `TASK17_LLM_API_KEY`，不硬编码。

## 5. 综合验证

| 场景 | 结果 |
|---|---|
| 正常样本全流程 | 65 份读取/分类/归档；检索 3 题（2 有答案、1 无答案） |
| 异常样本全流程 | 注入三类异常；损坏 1、未知 25（24+1）、无答案 1，共 27 条登记 |
| 断点续跑（高阶） | 第二次运行归档 0 / 跳过 66，已处理文件被正确跳过 |

正常与异常各至少一条验证记录，详见 `综合验证记录.md`；目录与日志样例见 `目录结构与日志样例.md`；断点验证见 `checkpoint_resume_test.json`。

## 6. 高阶任务（选做）

已实现断点续跑：`Checkpoint` 以「文件大小:修改时间」为签名记录已归档文件，再次运行时命中即跳过（`SKIP_RESUME`），日志可见。实测第二次运行 66 份全部命中。

## 7. 结论

任务17 全部要求完成：端到端流水线跑通、三类异常处理验证通过、工程目录/日志/配置规范落地、正常与异常验证记录齐备、高阶断点续跑生效。**验收通过。**

## 附：成果文件索引

- `综合验证记录.md` — 正常+异常+断点三类验证记录
- `异常处理说明.md` — 三类异常识别与处置说明
- `目录结构与日志样例.md` — 工程目录结构与关键日志样例
- `checkpoint_resume_test.json` — 断点续跑验证记录
- `工程代码/` — 完整工程（src/config/prompts/scripts/data/output/logs）
