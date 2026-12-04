"""Capture group and new shortcuts (exp/shape-tools prototype)."""

import unittest
from unittest import mock

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QEvent, QRect, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402

from crit_overlay import overlay as overlay_module  # noqa: E402
from tests.test_capture import CaptureCase  # noqa: E402

APP = qt_env.app


class ShortcutTests(CaptureCase):
    def action(self, seq):
        found = [a for a in self.o.actions() if a.shortcut().toString() == seq]
        self.assertEqual(len(found), 1, f"{seq} is bound once")
        return found[0]

    def overridden(self, widget, key, mods=Qt.KeyboardModifier.NoModifier, text=""):
        """Whether `widget` claims the key before application shortcuts."""
        ev = QKeyEvent(QEvent.Type.ShortcutOverride, key, mods, text)
        ev.ignore()
        widget.event(ev)
        return ev.isAccepted()

    def test_shift_r_captures_the_whole_monitor_directly(self):
        o = self.o
        with mock.patch.object(overlay_module.QTimer, "singleShot") as later:
            self.action("Shift+R").trigger()
        self.assertFalse(o._selecting, "no selection drag")
        self.assertTrue(o._grabbing)
        screen = o._target_screen
        with mock.patch.object(type(screen), "grabWindow", self.fake_grab(QRect(o.rect()))):
            later.call_args[0][1]()
        self.assertIsNotNone(o.capture)
        s = o.capture.size()
        self.assertEqual((round(s.width()), round(s.height())), (o.width(), o.height()))
        self.assertIn("Shift+R", o.full_capture_btn.toolTip())

    def test_shift_delete_clears_all_and_undo_restores(self):
        o = self.o
        self.capture(QRect(300, 300, 600, 400))
        self.draw_line((700, 500), (800, 500))
        self.draw_line((700, 550), (800, 550))
        self.action("Shift+Del").trigger()
        self.assertEqual(len(o.history), 0)
        o.undo()
        self.assertEqual(len(o.history), 2)

    def test_m_toggles_the_margin_and_keeps_its_settings(self):
        o = self.o
        self.capture(QRect(300, 300, 600, 400))
        o.set_margin_linked(False)
        o.set_margin_side("right", 150)
        o.set_margin_color("#224466")
        before = (list(o.margins), o.margin_color, o.margin_opacity)
        self.action("M").trigger()
        self.assertFalse(o.margin_enabled)
        self.action("M").trigger()
        self.assertTrue(o.margin_enabled)
        self.assertEqual((o.margins, o.margin_color, o.margin_opacity), before)

    def test_shift_b_cycles_the_backdrop_and_keeps_its_strength(self):
        o = self.o
        o._set_backdrop_opacity(35)
        seen = []
        for _ in range(4):
            self.action("Shift+B").trigger()
            seen.append(o.backdrop)
        self.assertEqual(seen, ["white", "black", "color", None], "the Color backdrop in its saved color too")
        self.assertAlmostEqual(o.backdrop_opacity, 0.35)

    def test_shortcuts_stay_out_of_text_and_number_entry(self):
        o = self.o
        o._set_mode("text")
        self.mouse("press", 600, 600)
        self.assertIsNotNone(o._text_edit)
        for key, mods, text in ((Qt.Key.Key_M, Qt.KeyboardModifier.NoModifier, "m"),
                                (Qt.Key.Key_B, Qt.KeyboardModifier.ShiftModifier, "B"),
                                (Qt.Key.Key_R, Qt.KeyboardModifier.ShiftModifier, "R"),
                                (Qt.Key.Key_Delete, Qt.KeyboardModifier.ShiftModifier, "")):
            self.assertTrue(self.overridden(o, key, mods, text), f"typing claims {text or key}")
        o._commit_text()
        entry = o.text_size_label.entry
        for key, mods, text in ((Qt.Key.Key_M, Qt.KeyboardModifier.NoModifier, "m"),
                                (Qt.Key.Key_Delete, Qt.KeyboardModifier.ShiftModifier, "")):
            self.assertTrue(self.overridden(entry, key, mods, text), f"the number entry claims {text or key}")

    def test_capture_items_left_the_more_menu(self):
        o = self.o
        self.assertFalse(hasattr(o, "capture_menu_btn") or hasattr(o, "snap_menu_btn"))
        for b in (o.capture_btn, o.full_capture_btn, o.snap_btn):
            self.assertIs(b.parentWidget(), o.panel, "one group on the toolbar")


if __name__ == "__main__":
    unittest.main()
