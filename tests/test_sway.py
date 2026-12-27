import json
import os
import subprocess
import unittest
from unittest.mock import patch

from oz_input import bring_window_to_front, click_at, type_sequence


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

    def test_move_press_and_release_in_one_command(self):
        self.assertIsNone(click_at(0, 100))
        query, click = self.run.call_args_list
        self.assertEqual(query.args[0], ["swaymsg", "-r", "-t", "get_outputs"])
        self.assertEqual(click.args[0], [
            "swaymsg",
            "seat - cursor set 800.5 120.5; seat - cursor press button1; "
            "seat - cursor release button1",
        ])

    def test_top_left_corner_of_negative_output(self):
        click_at(-800, -20)
        self.assertIn("cursor set 0.5 0.5;", self.run.call_args.args[0][1])

    def test_gaps_and_offscreen_points_cannot_click(self):
        for point in ((-1, 580), (1920, 0), (0, -1)):
            self.run.reset_mock()
            with self.subTest(point=point), self.assertRaises(ValueError):
                click_at(*point)
            self.run.assert_called_once()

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
            type_sequence("abc")
        self.run.assert_not_called()

    def test_missing_tools(self):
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
