"""Read visual evidence only. A color is never a verdict or a permission to edit."""

import colorsys
import hashlib
import io
import re
from html.parser import HTMLParser
from itertools import groupby
from pathlib import Path

from report_reader import decode, document_tree, report_files

WORD = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
PALETTE = {'red': '红', 'orange': '橙/棕', 'purple': '紫', 'yellow': '黄', 'underline':'下划线'}
NAMES = dict(red='red', darkred='red', crimson='red', maroon='red', orange='orange',
             darkorange='orange', brown='orange', purple='purple', violet='purple', yellow='yellow')
MAX_PAGES = 150
MAX_MARKS = 6000


def color_family(value):
    if isinstance(value, str):
        value = value.strip().lower()
        if value in NAMES:
            return NAMES[value]
        if re.fullmatch(r'#?[\da-f]{3}(?:[\da-f]{3})?', value):
            digits = value.lstrip('#')
            if len(digits) == 3:
                digits = ''.join(char * 2 for char in digits)
            rgb = [byte / 255 for byte in bytes.fromhex(digits)]
        else:
            match = re.fullmatch(r'rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([\d.]+))?\s*\)', value)
            if not match or (match[4] and not match[4].strip('0.')):
                return None
            rgb = [int(match[index]) / 255 for index in range(1, 4)]
    elif isinstance(value, (list, tuple)) and len(value) in {3, 4}:
        rgb = [float(part) for part in value]
        if len(rgb) == 4:
            rgb = [(1 - ink) * (1 - rgb[3]) for ink in rgb[:3]]
    else:
        return None
    hue, sat, light = colorsys.rgb_to_hsv(*rgb)
    if min(rgb) < 0 or light > 1 or light < .25 or sat < .10:
        return None
    angle = hue * 360
    if angle <= 16 or angle >= 342:
        return 'red'
    if angle <= 47:
        return 'orange'
    if angle <= 67:
        return 'yellow'
    if 245 <= angle <= 315:
        return 'purple'
    return None


def evidence(text, color, method, **location):
    return {'text': text.strip(), 'color':color, 'method':method, **location}


def body_digest(paragraphs):
    return hashlib.sha256('\0'.join(paragraphs).encode('utf-8')).hexdigest()


def word_marks(raw, warnings):
    body = document_tree(raw).find(WORD + 'body')
    if body is None:
        raise ValueError('不支持的 Word 结构')
    if body.find(WORD + 'tbl') is not None:
        warnings.append('Word 仅定位主体段落，表格请另核。')
    paragraphs = body.findall(WORD + 'p')
    layout = body_digest(''.join(node.text or '' for node in para.iter(WORD+'t')) for para in paragraphs)
    for number, para in enumerate(paragraphs, 1):
        parts = []
        for run in para.iter(WORD + 'r'):
            text = ''.join(node.text or '' for node in run.findall(WORD + 't'))
            if not text:
                continue
            marker = None
            for prop, attr, method in [('highlight','val','Word 高亮'), ('shd','fill','Word 底纹'),
                                       ('color','val','Word 字色')]:
                node = run.find(WORD + 'rPr/' + WORD + prop)
                if node is not None:
                    color = color_family(node.get(WORD + attr, ''))
                    if color:
                        marker = (color, method)
                        break
            parts.append((marker, text))
        offset = 0
        for marker, group in groupby(parts, key=lambda part:part[0]):
            text = ''.join(pair[1] for pair in group)
            if marker:
                yield evidence(text, *marker, paragraph=number, body=layout,
                               offset=offset + len(text) - len(text.lstrip()))
            offset += len(text)


def style_color(style):
    for key in ('background-color','background','color'):
        match = re.search(rf'(?:^|;)\s*{key}\s*:\s*([^;!]+)', style, re.I)
        if match:
            color = color_family(match[1])
            if color:
                return color
    return None


