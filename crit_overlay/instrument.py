"""The Technical Instrument controls: small painted widgets that show a
setting as a graph or diagram and change it in place. Each reads the
overlay's real state when it paints and changes it only through the
overlay's own setters, so behavior (undo, settings, saving) stays where it
is. Colors come from the theme's palette as they paint.

- PressureGraph: every pressure response curve on one graph (the real
  curves: output = pressure ** C.PRESSURE_CURVES[name]), the chosen one
  emphasized; click near a curve to choose it.
- HistoryStrip: the undo history beside Undo and Redo, as dots: done
  steps filled, the current one glowing, undone ones open. Long histories
  show a window around the current step. Click a dot to go back or
  forward to it (through Overlay.undo / redo).
"""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import constants as C
from . import theme


def mono(px, weight=QFont.Weight.Medium, spacing=0.3):
    f = QFont(theme.MONO_FAMILY)
    f.setPixelSize(px)
    f.setWeight(weight)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def sans(px, weight=QFont.Weight.Normal):
    f = QFont(theme.FONT_FAMILY)
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def glow(p, c, radius, color):
    """The soft status dot: a palette color fading out."""
    g = QRadialGradient(c, radius)
    base = QColor(color)
    for stop, alpha in ((0.0, 255), (0.45, 210), (1.0, 0)):
        col = QColor(base)
        col.setAlpha(alpha)
        g.setColorAt(stop, col)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawEllipse(c, radius, radius)


class PressureGraph(QWidget):
    """The pressure response curves together; the chosen one in ink and
    heavier, the others light. Click near a curve to choose it."""

    LABELS = {"soft": "Soft", "normal": "Normal", "firm": "Firm"}

    def __init__(self, parent, get, set_):
        super().__init__(parent)
        self._get, self._set = get, set_
        self.setFixedHeight(92)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Pen pressure response: click near a curve to use it")

    def _box(self):
        return QRectF(22, 6, self.width() - 22 - 86, self.height() - 22)

    @staticmethod
    def _y(t, gamma):
        return t ** gamma

    def mousePressEvent(self, e):
        box = self._box()
        pos = e.position()
        t = max(0.0, min(1.0, (pos.x() - box.left()) / box.width()))
        v = max(0.0, min(1.0, (box.bottom() - pos.y()) / box.height()))
        name = min(C.PRESSURE_CURVES, key=lambda n: abs(self._y(t, C.PRESSURE_CURVES[n]) - v))
        self._set(name)
        self.update()

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        box = self._box()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.border_strong))
        for gx in range(1, 4):
            for gy in range(1, 4):
                p.drawEllipse(QPointF(box.left() + box.width() * gx / 4, box.top() + box.height() * gy / 4), 0.9, 0.9)
        p.setPen(QPen(QColor(P.ink_muted), 1))
        p.drawLine(box.bottomLeft(), box.bottomRight())
        p.drawLine(box.bottomLeft(), box.topLeft())
        current = self._get()
        for name, gamma in sorted(C.PRESSURE_CURVES.items(), key=lambda kv: kv[0] == current):
            on = name == current
            path = QPainterPath()
            for i in range(49):
                t = i / 48
                pt = QPointF(box.left() + t * box.width(), box.bottom() - self._y(t, gamma) * box.height())
                path.moveTo(pt) if i == 0 else path.lineTo(pt)
            p.setPen(QPen(QColor(P.ink if on else P.ink_subtle), 2.0 if on else 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        p.setFont(mono(8))
        p.setPen(QColor(P.ink_subtle))
        p.drawText(QPointF(box.left(), self.height() - 3), "PEN")
        p.save()
        p.translate(9, box.top() + 22)
        p.rotate(-90)
        p.drawText(QPointF(-22, 0), "INK")
        p.restore()
        x = box.right() + 12
        p.setFont(sans(11, QFont.Weight.DemiBold))
        p.setPen(QColor(P.ink))
        p.drawText(QPointF(x, box.top() + 12), self.LABELS.get(current, current))
        p.setFont(mono(10))
        p.setPen(QColor(P.ink_muted))
        p.drawText(QPointF(x, box.top() + 30), f"y = x^{C.PRESSURE_CURVES.get(current, 1.0):.1f}")
        p.setFont(sans(10))
        p.setPen(QColor(P.ink_subtle))
        others = [self.LABELS[n] for n in C.PRESSURE_CURVES if n != current]
        p.drawText(QPointF(x, box.top() + 50), " · ".join(others))
        p.end()


class HistoryStrip(QWidget):
    """The undo history as a strip of dots beside Undo and Redo.

    Done steps are filled, the current step glows in the active color,
    undone (redo) steps are open rings. At most WINDOW steps show; a
    longer history shows the window around the current step, with a faint
    tail dot at a side that has more. Click a dot to undo or redo to it."""

    WINDOW = 9
    STEP = 7.0

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self._o = overlay
        self.setFixedSize(QSize(round(self.WINDOW * self.STEP + 16), theme.M.tool_button))
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _counts(self):
        h = self._o.history
        return len(h.undo_stack), len(h.redo_stack)

    def _window(self):
        done, undone = self._counts()
        total = done + undone
        start = max(0, min(done - self.WINDOW + 2, total - self.WINDOW))
        return done, total, start, min(total, start + self.WINDOW)

    def sync(self):
        done, total, _s, _e = self._window()
        self.setToolTip(f"History: step {done} of {total}. Click a step to go back or forward to it"
                        if total else "History: nothing to undo yet")
        self.update()

    def mousePressEvent(self, e):
        done, total, start, end = self._window()
        if not total:
            return
        i = start + int((e.position().x() - 8 + self.STEP / 2) // self.STEP)
        target = max(0, min(total, i + 1))        # dot i is the state after step i + 1
        o = self._o
        while len(o.history.undo_stack) > target and o.history.undo_stack:
            o.undo()
        while len(o.history.undo_stack) < target and o.history.redo_stack:
            o.redo()
        self.sync()

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        done, total, start, end = self._window()
        cy = self.height() / 2 - 4
        if not total:
            p.setPen(QPen(QColor(P.ink_disabled), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for i in range(3):
                p.drawEllipse(QPointF(8 + i * self.STEP, cy), 1.6, 1.6)
        for i in range(start, end):
            c = QPointF(8 + (i - start) * self.STEP, cy)
            if i < done - 1:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(P.ink))
                p.drawEllipse(c, 2.0, 2.0)
            elif i == done - 1:
                glow(p, c, 5.0, P.active)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(P.active))
                p.drawEllipse(c, 2.2, 2.2)
            else:
                p.setPen(QPen(QColor(P.ink_subtle), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(c, 1.8, 1.8)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.ink_disabled))
        if start > 0:
            p.drawEllipse(QPointF(2, cy), 1.0, 1.0)
        if end < total:
            p.drawEllipse(QPointF(8 + (end - start) * self.STEP, cy), 1.0, 1.0)
        if total:
            p.setFont(mono(8, QFont.Weight.Medium, 0.2))
            p.setPen(QColor(P.ink_subtle))
            p.drawText(QRectF(0, cy + 6, self.width(), 12), Qt.AlignmentFlag.AlignCenter, f"{done} / {total}")
        p.end()
