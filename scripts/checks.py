"""Opt-in LLMAPI check orders. No network for info, read or preview."""

import argparse
import hashlib
import http.client
import io
import json
import os
import re
import secrets
import sys
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path

from report_reader import MAX_BYTES, compare, read_report


HOST = 'api.llmapi.fit'
BASE = '/api/v1/check/'
KEY = 'LLMAPI_CHECK_KEY'
PUBLIC_FIELDS = ('order_no', 'product_key', 'product_name', 'status', 'char_count', 'fee_yuan',
                 'platform', 'category', 'billing_type', 'has_report', 'created_at', 'completed_at')


def multipart(payload):
    boundary = secrets.token_hex(24)
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
             for name, value in payload.items()]
    return (''.join(parts) + f'--{boundary}--\r\n').encode('utf-8'), 'multipart/form-data; boundary=' + boundary


def request(method, route, payload=None, binary=False):
    token = os.getenv(KEY, '').strip()
    if not token:
        raise ValueError(f'未配置 {KEY}，未发出请求。不要将密钥贴入对话。')
    headers = {'Authorization':'Bearer ' + token, 'Accept':'application/zip' if binary else 'application/json'}
    body = None
    if payload is not None:
        body, headers['Content-Type'] = multipart(payload)
    connection = http.client.HTTPSConnection(HOST, timeout=35)
    try:
        connection.request(method, BASE + route, body=body, headers=headers)
        response = connection.getresponse()
        if not 200 <= response.status < 300:
            raise ValueError(f'服务返回 HTTP {response.status}，未跟随重定向或重试。')
        limit = MAX_BYTES if binary else 2 * 1024 * 1024
        raw = response.read(limit+1)
        if len(raw) > limit:
            raise ValueError('接口响应超出大小限制')
    except (OSError, http.client.HTTPException, UnicodeError):
        raise ValueError('网络或请求失败，未重试。') from None
    finally:
        connection.close()
    if binary:
        if not zipfile.is_zipfile(io.BytesIO(raw)):
            raise ValueError('响应不是有效的报告 ZIP')
        return raw
    reply = json.loads(raw)
    if not isinstance(reply, dict) or (method == 'POST' and reply.get('code') != 'success'):
        raise ValueError('服务未确认成功，未输出接口原始内容。')
    return reply


def order_number(value):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,96}', value):
        raise ValueError('请输入有效订单号')
    return value


def money(value):
    amount = Decimal(str(value))
    if not amount.is_finite() or amount < 0 or amount != amount.quantize(Decimal('0.01')):
        raise ValueError('金额应为非负、最多两位小数的人民币金额')
    return amount


def summary(data, expected=None):
    if not isinstance(data, dict) or not isinstance(data.get('order_no'), str):
        raise ValueError('未取得订单号，需人工核查订单')
    if expected and data['order_no'] != expected:
        raise ValueError('订单号不一致，已停止')
    return {field:data[field] for field in PUBLIC_FIELDS if field in data}


def lookup(number, page):
    if page < 1:
        raise ValueError('页码必须为正整数')
    result = request('GET', f'orders?page={page}&page_size=50')
    for item in result.get('orders', []):
        if item.get('order_no') == number:
            return summary(item, number)
    raise ValueError(f'第 {page} 页没有该订单，可指定 --page 查询历史页；不会自动新建订单')


def prepare(args):
    if args.source.suffix.lower() != '.txt' or args.source.stat().st_size > 3 * 1024 * 1024:
        raise ValueError('请使用已确认内容的 UTF-8 纯文本文件（最大 3 MiB）')
    content = args.source.read_text(encoding='utf-8-sig')
    if not content.strip() or not 1 <= len(args.title.strip()) <= 255 or not 1 <= len(args.author.strip()) <= 100:
        raise ValueError('请核对正文、标题（1–255 字）和作者（1–100 字）')
    if not re.fullmatch(r'(?:vip|wf)_[a-z0-9_]+', args.product):
        raise ValueError('请从产品清单选取有效的 product_key')
    payload = {'product_key':args.product, 'title':args.title.strip(), 'author':args.author.strip(),
               'text':content, 'auto_submit':'false'}
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    preview = {'host':HOST, 'product_key':args.product, 'title':args.title, 'author_included':True,
               'characters':len(content), 'upload_sha256':digest, 'auto_submit':False}
    return preview, payload


