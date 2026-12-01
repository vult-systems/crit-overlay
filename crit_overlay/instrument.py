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

from . import analysis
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


def _sample_image(overlay, w, h):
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
    """The capture (or, without one, a placeholder scene) as a halftone in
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
    key = (id(cap.image) if cap is not None else None, cols, rows, round(region.x(), 4), round(region.y(), 4),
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
            pen = g.pen(max(1.0, g.thickness), True)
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
    """A view mode as a thumbnail of the capture in that mode, made by the
    real analysis code (analysis.apply) on a small copy. Without a capture,
    a tonal ramp in that mode."""

    _cache = {}

    def __init__(self, parent, overlay, mode, label, on_click):
        super().__init__(parent, on_click)
        self._o, self.mode, self.label = overlay, mode, label
        self.setFixedSize(70, 58)

    def _image(self, w, h):
        o = self._o
        steps = o.analysis.steps
        src = capture_thumb(o, w, h)
        key = (self.mode, id(src), w, h, steps)
        img = self._cache.get(key)
        if img is None:
            if len(self._cache) > 30:
                self._cache.clear()
            if src is None:
                src = QImage(w, h, QImage.Format.Format_RGB32)
                q = QPainter(src)
                grad = QLinearGradient(0, 0, w, 0)
                grad.setColorAt(0, QColor("#2b4a6a"))
                grad.setColorAt(0.5, QColor("#d9a066"))
                grad.setColorAt(1, QColor("#f3f1ec"))
                q.fillRect(0, 0, w, h, grad)
                q.end()
            adj = analysis.Adjustments()
            adj.mode, adj.steps = self.mode, steps
            img = self._cache[key] = src if self.mode == "original" else analysis.apply(src, adj)
        return img

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        dev = p.device()
        dpr = dev.devicePixelRatioF() if dev is not None else 1.0
        box = QRectF(1, 1, self.width() - 2, 40)
        img = self._image(max(1, round(box.width() * dpr)), max(1, round(box.height() * dpr)))
        sw, sh = box.width() * dpr, box.height() * dpr
        p.drawImage(box, img, QRectF((img.width() - sw) / 2, (img.height() - sh) / 2, sw, sh))
        on = self._checked
        p.setPen(QPen(QColor(P.active if on else P.border_strong), 2 if on else 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, 3, 3)
        p.setFont(sans(9, QFont.Weight.DemiBold if on else QFont.Weight.Normal))
        p.setPen(QColor(P.ink if on else P.ink_muted))
        p.drawText(QRectF(0, 43, self.width(), 14), Qt.AlignmentFlag.AlignCenter, self.label)
        p.end()


# -- critique tools -------------------------------------------------------------------------

class CritiqueDiagram(QWidget):
    """What the current critique tool will do, drawn from its settings and
    the capture itself:

    - Detail callout: the source region and its magnified copy at the real
      magnification, in the chosen shape (the magnified image clipped to
      it), with connector lines when they are on.
    - Spotlight: the capture with everything outside the spot dimmed by
      the real dim strength, in the chosen shape, soft-edged when set.
    - Numbered marker: the numbers placed so far and the next one waiting,
      in the chosen style, from the live numbering (undo, redo and a chosen
      start included)."""

    def __init__(self, parent, overlay, tool=None):
        super().__init__(parent)
        self._o = overlay
        self._tool = tool
        self.setFixedHeight(104)
        self.setMinimumWidth(212)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def tool(self):
        if self._tool:
            return self._tool
        from .models import CRITIQUE
        mode = self._o.mode
        return mode if mode in CRITIQUE else self._o._last_critique

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        {"callout": self._callout, "spotlight": self._spotlight, "marker": self._marker}[self.tool()](
            p, QRectF(self.rect()).adjusted(1, 1, -1, -1))
        p.end()

    @staticmethod
    def _shape(rect, kind):
        path = QPainterPath()
        if kind == "rect":
            path.addRoundedRect(rect, 3, 3)
        else:
            path.addEllipse(rect)
        return path

    def _callout(self, p, r):
        o = self._o
        P = theme.P
        mark = QColor(o.color)
        mag = max(1.0, float(o.callout_mag))
        kind = o.callout_shape
        art = QRectF(r)
        p.fillRect(art, QColor(P.surface_alt))
        halftone(p, art, o, 3.6, P.ink_subtle)
        # The magnified frame keeps its size; the region it shows shrinks as
        # the magnification grows. Inside, the same dot pitch over a smaller
        # region: features grow by the magnification.
        big = QRectF(art.right() - 108, art.top() + 8, 92, 64)
        src = QRectF(0, 0, big.width() / mag, big.height() / mag)
        src.moveCenter(QPointF(art.left() + art.width() * 0.24, art.top() + art.height() * 0.66))
        if o.callout_lines:
            pen = QPen(mark, 1.0)
            strokes.apply(pen, o.line_style)
            p.setPen(pen)
            p.drawLine(src.topRight(), big.topLeft() if kind == "rect" else QPointF(big.left() + 10, big.top() + 12))
            p.drawLine(src.bottomRight(), big.bottomLeft() if kind == "rect" else QPointF(big.center().x(),
                                                                                           big.bottom()))
        region = QRectF((src.left() - art.left()) / art.width(), (src.top() - art.top()) / art.height(),
                        src.width() / art.width(), src.height() / art.height())
        p.save()
        p.setClipPath(self._shape(big, kind))
        p.fillRect(big, QColor(P.surface))
        dark = QColor(P.surface).lightnessF() < 0.5
        halftone(p, big, o, 3.6, P.ink if dark else P.ink_muted, region)
        p.restore()
        for shape, w in ((src, 1.4), (big, 1.8)):
            pen = QPen(mark, w)
            strokes.apply(pen, o.line_style)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(self._shape(shape, kind))
        leader(p, QPointF(big.right() - 6, big.bottom() - 4), QPointF(big.right() + 2, r.bottom() - 10),
               QPointF(big.right() - 2, r.bottom() - 10), f"x{mag:.1f}", P.ink, right=False)

    def _spotlight(self, p, r):
        o = self._o
        P = theme.P
        art = QRectF(r)
        p.fillRect(art, QColor(P.surface_alt))
        halftone(p, art, o, 3.6, P.ink_subtle)
        spot = QRectF(art.center().x() - 40, art.center().y() - 28, 80, 56)
        hole = self._shape(spot, o.spot_shape)
        outside = QPainterPath()
        outside.addRect(art)
        p.save()
        p.setClipPath(outside.subtracted(hole))
        veil = QColor(P.surface_inset)
        veil.setAlphaF(0.25 + 0.7 * max(0.0, min(1.0, o.spot_dim)))   # the dim strength
        p.fillRect(art, veil)
        p.restore()
        if o.spot_edge:
            for i in range(1, 5):
                c = QColor(P.surface_inset)
                c.setAlphaF(0.18 * o.spot_dim * (5 - i) / 4)
                p.setPen(QPen(c, 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(self._shape(spot.adjusted(i, i, -i, -i), o.spot_shape))
        p.setPen(QPen(QColor(o.color), 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(hole)
        leader(p, QPointF(spot.right() - 4, spot.top() + 6), QPointF(spot.right() + 18, art.top() + 12),
               QPointF(spot.right() + 24, art.top() + 12), f"DIM {round(o.spot_dim * 100)}%", P.ink)

    def _marker(self, p, r):
        P, o = theme.P, self._o
        p.fillRect(r, QColor(P.surface_alt))
        halftone(p, r, o, 4.0, P.border_strong)
        nxt = max(1, int(o.marker_next))
        shown = list(range(max(1, nxt - 3), nxt))
        fill = QColor(o.color)
        ink = QColor("#1f1e1c" if fill.lightnessF() > 0.55 else "#ffffff")
        if o.marker_text == "light":
            ink = QColor("#ffffff")
        elif o.marker_text == "dark":
            ink = QColor("#111113")
        size = 28
        x = r.left() + 6
        cy = r.center().y() - 6
        for n in shown + [nxt]:
            box = QRectF(x, cy - size / 2, size, size)
            waiting = n == nxt
            if waiting:
                p.setPen(QPen(QColor(P.ink_subtle), 1.2, Qt.PenStyle.DotLine))
                p.setBrush(Qt.BrushStyle.NoBrush)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(fill)
            p.drawPath(self._shape(box, "rect" if o.marker_style == "square" else "ellipse"))
            p.setFont(mono(11, QFont.Weight.Bold, 0))
            p.setPen(QColor(P.ink_subtle) if waiting else ink)
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, str(n))
            x += size + 8
        # the sequence: a dotted path through the numbers, in order
        last = QPointF(r.left() + 6 + size / 2 + (len(shown)) * (size + 8), cy)
        leader(p, QPointF(last.x() + size / 2 - 2, cy - size / 2 + 4), QPointF(last.x() + size / 2 + 10, r.top() + 12),
               QPointF(last.x() + size / 2 + 16, r.top() + 12), f"NEXT {nxt:02d}", P.ink)
