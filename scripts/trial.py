"""Offline, evidence-linked comparisons. Never calls a detector or predicts a score."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import sys

BINS = ("AI特征占比", "疑似AI占比", "人工特征占比")
CHECK_BINS = ("疑似AI生成", "疑似混合润色", "未见明显AI特征")
POINTS = {"AI特征疑似度"}
PRIMARY_AI = {
    "AI生成概率",
    "AI特征占比",
    "AI特征值",
    "AIGC检测风险值",
    "AI疑似率",
    "AI率",
    *POINTS,
}
METRICS = {
    **dict.fromkeys(BINS, "分档占比"),
    **dict.fromkeys(CHECK_BINS, "分类明细"),
    "AI疑似率": "平台综合指标",
    "AI率": "网页显示值",
    "AI生成概率": "整篇概率",
    "互联网匹配率": "在线来源",
    "内部重复率": "同一稿件内部比对",
    "AI特征疑似度": "百分制风格提示",
    "总相似比": "报告总体",
    "文字复制比": "报告总体",
    "AI特征值": "报告总体",
    "AIGC检测风险值": "报告总体",
}
EVIDENCE = {".png", ".jpg", ".jpeg", ".webp", ".txt", ".html", ".htm", ".pdf", ".docx"}
LIMIT = 32 * 1024 * 1024


def read_bytes(path):
    if not path.is_file() or not 0 < path.stat().st_size <= LIMIT:
        raise ValueError(f"文件不可用、为空或超过 32 MiB：{path.name}")
    return path.read_bytes()


def freeze(paths, scope, versions=None):
    if not 2 <= len(paths) <= 6 or not scope.strip():
        raise ValueError("请提供同一篇稿件的 2 至 6 个版本和具体范围")
    texts = {}
    seen = set()
    if versions is None:
        versions = "ABCDEF"[: len(paths)]
    if (
        not isinstance(versions, str)
        or len(versions) != len(paths)
        or versions != "".join(c for c in "ABCDEF" if c in versions)
    ):
        raise ValueError(
            "稿号应为按版本顺序排列的不重复大写字母 A 至 F，每个文件对应一个"
        )
    for id_, path in zip(versions, paths):
        if path.suffix.lower() != ".txt":
            raise ValueError("请使用能逐字核对的 UTF-8 TXT")
        raw = read_bytes(path)
        text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n").strip()
        digest = sha256(text.encode()).hexdigest()
        if not text or digest in seen:
            raise ValueError("含空稿或相同正文。重复观测请在同一个版本下标记 repeat")
        seen.add(digest)
        texts[id_] = dict(
            name=path.name,
            sha256=digest,
            file_sha256=sha256(raw).hexdigest(),
            chars=len(text),
            nonspace=len(re.sub(r"\s", "", text)),
        )
    return dict(
        schema=1,
        scope=scope.strip(),
        texts=texts,
        created_utc=datetime.now(timezone.utc).isoformat(),
    )


def parse_percent(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{1,3}(?:\.\d{1,6})?[%％]", value
    ):
        raise ValueError(
            "请输入有明确百分号的读数。缺失项用 null，不能填入进度、片段值或阈值"
        )
    number = Decimal(value[:-1])
    if not 0 <= number <= 100:
        raise ValueError("百分数不在 0 至 100 范围内")
    return number


def reading_number(metric, display):
    if metric not in POINTS:
        return parse_percent(display)
    if not isinstance(display, str) or not re.fullmatch(
        r"(?:[0-9]{1,2}(?:\.[0-9]{1,6})?|100(?:\.0{1,6})?)\s*/\s*100", display
    ):
        raise ValueError("百分制风格提示应写作 35/100，不能写为 35% 或整体概率")
    return Decimal(display.split("/", 1)[0].strip())


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"JSON 字段重复：{key}")
        result[key] = value
    return result


def read_json(path):
    return json.loads(
        read_bytes(path).decode("utf-8-sig"), object_pairs_hook=unique_keys
    )


def proof_hash(folder, name):
    if not name:
        return None
    if not isinstance(name, str) or re.search(r'[\\/:*?"<>|\x00-\x1f]', name):
        raise ValueError("凭据仅填指定目录中的文件名")
    path = folder / name
    if (
        path.suffix.lower() not in EVIDENCE
        or path.is_symlink()
        or path.resolve().parent != folder.resolve()
    ):
        raise ValueError("凭据类型或路径不受支持")
    return sha256(read_bytes(path)).hexdigest()


def check_service(service, values):
    name = re.sub(r"\s+", "", service).casefold()
    allowed = None
    if "朱雀" in name or "matrix.tencent.com" in name:
        allowed = set(BINS)
    elif "isgen" in name:
        allowed = {"AI生成概率", "互联网匹配率"}
    elif (
        name in {"checkaigc", "checkaigc.net", "www.checkaigc.net"}
        or "checkaigc.net/freecheck" in name
    ):
        allowed = {"AI疑似率", *CHECK_BINS}
    elif name in {"ai率", "ai率网", "ailv.run", "www.ailv.run"} or "ailv.run/" in name:
        allowed = {"AI率"}
    elif "赛易查" in name or "sci-ei.com" in name:
        allowed = {"AI特征疑似度", "内部重复率"}
    if allowed is not None and set(values) - allowed:
        raise ValueError("当前网页仅支持核实过的原始指标，请按平台图例分别录入")


def bind_reference(owners, key, document):
    if owners.setdefault(key, document) != document:
        raise ValueError("同一凭据或结果编号关联到不同稿件，检查是否仍是上一次结果")


def evaluate(manifest, paths, records, folder, same_basis=False):
    if type(same_basis) is not bool:
        raise ValueError("是否同口径须为布尔值")
    if (
        manifest.get("schema") != 1
        or not isinstance(manifest["texts"], dict)
        or freeze(paths, manifest["scope"], "".join(sorted(manifest["texts"])))["texts"]
        != manifest["texts"]
    ):
        raise ValueError("送检清单与当前文件不一致，请核对版本和顺序")
    if not isinstance(records, list) or not 1 <= len(records) <= 120:
        raise ValueError("读数应为非空列表，最多 120 条")
    entries = []
    groups = defaultdict(lambda: defaultdict(list))
    owners = {}
    for row in records:
        idx = row["id"]
        doc = manifest["texts"][idx]
        if row["sha256"] != doc["sha256"]:
            raise ValueError(f"读数与 {idx} 版绑定不符")
        service, basis, scope = (row[k].strip() for k in ("service", "basis", "scope"))
        if not service or not basis or not scope:
            raise ValueError("请填写平台、产品设置和文本范围")
        proof = row.get("proof")
        digest = proof_hash(folder, proof)
        if digest:
            bind_reference(owners, digest, idx)
        ref = row.get("result_ref", "")
        if not isinstance(ref, str) or len(ref) > 180:
            raise ValueError("结果编号或完整时间须为短文本")
        ref = ref.strip()
        if ref:
            bind_reference(owners, (service.casefold(), ref), idx)
        if (
            type(row.get("repeat", False)) is not bool
            or type(row.get("verified")) is not bool
        ):
            raise ValueError("verified 和 repeat 必须是布尔值")
        repeat = row.get("repeat", False)
        values = row["values"]
        if not isinstance(values, dict) or not values or set(values) - METRICS.keys():
            raise ValueError(
                "指标名不明确，勿混用厂商指标、进度、阈值或未标明含义的百分比"
            )
        check_service(service, values)
        state = row.get("result_state", "complete" if row["verified"] else "unverified")
        if state not in (
            "complete",
            "unverified",
            "pending",
            "blocked",
            "failed",
            "stale",
        ):
            raise ValueError("请检查结果状态 result_state")
        if state in ("pending", "blocked", "failed", "stale") and (
            row["verified"] or any(v is not None for v in values.values())
        ):
            raise ValueError("未完成、被遮挡或未更新的结果须标为未核对，读数填 null")
        parsed = {k: reading_number(k, v) for k, v in values.items() if v is not None}
        bin_errors = {}
        for bins in (BINS, CHECK_BINS):
            if not set(bins).intersection(values):
                continue
            if not set(bins).issubset(parsed):
                bin_errors.update(dict.fromkeys(bins, "分档未齐"))
            elif abs(sum(parsed[k] for k in bins) - 100) > Decimal("0.02"):
                bin_errors.update(
                    dict.fromkeys(bins, "三档合计偏离 100%，请核对图例和精度")
                )
        issue = ""
        if row.get("proof_sha256") is not None and row["proof_sha256"] != digest:
            raise ValueError("截图或报告已变化")
        if state != "complete" or not row["verified"]:
            issue = "未核对实际送检文本、结果状态和图例"
        elif scope != manifest["scope"]:
            issue = "与计划范围不一致"
        elif not digest:
            issue = "缺少截图或报告"
        for key, display in values.items():
            reason = (
                issue
                or bin_errors.get(key, "")
                or ("未出数" if display is None else "")
            )
            item = dict(
                id=idx,
                service=service,
                metric=key,
                kind=METRICS[key],
                unit="分" if key in POINTS else "%",
                basis=basis,
                scope=scope,
                value=display,
                repeat=repeat,
                proof=proof,
                proof_sha256=digest,
                result_ref=ref,
                result_state=state,
                sha256=doc["sha256"],
                issue=reason,
            )
            entries.append(item)
            if not repeat and state not in ("pending", "blocked", "failed", "stale"):
                groups[(service, key)][idx].append(item)
    pairs = []
    notices = []
    trends = defaultdict(set)
    for a, b in combinations(sorted(manifest["texts"]), 2):
        by_service = defaultdict(dict)
        for (service, key), versions in groups.items():
            if not versions.get(a) and not versions.get(b):
                continue
            pair = dict(before=a, after=b, service=service, metric=key)
            pairs.append(pair)
            if len(versions[a]) != 1 or len(versions[b]) != 1:
                pair["status"] = "缺项或存在多次首测，仅并列"
                continue
            first, last = versions[a][0], versions[b][0]
            reason = first["issue"] or last["issue"]
            if first["basis"] != last["basis"]:
                reason = "平台设置或版本不同"
            if not same_basis or reason:
                pair["status"] = reason or "未确认同口径，仅并列"
                continue
            delta = reading_number(key, last["value"]) - reading_number(
                key, first["value"]
            )
            score = key in POINTS
            pair.update(
                status="同项比较",
                basis=first["basis"],
                scope=first["scope"],
                unit="分" if score else "百分点",
            )
            pair["change_points" if score else "change_percentage_points"] = float(
                delta
            )
            by_service[service][key] = delta
            if key in PRIMARY_AI and delta:
                trends[(a, b)].add(1 if delta > 0 else -1)
        for service, diff in by_service.items():
            if set(BINS).issubset(diff) and diff[BINS[0]] == 0 and diff[BINS[1]] < 0:
                notices.append(
                    f"{a}→{b} {service} 的 AI 特征占比持平，仅疑似档下降。不要写成 AI 特征占比下降。"
                )
            if "AI疑似率" in diff and any(
                diff["AI疑似率"] * diff[k] < 0 for k in CHECK_BINS[:2] if k in diff
            ):
                notices.append(
                    f"{a}→{b} {service} 综合疑似率与部分分类明细反向变化，不能由分类反推总分。"
                )
            if set(BINS).issubset(diff) and diff[BINS[0]] <= 0 < diff[BINS[1]]:
                notices.append(
                    f"{a}→{b} {service} 的 AI 特征占比未升，疑似 AI 占比上升。"
                    "各档同时报告，核对片段，不据此认定后稿更优。"
                )
    for (a, b), signs in trends.items():
        if len(signs) > 1:
            notices.append(
                f"{a}→{b} 的 AI 指标方向不一致。逐项列出，不能合并、取低或声称普遍有效。"
            )
    for r in entries:
        if not r["repeat"] or r["result_state"] != "complete":
            continue
        first = groups[(r["service"], r["metric"])][r["id"]]
        if (
            same_basis
            and len(first) == 1
            and not (first[0]["issue"] or r["issue"])
            and first[0]["basis"] == r["basis"]
        ):
            r["repeat_matches_first"] = reading_number(
                r["metric"], first[0]["value"]
            ) == reading_number(r["metric"], r["value"])
            if not r["repeat_matches_first"]:
                notices.append(
                    f"{r['id']} 版 {r['service']} 的 {r['metric']} 复测不同，保留首测并说明波动。"
                )
        elif not first:
            notices.append(
                f"{r['id']} 版 {r['service']} 的 {r['metric']} 仅有复测，不能补作首测。"
            )
        if any(
            (f["proof_sha256"] and f["proof_sha256"] == r["proof_sha256"])
            or (f["result_ref"] and f["result_ref"] == r["result_ref"])
            for f in first
        ):
            notices.append(
                f"{r['id']} 版 {r['service']} 的 {r['metric']} 复测凭据与首测相同，不能证明独立运行。"
            )
    return dict(
        scope=manifest["scope"],
        readings=entries,
        comparisons=pairs,
        notes=notices,
        limitation="人工核对后的离线整理，不读取截图数值，不验证平台真伪。"
        "后稿减前稿，百分制按分、百分比按百分点。内部重复仅指同稿比对。",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    cmd = parser.add_subparsers(dest="action", required=True)
    for action in ("freeze", "compare"):
        p = cmd.add_parser(action, allow_abbrev=False)
        p.add_argument("texts", type=Path, nargs="+")
        p.add_argument("-o", "--output", type=Path, required=True)
        if action == "freeze":
            p.add_argument("--scope", required=True)
            p.add_argument(
                "--versions", help="按顺序指定稿号，如 AD。默认从 A 连续编号"
            )
        else:
            p.add_argument("--manifest", type=Path, required=True)
            p.add_argument("--records", type=Path, required=True)
            p.add_argument("--evidence", type=Path, required=True)
            p.add_argument("--same-basis", action="store_true")
    a = parser.parse_args()
    try:
        if a.action == "freeze":
            result = freeze(a.texts, a.scope, a.versions)
        else:
            result = evaluate(
                read_json(a.manifest),
                a.texts,
                read_json(a.records),
                a.evidence,
                a.same_basis,
            )
        with a.output.open("x", encoding="utf8") as out:
            json.dump(result, out, ensure_ascii=False, indent=2)
        print("本地结果已保存。未上传文本或调用检测服务。")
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
