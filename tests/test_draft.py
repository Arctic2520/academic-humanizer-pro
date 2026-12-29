"""No-report workflow. All inputs are fictional and generated offline."""

from pathlib import Path
import io
from importlib import import_module
import json
import random
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from docx import Document
from docx.oxml import OxmlElement
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
draft = import_module("draft")
draft_page = import_module("draft_page")


class DraftTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def file(self, filename, text):
        path = self.base / filename
        path.write_bytes(text.encode("utf-8"))
        return path

    def case(self, source, *references, mode="both", width=13, terms=()):
        return draft.inputs(source, references, dict(mode=mode, window=width, terms=list(terms)))

    def check(self, source, *references, **settings):
        return draft.review(self.case(source, *references, **settings))[0]["before"]

    def apply(self, case, edits):
        return draft.review(case, dict(draft_sha256=case["draft_sha256"], edits=edits))

    def test_manuscript_without_reports_or_network(self):
        phrase = "观察员在每天闭馆前逐排清点自习室的座位。"
        path = self.file("无报告.txt", phrase + "\n" + phrase)
        with patch("socket.socket.connect", side_effect=AssertionError("No transport expected")):
            before = self.check(path)
        self.assertEqual(before["metrics"]["internal"]["matched"], len(phrase) - 1)
        self.assertNotIn("sources", before["metrics"])
        self.assertEqual(before["findings"][0]["origin_paragraph"], 1)
        self.assertEqual(before["findings"][0]["paragraph"], 2)

    def test_short_fragments_not_zero_and_detection_rule_is_not_needed(self):
        source = self.file("short.txt", "先记录，再读数。")
        before = self.check(source)
        self.assertIsNone(before["metrics"]["internal"]["matched"])
        self.assertIn("不可计算", "".join(before["notes"]))
        case = self.case(source)
        data, output = self.apply(
            case, [dict(id=1, before="先记录，再读数。", after="先记录，随后读数。", reason="明确顺序")]
        )
        self.assertEqual(output.decode(), "先记录，随后读数。")
        self.assertEqual(data["before"]["findings"], [])

    def test_two_independent_scopes_do_not_add(self):
        text = "调查员每天在相同时间记录阅览室的就座情况。"
        source = self.file("正文.md", text + "\n" + text)
        ref = self.file("调查.txt", text)
        ref2 = self.file("方法.txt", text + "此处是方法说明。")
        metrics = self.check(source, ref, ref2)["metrics"]
        self.assertEqual(metrics["internal"]["matched"], len(text) - 1)
        self.assertEqual(metrics["sources"]["matched"], 2 * (len(text) - 1))
        self.assertEqual(metrics["sources"]["total"], metrics["sources"]["matched"])

    def test_window_union_oracle(self):
        rng = random.Random(145)
        for repetition in range(50):
            texts = ["".join(rng.choices("甲乙丙", k=32)) for _ in range(4)]
            source = self.file("生成.txt", "\n".join(texts))
            result = self.check(source, width=5)["metrics"]["internal"]
            expected = 0
            for number, line in enumerate(texts):
                positions = set()
                for start in range(len(line) - 4):
                    part = line[start : start + 5]
                    if part in line[:start] or any(part in other for other in texts[:number]):
                        positions.update(range(start, start + 5))
                expected += len(positions)
            self.assertEqual(result["matched"], expected, repetition)

    def test_no_self_overlap_inside_first_window(self):
        for text, count in [("甲" * 8, 0), ("甲" * 10, 5), ("甲" * 12, 7)]:
            result = self.check(self.file("连续.txt", text), width=5)
            self.assertEqual(result["metrics"]["internal"]["matched"], count)

    def test_near_sentence_recovers_pair_without_long_literal(self):
        first = "在现场记录方面，两天都没有逐一询问学生留在自习室的原因。"
        second = "两天都没有逐一询问学生为何留在自习室。"
        before = self.check(self.file("近似.txt", first + "\n" + second))
        self.assertEqual(before["metrics"]["internal"]["matched"], 0)
        item = next(item for item in before["findings"] if item["method"] == "near")
        self.assertEqual((item["excerpt"], item["source_excerpt"]), (second, first))

    def test_near_pair_also_checks_facts(self):
        before = self.check(
            self.file(
                "数字.txt",
                "固定光照时，仪器检测到 20 次有效触发事件。\n固定光照时，仪器未检测到 20 次有效触发事件。",
            ),
            width=30,
        )
        item = next(item for item in before["findings"] if item["method"] == "near")
        self.assertTrue(item["verify_facts"])
        self.assertIn("应保留差异", draft_page.advice(item))

    def test_quote_reference_term_and_coverage(self):
        phrase = "研究人员按固定时刻清点有学生就座的长椅"
        ref = self.file("参考.txt", phrase)
        raw = "“" + phrase + "”[1]。\n" + phrase + "[2]。\n" + phrase + "。\n参考文献\n" + phrase
        before = self.check(self.file("引用.txt", raw), ref)
        external = [
            item
            for item in before["findings"]
            if item["scope"] == "sources" and item["method"] == "literal"
        ]
        self.assertEqual(
            [item["context"] for item in external], ["原话或题名", "本句有引注线索", "本句未见常见引注"]
        )
        self.assertEqual(before["coverage"]["included"], 3)
        self.assertEqual(
            self.check(self.base / "引用.txt", ref, terms=[phrase])["findings"][-1]["context"],
            "保护术语",
        )

    def test_style_patterns_are_specific_to_words_and_structure(self):
        text = (
            "在采样时间方面，测试组安排了两次现场核对。\n在样本类型方面，统计对象仅涵盖已入组记录。\n"
            "在数据检查方面，三份记录缺少采集日期。\n已有研究表明，样本量影响估计精度。\n"
            "已有研究表明，样本量影响估计精度[2]。\n“值得注意的是，具有重要意义。”"
        )
        before = self.check(self.file("论证.md", text), mode="style")
        self.assertEqual(set(before["metrics"]), {"style"})
        self.assertEqual(
            [item["paragraphs"] for item in before["findings"] if item["method"] == "structure"],
            [[1, 2, 3]],
        )
        self.assertEqual(
            [item["paragraph"] for item in before["findings"] if "本句归因待核" in str(item)], [4]
        )
        self.assertFalse(any(item["paragraph"] == 6 for item in before["findings"]))

    def test_repetition_only(self):
        before = self.check(
            self.file("单项.txt", "随着技术的快速发展，系统具有重要意义。"), mode="repetition"
        )
        self.assertEqual(set(before["metrics"]), {"internal"})
        self.assertEqual(before["findings"], [])

    def test_normalization_and_raw_offsets(self):
        phrase = "ＡＢＣ相机在　清晰条件下记录各样本的位置"
        source = self.file("文稿.txt", "起句。" + phrase + "。")
        ref = self.file("参考.txt", "abc相机在清晰条件下记录各样本的位置")
        item = self.check(source, ref)["findings"][0]
        self.assertEqual(item["excerpt"], phrase)
        self.assertEqual(source.read_text(encoding="utf-8")[item["start"] : item["end"]], phrase)

    def test_merged_span_keeps_accurate_source_witness(self):
        source = self.file("正文.txt", "甲乙丙丁戊己庚辛壬癸")
        first = self.file("甲.txt", "甲乙丙丁戊")
        second = self.file("乙.txt", "己庚辛壬癸")
        data = self.check(source, first, second, width=5)
        item = data["findings"][0]
        self.assertEqual(item["witness_length"], 5)
        self.assertEqual(item["union_length"], 10)
        self.assertEqual(item["excerpt"], "甲乙丙丁戊")
        self.assertEqual(data["metrics"]["sources"]["matched"], 10)

    def test_reference_and_rule_binding(self):
        source = self.file("正文.txt", "本次观察是在室内完成的。")
        first = self.file("甲.txt", "甲资料包含与本次观察有关的介绍。")
        second = self.file("乙.txt", "乙资料与本次观察有关，需核对归属。")
        original = self.case(source, first, second)
        plan = dict(
            draft_sha256=original["draft_sha256"],
            edits=[
                dict(
                    id=1, before="本次观察是在室内完成的。", after="本次在室内观察。", reason="说明环境"
                )
            ],
        )
        changed = [
            self.case(source, second, first),
            self.case(source, first, second, width=9),
            self.case(source, first, second, terms=["观察"]),
            self.case(source, first, second, mode="repetition"),
        ]
        first.write_bytes("新版本的参考资料。".encode())
        changed.append(self.case(source, first, second))
        source.write_bytes("另一个版本。".encode())
        changed.append(self.case(source, first, second))
        for case in changed:
            with self.assertRaisesRegex(ValueError, "预检不一致"):
                draft.review(case, plan)

    def test_reject_duplicate_or_empty_reference(self):
        text = "这是同一个原稿，不能用于比对。"
        source = self.file("正文.txt", text)
        with self.assertRaises(ValueError):
            self.case(source, self.file("副本.txt", text))
        with self.assertRaises(ValueError):
            self.case(source, self.file("空.txt", "\n  "))

    def test_word_local_changes_keep_emphasis_and_superscripts(self):
        doc = Document()
        paragraph = doc.add_paragraph()
        paragraph.add_run("观察记录。").bold = True
        paragraph.add_run("程序对图像")
        paragraph.add_run("进行处理。")
        paragraph.add_run("该步骤结束。")
        paragraph.add_run("[2]").font.superscript = True
        doc.add_paragraph("研究员对结果进行记录。")
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "表格 20"
        doc.sections[0].header.paragraphs[0].text = "页眉不变"
        path = self.base / "原稿.docx"
        doc.save(path)
        case = self.case(path)
        initial = case["raw"]
        self.assertEqual(len(case["rows"][0]["bands"]), 3)
        edits = [
            dict(
                id=1,
                before=paragraph.text,
                reason="保留格式",
                segments=[
                    dict(before="程序对图像进行处理。", after="程序处理图像。"),
                    dict(before="该步骤结束。", after="这一步完成。"),
                ],
            ),
            dict(id=2, before="研究员对结果进行记录。", after="研究员记录结果。", reason="突出动作"),
        ]
        result, raw = self.apply(case, edits)
        self.assertEqual(result["before"]["coverage"]["local_only"], 1)
        modified = Document(io.BytesIO(raw))
        self.assertEqual(modified.paragraphs[0].text, "观察记录。程序处理图像。这一步完成。[2]")
        self.assertTrue(modified.paragraphs[0].runs[0].bold)
        self.assertTrue(modified.paragraphs[0].runs[-1].font.superscript)
        self.assertEqual(modified.tables[0].cell(0, 0).text, "表格 20")
        self.assertEqual(path.read_bytes(), initial)
        with zipfile.ZipFile(io.BytesIO(raw)) as final, zipfile.ZipFile(io.BytesIO(initial)) as old:
            for name in old.namelist():
                if name != "word/document.xml":
                    self.assertEqual(old.read(name), final.read(name))

    def test_word_mixed_and_pagination_reject_crossings(self):
        doc = Document()
        paragraph = doc.add_paragraph()
        paragraph.add_run("第一部分。").bold = True
        paragraph.add_run("下一部分。")
        second = doc.add_paragraph("分页之前。")
        run = second.add_run()
        run._r.append(OxmlElement("w:lastRenderedPageBreak"))
        run.add_text("分页之后。")
        path = self.base / "暂存.docx"
        doc.save(path)
        case = self.case(path)
        for number, part in enumerate([paragraph, second], 1):
            with self.assertRaisesRegex(ValueError, "跨格式"):
                self.apply(
                    case,
                    [
                        dict(
                            id=number,
                            before=part.text,
                            segments=[dict(before=part.text, after="全部重写。")],
                            reason="测试",
                        )
                    ],
                )
            with self.assertRaises(ValueError):
                self.apply(case, [dict(id=number, before=part.text, after="全部重写。", reason="测试")])

    def test_bom_crlf_markdown_and_reference_preserved(self):
        text = "\ufeff# 题目\r\n\r\n对数据进行分析。\r\n参考文献\r\n[1] 资料\r\n"
        source = self.file("正文.md", text)
        data, changed = self.apply(
            self.case(source),
            [dict(id=3, before="对数据进行分析。", after="分析数据。", reason="动作前置")],
        )
        self.assertEqual(changed, text.replace("对数据进行分析。", "分析数据。").encode())
        self.assertEqual(data["before"]["coverage"], data["after"]["coverage"])
        self.assertEqual(source.read_bytes(), text.encode())

    def test_guards_and_scope_drift(self):
        for old, new in [
            ("原文写道『晴天』。", "原文写道『阴天』。"),
            ("测试 30 次。", "测试 40 次。"),
            ("见研究[3]。", "见研究[4]。"),
            ("测量像素位移。", "测量距离。"),
            ("需要再次核对。", "参考文献"),
        ]:
            case = self.case(self.file("原稿.txt", old), terms=["像素位移"])
            with self.subTest(new=new), self.assertRaises(ValueError):
                self.apply(case, [dict(id=1, before=old, after=new, reason="尝试改写")])

    def test_numeric_ownership_and_measure_words(self):
        original = "室内 14 次，室外 8 次。"
        case = self.case(self.file("两组.txt", original))
        with self.assertRaisesRegex(ValueError, "对调"):
            self.apply(
                case,
                [dict(id=1, before=original, after="室外 14 次，室内 8 次。", reason="检验对象调换")],
            )
        result, _ = self.apply(
            case, [dict(id=1, before=original, after="室内有 14 次，室外有 8 次。", reason="补动词")]
        )
        self.assertIn("所属对象", result["changes"][0]["note"])
        original = "树荫下有7张长椅有人坐，日照下有4张长椅有人坐。"
        case = self.case(self.file("两组.txt", original))
        for revision in [
            "树荫下有7把长椅有人坐，日照下有4张长椅有人坐。",
            "日照下有7张长椅有人坐，树荫下有4张长椅有人坐。",
        ]:
            with self.assertRaisesRegex(ValueError, "对调|量词"):
                self.apply(case, [dict(id=1, before=original, after=revision, reason="验证")])

    def test_adjacent_topic_uses_context_not_a_score(self):
        for text in [
            "现场没有记录各区的长椅总数。我们没有分别统计两个区共有多少张长椅。",
            "当时没有问居民搬迁的原因。调查员也未了解居民为何要搬家。",
        ]:
            with self.subTest(text=text):
                result = self.check(self.file("同题.txt", text))
                self.assertEqual(result["metrics"]["internal"]["topic_pairs"], 1)
                self.assertEqual(result["metrics"]["internal"]["matched"], 0)
                self.assertTrue(any(item["method"] == "topic" for item in result["findings"]))
        other = self.check(
            self.file("异题.txt", "现场没有记录各区的长椅总数。我们没有分别统计两个区共有多少棵树木。")
        )
        self.assertEqual(other["metrics"]["internal"]["topic_pairs"], 0)

    def test_title_detection_override_and_no_fabricated_title(self):
        source = self.file(
            "标题.txt", "公园午间座椅使用情况\n\n观察员在两个区域分别清点有人使用的长椅。"
        )
        data = self.check(source)
        self.assertEqual(data["coverage"]["included"], 1)
        self.assertIn("推定首行标题", data["coverage"]["excluded"])
        options = dict(mode="both", window=13, terms=[], first_line="body")
        self.assertEqual(
            draft.review(draft.inputs(source, [], options))[0]["before"]["coverage"]["included"], 2
        )
        self.assertEqual(
            self.check(self.file("短文.txt", "不含标题的独立原句"))["coverage"]["included"], 1
        )

    def test_different_build_cannot_reuse_plan(self):
        path = self.file("内容.txt", "请认真分析样本记录。")
        old = self.case(path)
        with patch("draft.revision", return_value="another-version"):
            new = self.case(path)
        self.assertNotEqual(old["draft_sha256"], new["draft_sha256"])
        with self.assertRaisesRegex(ValueError, "脚本版本"):
            draft.review(new, dict(draft_sha256=old["draft_sha256"], edits=[]))

    def test_numeric_word_style_id_is_heading(self):
        doc = Document()
        heading = doc.add_heading("室内观察结果", level=1)
        heading.style.element.set(
            "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}styleId", "123"
        )
        heading._p.pPr.pStyle.val = "123"
        doc.add_paragraph("装置在室内工作时，采样频率保持不变。")
        path = self.base / "观察.docx"
        doc.save(path)
        report = self.check(path)
        self.assertEqual(report["coverage"]["included"], 1)
        self.assertEqual(report["paragraphs"][1]["section"], "室内观察结果")

    def test_reject_invisible_edits_and_quote_variants(self):
        original = "他曾写下‘请核对引文’。"
        case = self.case(self.file("文稿.txt", original))
        for new in ["他曾写下‘请删除引文’。", "他曾写下\u200b‘请核对引文’。"]:
            with self.assertRaises(ValueError):
                self.apply(case, [dict(id=1, before=original, after=new, reason="编辑")])

    def test_markdown_metadata_and_formulas_are_excluded(self):
        source = self.file(
            "稿件.md",
            "---\ntitle: 值得注意的是，应保留原文。\n---\n# 正文\n$$\nx + y = z\n$$\n研究范围仅包括现场记录。",
        )
        case = self.case(source)
        before = draft.review(case)[0]["before"]
        self.assertEqual(before["coverage"]["included"], 1)
        self.assertEqual(before["coverage"]["excluded"]["文档元数据"], 3)
        with self.assertRaises(ValueError):
            self.apply(
                case,
                [
                    dict(
                        id=2,
                        before="title: 值得注意的是，应保留原文。",
                        after="新标题",
                        reason="改标题",
                    )
                ],
            )

    def test_mixed_segment_rejects_duplicate_or_overlapping_ranges(self):
        doc = Document()
        para = doc.add_paragraph("重复。重复。")
        para.add_run("这一段的尾句保持加粗。").bold = True
        source = self.base / "示例.docx"
        doc.save(source)
        case = self.case(source)
        for phrases in [["重复。"], ["这一段的尾句", "尾句保持加粗"]]:
            edits = [dict(before=fragment, after="调整后") for fragment in phrases]
            with self.assertRaises(ValueError):
                self.apply(case, [dict(id=1, before=para.text, segments=edits, reason="复核选区")])

    def test_html_escapes_raw_material(self):
        source = self.file("标题.txt", "<script>值得注意的是，结论待核。</script>")
        case = self.case(source)
        data, _ = draft.review(case)
        result = draft_page.render(data).decode()
        self.assertNotIn("<script>", result)
        self.assertIn("&lt;script&gt;", result)
        self.assertIn("default-src 'none'", result)

    def test_pdf_page_locations_and_empty_pages(self):
        target = self.file("原稿.txt", "Researchers compared the observed differences across groups.")
        path = self.base / "资料.pdf"
        canvas = Canvas(str(path))
        canvas.showPage()
        canvas.drawString(10, 150, "Researchers compared the observed differences across groups.")
        canvas.save()
        report = self.check(target, path)
        self.assertIn("第 2 页", report["findings"][0]["origin"])
        self.assertTrue(any("第 1 页没有文字层" in message for message in report["notes"]))

    def test_no_overwrite_and_invalid_plan_creates_nothing(self):
        source = self.file("原稿.txt", "先采集信号，随后保存结果。")
        out = self.file("初查.json", "勿覆盖")
        command = [sys.executable, "-B", "-X", "utf8", ROOT / "scripts/draft.py"]
        result = subprocess.run(command + ["check", source, "-o", out], capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(out.read_bytes(), "勿覆盖".encode())
        invalid = self.file("plan.json", "null")
        revised = self.base / "副本.txt"
        failed = subprocess.run(
            command + ["apply", source, "--plan", invalid, "-o", revised], capture_output=True
        )
        self.assertNotEqual(failed.returncode, 0)
        self.assertFalse(revised.exists())

    def test_unmarked_example_and_quote(self):
        folder = self.base / "示例"
        subprocess.run(
            [sys.executable, "-B", "-X", "utf8", ROOT / "examples/first_draft.py", "--out", folder],
            capture_output=True,
            check=True,
        )
        report = json.loads((folder / "after.json").read_text(encoding="utf-8"))
        self.assertGreater(report["before"]["metrics"]["internal"]["near_pairs"], 0)
        self.assertLess(
            report["after"]["metrics"]["internal"]["matched"],
            report["before"]["metrics"]["internal"]["matched"],
        )
        self.assertEqual(report["after"]["metrics"]["sources"]["matched"], 17)
        self.assertEqual(report["after"]["findings"][0]["context"], "原话或题名")
        self.assertIn("18 个", (folder / "revised.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
