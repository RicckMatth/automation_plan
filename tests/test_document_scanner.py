import unittest
from io import BytesIO
from PIL import Image,ImageDraw
from pypdf import PdfReader
import document_scanner as s

def fixture():
    im=Image.new('RGB',(600,450),'#777777');d=ImageDraw.Draw(im)
    d.polygon([(80,50),(530,80),(510,400),(50,370)],fill='white')
    d.text((150,140),'Valor total: R$ 123,45',fill='black')
    b=BytesIO();im.save(b,format='PNG');return b.getvalue()

class ScannerTests(unittest.TestCase):
    def settings(self,**kw):
        return {'crop':'none','points':[],'rotate':0,'deskew':False,'denoise':False,'mode':'color','contrast':0,'sharpness':0,**kw}
    def test_treatment_and_export(self):
        raw=fixture();source,count=s.source(raw);self.assertEqual(count,1)
        out,meta=s.treat(source,self.settings(crop='manual',points=[[.13,.11],[.88,.18],[.85,.89],[.08,.82]],rotate=90,mode='bw'))
        self.assertLess(meta['width'],450);self.assertGreater(meta['height'],400)
        self.assertEqual(len(PdfReader(BytesIO(s.export_pdf([out,source]))).pages),2)
        self.assertEqual(raw,fixture())
    def test_auto_crop_and_invalid(self):
        out,meta=s.treat(fixture(),self.settings(crop='auto'))
        self.assertEqual(len(meta['points']),4)
        with self.assertRaises(ValueError):s.treat(fixture(),self.settings(crop='manual'))
        with self.assertRaises(ValueError):s.source(b'bad')
        with self.assertRaises(ValueError):s.export_pdf([])
