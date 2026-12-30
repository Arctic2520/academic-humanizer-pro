"""Freeze independent papers, recheck original evidence and summarize paired differences offline."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from itertools import combinations
import json
from pathlib import Path
from statistics import median
import sys

import trial


def text_path(root, name):
    if not isinstance(name, str) or not name or any(c in name for c in "/\\:\0"):
        raise ValueError("稿件只填目录内的单个 TXT 文件名")
    p = root / name
    if (
        p.suffix.lower() != ".txt"
        or p.is_symlink()
        or p.resolve().parent != root.resolve()
    ):
        raise ValueError("稿件路径不在指定目录或不是 TXT")
    return p


def freeze(plan, root):
    if not isinstance(plan, list) or not 1 <= len(plan) <= 100:
        raise ValueError("每批应有 1 至 100 篇独立稿件")
    papers, seen = {}, set()
    for case in plan:
        paper, phase, scope = (case[k].strip() for k in ("paper", "phase", "scope"))
        files = case["files"]
        if (
            not all((paper, phase, scope))
            or paper in papers
            or not isinstance(files, list)
        ):
            raise ValueError("请核对唯一篇名、阶段、范围和按版本顺序排列的文件名")
        stamp = trial.freeze(
            [text_path(root, name) for name in files], scope, case.get("versions")
        )
        hashes = {doc["sha256"] for doc in stamp["texts"].values()}
        if hashes & seen:
            raise ValueError("相同正文出现在多篇稿件中，不得重复计数")
        seen.update(hashes)
        papers[paper] = dict(phase=phase, scope=scope, texts=stamp["texts"])
        later = case.get("version_phases", {})
        if not isinstance(later, dict) or any(
            k not in sorted(stamp["texts"])[1:]
            or not isinstance(v, str)
            or not v.strip()
            for k, v in later.items()
        ):
            raise ValueError("版本阶段只接受已有后稿编号和非空阶段名")
        if later:
            papers[paper]["version_phases"] = {k: v.strip() for k, v in later.items()}
    return dict(
        schema="cohort-1",
        created_utc=datetime.now(timezone.utc).isoformat(),
        papers=papers,
    )


def recheck(manifest, root):
    if manifest.get("schema") != "cohort-1" or not isinstance(manifest["papers"], dict):
        raise ValueError("多篇清单格式不符")
    plan = [
        dict(
            paper=p,
            phase=x["phase"],
            scope=x["scope"],
            version_phases=x.get("version_phases", {}),
            versions="".join(sorted(x["texts"])),
            files=[x["texts"][key]["name"] for key in sorted(x["texts"])],
        )
        for p, x in manifest["papers"].items()
    ]
    papers = freeze(plan, root)["papers"]
    if papers != manifest["papers"]:
        raise ValueError("稿件文件、顺序或清单已变化")
    return papers


def evaluate(manifest, root, records, folder, same_basis=False):
    papers = recheck(manifest, root)
    if not isinstance(records, list) or not 1 <= len(records) <= 12000:
        raise ValueError("请提供非空读数列表，至多 12000 条")
    inputs = defaultdict(list)
    for row in records:
        if row["paper"] not in papers:
            raise ValueError("读数没有对应的篇名")
        inputs[row["paper"]].append(row)

    results, owners = {}, {}
    available = defaultdict(list)
    paired = defaultdict(dict)
    for paper, case in papers.items():
        phase, scope, texts = case["phase"], case["scope"], case["texts"]
        # A later revision may have been written after earlier scores were seen.
        phases = case.get("version_phases", {})
        for left, right in combinations(sorted(texts), 2):
            available[phases.get(right, phase), scope, left, right].append(paper)
        if not inputs[paper]:
            results[paper] = dict(readings=[], comparisons=[], notes=["本篇无读数。"])
            continue
        paths = [text_path(root, texts[k]["name"]) for k in sorted(texts)]
        obj = trial.evaluate(
            dict(schema=1, scope=scope, texts=texts),
            paths,
            inputs[paper],
            folder,
            same_basis,
        )
        results[paper] = obj
        for item in obj["readings"]:
            owner = paper, item["id"]
            if item["proof_sha256"]:
                trial.bind_reference(owners, item["proof_sha256"], owner)
            if item["result_ref"]:
                trial.bind_reference(
                    owners, (item["service"].casefold(), item["result_ref"]), owner
                )
        for pair in obj["comparisons"]:
            if pair["status"] != "同项比较":
                continue
            key = (
                phases.get(pair["after"], phase),
                scope,
                pair["before"],
                pair["after"],
                pair["service"],
                pair["metric"],
                pair["basis"],
            )
            delta = (
                "change_points"
                if pair["metric"] in trial.POINTS
                else "change_percentage_points"
            )
            paired[key][paper] = Decimal(str(pair[delta]))

    summaries = []
    for key, points in sorted(paired.items()):
        phase, scope, left, right, service, metric, basis = key
        candidates = available[key[:4]]
        changes = list(points.values())
        score = metric in trial.POINTS
        summaries.append(
            dict(
                phase=phase,
                scope=scope,
                before=left,
                after=right,
                service=service,
                metric=metric,
                basis=basis,
                n=len(points),
                eligible=len(candidates),
                missing=[p for p in candidates if p not in points],
                down=sum(v < 0 for v in changes),
                tied=changes.count(0),
                up=sum(v > 0 for v in changes),
                unit="分" if score else "百分点",
                **{
                    "median_points" if score else "median_percentage_points": float(
                        median(changes)
                    )
                },
                per_paper={p: float(v) for p, v in points.items()},
            )
        )
    return dict(
        schema="cohort-result-1",
        same_basis=same_basis,
        papers=results,
        summaries=summaries,
        limitation="按阶段、稿件范围、比较版本、平台、原指标和设置分别统计。缺项单列，复测不替代首测。"
        "后稿减前稿，百分制按分、百分比按百分点。读数需人工核实，不能据此识别作者或推断改写的因果效果。",
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = cli.add_subparsers(dest="action", required=True)
    for mode in ("freeze", "compare"):
        p = sub.add_parser(mode, allow_abbrev=False)
        p.add_argument("--texts", type=Path, required=True)
        p.add_argument("-o", "--output", type=Path, required=True)
        if mode == "freeze":
            p.add_argument("--plan", type=Path, required=True)
        else:
            for name in ("manifest", "records", "evidence"):
                p.add_argument("--" + name, type=Path, required=True)
            p.add_argument("--same-basis", action="store_true")
    args = cli.parse_args()
    try:
        if args.action == "freeze":
            result = freeze(trial.read_json(args.plan), args.texts)
        else:
            result = evaluate(
                trial.read_json(args.manifest),
                args.texts,
                trial.read_json(args.records),
                args.evidence,
                args.same_basis,
            )
        with args.output.open("x", encoding="utf-8") as out:
            json.dump(result, out, ensure_ascii=False, indent=2)
        print(f"本地已核对 {len(result['papers'])} 篇，未送检。")
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        RecursionError,
    ) as error:
        sys.exit(f"处理失败：{error}")


if __name__ == "__main__":
    main()
