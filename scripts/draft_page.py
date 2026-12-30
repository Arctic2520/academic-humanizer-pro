"""Portable, script-free before/after review of an unmarked manuscript."""

from html import escape

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f5f5f1;color:#1e3537;font:16px/1.8 system-ui,'Microsoft YaHei',sans-serif}
main{width:min(1080px,100%);margin:auto;padding:34px 32px 60px;overflow-wrap:anywhere}
h1,h2,h3,p{margin:0}header{border-top:4px solid #116864;padding:19px 0 22px}
header div,.meta{display:flex;justify-content:space-between;flex-wrap:wrap;gap:4px 16px}
small,.muted,footer,.meta{font-size:14px;color:#516669}
header b,small.key{color:#09605a;letter-spacing:.05em}
h1{font:700 clamp(28px,4vw,42px)/1.4 'Songti SC','SimSun',serif;letter-spacing:.025em;margin:9px 0}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(215px,100%),1fr));background:#123f41;color:white;border-radius:12px;padding:16px 12px;gap:1px}
.metric{padding:5px 19px}.metric b{display:block;font-size:22px;font-weight:600;font-variant-numeric:tabular-nums;margin:3px 0}
.metric small{color:#c7dfdc;display:block;line-height:1.55}.metric em{font-size:16px;font-style:normal;color:#a9d6cf}
details{border-bottom:1px solid #c8d4d1;padding:14px 0}summary{cursor:pointer;font-weight:500}
details p,.notice{font-size:14px;margin:5px 0}.notice{background:#fff5df;border-left:3px solid #b57a2c;padding:8px 13px}
h2{font-size:21px;margin:24px 0 8px}h3{font-size:17px;line-height:1.5}
input{width:1px;height:1px;opacity:0;position:absolute}
label{display:inline-block;padding:6px 14px;background:white;border:1px solid #cdd8d3;color:#2c504f;border-radius:24px;font-size:14px;margin:5px 6px 6px 0;cursor:pointer}
input:checked+label{background:#07635d;color:white;border-color:#07635d}
input:focus-visible+label,summary:focus-visible{outline:3px solid #bd793a;outline-offset:2px}
article{background:#fff;border:1px solid #d5dfd9;border-radius:10px;padding:18px 21px;margin:12px 0}
.meta{margin-bottom:8px}.meta b{color:#11675e;font-weight:600}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:8px 0}
.copy{padding:12px 15px;border-radius:7px;background:#f4f5f3;min-width:0}
.copy.new{background:#e8f4ef}.copy p,article>p{white-space:pre-wrap}
.copy small{display:block;margin-bottom:4px}article footer{border-top:1px solid #e8ece7;padding-top:9px;margin-top:11px}
mark{background:#fce3b6;color:#402e14;padding:0 2px}.label{font-size:13px;color:#8e5413}
.end{margin-top:22px;padding-top:14px;border-top:1px solid #cdd6d2}
@media screen{
#edits:checked~section:not(.edits),#before:checked~section:not(.before),#after:checked~section:not(.after),
#style:checked~section:not(.style),#internal:checked~section:not(.internal),#sources:checked~section:not(.sources),
#style:checked~section article:not(.style),#internal:checked~section article:not(.internal),
#sources:checked~section article:not(.sources){display:none}}
@media(max-width:660px){main{padding:16px 13px 45px}.pair{grid-template-columns:1fr;gap:7px}
article{padding:14px}.metric{padding:4px 10px}.metrics{padding:10px;grid-template-columns:1fr}
.metric b{font-size:20px}.metric+.metric{border-top:1px solid #416464;margin-top:7px;padding-top:9px}
label{padding:5px 12px}header{padding-bottom:15px}}
@media print{body{background:white}main{padding:0}.metrics{background:white;color:#183735;border:1px solid #ddd}
.metric small,.metric em{color:#345}label,input{display:none}article{break-inside:avoid}.pair{display:grid;grid-template-columns:1fr 1fr}}
"""

LABELS = {"internal": "文内重复", "sources": "资料重合", "style": "表达与结构"}
PATTERN = {"structure": "反复使用的段落结构", "opening": "相同段首", "ending": "相同段尾"}


def numbers(info, kind):
    if kind == "style":
        return f"{info['paragraphs']} 段"
    if info["matched"] is None:
        return "不可计算"
    return f"{info['matched']} / {info['total']} 字"


def metric(data, kind):
    old = data["before"]["metrics"][kind]
    new = data.get("after", {}).get("metrics", {}).get(kind)
    values = numbers(old, kind)
    if new:
        values = f"<em>{values}　→　</em>{numbers(new, kind)}"
    field, title = ("groups", "结构复现") if kind == "style" else ("near_pairs", "近似句候选")
    extra = str(old[field]) + (f" → {new[field]}" if new else "")
    topics = ""
    if kind == "internal" and (old["topic_pairs"] or (new and new["topic_pairs"])):
        count = str(old["topic_pairs"]) + (f" → {new['topic_pairs']}" if new else "")
        topics = f"<small>同题邻句　{count} 处</small>"
    return (
        f'<div class="metric"><small>{LABELS[kind]}</small><b>{values}</b>'
        f"<small>{title}　{extra} {'组' if kind == 'style' else '处'}</small>{topics}</div>"
    )


def pair(first, second, label, alternate):
    return (
        '<div class="pair"><div class="copy"><small>'
        + escape(label)
        + "</small><p>"
        + escape(first)
        + "</p></div>"
        '<div class="copy new"><small>'
        + escape(alternate)
        + "</small><p>"
        + escape(second)
        + "</p></div></div>"
    )


def location(row):
    section = " · " + escape(row["section"]) if row["section"] else ""
    status = " · 仅限局部" if row["skip"] else ""
    return f"第 {row['id']} 段{section}{status}"


def advice(item):
    if item.get("reordered_values"):
        return "数值相同但出现顺序改变。把每个条件、对象、数值和单位一一对齐。若结果对调，保留两组事实，可改写成直接对照。"
    if item.get("partial_number"):
        return "重合边界位于数字内部。查看两处完整数值、单位和句意，不可按高亮边界删改。"
    if item.get("verify_facts"):
        return "先核对数字、方向或限定词的差别。若为不同组别、条件或相反结论，应保留差异。"
    if item["context"] in {"原话或题名", "涉及引语或题名"}:
        return "保留题名和直接引语。核实引号、出处及必要的页码。"
    if item["context"] == "保护术语":
        return "保留规范术语。核实相邻文字是否确实重复。"
    if item["method"] == "topic":
        return "相邻两句可能在回答同一个问题。请核实有没有新的信息、范围差别或相反结论，再决定是否合并。"
    if item["scope"] == "internal":
        if item.get("cross_section"):
            return (
                "检查两处是否分别承担概括、报告或解释的任务。相同事实可以保留，避免重复整段推理。"
            )
        return "比较两处各自新增的信息。优先保留证据最完整的一处，核对其他位置的条件与例外。"
    if item["context"] == "本句有引注线索":
        return "核对引注指向。逐字引用需标明原话，转述须保留来源，按研究问题重新组织。"
    return "核实原始来源和相邻句的引注。需要归因的观点即使重新表述，也要注明出处。"


def finding(item, rows):
    row = rows[item["paragraph"]]
    scope = item["scope"]
    method = item["method"]
    parts = [
        f'<article class="{scope}"><div class="meta"><b>{LABELS[scope]}</b><span>{location(row)}</span></div>'
    ]
    if method == "wording":
        parts.append(f"<h3>{escape(' · '.join(item['signals']))}</h3><p>{escape(row['text'])}</p>")
        parts.append(
            "<footer>结合已有材料检查主语、实际观察、来源和判断强度。表达线索不能用来认定作者身份。</footer>"
        )
    elif scope == "style":
        numbers_text = "、".join(str(number) for number in item["paragraphs"])
        parts.append(
            f"<h3>{PATTERN[method]} · {escape(item['pattern'])}</h3><p>涉及第 {numbers_text} 段</p>"
        )
        parts.append(
            "<footer>逐段概括新增信息。按真实步骤、条件或比较关系组织。确有并列关系时可保留原结构。</footer>"
        )
    else:
        name = "连续重合" if method == "literal" else "近似句候选"
        if method == "topic":
            name = "同题邻句 · " + escape(item["relation"])
        tag = (
            item["context"]
            if scope == "sources" or item["context"] in ("原话或题名", "涉及引语或题名", "保护术语")
            else ""
        )
        parts.append(f'<h3>{name}　<span class="label">{escape(tag)}</span></h3>')
        if method == "literal":
            left, right = item["start"], item["end"]
            text = row["text"]
            prefix = ("…" if left > 26 else "") + text[max(0, left - 26) : left]
            suffix = text[right : right + 26] + ("…" if len(text) > right + 26 else "")
            parts.append(
                f"<p>{escape(prefix)}<mark>{escape(item['excerpt'])}</mark>{escape(suffix)}</p>"
            )
            parts.append(
                f'<p class="muted">出处示例　{escape(item["origin"])}　{escape(item["source_excerpt"])}</p>'
            )
            if item["witness_length"] < item["union_length"]:
                parts.append(
                    f"<small>合并区间 {item['union_length']} 字，示例仅展示首个来源的 {item['witness_length']} 字。</small>"
                )
        else:
            parts.append(pair(item["excerpt"], item["source_excerpt"], "待核原句", item["origin"]))
        parts.append(f"<footer>{advice(item)}</footer>")
    return "".join(parts) + "</article>"


def render(data):
    changed = "after" in data
    before = data["before"]
    current = data.get("after", before)
    options = data["options"]
    checks = list(before["metrics"])
    title = "初稿修改与复核" if changed else "初稿自查"
    result = [
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        f"<title>{title}</title><style>{STYLE}</style><body><main>",
        f"<header><div><small><b>中文学术写作优化</b>　/　{escape(data['name'])}</small><small>本地审阅　{escape(data['version'])}</small></div>",
        f"<h1>{title}</h1>",
    ]
    if changed:
        result.append(
            f"<p>已回读 {len(data['changes'])} 段修改。下方按原稿 → 改稿展示同一范围的检查结果。</p>"
        )
    else:
        result.append("<p>按原稿段号定位，核对证据、重复信息与表达。未经修改。</p>")
    result.append(
        '</header><div class="metrics">' + "".join(metric(data, key) for key in checks) + "</div>"
    )
    result.append(
        '<p class="notice">本页不计算 AI 率或数据库查重率。直接引语和必要术语可以保留。</p>'
    )
    if changed and "edit_scope" in data:
        scope = data["edit_scope"]
        result.append(
            f"<details><summary>改动范围　·　修改 {len(scope['changed'])} 段，原样保留 {len(scope['retained'])} 段</summary>"
        )
        for caption, key in (("修改", "changed"), ("原样保留", "retained")):
            if scope[key]:
                result.append(
                    f"<p>{caption}的正文段号　{escape('、'.join(map(str, scope[key])))}</p>"
                )
        result.append("<p>按正文实际变化计数。未改动不等于已核实，仍需检查上下文。</p></details>")
        for item in scope["reminders"]:
            result.append(f'<p class="notice">{escape(item)}</p>')
    coverage = before["coverage"]
    result.append(
        f"<details><summary>检查范围与口径　·　纳入 {coverage['included']} 段，其中 {coverage['local_only']} 段仅限局部修改</summary>"
    )
    if coverage["excluded"]:
        result.append(
            "<p>未纳入　"
            + "　".join(
                f"{escape(label)} {count} 段" for label, count in coverage["excluded"].items()
            )
            + "</p>"
        )
    if "internal" in checks:
        result.append(
            f"<p>连续 {options['window']} 个规范化字符起，重合字数 / 纳入正文总字数。文内只计后出现的区间。近似句按相邻字对检索，可能漏报或误报，两类结果不相加。</p>"
        )
        if not data["sources"]:
            result.append("<p>未指定比对资料，仅核对当前稿件内部。未访问数据库。</p>")
        for source in data["sources"]:
            result.append(f"<p>{escape(source['name'])}　纳入 {source['included']} 段或页</p>")
    result.append(
        "<p>核对资料、上下文和数字归属。表达线索依据局部规则，需通读没有提示的段落。</p></details>"
    )
    for note in sorted(set(before["notes"] + current["notes"])):
        result.append(f'<p class="notice">{escape(note)}</p>')
    result.append("<h2>逐处阅读</h2>")
    tabs = [("all", "全部")]
    if changed:
        tabs.extend([("edits", "修改对照"), ("after", "改后待核"), ("before", "原稿线索")])
    else:
        tabs.extend((key, LABELS[key]) for key in checks)
    for key, label in tabs:
        checked = " checked" if key == ("edits" if changed else "all") else ""
        result.append(
            f'<input type="radio" name="view" id="{key}"{checked}><label for="{key}">{label}</label>'
        )
    if changed:
        original = {row["id"]: row for row in before["paragraphs"]}
        result.append('<section class="edits">')
        for item in data["changes"]:
            result.append(
                f'<article><div class="meta"><b>{location(original[item["id"]])}</b></div>'
            )
            result.append(pair(item["before"], item["after"], "原稿", "改稿"))
            result.append(f"<footer>{escape(item['reason'])}</footer>")
            if item["note"]:
                result.append(f'<p class="notice">{escape(item["note"])}</p>')
            result.append("</article>")
        result.append("</section>")
    for step, heading in [("after", "改后待核"), ("before", "原稿线索")]:
        if step not in data:
            continue
        rows = {row["id"]: row for row in data[step]["paragraphs"]}
        for key in checks:
            group = [item for item in data[step]["findings"] if item["scope"] == key]
            result.append(f'<section class="{step} {key}"><h2>{heading} · {LABELS[key]}</h2>')
            if not group:
                result.append(
                    '<p class="muted">当前范围未列出候选。仍需检查论点、引文和同义复述。</p>'
                )
            result.extend(finding(item, rows) for item in group)
            result.append("</section>")
    result.append(
        '<footer class="end">含原文和资料摘句，按原稿同等保密。打印时显示所有部分。</footer></main></body></html>'
    )
    return "".join(result).encode("utf-8")
