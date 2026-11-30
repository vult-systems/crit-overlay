"""Rotating shapes and text (exp/shape-tools prototype)."""

import math
import unittest
from unittest import mock

from tests import qt_env  # noqa: F401  must come before other PySide6 imports

from PySide6.QtCore import QPointF, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402

from crit_overlay import brush  # noqa: E402
from crit_overlay import overlay as overlay_mod  # noqa: E402
from crit_overlay import selection as sel_mod  # noqa: E402
from crit_overlay.models import Stroke, TextStyle  # noqa: E402
from tests.test_select import CTRL, SelectCase  # noqa: E402

APP = qt_env.app


def rect_stroke(a=(100, 100), b=(300, 200)):
    s = Stroke(QColor("red"), 6, 1, shape="rect")
    s.points = [(QPointF(*a), 0.65), (QPointF(*b), 0.65)]
    return s


def text_stroke(text="Turn me", at=(400, 300), size=30):
    s = Stroke(QColor("red"), size, 1, shape="text")
    s.font = TextStyle("IBM Plex Sans")
    s.text = text
    s.points = [(QPointF(*at), 0.65)]
    return s


def close(a, b, delta=0.01):
    return abs(a.x() - b.x()) <= delta and abs(a.y() - b.y()) <= delta


class RotationGeometryTests(unittest.TestCase):
    def test_rotate_about_visual_center(self):
        for s in (rect_stroke(), text_stroke()):
            c = sel_mod.center(s)
            r = sel_mod.rotated(s, 90)
            self.assertEqual(r.rotation, 90)
            self.assertTrue(close(sel_mod.center(r), c), s.shape)
            # A 90 degree turn swaps the box's width and height on the canvas.
            b0, b1 = sel_mod.bounds(s), sel_mod.bounds(r)
            self.assertAlmostEqual(b1.width(), b0.height(), delta=0.01)

    def test_hit_and_handles_follow_rotation(self):
        s = sel_mod.rotated(rect_stroke(), 90)  # 200x100 box now stands 100x200 around (200, 150)
        self.assertTrue(sel_mod.hit(s, QPointF(150, 60), 2), "rotated left edge, now on top")
        self.assertFalse(sel_mod.hit(s, QPointF(100, 150), 2), "where the unrotated edge was")
        h = sel_mod.handles(s, rotate_distance=20)
        self.assertTrue(close(h["tl"], QPointF(250, 50)))
        self.assertTrue(close(h["rotate"], QPointF(270, 150)), "rotation handle turns with the box")

    def test_angles_normalize_and_snap(self):
        self.assertEqual(sel_mod.normalize_angle(270), -90)
        self.assertEqual(sel_mod.normalize_angle(-180), 180)
        self.assertEqual(sel_mod.normalize_angle(-0.0), 0.0)
        self.assertEqual(sel_mod.snap_angle(37), 30)
        self.assertEqual(sel_mod.snap_angle(38), 45)

    def test_resize_after_rotation_keeps_opposite_corner(self):
        for s in (sel_mod.rotated(rect_stroke(), 30), sel_mod.rotated(text_stroke(), -40)):
            h = sel_mod.handles(s)
            fixed = h["tl"]
            # Drag the bottom-right corner outward along the box's diagonal.
            grow = QPointF(h["br"].x() + (h["br"].x() - fixed.x()) * 0.5, h["br"].y() + (h["br"].y() - fixed.y()) * 0.5)
            r = sel_mod.resized(s, "br", grow)
            nh = sel_mod.handles(r)
            self.assertTrue(close(nh["tl"], fixed), f"{s.shape}: opposite corner stays")
            self.assertTrue(close(nh["br"], grow, 0.05), f"{s.shape}: corner follows the pointer")
            self.assertEqual(r.rotation, s.rotation)

    def test_rotated_text_wraps_from_side_handle(self):
        s = sel_mod.rotated(text_stroke("one two three four"), 60)
        h = sel_mod.handles(s)
        target = h["l"] + (h["r"] - h["l"]) * 0.45
        r = sel_mod.resized(s, "r", target)
        self.assertEqual(r.size, s.size, "glyphs keep their size")
        self.assertGreater(brush.text_rect(r).height(), brush.text_rect(s).height(), "it wraps")
        self.assertTrue(close(sel_mod.handles(r)["tl"], h["tl"]), "top-left stays")

    def test_erasures_rotate_with_the_annotation(self):
        s = rect_stroke()
        eraser = Stroke(QColor("black"), 10, 1, eraser=True)
        s.erasures = ((eraser, brush.local_transform(s)),)
        spot = QPointF(200, 100)  # erased on the top edge
        r = sel_mod.rotated(s, 90)
        moved = r.erasures[0][1].map(spot)
        expected = brush.local_transform(r).map(spot)  # same local point, rotated
        self.assertTrue(close(moved, expected))

    def test_typing_into_rotated_text_keeps_anchor(self):
        s = sel_mod.rotated(text_stroke("ab"), 45)
        anchor = brush.local_transform(s).map(s.points[0][0])
        s.text = "abcdefgh"
        self.assertTrue(close(brush.local_transform(s).map(s.points[0][0]), anchor))


