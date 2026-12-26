"""Self-contained, script-free HTML for reviewing matched and unmatched marks."""

from html import escape

from markings import PALETTE

KIND = {'aigc':'AIGC', 'similarity':'查重', 'unknown':'类型待确认'}

STYLE = """
*{box-sizing:border-box}body{background:#f5f6f3;color:#173c37;font:16px/1.8 system-ui,"Microsoft YaHei",sans-serif;margin:0}
main{max-width:1020px;margin:0 auto;padding:36px 30px 70px;overflow-wrap:anywhere}
header{border-top:4px solid #137564;border-bottom:1px solid #cdd8d2;padding:20px 0}
h1,h2,p{margin:0}h1{font-size:clamp(25px,4vw,38px);line-height:1.45}h2{font-size:21px;margin:25px 0 10px}
small,footer,summary{font-size:14px;color:#486760}summary{cursor:pointer}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:18px}
.stats div,article,details{background:white;border:1px solid #d9e1db;border-radius:9px;padding:14px 18px}
.stats strong{display:block;font-size:30px;color:#006854;line-height:1.25}
details{margin:15px 0}details p{font-size:14px;padding-top:6px}
.alert{color:#754019;background:#fff8e9;padding:12px 15px;margin:12px 0;border-left:3px solid #be793c;font-size:14px}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:left;border-bottom:1px solid #e4eae6;padding:7px 4px;vertical-align:top}
td:first-child{width:36%}td:last-child{font-weight:600;white-space:nowrap;width:14%;text-align:right}
input{position:absolute;opacity:0;width:1px;height:1px}label{display:inline-block;border:1px solid #ccd8d2;border-radius:20px;padding:4px 13px;margin:6px 4px 8px 0;cursor:pointer;font-size:14px}
input:checked+label{background:#095b4c;color:white;border-color:#095b4c}input:focus-visible+label{outline:3px solid #d2691e}
.filter{display:inline-block;min-width:64px}.filters{margin-bottom:12px}
section{counter-reset:visible}article{counter-increment:visible}
section:after{content:"当前显示 " counter(visible) " 条记录";display:block;font-size:14px;color:#486760}
article{margin:12px 0;border-left:4px solid var(--ink);padding:16px 20px}
.red{--ink:#ab3832;--shade:#ffe6e2}.orange{--ink:#94460a;--shade:#ffebd7}
.purple{--ink:#6144a2;--shade:#eee6ff}.yellow{--ink:#785200;--shade:#fff5c7}
.underline{--ink:#455c68;--shade:#e6f0f3}.underline mark{text-decoration:underline}
.meta{display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px;font-size:14px}
.meta b{color:var(--ink)}article p{margin:12px 0;white-space:pre-wrap;color:#66736f}
mark{color:#232d2a;background:var(--shade);padding:2px 0;box-decoration-break:clone}
footer{padding-top:10px;border-top:1px solid #edf1ed}
@media screen{
#red:checked~section article:not(.red),#orange:checked~section article:not(.orange),
#yellow:checked~section article:not(.yellow),#purple:checked~section article:not(.purple),
#underline:checked~section article:not(.underline),#unknown:checked~section article:not(.unknown),
#unresolved:checked~section article:not(.unresolved),
#similarity:checked~section article:not(.similarity),#aigc:checked~section article:not(.aigc),
#ready:checked~section article:not(.ready){display:none}}
@media(max-width:600px){main{padding:18px 12px}.stats{gap:5px}.stats div{padding:10px}.stats strong{font-size:24px}article{padding:14px}.stats small{font-size:12px}}
@media print{body{background:white}article{break-inside:avoid}label,input,.filter{display:none}mark{border-bottom:1px solid var(--ink)}}
"""


def location(item):
    page = item.get('page')
    part = f'第 {page} 页' if page else ''
    if item.get('last_page',page) != page:
        part = f'第 {page}–{item["last_page"]} 页'
    if item.get('paragraph'):
        part = f'报告段 {item["paragraph"]}'
    if item.get('line'):
        part = f'HTML 行 {item["line"]}'
    return escape(f'R{item["report"]} · {item["file"]} {part}')


