"""Edges of the interaction model found in review (#37): treatments on the
region just made, a spotlight drawn as a lasso, reshaping a rotated one,
Ctrl's spring, Ctrl in the brush, the next region's settings, and the
HUD's Export chip."""

import unittest
from unittest import mock

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402

from crit_overlay import brush  # noqa: E402
from tests.test_context_controls import LibraryCase  # noqa: E402

APP = qt_env.app


class EdgeTests(LibraryCase):
    def ctrl_press_release(self, a, b=None):
        o = self.o
        b = b or a
        va, vb = self.view(*a), self.view(*b)
        left, ctrl = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier
        for etype, handler, p, button, buttons in (
                (QEvent.Type.MouseButtonPress, o.mousePressEvent, va, left, left),
                (QEvent.Type.MouseMove, o.mouseMoveEvent, vb, Qt.MouseButton.NoButton, left),
                (QEvent.Type.MouseButtonRelease, o.mouseReleaseEvent, vb, left, Qt.MouseButton.NoButton)):
            glob = QPointF(o.mapToGlobal(QPoint(int(p.x()), int(p.y()))))
            handler(QMouseEvent(etype, QPointF(p), glob, button, buttons, ctrl))

    def test_dim_on_then_off_on_the_region_just_drawn(self):
        o = self.o
        o._set_mode("rect")
        self.drag_doc((100, 100), (200, 180))
        o._set_fill(dim=True)
        self.assertTrue(brush.dims(o.history.strokes[-1]))
        o._set_fill(dim=False)
        self.assertFalse(brush.dims(o.history.strokes[-1]), "still the one the Shapes tool edits")

    def test_the_next_regions_settings_take_only_the_change(self):
        o = self.o
        o._set_mode("rect")
        self.drag_doc((100, 100), (200, 180))
        o._set_fill(hatch="cross")                 # the one just made, and the next
        o._set_mode("ellipse")
        before = dict(o.shape_fill)
        o._set_fill(opacity=0.6)
        changed = {k for k in before if before[k] != o.shape_fill[k]}
        self.assertEqual(changed, {"opacity"})

    def test_a_lasso_spotlight_dims_everything_while_drawn(self):
        o = self.o
        o._set_mode("spotlight")
        o._set_spot(shape="lasso")
        pts = [self.view(300 + 40 * (i % 2), 100 + 10 * i) for i in range(8)]
        self.mouse("press", pts[0].x(), pts[0].y())
        with mock.patch.object(o, "update", wraps=o.update) as update:
            for q in pts[1:]:
                self.mouse("move", q.x(), q.y())
        self.mouse("release", pts[-1].x(), pts[-1].y())
        self.assertTrue(any(not c.args for c in update.call_args_list), "a whole-window repaint")

    def test_a_rotated_spotlight_keeps_its_place_as_a_lasso(self):
        o = self.o
        o._set_mode("spotlight")
        self.drag_doc((100, 100), (300, 180))
        o._set_mode("select")
        o._set_selection(o.history.strokes[-1])
        o._set_rotation(40)
        before = brush.local_transform(o.selection).map(brush.shape_path(o.selection)).boundingRect()
        o._set_spot(shape="lasso")
        lasso = o.selection
        after = brush.shape_path(lasso).boundingRect()
        self.assertAlmostEqual(after.width(), before.width(), delta=3)
        self.assertAlmostEqual(after.center().x(), before.center().x(), delta=3)
        self.assertEqual(lasso.rotation, 0.0)
        self.assertNotIn("rotation", o._props_for(o._props_context()), "a lasso turns with its points")

    def test_ctrls_spring_ends_with_focus_or_a_picked_tool(self):
        o = self.o
        o._set_mode("rect")
        self.drag_doc((100, 100), (200, 180))
        o._spring_select()                          # Ctrl down, its release lost
        o.focusOutEvent_reset_temporary()
        self.assertEqual(o.mode, "rect", "focus lost: back to the tool")
        o._spring_select()
        o._set_mode("text")                         # a tool picked explicitly
        self.assertIsNone(o._spring_from, "nothing to spring back to later")

    def test_ctrl_in_the_brush_paints_on_empty_canvas(self):
        o = self.o
        o._set_mode("rect")
        self.drag_doc((100, 100), (200, 180))
        o._set_mode("brush")
        self.ctrl_press_release((400, 300), (460, 340))
        self.assertEqual(o.mode, "brush")
        self.assertIsNone(o.history.strokes[-1].shape, "a stroke, Ctrl still held after Ctrl+Z")
        self.ctrl_press_release((150, 100))         # on the rectangle's edge: Select
        self.assertEqual(o.selection.shape if o.selection else None, None, "back to the brush, let go")

    def test_the_export_chip_needs_a_capture(self):
        o = self.o
        o.end_capture()
        o._sync_canvas_strip()
        self.assertTrue(o.canvas_strip.export_row.isHidden())


if __name__ == "__main__":
    unittest.main()
