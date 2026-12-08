"""Fake delivery clock/queue tests, never opens a camera."""
import unittest
from core import Engine
from input_session import InputSession


def obs(pose):
    return dict(valid=True,pose=pose,center=(.5,.5))


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.engine=Engine();self.session=InputSession(self.engine)
        for t,pose in ((0,'OPEN'),(.1,'OPEN'),(.15,'PINCH'),(.20,'PINCH')):
            self.session.update(t,obs(pose),t+.01)
        self.assertTrue(self.engine.pressed)

    def test_pause_cancels_once_and_old_queued_open_cannot_arm(self):
        self.assertEqual([e['kind'] for e in self.session.toggle(.25)],['cancel'])
        self.assertEqual(self.session.update(.3,obs('PINCH'),.31),[])
        self.assertEqual(self.session.tick(2),[])
        self.assertEqual(self.session.toggle(2),[])
        for captured, delivered in ((1.8,2.01),(1.95,2.02)):
            self.assertEqual(self.session.update(captured,obs('OPEN'),delivered),[])
        for captured in (2.05,2.1,2.15,2.2):
            self.assertFalse(any(e['kind']=='down' for e in self.session.update(captured,obs('PINCH'),captured+.01)))
        self.assertFalse(self.engine.armed)

    def test_delivery_stall_after_300ms_releases_once(self):
        self.assertEqual(self.session.tick(.50),[])
        self.assertEqual([e['kind'] for e in self.session.tick(.52)],['cancel'])
        self.assertEqual(self.session.tick(.9),[])

    def test_duplicate_deliveries_cannot_keep_a_button_alive(self):
        self.session.update(.20,obs('PINCH'),.4)
        self.assertEqual([e['kind'] for e in self.session.tick(.52)],['cancel'])

    def test_stale_future_and_invalid_frames_cannot_press(self):
        self.assertEqual([e['kind'] for e in self.session.update(.25,obs('PINCH'),1)],['cancel'])
        self.assertFalse(self.engine.pressed)
        self.assertFalse(self.engine.armed)
        self.assertFalse(self.session.update(2,obs('PINCH'),1.5))
        self.assertFalse(self.session.update(float('nan'),obs('PINCH'),2))
