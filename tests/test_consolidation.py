import unittest,tempfile
from pathlib import Path
from io import BytesIO
from openpyxl import Workbook, load_workbook
import engine, live_preview, ai_builder, flow

class ConsolidationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        for year,factor in ((2025,1),(2026,2)):
            w=Workbook(); s=w.active;s.title='Receitas';s.append(['Mês','Receita','Despesa'])
            for i in range(1,13): s.append([i,10000*i*factor,2500*i*factor])
            w.save(self.root/f'Receitas_{year}.xlsx');w.close()
        self.root,self.inv=engine.scan(self.root)
        self.op={'op':'consolidate','file':'Consolidado.xlsx','sheet':'Resumo','pattern':'Receitas_*.xlsx','source_sheet':'Receitas','columns':[{'header':'Arquivo','kind':'source_file'},{'header':'Receita','kind':'sum','range':'B2:B13'},{'header':'Despesa','kind':'sum','range':'C2:C13'},{'header':'Saldo','kind':'difference','left':2,'right':3}],'include_total':True}
    def tearDown(self): self.tmp.cleanup()
    def test_new_file_totals_and_preview(self):
        before={p.name:p.read_bytes() for p in self.root.glob('*.xlsx')}
        result=engine.simulate(self.root,self.inv,{'operations':[self.op]})
        self.assertEqual(result['created'],['Consolidado.xlsx'])
        self.assertEqual(set(result['outputs']),{'Consolidado.xlsx'})
        w=load_workbook(BytesIO(result['outputs']['Consolidado.xlsx']),data_only=True)
        self.assertEqual([w.active.cell(4,c).value for c in range(2,5)],[2340000,585000,1755000]);w.close()
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.root.glob('*.xlsx')})
        v=live_preview.compare(self.root,result,'Consolidado.xlsx','Resumo')
        self.assertIsNone(v['before']);self.assertEqual(v['after']['rows'][3][3]['value'],1755000)
        self.assertEqual(result['log'][5]['source']['cell'],'B2:B13')
    def test_reject_existing_or_traversal(self):
        for file in ('Receitas_2025.xlsx','../new.xlsx'):
            with self.assertRaises(ValueError): engine.simulate(self.root,self.inv,{'operations':[{**self.op,'file':file}]})
    def test_existing_comparison(self):
        result=engine.simulate(self.root,self.inv,{'operations':[{'op':'set','file':'Receitas_2025.xlsx','sheet':'Receitas','cell':'B2','value':123}]})
        v=live_preview.compare(self.root,result,'Receitas_2025.xlsx','Receitas')
        self.assertEqual(v['before']['rows'][1][1]['value'],10000);self.assertEqual(v['after']['rows'][1][1]['value'],123)
        (self.root/'Receitas_2025.xlsx').write_bytes(b'changed')
        with self.assertRaises(ValueError): live_preview.compare(self.root,result,'Receitas_2025.xlsx','Receitas')
    def test_ai_consolidation(self):
        response={'name':'Consolidar','steps':[{'type':'operation','config':{'operations':[self.op]}}]}
        graph=ai_builder.build_graph(response)
        plan=flow.compile_graph(graph,self.inv)
        self.assertEqual(engine.simulate(self.root,self.inv,plan)['created'],['Consolidado.xlsx'])
