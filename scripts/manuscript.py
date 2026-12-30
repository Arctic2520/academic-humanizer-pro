"""Local manuscript inspection and exact, checked edits. Python 3.10+."""

import argparse
import hashlib
import io
import json
import re
import sys
import unicodedata
import zipfile
from collections import Counter
from dataclasses import dataclass
from html import escape
from pathlib import Path


RULES = {
    '宽泛背景': r'随着.{1,22}(?:不断|快速|飞速|蓬勃|迅速)发展|在当今.{0,12}(?:时代|社会|背景下)',
    '提示语代替论证': r'值得(?:我们)?(?:注意|指出|一提)的是|众所周知|不难(?:发现|看出)|毋庸置疑',
    '评价缺少落点': r'具有.{0,10}(?:重要|深远|重大).{0,8}意义|发挥着?至关重要的作用|广阔的应用前景|提供了?(?:新的思路|有力支撑|坚实基础)',
    '核对归因': r'(?:大量|相关|已有|诸多)研究(?:均)?(?:表明|指出|显示)|学者们普遍认为',
    '核对证据强度': r'充分(?:证明|说明)|必然导致|彻底解决|显著(?:提高|提升|改善|降低)|极大地',
    '动词被包裹': r'对[^，。；：、]{1,14}进行(?:了)?(?:分析|研究|探讨|采集|处理|计算|测试|设计|比较)|从而实现(?:了)?对',
    '对话或草稿残留': r'作为(?:一个|一名)?(?:AI|语言模型)|希望以上|如果你需要|以下是.{0,15}(?:润色|改写|优化)后的',
}
LOCKS = {
    '引文或标记': r'\[[\d\s,，、;；—–~-]+\]|【[\d\s,，、—–~-]+】|[（(][^()（）\n]{1,60}?(?:19|20)\d{2}[a-z]?[）)]|“[^”\n]+”|「[^」\n]+」|"[^"\n]+"|《[^》]+》',
    '图表公式': r'(?:图|(?<!代)表|式|公式|Fig\.|Table|Eq\.)\s*[（(]?\d+(?:[.\-–]\d+)*[）)]?|\$+[^$\n]+\$+|\\\(.+?\\\)|\\[a-zA-Z]+(?:\[[^\]]+\])?\{[^{}]+\}',
    '数值及单位': r'(?:[Pp]\s*)?(?:[<>=≤≥±≈≠]+\s*)?[+−-]?\d+(?:[,.]\d+)*(?:[Ee][+−-]?\d+)?(?:[ \t]*(?:个百分点|小时|分钟|毫秒|千克|厘米|毫米|千米|平方米|摄氏度|像素|样本|组|次|例|秒|天|岁|人|篇|年|月|日|台|米|克|[a-zA-ZμµΩ°℃%％‰²³/]+))?',
    '标识符': r'[a-zA-Z][a-zA-Z0-9_+.-]*(?:/[a-zA-Z0-9_+-]+)*',
    '链接或代码': r'`[^`]+`|!?\[[^\]]*\]\([^)]+\)|\[(?:@|\^)[^\]]+\]|https?://[^\s，。；）]+',
}
EXTRA_UNITS = re.compile(
    r"(?<![\d.])\d+(?:\.\d+)?\s*(?:(?:万亿|亿|万|千)\s*)?"
    r"(?:千瓦时|千瓦|兆瓦时|兆瓦|赫兹|人次|册次|车次|户次|台次|个百分点|元|小时|分钟|毫秒|平方米|千米|公里|厘米|毫米|千克|摄氏度|种类|分贝|公顷|公升|毫升|"
    r"[单张把个只台人次件间页行项份条辆家本组名位篇年月日天克米秒种户所批片套例班轮节处幅座支棵箱层架颗枚笔门段楼校章题场升册倍吨])"
    r"|(?<![\d.])\d+(?:\.\d+)?\s*(?:万亿|亿|万|千)"
)
PERCENT_DIRECTION = re.compile(
    r"(上升|上涨|增加|增长|升高|提高|上调|增幅|涨幅|升幅|下降|下跌|减少|降低|下调|回落|降幅|跌幅)"
    r"(?:了|幅度|幅度为)?(?:约为|约|为|近|达)?\s*(\d+(?:\.\d+)?\s*(?:[%％]|个百分点))"
)
QUALIFIERS = r'尚未|尚不能|未能|无法|没有|可能|仅限|仅|预计|计划|拟|约|至少|至多|不超过|超过|不显著|不|未|无|相关|因果|导致|证明'
DOC = 'word/document.xml'
WORD = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
SPACE = '{http://www.w3.org/XML/1998/namespace}space'


