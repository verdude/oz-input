import json
import os
import sys
import unittest
from unittest.mock import call, patch

from oz_input import (
    Rect, Window, bring_window_to_front, click_at, focus_window, move_to, type_sequence,
    window_for_pid,
)


class GuardTests(unittest.TestCase):
    @patch("oz_input._backend")
    def test_recheck_before_each_input(self, backend):
        api = backend.return_value
        box = Rect(-200, 0, 200, 500)
        original = Window(42, 1, box, True)
        for changed in (Window(42, 2, box, True), Window(42, 1, box, False),
                        Window(42, 1, Rect(-201, 0, 200, 500), True)):
            api.window_for_pid.return_value = changed
            with self.assertRaises(RuntimeError):
                type_sequence("abc", window=original)
            with self.assertRaises(RuntimeError):
                click_at(-10, 10, window=original)
        api.window_for_pid.return_value = original
        with self.assertRaises(ValueError):
            move_to(0, 10, window=original)
        api.type_sequence.assert_not_called()
        api.click_at.assert_not_called()
        api.move_to.assert_not_called()


@patch("sys.platform", "linux")
@patch.dict(os.environ, SWAYSOCK="sway.sock")
class SwayWindowTests(unittest.TestCase):
    def setUp(self):
        patcher = patch("oz_input._sway._run")
        self.run = patcher.start()
        self.addCleanup(patcher.stop)
        self.outer = dict(x=-800, y=-20, width=800, height=600)
        self.view = dict(id=7, pid=42, visible=True, focused=True, rect=self.outer,
                         window_rect=dict(x=2, y=25, width=796, height=573))
        self.tree = dict(nodes=[dict(nodes=[self.view], floating_nodes=[])])
        self.run.side_effect = lambda *args: json.dumps(
            [dict(rect=self.outer, active=True)] if args[-1] == "get_outputs" else self.tree
        ).encode()

    def test_content_origin_and_move(self):
        win = window_for_pid(42)
        self.assertEqual(win.bounds, Rect(-798, 5, 796, 573))
        move_to(-780, 20, window=win)
        self.run.assert_called_with("swaymsg", "seat - cursor set 20.5 40.5")

    def test_cover_and_focus(self):
        win = window_for_pid(42)
        self.tree["floating_nodes"] = [dict(self.view, pid=43, id=8, focused=False)]
        with self.assertRaisesRegex(RuntimeError, "covered"):
            click_at(-780, 20, window=win)
        self.view["focused"] = False
        focus_window(win)
        self.run.assert_called_with("swaymsg", "[con_id=7] focus")
        self.tree["floating_nodes"][0]["pid"] = 42
        with self.assertRaisesRegex(RuntimeError, "one visible"):
            window_for_pid(42)

    def test_bring_hidden_floating_window_to_front(self):
        hidden = dict(self.view, visible=False, focused=False)
        before = dict(nodes=[dict(nodes=[dict(self.view, pid=43, id=8)]),
                             dict(floating_nodes=[dict(nodes=[hidden])])])
        self.run.side_effect = [json.dumps(before).encode(), b"", json.dumps(self.tree).encode()]
        win = bring_window_to_front(42)
        self.assertEqual(win, Window(42, 7, Rect(-798, 5, 796, 573), True))
        query = call("swaymsg", "-r", "-t", "get_tree")
        self.assertEqual(self.run.call_args_list, [
            query, call("swaymsg", "[con_id=7] focus"), query,
        ])

    def test_bring_requires_one_match_across_all_workspaces(self):
        self.tree["floating_nodes"] = [dict(self.view, id=8, visible=False, focused=False)]
        # Hidden windows still don't affect visible lookup or pointer guards.
        window_for_pid(42).check(-780, 20)
        for pid in (42, 99):
            self.run.reset_mock()
            with self.subTest(pid=pid), self.assertRaisesRegex(RuntimeError, "one Sway window"):
                bring_window_to_front(pid)
            self.run.assert_called_once_with("swaymsg", "-r", "-t", "get_tree")

    def test_bring_verifies_focus_and_identity(self):
        before = json.dumps(dict(nodes=[dict(self.view, focused=False)])).encode()
        for after in (dict(self.view, focused=False), dict(self.view, id=8)):
            self.run.side_effect = [before, b"", json.dumps(dict(nodes=[after])).encode()]
            with self.subTest(after=after), self.assertRaisesRegex(RuntimeError, "did not focus"):
                bring_window_to_front(42)


@unittest.skipUnless(sys.platform == "darwin", "requires Core Graphics")
class MacWindowTests(unittest.TestCase):
    @patch("oz_input._macos._windows")
    @patch("oz_input._macos._frontmost", return_value=False)
    def test_stacking_and_activation(self, frontmost, windows):
        frame = dict(X=-1000, Y=-10, Width=850, Height=500)
        view = dict(kCGWindowNumber=7, kCGWindowLayer=0, kCGWindowAlpha=1,
                    kCGWindowOwnerPID=42, kCGWindowBounds=frame)
        other = dict(view, kCGWindowNumber=8, kCGWindowOwnerPID=100)
        windows.return_value = [other, view]
        win = window_for_pid(42)
        self.assertEqual(win.bounds, Rect(-1000, -10, 850, 500))
        focus_window(win)
        frontmost.assert_called_with(42, activate=True)
        frontmost.return_value = True
        with self.assertRaisesRegex(RuntimeError, "covered"):
            window_for_pid(42).check(-900, 10)
        windows.return_value = [view, other]
        window_for_pid(42).check(-900, 10)
