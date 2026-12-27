"""Desktop input for Python programs."""

import os
import sys
from enum import Enum
from types import ModuleType
from typing import Optional

from ._window import Rect, Window

__all__ = [
    "Modifier", "Rect", "Window", "window_for_pid", "focus_window", "bring_window_to_front",
    "move_to", "click_at", "type_sequence",
]


class Modifier(Enum):
    """Click modifiers. ALT is Option on macOS and META is Command or Super."""

    SHIFT = "shift"
    ALT = "alt"
    META = "meta"
    CTRL = "ctrl"


def _backend() -> ModuleType:
    if sys.platform == "darwin":
        from . import _macos

        return _macos
    if sys.platform == "linux":
        if not os.environ.get("SWAYSOCK"):
            raise RuntimeError("Run inside a Sway session with SWAYSOCK set")
        from . import _sway

        return _sway
    raise NotImplementedError("oz-input requires macOS or Linux with Sway")


def _check_pid(pid: int) -> None:
    if type(pid) is not int or not 0 < pid < 2**31:
        raise ValueError("Expected a positive process ID")


def window_for_pid(pid: int) -> Window:
    """Resolve exactly one visible native window. IDs only last for its lifetime."""
    _check_pid(pid)
    return _backend().window_for_pid(pid)


def _refresh(window: Window) -> Window:
    current = window_for_pid(window.pid)
    if (current.id, current.bounds) != (window.id, window.bounds):
        raise RuntimeError("Window moved, resized or was replaced")
    return current


def focus_window(window: Window) -> None:
    """Request foreground focus. Check a fresh snapshot before sending input."""
    current = _refresh(window)
    if not current.focused:
        _backend().focus_window(current)


def bring_window_to_front(pid: int) -> Window:
    """Raise a process's sole window and return a fresh, focused snapshot."""
    _check_pid(pid)
    return _backend().bring_window_to_front(pid)


def move_to(x: int, y: int, *, window: Optional[Window] = None) -> None:
    """Move without pressing any buttons."""
    if type(x) is not int or type(y) is not int:
        raise TypeError("x and y must be integers")
    if window is not None:
        _refresh(window).check(x, y)
    _backend().move_to(x, y)


def click_at(
    x: int, y: int, modifiers: tuple[Modifier, ...] = (), *, window: Optional[Window] = None
) -> None:
    """Left-click at desktop coordinates (x, y) with the given modifiers held."""
    if type(x) is not int or type(y) is not int:
        raise TypeError("x and y must be integers")
    if not isinstance(modifiers, tuple) or not all(isinstance(m, Modifier) for m in modifiers):
        raise TypeError("modifiers must be a tuple of Modifier members")
    if window is not None:
        _refresh(window).check(x, y)
    _backend().click_at(x, y, tuple(dict.fromkeys(modifiers)))


def type_sequence(text: str, *, window: Optional[Window] = None) -> None:
    """Type Unicode text into the focused app. Newlines and tabs send Return and Tab."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if not text:
        return
    if "\x00" in text:
        raise ValueError("text cannot contain NUL")
    # Reject lone surrogates before dispatching any part of the sequence.
    text.encode("utf-8")
    if window is not None:
        _refresh(window).check()
    _backend().type_sequence(text.replace("\r\n", "\n").replace("\r", "\n"))
