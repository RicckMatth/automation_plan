import unittest,tempfile
from io import BytesIO
from unittest.mock import patch
from reportlab.pdfgen import canvas
import document_ocr

def fixture():
    words=[{'text':'Valor','box':[10,10,28,12],'confidence':95,'source':'tesseract'},{'text':'total:','box':[45,10,28,12],'confidence':93,'source':'tesseract'},{'text':'R$','box':[80,10,15,12],'confidence':90,'source':'tesseract'},{'text':'1.234,56','box':[100,10,50,12],'confidence':65,'source':'tesseract'}]
    return {'ok':True,'steps':[{'status':'ok','result':[{}]},{'status':'ok','result':[{'doc':1}]},{'status':'ok','result':[{'pages':[{'page':1,'words':words}]}]}]}

class OCRTests(unittest.TestCase):
    def test_native_report_and_amount(self):
        buf=BytesIO();c=canvas.Canvas(buf);c.drawString(30,700,'Test');c.save()
        with patch.object(document_ocr,'script_report',return_value=fixture()) as call:
            report=document_ocr.analyze(buf.getvalue(),'test.pdf','ocrs')
        self.assertEqual(report['summary']['words'],4)
        self.assertEqual(report['fields'][0]['field'],'valor_total')
        self.assertEqual(report['amounts'][0]['value'],'R$ 1.234,56')
        self.assertEqual(report['amounts'][0]['confidence'],65)
        self.assertEqual(call.call_args.args[1][-1]['args']['language'],'en')
        self.assertEqual(call.call_args.args[1][-1]['args']['engine'],'ocrs')
    def test_no_invented_confidence(self):
        d=fixture();d['steps'][-1]['result'][0]['pages'][0]['words'][0]['confidence']=None
        self.assertIsNone(document_ocr.parse_words(d,1)[0]['lines'][0]['confidence'])
    def test_bad_reports(self):
        with self.assertRaises(ValueError):document_ocr.parse_words({'ok':False},1)
        with self.assertRaises(ValueError):document_ocr.parse_words(fixture(),2)
        with self.assertRaises(ValueError):document_ocr.valid_pdf(b'not pdf')

    def test_status_checks_actual_engine_availability(self):
        with patch.object(document_ocr,'portuguese_available',return_value=False),patch.object(document_ocr,'binary',return_value='/usr/bin/pdfcraft-cli'),patch.object(document_ocr,'run_cli',return_value={'available':False,'engines':[]}):
            self.assertFalse(document_ocr.status()['ready'])
        with patch.object(document_ocr,'binary',return_value='/usr/bin/pdfcraft-cli'),patch.object(document_ocr,'run_cli',return_value={'available':True,'engines':[{'id':'ocrs','available':True}]}):
            self.assertTrue(document_ocr.status()['ready'])

    def test_auto_selects_portuguese(self):
        buf=BytesIO();c=canvas.Canvas(buf);c.drawString(30,700,'Test');c.save()
        pages=document_ocr.parse_words(fixture(),1)
        with patch.object(document_ocr,'portuguese_available',return_value=True),patch.object(document_ocr,'portuguese_words',return_value=pages) as call:
            doc=document_ocr.analyze(buf.getvalue(),'test.pdf','auto')
        self.assertEqual(doc['engine'],'tesseract')
        self.assertEqual(doc['language'],'por')
        call.assert_called_once()
    def test_hybrid_status(self):
        with patch.object(document_ocr,'binary',return_value='/usr/bin/pdfcraft-cli'),patch.object(document_ocr,'run_cli',return_value={'available':False,'engines':[]}),patch.object(document_ocr,'portuguese_available',return_value=True):
            s=document_ocr.status()
        self.assertTrue(s['ready'])
        self.assertTrue(s['engine_status']['studio_engines'][1]['available'])
