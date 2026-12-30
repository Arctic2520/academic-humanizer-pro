"""All fixtures are invented. No network access or real evidence is needed."""

from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import cohort  # noqa: E402
import draft  # noqa: E402
import draft_page  # noqa: E402
import draft_match  # noqa: E402
import manuscript  # noqa: E402
import report_reader  # noqa: E402
import trial  # noqa: E402


class Sandbox(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)

    def write(self, name, contents):
        p = self.root / name
        p.write_bytes(contents.encode())
        return p

    def document(self, text):
        return draft.inputs(
            self.write("样稿.txt", text), [], dict(mode="both", window=13, terms=[])
        )


class Editing(Sandbox):
    def test_amounts_exchanged_between_two_groups(self):
        first = "甲班共有125人，乙班共有250人。"
        second = "甲班共有250人，乙班共有125人。"
        obj = draft.review(self.document(first + "\n\n" + second))[0]
        finding = next(
            f for f in obj["before"]["findings"] if f.get("method") == "near"
        )
        self.assertTrue(finding["reordered_values"])
        self.assertTrue(finding["verify_facts"])
        self.assertIn("条件、对象、数值", draft_page.render(obj).decode())
        self.assertFalse(draft_match.reordered_values("甲[1]乙[2]。", "甲[2]乙[1]。"))
        self.assertFalse(draft_match.reordered_values(first, first))
        self.assertFalse(
            draft_match.reordered_values(first, second.replace("250", "251"))
        )
        self.assertTrue(draft_match.reordered_values("甲1.5%，乙2%", "甲２%，乙1.5％"))

    def test_match_cutting_through_quantities(self):
        stem = "本年度按月汇总得到的可用记录合计"
        obj = draft.review(self.document(stem + "138条。\n\n" + stem + "120条。"))[0]
        item = next(
            f for f in obj["before"]["findings"] if f.get("method") == "literal"
        )
        self.assertTrue(item["partial_number"])
        self.assertIn("完整数值", draft_page.render(obj).decode())
        self.assertTrue(draft_match.cut_value("原始值为7.125毫米", 0, 5))
        self.assertFalse(draft_match.cut_value("原始值为7.125毫米", 0, 9))
        obj = draft.review(self.document(stem + "138条。\n\n" + stem + "1项。"))[0]
        item = next(
            f for f in obj["before"]["findings"] if f.get("method") == "literal"
        )
        self.assertTrue(item["partial_number"])

    def test_specialized_headers_with_academic_structure(self):
        base = "题目示例\n\n摘要　给出三项不同的观察条件，以下数据均为示例。\n\n关键词　样本　距离　范围\n\n"
        rows = "\n\n".join(
            f"{n}、{heading}\n\n该段说明在什么位置记录现场信息，接着核对各处的观察条件是否一致。"
            for n, heading in zip("一二三", ("甲区入口", "乙区出口", "丙区连接处"))
        )
        active = lambda s: [r for r in self.document(s)["rows"] if r["included"]]  # noqa: E731
        self.assertEqual(len(active(base + rows)), 4)
        self.assertEqual(len(active(rows)), 6)
        self.assertEqual(len(active(base + rows.replace("三、", "五、"))), 7)
        self.assertEqual(active(base + rows)[-1]["section"], "三、丙区连接处")

    def test_table_reference_and_quantity_are_different(self):
        manuscript.validate("每份记录代表10户。", "每份记录对应10户。", [])
        for a, b in [
            ("见表10。", "见第10处。"),
            ("有10单", "有10件"),
            ("机组容量40万千瓦", "机组容量40万千瓦时"),
            ("频率为5赫兹", "频率为5"),
        ]:
            with self.subTest(a=a), self.assertRaises(ValueError):
                manuscript.validate(a, b, [])

    def test_callback_and_kept_paragraph_are_cross_checked(self):
        first = "例如，甲和乙都在这一周独立登记了相同的事件。"
        last = "回到开头的例子，不能将这两条记录当作两个独立事件。"
        c = self.document(first + "\n\n" + last)
        self.assertTrue(
            any(
                "再次举例" in s
                for f in draft.review(c)[0]["before"]["findings"]
                for s in f.get("signals", [])
            )
        )
        edit = dict(
            id=1,
            before=first,
            after="同一事件可能被不同的记录员分别登记。",
            reason="统一叙述对象",
        )
        obj, _ = draft.review(c, dict(draft_sha256=c["draft_sha256"], edits=[edit]))
        self.assertEqual(obj["edit_scope"]["retained"], [3])
        self.assertTrue(
            any(
                "回指待核" in s
                for f in obj["after"]["findings"]
                for s in f.get("signals", [])
            )
        )
        self.assertIn("第 3 段回指前文", draft_page.render(obj).decode())

    def test_no_cue_from_direct_quote(self):
        obj = draft.review(
            self.document("引文如下。“回到开头的例子，期末存量与新增占比不相同。”")
        )[0]
        self.assertEqual(obj["before"]["metrics"]["style"]["paragraphs"], 0)

    def test_one_per_concept_even_with_repeated_terms(self):
        obj = draft.review(
            self.document(
                "期末净增量占比如何计算，还要看分母。\n\n本节中期末存量和增量的占比均按表中数据复算。"
            )
        )[0]
        clues = [
            s
            for f in obj["before"]["findings"]
            for s in f.get("signals", [])
            if "分母核对" in s
        ]
        self.assertEqual(len(clues), 1)
        self.assertIn("第 3 段", clues[0])

    def test_every_paragraph_rewritten_advisory(self):
        lines = ["甲处完成登记。", "乙处完成核验。", "丙处完成汇总。"]
        job = self.document("\n".join(lines))
        edits = [
            dict(id=i, before=t, after=t.replace("完成", "已完成"), reason="核对措辞")
            for i, t in enumerate(lines, 1)
        ]
        obj, _ = draft.review(job, dict(draft_sha256=job["draft_sha256"], edits=edits))
        self.assertEqual(obj["edit_scope"]["retained"], [])
        self.assertIn("全部纳入", obj["edit_scope"]["reminders"][0])


