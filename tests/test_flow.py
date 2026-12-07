import unittest, tempfile, time
from pathlib import Path
from openpyxl import Workbook
import flow, engine
from app import app, token

def node(k,t,c=None): return {'id':k,'type':t,'config':c or {}}
def edge(a,b,p='out'): return {'from':a,'to':b,'port':p}
def graph(nodes,edges): return {'version':1,'nodes':nodes,'edges':edges}
def batch(): return node('b','batch',{'pattern':'*.xlsx','sheet':'Dados','operation':{'op':'format','range':'A1','bold':True}})
class FlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        for n in ['a.xlsx','b.xlsx']:
            w=Workbook(); w.active.title='Dados'; w.active['A1']=10; w.save(self.root/n); w.close()
        self.root,self.inventory=engine.scan(self.root)
    def tearDown(self): self.tmp.cleanup()
    def test_batch_and_trace(self):
        g=graph([node('s','trigger'),batch(),node('r','review')],[edge('s','b'),edge('b','r')])
        p=flow.compile_graph(g,self.inventory)
        self.assertEqual(len(p['operations']),2)
        result=engine.simulate(self.root,self.inventory,p)
        self.assertEqual(len(result['outputs']),2)
        self.assertEqual(result['log'][0]['workflow_node'],'b')
    def test_branch_merge(self):
        g=graph([node('s','trigger'),node('c','condition',{'pattern':'a.xlsx'}),batch(),node('x','ai'),node('m','merge'),node('r','review')],[edge('s','c'),edge('c','b','yes'),edge('c','x','no'),edge('b','m'),edge('x','m'),edge('m','r')])
        p=flow.compile_graph(g,self.inventory,ai=lambda *a:self.fail('inactive AI invoked'))
        self.assertEqual([x['status'] for x in p['trace'] if x['id']=='x'],['skipped'])
        self.assertEqual(len(p['operations']),2)
    def test_cycle_rejected(self):
        g=graph([node('s','trigger'),batch(),node('m','merge'),node('r','review')],[edge('s','b'),edge('b','m'),edge('m','b'),edge('m','r')])
        with self.assertRaises(ValueError): flow.validate(g)
    def test_ai_injection_is_only_plan(self):
        g=graph([node('s','trigger'),node('a','ai',{'prompt':'p','model':'m'}),node('r','review')],[edge('s','a'),edge('a','r')])
        p=flow.compile_graph(g,self.inventory,ai=lambda *a:{'operations':[{'op':'set','file':'a.xlsx','sheet':'Dados','cell':'A1','value':2}]})
        self.assertEqual(p['operations'][0]['workflow_node'],'a')
    def test_http_run_review_export(self):
        g=graph([node('s','trigger'),batch(),node('r','review')],[edge('s','b'),edge('b','r')])
        headers={'Origin':'http://127.0.0.1:8765','X-Local-Token':token}
        with app.test_client() as c:
            def post(action,**kw): return c.post('/api/studio',json={'action':action,**kw},headers=headers,base_url='http://127.0.0.1:8765')
            r=post('run',graph=g,path=str(self.root)); self.assertEqual(r.status_code,200)
            ident=r.json['id']
            for _ in range(100):
                r=post('status',id=ident)
                if r.json['status']!='running': break
                time.sleep(.02)
            self.assertEqual(r.json['status'],'review',r.json)
            self.assertEqual(post('export',id=ident,approved=False).status_code,400)
            self.assertEqual(post('export',id=ident,approved=True).status_code,200)
            self.assertEqual(c.post('/api/studio',json={'action':'scan','path':str(self.root)},base_url='http://127.0.0.1:8765').status_code,403)
if __name__=='__main__': unittest.main()
