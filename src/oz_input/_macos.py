"""Core Graphics event posting. Loaded on the first macOS input request."""

import ctypes as ct
import plistlib
from contextlib import ExitStack
from typing import Optional

from ._window import Rect, Window, unique

_HID_TAP = 0
_LEFT_BUTTON = 0
_LEFT_DOWN = 1
_LEFT_UP = 2
_MOUSE_MOVED = 5
_KEY_CODES = {"\n": 36, "\t": 48}


class _Point(ct.Structure):
    _fields_ = [("x", ct.c_double), ("y", ct.c_double)]


_cg = ct.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
_cf = ct.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
_cg.CGPreflightPostEventAccess.argtypes = []
_cg.CGPreflightPostEventAccess.restype = ct.c_bool
_cg.CGEventCreateMouseEvent.argtypes = [ct.c_void_p, ct.c_uint32, _Point, ct.c_uint32]
_cg.CGEventCreateMouseEvent.restype = ct.c_void_p
_cg.CGEventCreateKeyboardEvent.argtypes = [ct.c_void_p, ct.c_uint16, ct.c_bool]
_cg.CGEventCreateKeyboardEvent.restype = ct.c_void_p
_cg.CGEventKeyboardSetUnicodeString.argtypes = [
    ct.c_void_p, ct.c_ulong, ct.POINTER(ct.c_uint16)
]
_cg.CGEventKeyboardSetUnicodeString.restype = None
_cg.CGEventPost.argtypes = [ct.c_uint32, ct.c_void_p]
_cg.CGEventPost.restype = None
_cf.CFRelease.argtypes = [ct.c_void_p]
_cf.CFRelease.restype = None


def _check_access() -> None:
    if not _cg.CGPreflightPostEventAccess():
        raise PermissionError(
            "Allow the app running Python in System Settings > "
            "Privacy & Security > Accessibility, then restart it."
        )


def _owned(stack: ExitStack, ref: Optional[int]) -> int:
    if not ref:
        raise RuntimeError("Core Graphics or Accessibility object unavailable")
    stack.callback(_cf.CFRelease, ref)
    return ref


def _press(down: int, up: int) -> None:
    try:
        _cg.CGEventPost(_HID_TAP, down)
    finally:
        _cg.CGEventPost(_HID_TAP, up)


def move_to(x: int, y: int) -> None:
    _check_access()
    with ExitStack() as events:
        move = _owned(events, _cg.CGEventCreateMouseEvent(None, _MOUSE_MOVED, _Point(x, y), _LEFT_BUTTON))
        _cg.CGEventPost(_HID_TAP, move)


def click_at(x: int, y: int) -> None:
    _check_access()
    point = _Point(x, y)

    def mouse(kind: int) -> Optional[int]:
        return _cg.CGEventCreateMouseEvent(None, kind, point, _LEFT_BUTTON)

    # Allocate the release event before pressing, even if memory is scarce.
    with ExitStack() as events:
        move = _owned(events, mouse(_MOUSE_MOVED))
        down = _owned(events, mouse(_LEFT_DOWN))
        up = _owned(events, mouse(_LEFT_UP))
        _cg.CGEventPost(_HID_TAP, move)
        _press(down, up)


def type_sequence(text: str) -> None:
    _check_access()
    for char in text:
        code = _KEY_CODES.get(char, 0)
        with ExitStack() as events:
            down = _owned(events, _cg.CGEventCreateKeyboardEvent(None, code, True))
            up = _owned(events, _cg.CGEventCreateKeyboardEvent(None, code, False))
            if char not in _KEY_CODES:
                # Core Graphics counts UTF-16 code units, including both halves of a pair.
                data = char.encode("utf-16-le")
                units = (ct.c_uint16 * (len(data) // 2)).from_buffer_copy(data)
                for event in (down, up):
                    _cg.CGEventKeyboardSetUnicodeString(event, len(units), units)
            _press(down, up)


# Query native IDs and bounds without reading window titles or taking a screenshot.
_ax = ct.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
_cg.CGWindowListCopyWindowInfo.argtypes = [ct.c_uint32, ct.c_uint32]
_cg.CGWindowListCopyWindowInfo.restype = ct.c_void_p
_cf.CFPropertyListCreateData.argtypes = [
    ct.c_void_p, ct.c_void_p, ct.c_long, ct.c_ulong, ct.c_void_p
]
_cf.CFPropertyListCreateData.restype = ct.c_void_p
_cf.CFDataGetBytePtr.argtypes = [ct.c_void_p]
_cf.CFDataGetBytePtr.restype = ct.c_void_p
_cf.CFDataGetLength.argtypes = [ct.c_void_p]
_cf.CFDataGetLength.restype = ct.c_long
_cf.CFStringCreateWithCString.argtypes = [ct.c_void_p, ct.c_char_p, ct.c_uint32]
_cf.CFStringCreateWithCString.restype = ct.c_void_p
_cf.CFBooleanGetValue.argtypes = [ct.c_void_p]
_cf.CFBooleanGetValue.restype = ct.c_bool
_ax.AXUIElementCreateApplication.argtypes = [ct.c_int]
_ax.AXUIElementCreateApplication.restype = ct.c_void_p
_ax.AXUIElementCopyAttributeValue.argtypes = [ct.c_void_p, ct.c_void_p, ct.POINTER(ct.c_void_p)]
_ax.AXUIElementSetAttributeValue.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_void_p]
_ax.AXUIElementSetMessagingTimeout.argtypes = [ct.c_void_p, ct.c_float]


def _windows() -> list:
    with ExitStack() as refs:
        # On-screen only, excluding desktop elements, front to back.
        windows = _owned(refs, _cg.CGWindowListCopyWindowInfo(1 | 16, 0))
        data = _owned(refs, _cf.CFPropertyListCreateData(None, windows, 200, 0, None))
        return plistlib.loads(ct.string_at(_cf.CFDataGetBytePtr(data), _cf.CFDataGetLength(data)))


def _frontmost(pid: int, activate: bool = False) -> bool:
    _check_access()
    with ExitStack() as refs:
        app = _owned(refs, _ax.AXUIElementCreateApplication(pid))
        _ax.AXUIElementSetMessagingTimeout(app, 0.2)
        key = _owned(refs, _cf.CFStringCreateWithCString(None, b"AXFrontmost", 0x08000100))
        if activate:
            value = ct.c_void_p.in_dll(_cf, "kCFBooleanTrue")
            if _ax.AXUIElementSetAttributeValue(app, key, value):
                raise RuntimeError("macOS refused the activation request")
            return True
        value = ct.c_void_p()
        if _ax.AXUIElementCopyAttributeValue(app, key, ct.byref(value)):
            raise RuntimeError("Cannot verify macOS application focus")
        return _cf.CFBooleanGetValue(_owned(refs, value.value))


def _bounds(info: dict) -> Rect:
    rect = info["kCGWindowBounds"]
    return Rect(round(rect["X"]), round(rect["Y"]), round(rect["Width"]), round(rect["Height"]))


def window_for_pid(pid: int) -> Window:
    windows = [w for w in _windows() if w["kCGWindowAlpha"] > 0]
    target = unique([w for w in windows if w["kCGWindowOwnerPID"] == pid and w["kCGWindowLayer"] == 0])
    covers = tuple(_bounds(w) for w in windows[:windows.index(target)])
    return Window(pid, target["kCGWindowNumber"], _bounds(target), _frontmost(pid), covers)


def focus_window(window: Window) -> None:
    _frontmost(window.pid, activate=True)
