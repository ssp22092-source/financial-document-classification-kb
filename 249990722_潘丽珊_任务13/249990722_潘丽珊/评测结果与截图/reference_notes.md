# 任务13参考资料核对

访问日期：2026-12-01

## 1. datawhalechina/all-in-rag

- 仓库：https://github.com/datawhalechina/all-in-rag
- 系统评估章节：https://github.com/datawhalechina/all-in-rag/blob/main/docs/chapter6/18_system_evaluation.md
- 采用要点：
  1. RAG 评估应同时观察上下文相关性、答案忠实度和答案相关性；
  2. 评估闭环包括固定基线、逐样本留痕、错误归因、回归门槛；
  3. 后续实验每次尽量只改变一个变量。

## 2. wornebudaoni/rag-study-helper

- 仓库：https://github.com/worenbudaoni/rag-study-helper
- 采用要点：
  1. 向量召回先取较大候选集，再通过重排缩小进入 Prompt 的高价值上下文；
  2. 查询改写、过滤、重排和 Prompt 组装是不同环节，应分别留痕；
  3. 不能把“生成通顺”等同于“答案有证据支持”。

本任务不改写参考仓库代码，只采用其评估思路来设计本地逐题核验。
