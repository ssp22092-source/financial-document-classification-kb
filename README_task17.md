# 任务17：工程日志与工程搭建

把散落的读取、分类、归档、检索模块串成一条端到端可运行的工程流水线，处理三类异常场景，规范目录、日志与配置。

## 文件结构（位于 hi/outputs/）

```
outputs/
├── task17_pipeline.py            # 顶层统一入口（转调工程 scripts/run_pipeline.py）
├── README_task17.md / requirements_task17.txt / run_task17.ps1
├── task17_run/                   # 运行结果与报告
│   ├── report.md / report.txt
│   ├── 综合验证记录.md / 异常处理说明.md / 目录结构与日志样例.md
│   ├── checkpoint_resume_test.json
│   └── node7_acceptance.md
└── task17_submission/            # 工程提交包
    ├── config/pipeline_config.json   # 配置（路径/阈值/类别/断点）
    ├── prompts/retrieval_prompt.txt  # 检索提示词
    ├── src/
    │   ├── common.py       # 配置、日志、异常类、断点状态
    │   ├── stages.py       # 四个阶段实现
    │   └── main.py         # 流水线入口
    ├── scripts/run_pipeline.py       # 工程内运行脚本
    ├── data/anomaly_samples/         # 异常样本说明
    ├── logs/pipeline.log             # 运行日志（含异常状态）
    └── output/                       # 各阶段中间结果 + 归档 + 失败清单
```

## 运行方式

在 `hi/outputs` 目录下用任务11的虚拟环境：

```powershell
$PY = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"
& $PY task17_pipeline.py                    # 正常样本全流程
& $PY task17_pipeline.py --with-anomalies   # 注入三类异常验证
& $PY task17_pipeline.py --with-anomalies --keep-anomalies  # 验证并保留异常样本
```

参数：`--config` 指定配置文件，`--with-anomalies` 注入异常，`--keep-anomalies` 保留注入的异常样本文件。

## 四类成果对应

| 任务成果要求 | 对应文件 |
|---|---|
| 综合验证记录（正常+异常各至少一条） | `task17_run/综合验证记录.md` |
| 项目目录结构与日志样例 | `task17_run/目录结构与日志样例.md`、`task17_submission/logs/pipeline.log` |
| 异常处理说明（三类异常识别与处置） | `task17_run/异常处理说明.md` |
| 验证记录并入项目报告 | `task17_run/report.md`（第5节） |
| 高阶（选做）断点续跑 | `task17_run/checkpoint_resume_test.json`、`src/common.py::Checkpoint` |
