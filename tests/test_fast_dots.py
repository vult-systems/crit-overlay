"""Dotted lines drawn as placed dots (strokes.draw_path): the same dots
where Qt's dasher puts them, without its cost on long curves."""

import math
import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen  # noqa: E402

from crit_overlay import strokes  # noqa: E402

APP = qt_env.app


def curve():
    path = QPainterPath(QPointF(20, 100))
    path.cubicTo(QPointF(80, 0), QPointF(200, 200), QPointF(280, 60))
    return path


def render(fast):
    img = QImage(300, 200, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(strokes.apply(QPen(QColor("red"), 2.0), "dotted", 2.6))
    if fast:
        strokes.draw_path(p, curve())
    else:
        p.drawPath(curve())
    p.end()
    return img


class FastDotsTests(unittest.TestCase):
    def test_dots_are_one_period_apart_along_the_path(self):
        path = QPainterPath(QPointF(0, 0))
        path.lineTo(QPointF(100, 0))
        dots = strokes.dot_centers(path, 10.0)
        self.assertEqual([round(d.x(), 6) for d in dots], [float(x) for x in range(0, 101, 10)])
        ring = QPainterPath()
        ring.addEllipse(QPointF(0, 0), 50, 50)
        n = len(strokes.dot_centers(ring, 5.0))
        self.assertAlmostEqual(n, 2 * math.pi * 50 / 5, delta=2)

    def test_same_ink_as_qt_dasher(self):
        slow, fast = render(False), render(True)
        diff = ink_slow = 0
        for y in range(0, 200, 2):
            for x in range(0, 300, 2):
                a, b = slow.pixelColor(x, y).alpha(), fast.pixelColor(x, y).alpha()
                ink_slow += a > 60
                diff += (a > 60) != (b > 60)
        self.assertGreater(ink_slow, 40)
        self.assertLess(diff, ink_slow * 0.35, "dots in the same places, the same size")

    def test_solid_and_dashed_pens_and_fills_go_to_qt_unchanged(self):
        for style in ("solid", "dashed"):
            pen = strokes.apply(QPen(QColor("red"), 2.0), style)
            self.assertFalse(strokes.is_dotted(pen), style)
        img = QImage(60, 60, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        p.setPen(strokes.apply(QPen(QColor("red"), 2.0), "dotted"))
        p.setBrush(QColor("blue"))
        path = QPainterPath()
        path.addRect(10, 10, 40, 40)
        strokes.draw_path(p, path)
        p.end()
        self.assertEqual(img.pixelColor(30, 30), QColor("blue"), "the fill under the dots")
        self.assertEqual(p.isActive(), False)


if __name__ == "__main__":
    unittest.main()
