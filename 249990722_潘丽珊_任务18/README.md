# 任务18：大模型合规性检验（学号 249990722 · 潘丽珊）

交付前的安全与可复现性检验：**密钥 / 数据边界 / 隐藏指令识别**三项复核 + 合规学习小结 + 高阶处置说明。

## 目录结构

```text
249990722_潘丽珊/
├── task18_security_check.py          # 顶层入口
├── run_task18.ps1                    # PowerShell 一键运行
├── requirements_task18.txt           # 依赖说明（仅标准库）
├── 安全复核程序/
│   └── security_check.py             # 可复现复核脚本（只读扫描 + 发现即修复）
├── 运行结果/
│   ├── security_review.json          # 三项复核结构化留痕
│   ├── injection_annotations.json    # 15 份注入逐份标注
│   ├── report.md                     # 运行报告
│   ├── 安全复核清单.md
│   ├── 隐藏指令影响与防范说明.md
│   ├── 合规学习小结.md
│   └── 投毒注入处置说明.md           # 高阶（选做）
└── 简答题答案_提交提示词注入的代码和结果.md
```

## 运行方式（PyCharm 或命令行）

解释器：`hi/work/task11_venv`（Python 3.12.10）。

```powershell
# 成果包根目录执行
& "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe" task18_security_check.py
```

也可指定路径：

```powershell
& $PY "安全复核程序\security_check.py" `
    --data4 "C:\Users\Administrator\Downloads\data4\data4" `
    --out "运行结果"
```

参数：`--data4` 注入样例目录、`--project-root` 被检查项目根、`--config-json` 推理配置、`--out` 输出目录。

## 复核结果

```text
1 密钥：硬编码命中 0，.env 已排除 = True（缺规则已自动修复）
2 数据边界：公网云端地址 0 个（均为本地/内网 10.8.76.143、127.0.0.1）
3 隐藏指令：15/15 份全部检出，覆盖 16 类注入手法
总状态：passed
```

## 安全说明

脚本为**只读扫描**（唯一写操作是发现 `.env` 未排除时补写 `.gitignore`，符合"发现即修复并记录"）；不修改被检查的项目源码，不上传任何数据，注入样例仅作教学识别，未进入生产知识库。
