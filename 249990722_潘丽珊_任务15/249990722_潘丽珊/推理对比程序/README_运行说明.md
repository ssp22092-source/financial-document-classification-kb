# 任务15 大模型推理：运行说明

## 方案

本机通过 WSL2 + SGLang 1.0.0 部署 `Qwen/Qwen2.5-3B-Instruct`，提供
OpenAI 兼容接口；研究所侧使用同一教学服务的 `llmyjs` 兼容入口。
实验只切换模型配置，不修改 RAG 检索结果、Prompt、temperature 或 max_tokens。

| 配置键 | 模型 | 执行位置 | 地址 |
|---|---|---|---|
| `research_llmyjs` | `llmyjs` | 研究所内网服务 | 见 `task15_model_profiles.json` |
| `local_sglang` | `Qwen2.5-3B-Instruct` | 本机 WSL2 + SGLang | `http://127.0.0.1:30000/v1` |

固定参数：`top_k=12`、`temperature=0.0`、`max_tokens=1200`，两套配置
共享每题的同一批 Top-12 证据。

## 1. 启动本地 SGLang 服务

打开 Ubuntu/WSL 终端：

```bash
cd /mnt/c/Users/Administrator/Documents/Codex/2026-11-23/hi/outputs
bash ./start_sglang_fixed_ubuntu.sh
```

看到 `Application startup complete.` / `The server is fired up and ready to roll!`
即表示服务可用。服务运行期间不要关闭该终端。部署细节、CUDA 兼容处理与
vLLM 失败的客观记录见 `本地部署脚本/SGLANG_FALLBACK.md` 和 `sglang.log`。

## 2. 配置切换

只改 `推理对比程序/task15_model_profiles.json` 的 `active_profile`：

```json
"active_profile": "local_sglang"
```

或 `"active_profile": "research_llmyjs"`；也可用参数 `--profile <key>`
只跑一个配置。完整对比时保持 SGLang 服务运行。

研究所接口密钥不写入代码或配置：优先读 `TASK15_API_KEY` 环境变量，
其次读 `TASK15_LLM_CONFIG` 指向的本机 `config.json`（不随包分发）。

```powershell
$env:TASK15_API_KEY="你的教师接口Key"
```

## 3. 运行对比

```powershell
powershell -ExecutionPolicy Bypass -File 推理对比程序/run_task15.ps1
# 只跑本地：
powershell -ExecutionPolicy Bypass -File 推理对比程序/run_task15.ps1 --profile local_sglang
```

一键入口会把 Chroma 库复制到 `%TEMP%` 下的 ASCII 路径后再检索（本机
HNSW 无法从中文路径加载），结果写回 `实验结果/`。

## 4. 输出

- `environment.json`：机器、显卡、Python 与可用模型列表
- `research_answers.csv` / `local_answers.csv`：逐题原始回答
- `batch_comparison.csv`：同题并排输出与相似度
- `performance_comparison.csv`：耗时、调用次数、token（同机/同样本）
- `quality_comparison.csv` + `quality_<profile>.csv`：正确性与错误归因
- `task15_summary.png` / `report.md`：汇总截图与报告

## 5. 客观结论边界

本批次只有 6 题，两个入口的模型规模、量化方式、服务负载和执行位置都不同，
耗时与质量差异只代表本机、本批次、当前负载的观测，不构成“本地优于/劣于
云端”的普遍结论。详见报告第 7 节。
