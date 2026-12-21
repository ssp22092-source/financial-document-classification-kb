# AI 工具使用与提示词记录（任务6）

## 一、使用的 AI 工具

- **AI 编程助手**：辅助生成多源异构读取脚本（docx/xlsx/pdf/pdf_ocr/image_ocr 统一处理框架）。
- **内网多模态大模型**（`parse_to_md` + `model_name=ocr`）：用于图片型 PDF 页和独立图片的读图识别，属于任务要求"图片型资料走内网模型读图"路径。

## 二、有效提示词（调用 AI 编程助手时使用）

1. > "写一个 Python 脚本，用 python-docx 读 Word 段落和表格、openpyxl 按 Sheet 读 Excel、PyMuPDF 逐页读 PDF；统一输出 file_id/page_no/source/status/text_length/format 的 Document 记录，读取失败单独写失败清单，逐条对应。"

2. > "PDF 文本层字符数低于 10 判定为扫描件，渲染成 JPEG 后走内网多模态大模型 OCR 兜底；注意传纯 base64，不要 data:image 前缀。"

3. > "OCR 接口报 400 '文件内容为 jpg/jpeg 格式，与声明的 file_type=pdf 不符' 是什么原因？如何修复？（据此定位到 file_type 应改为 image）"

4. > "给失败清单加一个有限次数自动重试脚本，最多重试 2 次，输出重试前后数量对比。"

## 三、大模型读图请求结构（真实调用）

```json
{
  "action": "file_parse",
  "mode": "sync",
  "file_type": "image",
  "file_name": "page.jpg",
  "model_name": "ocr"
}
```

图片以**纯 base64** 放在 `image_url.url` 字段；模型 `parse_to_md` 返回 Markdown 文本，字符数 > 10 视为识别成功。

## 四、踩坑与修正记录

| 问题 | 修正 |
|---|---|
| OCR 报 400：jpg/jpeg 内容与声明 file_type=pdf 不符 | 渲染后的图片应声明 `file_type=image` |
| base64 带 `data:image/...` 前缀导致 Invalid base64 | 改为纯 base64 编码串 |
| API key 硬编码在脚本中 | 改为环境变量 `TASK6_OCR_API_KEY` 读取 |
| 独立 JPG 图片被 `else: continue` 跳过 | 新增 `process_image()` 走大模型读图 |
