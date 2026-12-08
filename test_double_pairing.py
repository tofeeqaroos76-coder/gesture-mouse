"""Software pairing tests, not real-user double-pinch accuracy."""
import unittest
import json,tempfile
from pathlib import Path
import numpy as np
from core import CFG,Engine
from learned_contact import configure
from double_diagnostics import explain

class DoublePairingTests(unittest.TestCase):
    def setUp(self):
        self.e=Engine(dict(configure(dict(CFG)),natural_move=True));self.events=[]
        self.feed(0,'OPEN');self.feed(.1,'OPEN')
    def feed(self,t,pose,x=.5):
        before=self.e.last_click
        events=self.e.update(t,None if pose is None else dict(valid=True,pose=pose,center=(x,.5)))
        self.diagnostic=explain(self.e,before,events,t);self.events+=events
        return events
    def click(self,t):
        self.feed(t,'PINCH');self.feed(t+.05,'PINCH')
        self.feed(t+.1,'OPEN');return self.feed(t+.15,'OPEN')
    def test_two_cycles_immediate_two_clicks_one_pair(self):
        a=self.click(.15);b=self.click(.4)
        self.assertEqual([e['kind'] for e in a],['up','click'])
        self.assertFalse(a[-1]['double']);self.assertTrue(b[-1]['double'])
        self.assertEqual((self.e.releases,self.e.doubles),(2,1))
        self.assertEqual(self.diagnostic['reason'],'double_pair')
        self.assertEqual([e['kind'] for e in self.events if e['kind']in('down','up')],['down','up','down','up'])
    def test_slow_pair_stays_two_single_clicks(self):
        self.click(.15)
        for t in (.4,.55,.7):self.feed(t,'OPEN')
        self.click(.8)
        self.assertEqual((self.e.releases,self.e.doubles),(2,0))
        self.assertEqual(self.diagnostic['reason'],'gap_too_long')
    def test_far_clicks_not_double(self):
        self.click(.15);self.feed(.35,'OPEN',.5);self.feed(.4,'OPEN',.6)
        self.click(.45)
        self.assertEqual(self.e.doubles,0)
        self.assertEqual(self.diagnostic['reason'],'pointer_too_far')
    def test_three_clicks_make_only_one_pair(self):
        for t in (.15,.4,.65):self.click(t)
        self.assertEqual((self.e.releases,self.e.doubles),(3,1))
    def test_hold_does_not_turn_into_double(self):
        self.feed(.15,'PINCH');self.feed(.2,'PINCH')
        for i in range(1,40):self.feed(.2+i*.05,'PINCH')
        self.feed(2.2,'OPEN');self.feed(2.25,'OPEN')
        self.assertEqual((self.e.releases,self.e.doubles),(1,0))
    def test_loss_breaks_pending_pair(self):
        self.click(.15);self.feed(.35,None);self.feed(.4,'OPEN');self.feed(.5,'OPEN');self.click(.55)
        self.assertEqual((self.e.releases,self.e.doubles),(2,0))
    def test_scroll_breaks_pending_pair_even_within_half_second(self):
        self.click(.15) # first release .30
        self.feed(.31,'UP');self.feed(.51,'UP');self.feed(.56,'UP')
        self.feed(.57,'OPEN');self.feed(.67,'OPEN')
        self.feed(.68,'PINCH');self.feed(.72,'PINCH');self.feed(.73,'OPEN');self.feed(.77,'OPEN')
        self.assertEqual(self.e.releases,2)
        self.assertEqual(self.e.doubles,0)
    def test_drag_clears_pending_pair(self):
        self.click(.15);self.feed(.35,'PINCH');self.feed(.4,'PINCH');self.feed(.45,'PINCH',.6)
        self.feed(.5,'OPEN');self.feed(.58,'OPEN')
        self.assertEqual(self.e.releases,1);self.assertIsNone(self.e.last_click)
        self.assertEqual(self.diagnostic['reason'],'drag_not_click')

class DoubleEvidenceTests(unittest.TestCase):
    def test_explicit_double_capture_saves_images_with_timestamp(self):
        from evidence_capture import EvidenceWriter
        with tempfile.TemporaryDirectory() as tmp:
            w=EvidenceWriter(Path(tmp)/'evidence',enabled=True,max_frames=2,allow_double=True)
            rgb=np.zeros((20,30,3),dtype=np.uint8)
            self.assertIsNone(w.submit(rgb,1,dict(phase='prepare',task='double')))
            ref=w.submit(rgb,2,dict(phase='perform',task='double',block_id=2))
            self.assertIsNotNone(ref)
            result=w.close();self.assertTrue(result['complete']);self.assertEqual(result['saved'],1)
            r=json.loads((Path(tmp)/'evidence/index.jsonl').read_text('utf-8'))
            self.assertEqual((r['task'],r['captured_at']),('double',2))

if __name__=='__main__':unittest.main()
