import tempfile, unittest, zipfile
from pathlib import Path
from openpyxl import Workbook, load_workbook
import engine

class EngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        for name in ('a.xlsx','b.xlsx'):
            w=Workbook()
            w.active.title='Dados'
            w.active['A1']=10
            w.active['A2']=20
            w.save(self.root/name)
            w.close()
        self.root,self.inventory=engine.scan(self.root)
    def tearDown(self): self.tmp.cleanup()
    def test_copy_sum_format_and_export(self):
        plan={'operations':[
            {'op':'copy','source_file':'a.xlsx','source_sheet':'Dados','source_range':'A1:A2','file':'b.xlsx','sheet':'Dados','cell':'B1'},
            {'op':'sum','file':'b.xlsx','sheet':'Dados','cell':'B3','source_range':'B1:B2'},
            {'op':'format','file':'b.xlsx','sheet':'Dados','range':'B1:B3','bold':True}]}
        original=(self.root/'b.xlsx').read_bytes()
        result=engine.simulate(self.root,self.inventory,plan)
        self.assertEqual(len(result['log']),6)
        self.assertEqual((self.root/'b.xlsx').read_bytes(),original)
        with zipfile.ZipFile(engine.export(self.root,result)) as z:
            self.assertIn('auditoria.txt',z.namelist())
            from io import BytesIO
            w=load_workbook(BytesIO(z.read('planilhas/b.xlsx')))
            self.assertEqual(w.active['B3'].value,'=SUM(B1:B2)')
            self.assertTrue(w.active['B1'].font.bold)
            w.close()
    def test_formula_cache_numeric_and_pending(self):
        from io import BytesIO
        plan={'operations':[
            {'op':'formula','file':'a.xlsx','sheet':'Dados','cell':'B1','formula':'=SUM(A1:A2)'},
            {'op':'formula','file':'a.xlsx','sheet':'Dados','cell':'B2','formula':'=SUM(B1:B1)'},
            {'op':'formula','file':'a.xlsx','sheet':'Dados','cell':'B3','formula':'=A1*2'}]}
        result=engine.simulate(self.root,self.inventory,plan)
        data=result['outputs']['a.xlsx']
        self.assertEqual(result['log'][0]['computed_value'],30)
        self.assertNotIn('computed_value',result['log'][1])
        w=load_workbook(BytesIO(data),data_only=True)
        self.assertEqual(w.active['B1'].value,30)
        self.assertIsNone(w.active['B2'].value)
        self.assertIsNone(w.active['B3'].value)
        w.close()
        w=load_workbook(BytesIO(data))
        self.assertEqual(w.active['B1'].value,'=SUM(A1:A2)')
        w.close()
    def test_external_formula_rejected(self):
        with self.assertRaises(ValueError):
            engine.simulate(self.root,self.inventory,{'operations':[{'op':'formula','file':'a.xlsx','sheet':'Dados','cell':'A1','formula':'=WEBSERVICE("https://example.org")'}]})
    def test_source_changed(self):
        result=engine.simulate(self.root,self.inventory,{'operations':[{'op':'set','file':'a.xlsx','sheet':'Dados','cell':'A1','value':30}]})
        (self.root/'a.xlsx').write_bytes(b'changed')
        with self.assertRaises(ValueError): engine.export(self.root,result)
    def test_path_not_in_inventory(self):
        with self.assertRaises(ValueError):
            engine.simulate(self.root,self.inventory,{'operations':[{'op':'set','file':'../a.xlsx','sheet':'Dados','cell':'A1','value':30}]})
if __name__=='__main__': unittest.main()