def advice(row):
    if row['status'] != '唯一定位':
        return row.get('reason', '先核对报告与原稿版本、上下文和标记边界。此条不自动写回。')
    if row['kind'] == 'unknown':
        return '请先依据图例确认这是查重还是 AIGC 报告。'
    if row.get('overlap_examples'):
        return '与其他类型或颜色的标记重叠，涉及 ' + '、'.join(row['overlap_examples']) + ' 等。先核对引用和改动边界。'
    if row['kind'] == 'similarity':
        return '先查相似来源，区分直接引用、规范术语与应当归因的转述。保留出处。'
    if row['signals']:
        return '可核对：' + '；'.join(row['signals'][:3])
    return '核实本段的论点、依据和适用条件。没有实质问题时可以保留。'


def render(audit):
    rows = audit['marks']
    ready = audit['counts'].get('唯一定位', 0)
    stats = [(len(rows),'标色记录'),(ready,'唯一定位，可复核'),(len(rows)-ready,'只读或待核对')]
    parts = ['<!doctype html><html lang="zh-CN"><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<meta http-equiv="Content-Security-Policy" content="default-src \'none\';style-src \'unsafe-inline\'">',
             '<title>标色定位与复核</title>', f'<style>{STYLE}</style><body><main>',
             f'<header><small>中文学术写作优化　/　{escape(audit["source"])}</small>',
             '<h1>标色定位与复核</h1><p>记录数不是风险比例。颜色按原报告图例解释，定位成功不等于需要修改。</p></header>',
             '<div class="stats">']
    parts.extend(f'<div><strong>{number}</strong><small>{label}</small></div>' for number,label in stats)
    parts.append('</div>')
    for index, report in enumerate(audit['reports'], 1):
        role = f' · 已指定为 {KIND[report["declared_kind"]]}' if report.get('declared_kind') else ''
        parts.append(f'<p><small>R{index}　{escape(report["name"])}{role}</small></p>')
    if audit['warnings']:
        parts.append('<div class="alert">' + ''.join(f'<p>{escape(note)}</p>' for note in audit['warnings']) + '</div>')
    if audit['metrics']:
        parts.append('<details open><summary>报告中的百分数 · 请核对原表</summary><table>')
        for item in audit['metrics']:
            scope = ' · '.join(filter(None,[KIND[item['type']], item['scope'], item['region']]))
            parts.append(f'<tr><td>{escape(item["label"])}<br><small>{escape(scope)}</small></td>'
                         f'<td>{location(item)}</td><td>{escape(item["display"])}</td></tr>')
        parts.append('</table></details>')
    parts.append('<h2>按原稿核对</h2>')
    groups = [
        ('kind','类别',[(key,label) for key,label in KIND.items() if any(row['kind']==key for row in rows)]),
        ('color','标记',[(key,label) for key,label in PALETTE.items() if any(row['color']==key for row in rows)]),
        ('status','定位',[('ready','唯一定位'),('unresolved','只读或待核')]),
    ]
    if rows:
        for field, title, filters in groups:
            parts.append(f'<small class="filter">{title}</small>')
            for key,label in [(f'all-{field}','全部')] + filters:
                checked = ' checked' if key.startswith('all-') else ''
                parts.append(f'<input type="radio" name="{field}" id="{key}"{checked}><label for="{key}">{label}</label>')
            parts.append('<br>')
    parts.append('<section>')
    for row in rows:
        state = 'ready' if row['status']=='唯一定位' else 'unresolved'
        number = row.get('target')
        pos = f'原稿第 {number} 段' if number else '报告摘句'
        if row.get('paragraphs'):
            pos += ' · 涉及段号 ' + '、'.join(str(value) for value in row['paragraphs'])
        if row.get('anchor'):
            pos += ' · ' + row['anchor']
        parts.append(f'<article class="{state} {row["color"]} {row["kind"]}"><div class="meta">'
                     f'<b>{row["id"]} · {PALETTE[row["color"]]} · {KIND[row["kind"]]}</b>'
                     f'<span>{pos} / {row["status"]}</span></div><small>{location(row)} · {escape(row["method"])}</small>'
                     f'<p>{escape(row.get("left",""))}<mark>{escape(row.get("original", row["text"]))}</mark>'
                     f'{escape(row.get("right",""))}</p><footer>{escape(advice(row))}</footer></article>')
    parts.append('</section><small>本页含原文片段，请按原稿同等保密。打印时包含所有记录。</small></main></body></html>')
    return ''.join(parts).encode('utf-8')
