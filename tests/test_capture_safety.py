"""Critique work survives an accidental capture: R pressed while painting,
a stray click or drag after R, a new capture over annotated work. The
work is never discarded silently; Ctrl+Z brings the previous session
back once the new one has nothing left to undo."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QRect  # noqa: E402

from tests.test_critique import CritiqueCase  # noqa: E402

APP = qt_env.app


class CaptureSafetyTests(CritiqueCase):
    def annotate(self, n=3):
        o = self.o
        o._set_mode("rect") if "rect" in getattr(o, "shape_btns", {}) else o._set_mode("align")
        for i in range(n):
            self.drag_doc((40 + 60 * i, 40), (80 + 60 * i, 120))
        self.assertEqual(len(o.history), n)
        return o.capture

    def test_r_while_painting_is_ignored(self):
        o = self.o
        self.annotate(2)
        o._set_mode("align")
        a = self.view(300, 200)
        self.mouse("press", a.x(), a.y())
        self.mouse("move", a.x() + 40, a.y() + 10)
        o.begin_region_selection()          # R mid-stroke
        o.capture_full_monitor()            # Shift+R mid-stroke
        self.assertFalse(o._selecting)
        self.assertIsNotNone(o.capture, "the canvas stays")
        self.mouse("release", a.x() + 80, a.y() + 20)
        self.assertEqual(len(o.history), 3, "and the stroke completes")

    def test_a_click_after_r_keeps_the_work_for_undo(self):
        o = self.o
        cap = self.annotate(3)
        o.begin_region_selection()
        self.mouse("press", 500, 500)        # a tap, not a drag: full-monitor drawing
        self.mouse("release", 500, 500)
        self.assertIsNone(o.capture)
        o.undo()
        self.assertIs(o.capture, cap, "Ctrl+Z brings the capture back")
        self.assertEqual(len(o.history), 3, "with its annotations")

    def test_a_new_capture_over_annotated_work_can_be_undone(self):
        o = self.o
        cap = self.annotate(3)
        self.capture(QRect(200, 200, 300, 200))   # R and a drag: a new capture
        self.assertIsNot(o.capture, cap)
        self.assertEqual(len(o.history), 0)
        self.drag_doc((20, 20), (60, 60))         # one annotation on the new one
        o.undo()                                  # undoes it
        self.assertEqual(len(o.history), 0)
        o.undo()                                  # nothing left: the previous capture
        self.assertIs(o.capture, cap)
        self.assertEqual(len(o.history), 3)

    def test_rapid_r_keeps_one_selection_and_the_work(self):
        o = self.o
        cap = self.annotate(2)
        for _ in range(5):
            o.begin_region_selection()
        o._escape()                        # changed mind
        self.assertIs(o.capture, cap)
        self.assertEqual(len(o.history), 2)

    def test_the_restored_capture_shows_its_own_image(self):
        o = self.o
        cap = self.annotate(2)
        self.capture(QRect(200, 200, 300, 200))
        self.assertEqual(o._display_key[0], id(o.capture))
        o.undo()
        self.assertIs(o.capture, cap)
        self.assertEqual(o._display_key[0], id(cap), "the processed view and callout source follow it")


if __name__ == "__main__":
    unittest.main()
