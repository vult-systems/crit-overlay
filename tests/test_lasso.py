"""Freehand regions: lasso selection, the Lasso shape (fill and outline
of its own) and lasso spotlights."""

import math
import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402

from crit_overlay import brush  # noqa: E402
from crit_overlay import selection as sel_mod  # noqa: E402
from tests.test_critique import CritiqueCase  # noqa: E402

APP = qt_env.app


def loop(cx, cy, rx, ry, n=36):
    return [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]


class LassoTests(CritiqueCase):
    def draw(self, pts):
        v = [self.view(*p) for p in pts]
        self.mouse("press", v[0].x(), v[0].y())
        for q in v[1:]:
            self.mouse("move", q.x(), q.y())
        self.mouse("release", v[-1].x(), v[-1].y())

    def test_lasso_shape_with_its_own_fill_and_outline(self):
        o = self.o
        o._set_mode("lasso")
        o.shape_fill.update(on=True, color="#3a4fd1", opacity=0.5, outline=False)
        self.draw(loop(250, 200, 120, 80))
        st = o.history.strokes[-1]
        self.assertEqual(st.shape, "lasso")
        self.assertGreater(len(st.points), 20, "every drag point, not two corners")
        self.assertEqual(QColor(st.extra["fill"]).name(), "#3a4fd1")
        self.assertFalse(brush.has_outline(st))
        self.assertTrue(sel_mod.hit(st, QPointF(250, 200), 2), "hit anywhere inside its fill")
        # Resizing scales the whole outline.
        r = brush.local_rect(st)
        bigger = sel_mod.resized(st, "br", QPointF(r.right() + r.width(), r.bottom() + r.height()))
        rb = brush.local_rect(bigger)
        self.assertAlmostEqual(rb.width(), 2 * r.width(), delta=1)
        self.assertEqual(len(bigger.points), len(st.points))

    def test_a_tiny_lasso_is_not_kept(self):
        o = self.o
        o._set_mode("lasso")
        self.draw(loop(250, 200, 1, 1, 8))
        self.assertEqual(len(o.history), 0)

    def test_lasso_spotlight_dims_outside_the_line(self):
        o = self.o
        o._set_mode("spotlight")
        o._set_spot(shape="lasso")
        self.draw(loop(300, 200, 100, 70))
        st = o.history.strokes[-1]
        self.assertEqual((st.shape, brush.dims(st)), ("lasso", True), "a lasso region that dims")
        path, _strength = brush.spotlight_mask([st], o.capture.image_rect(), 0.6)
        self.assertFalse(path.contains(QPointF(300, 200)), "inside: not dimmed")
        self.assertTrue(path.contains(QPointF(300 + 95, 200 + 65)), "the box's corner, outside the line: dimmed")

    def test_lasso_selection_catches_what_it_surrounds(self):
        o = self.o
        o._set_mode("ellipse")
        self.drag_doc((100, 100), (140, 140))
        self.drag_doc((400, 100), (440, 140))
        inside = o.history.strokes[0]
        o._set_mode("select")
        o._set_select_shape("lasso")
        # An L-shaped loop around the first only (a rectangle over both
        # corners would catch the second too).
        self.draw([(60, 60), (200, 60), (200, 180), (60, 180), (60, 60)])
        self.assertEqual(o.selected(), [inside])
        o._set_select_shape("rect")
        self.assertEqual(o.select_shape, "rect")

    def test_lasso_selection_tests_a_line_not_its_box(self):
        o = self.o
        o._set_mode("line")
        self.drag_doc((100, 100), (400, 400))
        o._set_mode("select")
        o._set_select_shape("lasso")
        self.draw(loop(370, 130, 25, 25))      # inside the line's box, far from the line
        self.assertEqual(o.selected(), [])
        self.draw(loop(250, 250, 25, 25))      # across the line
        self.assertEqual(len(o.selected()), 1)

    def test_moving_a_rotatable_shape_repaints_its_rotation_handle(self):
        o = self.o
        o._set_mode("rect")
        self.drag_doc((200, 200), (300, 260))
        st = o.history.strokes[-1]
        area = o._stroke_window_rect(st)
        top = self.view(250, 200)
        knob = top.y() - o._ROTATE_HANDLE_PX
        self.assertLessEqual(area.top(), knob - 6, "the stem and knob above the box")


if __name__ == "__main__":
    unittest.main()