@dataclass
class Paragraph:
    text: str
    skip: str = ''
    nodes: tuple = ()
    style: str = ''


def read_word(raw):
    from lxml import etree
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if archive.getinfo(DOC).file_size > 64000000:
            raise ValueError('正文 XML 过大，请按章处理')
        tree = etree.parse(io.BytesIO(archive.read(DOC)), etree.XMLParser(resolve_entities=False, no_network=True))
    body = tree.find(WORD + 'body')
    if body is None:
        raise ValueError('不支持该 Word 文档结构')
    paragraphs = []
    depth = 0
    for element in body.findall(WORD + 'p'):
        nodes = tuple(element.iter(WORD + 't'))
        text = ''.join(node.text or '' for node in nodes)
        style = element.find(WORD + 'pPr/' + WORD + 'pStyle')
        name = style.get(WORD + 'val', '') if style is not None else ''
        complex_content = depth or any(child.tag not in (WORD+'pPr', WORD+'r', WORD+'proofErr') for child in element)
        formats = set()
        for run in element.findall(WORD + 'r'):
            if any(child.tag not in (WORD+'t', WORD+'rPr', WORD+'lastRenderedPageBreak') for child in run):
                complex_content = True
            properties = run.find(WORD + 'rPr')
            if run.find(WORD + 't') is not None:
                formats.add(etree.tostring(properties) if properties is not None else b'')
        for field in element.iter(WORD + 'fldChar'):
            kind = field.get(WORD + 'fldCharType')
            depth = max(0, depth + (kind == 'begin') - (kind == 'end'))
        reason = '域或复杂对象' if complex_content else '混合格式' if len(formats) > 1 else ''
        if not reason and (element.find(WORD+'proofErr') is not None
                           or element.find('.//'+WORD+'lastRenderedPageBreak') is not None):
            reason = '校对或分页标记'
        paragraphs.append(Paragraph(text, reason, nodes, name))
    return paragraphs, tree


def load(raw, suffix):
    if suffix == '.docx':
        paragraphs, tree = read_word(raw)
    elif suffix in {'.txt', '.md', '.markdown'}:
        tree = None
        paragraphs = [Paragraph(line.rstrip('\r\n')) for line in raw.decode('utf-8-sig').splitlines(True)]
    else:
        raise ValueError('仅支持 UTF-8 TXT、Markdown 和 DOCX')
    tail = False
    fence = None
    for para in paragraphs:
        text = para.text.strip()
        if not text:
            para.skip = '空行'
            continue
        if tree is None and (fence or text.startswith(('```', '~~~', '$$'))):
            para.skip = '代码或公式块'
            if fence and text.startswith(fence):
                fence = None
            elif not fence and not (text.startswith('$$') and text.endswith('$$') and len(text) > 2):
                fence = '$$' if text.startswith('$$') else text[:3]
            continue
        title = re.sub(r'^[#\s\d.、一二三四五六七八九十]+', '', text).strip('* ：:')
        if re.fullmatch(r'参\s*考\s*文\s*献|references|bibliography', title, re.I):
            tail = True
        if tail:
            para.skip = '文献及后文'
        elif re.match(r'heading|标题|toc|caption|title|bibliography', para.style, re.I) or re.match(r'^(?:#|\||>|图\s*\d|表\s*\d|关键词[：:]|\[\d+\]\s*)', text) or title in {'目录','摘要','引言','结论','致谢'}:
            para.skip = '标题、题注或结构行'
    return paragraphs, tree


