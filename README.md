# 中文学术写作优化 · Academic Humanizer Pro

一个面向中文论文、实验报告、综述和课程作业的 Codex Skill。给它原稿，可以按作者原意改写。再附上 AIGC 和查重报告，可以核对每处标记、只修改指定范围，并交付新稿与逐处对照。

**当前仅公开展示代码，尚未选定许可证，未授予开源或商用许可。商用请先取得作者书面授权。** [授权说明](#授权说明)

[查看版本和安装包](https://github.com/Arctic2520/academic-humanizer-pro/releases/latest) · [阅读 Skill](SKILL.md) · [报告样例和来源](references/report-formats.md) · [本地与在线检测](references/checks.md)

## 一句话调用

在 Codex 中附上文件，选择「中文学术写作优化」或输入 `$academic-humanizer-pro`。原稿不需要提前检测。示例中的每一行都可以独立使用。

```text
$academic-humanizer-pro 深改这篇实验报告，减少空泛评价，保留实验条件、数据、术语和引文。给我 Word 副本和对照。
$academic-humanizer-pro 两份报告都读，只改 AIGC 红色原句。橙色、查重标记和其他正文保持原样，重叠处先列出。
$academic-humanizer-pro 只检查文内重复和模板化表达，不改稿，不上传。
$academic-humanizer-pro 比较这两份报告，先核实统计口径，再说哪些结果可比。
```

## 从标红到改稿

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

## 安装与离线演示

以下操作面向作者和已获得相应授权的使用者。

1. 从 [Releases](https://github.com/Arctic2520/academic-humanizer-pro/releases/latest) 取 `academic-humanizer-pro.zip`。解压后把整个 `academic-humanizer-pro` 文件夹放入 `$CODEX_HOME/skills`。未指定 `CODEX_HOME` 时，通常为 `~/.codex/skills`，Windows 对应 `%USERPROFILE%\.codex\skills`。确认文件路径为 `skills/academic-humanizer-pro/SKILL.md`，避免多套一层目录。
2. 脚本使用 Python 3.10 或更高版本。纯文本演示只用标准库。处理 Word、PDF 或截图时，在所用的 Python 虚拟环境中从技能目录运行 `python -m pip install -r requirements.txt`。Windows 图像识别另需系统简体中文 OCR。
3. 在 Codex 中新开会话，按上方示例调用。若使用独立 Python 环境，可以在指令中一并给出解释器路径。

安装包只含运行所需文件。要复现实验，请在**仓库源码根目录**运行以下命令，`examples` 和 `tests` 在源码中。

```sh
python -B -X utf8 examples/demo.py
```

演示会新建 `demo-output-…` 目录，输出 `review.html`、`audit.json`、`plan.json`、`revised.txt` 和 `changes.html`，并按字节检查两处选区之外的文本。脚本使用预写的两条虚构改稿，不连接模型、学校系统或付费服务。处理自己的稿件时，由 Codex 或作者逐句提出修改。

<details>
<summary>命令行分步演示</summary>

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
| DOCX、UTF-8 TXT / MD 原稿 | 文风预检、文内重复、与指定资料重合、生成改稿副本 | 表格、公式、域、脚注、混合格式、引文归属和分页 |
| DOCX、HTML / HTM、PDF 报告 | 提取指标、颜色或底纹，定位正文 | 图例、来源栏、复杂样式、跨段与多处命中 |
| ZIP 报告包 | 在内存中读取多份受支持的报告，保留各自来源 | 同一报告的多个版本可能重复，需按文件区分 |
| TXT / MD 报告 | 读取带标签的百分数，支持人工摘句 | 纯文本不保留颜色 |
| 扫描 PDF、PNG、JPEG、WebP | 可选 Windows 本地 OCR，按页列出原始识别行 | 逐字核对标题、分数和正文范围，识别结果不直接写回 |

PDF 默认从前 5 页提取指标，最多从前 150 页读取标色。没有读到指标时不会据此填 0%。本地重复检查只对比当前稿件或指定材料，无法代表学校数据库查重结果。工具不判断作者身份，不承诺检测分数或降幅。请遵循所在学校、期刊或课程对 AI 辅助写作与披露的要求。

## 公开样例与验证

[报告格式笔记](references/report-formats.md) 列出知网、维普、万方、PaperPass、朱雀等公开样例和适用边界，并区分实测格式与仅参考的说明。这里没有收录第三方论文或报告原件。

使用 [PaperPass 公开演示](https://www.paperpass.com/reportdemo/ai.html) 中的同版原稿和两份标红 Word 对照，一次样例验证得到以下结果。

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

可选接口对接第三方 [LLMAPI](https://llmapi.fit/docs/api/check)。使用环境变量 `LLMAPI_CHECK_KEY`，不要在聊天、代码或 Issue 中粘贴密钥。查产品、查已有订单与新送检分开。**新订单询价会上传正文、标题与作者，上传和付费需分别确认。** 本次发布只对下单和计费流程做模拟测试，没有实际付费送检。

## 进一步阅读

- [写作手册](references/editing.md) 讲解不同体裁、章节、作者文风与证据强度。
- [文件处理](references/files.md) 说明原稿格式、手工摘句和 Word 回写边界。
- [报告复核](references/review.md) 说明标红定位、双报告、OCR、修改计划与复测。
- [检测接口](references/checks.md) 说明本地比对、订单查询和授权步骤。

设计调研参考了 [Humanizer-zh](https://github.com/op7418/Humanizer-zh)、[aigc-reduce](https://github.com/xiaofenggan01/aigc-reduce)、[academic-humanizer-zh](https://github.com/zkrun/academic-humanizer-zh)、[ai-check-skills](https://github.com/HoneyMeta/ai-check-skills) 和 [aigc-deslop](https://github.com/wanlizzm/aigc-deslop) 的编辑思路。运行时无需安装这些项目。各项目的授权以各自仓库为准。

## 授权说明

本仓库公开可见，作者暂未选择许可证。除适用法律和 [GitHub 平台条款](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository) 已明确允许的行为外，尚未授权复制、修改、再分发或商业使用。商用请先取得作者书面授权。请勿在公开反馈中附上真实论文、检测报告、订单号或密钥。
