# 任务14参考资料与实际使用

访问日期：2026-12-01

- RAGAS 仓库：https://github.com/explodinggradients/ragas
- 实际版本：0.4.4
- 实际指标：Non-LLM Context Precision、Non-LLM Context Recall
- 本地链路：BGE-M3 + Chroma + Qwen3.6-35B 兼容接口

## 框架比较

Dify 和 RAGFlow 适合快速搭建工作流；LangChain 和 LlamaIndex 适合自定义组件；
GraphRAG 强调显式关系图，HyDE 通过假设答案改善检索。本轮只选择 Top-k
一个变量，因此没有混入框架替换、图索引或 HyDE。
