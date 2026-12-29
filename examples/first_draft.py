"""Reproduce a review from fictional notes, without a detector or marked report."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import mkdtemp

BASE = Path(__file__).resolve().parent
SCRIPT = BASE.parent / "scripts" / "draft.py"
INITIAL = BASE / "初稿.md"
REFERENCE = BASE / "资料.md"
EDITS = {
    5: (
        "自习室延时开放时，能否根据问卷中的使用意愿推断学生的实际离馆时间？",
        "从意愿与行为的差别提出问题。原稿没有给出宏观评价的依据。",
    ),
    9: (
        "甲用问卷调查学生在考试周是否愿意延长自习时间[1]。乙关注的是实际离馆时间，采用门禁记录[2]，并注明“离馆时间只取当日最后一次刷卡的时点”[2]。",
        "按测量对象比较两项研究，保留原话和三处引注。",
    ),
    13: (
        "本次观察仅涉及一间自习室。每天闭馆前，记录员逐排清点仍有人使用的座位。",
        "交代观察范围和计数方法。",
    ),
    14: (
        "周一闭馆前仍有 18 个座位在使用，周二为 12 个。",
        "上一段已说明清点方法，本段只报告两天的观察值。",
    ),
    15: ("这两天，记录员都没有逐一询问学生留下的原因。", "保留没有逐一询问的限制。"),
    19: (
        "仅凭闭馆前的座位数，无法还原每位学生的离馆时间，也不能判断学生为什么晚走。",
        "根据计数方式说明哪些问题仍无法回答，避免再写一次询问情况。",
    ),
}


def run(command, *args):
    subprocess.run(
        [sys.executable, "-B", "-X", "utf8", SCRIPT, command, INITIAL, "--source", REFERENCE, *args],
        check=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out:
        folder = args.out.resolve()
        folder.mkdir(parents=True, exist_ok=False)
    else:
        folder = Path(mkdtemp(prefix="demo-output-", dir=Path.cwd()))
    record = folder / "before.json"
    plan = folder / "edits.json"
    output = folder / "revised.md"
    audit = folder / "after.json"
    page = folder / "review.html"
    run("check", "-o", record)
    snapshot = json.loads(record.read_text(encoding="utf-8"))
    rows = {row["id"]: row["text"] for row in snapshot["before"]["paragraphs"]}
    edits = [
        dict(id=number, before=rows[number], after=after, reason=reason)
        for number, (after, reason) in EDITS.items()
    ]
    plan.write_text(
        json.dumps(
            dict(draft_sha256=snapshot["draft_sha256"], edits=edits), ensure_ascii=False, indent=2
        ),
        encoding="utf-8",
    )
    run("apply", "--plan", plan, "-o", output, "--audit", audit, "--html", page)
    checked = json.loads(audit.read_text(encoding="utf-8"))
    if snapshot["before"] != checked["before"]:
        raise ValueError("原稿比对口径发生变化")
    if not any(item.get("context") == "原话或题名" for item in checked["after"]["findings"]):
        raise ValueError("示例需要继续保留有出处的逐字引语")
    print(f"虚构示例完成。打开 {page}")


if __name__ == "__main__":
    main()
