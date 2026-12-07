import unittest,tempfile,json
from pathlib import Path
from openpyxl import Workbook
from openpyxl.worksheet.table import Table
import engine,discovery,ai_builder

class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        for year,row in [(2025,1),(2026,4)]:
            w=Workbook();s=w.active;s.title='Receitas'
            if row>1:s['A1']='Relatório anual'
            for c,v in enumerate(['Mês','Receita','Despesa'],1):s.cell(row,c,v)
            for i in range(1,4):
                for c,v in enumerate([i,1234567*i,200*i],1):s.cell(row+i,c,v)
            s.cell(row+4,1,'TOTAL GERAL');s.cell(row+4,2,99999999)
            w.save(self.root/f'Receitas_{year}.xlsx');w.close()
        self.root,self.inv=engine.scan(self.root)
    def tearDown(self):self.tmp.cleanup()
    def test_shifted_headers_and_total_exclusion(self):
        d=discovery.discover(self.root,self.inv)
        self.assertEqual([f['sheets'][0]['tables'][0]['data_range'] for f in d['files']],['A2:C4','A5:C7'])
        self.assertEqual(d['similar_groups'],[])
        self.assertNotIn('1234567',json.dumps(d));self.assertNotIn('99999999',json.dumps(d))
        self.assertEqual(d['files'][1]['sheets'][0]['tables'][0]['columns'][1]['data_range'],'B5:B7')
    def test_excel_table_and_text_only_ambiguity(self):
        w=Workbook();s=w.active;s.append(['Nome','Categoria']);s.append(['Ana','A'])
        self.assertEqual(discovery.profile(s)['tables'],[])
        s.add_table(Table(displayName='Dados',ref='A1:B2'))
        self.assertEqual(discovery.profile(s)['tables'][0]['method'],'excel_table');w.close()
    def test_opt_in_context(self):
        data={'path':str(self.root),'provider':'gemini','model':'test','key':'fake','prompt':'Some as receitas','consent':True,'discovery':True}
        def invoke(p,m,k,context):
            self.assertEqual(len(context['discovery']['files']),2)
            self.assertNotIn('1234567',json.dumps(context))
            return {'name':'Teste','steps':[{'type':'operation','config':{'operations':[{'op':'formula','file':'Receitas_2025.xlsx','sheet':'Receitas','cell':'D1','formula':'=SUM(B2:B4)'}]}}]}
        self.assertEqual(ai_builder.generate(data,invoke)['operations'],1)
        with self.assertRaises(ValueError):ai_builder.generate({**data,'consent':False},lambda *a:self.fail('Provider called'))
    def test_identical_groups(self):
        w=Workbook();s=w.active;s.title='Receitas';s.append(['Mês','Receita','Despesa'])
        for i in range(1,4):s.append([i,10*i,5*i])
        s.append(['TOTAL GERAL',60,30]);w.save(self.root/'Receitas_2024.xlsx');w.close()
        root,inv=engine.scan(self.root);d=discovery.discover(root,inv)
        self.assertEqual(len(d['similar_groups'][0]['members']),2)
