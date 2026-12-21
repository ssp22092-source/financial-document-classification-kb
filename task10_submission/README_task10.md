# 任务10运行说明

推荐在 PyCharm 中打开以下目录作为项目：

```text
C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs
```

运行脚本：

```text
task10_chunk_embedding.py
```

默认参数已经对应当前电脑：

- 任务5分类结果：`E:\financial_document_project\task5_dictionary_auto.csv`
- Markdown 语料：`C:\Users\Administrator\Downloads\data_md_desensitized`
- 本地 BGE-M3：`E:\financial_document_project\models\bge-m3`
- 切块：512 字符，80 字符重叠
- 输出：`outputs\task10_run`

命令行等价写法：

```powershell
cd C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs
python task10_chunk_embedding.py
```

教师 BGE-M3 接口可用时脚本会优先调用接口；如果接口返回无模型权限，
`--backend auto` 会自动使用同一份本地 BGE-M3 权重，并在报告中记录原因。

只使用本地模型：

```powershell
python task10_chunk_embedding.py --backend local
```

只测试前 3 份文档：

```powershell
python task10_chunk_embedding.py --limit-docs 3 --output-dir task10_smoke
```

任务11需要的核心文件：

- `task10_run/chunks.jsonl`
- `task10_run/vectors.npy`
- `task10_run/embedding_manifest.json`
