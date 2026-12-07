import unittest,tempfile,json,zipfile
from pathlib import Path
from io import BytesIO
from openpyxl import load_workbook
from scripts.create_join_demo import create
import engine,dashboard_builder,flow,ai_builder,auditor

OP={"op":"dashboard","file":"Dashboard_Financeiro.xlsx","sheet":"Visao Geral","group":"month","chart":"bar","difference":True,"series":[{"label":"Previsto","file":"Receitas.xlsx","sheet":"Receitas","range":"A2:D7","group_column":"B","value_column":"D"},{"label":"Pago","file":"Pagamentos.xlsx","sheet":"Pagamentos","range":"A5:D10","group_column":"A","value_column":"D"}]}

class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=create(Path(self.tmp.name));self.root,self.inv=engine.scan(self.root)
    def tearDown(self):self.tmp.cleanup()
    def test_preview_export_audit(self):
        originals={p.name:p.read_bytes() for p in self.root.glob('*.xlsx')}
        report=dashboard_builder.preview(self.root,self.inv,OP)
        self.assertEqual([s['total'] for s in report['series']],[2100,1130])
        self.assertEqual(report['difference'],-970)
        self.assertEqual(report['rows'],[{'group':'2026-01','values':[1900,900]},{'group':'2026-02','values':[200,230]}])
        graph=ai_builder.build_graph({'name':'Dashboard','steps':[{'type':'operation','config':{'operations':[OP]}}]})
        result=engine.simulate(self.root,self.inv,flow.compile_graph(graph,self.inv))
        w=load_workbook(BytesIO(result['outputs'][OP['file']]))
        self.assertEqual(w.sheetnames,['Visao Geral','Dados agrupados','Fontes'])
        self.assertEqual(w.active['B5'].value,2100);self.assertEqual(w.active['B6'].value,1130)
        self.assertEqual(w.active['B7'].value,-970)
        self.assertEqual(len(w.active._charts),1)
        self.assertEqual(w['Dados agrupados']['B2'].value,1900);w.close()
        result['validation']=auditor.verify(self.root,result);self.assertTrue(result['validation']['passed'],result['validation'])
        self.assertGreaterEqual(result['validation']['recomputed'],2)
        self.assertEqual(originals,{p.name:p.read_bytes() for p in self.root.glob('*.xlsx')})
        with zipfile.ZipFile(engine.export(self.root,result)) as z:
            self.assertEqual(json.loads(z.read('auditoria.json'))['dashboards'][0]['difference'],-970)
    def test_charts_and_guards(self):
        for chart in ('line','pie','doughnut'):
            op={**OP,'chart':chart,'series':OP['series'][:1],'difference':False}
            result=engine.simulate(self.root,self.inv,{'operations':[op]})
            w=load_workbook(BytesIO(result['outputs'][OP['file']]))
            self.assertEqual(len(w.active._charts),1);w.close()
        with self.assertRaises(ValueError):dashboard_builder.preview(self.root,self.inv,{**OP,'chart':'pie'})
        with self.assertRaises(ValueError):dashboard_builder.preview(self.root,self.inv,{**OP,'file':'Receitas.xlsx'})
        with self.assertRaises(ValueError):ai_builder.clean_operation(OP,False)
        from test_smart_join import OP as JOIN
        unsafe={**OP,'series':[{**OP['series'][0],'file':JOIN['file'],'sheet':JOIN['sheet'],'range':'D2:G10','group_column':'E','value_column':'G'}],'difference':False}
        with self.assertRaisesRegex(ValueError,'origens não modificadas'):engine.simulate(self.root,self.inv,{'operations':[JOIN,unsafe]})
        edit={'op':'set','file':'Receitas.xlsx','sheet':'Receitas','cell':'D2','value':999}
        with self.assertRaisesRegex(ValueError,'origens não modificadas'):engine.simulate(self.root,self.inv,{'operations':[edit,OP]})
