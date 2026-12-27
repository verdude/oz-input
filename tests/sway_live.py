"""Run explicitly on Sway. This test switches workspaces, moves the pointer and types."""

import os
import subprocess
import time
import unittest

from oz_input import (
    Modifier, bring_window_to_front, click_at, move_to, type_sequence, window_for_pid,
)


@unittest.skipUnless(__name__ == "__main__", "Run this live desktop test explicitly")
class LiveSwayTests(unittest.TestCase):
    def test_click_and_type(self):
        import gi

        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk, GLib, Gtk

        def wait_for(condition, message):
            deadline = time.monotonic() + 3
            loop = GLib.MainLoop()

            def poll():
                if condition() or time.monotonic() >= deadline:
                    loop.quit()
                    return False
                return True

            GLib.timeout_add(10, poll)
            loop.run()
            self.assertTrue(condition(), message)

        app = Gtk.Window(title="oz-input test")
        self.addCleanup(app.destroy)
        app.set_decorated(False)
        app.set_resizable(False)
        app.set_default_size(420, 160)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin=16)
        app.add(box)
        button = Gtk.Button(label="oz-input click and typing test")
        field = Gtk.Entry()
        box.pack_start(button, True, True, 0)
        box.pack_start(field, True, True, 0)
        clicks = []
        button.connect("clicked", clicks.append)
        mask = Gdk.ModifierType.SHIFT_MASK | Gdk.ModifierType.CONTROL_MASK
        states = []

        def record_modifiers(widget, event):
            if event.type in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.BUTTON_RELEASE):
                states.append(event.state & mask)

        button.connect("event", record_modifiers)
        app.show_all()
        button.grab_focus()
        wait_for(button.has_focus, "Test window did not get focus")

        # Sway can still be removing the title bar when GTK first reports focus.
        clock = app.get_frame_clock()
        first_frame = clock.get_frame_counter()
        clock.begin_updating()
        wait_for(lambda: clock.get_frame_counter() >= first_frame + 2, "Window did not redraw")
        clock.end_updating()

        target = window_for_pid(os.getpid())
        bounds = target.bounds
        self.assertEqual(tuple(app.get_size()), (bounds.width, bounds.height))

        def center(widget):
            x, y = widget.translate_coordinates(
                app, widget.get_allocated_width() // 2, widget.get_allocated_height() // 2
            )
            return bounds.x + x, bounds.y + y

        # Sway can give a new window keyboard focus before it accepts pointer input.
        move_to(*center(button), window=target)
        wait_for(
            lambda: button.get_state_flags() & Gtk.StateFlags.PRELIGHT,
            "Pointer did not reach the button",
        )
        self.assertFalse(clicks)
        click_at(*center(button), modifiers=(Modifier.SHIFT, Modifier.CTRL), window=target)
        wait_for(lambda: clicks, "Modified click did not activate the button")
        self.assertEqual(states, [mask, mask])
        click_at(*center(button), window=target)
        wait_for(lambda: len(clicks) == 2, "Button was not clicked")
        self.assertEqual(states, [mask, mask, 0, 0])
        self.assertFalse(field.has_focus())
        click_at(*center(field), window=target)
        wait_for(field.has_focus, "Click did not focus the text field")

        subprocess.run(["swaymsg", "-q", f"workspace oz-input-test-{target.pid}"], check=True)
        wait_for(lambda: not field.has_focus(), "Test window did not lose focus")
        refocused = bring_window_to_front(target.pid)
        self.assertEqual(refocused.id, target.id)
        wait_for(field.has_focus, "Text field did not regain focus")
        text = "Hello, café 🦉"
        type_sequence(text, window=refocused)
        wait_for(lambda: len(field.get_text()) >= len(text), "Typing did not finish")
        self.assertEqual(field.get_text(), text)
        self.assertEqual(clicks, [button, button])


if __name__ == "__main__":
    os.environ["GDK_BACKEND"] = "wayland"
    unittest.main()
