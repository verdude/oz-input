"""Desktop input for Python programs."""

import sys

__all__ = ["click_at"]


def click_at(x: int, y: int) -> None:
    """Move the pointer to (x, y) in desktop coordinates and left-click once."""
    if type(x) is not int or type(y) is not int:
        raise TypeError("x and y must be integers")
    if sys.platform != "darwin":
        raise NotImplementedError("oz-input requires macOS")

    from . import _macos

    _macos.click_at(x, y)
