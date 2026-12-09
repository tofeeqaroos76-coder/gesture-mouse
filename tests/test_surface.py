import unittest
import math
import tempfile
import json
from pathlib import Path
from recording import Recorder
from surface import Surface
from geometry import observe

class Tests(unittest.TestCase):
    def test_box_selection(self):
        s=Surface();s.consume([dict(kind='down',cursor=(.01,.01)),dict(kind='move',cursor=(.45,.55))])
        self.assertGreaterEqual(len(s.selected),2)
        s.consume([dict(kind='up',cursor=(.45,.55),drag=True)])
        self.assertIsNone(s.box)
    def test_file_drag_then_cancel_restores(self):
        s=Surface();x,y=s.items[0]['x'],s.items[0]['y']
        s.consume([dict(kind='down',cursor=(x/600,y/400)),dict(kind='move',cursor=(.7,.8))])
        self.assertNotEqual(s.items[0]['x'],x)
        s.consume([dict(kind='cancel')]);self.assertEqual((s.items[0]['x'],s.items[0]['y']),(x,y))
    def test_double_opens_virtual_only(self):
        s=Surface();s.consume([dict(kind='click',double=True,cursor=(.1,65/400))])
        self.assertEqual(s.opened,'示例文件 1')
    def test_geometry_invalid(self):
        self.assertIsNone(observe(None,None))
        self.assertIsNone(observe([[0,0,0]]*21,[[0,0,0]]*21))
        self.assertIsNone(observe([[0,0,0]]*21,[[float('nan'),0,0]]*21))
    def test_scroll_bounds(self):
        s=Surface();s.consume([dict(kind='scroll',delta=100000)])
        self.assertEqual(s.page,0)
        s.consume([dict(kind='scroll',delta=-100000)]);self.assertEqual(s.page,1800)
    def test_numeric_recorder_drains(self):
        with tempfile.TemporaryDirectory() as tmp:
            r=Recorder(Path(tmp)/'run')
            for i in range(30):r.put(dict(kind='test',i=i))
            result=r.close()
            self.assertTrue(result['complete']);self.assertEqual(result['written'],30)
            self.assertEqual(len((r.root/'numeric.jsonl').read_text('utf-8').splitlines()),30)

if __name__=='__main__':unittest.main()
