import unittest,tempfile,zipfile,json
from pathlib import Path
from io import BytesIO
from unittest.mock import patch
from openpyxl import Workbook,load_workbook
import engine,auditor,studio_store
class ReleaseTests(unittest.TestCase):
    def test_export_includes_ai_and_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);w=Workbook();w.active['A1']=10;w.save(root/'a.xlsx');w.close()
            root,inv=engine.scan(root)
            graph={'version':1,'name':'Test','nodes':[{'id':'s','type':'trigger','config':{}},{'id':'a','type':'operation','config':{'operations':[{'op':'set','file':'a.xlsx','sheet':'Sheet','cell':'B1','value':2}]}},{'id':'r','type':'review','config':{}}],'edges':[{'from':'s','to':'a','port':'out'},{'from':'a','to':'r','port':'out'}]}
            import flow
            result=engine.simulate(root,inv,flow.compile_graph(graph,inv))
            result['validation']=auditor.verify(root,result);result['ai_status']='done';result['ai_audit']={'summary':'Parecer <teste>','findings':[],'sample_size':1}
            with zipfile.ZipFile(engine.export(root,result)) as z:
                self.assertTrue({'automacao.json','relatorio-auditoria.html','auditoria.txt','auditoria.json','plano-executado.json','planilhas/a.xlsx'}<=set(z.namelist()))
                self.assertIn('Parecer <teste>',z.read('auditoria.txt').decode('utf-8-sig'))
                self.assertIn('Parecer &lt;teste&gt;',z.read('relatorio-auditoria.html').decode())
                self.assertEqual(json.loads(z.read('automacao.json')),graph)
            result['ai_status']='running'
            with self.assertRaises(ValueError):engine.export(root,result)
            with patch.object(studio_store,'DB',root/'test.sqlite3'):
                ident=studio_store.save(graph,'Financeiro');self.assertEqual(studio_store.load(ident),graph)
                studio_store.record({'id':'job','name':'test'},'exportado',{'files':1})
                self.assertEqual(studio_store.history()[0]['status'],'exportado')
                studio_store.delete(ident);self.assertEqual(studio_store.list_flows(),[])
    def test_independent_numeric(self):
        w=Workbook();s=w.active
        for i in range(1,13):s.cell(i,1,i*10000)
        self.assertEqual(auditor.independent('=AVERAGE(A1:A12)',s),65000)
        self.assertEqual(auditor.independent('=SUMIF(A1:A12,">50000",A1:A12)',s),630000)
        w.close()
    def test_chart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);w=Workbook();w.active['A1']=20;w.save(root/'a.xlsx');w.close()
            root,inv=engine.scan(root)
            op={'op':'consolidate','file':'Dashboard.xlsx','sheet':'Resumo','pattern':'a.xlsx','source_sheet':'Sheet','columns':[{'header':'Arquivo','kind':'source_file'},{'header':'Receita','kind':'sum','range':'A1:A1'}],'include_total':True,'chart':True}
            result=engine.simulate(root,inv,{'operations':[op]})
            w=load_workbook(BytesIO(result['outputs']['Dashboard.xlsx']));self.assertEqual(len(w.active._charts),1);w.close()
