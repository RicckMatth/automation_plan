import unittest,tempfile,zipfile,json
from pathlib import Path
from io import BytesIO
from openpyxl import load_workbook
from scripts.create_pdf_demo import create
import engine,flow,pdf_transfer,auditor

class PDFTransferTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=create(Path(self.tmp.name));self.root,self.inv=engine.scan(self.root)
        self.doc=pdf_transfer.analyze(self.root,'Nota_000123.pdf','pypdf')
    def tearDown(self):self.tmp.cleanup()
    def op(self,field,cell,typ='text'):
        f=next(f for f in self.doc['fields'] if f['field']==field)
        return {'op':'pdf_transfer','file':'Controle_Notas.xlsx','sheet':'Notas','cell':cell,'pdf':self.doc['file'],'sha256':self.doc['sha256'],'backend':'pypdf','selection':{k:f[k] for k in ('page','line','value')}|{'type':typ}}
    def test_extract_transfer_audit(self):
        ops=[self.op('nota','A2'),self.op('valor_total','E2','money'),self.op('data_emissao','D2','date')]
        originals={p.name:p.read_bytes() for p in self.root.iterdir()}
        result=engine.simulate(self.root,self.inv,{'operations':ops})
        w=load_workbook(BytesIO(result['outputs']['Controle_Notas.xlsx']))
        self.assertEqual(w.active['A2'].value,'000123');self.assertEqual(w.active['E2'].value,12345.67);self.assertEqual(w.active['D2'].value.day,3);w.close()
        self.assertTrue(auditor.verify(self.root,result)['passed'])
        self.assertEqual(originals,{p.name:p.read_bytes() for p in self.root.iterdir()})
        with zipfile.ZipFile(engine.export(self.root,result)) as z:
            audit=json.loads(z.read('auditoria.json'))
            self.assertIn('Nota_000123.pdf',audit['pdf_sha256']);self.assertEqual(audit['changes'][0]['source']['page'],1)
    def test_guards(self):
        op=self.op('nota','A1')
        with self.assertRaisesRegex(ValueError,'ocupado'):engine.simulate(self.root,self.inv,{'operations':[op]})
        op=self.op('nota','A2');op['selection']['value']='999999'
        with self.assertRaisesRegex(ValueError,'literalmente'):engine.simulate(self.root,self.inv,{'operations':[op]})
        op=self.op('nota','A2');op['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'mudou'):engine.simulate(self.root,self.inv,{'operations':[op]})
        with self.assertRaises(ValueError):pdf_transfer.extract(self.root,'../x.pdf')
    def test_two_documents_two_destinations(self):
        d=pdf_transfer.analyze(self.root,'Pagamento_000123.pdf','pypdf')
        f=next(f for f in d['fields'] if f['field']=='valor_pago')
        op={'op':'pdf_transfer','file':'Controle_Pagamentos.xlsx','sheet':'Pagamentos','cell':'C2','pdf':d['file'],'sha256':d['sha256'],'backend':'pypdf','selection':{k:f[k] for k in ('page','line','value')}|{'type':'money'}}
        result=engine.simulate(self.root,self.inv,{'operations':[self.op('nota','A2'),op]})
        self.assertEqual(len(result['outputs']),2)
        self.assertEqual(len(result['pdf_hashes']),2)
        w=load_workbook(BytesIO(result['outputs']['Controle_Pagamentos.xlsx']))
        self.assertEqual(w.active['C2'].value,12000);w.close()
        self.assertTrue(auditor.verify(self.root,result)['passed'])

    def test_wrong_semantic_column_blocked(self):
        op=self.op('valor_total','C2','money')
        with self.assertRaisesRegex(ValueError,'incompatível'):engine.simulate(self.root,self.inv,{'operations':[op]})
        op=self.op('nota','A2','money')
        with self.assertRaises(ValueError):engine.simulate(self.root,self.inv,{'operations':[op]})
    def test_suggestions_and_preflight(self):
        import smart_mapping
        d=smart_mapping.suggest(self.root,self.inv,'Controle_Notas.xlsx','Notas',3,['nota','fornecedor','cnpj','data_emissao','valor_total','empenho'],[])
        self.assertEqual([x['cell'] for x in d['suggestions']],['A3','B3','C3','D3','E3','F3'])
        d=smart_mapping.preview(self.root,self.inv,[self.op('nota','A3'),self.op('valor_total','C3','money')])
        self.assertEqual(d['blocked'],1)
        self.assertEqual(d['rows'][0]['status'],'matched')
        self.assertEqual(d['rows'][1]['header'],'CNPJ')

    def test_ten_transfers_two_sources(self):
        import smart_mapping
        ops=[self.op(f,c,typ) for f,c,typ in [('nota','A3','text'),('fornecedor','B3','text'),('cnpj','C3','text'),('data_emissao','D3','date'),('valor_total','E3','money'),('empenho','F3','text')]]
        d=pdf_transfer.analyze(self.root,'Pagamento_000123.pdf','pypdf')
        for key,cell,typ in [('nota','A3','text'),('data_pagamento','B3','date'),('valor_pago','C3','money'),('processo','D3','text')]:
            f=next(f for f in d['fields'] if f['field']==key)
            ops.append({'op':'pdf_transfer','file':'Controle_Pagamentos.xlsx','sheet':'Pagamentos','cell':cell,'pdf':d['file'],'sha256':d['sha256'],'backend':'pypdf','selection':{k:f[k] for k in ('page','line','value')}|{'type':typ}})
        pre=smart_mapping.preview(self.root,self.inv,ops)
        self.assertEqual((pre['documents'],pre['files'],len(pre['rows']),pre['blocked'],pre['review']),(2,2,10,0,0))
        result=engine.simulate(self.root,self.inv,{'operations':ops})
        self.assertEqual(len(result['log']),10)
        self.assertEqual(len(result['outputs']),2)
        self.assertTrue(auditor.verify(self.root,result)['passed'])
