# 章节测验：提交提示词和RAG结合的代码（简答题答案）

可直接复制以下内容填空/简答：

提示词与 RAG 结合的代码在 RAG 问答程序（任务12）中实现，分为三步：一是 retrieve，把用户问题用 BGE-M3 编码后从任务11的 Chroma 库检索 Top-5 证据，按 file_id/page_no 过滤；二是提示词组装，source_blocks() 把每条证据格式化为带 `[S1]` 标签、file_id、page_no、chunk_id、source_file 和正文的块，answer_prompt() 再把问题与证据块拼成提示词，明确要求“只能使用检索证据回答、每个事实必须带 [S#]、证据不足时 status=insufficient 且回答‘资料中未找到相关信息’、只输出一个 JSON 对象”；三是 answer，调用大模型后由 resolve_citations() 把模型输出的 S 标签映射回真实检索证据，并校验证据与答案是否一致，引用错误或证据不足一律拒答不编造。系统提示词额外强调“没有证据时只输出资料不足，不把模型知识当作证据”。这套提示词+RAG结合代码见提交包任务12的 task12_rag_answer.py；任务13的 task13_context_evaluation.py 对这套结果做逐题核验与检索/生成/引用三类错误归因。

## 对应代码位置

1. `source_blocks()`：证据块格式化为带 S 标签的上下文
2. `answer_prompt()`：把问题 + 证据 + 回答规则 + JSON 输出格式拼成提示词
3. `call_llm()`：SystemMessage 规定“无证据即拒答”，HumanMessage 送入提示词
4. `resolve_citations()`：把模型输出的 S 标签映射回真实 file_id/page_no/chunk_id 并校验
5. `evidence_gate()`：证据关键词与相似度门控，不足时不调用模型编造
