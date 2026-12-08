import tempfile,unittest
from pathlib import Path
from openpyxl import Workbook
import engine

class CellPickerTests(unittest.TestCase):
    def test_read_only_window_and_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/'a.xlsx';w=Workbook();s=w.active;s.title='Dados';s['A1']='Nota';s['B2']='=1+2';s.merge_cells('C3:D3');w.save(p);w.close()
            original=p.read_bytes()
            d=engine.cell_picker(root,'a.xlsx','Dados')
            self.assertEqual(d['columns'][0],'A')
            self.assertTrue(d['rows'][0]['cells'][0]['occupied'])
            self.assertFalse(d['rows'][1]['cells'][0]['occupied'])
            self.assertEqual(d['rows'][1]['cells'][1]['text'],'=1+2')
            self.assertTrue(d['rows'][2]['cells'][2]['merged'])
            self.assertTrue(d['rows'][2]['cells'][3]['merged'])
            self.assertEqual(d['used_rows'],3)
            last=engine.cell_picker(root,'a.xlsx','Dados',1048576,16384)
            self.assertEqual(last['rows'][0]['cells'][0]['address'],'XFD1048576')
            self.assertEqual(len(last['rows']),1)
            self.assertEqual(original,p.read_bytes())
            with self.assertRaises(ValueError):engine.cell_picker(root,'a.xlsx','Dados',0,1)
            with self.assertRaises(ValueError):engine.cell_picker(root,'a.xlsx','Dados',1,16385)
