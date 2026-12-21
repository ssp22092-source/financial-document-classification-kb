# 任务13：上下文优化与错误归因 —— 提交包（249990722_潘丽珊）

按任务截图的三项成果要求整理：任务6数据集核对记录（逐题判定与证据位置）、失败案例及原文证据位置、三类错误区分与下一轮改进方向；并完成提示词与 RAG 结合代码的提交说明。

## 一、目录结构

```text
249990722_潘丽珊/
├── 上下文评测程序/
│   ├── task13_context_evaluation.py   # 核心程序：逐题核验 + 三类错误归因 + Top-k 探测
│   ├── requirements_task13.txt
│   ├── run_task13.ps1
│   └── README_运行说明.md
├── 任务12问答结果/
│   ├── answers.jsonl                  # 任务12的 5 题回答 + 资料不足样例
│   └── retrieved_evidence.jsonl       # 每题 Top-5 检索证据
├── 任务6数据集/
│   └── task5_dictionary_auto.csv      # 任务6的 65 份文档清单
├── Chroma向量库/
│   └── chroma_db/                     # 任务11/12复用的持久化库（Top-k 探测用）
├── 评测结果与截图/
│   ├── evaluation_manifest.csv        # 成果1：逐题标准答案、系统回答、判定、证据位置
│   ├── task6_dataset_snapshot.csv     # 65 份任务6清单快照
│   ├── classification_audit.csv       # 任务6类别与 RAG 元数据核对
│   ├── case_q3_source_evidence.png    # 成果2：Q3 失败案例答案/原文证据截图
│   ├── evidence_audit.csv / answer_audit.csv / citation_audit.csv
│   ├── topk_probe.csv                 # Top-20 扫描与最小 Top-k 探测
│   ├── task13_summary.png             # 总体截图
│   ├── report.md / report.txt / summary.json
│   └── reference_notes.md             # 参考资料核对要点
├── 提示词与RAG结合代码/
│   ├── task12_rag_answer.py           # 章节测验要提交的提示词+RAG代码（来源：任务12）
│   ├── task11_chroma_rag.py / task10_chunk_embedding.py / textModel.py
├── 任务13_上下文优化与错误归因报告.md
├── 简答题答案_提示词与RAG结合.md
└── README.md
```

## 二、运行方式

提交包内路径已配置好，只需在换机时修改 `run_task13.ps1` 中的 `--source-dir`（原始 Markdown 目录）。

```powershell
powershell -ExecutionPolicy Bypass -File 上下文评测程序/run_task13.ps1
```

程序默认离线读取任务12结果，不调用大模型；`--probe-topk` 需要 Chroma 库与本地 BGE-M3 模型。脚本会先把 Chroma 库复制到纯 ASCII 临时路径再探测（本机 HNSW 无法从中文路径加载索引），已复跑验证 `summary.json` 为 `passed`。

## 三、核心结果

- 任务6数据集：65 份文档清单，类别核对 5/5 一致。
- 5 道可回答问题：**4 正确、1 部分、0 错误**；不可回答问题 1/1 正确拒答。
- 逐题判定、标准答案、系统回答、证据位置与一致性见 `评测结果与截图/evaluation_manifest.csv` 与报告第 3 节。
- 失败案例 Q3：第二笔短期借款完整证据在原文第 8–9 页，但 Top-5 未覆盖；原文证据截图 `case_q3_source_evidence.png`，报告第 4 节给出答案/标准答案对照。
- 三类错误：**检索错误 1**（Q3）、生成错误 0、引用错误 0；引用合法 5/5。
- 下一轮单变量实验：任务14 固定其他条件，只把 **Top-k 5→12**；探测显示 Q3 第二笔借款证据 `F001_p0009_68fd903a9e9a` 至少需要 Top-12 才能召回。
- 高阶项：检索错误/资料不足统一表达为“资料中未找到相关信息”，杜绝编造出处（任务12已实现门控）。

## 四、上下文工程与提示词结合

- 上下文压缩保留来源位置（file_id/page_no/chunk_id），只删重复与低价值内容；长上下文不是越大越好，无关块会稀释关键证据。
- Prompt 直接回答任务依赖模型参数知识；RAG 任务必须基于当前知识库证据，并做引用核验。
- 提示词与 RAG 结合的代码随包提交在 `提示词与RAG结合代码/`，关键函数为 `source_blocks()`、`answer_prompt()`、`call_llm()`、`resolve_citations()`、`evidence_gate()`；章节测验答案见 `简答题答案_提示词与RAG结合.md`。

## 五、安全合规

评测程序离线运行，不含 API Key；任务12接口的明文密钥未复制进本包，`textModel.py` 为环境变量版安全兼容实现。
