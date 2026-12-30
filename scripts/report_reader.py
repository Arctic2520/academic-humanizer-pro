"""Local report inputs and labelled, provenance-preserving metric candidates."""

import io
import re
import unicodedata
import zipfile
from html.parser import HTMLParser
from itertools import islice
from pathlib import Path


SUPPORTED = {'.txt', '.md', '.html', '.htm', '.pdf', '.docx'}
MAX_BYTES = 32 * 1024 * 1024
MAX_REPORTS = 40
MAX_CANDIDATES = 100
LABELS = {
    'aigc': (
        r'AIGC检测风险值|疑似AI参与片段占比|疑似AIGC全篇占比|整体AI生成概率|'
        r'AIGC总体疑似度(?:\(高\+中\+轻\))?|[高中轻]度疑似AIGC占全文比|'
        r'疑似AI生成(?:内容|文本)?(?:比例|占比|率|比)|(?:AIGC|AI)(?:生成|疑似生成|'
        r'疑似|写作|特征|生成内容|生成文本|生成内容疑似|生成疑似|生成内容检测|'
        r'生成文本检测|检测|生成可能)?(?:值|率|占比|比例|度|百分比|指数|概率|分数|风险值)|AIscore'
    ),
    'similarity': (
        r'去除(?:本人已发表文献|引用文献)复制比|去除(?:本人引用|专业术语)相似率|'
        r'(?:辅助排除|排除)?(?:参考文献|可能自引|专名术语)相似比|单篇最大文字复制比|'
        r'(?:可能引用|辅助排除)本人(?:已发表|学位)论文相似比|单篇论文最大相似比|'
        r'(?:查重)?总体相似度|全文总相似比|复写率|自引率|他引率|'
        r'(?:全文|总|综合)?(?:文字|文本)?(?:相似度|相似比|相似率|重复率|复制比)|Plagiarismscore'
    ),
}
PERCENT = r'([0-9]{1,3}(?:\.[0-9]+)?)%'
DIVIDER = r'(?:AIGC片段分布图|分段检测结果|章节结果分布|片段指标列表|原文内容|原文标注|相似文献列表)'
SUBMETRIC = r'去除|排除|最大|自引|他引|引用|专业术语|专名术语|参考文献|复写|度疑似AIGC|片段占比'


class VisibleText(HTMLParser):
    VOID = {'img', 'meta', 'link', 'br', 'input', 'hr', 'source', 'wbr', 'area', 'base', 'col', 'embed', 'param', 'track'}

    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        attributes = dict(attrs)
        if (tag in {'script', 'style', 'head', 'template', 'noscript'}
                or 'hidden' in attributes or attributes.get('aria-hidden') == 'true'
                or re.search(r'display\s*:\s*none|visibility\s*:\s*hidden', attributes.get('style') or '', re.I)
                or (self.hidden and self.hidden[-1] == tag)):
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def decode(raw):
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        return raw.decode('gb18030')


def document_tree(raw):
    from lxml import etree
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        if archive.getinfo('word/document.xml').file_size > MAX_BYTES:
            raise ValueError('正文 XML 过大')
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        return etree.fromstring(archive.read('word/document.xml'), parser)


def display_name(entry):
    name = entry.filename.replace('\\', '/')
    if not entry.flag_bits & 0x800 and not name.isascii():
        for encoding in ('utf-8', 'gb18030'):
            try:
                return name.encode('cp437').decode(encoding)
            except UnicodeError:
                continue
    return name


def report_files(path, warnings):
    if path.stat().st_size > MAX_BYTES:
        raise ValueError('报告过大，请单独提供报告（上限 32 MiB）')
    if path.suffix.lower() in SUPPORTED:
        yield path.name, path.read_bytes()
        return
    if path.suffix.lower() != '.zip':
        raise ValueError('仅支持 ZIP、文本型 PDF、DOCX、HTML、TXT、MD 报告')
    with zipfile.ZipFile(path) as archive:
        entries = []
        for entry in archive.infolist():
            name = display_name(entry)
            if entry.is_dir() or '__MACOSX' in name.split('/') or Path(name).name.startswith('._'):
                continue
            if Path(name).suffix.lower() not in SUPPORTED:
                continue
            if entry.flag_bits & 1:
                warnings.append('跳过加密文件')
                continue
            entries.append((name, entry))
        if len(entries) > MAX_REPORTS or sum(item.file_size for _, item in entries) > MAX_BYTES:
            raise ValueError('压缩包内容超限，请单独提供要读取的报告')
        for name, entry in entries:
            try:
                yield name, archive.read(entry)
            except (RuntimeError, OSError, zipfile.BadZipFile) as error:
                warnings.append(f'{name} 无法从压缩包读取：{type(error).__name__}')


def pages(raw, suffix):
    if suffix == '.pdf':
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(raw))
        for index, page in enumerate(reader.pages[:5], 1):
            yield index, page.extract_text() or ''
        return
    if suffix == '.docx':
        tree = document_tree(raw)
        yield None, ' '.join(tree.xpath('//*[local-name()="t"]/text()'))
        return
    text = decode(raw)
    if suffix in {'.html', '.htm'}:
        parser = VisibleText()
        parser.feed(text)
        parser.close()
        text = ' '.join(parser.parts)
    yield None, text