class Panels(Sandbox):
    def test_paywall_or_failure_does_not_reuse_previous_result(self):
        for text in [
            "isgen 人工智能扫描 AI100%概率 人工智能生成 概率分解 解锁高级人工智能检测",
            "开始AI检测 内容检测结果 2040/12/31 10:22:44 人工 AI率：23% AI检测未完成",
        ]:
            self.assertFalse(list(report_reader.candidates(text.encode(), "x.txt")))

    def test_isgen_blocked_panel_warns_and_skips_both_old_metrics(self):
        previous = ("Isgen 抄袭检查器 14% 该文件是在网上找到的。2 词语与在线来源相符。"
                    "人工智能扫描 AI90%概率人工智能生成概率分解")
        for notice in ("您的免费扫描次数已用完", "您的免费扫描 次数已用完。",
                       "免费扫描次数已用完", "选择使用抄袭检测器的方案",
                       "解锁高级人工智能检测", "您的套餐不包含高级 AI 检测器"):
            with self.subTest(notice=notice):
                item = self.write("受限.html", f"<p>{previous}</p><div role='dialog'>{notice}</div>")
                result = report_reader.read_report(item)
                self.assertEqual(result["candidates"], [])
                self.assertTrue(any("受限.html" in w and "受限" in w and "Isgen" in w
                                    for w in result["warnings"]))
                self.assertFalse(list(report_reader.candidates(item.read_bytes(), item.name)))

    def test_gate_in_second_page_does_not_suppress_separate_zip_member(self):
        old = "Isgen 抄袭检查器 47% 该文件是在网上找到的。3 词语与在线来源相符。"
        notice = "您的免费扫描次数已用完。"
        with patch.object(report_reader, "pages", return_value=iter([(1, old), (2, notice)])):
            self.assertFalse(list(report_reader.candidates(b"", "多页.pdf")))
        valid = ("Isgen 抄袭检查器 0% 该文件是在网上找到的。0 词语与在线来源相符。"
                 "未发现抄袭。你的内容100%原创。")
        path = self.root / "两次尝试.zip"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("受限.txt", old + notice)
            z.writestr("有效.html", valid + "<span hidden>" + notice + "</span>")
        result = report_reader.read_report(path)
        self.assertEqual([(r["file"], r["display"]) for r in result["candidates"]], [("有效.html", "0%")])
        self.assertTrue(any("受限.txt" in w for w in result["warnings"]))

    def test_no_web_delta_after_exhaustion_or_failure(self):
        text = "Isgen 抄袭检查器 9% 该文件是在网上找到的。2 词语与在线来源相符。"
        initial = self.write("原稿.txt", text)
        after = self.write("改稿.txt", text.replace("9%", "1%") + "您的免费扫描次数已用完")
        pairs = report_reader.compare(initial, after, same_basis=True)["comparisons"]
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0]["after"], [])
        self.assertIn("缺项", pairs[0]["status"])
        self.assertNotIn("change_percentage_points", pairs[0])
        failed = self.write("失败.txt", "开始AI检测 内容检测结果 2040/1/1 00:00:00 AI率：7% AI检测失败")
        result = report_reader.read_report(failed)
        self.assertFalse(result["candidates"])
        self.assertTrue(any("AI率网" in w and "失败" in w for w in result["warnings"]))

    def test_reversed_readout_is_not_confidence(self):
        text = "检测结果\nFD-AIGC-20401231-ABCD1234\n复制结论 打印 下载 PDF 报告 46% AI 疑似率 存疑 综合分析 置信度91% 疑似 AI 生成 21% 疑似混合润色 18% 未见明显 AI 特征 61%"
        items = list(report_reader.candidates(text.encode(), "x.txt"))
        self.assertEqual(
            [(r["label"], r["percent"], r["result_ref"]) for r in items],
            [("CheckAIGC·AI疑似率", 46, "FD-AIGC-20401231-ABCD1234")],
        )
        for bad in [
            "示例报告" + text,
            text.replace("检测结果", ""),
            text.replace("46%", "46%~80%"),
        ]:
            self.assertFalse(list(report_reader.candidates(bad.encode(), "x.txt")))

    def test_dated_panel_refuses_stale_result(self):
        label = "开始AI检测 内容检测结果\n2040/12/31 09:10:11 人工 AI率："
        first = self.write("前.txt", label + "5.1%")
        second = self.write("后.txt", label + "0.0%")
        old = report_reader.compare(first, second, True)["comparisons"][0]
        self.assertNotIn("change_percentage_points", old)
        second = self.write("后.txt", label.replace("10:11", "14:50") + "0.0%")
        fresh = report_reader.compare(first, second, True)["comparisons"][0]
        self.assertEqual(fresh["change_percentage_points"], -5.1)

    def test_incomplete_and_progress_not_results(self):
        for txt in [
            "示例报告 AI率：36%",
            "检测未完成 AI率：0%",
            "检测进度 AI疑似率 84%",
            "置信度 99%",
        ]:
            self.assertFalse(list(report_reader.candidates(txt.encode(), "x.txt")))


