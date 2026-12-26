from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from email.parser import BytesParser
import os, io, json, sys, zipfile, subprocess, unittest
from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject, DictionaryObject

root = Path(__file__).resolve().parents[1]
scripts = root / 'scripts'
sys.path.insert(0, str(scripts))
import checks, report_reader


class OfflineQueries(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.src = self.base/'模拟论文.txt'
        self.src.write_text('标题：用于测试的模拟正文。\n正文里的“中文”与 = 和 & 符号要保持原样。', encoding='utf8')
        self.options = SimpleNamespace(action='preview',source=self.src,product='vip_aigc',title='示例题名',author='模拟作者',
                                       order='CK123', approve_yuan='2.30', page=1, output=self.base/'报告.zip')
        self.record = {'order_no':'CK123', 'char_count':1320, 'fee_yuan':2.3, 'product_key':'vip_aigc', 'status':'submitted', 'has_report':False}
        self.listing = {'orders':[{'order_no':'CK999','title':'无关订单标题'},self.record]}
        self.network = patch.object(checks.http.client,'HTTPSConnection').start()
        self.addCleanup(patch.stopall)
        self.client = self.network.return_value
        patch.dict(os.environ, {checks.KEY:'mock-unit-test-token'}).start()

    def reply(self, *data):
        self.client.getresponse.return_value.status=200
        self.client.getresponse.return_value.read.side_effect = [item if isinstance(item,bytes) else json.dumps(item).encode() for item in data]

    def run_action(self, mode):
        self.options.action = mode
        return checks.execute(self.options)

    def test_quote(self):
        preview = self.run_action('preview')
        self.assertNotIn('正文',str(preview))
        self.options.approve_upload = preview['upload_sha256']
        self.network.assert_not_called()
        self.reply({'code':'success','order_no':'CK123','status':'pending'})
        self.assertEqual(self.run_action('quote')['status'],'pending')
        self.network.assert_called_once_with('api.llmapi.fit',timeout=35)
        call = self.client.request.call_args
        self.assertEqual(call.args,('POST','/api/v1/check/orders'))
        message=BytesParser().parsebytes(b'Content-Type: '+call.kwargs['headers']['Content-Type'].encode()+b'\r\n\r\n'+call.kwargs['body'])
        fields={part.get_param('name',header='content-disposition'):part.get_payload(decode=True).decode('utf8') for part in message.get_payload()}
        self.assertEqual(fields,{'title':'示例题名','product_key':'vip_aigc','author':'模拟作者','text':self.src.read_text(encoding='utf8'),'auto_submit':'false'})

    def test_hash_and_key(self):
        self.options.approve_upload=self.run_action('preview')['upload_sha256']
        self.src.write_text('另一版正文', encoding='utf8')
        with self.assertRaises(ValueError): self.run_action('quote')
        os.environ.pop(checks.KEY)
        with self.assertRaises(ValueError): self.run_action('products')
        self.assertFalse(self.run_action('info')['key_configured'])
        self.network.assert_not_called()

    def test_query(self):
        self.reply({'products':[{'product_key':'wf_undergraduate','category':'check','unit_price_yuan':1.1}]},self.listing)
        self.assertEqual(self.run_action('products')[0]['category'],'check')
        self.assertNotIn('CK999',str(self.run_action('order')))
        self.assertEqual(self.client.request.call_args.args, ('GET','/api/v1/check/orders?page=1&page_size=50'))
        self.options.order = '../wrong'
        with self.assertRaises(ValueError): self.run_action('order')
        self.assertEqual(self.client.request.call_count,2)

    def test_unsafe_confirm(self):
        for change in [{'product_key':'vip_dxs'},{'fee_yuan':2.31},{'status':'pending'},{'status':'checking'},{'char_count':0}]:
            self.reply({'orders':[self.record|change]})
            with self.assertRaises(ValueError): self.run_action('confirm')
        self.reply(self.listing)
        with self.assertRaises(ValueError): self.run_action('download')
        self.assertTrue(all(call.args[0]=='GET' for call in self.client.request.call_args_list))
        self.assertFalse(self.options.output.exists())

    def test_confirm(self):
        self.reply(self.listing,dict(code='success',order_no='CK123',status='checking',fee_yuan=2.3))
        self.assertEqual(self.run_action('confirm')['status'],'checking')
        self.assertEqual(self.client.request.call_count,2)
        self.assertEqual(self.client.request.call_args.args,('POST','/api/v1/check/orders/CK123/confirm'))

    def test_download(self):
        memory=io.BytesIO()
        with zipfile.ZipFile(memory,'w') as archive:
            archive.writestr('../outside.txt','总文字复制比：12.30％\n去除引用文献复制比 7.1%\n相似度 102%')
            archive.writestr('summary.html','<head><title>AI率:35%</title></head><script>重复率：55%</script><span>AI 特征值</span><b>6.25 %</b>')
        self.record.update(status='completed',has_report=True)
        self.reply(self.listing,memory.getvalue())
        report=self.run_action('download')['report']
        self.assertEqual([item['percent'] for item in report['candidates']],[12.3,7.1,6.25])
        self.assertFalse((self.base.parent/'outside.txt').exists())
        self.assertEqual(self.options.output.read_bytes(),memory.getvalue())
        self.assertEqual(self.client.request.call_args.args,('GET','/api/v1/check/orders/CK123/report'))

    def test_report_import(self):
        document = Document()
        table=document.add_table(rows=1,cols=2)
        table.cell(0,0).text='疑似AI生成文本占比'
        table.cell(0,1).text='33.0%'
        path=self.base/'report.docx'
        document.save(path)
        result=report_reader.read_report(path)
        self.assertEqual(result['candidates'][0]['percent'],33)
        self.assertEqual(self.run_action('read')['candidates'],[])
        self.network.assert_not_called()

    def test_pdf(self):
        pdf=PdfWriter()
        page=pdf.add_blank_page(width=300,height=300)
        stream=DecodedStreamObject()
        stream.set_data(b'BT /F1 12 Tf 10 200 Td (AI score: 15%) Tj ET')
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):font})})
        page[NameObject('/Contents')]=stream
        path=self.base/'report.pdf'
        pdf.write(str(path))
        result=report_reader.read_report(path)['candidates'][0]
        self.assertEqual((result['percent'],result['page']),(15,1))

    def test_no_redirect_or_retry(self):
        self.client.getresponse.return_value.status=302
        with self.assertRaises(ValueError): self.run_action('products')
        self.assertEqual(self.client.request.call_count,1)

    def test_local(self):
        core='相机采集图像后计算相邻帧之间的目标位置变化'
        self.src.write_text(core+'。\n'+core+'！\n参考文献\n'+core,encoding='utf8')
        for mode in ('self','compare'):
            output=self.base/(mode+'.json')
            html=self.base/(mode+'.html')
            reference=self.base/'资料.txt'
            reference.write_text(core[:6]+'，'+core[6:],encoding='utf8')
            options=['--self-check'] if mode=='self' else ['--compare',reference,'--compare',reference]
            subprocess.run([sys.executable,'-B','-X','utf8',scripts/'manuscript.py','scan',self.src,'-o',output,'--report',html,*options],check=True,capture_output=True)
            data=json.loads(output.read_bytes())
            self.assertEqual(data['local_overlap']['percent'],50 if mode=='self' else 100)
            self.assertEqual(data['local_overlap']['total'],len(core)*2)
            self.assertIn('不代表数据库查重率',html.read_text(encoding='utf8'))
            self.assertEqual(data['paragraphs'][1]['overlap'][0]['end'],len(core))


if __name__ == '__main__':
    unittest.main()
