# 任务14提交：RAG评测与优化

学号姓名：249990722 潘丽珊

## 单变量实验

```text
唯一变量：Top-k 5 → 12
其余参数（BGE-M3 / Chroma / 512字符切块 / 80字符重叠 / 过滤条件 /
回答Prompt / 回答模型 / temperature=0）全部固定。
```

以任务13的错误分析为依据：Q3 的第二笔短期借款证据位于原文第8–9页，
Top-5 未覆盖，Top-12 可覆盖。重跑任务6数据集后，正确题数 4/5 → 5/5，
检索错误 1 → 0，RAGAS 非 LLM Context Recall 0.400 → 0.600；同时如实记录
Top-12 引入的引用覆盖问题（引用错误 0 → 1）。

## 目录结构

```text
249990722_潘丽珊/
├── README.md                       本说明
├── 简答题答案_算法性能测试文档.md    章节测验可直接复制的答案
├── 任务14_RAG评测与优化报告.md       综合报告（含检索分析初稿）
├── RAG评测优化程序/
│   ├── task14_rag_optimization.py   单变量实验主程序
│   ├── task12_rag_answer.py         依赖：带引用RAG问答
│   ├── task13_context_evaluation.py 依赖：上下文评测与错误归因
│   ├── task11_chroma_rag.py         依赖：Chroma检索
│   ├── task10_chunk_embedding.py    依赖：切块与BGE-M3向量
│   ├── run_task14_offline.py        一键复跑入口（ASCII临时库路径）
│   ├── run_task14.ps1               PowerShell封装
│   ├── README_运行说明.md
│   └── requirements_task14.txt
├── interface接口/textModel.py       老师接口的安全兼容版（无明文密钥）
├── Chroma向量库/chroma_db/          BGE-M3向量库（1144条）
├── 任务6数据集/
│   ├── task5_dictionary_auto.csv    65份文档清单
│   └── data_md_desensitized/        65份脱敏原始Markdown
└── 评测结果/
    ├── baseline_*.csv / improved_*.csv
    ├── comparison.csv / error_distribution.csv / cost_comparison.csv
    ├── ragas_*.csv / ragas_summary.json
    ├── task6_dataset_snapshot.csv
    ├── node6_acceptance.md / reference_notes.md
    ├── task14_summary.png
    └── report.md / report.txt
```

## 运行

```powershell
powershell -ExecutionPolicy Bypass -File RAG评测优化程序/run_task14.ps1
```

脚本把 Chroma 库复制到 `%TEMP%` 下的 ASCII 路径后再检索，默认复用已保存的
RAGAS 非 LLM 指标结果。密钥只从环境变量或本机配置文件读取，包内无明文密钥。

## 四项成果要求对照

1. 单变量改进实验记录：`评测结果/comparison.csv`、`error_distribution.csv`、报告第1–4节
2. 工具/框架选型说明：报告第6节（Dify/RAGFlow、LangChain/LlamaIndex、GraphRAG、HyDE）
3. 综合报告检索分析部分初稿：报告第7节（方案设计→评测数据→结果→结论）
4. 节点6验收：`评测结果/node6_acceptance.md`、报告第8节；交叉评审需由同学填写
