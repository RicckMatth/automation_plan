import unittest,tempfile
from pathlib import Path
from io import BytesIO
from unittest.mock import patch
from openpyxl import Workbook,load_workbook
from werkzeug.datastructures import FileStorage
import engine, auditor, upload_workspace
from formula_cache import Evaluator
class NextTests(unittest.TestCase):
    def test_formulas(self):
        w=Workbook();s=w.active
        for row in [('A',10),('B',20),('A',30)]: s.append(row)
        checks={'D1':('=AVERAGE(B1:B3)',20),'D2':('=COUNTIF(A1:A3,"A")',2),'D3':('=SUMIF(A1:A3,"A",B1:B3)',40),'D4':('=SUMIFS(B1:B3,A1:A3,"A",B1:B3,">15")',30),'D5':('=IF(B1>5,B2,B3)',20),'D6':('=VLOOKUP("B",A1:B3,2,FALSE)',20),'D7':('=_xlfn.XLOOKUP("A",A1:A3,B1:B3)',10),'D8':('=B1*10%',1),'D9':('=MIN(B1:B3)',10),'D10':('=COUNT(B1:B3)',3)}
        for c,(f,v) in checks.items(): s[c]=f
        ev=Evaluator(s)
        for c,(f,v) in checks.items(): self.assertEqual(ev.cell(c),v,c)
        s['E1']='=E1+1'; self.assertIsNone(Evaluator(s).cell('E1'));w.close()
    def test_upload_and_audit(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(upload_workspace,'BASE',Path(tmp)/'imports'):
            w=Workbook();w.active['A1']=10;buf=BytesIO();w.save(buf);w.close();buf.seek(0)
            d=upload_workspace.import_files([FileStorage(stream=buf,filename='a.xlsx')],['folder/a.xlsx'])
            root,inv=engine.scan(d['path'])
            result=engine.simulate(root,inv,{'operations':[{'op':'formula','file':'folder/a.xlsx','sheet':'Sheet','cell':'B1','formula':'=A1*2'}]})
            report=auditor.verify(root,result);self.assertTrue(report['passed'],report);self.assertEqual(report['checked'],1)
            self.assertEqual(report['pending'],0)
            result['log'][0]['after']['value']='=A1*3'
            self.assertFalse(auditor.verify(root,result)['passed'])
            with self.assertRaises(ValueError):upload_workspace.import_files([FileStorage(stream=BytesIO(b'x'),filename='x.xlsx')],['../x.xlsx'])
    def test_ai_auditor_requires_consent(self):
        with self.assertRaises(ValueError):auditor.review({}, {}, {},lambda *a,**k:self.fail('called'))

    def test_network_diagnostics_without_secrets(self):
        import ai_builder,urllib.error,socket,ssl,http.client
        cases=[(urllib.error.URLError(TimeoutError('SECRET')),'Tempo limite'),(urllib.error.URLError(socket.gaierror('SECRET')),'DNS'),(urllib.error.URLError(ssl.SSLError('SECRET')),'TLS'),(http.client.RemoteDisconnected('SECRET'),'interrompida')]
        for exc,expected in cases:
            with patch('urllib.request.build_opener') as mock:
                mock.return_value.open.side_effect=exc
                with self.assertRaisesRegex(ValueError,expected) as error:
                    ai_builder.request_json('https://example.org',{'Authorization':'SECRET'},{})
                self.assertNotIn('SECRET',str(error.exception))
    def test_auditor_worker_preserves_simulation(self):
        import studio
        j={'id':'test-audit','name':'Teste','result':{'validation':{'passed':True},'outputs':{'x':b'data'},'log':[]}}
        data={'key':'secret'}
        with patch.object(auditor,'review',side_effect=ValueError('Tempo limite')):
            studio.audit_worker(j,data)
        self.assertEqual(j['audit_state']['status'],'error')
        self.assertTrue(j['result']['validation']['passed'])
        self.assertEqual(j['result']['outputs'],{'x':b'data'})
        self.assertEqual(data,{})
        with patch.object(auditor,'review',return_value={'summary':'ok'}):
            studio.audit_worker(j,{})
        self.assertEqual(j['audit_state']['status'],'done')
        self.assertEqual(j['result']['ai_status'],'done')
        self.assertEqual(j['result']['ai_audit'],{'summary':'ok'})
