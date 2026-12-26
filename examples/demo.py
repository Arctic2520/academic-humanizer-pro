"""Run the two fictional reports end to end. Never read a user's manuscript."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile


SAMPLES = Path(__file__).resolve().parent
SCRIPT = SAMPLES.parent / 'scripts' / 'align.py'
SOURCE = SAMPLES / 'manuscript.txt'
REPORTS = [SAMPLES / 'AIGC演示.html', SAMPLES / '查重演示.html']
REVISIONS = {
    '在实验方法方面，研究人员首先对触发信号进行采集，随后对相机输出信号进行记录。': (
        '研究人员先采集触发信号，随后记录相机输出信号。',
        '删去空泛的分项开头，保留动作和记录顺序。',
    ),
    '值得注意的是，在 20 次测试中，装置有 2 次未能启动。': (
        '20 次测试中，装置有 2 次未能启动。',
        '直接报告观察结果，保留次数和否定。',
    ),
}


def run(mode, *arguments):
    command = [sys.executable, '-B', '-X', 'utf8', SCRIPT, mode, SOURCE, *REPORTS, *arguments]
    subprocess.run(command, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, help='新建输出目录，已有目录不会覆盖')
    args = parser.parse_args()
    if args.out:
        folder = args.out.resolve()
        folder.mkdir(parents=True, exist_ok=False)
    else:
        folder = Path(tempfile.mkdtemp(prefix='demo-output-', dir=Path.cwd()))
    audit_file = folder / 'audit.json'
    plan_file = folder / 'plan.json'
    result_file = folder / 'revised.txt'
    run('map', '-o', audit_file, '--html', folder / 'review.html')
    audit = json.loads(audit_file.read_text(encoding='utf-8'))
    edits = []
    for mark in audit['marks']:
        if (mark['kind'], mark['color'], mark['status']) != ('aigc', 'red', '唯一定位'):
            continue
        before = mark['original']
        after, reason = REVISIONS[before]
        edits.append({'id': mark['id'], 'before': before, 'after': after, 'reason': reason})
    if len(edits) != 2 or {edit['before'] for edit in edits} != set(REVISIONS):
        raise ValueError('示例与预期不符，停止写入')
    plan = {'audit_sha256': audit['audit_sha256'], 'edits': edits}
    plan_file.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding='utf-8')
    run('apply', '--plan', plan_file, '--only-kind', 'aigc',
        '-o', result_file, '--html', folder / 'changes.html')
    expected = SOURCE.read_bytes()
    for before, (after, _) in REVISIONS.items():
        if expected.count(before.encode()) != 1:
            raise ValueError('示例原句不唯一')
        expected = expected.replace(before.encode(), after.encode(), 1)
    if result_file.read_bytes() != expected:
        raise ValueError('复核失败，检查两处选区以外的字节')
    print('虚构演示通过。只改了两处 AIGC 红色原句，其余字节全部保留。')
    print(f'打开 {folder / "review.html"} 查看定位，打开 {folder / "changes.html"} 查看对照。')


if __name__ == '__main__':
    main()
