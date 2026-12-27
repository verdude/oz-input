"""Input through Sway IPC and the Wayland virtual keyboard protocol."""

import json
import os
import subprocess
from typing import Optional

from ._window import Rect, Window, unique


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


def click_at(x: int, y: int) -> None:
    _pointer(x, y, True)


def move_to(x: int, y: int) -> None:
    _pointer(x, y, False)


def _pointer(x: int, y: int, click: bool) -> None:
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
    command = f"seat - cursor set {x - left}.5 {y - top}.5"
    if click:
        command += "; seat - cursor press button1; seat - cursor release button1"
    _run("swaymsg", command)


def type_sequence(text: str) -> None:
    if not os.environ.get("WAYLAND_DISPLAY"):
        raise RuntimeError("Typing requires WAYLAND_DISPLAY in the Sway session")
    # Stdin keeps text out of the process list and prevents option parsing.
    _run("wtype", "-", data=text.encode("utf-8"))
