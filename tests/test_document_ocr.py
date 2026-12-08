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

    def test_invalid_word_does_not_destroy_valid_results(self):
        d=fixture()
        words=d['steps'][-1]['result'][0]['pages'][0]['words']
        words.extend([{'text':'ruido','box':[0,0,0,3],'confidence':80},{'text':'','box':[0,0,3,3]},{'text':'extra','box':[10,60,20,10],'confidence':-1}])
        p=document_ocr.parse_words(d,1)[0]
        self.assertEqual(p['word_count'],5)
        self.assertEqual(p['unlocated_words'],['ruido'])
        self.assertEqual(p['discarded_words'],1)
        self.assertIsNone(p['lines'][-1]['confidence'])
    def test_invoice_layout(self):
        doc={'pages':[{'page':1,'method':'pdf-text-layer','lines':[
            {'line':1,'text':'TOTAL A PAGAR   R$ 1.234,56','confidence':None},
            {'line':2,'text':'VENCIMENTO','confidence':None},
            {'line':3,'text':'10/12/2026','confidence':None},
            {'line':4,'text':'Consumo  125,00   Taxa  12,34%','confidence':None},
            {'line':5,'text':'Valor pago: R$ 10 , 50','confidence':None}
        ]}]}
        document_ocr.analyze_fields(doc)
        self.assertTrue(any(f['field']=='valor_a_pagar' and f['value']=='R$ 1.234,56' for f in doc['fields']))
        self.assertTrue(any(f['field']=='vencimento' and f['value']=='10/12/2026' for f in doc['fields']))
        self.assertTrue(any(a['value']=='R$ 10 , 50' and a['spacing_review'] for a in doc['amounts']))
        self.assertFalse(any(a['value']=='12,34' for a in doc['amounts']))
    def test_auto_digital_does_not_run_ocr(self):
        buf=BytesIO();c=canvas.Canvas(buf)
        c.drawString(30,700,'Fatura de demonstracao para teste do reconhecimento digital')
        c.drawString(30,675,'Valor total: R$ 1.234,56')
        c.drawString(30,650,'Vencimento: 10/12/2026')
        c.save()
        with patch.object(document_ocr,'portuguese_words',side_effect=AssertionError('OCR should not run')):
            doc=document_ocr.analyze(buf.getvalue(),'digital.pdf','auto')
        self.assertEqual(doc['engine'],'text')
        self.assertTrue(any(a['value']=='R$ 1.234,56' for a in doc['amounts']))
        self.assertTrue(all(l['confidence'] is None for p in doc['pages'] for l in p['lines']))

    def test_two_column_invoice_headers(self):
        doc={'pages':[{'page':1,'method':'pdf-text-layer','lines':[
            {'line':1,'text':'VENCIMENTO                 TOTAL A PAGAR','confidence':None},
            {'line':2,'text':'10/12/2026                 R$ 987,65','confidence':None},
            {'line':3,'text':'Outros dados','confidence':None}
        ]}]}
        document_ocr.analyze_fields(doc)
        values={f['field']:f['value'] for f in doc['fields']}
        self.assertEqual(values,{'vencimento':'10/12/2026','valor_a_pagar':'R$ 987,65'})
        self.assertTrue(all('conferir' in f['association'] for f in doc['fields']))
