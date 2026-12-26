import ctypes as ct
import sys
import unittest
from unittest.mock import call, patch

from oz_input import click_at

if sys.platform == "darwin":
    from oz_input import _macos


@unittest.skipUnless(sys.platform == "darwin", "requires Core Graphics")
class MacTests(unittest.TestCase):
    def setUp(self):
        # Never send input to the desktop, even if the runner has permission.
        post = patch.object(_macos._cg, "CGEventPost")
        self.post = post.start()
        self.addCleanup(post.stop)
        access = patch.object(_macos._cg, "CGPreflightPostEventAccess", return_value=True)
        self.access = access.start()
        self.addCleanup(access.stop)

    def test_native_mouse_events(self):
        cg = _macos._cg
        cg.CGEventGetType.argtypes = [ct.c_void_p]
        cg.CGEventGetType.restype = ct.c_uint32
        cg.CGEventGetLocation.argtypes = [ct.c_void_p]
        cg.CGEventGetLocation.restype = _macos._Point
        events = []

        def capture(tap, event):
            point = cg.CGEventGetLocation(event)
            events.append((tap, cg.CGEventGetType(event), point.x, point.y))

        self.post.side_effect = capture
        self.assertIsNone(click_at(-42, 0))
        self.assertEqual(events, [(0, 5, -42, 0), (0, 1, -42, 0), (0, 2, -42, 0)])

    def test_permission_denied(self):
        self.access.return_value = False
        with self.assertRaisesRegex(PermissionError, "Accessibility"):
            click_at(100, 200)
        self.post.assert_not_called()

    def test_no_partial_click_on_allocation_failure(self):
        with patch.object(_macos._cf, "CFRelease") as release:
            with patch.object(_macos._cg, "CGEventCreateMouseEvent", side_effect=[10, 20, None]):
                with self.assertRaisesRegex(RuntimeError, "Core Graphics"):
                    click_at(30, 40)
        self.assertEqual(release.call_args_list, [call(20), call(10)])
        self.post.assert_not_called()

    def test_interrupted_press_still_releases_button(self):
        self.post.side_effect = [None, KeyboardInterrupt, None]
        with self.assertRaises(KeyboardInterrupt):
            click_at(20, 30)
        self.assertEqual(self.post.call_count, 3)
