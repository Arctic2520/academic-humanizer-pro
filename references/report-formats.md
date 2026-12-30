# 检测报告格式笔记

以下包含实测网页、公开演示、期刊附件和高校说明中的实例，并非各服务的完整格式规范。链接供核对，不是上传入口。规则按证据强弱使用：原报告的图例和标签 > 同版本的使用说明 > 其他版本样例。切勿把报告当作作者身份判定。

| 样例与依据 | 阅读要点 | 本地工具如何处理 |
|---|---|---|
| 知网 [全文 AIGC 实例](https://files.sciengine.com/gridfs/2032327399089111040/JECC-2025-0389-support-0001.pdf) · [高校托管手册](https://library.gdpi.edu.cn/files/wjc/zhiwang-renshilunwenpingshenfuwupingtaishiyongshouce-zuozheshiyongshouce.pdf#page=22) | 该版红色“显著”计入，棕色“疑似”不计入。全文值和前、中、后部分值共享标签。 | 区分总体候选和局部，读取 PDF 字色，排除斜向水印与部分页边数字。棕色归入橙/棕，默认不改。 |
| 知网 [全文标明引文格式说明](https://library.gdpi.edu.cn/files/wjc/zhiwang-renshilunwenpingshenfuwupingtaishiyongshouce-zuozheshiyongshouce.pdf#page=22) | 复制部分、引用和本人其他文献不是一个类别。 | 分列总文字复制比、去除引用、去除本人已发表文献及单篇最大值。引文不是待改正文。 |
| 维普 [查重简报](https://vpcs.fanyu.com/report/paper/jjbg.pdf) · [原文对照样例](https://www.weipu-jc.com/static/pdf/textReport.pdf) | 全文总相似比、复写率、他引率、自引率口径不同。部分版本用橙或黄色区分引用片段。 | 分列标签。先找到原文栏，核对来源；不能把有颜色的引文统统当作复写。 |
| 维普样式 [第三方演示 HTML](https://www.vpcs-weipu.com/demo/aigc-journal.html) | 区分全文风险值、章节片段占比，以及疑似生成与混合润色。 | 优先提取正文语义标签 `span-ai` 和 `span-mixed`，忽略同样着色的仪表盘和热力图。风险数值按原标签展示。 |
| 万方 [AIGC 概览样本](https://www.paperisok.net/demo/aigc.pdf) · [原文标注样本](https://www.paperisok.net/demo/benke.pdf) · [相似性样本](https://www.wanfangwang.com/report.pdf) | 疑似文本占比不同于片段生成可能性。总相似比不同于辅助排除或单篇最大相似比。 | 保留明确的 0%，不从阈值推断结果。部分旧版使用下划线；下划线只提示人工复核，不视为红色。 |
| PaperPass [AIGC 演示与下载](https://www.paperpass.com/reportdemo/ai.html) · [查重演示](https://www.paperpass.com/reportdemo/demo.htm) · [查重颜色说明](https://www.paperpass.com/help/924.html) | 同一包可能有原稿、两种标红 Word、多个版本的网页与 PDF。AIGC 既可能有加权值也有未加权值。 | 按文件保留来源，Word 优先定位，PDF 摘取指标；可单独读 PDF 底纹。查重和 AIGC 的橙色不能互相解释。 |
| [CheckAIGC 免费预检](https://www.checkaigc.net/freecheck/) | 带报告编号的“检测结果”面板可把百分数放在“AI 疑似率”之前。 | 识别已知的前置数值、标签、综合分析组合。章节表、置信度与分类明细不代替总值。 |
| [AI率网](https://www.ailv.run/) 基础页 | 结果面板有日期时间和 AI 率。 | 用检测按钮、完成时间及结果标签识别可读文本。同时间的两份结果先检查串稿，页面截图仍要核对。 |
| [腾讯朱雀文本检测](https://matrix.tencent.com/ai-detect/) 网页，实测所见 2026-11-26 版 | AI 特征、疑似 AI、人工特征分开列。每段占比和片段 AIGC 值另列。 | 可见文本中的明确标签与百分数按分项提取。只有图例、画布或颜色时人工核图，不把“疑似 AI 占比”再当作 AI 总值。 |
| [Isgen](https://isgen.ai/plagiarism-checker) 中文结果面板 | 人工智能扫描显示整篇概率。抄袭检查器显示与在线来源的匹配，另有匹配词数。 | 只识别对应标题、读数及相邻说明都在的已知中文形式。跳过常见进度、未分析和示例状态。若同一文件可读页中出现免费扫描次数用完或高级检测受限提示，暂不提取这份文件的分数。ZIP 中其余文件单独处理。结果须再对原图核实。词数和可见高亮数不能代替百分比。 |
| 朱雀 [作者公开展示的两份 PDF](https://www.edony.ink/big-differences-between-aigc-and-human-writing/) | 此例中“嗅探到AI浓度”、片段占全文比例、片段 AIGC 值是三种不同数字。正文为黑字，分数和编号在标题行。 | 两份均无文本层。可用 [Windows 本地 OCR](review.md) 加人工对照。核对片段编号和跨页起止，红色数字不是红色正文。 |
| PaperMomo [产品公告](https://www.papermomo.com/announcements) | 公告描述了按有效字数分段加权的版本。 | 仅参考说明，未验证专用模板。以用户报告中的计分说明为准。 |
| Turnitin [AI 写作报告](https://guides.turnitin.com/hc/en-us/articles/22774058814093-Using-the-AI-Writing-Report) · [相似度报告](https://guides.turnitin.com/hc/en-us/articles/23435833938701-Understanding-the-similarity-score) | 两种检测分开；星号不是 0%，匹配颜色也不是抄袭判定。 | 只作人工解读依据，未提供蓝色高亮自动改稿适配。 |

## 覆盖边界

- DOCX：读取正文直属段内显式字色、高亮、底纹。不是 Word 样式引擎，不解析所有主题、表格、批注、图片和修订。相同段落序列可以核对重复句的准确位置。
- PDF：前 5 页取数字，标色默认检查前 150 页。读取文字颜色、横向矩形底纹和部分高亮批注。扫描图、复杂分栏、受限文件、缺失字形映射或图形化标注会遗漏或错位。请按页核对，不要只看 JSON。
- HTML：识别常见直接颜色、简单样式类和部分正文标签。不联网加载样式，不执行脚本。动态页面可换用打印版或标红版。TXT/MD 只用于指标或手工摘句，没有固有颜色。
- ZIP：每份最多 32 MiB，最多 40 个受支持的文档条目，文档条目解压量合计不超过 32 MiB。跳过 macOS 资源分支、加密条目和非文档。多版本混装时建议逐份分析。不会把文件解压到磁盘。
- 本工具的“标记”可以是一个连续字色区间、几行 PDF 或一个 HTML 节点，不是平台定义的风险片段。标记数、变更数都不能反推全文分数。