class MarkHTML(HTMLParser):
    void = {'img','meta','link','br','input','hr','source','wbr','area','base','col','embed','param','track'}
    blocks = {'p','br','div','li','tr','td','section','article','h1','h2','h3','h4'}
    hidden = {'script','style','head','template','noscript','svg','nav','footer','button'}

    def __init__(self, styles):
        super().__init__()
        self.stack = []
        self.classes = {}
        self.items = []
        self.buffer = []
        self.marker = None
        self.line = 1
        self.visible = []
        self.length = 0
        self.pending = []
        for selector, body in re.findall(r'(?:^|})\s*\.([\w-]+)\s*\{([^{}]{1,1000})(?=})', styles):
            self.classes[selector] = style_color(body)

    def flush(self):
        raw = ''.join(self.buffer)
        text = raw.strip()
        if text and self.marker:
            row = evidence(text, *self.marker, line=self.line)
            self.items.append(row)
            start = self.length - len(raw.lstrip())
            self.pending.append((row, start, start+len(text)))
        self.buffer.clear()
        self.marker = None

    def close_block(self):
        self.flush()
        if self.pending:
            text = ''.join(self.visible)
            for row, left, right in self.pending:
                row['report_left'] = text[max(0,left-40):left]
                row['report_right'] = text[right:right+40]
        self.pending.clear()
        self.visible.clear()
        self.length = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.blocks:
            self.close_block()
        if tag in self.void:
            return
        attributes = dict(attrs)
        classes = (attributes.get('class') or '').split()
        style = attributes.get('style') or ''
        parent = self.stack[-1][1] if self.stack else None
        if (parent is False or tag in self.hidden or 'hidden' in attributes
                or attributes.get('aria-hidden') == 'true' or 'r729-mark-muted' in classes
                or re.search(r'display\s*:\s*none|visibility\s*:\s*hidden', style, re.I)):
            marker = False
        elif 'span-ai' in classes:
            marker = ('red','HTML span-ai')
        elif 'span-mixed' in classes:
            marker = ('orange','HTML span-mixed')
        else:
            color = style_color(style) or color_family(attributes.get('color'))
            if not color:
                color = next((self.classes[key] for key in classes if self.classes.get(key)), None)
            if not color:
                color = next((key for key in classes if key in PALETTE), None)
            if not color and tag == 'mark':
                color = 'yellow'
            marker = (color,'HTML 标色') if color else parent
        self.stack.append((tag, marker))

    def handle_endtag(self, tag):
        if tag in self.blocks:
            self.close_block()
        for index in range(len(self.stack)-1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        marker = self.stack[-1][1] if self.stack else None
        if marker != self.marker:
            self.flush()
        if marker is not False:
            self.visible.append(data)
            self.length += len(data)
        if marker:
            if not self.buffer:
                self.line = self.getpos()[0]
            self.buffer.append(data)
            self.marker = marker


def html_marks(raw):
    markup = decode(raw)
    styles = '\n'.join(re.findall(r'<style\b[^>]*>(.*?)</style>', markup, re.S | re.I))
    parser = MarkHTML(styles)
    parser.feed(markup)
    parser.close()
    parser.close_block()
    structured = [item for item in parser.items if item['method'] in {'HTML span-ai','HTML span-mixed'}]
    yield from structured or parser.items


def backgrounds(page, underlines):
    for rect in page.rects:
        if (underlines and rect.get('fill') and .2 <= rect['height'] <= 1 and rect['width'] >= 8
                and rect['non_stroking_color'] in {(0.0,0.0,0.0), (0.0,), 0.0}):
            yield rect['x0'], rect['top']-10, rect['x1'], rect['bottom'], 'underline', 'PDF 下划线候选'
            continue
        if not rect.get('fill') or rect['height'] > 48 or rect['height'] < 3:
            continue
        color = color_family(rect['non_stroking_color'])
        if color:
            yield rect['x0'], rect['top'], rect['x1'], rect['bottom'], color, 'PDF 底纹'
    for annotation in page.annots:
        data = annotation.get('data', {})
        if getattr(data.get('Subtype'), 'name', '') != 'Highlight':
            continue
        color = color_family(data.get('C'))
        points = data.get('QuadPoints')
        if not color or not isinstance(points, list):
            continue
        for start in range(0, len(points)-7, 8):
            horizontal = points[start:start+8:2]
            vertical = points[start+1:start+8:2]
            yield min(horizontal), page.height-max(vertical), max(horizontal), page.height-min(vertical), color, 'PDF 批注'


def pdf_marks(raw, warnings, page_limit):
    import pdfplumber
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        if len(pdf.pages) > page_limit:
            warnings.append(f'页数超限，只查前 {page_limit} 页标色。')
        empty = 0
        underlines = False
        for number, page in enumerate(pdf.pages[:page_limit], 1):
            try:
                if not page.chars:
                    empty += 1
                    continue
                view = page.filter(lambda obj: obj['object_type'] == 'char' and
                                   abs(obj.get('matrix', (1,0))[1]) < .05 and obj['size'] >= 5)
                lines = view.extract_text_lines(return_chars=True, strip=True)
                first_page = ''.join(line['text'] for line in lines[:10]) if number == 1 else ''
                if number == 1 and '万方' in ''.join(line['text'] for line in lines) and '总相似比' in ''.join(line['text'] for line in lines):
                    underlines = True
                boxes = list(backgrounds(page, underlines and number > 1))
                if re.search('全文标明引文|CNKIAIGC|PaperPass', first_page) and '检测时间' in first_page:
                    if not any('原文内容' in line['text'] for line in lines):
                        continue
                    boundary = next(index for index, line in enumerate(lines) if '原文内容' in line['text'])
                    lines = lines[boundary+1:]
                for line in lines:
                    parts = []
                    last_x = None
                    for char in line['chars']:
                        if last_x is not None and char['x0'] - last_x > 18:
                            parts.append(((None, ''),''))
                        last_x = char['x1']
                        color = color_family(char['non_stroking_color'])
                        method = 'PDF 字色'
                        if not color:
                            middle = (char['top'] + char['bottom']) / 2
                            center = (char['x0'] + char['x1']) / 2
                            for left, top, right, bottom, ink, kind in boxes:
                                if top <= middle <= bottom and left <= center <= right:
                                    color, method = ink, kind
                                    break
                        parts.append(((color,method),char['text']))
                    for (color,method), group in groupby(parts, key=lambda part:part[0]):
                        if color:
                            text = ''.join(pair[1] for pair in group)
                            if (not re.fullmatch(r'[\s\d.,%()（）:：+\-]+', text)
                                    and text not in {'红色','黄色','棕灰色','橙色','紫色','显著疑似','一般疑似'}
                                    and not re.match(r'(?:NO:CNKI|№:|报告编号|检测时间)', text, re.I)):
                                yield evidence(text, color, method, page=number, top=round(line['top'],1))
            except Exception as error:
                warnings.append(f'第 {number} 页标色无法读取：{type(error).__name__}。')
                if number == 1 and len(pdf.pages) > 5:
                    warnings.append('请核对 PDF 字体或改用 Word 标红版。')
            finally:
                page.close()
        if empty:
            warnings.append(f'{empty} 页没有文本层；扫描页需核对图像。')


def detect_kind(name, header):
    hint = Path(name).stem
    if hint in {'standard_report', 'standard_report_ai'}:
        return 'aigc' if hint.endswith('_ai') else 'similarity'
    for value in [hint, header]:
        ai = re.search(r'AIGC|AI特征值|疑似AI生成|AI检测|Isgen·AI生成概率|朱雀·', value, re.I)
        similar = re.search(r'查重|文字复制比|文本复制检测|相似性检测|相似度报告|总相似比|互联网匹配率', value)
        if ai or similar:
            return 'unknown' if ai and similar else 'aigc' if ai else 'similarity'
    return 'unknown'


def extract(path, metrics, page_limit=MAX_PAGES):
    warnings, items = [], []
    reports = list(report_files(path, warnings))
    preferred = {detect_kind(name, '') for name, _ in reports if '标红' in name and name.lower().endswith('.docx')}
    for name, raw in reports:
        suffix = Path(name).suffix.lower()
        if suffix not in {'.docx','.pdf','.html','.htm'}:
            continue
        header = ' '.join(row['label'] for row in metrics if row['file'] == name)
        kind = detect_kind(name, header)
        if path.suffix.lower() == '.zip':
            if re.search(r'原文件/|原Word|批注版|降重后|降AIGC后|_reduce|_low|_high|_mid', name, re.I):
                continue
            if 'htmls/' in name and preferred and suffix in {'.html','.htm'}:
                continue
            if kind in preferred and kind != 'unknown' and suffix == '.pdf':
                warnings.append(f'{name}：同类标红 Word 优先，PDF 仅取指标；如需核对请单独导入。')
                continue
        local = []
        try:
            if suffix == '.docx':
                entries = word_marks(raw, local)
            elif suffix == '.pdf':
                entries = pdf_marks(raw, local, page_limit)
            else:
                entries = html_marks(raw)
            for item in entries:
                if len(items) >= MAX_MARKS:
                    raise ValueError('标色片段过多，请分批处理')
                if item['text']:
                    item_kind = 'aigc' if item['method'] in {'HTML span-ai','HTML span-mixed'} else kind
                    items.append(dict(item, file=name, kind=item_kind))
        except ImportError as error:
            local.append(f'缺少 {error.name}，未读取标色。')
        except Exception as error:
            local.append(f'标色读取中断：{type(error).__name__}，请人工检查。')
        warnings.extend(f'{name}：{message}' for message in local)
        if len(items) >= MAX_MARKS:
            warnings.append('标色超限，结果不完整，请分批处理。')
            break
    if not items:
        warnings.append('未取到可用标色；可能是摘要、图片、动态网页或不支持的样式。请核对原件。')
    return items, warnings
