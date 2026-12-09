import unittest
from core import Engine,CFG


def obs(pose,ratio=1,x=.5):return dict(valid=True,pose=pose,image_pinch_ratio=ratio,center=(x,.5))


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.e=Engine(dict(CFG,short_pinch_enabled=True));self.events=[]
        self.feed(0,'OPEN');self.feed(.11,'OPEN')
        self.assertTrue(self.e.armed)
    def feed(self,t,pose,ratio=1,x=.5):
        events=self.e.update(t,None if pose is None else obs(pose,ratio,x));self.events.extend(events)
        return events

    def test_one_fist_sample_does_not_destroy_preparation(self):
        self.feed(.16,'FIST');self.assertTrue(self.e.armed)
        self.feed(.21,'HOLD',.35);self.feed(.26,'PINCH',.24)
        self.assertEqual([e['kind'] for e in self.feed(.32,'PINCH',.24)],['down'])

    def test_confirmed_fist_does_destroy_preparation_before_pinch(self):
        self.feed(.16,'FIST');self.feed(.281,'FIST')
        self.assertFalse(self.e.armed)
        self.feed(.34,'PINCH',.24);self.feed(.40,'PINCH',.24)
        self.assertFalse(self.e.pressed)

    def test_fist_timing_boundary_and_interruption(self):
        self.feed(.16,'FIST');self.feed(.279,'FIST')
        self.assertTrue(self.e.armed)
        self.feed(.30,'HOLD',.35);self.feed(.35,'FIST')
        self.assertTrue(self.e.armed)
        self.feed(.471,'FIST');self.assertFalse(self.e.armed)

    def test_pressed_fist_and_loss_still_cancel_immediately(self):
        for pose in ('FIST',None):
            self.setUp();self.feed(.16,'PINCH',.24);self.feed(.22,'PINCH',.24)
            self.assertTrue(self.e.pressed)
            self.assertEqual([e['kind'] for e in self.feed(.25,pose)],['cancel'])
            self.assertFalse(self.e.pressed);self.assertFalse(self.e.armed)

    def test_up_down_still_disarm_immediately(self):
        for pose in ('UP','DOWN'):
            self.setUp();self.feed(.16,pose);self.assertFalse(self.e.armed)


class ApproachTests(unittest.TestCase):
    def setUp(self):
        self.e=Engine(dict(CFG,short_pinch_enabled=True));self.events=[]
    def feed(self,t,pose,ratio):
        self.events.extend(self.e.update(t,obs(pose,ratio)))
    def prepare(self):
        for t,pose,r in ((0,'OPEN',1.2),(.11,'OPEN',1.2),(.16,'OPEN',1.1),(.21,'OPEN',1.0)):
            self.feed(t,pose,r)

    def test_precontact_descending_hold_keeps_open_history(self):
        self.prepare();self.feed(.25,'HOLD',.4);self.feed(.30,'PINCH',.24)
        self.feed(.36,'OPEN',.7);self.feed(.42,'OPEN',1)
        self.assertEqual([e['kind'] for e in self.events],['down','up','click'])

    def test_reverse_hold_no_pinch_and_timeout_never_compensate(self):
        for mode in ('reverse','no_pinch','timeout'):
            self.setUp();self.prepare();self.feed(.25,'HOLD',.38)
            if mode=='reverse':self.feed(.29,'HOLD',.42);self.feed(.33,'PINCH',.24)
            elif mode=='no_pinch':self.feed(.30,'HOLD',.32)
            else:
                self.feed(.34,'HOLD',.35);self.feed(.42,'HOLD',.32);self.feed(.48,'PINCH',.24)
            self.feed(.54,'OPEN',.7);self.feed(.60,'OPEN',1)
            self.assertFalse(any(e.get('source')=='short_pinch_cycle' for e in self.events),mode)

    def test_hold_after_pinch_still_cancels_short_candidate(self):
        self.prepare();self.feed(.25,'PINCH',.24);self.feed(.30,'HOLD',.35)
        self.feed(.35,'OPEN',.7);self.feed(.41,'OPEN',1)
        self.assertFalse(any(e.get('source')=='short_pinch_cycle' for e in self.events))


if __name__=='__main__':unittest.main()
