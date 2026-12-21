# 任务6：数据识别应用 —— 提交包（249990722_潘丽珊）

## 一、提交内容（按任务成果4项）

```text
249990722_潘丽珊/
├── 核心代码/
│   ├── task6_document_reader.py      # 成果1：调用大模型读取文件的脚本（主脚本）
│   ├── retry_failures.py             # 高阶：失败文件有限次数自动重试
│   └── AI工具使用与提示词记录.md      # AI工具痕迹 + 有效提示词
├── 结果截图与清单/
│   ├── document_records.csv          # 成果2：统一 Document 记录（45条）
│   ├── read_failures.csv             # 成果2：读取失败清单（5条，逐条原因）
│   └── 结果清单说明.md               # 字段说明 + 结果汇总
├── 失败原因说明/
│   └── 一次读取失败的原因与处理.md    # 成果3：F004 图片型PDF失败案例
├── 节点验收/
│   └── 节点验收记录.md               # 成果4：节点验收
├── 数据/
│   └── data_src_1.zip                # 老师提供的数据包
└── README.md
```

## 二、运行方式

前提：安装 `PyMuPDF python-docx openpyxl openai`，Python 3.8+。

```powershell
# 方式1：设置环境变量后运行（推荐）
$env:TASK6_OCR_API_KEY = "<内网接口key>"
$env:TASK6_OCR_BASE_URL = "http://10.8.76.143:8080/v1"
python 核心代码/task6_document_reader.py

# 方式2：不设环境变量时，自动回退读取 Downloads/config.json 的 local2 profile
python 核心代码/task6_document_reader.py

# 高阶：失败项有限重试
python 核心代码/retry_failures.py
```

数据目录默认 `C:\Users\Administrator\Downloads\data_src_1\data_src_1`，可用 `TASK6_DATA_DIR` 覆盖。

## 三、核心结果

- 8 份源文件 → 统一 Document 成功记录 **45 条**，读取失败 **5 条**（逐条登记原因）
- 图片型资料走**内网大模型读图**（`parse_to_md` + `model_name=ocr`）
- 关键修复：OCR 对图片内容声明 `file_type=image`（不是 pdf）+ 纯 base64 传输
- 高阶有限重试：最多 2 次，输出重试前后对比

## 四、合规

密钥不硬编码，走环境变量 / 本机 config.json；企业材料只走内网地址，未外传公网。
