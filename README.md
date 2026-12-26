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

## Platform setup

### macOS

On macOS 10.15 or later, allow the app running Python (for example, Terminal
or your IDE) under **System Settings → Privacy & Security → Accessibility**
and restart that app. The library checks this permission before sending
events and raises `PermissionError` when access is missing. Coordinates are
Core Graphics points, with (0, 0) at the top left of the main display.

### Linux with Sway

Run Python inside the Sway session so it inherits `SWAYSOCK` and
`WAYLAND_DISPLAY`. The library uses `swaymsg` for clicks and `wtype` for typing.
Install the tools through your system package manager. For example, on Debian
or Ubuntu run `sudo apt install sway wtype`. Use a UTF-8 locale for Unicode.

Use the logical coordinates in the `rect` fields of `swaymsg -t get_outputs`.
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

The unit tests inspect Core Graphics events on macOS and simulate Sway commands.
They intercept input before it reaches your desktop. Linux CI also exercises
both functions in a separate headless Sway session.
