"""Core Graphics event posting. Loaded on the first macOS input request."""

import ctypes as ct
import plistlib
import time
from contextlib import ExitStack
from typing import Optional

from . import Modifier
from ._window import Rect, Window, unique

_HID_TAP = 0
_LEFT_BUTTON = 0
_LEFT_DOWN = 1
_LEFT_UP = 2
_MOUSE_MOVED = 5
_KEY_CODES = {"\n": 36, "\t": 48}
_MODIFIER_FLAGS = {
    Modifier.SHIFT: 1 << 17,
    Modifier.CTRL: 1 << 18,
    Modifier.ALT: 1 << 19,   # Option
    Modifier.META: 1 << 20,  # Command
}


class _Point(ct.Structure):
    _fields_ = [("x", ct.c_double), ("y", ct.c_double)]


_cg = ct.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
_cf = ct.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
_cg.CGPreflightPostEventAccess.argtypes = []
_cg.CGPreflightPostEventAccess.restype = ct.c_bool
_cg.CGEventCreateMouseEvent.argtypes = [ct.c_void_p, ct.c_uint32, _Point, ct.c_uint32]
_cg.CGEventCreateMouseEvent.restype = ct.c_void_p
_cg.CGEventSetFlags.argtypes = [ct.c_void_p, ct.c_uint64]
_cg.CGEventSetFlags.restype = None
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


def _check_access(*, for_ax: bool = False) -> None:
    allowed = _ax.AXIsProcessTrusted() if for_ax else _cg.CGPreflightPostEventAccess()
    if not allowed:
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


def click_at(x: int, y: int, modifiers: tuple[Modifier, ...] = ()) -> None:
    _check_access()
    point = _Point(x, y)

    def mouse(kind: int) -> Optional[int]:
        return _cg.CGEventCreateMouseEvent(None, kind, point, _LEFT_BUTTON)

    # Allocate the release event before pressing, even if memory is scarce.
    with ExitStack() as events:
        move = _owned(events, mouse(_MOUSE_MOVED))
        down = _owned(events, mouse(_LEFT_DOWN))
        up = _owned(events, mouse(_LEFT_UP))
        if modifiers:
            # Keep the modifiers local to these events, including the release.
            flags = 0
            for modifier in modifiers:
                flags |= _MODIFIER_FLAGS[modifier]
            for event in (move, down, up):
                _cg.CGEventSetFlags(event, flags)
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
_cf.CFArrayGetCount.argtypes = [ct.c_void_p]
_cf.CFArrayGetCount.restype = ct.c_long
_cf.CFArrayGetValueAtIndex.argtypes = [ct.c_void_p, ct.c_long]
_cf.CFArrayGetValueAtIndex.restype = ct.c_void_p
_cf.CFEqual.argtypes = [ct.c_void_p, ct.c_void_p]
_cf.CFEqual.restype = ct.c_bool
_ax.AXIsProcessTrusted.argtypes = []
_ax.AXIsProcessTrusted.restype = ct.c_bool
_ax.AXUIElementCreateApplication.argtypes = [ct.c_int]
_ax.AXUIElementCreateApplication.restype = ct.c_void_p
_ax.AXUIElementCopyAttributeValue.argtypes = [ct.c_void_p, ct.c_void_p, ct.POINTER(ct.c_void_p)]
_ax.AXUIElementSetAttributeValue.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_void_p]
_ax.AXUIElementPerformAction.argtypes = [ct.c_void_p, ct.c_void_p]
_ax.AXUIElementSetMessagingTimeout.argtypes = [ct.c_void_p, ct.c_float]


def _windows(*, include_offscreen: bool = False) -> list:
    with ExitStack() as refs:
        # Exclude desktop elements. Only activation needs offscreen windows.
        options = 16 if include_offscreen else 1 | 16
        windows = _owned(refs, _cg.CGWindowListCopyWindowInfo(options, 0))
        data = _owned(refs, _cf.CFPropertyListCreateData(None, windows, 200, 0, None))
        return plistlib.loads(ct.string_at(_cf.CFDataGetBytePtr(data), _cf.CFDataGetLength(data)))


def _application(refs: ExitStack, pid: int) -> int:
    app = _owned(refs, _ax.AXUIElementCreateApplication(pid))
    _ax.AXUIElementSetMessagingTimeout(app, 0.2)
    return app


def _key(refs: ExitStack, name: bytes) -> int:
    return _owned(refs, _cf.CFStringCreateWithCString(None, name, 0x08000100))