class RotationInteractionTests(SelectCase):
    def rotate_handle(self):
        return sel_mod.handles(self.o.selection, self.o._rotate_distance())["rotate"]

    def turn(self, degrees, steps=6, release=True):
        """Drag the rotation handle `degrees` around the selection's center."""
        o = self.o
        c = sel_mod.center(o.selection)
        start = self.rotate_handle()
        a0 = math.atan2(start.y() - c.y(), start.x() - c.x())
        radius = math.hypot(start.x() - c.x(), start.y() - c.y())
        self.mouse("press", start.x(), start.y())
        for i in range(1, steps + 1):
            a = a0 + math.radians(degrees) * i / steps
            self.mouse("move", c.x() + radius * math.cos(a), c.y() + radius * math.sin(a))
        if release:
            a = a0 + math.radians(degrees)
            self.mouse("release", c.x() + radius * math.cos(a), c.y() + radius * math.sin(a))

    def test_drag_rotation_handle_is_one_undo_step(self):
        o = self.o
        rect = self.make_rect()
        self.click(300, 200)
        center = sel_mod.center(rect)
        steps = len(o.history.undo_stack)
        self.turn(50)
        self.assertAlmostEqual(o.selection.rotation, 50, delta=1.0)  # test pointer: whole pixels
        self.assertTrue(close(sel_mod.center(o.selection), center, 0.05), "turns about its center")
        self.assertEqual(len(o.history.undo_stack), steps + 1)
        self.assertEqual(o.angle_field.value(), round(o.selection.rotation))
        o.undo()
        self.assertIs(o.history.strokes[-1], rect)

    def test_shift_snaps_and_esc_cancels(self):
        o = self.o
        rect = self.make_rect()
        self.click(300, 200)
        with mock.patch.object(overlay_mod.QApplication, "keyboardModifiers", return_value=Qt.KeyboardModifier.ShiftModifier):
            self.turn(37)
        self.assertEqual(o.selection.rotation, 30)
        rotated = o.selection
        self.turn(80, release=False)
        self.assertIsNotNone(o._floating)
        o._escape()
        self.mouse("release", 0, 0)
        self.assertIs(o.history.strokes[-1], rotated, "Esc put it back")
        self.assertIsNot(rotated, rect)

    def test_angle_field_and_reset(self):
        o = self.o
        self.make_rect()
        self.click(300, 200)
        self.assertFalse(o.angle_field.isHidden() and o.angle_field.testAttribute(
            Qt.WidgetAttribute.WA_WState_ExplicitShowHide))
        steps = len(o.history.undo_stack)
        for v in (10, 20, 35):
            o.angle_field.setValue(v)
        self.assertEqual(o.selection.rotation, 35)
        self.assertEqual(len(o.history.undo_stack), steps + 1, "scrubbing is one undo step")
        self.assertTrue(o.angle_reset.isEnabled())
        o.angle_field.open_popup()
        o.angle_reset.click()
        self.assertFalse(o.angle_field.popup.isVisible())
        self.assertEqual(o.selection.rotation, 0)
        self.assertFalse(o.angle_reset.isEnabled())

    def test_lines_have_no_rotation_handle(self):
        o = self.o
        o._set_mode("line")
        self.drag((200, 500), (400, 500))
        o._set_mode("select")
        self.click(300, 500)
        self.assertNotIn("rotate", sel_mod.handles(o.selection, o._rotate_distance()))
        self.assertEqual(o._props_context(), "select_line")

    def test_double_click_edits_rotated_text(self):
        o = self.o
        text = self.make_text("hello world")
        turned = sel_mod.rotated(text, 90)
        o.history.replace(text, turned)
        o._rebuild_canvas()
        # A point inside "hello", near its start, in the text's own frame.
        r = brush.text_rect(turned)
        inside = brush.local_transform(turned).map(QPointF(r.left() + r.width() * 0.12, r.center().y()))
        self.click(inside.x(), inside.y())
        self.assertIs(o.selection, turned)
        self.click(inside.x(), inside.y())
        self.assertIsNotNone(o._text_edit, "double-click edits rotated text")
        self.assertLessEqual(o._editor.caret, 3, "caret lands where clicked, not mirrored")
        self.keypress(Qt.Key.Key_Home)
        self.type(">")
        self.keypress(Qt.Key.Key_Return, CTRL)
        edited = o.history.strokes[-1]
        self.assertEqual(edited.text, ">hello world")
        self.assertEqual(edited.rotation, 90)

    def test_rotated_rect_in_full_resolution_export(self):
        o = self.o
        self.capture(QRect(50, 60, 600, 500))
        o._set_mode("rect")
        a = o.capture.to_view(QPointF(100, 100))
        b = o.capture.to_view(QPointF(300, 200))
        self.drag((a.x(), a.y()), (b.x(), b.y()))
        o._set_mode("select")
        rect = o.history.strokes[-1]
        o._set_selection(rect)
        o._set_rotation(90)
        img = o.capture_export().toImage()

        def red(x, y):
            c = img.pixelColor(round(x * o.capture.dpr), round(y * o.capture.dpr))
            return c.red() > 200 and c.green() < 60

        self.assertTrue(red(200, 50), "the rotated top edge, in image pixels")
        self.assertFalse(red(200, 100), "not the old top edge")


if __name__ == "__main__":
    unittest.main()
