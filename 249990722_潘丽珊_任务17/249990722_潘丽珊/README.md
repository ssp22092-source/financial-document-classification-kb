# 任务17：工程日志与工程搭建 — 提交说明

学号姓名：249990722 潘丽珊

把散落的读取、分类、归档、检索模块串成一条端到端可运行的工程流水线，处理三类异常场景，规范目录、日志与配置。

## 目录结构

```
249990722_潘丽珊/
├── README.md                          # 本文件
├── 简答题答案_提交带有日志的代码.md     # 章节测验：提交带有日志的代码
├── 任务17_工程日志与工程搭建报告.md     # 汇总报告
├── run_task17.ps1                     # 一键运行（正常+异常+断点）
├── task11_chroma_rag.py / task10_chunk_embedding.py  # 检索阶段依赖模块
├── 工程代码/                           # 完整工程（src/config/scripts/prompts/data/output/logs）
│   ├── config/pipeline_config.json    # 配置：路径相对提交包，模型/密钥走环境变量
│   ├── src/{common,stages,main}.py    # 公共能力 / 四阶段实现 / 统一入口
│   ├── scripts/run_pipeline.py        # 工程内运行脚本
│   ├── prompts/retrieval_prompt.txt   # 检索提示词
│   ├── data/anomaly_samples/          # 异常样本说明
│   ├── logs/pipeline.log              # 运行日志（含异常状态，失败可见）
│   └── output/                        # 各阶段中间结果 + 归档 + 失败清单 + 断点
├── 依赖数据/                           # 自包含样本与向量，无需外网
│   ├── task5_dictionary_auto.csv      # 任务5分类表（65 行）
│   ├── data_md_desensitized/          # 65 份脱敏样本
│   └── task10_run/{vectors.npy,chunks.jsonl}  # BGE-M3 向量矩阵(1144×1024)与块
└── 验证报告/
    ├── 综合验证记录.md                 # ① 正常+异常+断点验证记录
    ├── 目录结构与日志样例.md           # ② 工程目录结构与日志样例
    ├── 异常处理说明.md                 # ③ 三类异常识别与处置
    ├── report.md / report.txt          # ④ 验证记录并入项目报告（第5节）
    ├── checkpoint_resume_test.json     # 高阶断点续跑验证
    └── node7_acceptance.md             # 节点7验收
```

## 运行方式

用任务11虚拟环境（Python 3.12.10），在提交包根目录执行：

```powershell
powershell -ExecutionPolicy Bypass -File run_task17.ps1
```

或分步（在 `工程代码/` 目录）：

```powershell
$PY = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"
cd 工程代码
& $PY src/main.py                            # 正常样本全流程
& $PY src/main.py --with-anomalies           # 注入三类异常验证
& $PY src/main.py --with-anomalies --keep-anomalies  # 验证并保留异常样本
```

## 模型与配置（换机说明）

- BGE-M3 模型权重约 4.3 GB，不随包携带。默认读取 `E:\financial_document_project\models\bge-m3`；换机时设置环境变量 `TASK17_MODEL_DIR` 指向本机模型目录即可，无需改代码。
- 密钥走 `TASK17_LLM_API_KEY`，配置里只有环境变量名，无明文密钥。
- 配置中的路径均为 `$PROJECT_ROOT`（= 工程代码目录）相对路径；样本/向量已随包放在 `依赖数据/`。

## 四项成果对应

| 任务成果要求 | 对应文件 |
|---|---|
| ① 综合验证记录（正常+异常各至少一条） | `验证报告/综合验证记录.md` |
| ② 项目目录结构与日志样例 | `验证报告/目录结构与日志样例.md`、`工程代码/logs/pipeline.log` |
| ③ 异常处理说明（三类异常识别与处置） | `验证报告/异常处理说明.md` |
| ④ 验证记录并入项目报告 | `验证报告/report.md` 第5节 |
| 高阶（选做）断点续跑 | `验证报告/checkpoint_resume_test.json`、`工程代码/output/checkpoint.json` |

## 已验证结果（已从提交包路径实跑复现）

- 正常全流程：65 份读取/分类/归档；检索 3 题（Q1 0.7116、Q2 0.6150 有答案，Q3 无答案）
- 异常全流程：损坏 1 + 未知 25 + 无答案 1 = 27 条登记，流程未中断，注入文件自动清理
- 断点续跑：已处理文件二次运行时命中 `SKIP_RESUME` 跳过
- 节点7验收：四项要求全部通过
