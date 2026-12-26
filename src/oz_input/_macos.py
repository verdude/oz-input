"""Core Graphics event posting. Loaded on the first macOS input request."""

import ctypes as ct
from contextlib import contextmanager
from typing import Iterator, Optional

_HID_TAP = 0
_LEFT_BUTTON = 0
_LEFT_DOWN = 1
_LEFT_UP = 2
_MOUSE_MOVED = 5


class _Point(ct.Structure):
    _fields_ = [("x", ct.c_double), ("y", ct.c_double)]


_cg = ct.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
_cf = ct.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
_cg.CGPreflightPostEventAccess.argtypes = []
_cg.CGPreflightPostEventAccess.restype = ct.c_bool
_cg.CGEventCreateMouseEvent.argtypes = [ct.c_void_p, ct.c_uint32, _Point, ct.c_uint32]
_cg.CGEventCreateMouseEvent.restype = ct.c_void_p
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


@contextmanager
def _event(ref: Optional[int]) -> Iterator[int]:
    if not ref:
        raise RuntimeError("Core Graphics could not create an input event")
    try:
        yield ref
    finally:
        _cf.CFRelease(ref)


def click_at(x: int, y: int) -> None:
    _check_access()
    point = _Point(x, y)

    def mouse(kind: int) -> Optional[int]:
        return _cg.CGEventCreateMouseEvent(None, kind, point, _LEFT_BUTTON)

    # Allocate the release event before pressing, even if memory is scarce.
    with _event(mouse(_MOUSE_MOVED)) as move, _event(mouse(_LEFT_DOWN)) as down, \
            _event(mouse(_LEFT_UP)) as up:
        _cg.CGEventPost(_HID_TAP, move)
        try:
            _cg.CGEventPost(_HID_TAP, down)
        finally:
            _cg.CGEventPost(_HID_TAP, up)
