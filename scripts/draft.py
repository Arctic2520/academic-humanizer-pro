"""Inspect a manuscript or apply reviewed changes and repeat the same local checks."""

import argparse
from collections import Counter, defaultdict
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile

import draft_match
import manuscript

VERSION = "2.3.0"
TEXT = {".txt", ".md", ".markdown", ".docx"}
LOCAL_ONLY = {"混合格式", "校对或分页标记"}
MAX_CHARS = 400_000
SECTION = re.compile(r"^[一二三四五六七八九十百]{1,4}、\s*([^\s，,。；;：:！!？?]{2,20})$")
ABSTRACT = re.compile(r"^(?:摘\s*要|【摘\s*要】)(?:[：:\s]|$)")
DIVISION = re.compile(r"除以|相除|作分母|为分母|的比值|之比")
GENERAL = re.compile(
    r"(?:大量|相关|已有|既有|诸多|国内外|现有|多项|有)研究(?:均|普遍)?(?:表明|显示|指出|发现|认为)|(?:学者|专家)们?普遍认为|有学者指出"
)
PATTERNS = (
    (r"^(?:在|从)[^，。；]{1,16}(?:方面|角度|层面|维度)(?:上|来看|而言)?[，,]", "按方面分项"),
    (r"^就[^，。；]{1,14}而言[，,]", "按对象分项"),
    (r"^(?:首先|其次|再次|最后|此外|与此同时)[，,]", "连续枚举"),
    (r"(?:具有|具有着).{0,12}(?:意义|价值|作用)[。！]?$", "以笼统评价收尾"),
    (
        r"为[^。；]{1,20}提供了?[^。；]{0,12}(?:基础|依据|保障|参考|支持|支撑)[。！]?$",
        "以泛化贡献收尾",
    ),
)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def revision():
    files = ("draft.py", "draft_page.py", "draft_match.py", "manuscript.py", "align.py")
    return digest(
        b"\0".join(
            Path(__file__).with_name(name).read_bytes().replace(b"\r\n", b"\n") for name in files
        )
    )


def word_styles(raw):
    from lxml import etree

    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        name = "word/styles.xml"
        if name not in archive.namelist():
            return {}
        if archive.getinfo(name).file_size > 16000000:
            raise ValueError("Word 样式表过大，请检查文档")
        root = etree.fromstring(
            archive.read(name), etree.XMLParser(resolve_entities=False, no_network=True)
        )
    styles = {}
    for style in root.findall(manuscript.WORD + "style"):
        label = style.find(manuscript.WORD + "name")
        key = style.get(manuscript.WORD + "styleId")
        if key and label is not None:
            styles[key] = label.get(manuscript.WORD + "val", "")
    return styles


def bands(part):
    from lxml import etree

    paragraph = part.nodes[0].getparent().getparent()
    previous = None
    ranges = []
    cursor = 0
    for run in paragraph:
        if run.tag != manuscript.WORD + "r":
            previous = None
            continue
        props = run.find(manuscript.WORD + "rPr")
        key = etree.tostring(props) if props is not None else b""
        for child in run:
            if child.tag == manuscript.WORD + "rPr":
                continue
            if child.tag != manuscript.WORD + "t":
                previous = None
                continue
            width = len(child.text or "")
            if not width:
                continue
            if key != previous:
                ranges.append([cursor, cursor + width])
            else:
                ranges[-1][1] += width
            cursor += width
            previous = key
    return ranges if cursor == len(part.text) else []


