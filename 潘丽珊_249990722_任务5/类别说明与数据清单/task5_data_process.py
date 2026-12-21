import os
import re
import csv

# ================= 配置区 =================
# ⚠️ 换成你存放原始 md 文件的文件夹路径
SOURCE_DIR = r"C:\Users\Administrator\Downloads\data_md"
# 脱敏后的文件保存路径
TARGET_DIR = r"C:\Users\Administrator\Downloads\data_md_desensitized"
# 生成的数据清单路径
CSV_OUTPUT = "task5_dictionary.csv"


# =========================================

def desensitize_text(text):
    """金融数据合规脱敏函数"""
    # 1. 脱敏身份证号 (18位，最后可能是X)
    text = re.sub(r'[1-9]\d{5}(18|19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[1-2]\d|3[0-1])\d{3}[\dXx]', '******************',
                  text)
    # 2. 脱敏手机号 (11位)
    text = re.sub(r'1[3-9]\d{9}', '***********', text)
    # 3. 脱敏银行卡号 (16-19位连续数字)
    text = re.sub(r'\d{16,19}', '**** **** **** ****', text)
    return text


def main():
    if not os.path.exists(SOURCE_DIR):
        print(f"❌ 找不到原始文件夹: {SOURCE_DIR}")
        return

    # 创建脱敏后的目标文件夹
    os.makedirs(TARGET_DIR, exist_ok=True)

    # 用于存储清单数据
    data_list = []
    file_id_counter = 1

    print("🚀 开始进行合规脱敏与数据摸底...")

    # 遍历文件夹里的所有 md 文件
    for root, dirs, files in os.walk(SOURCE_DIR):
        for file in files:
            if file.endswith('.md'):
                source_path = os.path.join(root, file)

                # 1. 读取原始内容
                with open(source_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()

                # 2. 执行脱敏
                safe_content = desensitize_text(content)

                # 3. 写入新文件夹
                target_path = os.path.join(TARGET_DIR, file)
                with open(target_path, 'w', encoding='utf-8') as f:
                    f.write(safe_content)

                # 4. 记录到清单列表 (留出人工填写列)
                data_list.append({
                    "file_id": f"F{file_id_counter:03d}",
                    "filename": file,
                    "category": "",  # 留给人工填
                    "is_manual": "",  # 留给人工填 (填“是”或“否”)
                    "reason": "",  # 留给人工填
                    "file_size_kb": round(os.path.getsize(source_path) / 1024, 2)
                })

                print(f"  ✅ 已脱敏: {file}")
                file_id_counter += 1

    # 5. 生成 CSV 数据清单
    with open(CSV_OUTPUT, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f,
                                fieldnames=["file_id", "filename", "category", "is_manual", "reason", "file_size_kb"])
        writer.writeheader()
        writer.writerows(data_list)

    print("\n" + "=" * 40)
    print(f"🎉 处理完成！共脱敏 {len(data_list)} 个文件。")
    print(f"✅ 脱敏后的数据存至: {TARGET_DIR}")
    print(f"✅ 数据清单已生成: {CSV_OUTPUT}")
    print("👉 下一步：请用 Excel 打开 task5_dictionary.csv，完成人工打标！")


if __name__ == "__main__":
    main()