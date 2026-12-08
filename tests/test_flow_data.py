import unittest, tempfile, hashlib
from pathlib import Path
from io import BytesIO
from openpyxl import Workbook, load_workbook
import engine, flow
from app import app, token

class DataFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        w=Workbook();s=w.active;s.title='Receitas'
        for row in [['Ano','Receita'],[2025,100],[2026,20.10],[2026,30.20]]:s.append(row)
        w.create_sheet('Resultado');w.save(self.root/'base.xlsx');w.close()
        self.root,self.items=engine.scan(self.root)
        configs=[('trigger',{}),('read_rows',{'file':'base.xlsx','sheet':'Receitas','range':'A1:B4'}),('filter_rows',{'column':'Ano','operator':'equals','value':2026}),('sum_rows',{'column':'Receita','label':'Total'}),('write_rows',{'file':'base.xlsx','sheet':'Resultado','cell':'A1','headers':True}),('review',{})]
        self.g={'version':1,'nodes':[{'id':str(i),'type':t,'config':c} for i,(t,c) in enumerate(configs)],'edges':[{'from':str(i),'to':str(i+1),'port':'out'} for i in range(5)]}
    def tearDown(self):self.tmp.cleanup()
    def test_real_data_passes_through_edges_to_export(self):
        original=(self.root/'base.xlsx').read_bytes()
        p=flow.compile_graph(self.g,self.items,root=self.root)
        self.assertEqual(p['data_outputs']['2']['count'],2)
        self.assertEqual(p['data_outputs']['3']['rows'],[[50.3]])
        result=engine.simulate(self.root,self.items,p)
        w=load_workbook(BytesIO(result['outputs']['base.xlsx']))
        self.assertEqual(w['Resultado']['A1'].value,'Total');self.assertEqual(w['Resultado']['A2'].value,50.3);w.close()
        self.assertEqual((self.root/'base.xlsx').read_bytes(),original)
        self.assertGreater(len(engine.export(self.root,result).getvalue()),0)
    def test_partial_with_unconfigured_downstream(self):
        self.g['nodes'][4]['config']={}
        p=flow.compile_graph(flow.preview_graph(self.g,'2'),self.items,root=self.root,preview=True)
        self.assertEqual(p['data_outputs']['2']['count'],2)
        self.assertEqual(p['operations'],[])
    def test_source_changed_after_compile_blocks_simulation(self):
        p=flow.compile_graph(self.g,self.items,root=self.root)
        w=load_workbook(self.root/'base.xlsx');w['Receitas']['B3']=999;w.save(self.root/'base.xlsx');w.close()
        with self.assertRaisesRegex(ValueError,'mudou'):engine.simulate(self.root,self.items,p)
    def test_read_only_source_also_protected_on_export(self):
        w=Workbook();w.active.title='Resultado';w.save(self.root/'out.xlsx');w.close()
        self.root,self.items=engine.scan(self.root)
        self.g['nodes'][4]['config']['file']='out.xlsx'
        p=flow.compile_graph(self.g,self.items,root=self.root);r=engine.simulate(self.root,self.items,p)
        w=load_workbook(self.root/'base.xlsx');w['Receitas']['B3']=999;w.save(self.root/'base.xlsx');w.close()
        with self.assertRaisesRegex(ValueError,'alterada'):engine.export(self.root,r)
    def test_numeric_type_and_formula_are_not_silently_coerced(self):
        self.g['nodes'][2]['config'].update(operator='gte',value='2026')
        with self.assertRaisesRegex(ValueError,'números'):flow.compile_graph(self.g,self.items,root=self.root)
        w=load_workbook(self.root/'base.xlsx');w['Receitas']['B3']='=1+1';w.save(self.root/'base.xlsx');w.close()
        with self.assertRaisesRegex(ValueError,'fórmulas'):flow.compile_graph(self.g,self.items,root=self.root)
    def test_cycle_and_ambiguous_data_input_rejected(self):
        self.g['edges'].append({'from':'3','to':'2','port':'out'})
        with self.assertRaisesRegex(ValueError,'Ciclos'):flow.compile_graph(self.g,self.items,root=self.root)
        self.g['edges'][-1]={'from':'1','to':'3','port':'out'}
        with self.assertRaisesRegex(ValueError,'exatamente uma tabela'):flow.compile_graph(self.g,self.items,root=self.root)
    def test_test_node_api_returns_real_values_without_writing(self):
        original=(self.root/'base.xlsx').read_bytes()
        with app.test_client() as client:
            r=client.post('/api/studio',json={'action':'test_node','path':str(self.root),'graph':self.g,'node':'3'},base_url='http://127.0.0.1:8765',headers={'Origin':'http://127.0.0.1:8765','X-Local-Token':token})
        self.assertEqual(r.status_code,200,r.json);self.assertEqual(r.json['outputs']['3']['rows'],[[50.3]])
        self.assertEqual((self.root/'base.xlsx').read_bytes(),original)
    def test_merge_and_empty_filter(self):
        self.g['nodes'][2]['config']['value']=2030
        p=flow.compile_graph(self.g,self.items,root=self.root)
        self.assertEqual(p['data_outputs']['3']['rows'],[[0.0]])
        import flow_data
        self.assertEqual(flow_data.merge([{'columns':['A'],'rows':[[1]]},{'columns':['A'],'rows':[[2]]}])['rows'],[[1],[2]])
        with self.assertRaises(ValueError):flow_data.merge([{'columns':['A'],'rows':[]},{'columns':['B'],'rows':[]}])
