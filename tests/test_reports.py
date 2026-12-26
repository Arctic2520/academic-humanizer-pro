"""Offline fixtures only: none of the reports contain third-party manuscripts."""

import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.shared import RGBColor
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import align
import image_report
import manuscript
import markings
import report_reader
import review_page


class ReportTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)

    def file(self, name, text):
        path = self.base / name
        path.write_text(text, encoding='utf-8')
        return path

    def test_label_contexts_and_zero(self):
        path = self.file('概览.txt', 'AI 特征值：19.8% 前部20% AI特征值：0.0% 中部60% AI特征值：1%')
        rows = report_reader.read_report(path)['candidates']
        self.assertEqual([(row['scope'],row['percent']) for row in rows],
                         [('总体候选',19.8),('局部',0),('局部',1)])
        path = self.file('指标.txt', '疑似AI生成文本占比:0.00% 显著疑似(可能性>85%)')
        self.assertEqual([row['percent'] for row in report_reader.read_report(path)['candidates']], [0])

    def test_metrics_do_not_merge(self):
        path = self.file('综合.txt', 'AIGC总体疑似度(高+中+轻):31% AIGC总体疑似度(高+中+轻):21%（加权计算）'
                         '全文总相似比：32.12% 复写率：15.21% 他引率：16.91% 参考文献相似比：7%')
        data = report_reader.read_report(path)
        self.assertTrue(data['warnings'])
        self.assertIn('加权计算',data['candidates'][1]['label'])
        self.assertEqual([item['percent'] for item in data['candidates'] if item['scope']=='总体候选'],[31,21,32.12])

    def test_report_comparison_is_opt_in(self):
        before = self.file('before.txt','疑似AI生成文本占比：25%')
        after = self.file('after.txt','疑似AI生成文本占比：20%')
        delta = 'change_percentage_points'
        self.assertNotIn(delta, report_reader.compare(before,after)['comparisons'][0])
        self.assertEqual(report_reader.compare(before,after,True)['comparisons'][0][delta],-5)
        other = self.file('other.txt','本文AIGC检测风险值为20%')
        for item in report_reader.compare(before,other,True)['comparisons']:
            self.assertNotIn(delta,item)

    def test_an_unknown_result_is_not_zero(self):
        path = self.file('无指标.html','<script>AI率：88%</script>AI率大于30% 复制比：104%')
        summary = report_reader.read_report(path)
        self.assertFalse(summary['candidates'])
        self.assertTrue(summary['warnings'])

    def test_region_headers_before_values(self):
        path = self.file('分布.txt','AI特征值:18.2% AIGC片段分布图 前部20% 中部60% 后部20% '
                         'AI特征值:0.0% AI特征值:18.30% AI特征值:36%')
        rows = report_reader.read_report(path)['candidates']
        self.assertEqual([(row['display'],row['region']) for row in rows],
                         [('18.2%',''),('0.0%','前部20%'),('18.30%','中部60%'),('36%','后部20%')])

    def test_offline_ocr_does_not_sum_or_guess(self):
        rows = [{'text':'嗅探到AI浓度:0%','colors':['green']},
                {'text':'1 片段1 100·00% 0·02%','colors':['green']},
                {'text':'NO.1 片段1 AIGC值0°C2%','colors':['green']}]
        results = image_report.interpret(rows,'识别',1,True)
        self.assertEqual(results[0]['display'],'0%')
        self.assertEqual(results[1]['share_candidate'],'100.00%')
        self.assertEqual(results[1]['score_candidate'],'0.02%')
        self.assertNotIn('score_candidate',results[2])

    def test_only_kind_and_round_trip_binding(self):
        source=ROOT/'examples/manuscript.txt'
        paths=[ROOT/'examples/AIGC演示.html',ROOT/'examples/查重演示.html']
        audit,raw,paras,tree=align.make_audit(source,paths)
        marked=audit['marks'][3]
        self.assertEqual(marked['kind'],'similarity')
        payload={'audit_sha256':audit['audit_sha256'],'edits':[
            {'id':marked['id'],'before':marked['original'],'after':'图像位移的长度标定尚未完成'}]}
        with self.assertRaisesRegex(ValueError,'报告类型'):
            align.revise(audit,raw,paras,tree,payload,['red'],[],'aigc')
        changed=align.make_audit(source,paths[::-1])[0]
        self.assertNotEqual(changed['audit_sha256'],audit['audit_sha256'])

    def test_untitled_word_reports_are_bound_to_declared_roles(self):
        sentences = ['实验人员先记录了相机的触发时刻。', '系统随后测量两帧之间的像素位移。']
        source = self.file('原稿.txt', '\n'.join(sentences))
        paths = []
        for label, sentence in zip(['A', 'B'], sentences):
            document = Document()
            document.add_paragraph().add_run(sentence).font.color.rgb = RGBColor(195, 0, 0)
            path = self.base / (label + '.docx')
            document.save(path)
            paths.append(path)
        unknown = align.make_audit(source, paths)[0]
        self.assertEqual([row['kind'] for row in unknown['marks']], ['unknown', 'unknown'])
        with self.assertRaisesRegex(ValueError, '分别指定'):
            align.make_audit(source, paths, 'aigc')
        roles = ['1=aigc', '2=similarity']
        audit, raw, paras, tree = align.make_audit(source, paths, report_kinds=roles)
        self.assertEqual([row['kind'] for row in audit['marks']], ['aigc', 'similarity'])
        self.assertIn('已指定为 查重', review_page.render(audit).decode())
        revised = '实验人员先记录相机的触发时刻。'
        plan = {'audit_sha256': audit['audit_sha256'], 'edits': [
            {'id': 'M0001', 'before': sentences[0], 'after': revised}]}
        text, _ = align.revise(audit, raw, paras, tree, plan, ['red'], [], 'aigc')
        self.assertEqual(text.decode().splitlines(), [revised, sentences[1]])
        other = align.make_audit(source, paths, report_kinds=['1=similarity', '2=aigc'])[0]
        with self.assertRaisesRegex(ValueError, '清单不匹配'):
            align.revise(other, raw, paras, tree, plan, ['red'], [])

    def test_role_declarations_reject_ambiguous_or_inconsistent_inputs(self):
        path = self.file('A.html', 'AI特征值：21%<p style="color:red">实验条件没有改变。</p>')
        source = self.file('source.txt', '实验条件没有改变。')
        for declaration in [['0=aigc'], ['2=aigc'], ['1=aigc', '1=aigc'], ['1=other'], ['1=similarity']]:
            with self.subTest(declaration=declaration), self.assertRaises(ValueError):
                align.make_audit(source, [path], report_kinds=declaration)
        with self.assertRaises(ValueError):
            align.report_roles([self.base/'包.zip'], ['1=aigc'], 'auto')
        with self.assertRaises(ValueError):
            align.report_roles([path], ['1=aigc'], 'aigc')

    def test_cross_report_overlap_is_protected(self):
        before = '仪器在整个实验过程中保持相同的采样频率。'
        source = self.file('source.txt', before)
        ai = self.file('AIGC.html', f'<span class="red">{before}</span>')
        similarity = self.file('查重.html', '<span class="red">整个实验过程中保持相同的采样频率</span>')
        audit, raw, paras, tree = align.make_audit(source, [ai, similarity])
        self.assertEqual(audit['marks'][0]['overlap_examples'], ['M0002'])
        self.assertIn('重叠', review_page.render(audit).decode())
        plan = {'audit_sha256': audit['audit_sha256'], 'edits': [
            {'id': 'M0001', 'before': before, 'after': '实验期间，仪器的采样频率保持不变。'}]}
        with self.assertRaisesRegex(ValueError, '未授权的 M0002'):
            align.revise(audit, raw, paras, tree, plan, ['red'], [], 'aigc')
        result, _ = align.revise(audit, raw, paras, tree, plan, ['red'], [])
        self.assertEqual(result.decode(), plan['edits'][0]['after'])

    def test_other_color_conflicts_but_adjacent_intervals_do_not(self):
        sentence = '程序先读取第一帧图像。'
        next_sentence = '相机随后记录第二帧图像。'
        source = self.file('source.txt', sentence + next_sentence)
        red = self.file('AIGC-1.html', f'<span class="red">{sentence}</span>')
        orange = self.file('AIGC-2.html', f'<span style="color:orange">{next_sentence}</span>')
        audit = align.make_audit(source, [red, orange])[0]
        self.assertNotIn('overlap_examples', audit['marks'][0])
        orange.write_text(f'<span style="color:orange">{sentence + next_sentence}</span>', encoding='utf-8')
        audit, raw, paras, tree = align.make_audit(source, [red, orange])
        plan = {'audit_sha256': audit['audit_sha256'], 'edits': [
            {'id': 'M0001', 'before': sentence, 'after': '程序先读取首帧图像。'}]}
        with self.assertRaisesRegex(ValueError, '重叠'):
            align.revise(audit, raw, paras, tree, plan, ['red'], [])

    def test_multiple_changes_in_one_paragraph(self):
        items = [{'id': 1, 'before': '原句', 'after': '改句', 'reason': '说明', 'note': ''}] * 2
        self.assertIn('修改 2 处，涉及 1 段', manuscript.report('示例', [], [], items).decode())

    def test_demo_only_changes_the_two_reviewed_sentences(self):
        out = self.base / '离线演示'
        subprocess.run([sys.executable, '-B', '-X', 'utf8', ROOT/'examples/demo.py', '--out', out],
                       check=True, capture_output=True)
        self.assertEqual({item.name for item in out.iterdir()},
                         {'review.html', 'changes.html', 'audit.json', 'plan.json', 'revised.txt'})
        self.assertIn('尚不能确定', (out/'revised.txt').read_text(encoding='utf-8'))

    def test_html_classes_script_and_hidden(self):
        report = self.file('AIGC.html','<style>.first{color:red}.second{background:#ffbe75}</style>'
                           '<p class="first">甲段<s>片段</s>仍在</p><mark>备注</mark>'
                           '<span class="second">乙段</span><font color="green">引用</font>'
                           '<span hidden style="color:red">隐藏</span><script>标红</script>')
        rows, _ = markings.extract(report,[])
        self.assertEqual([(row['color'],row['text']) for row in rows],
                         [('red','甲段片段仍在'),('yellow','备注'),('orange','乙段')])

    def test_structured_html_excludes_dashboard(self):
        path = self.file('报告.html','<p class="red">标题</p><span class="span-text span-ai">甲</span>'
                        '<span class="span-text span-mixed">乙</span>')
        items, _ = markings.extract(path,[])
        self.assertEqual([(item['text'],item['color'],item['kind']) for item in items],
                         [('甲','red','aigc'),('乙','orange','aigc')])

    def test_zip_prefers_marked_word_never_extracts(self):
        document = Document()
        document.add_paragraph().add_run('需要重新核对事实的一个片段').font.highlight_color = WD_COLOR_INDEX.RED
        stream = io.BytesIO()
        document.save(stream)
        pdf = io.BytesIO()
        canvas = Canvas(pdf)
        canvas.drawString(10,180,'AI score: 18%')
        canvas.save()
        path = self.base/'多稿.zip'
        with zipfile.ZipFile(path,'w') as archive:
            archive.writestr('演示/AIGC标红.docx',stream.getvalue())
            archive.writestr('演示/AIGC.pdf',pdf.getvalue())
            archive.writestr('__MACOSX/._article.docx',b'unreadable')
            archive.writestr('../localhost.txt','AI特征值：20%')
        self.assertEqual(report_reader.read_report(path)['files'],3)
        rows, warnings = markings.extract(path,[])
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['kind'],'aigc')
        self.assertTrue(warnings)
        self.assertFalse((self.base.parent/'localhost.txt').exists())

    def test_pdf_text_background_and_sixth_page(self):
        path = self.base/'AIGC.pdf'
        canvas = Canvas(str(path), pagesize=(380,280))
        for index in range(5):
            canvas.drawString(15,200,'AI score: 17%' if index == 0 else 'No annotations')
            canvas.showPage()
        canvas.setFillColorRGB(.85,.10,.12)
        canvas.drawString(15,230,'Measured distance changed')
        canvas.setFillColorRGB(1,.53,.12)
        canvas.rect(14,197,167,14,stroke=0,fill=1)
        canvas.setFillColorRGB(0,0,0)
        canvas.drawString(15,200,'Baseline was not measured')
        canvas.showPage()
        canvas.save()
        items, warnings = markings.extract(path,[])
        self.assertFalse(warnings)
        self.assertEqual([(item['page'],item['color']) for item in items],[(6,'red'),(6,'orange')])
        self.assertEqual(report_reader.read_report(path)['candidates'][0]['percent'],17)

    def test_same_layout_can_resolve_repeated_sentence(self):
        sentence = '仪器的采样频率在实验过程中保持不变。'
        source = self.file('source.txt',sentence+'\n'+sentence)
        document = Document()
        document.add_paragraph(sentence)
        document.add_paragraph().add_run(sentence).font.color.rgb = RGBColor.from_string('F12828')
        marked = self.base/'AIGC.docx'
        document.save(marked)
        row = align.make_audit(source,[marked])[0]['marks'][0]
        self.assertEqual(row['target'],2)
        self.assertEqual(row['anchor'],'同版逐段核对')
        html = self.file('AIGC.html','<span class="red">'+sentence+'</span>')
        self.assertEqual(align.make_audit(source,[html])[0]['marks'][0]['status'],'多处命中')

    def test_unresolved_fragments_and_canonical_match(self):
        source = self.file('source.txt','设备保持 ２ 秒后回到初始状态。另有短句。\n下一个物体的位置尚未固定。')
        report = self.file('AIGC.html','<p class="red">设备保持2秒后回到初始状态。</p>'
                           '<p class="red">另有短句。</p><p class="red">另有短句。下一个物体</p>'
                           '<p class="red">已删除内容</p>')
        rows = align.make_audit(source,[report])[0]['marks']
        self.assertEqual([row['status'] for row in rows],[align.READY,'短片段待核','跨段','未匹配'])
        self.assertIn(' ２ ',rows[0]['original'])

    def test_only_selected_color_and_fact_guards(self):
        source = ROOT/'examples/manuscript.txt'
        files = [ROOT/'examples/AIGC演示.html',ROOT/'examples/查重演示.html']
        audit,raw,paras,tree = align.make_audit(source,files)
        self.assertEqual(audit['counts'],{align.READY:4,'未匹配':1})
        def run(index, after, sha=None):
            item = audit['marks'][index]
            payload = {'audit_sha256':sha or audit['audit_sha256'],
                       'edits':[{'id':item['id'],'before':item.get('original',''),'after':after}]}
            return align.revise(audit,raw,paras,tree,payload,['red'],[])
        with self.assertRaises(ValueError):
            run(0,'不允许旧版计划','old')
        with self.assertRaises(ValueError):
            run(2,'这段橙色文字不能被修改。')
        with self.assertRaises(ValueError):
            run(4,'此段不在原文。')
        with self.assertRaises(ValueError):
            run(1,'在 20 次测试中，有 5 次未启动。')
        result, _ = run(1,'装置在 20 次测试中有 2 次未能启动。')
        self.assertEqual(result,raw.replace(audit['marks'][1]['original'].encode(),
                                           '装置在 20 次测试中有 2 次未能启动。'.encode()))

    def test_preserve_mixed_word_runs_and_table(self):
        document = Document()
        para = document.add_paragraph()
        para.add_run('保留加粗。').bold = True
        para.add_run('程序对输入图像')
        para.add_run('进行处理。')
        para.add_run('[4]').font.superscript = True
        document.add_table(rows=1,cols=1).cell(0,0).text='表格不变'
        source = self.base/'source.docx'
        document.save(source)
        report = self.file('AIGC.html','<p class="red">程序对输入图像进行处理。</p>')
        audit,raw,paras,tree=align.make_audit(source,[report])
        payload={'audit_sha256':audit['audit_sha256'],
                 'edits':[{'id':'M0001','before':'程序对输入图像进行处理。','after':'程序处理输入图像。'}]}
        result,_=align.revise(audit,raw,paras,tree,payload,['red'],[])
        checked = Document(io.BytesIO(result))
        self.assertEqual(checked.paragraphs[0].text,'保留加粗。程序处理输入图像。[4]')
        self.assertTrue(checked.paragraphs[0].runs[0].bold)
        self.assertTrue(checked.paragraphs[0].runs[-1].font.superscript)
        self.assertEqual(checked.tables[0].cell(0,0).text,'表格不变')
        self.assertEqual(source.read_bytes(),raw)

    def test_duplicate_plans_and_cross_style(self):
        document=Document()
        para=document.add_paragraph('在已有记录中')
        para.add_run('未发现其他异常情况。').bold=True
        source=self.base/'source.docx'
        document.save(source)
        first=self.file('AIGC.html','<p class="red">在已有记录中未发现其他异常情况。</p>')
        second=self.file('查重.html','<p class="red">未发现其他异常情况。</p>')
        audit,raw,paras,tree=align.make_audit(source,[first,second])
        self.assertEqual(audit['marks'][0]['status'],'只读')
        edit={'id':'M0002','before':'未发现其他异常情况。','after':'未发现其他异常。'}
        with self.assertRaises(ValueError):
            align.revise(audit,raw,paras,tree,{'audit_sha256':audit['audit_sha256'],'edits':[edit,edit]},['red'],[])

    def test_output_escaping_and_no_overwrite(self):
        source = self.file('source.txt','原稿正文中含有一段普通的检测文本。')
        report = self.file('AIGC.html','<p style="color:red">&lt;script&gt;不应执行&lt;/script&gt;</p>')
        audit=align.make_audit(source,[report])[0]
        html=review_page.render(audit).decode()
        self.assertIn('&lt;script&gt;',html)
        self.assertNotIn('<script>',html)
        target=self.file('result.json','already exists')
        run=subprocess.run([sys.executable,'-B','-X','utf8',ROOT/'scripts/align.py','map',
                            source,report,'-o',target],capture_output=True)
        self.assertNotEqual(run.returncode,0)
        self.assertEqual(target.read_text(encoding='utf-8'),'already exists')

    def test_locks(self):
        for original, changed in [('保留[1]。','保留[2]。'), ('10 mm','10 cm'),
                                  ('“原话”','“改过的原话”'),('表 1','表 2'),('像素位移','位移')]:
            with self.subTest(original=original), self.assertRaises(ValueError):
                manuscript.validate(original,changed,['像素位移'])


if __name__ == '__main__':
    unittest.main()
