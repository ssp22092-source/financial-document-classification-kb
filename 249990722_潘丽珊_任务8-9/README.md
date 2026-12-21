# 任务8-9：分类评测与归档 —— 提交包（249990722_潘丽珊）

## 一、提交内容

```text
249990722_潘丽珊/
├── 任务8-9测试效果测评文档.docx        # 提交要求：任务9测试效果写入Word并详细测评
├── 任务8_分类评测1/
│   ├── 核心代码/        task8_eval.py + llm_client.py
│   ├── prompts/         prompt_v1_zeroshot.txt + prompt_v2_fewshot.txt
│   └── 评测结果/        metrics.csv + metrics_by_category.csv + errors.csv
│                        + predictions_rule/llm.csv + sample_manifest.csv
│                        + accuracy_by_category.png + 任务8评测报告.md
├── 任务9_分类评测2/
│   ├── 核心代码/        task9_archive.py（含 --dry-run 高阶）
│   ├── 归档结果/        archive/（10类别172文件）+ archive_log.json + archive_result.csv
│   ├── 待人工清单/      待人工/（14文件）+ 待人工清单.csv + 待人工清单说明.md
│   └── 核查记录/        核查记录.json + 核查记录说明.md + dry_run.json
├── 节点验收/            节点验收记录.md + 第2周报.docx
└── build_evaluation_docx.py            # 生成Word测评文档的脚本
```

## 二、任务8：分类评测1

- 同一答案集、同一分母（186份有标签样本），规则 vs LLM 对比
- **规则 171/186=91.94%，耗时0.04s，0次调用；LLM 176/186=94.62%，耗时48.12s，186次调用**
- 错例按6类归纳、4类根因（真实改进/数据质量/测试集口径/小样本波动）；无提示词泄露
- 评测脚本、逐样本预测、分类别指标、准确率图齐全

## 三、任务9：分类评测2

- 按分类结果自动归档：按预测类别建目录、file_id命名、冲突追加后缀、失败/未知进待人工
- **对账：186 = 成功归档172 + 待人工14 + 失败0**
- 三条底线核查全部通过：源目录只读、未覆盖原件、无静默漏件（哈希+数量双核查）
- 14份待人工逐条登记原因与处置；dry-run 与真实执行结果一致

## 四、Word测评文档

`任务8-9测试效果测评文档.docx` 把任务9归档测试效果与任务8评测写入详细测评报告，含5张数据表：
核心指标对比、分类别准确率、错例归因、归档对账、三底线核查，以及成本取舍与综合结论。数据全部读自真实产物生成，可复现。

## 五、运行方式

```powershell
# 任务9归档（真实执行）
python 任务9_分类评测2/核心代码/task9_archive.py
# 高阶：只打印计划不执行
python 任务9_分类评测2/核心代码/task9_archive.py --dry-run
# 重新生成Word测评文档
python build_evaluation_docx.py
```

数据：老师给的 `data1.zip`（解压到 Downloads/data1/data1，417文件，11类别目录 + data2_脱敏）。
