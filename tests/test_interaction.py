"""Canvas interaction: the object-aware eraser, multi-selection and moving
freehand drawings."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402

from crit_overlay.models import Stroke, TextStyle  # noqa: E402
from tests.test_critique import CritiqueCase  # noqa: E402

APP = qt_env.app


class EraserTests(CritiqueCase):
    def erase(self, a, b, size=10):
        o = self.o
        o._set_mode("eraser")
        o._set_size(size)
        o._set_smoothing(0)
        self.drag_doc(a, b, steps=12)

    def draw(self, mode, a, b):
        o = self.o
        o._set_mode(mode)
        if mode == "marker":
            self.click_doc(*a)
        else:
            self.drag_doc(a, b)
        return o.history.strokes[-1]

    def test_structured_objects_go_whole_on_contact(self):
        o = self.o
        made = {
            "rect": self.draw("rect", (40, 40), (140, 100)),
            "ellipse": self.draw("ellipse", (180, 40), (280, 100)),
            "line": self.draw("line", (320, 70), (420, 70)),
            "arrow": self.draw("arrow", (460, 40), (560, 100)),
            "marker": self.draw("marker", (80, 200), None),
            "spotlight": self.draw("spotlight", (180, 160), (260, 240)),
            "callout": self.draw("callout", (320, 280), (350, 310)),
        }
        text = Stroke(QColor("red"), 24, 1.0, shape="text")
        text.font = TextStyle("IBM Plex Sans")
        text.text = "Note"
        text.points = [(QPointF(470, 200), 0.65)]
        o.history.commit(text)
        o._rebuild_canvas()
        made["text"] = text
        for name, (a, b) in {
            "rect": ((90, 30), (90, 50)),              # across the top edge
            "ellipse": ((230, 30), (230, 50)),
            "line": ((370, 60), (370, 80)),
            "arrow": ((505, 60), (515, 80)),
            "marker": ((80, 195), (80, 205)),
            "spotlight": ((220, 200), (222, 202)),     # inside the lit region
            "callout": ((335, 295), (336, 296)),       # inside the source region
            "text": ((480, 210), (482, 212)),
        }.items():
            with self.subTest(name=name):
                target = made[name]
                before = len(o.history.undo_stack)
                self.erase(a, b)
                self.assertFalse(o.history.contains(target), f"{name} removed whole")
                self.assertEqual(len(o.history.undo_stack), before + 1, "one gesture, one undo step")
                o.undo()
                self.assertTrue(o.history.contains(target), "undo brings it back")
                o.redo()
                self.assertFalse(o.history.contains(target))
                o.undo()

    def test_the_box_alone_is_not_contact(self):
        o = self.o
        rect = self.draw("rect", (40, 40), (240, 200))
        self.erase((120, 100), (160, 140))        # well inside an outline-only rectangle
        self.assertTrue(o.history.contains(rect))
        o._set_mode("rect")
        o._set_fill(on=True)
        filled = self.draw("rect", (300, 40), (500, 200))
        self.erase((380, 100), (420, 140))        # inside a filled one: it is drawn there
        self.assertFalse(o.history.contains(filled))

    def test_drawings_erase_partly_and_one_gesture_is_one_step(self):
        o = self.o
        o._set_mode("brush")
        o._set_size(12)
        self.drag_doc((40, 300), (400, 300), steps=12)
        drawing = o.history.strokes[-1]
        a = self.draw("rect", (100, 60), (200, 120))
        b = self.draw("line", (300, 60), (400, 60))
        steps = len(o.history.undo_stack)
        # One gesture through both objects and the drawing.
        o._set_mode("eraser")
        o._set_size(16)
        o._set_smoothing(0)
        va, vb, vc = self.view(150, 60), self.view(350, 60), self.view(350, 320)
        self.mouse("press", va.x(), va.y())
        for t in range(1, 13):
            self.mouse("move", va.x() + (vb.x() - va.x()) * t / 12, va.y())
        for t in range(1, 13):
            self.mouse("move", vb.x(), vb.y() + (vc.y() - vb.y()) * t / 12)
        self.mouse("release", vc.x(), vc.y())
        self.assertFalse(o.history.contains(a) or o.history.contains(b))
        self.assertTrue(o.history.contains(drawing), "a drawing is never removed whole")
        self.assertTrue(o.history.strokes[-1].eraser)
        self.assertEqual(len(o.history.undo_stack), steps + 1)
        self.assertNotEqual(self.shown(350, 300)[:3], self.shown(100, 300)[:3], "erased where it passed")
        self.assertEqual(self.shown(100, 300)[:3], (255, 0, 0), "and only there")
        o.undo()
        self.assertTrue(o.history.contains(a) and o.history.contains(b))
        self.assertEqual(self.shown(350, 300)[:3], (255, 0, 0))


if __name__ == "__main__":
    unittest.main()
