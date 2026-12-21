# 金融文档智能分类与知识库构建

语言模型应用开发实训综合项目。把一批格式混杂、类别不清的金融文档，变成**可解析、可分类、可归档、可检索、可核验问答**的知识库。

- 学号：249990722
- 姓名：潘丽珊

## 技术链路

五阶段端到端流水线：

```
解析 → 分类 → 归档 → 检索 → 问答
```

- **解析**：多格式文档（PDF/Word/Excel/图片）统一读取为 Markdown，图片型走内网多模态模型 OCR
- **分类**：规则 + 大模型零样本/少样本双路分类，歧义样本转人工复核
- **归档**：按类别归档并登记日志，支持损坏文件/未知类别/无答案三类异常处理
- **检索**：文档切块 + BGE-M3 向量化 + Chroma 向量库召回
- **问答**：RAG 带引用问答，引用映射到真实 file_id/page_no/chunk_id，证据门控拒答

## 任务清单

| 任务 | 主题 | 主脚本 |
| --- | --- | --- |
| 任务3 | 提示词工程 / 结构化输出 | `task3_submission/src/` |
| 任务4 | 文件摘要 | `潘丽珊_249990722_任务4/核心代码/` |
| 任务5 | 数据边界与分类表 | `潘丽珊_249990722_任务5/类别说明与数据清单/` |
| 任务6 | 数据识别应用 | `249990722_潘丽珊_任务6/核心代码/` |
| 任务7 | 规则+LLM 双路分类 | `task7_rule_llm_classify.py` |
| 任务8-9 | 分类评测 / 归档 | `task8_eval.py` |
| 任务10 | 切块与向量化 | `task10_chunk_embedding.py` |
| 任务11 | Chroma 词向量库与检索 | `task11_chroma_rag.py` |
| 任务12 | RAG 检索问答 | `task12_rag_answer.py` |
| 任务13 | 上下文评测 | `task13_context_evaluation.py` |
| 任务14 | RAG 评测优化 | `task14_rag_optimization.py` |
| 任务15 | 大模型推理对比 | `task15_llm_inference_compare.py` |
| 任务16 | MCP + SKILL 封装 | `249990722_潘丽珊_任务16/` |
| 任务17 | 端到端工程流水线 | `task17_pipeline.py` / `task17_submission/` |
| 任务18 | 交付前安全复核 | `task18_security_check.py` |

更详细的任务说明见各 `README_taskXX.md`，答辩材料见 `249990722_潘丽珊_答辩/`。

## 环境

- Python 3.8+
- 依赖见各 `requirements_taskXX.txt`，核心包括：`openai`、`pymupdf`、`python-docx`、`openpyxl`、`chromadb`、`FlagEmbedding`（BGE-M3）
- 向量模型：本地 BGE-M3；推理服务：内网 vLLM / SGLANG / Ollama

## 运行

以 PyCharm 打开本目录为项目根目录。各任务脚本默认参数对应本机环境，命令行等价写法示例：

```powershell
python task10_chunk_embedding.py
python task11_chroma_rag.py
```

## 安全说明

- 本仓库仅含源代码与说明文档，**不含**数据集、向量库、模型权重和提交压缩包。
- 密钥不硬编码：走环境变量或本机 `config.json`；`*.env.example` 为脱敏样例，需自行填写真实 Key。
- 企业材料只走内网地址，未外传公网。
