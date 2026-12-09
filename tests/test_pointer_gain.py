import unittest
from pointer_gain import gains
from native_control import NativeControl
from test_native_control import Fake


class GainTests(unittest.TestCase):
    def test_slow_precision_is_original(self):
        self.assertEqual(gains(.001,.001,.033,2160,1440),(1.,1.))
    def test_click_motion_never_accelerates(self):
        self.assertEqual(gains(.03,.03,.033,2160,1440,pressed=True),(1.,1.))
    def test_established_drag_can_accelerate(self):
        self.assertGreater(gains(.03,0,.033,2160,1440,pressed=True,dragging=True)[0],1.)
    def test_gain_independent_of_capture_fps_at_constant_speed(self):
        answers=[gains(.8/fps,0,1/fps,2160,1440) for fps in (15,30,60)]
        self.assertEqual(answers[0],answers[1]);self.assertEqual(answers[1],answers[2])
    def test_missing_or_stale_timing_not_accelerated(self):
        for dt in (None,0.,-.1,.3,float('nan')):
            self.assertEqual(gains(.1,0,dt,2160,1440),(1.,1.))
    def test_fast_span_40_percent_camera_maps_to_screen(self):
        for axis,size in ((0,2160),(1,1440)):
            d=[0.,0.];d[axis]=.032
            g=gains(*d,.033,2160,1440)[axis]
            self.assertAlmostEqual(.4*1.6*(600 if axis==0 else 400)*g,size)
    def test_slider_monotonic_no_jump(self):
        b=Fake();n=NativeControl(b,clock=lambda:0.,watchdog=False);n.enable((.5,.5))
        old=b.xy;n.set_sensitivity(1.4);self.assertEqual(b.xy,old)
        self.assertGreater(gains(.03,0,.033,1920,1080,1.4)[0],gains(.03,0,.033,1920,1080,.6)[0])
        with self.assertRaises(ValueError):n.set_sensitivity(float('nan'))
    def test_screen_output_accelerates_but_button_cycle_not_duplicated(self):
        b=Fake();n=NativeControl(b,clock=lambda:0.,watchdog=False);n.enable((.5,.5))
        n.consume([dict(kind='move',cursor=(.532,.5),motion_dt=.033)])
        self.assertEqual(b.xy[0],496)  # 19.2 old pixels * 5 full gain.
        n.consume([dict(kind='down'),dict(kind='move',cursor=(.534,.5),motion_dt=.033,dragging=False),dict(kind='up'),dict(kind='click')])
        self.assertEqual(b.xy[0],496)  # Held click motion is suppressed, not accelerated.
        self.assertEqual([c for c in b.calls if c[0]=='left'],[('left',True),('left',False)])
    def test_comfortable_camera_span_with_engine_smoothing(self):
        from core import Engine,CFG
        e=Engine(dict(CFG,unbounded_pointer=True))
        b=Fake();b.xy=(0,300)
        n=NativeControl(b,clock=lambda:0.,watchdog=False);n.enable(e.cursor)
        e.move((.3,.5),0.)
        for i in range(1,13):n.consume([e.move((.3+.4*i/12,.5),.05)])
        self.assertGreater(b.xy[0],.85*b.width)
        self.assertFalse(n.owned)


if __name__=='__main__':unittest.main()
