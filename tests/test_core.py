import unittest
from core import Engine

def obs(pose='OPEN',x=.5,y=.5):return dict(pose=pose,center=(x,y),valid=True)

class Tests(unittest.TestCase):
    def setUp(self):self.e=Engine();self.t=0
    def feed(self,pose,n=10,x=.5,y=.5):
        events=[]
        for i in range(n):
            self.t+=.04;events+=self.e.update(self.t,obs(pose,x,y))
        return events
    def test_startup_pinched_never_down_until_open(self):
        self.assertFalse(any(x['kind']=='down' for x in self.feed('PINCH')))
        self.feed('OPEN');events=self.feed('PINCH')
        self.assertEqual(sum(x['kind']=='down' for x in events),1)
    def test_click_down_up_not_repeated(self):
        self.feed('OPEN');a=self.feed('PINCH');b=self.feed('OPEN')
        self.assertEqual([x['kind'] for x in a if x['kind']=='down'],['down'])
        self.assertEqual(sum(x['kind']=='up' for x in b),1)
        self.assertEqual(self.e.releases,1)
    def test_double_is_two_press_release_cycles(self):
        self.feed('OPEN');self.feed('PINCH',3);self.feed('OPEN',3)
        self.feed('PINCH',3);self.feed('OPEN',3)
        self.assertEqual(self.e.releases,2);self.assertEqual(self.e.doubles,1)
    def test_drag_and_release(self):
        self.feed('OPEN');self.feed('PINCH',3)
        self.feed('PINCH',10,x=.7);events=self.feed('OPEN')
        up=next(x for x in events if x['kind']=='up')
        self.assertTrue(up['drag']);self.assertEqual(self.e.releases,0)
    def test_pose_switch_does_not_jump(self):
        self.feed('FIST');start=self.e.cursor
        self.feed('OPEN',x=.8);self.feed('PINCH',3,x=.8)
        self.assertEqual(self.e.cursor,start)
    def test_fist_moves_never_presses(self):
        events=self.feed('FIST')+self.feed('FIST',x=.7)
        self.assertGreater(self.e.cursor[0],.5)
        self.assertFalse(any(x['kind']=='down' for x in events))
    def test_loss_cancels_drag_no_click_and_rearms_on_open(self):
        self.feed('OPEN');self.feed('PINCH',3)
        self.t+=.04;a=self.e.update(self.t,None)
        self.assertTrue(any(x['kind']=='cancel' for x in a));self.assertFalse(self.e.pressed)
        self.assertFalse(any(x['kind']=='down' for x in self.feed('PINCH')))
    def test_gap_cancels_and_does_not_catch_up(self):
        self.feed('OPEN');self.feed('PINCH',3)
        self.t+=1;events=self.e.update(self.t,obs('PINCH',.9))
        self.assertTrue(any(x['kind']=='cancel' for x in events));self.assertFalse(self.e.pressed)
    def test_thumb_scroll_freezes_cursor(self):
        start=self.e.cursor;a=self.feed('UP',x=.8)
        self.assertTrue(any(x['kind']=='scroll' and x['delta']>0 for x in a))
        self.assertEqual(self.e.cursor,start);self.assertFalse(self.e.pressed)
    def test_fist_during_press_cancels_not_click(self):
        self.feed('OPEN');self.feed('PINCH',3);a=self.feed('FIST')
        self.assertTrue(any(x['kind']=='cancel' for x in a));self.assertEqual(self.e.releases,0)
    def test_fist_to_closed_pinch_transition_requires_release(self):
        self.feed('OPEN');self.feed('FIST')
        a=self.feed('PINCH')
        self.assertFalse(any(x['kind']=='down' for x in a))
        self.feed('OPEN');self.assertTrue(any(x['kind']=='down' for x in self.feed('PINCH')))
    def test_two_close_samples_63ms_apart_confirm_short_press(self):
        self.feed('OPEN')
        self.t+=.06;self.assertFalse(self.e.update(self.t,obs('PINCH')))
        self.t+=.063;a=self.e.update(self.t,obs('PINCH'))
        self.assertTrue(any(x['kind']=='down' for x in a))
    def test_single_close_glitch_never_presses(self):
        self.feed('OPEN');self.feed('PINCH',1);a=self.feed('OPEN')
        self.assertFalse(self.e.pressed);self.assertFalse(any(x['kind']=='click' for x in a))

if __name__=='__main__':unittest.main()
