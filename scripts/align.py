"""Map report highlights to a specific manuscript, then apply reviewed edits by mark ID."""

import argparse
import hashlib
import json
import re
import sys
import unicodedata
import zipfile
from bisect import bisect_left
from collections import Counter
from pathlib import Path

import manuscript
import markings
import report_reader

READY = '唯一定位'
MIN_MATCH = 8
KINDS = ('auto', 'aigc', 'similarity')
VERSION = 3


def index_text(text):
    chars, offsets = [], []
    for offset, char in enumerate(text):
        for unit in unicodedata.normalize('NFKC', char):
            if not unit.isspace() and unit not in {'\u200b', '\ufeff', '\u00ad'}:
                chars.append(unit)
                offsets.append(offset)
    return ''.join(chars), offsets


def source_index(paragraphs):
    text, positions = [], []
    for number, para in enumerate(paragraphs, 1):
        normalized, offsets = index_text(para.text)
        text.append(normalized)
        positions.extend((number, offset) for offset in offsets)
    return ''.join(text), positions, markings.body_digest(para.text for para in paragraphs)


def word_nodes(para, start, end):
    cursor = 0
    for node in para.nodes:
        stop = cursor + len(node.text or '')
        if stop > start and cursor < end and stop > cursor:
            yield node, max(0,start-cursor), min(stop,end)-cursor
        cursor = stop


def restriction(para, start, end):
    if para.skip not in {'', '混合格式', '校对或分页标记'}:
        return para.skip
    if para.nodes:
        from lxml import etree
        styles = set()
        for node, _, _ in word_nodes(para, start, end):
            props = node.getparent().find(manuscript.WORD+'rPr')
            styles.add(etree.tostring(props) if props is not None else b'')
        if len(styles) != 1:
            return '选区跨格式'
    return ''


def locate(mark, index, paragraphs):
    text, positions, layout = index
    query, _ = index_text(mark['text'])
    row = {**mark, 'status':'未匹配'}
    if not query:
        return row
    if mark.get('body') == layout:
        number, start = mark['paragraph'], mark['offset']
        end = start + len(mark['text'])
        if paragraphs[number-1].text[start:end] == mark['text']:
            return {**row, 'status':READY, 'target':number, 'start':start, 'end':end,
                    'original':mark['text'], 'anchor':'同版逐段核对'}
    found = text.find(query)
    if found == -1:
        return row
    next_match = text.find(query, found+1)
    anchor = '规范化唯一匹配'
    if next_match != -1:
        # Never select the first occurrence or use the order of report cards as a substitute.
        left = index_text(mark.get('report_left',''))[0][-24:]
        right = index_text(mark.get('report_right',''))[0][:24]
        context = left + query + right
        start = text.find(context) if min(len(left),len(right)) >= 6 else -1
        if (start < 0 or text.find(context,start+1) >= 0
                or positions[start][0] != positions[start+len(context)-1][0]):
            row['status'] = '多处命中'
            row['paragraphs'] = [positions[found][0], positions[next_match][0]]
            return row
        found = start + len(left)
        anchor = '左右文唯一匹配'
    last = found + len(query) - 1
    number, start = positions[found]
    final_number, final_offset = positions[last]
    if final_number != number:
        return {**row,'status':'跨段','paragraphs':[number,final_number]}
    end = final_offset + 1
    original = paragraphs[number-1].text[start:end]
    if index_text(original)[0] != query:
        return {**row, 'status':'字符边界待核'}
    row.update(target=number, start=start, end=end, original=original)
    row.update(status=READY, anchor=anchor)
    return row


def merge_lines(rows, paragraphs):
    joined = []
    for row in rows:
        previous = joined[-1] if joined else None
        if (previous and row['status']==previous['status']==READY
                and row['method'].startswith('PDF ')
                and all(row[key] == previous[key] for key in ('file','report','color','method','target','kind'))
                and row['page'] in {previous.get('last_page', previous['page']), previous.get('last_page', previous['page'])+1}
                and previous['end'] <= row['start']):
            text = paragraphs[row['target']-1].text
            if not text[previous['end']:row['start']].strip():
                previous['end'] = row['end']
                previous['last_page'] = row['page']
                previous['original'] = text[previous['start']:row['end']]
                previous['text'] += row['text']
                continue
        joined.append(row)
    return joined


