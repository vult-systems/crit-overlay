"""Crit instruments (experimental, issue #37): annotation kinds for visual
critique shorthand, beyond lines and shapes.

Each kind is a Stroke shape with a few control points (stroke.points) and
its settings in stroke.extra (immutable values only: Stroke.copy shares
them). The existing machinery does the rest: drag to create, the live
preview, undo, select, move, handles, copy, the eraser and export. This
module gives each kind its geometry:

- measure   proportion: ticks (default), rod, frame or heads tall, every
            division its own handle
- angle     the angle between two arms, or a tilt from level
- flow      a directional curve: chevrons, an arrow, dashes
- gradient  a value, temperature or focus ramp from one point to another
- zone      an area marked with hatching, cross-hatching, stipple wear,
            material breakup or edge wear
- push      form correction: the current contour dotted, the corrected one
            drawn, arrows showing which way to push
- align     an alignment line through two points, across the image, or a
            measured segment with its angle
- tag       a short label on a leader: reusable shorthand ("SOFTEN",
            "TANGENT", a code), optionally with a note for the legend
- rhythm    spacing of repeated features against the average or a step
- taper     taper and thickness along a spine
- shape     freehand negative space, silhouette mass or contour
- plane     a plane break with hachures down the plane that turns away
- bevel     an edge's profile in a callout
- light     where a light comes from and the side of the form it lights

Geometry is drawn into the canvas with the stroke (so it flips with a
mirrored view and stays on the features it marks). Text never is: labels()
describes each label by an anchor in stroke coordinates and a direction,
and paint_labels() draws them in a separate pass, upright and reading
forwards, on the side the direction faces after the view's transform.

Kept free of Overlay state so it can be unit-tested directly.
"""

import math
import random

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap,
                           QPolygonF, QTransform)

from . import library as lib
from . import strokes
from . import theme

PR = 0.65   # brush.SHAPE_PRESSURE (kept local: brush imports this module)
PAPER = "#F6F3EC"
PAPER_INK = "#1F1E1C"


# -- small geometry helpers ------------------------------------------------------------------

def pt(st, i):
    return st.points[i][0]


def set_pt(st, i, p):
    st.points[i] = (QPointF(p), PR)


def _w(st):
    return max(0.05, st.size)


def _len(a, b):
    return math.hypot(b.x() - a.x(), b.y() - a.y())


def _unit(dx, dy):
    n = math.hypot(dx, dy)
    return (dx / n, dy / n) if n > 1e-9 else (1.0, 0.0)


def _lerp(a, b, t):
    return QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t)


def _dotted(color, w, spacing=2.6):
    return strokes.apply(QPen(QColor(color), w), "dotted", spacing)


def _draw_path(p, path):
    strokes.draw_path(p, path)


def _solid(color, w, flat=False):
    pen = QPen(QColor(color), w)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap if flat else Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


_HATCH_TILES = {}


