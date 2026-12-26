"""Opt-in, read-only OCR for Windows screenshots and image-only PDF reports."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unicodedata

from report_reader import MAX_BYTES, candidates


def page_images(path, selection):
    from PIL import Image
    if path.suffix.lower() == '.pdf':
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            for number in selection:
                if not 1 <= number <= len(pdf.pages):
                    raise ValueError(f'页码超出范围：{number}')
                page = pdf.pages[number-1]
                if page.width <= 0 or page.height <= 0:
                    raise ValueError('报告页尺寸无效')
                size = min(1920, int(3200*page.width/page.height))
                if size < 200:
                    raise ValueError('报告页过长，请提供分段截图')
                yield number, page.to_image(width=size).original.convert('RGB')
                page.close()
    else:
        if selection != [1] or path.suffix.lower() not in {'.png','.jpg','.jpeg','.webp'}:
            raise ValueError('请提供 PDF、PNG、JPEG 或 WebP；图片仅有第 1 页')
        with Image.open(path) as image:
            if image.width*image.height > 25000000:
                raise ValueError('图片过大，请分段提供')
            image.thumbnail((3200,3200))
            yield 1, image.convert('RGB')


def read_windows(image):
    if sys.platform != 'win32':
        raise ValueError('此功能需要 Windows 简体中文 OCR。其他系统请人工核对截图。')
    engine = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    helper = Path(__file__).with_name('ocr_windows.ps1')
    with TemporaryDirectory() as folder:
        page = Path(folder)/'page.png'
        image.save(page)
        result = subprocess.run([str(engine), '-NoProfile', '-NonInteractive', '-File', str(helper),
                                 '-ImagePath', str(page)], capture_output=True, timeout=60,
                                creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise ValueError('Windows OCR 不可用，请检查简体中文语言包和脚本运行权限；也可直接核对原图。')
    return json.loads(result.stdout.decode('utf-8-sig'))


def row_color(image, box):
    left, top = max(box['left'],0), max(box['top'],0)
    right, bottom = min(image.width,box['right']), min(image.height,box['bottom'])
    if left >= right or top >= bottom:
        return ''
    tile = image.crop((left,top,right,bottom))
    samples = tile.resize((min(tile.width,240),min(tile.height,24)))
    counts = {'red':0,'orange':0,'green':0}
    for count, (red,green,blue) in samples.getcolors(samples.width*samples.height) or []:
        if red - blue > 48 and red - green >= 25:
            counts['red' if (green-blue) < (red-green)*.65 else 'orange'] += count
        elif green - red > 25 and green - blue > 35:
            counts['green'] += count
    choice = max(counts,key=counts.get)
    return choice if counts[choice] > max(4,samples.width*samples.height*.02) else ''


def lines_from_boxes(boxes):
    groups = []
    for box in sorted(boxes,key=lambda item:item['top']):
        middle = (box['top']+box['bottom'])/2
        if groups and abs(groups[-1][0]-middle) <= max(4,(box['bottom']-box['top'])*.56):
            groups[-1][1].append(box)
        else:
            groups.append((middle,[box]))
    rows = []
    for _, group in groups:
        group.sort(key=lambda box:box['left'])
        cells = [re.sub(r'\s+','',unicodedata.normalize('NFKC',box['text'])) for box in group]
        compact = ' '.join(cells)
        colors = sorted(set(box.get('color') for box in group if box.get('color')))
        rows.append({'top':group[0]['top'], 'text':compact, 'colors':colors})
    return rows


def interpret(rows, name, page, zhuque):
    results = []
    for row in rows:
        text = row['text'].replace(' ','')
        if '%' not in text:
            continue
        if zhuque and re.search(r'嗅探到.{0,5}度', text):
            match = re.search(r'(\d{1,3}(?:\.\d+)?)%',text)
            if match and float(match[1]) <= 100:
                results.append({'page':page, 'label':'嗅探到AI浓度（候选）', 'display':match[0],
                                'scope':'总体候选', 'raw':text})
            continue
        if '片段' in text:
            detail = {'page':page, 'label':'片段行', 'scope':'局部', 'raw':row['text'], 'colors':row['colors']}
            if zhuque:
                cells = row['text'].split()
                values = [cell.replace('·','.') for cell in cells if re.fullmatch(r'\d{1,3}(?:[.·]\d+)?%', cell)]
                if len(values)==2 and all(float(value[:-1])<=100 for value in values):
                    detail.update(share_candidate=values[0],score_candidate=values[1])
            results.append(detail)
            continue
        for item in candidates(text.encode(),name+'.txt'):
            results.append({'page':page,'label':item['label'],'display':item['display'],
                            'scope':'待核对','raw':text})
    return results


def read(path, selection):
    if len(selection)>10 or len(set(selection))!=len(selection):
        raise ValueError('单次最多 10 页，不要重复指定页码')
    if path.stat().st_size > MAX_BYTES:
        raise ValueError('输入文件不得超过 32 MiB')
    pages, metrics = [], []
    zhuque = '朱雀' in path.name
    for number, image in page_images(path, selection):
        boxes = read_windows(image)
        for box in boxes:
            box['color'] = row_color(image,box)
        rows = lines_from_boxes(boxes)
        zhuque = zhuque or any('朱雀' in row['text'] for row in rows[:5])
        pages.append({'page':number, 'rows':rows})
        metrics.extend(interpret(rows,path.name,number,zhuque))
    return {'note':'本地 OCR 候选，必须对照原图。颜色是行内线索，不是编辑范围；片段分数不等于全文。'
                   '识别文字、标点和百分数可能出错，禁止将本文件直接用于自动写回。',
            'file':path.name,'metrics':metrics,'pages':pages}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('source',type=Path)
    parser.add_argument('--pages',type=int,nargs='+',default=[1],help='默认仅首面，每次至多十页')
    parser.add_argument('-o','--output',required=True,type=Path)
    args = parser.parse_args()
    if args.output.suffix.lower()!='.json' or args.output.exists():
        parser.error('请提供未占用的 JSON 输出路径')
    result = read(args.source, args.pages)
    with args.output.open('x',encoding='utf-8') as handle:
        json.dump(result,handle,ensure_ascii=False,indent=2)
    print(f'已读 {len(result["pages"])} 页，提取 {len(result["metrics"])} 个候选。请对照原图核实。')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, ImportError, subprocess.TimeoutExpired) as error:
        sys.exit(f'OCR 失败：{error}')