def numbered_sections(headers, parts):
    """Use the surrounding paper structure, not a domain word list alone."""
    if len(headers) < 2:
        return False
    if any(
        re.search(r"引言|背景|文献|方法|材料|结果|讨论|结论|研究设计|问题的提出|研究对象", p.text)
        for p in headers
    ):
        return True
    # A short ordered list, even with explanations, is not sufficient evidence.
    if not 3 <= len(headers) <= 10:
        return False
    order = [p.text.strip().split("、", 1)[0] for p in headers]
    if order != list("一二三四五六七八九十"[: len(headers)]):
        return False
    abstract = keywords = False
    for part in parts:
        if part is headers[0]:
            break
        if part.skip in {"文档元数据", "代码或公式块", "文献及后文"}:
            continue
        line = part.text.strip()
        if ABSTRACT.match(line):
            abstract = True
        if abstract and re.match(r"^关键词[：:\s]", line):
            keywords = True
    return abstract and keywords


def paragraphs(raw, suffix, first_line="auto"):
    parts, tree = manuscript.load(raw, suffix)
    styles = word_styles(raw) if tree is not None else {}
    if suffix in {".txt", ".md", ".markdown"} and parts and not parts[0].skip:
        first = parts[0].text.strip()
        next_text = next((p.text.strip() for p in parts[1:] if p.text.strip()), "")
        academic_title = ABSTRACT.match(next_text) and re.fullmatch(
            r"[\u3400-\u9fffA-Za-z0-9（）()、· \-—，,：:《》]{4,65}[？?]?", first
        )
        inferred = (
            len(parts) >= 3
            and not parts[1].text.strip()
            and (
                academic_title
                or (
                    not SECTION.fullmatch(first)
                    and re.fullmatch(r"[\u3400-\u9fffA-Za-z0-9（）()、· \-—]{4,40}", first)
                )
            )
            and any(len(part.text.strip()) >= 14 and not part.skip for part in parts[2:])
        )
        if first_line == "title" or (first_line == "auto" and inferred):
            parts[0].skip = "推定首行标题" if first_line == "auto" else "指定首行标题"
    if suffix in {".md", ".markdown"} and parts and parts[0].text.strip() == "---":
        closing = next(
            (
                index
                for index, part in enumerate(parts[1:], 1)
                if part.text.strip() in {"---", "..."}
            ),
            None,
        )
        if closing:
            for part in parts[: closing + 1]:
                part.skip = "文档元数据"
    if tree is None:
        # Require several isolated section labels followed by prose. Do not discard ordinary lists.
        headers = []
        for i, part in enumerate(parts):
            if part.skip:
                continue
            line = part.text.strip()
            if re.match(r"^关键词[ \t　]+", line) and not re.search(r"[。！？]", line):
                if re.search(r"[、，,；;　]|\s{2,}", line[3:].strip()):
                    part.skip = "标题、题注或结构行"
            if not i or parts[i - 1].text.strip() or not SECTION.fullmatch(line):
                continue
            following = next((p for p in parts[i + 1 : i + 4] if p.text.strip()), None)
            if following and not following.skip and len(following.text.strip()) >= 24:
                headers.append(part)
        if numbered_sections(headers, parts):
            for header in headers:
                header.skip = "标题、题注或结构行"
    rows = []
    section = ""
    for number, part in enumerate(parts, 1):
        value = part.text.strip()
        if not value:
            continue
        style = styles.get(part.style, part.style)
        if part.skip != "文献及后文" and re.match(
            r"^(?:heading|标题|title|caption|题注|toc|目录|bibliography)", style, re.I
        ):
            part.skip = "标题、题注或结构行"
        if part.skip in {"标题、题注或结构行", "推定首行标题", "指定首行标题"} and not re.match(
            r"^(?:图|表|\[|\||>|关键词)", value
        ):
            section = value.strip("# *")[:90]
        row = dict(
            id=number,
            text=part.text,
            section=section,
            skip=part.skip,
            included=not part.skip or part.skip in LOCAL_ONLY,
        )
        if part.skip in LOCAL_ONLY:
            row["bands"] = bands(part)
        rows.append(row)
    return rows, parts, tree


