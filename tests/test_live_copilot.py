import unittest,tempfile
from pathlib import Path
from threading import Event
from openpyxl import Workbook
import engine,flow,ai_builder,copilot_diff
from execution_live import Execution

class LiveCopilotTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        w=Workbook();w.active['A1']=10;w.active['A2']=20;w.save(self.root/'a.xlsx');w.close()
        self.root,self.inv=engine.scan(self.root)
        self.op={'op':'formula','file':'a.xlsx','sheet':'Sheet','cell':'B1','formula':'=SUM(A1:A2)'}
    def tearDown(self):self.tmp.cleanup()
    def graph(self,op):
        return ai_builder.build_graph({'name':'Teste','steps':[{'type':'operation','config':{'operations':[op]}}]})
    def test_actual_events_and_cancellation(self):
        live=Execution();source=(self.root/'a.xlsx').read_bytes()
        result=engine.simulate(self.root,self.inv,{'operations':[self.op]},emit=live.emit)
        state=live.snapshot()
        self.assertEqual((state['total'],state['completed'],state['changes'],state['calculated']),(1,1,1,1))
        self.assertEqual([e['kind'] for e in state['events']],['plan','operation_start','cell','operation_done','phase','calculated'])
        self.assertEqual(state['events'][-1]['value'],30)
        self.assertEqual(result['log'][0]['computed_value'],30)
        cancel=Event()
        def emit(kind,**payload):
            if kind=='operation_start':cancel.set()
        def check():
            if cancel.is_set():raise RuntimeError('Cancelled')
        with self.assertRaisesRegex(RuntimeError,'Cancelled'):
            engine.simulate(self.root,self.inv,{'operations':[self.op]},emit=emit,check=check)
        self.assertEqual((self.root/'a.xlsx').read_bytes(),source)
    def test_bounded_events(self):
        live=Execution()
        for i in range(300):live.emit('cell',cell='A1')
        state=live.snapshot();self.assertEqual(state['changes'],300);self.assertEqual(len(state['events']),240);self.assertEqual(state['events'][0]['seq'],61)
    def test_comparison_and_context(self):
        base=self.graph(self.op);new={**self.op,'cell':'B2'}
        self.assertEqual(copilot_diff.compare(base,base)['unchanged'],1)
        d=copilot_diff.compare(base,self.graph(new))
        self.assertEqual(len(d['removed']),1);self.assertEqual(len(d['added']),1)
        data={'path':str(self.root),'provider':'gemini','model':'test','key':'fake-key','prompt':'Mude a célula','consent':True,'current_graph':base,'copilot_history':['Instrução anterior']}
        def invoke(p,m,k,context):
            self.assertEqual(context['previous_approved_instructions'],['Instrução anterior'])
            return {'name':'Teste','steps':[{'type':'operation','config':{'operations':[new]}}]}
        r=ai_builder.generate(data,invoke)
        self.assertEqual(r['comparison']['added'][0]['config']['cell'],'B2')
        self.assertEqual(base['nodes'][1]['config']['operations'][0]['cell'],'B1')
        with self.assertRaises(ValueError):ai_builder.generate({**data,'consent':False},lambda *a:self.fail('called'))
