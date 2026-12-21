# 任务8运行说明

先确认数据路径。默认路径为：

```text
C:\Users\Administrator\Downloads\data1\data1
```

运行完整评测：

```powershell
cd C:\Users\Administrator\Documents\Codex\2026-11-23\hi\outputs
python task8_eval.py --profile local2 --model Qwen3.6-35B
```

只评测规则，不调用模型：

```powershell
python task8_eval.py --rule-only
```

每类取前 2 份做冒烟测试：

```powershell
python task8_eval.py --per-class 2 --output-dir task8_smoke
```

比较 zero-shot 与 few-shot：

```powershell
python task8_eval.py --prompt-version v1 --output-dir task8_v1
python task8_eval.py --prompt-version v2 --output-dir task8_v2
```

运行后，把 `task8_run/report.md`、`metrics.csv`、`errors.csv` 和
`accuracy_by_category.png` 作为任务8的结果材料。`data2_脱敏` 没有类别
标签，不能加入准确率分母。