def scope_of(label, prefix, page):
    if re.search(SUBMETRIC, label):
        return '分项'
    if re.search(r'\d+[.、]$', prefix) and label == '相似度':
        return '来源'
    if re.search(r'第.{1,8}[章部分节段]|摘要|前部|中部|后部|章节|片段\d+', prefix[-13:]):
        return '局部'
    if re.search(DIVIDER, prefix) and not re.search(r'(?:全文|本文).{0,4}$', prefix):
        return '局部'
    if (page or 1) > 1 and not re.search('全文|全篇|总体', label):
        return '待核对'
    if label in {'相似度', '文字复制比', '复制比', '相似率', '相似比'}:
        return '待核对'
    return '总体候选'


def region_hint(prefix, label):
    regions = list(re.finditer(r'(前部|中部|后部)\d+(?:\.\d+)?%', prefix))
    if not regions:
        return ''
    if len(regions) == 3 and label == 'AI特征值':
        after_last = prefix[regions[-1].end():]
        offset = after_last.count('AI特征值')
        if offset < 3 and not re.search(r'分段检测结果|片段指标列表|章节', after_last):
            return regions[offset].group()
    if len(prefix)-regions[-1].end() <= 6:
        return regions[-1].group()
    return ''


def panel_candidates(compact, name, page):
    """Read only labelled result panels. Unlabelled canvas values need visual review."""
    rules = []
    # The summary number appears *before* its label. The confidence and the
    # three categories underneath it are different quantities.
    if re.search(r'检测结果FD-AIGC-', compact, re.I):
        rules.append(('aigc','CheckAIGC·AI疑似率','总体候选',
                      r'(?<![\d.<>=~≤≥-])' + PERCENT + r'AI疑似率(?=.{0,48}综合分析)',
                      r'检测结果FD-AIGC-[\dA-F-]+(?:复制结论)?(?:打印)?(?:下载PDF报告)?$'))
    if 'isgen' in compact.lower():
        rules.extend([
            ('similarity', 'Isgen·互联网匹配率', '总体候选',
             r'(?<![\d.<>=~≤≥-])' + PERCENT + r'该文件是在网上找到的[。.]?\d+词语与在线来源相符',
             r'抄袭检查器|抄袭检测'),
            ('aigc', 'Isgen·AI生成概率', '总体候选',
             r'AI[:=]?' + PERCENT + r'概率人工智能生成概率分解', r'人工智能扫描|AI扫描'),
        ])
    if '朱雀' in compact:
        for label in ('AI特征','疑似AI','人工特征'):
            rules.append(('aigc','朱雀·'+label,'分项',
                          r'(?<!疑似)'+re.escape(label)+r'(?:占比[:=]?|[:=])'+PERCENT, r'朱雀|AI分布图'))
    for kind, label, scope, pattern, heading in rules:
        for match in re.finditer(pattern, compact, re.I):
            prefix = compact[max(0,match.start()-145):match.start()]
            if not re.search(heading, prefix, re.I) or re.search(r'样例|示例|演示|扫描中|等待检测|尚未被分析', prefix):
                continue
            if re.match(r'(?:以上|以下|[~至-]\d)', compact[match.end():match.end()+16]):
                continue
            value = float(match[1])
            if not 0 <= value <= 100:
                continue
            reference = re.search(r'FD-AIGC-[\dA-F-]+', prefix, re.I) if label.startswith('CheckAIGC·') else None
            yield {'file':name, 'page':page, 'type':kind, 'label':label, 'percent':value,
                   'result_ref':reference[0] if reference else '',
                   'display':match[1]+'%', 'region':'', 'scope':scope,
                   'context':compact[max(0,match.start()-10):match.end()+10]}


def unavailable_reason(text):
    """A visible result behind a failure or an upgrade dialog can belong to an earlier run."""
    if 'isgen' in text.lower():
        if '免费扫描次数已用完' in text:
            return 'Isgen 免费扫描次数已用完，本次受限'
        if '选择使用抄袭检测器的方案' in text:
            return 'Isgen 查重受限，页面提示选择套餐'
        if re.search(r'解锁高级人工智能检测|您的套餐不包含高级AI检测器', text, re.I):
            return 'Isgen AI 扫描受限，页面提示升级'
    if '开始AI检测' in text and re.search(r'AI检测失败|AI检测未完成|暂无其他检测项结果', text, re.I):
        return 'AI率网检测失败或尚未完成'
    return ''


