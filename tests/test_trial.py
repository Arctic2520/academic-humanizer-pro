"""Offline forward cases. All records in these tests are fictional."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import align  # noqa: E402
import draft  # noqa: E402
import manuscript  # noqa: E402
import report_reader  # noqa: E402
import trial  # noqa: E402


class Sample(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.path = Path(base.name)

    def file(self, name, text):
        p = self.path / name
        p.write_text(text, encoding="utf-8")
        return p


class RevisionTest(Sample):
    def test_chapter_scope_and_assumptions(self):
        source = self.file(
            "双期.txt",
            "供水量下降时，户均用水量如何变化？\n\n"
            "摘要　用水量也下降了吗？此处使用水站的模拟数据。\n\n关键词　用水　户数　流量\n\n"
            "一、数据与方法\n\n每期用供水总量除以供水户数，两个时期的比值用变化倍数表示。\n\n"
            "二、分析结果\n\n当年用供水总量除以供水户数，核算结果为2吨，超过给定的比较值。\n\n"
            "三、讨论与结论\n\n综上所述，样本变化的方向一致。因此，仍须先核对两期是否为同一批住户。\n\n"
            "参考文献\n[1] 双期模拟记录。",
        )
        case = draft.inputs(source, [], dict(mode="both", window=13, terms=[]))
        data = draft.review(case)[0]["before"]
        active = {r["id"]: r["section"] for r in data["paragraphs"] if r["included"]}
        self.assertEqual(list(active), [3, 9, 13, 17])
        self.assertEqual(active[9], "一、数据与方法")
        self.assertEqual(active[13], "二、分析结果")
        self.assertEqual(data["coverage"]["excluded"]["文献及后文"], 2)
        self.assertIn(3, [r["paragraph"] for r in data["findings"] if r["scope"] == "style"])
        self.assertIn(13, [r["paragraph"] for r in data["findings"] if r["scope"] == "style"])
        self.assertGreaterEqual(
            len(
                next(r for r in data["findings"] if r["paragraph"] == 17 and r["scope"] == "style")[
                    "signals"
                ]
            ),
            2,
        )
        with self.assertRaises(ValueError):
            draft.review(
                case,
                dict(
                    draft_sha256=case["draft_sha256"],
                    edits=[
                        dict(
                            id=5,
                            before="关键词　用水　户数　流量",
                            after="关键词　用水　流量",
                            reason="尝试误改",
                        )
                    ],
                ),
            )

    def test_real_list_is_not_a_heading(self):
        p = self.file(
            "任务.txt",
            "一、先登记取样位置\n\n二、检查现场测量条件\n\n三、清点试管数量\n\n关键词 在本章有不同的含义。",
        )
        active, _, _ = draft.paragraphs(p.read_bytes(), ".txt", "body")
        self.assertTrue(all(r["included"] for r in active))

    def test_quantity_units_cannot_be_reassigned(self):
        for first, last in [
            ("录入4.7万册次", "录入4.7万册"),
            ("访客22万人次", "访客22万人"),
            ("2.4亿", "2.4万"),
            ("4人次", "4人"),
            ("4册次", "4次"),
            ("为0.85倍", "为0.85"),
        ]:
            with self.subTest(first=first), self.assertRaises(ValueError):
                manuscript.validate(first, last, [])
        manuscript.validate("登记约4.7万册次[1]。", "本期登记约4.7万册次[1]。", [])

    def test_percentage_direction_in_draft_and_marked_edit(self):
        first = "实验室甲组上升1.8%，乙组下降1.8%。"
        last = "实验室甲组上升1.8%，乙组增长1.8%。"
        other = "实验室甲组增加1.8%，乙组减少1.8%。"
        p = self.file("实验.txt", first)
        case = draft.inputs(p, [], dict(mode="both", window=13, terms=[]))
        with self.assertRaisesRegex(ValueError, "方向"):
            draft.review(
                case,
                dict(
                    draft_sha256=case["draft_sha256"],
                    edits=[dict(id=1, before=first, after=last, reason="误改")],
                ),
            )
        report = self.file("AIGC.html", '<p class="red">' + first + "</p>")
        info, *rest = align.make_audit(p, [report])

        def apply(value):
            plan = dict(
                audit_sha256=info["audit_sha256"], edits=[dict(id="M0001", before=first, after=value)]
            )
            return align.revise(info, *rest, plan, {"red"}, [])

        with self.assertRaisesRegex(ValueError, "方向"):
            apply(last)
        self.assertIn(other.encode(), apply(other))

    def test_quotes_are_not_question_prompts(self):
        doc = self.file("访谈.txt", "为何提前离开？\n\n摘要　“为何提前离开？”是访谈员给出的实际问题。")
        before = draft.review(draft.inputs(doc, [], dict(mode="style", window=13, terms=[])))[0][
            "before"
        ]
        self.assertFalse(before["findings"])

    def test_rounding_and_ratio_direction_are_distinct(self):
        p = self.file("分析.txt", "气价总额保留一位小数，按表中总额反推，降幅约为1.6%。")
        case = draft.inputs(p, [], dict(mode="both", window=13, terms=[]))
        findings = draft.review(case)[0]["before"]["findings"]
        self.assertTrue(any("列示精度" in str(x) for x in findings))
        self.assertEqual(manuscript.measures("降幅为1.6个百分点"), ["1.6个百分点"])
        with self.assertRaisesRegex(ValueError, "方向"):
            manuscript.validate("降幅约为1.6%", "增长了约1.6%", [])
        with self.assertRaises(ValueError):
            manuscript.validate("报修28户次", "报修28户", [])
        manuscript.validate("降幅为1.6%", "约下降1.6%", [])
        manuscript.validate("增幅下降1.6个百分点", "增幅回落1.6个百分点", [])


class ReadingTest(Sample):
    def test_two_isgen_panels_not_progress_or_human_percentage(self):
        p = self.file(
            "结果.html",
            "<h1>Isgen</h1><p>抄袭检查器 50% 完全的</p>"
            "<p>抄袭检查器 8% 8% 该文件是在网上找到的。 4 词语与在线来源相符。</p>"
            "<p>人工智能扫描 AI 97% 概率 人工智能生成 概率分解 人类3% AI 97%</p>",
        )
        found = report_reader.read_report(p)
        self.assertEqual(
            [(c["type"], c["percent"]) for c in found["candidates"]], [("similarity", 8), ("aigc", 97)]
        )
        self.assertFalse(found["warnings"])

    def test_no_inference_from_legend_or_segment(self):
        p = self.file(
            "图例.txt", "朱雀AI检测助手 人工特征 疑似AI AI特征 片段1 56.2% 占字符数 600 AIGC值 0.9980"
        )
        self.assertFalse(report_reader.read_report(p)["candidates"])
        p = self.file("图中转录.txt", "朱雀 AI分布图 人工特征：59.8% 疑似AI占比:40.2% AI特征占比:0%")
        got = report_reader.read_report(p)["candidates"]
        self.assertEqual(
            {i["label"]: i["percent"] for i in got},
            {"朱雀·人工特征": 59.8, "朱雀·疑似AI": 40.2, "朱雀·AI特征": 0},
        )
        self.assertTrue(all(i["scope"] == "分项" for i in got))
        self.assertFalse(report_reader.compare(p, p, True)["comparisons"])

    def test_disabled_panel_and_hidden_samples(self):
        p = self.file(
            "结果.html",
            "<p>Isgen 人工智能扫描 50% 完全的</p><p>需要 AI 检测</p>"
            '<div hidden><div>AI率：36%</div></div><span style="display: none">文字复制比:15%</span>'
            '<div aria-hidden="true">AI 89% 概率人工智能生成 概率分解</div>',
        )
        self.assertFalse(report_reader.read_report(p)["candidates"])

    def test_unique_sided_context_is_not_first_match(self):
        phrase = "每次登记的外来访客总数"
        x = "首期台账显示，" + phrase + "不足上期的一半。"
        y = "末期数据表中，" + phrase + "接近比较值的上限。"
        p = self.file("稿.txt", x + "\n" + y)
        marked = y.replace(phrase, '<span style="color:red">' + phrase + "</span>")

        def row(body):
            report = self.file("查重.html", "<p>" + body + "</p>")
            return align.make_audit(p, [report])[0]["marks"][0]

        found = row(marked)
        self.assertEqual((found["target"], found["original"]), (2, phrase))
        self.assertEqual(found["anchor"], "左右文唯一匹配")
        self.assertEqual(row(marked.replace("末期数据表中，", ""))["status"], "多处命中")
        self.assertEqual(
            row(marked.replace("接近比较值的上限。", "<i hidden>接近比较值的上限。</i>"))["status"],
            "多处命中",
        )
        self.assertEqual(
            row(marked.replace("接近比较值的上限。", "另一篇草稿的结尾。"))["status"], "多处命中"
        )

    def test_context_does_not_unlock_short_or_bibliographic_matches(self):
        a = "第一期台账表中，外来访客数为较低水平。"
        b = "在第二期台账中，外来访客数接近比较值。"
        p = self.file("稿.txt", a + "\n" + b + "\n参考文献\n[1] 测试中心. 测试数据采集结果简报。")
        m = self.file(
            "查重.html",
            '<p>在第二期台账中，<span class="red">外来访客数</span>接近比较值。</p>'
            '<p><span class="red">测试数据采集结果简报</span></p>',
        )
        got = align.make_audit(p, [m])[0]["marks"]
        self.assertEqual(got[0]["target"], 2)
        self.assertEqual([r["status"] for r in got], ["短片段待核", "只读"])

    def test_count_bibliography_without_treating_ambiguous_hits_as_editable(self):
        p = self.file(
            "稿.txt",
            "分析年度热力负荷走势。\n参考文献\n[1] 模拟能源中心. 年度热力负荷公报。\n"
            "[2] 模拟能源中心. 试验记录摘编资料汇总。",
        )
        report = self.file(
            "查重.html",
            '<p class="red">模拟能源中心</p><p class="red">年度热力负荷</p>'
            '<p class="red">试验记录摘编资料汇总</p><p class="red">完全缺失</p>',
        )
        a = align.make_audit(p, [report])[0]
        self.assertEqual([m.get("reference_tail", False) for m in a["marks"]],
                         [True, False, True, False])
        self.assertEqual(a["counts"], {"多处命中": 2, "只读": 1, "未匹配": 1})
        self.assertTrue(any("4 处查重标记中，2 处" in w for w in a["warnings"]))
        ai = self.file("AIGC.html", report.read_text(encoding="utf8"))
        self.assertFalse(any("reference_tail" in m for m in align.make_audit(p, [ai])[0]["marks"]))


class TrialTest(Sample):
    def setUp(self):
        super().setUp()
        self.texts = [
            self.file("a.txt", "原稿\n\n甲组记录。"),
            self.file("b.txt", "改稿\n\n甲组完成记录。"),
        ]
        self.m = trial.freeze(self.texts, "正文含题名")
        self.rows = []
        for id_, bins, prob, copy in [
            ("A", ["28%", "12%", "60%"], "37%", "16%"),
            ("B", ["0%", "10%", "90%"], "62%", "5%"),
        ]:
            for service, values in [
                ("甲", dict(zip(trial.BINS, bins))),
                ("乙", {"AI生成概率": prob}),
                ("丙", {"互联网匹配率": copy}),
            ]:
                proof = self.file(service + id_ + ".txt", str(values))
                self.rows.append(
                    dict(
                        id=id_,
                        service=service,
                        scope=self.m["scope"],
                        basis="标准中文版",
                        verified=True,
                        sha256=self.m["texts"][id_]["sha256"],
                        values=values,
                        proof=proof.name,
                    )
                )

    def compare(self, flag=True):
        with patch("socket.socket", side_effect=AssertionError("不能联网")):
            return trial.evaluate(self.m, self.texts, self.rows, self.path, flag)

    def test_change_requires_evidence_and_is_in_points(self):
        self.assertFalse(
            any("change_percentage_points" in r for r in self.compare(False)["comparisons"])
        )
        c = self.compare()
        changes = {p["metric"]: p["change_percentage_points"] for p in c["comparisons"]}
        self.assertEqual(
            changes,
            {
                "AI特征占比": -28,
                "疑似AI占比": -2,
                "人工特征占比": 30,
                "AI生成概率": 25,
                "互联网匹配率": -11,
            },
        )
        self.assertTrue(c["notes"])
        self.assertEqual(c["readings"][0]["proof_sha256"], trial.proof_hash(self.path, "甲A.txt"))

    def test_mismatched_or_unverified_pair_is_not_comparable(self):
        for key, value in [
            ("verified", False),
            ("basis", "另一版本"),
            ("scope", "删掉题名"),
            ("proof", None),
            ("values", {"互联网匹配率": None}),
            ("service", "别家"),
        ]:
            old = self.rows[-1][key]
            self.rows[-1][key] = value
            with self.subTest(k=key):
                self.assertFalse(
                    any(
                        "change_percentage_points" in row
                        for row in self.compare()["comparisons"]
                        if row["metric"] == "互联网匹配率"
                    )
                )
            self.rows[-1][key] = old

    def test_repeats_do_not_replace_first(self):
        self.rows.append(
            dict(
                self.rows[1],
                repeat=True,
                values={"AI生成概率": "24%"},
                proof=self.file("复测.txt", "复测").name,
            )
        )
        res = self.compare()
        self.assertFalse(res["readings"][-1]["repeat_matches_first"])
        self.assertEqual(
            next(
                p["change_percentage_points"] for p in res["comparisons"] if p["metric"] == "AI生成概率"
            ),
            25,
        )
        self.rows[-1]["repeat"] = False
        self.assertNotIn(
            "change_percentage_points",
            next(p for p in self.compare()["comparisons"] if p["metric"] == "AI生成概率"),
        )

    def test_reused_image_warning_and_protection(self):
        self.rows.append(dict(self.rows[0], repeat=True))
        c = self.compare()
        self.assertTrue(c["readings"][-1]["repeat_matches_first"])
        self.assertTrue(any("不能证明独立" in t for t in c["notes"]))
        self.rows[-1]["proof"] = self.rows[3]["proof"]
        with self.assertRaises(ValueError):
            self.compare()

    def test_incomplete_or_contradictory_chart(self):
        for v in ("99%", None):
            self.rows[0]["values"]["疑似AI占比"] = v
            self.assertFalse(
                any(
                    "change_percentage_points" in r
                    for r in self.compare()["comparisons"]
                    if r["service"] == "甲"
                )
            )

    def test_raw_file_or_claimed_version_changes(self):
        self.rows[-1]["sha256"] = self.rows[0]["sha256"]
        with self.assertRaises(ValueError):
            self.compare()
        self.rows[-1]["sha256"] = self.m["texts"]["B"]["sha256"]
        self.texts[0].write_bytes("原稿\r\n\r\n甲组记录。 ".encode())
        with self.assertRaises(ValueError):
            self.compare()

    def test_invalid_values_paths_and_duplicate_keys(self):
        for v in ("~30%", "-4%", "30%-40%", "99", "101%", "0.9", "0%<10%", 0, False, "*"):
            with self.subTest(v=v), self.assertRaises(ValueError):
                trial.parse_percent(v)
        with self.assertRaises(ValueError):
            trial.read_json(self.file("duplicate.json", '{"x": 3, "x": 4}'))
        for name in ("../b.txt", "abc.exe", "C:\\\\report.pdf"):
            with self.assertRaises(ValueError):
                trial.proof_hash(self.path, name)
        with self.assertRaises(ValueError):
            trial.freeze(self.texts[:1] * 2, "正文")

    def test_unknown_metric_and_altered_image_are_rejected(self):
        self.rows[1]["proof_sha256"] = "x"
        with self.assertRaises(ValueError):
            self.compare()
        self.rows[1].pop("proof_sha256")
        self.rows[1]["values"] = {"检测中": "40%"}
        with self.assertRaises(ValueError):
            self.compare()

    def test_mixed_bins_and_vendor_labels(self):
        self.rows[3]["values"] = dict(zip(trial.BINS, ["0%", "46%", "54%"]))
        self.assertTrue(any("疑似 AI 占比上升" in n for n in self.compare()["notes"]))
        for i, name in ((1, "腾讯朱雀"), (0, "Isgen")):
            with self.subTest(service=name), self.assertRaises(ValueError):
                old = self.rows[i]["service"]
                self.rows[i]["service"] = name
                try:
                    self.compare()
                finally:
                    self.rows[i]["service"] = old

    def test_preserve_chronology_when_manifest_is_reserialized(self):
        self.m["texts"] = dict(reversed(list(self.m["texts"].items())))
        self.assertTrue(all(p["before"] == "A" for p in self.compare()["comparisons"]))
        self.rows[0]["repeat"] = True
        self.assertTrue(any("仅有复测" in n for n in self.compare()["notes"]))


if __name__ == "__main__":
    unittest.main()