def save(raw, paragraphs, tree, replacements):
    if tree is None:
        lines = raw.decode('utf-8-sig').splitlines(True)
        for number, revised in replacements.items():
            original = paragraphs[number-1].text
            lines[number-1] = revised + lines[number-1][len(original):]
        return ''.join(lines).encode('utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf-8')
    from lxml import etree
    for number, revised in replacements.items():
        nodes = paragraphs[number-1].nodes
        nodes[0].text = revised
        if revised != revised.strip():
            nodes[0].set(SPACE, 'preserve')
        for node in nodes[1:]:
            node.text = ''
    result = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as original, zipfile.ZipFile(result, 'w') as target:
        for entry in original.infolist():
            payload = etree.tostring(tree, encoding='UTF-8', xml_declaration=True, standalone=True) if entry.filename == DOC else original.read(entry)
            target.writestr(entry, payload)
    return result.getvalue()


def signals(text):
    prose = re.sub(LOCKS['引文或标记'] + '|' + LOCKS['链接或代码'], '', text)
    hits = [label + '：' + match.group() for label, regex in RULES.items() if (match := re.search(regex, prose))]
    if len(re.findall(r'(?:^|[。；！？])\s*(?:首先|其次|再次|最后|此外|与此同时|综上所述)[，,]', prose)) >= 3:
        hits.append('连续列举：核实是否确有先后关系')
    return hits


def inspect(paragraphs, focus):
    rows = []
    openings = []
    def compact(text):
        return re.sub(r'\s+', '', text)

    matches = []
    if focus:
        for quote in focus.read_text(encoding='utf-8-sig').splitlines():
            if quote.strip():
                ids = [number for number, para in enumerate(paragraphs, 1) for _ in range(compact(para.text).count(compact(quote)))]
                matches.append({'quote':quote, 'ids':ids, 'status':'唯一' if len(ids)==1 else '多处' if ids else '未定位'})
    for number, para in enumerate(paragraphs, 1):
        if not para.text.strip():
            continue
        hits = [] if para.skip else signals(para.text)
        opening = compact(para.text)[:6]
        if not para.skip and len(opening) == 6 and opening in openings[-2:]:
            hits.append('邻段同起：' + opening)
        if not para.skip:
            openings.append(opening)
        rows.append({'id':number, 'text':para.text, 'skip':para.skip, 'signals':hits,
                     'focus':[index for index, item in enumerate(matches, 1) if number in item['ids']]})
    return rows, matches


def normalized(text):
    return ''.join(char for char in unicodedata.normalize('NFKC', text).casefold() if char.isalnum())


def overlap(rows, references, width):
    texts = {row['id']: normalized(row['text']) for row in rows if not row['skip']}
    total = sum(map(len, texts.values()))
    if not any(len(text) >= width for text in texts.values()):
        raise ValueError('没有足够长的可比段落，无法计算本地重合比例')
    wanted = {text[pos:pos+width] for text in texts.values() for pos in range(len(text)-width+1)}
    sources = {}
    for path in references:
        paragraphs, _ = load(path.read_bytes(), path.suffix.lower())
        comparable = False
        for number, para in enumerate(paragraphs, 1):
            if para.skip:
                continue
            text = normalized(para.text)
            comparable |= len(text) >= width
            for pos in range(len(text)-width+1):
                token = text[pos:pos+width]
                if token in wanted:
                    sources.setdefault(token, (path.name, number, pos))
        if not comparable:
            raise ValueError(f'比对资料无足够长的可用正文：{path.name}')
    matched = 0
    for row in rows:
        number = row['id']
        if number not in texts:
            continue
        text = texts[number]
        spans = []
        for pos in range(len(text)-width+1):
            token = text[pos:pos+width]
            origin = sources.get(token)
            if origin is None:
                if not references:
                    sources[token] = ('本文', number, pos)
                continue
            name, previous, offset = origin
            if not references and previous == number and pos-offset < width:
                continue
            end = pos+width
            if spans and pos <= spans[-1]['end']:
                spans[-1]['end'] = end
            else:
                spans.append({'start':pos, 'end':end, 'first_match':f'{name} 第{previous}段', 'sample':token})
        if spans:
            row['overlap'] = spans
            matched += sum(span['end']-span['start'] for span in spans)
    return {'scope':'指定资料重合' if references else '文内后出现的重复', 'width':width,
            'references':[path.name for path in references], 'matched':matched, 'total':total,
            'percent':round(100*matched/total, 2)}


