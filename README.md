# oz-input

A Python 3.9+ library for desktop input on macOS. No third-party Python
dependencies are required at runtime.

## Install

With Git installed, run this in your project's virtual environment.

```sh
python -m pip install "oz-input @ git+https://github.com/verdude/oz-input.git"
```

For a reproducible install, append `@<full commit hash>` to the URL.

## Click once

```python
from oz_input import click_at

click_at(400, 250)
```

`click_at(x, y)` moves the pointer and sends a left-button press and release.
Pass integers in global display points. The main display starts at its top
left, with x increasing rightward and y downward. Secondary displays can have
negative coordinates. Use a point inside the target display.

On macOS 10.15 or later, allow the app running Python (for example, Terminal
or your IDE) under **System Settings → Privacy & Security → Accessibility**
and restart that app. The library checks this permission before sending
events and raises `PermissionError` when access is missing.

## Development

From a checkout, install into a virtual environment and run the tests.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests -v
```

The tests inspect real Core Graphics events on macOS and intercept posting.
They do not move your pointer or require Accessibility permission.
