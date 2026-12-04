"""The approved interaction model (#37), end to end: one critique session
through the production paths, tools, regions and treatments, the library's
drawers, the one editing rule, Ctrl as Select, and the Export panel."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent, QMouseEvent  # noqa: E402

from crit_overlay import brush  # noqa: E402
from crit_overlay.library_panel import LibraryPanel  # noqa: E402
from tests.test_context_controls import LibraryCase  # noqa: E402
from tests.test_critique import GRAB_COLOR  # noqa: E402

APP = qt_env.app


class CritiqueSessionTests(LibraryCase):
    def ctrl_drag(self, a, b):
        o = self.o
        va, vb = self.view(*a), self.view(*b)
        left, ctrl = Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier

        def send(etype, handler, p, button, buttons):
            glob = QPointF(o.mapToGlobal(QPoint(int(p.x()), int(p.y()))))
            handler(QMouseEvent(etype, QPointF(p), glob, button, buttons, ctrl))

        send(QEvent.Type.MouseButtonPress, o.mousePressEvent, va, left, left)
        for i in range(1, 5):
            send(QEvent.Type.MouseMove, o.mouseMoveEvent, QPointF(va.x() + (vb.x() - va.x()) * i / 4,
                                                                 va.y() + (vb.y() - va.y()) * i / 4),
                 Qt.MouseButton.NoButton, left)
        send(QEvent.Type.MouseButtonRelease, o.mouseReleaseEvent, vb, left, Qt.MouseButton.NoButton)
        o.keyReleaseEvent(QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_Control, Qt.KeyboardModifier.NoModifier))

    def test_a_critique_session(self):
        o = self.o
        default_color = o.color.name()

        # A region, its treatments changed without redrawing it.
        o._set_mode("rect")
        self.drag_doc((40, 40), (160, 140))
        region = o.history.strokes[-1]
        o._set_fill(hatch="hatch")                      # just made, tool active: it takes it
        self.assertEqual(brush.hatch_of(o.history.strokes[-1]), "hatch")

        # A lasso spotlight; its own tool picks it with a click and reshapes it in place.
        o._set_mode("spotlight")
        o._set_spot(shape="lasso", dim=0.7)
        pts = [(400 + 60 * (i % 2), 80 + 12 * i) for i in range(10)] + [(380, 80)]
        v = [self.view(*p) for p in pts]
        self.mouse("press", v[0].x(), v[0].y())
        for q in v[1:]:
            self.mouse("move", q.x(), q.y())
        self.mouse("release", v[-1].x(), v[-1].y())
        spot = o.history.strokes[-1]
        self.assertTrue(brush.dims(spot) and spot.shape == "lasso")
        o._set_mode("rect")
        o._set_mode("spotlight")
        c = brush.shape_path(spot).boundingRect().center()
        self.click_doc(c.x(), c.y())
        self.assertTrue(brush.dims(o.selection), "a click picks the spotlight tool's own kind")
        o._set_spot(shape="ellipse")
        self.assertEqual(o.selection.shape, "ellipse")
        self.assertEqual(sum(brush.dims(s) for s in o.history), 1, "reshaped, not redrawn")

        # An instrument from the Instruments drawer; a drag over it draws another.
        panel = LibraryPanel(o)
        self.addCleanup(panel.popup.close)
        panel.show_at(o.library_btn)
        panel._set_drawer("instruments")
        proportion = next(e for e, row in panel.rows if row.text() == "Proportion")
        panel._pick(proportion)
        self.drag_doc((250, 40), (250, 360))
        n = len(o.history)
        self.drag_doc((250, 300), (320, 300))
        self.assertEqual(len(o.history), n + 1)
        o.undo()

        # A Crit note from its drawer.
        panel._set_drawer("notes")
        note = next(e for e, _row in panel.rows if e.get("kind") == "note")
        panel._pick(note)
        self.drag_doc((180, 300), (220, 260))
        tag = o.history.strokes[-1]
        self.assertEqual(tag.shape, "tag")

        # Ctrl: Select in any tool, then back to it.
        o._set_mode("measure")
        self.ctrl_drag((100, 40), (100, 80))
        self.assertEqual(o.mode, "measure")
        moved = next(s for s in o.history if s.shape == "rect")
        self.assertAlmostEqual(brush.local_rect(moved).top(), 80, delta=2)

        # The one editing rule: a picked region takes a color alone.
        o._set_mode("rect")
        self.click_doc(160, 120)
        self.assertEqual(o.selection.shape, "rect")
        o._set_color("#2a6fdb")
        self.assertEqual(o.selection.color.name(), "#2a6fdb")
        self.assertEqual(o.color.name(), default_color)

        # Export: every switch in the HUD's Export panel; the saved image as set.
        hud = o.canvas_strip
        hud._show_export_menu()
        self.addCleanup(hud.export_menu.close)
        if not o.kit_legend:
            hud.export_rows["legend"].click()
        self.assertTrue(o.kit_legend)
        plain = o.capture.image.size()
        shot = o.capture_export().toImage()
        d = o.capture.dpr
        self.assertGreater(shot.width() * shot.height(), plain.width() * plain.height(),
                           "the notes legend grows the saved image")
        far = shot.pixelColor(round(560 * d), round(380 * d))
        self.assertLess(far.green(), GRAB_COLOR.green(), "outside the spotlight: dimmed in the export")
        self.assertEqual(len(region.points), 2)
        self.assertIsNone(o.current, "every gesture ended cleanly")


if __name__ == "__main__":
    unittest.main()
