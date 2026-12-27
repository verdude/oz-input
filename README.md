# oz-input

A Python 3.9+ library for desktop input on macOS and Linux with Sway
(Wayland). It has no third-party Python dependencies at runtime.

## Install

With Git installed, run this in your project's virtual environment.

```sh
python -m pip install "oz-input @ git+https://github.com/verdude/oz-input.git"
```

For a reproducible install, append `@<full commit hash>` to the URL.

## Use it

```python
from oz_input import click_at, type_sequence

click_at(400, 250)  # Choose a point inside a text field.
type_sequence("Hello, café 🦉")
```

`click_at(x, y)` moves the pointer and sends a left-button press and release.
Pass integers in desktop coordinates. The x axis increases rightward and
the y axis downward. Secondary displays can have negative coordinates.
Use a point inside the target display.

`type_sequence(text)` sends Unicode text to the app with keyboard focus.
It leaves the clipboard untouched. Tabs send Tab. LF, CR and CRLF each
send a single Return, which can submit a form. An empty string does nothing.
NUL and unpaired surrogates raise `ValueError` before typing starts.
Apps that read physical key codes may ignore Unicode text.

Both functions return `None`. When a click opens a window, wait for the
target field to gain focus before typing.

### Click with modifiers

Pass a tuple of `Modifier` members to hold one or more keys through the
button press and release. Include the trailing comma for a single key.

```python
from oz_input import Modifier, click_at

click_at(400, 250, modifiers=(Modifier.SHIFT,))
click_at(400, 250, modifiers=(Modifier.CTRL, Modifier.ALT))
```

| Modifier | Sway | macOS |
| --- | --- | --- |
| `Modifier.SHIFT` | Shift | Shift |
| `Modifier.CTRL` | Control | Control |
| `Modifier.ALT` | Alt | Option |
| `Modifier.META` | Super | Command |

Omit `modifiers` or pass `()` for a plain click. Repeated keys count once.
Strings and other invalid values raise `TypeError` before input is sent.
The same `window=` guard works with modified clicks.

On Sway, modified clicks send key presses and releases as well as mouse
event flags. The keys stay down for an extra 50 ms before and after the
click so apps that poll keyboard state can detect them. A Sway binding
such as `floating_modifier` can intercept a click before it reaches the app.

On macOS, the modifiers are flags on the mouse events, with no separate
keystrokes. Control-click often opens a context menu.

### Bring a window to the front by PID

Pass the PID of the process that owns the window. You can find it in
Activity Monitor on macOS or the `pid` field of `swaymsg -t get_tree` on Sway.

```python
from oz_input import bring_window_to_front

window = bring_window_to_front(pid)
```

`bring_window_to_front(pid)` requires one matching window, including
offscreen windows. It returns a fresh `Window` after verifying that the
same window is visible and focused. Pass it as `window=` to guard subsequent
input. Missing or ambiguous matches and unverified focus raise `RuntimeError`.
Unsupported operating systems raise `NotImplementedError`.

On **macOS**, the function uses Accessibility to unhide the app, restore
a minimized window and raise it. The app must expose a single window to
Accessibility. The function waits up to two seconds for the window to appear
and gain focus. For windows on other Spaces, enable “When switching to an
application, switch to a Space with open windows for the application” under
**System Settings → Desktop & Dock → Mission Control**.

On **Linux with Sway**, the function searches all workspaces, including
hidden tabs and the scratchpad. Sway focuses the matching container, switching
to its workspace when needed and raising it if it floats. Other floating
windows can still cover a tiled window.

## Platform setup

### macOS

On macOS 10.15 or later, allow the app running Python (for example, Terminal
or your IDE) under **System Settings → Privacy & Security → Accessibility**
and restart that app. The library checks this permission before sending
events and raises `PermissionError` when access is missing. Coordinates are
Core Graphics points, with (0, 0) at the top left of the main display.

### Linux with Sway

Run Python inside the Sway session so it inherits `SWAYSOCK` and
`WAYLAND_DISPLAY`. The library uses `swaymsg` for window and pointer control
and `wtype` for typing and holding click modifiers.
Install the tools through your system package manager. For example, on Debian
or Ubuntu run `sudo apt install sway wtype`. Use a UTF-8 locale for Unicode.

Use the logical coordinates in the `rect` fields of `swaymsg -t get_outputs`.
On scaled displays, screenshot pixels can differ from logical coordinates.
When targeting a newly opened window, wait for the control to be ready.
Sway can report keyboard focus before the window receives pointer events.

Points outside active displays raise `ValueError`. A missing session, missing
tool or failed command raises `RuntimeError`. Other Wayland compositors and
standalone X11 sessions are outside the supported platforms.

## Development

From a checkout, install into a virtual environment and run the tests.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests -v
```

The unit tests inspect Core Graphics events on macOS and simulate window
activation and Sway commands.
They intercept input before it reaches your desktop. Linux CI also exercises
clicks and typing in a separate headless Sway session.

To check delivery on a running Sway desktop, use a Python interpreter with
PyGObject and GTK 3 available. This optional test **switches workspaces,
moves your pointer and types into a temporary window**. Leave the mouse and
keyboard idle until it closes. The test checks focus across workspaces,
pointer hover, key and mouse event order for Shift and Shift+Control clicks,
a subsequent plain click, field focus and the exact Unicode text.

```sh
PYTHONPATH=src /usr/bin/python3 tests/sway_live.py -v
```

## Guarding input with a window

Use a local process ID that you trust. `window_for_pid(pid)` requires exactly
one visible normal window for that process. The native ID and bounds are snapshots.
The optional `window=` argument rechecks identity, geometry and focus just
before each call. Pointer operations also reject known obstructions and
out-of-window coordinates.

```python
from oz_input import window_for_pid, focus_window, move_to, click_at

window = window_for_pid(pid)
if not window.focused:
    focus_window(window)  # Explicit request only. Wait and verify on a later observation.
else:
    x, y = window.bounds.x + 80, window.bounds.y + 120
    move_to(x, y, window=window)
    # After checking the target is still correct:
    click_at(x, y, window=window)
```

Use `type_sequence(text, window=window)` to guard keyboard focus. On macOS
the bounds include the window frame in Core Graphics points. Focus checks
and activation use Accessibility. On Sway the bounds are the client surface
in compositor logical coordinates and the ID is a container ID. Overlapping
floating windows can block clicks even when behind the target.

Input still goes through the shared desktop. There is no background delivery,
atomic check-and-send, or guarantee against popups, layer surfaces, or a
focus change mid-sequence. Verify the intended content before acting.
