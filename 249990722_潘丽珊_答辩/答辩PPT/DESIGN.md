# DESIGN.md — 语言模型应用开发实训答辩PPT

## 全局视觉约定

- 画布 1280×720，内容安全区左右 44px；页眉顶条 y0–72（主色 #1E4FA8），内容区 y84–666，页脚 y670–700。
- 母题：顶部主色顶条（左项目名 / 右页码）+ 主标题下 1px 贯通细线 + 页脚灰字（左学号姓名 / 右日期）。
- 配色（黑白灰，全篇锁定；2026-12-10 由学术蓝改版）：主色 #1C1C1C（近黑）；深色 #000000；浅底 #EAEAEA / #F2F2F2 / #F7F7F7；中灰 #6B6B6B；文本 #111111 / #4B4B4B / #7A7A7A；线框 #D0D0D0；背景 #FFFFFF；封面/结束页纯黑底 #000000 白字。全篇无任何彩色残留。
- 字体：中文思源黑；封面主标 60px、页面主标 30px、卡标题 24px、正文 22px、注解 15px、KPI 巨数字 64px。
- 配图：流程 SVG（解析→分类→归档→检索→问答）+ 真实运行/产物截图（全部转灰度）+ 真实代码片段（Text monospace 呈现，避免语法高亮彩色）。
- 页面总数 14；封面/目录/结束为仪式段，其余为内容段。

## 配图清单（material 用户截图，全部灰度化后嵌入）

| 文件 | 真实内容 | 使用页 |
|---|---|---|
| task7_classify_table.png | 任务7 分类结果表（file_id/规则类别/证据/状态） | 05 |
| task8_eval_metrics.png | 任务8 评测指标表（91.94%/94.62%） | 06 |
| task10_chunk_table.png | 任务10 切块表（chunk_id/page/content） | 08 |
| task11_chroma_build_run.png | 任务11 Chroma 建库 1144 条运行截图 | 08 |
| task12_rag_run.png | 任务12 BGE-M3 加载 + Q1-Q6 带引用问答 | 09 |
| task14_variant_table.png | 任务14 Top-5 vs Top-12 单变量对比 | 10 |
| task16_archive_run.png | 任务16 归档 41 份运行截图 | 12 |
| task16_error_run.png | 任务16 错误处理 8/8 通过 | 12 |
| task16_verify_run.png | 任务16 最终校验（SKILL/清单/MCP） | 12 |
| task10_embedding_run.png / task8_category_accuracy.png | 备用素材（未上页） | — |

代码片段（真实截取，Text monospace 灰度呈现）：P06 规则打分 classify_rule、P08 Chroma 建库 build_database、P09 证据门控 evidence_gate、P12 注入检测 check_hidden_instructions。

## slidep 图片嵌入关键坑（2026-12-10）
- Image 组件 style 中**不能带 `border` 或 `background`**，否则编辑器静默跳过图片（failures 仍为 []，但 PPTX 内无 media 条目）。
- 图片必须包在极简 `<Box style={{ background:'#FFFFFF' }}>` 内，宽度用固定像素（勿用 `width:'100%'`）。
- 改图后必须全新 create + 顺序 append 重建 PPTX，旧会话会缓存旧资源。
- 正确交付文件：`答辩PPT_黑白版.pptx`（旧 `答辩PPT.pptx` 被预览面板锁定无法覆盖，已另存 `答辩PPT_原彩色版备份.pptx`）。

## 逐页规划

| 页 | 标题 | 类型 | 角色 | 版式 | 核心内容 |
|---|---|---|---|---|---|
| 01 | 封面 | cover | hero | 全出血主色 | 项目名+课程+汇报人+时间 |
| 02 | 汇报结构 | catalog | transition | 四段编号 | 问题→方法→结果→建议 |
| 03 | 项目要解决的问题 | content | supporting | 流水线图+痛点 | 五阶段链条+三类痛点 |
| 04 | 全流程技术链路 | content | supporting | 流程轴+任务映射 | 五阶段+任务编号+三岗位 |
| 05 | 阶段一 解析与分类 | content | supporting | 双栏对照 | 解析45条+规则/LLM分类58、61/65 |
| 06 | 决策① 规则+模型双分类器 | content | peak | 对比+KPI | 91.94%/0.04s vs 94.62%/48.12s |
| 07 | 阶段二 归档与对账 | content | supporting | 数据条+底线 | 186=172+14+0，三底线 |
| 08 | 决策② BGE-M3+Chroma | content | peak | 分层+KPI | 1144条/1024维/5题5/5/RRF |
| 09 | 阶段三 RAG检索与引用 | content | supporting | 流程+表 | 5/5带引用，Q6资料不足，回查2/2 |
| 10 | 决策③ 单变量Top-k优化 | content | peak | 前后对比 | 4/5→5/5，检索错误1→0，RAGAS |
| 11 | 阶段四 模型替换与性能 | content | supporting | 双栏对比 | 4/5 vs 1/5，28.032s vs 0.695s |
| 12 | 阶段五 工程封装与安全 | content | supporting | 卡片组 | MCP+SKILL、日志、安全15/15 |
| 13 | 四个关键决策复盘 | content | supporting | 编号块 | 4决策：备选/依据/证据 |
| 14 | 结束 不足与致谢 | ending | hero | 全出血 | 不足+改进+致谢 |