def overlap_label(stats):
    return (f'本地{stats["scope"]}：{stats["matched"]}/{stats["total"]} 个规范化字符'
            f'（{stats["percent"]:.2f}%，连续 {stats["width"]} 字起）。不代表数据库查重率。')


def measures(text):
    prose = re.sub(LOCKS['引文或标记'], ' ', text)
    return [re.sub(r"\s+", "", item) for item in EXTRA_UNITS.findall(prose)]


def reversed_percentage(before, after):
    """Only block direct, unambiguous flips tied to the same occurrence of a percentage."""

    def directions(text):
        clean = re.sub(LOCKS['引文或标记'], ' ', text)
        values = {m.start(2): m[1] for m in PERCENT_DIRECTION.finditer(clean)}
        for num in re.finditer(r"\d+(?:\.\d+)?\s*(?:[%％]|个百分点)", clean):
            verb = values.get(num.start())
            yield None if not verb else verb in {
                "上升", "上涨", "增加", "增长", "升高", "提高", "上调", "增幅", "涨幅", "升幅"
            }

    return any(
        a is not None and b is not None and a != b
        for a, b in zip(directions(before), directions(after))
    )


def validate(original, revised, terms):
    if measures(original) != measures(revised):
        raise ValueError('保护内容发生变化：数字后的量词或单位')
    if reversed_percentage(original, revised):
        raise ValueError('保护内容发生变化：百分数对应的增减方向')
    issues = [label for label, pattern in LOCKS.items() if re.findall(pattern, original) != re.findall(pattern, revised)]
    issues += [term for term in terms if original.count(term) != revised.count(term)]
    if issues:
        raise ValueError('保护内容发生变化：' + '、'.join(issues))
    if re.findall(QUALIFIERS, original) != re.findall(QUALIFIERS, revised):
        return '需复核：限定、否定或因果用语有变化'
    return ''


def restrict_edits(number, before, after, matches):
    spans = []
    for item in matches:
        if item['ids'] != [number]:
            continue
        quote = item['quote'].strip()
        start = before.find(quote)
        if start >= 0 and before.find(quote, start+1) == -1:
            spans.append((start, start+len(quote)))
    if not spans:
        raise ValueError(f'第 {number} 段：没有唯一、逐字匹配的标记')
    cursor = 0
    fragments = []
    for start, end in sorted(set(spans)):
        if start < cursor:
            raise ValueError(f'第 {number} 段：请合并重叠标记')
        fragments.append(before[cursor:start])
        cursor = end
    fragments.append(before[cursor:])
    if not after.startswith(fragments[0]) or not after.endswith(fragments[-1]):
        raise ValueError(f'第 {number} 段：标记范围外的文字发生变化')
    position = len(fragments[0])
    for fragment in fragments[1:-1]:
        found = after.find(fragment, position)
        if found < 0:
            raise ValueError(f'第 {number} 段：标记之间的文字发生变化')
        position = found + len(fragment)
    if position + len(fragments[-1]) > len(after):
        raise ValueError(f'第 {number} 段：标记边界不一致')


