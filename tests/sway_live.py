"""Run explicitly on Sway. This test moves the real pointer and types text."""

import os
import time
import unittest

from oz_input import click_at, move_to, type_sequence, window_for_pid


@unittest.skipUnless(__name__ == "__main__", "Run this live desktop test explicitly")
class LiveSwayTests(unittest.TestCase):
    def test_click_and_type(self):
        import gi

        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk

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
        app.show_all()
        button.grab_focus()
        wait_for(button.has_focus, "Test window did not get focus")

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
        click_at(*center(button), window=target)
        wait_for(lambda: clicks, "Button was not clicked")
        self.assertFalse(field.has_focus())
        click_at(*center(field), window=target)
        wait_for(field.has_focus, "Click did not focus the text field")
        text = "Hello, café 🦉"
        type_sequence(text, window=target)
        wait_for(lambda: len(field.get_text()) >= len(text), "Typing did not finish")
        self.assertEqual(field.get_text(), text)
        self.assertEqual(clicks, [button])


if __name__ == "__main__":
    os.environ["GDK_BACKEND"] = "wayland"
    unittest.main()
