# 任务7：正则提取与大模型分类 —— 提交包（249990722_潘丽珊）

## 一、提交内容（按任务成果4项）

```text
249990722_潘丽珊/
├── 核心代码/
│   ├── task7_rule_llm_classify.py   # 成果1：规则分类器 + 模型分类器（含两版提示词构建）
│   └── llm_client.py                # 任务3封装的 llm_client（模型分类器依赖）
├── 分类结果/                        # 成果2：两份分类结果 + 合并表（统一结构，含reason）
│   ├── task7_results_rule.csv       #   规则分类结果（前10条截图见 前10条截图/）
│   ├── task7_results_llm_v1.csv     #   LLM zero-shot 结果
│   ├── task7_results_llm_v2.csv     #   LLM few-shot 结果
│   ├── task7_combined.csv           #   三套结果逐文件合并
│   └── 前10条截图/                  #   规则/大模型前10条 + 总体结果（3张PNG）
├── prompts/                         # 成果3：两版提示词与差异说明
│   ├── prompt_v1_zeroshot.txt
│   ├── prompt_v2_fewshot.txt
│   └── 两版提示词差异说明.md
├── 方案说明/
│   ├── 任务7报告.md                 # 样本/类别/两版对比/适用场景
│   └── 两类方案适用场景说明.md       # 成果4：两类方案分别在什么情况下更优
```

## 二、核心做法

- **规则分类器**：关键词/正则锚点加权打分，输出命中词和类别依据（reason），未命中/得分不足/并列 → 未知 + 人工复核。
- **模型分类器**：复用 llm_client 与 prompt.json 的 48 类说明，v1 zero-shot、v2 few-shot（6 个易混淆示例），输出统一结构。
- **统一输出**：file_id、category、reason、status（reason 必须来自资料证据）。

## 三、实际结果

- 样本 65 份，类别 48 类 + 未知。
- 规则自动判定 **58/65**，人工复核 7/65。
- LLM v1 有效 **61/65**，v2 有效 **61/65**；v1/v2 类别变化 3 条（均为征信简版/详版）。
- 规则与 v2 一致 51/65。

## 四、运行方式

依赖：Python 3.8+、`openai`、`langchain-core`、`Pillow`，以及老师封装 `Downloads/interface/textModel.py`（LLM=glm-4）。

```powershell
# 离线复现：复用已缓存的 LLM 结果，仅重算规则/报告/截图（不联网）
python 核心代码/task7_rule_llm_classify.py --reuse-llm

# 完整重跑：重新调用 LLM 生成 v1/v2 结果（需要内网接口可用）
python 核心代码/task7_rule_llm_classify.py
```

输入数据默认读取 `Downloads/config.json`、`Downloads/prompt.json`（老师提供，已核对与项目根版本一致）、`E:\financial_document_project\task5_dictionary_auto.csv`、`Downloads/data_md_desensitized`。脚本路径已改为相对提交包解析，输出落到本包 `分类结果/` 与 `prompts/`。

## 五、合规

密钥不写死在代码中，由 llm_client 从本机 config 读取；结果 reason 均来自正文证据，未复制评测样本做 few-shot。
