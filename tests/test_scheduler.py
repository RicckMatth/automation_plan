import unittest,tempfile
from pathlib import Path
from datetime import datetime,timezone
from unittest.mock import patch
import scheduler,studio_store

class SchedulerTests(unittest.TestCase):
    def test_dates_and_claim(self):
        spec={'frequency':'daily','time':'08:00','weekday':0,'day':1}
        clock=datetime(2026,12,7,10,0,tzinfo=timezone.utc)
        due=scheduler.next_due(spec,clock)
        self.assertEqual(due.hour,11)
        graph={'version':1,'name':'Teste','nodes':[{'id':'start','type':'trigger','label':'Início','x':0,'y':0,'config':{}},{'id':'op','type':'operation','label':'Alterar','x':200,'y':0,'config':{'operations':[{'op':'set','file':'A.xlsx','sheet':'Dados','cell':'A2','value':1}]}},{'id':'review','type':'review','label':'Revisão','x':400,'y':0,'config':{}}],'edges':[{'from':'start','to':'op','port':'out'},{'from':'op','to':'review','port':'out'}]}
        with tempfile.TemporaryDirectory() as d,patch.object(studio_store,'DB',Path(d)/'test.db'):
            ident=scheduler.save(d,graph,spec,clock)
            self.assertIsNone(scheduler.claim(clock))
            self.assertEqual(scheduler.claim(due)['id'],ident)
            self.assertIsNone(scheduler.claim(due))
            scheduler.toggle(ident,False)
            self.assertFalse(scheduler.listing()[0]['enabled'])
            scheduler.delete(ident);self.assertEqual(scheduler.listing(),[])
    def test_monthly(self):
        t=datetime(2026,12,7,12,tzinfo=timezone.utc)
        self.assertEqual(scheduler.next_due({'frequency':'monthly','time':'08:00','weekday':0,'day':1},t),datetime(2027,1,1,11,tzinfo=timezone.utc))
