# 任务3：提示词工程应用

结构化 llm_client + 提示词 v1（Few-shot）+ 5 份示例 JSON 类型判断结果。

## 核对历史产物的结论

之前已有 `llm_client.py`（任务7/8的简单封装，仅 chat）和 `prompts/prompt_v2_fewshot.txt`（任务7的分类提示词）。
它们**不符合任务3完整要求**：缺 `file_id` 字段、缺结构化 JSON 解析校验、有限重试、双维度登记与失败清单。
因此本提交包按任务3要求完整重建。

## 文件结构（位于 hi/outputs/）

```text
outputs/
├── README_task3.md
├── task3_run/                        # 运行结果
│   ├── classification_results.json   # 5份示例结构化判断结果
│   ├── evaluation_2d.csv             # 格式/事实二维评估表
│   ├── failures.json                 # 失败清单（当前0条，路径已验证）
│   ├── failure_path_verification.json
│   ├── report.md / 说明文档.md
└── task3_submission/                 # 提交工程
    ├── prompts/prompt_v1.txt         # 提示词v1（Few-shot每类至少一次，含file_id字段）
    └── src/
        ├── structured_llm_client.py  # 结构化客户端（请求JSON/解析校验/有限重试/双维度/失败清单）
        ├── run_task3.py              # 主程序：5份示例判断
        └── verify_failure_path.py    # 失败路径验证
```

## 运行方式

```powershell
$PY = "C:\Users\Administrator\Documents\Codex\2026-11-23\hi\work\task11_venv\Scripts\python.exe"
& $PY "task3_submission\src\run_task3.py"            # 5份示例判断
& $PY "task3_submission\src\verify_failure_path.py"  # 失败路径验证
```

依赖：`openai`（task11_venv 已装）。模型：配置 `config.json` 的 `local2` profile，实测服务端可用模型为 `Qwen3.6-35B`（配置里的 `deepseek-v4-flash` 当前不存在，脚本已用 `MODEL_OVERRIDE` 覆盖）。

## 结果摘要

```text
5份示例：格式合法 5/5；事实正确（与人工一致）5/5；失败清单 0 条
失败路径验证：有限重试3次 + 清单留痕 PASS；格式/事实二维校验 3/3 PASS
```

## 提交命名

按平台要求"学号+姓名"命名压缩包，例如 `20221111_张三.zip`。