def report_roles(paths, declarations, kind):
    roles = {}
    if declarations and kind != 'auto':
        raise ValueError('--report-kind 不能与全局 --kind 同用')
    for declaration in declarations or ():
        match = re.fullmatch(r'([1-8])=(aigc|similarity)', declaration)
        if not match:
            raise ValueError('--report-kind 格式为 1=aigc 或 2=similarity，编号从第一份报告起算')
        number, role = int(match[1]), match[2]
        if number > len(paths) or number in roles:
            raise ValueError(f'报告序号 {number} 超出范围或已重复指定')
        if paths[number-1].suffix.lower() == '.zip':
            raise ValueError('ZIP 可能包含多类报告，请先单独提供需要指定类型的报告文件')
        roles[number] = role
    return roles


def make_audit(source, paths, kind='auto', report_kinds=None):
    roles = report_roles(paths, report_kinds, kind)
    raw = source.read_bytes()
    paragraphs, tree = manuscript.load(raw, source.suffix.lower())
    index = source_index(paragraphs)
    rows, warnings, reports, metrics = [], [], [], []
    for position, path in enumerate(paths, 1):
        if source.samefile(path):
            raise ValueError('原稿和标色报告不能是同一文件，请提供未标色的原稿')
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        reports.append({'name':path.name, 'sha256':digest})
        summary = report_reader.read_report(path)
        entries, notes = markings.extract(path, summary['candidates'])
        if position in roles:
            role = roles[position]
            observed = {entry['kind'] for entry in entries} - {'unknown'}
            observed.update(item['type'] for item in summary['candidates'] if item['scope'] == '总体候选')
            if observed - {role}:
                raise ValueError(f'R{position} 的指定类型与已有标记或总体指标冲突，请核对原报告')
            reports[-1]['declared_kind'] = role
            for entry in entries:
                if entry['kind'] == 'unknown':
                    entry['kind'] = role
        elif any(entry['kind'] == 'unknown' for entry in entries):
            if kind != 'auto' and path.suffix.lower() == '.zip':
                raise ValueError('ZIP 内有未确认的标记类型，请单独提供文档，不要为整包指定 --kind')
            if kind != 'auto' and len(paths) > 1:
                raise ValueError('多份报告含未确认的类型，请使用 --report-kind 分别指定，不要统一设置 --kind')
            if kind == 'auto':
                hint = ('请单独提供需指定类型的文档' if path.suffix.lower() == '.zip'
                        else f'核对图例后可用 --report-kind {position}=aigc 或 {position}=similarity')
                notes.append(f'有标记类型待核对。{hint}。')
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError('读取过程中报告发生变化，请重试')
        warnings.extend(f'R{position} · {warning}' for warning in summary['warnings']+notes)
        metrics.extend(dict(item, report=position) for item in summary['candidates'])
        for entry in entries:
            entry['report'] = position
            if kind != 'auto' and entry['kind'] == 'unknown':
                entry['kind'] = kind
            if kind != 'auto' and entry['kind'] != kind:
                continue
            rows.append(locate(entry, index, paragraphs))
    rows = merge_lines(rows, paragraphs)
    for number, row in enumerate(rows, 1):
        row['id'] = f'M{number:04d}'
        if row['status'] != READY:
            continue
        para = paragraphs[row['target']-1]
        start, end = row['start'], row['end']
        row['left'] = para.text[max(0, start-35):start]
        row['right'] = para.text[end:end+35]
        row['signals'] = manuscript.signals(row['original'])
        reason = restriction(para,start,end)
        if row['color'] == 'underline':
            row.update(status='只读', reason='下划线不一定是相似项，请核对原文和报告图例。')
        elif reason:
            row.update(status='只读', reason=reason)
        elif len(manuscript.normalized(row['original'])) < MIN_MATCH:
            row['status'] = '短片段待核'
    annotate_overlaps(rows)
    summarize_reference_matches(rows, paragraphs, warnings)
    if not rows:
        warnings.append('未得到该范围的标色，不能据此认定没有风险。')
    stamp = {'version':VERSION, 'source_sha256':hashlib.sha256(raw).hexdigest(), 'reports':reports, 'kind':kind}
    bound = json.dumps([stamp, rows], ensure_ascii=False, sort_keys=True).encode('utf-8')
    audit = {**stamp,'audit_sha256':hashlib.sha256(bound).hexdigest(), 'source':source.name,
             'counts':dict(Counter(row['status'] for row in rows)), 'warnings':warnings,
             'metrics':metrics, 'marks':rows}
    return audit, raw, paragraphs, tree


