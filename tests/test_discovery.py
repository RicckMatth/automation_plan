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
    def test_dirty_text_values_discovery_and_ai(self):
        from scripts.create_cleaning_demo import create
        folder=create(self.root/'dirty')
        root,inv=engine.scan(folder)
        report=discovery.discover(root,inv)
        sheet=report['files'][0]['sheets'][0]
        self.assertEqual(len(sheet['tables']),1)
        table=sheet['tables'][0]
        self.assertEqual(table['header_range'],'A1:D1')
        self.assertEqual(table['data_range'],'A2:D8')
        cols=table['columns']
        self.assertEqual(cols[2]['data_range'],'C2:C8')
        self.assertEqual(cols[2]['text_hints']['text_number_ptbr'],3)
        self.assertEqual(cols[2]['text_hints']['text_leading_zero'],1)
        self.assertEqual(cols[3]['text_hints']['text_date_dmy'],4)
        self.assertEqual(cols[3]['text_hints']['text_date_iso'],1)
        raw=json.dumps(report,ensure_ascii=False)
        for value in ('1.234,56','0007','31/02/2026','Taxa A'):
            self.assertNotIn(value,raw)
        data={'path':str(root),'provider':'gemini','model':'test','key':'fake','prompt':'Limpe categorias, moeda e datas brasileiras. Preserve códigos.','consent':True,'discovery':True}
        def invoke(p,m,k,context):
            self.assertEqual(context['discovery']['files'][0]['sheets'][0]['tables'][0]['data_range'],'A2:D8')
            self.assertNotIn('1.234,56',json.dumps(context))
            ops=[{'op':'clean','file':'Dados_Sujos.xlsx','sheet':'Dados','range':addr,'rule':rule} for addr,rule in [('B2:B8','trim'),('C2:C8','number_ptbr'),('D2:D8','date_dmy')]]
            return {'name':'Limpeza','steps':[{'type':'operation','config':{'operations':ops}}]}
        result=ai_builder.generate(data,invoke)
        self.assertEqual(result['changes'],9)
        self.assertEqual(result['operations'],3)
        with self.assertRaisesRegex(ValueError,'Auto Discovery encontrou 1 bloco'):
            ai_builder.generate(data,lambda *args:{'steps':[]})
    def test_text_shapes_do_not_swallow_totals_or_plain_text_notes(self):
        w=Workbook();s=w.active
        s.append(['Código','Valor','Data'])
        s.append(['001','R$ 1.234,56','31/01/2026'])
        s.append(['002','250,00','31/02/2026'])
        s.append(['TOTAL GERAL','1.484,56',None])
        s.append(['Nota','Conferir',None])
        p=discovery.profile(s)
        self.assertEqual(p['tables'][0]['data_range'],'A2:C3')
        self.assertEqual(p['tables'][0]['header_range'],'A1:C1')
        w.close()
    def test_identical_groups(self):
        w=Workbook();s=w.active;s.title='Receitas';s.append(['Mês','Receita','Despesa'])
        for i in range(1,4):s.append([i,10*i,5*i])
        s.append(['TOTAL GERAL',60,30]);w.save(self.root/'Receitas_2024.xlsx');w.close()
        root,inv=engine.scan(self.root);d=discovery.discover(root,inv)
        self.assertEqual(len(d['similar_groups'][0]['members']),2)