def candidates(raw, name, warnings=None):
    # Inspect all readable pages of one file before emitting a score. An archive
    # can contain multiple attempts, so never propagate a notice across members.
    parts = [(page, re.sub(r'\s+', '', unicodedata.normalize('NFKC', text)))
             for page, text in pages(raw, Path(name).suffix.lower())]
    reason = unavailable_reason(''.join(text for _, text in parts))
    if reason:
        if warnings is not None:
            warnings.append(f'{name} 显示{reason}。本文件的读数可能来自旧面板，已排除。')
        return
    for page, compact in parts:
        yield from panel_candidates(compact, name, page)
        for kind, pattern in LABELS.items():
            if kind == 'similarity' and '查重结果(相似度)' in compact:
                pattern = '总体|' + pattern
            expression = rf'({pattern})(?:为|是)?[:=]?{PERCENT}'
            for match in re.finditer(expression, compact, re.I):
                percent = float(match[2])
                if not 0 <= percent <= 100:
                    continue
                prefix = compact[max(0,match.start()-240):match.start()]
                suffix_text = compact[match.end():match.end()+16]
                if re.match(r'(?:以上|以下|[~至-]\d)', suffix_text):
                    continue
                label = match[1]
                reference = None
                if label.upper() in {'AI率','AI疑似率'}:
                    if re.search(r'示例报告|样例报告|检测中|处理中|加载中|扫描进度|检测进度|检测未完成',prefix[-32:]):
                        continue
                    # AILV leaves the previous result visible while a new text is being typed.
                    # Recognize the dated result, never infer the input version from it.
                    if label.upper() == 'AI率' and '开始AI检测' in prefix:
                        reference = re.search(
                            r'内容检测结果(20\d\d[/.-]\d{1,2}[/.-]\d{1,2}\d{1,2}:\d{2}:\d{2})(?:人工|AI|混合)?$',
                            prefix, re.I)
                        if reference:
                            label = 'AI率网·AI率'
                if label == '总体':
                    label = '查重结果(相似度)·总体'
                if '朱雀' in compact and (
                    label.upper() in {'AI特征占比','疑似AI占比'}
                    or (prefix.endswith('疑似') and label.upper() == 'AI占比')
                ):
                    continue
                if re.match(r'\(加权(?:计算)?\)', suffix_text):
                    label += '（加权计算）'
                region = region_hint(prefix, label)
                yield {'file':name, 'page':page, 'type':kind, 'label':label, 'percent':percent,
                       'display':match[2]+'%', 'region':region,
                       'result_ref':reference[1] if reference else '',
                       'scope':'局部' if region else scope_of(label, prefix, page),
                       'context':compact[max(0,match.start()-14):match.end()+14]}


def read_report(path):
    results, warnings = [], []
    files = 0
    for name, raw in report_files(path, warnings):
        files += 1
        try:
            entries = list(islice(candidates(raw, name, warnings), MAX_CANDIDATES + 1))
            results.extend(entries)
        except Exception as error:
            warnings.append(f'{name} 指标无法读取：{type(error).__name__}，请核对原报告或依赖')
    for kind, label in [('aigc','AIGC'), ('similarity','查重')]:
        values = {row['percent'] for row in results if row['scope']=='总体候选' and row['type']==kind}
        if len(values)>1:
            warnings.append(f'{label}有多个不同的总体候选值，请按来源、版本和加权口径核对，勿合并或取最低值。')
    if len(results) > MAX_CANDIDATES:
        results.sort(key=lambda item: ['总体候选','分项','待核对','局部','来源'].index(item['scope']))
        warnings.append(f'仅列前 {MAX_CANDIDATES} 个候选，总体候选优先')
        results = results[:MAX_CANDIDATES]
    if not results:
        warnings.append('未识别到带标签的百分数，不代表 0%；请核对摘要或截图。')
    elif any(r['label'].startswith('朱雀·') for r in results):
        warnings.append('朱雀的三档是各类片段占比。分项分列，不相加，不换算为整篇生成概率。')
    return {'note':'仅候选，须核对原表、口径和版本。PDF 指标只读前 5 页；标色定位另用 align.py。',
            'files':files, 'candidates':results, 'warnings':warnings}


def compare(before, after, same_basis=False):
    reports = [read_report(path) for path in (before,after)]
    groups = {}
    for side, report in enumerate(reports):
        for item in report['candidates']:
            if item['scope'] != '总体候选':
                continue
            key = item['type'], item['label']
            groups.setdefault(key, [[],[]])[side].append(item)
    pairs = []
    for (kind,label),(first,second) in groups.items():
        pair = {'type':kind, 'label':label, 'before':first, 'after':second}
        if not same_basis:
            pair['status'] = '未确认同口径，仅并列'
        elif len(first) != 1 or len(second) != 1:
            pair['status'] = '缺项或有多份候选，不计算'
        elif first[0].get('result_ref') and first[0]['result_ref'] == second[0].get('result_ref'):
            pair['status'] = '报告编号或页面结果时间未更新，先核对是否沿用上一稿结果'
        elif any(report['files'] != 1 or report['warnings'] for report in reports):
            pair['status'] = '含多份文件或指标警告，请单独提供可比的两份报告'
        else:
            pair['status'] = '按已确认口径计算，正值为上升'
            pair['change_percentage_points'] = round(second[0]['percent']-first[0]['percent'],6)
        pairs.append(pair)
    return {'comparisons':pairs, 'warnings':[report['warnings'] for report in reports],
            'note':'仅比较名称相同、各有一个候选的总体指标。未识别、不同口径和分项不能按零处理。'}
