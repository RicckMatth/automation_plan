import tempfile,unittest
from pathlib import Path
from io import BytesIO
from unittest.mock import patch
from openpyxl import load_workbook
from reportlab.pdfgen import canvas
from scripts.create_pdf_demo import create
import engine,flow,auditor,process_learning as learn,studio_store,batch_automation as batch,pdf_transfer

class BatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=create(Path(self.tmp.name));self.root,self.inv=engine.scan(self.root)
        self.db=patch.object(studio_store,'DB',self.root/'test.sqlite3');self.db.start()
    def tearDown(self):self.db.stop();self.tmp.cleanup()
    def run_plan(self,d):
        return engine.simulate(self.root,self.inv,flow.compile_graph(d['graph'],self.inv))
    def approve(self,ops):
        result=engine.simulate(self.root,self.inv,{'operations':ops});result['validation']=auditor.verify(self.root,result)
        return learn.from_approved(self.root,self.inv,result)
    def op(self,pdf,field,file,sheet,cell,typ='text'):
        doc=pdf_transfer.analyze(self.root,pdf,'pypdf');f=next(x for x in doc['fields'] if x['field']==field)
        return {'op':'pdf_transfer','file':file,'sheet':sheet,'cell':cell,'pdf':pdf,'sha256':doc['sha256'],'backend':'pypdf','selection':{k:f[k] for k in ('page','line','value')}|{'type':typ}}
    def new_pdf(self,name,lines):
        c=canvas.Canvas(str(self.root/name))
        for i,line in enumerate(lines):c.drawString(60,790-i*24,line)
        c.save()
    def test_direct_and_stale(self):
        spec={'mode':'direct','targets':[{'file':'Controle_Notas.xlsx','sheet':'Notas'},{'file':'Controle_Pagamentos.xlsx','sheet':'Pagamentos'}],'rules':[{'op':'set','cell':'A2','value':'  001  '},{'op':'clean','range':'A2:A2','rule':'trim'},{'op':'format','range':'A2:A2','bold':True}]}
        d=batch.prepare(self.root,self.inv,spec);self.assertEqual(d['operations'],6);self.assertEqual(d['files'],2)
        result=self.run_plan(d);w=load_workbook(BytesIO(result['outputs']['Controle_Notas.xlsx']))
        self.assertEqual(w.active['A2'].value,'001');self.assertTrue(w.active['A2'].font.bold);w.close()
        path=self.root/'Controle_Notas.xlsx';w=load_workbook(path);w.active['B2']='alterado';w.save(path);w.close()
        with self.assertRaisesRegex(ValueError,'mudou após a prévia'):self.run_plan(d)
    def test_replace_and_clear(self):
        spec={'mode':'direct','targets':[{'file':'Controle_Notas.xlsx','sheet':'Notas'}],'rules':[{'op':'replace','range':'A1:F1','find':'Nota','replacement':'NF'}]}
        with self.assertRaisesRegex(ValueError,'já continham dados'):batch.prepare(self.root,self.inv,spec)
        spec['allow_overwrite']=True
        d=batch.prepare(self.root,self.inv,spec);self.assertEqual(d['preview'][0]['after'],'NF');self.assertEqual(d['original_overwrites'],1)
        self.assertEqual(d['overwrites'],1)
        spec['rules']=[{'op':'set','cell':'A1','value':None}]
        self.assertIsNone(batch.prepare(self.root,self.inv,spec)['preview'][0]['after'])
    def test_excel_recipe(self):
        op={'op':'set','file':'Controle_Notas.xlsx','sheet':'Notas','cell':'A2','value':'modelo'}
        ident=learn.save('Modelo Excel',self.approve([op]))
        path=self.root/'Copia.xlsx';path.write_bytes((self.root/'Controle_Notas.xlsx').read_bytes());self.root,self.inv=engine.scan(self.root)
        spec={'mode':'excel','procedure':ident,'files':['Controle_Notas.xlsx','Copia.xlsx']}
        d=batch.prepare(self.root,self.inv,spec);self.assertEqual(d['files'],2)
        spec['files']=['Controle_Pagamentos.xlsx']
        with self.assertRaisesRegex(ValueError,'Estrutura diferente'):batch.prepare(self.root,self.inv,spec)
    def test_paired_pdf_batch_and_duplicate(self):
        ops=[self.op('Nota_000123.pdf','nota','Controle_Notas.xlsx','Notas','A2'),self.op('Nota_000123.pdf','valor_total','Controle_Notas.xlsx','Notas','E2','money'),self.op('Pagamento_000123.pdf','nota','Controle_Pagamentos.xlsx','Pagamentos','A2'),self.op('Pagamento_000123.pdf','valor_pago','Controle_Pagamentos.xlsx','Pagamentos','C2','money')]
        ident=learn.save('Notas e pagamentos',self.approve(ops))
        self.new_pdf('Nota_000999.pdf',['Numero da nota: 000999','Valor total: R$ 321,45'])
        self.new_pdf('Pagamento_000999.pdf',['Numero da nota: 000999','Valor pago: R$ 300,00'])
        spec={'mode':'pdf','procedure':ident,'files':['Nota_000123.pdf','Pagamento_000123.pdf','Nota_000999.pdf','Pagamento_000999.pdf'],'prefixes':{'Documento 1':'Nota_','Documento 2':'Pagamento_'}}
        d=batch.prepare(self.root,self.inv,spec);self.assertEqual((d['documents'],d['files'],d['operations']),(4,2,8))
        result=self.run_plan(d);w=load_workbook(BytesIO(result['outputs']['Controle_Notas.xlsx']));self.assertEqual(w.active['A3'].value,'000999');self.assertEqual(w.active['E3'].value,321.45);w.close()
        w=load_workbook(BytesIO(result['outputs']['Controle_Pagamentos.xlsx']));self.assertEqual(w.active['A3'].value,'000999');self.assertEqual(w.active['C3'].value,300);w.close()
        spec['files'].pop()
        with self.assertRaisesRegex(ValueError,'incompleto'):batch.prepare(self.root,self.inv,spec)
        spec['files'].append('Pagamento_000999.pdf')
        self.new_pdf('Pagamento_000999.pdf',['Numero da nota: 000777','Valor pago: R$ 300,00'])
        with self.assertRaisesRegex(ValueError,'divergente'):batch.prepare(self.root,self.inv,spec)
        self.new_pdf('Pagamento_000999.pdf',['Numero da nota: 000999','Valor pago: R$ 300,00'])
        path=self.root/'Controle_Notas.xlsx';w=load_workbook(path);w.active['A2']='000123';w.save(path);w.close()
        with self.assertRaisesRegex(ValueError,'duplicado'):batch.prepare(self.root,self.inv,spec)
    def test_single_pdf_batch(self):
        ident=learn.save('Notas',self.approve([self.op('Nota_000123.pdf','nota','Controle_Notas.xlsx','Notas','A2')]))
        self.new_pdf('Nota_000999.pdf',['Numero da nota: 000999'])
        spec={'mode':'pdf','procedure':ident,'files':['Nota_000123.pdf','Nota_000999.pdf']}
        d=batch.prepare(self.root,self.inv,spec);self.assertEqual(d['operations'],2)
        self.assertEqual([x['after'] for x in d['preview']],['000123','000999'])

    def test_fill_formula_protects_original_data(self):
        from openpyxl import Workbook
        path=self.root/'Receitas.xlsx';w=Workbook();w.active.title='Receitas';w.active.append(['Mês','Receita','Despesa']);w.active.append([1,10000,2500]);w.active.append([2,20000,5000]);w.save(path);w.close()
        self.root,self.inv=engine.scan(self.root)
        spec={'mode':'direct','targets':[{'file':'Receitas.xlsx','sheet':'Receitas'}],'rules':[{'op':'fill_formula','range':'A2:C3','formula':'=B2-C2'}]}
        with self.assertRaisesRegex(ValueError,'6 célula'):batch.prepare(self.root,self.inv,spec)
        spec['rules']=[{'op':'set','cell':'D1','value':'Resultado líquido'},{'op':'fill_formula','range':'D2:D3','formula':'=B2-C2'}]
        d=batch.prepare(self.root,self.inv,spec);self.assertEqual(d['original_overwrites'],0)
        self.assertEqual([x['computed'] for x in d['preview'] if x['cell'] in ('D2','D3')],[7500,15000])
