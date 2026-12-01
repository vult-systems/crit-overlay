"""Composition guides for critique: grid, rule of thirds, golden ratio,
golden spiral, center lines and diagonals.

Each guide is a QPainterPath in the captured image's own coordinates, so it
stays on the image through zoom, pan, mirroring and export. Shown on screen
only, unless "Include in export" is on.

Kept free of Overlay state so it can be unit-tested directly.
"""

import math

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainterPath, QPen, QTransform

from . import palettes, strokes

PHI = (1 + math.sqrt(5)) / 2
KINDS = ("grid", "thirds", "golden", "spiral", "center", "diagonals")
LABELS = {"grid": "Grid", "thirds": "Rule of thirds", "golden": "Golden ratio", "spiral": "Golden spiral",
          "center": "Center lines", "diagonals": "Diagonals"}


# Amber 400, the drawing default too: one warm critique color.
DEFAULT_COLOR = palettes.get("amber", 400).lower()


class GuideSettings:
    __slots__ = ("kinds", "visible", "color", "opacity", "thickness", "divisions", "spiral_turn",
                 "include_in_export", "style", "spacing")

    def __init__(self):
        self.kinds = set()          # the guide that is on (one at most), or empty
        self.visible = True         # G hides and shows them all
        self.color = DEFAULT_COLOR
        self.opacity = 0.8
        self.thickness = strokes.DEFAULT_WIDTH   # screen px (image px in an export); a dot's diameter
        self.divisions = 4          # grid cells per side
        self.spiral_turn = 0        # 0-3: which corner the spiral winds into
        self.include_in_export = True  # applies only while a guide is shown
        self.style = "dotted"       # strokes.STYLES: dotted by default, solid on request
        self.spacing = strokes.DEFAULT_SPACING   # dotted: dot spacing in dot diameters

    def shown(self):
        return self.visible and bool(self.kinds)

    def pen(self, width, cosmetic):
        c = QColor(self.color)
        c.setAlphaF(max(0.05, min(1.0, self.opacity)))
        pen = QPen(c, width)
        pen.setCosmetic(cosmetic)
        return strokes.apply(pen, self.style if self.style in ("solid", "dotted") else "solid", self.spacing)


def _lines(path, rect, fractions, vertical=True, horizontal=True):
    for f in fractions:
        if vertical:
            x = rect.left() + rect.width() * f
            path.moveTo(x, rect.top())
            path.lineTo(x, rect.bottom())
        if horizontal:
            y = rect.top() + rect.height() * f
            path.moveTo(rect.left(), y)
            path.lineTo(rect.right(), y)


def spiral_path(turns=12):
    """A golden spiral with its squares, in the unit golden rectangle
    (0, 0, PHI, 1), winding toward its right-hand side."""
    path = QPainterPath()
    x, y, w, h = 0.0, 0.0, PHI, 1.0
    arc = QPainterPath()
    for i in range(turns):
        d = i % 4
        if d == 0:    # square on the left
            s = h
            path.addRect(QRectF(x, y, s, s))
            if i == 0:
                arc.moveTo(x, y + s)
            arc.arcTo(QRectF(x, y, 2 * s, 2 * s), 180, -90)
            x, w = x + s, w - s
        elif d == 1:  # on top
            s = w
            path.addRect(QRectF(x, y, s, s))
            arc.arcTo(QRectF(x - s, y, 2 * s, 2 * s), 90, -90)
            y, h = y + s, h - s
        elif d == 2:  # on the right
            s = h
            path.addRect(QRectF(x + w - s, y, s, s))
            arc.arcTo(QRectF(x + w - 2 * s, y - s, 2 * s, 2 * s), 0, -90)
            w = w - s
        else:         # at the bottom
            s = w
            path.addRect(QRectF(x, y + h - s, s, s))
            arc.arcTo(QRectF(x, y + h - 2 * s, 2 * s, 2 * s), 270, -90)
            h = h - s
    return path, arc


def _spiral(rect, turn):
    """The spiral stretched over `rect`, upright or on its side to match the
    rect, flipped to wind into one of four corners."""
    squares, arc = spiral_path()
    t = QTransform()
    portrait = rect.height() > rect.width()
    # Unit rect (0,0,PHI,1) to rect; on its side for a portrait image.
    t.translate(rect.left(), rect.top())
    if portrait:
        t.scale(rect.width(), rect.height() / PHI)
        t.translate(1, 0)
        t.rotate(90)
    else:
        t.scale(rect.width() / PHI, rect.height())
    flip = QTransform()
    if turn in (1, 3):
        flip.translate(PHI, 0)
        flip.scale(-1, 1)
    if turn in (2, 3):
        flip.translate(0, 1)
        flip.scale(1, -1)
    m = flip * t
    out = QPainterPath()
    out.addPath(m.map(squares))
    out.addPath(m.map(arc))
    return out


def guide_path(kind, rect, settings):
    """One guide over `rect` (the image, in its own coordinates)."""
    path = QPainterPath()
    if kind == "grid":
        n = max(2, int(settings.divisions))
        _lines(path, rect, [i / n for i in range(1, n)])
    elif kind == "thirds":
        _lines(path, rect, (1 / 3, 2 / 3))
    elif kind == "golden":
        _lines(path, rect, (1 - 1 / PHI, 1 / PHI))
    elif kind == "center":
        _lines(path, rect, (0.5,))
    elif kind == "diagonals":
        path.moveTo(rect.topLeft())
        path.lineTo(rect.bottomRight())
        path.moveTo(rect.topRight())
        path.lineTo(rect.bottomLeft())
    elif kind == "spiral":
        path = _spiral(rect, settings.spiral_turn)
    return path


def paint(painter, rect, settings, width, cosmetic=True):
    """Every enabled guide over `rect` in the painter's coordinates. With
    cosmetic, `width` is in screen pixels whatever the zoom."""
    if not settings.shown():
        return
    painter.save()
    painter.setPen(settings.pen(width, cosmetic))
    painter.setBrush(QColor(0, 0, 0, 0))
    painter.setClipRect(rect)
    for kind in KINDS:
        if kind in settings.kinds:
            painter.drawPath(guide_path(kind, rect, settings))
    painter.restore()

