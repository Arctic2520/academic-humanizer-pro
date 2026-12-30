"""Local literal spans and lexical sentence pairs. No classifier or remote lookup."""

from array import array
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
import re
import unicodedata

from manuscript import normalized

MIN_SENTENCE = 12
MAX_SENTENCE = 500
DICE_LIMIT = 0.58
POSTINGS = 96
SEEDS = 24
PER_BLOCK = 6

QUOTED = re.compile(
    r'“[^”\n]+”|‘[^’\n]+’|「[^」\n]+」|『[^』\n]+』|"[^"\n]+"|《[^》\n]+》'
)
CITATION = re.compile(
    r"\[(?:[\d\s,，;；、—–~-]+|[@^][^\]\n]+)\]|【[\d\s,，;；、—–~-]+】"
    r"|[（(][^()（）\n]{0,60}?(?:19|20)\d{2}[a-z]?[^()（）\n]{0,18}[）)]"
)
BOUNDARY = re.compile(r'[。！？!?；;]+[”’」』"]?(?:\[[\d\s,，、—–~-]+\])?|\.(?=\s|$)')
RELATIONS = (
    (
        "数量记录",
        r"统计|计数|记录|清点|登记|调查|核算|测算|计入|收集|获取|计算",
        r"总量|总计|总数|数量|多少|数目|占比|比例|共有|人数|频次|次数|均值|平均值|总共",
    ),
    (
        "原因调查",
        r"追问|询问|了解|调查(?!员)|(?<![疑访])问(?!题)",
        r"原因|为何|为什么|机制|缘由|动机|理由",
    ),
    (
        "原因解释",
        r"解释|说明|判定|确定|判断|查明|分析",
        r"原因|为何|为什么|机制|缘由|动机|理由",
    ),
    (
        "观察范围",
        r"仅|只|限于|局限",
        r"涵盖|涉及|覆盖|包括|集中于|限定|考察|适用|针对|限于",
    ),
    (
        "组间比较",
        r"比较|对比|对照|比较过|检验|分析|评估",
        r"差异|不同|区别|差别|相同|异同",
    ),
)
FUNCTION_WORDS = re.compile(
    r"我们|本文|现有|本次|各个|数据|结果|这次|之间|可以|是否|两个|各自|进行|另外|分别|现场|实际|能够|已经|没有|尚未|不能|无法|问题|研究|以及|有关"
)


@dataclass(slots=True)
class Block:
    row: dict
    label: str
    clean: str
    offsets: array

    def bounds(self, start, end):
        return self.offsets[start], self.offsets[end - 1] + 1

    def phrase(self, start, end):
        left, right = self.bounds(start, end)
        return self.row["text"][left:right]


def block(row, name):
    letters = []
    offsets = array("I")
    for index, original in enumerate(row["text"]):
        for token in unicodedata.normalize("NFKC", original).casefold():
            if token.isalnum():
                letters.append(token)
                offsets.append(index)
    label = f"{name} · " + (
        f"第 {row['page']} 页" if "page" in row else f"第 {row['id']} 段"
    )
    return Block(row, label, "".join(letters), offsets)


def sentences(text):
    start = 0
    for match in BOUNDARY.finditer(text):
        yield start, match.end()
        start = match.end()
    if start < len(text):
        yield start, len(text)


def provenance(text, left, right, terms):
    segment = text[left:right]
    for quoted in QUOTED.finditer(text):
        if quoted.start() <= left and right <= quoted.end():
            return "原话或题名"
        if max(left, quoted.start()) < min(right, quoted.end()):
            return "涉及引语或题名"
    if any(
        normalized(segment) and normalized(segment) in normalized(term)
        for term in terms
    ):
        return "保护术语"
    for start, end in sentences(text):
        if start <= left < end:
            if CITATION.search(text[start:end]):
                return "本句有引注线索"
            break
    return "本句未见常见引注"


NUMBER = re.compile(r"[+\-−]?\d+(?:,\d{3})*(?:\.\d+)?(?:[Ee][+\-−]?\d+)?[%％‰]?")


def reordered_values(first, second):
    """A lexical match can preserve all quantities but assign them to other groups."""

    def values(text):
        prose = unicodedata.normalize("NFKC", CITATION.sub(" ", text))
        return NUMBER.findall(prose)

    a, b = values(first), values(second)
    return len(a) > 1 and a != b and Counter(a) == Counter(b)


def cut_value(text, left, right):
    # Look only at the edges. A match can end at the first digit of a longer quantity.
    for boundary in (left, right):
        if 0 < boundary < len(text):
            fragment = text[max(0, boundary - 64) : boundary + 64]
            pos = min(64, boundary)
            if any(m.start() < pos < m.end() for m in NUMBER.finditer(fragment)):
                return True
    return False