class MultiPaper(Sandbox):
    def setUp(self):
        super().setUp()
        self.plan = []
        for paper in ["甲", "乙", "丙", "丁"]:
            files = [
                self.write(paper + v + ".txt", paper + "组的稿件" + v + "。").name
                for v in "AD"
            ]
            self.plan.append(
                dict(
                    paper=paper,
                    phase="独立验证" if paper == "丁" else "首轮",
                    scope="全文",
                    files=files,
                    versions="AD",
                )
            )
        self.stamp = cohort.freeze(self.plan, self.root)
        self.rows = []
        for p, values in zip("甲乙丁", [["50%", "39%"], ["50%", "53%"], ["0%", "0%"]]):
            for k, v in zip("AD", values):
                f = self.write(f"{p}{k}证据.txt", p + k + " 模拟显示" + v)
                self.rows.append(
                    dict(
                        paper=p,
                        id=k,
                        service="AI率网",
                        scope="全文",
                        basis="中文普通",
                        sha256=self.stamp["papers"][p]["texts"][k]["sha256"],
                        verified=True,
                        proof=f.name,
                        proof_sha256=trial.proof_hash(self.root, f.name),
                        result_ref=p + k,
                        values={"AI率": v},
                    )
                )

    def run_case(self, ok=True):
        return cohort.evaluate(self.stamp, self.root, self.rows, self.root, ok)

    def test_phase_missing_and_median(self):
        stats = {s["phase"]: s for s in self.run_case()["summaries"]}
        x = stats["首轮"]
        self.assertEqual((x["n"], x["eligible"], x["missing"]), (2, 3, ["丙"]))
        self.assertEqual(
            (x["down"], x["up"], x["median_percentage_points"]), (1, 1, -4)
        )
        self.assertEqual(x["after"], "D")
        self.assertEqual(stats["独立验证"]["tied"], 1)
        self.assertEqual(self.run_case(False)["summaries"], [])

    def test_repeat_and_missing_not_zero(self):
        self.rows.append(dict(self.rows[1], repeat=True, values={"AI率": "0%"}))
        self.rows[3]["values"]["AI率"] = None
        obj = self.run_case()
        stats = next(x for x in obj["summaries"] if x["phase"] == "首轮")
        self.assertEqual(stats["per_paper"], {"甲": -11})
        self.assertIn("乙", stats["missing"])
        self.assertTrue(obj["papers"]["甲"]["notes"])

    def test_different_settings_do_not_pool(self):
        self.rows[2]["basis"] = self.rows[3]["basis"] = "中文专业"
        self.assertEqual(len(self.run_case()["summaries"]), 3)
        self.rows[3]["scope"] = "题目"
        self.assertEqual(len(self.run_case()["summaries"]), 2)

    def test_posthoc_revision_stays_out_of_holdout(self):
        for invalid in [{"A": "初稿"}, {"B": "未写"}, {"D": "  "}, {"D": 1}, []]:
            with self.assertRaises(ValueError):
                cohort.freeze([dict(self.plan[0], version_phases=invalid)], self.root)
        for item in self.plan[:2]:
            p = item["paper"]
            item["files"].insert(1, self.write(p + "B.txt", p + "复核稿。").name)
            item.update(versions="ABD", version_phases={"D": "事后探索"})
        self.stamp = cohort.freeze(self.plan, self.root)
        for row in self.rows[:4:2]:
            p = row["paper"]
            f = self.write(p + "B证据.txt", p + "模拟结果40%")
            self.rows.append(
                dict(
                    row,
                    id="B",
                    sha256=self.stamp["papers"][p]["texts"]["B"]["sha256"],
                    values={"AI率": "40%"},
                    proof=f.name,
                    proof_sha256=trial.proof_hash(self.root, f.name),
                    result_ref=p + "B",
                )
            )
        stats = {
            (s["phase"], s["before"] + s["after"]): s
            for s in self.run_case()["summaries"]
        }
        self.assertNotIn(("首轮", "AD"), stats)
        self.assertEqual(stats["首轮", "AB"]["n"], 2)
        self.assertEqual(stats["事后探索", "AD"]["eligible"], 2)
        self.assertEqual(stats["事后探索", "BD"]["median_percentage_points"], 6)
        self.assertEqual(stats["独立验证", "AD"]["n"], 1)

    def test_cross_paper_proof_reuse_detected(self):
        for fields in [("proof", "proof_sha256"), ("result_ref",)]:
            row = self.rows[3].copy()
            self.rows[3].update({k: self.rows[1][k] for k in fields})
            with self.assertRaises(ValueError):
                self.run_case()
            self.rows[3] = row

    def test_failed_attempt_can_precede_first_valid_result(self):
        bad = dict(
            self.rows[0],
            result_state="blocked",
            verified=False,
            values={"AI率": None},
            result_ref="",
        )
        self.rows.insert(0, bad)
        result = self.run_case()["papers"]["甲"]
        self.assertEqual(len(result["readings"]), 3)
        self.assertEqual(result["comparisons"][0]["change_percentage_points"], -11)
        for state in ["failed", "stale", "blocked", "pending"]:
            self.rows[0] = dict(bad, values={"AI率": "0%"}, result_state=state)
            with self.assertRaises(ValueError):
                self.run_case()

    def test_versions_order_and_text_identity(self):
        for ids in ["DA", "AA", "A", "ADC", "AX"]:
            with self.assertRaises(ValueError):
                cohort.freeze([dict(self.plan[0], versions=ids)], self.root)
        with self.assertRaises(ValueError):
            cohort.freeze([self.plan[0], dict(self.plan[0], paper="另一篇")], self.root)
        self.write("甲D.txt", "改写后偷换稿件")
        with self.assertRaises(ValueError):
            self.run_case()

    def test_no_paths_and_unregistered_records(self):
        for file in ["../x.txt", r"C:\x.txt", "x.py"]:
            with self.assertRaises(ValueError):
                cohort.text_path(self.root, file)
        self.rows[0]["paper"] = "其他"
        with self.assertRaises(ValueError):
            self.run_case()

    def test_confidence_bins_and_overall_separate(self):
        for service, bad in [
            ("CheckAIGC", "AI率"),
            ("AI率网", "AI生成概率"),
            ("甲", "置信度"),
        ]:
            original = self.rows[0].copy()
            self.rows[0].update(service=service, values={bad: "51%"})
            with self.assertRaises(ValueError):
                self.run_case()
            self.rows[0] = original
        for r in self.rows[:2]:
            r.update(
                service="CheckAIGC", values={"AI疑似率": "49%", "疑似AI生成": "37%"}
            )
        x = self.run_case()["papers"]["甲"]["comparisons"]
        self.assertEqual(
            [v["metric"] for v in x if v["status"] == "同项比较"], ["AI疑似率"]
        )

    def test_cli_json_and_exclusive_output(self):
        for name, obj in [("plan", self.plan), ("rows", self.rows)]:
            self.write(name + ".json", json.dumps(obj))

        def execute(*args):
            return subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "cohort.py"), *args],
                cwd=self.root,
                capture_output=True,
            )

        freeze = ("freeze", "--plan", "plan.json", "--texts", ".", "-o", "frozen.json")
        self.assertEqual(execute(*freeze).returncode, 0)
        self.assertNotEqual(execute(*freeze).returncode, 0)
        res = execute(
            "compare",
            "--manifest",
            "frozen.json",
            "--records",
            "rows.json",
            "--texts",
            ".",
            "--evidence",
            ".",
            "--same-basis",
            "-o",
            "out.json",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(len(trial.read_json(self.root / "out.json")["summaries"]), 2)

    def test_heuristic_points_never_become_probabilities(self):
        for row, n, ratio in zip(self.rows[:2], (37, 40), ("12%", "0.0%")):
            row.update(
                service="赛易查",
                values={"AI特征疑似度": f"{n} / 100", "内部重复率": ratio},
            )
        self.rows.append(dict(self.rows[1], repeat=True))
        obj = self.run_case()
        result = obj["papers"]["甲"]
        stats = {x["metric"]: x for x in obj["summaries"] if x["service"] == "赛易查"}
        score = stats["AI特征疑似度"]
        self.assertEqual((score["unit"], score["median_points"]), ("分", 3))
        self.assertNotIn("median_percentage_points", score)
        self.assertEqual(stats["内部重复率"]["median_percentage_points"], -12)
        diff = next(x for x in result["comparisons"] if x["metric"] == "AI特征疑似度")
        self.assertNotIn("change_percentage_points", diff)
        self.assertEqual(diff["change_points"], 3)
        self.assertTrue(all(r["repeat_matches_first"] for r in result["readings"][-2:]))
        for value in ("45%", "45", "101/100", "100.01/100", "45/50", -3):
            self.rows[0]["values"] = {"AI特征疑似度": value}
            with self.assertRaises(ValueError):
                self.run_case()
        for bad in ({"AI生成概率": "25%"}, {"总相似比": "0%"}, {"内部重复率": "3/100"}):
            self.rows[0]["values"] = bad
            with self.assertRaises(ValueError):
                self.run_case()


if __name__ == "__main__":
    unittest.main()
