import unittest,tempfile,json,zipfile
from pathlib import Path
from io import BytesIO
from datetime import datetime
from openpyxl import Workbook,load_workbook
from scripts.create_cleaning_demo import create
import engine,cleaning,ai_builder,flow,auditor

class CleaningTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=create(Path(self.tmp.name))
        self.root,self.inv=engine.scan(self.root)
        self.file='Dados_Sujos.xlsx'
    def tearDown(self):self.tmp.cleanup()
    def test_demo(self):
        original=(self.root/self.file).read_bytes()
        ops=[{'op':'clean','file':self.file,'sheet':'Dados','range':r,'rule':rule} for r,rule in [('B2:B8','trim'),('C2:C8','number_ptbr'),('D2:D8','date_dmy')]]
        result=engine.simulate(self.root,self.inv,{'operations':ops})
        self.assertEqual(len(result['log']),9)
        self.assertEqual([q['counts']['change'] for q in result['cleaning']],[3,3,3])
        w=load_workbook(BytesIO(result['outputs'][self.file]));s=w.active
        self.assertEqual([s[f'C{r}'].value for r in range(2,5)],[1234.56,250,1000])
        self.assertEqual(s['A2'].value,'001');self.assertEqual(s['C5'].value,'0007')
        self.assertEqual(s['C8'].value,'=10+5');self.assertEqual(s['D5'].value,'31/02/2026')
        self.assertEqual(s['B6'].value,'   ');self.assertEqual(s['D2'].value,datetime(2026,1,31));w.close()
        self.assertEqual((self.root/self.file).read_bytes(),original)
        report=auditor.verify(self.root,result);self.assertTrue(report['passed'],report)
        result['validation']=report
        with zipfile.ZipFile(engine.export(self.root,result)) as z:
            audit=json.loads(z.read('auditoria.json'));self.assertEqual(len(audit['cleaning']),3)
            self.assertIn('QUALIDADE E LIMPEZA',z.read('auditoria.txt').decode('utf-8-sig'))
    def test_diagnostics_duplicate_and_no_write(self):
        original=(self.root/self.file).read_bytes()
        report=cleaning.diagnostic(self.root,self.inv,self.file,'Dados','A2:D8','trim','A')
        self.assertEqual(report['duplicate_groups'],1);self.assertEqual(report['duplicate_sample'],[['A3','A4']])
        self.assertEqual((self.root/self.file).read_bytes(),original)
    def test_ai_explicit_and_batch(self):
        op={'op':'clean','file':self.file,'sheet':'Dados','range':'C2:C8','rule':'number_ptbr'}
        g=ai_builder.build_graph({'name':'Limpeza','steps':[{'type':'operation','config':{'operations':[op]}}]})
        self.assertEqual(len(engine.simulate(self.root,self.inv,flow.compile_graph(g,self.inv))['log']),3)
        with self.assertRaises(ValueError):ai_builder.clean_operation({**op,'rule':'delete_duplicates'},True)
        with self.assertRaises(ValueError):ai_builder.clean_operation({**op,'range':'A:A'},True)
        batch={'op':'clean','range':'B2:B8','rule':'trim'}
        self.assertEqual(ai_builder.clean_operation(batch,False),batch)
    def test_conservative_rules(self):
        w=Workbook();s=w.active
        for i,v in enumerate(['001','1.234','1,234','1,23','-R$ 12,34','31/02/2026',' =1+1 ','  '],1):s.cell(i,1,v)
        self.assertEqual(cleaning.candidate(s['A1'],'number_ptbr')[0],'leading_zero')
        for addr in ['A2','A3']:self.assertEqual(cleaning.candidate(s[addr],'number_ptbr')[0],'invalid_number')
        self.assertEqual(cleaning.candidate(s['A4'],'number_ptbr')[1],1.23)
        self.assertEqual(cleaning.candidate(s['A5'],'number_ptbr')[1],-12.34)
        self.assertEqual(cleaning.candidate(s['A6'],'date_dmy')[0],'invalid_date')
        self.assertEqual(cleaning.candidate(s['A8'],'trim')[0],'whitespace_only')
        s.merge_cells('B1:B2');s['B1']=' text ';self.assertEqual(cleaning.candidate(s['B1'],'trim')[0],'merged')
        w.close()
