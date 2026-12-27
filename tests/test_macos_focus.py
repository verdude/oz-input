"""Exercise macOS activation without accessing a real desktop, on any host."""

import ctypes as ct
import importlib.util
import unittest
from contextlib import ExitStack
from unittest.mock import Mock, call, patch

import oz_input
from oz_input import Rect, Window, bring_window_to_front


class MacFocusTests(unittest.TestCase):
    def setUp(self):
        # Load a private copy so native event tests on macOS keep the real frameworks.
        spec = importlib.util.find_spec("oz_input._macos")
        mac = importlib.util.module_from_spec(spec)
        with patch("ctypes.CDLL", side_effect=lambda path: Mock()):
            spec.loader.exec_module(mac)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(oz_input, "_macos", mac, create=True))
        stack.enter_context(patch("sys.platform", "darwin"))
        stack.enter_context(patch.object(ct.c_void_p, "in_dll", side_effect=lambda lib, key: key))
        self.clock = mac.time = Mock()
        self.clock.monotonic.side_effect = [0, 0.1, 0.2, 3]
        self.view = dict(kCGWindowNumber=7, kCGWindowLayer=0, kCGWindowAlpha=1,
                         kCGWindowOwnerPID=42,
                         kCGWindowBounds=dict(X=10, Y=20, Width=800, Height=600))
        self.windows = mac._windows = Mock(return_value=[self.view])
        self.ax, self.cf = mac._ax, mac._cf
        self.ax.AXIsProcessTrusted.return_value = True
        self.ax.AXUIElementCreateApplication.return_value = 100
        self.ax.AXUIElementSetAttributeValue.return_value = 0
        self.ax.AXUIElementPerformAction.return_value = 0
        self.cf.CFStringCreateWithCString.side_effect = lambda alloc, name, encoding: name
        self.cf.CFArrayGetCount.return_value = 1
        self.cf.CFArrayGetValueAtIndex.return_value = 200
        self.cf.CFBooleanGetValue.side_effect = lambda value: value == 1
        self.cf.CFEqual.side_effect = lambda left, right: left == right
        self.attributes = {b"AXWindows": 300, b"AXFocusedWindow": 200, b"AXFrontmost": 1}

        def copy(element, key, out):
            if key not in self.attributes:
                return -25205  # Attribute unsupported.
            ct.cast(out, ct.POINTER(ct.c_void_p))[0] = self.attributes[key]
            return 0

        self.ax.AXUIElementCopyAttributeValue.side_effect = copy

    def test_unhide_restore_raise_and_verify(self):
        self.attributes.update({b"AXHidden": 1, b"AXMinimized": 1})
        moved = dict(self.view, kCGWindowBounds=dict(X=0, Y=0, Width=500, Height=300))
        self.windows.side_effect = [[self.view], [moved]]
        self.assertEqual(bring_window_to_front(42), Window(42, 7, Rect(0, 0, 500, 300), True))
        self.assertEqual(self.windows.call_args_list, [call(include_offscreen=True), call()])
        self.assertEqual(self.ax.AXUIElementSetAttributeValue.call_args_list, [
            call(100, b"AXHidden", "kCFBooleanFalse"),
            call(100, b"AXFrontmost", "kCFBooleanTrue"),
            call(200, b"AXMinimized", "kCFBooleanFalse"),
        ])
        self.ax.AXUIElementPerformAction.assert_called_once_with(200, b"AXRaise")

    def test_wait_for_space_and_visibility(self):
        self.cf.CFArrayGetCount.side_effect = [0, 1]
        self.windows.side_effect = [[self.view], [], [self.view]]
        self.assertTrue(bring_window_to_front(42).focused)
        self.ax.AXUIElementSetAttributeValue.assert_called_once_with(
            100, b"AXFrontmost", "kCFBooleanTrue"
        )
        self.ax.AXUIElementPerformAction.assert_called_once()

    def test_missing_accessibility_window_times_out(self):
        self.cf.CFArrayGetCount.return_value = 0
        with self.assertRaisesRegex(RuntimeError, "did not expose"):
            bring_window_to_front(42)
        self.ax.AXUIElementPerformAction.assert_not_called()

    def test_no_match_or_multiple_windows_do_not_activate(self):
        for views in ([], [self.view, dict(self.view, kCGWindowNumber=8)]):
            self.windows.return_value = views
            with self.assertRaisesRegex(RuntimeError, "one macOS window"):
                bring_window_to_front(42)
        self.windows.return_value = [self.view]
        self.cf.CFArrayGetCount.return_value = 2
        with self.assertRaisesRegex(RuntimeError, "one macOS Accessibility window"):
            bring_window_to_front(42)
        self.ax.AXUIElementSetAttributeValue.assert_not_called()
        self.ax.AXUIElementPerformAction.assert_not_called()

    def test_permission_required(self):
        self.ax.AXIsProcessTrusted.return_value = False
        with self.assertRaises(PermissionError):
            bring_window_to_front(42)
        self.windows.assert_not_called()

    def test_refused_raise(self):
        self.ax.AXUIElementPerformAction.return_value = -25206
        with self.assertRaisesRegex(RuntimeError, "raise"):
            bring_window_to_front(42)
        self.cf.CFRelease.assert_any_call(300)

    def test_replaced_window(self):
        self.windows.side_effect = [[self.view], [dict(self.view, kCGWindowNumber=8)]]
        with self.assertRaisesRegex(RuntimeError, "replaced"):
            bring_window_to_front(42)

    def test_both_window_and_app_must_have_focus(self):
        for key in (b"AXFocusedWindow", b"AXFrontmost"):
            self.clock.monotonic.side_effect = [0, 3]
            with self.subTest(key=key), patch.dict(self.attributes, {key: 999}):
                with self.assertRaisesRegex(RuntimeError, "did not focus"):
                    bring_window_to_front(42)