def pdf_material(raw, name, notes):
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(raw), strict=False)
    if reader.is_encrypted:
        raise ValueError(f"{name} 已加密，请改用经核对的文本")
    notes.add("PDF 资料按页读取文字层。分栏、断行、缺字及页眉可能影响比对，需回看原页。")
    rows = []
    total = 0
    for number, page in enumerate(reader.pages, 1):
        try:
            text = (page.extract_text() or "").strip()
        except Exception as error:
            raise ValueError(f"{name} 第 {number} 页无法读取，改用经核对的文本") from error
        if not text:
            notes.add(f"{name} 第 {number} 页没有文字层，未比对。")
            continue
        total += len(text)
        if total > MAX_CHARS:
            raise ValueError("参照 PDF 过长，请分批选择相关页")
        rows.append(dict(id=number, page=number, text=text, included=True))
    if not rows:
        raise ValueError(f"{name} 没有可用文字层，请提供核对后的摘录")
    return rows


def load_source(path):
    suffix = path.suffix.lower()
    if suffix not in TEXT | {".pdf"}:
        raise ValueError(f"{path.name} 不是可比对的文档")
    if path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError(f"{path.name} 超过 32 MiB，请分章处理")
    return path.read_bytes()


def inputs(source, paths, options):
    raw = load_source(source)
    rows, parts, tree = paragraphs(raw, source.suffix.lower(), options.get("first_line", "auto"))
    seen = {digest(raw)}
    references, warnings = [], set()
    total = sum(len(row["text"]) for row in rows)
    for index, path in enumerate(paths, 1):
        blob = load_source(path)
        stamp = digest(blob)
        if stamp in seen:
            raise ValueError(f"比对资料 {path.name} 与原稿或其他资料内容完全相同，请核对文件角色")
        seen.add(stamp)
        if path.suffix.lower() == ".pdf":
            material = pdf_material(blob, path.name, warnings)
        else:
            material = paragraphs(blob, path.suffix.lower(), "body")[0]
        usable = sum(row["included"] for row in material)
        if not usable:
            raise ValueError(f"{path.name} 无可比正文，请提供已核对的文本或原文段落")
        total += sum(len(row["text"]) for row in material)
        references.append(
            dict(
                name=f"S{index} · {path.name}",
                sha256=stamp,
                rows=material,
                included=usable,
                excluded=len(material) - usable,
            )
        )
    if total > MAX_CHARS:
        raise ValueError("原稿与比对资料合计超过 40 万字符，请分章或精简参照材料")
    meta = dict(
        version=VERSION,
        engine_sha256=revision(),
        name=source.name,
        sha256=digest(raw),
        sources=[
            {key: value for key, value in item.items() if key != "rows"} for item in references
        ],
        options=options,
    )
    signature = digest(json.dumps(meta, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    return dict(
        raw=raw,
        rows=rows,
        parts=parts,
        tree=tree,
        references=references,
        notes=warnings,
        meta=meta,
        draft_sha256=signature,
    )


CALLBACK = re.compile(r"回到(?:开头|引言|前文|上文|前面|上述)的?(?:假设|例子|例证|案例|情形|情境)")
EXAMPLE = re.compile(
    r"例如|举例|示例|比如|假[定设]|算例|案例|构造|设有|以.{1,22}为例|一[名位户家].{1,13}(?:在|从|分|有|到|前)"
)


def grounding_checks(text, section, example_id):
    """Prompt for an evidence check. Never turn a cue into a finding about authorship."""
    notes = []
    if CALLBACK.search(text):
        if example_id is None:
            notes.append("回指待核。前文未识别到所说的例子或假设，确认是否删掉了前提，勿补造例子。")
        else:
            notes.append(
                f"再次举例。先回看第 {example_id} 段等可能的出处，确认对象、条件一致且后文补充了推论。"
            )
    if (
        re.search(r"存量|期末|年末", text)
        and re.search(r"净增|增量|新投产|新增", text)
        and re.search(r"份额|占比|比重|分母|占到", text)
    ):
        notes.append("分母核对。标明期末总量和期间净变化，各自对齐分子与时点。若已写清，保留原句。")
    if (
        re.search(r"达标|合格|入选|通过", text)
        and re.search(r"前测|后测|两次|前后", text)
        and re.search(r"新增|转为|新达标|净增|配对|名单", text)
    ):
        notes.append(
            "名单变化。核实是否有逐人配对，区分净增与新进入的人数，只有汇总时说明可确定的范围。"
        )
    if re.search(r"平均|均值|均数", text) and re.search(r"逾期|超时|迟到|超标|按时", text):
        notes.append("均值与达标情况分开核对。写清平均对象、判定边界及哪些对象承担了变化。")
    if re.search(r"峰值|阈值|越阈|检出", text) and re.search(r"脉冲|采样|窗口", text):
        if ABSTRACT.match(text) or re.search(r"边界|适用|选择|讨论", section):
            notes.append("判定条件。区分输出存在与实际触发，核对输入假设、窗口、阈值和等号归属。")
    if re.search(r"覆盖率|覆盖范围|可达", text) and re.search(
        r"严格小于|计入覆盖|等于上限|距离上限", text
    ):
        notes.append("覆盖口径。检查按点还是按户计数，以及距离恰等于界限时是否纳入。")
    return notes


def style_checks(rows):
    recurring = defaultdict(list)
    accounting = defaultdict(list)
    hits = []
    method_divisions = []
    title = next((r["text"] for r in rows if not r["included"] and r["id"] == 1), "")
    example_id = opening_example_id = None
    body_index = 0
    for row in rows:
        if not row["included"]:
            continue
        number, text = row["id"], row["text"]
        prose = draft_match.QUOTED.sub(" ", text).strip()
        checks = manuscript.signals(prose)
        anchor = opening_example_id if re.search(r"回到(?:开头|引言)", prose) else example_id
        for cue in grounding_checks(prose, row["section"], anchor):
            if cue.startswith(("再次举例", "回指待核")):
                checks.append(cue)
            else:
                accounting[cue].append(number)
        if not ABSTRACT.match(prose):
            body_index += 1
            if EXAMPLE.search(prose):
                example_id = number
                if body_index <= 2 or re.search(r"引言|问题的提出", row["section"]):
                    opening_example_id = number
        if (
            ABSTRACT.match(prose)
            and re.search(r"如何|何以|能否|是否|[？?]", title)
            and re.search(r"[？?]", re.split(r"[。！]", prose, maxsplit=1)[0])
        ):
            checks.append("标题已提问，摘要开头也在提问。若问题相同，可直接报告对象、条件与发现。")
        if (
            re.search(r"讨论|结论|结语|小结", row["section"])
            and len(
                set(
                    re.findall(
                        r"综上所述|总而言之|由此可见|需要指出的是|值得注意的是|不难发现|因此|总的来说",
                        prose,
                    )
                )
            )
            >= 2
        ):
            checks.append(
                "结尾多次提示读者。检查哪一句回答了问题、哪一句补充限制，不要删掉反例或证据条件。"
            )
        if (
            re.search(r"同一批|同一组|同一人|逐人|个体|同一[位名]|是否为同一", prose)
            and re.search(r"去重|人次|人数|记录|样本", prose)
            and re.search(r"两[期年轮]|跨[期年]|前后|同期|追踪|跟踪|上期|基期|每年|全年", prose)
        ):
            checks.append("跨期个体比较。确认计数单位、能否配对及样本构成。已写清限制时保留原句。")
        if (
            re.search(r"舍入|取整|保留.{0,3}位小数|小数点后|列示精度", prose)
            and re.search(r"增幅|降幅|同比|环比|增长率|增速", prose)
            and re.search(r"\d+(?:\.\d+)?\s*(?:[%％]|个百分点)", prose)
        ):
            checks.append(
                "列示精度。区分原表增速和反推值，检查舍入假设、百分比与百分点。先核算再解释差异。"
            )
        if DIVISION.search(prose):
            if (
                re.search(r"方法|研究设计|计算原理", row["section"])
                and len(DIVISION.findall(prose)) >= 2
            ):
                method_divisions.append(row)
            elif re.search(r"结果|发现|讨论", row["section"]) and re.search(r"\d", prose):
                for previous in reversed(method_divisions[-5:]):
                    if previous["section"] == row["section"]:
                        continue
                    shared = any(
                        s in prose[:1000]
                        for s in re.findall(r"(?=([\u3400-\u9fff]{3}))", previous["text"][:1000])
                        if s not in {"的比值", "作分母", "为分母"}
                    )
                    if shared:
                        checks.append(
                            f"与第 {previous['id']} 段均解释比值。核对是否为同一运算，方法交代口径，结果保留代入值和新发现。"
                        )
                        break
        for left, right in draft_match.sentences(prose):
            sentence = prose[left:right]
            marker = GENERAL.search(sentence)
            if marker and not draft_match.CITATION.search(sentence):
                checks.append("本句归因待核：" + marker.group())
        for pattern, label in PATTERNS:
            if re.search(pattern, prose):
                recurring[("structure", label)].append(number)
        compact = re.sub(r"\s+", "", prose)
        if len(compact) >= 14:
            recurring[("opening", compact[:7])].append(number)
            recurring[("ending", compact[-9:])].append(number)
        if checks:
            hits.append(
                dict(
                    paragraph=number,
                    scope="style",
                    method="wording",
                    signals=list(dict.fromkeys(checks)),
                )
            )
    for cue, ids in accounting.items():
        hint = next((hit for hit in hits if hit["paragraph"] == ids[0]), None)
        if hint is None:
            hint = dict(paragraph=ids[0], scope="style", method="wording", signals=[])
            hits.append(hint)
        related = "、".join(map(str, ids[1:9]))
        suffix = "等" if len(ids) > 9 else ""
        hint["signals"].append(cue + (f" 对照第 {related} 段{suffix}。" if related else ""))
    seen = set()
    for (method, label), numbers in recurring.items():
        if len(numbers) < 3 or tuple(numbers) in seen:
            continue
        seen.add(tuple(numbers))
        hits.append(
            dict(
                paragraph=numbers[0],
                paragraphs=numbers,
                method=method,
                scope="style",
                pattern=label,
            )
        )
    return hits


def analyze(rows, case):
    options = case["meta"]["options"]
    notes = set(case["notes"])
    included = [row for row in rows if row["included"]]
    coverage = dict(
        included=len(included),
        local_only=sum(bool(row["skip"]) for row in included),
        excluded=dict(Counter(row["skip"] for row in rows if not row["included"])),
    )
    if not included:
        notes.add("原稿无可分析的正文，不能据此判断写作质量。")
    if "推定首行标题" in coverage["excluded"]:
        notes.add("按标题排除了独立首行。若它属于正文，请在预检与写回时都加 --first-line body。")
    if coverage["local_only"]:
        notes.add("混合格式或含分页、校对标记的正文只能局部修改，不整段覆盖。")
    findings = []
    metrics = {}
    if options["mode"] != "style":
        metrics, findings = draft_match.inspect(
            rows, case["references"], options["window"], options["terms"], notes
        )
    if options["mode"] != "repetition":
        style = style_checks(rows)
        findings.extend(style)
        metrics["style"] = dict(
            paragraphs=len(
                {number for item in style for number in item.get("paragraphs", [item["paragraph"]])}
            ),
            groups=sum(item["method"] != "wording" for item in style),
        )
    findings.sort(key=lambda item: (item["paragraph"], item["scope"], item.get("start", 0)))
    return dict(
        coverage=coverage, metrics=metrics, findings=findings, notes=sorted(notes), paragraphs=rows
    )


def local_segments(part, edit, terms):
    from align import restriction

    segments = edit.get("segments")
    number = edit["id"]
    if (
        not isinstance(segments, list)
        or not segments
        or "after" in edit
        or not part.nodes
        or part.skip not in LOCAL_ONLY | {""}
        or edit["before"] != part.text
    ):
        raise ValueError(f"第 {number} 段不符合 Word 局部修改条件，请检查格式和原文")
    intervals = []
    ranges = bands(part)
    for segment in segments:
        original, new = segment["before"], segment["after"]
        if (
            not isinstance(original, str)
            or not original.strip()
            or not isinstance(new, str)
            or not new.strip()
            or new == original
            or new.splitlines() != [new]
        ):
            raise ValueError(f"第 {number} 段局部修改必须是有变化的非空单行")
        left = part.text.find(original)
        right = left + len(original)
        if left < 0 or part.text.find(original, left + 1) >= 0:
            raise ValueError(f"第 {number} 段局部原文没有唯一匹配")
        if restriction(part, left, right) or not any(
            start <= left and right <= end for start, end in ranges
        ):
            raise ValueError(f"第 {number} 段选区跨格式、校对或分页边界")
        manuscript.validate(original, new, terms)
        intervals.append((left, right, new))
    updated = part.text
    boundary = len(updated)
    for left, right, new in sorted(intervals, reverse=True):
        if right > boundary:
            raise ValueError(f"第 {number} 段局部选区重叠")
        updated = updated[:left] + new + updated[right:]
        boundary = left
    if updated == part.text:
        raise ValueError(f"第 {number} 段没有实质变化")
    note = manuscript.validate(part.text, updated, terms)
    return intervals, dict(
        id=number, before=part.text, after=updated, reason=edit["reason"], note=note
    )


def prepare_edits(case, plan):
    edits = plan.get("edits")
    if not isinstance(edits, list) or not edits:
        raise ValueError("请提供已复核的修改项")
    seen, whole, local, changes = set(), [], {}, []
    terms = case["meta"]["options"]["terms"]
    for edit in edits:
        number = edit["id"]
        if type(number) is not int or not 1 <= number <= len(case["parts"]) or number in seen:
            raise ValueError("段号无效或重复")
        seen.add(number)
        if not isinstance(edit.get("reason"), str) or not edit["reason"].strip():
            raise ValueError(f"第 {number} 段缺少实质修改理由")
        if "segments" in edit:
            local[number], change = local_segments(case["parts"][number - 1], edit, terms)
            changes.append(change)
        else:
            whole.append(edit)
    replacements = {}
    if whole:
        stamp = case["meta"]["sha256"]
        replacements, normal = manuscript.plan(
            case["parts"], dict(sha256=stamp, edits=whole), stamp, terms
        )
        changes.extend(normal)
    return replacements, local, sorted(changes, key=lambda change: change["id"])


def numeric_contexts(text):
    clean = draft_match.CITATION.sub(" ", text)
    groups = []
    for match in re.finditer(r"\d+(?:\.\d+)?", clean):
        prefix = re.split(
            r"[\d。；，,：:！？、\n]", clean[max(0, match.start() - 22) : match.start()]
        )[-1]
        prefix = re.sub(r"^(?:而|其中|相比之下|分别|仅有|有|共|为)", "", prefix.strip())
        grams = set()
        for phrase in re.findall(r"[\u3400-\u9fff]{2,}", prefix):
            grams.update(phrase[pos : pos + 2] for pos in range(len(phrase) - 1))
        groups.append(
            grams
            - {
                "结果",
                "记录",
                "共有",
                "使用",
                "仍有",
                "测得",
                "达到",
                "统计",
                "数量",
                "分别",
                "平均",
            }
        )
    return groups


def exchanged_values(original, revised):
    old, new = numeric_contexts(original), numeric_contexts(revised)
    if len(old) != len(new) or not 2 <= len(old) <= 60:
        return False
    for index, first in enumerate(old):
        for other in range(index + 1, len(old)):
            left = (first - old[other]) & (new[other] - new[index])
            right = (old[other] - first) & (new[index] - new[other])
            if (
                left
                and right
                and not ((first - old[other]) & new[index] or (old[other] - first) & new[other])
            ):
                return True
    return False


def review(case, plan=None):
    before = analyze(case["rows"], case)
    data = dict(**case["meta"], draft_sha256=case["draft_sha256"], before=before)
    if plan is None:
        return data, None
    if not isinstance(plan, dict) or plan.get("draft_sha256") != case["draft_sha256"]:
        raise ValueError("原稿、资料、参数或脚本版本与预检不一致，重新预检后核对计划")
    replacements, local, changes = prepare_edits(case, plan)
    for change in changes:
        if any(ord(char) < 32 and char != "\t" for char in change["after"]):
            raise ValueError("修改含控制字符，请核对原文和计划")
        if draft_match.QUOTED.findall(change["before"]) != draft_match.QUOTED.findall(
            change["after"]
        ):
            raise ValueError("引语或题名发生变化，请保留原话")
        if exchanged_values(change["before"], change["after"]):
            raise ValueError(f"第 {change['id']} 段的数值对应对象疑似对调，请核实后再改")
        if change["note"]:
            markers = [
                re.findall(manuscript.QUALIFIERS, change[side].replace("不断", ""))
                for side in ("before", "after")
            ]
            if markers[0] == markers[1]:
                change["note"] = ""
        invisible = r"[\u200b\u2060\ufeff]"
        if re.findall(invisible, change["before"]) != re.findall(invisible, change["after"]):
            raise ValueError("不可见分隔符发生变化，请核对来源及格式")
        if len(re.findall(r"\d+(?:\.\d+)?", draft_match.CITATION.sub("", change["after"]))) > 1:
            change["note"] = (
                change["note"] + "　" if change["note"] else ""
            ) + "需复核：逐个数字核对所属对象和单位"
    if local:
        from align import patch_word

        for number, intervals in local.items():
            for left, right, new in sorted(intervals, reverse=True):
                patch_word(case["parts"][number - 1], left, right, new)
    revised = manuscript.save(case["raw"], case["parts"], case["tree"], replacements)
    checked, parts, _ = paragraphs(
        revised, Path(data["name"]).suffix.lower(), data["options"].get("first_line", "auto")
    )
    revised_text = {change["id"]: change["after"] for change in changes}
    expected = [revised_text.get(index, part.text) for index, part in enumerate(case["parts"], 1)]
    if [part.text for part in parts] != expected:
        raise ValueError("回读正文与计划不一致，停止写入")
    if [(row["id"], row["included"], row["skip"]) for row in checked] != [
        (row["id"], row["included"], row["skip"]) for row in case["rows"]
    ]:
        raise ValueError("改稿改变了可比段落范围，请核对标题、标记及正文结构")
    after = analyze(checked, case)
    edited = {change["id"] for change in changes if change["before"] != change["after"]}
    kept = [r["id"] for r in checked if r["included"] and r["id"] not in edited]
    reminders = []
    if len(edited) >= 3 and not kept:
        reminders.append(
            "全部纳入段落都有改动。回看清楚的定义、引文和推导，撤回只有换词、没有实质理由的改动。"
        )
    earliest = min(edited, default=float("inf"))
    for row in checked:
        if row["included"] and CALLBACK.search(draft_match.QUOTED.sub(" ", row["text"])):
            if row["id"] >= earliest:
                reminders.append(
                    f"第 {row['id']} 段回指前文。连读两处，确认例子仍在，人物、条件和结论一致。"
                )
    data.update(
        changes=changes,
        after=after,
        revised_sha256=digest(revised),
        edit_scope=dict(changed=sorted(edited), retained=kept, reminders=reminders),
    )
    return data, revised


def run(args):
    applying = args.command == "apply"
    outputs = [path for path in (args.output, args.audit, args.html) if path]
    if args.mode == "style" and args.source:
        raise ValueError("仅检查表达时不用 --source，如需一同比对请选 both")
    if not 5 <= args.window <= 100:
        raise ValueError("--window 范围为 5 至 100")
    if args.manuscript.suffix.lower() not in TEXT:
        raise ValueError("原稿仅接收 DOCX、UTF-8 TXT 或 Markdown")
    if applying != bool(args.plan) or (not applying and args.audit):
        raise ValueError("check 输出 JSON，apply 必须提供 --plan，可另用 --audit 输出复核 JSON")
    if args.output.suffix.lower() != (args.manuscript.suffix.lower() if applying else ".json"):
        raise ValueError("check 写入 .json，apply 写入与原稿同格式的新文件")
    if (args.audit and args.audit.suffix.lower() != ".json") or (
        args.html and args.html.suffix.lower() != ".html"
    ):
        raise ValueError("复核清单请用 .json，阅读页请用 .html")
    if len(set(path.resolve() for path in outputs)) != len(outputs):
        raise ValueError("输出路径重复")
    for path in outputs:
        if path.exists() or path.is_symlink() or not path.parent.is_dir():
            raise ValueError(f"目标已存在或目录不可用：{path}")
    options = dict(
        mode=args.mode,
        window=args.window,
        first_line=args.first_line,
        terms=sorted(set(filter(None, args.term))),
    )
    case = inputs(args.manuscript, args.source, options)
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig")) if applying else None
    if applying and not isinstance(plan, dict):
        raise ValueError("修改计划必须是对象")
    data, revised = review(case, plan)
    if args.html:
        from draft_page import render

        page = render(data)
    if not applying or args.audit:
        record = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    if applying and digest(args.manuscript.read_bytes()) != data["sha256"]:
        raise ValueError("处理期间原稿发生变化，未保存")
    for path, source in zip(args.source, data["sources"]):
        if applying and digest(path.read_bytes()) != source["sha256"]:
            raise ValueError("处理期间资料发生变化，未保存")
    with args.output.open("xb") as handle:
        handle.write(revised if applying else record)
    if args.audit:
        with args.audit.open("xb") as handle:
            handle.write(record)
    if args.html:
        with args.html.open("xb") as handle:
            handle.write(page)
    if applying:
        print(f"已回读 {len(data['changes'])} 处修改。")
        for change in data["changes"]:
            if change["note"]:
                print(f"第 {change['id']} 段 · {change['note']}")
    for step, label in [("before", "原稿"), ("after", "改稿")]:
        if step not in data:
            continue
        report = data[step]
        print(
            f"{label} · 纳入 {report['coverage']['included']} 段，{len(report['notes'])} 条范围提示"
        )
        for key, name in [("internal", "文内后出现"), ("sources", "与指定资料")]:
            metric = report["metrics"].get(key)
            if metric:
                ratio = (
                    "不可计算"
                    if metric["matched"] is None
                    else f"{metric['matched']}/{metric['total']} 字"
                )
                topic = f"，同题邻句 {metric['topic_pairs']} 处" if key == "internal" else ""
                print(f"{name} · 连续重合 {ratio}，近似句候选 {metric['near_pairs']} 处{topic}")
        if "style" in report["metrics"]:
            print(f"表达线索涉及 {report['metrics']['style']['paragraphs']} 段")
    print("仅为本地审读线索，不能换算成平台 AI 率或查重率。")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=("check", "apply"))
    parser.add_argument("manuscript", type=Path)
    parser.add_argument(
        "--source", action="append", default=[], type=Path, help="指定比对资料，可重复"
    )
    parser.add_argument("--mode", choices=("both", "style", "repetition"), default="both")
    parser.add_argument("--window", type=int, default=13)
    parser.add_argument(
        "--first-line",
        choices=("auto", "title", "body"),
        default="auto",
        help="纯文本和 Markdown 独立首行的处理方式",
    )
    parser.add_argument("--term", action="append", default=[])
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--html", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    run(parser.parse_args())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, ImportError, zipfile.BadZipFile) as error:
        sys.exit(f"处理失败：{error}")
