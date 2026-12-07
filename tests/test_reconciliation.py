import unittest,tempfile,zipfile,json
from pathlib import Path
from io import BytesIO
from openpyxl import load_workbook
from scripts.create_reconciliation_demo import create
import engine,flow,ai_builder,auditor,discovery

class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=create(Path(self.tmp.name))
        self.root,self.inv=engine.scan(self.root)
        self.op={"op":"reconcile","file":"Conciliacao.xlsx","sheet":"Conciliacao","expected":{"file":"Previsao.xlsx","sheet":"Previsao","range":"A2:B8","key_column":"A","amount_column":"B"},"paid":{"file":"Pagamentos.xlsx","sheet":"Pagamentos","range":"A5:C11","key_column":"B","amount_column":"C"},"catalog":{"file":"Cadastro.xlsx","sheet":"Cadastro","range":"A3:B9","key_column":"A","label_column":"B"}}
    def tearDown(self):self.tmp.cleanup()
    def test_full_join(self):
        originals={p.name:p.read_bytes() for p in self.root.glob('*.xlsx')}
        result=engine.simulate(self.root,self.inv,{'operations':[self.op]})
        self.assertEqual(result['created'],['Conciliacao.xlsx'])
        w=load_workbook(BytesIO(result['outputs']['Conciliacao.xlsx']),data_only=True);s=w.active
        rows={s.cell(r,1).value:[s.cell(r,k).value for k in range(2,10)] for r in range(2,9)}
        self.assertEqual(rows['001'][7],'CONCILIADO')
        self.assertIn('PAGAMENTO PARCIAL',rows['002'][7]);self.assertEqual(rows['002'][3],-800)
        self.assertIn('PAGAMENTO EXCEDENTE',rows['003'][7]);self.assertIn('SEM PAGAMENTO',rows['004'][7])
        self.assertIn('MÚLTIPLOS PAGAMENTOS',rows['005'][7]);self.assertIn('CATEGORIA CONFLITANTE',rows['005'][7])
        self.assertIsNone(rows['005'][0]);self.assertIn('SEM PREVISÃO',rows['006'][7]);self.assertIn('SEM CADASTRO',rows['007'][7])
        self.assertEqual([s.cell(9,k).value for k in range(3,6)],[6350,5250,-1100]);w.close()
        self.assertEqual(originals,{p.name:p.read_bytes() for p in self.root.glob('*.xlsx')})
        report=auditor.verify(self.root,result);self.assertTrue(report['passed'],report);self.assertGreaterEqual(report['recomputed'],2)
        self.assertTrue(any('6 código(s)' in x for x in report['warnings']))
        result['validation']=report
        with zipfile.ZipFile(engine.export(self.root,result)) as z:
            self.assertIn('planilhas/Conciliacao.xlsx',z.namelist())
            self.assertEqual(len(json.loads(z.read('auditoria.json'))['source_sha256']),3)
    def test_ai_and_validation(self):
        graph=ai_builder.build_graph({'name':'Join','steps':[{'type':'operation','config':{'operations':[self.op]}}]})
        plan=flow.compile_graph(graph,self.inv)
        self.assertEqual(engine.simulate(self.root,self.inv,plan)['created'],['Conciliacao.xlsx'])
        with self.assertRaises(ValueError):engine.simulate(self.root,self.inv,{'operations':[{**self.op,'file':'Previsao.xlsx'}]})
        with self.assertRaises(ValueError):engine.simulate(self.root,self.inv,{'operations':[{**self.op,'paid':{**self.op['paid'],'range':'A4:C11'}}]})
    def test_discovery_financial(self):
        d=discovery.discover(self.root,self.inv)
        p=next(f for f in d['files'] if f['file']=='Pagamentos.xlsx')
        self.assertEqual(p['sheets'][0]['tables'][0]['data_range'],'A5:C11')
        c=next(f for f in d['files'] if f['file']=='Cadastro.xlsx')
        self.assertEqual(c['sheets'][0]['tables'][0]['data_range'],'A3:B9')
