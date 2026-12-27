"""A snapshot of one native window in desktop coordinates."""

from dataclasses import dataclass, field
from typing import Tuple


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    def contains(self, x: int, y: int) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


@dataclass(frozen=True)
class Window:
    pid: int
    id: int
    bounds: Rect
    focused: bool
    _covers: Tuple[Rect, ...] = field(default=(), repr=False)

    def check(self, *point: int) -> None:
        """Reject an unfocused window, or a point outside or covered by another window."""
        if not self.focused:
            raise RuntimeError("Window is not focused")
        if point:
            x, y = point
            if not self.bounds.contains(x, y):
                raise ValueError("Point is outside the window")
            if any(rect.contains(x, y) for rect in self._covers):
                raise RuntimeError("Point may be covered by another window")


def unique(windows: list) -> dict:
    if len(windows) != 1:
        raise RuntimeError("Expected one visible window for this process")
    return windows[0]
