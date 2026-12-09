"""Public CLI; recognition and mouse behavior live unchanged in app/."""
import argparse
import importlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent


def main(argv=None):
    parser = argparse.ArgumentParser(description='摄像头手势鼠标：预览或真实控制')
    parser.add_argument('--mode', choices=('preview', 'control'), default='preview')
    parser.add_argument('--camera', type=int, default=0, help='摄像头编号，默认0')
    parser.add_argument('--render-check', action='store_true', help='只检查预览绘制，不开摄像头')
    args = parser.parse_args(argv)
    if args.render_check and args.mode == 'control':
        parser.error('--render-check 仅可用于 preview')
    if args.camera < 0:
        parser.error('--camera 必须为非负整数')
    sys.path.insert(0, str(ROOT / 'app'))
    application = importlib.import_module('app')
    control = args.mode == 'control'
    application.run(args.camera, render_check=args.render_check,
        learned_contact=True, natural_move=True, thumb_scroll=True,
        double_preview=True, reliable_clicks=True, full_gestures=True,
        v_zoom=True, real_mouse=control, auto_enable=control)


if __name__ == '__main__':
    main()
