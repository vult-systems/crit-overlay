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
  forward to it, or press and drag to scrub (through Overlay.undo / redo).
"""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import brush
from . import constants as C
from . import guides as guides_mod
from . import strokes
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
        if self._press_start is not None:      # while scrubbing: the window stays put
            start = self._press_start
            if not start <= done - 1 < start + self.WINDOW and done:
                start = max(0, min(done - 1, total - self.WINDOW)) if done - 1 < start else done - self.WINDOW
        return done, total, start, min(total, start + self.WINDOW)

    def sync(self):
        done, total, _s, _e = self._window()
        self.setToolTip(f"History: step {done} of {total}. Click a step to go back or forward to it"
                        if total else "History: nothing to undo yet")
        self.update()

    # Scrubbing: press and drag across the strip like a timeline. The window
    # is frozen at the press, so a step stays under the same place while
    # you drag; past either end the steps keep going (long histories). The
    # history moves only when the pointer reaches a new step, through
    # Overlay.undo / redo, so redo steps are kept until a new edit.
    _press_start = None
    _last_target = None

    def _target(self, x, start):
        done, undone = self._counts()
        i = start + int((x - 8 + self.STEP / 2) // self.STEP)
        return max(0, min(done + undone, i + 1))   # dot i is the state after step i + 1

    def _go_to(self, target):
        if target == self._last_target:
            return
        self._last_target = target
        o = self._o
        while len(o.history.undo_stack) > target and o.history.undo_stack:
            o.undo()
        while len(o.history.undo_stack) < target and o.history.redo_stack:
            o.redo()
        self.sync()

    def mousePressEvent(self, e):
        done, total, start, end = self._window()
        if not total or e.button() != Qt.MouseButton.LeftButton:
            return
        self._press_start = start
        self._last_target = None
        self._go_to(self._target(e.position().x(), start))
        e.accept()

    def mouseMoveEvent(self, e):
        if self._press_start is not None:
            self._go_to(self._target(e.position().x(), self._press_start))
            e.accept()

    def mouseReleaseEvent(self, e):
        self._press_start = None
        self._last_target = None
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


# -- capture thumbnails ---------------------------------------------------------------------

_thumbs = {}


def capture_thumb(overlay, w, h):
    """The capture scaled to cover w x h device px (cached per capture), or
    None without one."""
    cap = getattr(overlay, "capture", None)
    if cap is None:
        return None
    src = cap.image
    key = (id(src), w, h)
    img = _thumbs.get(key)
    if img is None:
        if len(_thumbs) > 24:
            _thumbs.clear()
        image = src.toImage() if hasattr(src, "toImage") else QImage(src)
        img = _thumbs[key] = image.scaled(QSize(w, h), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                          Qt.TransformationMode.SmoothTransformation)
    return img


def _placeholder(p, r):
    """Where a capture would be: a soft tonal field (no capture yet)."""
    g = QLinearGradient(r.topLeft(), r.bottomLeft())
    g.setColorAt(0, QColor(theme.P.surface_alt))
    g.setColorAt(1, QColor(theme.P.surface_inset))
    p.fillRect(r, g)


_tones = {}


def scene(w, h):
    """The designed stand-in artwork of the panel illustrations (D's sample
    scene): a warm-cool sky, a low sun and three dark hills. Original art,
    cached per size. Illustrations that explain a setting draw this, so
    they read the same whatever is on screen."""
    key = ("scene", w, h)
    img = _thumbs.get(key)
    if img is None:
        img = QImage(max(1, w), max(1, h), QImage.Format.Format_ARGB32_Premultiplied)
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        sky = QLinearGradient(0, 0, 0, h)
        sky.setColorAt(0, QColor("#2c3e57"))
        sky.setColorAt(0.6, QColor("#c98d63"))
        sky.setColorAt(1, QColor("#f1d9b5"))
        q.fillRect(QRectF(0, 0, w, h), sky)
        sun = QRadialGradient(QPointF(w * 0.68, h * 0.42), h * 0.25)
        sun.setColorAt(0, QColor(255, 236, 190, 255))
        sun.setColorAt(1, QColor(255, 236, 190, 0))
        q.fillRect(QRectF(0, 0, w, h), sun)
        q.setPen(Qt.PenStyle.NoPen)
        for x, y, r, c in ((0.22, 0.78, 0.30, "#3b2f3a"), (0.55, 0.88, 0.38, "#4a3b42"), (0.86, 0.82, 0.26, "#2f2830")):
            q.setBrush(QColor(c))
            q.drawEllipse(QPointF(w * x, h * y), w * r, h * r * 0.9)
        q.end()
        if len(_thumbs) > 24:
            _thumbs.clear()
        _thumbs[key] = img
    return img


def _sample_image(overlay, w, h):
    if overlay is None:
        return scene(w, h)
    img = capture_thumb(overlay, w, h)
    if img is not None:
        return img
    key = ("placeholder", w, h)
    img = _thumbs.get(key)
    if img is None:
        img = QImage(max(1, w), max(1, h), QImage.Format.Format_RGB32)
        q = QPainter(img)
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, QColor("#3c4a5a"))
        g.setColorAt(0.55, QColor("#c7a27a"))
        g.setColorAt(1, QColor("#2b2622"))
        q.fillRect(0, 0, w, h, g)
        q.end()
        _thumbs[key] = img
    return img


def halftone(p, rect, overlay, pitch, ink, region=None):
    """The capture (without one, a placeholder; with overlay None, the
    designed scene) as a halftone in
    `rect`: tone as dot size, `pitch` px between dots, dots in `ink`.
    `region` is the part of the image to show, normalized 0-1 (the whole
    image by default; a smaller region magnifies it). Sampling is cached
    per capture, grid and region, so repaints only draw dots."""
    cols = max(2, int(rect.width() / pitch))
    rows = max(2, int(rect.height() / pitch))
    region = region or QRectF(0, 0, 1, 1)
    light_ink = QColor(ink).lightnessF() > 0.5
    src_w = min(2400, max(2, round(cols / max(0.02, region.width()))))
    src_h = min(2400, max(2, round(rows / max(0.02, region.height()))))
    cap = getattr(overlay, "capture", None)
    key = (id(cap.image) if cap is not None else "scene" if overlay is None else None, cols, rows, round(region.x(), 4), round(region.y(), 4),
           round(region.width(), 4), round(region.height(), 4), light_ink)
    dots = _tones.get(key)
    if dots is None:
        if len(_tones) > 48:
            _tones.clear()
        img = _sample_image(overlay, src_w, src_h)
        ox = (img.width() - src_w) / 2 + region.x() * src_w
        oy = (img.height() - src_h) / 2 + region.y() * src_h
        sx, sy = region.width() * src_w / cols, region.height() * src_h / rows
        dots = []
        for r_ in range(rows):
            for c in range(cols):
                x = min(img.width() - 1, max(0, int(ox + (c + 0.5) * sx)))
                y = min(img.height() - 1, max(0, int(oy + (r_ + 0.5) * sy)))
                light = QColor(img.pixel(x, y)).lightnessF()
                amount = light if light_ink else 1.0 - light
                if amount > 0.06:
                    dots.append((c, r_, amount))
        _tones[key] = dots
    cw, ch = rect.width() / cols, rect.height() / rows
    p.save()
    p.setClipRect(rect, Qt.ClipOperation.IntersectClip)   # within any shape clip already set
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(ink))
    for c, r_, amount in dots:
        rad = min(cw, ch) * 0.56 * amount
        p.drawEllipse(QPointF(rect.left() + (c + 0.5) * cw, rect.top() + (r_ + 0.5) * ch), rad, rad)
    p.restore()


def leader(p, anchor, elbow, end, label, color, right=True):
    """A technical leader: a dot on the subject, an elbow, a mono label."""
    p.setPen(QPen(QColor(color), 1.0))
    p.drawLine(anchor, elbow)
    p.drawLine(elbow, end)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(anchor, 2.2, 2.2)
    f = mono(9, QFont.Weight.DemiBold, 0.4)
    p.setFont(f)
    p.setPen(QColor(color))
    w = p.fontMetrics().horizontalAdvance(label)
    p.drawText(QPointF(end.x() + 4 if right else end.x() - 4 - w, end.y() + 3.5), label)


def _draw_image(p, r, overlay):
    dev = p.device()
    dpr = dev.devicePixelRatioF() if dev is not None else 1.0
    img = capture_thumb(overlay, max(1, round(r.width() * dpr)), max(1, round(r.height() * dpr)))
    if img is None:
        _placeholder(p, r)
        return
    sw, sh = r.width() * dpr, r.height() * dpr
    p.drawImage(r, img, QRectF((img.width() - sw) / 2, (img.height() - sh) / 2, sw, sh))


class _Checkable(QWidget):
    """A painted widget that behaves like a checkable button for its panel:
    click() runs its action; setChecked/isChecked carry the state."""

    def __init__(self, parent, on_click):
        super().__init__(parent)
        self._on_click = on_click
        self._checked = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def isChecked(self):
        return self._checked

    def setChecked(self, on):
        if on != self._checked:
            self._checked = on
            self.update()

    def click(self):
        self._on_click()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.click()


# -- margin ---------------------------------------------------------------------------------

class MarginDiagram(QWidget):
    """The margin as a dimensioned diagram: the capture with its four bands,
    each labeled with its width. Drag an edge to size that side (all four
    while linked). Band thickness follows the width on a fixed square-root
    scale, so a drag is steady and the widest margin still fits."""

    IMG_W, IMG_H = 92, 54

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self._o = overlay
        self._drag = None
        self._hover = None
        self.setFixedHeight(136)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setToolTip("Drag an edge to size it (every side together while linked)")

    def _img(self):
        return QRectF((self.width() - self.IMG_W) / 2, (self.height() - self.IMG_H) / 2, self.IMG_W, self.IMG_H)

    def _bmax(self):
        img = self._img()
        return (img.left() - 6, img.top() - 6)   # horizontal, vertical room

    @staticmethod
    def _band(value, bmax):
        return bmax * (max(0, min(C.MARGIN_MAX_SIZE, value)) / C.MARGIN_MAX_SIZE) ** 0.5

    @staticmethod
    def _value(band, bmax):
        return C.MARGIN_MAX_SIZE * (max(0.0, min(bmax, band)) / bmax) ** 2

    def _outer(self):
        img = self._img()
        bh, bv = self._bmax()
        t, r, b, l = self._o.margins
        return img.adjusted(-self._band(l, bh), -self._band(t, bv), self._band(r, bh), self._band(b, bv))

    def _side_at(self, pos):
        o, grab = self._outer(), 7
        if not o.adjusted(-grab, -grab, grab, grab).contains(pos):
            return None
        d = {"top": abs(pos.y() - o.top()), "bottom": abs(pos.y() - o.bottom()),
             "left": abs(pos.x() - o.left()), "right": abs(pos.x() - o.right())}
        side = min(d, key=d.get)
        return side if d[side] <= grab else None

    def mousePressEvent(self, e):
        side = self._side_at(e.position())
        if side and e.button() == Qt.MouseButton.LeftButton:
            self._drag = side
            if not self._o.margin_enabled:
                self._o.set_margin_enabled(True)
            e.accept()

    def drag_to(self, side, pos):
        """Set `side` from a position in this widget (the drag itself)."""
        img = self._img()
        bh, bv = self._bmax()
        band = {"top": img.top() - pos.y(), "bottom": pos.y() - img.bottom(),
                "left": img.left() - pos.x(), "right": pos.x() - img.right()}[side]
        self._o.set_margin_side(side, round(self._value(band, bv if side in ("top", "bottom") else bh)))
        self.update()

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._drag is not None:
            self.drag_to(self._drag, pos)
            return
        side = self._side_at(pos)
        if side != self._hover:
            self._hover = side
            self.setCursor(Qt.CursorShape.SizeVerCursor if side in ("top", "bottom") else
                           Qt.CursorShape.SizeHorCursor if side else Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, e):
        self._drag = None

    def leaveEvent(self, e):
        self._hover = None
        self.update()

    def paintEvent(self, e):
        P, o = theme.P, self._o
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        img, outer = self._img(), self._outer()
        on = o.margin_enabled
        if on:
            fill = QColor(o.margin_color)
            fill.setAlphaF(max(0.25, o.margin_opacity))
            p.fillRect(outer, fill)
        p.setPen(QPen(QColor(P.ink if on else P.ink_subtle), 1, Qt.PenStyle.SolidLine if on else Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(outer)
        p.fillRect(img, QColor(P.surface_alt))
        halftone(p, img, o, 3.0, P.ink)
        p.setPen(QPen(QColor(P.border_strong), 1))
        p.drawRect(img)
        # widths inside their bands, in a color that reads on the margin color
        if on:
            label = QColor("#3b3a38" if QColor(o.margin_color).lightnessF() > 0.55 else "#f3f1ec")
        else:
            label = QColor(P.ink_subtle)
        t, r, b, l = o.margins
        p.setFont(mono(9, QFont.Weight.DemiBold, 0.2))
        p.setPen(label)
        for text, box in ((str(t), QRectF(img.left(), outer.top(), img.width(), img.top() - outer.top())),
                          (str(b), QRectF(img.left(), img.bottom(), img.width(), outer.bottom() - img.bottom())),
                          (str(l), QRectF(outer.left(), img.top(), img.left() - outer.left(), img.height())),
                          (str(r), QRectF(img.right(), img.top(), outer.right() - img.right(), img.height()))):
            if box.width() >= 14 and box.height() >= 10:
                p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        # edge handles: what you drag; the hovered or dragged one in the accent
        p.setPen(Qt.PenStyle.NoPen)
        live = self._drag or self._hover
        for side, c, horiz in (("top", QPointF(outer.center().x(), outer.top()), True),
                               ("bottom", QPointF(outer.center().x(), outer.bottom()), True),
                               ("left", QPointF(outer.left(), outer.center().y()), False),
                               ("right", QPointF(outer.right(), outer.center().y()), False)):
            hot = live is not None and (side == live or o.margin_linked)
            p.setBrush(QColor(P.active if hot else P.ink))
            p.drawRoundedRect(QRectF(c.x() - (9 if horiz else 2), c.y() - (2 if horiz else 9), 18 if horiz else 4,
                                     4 if horiz else 18), 2, 2)
        p.end()


# -- guides ---------------------------------------------------------------------------------

class GuideThumb(_Checkable):
    """A guide as a small dot-ruled thumbnail (production guide geometry);
    checkable like a button, for the guides panel."""

    def __init__(self, parent, kind, label, on_click):
        super().__init__(parent, on_click)
        self.kind, self.label = kind, label
        self.setFixedSize(68, 56)
        self.setToolTip(f"{label} (click again to turn it off)")

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        box = QRectF(1, 1, self.width() - 2, 38)
        on, enabled = self._checked, self.isEnabled()
        p.setPen(QPen(QColor(P.active if on else P.border_strong), 2 if on else 1))
        p.setBrush(QColor(P.surface_alt))
        p.drawRoundedRect(box, 4, 4)
        path = guides_mod.guide_path(self.kind, box.adjusted(5, 5, -5, -5), guides_mod.GuideSettings())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.ink if enabled else P.ink_disabled))
        for sub in path.toSubpathPolygons():
            sp = QPainterPath()
            sp.addPolygon(sub)
            length = sp.length()
            n = max(2, int(length / 3.2))
            for i in range(n + 1):
                p.drawEllipse(sp.pointAtPercent(sp.percentAtLength(min(length, i * 3.2))), 0.75, 0.75)
        p.setFont(sans(9, QFont.Weight.DemiBold if on else QFont.Weight.Normal))
        p.setPen(QColor(P.ink if on else P.ink_muted))
        p.drawText(QRectF(0, 41, self.width(), 14), Qt.AlignmentFlag.AlignCenter, self.label)
        p.end()


class GuidePreview(QWidget):
    """The chosen guide over the capture as it will draw: its geometry,
    color, width, opacity and settings (cells, spiral turn). Dotted while
    the guides are hidden (G)."""

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self._o = overlay
        self.setFixedHeight(104)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, e):
        P, g = theme.P, self._o.guides
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        cap = getattr(self._o, "capture", None)
        if cap is not None:
            s = cap.size()
            aspect = s.width() / max(1.0, s.height())
            w = min(r.width(), r.height() * aspect)
            h = w / aspect
            r = QRectF(r.center().x() - w / 2, r.center().y() - h / 2, w, h)
        p.fillRect(r, QColor(P.surface_alt))
        halftone(p, r, self._o, 3.4, P.ink_subtle)
        if g.kinds:
            pen = g.pen(max(0.5, g.thickness), True)
            if not g.visible:
                pen.setStyle(Qt.PenStyle.DotLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            for kind in guides_mod.KINDS:
                if kind in g.kinds:
                    p.drawPath(guides_mod.guide_path(kind, r, g))
        else:
            p.setFont(sans(10))
            p.setPen(QColor(P.ink_subtle))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, "Pick a guide below")
        p.setPen(QPen(QColor(P.border_strong), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(r)
        p.end()


# -- view mode ------------------------------------------------------------------------------

class ModeThumb(_Checkable):
    """A view mode as D's designed preview, never the capture: the
    interface explains the mode, the canvas shows it exactly (analysis.apply
    on the real image, unchanged).

    The three are one specimen plate: the same scene on the same dot grid
    (COLS across), on the panel's inset surface.

    - Original: the scene as a dot-matrix screen in its own colors, every
      dot the same size: the whole image, unaltered.
    - Grayscale: the scene as a halftone in ink, tone as dot size.
    - Value groups: D's flat bands from light to dark, one per group (the
      group count), as a notan reads, in the same dots."""

    BOX_H = 44
    COLS = 22

    def __init__(self, parent, overlay, mode, label, on_click):
        super().__init__(parent, on_click)
        self._o, self.mode, self.label = overlay, mode, label
        self.setFixedSize(70, 60)

    def bands(self):
        """The value groups preview's band lightnesses, light to dark."""
        n = max(2, int(self._o.analysis.steps))
        return [0.78 - k * 0.64 / (n - 1) for k in range(n)]

    def paint_preview(self, p, box):
        P = theme.P
        p.save()
        p.setClipRect(box)
        p.fillRect(box, QColor(P.surface_alt))
        cell = box.width() / self.COLS
        rows = max(2, int(box.height() / cell))
        if self.mode == "grayscale":
            halftone(p, box, None, cell, P.ink)
        else:
            if self.mode == "original":
                # The scene sampled once per dot: a COLS x rows image is
                # exactly one color per cell.
                src = scene(self.COLS, rows)
                color_at = lambda c, r: QColor(src.pixel(c, r))  # noqa: E731
            else:
                levels = self.bands()
                color_at = lambda c, r: QColor.fromHsvF(0, 0, levels[min(len(levels) - 1,  # noqa: E731
                                                                        r * len(levels) // rows)])
            ch = box.height() / rows
            rad = min(cell, ch) * 0.46
            p.setPen(Qt.PenStyle.NoPen)
            for r_ in range(rows):
                for c in range(self.COLS):
                    p.setBrush(color_at(c, r_))
                    p.drawEllipse(QPointF(box.left() + (c + 0.5) * cell, box.top() + (r_ + 0.5) * ch), rad, rad)
        p.restore()

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        box = QRectF(1, 1, self.width() - 2, self.BOX_H)
        self.paint_preview(p, box)
        on = self._checked
        p.setPen(QPen(QColor(P.active if on else P.border_strong), 2 if on else 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(box)
        p.setFont(sans(9, QFont.Weight.DemiBold if on else QFont.Weight.Normal))
        p.setPen(QColor(P.ink if on else P.ink_subtle))
        p.drawText(QRectF(1, box.bottom() + 3, self.width(), 13), Qt.AlignmentFlag.AlignLeft, self.label)
        p.end()


# -- critique tools -------------------------------------------------------------------------

def outline_pen(color, outline_px, style):
    """A critique frame's stroke in an illustration: the outline width
    (on-screen px) drawn to scale with the diagram (1.3 px at the default
    1.5), in the chosen line style (dots as wide as the line)."""
    pen = QPen(QColor(color), max(0.8, min(3.4, 0.85 + 0.3 * outline_px)))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    return strokes.apply(pen, style)


class CritiqueDiagram(QWidget):
    """D's technical illustration of the current critique tool, drawn from
    its settings over the designed scene (scene()), never the capture:

    - Detail callout: a small source ring and its magnified view at the
      real ratio, in the chosen shape, outline width and line style, the
      connector lines when on, and a leader with the zoom.
    - Spotlight: a dot field whose dot size is the dim strength, the spot
      left clear in the chosen shape, its edge outline when on, a leader
      with the dim.
    - Numbered marker: the numbers placed so far, in the chosen shape,
      appearance (dotted or solid outline, filled), outline width and
      number color, and the next one waiting (a faint ring of dots), from
      the live numbering (undo, redo and a chosen start included), and
      NEXT."""

    HEIGHTS = {"callout": 72, "spotlight": 66, "marker": 36}

    def __init__(self, parent, overlay, tool=None):
        super().__init__(parent)
        self._o = overlay
        self._tool = tool
        self.setFixedHeight(self.HEIGHTS[self.tool()])
        self.setMinimumWidth(200)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def tool(self):
        return self._tool or self._o.critique_tool()

    def sync(self):
        self.setFixedHeight(self.HEIGHTS[self.tool()])
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        {"callout": self._callout, "spotlight": self._spotlight, "marker": self._marker}[self.tool()](
            p, QRectF(self.rect()))
        p.end()

    @staticmethod
    def _shape(rect, kind, rounded=True):
        """rounded=False: a callout's rect, square-cornered like the canvas's,
        so the connectors meet its corners."""
        path = QPainterPath()
        if kind in ("rect", "square"):
            if rounded:
                path.addRoundedRect(rect, 3, 3)
            else:
                path.addRect(rect)
        else:
            path.addEllipse(rect)
        return path

    @staticmethod
    def _ring(c, radius):
        return QRectF(c.x() - radius, c.y() - radius, radius * 2, radius * 2)

    def _callout(self, p, r):
        o, P = self._o, theme.P
        st = o.critique_state()
        mag = max(1.0, float(st["callout_mag"]))
        kind = st["callout_shape"]
        style = st["line_style"]
        # D draws the view 1.5x the magnification (so 2x reads at a glance);
        # past what fits, the source ring shrinks instead.
        big_r = min(10 * mag * 1.5, (r.height() - 12) / 2)
        src_r = big_r / (mag * 1.5)
        s = QPointF(r.left() + 18, r.bottom() - 16)
        b = QPointF(r.center().x() + 18, r.top() + big_r + 8)
        outline = o.outline_for("callout")
        source, view = self._ring(s, src_r), self._ring(b, big_r)
        if st["callout_lines"]:
            # The canvas's own connector geometry: the outer tangents of the
            # two rings, or the edges joining the two rects' outer corners.
            pen = QPen(QColor(P.ink_subtle), 1.0, Qt.PenStyle.DashLine)
            if style != "solid":
                strokes.apply(pen, style)
            p.setPen(pen)
            for a, z in brush.connector_lines(kind, source, view):
                p.drawLine(a, z)
        p.save()
        p.setClipPath(self._shape(view.adjusted(3, 3, -3, -3), kind, rounded=False))
        p.fillRect(view, QColor(P.surface))
        halftone(p, view, None, 3.2, P.ink)
        p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(outline_pen(o.color, outline, style))
        for ring in (source, view):
            p.drawPath(self._shape(ring, kind, rounded=False))
        leader(p, QPointF(b.x() + big_r * 0.7, b.y() - big_r * 0.7), QPointF(b.x() + big_r + 6, b.y() - big_r - 2),
               QPointF(b.x() + big_r + 12, b.y() - big_r - 2), f"x{mag:.1f}", P.ink)

    def _spotlight(self, p, r):
        o, P = self._o, theme.P
        st = o.critique_state()
        dim = max(0.0, min(1.0, float(o.spot_dim)))
        c = r.center()
        rad = r.height() * 0.32
        rect = st["spot_shape"] == "rect"
        spot = QRectF(c.x() - rad * (1.25 if rect else 1.0), c.y() - rad, rad * (2.5 if rect else 2.0), rad * 2)
        hole = self._shape(spot, st["spot_shape"])
        field = QPainterPath()
        field.addRect(r)
        p.save()
        p.setClipPath(field.subtracted(hole))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.ink))
        step, dot = 4.2, 0.35 + 1.5 * dim       # dot size is the dim strength
        y = r.top() + 2
        while y < r.bottom():
            x = r.left() + 2
            while x < r.right():
                p.drawEllipse(QPointF(x, y), dot, dot)
                x += step
            y += step
        p.restore()
        if st["spot_edge"]:
            p.setPen(outline_pen(o.color, o.outline_for("spotlight"), st["spot_line"]))
        else:
            p.setPen(QPen(QColor(P.ink_subtle), 1.0, Qt.PenStyle.DotLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(hole)
        edge = QPointF(spot.center().x() + spot.width() * 0.36, spot.center().y() - spot.height() * 0.36)
        p.fillRect(QRectF(r.right() - 66, r.top(), 66, 16), QColor(P.surface))
        leader(p, edge, QPointF(r.right() - 64, r.top() + 8), QPointF(r.right() - 58, r.top() + 8),
               f"DIM {round(dim * 100)}%", P.ink)

    def _marker(self, p, r):
        P, o = theme.P, self._o
        st = o.critique_state()
        nxt = max(1, int(o.marker_next))
        shown = list(range(max(1, nxt - 3), nxt))
        fill = QColor(o.color)
        look = st["marker_look"]
        # Auto: contrasting on a filled marker, the marker's color on an
        # outlined one (brush.marker_text_color).
        ink = QColor("#1f1e1c" if fill.lightnessF() > 0.55 else "#ffffff") if look == "filled" else QColor(fill)
        if st["marker_text"] == "light":
            ink = QColor("#ffffff")
        elif st["marker_text"] == "dark":
            ink = QColor("#111113")
        kind = "square" if st["marker_style"] == "square" else "circle"
        for i, n in enumerate(shown + [nxt]):
            c = QPointF(r.left() + 14 + i * 34, r.center().y())
            box = self._ring(c, 12)
            waiting = n == nxt
            if waiting:
                # D's waiting marker: a faint ring of dots.
                path = self._shape(box, kind)
                length = path.length()
                count = max(8, int(length / 4.5))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(P.ink_subtle))
                for k in range(count):
                    p.drawEllipse(path.pointAtPercent(k / count), 1.0, 1.0)
            elif look == "filled":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(fill)
                p.drawPath(self._shape(box, kind))
            else:
                pen = outline_pen(fill, st["marker_outline"], look)
                inset = pen.widthF() / 2
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(self._shape(box.adjusted(inset, inset, -inset, -inset), kind))
            p.setFont(mono(11 if n < 100 else 9, QFont.Weight.Bold, 0))
            p.setPen(QColor(P.ink_subtle) if waiting else ink)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, str(n))
        f = QFont(theme.FONT_FAMILY)
        f.setPixelSize(9)
        f.setWeight(QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
        p.setFont(f)
        p.setPen(QColor(P.ink_subtle))
        p.drawText(QPointF(r.right() - 64, r.center().y() - 3), "NEXT")
        p.setFont(mono(14, QFont.Weight.Medium, 0.3))
        p.setPen(QColor(P.ink))
        p.drawText(QPointF(r.right() - 64, r.center().y() + 13), f"{nxt:02d}")
