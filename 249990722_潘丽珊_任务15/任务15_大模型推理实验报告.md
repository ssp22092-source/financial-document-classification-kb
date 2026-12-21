# 任务15 大模型推理实验报告

生成时间：2026-12-02 15:11:18

## 1. 部署与配置切换

本机在 WSL2 中完成轻量 Qwen 模型部署，并使用任务允许的 SGLang 1.0.0 提供 OpenAI 兼容服务。RAG 检索和 SGLang 推理均在本机执行；研究所兼容模型通过 OpenAI 兼容接口访问内网服务。

- 研究所兼容入口：`llmyjs`
- 本地 SGLang 入口：`Qwen2.5-3B-Instruct`
- 服务地址：`http://127.0.0.1:30000/v1`
- 切换方式：只修改 `task15_model_profiles.json` 的 `active_profile` 或运行参数，不修改数据和 Prompt。
- API Key：优先读取环境变量 `TASK15_API_KEY`；示例见 `task15.env.example`。

接口模型列表：Qwen3.6-35B, parse_to_md, llmyjs, RongQD_35B_A3B_Q4, RongQD_35B_A3B_Q8, RongQD_35B_A3B_Q2, Unlimited, firered_ocr, firered, Unlimited-OCR_2, mineru-OCR, BGE-M3, qwen3_vl_8b, qwen_asr。
环境探测时，原有 `interface.textModel.LLM` 的 `glm-4` 入口返回 HTTP 429（余额不足），因此本次选择同一教学服务中仍可调用的 `llmyjs` 作为研究所兼容入口。

## 2. 本机环境

- 主机：`WIN-IOR6AU5S4I3`
- 系统：`Windows-11-10.0.26200-SP0`
- Python：`3.12.10`
- CPU 逻辑核心：20
- 内存：31.9 GB
- GPU：`NVIDIA GeForce RTX 5060 Ti, 16311 MiB, 610.88`
- 注意：本地 SGLang 与 BGE-M3 共用本机 GPU；研究所兼容入口在远端内网服务执行，两者不能只按耗时直接评价硬件优劣。

## 3. 同批输入与结果

输入沿用任务14的 6 道问题。对每道题只检索一次，Top-12 证据在两次模型调用之间完全共享。Top-k、Prompt、BGE-M3、Chroma、元数据过滤、temperature 和 max_tokens 均保持一致。
两套配置都使用相同的最多三次重试规则；耗时统计包含实际重试时间，调用次数表记录真实请求量。

| 指标 | 研究所 llmyjs | 本地SGLang Qwen2.5-3B |
|---|---:|---:|
| 可回答问题正确数 | 4/5 | 1/5 |
| 成功生成回答 | 4/6 | 1/6 |
| 引用合法 | 2/6 | 1/6 |
| 平均单次请求耗时 | 28.032s | 0.695s |
| 中位单次请求耗时 | 4.638s | 0.356s |
| 单次最大请求耗时 | 180.002s | 1.902s |
| 平均单题累计耗时 | 78.491s | 2.224s |
| 超时/连接错误 | 1 | 0 |
| 发生重试的题目数 | 4 | 5 |

注意：研究所模型通过内网服务执行，本地模型在本机 RTX 5060 Ti 上执行；模型规模、量化方式、排队和硬件均不同。因此这里的耗时只代表本机、本批次和当前服务负载下的观测值，不构成模型或硬件性能的普遍排名。

## 4. 输出差异样例

| 题目 | 文本相似度 | 研究所引用 | 本地SGLang Qwen2.5-3B引用 |
|---|---:|---|---|
| Q1 | 0.000 | S1 | 无 |
| Q2 | 0.762 | S1 | S1 |
| Q3 | 0.000 | 无 | 无 |
| Q4 | 0.000 | S4 | 无 |
| Q5 | 0.011 | S1 | 无 |
| Q6 | 1.000 | 无 | 无 |

逐题原始输出见 `research_answers.csv` 和 `local_answers.csv`；完整并排内容见 `batch_comparison.csv`。

## 5. RAG链路接入验证

本地 SGLang Qwen 使用该链路成功生成 1/6 个回答，其中 1/5 个可回答问题判定正确；研究所兼容模型 `llmyjs` 可以调用，但有 1 个长回答把分析过程直接输出而未返回约定 JSON，另有 3 个回答没有在正文中内嵌引用标签，说明切换后仍需做输出协议兼容性检查。

两次运行都使用同一套 BGE-M3 查询向量、Chroma Top-12 证据和引用标签解析器。引用仍由程序映射到真实 `file_id/page_no/chunk_id`，没有让模型自行填写文件位置。资料不足问题在生成前由门控返回“资料中未找到相关信息”。

## 6. 推理框架与国产算力

- llama.cpp：面向 CPU/边缘设备的轻量推理，GGUF 量化常见，部署简单，但高并发和复杂调度能力弱于服务化框架。
- vLLM：以 PagedAttention 和连续批处理著称，适合高吞吐 GPU 服务，部署和参数调优要求较高。
- SGLang：强调结构化生成、缓存和调度，适合复杂推理程序与高并发服务。
- LMDeploy：覆盖模型量化、部署和服务化，适合需要统一工具链的国产 GPU 场景。
- 国产算力：昇腾使用 CANN/Ascend、海光通常结合 ROCm/DCU 工具链；模型需要转换为相应硬件支持格式。
- 量化：GPTQ 偏向 GPU 低比特权重量化，AWQ 注重激活敏感通道，GGUF 常用于 llama.cpp 的 CPU/边缘部署；量化会影响显存、速度与输出稳定性，必须重新做回归评测。

## 7. 为什么不作普遍优劣结论

本次比较中，模型、网关、服务负载、部署硬件和采样参数的可控程度不同。样本只有 6 道题，研究所模型经内网入口执行，本地 SGLang 在本机 GPU 执行，不能证明“本地模型一定比云端好”或“云端模型一定优于本地”。可以可靠确认的是：配置切换可以工作；本地 SGLang 链路完整，llmyjs 需要额外处理输出协议；本机本批次的实际输出、耗时和引用差异已经留痕。

## 8. 产物

- `environment.json`：本机环境和可用模型列表。
- `research_answers.csv`：研究所兼容模型逐题结果。
- `local_answers.csv`：本地 SGLang Qwen 逐题结果。
- `batch_comparison.csv`：同题输出、引用和文本相似度对比。
- `performance_comparison.csv`：模型、耗时、调用次数和 token。
- `quality_comparison.csv`：逐题正确性与错误归因。
- `task15_summary.png`：结果截图。