def summarize_reference_matches(rows, paragraphs, warnings):
    """Keep ambiguous locations unresolved, even when all candidates are in the tail."""
    tail = next((n for n, p in enumerate(paragraphs, 1) if p.skip == '文献及后文'), None)
    if tail is None:
        return
    groups = {}
    for row in rows:
        if row['kind'] != 'similarity':
            continue
        # The first global match is the earliest possible paragraph. If it is in the
        # bibliography or later, no identical match precedes that boundary.
        first = row.get('target')
        if row['status'] == '多处命中':
            first = row['paragraphs'][0]
        key = row['report'], row['file']
        groups.setdefault(key, []).append(row)
        if first is not None and first >= tail:
            row['reference_tail'] = True
    for (number, name), group in groups.items():
        count = sum(bool(row.get('reference_tail')) for row in group)
        if count:
            warnings.append(
                f'R{number} · {name}：已取到的 {len(group)} 处查重标记中，{count} 处仅定位到参考文献及后文。'
                '保留书目并核对范围。不能据此推算正文重复率。'
            )


def annotate_overlaps(rows):
    groups = {}
    for row in rows:
        if 'target' in row:
            key = (row['kind'], row['color'])
            groups.setdefault(row['target'], {}).setdefault(key, []).append(row)
    for categories in groups.values():
        if len(categories) < 2:
            continue
        for category, others in categories.items():
            starts, farthest = [], []
            for item in sorted(others, key=lambda mark: mark['start']):
                starts.append(item['start'])
                farthest.append(item if not farthest or item['end'] > farthest[-1]['end'] else farthest[-1])
            for other_category, candidates in categories.items():
                if other_category == category:
                    continue
                for candidate in candidates:
                    index = bisect_left(starts, candidate['end']) - 1
                    if index >= 0 and farthest[index]['end'] > candidate['start']:
                        candidate.setdefault('overlap_examples', []).append(farthest[index]['id'])


def patch_word(para, start, end, replacement):
    first = True
    for node, left, right in word_nodes(para,start,end):
        value = node.text or ''
        node.text = value[:left] + (replacement if first else '') + value[right:]
        if node.text and node.text != node.text.strip():
            node.set(manuscript.SPACE,'preserve')
        first = False
    if first:
        raise ValueError('未找到可写入的文本节点')


