"""Windows native I/O. Instantiation does not inject input; never imported by previews."""
import ctypes as ct
from ctypes import wintypes as wt
import sys


class MouseInput(ct.Structure):
    _fields_ = [('dx', wt.LONG), ('dy', wt.LONG), ('mouseData', wt.DWORD),
                ('dwFlags', wt.DWORD), ('time', wt.DWORD), ('extra', ct.c_size_t)]


class KeyInput(ct.Structure):
    _fields_ = [('vk', wt.WORD), ('scan', wt.WORD), ('flags', wt.DWORD),
                ('time', wt.DWORD), ('extra', ct.c_size_t)]


class HardwareInput(ct.Structure):
    _fields_ = [('msg', wt.DWORD), ('low', wt.WORD), ('high', wt.WORD)]


class Payload(ct.Union):
    _fields_ = [('mouse', MouseInput), ('key', KeyInput), ('hardware', HardwareInput)]


class Input(ct.Structure):
    _fields_ = [('type', wt.DWORD), ('payload', Payload)]


def mouse_event(flags, data=0):
    value = Input()
    value.payload.mouse = MouseInput(0, 0, data & 0xffffffff, flags, 0, 0)
    return value


def key_event(vk, up=False):
    value = Input()
    value.type = 1
    value.payload.key = KeyInput(vk, 0, 2 if up else 0, 0, 0)
    return value


class WindowsMouse:
    def __init__(self):
        if sys.platform != 'win32':
            raise RuntimeError('Real mouse control supports Windows only')
        self.api = ct.WinDLL('user32', use_last_error=True)
        self.api.SetProcessDPIAware()
        self.api.SendInput.argtypes = (wt.UINT, ct.POINTER(Input), ct.c_int)
        self.api.SendInput.restype = wt.UINT
        self.api.GetCursorPos.argtypes = (ct.POINTER(wt.POINT),)
        self.api.GetCursorPos.restype = wt.BOOL
        self.api.SetCursorPos.argtypes = (ct.c_int, ct.c_int)
        self.api.SetCursorPos.restype = wt.BOOL
        self.api.GetAsyncKeyState.argtypes = (ct.c_int,)
        self.api.GetAsyncKeyState.restype = ct.c_short
        self.width, self.height = self.api.GetSystemMetrics(0), self.api.GetSystemMetrics(1)
        if min(self.width, self.height) < 2:
            raise RuntimeError('Primary display is unavailable')
        self.ctrl_owned = False
        self.button_owned = None

    def position(self):
        point = wt.POINT()
        if not self.api.GetCursorPos(ct.byref(point)):
            raise ct.WinError(ct.get_last_error())
        return point.x, point.y

    def pressed(self, vk):
        return bool(self.api.GetAsyncKeyState(vk) & 0x8000)

    def emergency(self):
        x, y = self.position()
        return self.pressed(0x1b) or (x <= 3 and y <= 3)

    def manual_input(self):
        # Do not convert a click into Ctrl+click, or interfere with physical dragging.
        return any(self.pressed(k) for k in (0x10, 0x11, 0x12, 0x5b, 0x5c, 1, 2, 4))

    def move(self, x, y):
        if not self.api.SetCursorPos(int(x), int(y)):
            raise ct.WinError(ct.get_last_error())

    def _send(self, *events):
        buffer = (Input*len(events))(*events)
        sent = self.api.SendInput(len(events), buffer, ct.sizeof(Input))
        if sent != len(events):
            raise RuntimeError(f'SendInput accepted {sent}/{len(events)} events; control paused (possibly protected/elevated app)')

    def click(self, name):
        down, up = (8, 16) if name == 'right' else (2, 4)
        repeats = 2 if name == 'double' else 1
        self.button_owned = up
        try:
            self._send(*[mouse_event(flag) for _ in range(repeats) for flag in (down, up)])
            self.button_owned = None
        finally:
            self.release()

    def wheel(self, steps):
        self._send(mouse_event(0x0800, int(steps)*120))

    def zoom(self, steps):
        # One short Ctrl/wheel/up batch, with recovery if insertion partially fails.
        self.ctrl_owned = True
        try:
            self._send(key_event(0x11), mouse_event(0x0800, int(steps)*120), key_event(0x11, True))
            self.ctrl_owned = False
        finally:
            self.release()

    def release(self):
        if self.ctrl_owned:
            self._send(key_event(0x11, True))
            self.ctrl_owned = False
        if self.button_owned is not None:
            self._send(mouse_event(self.button_owned))
            self.button_owned = None