def plan(paragraphs, payload, digest, terms, restricted=None):
    if not isinstance(payload, dict) or payload.get('sha256') != digest:
        raise ValueError('原稿版本不符，请重新定位')
    edits = payload.get('edits')
    if not isinstance(edits, list) or not edits:
        raise ValueError('edits 应为非空数组')
    replacements, changes = {}, []
    for edit in edits:
        number = edit['id']
        if type(number) is not int or not 1 <= number <= len(paragraphs) or number in replacements:
            raise ValueError(f'段号无效或重复：{number}')
        para = paragraphs[number-1]
        before, after = edit['before'], edit['after']
        if para.skip or para.text != before:
            raise ValueError(f'第 {number} 段：{para.skip or "原文不完全匹配"}')
        if not isinstance(after, str) or not after.strip() or after == before or len(after.splitlines(True)) != 1 or after.endswith(('\n','\r')):
            raise ValueError(f'第 {number} 段：必须提供有变化的非空单段文本')
        if restricted is not None:
            restrict_edits(number, before, after, restricted)
        try:
            note = validate(before, after, terms)
        except ValueError as error:
            raise ValueError(f'第 {number} 段：{error}') from error
        changes.append({'id':number,'before':before,'after':after,'reason':str(edit.get('reason','')),'note':note})
        replacements[number] = after
    return replacements, changes


