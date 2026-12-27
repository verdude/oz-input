import ctypes as ct
import sys
import unittest
from unittest.mock import call, patch

from oz_input import Modifier, click_at, type_sequence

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

    def test_native_click_modifiers(self):
        cg = _macos._cg
        cg.CGEventGetFlags.argtypes = [ct.c_void_p]
        cg.CGEventGetFlags.restype = ct.c_uint64
        cg.CGEventGetType.argtypes = [ct.c_void_p]
        cg.CGEventGetType.restype = ct.c_uint32
        events = []

        def capture(tap, event):
            events.append((cg.CGEventGetType(event), cg.CGEventGetFlags(event) & 0x1E0000))

        self.post.side_effect = capture
        for modifiers, mask in [
            ((Modifier.SHIFT,), 0x020000),
            ((Modifier.CTRL,), 0x040000),
            ((Modifier.ALT,), 0x080000),
            ((Modifier.META,), 0x100000),
            ((Modifier.META, Modifier.SHIFT), 0x120000),
        ]:
            with self.subTest(modifiers=modifiers):
                events.clear()
                click_at(20, 30, modifiers=modifiers)
                self.assertEqual(events, [(5, mask), (1, mask), (2, mask)])

    def test_permission_denied(self):
        self.access.return_value = False
        with self.assertRaisesRegex(PermissionError, "Accessibility"):
            click_at(100, 200)
        with self.assertRaisesRegex(PermissionError, "Accessibility"):
            type_sequence("hello")
        self.post.assert_not_called()

    def test_native_keyboard_events(self):
        cg = _macos._cg
        cg.CGEventGetType.argtypes = [ct.c_void_p]
        cg.CGEventGetType.restype = ct.c_uint32
        cg.CGEventGetIntegerValueField.argtypes = [ct.c_void_p, ct.c_uint32]
        cg.CGEventGetIntegerValueField.restype = ct.c_int64
        cg.CGEventKeyboardGetUnicodeString.argtypes = [
            ct.c_void_p, ct.c_ulong, ct.POINTER(ct.c_ulong), ct.POINTER(ct.c_uint16)
        ]
        cg.CGEventKeyboardGetUnicodeString.restype = None
        events = []

        def capture(tap, event):
            code = cg.CGEventGetIntegerValueField(event, 9)  # kCGKeyboardEventKeycode
            text = None
            if code == 0:
                buf = (ct.c_uint16 * 4)()
                count = ct.c_ulong()
                cg.CGEventKeyboardGetUnicodeString(event, len(buf), ct.byref(count), buf)
                text = bytes(buf)[:count.value * 2].decode("utf-16-le")
            events.append((tap, cg.CGEventGetType(event), code, text))

        self.post.side_effect = capture
        self.assertIsNone(type_sequence("Aé🦉\t\r\n"))
        keys = [(0, "A"), (0, "é"), (0, "🦉"), (48, None), (36, None)]
        self.assertEqual(events, [
            (0, kind, code, text) for code, text in keys for kind in (10, 11)
        ])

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
