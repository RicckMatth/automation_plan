import unittest,tempfile,json,zipfile
from pathlib import Path
from io import BytesIO
from openpyxl import load_workbook
from scripts.create_join_demo import create
import engine,smart_join,flow,ai_builder,auditor

OP={"op":"join","file":"Relacionamento.xlsx","sheet":"Resultado","left":{"file":"Receitas.xlsx","sheet":"Receitas","range":"A2:D7","keys":["A","B"]},"right":{"file":"Pagamentos.xlsx","sheet":"Pagamentos","range":"A5:D10","keys":["B","A"]},"mode":"full","duplicates":"expand"}

class JoinTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=create(Path(self.tmp.name));self.root,self.inv=engine.scan(self.root)
    def tearDown(self):self.tmp.cleanup()
    def test_preview_and_modes(self):
        for mode,count in [('inner',7),('left',8),('full',9)]:
            op={**OP,'mode':mode}
            report=smart_join.preview(self.root,self.inv,op)
            self.assertEqual(report['output_rows'],count)
            self.assertEqual(report['matched_pairs'],7)
            self.assertEqual(report['many_to_many_keys'],1)
            self.assertEqual(report['left_only'],1)
            self.assertEqual(report['right_only'],1)
            self.assertEqual(len(report['suggestions']),2)
            result=engine.simulate(self.root,self.inv,{'operations':[op]})
            w=load_workbook(BytesIO(result['outputs'][op['file']]))
            self.assertEqual(w.active.max_row,count+1);w.close()
        self.assertTrue(smart_join.preview(self.root,self.inv,{**OP,'duplicates':'reject'})['blocked'])
        with self.assertRaisesRegex(ValueError,'Chaves repetidas'):engine.simulate(self.root,self.inv,{'operations':[{**OP,'duplicates':'reject'}]})
    def test_output_and_audit(self):
        originals={p.name:p.read_bytes() for p in self.root.glob('*.xlsx')}
        g=ai_builder.build_graph({'name':'Join','steps':[{'type':'operation','config':{'operations':[OP]}}]})
        result=engine.simulate(self.root,self.inv,flow.compile_graph(g,self.inv))
        self.assertEqual(len(result['log']),110)
        w=load_workbook(BytesIO(result['outputs'][OP['file']]));s=w.active
        self.assertEqual(s['D2'].value,'001');self.assertEqual(s['E3'].value,'2026-02')
        self.assertEqual([s.cell(r,1).value for r in range(2,11)].count('CORRESPONDENTE'),7)
        self.assertEqual(s['A5'].value,'SOMENTE ESQUERDA');self.assertEqual(s['A10'].value,'SOMENTE DIREITA')
        self.assertEqual(s['I10'].value,'005');w.close()
        self.assertEqual(originals,{p.name:p.read_bytes() for p in self.root.glob('*.xlsx')})
        result['validation']=auditor.verify(self.root,result);self.assertTrue(result['validation']['passed'],result['validation'])
        self.assertTrue(any('muitos-para-muitos' in x for x in result['validation']['warnings']))
        with zipfile.ZipFile(engine.export(self.root,result)) as z:
            self.assertEqual(json.loads(z.read('auditoria.json'))['joins'][0]['output_rows'],9)
            self.assertIn('SMART JOIN',z.read('auditoria.txt').decode('utf-8-sig'))
    def test_type_sensitive_key_and_blank(self):
        from openpyxl import Workbook
        from datetime import datetime
        w=Workbook();s=w.active
        for i,v in enumerate(['001',1,'1',None,datetime(2026,1,1),'2026-01-01'],1):s.cell(i,1,v)
        self.assertNotEqual(smart_join.key_value(s['A1']),smart_join.key_value(s['A2']))
        self.assertNotEqual(smart_join.key_value(s['A2']),smart_join.key_value(s['A3']))
        self.assertIsNone(smart_join.key_value(s['A4']))
        self.assertNotEqual(smart_join.key_value(s['A5']),smart_join.key_value(s['A6']))
        w.close()
        with self.assertRaises(ValueError):ai_builder.clean_operation(OP,False)
        with self.assertRaises(ValueError):engine.simulate(self.root,self.inv,{'operations':[{**OP,'file':'Receitas.xlsx'}]})
        with self.assertRaises(ValueError):smart_join.preview(self.root,self.inv,{**OP,'file':'Receitas.xlsx'})
