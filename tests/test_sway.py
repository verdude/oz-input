import json
import os
import subprocess
import unittest
from unittest.mock import patch

from oz_input import Modifier, bring_window_to_front, click_at, type_sequence


@patch("sys.platform", "linux")
@patch.dict(os.environ, SWAYSOCK="sway.sock", WAYLAND_DISPLAY="wayland-1")
class SwayTests(unittest.TestCase):
    def setUp(self):
        run = patch("oz_input._sway.subprocess.run")
        self.run = run.start()
        self.addCleanup(run.stop)
        self.run.return_value.stdout = json.dumps([
            {"active": True, "rect": {"x": 0, "y": 0, "width": 1920, "height": 1080}},
            {"active": True, "rect": {"x": -800, "y": -20, "width": 800, "height": 600}},
            {"active": False},
        ]).encode()
        popen = patch("oz_input._sway.subprocess.Popen")
        self.popen = popen.start()
        self.addCleanup(popen.stop)
        self.keyboard = self.popen.return_value
        self.keyboard.poll.return_value = None
        self.keyboard.returncode = 0
        self.keyboard.communicate.return_value = (None, b"")

    def test_move_press_and_release_in_one_command(self):
        self.assertIsNone(click_at(0, 100))
        self.popen.assert_not_called()
        query, click = self.run.call_args_list
        self.assertEqual(query.args[0], ["swaymsg", "-r", "-t", "get_outputs"])
        self.assertEqual(click.args[0], [
            "swaymsg",
            "seat - cursor set 800.5 120.5; seat - cursor press button1; "
            "seat - cursor release button1",
        ])

    @patch("oz_input._sway.fcntl.ioctl", side_effect=[b"\1\0\0\0", bytes(4)])
    def test_modifiers_held_until_button_release(self, unread):
        def run(args, **kwargs):
            if self.run.call_count == 2:
                self.assertEqual(unread.call_count, 2)
                self.keyboard.communicate.assert_not_called()
                self.assertEqual(args, [
                    "swaymsg", "seat - cursor set 0.5 0.5; seat - cursor press button1; "
                    "seat - cursor release button1",
                ])
            return self.run.return_value

        self.run.side_effect = run
        keys = (Modifier.SHIFT, Modifier.ALT, Modifier.META, Modifier.CTRL)
        self.assertIsNone(click_at(-800, -20, modifiers=keys))
        self.assertEqual(self.run.call_count, 2)
        self.popen.assert_called_once_with(
            ["wtype", "-P", "Shift_L", "-M", "shift", "-P", "Alt_L", "-M", "alt",
             "-P", "Super_L", "-M", "logo", "-P", "Control_L", "-M", "ctrl",
             "-s", "50", "-", "-s", "50",
             "-p", "Control_L", "-m", "ctrl", "-p", "Super_L", "-m", "logo",
             "-p", "Alt_L", "-m", "alt", "-p", "Shift_L", "-m", "shift"],
            stdin=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
        )
        self.keyboard.stdin.write.assert_called_once_with(b"\0")
        self.keyboard.communicate.assert_called_once()

    @patch("oz_input._sway.fcntl.ioctl", return_value=bytes(4))
    def test_interrupted_click_still_releases_modifiers(self, unread):
        self.run.side_effect = [self.run.return_value, KeyboardInterrupt]
        with self.assertRaises(KeyboardInterrupt):
            click_at(0, 0, modifiers=(Modifier.SHIFT,))
        self.keyboard.communicate.assert_called_once()

    def test_failed_keyboard_never_sends_plain_click(self):
        self.keyboard.stdin.write.side_effect = BrokenPipeError
        self.keyboard.returncode = 1
        self.keyboard.communicate.return_value = (None, b"No keyboard")
        with self.assertRaisesRegex(RuntimeError, "No keyboard"):
            click_at(10, 10, modifiers=(Modifier.CTRL,))
        self.run.assert_called_once()

    @patch("oz_input._sway.time.monotonic", side_effect=[0, 3])
    @patch("oz_input._sway.fcntl.ioctl", return_value=b"\1\0\0\0")
    def test_unresponsive_keyboard_cannot_click(self, unread, clock):
        with self.assertRaisesRegex(RuntimeError, "Timed out"):
            click_at(10, 10, modifiers=(Modifier.ALT,))
        self.run.assert_called_once()
        self.keyboard.communicate.assert_called_once()

    @patch("oz_input._sway.fcntl.ioctl", return_value=bytes(4))
    def test_stuck_keyboard_is_stopped_after_click(self, unread):
        self.keyboard.communicate.side_effect = subprocess.TimeoutExpired("wtype", 2)
        with self.assertRaisesRegex(RuntimeError, "releasing"):
            click_at(10, 10, modifiers=(Modifier.META,))
        self.keyboard.kill.assert_called_once()

    def test_top_left_corner_of_negative_output(self):
        click_at(-800, -20)
        self.assertIn("cursor set 0.5 0.5;", self.run.call_args.args[0][1])

    def test_gaps_and_offscreen_points_cannot_click(self):
        for point in ((-1, 580), (1920, 0), (0, -1)):
            self.run.reset_mock()
            with self.subTest(point=point), self.assertRaises(ValueError):
                click_at(*point)
            self.run.assert_called_once()
        with self.assertRaises(ValueError):
            click_at(1920, 0, modifiers=(Modifier.SHIFT,))
        self.popen.assert_not_called()

    def test_literal_utf8_over_stdin(self):
        text = "-k Return; $HOME\t'🦉'\n"
        self.assertIsNone(type_sequence(text))
        self.run.assert_called_once_with(
            ["wtype", "-"], input=text.encode("utf-8"), capture_output=True, check=True
        )

    def test_missing_session(self):
        del os.environ["SWAYSOCK"]
        with self.assertRaisesRegex(RuntimeError, "SWAYSOCK"):
            click_at(10, 10)
        with self.assertRaisesRegex(RuntimeError, "SWAYSOCK"):
            bring_window_to_front(42)
        self.run.assert_not_called()

    def test_missing_wayland_display(self):
        del os.environ["WAYLAND_DISPLAY"]
        with self.assertRaisesRegex(RuntimeError, "WAYLAND_DISPLAY"):
            click_at(1, 2, modifiers=(Modifier.CTRL,))
        self.popen.assert_not_called()
        with self.assertRaisesRegex(RuntimeError, "WAYLAND_DISPLAY"):
            type_sequence("abc")
        self.run.assert_not_called()

    def test_missing_tools(self):
        self.popen.side_effect = FileNotFoundError()
        with self.assertRaisesRegex(RuntimeError, "wtype"):
            click_at(10, 10, modifiers=(Modifier.META,))
        self.run.assert_called_once()
        self.run.side_effect = FileNotFoundError()
        with self.assertRaisesRegex(RuntimeError, "swaymsg"):
            click_at(10, 10)
        with self.assertRaisesRegex(RuntimeError, "wtype"):
            type_sequence("abc")

    def test_command_failures_reach_caller(self):
        self.run.side_effect = subprocess.CalledProcessError(2, "swaymsg", output=b"Bad seat")
        with self.assertRaisesRegex(RuntimeError, "Bad seat"):
            click_at(10, 10)
        self.run.side_effect = subprocess.CalledProcessError(1, "wtype", stderr=b"No keyboard")
        with self.assertRaisesRegex(RuntimeError, "No keyboard"):
            type_sequence("abc")