def execute(args):
    action = args.action
    if action == 'info':
        return {'host':HOST, 'key_configured':bool(os.getenv(KEY, '').strip()), 'network_used':False}
    if action == 'read':
        report = read_report(args.source)
        if getattr(args, 'marks', None):
            from markings import extract
            if args.marks.suffix.lower() != '.json' or args.marks.exists():
                raise ValueError('请为标色摘句选择未占用的 .json 路径')
            items, warnings = extract(args.source, report['candidates'])
            report['warnings'].extend(warnings)
            report['mark_count'] = len(items)
            with args.marks.open('x', encoding='utf-8') as handle:
                json.dump({'summary':report,'marks':items}, handle, ensure_ascii=False, indent=2)
        return report
    if action == 'compare':
        return compare(args.before, args.after, args.same_basis)
    if action == 'products':
        products = request('GET', 'products').get('products')
        if not isinstance(products, list):
            raise ValueError('产品列表格式有变，请核对服务文档')
        fields = ('product_key', 'name', 'platform', 'category', 'billing_type', 'unit_price_yuan', 'max_chars')
        return [{key:item[key] for key in fields if key in item} for item in products]
    if action in {'preview', 'quote'}:
        preview, payload = prepare(args)
        if action == 'preview':
            return preview
        if args.approve_upload != preview['upload_sha256']:
            raise ValueError('送检内容或产品与预览不一致，未上传')
        return summary(request('POST', 'orders', payload))
    route = 'orders/' + order_number(args.order)
    current = lookup(args.order, args.page)
    if action == 'order':
        return current
    if action == 'download':
        if current.get('has_report') is not True or current.get('status') != 'completed':
            raise ValueError('报告尚不可下载，请查看订单状态或有效期')
        if args.output.suffix.lower() != '.zip' or args.output.exists():
            raise ValueError('请选择未占用的 .zip 路径')
        raw = request('GET', route+'/report', binary=True)
        with args.output.open('xb') as handle:
            handle.write(raw)
        return {'order':current, 'saved':str(args.output), 'report':read_report(args.output)}
    if action != 'confirm' or current.get('status') != 'submitted' or not (current.get('char_count') or 0) > 0:
        raise ValueError('订单不是待确认状态，未发出扣费请求')
    if current.get('product_key') != args.product or money(current.get('fee_yuan')) != money(args.approve_yuan):
        raise ValueError('产品或金额与授权不一致，未发出扣费请求')
    return summary(request('POST', route+'/confirm'), args.order)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest='action', required=True)
    modes.add_parser('info', help='离线检查配置，不显示密钥')
    reader = modes.add_parser('read', help='离线读取报告')
    reader.add_argument('source', type=Path)
    reader.add_argument('--marks', type=Path, help='额外将标色候选存入新 JSON 文件')
    comparison = modes.add_parser('compare', allow_abbrev=False, help='并列两个本地报告的总体指标')
    comparison.add_argument('before', type=Path)
    comparison.add_argument('after', type=Path)
    comparison.add_argument('--same-basis', action='store_true', help='已核实产品、范围、版本和指标均可比')
    modes.add_parser('products', help='在线列出产品、计价和上传限制')
    for action in ('preview','quote'):
        command = modes.add_parser(action, allow_abbrev=False, help='离线预览' if action=='preview' else '上传文本创建待确认订单')
        command.add_argument('source', type=Path)
        command.add_argument('--title', required=True)
        command.add_argument('--product', required=True)
        command.add_argument('--author', required=True)
        if action == 'quote':
            command.add_argument('--approve-upload', required=True, help='预览摘要；须先获上传授权')
    for action in ('order','download','confirm'):
        command = modes.add_parser(action, allow_abbrev=False, help={'order':'查订单','download':'取报告','confirm':'确认付费送检'}[action])
        command.add_argument('order')
        command.add_argument('--page', type=int, default=1, help='在指定历史页查找订单，每页 50 笔')
        if action == 'download':
            command.add_argument('-o','--output', type=Path, required=True)
        if action == 'confirm':
            command.add_argument('--product', required=True)
            command.add_argument('--approve-yuan', required=True, help='用户确认的精确人民币金额')
    args = parser.parse_args()
    try:
        print(json.dumps(execute(args), ensure_ascii=False, indent=2))
    except (OSError, ValueError, InvalidOperation, TypeError, KeyError, zipfile.BadZipFile) as error:
        hint = ' 如已发出写请求，结果可能未知，请先核对平台订单，勿重复下单或扣费。' if args.action in {'quote','confirm'} else ''
        sys.exit(f'处理失败：{error}。{hint}')


if __name__ == '__main__':
    main()