def revise(audit, raw, paragraphs, tree, payload, colors, terms, only_kind=None):
    if not isinstance(payload, dict) or payload.get('audit_sha256') != audit['audit_sha256']:
        raise ValueError('标注清单不匹配，请核对原稿、报告、顺序和类型后重新定位')
    if not isinstance(payload.get('edits'),list) or not payload['edits']:
        raise ValueError('没有已复核的修改项')
    by_id = {row['id']:row for row in audit['marks']}
    groups, changes = {}, []
    for edit in payload['edits']:
        row = by_id.get(edit['id'])
        if not row or row['status'] != READY or row['color'] not in colors:
            raise ValueError(f'{edit["id"]} 不在允许修改的范围')
        if only_kind and row['kind'] != only_kind:
            raise ValueError(f'{edit["id"]} 不是授权的报告类型')
        if row['kind'] == 'unknown':
            raise ValueError('标记类型未确认，请核对报告后用 --kind 指明类型并重新定位')
        for other_id in row.get('overlap_examples', []):
            other = by_id[other_id]
            if (other['color'] not in colors or other['kind'] == 'unknown'
                    or (only_kind and other['kind'] != only_kind)):
                raise ValueError(f'{row["id"]} 与未授权的 {other_id} 重叠，请单列复核')
        if row['original'] != edit['before']:
            raise ValueError(f'{row["id"]} 与原稿不一致')
        revised = edit['after']
        if (not isinstance(revised,str) or not revised.strip() or revised == edit['before']
                or revised.splitlines() != [revised] or any(ord(char)<32 for char in revised)):
            raise ValueError(f'{row["id"]} 应为有变化的非空单段文本')
        note = manuscript.validate(row['original'],revised,terms)
        groups.setdefault(row['target'], []).append((row, revised))
        changes.append({'id':row['target'], 'before':row['original'], 'after':revised,
                        'reason':f'{row["id"]} · {edit.get("reason","")}', 'note':note})
    replacements = {}
    for number, edits in groups.items():
        para = paragraphs[number-1]
        new_text = para.text
        left_edge = len(para.text)
        for row, revised in sorted(edits,key=lambda item:item[0]['start'],reverse=True):
            start, end = row['start'],row['end']
            if end > left_edge:
                raise ValueError('标色选区重复或重叠，同一范围只处理一次')
            new_text = new_text[:start] + revised + new_text[end:]
            if tree is not None:
                patch_word(para, start, end, revised)
            left_edge = start
        manuscript.validate(para.text,new_text,terms)
        replacements[number] = new_text
    result = manuscript.save(raw, paragraphs, tree, replacements if tree is None else {})
    checked, _ = manuscript.load(result,Path(audit['source']).suffix.lower())
    expected = [replacements.get(number, para.text) for number, para in enumerate(paragraphs,1)]
    if [para.text for para in checked] != expected:
        raise ValueError('保存前回读未通过')
    return result, changes


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('mode', choices=['map','apply'])
    parser.add_argument('source', type=Path)
    parser.add_argument('reports', type=Path, nargs='+')
    parser.add_argument('--kind', choices=KINDS, default='auto', help='限定类型，同时为无类型标色指定含义')
    parser.add_argument('--report-kind', action='append', metavar='N=TYPE',
                        help='按传入顺序声明单份报告类型，如 1=aigc、2=similarity，可重复')
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--only-kind', choices=['aigc','similarity'], help='仅准写回已识别的指定报告类型')
    parser.add_argument('--color', choices=['red','orange','yellow','purple'], action='append', help='允许修改的颜色，默认仅 red')
    parser.add_argument('--term', action='append', default=[])
    parser.add_argument('-o','--output', type=Path, required=True)
    parser.add_argument('--html', type=Path)
    args = parser.parse_args()
    mapping = args.mode == 'map'
    if (mapping and (args.plan or args.color or args.term or args.only_kind)) or (not mapping and not args.plan):
        parser.error('map 只做定位；apply 必须提供 --plan，可选 --color 和 --term')
    if args.output.suffix.lower() != ('.json' if mapping else args.source.suffix.lower()):
        parser.error('map 输出 .json，apply 输出与原稿同格式的副本')
    if args.html and args.html.suffix.lower() != '.html':
        parser.error('--html 应使用 .html 路径')
    for path in (args.output, args.html):
        if path and (path.exists() or not path.parent.is_dir()):
            raise ValueError(f'文件已存在或目录无效：{path}')
    if len(args.reports) > 8 or any(path.stat().st_size > report_reader.MAX_BYTES for path in args.reports):
        raise ValueError('单批最多 8 份报告，每份不超过 32 MiB')
    audit, raw, paragraphs, tree = make_audit(args.source,args.reports,args.kind,args.report_kind)
    html = None
    if mapping:
        result = json.dumps(audit, ensure_ascii=False, indent=2).encode('utf-8')
        print(f'标色记录 {len(audit["marks"])} · {audit["counts"]} · 提示 {len(audit["warnings"])}')
        if args.html:
            from review_page import render
            html = render(audit)
    else:
        payload = json.loads(args.plan.read_text(encoding='utf-8-sig'))
        result, changes = revise(audit,raw,paragraphs,tree,payload,args.color or ['red'],args.term,args.only_kind)
        for change in changes:
            if change['note']:
                print(change['reason'].split(' · ')[0], change['note'])
        print(f'逐段回读一致，修改 {len(changes)} 处，涉及 {len(set(item["id"] for item in changes))} 段。')
        if args.html:
            html = manuscript.report(args.source.name, [], [], changes)
    with args.output.open('xb') as handle:
        handle.write(result)
    if html:
        with args.html.open('xb') as handle:
            handle.write(html)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, ImportError, KeyError, TypeError, zipfile.BadZipFile) as error:
        sys.exit(f'处理失败：{error}')
