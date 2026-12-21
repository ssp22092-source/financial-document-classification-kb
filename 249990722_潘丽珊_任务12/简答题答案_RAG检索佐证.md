# 章节测验：提交RAG检索佐证材料（简答题答案）

可直接复制以下内容填空/简答：

已基于任务11的 Chroma 向量库（collection financial_docs_bge_m3，1144 条、1024 维）接通 retrieve→answer 最小 RAG 链路：提问先用 BGE-M3 编码，从 Chroma 检索 Top-5 证据，按 file_id/page_no 过滤后作为唯一上下文交给模型生成回答，引用标签由程序映射到真实 file_id、page_no、chunk_id，模型不自行填写出处。5 道问题的回答记录见 answers.csv/jsonl，5/5 均带可回查引用；另设资料不足样例（预测2027年营业收入），因证据不足返回“资料中未找到相关信息”，不编造出处。现场回查两条引用 Q1-S1（F007 第1页）和 Q2-S1（F051 第1页），打开文件核对页码与正文均一致，2/2 通过，见 citation_live_check.csv 与 task12_summary.png。切块决定检索粒度，向量支持语义匹配，检索召回可回查证据，生成只依据证据作答并标注引用；程序还做了引用后校验，invalid_citations 为空。老师提供的 interface.zip 中接口文件含明文密钥，提交包改用环境变量版接口，未复制密钥。

## 对应佐证文件

1. RAG程序与结果：RAG检索问答程序/task12_rag_answer.py、RAG检索结果与引用核对/answers.csv
2. 资料不足样例：RAG检索结果与引用核对/answers.csv（Q6）、run_validation.json
3. 引用回查：RAG检索结果与引用核对/citation_live_check.csv、task12_summary.png
4. 节点验收：节点验收/节点验收记录.md