def _attribute(
    refs: ExitStack, element: int, name: bytes, *, optional: bool = False
) -> Optional[int]:
    value = ct.c_void_p()
    error = _ax.AXUIElementCopyAttributeValue(element, _key(refs, name), ct.byref(value))
    if optional and error in (-25205, -25212):  # Unsupported attribute or no value.
        return None
    if error:
        raise RuntimeError(f"Cannot read macOS {name.decode()} (AX error {error})")
    return _owned(refs, value.value)


def _set_flag(refs: ExitStack, element: int, name: bytes, enabled: bool) -> None:
    value = ct.c_void_p.in_dll(_cf, "kCFBooleanTrue" if enabled else "kCFBooleanFalse")
    error = _ax.AXUIElementSetAttributeValue(element, _key(refs, name), value)
    if error:
        raise RuntimeError(f"Cannot set macOS {name.decode()} (AX error {error})")


def _frontmost(pid: int, activate: bool = False) -> bool:
    _check_access(for_ax=True)
    with ExitStack() as refs:
        app = _application(refs, pid)
        if activate:
            _set_flag(refs, app, b"AXFrontmost", True)
            return True
        return _cf.CFBooleanGetValue(_attribute(refs, app, b"AXFrontmost"))


def _bounds(info: dict) -> Rect:
    rect = info["kCGWindowBounds"]
    return Rect(round(rect["X"]), round(rect["Y"]), round(rect["Width"]), round(rect["Height"]))


def _matches(pid: int, windows: list) -> list:
    return [w for w in windows if w["kCGWindowOwnerPID"] == pid
            and w["kCGWindowLayer"] == 0 and w["kCGWindowAlpha"] > 0]


def _snapshot(pid: int, windows: list, target: dict) -> Window:
    covers = tuple(_bounds(w) for w in windows[:windows.index(target)] if w["kCGWindowAlpha"] > 0)
    return Window(pid, target["kCGWindowNumber"], _bounds(target), _frontmost(pid), covers)


def window_for_pid(pid: int) -> Window:
    windows = _windows()
    return _snapshot(pid, windows, unique(_matches(pid, windows)))


def focus_window(window: Window) -> None:
    _frontmost(window.pid, activate=True)


def _restore(refs: ExitStack, element: int, attribute: bytes) -> None:
    flag = _attribute(refs, element, attribute, optional=True)
    if flag and _cf.CFBooleanGetValue(flag):
        _set_flag(refs, element, attribute, False)


def _ax_window(refs: ExitStack, app: int) -> Optional[int]:
    windows = _attribute(refs, app, b"AXWindows")
    count = _cf.CFArrayGetCount(windows)
    if not count:
        return None  # The app may only expose the window after switching Spaces.
    if count != 1:
        raise RuntimeError("Expected one macOS Accessibility window for this process")
    # Borrowed from the array, which stays alive until refs closes.
    window = _cf.CFArrayGetValueAtIndex(windows, 0)
    _ax.AXUIElementSetMessagingTimeout(window, 0.2)
    return window


def _focused_snapshot(pid: int, target_id: int, app: int, window: int) -> Optional[Window]:
    with ExitStack() as refs:
        focused = _attribute(refs, app, b"AXFocusedWindow", optional=True)
        if not focused or not _cf.CFEqual(focused, window):
            return None

    windows = _windows()
    visible = _matches(pid, windows)
    if not visible:
        return None
    target = unique(visible)
    if target["kCGWindowNumber"] != target_id:
        raise RuntimeError("The requested macOS window was replaced")
    current = _snapshot(pid, windows, target)
    return current if current.focused else None


def bring_window_to_front(pid: int) -> Window:
    _check_access(for_ax=True)
    matches = _matches(pid, _windows(include_offscreen=True))
    if len(matches) != 1:
        raise RuntimeError(f"Expected one macOS window for PID {pid}, found {len(matches)}")
    target_id = matches[0]["kCGWindowNumber"]

    with ExitStack() as refs:
        app = _application(refs, pid)
        window = _ax_window(refs, app)
        _restore(refs, app, b"AXHidden")
        _set_flag(refs, app, b"AXFrontmost", True)

        # Activation, restoring from the Dock and changing Spaces are asynchronous.
        deadline = time.monotonic() + 2
        while window is None and time.monotonic() < deadline:
            time.sleep(0.05)
            window = _ax_window(refs, app)
        if window is None:
            raise RuntimeError("macOS did not expose the requested window")
        _restore(refs, window, b"AXMinimized")
        error = _ax.AXUIElementPerformAction(window, _key(refs, b"AXRaise"))
        if error:
            raise RuntimeError(f"macOS refused to raise the window (AX error {error})")

        while True:
            current = _focused_snapshot(pid, target_id, app, window)
            if current is not None:
                return current
            if time.monotonic() >= deadline:
                raise RuntimeError("macOS did not focus the requested window")
            time.sleep(0.05)
