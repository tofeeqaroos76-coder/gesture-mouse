import unittest
from core import Engine,CFG


def obs(pose,ratio,x=.5,y=.5):
    return dict(valid=True,pose=pose,image_pinch_ratio=ratio,center=(x,y))


class ShortTests(unittest.TestCase):
    def setUp(self):
        self.e=Engine(dict(CFG,short_pinch_enabled=True));self.events=[]
    def feed(self,t,pose,ratio,x=.5,y=.5):
        events=self.e.update(t,None if pose is None else obs(pose,ratio,x,y))
        self.events.extend(events);return events
    def candidate(self):
        for t,pose,r in ((0,'OPEN',1.2),(.11,'OPEN',1.2),(.16,'OPEN',1.0),(.21,'OPEN',.6),(.26,'PINCH',.24)):
            self.feed(t,pose,r)
    def finish(self):
        self.feed(.32,'OPEN',.65);return self.feed(.38,'OPEN',1.0)

    def test_short_cycle_emits_one_pair_at_notification_not_backdated(self):
        self.candidate();self.assertEqual(self.events,[])
        events=self.finish()
        self.assertEqual([e['kind'] for e in events],['down','up','click'])
        self.assertTrue(all(e.get('source')=='short_pinch_cycle' for e in events))
        self.assertEqual(events[0]['notified_at'],.38)
        self.assertEqual(self.e.releases,1);self.assertFalse(self.e.pressed)
        self.feed(.44,'OPEN',1.1);self.feed(.50,'OPEN',1.1)
        self.assertEqual(self.e.releases,1)

    def test_isolated_close_glitch_without_closing_trend_is_ignored(self):
        for t,pose,r in ((0,'OPEN',1),(.11,'OPEN',1),(.16,'OPEN',1),(.21,'OPEN',1),(.26,'PINCH',.24),(.32,'OPEN',1),(.38,'OPEN',1)):
            self.feed(t,pose,r)
        self.assertFalse(any(e['kind']=='click' for e in self.events))

    def test_continued_pinch_uses_original_press_and_cannot_compensate_again(self):
        self.candidate();events=self.feed(.31,'PINCH',.24)
        self.assertEqual([e['kind'] for e in events],['down'])
        self.feed(.36,'OPEN',.7);self.feed(.42,'OPEN',1)
        self.assertEqual(sum(e['kind']=='down' for e in self.events),1)
        self.assertEqual(sum(e['kind']=='up' for e in self.events),1)

    def test_unknown_hold_fist_loss_gap_cancel_candidate(self):
        for pose in ('UNKNOWN','HOLD','FIST','UP','DOWN',None):
            self.setUp();self.candidate();self.feed(.30,pose,.35)
            self.finish()
            self.assertFalse(any(e.get('source')=='short_pinch_cycle' for e in self.events),pose)
        self.setUp();self.candidate();self.feed(.60,'OPEN',1);self.feed(.66,'OPEN',1)
        self.assertFalse(self.events)

    def test_subthreshold_move_allowed_but_equal_over_or_returned_move_cancel(self):
        for pixels,expected in ((7.9,True),(8.0,False),(8.1,False)):
            self.setUp();self.candidate()
            x=.5+pixels/(600*self.e.cfg['cursor_gain'])
            self.feed(.32,'OPEN',.7,x=x)
            self.feed(.38,'OPEN',1,x=.5)
            self.assertEqual(any(e.get('source')=='short_pinch_cycle' for e in self.events),expected)

    def test_open_confirmation_requires_two_new_samples(self):
        self.candidate();self.feed(.32,'OPEN',.7)
        self.feed(.32,'OPEN',1);self.feed(.31,'OPEN',1)
        self.assertEqual(self.events,[])
        self.feed(.35,'OPEN',1);self.assertEqual(self.events,[])
        self.feed(.37,'OPEN',1);self.assertEqual(self.e.releases,1)

    def test_unprepared_and_disabled_never_compensate(self):
        self.e.armed=False
        self.feed(.1,'PINCH',.24);self.feed(.15,'OPEN',1);self.feed(.2,'OPEN',1)
        self.assertFalse(self.events)
        self.setUp();self.e=Engine(dict(CFG,short_pinch_enabled=False))
        self.candidate();self.finish();self.assertFalse(self.events)

    def test_reset_and_short_candidate_timeout_do_not_click(self):
        self.candidate();self.e.cancel('reset');self.finish();self.assertFalse(self.events)
        self.setUp();self.candidate();self.feed(.48,'OPEN',.7);self.feed(.54,'OPEN',1)
        self.assertFalse(self.events)

    def test_multiple_close_samples_shorter_than_press_time_can_finish_cycle(self):
        self.candidate();self.feed(.28,'PINCH',.24);self.finish()
        self.assertEqual(self.e.releases,1)
        self.assertEqual(sum(e['kind']=='down' for e in self.events),1)

    def test_reclosing_after_open_candidate_is_not_a_complete_short_cycle(self):
        self.candidate();self.feed(.32,'OPEN',.7);self.feed(.35,'PINCH',.24)
        self.feed(.4,'OPEN',1);self.feed(.45,'OPEN',1)
        self.assertFalse(any(e.get('source')=='short_pinch_cycle' for e in self.events))

    def test_consumed_short_cycle_requires_new_open_preparation(self):
        self.candidate();self.finish();self.assertFalse(self.e.armed)
        self.feed(.40,'PINCH',.24);self.feed(.46,'PINCH',.24)
        self.assertEqual(self.e.releases,1)
        self.assertFalse(self.e.pressed)

    def test_identical_skeleton_false_contact_cannot_be_disambiguated(self):
        # This could also be a tracker glitch with no physical contact. A
        # skeleton-only algorithm cannot distinguish identical observations.
        self.candidate();self.finish()
        self.assertEqual(self.e.releases,1)  # Known limitation, NOT a rejected negative.


if __name__=='__main__':unittest.main()
