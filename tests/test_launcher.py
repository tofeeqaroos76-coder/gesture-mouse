"""Public CLI routing: mock application.run, never open a camera."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('release_launcher', Path(__file__).resolve().parents[1]/'main.py')
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)


class LauncherTests(unittest.TestCase):
    def test_default_is_preview(self):
        with patch('app.run') as run:
            launcher.main([])
        self.assertFalse(run.call_args.kwargs['real_mouse'])
        self.assertFalse(run.call_args.kwargs['auto_enable'])
        self.assertTrue(run.call_args.kwargs['v_zoom'])

    def test_control_preserves_all_final_flags(self):
        with patch('app.run') as run:
            launcher.main(['--mode', 'control', '--camera', '1'])
        self.assertEqual(run.call_args.args, (1,))
        self.assertEqual(run.call_args.kwargs, dict(render_check=False,
            learned_contact=True, natural_move=True, thumb_scroll=True,
            double_preview=True, reliable_clicks=True, full_gestures=True,
            v_zoom=True, real_mouse=True, auto_enable=True))

    def test_render_check_preview(self):
        with patch('app.run') as run:
            launcher.main(['--render-check'])
        self.assertTrue(run.call_args.kwargs['render_check'])
        self.assertFalse(run.call_args.kwargs['real_mouse'])

    def test_reject_control_render_check(self):
        with patch('app.run') as run, self.assertRaises(SystemExit):
            launcher.main(['--mode', 'control', '--render-check'])
        run.assert_not_called()

    def test_reject_negative_camera(self):
        with patch('app.run') as run, self.assertRaises(SystemExit):
            launcher.main(['--camera', '-1'])
        run.assert_not_called()
