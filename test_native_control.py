"""No camera or Windows input: backend is an in-memory fake."""
import unittest
from native_control import NativeControl


class Fake:
    width=1920; height=1080
    def __init__(self):
        self.calls=[]; self.xy=(400,300); self.em=False; self.manual=False; self.fail=False
    def emergency(self):return self.em
    def blocked(self,owned):return self.manual
    def position(self):return self.xy
    def move(self,x,y):self.xy=(x,y);self.calls.append(('move',x,y))
    def button(self,n,down):
        self.calls.append((n,down))
        if self.fail and down:raise RuntimeError('partial input')
    def wheel(self,n):self.calls.append(('wheel',n))
    def wheel_delta(self,n):self.calls.append(('wheel_delta',n))
    def zoom(self,n):self.calls.append(('zoom',n))
    def release(self):pass


class NativeTests(unittest.TestCase):
    def setUp(self):
        self.b=Fake();self.now=0.
        self.c=NativeControl(self.b,clock=lambda:self.now,watchdog=False)
    def enable(self):self.assertTrue(self.c.enable((.5,.5)))
    def cycle(self,button='left',double=False):
        return [dict(kind='down',button=button),dict(kind='up',button=button),
                dict(kind='click',button=button,double=double)]
    def test_paused_default(self):
        self.c.consume(self.cycle());self.assertEqual(self.b.calls,[])
    def test_enable_no_jump(self):
        self.enable();self.assertEqual(self.b.calls,[])
    def test_single_only_one_pair(self):
        self.enable();self.c.consume(self.cycle())
        self.assertEqual(self.b.calls,[('left',True),('left',False)])
    def test_double_only_two_pairs(self):
        self.enable();self.c.consume(self.cycle()+self.cycle(double=True))
        self.assertEqual(self.b.calls,[('left',True),('left',False)]*2)
    def test_drag(self):
        self.enable();self.c.consume([dict(kind='down'),dict(kind='down'),
            dict(kind='move',cursor=(.6,.6)),dict(kind='up',drag=True)])
        self.assertEqual(self.b.calls,[('left',True),('move',460,340),('left',False)])
    def test_right_cancel(self):
        self.enable();self.c.consume([dict(kind='down',button='right'),dict(kind='cancel',button='right')])
        self.assertEqual(self.b.calls,[('right',True),('right',False)]);self.assertFalse(self.c.owned)
    def test_loss_pause_close(self):
        for name in ('left','right'):
            self.enable();self.c.consume([dict(kind='down',button=name)])
            self.c.close();self.assertFalse(self.c.owned);self.assertFalse(self.c.enabled)
    def test_watchdog_no_heartbeat(self):
        self.enable();self.c.consume([dict(kind='down')]);self.now=.51;self.c.check()
        self.assertTrue(self.c.enabled);self.assertTrue(self.c.needs_rearm);self.assertFalse(self.c.owned)
        self.c.consume([dict(kind='down')]);self.assertFalse(self.c.owned)
        self.assertTrue(self.c.heartbeat());self.c.rearm((.5,.5))
        self.c.consume([dict(kind='down')]);self.assertEqual(self.c.owned,{'left'})
    def test_late_heartbeat_does_not_hide_stall(self):
        self.enable();self.c.consume([dict(kind='down')]);self.now=.51;self.c.heartbeat()
        self.assertTrue(self.c.enabled);self.assertTrue(self.c.needs_rearm);self.assertFalse(self.c.owned)
    def test_corner_or_manual(self):
        self.enable();self.c.consume([dict(kind='down')]);self.b.em=True;self.c.check()
        self.assertTrue(self.c.enabled);self.assertEqual(self.c.owned,{'left'})
        self.c.consume([dict(kind='up')]);self.b.manual=True
        self.assertTrue(self.c.enable((.5,.5)))
        self.c.check();self.assertTrue(self.c.enabled)
    def test_partial_down_failure_releases(self):
        self.enable();self.b.fail=True;self.c.consume([dict(kind='down')])
        self.assertEqual(self.b.calls,[('left',True),('left',False)])
        self.assertFalse(self.c.enabled);self.assertFalse(self.c.owned)
    def test_simultaneous_buttons_rejected(self):
        self.enable();self.c.consume([dict(kind='down'),dict(kind='down',button='right')])
        self.assertFalse(self.c.enabled);self.assertFalse(self.c.owned)
        self.assertNotIn(('right',True),self.b.calls)
    def test_scroll_accumulated(self):
        self.enable();self.c.consume([dict(kind='scroll',delta=60)]*3)
        self.assertEqual(self.b.calls,[('wheel_delta',60)]*3)
    def test_down_scroll_boost_and_small_steps(self):
        self.enable();self.c.consume([dict(kind='scroll',delta=-14.4)]*10)
        self.assertEqual(self.b.calls,[('wheel_delta',-18)]*10)
    def test_fractional_scroll_conserved(self):
        self.enable();self.c.consume([dict(kind='scroll',delta=.4)]*100)
        total=sum(c[1] for c in self.b.calls)
        self.assertAlmostEqual(total+self.c.scroll,40.)
        self.assertLess(abs(self.c.scroll),1)
    def test_scroll_stops_without_events_and_changes_direction(self):
        self.enable();self.c.consume([dict(kind='scroll',delta=-16)])
        before=list(self.b.calls);self.c.consume([]);self.c.heartbeat()
        self.assertEqual(self.b.calls,before)
        self.c.consume([dict(kind='scroll',delta=16)])
        self.assertEqual(self.b.calls,[('wheel_delta',-20),('wheel_delta',16)])
    def test_no_scroll_during_drag(self):
        self.enable();self.c.consume([dict(kind='down'),dict(kind='scroll',delta=-120)])
        self.assertEqual(self.b.calls,[('left',True)])
    def test_invalid_scroll_pauses(self):
        self.enable();self.c.consume([dict(kind='scroll',delta=float('nan'))])
        self.assertFalse(self.c.enabled);self.assertEqual(self.b.calls,[])
    def test_zoom_requested_not_demo_cap(self):
        self.enable();self.c.consume([dict(kind='zoom_start'),dict(kind='zoom',factor=1.,requested_factor=1.21)])
        self.assertEqual(self.b.calls,[('zoom',1)])  # float truncation may leave a remainder
        self.assertGreater(self.c.zoom,.9)
    def test_zoom_not_while_pressed(self):
        self.enable();self.c.consume([dict(kind='down'),dict(kind='zoom',factor=2)])
        self.assertEqual(self.b.calls,[('left',True)])
    def test_invalid_move_pauses(self):
        self.enable();self.c.consume([dict(kind='down'),dict(kind='move',cursor=(float('nan'),0))])
        self.assertFalse(self.c.enabled);self.assertFalse(self.c.owned)


if __name__=='__main__':unittest.main()
