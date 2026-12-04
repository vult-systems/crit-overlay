"""The tool rule (#37): in every drawing tool a drag draws something new,
over anything; a click on an annotation of the tool's own kind selects it
(its handles adjust it, its properties row edits it alone); Ctrl held is
Select until it is let go."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent, QMouseEvent  # noqa: E402

from crit_overlay import brush  # noqa: E402
from crit_overlay import selection as sel_mod  # noqa: E402
from tests.test_context_controls import LibraryCase  # noqa: E402

APP = qt_env.app
CTRL = Qt.KeyboardModifier.ControlModifier


class ToolRuleTests(LibraryCase):
    def tearDown(self):
        self.assertIsNone(self.o.current, "every gesture ended cleanly")
        super().tearDown()

    def ctrl_drag(self, a, b, steps=4):
        o = self.o
        va, vb = self.view(*a), self.view(*b)

        def send(etype, handler, p, button, buttons):
            glob = QPointF(o.mapToGlobal(QPoint(int(p.x()), int(p.y()))))
            handler(QMouseEvent(etype, QPointF(p), glob, button, buttons, CTRL))

        left = Qt.MouseButton.LeftButton
        send(QEvent.Type.MouseButtonPress, o.mousePressEvent, va, left, left)
        for i in range(1, steps + 1):
            send(QEvent.Type.MouseMove, o.mouseMoveEvent,
                 QPointF(va.x() + (vb.x() - va.x()) * i / steps, va.y() + (vb.y() - va.y()) * i / steps),
                 Qt.MouseButton.NoButton, left)
        send(QEvent.Type.MouseButtonRelease, o.mouseReleaseEvent, vb, left, Qt.MouseButton.NoButton)
        o.keyReleaseEvent(QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_Control, Qt.KeyboardModifier.NoModifier))

    def test_a_drag_over_anything_draws(self):
        o = self.o
        o._set_mode("rect")
        self.drag_doc((100, 100), (300, 250))
        first = o.history.strokes[0]
        self.drag_doc((150, 150), (250, 220))      # starts inside the first
        self.assertEqual(len(o.history), 2)
        self.assertIs(o.history.strokes[0], first, "the first is untouched")
        o.use_preset(o.library().get("proportion"))
        self.drag_doc((400, 40), (400, 360))
        inst = o.history.strokes[-1]
        self.drag_doc((400, 160), (500, 160))      # over its body (not a handle): a new one, not a move
        self.assertEqual(len(o.history), 4)
        self.assertTrue(o.history.contains(inst), "the instrument under the drag stays where it was")

    def test_a_click_selects_the_tools_own_kind_and_edits_it_alone(self):
        o = self.o
        o._set_mode("ellipse")
        self.drag_doc((100, 100), (260, 220))
        o._set_mode("brush")
        o._set_mode("rect")                        # another tool of the same kind
        default = o.color.name()
        self.click_doc(180, 100)                   # on its outline
        st = o.history.strokes[-1]
        self.assertIs(o.selection, st)
        self.assertEqual(o.mode, "rect", "the tool stays")
        self.assertEqual(len(o.history), 1, "a click draws nothing")
        o._set_color("#33aa77")
        self.assertEqual(o.history.strokes[-1].color.name(), "#33aa77")
        self.assertEqual(o.color.name(), default, "the next rectangle keeps its color")
        self.click_doc(500, 350)                   # empty canvas
        self.assertIsNone(o.selection)

    def test_the_picked_annotations_handles_adjust_it(self):
        o = self.o
        o._set_mode("rect")
        self.drag_doc((100, 100), (200, 200))
        self.drag_doc((300, 100), (380, 160))      # the one just made is not picked
        self.click_doc(100, 150)                   # pick the first
        st = o.selection
        corner = sel_mod.handles(st)["br"]
        self.drag_doc((corner.x(), corner.y()), (260, 260))
        self.assertEqual(len(o.history), 2, "resized, not a new one")
        rights = sorted(round(brush.local_rect(s).right()) for s in o.history.strokes)
        self.assertIn(260, rights, "its corner went where the handle was dragged")

    def test_other_kinds_are_left_to_select(self):
        o = self.o
        o._set_mode("rect")
        self.drag_doc((100, 100), (200, 200))
        o._set_mode("spotlight")
        self.click_doc(150, 100)                   # a rectangle is not a spotlight's own kind
        self.assertIsNone(o.selection)

    def test_a_marker_click_on_a_marker_selects_it(self):
        o = self.o
        o._set_mode("marker")
        self.click_doc(200, 200)
        self.click_doc(201, 201)                   # on the marker
        self.assertEqual(len(o.history), 1)
        self.assertIs(o.selection, o.history.strokes[0])
        self.click_doc(400, 300)                   # elsewhere: the next marker
        self.assertEqual(len(o.history), 2)

    def test_ctrl_is_select_until_it_is_let_go(self):
        o = self.o
        o._set_mode("rect")
        self.drag_doc((100, 100), (200, 200))
        o._set_mode("brush")
        self.ctrl_drag((150, 100), (250, 140))     # grab the outline and move it
        self.assertEqual(len(o.history), 1, "moved, nothing drawn")
        self.assertAlmostEqual(brush.local_rect(o.history.strokes[0]).left(), 200, delta=2)
        self.assertEqual(o.mode, "brush", "back to the brush when Ctrl is let go")
        o._set_mode("rect")
        self.ctrl_drag((250, 140), (260, 150))
        self.assertEqual(o.mode, "rect")
        self.assertIs(o.selection, o.history.strokes[0], "a shape stays selected in a shape tool")


if __name__ == "__main__":
    unittest.main()