def report(name, rows, matches, changes, stats=None):
    sections = []
    if changes:
        title = '中文学术写作 · 修改对照'
        paragraph_count = len({item['id'] for item in changes})
        review_count = sum(bool(item['note']) for item in changes)
        summary = f'修改 {len(changes)} 处，涉及 {paragraph_count} 段，其中 {review_count} 处有语义复核提示。'
        for item in changes:
            sections.append(f'<article><b>原稿第 {item["id"]} 段</b><div class="pair">'
                            f'<section><small>原文</small><p>{escape(item["before"])}</p></section>'
                            f'<section><small>修改稿</small><p>{escape(item["after"])}</p></section></div>'
                            f'<footer>{escape(item["reason"])}</footer><strong>{escape(item["note"])}</strong></article>')
    else:
        title = '中文学术写作 · 审阅线索'
        skipped = Counter(row['skip'] for row in rows if row['skip'])
        summary = f'可审阅 {len(rows)-sum(skipped.values())} 段，其中 {sum(bool(row["signals"]) for row in rows)} 段命中表达提示。'
        if skipped:
            summary += ' 跳过：' + '、'.join(f'{key} {count} 段' for key, count in skipped.items()) + '。'
        if stats:
            summary += '\n' + overlap_label(stats)
            if stats['references']:
                summary += '\n比对资料：' + '、'.join(stats['references'])
            summary += '\n只比对可审阅段，忽略标点和空白；重叠区间只计一次，列出每段前 5 处的首个匹配来源。'
        for index, match in enumerate(matches, 1):
            sections.append(f'<p>摘句 {index} · {match["status"]} {match["ids"]}　{escape(match["quote"])}</p>')
        for row in rows:
            if row['focus'] or row['signals'] or row.get('overlap'):
                labels = [f'摘句 {index}' for index in row['focus']] + row['signals']
                for span in row.get('overlap', [])[:5]:
                    labels.append(f'重合 {span["end"]-span["start"]} 字，起始「{span["sample"]}」→ {span["first_match"]}')
                if row['skip']:
                    labels.append('只读：' + row['skip'])
                sections.append(f'<article><b>原稿第 {row["id"]} 段</b><p>{escape(row["text"])}</p>'
                                f'<footer>{escape("　·　".join(labels))}</footer></article>')
    style = '''body{background:#f3f5f4;color:#182e31;font:16px/1.85 system-ui,sans-serif;margin:5% auto;max-width:1050px;padding:0 5%;overflow-wrap:anywhere}
    h1{font-size:clamp(23px,4vw,35px);margin:6px 0}article{background:white;padding:24px 28px;margin:22px 0;border-top:3px solid #15766e;border-radius:5px}
    b,small,footer{color:#15645f}small{display:block;font-weight:bold}strong{color:#99501b}p{white-space:pre-wrap;margin:5px 0 12px}
    .pair{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin:14px 0}.pair section+section{background:#eef7f3;padding:12px;margin:-12px 0}footer{font-size:15px;border-top:1px solid #e5e9e6;padding-top:12px}
    @media(max-width:720px){.pair{grid-template-columns:1fr}article{padding:15px}}@media print{article{break-inside:avoid}}'''
    return ('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title><style>{style}</style><body><small>{escape(name)}</small><h1>{title}</h1>'
            f'<p>{escape(summary)}</p><p>本地规则仅提示表达问题，不判断作者身份，也不代表平台 AI 率。</p>'
            + ''.join(sections) + '</body></html>').encode('utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('mode', choices=['scan','apply'])
    parser.add_argument('source', type=Path)
    parser.add_argument('-o','--output', required=True, type=Path)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--focus', type=Path)
    parser.add_argument('--only-focus', type=Path)
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--term', action='append', default=[])
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument('--self-check', action='store_true', help='检查本文内部重复')
    scope.add_argument('--compare', type=Path, action='append', help='仅与指定资料比对，可多次传入')
    parser.add_argument('--window', type=int, default=13, help='本地连续匹配字符数，默认 13')
    args = parser.parse_args()
    if not 5 <= args.window <= 100 or (args.mode != 'scan' and (args.compare or args.self_check)):
        parser.error('本地比对只用于 scan；--window 允许 5 至 100')
    scanning = args.mode == 'scan'
    if scanning and (args.plan or args.term or args.only_focus) or not scanning and (not args.plan or args.focus):
        parser.error('scan 可选 --focus；apply 必须提供 --plan，可选 --term 和 --only-focus')
    suffix = args.source.suffix.lower()
    if args.output.suffix.lower() != ('.json' if scanning else suffix):
        parser.error('scan 输出 .json；apply 输出与原稿同类型的新文件')
    if args.report and args.report.suffix.lower() != '.html':
        parser.error('报告文件请用 .html')
    for path in (args.output, args.report):
        if path and (path.exists() or not path.parent.is_dir()):
            raise ValueError(f'目标已存在或目录不存在：{path}')
    raw = args.source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    paragraphs, tree = load(raw, suffix)
    rows, matches = inspect(paragraphs, args.focus or args.only_focus)
    changes = []
    stats = None
    if scanning:
        data = {'sha256':digest, 'matches':matches, 'paragraphs':rows}
        if args.self_check or args.compare:
            if any(path.samefile(args.source) for path in args.compare or []):
                raise ValueError('不能把原稿自身作为比对资料，请改用 --self-check')
            stats = overlap(rows, args.compare or [], args.window)
            data['local_overlap'] = stats
            print(overlap_label(stats))
        result = json.dumps(data, ensure_ascii=False, indent=2).encode('utf-8')
        print(f'非空段 {len(rows)}，可编辑 {sum(not row["skip"] for row in rows)}，含提示 {sum(bool(row["signals"]) for row in rows)}，摘句 {len(matches)}')
    else:
        payload = json.loads(args.plan.read_text(encoding='utf-8-sig'))
        replacements, changes = plan(paragraphs, payload, digest, args.term, matches if args.only_focus else None)
        result = save(raw, paragraphs, tree, replacements)
        checked, _ = load(result, suffix)
        if [para.text for para in checked] != [replacements.get(number, para.text) for number, para in enumerate(paragraphs,1)]:
            raise ValueError('回读与计划不一致，未保存')
        for item in changes:
            if item['note']:
                print(f'第 {item["id"]} 段：{item["note"]}')
        print(f'回读一致，修改 {len(changes)} 段。')
    page = report(args.source.name, rows, matches, changes, stats) if args.report else None
    with args.output.open('xb') as handle:
        handle.write(result)
    if page:
        with args.report.open('xb') as handle:
            handle.write(page)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, ImportError, KeyError, TypeError, zipfile.BadZipFile) as error:
        sys.exit(f'处理失败：{error}')
