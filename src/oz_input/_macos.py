"""Core Graphics event posting. Loaded on the first macOS input request."""

import ctypes as ct
from contextlib import ExitStack
from typing import Optional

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


def _event(stack: ExitStack, ref: Optional[int]) -> int:
    if not ref:
        raise RuntimeError("Core Graphics could not create an input event")
    stack.callback(_cf.CFRelease, ref)
    return ref


def _press(down: int, up: int) -> None:
    try:
        _cg.CGEventPost(_HID_TAP, down)
    finally:
        _cg.CGEventPost(_HID_TAP, up)


def click_at(x: int, y: int) -> None:
    _check_access()
    point = _Point(x, y)

    def mouse(kind: int) -> Optional[int]:
        return _cg.CGEventCreateMouseEvent(None, kind, point, _LEFT_BUTTON)

    # Allocate the release event before pressing, even if memory is scarce.
    with ExitStack() as events:
        move = _event(events, mouse(_MOUSE_MOVED))
        down = _event(events, mouse(_LEFT_DOWN))
        up = _event(events, mouse(_LEFT_UP))
        _cg.CGEventPost(_HID_TAP, move)
        _press(down, up)


def type_sequence(text: str) -> None:
    _check_access()
    for char in text:
        code = _KEY_CODES.get(char, 0)
        with ExitStack() as events:
            down = _event(events, _cg.CGEventCreateKeyboardEvent(None, code, True))
            up = _event(events, _cg.CGEventCreateKeyboardEvent(None, code, False))
            if char not in _KEY_CODES:
                # Core Graphics counts UTF-16 code units, including both halves of a pair.
                data = char.encode("utf-16-le")
                units = (ct.c_uint16 * (len(data) // 2)).from_buffer_copy(data)
                for event in (down, up):
                    _cg.CGEventKeyboardSetUnicodeString(event, len(units), units)
            _press(down, up)