def caution(first, second):
    def features(text):
        return re.findall(
            r"[+\-−]?\d+(?:\.\d+)?%?|尚未|没有|未|不能|无|不|仅|增加|减少|提高|降低|上升|下降|显著|可能|导致",
            CITATION.sub("", text),
        )

    return features(first) != features(second)


def add_example(
    items, scope, target, left, right, origin, source_text, terms, method, **extra
):
    text = target.row["text"]
    fragment = text[left:right]
    kind = provenance(text, left, right, terms)
    order_changed = method != "literal" and reordered_values(fragment, source_text)
    origin_cut = extra.pop("origin_cut", False)
    cut = method == "literal" and (origin_cut or cut_value(text, left, right))
    example = dict(
        scope=scope,
        method=method,
        paragraph=target.row["id"],
        start=left,
        end=right,
        excerpt=fragment,
        origin=origin.label,
        source_excerpt=source_text,
        context=kind,
        verify_facts=order_changed or cut or caution(fragment, source_text),
        reordered_values=order_changed,
        partial_number=cut,
        **extra,
    )
    if scope == "internal":
        example["origin_paragraph"] = origin.row["id"]
        example["cross_section"] = target.row.get("section") != origin.row.get(
            "section"
        )
    items.append(example)


def exact(targets, sources, scope, width, terms, items):
    external = scope == "sources"
    total = sum(len(target.clean) for target in targets)
    usable = any(len(target.clean) >= width for target in targets)
    if external:
        usable = usable and any(len(other.clean) >= width for other in sources)
    summary = dict(matched=None, total=total, spans=0, paragraphs=0, longest=0)
    if not usable:
        return summary
    origins = {}
    if external:
        wanted = {
            target.clean[start : start + width]
            for target in targets
            for start in range(len(target.clean) - width + 1)
        }
        for other in sources:
            for offset in range(len(other.clean) - width + 1):
                token = other.clean[offset : offset + width]
                if token in wanted:
                    origins[token] = (other, offset)
                    wanted.remove(token)
            if not wanted:
                break
    summary["matched"] = 0
    for target in targets:
        spans = []
        for start in range(len(target.clean) - width + 1):
            token = target.clean[start : start + width]
            first = origins.get(token)
            if not first:
                if not external:
                    origins[token] = (target, start)
                continue
            origin, offset = first
            if origin is target and start - offset < width:
                continue
            if spans and start <= spans[-1][1]:
                spans[-1][1] = start + width
            else:
                spans.append([start, start + width, origin, offset])
        if not spans:
            continue
        summary["paragraphs"] += 1
        summary["spans"] += len(spans)
        for rank, (start, end, origin, offset) in enumerate(
            sorted(spans, key=lambda span: span[0] - span[1])
        ):
            size = end - start
            summary["matched"] += size
            summary["longest"] = max(size, summary["longest"])
            if rank >= PER_BLOCK:
                continue
            length = width
            while (
                length < size
                and offset + length < len(origin.clean)
                and target.clean[start + length] == origin.clean[offset + length]
                and (origin is not target or offset + length < start)
            ):
                length += 1
            left, right = target.bounds(start, start + length)
            old_left, old_right = origin.bounds(offset, offset + length)
            add_example(
                items,
                scope,
                target,
                left,
                right,
                origin,
                origin.phrase(offset, offset + length),
                terms,
                "literal",
                origin_cut=cut_value(origin.row["text"], old_left, old_right),
                union_length=size,
                witness_length=length,
            )
    return summary


def sentence_rows(blocks, notes):
    for part in blocks:
        text = part.row["text"]
        for start, end in sentences(text):
            value = text[start:end]
            clean = normalized(CITATION.sub("", value))
            if len(clean) > MAX_SENTENCE:
                notes.add(
                    f"超过 {MAX_SENTENCE} 字的长句跳过近似句检索，连续重合仍保留。"
                )
                continue
            if len(clean) < MIN_SENTENCE:
                continue
            pairs = frozenset(clean[pos : pos + 2] for pos in range(len(clean) - 1))
            if len(pairs) < 7:
                continue
            left = start + len(value) - len(value.lstrip())
            right = start + len(value.rstrip())
            yield part, left, right, clean, pairs


def closest(entry, pool, literal_origins):
    target, left, right, text, pairs = entry
    seeds = sorted(
        (pair for pair in pairs if pair in pool),
        key=lambda pair: (len(pool[pair]), pair),
    )
    seen = set()
    best, best_score = None, 0
    for pair in seeds[:SEEDS]:
        for original in pool[pair]:
            if id(original) in seen:
                continue
            seen.add(id(original))
            origin, start, end, clean, other = original
            if origin.label in literal_origins:
                continue
            if text == clean or max(len(clean), len(text)) > 2 * min(
                len(clean), len(text)
            ):
                continue
            score = 2 * len(pairs & other) / (len(pairs) + len(other))
            if score >= DICE_LIMIT and score > best_score:
                best, best_score = (origin, start, end), score
    return best, best_score


