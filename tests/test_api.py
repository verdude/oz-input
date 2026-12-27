import unittest
from unittest.mock import patch

from oz_input import Modifier, Rect, Window, bring_window_to_front, click_at, type_sequence


class ApiTests(unittest.TestCase):
    def test_invalid_coordinates_fail_before_dispatch(self):
        for bad in (True, 1.2, "1", None):
            for point in ((bad, 0), (0, bad)):
                with self.subTest(point=point), self.assertRaises(TypeError):
                    click_at(*point)

    @patch("oz_input._backend")
    def test_invalid_modifiers_fail_before_dispatch(self, backend):
        for bad in (None, Modifier.SHIFT, [Modifier.ALT], ("shift",), (Modifier.CTRL, "meta")):
            with self.subTest(modifiers=bad), self.assertRaisesRegex(TypeError, "Modifier"):
                click_at(1, 2, modifiers=bad)
        backend.assert_not_called()

    @patch("oz_input._backend")
    def test_guarded_click_holds_each_modifier_once(self, backend):
        api = backend.return_value
        window = Window(42, 7, Rect(0, 0, 100, 100), True)
        api.window_for_pid.return_value = window
        keys = (Modifier.CTRL, Modifier.SHIFT, Modifier.CTRL)
        with self.assertRaises(ValueError):
            click_at(100, 2, modifiers=keys, window=window)
        api.click_at.assert_not_called()
        click_at(1, 2, modifiers=keys, window=window)
        api.click_at.assert_called_once_with(1, 2, (Modifier.CTRL, Modifier.SHIFT))

    @patch("sys.platform", "win32")
    def test_unsupported_platform(self):
        with self.assertRaises(NotImplementedError):
            click_at(1, 2)
        with self.assertRaises(NotImplementedError):
            type_sequence("hello")
        with self.assertRaises(NotImplementedError):
            bring_window_to_front(42)

    @patch("oz_input._backend")
    def test_invalid_pid_fails_before_dispatch(self, backend):
        for pid in (True, 1.2, "42", None, 0, -1, 2**31):
            with self.subTest(pid=pid), self.assertRaises(ValueError):
                bring_window_to_front(pid)
        backend.assert_not_called()

    @patch("oz_input._backend")
    def test_empty_sequence_is_a_no_op(self, backend):
        self.assertIsNone(type_sequence(""))
        backend.assert_not_called()

    @patch("oz_input._backend")
    def test_invalid_sequence_fails_before_typing(self, backend):
        for bad in (None, b"bytes", ["a", "b"]):
            with self.subTest(text=bad), self.assertRaises(TypeError):
                type_sequence(bad)
        for bad in ("ab\x00cd", "ab\ud800"):
            with self.subTest(text=bad), self.assertRaises(ValueError):
                type_sequence(bad)
        backend.assert_not_called()

    @patch("oz_input._backend")
    def test_line_endings_are_normalized(self, backend):
        type_sequence("a\rb\r\nc\n")
        backend.return_value.type_sequence.assert_called_once_with("a\nb\nc\n")
