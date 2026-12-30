# 中文学术写作优化 · Academic Humanizer Pro

一个面向中文论文、实验报告、综述和课程作业的 Codex Skill。**从笔记写初稿，或直接修改未检测的稿件。** 默认检查模板化论述、文内重复和来源归属，改后按相同范围复核。需要时也能读取 AIGC 或查重报告。

**当前仅公开展示代码，尚未选定许可证，未授予开源或商用许可。商用请先取得作者书面授权。** [授权说明](#授权说明)

[查看版本和安装包](https://github.com/Arctic2520/academic-humanizer-pro/releases/latest) · [从材料开始写](references/drafting.md) · [无报告自查](references/preflight.md) · [调研与依据](references/research.md) · [阅读 Skill](SKILL.md)

## 一句话调用

在 Codex 中附上文件，选择「中文学术写作优化」或输入 `$academic-humanizer-pro`。原稿不需要提前检测。示例中的每一行都可以独立使用。

```text
$academic-humanizer-pro 根据实测记录和提纲写方法与讨论。没有测过的项目不要补写。写完检查重复和归因。
$academic-humanizer-pro 深改这篇实验报告，减少空泛评价，保留实验条件、数据、术语和引文。给我 Word 副本和对照。
$academic-humanizer-pro A 是初稿，B 和 C 是参考文献。直接改全文，检查重复观点和贴近原文的表述，保留出处并复核。
$academic-humanizer-pro 两份报告都读，只改 AIGC 红色原句。橙色、查重标记和其他正文保持原样，重叠处先列出。
$academic-humanizer-pro 只检查文内重复和模板化表达，不改稿，不上传。
$academic-humanizer-pro 比较这两份报告，先核实统计口径，再说哪些结果可比。
$academic-humanizer-pro 将三版稿件和检测截图逐一核对，分开比较 AI 特征、疑似档、整篇概率和网络匹配，保留反向结果。
$academic-humanizer-pro 先找出这篇未检测的论文里最值得保留的推导。核算关键结论，改掉空话和重复论点，检查改完开头后结尾还能否接上。给我新稿和对照，不上传。
```

## 没有报告，默认怎么做

| 你提供什么 | Skill 会做什么 |
| --- | --- |
| 题目、提纲或实验笔记 | 先分清实际记录、参考资料和待验证判断，再写材料能支持的正文。 |
| 一篇未检测的中文稿件 | 通读各段的新信息，查找重复论点、空泛评价、写法雷同的段落、连续重合和用词相近的句子，按原意改稿。 |
| 初稿和指定资料 | 另查来源重合和引注线索，按问题组织不同研究，保留必要引语。可比对文本型 PDF。 |
| 本人旧作 | 仅参考同类章节的叙述习惯。除非明确要求，不把样文当查重资料。 |

**例子**　初稿在方法和结果两段重复了“记录员每天闭馆前清点各排仍在使用的座位”。修改后，方法段说明怎样清点，结果段直接写“周一闭馆前仍有 18 个座位在使用，周二为 12 个。”讨论段再说明座位数无法回答哪些问题。

下表来自[虚构初稿](examples/初稿.md)与[虚构摘录](examples/资料.md)。没有使用任何标红报告。

| 同一方法的本地检查 | 改前 | 改后 |
| --- | ---: | ---: |
| 纳入正文的规范化字符 | 278 | 200 |
| 文内后出现的连续重合字数 | 19 | 0 |
| 与给定资料连续重合的字数 | 57 | 17 |
| 另列的文内近似句候选 | 1 | 0 |

保留的 17 字是逐字引语“离馆时间只取当日最后一次刷卡的时点”，文中保留对应引注。示例用预写修改计划，结果只说明这份材料的文本变化。**不能换算成平台 AI 率或数据库查重率。**

还有一种重复藏在意思里。例如“现场没有记录各区的长椅总数”和“我们没有分别统计两个区共有多少张长椅”用词不同，却都在说缺少分母。脚本会把部分同题邻句放在一起供核对。若一句说明计数过程、另一句解释为什么不能比较使用率，两句都值得保留。

![未送检的自习室观察初稿修改对照，含本地统计与核对说明](examples/draft-preview.png)

## 一篇自拟中文短论文的实测

2026 年 12 月 29 日，用 [腾讯朱雀](https://matrix.tencent.com/ai-detect/) 和 [Isgen](https://isgen.ai/plagiarism-checker) 的免费网页测试。三稿均由 AI 撰写，含同一题名、八个正文段落与两条文献。A 和 B 在查看结果前固定。C 看过 A、B 结果后再改，用来检查修改的得失，不属于独立验证。

| 页面指标 | A 初稿 | B 优化稿 | C 探索性复改 |
| --- | ---: | ---: | ---: |
| 送检字符数 | 1,359 | 1,332 | 1,342 |
| 朱雀 · AI 特征占比 | 13.39% | 0% | 0% |
| 朱雀 · 疑似 AI 占比 | 40.84% | 39.11% | 60.43% |
| 朱雀 · 人工特征占比 | 45.77% | 60.89% | 39.57% |
| Isgen · 整篇 AI 生成概率 | 79% | 100% | 100% |
| Isgen · 互联网匹配率 | 13% | 4% | 2% |

**两种 AI 指标方向相反。** B 的朱雀 AI 特征占比降低 13.39 个百分点，Isgen 的整篇概率上升 21 个百分点。C 的疑似档比 B 上升 21.32 个百分点。C 的网络匹配只看到参考文献中的三处标记，应保留完整出处。不能从这些标记倒算分数，也不能把网页匹配率当作学校数据库的查重率。末尾重测 A，显示值一致，可能有缓存。单篇结果不证明某一改法有效，也不代表平台能鉴定作者。

据此，日常改稿会提前检查标题与摘要是否重复发问、方法与结果是否重复推导、举例是否推进论证，以及个体和汇总数据能否相互推断。实测另按[多稿对照指南](references/trials.md)锁定文本、核实结果、保留反向变化。`scripts/trial.py` 只整理已有读数，不代替检测服务。仓库不含送检原文和检测截图。

## 八个专业再测，改后也会升高

2026 年 12 月 30 日，用八篇自拟中文研究短文比较免费网页。均由 AI 写作和编辑，没有人工对照。每篇先固定原稿与对应候选，再测同一范围的全文。两家网站提供不同的指标，不能合并。数值是后稿减前稿，单位为百分点。

| 比较 | [CheckAIGC](https://www.checkaigc.net/freecheck/) 综合 AI 疑似率 | [AI率网](https://www.ailv.run/) 基础 AI 率 |
| --- | --- | --- |
| 六篇，按上一版提示逐段改写 | 4 降、2 升，中位数 −4 | 5 降、1 升，中位数 −4.1 |
| 其中两篇，在见到这两篇的分数前另拟局部修订稿，仍与初稿比 | 1 平、1 升 | 2 降 |
| 另写两篇，用同一份证据复算结论 | −12、−27 | −3.3、−3.9 |

**局部改动也可能反升。** 首轮一篇在两家都升高，另一篇在两家方向相反。另用三篇已看过分数的稿件尝试复算，综合疑似率一降两升。这些探索和上表的新题材分开。腾讯朱雀首批两对的 AI 特征占比分别为 38.21% → 0% 和 0% → 0%，第二对变化发生在疑似档。两篇新稿不足以预测其他论文的结果。

[赛易查的风格自检](https://www.sci-ei.com/tools-aicheck.html)是另一个观察角度。前六篇四降两平，差值中位数为 −5 分，新题两篇各降 5 和 16 分。该值为百分制提示。另用[内部重复率预检](https://www.sci-ei.com/tools-plag.html)看到一项反例，一篇稿件三个 AI 指标都下降，内部重复率却从 0.0% 升到 7.7%。相似句中，两个对象的金额对调了。应保留两组事实，改为直接比较。短文低于该入口建议的 1000 字，内部重复仅供自查，无法估计学校查重率。

旧样稿在 [Isgen](https://isgen.ai/zh-CN) 复核仍是 79% → 100%。该值是网站对整篇的判定，多处变化同时发生，无法锁定某句话。遇到升级提示、旧回执、检测失败或同一结果编号，先查清状态。不能把弹窗后方的历史分数记到新稿。

因此 2.3 会在动笔前检查**论证有什么可以独立核对的地方**。例如比较两种分摊办法时，先核对分配前后总额，再解释各对象分摊额为何改变。文学分析回到原文，核对叙述者、时间和语词的作用。已经说明白的句子可以留下。改完再核对结尾的指代、分母、单位和引文。详见[从材料到论证](references/drafting.md)。

多篇验证可用 [`scripts/cohort.py`](scripts/cohort.py) 核对原件、区分探索与新样本，按同一平台、指标、版本对和设置列出每篇变化与缺失项。[使用说明](references/trials.md#四不同专业的成对汇总)包含离线命令。仓库只展示汇总，不发布实测原稿和凭据。

## 已有报告时的可选处理

全文修改仍会通读未标记处。只要求修改标红时才将写回限制在对应选区。详见[报告样例与来源](references/report-formats.md)。

<details>
<summary>展开查看双报告定位示例</summary>

1. **读图例与指标。** 区分 AIGC、查重、全文、章节和分项。只有总分时只解释总分，不猜测原稿哪一段被标红。
2. **找回原句。** 对照原稿和报告，显示文件、页码或段号、上下文及定位状态。可按检测类别、颜色和定位状态组合筛选。
3. **逐处判断。** AIGC 标记重点看论据、指代与信息顺序。查重标记先查来源与引文归属。必要的定义、引用和准确的表述可以保留。
4. **写入副本。** 按已核对的选区编号修改。重新检查原稿和报告的版本、选区、数值、引语及指定术语，回读正文并生成修改对照。未定位或受保护的部分单列。

下面的两份演示报告完全虚构。5 条标记中有 4 条能唯一定位，1 条来自旧稿。筛选「AIGC + 红 + 唯一定位」后只剩两处。

![虚构双报告筛选示例，显示两处 AIGC 红色原句](examples/preview.png)

| 修改前 | 修改后 | 核对内容 |
| --- | --- | --- |
| 在实验方法方面，研究人员首先对触发信号进行采集，随后对相机输出信号进行记录。 | 研究人员先采集触发信号，随后记录相机输出信号。 | 保留对象与先后顺序 |
| 值得注意的是，在 20 次测试中，装置有 2 次未能启动。 | 20 次测试中，装置有 2 次未能启动。 | 总次数、失败次数及否定不变，后文仍保留原因未明的限定 |

</details>

## 安装与离线演示

以下操作面向作者和已获得相应授权的使用者。

1. 从 [Releases](https://github.com/Arctic2520/academic-humanizer-pro/releases/latest) 取 `academic-humanizer-pro.zip`。解压后把整个 `academic-humanizer-pro` 文件夹放入 `$CODEX_HOME/skills`。未指定 `CODEX_HOME` 时，通常为 `~/.codex/skills`，Windows 对应 `%USERPROFILE%\.codex\skills`。确认文件路径为 `skills/academic-humanizer-pro/SKILL.md`，避免多套一层目录。
2. 脚本使用 Python 3.10 或更高版本。纯文本演示只用标准库。处理 Word、PDF 或截图时，在所用的 Python 虚拟环境中从技能目录运行 `python -m pip install -r requirements.txt`。Windows 图像识别另需系统简体中文 OCR。
3. 在 Codex 中新开会话，按上方示例调用。若使用独立 Python 环境，可以在指令中一并给出解释器路径。

安装包只含运行所需文件。要复现实验，请在**仓库源码根目录**运行以下命令，`examples` 和 `tests` 在源码中。

```sh
python -B -X utf8 examples/first_draft.py
python -B -X utf8 examples/demo.py
```

第一条演示无报告改稿，打开新建的 `demo-output-…/review.html` 阅读四个视图，`revised.md` 是成稿。第二条演示双报告标红修改，另建独立目录，输出定位页和修改对照。两项演示均使用预写的虚构修改，不连接模型、学校系统或付费服务。真实改稿由 Codex 或作者阅读上下文后撰写。

只查自己的原稿可按下方执行，输入和输出请使用实际路径。无文献时不用 `--source`，有多份比对资料时重复该参数。写回格式与 Word 局部修改见[无报告流程](references/preflight.md)。

```sh
python -B -X utf8 scripts/draft.py check 原稿.docx -o 初查.json --html 初查.html
python -B -X utf8 scripts/draft.py check 原稿.docx --source 文献.pdf -o 资料比对.json --html 资料比对.html
```

<details>
<summary>按标红修改的命令行分步演示</summary>

在新目录或未生成同名文件时运行。`map` 负责定位，`apply` 只接受已复核的修改计划。运行上方演示可查看计划示例。

```sh
python -B -X utf8 scripts/align.py map examples/manuscript.txt examples/AIGC演示.html examples/查重演示.html -o audit.json --html review.html
```

按 [修改计划格式](references/review.md) 生成 `plan.json`，原稿、报告和顺序应与定位时一致。下面的命令只接受 AIGC 红色选区。

```sh
python -B -X utf8 scripts/align.py apply examples/manuscript.txt examples/AIGC演示.html examples/查重演示.html --plan plan.json --only-kind aigc -o revised.txt --html changes.html
```

处理真实稿件时请将输入、清单和输出放在仓库之外。HTML 和 JSON 可能含有完整原句。

若 Word 报告的文件名只有 A、B，正文也没有报告类型，可在核实两份报告的图例后按顺序声明。第一份为 AIGC、第二份为查重时，给定位和写回两条命令都加上 `--report-kind 1=aigc --report-kind 2=similarity`。与内容冲突时程序会停止。详见[无类型标签的报告](references/review.md)。

</details>

## 支持范围

| 材料 | 可以做什么 | 需要人工核对的部分 |
| --- | --- | --- |
| DOCX、UTF-8 TXT / MD 原稿 | 文风预检、连续及相近句比对、按段或 Word 局部修改、自动回读副本 | 表格、公式、域、脚注、跨格式文字、引文归属和分页 |
| DOCX、TXT / MD、文字 PDF 资料 | 按指定材料列出原句和来源段落或页码 | PDF 文字层、分栏和排版，所引观点与原文是否吻合 |
| DOCX、HTML / HTM、PDF 报告 | 提取指标、颜色或底纹，定位正文 | 图例、来源栏、复杂样式、跨段与多处命中 |
| ZIP 报告包 | 在内存中读取多份受支持的报告，保留各自来源 | 同一报告的多个版本可能重复，需按文件区分 |
| TXT / MD 报告 | 读取带标签的百分数，支持人工摘句 | 纯文本不保留颜色 |
| 扫描 PDF、PNG、JPEG、WebP | 可选 Windows 本地 OCR，按页列出原始识别行 | 逐字核对标题、分数和正文范围，识别结果不直接写回 |

检测报告 PDF 默认从前 5 页提取指标，最多从前 150 页读取标色。没有读到指标时不会据此填 0%。本地重复检查只对比当前稿件或指定材料，无法代表学校数据库查重结果。近似句检索看字面相近程度，语义重复和事实差异仍需通读复核。工具不判断作者身份，不承诺检测分数或降幅。请遵循所在学校、期刊或课程对 AI 辅助写作与披露的要求。

## 公开样例与验证

[报告格式笔记](references/report-formats.md) 列出知网、维普、万方、PaperPass、朱雀等公开样例和适用边界，并区分实测格式与仅参考的说明。这里没有收录第三方论文或报告原件。

单独读取 [PaperPass 公开演示](https://www.paperpass.com/reportdemo/ai.html) 包内的原始 Word，不传入任何报告。一次本地检查纳入 103 段，其中 52 段有混合格式、校对或分页标记，只允许在同一格式的连续区间内局部调整。对照原稿核实了列出的文本位置。

另外使用同版原稿和两份标红 Word，验证报告分支。

| Word 样例 | 连续标色区间 |
| --- | ---: |
| AIGC | 33 |
| 查重 | 119 |
| 合计 | 152 |

其中 126 处可唯一定位并复核，26 处只读。这里按 Word 连续颜色区间计数，不能换算成平台片段数、准确率或 AI 率。PDF 换行、版本差异和图像识别会影响定位。

可在独立环境中运行离线回归测试。测试使用虚构文档和模拟网络返回，不提交订单。

```sh
python -m pip install -r requirements-dev.txt
python -B -X utf8 -m unittest discover -s tests -v
```

## 数据与在线服务

默认不向额外检测服务发送稿件。脚本本地处理文件，使用 Codex 聊天时仍需遵循所选客户端和模型服务的数据政策。未公开研究、个人信息和敏感附件请先核实处理权限。

可选接口对接第三方 [LLMAPI](https://llmapi.fit/docs/api/check)。使用环境变量 `LLMAPI_CHECK_KEY`，不要在聊天、代码或 Issue 中粘贴密钥。查产品、查已有订单与新送检分开。**新订单询价会上传正文、标题与作者，上传和付费需分别确认。** 下单和计费流程只做模拟测试。上方实测使用免费网页，没有调用付费接口。

## 进一步阅读

- [初稿写作](references/drafting.md) 讲解怎样从笔记、提纲和多份文献组织论证。
- [调研与依据](references/research.md) 区分研究证据、写作中心建议、检测平台说明与项目实现。
- [写作手册](references/editing.md) 讲解不同体裁、章节、作者文风与证据强度。
- [文件处理](references/files.md) 说明原稿格式、手工摘句和 Word 回写边界。
- [报告复核](references/review.md) 说明标红定位、双报告、OCR、修改计划与复测。
- [多稿实测](references/trials.md) 说明如何绑定版本和凭据，分别计算百分比和百分制读数的变化。
- [检测接口](references/checks.md) 说明本地比对、订单查询和授权步骤。

设计调研参考了 [Humanizer-zh](https://github.com/op7418/Humanizer-zh)、[aigc-reduce](https://github.com/xiaofenggan01/aigc-reduce)、[academic-humanizer-zh](https://github.com/zkrun/academic-humanizer-zh)、[ai-check-skills](https://github.com/HoneyMeta/ai-check-skills) 和 [aigc-deslop](https://github.com/wanlizzm/aigc-deslop) 的编辑思路。运行时无需安装这些项目。各项目的授权以各自仓库为准。

## 授权说明

本仓库公开可见，作者暂未选择许可证。除适用法律和 [GitHub 平台条款](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository) 已明确允许的行为外，尚未授权复制、修改、再分发或商业使用。商用请先取得作者书面授权。请勿在公开反馈中附上真实论文、检测报告、订单号或密钥。
