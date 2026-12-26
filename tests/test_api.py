import unittest
from unittest.mock import patch

from oz_input import click_at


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
