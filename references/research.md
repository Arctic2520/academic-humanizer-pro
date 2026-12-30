# 降低模板化表达和不必要重合的调研依据

调研更新于 2026 年 12 月。下面把独立研究、写作指导、检测服务说明和项目自己的实现分开。**这些材料支持具体的审读动作，未证明某种写法能让某平台下降固定百分点。**

## 研究和说明支持哪些判断

| 证据 | 能支持的判断 | 本技能如何使用 |
| --- | --- | --- |
| [《知识管理论坛》对中文论文摘要的比较](https://www.kmf.ac.cn/CN/10.13266/j.issn.2095-5472.2024.032) | 研究者围绕图书情报学课题比较两个模型的摘要，词汇和篇幅等特征因模型而异。该样本不足以给中文论文制定统一的“人写句长”。 | 取本人同体裁材料和具体章节校准语气，保留有功能的连接词。 |
| [《知识管理论坛》关于期刊内容的多维特征分析](https://www.kmf.ac.cn/CN/10.13266/j.issn.2095-5472.2025.007) | 从数据、引文、观点、结构、逻辑及表达等维度审稿，单一语言指标难以覆盖这些问题。 | 核对证据和结论的对应关系。检查高层结构，同时检查原句。 |
| [M4GT-Bench，ACL 2024](https://aclanthology.org/2024.acl-long.218/) · [C-HAT-Bench 中文人机协作预印本](https://arxiv.org/abs/2609.32770) | 跨领域、跨模型以及不同协作写作条件会影响检测表现。第二项为预印本，不能据此推算学校系统分数。 | 不以词频、段长、困惑度或句长波动推算 AI 百分比。标记也不证明作者身份。 |
| [Turnitin 对 AI 写作报告的说明](https://guides.turnitin.com/hc/en-us/articles/22774058814093-Using-the-AI-Writing-Report) · [相似性与抄袭的区别](https://guides.turnitin.com/hc/en-us/articles/34400565079053-Turnitin-and-plagiarism) | 该服务的 AI 指标和相似度分别计算。匹配情况需要结合来源和语境评估。 | 分开汇报文风线索、资料重合和平台数值。不要把某一家产品的规则套到其他中文平台。 |
| [PaperPass 关于引文的说明](https://www.paperpass.com/faq/929.html) | 该页面说明其相似内容中可能包含引用。加上正确引注也不能保证消除文本重合。 | 引文和专名保持原样并单独提示。不得为了降低重合删去应有出处。 |

## 一份稿件的数字为何可能互相矛盾

[Isgen 对版本差异的说明](https://isgen.ai/blog/why-AI-text-detector-scores-vary-between-drafts)将结构、表达与语境变化列为可能原因。页面显示的是对一次输入的整体判断。把“AI 生成概率 100%”写成“每一句都被标红”超出了读数本身。厂商说明也无法替特定稿件做因果归因。

[CheckAIGC 免费入口](https://www.checkaigc.net/freecheck/)的综合疑似率、置信度和按类别统计的占比在同一页出现。[AI率网](https://www.ailv.run/)基础页提供另一种 AI 率。[腾讯朱雀](https://matrix.tencent.com/ai-detect/)有 AI、疑似和人工特征三档。应保存页面上的原始名称和实际送检范围。综合值不能从某一档倒推，文字重合与上述指标另列。

在项目的[八篇试验](https://github.com/Arctic2520/academic-humanizer-pro/blob/v2.3.0/README.md#八个专业再测改后也会升高)里，综合指标和局部段落可以逆向变化。给每段换个写法、限定改动段数、添加固定形式的例子都没有稳定依据。应检查每一步推导与原资料是否相符，确认改前改后都能回答同一个问题。如果这一步没有增加信息，保留原句即可。

另查[赛易查风格自检](https://www.sci-ei.com/tools-aicheck.html)和[同稿重复预检](https://www.sci-ei.com/tools-plag.html)。前者按句长和词汇等特征给出百分制提示，后者只比较同一篇里的句子。网页显示内部重合时，先核对各句的条件、主体、数值和单位。数值集合相同而顺序不同，可能正在比较两个不同结果。即使主题词完全相同，也不能直接删掉一句。

## 起草与改稿中能立即使用的办法

| 动作 | 实际操作 | 依据 |
| --- | --- | --- |
| 用材料取代泛化结尾 | 写下已有的观察或文本细节，解释它能支持的最小判断。段尾不必重复全段或突然引入更大结论。 | [哈佛写作中心的段落分析](https://writingcenter.fas.harvard.edu/anatomy-body-paragraph) |
| 不沿原句逐词替换 | 先理解并记录来源及关键事实，移开原句起草，再查原件核对含义、引语和引用。 | [普渡大学 OWL 的转述步骤](https://owl.purdue.edu/owl/research_and_citation/using_research/quoting_paraphrasing_and_summarizing/paraphrasing.html) · [乔治梅森大学写作中心的转述示例](https://writingcenter.gmu.edu/writing-resources/citing-sources/paraphrasing) |
| 按问题合并文献 | 把文献的研究对象、方法、结果和限制并排放置，找出可以比较的维度。区分原作者的观点和自己的解释。 | [对外经济贸易大学国际写作中心](https://sis.uibe.edu.cn/iwc/resources/writingresources/writingtips/70618.htm) · [普渡大学 OWL 的资料综合](https://owl.purdue.edu/owl/research_and_citation/conducting_research/research_overview/synthesizing_sources.html) |
| 用段落提要找重复观点 | 写完一节，给每段标出一句核心意思和它的任务。重复的内容按作用合并或保留，检查论证顺序。 | [威斯康星大学麦迪逊分校写作中心](https://writing.wisc.edu/handbook/processandstructure/reverseoutlines/) · [乔治梅森大学写作中心](https://writingcenter.gmu.edu/writing-resources/writing-as-process/reverse-outlining) |

## 公开实现带来的启发

- [Humanizer-zh](https://github.com/op7418/Humanizer-zh) 与 [academic-deai-zh](https://github.com/zh4men9/academic-deai-zh) 提醒编辑者照顾中文语气、证据强度和作者原有立场。保留有用的判断，不建立一律删除的禁用词表。
- [codex-cn-paper-skills](https://github.com/Findddx/codex-cn-paper-skills/tree/main/chinese-academic-writing-cn) 将学术段落与来源核查放在一起。本技能在动笔前分清材料角色，完稿后反查引文。
- [MIT Media Lab 的短语匹配工具](https://github.com/mitmedialab/text_analyses_tools) 提供精确与相近短语两类比对的思路。这里独立实现中文字符滑窗和相邻字对检索，保留原稿位置、来源示例和核实动作。未嵌入这些项目的代码或外部模型。

## 不纳入默认方法的做法

没有把网络经验帖中的固定删词清单、标点替换比例、字数门槛、机械同义改写和多次翻译当作可验证的方法。人为添加错误、隐形字符、错误引注或捏造个人经验会破坏稿件。只保留有写作依据、能逐项核对的改动。

需要确认平台结果时，保存原稿、本人笔记、修改历史和实际报告，核对任务对 AI 协助及披露的规定。仅当平台、产品、检测范围、排除项和计分口径可比时比较新旧报告。详见[报告复核](review.md)。