def nearby(targets, sources, scope, terms, items, notes):
    pool = defaultdict(lambda: deque(maxlen=POSTINGS))
    literal = defaultdict(list)
    for example in items:
        if example["scope"] == scope and example["method"] == "literal":
            literal[example["paragraph"]].append(example)

    def index(entry):
        for pair in entry[-1]:
            if len(pool[pair]) == POSTINGS:
                notes.add("个别常用字对的候选过多，近似检索只保留较近的候选。")
            pool[pair].append(entry)

    if scope == "sources":
        for entry in sentence_rows(sources, notes):
            index(entry)
    count = 0
    per_paragraph = Counter()
    for entry in sentence_rows(targets, notes):
        target, left, right, text, pairs = entry
        literal_origins = {
            item["origin"]
            for item in literal[target.row["id"]]
            if item["start"] < right and item["end"] > left
        }
        best, score = closest(entry, pool, literal_origins)
        if best:
            count += 1
            number = target.row["id"]
            per_paragraph[number] += 1
            if per_paragraph[number] <= PER_BLOCK:
                origin, start, end = best
                first = origin.row["text"][start:end]
                add_example(
                    items,
                    scope,
                    target,
                    left,
                    right,
                    origin,
                    first,
                    terms,
                    "near",
                    dice=round(score, 4),
                )
        if scope == "internal":
            index(entry)
    return count


def relation(text):
    prose = CITATION.sub(" ", QUOTED.sub(" ", text))
    for family, action, focus in RELATIONS:
        if not re.search(action, prose) or not re.search(focus, prose):
            continue
        stripped = re.sub(action + "|" + focus, " ", FUNCTION_WORDS.sub(" ", prose))
        words = re.findall(r"[\u3400-\u9fff]{2,}", stripped)
        anchors = {
            phrase[start : start + 2]
            for phrase in words
            for start in range(len(phrase) - 1)
        }
        if anchors:
            return family, anchors
    return None, set()


def nearby_topics(targets, terms, items):
    seen = deque(maxlen=4)
    already = defaultdict(list)
    count = 0
    listed = Counter()
    for example in items:
        if example["scope"] == "internal":
            already[example["paragraph"]].append((example["start"], example["end"]))
    for part in targets:
        number = part.row["id"]
        text = part.row["text"]
        for left, right in sentences(text):
            fragment = text[left:right]
            if not 8 <= len(fragment) <= MAX_SENTENCE:
                continue
            family, anchors = relation(fragment)
            if family and not any(
                begin < right and end > left for begin, end in already[number]
            ):
                for origin, sentence, other_family, other_anchors in reversed(seen):
                    if (
                        number - origin.row["id"] > 3
                        or family != other_family
                        or not anchors & other_anchors
                    ):
                        continue
                    if origin.row["section"] != part.row["section"]:
                        continue
                    count += 1
                    listed[number] += 1
                    if listed[number] <= PER_BLOCK:
                        add_example(
                            items,
                            "internal",
                            part,
                            left,
                            right,
                            origin,
                            sentence,
                            terms,
                            "topic",
                            relation=family,
                        )
                    break
            seen.append((part, fragment, family, anchors))
    return count


def inspect(rows, references, width, terms, notes):
    targets = [block(row, "本文") for row in rows if row["included"]]
    sources = []
    for reference in references:
        material = [
            block(row, reference["name"])
            for row in reference["rows"]
            if row["included"]
        ]
        if not any(len(item.clean) >= width for item in material):
            notes.add(
                f"{reference['name']} 没有满足连续窗口的可用段落，请核实资料范围。"
            )
        sources.extend(material)
    details, metrics = [], {}
    for scope in ("internal", "sources") if references else ("internal",):
        summary = exact(targets, sources, scope, width, terms, details)
        summary["near_pairs"] = nearby(targets, sources, scope, terms, details, notes)
        if scope == "internal":
            summary["topic_pairs"] = nearby_topics(targets, terms, details)
        metrics[scope] = summary
        if summary["matched"] is None:
            notes.add("有范围缺少足够长的可比正文，连续重合记作不可计算。")
        if summary["spans"] + summary["near_pairs"] + summary.get(
            "topic_pairs", 0
        ) > sum(item["scope"] == scope for item in details):
            notes.add(f"每段每类最多列 {PER_BLOCK} 个例子，合计仍按全部命中统计。")
    return metrics, details
