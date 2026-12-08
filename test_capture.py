import unittest
from capture_protocol import CaptureProtocol

class Tests(unittest.TestCase):
    def test_manual_start_prepare_perform_end(self):
        p=CaptureProtocol();p.start('single',10.)
        self.assertEqual(p.snapshot(12.99)['phase'],'prepare')
        self.assertEqual(p.snapshot(13.)['phase'],'perform')
        b=p.finish(30.,5)
        self.assertEqual(b['actual_count'],5)
        self.assertEqual(p.snapshot(31.)['phase'],'idle')
    def test_repeat_same_action_new_block(self):
        p=CaptureProtocol();p.start('single',0);p.finish(8)
        self.assertEqual(p.start('single',10)['block_id'],2)
    def test_no_switch_while_recording(self):
        p=CaptureProtocol();p.start('single',0)
        with self.assertRaises(ValueError):p.start('drag',1)
        self.assertEqual(p.snapshot(4)['task'],'single')
    def test_unknown_count_stays_unknown(self):
        p=CaptureProtocol();p.start('single',0)
        self.assertIsNone(p.finish(10)['actual_count'])
    def test_early_close_not_labeled_performed(self):
        p=CaptureProtocol();p.start('single',0)
        self.assertFalse(p.finish(1,reason='window_closed')['performed'])
    def test_snapshots_do_not_change_after_finish(self):
        p=CaptureProtocol();p.start('single',0);s=p.snapshot(4)
        p.finish(10)
        self.assertEqual(s['phase'],'perform')

if __name__=='__main__':unittest.main()
