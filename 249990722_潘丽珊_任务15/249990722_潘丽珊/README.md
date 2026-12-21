# 任务15提交：大模型推理与配置切换

学号姓名：249990722 潘丽珊

## 方案概述

围绕“配置化切换模型”完成一次真实部署与同批对比：

- 本地小模型：`Qwen2.5-3B-Instruct`，WSL2 + SGLang 1.0.0，OpenAI 兼容接口
- 研究所入口：`llmyjs`，内网 OpenAI 兼容服务
- 唯一切换动作：改 `task15_model_profiles.json` 的 `active_profile`
  或传 `--profile`；数据、Prompt、temperature、max_tokens 全部不变

本机本批次结果：可回答问题正确数大模型 4/5、小模型 1/5；平均单次耗时
28.032s vs 0.695s。差异只代表本机、6 道题本批次和当前服务负载，报告
明确不作“本地优于/劣于云端”的普遍结论。

## 目录结构

```text
249990722_潘丽珊/
├── README.md                          本说明
├── 简答题答案_大模型替换与性能测试.md   章节测验可直接复制的答案
├── 任务15_大模型推理实验报告.md         完整实验报告
├── 推理对比程序/
│   ├── task15_llm_inference_compare.py 同批推理与对比主程序
│   ├── task15_model_profiles.json      配置化模型切换（唯一改动点）
│   ├── task15.env.example              密钥环境变量示例
│   ├── run_task15_offline.py           一键入口（ASCII临时库路径）
│   ├── run_task15.ps1                  PowerShell封装
│   ├── README_运行说明.md
│   ├── requirements_task15.txt
│   └── task1x_*.py                     依赖：RAG问答/评测/切块/向量模块
├── interface接口/textModel.py          老师接口的安全兼容版（无明文密钥）
├── 本地部署脚本/
│   ├── start_sglang_fixed_ubuntu.sh    已验证的SGLang启动脚本
│   ├── launch_sglang_ubuntu.sh         首次安装+启动
│   ├── SGLANG_FALLBACK.md              WSL/CUDA兼容与部署说明
│   ├── LOCAL_VLLM_INSTALL.md、VLLM_*_FIX.md
│   └── sglang.log、vllm_*.log          真实部署日志
├── Chroma向量库/chroma_db/             BGE-M3向量库（1144条）
├── 任务6数据集/                        65份清单+脱敏Markdown（自包含）
└── 实验结果/
    ├── environment.json                机器/显卡/可用模型
    ├── research_answers.csv / local_answers.csv
    ├── batch_comparison.csv            同题输出与相似度
    ├── performance_comparison.csv      耗时/调用/token
    ├── quality_*.csv                   正确性与错误归因
    ├── task15_summary.png              结果截图
    └── report.md                      完整报告
```

## 运行

1. 在 WSL Ubuntu 中启动本地小模型服务（见 `推理对比程序/README_运行说明.md`）。
2. Windows 侧设置研究所接口密钥（可选，只跑本地时不需要）：

```powershell
$env:TASK15_API_KEY="你的教师接口Key"
```

3. 运行对比：

```powershell
powershell -ExecutionPolicy Bypass -File 推理对比程序/run_task15.ps1
```

一键入口把 Chroma 库复制到 `%TEMP%` ASCII 路径后检索，结果写回 `实验结果/`。
提交包内无明文密钥。

## 三项成果要求对照

1. 部署或连接记录及配置切换说明：`推理对比程序/README_运行说明.md`、
   `本地部署脚本/`、`task15_model_profiles.json`、报告第 1 节
2. 同样本对比表（机器/模型/耗时/输出样例）：`实验结果/performance_comparison.csv`、
   `batch_comparison.csv`、`environment.json`、报告第 2–4 节
3. 为何不作普遍优劣结论：报告第 7 节、README 方案概述、测验答案第四节
