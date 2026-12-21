# 任务15：大模型推理与配置切换

## 已完成方案

本机通过 **WSL2 + SGLang 1.0.0** 部署
`Qwen/Qwen2.5-3B-Instruct`，在 RTX 5060 Ti 16GB 上提供 OpenAI
兼容接口。实验只切换模型配置，不修改 RAG 检索结果、Prompt、
temperature 或 max_tokens。

两个对比配置：

| 配置键 | 模型 | 执行位置 |
|---|---|---|
| `research_llmyjs` | `llmyjs` | 研究所内网 OpenAI 兼容服务 |
| `local_sglang` | `Qwen2.5-3B-Instruct` | 本机 WSL2 + SGLang |

固定参数为 `top_k=12`、`temperature=0.0`、`max_tokens=1200`。两套配置
共享每题的同一批 Top-12 证据。

## 启动本地 SGLang

打开 Ubuntu 终端并执行：

```bash
cd /mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs
bash ./start_sglang_fixed_ubuntu.sh
```

看到以下日志表示服务可用：

```text
Application startup complete.
The server is fired up and ready to roll!
Uvicorn running on http://0.0.0.0:30000
```

服务运行期间不要关闭该 Ubuntu 终端。模型、显存和启动参数记录在
`sglang.log`。如需重新安装 SGLang，则运行 `launch_sglang_ubuntu.sh`。

## 配置切换

配置文件：

```text
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs\task15_model_profiles.json
```

只修改 `active_profile` 即可切换默认模型：

```json
"active_profile": "local_sglang"
```

或：

```json
"active_profile": "research_llmyjs"
```

完整对比时必须保持 `local_sglang` 服务运行。研究所接口密钥不写入
配置文件，运行时从 `TASK15_API_KEY` 或现有本机配置中读取：

```powershell
$env:TASK15_API_KEY="你的教师接口Key"
```

## 在 PyCharm 运行

```text
Script path:
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs\task15_llm_inference_compare.py

Parameters:
留空（运行两个配置）

Working directory:
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs

Python interpreter:
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe
```

也可以在 PowerShell 运行：

```powershell
cd "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs"
.\run_task15.ps1
```

单模型运行参数为 `--profile research_llmyjs` 或
`--profile local_sglang`。

## 当前运行结果

本次 6 题实验结果已写入 `task15_run`：

| 指标 | 研究所 `llmyjs` | 本地 SGLang Qwen2.5-3B |
|---|---:|---:|
| 可回答问题正确数 | 4/5 | 1/5 |
| 成功生成回答 | 4/6 | 1/6 |
| 引用合法 | 2/6 | 1/6 |
| 平均单次请求耗时 | 28.032s | 0.695s |
| 超时/连接错误 | 1 | 0 |

研究所接口 Q3 在 180 秒后超时；Q4 用时约 178.8 秒。本地 Qwen2.5-3B
在严格 JSON/引用协议下只对 Q2 生成了合格回答，其余可回答问题被判为
资料不足。这个结果说明：配置切换和本地推理链路能够工作，但小型模型
在当前 Prompt 和输出协议下质量不足。不能因此推导“本地硬件优于/劣于
云端硬件”，因为模型规模、量化方式、服务负载和执行位置均不同。

## 交付产物

- `task15_llm_inference_compare.py`：同批推理与对比程序。
- `task15_model_profiles.json`：可切换模型配置。
- `start_sglang_fixed_ubuntu.sh`：已验证的 SGLang 启动脚本。
- `SGLANG_FALLBACK.md`：WSL/CUDA 兼容与部署说明。
- `task15_run/report.md`：完整实验报告。
- `task15_run/performance_comparison.csv`：机器、模型、耗时和调用统计。
- `task15_run/quality_comparison.csv`：逐题质量对比。
- `task15_run/batch_comparison.csv`：同题输出示例。
- `task15_run/task15_summary.png`：结果截图。
- `sglang.log`：本地 SGLang 启动及 GPU 推理日志。

## 运行环境说明

Windows 侧 Python 依赖见 `requirements_task15.txt`。SGLang 的 CUDA 依赖由
`launch_sglang_ubuntu.sh` 在 WSL 的独立虚拟环境中安装，不要在 Windows
Python 中安装 WSL 版本。

此前 vLLM 在当前 Windows 11、WSL2、CUDA 13 与 RTX 5060 Ti 组合下停在
模型加载阶段；任务允许使用 SGLang，因此交付采用已经成功启动并完成
中文接口测试的 SGLang 方案。
