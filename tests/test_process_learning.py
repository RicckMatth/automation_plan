import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from io import BytesIO
from reportlab.pdfgen import canvas
from openpyxl import load_workbook
from scripts.create_pdf_demo import create
import engine,pdf_transfer,process_learning as learn,studio_store,auditor,flow

class LearningTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=create(Path(self.tmp.name));self.root,self.inv=engine.scan(self.root)
        self.db=patch.object(studio_store,'DB',self.root/'test.sqlite3');self.db.start()
    def tearDown(self):self.db.stop();self.tmp.cleanup()
    def op(self,pdf,field,file,tab,cell,typ='text'):
        d=pdf_transfer.analyze(self.root,pdf,'pypdf');f=next(x for x in d['fields'] if x['field']==field)
        return {'op':'pdf_transfer','file':file,'sheet':tab,'cell':cell,'pdf':pdf,'sha256':d['sha256'],'backend':'pypdf','selection':{k:f[k] for k in ('page','line','value')}|{'type':typ}}
    def approved(self,ops):
        result=engine.simulate(self.root,self.inv,{'operations':ops})
        result['validation']=auditor.verify(self.root,result)
        self.assertTrue(result['validation']['passed'])
        return result
    def new_pdf(self,name,lines):
        c=canvas.Canvas(str(self.root/name))
        for i,line in enumerate(lines):c.drawString(60,790-i*24,line)
        c.save()
    def test_pdf_reuse_two_workbooks(self):
        ops=[self.op('Nota_000123.pdf','nota','Controle_Notas.xlsx','Notas','A2'),self.op('Nota_000123.pdf','valor_total','Controle_Notas.xlsx','Notas','E2','money'),self.op('Pagamento_000123.pdf','valor_pago','Controle_Pagamentos.xlsx','Pagamentos','C2','money')]
        recipe=learn.from_approved(self.root,self.inv,self.approved(ops));self.assertEqual(recipe['kind'],'pdf')
        self.assertNotIn('000123',json.dumps(recipe));self.assertNotIn('12.345,67',json.dumps(recipe))
        ident=learn.save('Notas e pagamentos',recipe)
        self.new_pdf('nova.pdf',['Numero da nota: 000999','Valor total: R$ 321,45'])
        self.new_pdf('pag.pdf',['Valor pago: R$ 300,00'])
        args=({'Documento 1':'nova.pdf','Documento 2':'pag.pdf'},{'0':3,'1':4})
        p=learn.prepare(ident,self.root,self.inv,*args)
        self.assertEqual([x['value'] for x in p['preview']],['000999','R$ 321,45','R$ 300,00'])
        result=engine.simulate(self.root,self.inv,flow.compile_graph(p['graph'],self.inv))
        w=load_workbook(BytesIO(result['outputs']['Controle_Notas.xlsx']));self.assertEqual(w.active['A3'].value,'000999');self.assertEqual(w.active['E3'].value,321.45);w.close()
        w=load_workbook(BytesIO(result['outputs']['Controle_Pagamentos.xlsx']));self.assertEqual(w.active['C4'].value,300);w.close()
        self.new_pdf('nova.pdf',['Numero da nota: 000999','Valor total: R$ 321,45','Valor total: R$ 999,99'])
        with self.assertRaisesRegex(ValueError,'ausente ou repetido'):learn.prepare(ident,self.root,self.inv,*args)
        self.new_pdf('nova.pdf',['Numero da nota: 000999','Valor total: R$ 321,45'])
        p=learn.prepare(ident,self.root,self.inv,*args)
        path=self.root/'Controle_Notas.xlsx';w=load_workbook(path);w.active['A1']='Outro cabeçalho';w.save(path);w.close()
        with self.assertRaisesRegex(ValueError,'Cabeçalho'):engine.simulate(self.root,self.inv,flow.compile_graph(p['graph'],self.inv))
        with self.assertRaisesRegex(ValueError,'Cabeçalho'):learn.prepare(ident,self.root,self.inv,*args)
    def test_excel_reuse(self):
        op={'op':'set','file':'Controle_Notas.xlsx','sheet':'Notas','cell':'A2','value':'teste'}
        recipe=learn.from_approved(self.root,self.inv,self.approved([op]))
        ident=learn.save('Receita',recipe)
        p=learn.prepare(ident,self.root,self.inv)
        self.assertEqual(p['count'],1)
        self.assertEqual(flow.compile_graph(p['graph'],self.inv)['operations'][0]['value'],'teste')
        with self.assertRaisesRegex(ValueError,'Estrutura diferente'):learn.prepare(ident,self.root,[])
        learn.delete(ident);self.assertEqual(learn.listing(),[])
