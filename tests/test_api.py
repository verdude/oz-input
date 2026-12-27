import unittest
from unittest.mock import patch

from oz_input import bring_window_to_front, click_at, type_sequence


class ApiTests(unittest.TestCase):
    def test_invalid_coordinates_fail_before_dispatch(self):
        for bad in (True, 1.2, "1", None):
            for point in ((bad, 0), (0, bad)):
                with self.subTest(point=point), self.assertRaises(TypeError):
                    click_at(*point)

    @patch("sys.platform", "win32")
    def test_unsupported_platform(self):
        with self.assertRaises(NotImplementedError):
            click_at(1, 2)
        with self.assertRaises(NotImplementedError):
            type_sequence("hello")

    @patch("oz_input._backend")
    def test_bring_window_to_front_requires_linux(self, backend):
        for platform in ("darwin", "win32"):
            with self.subTest(platform=platform), patch("sys.platform", platform):
                with self.assertRaises(NotImplementedError):
                    bring_window_to_front(42)
        backend.assert_not_called()

    @patch("sys.platform", "linux")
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
