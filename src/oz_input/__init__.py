"""Desktop input for Python programs."""

import os
import sys
from types import ModuleType

__all__ = ["click_at", "type_sequence"]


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


def click_at(x: int, y: int) -> None:
    """Move the pointer to (x, y) in desktop coordinates and left-click once."""
    if type(x) is not int or type(y) is not int:
        raise TypeError("x and y must be integers")
    _backend().click_at(x, y)


def type_sequence(text: str) -> None:
    """Type Unicode text into the focused app. Newlines and tabs send Return and Tab."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if not text:
        return
    if "\x00" in text:
        raise ValueError("text cannot contain NUL")
    # Reject lone surrogates before dispatching any part of the sequence.
    text.encode("utf-8")
    _backend().type_sequence(text.replace("\r\n", "\n").replace("\r", "\n"))
