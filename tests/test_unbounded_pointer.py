"""Real-mode relative motion tests; all OS output goes to Fake."""
import unittest
from core import Engine,CFG
from native_control import NativeControl
from test_native_control import Fake


class PointerTests(unittest.TestCase):
    def engine(self,free=True):
        return Engine(dict(CFG,natural_move=True,unbounded_pointer=free,short_pinch_enabled=False))
    def sink(self):
        b=Fake();n=NativeControl(b,clock=lambda:0.,watchdog=False)
        n.enable((.5,.5));return b,n
    def stroke(self,e,n,axis=0,direction=1):
        start=[.5,.5];start[axis]=.1 if direction>0 else .9
        e.anchor=None
        self.assertIsNone(e.move(start,0))
        for i in range(1,31):
            p=list(start);p[axis]+=direction*.8*i/30
            ev=e.move(p,.05)
            if ev:n.consume([ev])
    def test_past_old_rectangle(self):
        e=self.engine();b,n=self.sink();self.stroke(e,n)
        self.assertGreater(e.cursor[0],1.)
        self.assertGreater(b.xy[0],1000)
        self.assertTrue(n.enabled)
    def test_repeated_clutch_reaches_both_screen_sides(self):
        e=self.engine();b,n=self.sink()
        for _ in range(4):self.stroke(e,n)
        self.assertEqual(b.xy[0],b.width-1)
        for _ in range(4):self.stroke(e,n,direction=-1)
        self.assertEqual(b.xy[0],0)
    def test_repeated_clutch_reaches_top_bottom(self):
        e=self.engine();b,n=self.sink()
        for _ in range(4):self.stroke(e,n,axis=1)
        self.assertEqual(b.xy[1],b.height-1)
        for _ in range(4):self.stroke(e,n,axis=1,direction=-1)
        self.assertEqual(b.xy[1],0)
    def test_tracking_loss_then_reentry_no_jump(self):
        e=self.engine();b,n=self.sink();self.stroke(e,n,direction=-1)
        old=b.xy;cursor=e.cursor
        n.consume(e.update(1.,None))
        for t in (1.04,1.1,1.2):
            n.consume(e.update(t,dict(valid=True,pose='OPEN',center=(.1,.5))))
        self.assertEqual(b.xy,old);self.assertEqual(e.cursor,cursor)
        n.consume(e.update(1.25,dict(valid=True,pose='OPEN',center=(.2,.5))))
        self.assertGreater(b.xy[0],old[0])
    def test_drag_crosses_old_edge_and_releases_once(self):
        e=self.engine();b,n=self.sink();self.stroke(e,n,direction=-1)
        for t in (1.,1.12):n.consume(e.update(t,dict(valid=True,pose='OPEN',center=(.1,.5))))
        for t in (1.16,1.21):n.consume(e.update(t,dict(valid=True,pose='PINCH',center=(.1,.5))))
        self.assertTrue(e.pressed);old=b.xy[0]
        for i in range(1,11):n.consume(e.update(1.21+i*.05,dict(valid=True,pose='PINCH',center=(.1+i*.04,.5))))
        for t in (1.76,1.85):n.consume(e.update(t,dict(valid=True,pose='OPEN',center=(.5,.5))))
        self.assertGreater(b.xy[0],old);self.assertEqual(e.drags,1)
        self.assertEqual([c for c in b.calls if c[0]=='left'],[('left',True),('left',False)])
        self.assertFalse(n.owned)
    def test_preview_stays_bounded(self):
        e=self.engine(False);b,n=self.sink();self.stroke(e,n)
        self.assertEqual(e.cursor[0],1.)
    def test_small_motion_and_clicks_unchanged(self):
        a=self.engine(False);b=self.engine(True)
        sequence=[(0,'OPEN',.5),(.12,'OPEN',.5),(.17,'OPEN',.51),
                  (.22,'PINCH',.51),(.27,'PINCH',.51),(.32,'OPEN',.51),(.4,'OPEN',.51)]
        for t,pose,x in sequence:
            o=dict(valid=True,pose=pose,center=(x,.5))
            before=a.update(t,o);after=b.update(t,o)
            self.assertEqual(before,[{k:v for k,v in e.items() if k not in ('motion_dt','dragging')} for e in after])
            for e in after:
                if e['kind']=='move':self.assertIn('motion_dt',e)
    def test_both_routes_configured(self):
        from v29_engine import VZoomEngine
        from native_control import configure_pointer
        e=configure_pointer(VZoomEngine())
        self.assertTrue(e.left.cfg['unbounded_pointer'])
        self.assertTrue(e.right.cfg['unbounded_pointer'])
        preview=VZoomEngine()
        self.assertFalse(preview.left.cfg.get('unbounded_pointer',False))
        self.assertFalse(preview.right.cfg.get('unbounded_pointer',False))
    def test_physical_edge_no_windup_on_reverse(self):
        e=self.engine();b,n=self.sink()
        for _ in range(4):self.stroke(e,n)
        self.assertEqual(b.xy[0],b.width-1)
        start=e.cursor
        n.consume([dict(kind='move',cursor=(start[0]-.1,start[1]))])
        self.assertEqual(b.xy[0],b.width-1-60)
    def test_full_corner_available_without_auto_pause(self):
        b,n=self.sink()
        n.consume([dict(kind='move',cursor=(-10.,-10.))])
        self.assertEqual(b.xy,(0,0))
        self.assertTrue(n.enabled)


if __name__=='__main__':unittest.main()
