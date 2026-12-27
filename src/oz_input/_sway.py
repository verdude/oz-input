"""Input through Sway IPC and the Wayland virtual keyboard protocol."""

import fcntl
import json
import os
import subprocess
import termios
import time
from typing import Optional

from . import Modifier
from ._window import Rect, Window, unique

# wtype needs both an XKB keysym for key listeners and a modifier for mouse events.
_MODIFIERS = {
    Modifier.SHIFT: ("Shift_L", "shift"),
    Modifier.CTRL: ("Control_L", "ctrl"),
    Modifier.ALT: ("Alt_L", "alt"),
    Modifier.META: ("Super_L", "logo"),
}


def _run(tool: str, *args: str, data: Optional[bytes] = None) -> bytes:
    try:
        result = subprocess.run([tool, *args], input=data, capture_output=True, check=True)
    except FileNotFoundError as exc:
        raise RuntimeError(f"Install {tool} and ensure it is on PATH") from exc
    except subprocess.CalledProcessError as exc:
        # swaymsg reports command failures on stdout and connection errors on stderr.
        detail = (exc.stderr or exc.stdout or b"").decode("utf-8", "replace").strip()
        raise RuntimeError(f"{tool} failed (exit {exc.returncode}) {detail}".rstrip()) from exc
    return result.stdout


def _tree() -> dict:
    return json.loads(_run("swaymsg", "-r", "-t", "get_tree"))


def _views(node: dict, floating: bool = False):
    if node.get("pid"):
        yield node, floating
    for child in node.get("nodes", []):
        yield from _views(child, floating)
    for child in node.get("floating_nodes", []):
        yield from _views(child, True)


def window_for_pid(pid: int) -> Window:
    views = [(node, floating) for node, floating in _views(_tree()) if node.get("visible")]
    target = unique([node for node, _ in views if node["pid"] == pid])
    outer, inner = target["rect"], target["window_rect"]
    bounds = Rect(outer["x"] + inner["x"], outer["y"] + inner["y"],
                  inner["width"], inner["height"])
    # Tiled views cannot cover a focused floater. The tree doesn't expose
    # reliable stacking order for overlapping floating views.
    covers = tuple(Rect(**node["rect"]) for node, floating in views
                   if floating and node is not target)
    return Window(pid, target["id"], bounds, target["focused"], covers)


def _focus_container(con_id: int) -> None:
    _run("swaymsg", f"[con_id={con_id:d}] focus")


def focus_window(window: Window) -> None:
    _focus_container(window.id)


def bring_window_to_front(pid: int) -> Window:
    matches = [node["id"] for node, _ in _views(_tree()) if node["pid"] == pid]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one Sway window for PID {pid}, found {len(matches)}")

    # Sway switches workspaces and raises floating windows when focusing by ID.
    _focus_container(matches[0])
    current = window_for_pid(pid)
    if current.id != matches[0] or not current.focused:
        raise RuntimeError("Sway did not focus the requested window")
    return current


def click_at(x: int, y: int, modifiers: tuple[Modifier, ...] = ()) -> None:
    if modifiers and not os.environ.get("WAYLAND_DISPLAY"):
        raise RuntimeError("Clicking with modifiers requires WAYLAND_DISPLAY in the Sway session")
    command = _cursor_set(x, y) + "; seat - cursor press button1; seat - cursor release button1"
    if modifiers:
        _modified_click(command, modifiers)
    else:
        _run("swaymsg", command)


def move_to(x: int, y: int) -> None:
    _run("swaymsg", _cursor_set(x, y))


def _cursor_set(x: int, y: int) -> str:
    outputs = json.loads(_run("swaymsg", "-r", "-t", "get_outputs"))
    rects = [output["rect"] for output in outputs if output["active"]]
    if not any(
        r["x"] <= x < r["x"] + r["width"] and r["y"] <= y < r["y"] + r["height"]
        for r in rects
    ):
        raise ValueError(f"({x}, {y}) is outside the active Sway outputs")

    # 'cursor set' measures from the layout's top left. Target the pixel
    # center to avoid zero-axis special cases and rounding at display edges.
    left = min(r["x"] for r in rects)
    top = min(r["y"] for r in rects)
    return f"seat - cursor set {x - left}.5 {y - top}.5"


def _modifiers_ready(keyboard: subprocess.Popen) -> bool:
    # wtype processes '-' only after syncing every preceding -M with Wayland.
    # It ignores NUL. Wait for it to consume that byte, then keep stdin open
    # so it cannot reach the -m releases until swaymsg finishes the click.
    assert keyboard.stdin is not None
    try:
        keyboard.stdin.write(b"\0")
    except BrokenPipeError:
        return False
    deadline = time.monotonic() + 2
    empty = bytes(4)  # FIONREAD returns the unread byte count as a C int.
    while fcntl.ioctl(keyboard.stdin, termios.FIONREAD, empty) != empty:
        if keyboard.poll() is not None:
            return False
        if time.monotonic() >= deadline:
            raise RuntimeError("Timed out waiting for wtype to hold modifiers")
        time.sleep(0.001)
    return keyboard.poll() is None


def _modified_click(command: str, modifiers: tuple[Modifier, ...]) -> None:
    keys = [_MODIFIERS[m] for m in modifiers]
    args = ["wtype"]
    for key, name in keys:
        args.extend(("-P", key, "-M", name))
    # Give applications that poll keyboard state time to observe the held
    # keys before and after the click. Stdin still gates the actual release.
    args.extend(("-s", "50", "-", "-s", "50"))
    for key, name in reversed(keys):
        args.extend(("-p", key, "-m", name))
    try:
        keyboard = subprocess.Popen(
            args, stdin=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("Install wtype and ensure it is on PATH") from exc

    with keyboard:
        try:
            ready = _modifiers_ready(keyboard)
            if ready:
                _run("swaymsg", command)
        finally:
            # Closing stdin releases the modifiers even on an interrupted click.
            try:
                _, stderr = keyboard.communicate(timeout=2)
            except subprocess.TimeoutExpired as exc:
                keyboard.kill()
                raise RuntimeError("Timed out releasing wtype modifiers") from exc
        if keyboard.returncode:
            detail = stderr.decode("utf-8", "replace").strip()
            raise RuntimeError(f"wtype failed (exit {keyboard.returncode}) {detail}".rstrip())
        if not ready:
            raise RuntimeError("wtype exited before the click")


def type_sequence(text: str) -> None:
    if not os.environ.get("WAYLAND_DISPLAY"):
        raise RuntimeError("Typing requires WAYLAND_DISPLAY in the Sway session")
    # Stdin keeps text out of the process list and prevents option parsing.
    _run("wtype", "-", data=text.encode("utf-8"))
