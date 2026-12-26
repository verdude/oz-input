"""Input through Sway IPC and the Wayland virtual keyboard protocol."""

import json
import os
import subprocess
from typing import Optional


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


def click_at(x: int, y: int) -> None:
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
    _run(
        "swaymsg",
        f"seat - cursor set {x - left}.5 {y - top}.5; "
        "seat - cursor press button1; seat - cursor release button1",
    )


def type_sequence(text: str) -> None:
    if not os.environ.get("WAYLAND_DISPLAY"):
        raise RuntimeError("Typing requires WAYLAND_DISPLAY in the Sway session")
    # Stdin keeps text out of the process list and prevents option parsing.
    _run("wtype", "-", data=text.encode("utf-8"))
