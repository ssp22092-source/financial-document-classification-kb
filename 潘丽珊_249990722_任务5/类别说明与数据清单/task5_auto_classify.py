import os
import csv
import json
from openai import OpenAI
from concurrent.futures import ThreadPoolExecutor, as_completed

# ===== 合规修复：密钥与地址从环境变量读取，不在代码里硬编码 =====
# 运行前设置：
#   set TASK5_LLM_BASE_URL=http://10.8.76.143:8080/v1
#   set TASK5_LLM_API_KEY=你的密钥
# 未设置时给出明确提示，避免把真实密钥写进提交包。
BASE_URL = os.environ.get("TASK5_LLM_BASE_URL", "http://127.0.0.1:8080/v1")
API_KEY = os.environ.get("TASK5_LLM_API_KEY", "")
if not API_KEY:
    raise SystemExit(
        "[合规提示] 检测到未设置 TASK5_LLM_API_KEY。\n"
        "为保护密钥安全，本脚本不从代码里读取硬编码密钥。\n"
        "请先设置环境变量 TASK5_LLM_API_KEY 与 TASK5_LLM_BASE_URL 再运行。\n"
        "（企业材料应留在实训内网；云端AI工具只处理公开或合成材料。）"
    )

client = OpenAI(base_url=BASE_URL, api_key=API_KEY, timeout=60.0)

# ⚠️ 改成你刚才脱敏生成的那个文件夹路径
DATA_DIR = r"C:\Users\Administrator\Downloads\data_md_desensitized"
OUTPUT_CSV = "task5_dictionary_auto.csv"

SYSTEM_PROMPT = """
你是一个金融文档分类专家。请阅读文本片段，将文档归类到以下类别之一：
1. 财务票据类（财报、税单、完税证明等）
2. 合同协议类（租赁合同、担保意向书等）
3. 征信流水类（银行对账单、流水、征信报告等）
4. 证照身份类（营业执照、身份证等）
5. 其他（非业务文档、乱码、空白）
6. 待人工（文本严重乱码错乱、丢失核心要素、无法判断主体的残缺文件）

要求：只输出一个 JSON 对象，不要带 markdown 标记，格式如下：
{"category": "填入类别", "is_manual": "是或否", "reason": "简要说明理由，不超过30字"}
注意：如果文件内容明显是 OCR 识别错乱的乱码（如全是 PCB 2000）或空洞无物，务必填 "category": "待人工", "is_manual": "是"。
"""


def classify_with_llm(filepath, file_id, filename):
    try:
        # 1. 极小文件直接拦截，省下 API 调用时间
        file_size = os.path.getsize(filepath)
        if file_size < 100:
            return {"file_id": file_id, "filename": filename, "category": "待人工", "is_manual": "是",
                    "reason": "文件大小异常，内容缺失"}

        with open(filepath, 'r', encoding='utf-8', errors='ignore') as md_file:
            content = md_file.read()

        # 2. 发起请求
        response = client.chat.completions.create(
            model="llmyjs",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": content[:2000]}
            ],
            temperature=0,
            response_format={"type": "json_object"}
        )

        # 3. 强制清洗大模型返回的 JSON 格式
        raw_content = response.choices[0].message.content.strip()
        start_idx = raw_content.find('{')
        end_idx = raw_content.rfind('}')
        if start_idx != -1 and end_idx != -1:
            raw_content = raw_content[start_idx:end_idx + 1]

        res = json.loads(raw_content)
        return {
            "file_id": file_id,
            "filename": filename,
            "category": res.get("category", "待人工"),
            "is_manual": res.get("is_manual", "是"),
            "reason": res.get("reason", "模型未提供")
        }
    except Exception as e:
        return {"file_id": file_id, "filename": filename, "category": "待人工", "is_manual": "是",
                "reason": f"请求异常: {str(e)}"}


def main():
    if not os.path.exists(DATA_DIR):
        print(f"❌ 找不到文件夹: {DATA_DIR}")
        return

    md_files = []
    for root, dirs, files in os.walk(DATA_DIR):
        for file in files:
            if file.endswith('.md'):
                md_files.append(os.path.join(root, file))

    print(f"🚀 开启多线程并发模式，共发现 {len(md_files)} 个文件，准备起飞...")

    results = []

    # 开启 8 个并发线程
    with ThreadPoolExecutor(max_workers=8) as executor:
        # 提交所有任务
        futures = {executor.submit(classify_with_llm, path, f"F{idx:03d}", os.path.basename(path)): path
                   for idx, path in enumerate(md_files, start=1)}

        # 获取完成的任务
        for future in as_completed(futures):
            res = future.result()
            results.append(res)
            print(f"  ✅ [{res['file_id']}] {res['filename']} -> {res['category']} (待人工: {res['is_manual']})")

    # 按 file_id 排序，保证生成的表格顺序不乱
    results.sort(key=lambda x: x['file_id'])

    # 写入 CSV
    with open(OUTPUT_CSV, mode='w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=["file_id", "filename", "category", "is_manual", "reason"])
        writer.writeheader()
        writer.writerows(results)

    print(f"\n✅ 极速处理完毕！数据清单已生成: {OUTPUT_CSV}")


if __name__ == "__main__":
    main()