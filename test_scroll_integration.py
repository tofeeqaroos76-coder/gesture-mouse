"""Synthetic scroll integration checks, not camera-recognition accuracy."""
import unittest
from unittest.mock import patch

from core import CFG, Engine
from input_session import InputSession
from learned_contact import configure
from scroll_feedback import scroll_feedback
from surface import Surface


def obs(pose='OPEN', x=.5):
    return dict(valid=True, pose=pose, center=(x, .5))


class ScrollIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.engine = Engine(dict(configure(dict(CFG)), natural_move=True))
        self.session = InputSession(self.engine)
        self.surface = Surface()
        self.surface.page = 600.
        self.t = 0.

    def feed(self, pose, n=1, x=.5):
        events = []
        for _ in range(n):
            self.t += .05
            part = self.session.update(self.t, None if pose is None else obs(pose, x), self.t)
            events.extend(part)
            self.surface.consume(part)
        return events

    def test_confirmation_holding_and_stop_both_directions(self):
        for pose, sign in [('UP', 1), ('DOWN', -1)]:
            self.setUp()
            self.assertEqual(self.feed(pose, 5), [])  # 0.20 s elapsed
            start = self.surface.page
            events = self.feed(pose, 10)
            self.assertTrue(events)
            self.assertTrue(all(e['kind'] == 'scroll' and e['delta']*sign > 0 for e in events))
            self.assertGreater((start-self.surface.page)*sign, 0)
            end = self.surface.page
            self.feed('FIST', 10)
            self.assertEqual(self.surface.page, end)
            self.assertEqual(self.engine.cursor, (.5, .5))
            self.assertFalse(self.engine.pressed)

    def test_reverse_requires_own_confirmation(self):
        self.feed('UP', 12)
        self.assertEqual(self.feed('DOWN', 5), [])
        events = self.feed('DOWN', 2)
        self.assertTrue(events)
        self.assertTrue(all(e['delta'] < 0 for e in events))

    def test_scroll_then_pinch_requires_open_before_click(self):
        self.feed('UP', 12)
        self.assertEqual(self.feed('PINCH', 5), [])
        self.feed('OPEN', 4)
        down = self.feed('PINCH', 4)
        released = self.feed('OPEN', 4)
        self.assertEqual(sum(e['kind']=='down' for e in down), 1)
        self.assertEqual(sum(e['kind']=='click' for e in released), 1)

    def test_drag_pose_switch_cancels_without_extra_click(self):
        self.feed('OPEN', 4)
        self.feed('PINCH', 3)
        self.feed('PINCH', 4, x=.65)
        self.assertTrue(self.engine.pressed)
        events = self.feed('UP')
        self.assertEqual([e['kind'] for e in events], ['cancel'])
        self.assertFalse(self.engine.pressed)
        self.assertEqual(self.engine.releases, 0)
        self.assertTrue(any(e['kind']=='scroll' for e in self.feed('UP', 7)))

    def test_hand_loss_pause_and_silence_do_not_continue_scroll(self):
        self.feed('DOWN', 12)
        page = self.surface.page
        self.feed(None)
        self.surface.consume(self.session.tick(self.t+2))
        self.assertEqual(page, self.surface.page)
        self.session.toggle(self.t+.01)
        self.assertEqual(self.feed('UP', 12), [])
        self.assertEqual(page, self.surface.page)

    def test_feedback_does_not_mutate_engine(self):
        self.feed('UP', 12)
        before = repr(self.engine.__dict__)
        self.assertIn('正在向上', scroll_feedback(self.engine, obs('UP')))
        self.assertEqual(before, repr(self.engine.__dict__))
        self.assertIn('暂停', scroll_feedback(self.engine, obs('UP'), paused=True))
        self.assertIn('新鲜', scroll_feedback(self.engine, obs('UP'), stale=True))

    def test_contact_conflict_visible_but_not_overridden(self):
        import learned_contact
        base = dict(obs('UP'), curls=[60]*4, compact=[.5]*4)
        with patch.object(learned_contact, 'geometric_observe', return_value=base), \
             patch.object(learned_contact, 'extract', return_value=[0]), \
             patch.object(learned_contact, 'load', return_value=lambda _: .99):
            result = learned_contact.observe(None, None)
        self.assertEqual(result['pose'], 'PINCH')
        self.assertIn('冲突', scroll_feedback(self.engine, result))

    def test_feedback_for_each_geometry_gate(self):
        sample = dict(obs('FIST'), curls=[60]*4, compact=[.5]*4,
                      thumb_extended=True, vertical=True, thumb_up_margin=.7)
        cases = [({'curls':[10]*4}, '四指'), ({'thumb_extended':False}, '伸直'),
                 ({'vertical':False}, '上方'), ({'thumb_up_margin':.1}, '轮廓')]
        for overrides, message in cases:
            self.assertIn(message, scroll_feedback(self.engine, dict(sample, **overrides)))


if __name__ == '__main__':
    unittest.main()
