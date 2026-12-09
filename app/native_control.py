"""Opt-in Windows event sink. Recognition is unchanged; tests use a fake backend.

Never synthesize `click` diagnostics: down/up already represent the click.
Cancellation can release/drop a real drag; Windows cannot undo that operation.
"""
import importlib.util
import math
from pathlib import Path
import threading
import time
from pointer_gain import gains


def configure_pointer(engine):
    """Enable unbounded relative coordinates on BOTH routes, native mode only."""
    for part in (engine.left,engine.right):
        part.cfg['unbounded_pointer']=True
    return engine


def windows_backend():
    # Windows native wrapper shipped with this application.
    path = Path(__file__).resolve().parent / 'runtime_support/windows_mouse.py'
    spec = importlib.util.spec_from_file_location('_own_windows_mouse', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    class Backend(module.WindowsMouse):
        def wheel_delta(self, delta):
            # Preserve sub-notch input; the receiving app decides how to render it.
            self._send(module.mouse_event(0x0800, int(delta)))

        def button(self, name, down):
            flag = (8 if down else 16) if name == 'right' else (2 if down else 4)
            self._send(module.mouse_event(flag))

        def blocked(self, owned):
            return any(self.pressed(k) for k in (0x10, 0x11, 0x12, 0x5b, 0x5c, 4)) or any(
                self.pressed(k) and name not in owned for k, name in ((1, 'left'), (2, 'right')))

    return Backend()


class NativeControl:
    def __init__(self, backend, clock=time.monotonic, watchdog=True):
        self.backend = backend
        self.clock = clock
        self.lock = threading.RLock()
        self.enabled = False
        self.needs_rearm = False
        self.reason = '已暂停：请点启用'
        self.owned = set()
        self.scroll = self.zoom = 0.
        self.last_cursor = None
        self.fraction = (0., 0.)
        self.left_drag_unlocked = False
        self.sensitivity = 1.
        self.last_gain = (1.,1.)
        self.last_heartbeat = clock()
        self.stop = threading.Event()
        self.thread = None
        if watchdog:
            self.thread = threading.Thread(target=self._watch, daemon=True)
            self.thread.start()

    def enable(self, cursor):
        with self.lock:
            if self.owned:
                self.pause('上次按键尚未释放，拒绝启用')
                return False
            self.last_cursor = tuple(cursor)
            self.fraction = (0., 0.)
            self.left_drag_unlocked = False
            self.scroll = self.zoom = 0.
            self.last_heartbeat = self.clock()
            self.enabled = True
            self.needs_rearm = False
            self.reason = '真实鼠标已启用'
            return True

    def pause(self, reason='已暂停'):
        with self.lock:
            self.enabled = False
            self.needs_rearm = False
            released = True
            self.reason = reason
            self.scroll = self.zoom = 0.
            self.last_cursor = None
            self.fraction = (0., 0.)
            self.left_drag_unlocked = False
            for name in tuple(self.owned):
                try:
                    self.backend.button(name, False)
                    self.owned.remove(name)
                except Exception as exc:
                    released = False
                    self.reason = '释放失败，请用实体鼠标松开：' + str(exc)
            try:
                self.backend.release()  # Recover partial Ctrl-wheel injection.
            except Exception as exc:
                released = False
                self.reason = '系统输入释放失败：' + str(exc)
            return released and not self.owned

    def check(self, now=None):
        with self.lock:
            now = self.clock() if now is None else now
            if self.enabled:
                try:
                    if now - self.last_heartbeat > .5 and not self.needs_rearm:
                        if self.pause('画面处理间断：已松键，等待下一帧自动继续'):
                            self.enabled=True
                            self.needs_rearm=True
                except Exception as exc:
                    self.pause('系统输出异常：' + str(exc))
            elif self.owned:
                self.pause(self.reason)

    def heartbeat(self):
        with self.lock:
            self.check()  # Check old timestamp before refreshing it.
            self.last_heartbeat = self.clock()
            return self.needs_rearm

    def rearm(self,cursor):
        """UI resets gesture state before resuming after a stalled frame loop."""
        with self.lock:
            if self.enabled and self.needs_rearm:
                self.last_cursor=tuple(cursor);self.fraction=(0.,0.)
                self.needs_rearm=False
                self.reason='真实鼠标已启用'

    def set_sensitivity(self,value):
        value=float(value)
        if not math.isfinite(value) or not .6<=value<=1.6:
            raise ValueError('Pointer sensitivity must be 0.6..1.6')
        with self.lock:self.sensitivity=value

    def consume(self, events):
        with self.lock:
            self.check()
            if not self.enabled or self.needs_rearm:
                return
            try:
                for event in events:
                    kind = event['kind']
                    name = event.get('button', 'left')
                    if name not in ('left', 'right'):
                        raise ValueError('Unknown mouse button')
                    if kind == 'move':
                        cursor = tuple(event['cursor'])
                        if len(cursor) != 2 or not all(math.isfinite(v) for v in cursor):
                            raise ValueError('Invalid pointer')
                        if 'left' in self.owned and not self.left_drag_unlocked:
                            # The engine already distinguishes click/drag by travel.
                            # Suppress click jitter, including the unlock frame;
                            # rebase continuously so no withheld displacement is replayed.
                            self.left_drag_unlocked = bool(event.get('dragging'))
                            self.last_cursor = cursor
                            self.fraction = (0., 0.)
                            continue
                        if self.last_cursor is not None:
                            x, y = self.backend.position()
                            dx=cursor[0]-self.last_cursor[0];dy=cursor[1]-self.last_cursor[1]
                            self.last_gain=gains(dx,dy,event.get('motion_dt'),self.backend.width,self.backend.height,
                                self.sensitivity,pressed=bool(self.owned),dragging=bool(event.get('dragging')))
                            x += dx * 600 * self.last_gain[0] + self.fraction[0]
                            y += dy * 400 * self.last_gain[1] + self.fraction[1]
                            rx=max(0, min(self.backend.width-1, round(x)))
                            ry=max(0, min(self.backend.height-1, round(y)))
                            self.fraction=(x-round(x) if rx==round(x) else 0.,
                                           y-round(y) if ry==round(y) else 0.)
                            self.backend.move(rx, ry)
                        self.last_cursor = cursor
                    elif kind == 'down' and name not in self.owned:
                        if self.owned:
                            raise ValueError('Refusing simultaneous left/right hold')
                        if name == 'left':
                            self.left_drag_unlocked = False
                            self.fraction = (0., 0.)
                        self.owned.add(name)  # Own before SendInput: partial failure needs release.
                        self.backend.button(name, True)
                    elif kind in ('up', 'cancel') and name in self.owned:
                        self.backend.button(name, False)
                        self.owned.remove(name)
                        if name == 'left':
                            self.left_drag_unlocked = False
                            self.fraction = (0., 0.)
                    elif kind == 'scroll' and not self.owned:
                        delta = float(event['delta'])
                        if not math.isfinite(delta):raise ValueError('Invalid scroll delta')
                        # Negative wheel delta scrolls down: modest 25% boost.
                        # Keep fractional units, not whole 120-unit notches.
                        self.scroll += delta * (1.25 if delta < 0 else 1.)
                        units = math.trunc(self.scroll)
                        if units:
                            self.backend.wheel_delta(units)
                            self.scroll -= units
                    elif kind == 'zoom' and not self.owned:
                        factor = float(event.get('requested_factor', event['factor']))
                        if not math.isfinite(factor) or factor <= 0:
                            raise ValueError('Invalid zoom factor')
                        self.zoom += math.log(factor) / math.log(1.1)
                        steps = max(-4, min(4, math.trunc(self.zoom)))
                        if steps:
                            self.backend.zoom(steps)
                            self.zoom -= steps
                    elif kind in ('zoom_start', 'zoom_end', 'zoom_clutch_end'):
                        self.zoom = 0.
                    # click/double are diagnostics only. Never send a second click.
            except Exception as exc:
                self.pause('系统输出异常：' + str(exc))

    def _watch(self):
        while not self.stop.wait(.05):
            self.check()

    def close(self):
        self.stop.set()
        self.pause('已退出并释放')
        if self.thread:
            self.thread.join(timeout=1.)
