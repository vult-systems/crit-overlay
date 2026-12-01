"""Canvas interaction: the object-aware eraser, multi-selection and moving
freehand drawings."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter  # noqa: E402

from crit_overlay import brush, brushes  # noqa: E402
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


class SelectCase(CritiqueCase):
    def shift_mouse(self, kind, x, y):
        o = self.o
        etype, handler, button, buttons = {
            "press": (QEvent.Type.MouseButtonPress, o.mousePressEvent, Qt.MouseButton.LeftButton,
                      Qt.MouseButton.LeftButton),
            "move": (QEvent.Type.MouseMove, o.mouseMoveEvent, Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton),
            "release": (QEvent.Type.MouseButtonRelease, o.mouseReleaseEvent, Qt.MouseButton.LeftButton,
                        Qt.MouseButton.NoButton),
        }[kind]
        o._last_tablet_time = 0.0
        glob = QPointF(o.mapToGlobal(QPoint(int(x), int(y))))
        handler(QMouseEvent(etype, QPointF(x, y), glob, button, buttons, Qt.KeyboardModifier.ShiftModifier))

    def shift_click_doc(self, x, y):
        v = self.view(x, y)
        self.shift_mouse("press", v.x(), v.y())
        self.shift_mouse("release", v.x(), v.y())

    def shift_drag_doc(self, a, b, steps=4):
        va, vb = self.view(*a), self.view(*b)
        self.shift_mouse("press", va.x(), va.y())
        for i in range(1, steps + 1):
            self.shift_mouse("move", va.x() + (vb.x() - va.x()) * i / steps, va.y() + (vb.y() - va.y()) * i / steps)
        self.shift_mouse("release", vb.x(), vb.y())

    def shape(self, mode, a, b):
        o = self.o
        o._set_mode(mode)
        self.drag_doc(a, b)
        return o.history.strokes[-1]

    def drawing(self, a, b, size=10):
        o = self.o
        o._set_mode("brush")
        o._set_size(size)
        o._set_smoothing(0)
        self.drag_doc(a, b, steps=12)
        return o.history.strokes[-1]


class MultiSelectTests(SelectCase):
    def test_shift_click_marquee_and_clearing(self):
        o = self.o
        r1 = self.shape("rect", (40, 40), (120, 100))
        r2 = self.shape("rect", (200, 40), (280, 100))
        line = self.shape("line", (40, 200), (280, 200))
        d = self.drawing((40, 300), (280, 300))
        o._set_mode("select")
        self.click_doc(80, 40)                       # r1's top edge
        self.assertIs(o.selection, r1)
        self.shift_click_doc(240, 40)                # add r2
        self.assertEqual(o.selected(), [r1, r2])
        self.assertEqual(o._props_context(), "select_group")
        self.shift_click_doc(80, 40)                 # remove r1 again
        self.assertEqual(o.selected(), [r2])
        self.assertIs(o.selection, r2)
        self.click_doc(400, 250)                     # empty canvas clears
        self.assertEqual(o.selected(), [])
        self.drag_doc((20, 180), (300, 220))         # a marquee over the line only
        self.assertEqual(o.selected(), [line])
        self.shift_drag_doc((20, 280), (300, 320))   # Shift+marquee adds the drawing
        self.assertEqual(o.selected(), [line, d])
        self.drag_doc((20, 20), (300, 320))          # a fresh marquee takes everything it touches
        self.assertEqual(o.selected(), [r1, r2, line, d])

    def test_move_and_delete_together_as_single_steps(self):
        o = self.o
        r = self.shape("rect", (40, 40), (120, 100))
        e = self.shape("ellipse", (200, 40), (280, 100))
        o._set_mode("select")
        self.drag_doc((20, 20), (300, 120))
        self.assertEqual(o.selected(), [r, e])
        steps = len(o.history.undo_stack)
        self.drag_doc((80, 40), (130, 90))           # grab r's edge: both move
        moved = o.selected()
        self.assertEqual(len(o.history.undo_stack), steps + 1, "one undo step")
        for old, new in zip((r, e), moved):
            self.assertAlmostEqual(new.points[0][0].x() - old.points[0][0].x(), 50, delta=1)
            self.assertAlmostEqual(new.points[0][0].y() - old.points[0][0].y(), 50, delta=1)
        self.assertEqual([s.shape for s in o.history], ["rect", "ellipse"], "stacking kept")
        o.undo()
        self.assertTrue(o.history.contains(r) and o.history.contains(e))
        o.redo()
        o._set_selected(list(o.history))
        o.delete_selection()
        self.assertEqual(len(o.history), 0)
        o.undo()
        self.assertEqual(len(o.history), 2, "deleting them is one step too")

    def test_shared_properties_edit_every_member(self):
        o = self.o
        o._set_mode("rect")
        o._set_line_style("solid")
        self.shape("rect", (40, 40), (120, 100))
        o._set_mode("brush")                         # nothing just made any more
        o._set_mode("rect")
        o._set_line_style("dashed")
        self.shape("rect", (200, 40), (280, 100))
        o._set_mode("select")
        o._set_selected(list(o.history))
        self.assertEqual(set(o._props_for("select_group")), {"line_style", "outline", "opacity", "color", "fill"})
        self.assertFalse(any(b.isChecked() for b in o.line_style_btns.values()), "mixed styles: none checked")
        steps = len(o.history.undo_stack)
        o.outline_field.setValue(4)
        o.outline_field.setValue(5)
        o._set_line_style("dotted")
        o._set_color(QColor(0, 0, 255))
        o._set_opacity(40)
        a, b = o.selected()
        for st in (a, b):
            self.assertAlmostEqual(brush.line_width(st) * o._view_scale(), 5, places=6)
            self.assertEqual((brush.line_style(st), st.color.name(), st.opacity), ("dotted", "#0000ff", 0.4))
        self.assertEqual(len(o.history.undo_stack), steps + 4, "each edit one step, a scrub one step")
        self.assertTrue(o.line_style_btns["dotted"].isChecked())
        o.undo()
        o.undo()
        o.undo()
        o.undo()
        self.assertEqual([brush.line_style(st) for st in o.history], ["solid", "dashed"])

    def test_mixed_kinds_show_only_what_they_share(self):
        o = self.o
        r = self.shape("rect", (40, 40), (120, 100))
        o._set_opacity(60)
        d = self.drawing((40, 300), (280, 300))
        text = Stroke(QColor("red"), 24, 1.0, shape="text")
        text.font = TextStyle("IBM Plex Sans")
        text.text = "Note"
        text.points = [(QPointF(300, 200), 0.65)]
        o.history.commit(text)
        o._set_mode("select")
        o._set_selected([r, d, text])
        self.assertEqual(o._props_for("select_group"), ("opacity", "color"))
        shown = {n for n, w in o._props_sections.items() if not w.isHidden()}
        self.assertEqual(shown, {"opacity", "color"})
        self.assertEqual(o.opacity_value_label.text(), "MIXED", "different opacities")
        o._set_color(QColor(0, 255, 0))
        self.assertTrue(all(st.color.name() == "#00ff00" for st in o.selected()))


class DrawingMoveTests(SelectCase):
    def test_a_moved_drawing_is_the_same_pixels(self):
        o = self.o
        d = self.drawing((60, 200), (300, 240), size=14)
        dpr = o._canvas_dpr()
        before, origin = brushes.freehand_layer(d, dpr)
        o._set_mode("select")
        self.drag_doc((180, 220), (233.3, 251.7))
        moved = o.selection
        self.assertIsNot(moved, d)
        dx = moved.points[0][0].x() - d.points[0][0].x()
        self.assertAlmostEqual(dx * dpr, round(dx * dpr), places=6, msg="whole canvas pixels")
        after, origin2 = brushes.freehand_layer(moved, dpr)
        dy = moved.points[0][0].y() - d.points[0][0].y()

        def placed(pixmap, at):
            # The layer on one frame, as the canvas composites it.
            img = QImage(round(700 * dpr), round(500 * dpr), QImage.Format.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            img.fill(0)
            p = QPainter(img)
            p.drawPixmap(at, pixmap)
            p.end()
            return img
        a, b = placed(before, QPointF(origin) + QPointF(dx, dy)), placed(after, QPointF(origin2))
        diffs = [max(abs(((a.pixel(x, y) >> sh) & 255) - ((b.pixel(x, y) >> sh) & 255)) for sh in (0, 8, 16, 24))
                 for y in range(0, a.height()) for x in range(0, a.width()) if a.pixel(x, y) != b.pixel(x, y)]
        # The brush engine repaints it: at most one level on a few pixels
        # (its dab positions are floats), never resampled.
        self.assertLessEqual(max(diffs, default=0), 1)
        self.assertLess(len(diffs), 50)
        self.assertEqual((moved.brush, moved.dtimes, [pr for _, pr in moved.points]),
                         (d.brush, d.dtimes, [pr for _, pr in d.points]), "pressure and timing kept")
        # On the canvas and in the export alike.
        shot = o.capture_export().toImage()
        x, y = moved.points[len(moved.points) // 2][0].x(), moved.points[len(moved.points) // 2][0].y()
        self.assertEqual(shot.pixelColor(round(x * o.capture.dpr), round(y * o.capture.dpr)).getRgb()[:3], (255, 0, 0))
        o.undo()
        self.assertIs(o.history.strokes[-1], d)

    def test_an_erased_gap_travels_with_its_drawing(self):
        o = self.o
        d = self.drawing((60, 200), (300, 200), size=14)
        o._set_mode("eraser")
        o._set_size(20)
        self.drag_doc((180, 170), (180, 230), steps=8)   # cut it in two
        self.assertNotEqual(self.shown(180, 200)[:3], (255, 0, 0))
        o._set_mode("select")
        self.click_doc(100, 200)
        self.assertIs(o.selection, d)
        self.drag_doc((100, 200), (100, 280))
        self.assertNotEqual(self.shown(180, 280)[:3], (255, 0, 0), "the gap moved with it")
        self.assertEqual(self.shown(100, 280)[:3], (255, 0, 0))
        self.assertNotEqual(self.shown(100, 200)[:3], (255, 0, 0), "nothing left behind")
        o.undo()
        self.assertEqual(self.shown(100, 200)[:3], (255, 0, 0))
        self.assertNotEqual(self.shown(180, 200)[:3], (255, 0, 0), "undo: the gap where it was")


if __name__ == "__main__":
    unittest.main()
