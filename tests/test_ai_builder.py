import unittest,tempfile
from pathlib import Path
from openpyxl import Workbook
import ai_builder

class BuilderTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        w=Workbook(); s=w.active; s.title='Receitas'; s['A1']=10; s['A2']=20; w.save(self.root/'a.xlsx'); w.close()
        self.data={'path':str(self.root),'provider':'gemini','model':'test','key':'fake-key','prompt':'somar','consent':True}
        self.response={'name':'Teste','steps':[{'label':'Somar','type':'batch','config':{'pattern':'*.xlsx','sheet':'Receitas','operation':{'op':'formula','cell':'B1','formula':'=SUM(A1:A2)'}}}]}
    def tearDown(self): self.tmp.cleanup()
    def test_build_validate_no_source_change(self):
        original=(self.root/'a.xlsx').read_bytes()
        def invoke(p,m,k,context):
            self.assertNotIn('sample',context)
            return self.response
        r=ai_builder.generate(self.data,invoke)
        self.assertEqual(r['operations'],1); self.assertEqual(r['changes'],1)
        self.assertEqual(r['graph']['nodes'][-1]['type'],'review')
        self.assertEqual((self.root/'a.xlsx').read_bytes(),original)
        self.assertNotIn('fake-key',str(r))
    def test_consent_required(self):
        with self.assertRaises(ValueError):
            ai_builder.generate({**self.data,'consent':False},lambda *a:self.fail('network called'))
    def test_reject_unknown_node(self):
        with self.assertRaises(ValueError): ai_builder.build_graph({'steps':[{'type':'shell','config':{}}]})
    def test_provider_adapters(self):
        import json
        for p in ('gemini','groq','openai'):
            def fake(url,headers,body):
                self.assertTrue(url.startswith('https://'))
                self.assertNotIn('fake-key',url)
                if p=='gemini':
                    self.assertEqual(headers['x-goog-api-key'],'fake-key')
                    return {'candidates':[{'content':{'parts':[{'text':json.dumps(self.response)}]}}]}
                self.assertEqual(headers['Authorization'],'Bearer fake-key')
                return {'choices':[{'message':{'content':json.dumps(self.response)}}]}
            self.assertEqual(ai_builder.call(p,'test','fake-key',{},fake),self.response)