def hatch_brush(painter, color, step, width, angle=45, cross=False):
    """A brush that fills with diagonal hatching `step` apart (stroke
    units), lines `width` thick, at the painter's device resolution. One
    fill with it replaces hundreds of lines clipped to a shape, which on a
    freehand outline cost hundreds of ms per repaint."""
    t = painter.worldTransform()
    sx = max(1e-6, math.hypot(t.m11(), t.m12()))
    dpr = painter.device().devicePixelRatioF() if painter.device() is not None else 1.0
    px = max(3, round(step * sx * dpr))   # the tile's side, in device pixels
    lw = max(0.6, width * sx * dpr)
    key = (QColor(color).rgba(), px, round(lw, 2), cross)
    tile = _HATCH_TILES.get(key)
    if tile is None:
        if len(_HATCH_TILES) > 64:
            _HATCH_TILES.clear()
        from PySide6.QtGui import QImage
        img = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        q.setPen(QPen(QColor(color), lw, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        for off in (-px, 0, px):   # seamless across tile edges
            q.drawLine(QPointF(off, px), QPointF(off + px, 0))
            if cross:
                q.drawLine(QPointF(off, 0), QPointF(off + px, px))
        q.end()
        tile = _HATCH_TILES[key] = QPixmap.fromImage(img)
    from PySide6.QtGui import QBrush
    brush = QBrush(tile)
    brush.setTransform(QTransform.fromScale(1 / (sx * dpr), 1 / (sx * dpr)))
    return brush


def _faint(color, a):
    c = QColor(color)
    c.setAlphaF(c.alphaF() * a)
    return c


def _head(p, tip, ux, uy, size):
    """An open arrowhead at `tip` pointing along (ux, uy)."""
    for side in (-1, 1):
        ang = math.atan2(-uy, -ux) + side * math.radians(30)
        p.drawLine(tip, QPointF(tip.x() + size * math.cos(ang), tip.y() + size * math.sin(ang)))


def _quad_through(a, c, b):
    """A quadratic curve from a to b that passes through c at its middle."""
    ctrl = QPointF(2 * c.x() - (a.x() + b.x()) / 2, 2 * c.y() - (a.y() + b.y()) / 2)
    path = QPainterPath(a)
    path.quadTo(ctrl, b)
    return path


def _constrain(start, end):
    """45-degree steps (Shift)."""
    dx, dy = end.x() - start.x(), end.y() - start.y()
    length = math.hypot(dx, dy)
    step = math.pi / 4
    ang = round(math.atan2(dy, dx) / step) * step
    return QPointF(start.x() + length * math.cos(ang), start.y() + length * math.sin(ang))


# -- labels ----------------------------------------------------------------------------------

class Label:
    """Text belonging to an instrument: drawn `dist` screen px from `at`
    (stroke coordinates) along `direction` (a stroke-space vector), aligned
    so it grows away from `at`. role: "num", "mark", "readout" or "title";
    `code`: a short code before the text, set in mono."""
    __slots__ = ("at", "text", "direction", "dist", "role", "code")

    def __init__(self, at, text, direction=(0.0, -1.0), dist=8.0, role="mark", code=""):
        self.at, self.text, self.direction, self.dist, self.role, self.code = (
            QPointF(at), text, direction, dist, role, code)


_ROLE = {"num": ("mono", 9, QFont.Weight.DemiBold, False), "mark": ("mono", 9, QFont.Weight.DemiBold, True),
         "readout": ("mono", 10, QFont.Weight.DemiBold, False), "title": ("sans", 11, QFont.Weight.DemiBold, False)}


def _font(kind, px, weight):
    f = QFont(theme.MONO_FAMILY if kind == "mono" else theme.FONT_FAMILY)
    f.setPixelSize(max(1, int(round(px))))
    f.setWeight(weight)
    if kind == "mono":
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.3 * px / 9)
    return f


class _LabelLook:
    """A label's fonts and size: everything but where it goes."""
    __slots__ = ("text", "code", "font", "code_font", "fm", "cw", "tw", "gap", "pad", "w", "h")

    def __init__(self, label, scale, plates):
        kind, px, weight, caps = _ROLE[label.role]
        self.font = _font(kind, px * scale, weight)
        self.text = label.text.upper() if caps else label.text
        self.code = label.code
        self.code_font = _font("mono", 10 * scale, QFont.Weight.Bold)
        self.fm = fm = QFontMetricsF(self.font)
        cm = QFontMetricsF(self.code_font)
        self.pad = (5 if plates else 0) * scale
        self.gap = 6 * scale if label.code and self.text else 0
        self.cw = cm.horizontalAdvance(label.code) if label.code else 0
        self.tw = fm.horizontalAdvance(self.text) if self.text else 0
        if plates:   # the code on its own colored part, the text on paper
            self.w = (self.cw + 2 * self.pad if label.code else 0) + (self.tw + 2 * self.pad if self.text else 0)
        else:
            self.w = self.cw + self.gap + self.tw
        self.h = max(fm.height(), cm.height() if label.code else 0) + (4 * scale if plates else 0)


def _draw_label(painter, box, look, color, scale, plates):
    if plates:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(PAPER))
        painter.drawRoundedRect(box, 3 * scale, 3 * scale)
        text_left = box.left()
        if look.code:
            code_box = QRectF(box.left(), box.top(), look.cw + 2 * look.pad, look.h)
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(code_box, 3 * scale, 3 * scale)
            painter.setFont(look.code_font)
            painter.setPen(QColor(PAPER_INK))
            painter.drawText(code_box, Qt.AlignmentFlag.AlignCenter, look.code)
            text_left = code_box.right()
        if look.text:
            painter.setFont(look.font)
            painter.setPen(QColor(PAPER_INK))
            painter.drawText(QRectF(text_left, box.top(), look.tw + 2 * look.pad, look.h),
                             Qt.AlignmentFlag.AlignCenter, look.text)
        return
    # No plate: the text in the annotation color with a thin dark halo,
    # so it reads over light and dark artwork without hiding it.
    fm = look.fm
    path = QPainterPath()
    base = box.top() + (look.h + fm.ascent() - fm.descent()) / 2
    if look.code:
        path.addText(QPointF(box.left(), base), look.code_font, look.code)
    if look.text:
        path.addText(QPointF(box.left() + look.cw + look.gap, base), look.font, look.text)
    halo = QColor(0, 0, 0, 150) if QColor(color).lightnessF() > 0.45 else QColor(255, 255, 255, 170)
    painter.setPen(QPen(halo, 2.6 * scale, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                        Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    painter.drawPath(path)


class LabelCache:
    """Rendered labels for the screen, so a repaint draws small pixmaps
    instead of laying out and stroking every label's text again (most of
    a repaint's time with a few instruments on the canvas). A label's
    look doesn't depend on where it goes, so moving an instrument reuses
    its labels; only new text renders."""
    LIMIT = 1500

    def __init__(self):
        self._items = {}

    def get(self, label, color, scale, plates, dpr):
        key = (label.text, label.code, label.role, QColor(color).rgba(), scale, plates, dpr)
        hit = self._items.get(key)
        if hit is None:
            if len(self._items) >= self.LIMIT:
                self._items.clear()
            look = _LabelLook(label, scale, plates)
            m = 2.0 * scale   # room for the halo
            pm = QPixmap(max(1, math.ceil((look.w + 2 * m) * dpr)), max(1, math.ceil((look.h + 2 * m) * dpr)))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            try:
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
                _draw_label(p, QRectF(m, m, look.w, look.h), look, color, scale, plates)
            finally:
                p.end()
            hit = self._items[key] = (look, pm, m)
        return hit


def _label_box(label, transform, scale, w, h, bounds):
    v = transform.map(label.at)
    d = transform.map(QPointF(label.at.x() + label.direction[0], label.at.y() + label.direction[1])) - v
    dx, dy = _unit(d.x(), d.y())
    anchor = QPointF(v.x() + dx * label.dist * scale, v.y() + dy * label.dist * scale)
    if dx > 0.35:
        x = anchor.x()
    elif dx < -0.35:
        x = anchor.x() - w
    else:
        x = anchor.x() - w / 2
    if abs(dx) <= 0.35:
        y = anchor.y() - h if dy < 0 else anchor.y()
    else:
        y = anchor.y() - h / 2
    box = QRectF(x, y, w, h)
    if bounds is not None:
        inner = QRectF(bounds).adjusted(2 * scale, 2 * scale, -2 * scale, -2 * scale)
        box.moveLeft(max(inner.left(), min(box.left(), inner.right() - w)))
        box.moveTop(max(inner.top(), min(box.top(), inner.bottom() - h)))
    return box


def labels_rect(items, transform, cache, plates=False, dpr=1.0):
    """The window rect the labels cover (on screen: scale 1), for a repaint
    of just that area."""
    out = QRectF()
    for label, color, _opacity in items:
        if not label.text and not label.code:
            continue
        look, _pm, m = cache.get(label, color, 1.0, plates, dpr)
        box = _label_box(label, transform, 1.0, look.w, look.h, None).adjusted(-m, -m, m, m)
        out = box if out.isNull() else out.united(box)
    return out


def paint_labels(painter, items, transform, scale=1.0, plates=False, bounds=None, cache=None, clip=None):
    """Draw labels: items are (Label, QColor, opacity). `transform` maps
    stroke coordinates to the painter's; `scale` is the size of one screen
    px in the painter's units (1 on screen; image px per screen px in an
    export). Never mirrored: a flipped transform only changes which side a
    label sits on. With `bounds`, labels are nudged inside it (an export's
    edges). With a LabelCache (the screen), labels are drawn from rendered
    pixmaps; without one (exports), as vectors at the export's size.
    With `clip` (the area being repainted), labels clear of it are skipped."""
    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing, True)
    painter.setRenderHint(painter.RenderHint.TextAntialiasing, True)
    dpr = painter.device().devicePixelRatioF() if cache is not None else 1.0
    for label, color, opacity in items:
        if not label.text and not label.code:
            continue
        painter.setOpacity(max(0.05, min(1.0, opacity)))
        if cache is not None:
            look, pm, m = cache.get(label, color, scale, plates, dpr)
            if clip is not None and bounds is None:
                # The box lies within its size plus its distance of the
                # anchor: skip it without placing it when that is clear.
                v = transform.map(label.at)
                reach = look.w + look.h + label.dist * scale + 2 * m
                if not clip.intersects(QRectF(v.x() - reach, v.y() - reach, 2 * reach, 2 * reach)):
                    continue
            box = _label_box(label, transform, scale, look.w, look.h, bounds)
            # Whole device pixels: the sprite lands crisp, as drawn.
            x = round((box.left() - m) * dpr) / dpr
            y = round((box.top() - m) * dpr) / dpr
            painter.drawPixmap(QPointF(x, y), pm)
            continue
        look = _LabelLook(label, scale, plates)
        box = _label_box(label, transform, scale, look.w, look.h, bounds)
        _draw_label(painter, box, look, color, scale, plates)
    painter.restore()


# -- kinds -----------------------------------------------------------------------------------

class Kind:
    key = ""
    name = ""
    glyph = "library"
    variants = ()
    variant_labels = {}
    filled = False          # hit anywhere inside (zones)
    text_field = False      # takes a short label from the properties row
    npoints = 2
    hint = ""

    def create(self, st, pos, ctx):
        st.points = [(QPointF(pos), PR) for _ in range(self.npoints)]

    def drag(self, st, end, constrain):
        set_pt(st, 1, _constrain(pt(st, 0), end) if constrain else end)

    def path(self, st):
        path = QPainterPath(pt(st, 0))
        path.lineTo(pt(st, 1))
        return path

    def pad(self, st):
        return 8 * _w(st)

    def degenerate(self, st, min_extent):
        return _len(pt(st, 0), pt(st, 1)) < min_extent

    def handles(self, st):
        return {f"p{i}": QPointF(p) for i, (p, _pr) in enumerate(st.points)}

    def move_handle(self, st, name, pos, constrain):
        i = int(name[1:])
        other = pt(st, 1 if i == 0 else 0)
        set_pt(st, i, _constrain(other, pos) if constrain and i < 2 else pos)

    def paint(self, p, st, color):
        pass

    def labels(self, st):
        return []


def fmt_heads(h):
    """7.5, 7.62, 8: two decimals at most, no trailing zeros."""
    return f"{h:.2f}".rstrip("0").rstrip(".")


def divisions_from(segments, marks=()):
    """Older presets' relative segment lengths and landmarks (positions in
    units from the start) as independent divisions: (div, names). div holds
    the inner division positions (0..1 of the span), names a name for each
    stop, the start and end included. A landmark between divisions becomes
    a division of its own."""
    segments = [float(s) for s in segments or ()] or [1.0] * 4
    total = sum(segments)
    stops = [t for t in lib.boundaries(segments)]
    names = [""] * len(stops)
    for at, label in marks or ():
        t = max(0.0, min(1.0, float(at) / total))
        i = min(range(len(stops)), key=lambda k: abs(stops[k] - t))
        if abs(stops[i] - t) < 0.004:
            names[i] = label
        else:
            j = next(k for k in range(len(stops)) if stops[k] > t)
            stops.insert(j, t)
            names.insert(j, label)
    return tuple(stops[1:-1]), tuple(names)


def even(n):
    """n equal parts: their inner division positions."""
    n = max(1, min(lib.MAX_SEGMENTS, int(n)))
    return tuple(i / n for i in range(1, n))


def _fmt(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


class Measure(Kind):
    """Proportion: a span (Ticks or Rod), a frame, or heads tall. Every
    division is its own handle: drag it along the span, double-click the
    span to add one, double-click a division to remove it. The ends (or a
    frame's corners) resize the whole instrument and the divisions keep
    their relative places. Landmark names are optional (extra["labels"])."""
    key, name, glyph = "measure", "Proportion", "proportion"
    variants = ("caliper", "rod", "frame", "heads")
    variant_labels = {"caliper": "Ticks", "rod": "Rod", "frame": "Frame", "heads": "Heads"}
    hint = ("Proportion: drag along what you measure. Drag any division to fit the art; double-click the span to "
            "add one, a division to remove it")
    HEADS_HINT = ("Heads tall: drag crown to soles, then move the chin handle to the chin. The art sets the canon. "
                  "Shift+drag an end to fit it at another scale")
    GAP = 0.004   # the closest two divisions get, as a share of the span

    # -- divisions ------------------------------------------------------------------------------

    @staticmethod
    def divs(st):
        """Inner division positions, 0..1 along the span (rows of a frame)."""
        d = st.extra.get("div")
        if d is None:
            d = divisions_from(st.extra.get("seg") or (1.0,) * 4, st.extra.get("marks") or ())[0]
        return tuple(sorted(float(t) for t in d if 0.0 < float(t) < 1.0))

    @staticmethod
    def divs_x(st):
        d = st.extra.get("div_x")
        if d is None:
            across = st.extra.get("across") or st.extra.get("seg") or (1.0,) * 3
            d = tuple(lib.boundaries(across)[1:-1])
        return tuple(sorted(float(t) for t in d if 0.0 < float(t) < 1.0))

    @classmethod
    def stops(cls, st):
        return (0.0,) + cls.divs(st) + (1.0,)

    @classmethod
    def names(cls, st):
        """A name for each stop (start, divisions, end), "" for none."""
        n = st.extra.get("names")
        if n is None and st.extra.get("div") is None:
            n = divisions_from(st.extra.get("seg") or (1.0,) * 4, st.extra.get("marks") or ())[1]
        n = list(n or ())
        count = len(cls.divs(st)) + 2
        return tuple((n + [""] * count)[:count])

    @classmethod
    def segs(cls, st):
        """The parts' lengths, as shares of the span."""
        s = cls.stops(st)
        return tuple(s[i + 1] - s[i] for i in range(len(s) - 1))

    @staticmethod
    def labels_on(st):
        return st.extra.get("labels", True)

    @classmethod
    def evenly(cls, st, n):
        """n equal parts; names stay with their stops where they can."""
        names = cls.names(st)
        div = even(n)
        inner = list(names[1:-1])
        new_inner = [inner[i] if i < len(inner) else "" for i in range(len(div))]
        extra = {k: v for k, v in st.extra.items() if k not in ("seg", "marks")}
        extra.update(div=div, names=(names[0], *new_inner, names[-1]))
        st.extra = extra

    def add_division(self, st, pos):
        """A new division (or, heads tall, a landmark) at the point of the
        span nearest pos. Returns its handle name, or None."""
        if st.variant == "heads":
            a, b, u, n, L, H, unit, ext = self._heads_geo(st)
            if unit <= 1e-6:
                return None
            at = max(0.0, min(H, self._along(st, pos) / unit))
            marks = tuple(sorted(tuple(st.extra.get("marks") or ()) + ((round(at, 3), ""),)))
            st.extra = dict(st.extra, marks=marks)
            return f"m{marks.index((round(at, 3), ''))}"
        if st.variant == "frame":
            r = self._rect(st)
            if r.width() <= 0 or r.height() <= 0:
                return None
            dx = min(abs(pos.x() - r.left()), abs(pos.x() - r.right()))
            dy = min(abs(pos.y() - r.top()), abs(pos.y() - r.bottom()))
            if dx <= dy:   # on a side: a row at that height
                t = (pos.y() - r.top()) / r.height()
                key, cur = "div", self.divs(st)
            else:          # on the top or bottom: a column
                t = (pos.x() - r.left()) / r.width()
                key, cur = "div_x", self.divs_x(st)
            if not (self.GAP < t < 1 - self.GAP) or any(abs(t - c) < self.GAP for c in cur):
                return None
            new = tuple(sorted(cur + (t,)))
            st.extra = dict(st.extra, **{key: new})
            return ("d" if key == "div" else "x") + str(new.index(t))
        a, b, u, n, L = self._span(st)
        if L <= 1e-6:
            return None
        t = self._along(st, pos) / L
        cur = self.divs(st)
        if not (self.GAP < t < 1 - self.GAP) or any(abs(t - c) < self.GAP for c in cur):
            return None
        names = list(self.names(st))
        new = tuple(sorted(cur + (t,)))
        i = new.index(t)
        names.insert(i + 1, "")
        st.extra = {k: v for k, v in st.extra.items() if k not in ("seg", "marks")}
        st.extra.update(div=new, names=tuple(names))
        return f"d{i}"

    def remove_division(self, st, handle):
        """Remove a division (or landmark) by its handle name. Returns True
        when one went."""
        if not handle or handle[0] not in "dxm" or not handle[1:].isdigit():
            return False
        i = int(handle[1:])
        if handle[0] == "m":
            marks = list(st.extra.get("marks") or ())
            if i >= len(marks):
                return False
            del marks[i]
            st.extra = dict(st.extra, marks=tuple(marks))
            return True
        if handle[0] == "x":
            cur = list(self.divs_x(st))
            if i >= len(cur):
                return False
            del cur[i]
            st.extra = dict(st.extra, div_x=tuple(cur))
            return True
        cur = list(self.divs(st))
        if i >= len(cur):
            return False
        names = list(self.names(st))
        del cur[i]
        del names[i + 1]
        st.extra = {k: v for k, v in st.extra.items() if k not in ("seg", "marks")}
        st.extra.update(div=tuple(cur), names=tuple(names))
        return True

    def handle_division(self, handle):
        return bool(handle) and handle[0] in "dxm" and handle[1:].isdigit()

    def _along(self, st, pos):
        a, b, u, n, L = self._span(st)
        return (pos.x() - a.x()) * u[0] + (pos.y() - a.y()) * u[1]

    # -- heads tall: the head unit from the art, repeated down the body ---------------------
    #
    # Geometry: crown (p0) and soles (p1), and the body's height in heads
    # (extra["heads"], fractional). The chin follows from them, so the chin
    # handle sets the head unit and the ends set the body height; with
    # Shift an end keeps the canon (the head unit scales with the body),
    # which fits a saved character over a sculpt at another scale.
    # Landmarks (extra["marks"], positions in heads) have handles too.

    @staticmethod
    def heads(st):
        h = st.extra.get("heads")
        if not h:
            segs = st.extra.get("seg") or ()
            h = sum(segs) if segs and st.extra.get("unit") == "head" else 8.0
        return max(0.5, min(40.0, float(h)))

    def _heads_geo(self, st):
        a, b, u, n, L = self._span(st)
        H = self.heads(st)
        unit = L / H
        ext = st.extra.get("hext", 1.0 / H) * L   # each side of the axis: a head by default, about shoulder width
        return a, b, u, n, L, H, unit, ext

    def _at(self, a, u, n, d, across=0.0):
        return QPointF(a.x() + u[0] * d + n[0] * across, a.y() + u[1] * d + n[1] * across)

    def chin(self, st):
        a, b, u, n, L, H, unit, ext = self._heads_geo(st)
        return self._at(a, u, n, unit)

    def _heads_path(self, st):
        a, b, u, n, L, H, unit, ext = self._heads_geo(st)
        path = QPainterPath(a)
        path.lineTo(b)
        if unit <= 1e-6:   # at the press, before any drag: no unit to repeat
            return path
        k = 0
        while k * unit <= L + 1e-6 and k <= 64:
            path.moveTo(self._at(a, u, n, k * unit, -ext))
            path.lineTo(self._at(a, u, n, k * unit, ext))
            k += 1
        path.moveTo(self._at(a, u, n, L, -ext))
        path.lineTo(self._at(a, u, n, L, ext))
        return path

    def _heads_handles(self, st):
        a, b, u, n, L, H, unit, ext = self._heads_geo(st)
        out = {"p0": a, "chin": self._at(a, u, n, unit), "p1": b, "ext": self._at(a, u, n, unit * 0.5, ext)}
        for i, (at, _label) in enumerate(st.extra.get("marks") or ()):
            if 0 <= at * unit <= L + 1e-6 and abs(at - 1.0) > 1e-3:   # the chin has its own handle
                out[f"m{i}"] = self._at(a, u, n, at * unit, ext)
        return out

    def _heads_move(self, st, name, pos, constrain):
        a, b, u, n, L, H, unit, ext = self._heads_geo(st)
        extra = dict(st.extra)
        if name == "chin":
            d = (pos.x() - a.x()) * u[0] + (pos.y() - a.y()) * u[1]
            extra["heads"] = L / max(L / 40.0, min(L, d))
        elif name == "ext":
            d = abs((pos.x() - a.x()) * n[0] + (pos.y() - a.y()) * n[1])
            extra["hext"] = d / max(L, 1e-6)
        elif name.startswith("m") and name[1:].isdigit():
            marks = list(extra.get("marks") or ())
            i = int(name[1:])
            if i < len(marks) and unit > 1e-6:
                at = max(0.0, min(H, ((pos.x() - a.x()) * u[0] + (pos.y() - a.y()) * u[1]) / unit))
                if constrain:   # Shift: whole and half heads
                    at = round(at * 2) / 2
                marks[i] = (round(at, 3), marks[i][1])
                extra["marks"] = tuple(marks)   # kept in place (not re-sorted) so the handle stays the same
        else:
            set_pt(st, 0 if name == "p0" else 1, pos)
            newL = _len(pt(st, 0), pt(st, 1))
            if not constrain:   # the head unit stays; the body's height in heads follows
                extra["heads"] = max(0.5, newL / max(unit, 1e-6))
            extra["hext"] = ext / max(newL, 1e-6)   # the guides keep their width
        st.extra = extra

    def _heads_paint(self, p, st, color):
        w = _w(st)
        a, b, u, n, L, H, unit, ext = self._heads_geo(st)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(_dotted(_faint(color, 0.7), w * 0.8))
        p.drawLine(a, b)
        if unit <= 1e-6:
            return
        p.setPen(_dotted(color, w))
        k = 1
        while k * unit < L - unit * 0.05 and k <= 64:
            p.drawLine(self._at(a, u, n, k * unit, -ext), self._at(a, u, n, k * unit, ext))
            k += 1
        p.setPen(_solid(color, w * 1.4, flat=True))
        for d in (0.0, L):
            p.drawLine(self._at(a, u, n, d, -ext - 3 * w), self._at(a, u, n, d, ext + 3 * w))
        # The head unit from the art: a bracket on the numbers' side.
        x = -ext - 5 * w
        p.setPen(_solid(color, w * 1.2, flat=True))
        p.drawLine(self._at(a, u, n, 0, x), self._at(a, u, n, unit, x))
        p.drawLine(self._at(a, u, n, unit, x - 3 * w), self._at(a, u, n, unit, ext))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        for at, _label in st.extra.get("marks") or ():
            if 0 <= at * unit <= L + 1e-6:
                q = self._at(a, u, n, at * unit, ext)
                p.drawEllipse(q, 1.8 * w, 1.8 * w)
        p.setPen(_dotted(_faint(color, 0.8), w * 0.8))
        for at, _label in st.extra.get("marks") or ():
            if 0 <= at * unit <= L + 1e-6 and abs(at - round(at)) > 1e-3:   # between head lines: its own guide
                p.drawLine(self._at(a, u, n, at * unit, -ext * 0.4), self._at(a, u, n, at * unit, ext))

    def _heads_labels(self, st):
        a, b, u, n, L, H, unit, ext = self._heads_geo(st)
        out = []
        if unit <= 1e-6:
            return out
        k = 0
        while k * unit < L - 1e-6 and k < 60:
            mid = min(L, (k + 0.5) * unit) if (k + 1) * unit <= L + 1e-6 else (k * unit + L) / 2
            out.append(Label(self._at(a, u, n, mid, -ext - 5 * _w(st)), f"{k + 1}", (-n[0], -n[1]), 6, "num"))
            k += 1
        if self.labels_on(st):
            for at, text in st.extra.get("marks") or ():
                if text and 0 <= at * unit <= L + 1e-6:
                    out.append(Label(self._at(a, u, n, at * unit, ext), text, n, 6, "mark"))
        out.append(Label(b, f"{fmt_heads(H)} HEADS TALL", u, 10, "readout"))
        title = st.extra.get("title", "")
        if title and self.labels_on(st):
            out.append(Label(a, title, (-u[0], -u[1]), 10, "mark"))
        return out

    # -- span and frame ------------------------------------------------------------------------

    def _span(self, st):
        a, b = pt(st, 0), pt(st, 1)
        ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
        side = st.extra.get("side", 1)
        # n: toward the subject (to the right of a span drawn downward).
        # Ticks and landmarks go the other way, so nothing crosses the work.
        return a, b, (ux, uy), (uy * side, -ux * side), _len(a, b)

    def _rect(self, st):
        return QRectF(pt(st, 0), pt(st, 1)).normalized()

    def drag(self, st, end, constrain):
        if st.variant == "frame":
            set_pt(st, 1, end)
        else:
            Kind.drag(self, st, end, constrain)

    def degenerate(self, st, min_extent):
        if st.variant == "frame":
            r = self._rect(st)
            return min(r.width(), r.height()) < min_extent
        return Kind.degenerate(self, st, min_extent)

    def path(self, st):
        if st.variant == "heads":
            return self._heads_path(st)
        if st.variant == "frame":
            path = QPainterPath()
            path.addRect(self._rect(st))
            return path
        a, b, u, n, L = self._span(st)
        path = QPainterPath(a)
        path.lineTo(b)
        if st.variant == "rod":
            ext = st.extra.get("ext", 0.35) * L
            for t in self.divs(st):
                q = _lerp(a, b, t)
                path.moveTo(q)
                path.lineTo(q.x() + n[0] * ext, q.y() + n[1] * ext)
        return path

    def pad(self, st):
        return 12 * _w(st)

    def handles(self, st):
        if st.variant == "heads":
            return self._heads_handles(st)
        if st.variant == "frame":
            r = self._rect(st)
            out = {"tl": r.topLeft(), "tr": r.topRight(), "bl": r.bottomLeft(), "br": r.bottomRight()}
            for i, t in enumerate(self.divs(st)):
                out[f"d{i}"] = QPointF(r.left(), r.top() + r.height() * t)
            for i, t in enumerate(self.divs_x(st)):
                out[f"x{i}"] = QPointF(r.left() + r.width() * t, r.top())
            return out
        a, b, u, n, L = self._span(st)
        out = {"p0": QPointF(a), "p1": QPointF(b)}
        for i, t in enumerate(self.divs(st)):
            out[f"d{i}"] = _lerp(a, b, t)
        if st.variant == "rod":
            ext = st.extra.get("ext", 0.35) * L
            divs = self.divs(st)
            m = _lerp(a, b, (divs[0] / 2) if divs else 0.5)
            out["ext"] = QPointF(m.x() + n[0] * ext, m.y() + n[1] * ext)
        return out

    def _move_division(self, st, key, i, t, constrain):
        cur = list(self.divs(st) if key == "div" else self.divs_x(st))
        if i >= len(cur):
            return
        lo = (cur[i - 1] if i > 0 else 0.0) + self.GAP
        hi = (cur[i + 1] if i + 1 < len(cur) else 1.0) - self.GAP
        if constrain and key == "div" and st.variant != "frame":
            # Shift: this part in whole and quarter multiples of the first part
            # (the unit), or the first part itself in 1/n of the span.
            if i == 0:
                k = max(2, round(1 / max(t, 1e-6)))
                t = 1.0 / k
            else:
                unit = cur[0]
                prev = cur[i - 1]
                t = prev + max(0.25, round((t - prev) / unit * 4) / 4) * unit
        cur[i] = max(lo, min(hi, t))
        extra = {k: v for k, v in st.extra.items() if k not in ("seg", "marks", "across")}
        if key == "div" and "names" not in extra:
            extra["names"] = self.names(st)
        if key == "div" and "div_x" not in extra and st.variant == "frame":
            extra["div_x"] = self.divs_x(st)
        if key == "div_x" and "div" not in extra:
            extra["div"] = self.divs(st)
        extra[key] = tuple(cur)
        st.extra = extra

    def _freeze(self, st):
        """Store divisions explicitly before the ends move (older strokes
        derive them from seg and marks)."""
        if st.extra.get("div") is None:
            extra = {k: v for k, v in st.extra.items() if k not in ("seg", "marks")}
            extra.update(div=self.divs(st), names=self.names(st))
            if st.variant == "frame":
                extra["div_x"] = self.divs_x(st)
            st.extra = extra

    def move_handle(self, st, name, pos, constrain):
        if st.variant == "heads":
            if name in self._heads_handles(st) or name in ("p0", "p1", "chin", "ext"):
                self._heads_move(st, name, pos, constrain)
            return
        if st.variant == "frame":
            r = self._rect(st)
            if name[0] in "dx" and name[1:].isdigit():
                self._freeze(st)
                if name[0] == "d" and r.height() > 0:
                    self._move_division(st, "div", int(name[1:]), (pos.y() - r.top()) / r.height(), constrain)
                elif name[0] == "x" and r.width() > 0:
                    self._move_division(st, "div_x", int(name[1:]), (pos.x() - r.left()) / r.width(), constrain)
                return
            if name not in ("tl", "tr", "bl", "br"):
                return
            left, top, right, bottom = r.left(), r.top(), r.right(), r.bottom()
            if "l" in name:
                left = pos.x()
            if "r" in name:
                right = pos.x()
            if "t" in name:
                top = pos.y()
            if "b" in name:
                bottom = pos.y()
            set_pt(st, 0, QPointF(left, top))
            set_pt(st, 1, QPointF(right, bottom))
            return
        if name.startswith("d") and name[1:].isdigit():
            a, b, u, n, L = self._span(st)
            if L > 1e-6:
                self._freeze(st)
                self._move_division(st, "div", int(name[1:]), self._along(st, pos) / L, constrain)
            return
        if name == "ext":
            if st.variant != "rod":
                return   # a handle of another variant (switched mid-drag)
            a, b, u, n, L = self._span(st)
            divs = self.divs(st)
            m = _lerp(a, b, (divs[0] / 2) if divs else 0.5)
            d = (pos.x() - m.x()) * n[0] + (pos.y() - m.y()) * n[1]
            extra = dict(st.extra)
            if d < 0:   # dragged across the span: the lines go to the other side
                extra["side"] = -extra.get("side", 1)
                d = -d
            extra["ext"] = max(0.0, d / max(L, 1e-6))
            st.extra = extra
            return
        if name in ("p0", "p1"):
            Kind.move_handle(self, st, name, pos, constrain)

    def paint(self, p, st, color):
        if st.variant == "heads":
            self._heads_paint(p, st, color)
            return
        w = _w(st)
        stops = self.stops(st)
        names = self.names(st)
        if st.variant == "frame":
            r = self._rect(st)
            p.setPen(_dotted(color, w))
            for t in self.divs_x(st):
                x = r.left() + r.width() * t
                p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            for t in stops[1:-1]:
                y = r.top() + r.height() * t
                p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(_solid(color, w))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(r)
            return
        a, b, u, n, L = self._span(st)
        if st.variant == "rod":
            band = 4 * w
            p.setPen(_solid(color, w * 0.8, flat=True))
            for i in range(len(stops) - 1):
                q0, q1 = _lerp(a, b, stops[i]), _lerp(a, b, stops[i + 1])
                poly = QPainterPath(q0)
                poly.lineTo(q1)
                poly.lineTo(q1.x() - n[0] * band, q1.y() - n[1] * band)
                poly.lineTo(q0.x() - n[0] * band, q0.y() - n[1] * band)
                poly.closeSubpath()
                p.setBrush(QColor(color) if i % 2 == 0 else Qt.BrushStyle.NoBrush)
                _draw_path(p, poly)
            ext = st.extra.get("ext", 0.35) * L
            p.setPen(_dotted(color, w))
            for t in stops[1:-1]:
                q = _lerp(a, b, t)
                p.drawLine(q, QPointF(q.x() + n[0] * ext, q.y() + n[1] * ext))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            for t, name in zip(stops, names):
                if name:
                    q = _lerp(a, b, t)
                    p.drawEllipse(QPointF(q.x() + n[0] * ext, q.y() + n[1] * ext), 1.6 * w, 1.6 * w)
            p.setPen(_solid(color, w * 1.4, flat=True))
            for q in (a, b):
                p.drawLine(QPointF(q.x() - n[0] * (band + 3 * w), q.y() - n[1] * (band + 3 * w)),
                           QPointF(q.x() + n[0] * 3 * w, q.y() + n[1] * 3 * w))
            return
        # Caliper: a hairline spine, ticks on the outer side, landmarks as dots.
        p.setPen(_solid(color, w))
        p.drawLine(a, b)
        for i, t in enumerate(stops):
            q = _lerp(a, b, t)
            if 0 < i < len(stops) - 1:
                p.drawLine(q, QPointF(q.x() - n[0] * 6 * w, q.y() - n[1] * 6 * w))
            if i < len(stops) - 1:
                m = _lerp(a, b, (stops[i] + stops[i + 1]) / 2)
                p.drawLine(m, QPointF(m.x() - n[0] * 3 * w, m.y() - n[1] * 3 * w))
        p.setPen(_solid(color, w * 1.4, flat=True))
        for q in (a, b):
            p.drawLine(QPointF(q.x() - n[0] * 7 * w, q.y() - n[1] * 7 * w), QPointF(q.x() + n[0] * 3 * w,
                                                                                    q.y() + n[1] * 3 * w))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        for t, name in zip(stops, names):
            if name:
                p.drawEllipse(_lerp(a, b, t), 1.8 * w, 1.8 * w)

    @classmethod
    def readouts(cls, segs):
        """Each part's label: 01, 02, ... while the parts are equal; once
        they differ, each part's length in units of the first part (the
        head of a figure, the first window of a row)."""
        if not segs:
            return []
        if max(segs) - min(segs) <= 0.01 * max(segs):
            return [f"{i + 1:02d}" for i in range(len(segs))]
        unit = segs[0]
        return [_fmt(s / unit) for s in segs]

    @classmethod
    def total_readout(cls, st, segs):
        unit = (st.extra.get("unit") or "").upper()
        equal = max(segs) - min(segs) <= 0.01 * max(segs)
        total = 1.0 / segs[0]
        if equal:
            n = len(segs)
            return f"{n} {unit}S" if unit and n != 1 else (f"{n} {unit}" if unit else f"{n} PARTS")
        if unit:
            return f"{_fmt(total)} {unit}S"
        if len(segs) <= 4:
            return " : ".join(_fmt(s / segs[0]) for s in segs)
        return f"{_fmt(total)} UNITS"

    def labels(self, st):
        if st.variant == "heads":
            return self._heads_labels(st)
        stops = self.stops(st)
        segs = self.segs(st)
        names = self.names(st)
        show_names = self.labels_on(st)
        out = []
        if st.variant == "frame":
            r = self._rect(st)
            xs = (0.0,) + self.divs_x(st) + (1.0,)
            wsegs = [xs[i + 1] - xs[i] for i in range(len(xs) - 1)]
            for txt, i in zip(self.readouts(segs), range(len(segs))):
                y = r.top() + r.height() * (stops[i] + stops[i + 1]) / 2
                out.append(Label(QPointF(r.left(), y), txt, (-1, 0), 6, "num"))
            for txt, i in zip(self.readouts(wsegs), range(len(wsegs))):
                x = r.left() + r.width() * (xs[i] + xs[i + 1]) / 2
                out.append(Label(QPointF(x, r.top()), txt, (0, -1), 5, "num"))
            out.append(Label(r.bottomRight(), f"W:H {r.width() / max(r.height(), 1e-6):.2f}", (0, 1), 6, "readout"))
            return out
        a, b, u, n, L = self._span(st)
        if len(segs) <= 40:
            for i, txt in enumerate(self.readouts(segs)):
                m = _lerp(a, b, (stops[i] + stops[i + 1]) / 2)
                if st.variant == "rod":
                    out.append(Label(m, txt, (-n[0], -n[1]), 13, "num"))
                else:
                    out.append(Label(m, txt, n, 5, "num"))
        ext = st.extra.get("ext", 0.35) * L if st.variant == "rod" else 0
        if show_names:
            for t, text in zip(stops, names):
                if not text:
                    continue
                q = _lerp(a, b, t)
                if st.variant == "rod":
                    out.append(Label(QPointF(q.x() + n[0] * ext, q.y() + n[1] * ext), text, n, 6, "mark"))
                else:
                    out.append(Label(q, text, (-n[0], -n[1]), 11, "mark"))
        out.append(Label(a, self.total_readout(st, segs), (-u[0], -u[1]), 10, "readout"))
        return out


class Angle(Kind):
    key, name, glyph = "angle", "Angle", "angle"
    variants = ("angle", "tilt")
    variant_labels = {"angle": "Angle", "tilt": "Tilt"}
    npoints = 3
    hint = "Angle: drag from the corner along one edge; move the second arm with its handle"

    def drag(self, st, end, constrain):
        v = pt(st, 0)
        end = _constrain(v, end) if constrain else end
        set_pt(st, 1, end)
        L = _len(v, end)
        set_pt(st, 2, QPointF(v.x() + (L if end.x() >= v.x() else -L), v.y()))

    def _arms(self, st):
        v, a = pt(st, 0), pt(st, 1)
        if st.variant == "tilt":
            L = _len(v, a)
            return v, a, QPointF(v.x() + (L if a.x() >= v.x() else -L), v.y())
        return v, a, pt(st, 2)

    def degrees(self, st):
        v, a, b = self._arms(st)
        t1 = math.atan2(a.y() - v.y(), a.x() - v.x())
        t2 = math.atan2(b.y() - v.y(), b.x() - v.x())
        d = abs(math.degrees(t1 - t2)) % 360
        return 360 - d if d > 180 else d

    def path(self, st):
        v, a, b = self._arms(st)
        path = QPainterPath(a)
        path.lineTo(v)
        path.lineTo(b)
        return path

    def handles(self, st):
        hs = Kind.handles(self, st)
        if st.variant == "tilt":
            hs.pop("p2", None)
        return hs

    def move_handle(self, st, name, pos, constrain):
        i = int(name[1:])
        if i == 0:
            d = pos - pt(st, 0)
            for k in range(len(st.points)):
                set_pt(st, k, pt(st, k) + d)
            return
        set_pt(st, i, _constrain(pt(st, 0), pos) if constrain else pos)

    def paint(self, p, st, color):
        w = _w(st)
        v, a, b = self._arms(st)
        p.setPen(_solid(color, w))
        p.drawLine(v, a)
        p.setPen(_dotted(color, w) if st.variant == "tilt" else _solid(color, w))
        p.drawLine(v, b)
        r = max(10 * w, 0.28 * min(_len(v, a), _len(v, b)))
        t1 = -math.degrees(math.atan2(a.y() - v.y(), a.x() - v.x()))
        t2 = -math.degrees(math.atan2(b.y() - v.y(), b.x() - v.x()))
        sweep = (t1 - t2 + 540) % 360 - 180
        p.setPen(_dotted(color, w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(v.x() - r, v.y() - r, 2 * r, 2 * r), round(t2 * 16), round(sweep * 16))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(v, 1.8 * w, 1.8 * w)

    def labels(self, st):
        v, a, b = self._arms(st)
        ua, ub = _unit(a.x() - v.x(), a.y() - v.y()), _unit(b.x() - v.x(), b.y() - v.y())
        if st.variant == "tilt":
            # Beyond the measured arm's end, where the line stops.
            return [Label(a, f"{self.degrees(st):.1f}°", ua, 8, "readout")]
        bis = _unit(ua[0] + ub[0], ua[1] + ub[1])
        if abs(ua[0] + ub[0]) + abs(ua[1] + ub[1]) < 1e-6:
            bis = (-ua[1], ua[0])
        r = max(10 * _w(st), 0.28 * min(_len(v, a), _len(v, b)))
        at = QPointF(v.x() + bis[0] * r, v.y() + bis[1] * r)
        return [Label(at, f"{self.degrees(st):.1f}°", bis, 5, "readout")]


class Flow(Kind):
    key, name, glyph = "flow", "Flow", "flow"
    variants = ("chevrons", "arrow", "dashes", "loops")
    variant_labels = {"chevrons": "Chevrons", "arrow": "Arrow", "dashes": "Dashes", "loops": "Loops"}
    npoints = 3          # start, end, bend (the curve passes through it)
    text_field = True
    hint = ("Flow: drag the direction the eye or form should travel (Loops: how edge loops should run); bend it "
            "with the middle handle")

    def drag(self, st, end, constrain):
        a = pt(st, 0)
        end = _constrain(a, end) if constrain else end
        set_pt(st, 1, end)
        L = _len(a, end)
        ux, uy = _unit(end.x() - a.x(), end.y() - a.y())
        m = _lerp(a, end, 0.5)
        set_pt(st, 2, QPointF(m.x() - uy * L * 0.12, m.y() + ux * L * 0.12))

    def path(self, st):
        return _quad_through(pt(st, 0), pt(st, 2), pt(st, 1))

    def handles(self, st):
        return {"p0": pt(st, 0), "p2": pt(st, 2), "p1": pt(st, 1)}

    def move_handle(self, st, name, pos, constrain):
        set_pt(st, int(name[1:]), pos)

    def paint(self, p, st, color):
        w = _w(st)
        path = self.path(st)
        L = path.length()
        if L <= 0:
            return
        p.setBrush(Qt.BrushStyle.NoBrush)
        if st.variant == "dashes":
            p.setPen(strokes.apply(QPen(QColor(color), w), "dashed", 2.6))
        else:
            p.setPen(_dotted(color, w))
        _draw_path(p, path)
        if st.variant == "loops":
            # Topology: the edge loops across the flow, evenly spaced, the
            # way the edges should run around the form.
            p.setPen(_solid(color, w))
            step = max(7 * w, L / 24)
            lines, s = [], step / 2
            while s < L:
                t = path.percentAtLength(s)
                q = path.pointAtPercent(t)
                ang = math.radians(-path.angleAtPercent(t))
                nx, ny = -math.sin(ang), math.cos(ang)
                lines.append(QLineF(q.x() - nx * 5 * w, q.y() - ny * 5 * w, q.x() + nx * 5 * w, q.y() + ny * 5 * w))
                s += step
            p.drawLines(lines)
            return
        p.setPen(_solid(color, w * 1.2))
        if st.variant == "chevrons":
            step = max(16 * w, L / 7)
            s = step * 0.75
            while s < L - 2 * w:
                t = path.percentAtLength(s)
                q = path.pointAtPercent(t)
                ang = math.radians(-path.angleAtPercent(t))
                _head(p, q, math.cos(ang), math.sin(ang), 4.5 * w)
                s += step
        t = path.percentAtLength(L)
        ang = math.radians(-path.angleAtPercent(min(1.0, t)))
        _head(p, pt(st, 1), math.cos(ang), math.sin(ang), 6 * w)

    def labels(self, st):
        text = st.extra.get("text", "")
        if not text:
            return []
        path = self.path(st)
        ang = math.radians(-path.angleAtPercent(0))
        return [Label(pt(st, 0), text, (-math.cos(ang), -math.sin(ang)), 6, "title")]


class Gradient(Kind):
    key, name, glyph = "gradient", "Gradient", "gradient"
    variants = ("value", "temperature", "focus", "falloff")
    variant_labels = {"value": "Value", "temperature": "Temp", "focus": "Focus", "falloff": "Falloff"}
    ENDS = {"value": ("LIGHT", "DARK"), "temperature": ("WARM", "COOL"), "focus": ("SHARP", "SOFT"),
            "falloff": ("100%", "0%")}
    hint = ("Gradient: drag from where it should start to where it should end; the middle handle sets where it "
            "is half way (a fast or a slow falloff)")

    @staticmethod
    def mid(st):
        return max(0.05, min(0.95, float(st.extra.get("mid", 0.5))))

    @classmethod
    def ease(cls, st, t):
        """t (0..1 along the line) to how far the change has gone: half way
        at the mid handle."""
        m = cls.mid(st)
        if t <= 0:
            return 0.0
        return min(1.0, t ** (math.log(0.5) / math.log(m)))

    def handles(self, st):
        a, b = pt(st, 0), pt(st, 1)
        return {"p0": QPointF(a), "mid": _lerp(a, b, self.mid(st)), "p1": QPointF(b)}

    def move_handle(self, st, name, pos, constrain):
        if name == "mid":
            a, b = pt(st, 0), pt(st, 1)
            L = _len(a, b)
            if L > 1e-6:
                ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
                t = ((pos.x() - a.x()) * ux + (pos.y() - a.y()) * uy) / L
                if constrain:
                    t = round(t * 10) / 10
                st.extra = dict(st.extra, mid=max(0.05, min(0.95, t)))
            return
        Kind.move_handle(self, st, name, pos, constrain)

    def pad(self, st):
        return 14 * _w(st)

    def _curve_height(self, st):
        return max(10 * _w(st), 0.18 * _len(pt(st, 0), pt(st, 1)))

    def path(self, st):
        a, b = pt(st, 0), pt(st, 1)
        path = QPainterPath(a)
        path.lineTo(b)
        if st.variant == "falloff":   # the curve stands above the line: its layer must hold it
            ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
            h = self._curve_height(st)
            path.moveTo(a)
            path.lineTo(a.x() + uy * h, a.y() - ux * h)
        return path

    def paint(self, p, st, color):
        w = _w(st)
        a, b = pt(st, 0), pt(st, 1)
        L = _len(a, b)
        ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
        n = max(4, min(60, int(L / (5.5 * w))))
        if st.variant == "falloff":
            # The falloff curve over its baseline: strength from 100% to 0%.
            h = self._curve_height(st)
            nx, ny = uy, -ux   # above a line drawn left to right
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(_dotted(_faint(color, 0.8), w * 0.8))
            p.drawLine(a, b)
            p.drawLine(a, QPointF(a.x() + nx * h, a.y() + ny * h))
            curve = QPainterPath(QPointF(a.x() + nx * h, a.y() + ny * h))
            for i in range(1, 41):
                t = i / 40
                q = _lerp(a, b, t)
                k = 1.0 - self.ease(st, t)
                curve.lineTo(q.x() + nx * h * k, q.y() + ny * h * k)
            p.setPen(_solid(color, w * 1.3))
            _draw_path(p, curve)
            m = _lerp(a, b, self.mid(st))
            p.setPen(_dotted(color, w * 0.8))
            p.drawLine(m, QPointF(m.x() + nx * h * 0.5, m.y() + ny * h * 0.5))
            p.setPen(_solid(color, w, flat=True))
            for q in (a, b):
                p.drawLine(QPointF(q.x() - uy * 4 * w, q.y() + ux * 4 * w),
                           QPointF(q.x() + uy * 4 * w, q.y() - ux * 4 * w))
            return
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(n + 1):
            q = _lerp(a, b, i / n)
            t = self.ease(st, i / n)
            if st.variant == "value":
                p.setBrush(QColor(color))
                r = w * (0.35 + 1.7 * t)
                p.drawEllipse(q, r, r)
            elif st.variant == "temperature":
                if t < 0.5:
                    p.setBrush(QColor(color))
                    p.setPen(Qt.PenStyle.NoPen)
                else:
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.setPen(_solid(color, w * 0.6))
                p.drawEllipse(q, 1.2 * w, 1.2 * w)
            else:
                p.setBrush(_faint(color, 1.0 - 0.8 * t))
                r = w * (0.9 + 1.4 * t)
                p.drawEllipse(q, r, r)
        p.setPen(_solid(color, w, flat=True))
        for q in (a, b):
            p.drawLine(QPointF(q.x() - uy * 4 * w, q.y() + ux * 4 * w), QPointF(q.x() + uy * 4 * w, q.y() - ux * 4 * w))

    def labels(self, st):
        a, b = pt(st, 0), pt(st, 1)
        ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
        start, end = self.ENDS.get(st.variant, ("", ""))
        start, end = st.extra.get("from", start), st.extra.get("to", end)
        out = [Label(a, start, (-ux, -uy), 8, "mark"), Label(b, end, (ux, uy), 8, "mark")]
        if abs(self.mid(st) - 0.5) > 0.01 or st.variant == "falloff":
            m = _lerp(a, b, self.mid(st))
            out.append(Label(m, f"HALF AT {self.mid(st) * 100:.0f}%", (uy, -ux) if st.variant == "falloff"
                             else (-uy, ux), 8, "num"))
        return out


class Zone(Kind):
    key, name, glyph = "zone", "Zone", "texturing"
    variants = ("hatch", "cross", "stipple", "breakup", "edge")
    variant_labels = {"hatch": "Hatch", "cross": "Cross", "stipple": "Wear", "breakup": "Breakup", "edge": "Edges"}
    filled = True
    text_field = True
    hint = "Zone: drag over the area; the pattern says what belongs there"

    def _rect(self, st):
        return QRectF(pt(st, 0), pt(st, 1)).normalized()

    def drag(self, st, end, constrain):
        if constrain:
            a = pt(st, 0)
            side = max(abs(end.x() - a.x()), abs(end.y() - a.y()))
            end = QPointF(a.x() + math.copysign(side, (end.x() - a.x()) or 1), a.y() + math.copysign(side, (end.y() - a.y()) or 1))
        set_pt(st, 1, end)

    def degenerate(self, st, min_extent):
        r = self._rect(st)
        return min(r.width(), r.height()) < min_extent

    def region(self, st):
        path = QPainterPath()
        if st.extra.get("form", "ellipse") == "rect":
            path.addRect(self._rect(st))
        else:
            path.addEllipse(self._rect(st))
        return path

    def path(self, st):
        return self.region(st)

    def handles(self, st):
        r = self._rect(st)
        return {"tl": r.topLeft(), "tr": r.topRight(), "bl": r.bottomLeft(), "br": r.bottomRight()}

    def move_handle(self, st, name, pos, constrain):
        r = self._rect(st)
        left, top, right, bottom = r.left(), r.top(), r.right(), r.bottom()
        if "l" in name:
            left = pos.x()
        if "r" in name:
            right = pos.x()
        if "t" in name:
            top = pos.y()
        if "b" in name:
            bottom = pos.y()
        set_pt(st, 0, QPointF(left, top))
        set_pt(st, 1, QPointF(right, bottom))

    def paint(self, p, st, color):
        w = _w(st)
        r = self._rect(st)
        region = self.region(st)
        rng = random.Random(int(r.width() * 7.0) * 131 + int(r.height() * 3.0))
        p.save()
        p.setClipPath(region, Qt.ClipOperation.IntersectClip)
        v = st.variant
        if v in ("hatch", "cross"):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(hatch_brush(p, _faint(color, 0.8), 5.5 * w, w * 0.7, cross=v == "cross"))
            _draw_path(p, region)
        elif v == "stipple":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            cell = 3.6 * w
            y = r.top() + cell / 2
            while y < r.bottom():
                x = r.left() + cell / 2
                while x < r.right():
                    if rng.random() < 0.5:
                        p.drawEllipse(QPointF(x + rng.uniform(-1, 1) * cell * 0.35, y + rng.uniform(-1, 1) * cell * 0.35),
                                      0.45 * w + rng.random() * 0.4 * w, 0.45 * w + rng.random() * 0.4 * w)
                    x += cell
                y += cell
        elif v == "breakup":
            p.setPen(_solid(color, w * 0.8))
            count = int(r.width() * r.height() / (70 * w * w))
            lines = []
            for _ in range(min(count, 900)):
                x, y = rng.uniform(r.left(), r.right()), rng.uniform(r.top(), r.bottom())
                ang = rng.uniform(0, math.pi)
                ln = rng.uniform(1.5, 6.5) * w
                lines.append(QLineF(x, y, x + math.cos(ang) * ln, y + math.sin(ang) * ln))
            p.drawLines(lines)   # one call: hundreds of separate ones lag a live drag
        p.restore()
        if v == "edge":
            # Short marks along the edge, pointing in: where edges wear.
            p.setPen(_solid(color, w * 0.9))
            L = region.length()
            s = 0.0
            c = r.center()
            while s < L:
                q = region.pointAtPercent(region.percentAtLength(s))
                ux, uy = _unit(c.x() - q.x(), c.y() - q.y())
                ln = rng.uniform(2.0, 7.0) * w
                if rng.random() < 0.75:
                    p.drawLine(q, QPointF(q.x() + ux * ln, q.y() + uy * ln))
                s += rng.uniform(2.5, 7.5) * w
        p.setPen(_dotted(color, w))
        p.setBrush(Qt.BrushStyle.NoBrush)
        _draw_path(p, region)

    def labels(self, st):
        text = st.extra.get("text", "")
        if not text:
            return []
        r = self._rect(st)
        return [Label(QPointF(r.center().x(), r.top()), text, (0, -1), 6, "title")]


class Push(Kind):
    key, name, glyph = "push", "Form", "push"
    variants = ("push", "redraw")
    variant_labels = {"push": "Push", "redraw": "Redraw"}
    npoints = 3          # contour start, end, the corrected contour's middle
    text_field = True
    hint = "Form: drag along the current contour; pull the middle handle to where the form should go"

    def drag(self, st, end, constrain):
        a = pt(st, 0)
        set_pt(st, 1, end)
        L = _len(a, end)
        ux, uy = _unit(end.x() - a.x(), end.y() - a.y())
        m = _lerp(a, end, 0.5)
        set_pt(st, 2, QPointF(m.x() - uy * L * 0.18, m.y() + ux * L * 0.18))

    def path(self, st):
        path = QPainterPath(pt(st, 0))
        path.lineTo(pt(st, 1))
        path.addPath(_quad_through(pt(st, 0), pt(st, 2), pt(st, 1)))
        return path

    def handles(self, st):
        return {"p0": pt(st, 0), "p2": pt(st, 2), "p1": pt(st, 1)}

    def move_handle(self, st, name, pos, constrain):
        set_pt(st, int(name[1:]), pos)

    def paint(self, p, st, color):
        w = _w(st)
        a, b, c = pt(st, 0), pt(st, 1), pt(st, 2)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(_dotted(color, w))
        p.drawLine(a, b)
        curve = _quad_through(a, c, b)
        p.setPen(_solid(color, w * 1.3))
        _draw_path(p, curve)
        if st.variant != "push":
            return
        p.setPen(_solid(color, w * 0.8))
        for t in (0.25, 0.5, 0.75):
            q0 = _lerp(a, b, t)
            q1 = curve.pointAtPercent(t)
            d = _len(q0, q1)
            if d < 6 * w:
                continue
            ux, uy = _unit(q1.x() - q0.x(), q1.y() - q0.y())
            tip = QPointF(q1.x() - ux * 2 * w, q1.y() - uy * 2 * w)
            p.drawLine(q0, tip)
            _head(p, tip, ux, uy, 3.5 * w)

    def labels(self, st):
        text = st.extra.get("text", "")
        if not text:
            return []
        a, b, c = pt(st, 0), pt(st, 1), pt(st, 2)
        m = _lerp(a, b, 0.5)
        d = _unit(c.x() - m.x(), c.y() - m.y())
        return [Label(c, text, d, 8, "title")]


class Align(Kind):
    key, name, glyph = "align", "Alignment", "align"
    variants = ("through", "segment")
    variant_labels = {"through": "Through", "segment": "Segment"}
    hint = "Alignment: drag through two features (eyes, a horizon, a row of windows); Shift snaps to 45°"

    def create(self, st, pos, ctx):
        Kind.create(self, st, pos, ctx)
        reach = ctx.get("reach") if ctx else None
        if reach is not None:
            st.extra = dict(st.extra, reach=(reach.x(), reach.y(), reach.width(), reach.height()))

    def _line(self, st):
        a, b = pt(st, 0), pt(st, 1)
        if st.variant == "segment":
            return a, b
        reach = st.extra.get("reach")
        r = QRectF(*reach) if reach else QRectF(a, b).normalized().adjusted(-200, -200, 200, 200)
        ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
        far = math.hypot(r.width(), r.height()) + _len(a, b)
        p0 = QPointF(a.x() - ux * far, a.y() - uy * far)
        p1 = QPointF(a.x() + ux * far, a.y() + uy * far)
        return _clip(p0, p1, r) or (a, b)

    def path(self, st):
        p0, p1 = self._line(st)
        path = QPainterPath(p0)
        path.lineTo(p1)
        return path

    def degrees(self, st):
        a, b = pt(st, 0), pt(st, 1)
        d = abs(math.degrees(math.atan2(-(b.y() - a.y()), b.x() - a.x())))
        return 180 - d if d > 90 else d

    def paint(self, p, st, color):
        w = _w(st)
        a, b = pt(st, 0), pt(st, 1)
        p0, p1 = self._line(st)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if st.variant == "segment":
            p.setPen(_solid(color, w))
            p.drawLine(a, b)
            ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
            for q in (a, b):
                p.drawLine(QPointF(q.x() - uy * 4 * w, q.y() + ux * 4 * w), QPointF(q.x() + uy * 4 * w,
                                                                                    q.y() - ux * 4 * w))
            return
        p.setPen(_dotted(color, w))
        p.drawLine(p0, p1)
        p.setPen(_solid(color, w))
        for q in (a, b):
            p.drawEllipse(q, 3 * w, 3 * w)

    def labels(self, st):
        a, b = pt(st, 0), pt(st, 1)
        ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
        nx, ny = (uy, -ux) if -ux > 0 or (abs(ux) < 1e-9 and uy > 0) else (-uy, ux)
        if ny > 0:
            nx, ny = -nx, -ny
        return [Label(_lerp(a, b, 0.5), f"{self.degrees(st):.1f}°", (nx, ny), 8, "readout")]


def _clip(p0, p1, r):
    """The part of segment p0-p1 inside rect r (Liang-Barsky), or None."""
    x0, y0, dx, dy = p0.x(), p0.y(), p1.x() - p0.x(), p1.y() - p0.y()
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, x0 - r.left()), (dx, r.right() - x0), (-dy, y0 - r.top()), (dy, r.bottom() - y0)):
        if abs(pp) < 1e-12:
            if qq < 0:
                return None
            continue
        t = qq / pp
        if pp < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return QPointF(x0 + dx * t0, y0 + dy * t0), QPointF(x0 + dx * t1, y0 + dy * t1)


class Tag(Kind):
    key, name, glyph = "tag", "Tag", "note"
    variants = ("leader", "pin")
    variant_labels = {"leader": "Leader", "pin": "Pin"}
    text_field = True
    hint = "Tag: click to place shorthand on a leader, or drag from the point to where the label goes"

    def drag(self, st, end, constrain):
        a = pt(st, 0)
        if _len(a, end) < 8 * _w(st):
            end = QPointF(a.x() + 18 * _w(st), a.y() - 14 * _w(st))
        set_pt(st, 1, end)

    def create(self, st, pos, ctx):
        Kind.create(self, st, pos, ctx)
        self.drag(st, pos, False)

    def degenerate(self, st, min_extent):
        return False

    def path(self, st):
        a, b = pt(st, 0), pt(st, 1)
        path = QPainterPath(a)
        path.lineTo(b)
        w = _w(st)
        path.addEllipse(a, 3 * w, 3 * w)
        path.addRect(QRectF(b.x() - 4 * w, b.y() - 4 * w, 8 * w, 8 * w))
        return path

    def paint(self, p, st, color):
        w = _w(st)
        a, b = pt(st, 0), pt(st, 1)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(_solid(color, w))
        p.drawEllipse(a, 2.8 * w, 2.8 * w)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(a, 1.0 * w, 1.0 * w)
        if st.variant == "pin":
            return
        ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
        start = QPointF(a.x() + ux * 2.8 * w, a.y() + uy * 2.8 * w)
        p.setPen(_solid(color, w * 0.9))
        p.drawLine(start, b)
        side = 1 if b.x() >= a.x() else -1
        p.drawLine(b, QPointF(b.x() + side * 5 * w, b.y()))

    def labels(self, st):
        a, b = pt(st, 0), pt(st, 1)
        text, code = st.extra.get("text", ""), st.extra.get("code", "")
        if st.variant == "pin":
            side = 1 if b.x() >= a.x() else -1
            return [Label(a, text, (side, 0), 7, "title", code)]
        side = 1 if b.x() >= a.x() else -1
        tail = QPointF(b.x() + side * 5 * _w(st), b.y())
        return [Label(tail, text, (side, 0), 4, "title", code)]


def _normal(ux, uy, side=1):
    return (-uy * side, ux * side)


def _sample(path, n):
    """n+1 (point, unit tangent) pairs evenly along a path."""
    out = []
    L = path.length()
    for i in range(n + 1):
        t = path.percentAtLength(L * i / n) if L > 0 else 0.0
        q = path.pointAtPercent(t)
        ang = math.radians(-path.angleAtPercent(t))
        out.append((q, (math.cos(ang), math.sin(ang))))
    return out


def smooth_path(points, closed):
    """A freehand line through `points` (QPointF), smoothed with quadratic
    curves through the midpoints; closed back to its start if asked."""
    pts = list(points)
    path = QPainterPath(pts[0])
    if len(pts) < 3:
        for q in pts[1:]:
            path.lineTo(q)
    else:
        for i in range(1, len(pts) - 1):
            path.quadTo(pts[i], _lerp(pts[i], pts[i + 1], 0.5))
        path.lineTo(pts[-1])
    if closed:
        path.closeSubpath()
    return path


_SMOOTH_MEMO = {}


def stroke_smooth_path(st, closed):
    """smooth_path of a freehand stroke's points, remembered: a frame asks
    for the same outline several times (its path, bounds, dirty area,
    hit test), and a long one costs milliseconds to smooth. Keyed on the
    point list and its ends and middle, so a point added or moved while
    drawing, or a moved or resized copy, smooths afresh."""
    pts = st.points
    n = len(pts)
    a, m, b = pts[0][0], pts[n // 2][0], pts[-1][0]
    key = (id(pts), n, a.x(), a.y(), m.x(), m.y(), b.x(), b.y(), closed)
    path = _SMOOTH_MEMO.get(key)
    if path is None:
        if len(_SMOOTH_MEMO) >= 64:
            _SMOOTH_MEMO.pop(next(iter(_SMOOTH_MEMO)))
        path = _SMOOTH_MEMO[key] = smooth_path([q for q, _pr in pts], closed)
    return QPainterPath(path)   # a copy (implicitly shared) callers may change


def freehand_add(st, end, min_step):
    """Grow a freehand stroke by a drag point: a new point once it is
    min_step from the last, else the last follows the pointer."""
    last = st.points[-1][0]
    if len(st.points) < 2 or _len(last, end) >= min_step:
        st.points.append((QPointF(end), st.points[-1][1]))
    else:
        st.points[-1] = (QPointF(end), st.points[-1][1])


def _angle_from_level(dx, dy):
    """Degrees above level (screen y grows down), -180..180."""
    return math.degrees(math.atan2(-dy, dx))


class Light(Kind):
    """Lighting direction: where the light comes from and what it does to
    the form. Drag from the light to the form; the sphere at the form shows
    the lit side, the terminator and the shadow side."""
    key, name, glyph = "light", "Light", "light_dir"
    variants = ("key", "rim", "fill")
    variant_labels = {"key": "Key", "rim": "Rim", "fill": "Fill"}
    text_field = True
    hint = "Light: drag from where the light comes from to the form it lights; size the form with its handle"

    def _geo(self, st):
        a, b = pt(st, 0), pt(st, 1)
        L = _len(a, b)
        ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
        r = max(4 * _w(st), st.extra.get("r", 0.2) * L)
        return a, b, ux, uy, L, r

    def path(self, st):
        a, b, ux, uy, L, r = self._geo(st)
        path = QPainterPath(a)
        path.lineTo(b)
        path.addEllipse(b, r, r)
        path.addEllipse(a, 5 * _w(st), 5 * _w(st))
        return path

    def pad(self, st):
        return 10 * _w(st)

    def handles(self, st):
        a, b, ux, uy, L, r = self._geo(st)
        nx, ny = _normal(ux, uy)
        return {"p0": QPointF(a), "p1": QPointF(b), "r": QPointF(b.x() + nx * r, b.y() + ny * r)}

    def move_handle(self, st, name, pos, constrain):
        if name == "r":
            a, b, ux, uy, L, r = self._geo(st)
            st.extra = dict(st.extra, r=max(0.02, min(2.0, _len(b, pos) / max(L, 1e-6))))
            return
        if name == "p1":   # the form moves; the light stays where it is
            set_pt(st, 1, pos)
            return
        Kind.move_handle(self, st, name, pos, constrain)

    def paint(self, p, st, color):
        w = _w(st)
        a, b, ux, uy, L, r = self._geo(st)
        # The source: a disc with rays (key), a ring (fill), a bar (rim).
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(_solid(color, w))
        if st.variant == "fill":
            p.drawEllipse(a, 4 * w, 4 * w)
        else:
            p.setBrush(QColor(color))
            p.drawEllipse(a, 2.6 * w, 2.6 * w)
            p.setBrush(Qt.BrushStyle.NoBrush)
            for k in range(8):
                ang = k * math.pi / 4
                p.drawLine(QPointF(a.x() + math.cos(ang) * 4.2 * w, a.y() + math.sin(ang) * 4.2 * w),
                           QPointF(a.x() + math.cos(ang) * 6.6 * w, a.y() + math.sin(ang) * 6.6 * w))
        # The ray, stopping at the form.
        tip = QPointF(b.x() - ux * (r + 2 * w), b.y() - uy * (r + 2 * w))
        start = QPointF(a.x() + ux * 8 * w, a.y() + uy * 8 * w)
        if _len(a, b) > r + 10 * w:
            p.setPen(_dotted(color, w) if st.variant == "fill" else _solid(color, w * 0.9))
            p.drawLine(start, tip)
            p.setPen(_solid(color, w * 1.1))
            _head(p, tip, ux, uy, 5 * w)
        # The form: shadow side away from the light, the terminator across.
        rect = QRectF(b.x() - r, b.y() - r, 2 * r, 2 * r)
        deg = -math.degrees(math.atan2(-uy, -ux))   # toward the light, Qt's angles
        p.setPen(Qt.PenStyle.NoPen)
        if st.variant == "rim":
            # Light from behind: a bright crescent on the rim facing it.
            p.setBrush(_faint(color, 0.75))
            crescent = QPainterPath()
            crescent.addEllipse(rect)
            inner = QPainterPath()
            inner.addEllipse(rect.translated(ux * r * 0.14, uy * r * 0.14))
            _draw_path(p, crescent.subtracted(inner))
        else:
            shade = _faint(color, 0.3 if st.variant == "key" else 0.15)
            p.setBrush(shade)
            p.drawPie(rect, round((deg + 90) * 16), round(180 * 16))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(_solid(color, w))
        p.drawEllipse(rect)
        nx, ny = _normal(ux, uy)
        p.setPen(_dotted(color, w))
        p.drawLine(QPointF(b.x() + nx * r, b.y() + ny * r), QPointF(b.x() - nx * r, b.y() - ny * r))

    def labels(self, st):
        a, b, ux, uy, L, r = self._geo(st)
        ang = _angle_from_level(a.x() - b.x(), a.y() - b.y())   # where the light sits, seen from the form
        text = st.extra.get("text") or self.variant_labels.get(st.variant, "").upper()
        return [Label(a, f"{text} {ang:.0f}°", (-ux, -uy), 9, "readout")]


class Taper(Kind):
    """Taper and thickness: a limb, a horn, a strap or a panel along its
    spine, with its width at each end (and at the middle when it bulges).
    The outline shows the shape the form should have; the readout gives the
    taper as a ratio."""
    key, name, glyph = "taper", "Taper", "taper"
    variants = ("taper", "bulge", "even")
    variant_labels = {"taper": "Taper", "bulge": "Bulge", "even": "Even"}
    npoints = 3          # start, end, bend
    text_field = True
    hint = "Taper: drag along the form's spine; set the widths with the side handles, bend it with the middle one"

    def drag(self, st, end, constrain):
        a = pt(st, 0)
        end = _constrain(a, end) if constrain else end
        set_pt(st, 1, end)
        set_pt(st, 2, _lerp(a, end, 0.5))

    def _spine(self, st):
        return _quad_through(pt(st, 0), pt(st, 2), pt(st, 1))

    def widths(self, st):
        L = max(_len(pt(st, 0), pt(st, 1)), 1e-6)
        w0 = st.extra.get("w0", 0.12) * L
        w1 = st.extra.get("w1", 0.04) * L
        if st.variant == "even":
            w1 = w0
        wm = st.extra.get("wm", 0.16) * L
        return w0, wm, w1

    def _width_at(self, st, t):
        w0, wm, w1 = self.widths(st)
        if st.variant == "bulge":   # a quadratic through the three widths
            return (1 - t) * (1 - 2 * t) * w0 + 4 * t * (1 - t) * wm + t * (2 * t - 1) * w1
        return w0 + (w1 - w0) * t

    def _outline(self, st, side):
        out = []
        samples = _sample(self._spine(st), 24)
        w0, wm, w1 = self.widths(st)
        for i, (q, (tx, ty)) in enumerate(samples):
            t = i / 24
            wd = max(0.0, (1 - t) * (1 - 2 * t) * w0 + 4 * t * (1 - t) * wm + t * (2 * t - 1) * w1
                     if st.variant == "bulge" else w0 + (w1 - w0) * t)
            nx, ny = _normal(tx, ty)
            out.append(QPointF(q.x() + nx * wd * side, q.y() + ny * wd * side))
        return out

    def path(self, st):
        path = QPainterPath(self._spine(st))
        for side in (1, -1):
            pts = self._outline(st, side)
            if pts:
                path.moveTo(pts[0])
                for q in pts[1:]:
                    path.lineTo(q)
        return path

    def pad(self, st):
        return 8 * _w(st)

    def _side_handle(self, st, t, width):
        samples = _sample(self._spine(st), 24)
        q, (tx, ty) = samples[round(t * 24)]
        nx, ny = _normal(tx, ty)
        return QPointF(q.x() + nx * width, q.y() + ny * width)

    def handles(self, st):
        w0, wm, w1 = self.widths(st)
        out = {"p0": pt(st, 0), "p2": pt(st, 2), "p1": pt(st, 1), "w0": self._side_handle(st, 0, w0)}
        if st.variant != "even":
            out["w1"] = self._side_handle(st, 1, w1)
        if st.variant == "bulge":
            out["wm"] = self._side_handle(st, 0.5, self._width_at(st, 0.5))
        return out

    def move_handle(self, st, name, pos, constrain):
        if name in ("w0", "w1", "wm"):
            t = {"w0": 0, "w1": 1, "wm": 0.5}[name]
            samples = _sample(self._spine(st), 24)
            q, (tx, ty) = samples[round(t * 24)]
            nx, ny = _normal(tx, ty)
            d = abs((pos.x() - q.x()) * nx + (pos.y() - q.y()) * ny)
            L = max(_len(pt(st, 0), pt(st, 1)), 1e-6)
            # (a bulge's middle handle sits on the outline, where the width is wm)
            st.extra = dict(st.extra, **{name: max(0.002, min(2.0, d / L))})
            return
        set_pt(st, int(name[1:]), pos)

    def paint(self, p, st, color):
        w = _w(st)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(_dotted(_faint(color, 0.8), w * 0.8))
        _draw_path(p, self._spine(st))
        p.setPen(_solid(color, w))
        sides = (self._outline(st, 1), self._outline(st, -1))   # once each: they cost the most here
        for pts in sides:
            p.drawPolyline(QPolygonF(pts))
        # Thickness ticks across the form at quarters.
        p.setPen(_dotted(color, w * 0.8))
        for k in range(5):
            p.drawLine(sides[0][k * 6], sides[1][k * 6])

    def labels(self, st):
        w0, wm, w1 = self.widths(st)
        a, b = pt(st, 0), pt(st, 1)
        ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
        text = st.extra.get("text", "")
        if st.variant == "even":
            read = "EVEN"
        elif st.variant == "bulge":
            read = f"{_fmt(w0 / max(wm, 1e-6))} : 1 : {_fmt(w1 / max(wm, 1e-6))}"
        else:
            big, small = max(w0, w1), max(min(w0, w1), 1e-6)
            read = f"TAPER {_fmt(big / small)} : 1"
        out = [Label(b, read, (ux, uy), 8, "readout")]
        if text:
            out.append(Label(a, text, (-ux, -uy), 8, "title"))
        return out


class Plane(Kind):
    """Sculptural plane changes: the line where one plane turns into the
    next, with hachures down the plane that turns away. Hard breaks are
    solid, soft ones dotted; a ridge turns away on both sides."""
    key, name, glyph = "plane", "Plane break", "plane"
    variants = ("hard", "soft", "ridge")
    variant_labels = {"hard": "Hard", "soft": "Soft", "ridge": "Ridge"}
    npoints = 3
    text_field = True
    hint = ("Plane break: drag along where the plane turns; bend it with the middle handle, the side handle sets "
            "which way it turns and how far")

    def drag(self, st, end, constrain):
        Taper.drag(self, st, end, constrain)

    def path(self, st):
        return _quad_through(pt(st, 0), pt(st, 2), pt(st, 1))

    def _hl(self, st):
        L = max(_len(pt(st, 0), pt(st, 1)), 1e-6)
        return st.extra.get("hl", 0.08) * L, st.extra.get("side", 1)

    def handles(self, st):
        path = self.path(st)
        q = path.pointAtPercent(0.5)
        ang = math.radians(-path.angleAtPercent(0.5))
        nx, ny = _normal(math.cos(ang), math.sin(ang), self._hl(st)[1])
        hl = self._hl(st)[0]
        return {"p0": pt(st, 0), "p2": pt(st, 2), "p1": pt(st, 1), "hl": QPointF(q.x() + nx * hl, q.y() + ny * hl)}

    def move_handle(self, st, name, pos, constrain):
        if name == "hl":
            path = self.path(st)
            q = path.pointAtPercent(0.5)
            ang = math.radians(-path.angleAtPercent(0.5))
            nx, ny = _normal(math.cos(ang), math.sin(ang))
            d = (pos.x() - q.x()) * nx + (pos.y() - q.y()) * ny
            L = max(_len(pt(st, 0), pt(st, 1)), 1e-6)
            st.extra = dict(st.extra, hl=max(0.01, min(1.0, abs(d) / L)), side=1 if d >= 0 else -1)
            return
        set_pt(st, int(name[1:]), pos)

    def pad(self, st):
        return 6 * _w(st) + self._hl(st)[0]

    def paint(self, p, st, color):
        w = _w(st)
        path = self.path(st)
        L = path.length()
        if L <= 0:
            return
        hl, side = self._hl(st)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(_dotted(color, w * 1.2) if st.variant == "soft" else _solid(color, w * 1.3))
        _draw_path(p, path)
        step = max(5 * w, L / 40) * (1.6 if st.variant == "soft" else 1.0)
        p.setPen(_solid(_faint(color, 0.85), w * 0.7))
        lines = []
        s, k = step / 2, 0
        sides = (1, -1) if st.variant == "ridge" else (side,)
        while s < L:
            t = path.percentAtLength(s)
            q = path.pointAtPercent(t)
            ang = math.radians(-path.angleAtPercent(t))
            for sd in sides:
                nx, ny = _normal(math.cos(ang), math.sin(ang), sd)
                ln = hl * (1.0 if k % 2 == 0 else 0.55)
                lines.append(QLineF(q.x(), q.y(), q.x() + nx * ln, q.y() + ny * ln))
            s += step
            k += 1
        p.drawLines(lines)

    def labels(self, st):
        text = st.extra.get("text", "")
        if not text:
            return []
        path = self.path(st)
        ang = math.radians(-path.angleAtPercent(0))
        return [Label(pt(st, 0), text, (-math.cos(ang), -math.sin(ang)), 6, "title")]


class Bevel(Kind):
    """Bevel profiles: from the edge to a callout that draws the corner's
    cross-section as it should be: a chamfer, a round, or support loops
    holding a tight edge."""
    key, name, glyph = "bevel", "Bevel", "bevel"
    variants = ("chamfer", "round", "loops")
    variant_labels = {"chamfer": "Chamfer", "round": "Round", "loops": "Loops"}
    text_field = True
    hint = "Bevel: press on the edge and drag to where the profile callout goes; its corner handle sets the size"
    BOX = 46   # the callout's side, in line widths

    def drag(self, st, end, constrain):
        a = pt(st, 0)
        if _len(a, end) < 8 * _w(st):
            end = QPointF(a.x() + 24 * _w(st), a.y() - 24 * _w(st))
        set_pt(st, 1, end)

    def create(self, st, pos, ctx):
        Kind.create(self, st, pos, ctx)
        self.drag(st, pos, False)

    def degenerate(self, st, min_extent):
        return False

    def _box(self, st):
        s = self.BOX * _w(st)
        b = pt(st, 1)
        return QRectF(b.x() - s / 2, b.y() - s / 2, s, s)

    def size(self, st):
        return max(0.08, min(0.8, st.extra.get("size", 0.32)))

    def path(self, st):
        path = QPainterPath(pt(st, 0))
        path.lineTo(pt(st, 1))
        path.addRect(self._box(st))
        return path

    def handles(self, st):
        r = self._box(st)
        k = self.size(st)
        corner = QPointF(r.left() + r.width() * 0.22, r.bottom() - r.height() * 0.22)
        return {"p0": pt(st, 0), "p1": pt(st, 1),
                "size": QPointF(corner.x() + r.width() * 0.56 * k, corner.y() - r.height() * 0.56 * k)}

    def move_handle(self, st, name, pos, constrain):
        if name == "size":
            r = self._box(st)
            corner = QPointF(r.left() + r.width() * 0.22, r.bottom() - r.height() * 0.22)
            d = ((pos.x() - corner.x()) + (corner.y() - pos.y())) / 2 / (r.width() * 0.56)
            st.extra = dict(st.extra, size=max(0.08, min(0.8, d)))
            return
        set_pt(st, int(name[1:]), pos)

    def paint(self, p, st, color):
        w = _w(st)
        a = pt(st, 0)
        r = self._box(st)
        # The leader from the edge to the callout's nearest side.
        c = r.center()
        ux, uy = _unit(c.x() - a.x(), c.y() - a.y())
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(_solid(color, w))
        p.drawEllipse(a, 2.6 * w, 2.6 * w)
        edge = _clip(QPointF(a), c, r)
        stop = edge[0] if edge else c
        p.setPen(_dotted(color, w))
        p.drawLine(QPointF(a.x() + ux * 2.6 * w, a.y() + uy * 2.6 * w), stop)
        p.setPen(_solid(_faint(color, 0.6), w * 0.7))
        p.drawRect(r)
        # The profile: two faces meeting at the corner, as it should be.
        k = self.size(st)
        s = r.width() * 0.56
        o = QPointF(r.left() + r.width() * 0.22, r.bottom() - r.height() * 0.22)
        top = QPointF(o.x(), r.top() + r.height() * 0.1)
        right = QPointF(r.right() - r.width() * 0.1, o.y())
        cut = k * s
        p.setPen(_solid(color, w * 1.4))
        prof = QPainterPath(top)
        if st.variant == "round":
            prof.lineTo(o.x(), o.y() - cut)
            prof.quadTo(o, QPointF(o.x() + cut, o.y()))
        else:
            prof.lineTo(o.x(), o.y() - cut)
            prof.lineTo(o.x() + cut, o.y())
        prof.lineTo(right)
        # Faces turned inward: the corner reads as the outside of a solid.
        _draw_path(p, prof)
        p.setPen(_dotted(_faint(color, 0.7), w * 0.8))
        p.drawLine(o, QPointF(o.x(), o.y() - cut))
        p.drawLine(o, QPointF(o.x() + cut, o.y()))
        if st.variant == "loops":
            # Support loops: two lines close to the edge on each face.
            p.setPen(_solid(color, w * 0.8))
            for f in (1.35, 1.7):
                d = cut * f
                p.drawLine(QPointF(o.x() - 3 * w, o.y() - d), QPointF(o.x() + 3 * w, o.y() - d))
                p.drawLine(QPointF(o.x() + d, o.y() - 3 * w), QPointF(o.x() + d, o.y() + 3 * w))

    def labels(self, st):
        r = self._box(st)
        text = st.extra.get("text") or {"chamfer": "CHAMFER", "round": "ROUND", "loops": "SUPPORT LOOPS"}.get(
            st.variant, "")
        return [Label(QPointF(r.center().x(), r.bottom()), text, (0, 1), 5, "mark")]


class Rhythm(Kind):
    """Spacing and rhythm: marks on repeated features (windows, fingers,
    spikes, panel lines) along a span. Each gap reads against the others:
    Even shows how far each one is off the average, Grow the step from
    one gap to the next. Every mark is its own handle."""
    key, name, glyph = "rhythm", "Rhythm", "rhythm"
    variants = ("even", "grow")
    variant_labels = {"even": "Equal", "grow": "Grow"}   # "Even" is the row's re-space button
    text_field = True
    hint = ("Rhythm: drag along a row of repeated features, then move each mark onto one. Double-click the line to "
            "add a mark, a mark to remove it")

    def divs(self, st):
        d = st.extra.get("div")
        if d is None:
            d = even(5)
        return tuple(sorted(float(t) for t in d if 0.0 < float(t) < 1.0))

    def stops(self, st):
        return (0.0,) + self.divs(st) + (1.0,)

    def _span(self, st):
        return Measure._span(self, st)

    def _along(self, st, pos):
        return Measure._along(self, st, pos)

    def path(self, st):
        path = QPainterPath(pt(st, 0))
        path.lineTo(pt(st, 1))
        return path

    def pad(self, st):
        return 14 * _w(st)

    def handles(self, st):
        a, b = pt(st, 0), pt(st, 1)
        out = {"p0": QPointF(a), "p1": QPointF(b)}
        for i, t in enumerate(self.divs(st)):
            out[f"d{i}"] = _lerp(a, b, t)
        return out

    def move_handle(self, st, name, pos, constrain):
        if name.startswith("d") and name[1:].isdigit():
            a, b, u, n, L = self._span(st)
            if L <= 1e-6:
                return
            cur = list(self.divs(st))
            i = int(name[1:])
            if i >= len(cur):
                return
            t = self._along(st, pos) / L
            lo = (cur[i - 1] if i > 0 else 0.0) + Measure.GAP
            hi = (cur[i + 1] if i + 1 < len(cur) else 1.0) - Measure.GAP
            cur[i] = max(lo, min(hi, t))
            st.extra = dict(st.extra, div=tuple(cur))
            return
        if name in ("p0", "p1"):
            Kind.move_handle(self, st, name, pos, constrain)

    def add_division(self, st, pos):
        a, b, u, n, L = self._span(st)
        if L <= 1e-6:
            return None
        t = self._along(st, pos) / L
        cur = self.divs(st)
        if not (Measure.GAP < t < 1 - Measure.GAP) or any(abs(t - c) < Measure.GAP for c in cur):
            return None
        new = tuple(sorted(cur + (t,)))
        st.extra = dict(st.extra, div=new)
        return f"d{new.index(t)}"

    def remove_division(self, st, handle):
        if not handle or handle[0] != "d" or not handle[1:].isdigit():
            return False
        cur = list(self.divs(st))
        i = int(handle[1:])
        if i >= len(cur):
            return False
        del cur[i]
        st.extra = dict(st.extra, div=tuple(cur))
        return True

    def handle_division(self, handle):
        return bool(handle) and handle[0] == "d" and handle[1:].isdigit()

    def gaps(self, st):
        s = self.stops(st)
        return [s[i + 1] - s[i] for i in range(len(s) - 1)]

    def paint(self, p, st, color):
        w = _w(st)
        a, b, u, n, L = self._span(st)
        stops = self.stops(st)
        gaps = self.gaps(st)
        mean = sum(gaps) / len(gaps)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(_dotted(_faint(color, 0.8), w * 0.8))
        p.drawLine(a, b)
        # A bar at every mark, an arc over every gap: the beat.
        p.setPen(_solid(color, w * 1.3, flat=True))
        for t in stops:
            q = _lerp(a, b, t)
            p.drawLine(QPointF(q.x() - n[0] * 5 * w, q.y() - n[1] * 5 * w), QPointF(q.x() + n[0] * 5 * w,
                                                                                    q.y() + n[1] * 5 * w))
        for i, g in enumerate(gaps):
            q0, q1 = _lerp(a, b, stops[i]), _lerp(a, b, stops[i + 1])
            m = _lerp(q0, q1, 0.5)
            h = min(10 * w, 0.35 * g * L)
            off = abs(g - mean) / max(mean, 1e-9) > 0.1 if st.variant == "even" else False
            p.setPen(_solid(color, w * (1.4 if off else 0.9)) if off or st.variant == "grow" else _dotted(color, w))
            c = QPointF(m.x() - n[0] * (5 * w + h), m.y() - n[1] * (5 * w + h))
            _draw_path(p, _quad_through(QPointF(q0.x() - n[0] * 5 * w, q0.y() - n[1] * 5 * w), c,
                                     QPointF(q1.x() - n[0] * 5 * w, q1.y() - n[1] * 5 * w)))

    def labels(self, st):
        a, b, u, n, L = self._span(st)
        stops = self.stops(st)
        gaps = self.gaps(st)
        mean = sum(gaps) / len(gaps)
        out = []
        for i, g in enumerate(gaps):
            m = _lerp(a, b, (stops[i] + stops[i + 1]) / 2)
            at = QPointF(m.x() - n[0] * (5 * _w(st) + min(10 * _w(st), 0.35 * g * L)),
                         m.y() - n[1] * (5 * _w(st) + min(10 * _w(st), 0.35 * g * L)))
            if st.variant == "grow":
                if i == 0:
                    continue
                txt = f"×{_fmt(g / max(gaps[i - 1], 1e-9))}"
            else:
                d = (g - mean) / max(mean, 1e-9) * 100
                txt = "0" if abs(d) < 0.5 else f"{d:+.0f}%"
            out.append(Label(at, txt, (-n[0], -n[1]), 4, "num"))
        text = st.extra.get("text", "")
        out.append(Label(a, (text + " · " if text else "") + f"{len(gaps)} GAPS", (-u[0], -u[1]), 10, "readout"))
        return out


class Shape(Kind):
    """Freehand shapes for contour and silhouette critique: the negative
    space between forms (hatched), a silhouette mass (filled), or a
    corrected contour to compare with the drawing (a line)."""
    key, name, glyph = "shape", "Shape", "shape"
    variants = ("negative", "silhouette", "contour")
    variant_labels = {"negative": "Negative", "silhouette": "Silhouette", "contour": "Contour"}
    text_field = True
    hint = "Shape: draw around the negative space, the silhouette, or the contour as it should be"

    filled = True

    def drag(self, st, end, constrain):
        freehand_add(st, end, 2.5 * _w(st))

    def degenerate(self, st, min_extent):
        r = self.path(st).boundingRect()
        return len(st.points) < 3 or max(r.width(), r.height()) < min_extent

    def _smooth(self, st, closed):
        return stroke_smooth_path(st, closed)

    def path(self, st):
        return self._smooth(st, st.variant != "contour")

    def handles(self, st):
        return {}

    def move_handle(self, st, name, pos, constrain):
        pass

    def paint(self, p, st, color):
        w = _w(st)
        path = self.path(st)
        p.setBrush(Qt.BrushStyle.NoBrush)
        if st.variant == "contour":
            p.setPen(_solid(color, w * 1.4))
            _draw_path(p, path)
            return
        if st.variant == "silhouette":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(_faint(color, 0.42))
            _draw_path(p, path)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(_solid(color, w))
            _draw_path(p, path)
            return
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(hatch_brush(p, _faint(color, 0.55), 6 * w, w * 0.6))
        _draw_path(p, path)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(_dotted(color, w))
        _draw_path(p, path)

    def labels(self, st):
        text = st.extra.get("text") or {"negative": "NEGATIVE SPACE", "silhouette": "", "contour": ""}.get(
            st.variant, "")
        if not text:
            return []
        r = self.path(st).boundingRect()
        return [Label(QPointF(r.center().x(), r.top()), text, (0, -1), 6, "title")]


KINDS = {k.key: k for k in (Measure(), Angle(), Rhythm(), Taper(), Shape(), Push(), Plane(), Bevel(),
                                Flow(), Gradient(), Light(), Zone(), Align(), Tag())}
ORDER = tuple(KINDS)


def get(shape):
    return KINDS.get(shape)


def parse_marks(text):
    """"1 Chin, 2 Nipples, 3.2 Navel" -> ((1.0, "Chin"), ...): a position
    (units from the start: heads in the Heads mode) and a name, by commas.
    Unreadable parts are skipped."""
    out = []
    for part in str(text).split(","):
        bits = part.strip().split(None, 1)
        if not bits:
            continue
        try:
            at = float(bits[0])
        except ValueError:
            continue
        if 0 <= at <= 64:
            out.append((at, bits[1].strip()[:40] if len(bits) > 1 else ""))
    return tuple(sorted(out))


def format_marks(marks):
    return ", ".join(f"{fmt_heads(at)} {label}".strip() for at, label in marks or ())


def all_labels(stroke_list):
    """(Label, color, opacity) for every instrument in `stroke_list`."""
    out = []
    for st in stroke_list:
        kind = KINDS.get(getattr(st, "shape", None))
        if kind is None or len(st.points) < kind.npoints:
            continue
        for label in kind.labels(st):
            out.append((label, QColor(st.color), st.opacity))
    return out


# -- presets ---------------------------------------------------------------------------------

def _frozen(value):
    if isinstance(value, list):
        return tuple(_frozen(v) for v in value)
    if isinstance(value, dict):
        return tuple(sorted((k, _frozen(v)) for k, v in value.items()))
    return value


def preset_settings(entry):
    """(tool, variant, extra) for a library entry: an instrument preset,
    a proportion preset or a note (a tag that carries its explanation)."""
    kind = entry.get("kind")
    if kind == "proportion":
        # Format 1's fixed proportions, as a live Proportion: the segments
        # become independent divisions, the landmarks named stops.
        variant = "frame" if entry.get("layout") == "frame" else entry.get("variant", "caliper")
        marks = tuple((m["at"], m["label"]) for m in entry.get("marks", []))
        div, names = divisions_from(entry["segments"], () if variant == "frame" else marks)
        extra = {"div": div, "names": names, "unit": entry.get("unit", ""), "title": entry.get("name", "")}
        if variant == "frame":
            extra["div_x"] = tuple(lib.boundaries(entry.get("across") or entry["segments"])[1:-1])
        if entry.get("unit") == "head":
            extra["heads"] = float(sum(entry["segments"]))   # the Heads mode reads the canon too
            extra["marks"] = marks                           # in heads, for the Heads mode
        return "measure", variant, extra
    if kind == "note":
        return "tag", "leader", {"text": entry.get("name", ""), "code": entry.get("code", ""),
                                 "body": entry.get("body", ""), "discipline": entry.get("discipline", "general")}
    tool = entry.get("tool", "tag")
    k = KINDS.get(tool, KINDS["tag"])
    variant = entry.get("variant") if entry.get("variant") in k.variants else k.variants[0]
    extra = {key: _frozen(v) for key, v in (entry.get("params") or {}).items()}
    for key in ("text", "code", "body"):
        if entry.get(key) and key not in extra:
            extra[key] = entry[key]
    extra.setdefault("discipline", entry.get("discipline", "general"))
    return k.key, variant, extra


def preset_from_stroke(st, name):
    """A library entry that recreates `st`'s settings (not its position).
    A Proportion saves its divisions as they are now (div, names), so the
    preset keeps a configuration fitted to a stylized character."""
    if st.shape == "measure" and st.variant != "heads":
        st = st.copy()
        Measure()._freeze(st)
    params = {}
    for key, value in st.extra.items():
        if key in ("outline", "reach", "body", "code", "text", "discipline", "preset"):
            continue
        params[key] = [list(v) if isinstance(v, tuple) else v for v in value] if isinstance(value, tuple) else value
    disc = st.extra.get("discipline", "general")
    entry = {"kind": "instrument", "tool": st.shape, "variant": st.variant, "name": name, "params": params,
             "discipline": disc if lib.valid_id(disc) else "general"}
    for key in ("text", "code", "body"):
        if st.extra.get(key):
            entry[key] = st.extra[key]
    return entry


# -- legend ----------------------------------------------------------------------------------

LEGEND_COLUMN = 260   # a right-margin legend's column, in legend units


def legend_entries(stroke_list):
    """The crit notes on the canvas, once each, in placement order: tags
    that carry a code or an explanation. Built from the strokes every time,
    so placing, editing, undoing or erasing a note updates it."""
    out, seen = [], set()
    for st in stroke_list:
        if getattr(st, "shape", None) != "tag" or not (st.extra.get("body") or st.extra.get("code")):
            continue
        key = (st.extra.get("code", ""), st.extra.get("text", ""), st.extra.get("body", ""))
        if key in seen:
            continue
        seen.add(key)
        out.append(st)
    return out


def legend_key(entries):
    """What the legend shows of these notes: equal keys draw the same."""
    return tuple((st.extra.get("code", ""), st.extra.get("text", ""), st.extra.get("body", ""),
                  st.extra.get("discipline", ""), QColor(st.color).rgba()) for st in entries)


LEGEND_MIN_COLUMN = 230   # narrowest column a bottom legend uses
LEGEND_MAX_COLUMNS = 3


def legend_plan(entries, side, image, outer, scale, pad):
    """(rect, cols): where the legend goes, in document coordinates, and in
    how many columns, sized so every note shows in full.

    - bottom: across the whole canvas below the image, in as many columns
      as fit at a readable width (up to three); as tall as it needs.
    - right: one column beside the image; when that would run past the
      canvas's height, two, then three; past that, as tall as it needs.

    The rect may reach past `outer` (the image and its margin): the caller
    extends the margin there, on screen and in the export."""
    s = scale
    gap = 18 * s
    if side == "bottom":
        width = max(LEGEND_COLUMN * s, outer.width() - 2 * pad)
        cols = max(1, min(LEGEND_MAX_COLUMNS, int((width + gap) // (LEGEND_MIN_COLUMN * s + gap))))
        cols = min(cols, max(1, len(entries)))
        h = legend_height(entries, width, s, cols)
        return QRectF(outer.left() + pad, image.bottom() + pad, width, h), cols
    colw = LEGEND_COLUMN * s
    avail = outer.height() - 2 * pad
    for cols in range(1, LEGEND_MAX_COLUMNS + 1):
        width = cols * colw + (cols - 1) * gap
        h = legend_height(entries, width, s, cols)
        if h <= avail or cols == LEGEND_MAX_COLUMNS or cols >= len(entries):
            break
    return QRectF(image.right() + pad, outer.top() + pad, width, h), cols


def legend_inks(background):
    """(ink, muted) that read on the margin color."""
    if QColor(background).lightnessF() > 0.5:
        return QColor("#2a2826"), QColor("#5f5a54")
    return QColor("#f3f1ec"), QColor("#b9b3aa")


def legend_height(entries, width, scale=1.0, cols=1):
    return _legend(None, QRectF(0, 0, width, 1e9), entries, scale, cols)[0]


def paint_legend(painter, rect, entries, scale=1.0, cols=1, background="#F3F1EC"):
    """Paint the legend into rect; returns (height it needs, notes shown).
    What doesn't fit is counted on a last line ("+2 MORE")."""
    return _legend(painter, rect, entries, scale, cols, background)


def _legend(p, r, entries, scale, cols=1, background="#F3F1EC"):
    """The margin legend of the UI Lab studies: CRIT NOTES, a dot rule and
    the count; then each note's discipline glyph on a disc in its color,
    its code, its title and its full explanation, row by row in `cols`
    columns. Returns (height needed for all, notes drawn)."""
    from . import glyphs   # glyphs imports nothing from here; kept local for import order
    s = scale
    head = _font("mono", 9 * s, QFont.Weight.DemiBold)
    head.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0 * s)
    title = _font("sans", 11 * s, QFont.Weight.DemiBold)
    code = _font("mono", 9 * s, QFont.Weight.Bold)
    body = _font("sans", 10 * s, QFont.Weight.Normal)
    ink, muted = legend_inks(background)
    hm, cm, tm, bm = QFontMetricsF(head), QFontMetricsF(code), QFontMetricsF(title), QFontMetricsF(body)
    if p is not None:
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing, True)
        p.setClipRect(r.adjusted(-1, -1, 1, 1), Qt.ClipOperation.IntersectClip)
        p.setFont(head)
        p.setPen(ink)
        p.drawText(QPointF(r.left(), r.top() + 10 * s), "CRIT NOTES")
        count = f"{len(entries):02d}"
        p.drawText(QPointF(r.right() - hm.horizontalAdvance(count), r.top() + 10 * s), count)
        x = r.left() + hm.horizontalAdvance("CRIT NOTES") + 10 * s
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(muted)
        while x < r.right() - hm.horizontalAdvance(count) - 8 * s:
            p.drawEllipse(QPointF(x, r.top() + 6.5 * s), 0.8 * s, 0.8 * s)
            x += 4 * s
    gap = 18 * s
    cols = max(1, int(cols))
    cw = (r.width() - gap * (cols - 1)) / cols
    y = r.top() + 24 * s
    drawn = 0
    stopped = False
    more_h = cm.height() + 4 * s
    rows = [entries[i:i + cols] for i in range(0, len(entries), cols)]
    wrap = int(Qt.TextFlag.TextWordWrap)
    for ri, row in enumerate(rows):
        items, bottom = [], y + 16 * s
        for col, st in enumerate(row):
            cx = r.left() + col * (cw + gap)
            c, t, b = st.extra.get("code", ""), st.extra.get("text", ""), st.extra.get("body", "")
            # The title wraps under itself after the code (never cut short),
            # the explanation starts below it.
            tx = cx + 22 * s + (cm.horizontalAdvance(c) + 8 * s if c else 0)
            title_box = tm.boundingRect(QRectF(tx, y + 12 * s - tm.ascent(), max(10.0, cx + cw - tx), 1e6), wrap, t) \
                if t else QRectF(tx, y, 0, 12 * s)
            box = QRectF(cx + 22 * s, max(y + 18 * s, title_box.bottom() + 3 * s), max(10.0, cw - 22 * s), 1e6)
            bottom = max(bottom, title_box.bottom())
            if b:
                bottom = max(bottom, bm.boundingRect(box, wrap, b).bottom())
            items.append((st, cx, box, title_box))
        # A row is drawn whole or not at all, leaving room to say how many
        # didn't fit when more rows follow.
        fits = bottom <= r.bottom() - (0 if ri == len(rows) - 1 else more_h)
        if p is not None and not stopped and fits:
            for st, cx, box, title_box in items:
                c, t, b = st.extra.get("code", ""), st.extra.get("text", ""), st.extra.get("body", "")
                c_ = QPointF(cx + 8 * s, y + 8 * s)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(st.color))
                p.drawEllipse(c_, 8 * s, 8 * s)
                g = 8 * s * 1.15
                glyph_rows = glyphs.GLYPHS.get(st.extra.get("discipline", "general")) or glyphs.GLYPHS["note"]
                glyphs.paint(p, QRectF(c_.x() - g / 2, c_.y() - g / 2, g, g), glyph_rows, "#1F1E1C")
                p.setFont(code)
                p.setPen(ink)
                p.drawText(QPointF(box.left(), y + 12 * s), c)
                if t:
                    p.setFont(title)
                    p.drawText(title_box.adjusted(0, 0, 2 * s, 0), wrap, t)
                if b:
                    p.setFont(body)
                    p.setPen(muted)
                    p.drawText(box, int(Qt.TextFlag.TextWordWrap), b)
            drawn += len(row)
        elif p is not None:
            stopped = True
        y = bottom + 12 * s
    row_bottom = y
    if p is not None:
        if drawn < len(entries):
            p.setFont(code)
            p.setPen(muted)
            p.drawText(QPointF(r.left(), r.bottom() - 4 * s), f"+{len(entries) - drawn} MORE")
        p.restore()
    return row_bottom - r.top(), drawn


def label_transform_for_export(capture, left, top, flip_h, flip_v, size):
    """Stroke coordinates to an export's logical px: the image's top-left
    at (left, top), then the export's own mirroring."""
    t = QTransform.fromTranslate(left, top)
    if flip_h or flip_v:
        t = t * QTransform(-1 if flip_h else 1, 0, 0, -1 if flip_v else 1, size.width() if flip_h else 0,
                           size.height() if flip_v else 0)
    return t


def hit_path(kind, st, tolerance):
    stroker = QPainterPathStroker()
    stroker.setWidth(_w(st) + 2 * tolerance)
    return stroker.createStroke(kind.path(st))
