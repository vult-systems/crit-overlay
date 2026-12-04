"""A long critique session stays light: committed annotations render and
lay out their labels once, a canvas rebuild reuses them, and replaced
captures don't stay in memory. (tests/perf_bench.py times the same.)"""

import gc
import unittest
import weakref
from unittest import mock

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QRect  # noqa: E402

from crit_overlay import brush  # noqa: E402
from crit_overlay import crit_kinds as ck  # noqa: E402
from tests.test_context_controls import LibraryCase  # noqa: E402

APP = qt_env.app


class SustainedTests(LibraryCase):
    def fill(self):
        o = self.o
        o._set_mode("rect")
        self.drag_doc((40, 40), (120, 100))
        o._set_mode("lasso")
        pts = [(300 + 60 * (i % 2), 80 + 10 * i) for i in range(12)]
        v = [self.view(*p) for p in pts]
        self.mouse("press", v[0].x(), v[0].y())
        for q in v[1:]:
            self.mouse("move", q.x(), q.y())
        self.mouse("release", v[-1].x(), v[-1].y())
        o.use_preset(o.library().get("proportion"))
        self.drag_doc((500, 40), (500, 400))
        o.use_preset(o.library().get("taper"))
        self.drag_doc((600, 100), (800, 160))
        self.assertEqual(len(o.history), 4)

    def test_undo_reuses_every_unchanged_annotation(self):
        o = self.o
        self.fill()
        o._rebuild_canvas()
        real = brush.render_shape_layer
        with mock.patch.object(brush, "render_shape_layer", side_effect=real) as rendered:
            o.undo()
            o._rebuild_canvas()
        self.assertEqual(rendered.call_count, 0, "the three left are reused, not re-rendered")

    def test_labels_are_laid_out_once_per_instrument(self):
        o = self.o
        self.fill()
        o.repaint()
        real = ck.all_labels
        with mock.patch.object(ck, "all_labels", side_effect=real) as laid_out:
            for _ in range(5):
                o.repaint()
        self.assertEqual(laid_out.call_count, 0, "not on every frame")

    def test_a_replaced_capture_is_let_go(self):
        o = self.o
        self.fill()
        first = weakref.ref(o.history.strokes[-1])
        for _ in range(2):   # the previous capture is kept for Ctrl+Z: one level
            self.capture(QRect(0, 0, 400, 300))
            self.drag_doc((20, 20), (60, 60))
        o.repaint()
        gc.collect()
        self.assertIsNone(first(), "nothing holds the old capture's annotations")


if __name__ == "__main__":
    unittest.main()
