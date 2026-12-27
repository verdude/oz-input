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
        shift = Gdk.ModifierType.SHIFT_MASK
        mask = shift | Gdk.ModifierType.CONTROL_MASK
        events = []

        def record_input(widget, event):
            if event.type in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.BUTTON_RELEASE):
                events.append((event.type, event.state & mask))
            elif event.type in (Gdk.EventType.KEY_PRESS, Gdk.EventType.KEY_RELEASE):
                events.append((event.type, event.keyval))

        button.connect("event", record_input)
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
        # Applications may track Shift from key events independently of the
        # modifier flags attached to the pointer events.
        click_at(*center(button), modifiers=(Modifier.SHIFT,), window=target)
        wait_for(lambda: len(events) >= 4, "Missing Shift key or mouse events")
        self.assertEqual(events, [
            (Gdk.EventType.KEY_PRESS, Gdk.KEY_Shift_L),
            (Gdk.EventType.BUTTON_PRESS, shift),
            (Gdk.EventType.BUTTON_RELEASE, shift),
            (Gdk.EventType.KEY_RELEASE, Gdk.KEY_Shift_L),
        ])
        events.clear()
        click_at(*center(button), modifiers=(Modifier.SHIFT, Modifier.CTRL), window=target)
        wait_for(lambda: len(events) >= 6, "Missing combined modifier events")
        self.assertEqual(events, [
            (Gdk.EventType.KEY_PRESS, Gdk.KEY_Shift_L),
            (Gdk.EventType.KEY_PRESS, Gdk.KEY_Control_L),
            (Gdk.EventType.BUTTON_PRESS, mask),
            (Gdk.EventType.BUTTON_RELEASE, mask),
            (Gdk.EventType.KEY_RELEASE, Gdk.KEY_Control_L),
            (Gdk.EventType.KEY_RELEASE, Gdk.KEY_Shift_L),
        ])
        events.clear()
        click_at(*center(button), window=target)
        wait_for(lambda: len(clicks) == 3, "Button was not clicked")
        self.assertEqual(events, [(Gdk.EventType.BUTTON_PRESS, 0), (Gdk.EventType.BUTTON_RELEASE, 0)])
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
        self.assertEqual(clicks, [button] * 3)


if __name__ == "__main__":
    os.environ["GDK_BACKEND"] = "wayland"
    unittest.main()
