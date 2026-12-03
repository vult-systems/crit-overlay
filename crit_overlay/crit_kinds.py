"""Crit instruments (experimental, issue #37): annotation kinds for visual
critique shorthand, beyond lines and shapes.

Each kind is a Stroke shape with a few control points (stroke.points) and
its settings in stroke.extra (immutable values only: Stroke.copy shares
them). The existing machinery does the rest: drag to create, the live
preview, undo, select, move, handles, copy, the eraser and export. This
module gives each kind its geometry:

- measure   proportion caliper (default), rod, or frame, by any divisions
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

Geometry is drawn into the canvas with the stroke (so it flips with a
mirrored view and stays on the features it marks). Text never is: labels()
describes each label by an anchor in stroke coordinates and a direction,
and paint_labels() draws them in a separate pass, upright and reading
forwards, on the side the direction faces after the view's transform.

Kept free of Overlay state so it can be unit-tested directly.
"""

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainterPath, QPainterPathStroker, QPen, QTransform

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


def _solid(color, w, flat=False):
    pen = QPen(QColor(color), w)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap if flat else Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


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


def paint_labels(painter, items, transform, scale=1.0, plates=False, bounds=None):
    """Draw labels: items are (Label, QColor, opacity). `transform` maps
    stroke coordinates to the painter's; `scale` is the size of one screen
    px in the painter's units (1 on screen; image px per screen px in an
    export). Never mirrored: a flipped transform only changes which side a
    label sits on. With `bounds`, labels are nudged inside it (an export's
    edges)."""
    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing, True)
    painter.setRenderHint(painter.RenderHint.TextAntialiasing, True)
    for label, color, opacity in items:
        if not label.text and not label.code:
            continue
        v = transform.map(label.at)
        d = transform.map(QPointF(label.at.x() + label.direction[0], label.at.y() + label.direction[1])) - v
        dx, dy = _unit(d.x(), d.y())
        anchor = QPointF(v.x() + dx * label.dist * scale, v.y() + dy * label.dist * scale)
        kind, px, weight, caps = _ROLE[label.role]
        font = _font(kind, px * scale, weight)
        text = label.text.upper() if caps else label.text
        code_font = _font("mono", 10 * scale, QFont.Weight.Bold)
        fm, cm = QFontMetricsF(font), QFontMetricsF(code_font)
        pad = (5 if plates else 0) * scale
        gap = 6 * scale if label.code and text else 0
        cw = cm.horizontalAdvance(label.code) if label.code else 0
        tw = fm.horizontalAdvance(text) if text else 0
        if plates:   # the code on its own colored part, the text on paper
            w = (cw + 2 * pad if label.code else 0) + (tw + 2 * pad if text else 0)
        else:
            w = cw + gap + tw
        h = max(fm.height(), cm.height() if label.code else 0) + (4 * scale if plates else 0)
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
        painter.setOpacity(max(0.05, min(1.0, opacity)))
        if plates:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(PAPER))
            painter.drawRoundedRect(box, 3 * scale, 3 * scale)
            text_left = box.left()
            if label.code:
                code_box = QRectF(box.left(), box.top(), cw + 2 * pad, h)
                painter.setBrush(QColor(color))
                painter.drawRoundedRect(code_box, 3 * scale, 3 * scale)
                painter.setFont(code_font)
                painter.setPen(QColor(PAPER_INK))
                painter.drawText(code_box, Qt.AlignmentFlag.AlignCenter, label.code)
                text_left = code_box.right()
            if text:
                painter.setFont(font)
                painter.setPen(QColor(PAPER_INK))
                painter.drawText(QRectF(text_left, box.top(), tw + 2 * pad, h), Qt.AlignmentFlag.AlignCenter, text)
            continue
        # No plate: the text in the annotation color with a thin dark halo,
        # so it reads over light and dark artwork without hiding it.
        path = QPainterPath()
        base = box.top() + (h + fm.ascent() - fm.descent()) / 2
        if label.code:
            path.addText(QPointF(box.left(), base), code_font, label.code)
        if text:
            path.addText(QPointF(box.left() + cw + gap, base), font, text)
        halo = QColor(0, 0, 0, 150) if QColor(color).lightnessF() > 0.45 else QColor(255, 255, 255, 170)
        painter.setPen(QPen(halo, 2.6 * scale, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawPath(path)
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


class Measure(Kind):
    key, name, glyph = "measure", "Proportion", "proportion"
    variants = ("caliper", "rod", "frame", "heads")
    variant_labels = {"caliper": "Ticks", "rod": "Rod", "frame": "Frame", "heads": "Heads"}
    hint = "Proportion: drag along what you measure (top of the head to the soles, a prop's height)"
    HEADS_HINT = ("Heads tall: drag crown to soles, then move the chin handle to the chin. The art sets the canon. "
                  "Shift+drag an end to fit it at another scale")

    # -- heads tall: the head unit from the art, repeated down the body ---------------------
    #
    # Geometry: crown (p0) and soles (p1), and the body's height in heads
    # (extra["heads"], fractional). The chin follows from them, so the chin
    # handle sets the head unit and the ends set the body height; with
    # Shift an end keeps the canon (the head unit scales with the body),
    # which fits a saved character over a sculpt at another scale.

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
        return {"p0": a, "chin": self._at(a, u, n, unit), "p1": b, "ext": self._at(a, u, n, unit * 0.5, ext)}

    def _heads_move(self, st, name, pos, constrain):
        a, b, u, n, L, H, unit, ext = self._heads_geo(st)
        extra = dict(st.extra)
        if name == "chin":
            d = (pos.x() - a.x()) * u[0] + (pos.y() - a.y()) * u[1]
            extra["heads"] = L / max(L / 40.0, min(L, d))
        elif name == "ext":
            d = abs((pos.x() - a.x()) * n[0] + (pos.y() - a.y()) * n[1])
            extra["hext"] = d / max(L, 1e-6)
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
                p.drawEllipse(self._at(a, u, n, at * unit, ext), 1.8 * w, 1.8 * w)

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
        for at, text in st.extra.get("marks") or ():
            if text and 0 <= at * unit <= L + 1e-6:
                out.append(Label(self._at(a, u, n, at * unit, ext), text, n, 6, "mark"))
        out.append(Label(b, f"{fmt_heads(H)} HEADS TALL", u, 10, "readout"))
        title = st.extra.get("title", "")
        if title:
            out.append(Label(a, title, (-u[0], -u[1]), 10, "mark"))
        return out

    def _span(self, st):
        a, b = pt(st, 0), pt(st, 1)
        ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
        side = st.extra.get("side", 1)
        # n: toward the subject (to the right of a span drawn downward).
        # Ticks and landmarks go the other way, so nothing crosses the work.
        return a, b, (ux, uy), (uy * side, -ux * side), _len(a, b)

    @staticmethod
    def segs(st):
        seg = st.extra.get("seg") or (1.0,) * 4
        return tuple(float(s) for s in seg)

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
            for t in lib.boundaries(self.segs(st)):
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
            return {"tl": r.topLeft(), "tr": r.topRight(), "bl": r.bottomLeft(), "br": r.bottomRight()}
        out = Kind.handles(self, st)
        if st.variant == "rod":
            a, b, u, n, L = self._span(st)
            ext = st.extra.get("ext", 0.35) * L
            m = _lerp(a, b, lib.boundaries(self.segs(st))[1])
            out["ext"] = QPointF(m.x() + n[0] * ext, m.y() + n[1] * ext)
        return out

    def move_handle(self, st, name, pos, constrain):
        if st.variant == "heads":
            self._heads_move(st, name, pos, constrain)
            return
        if st.variant == "frame":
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
            return
        if name in ("chin", "ext") and name not in self.handles(st):
            return   # a handle of another variant (switched mid-drag)
        if name == "ext":
            a, b, u, n, L = self._span(st)
            m = _lerp(a, b, lib.boundaries(self.segs(st))[1])
            d = (pos.x() - m.x()) * n[0] + (pos.y() - m.y()) * n[1]
            extra = dict(st.extra)
            if d < 0:   # dragged across the span: the lines go to the other side
                extra["side"] = -extra.get("side", 1)
                d = -d
            extra["ext"] = max(0.0, d / max(L, 1e-6))
            st.extra = extra
            return
        Kind.move_handle(self, st, name, pos, constrain)

    def paint(self, p, st, color):
        if st.variant == "heads":
            self._heads_paint(p, st, color)
            return
        w = _w(st)
        segs = self.segs(st)
        bounds = lib.boundaries(segs)
        total = sum(segs)
        marks = st.extra.get("marks") or ()
        if st.variant == "frame":
            r = self._rect(st)
            across = tuple(st.extra.get("across") or segs)
            p.setPen(_dotted(color, w))
            for t in lib.boundaries(across)[1:-1]:
                x = r.left() + r.width() * t
                p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            for t in bounds[1:-1]:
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
            for i in range(len(segs)):
                q0, q1 = _lerp(a, b, bounds[i]), _lerp(a, b, bounds[i + 1])
                poly = QPainterPath(q0)
                poly.lineTo(q1)
                poly.lineTo(q1.x() - n[0] * band, q1.y() - n[1] * band)
                poly.lineTo(q0.x() - n[0] * band, q0.y() - n[1] * band)
                poly.closeSubpath()
                p.setBrush(QColor(color) if i % 2 == 0 else Qt.BrushStyle.NoBrush)
                p.drawPath(poly)
            ext = st.extra.get("ext", 0.35) * L
            p.setPen(_dotted(color, w))
            for t in bounds[1:-1]:
                q = _lerp(a, b, t)
                p.drawLine(q, QPointF(q.x() + n[0] * ext, q.y() + n[1] * ext))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            for at, _label in marks:
                q = _lerp(a, b, at / total)
                p.drawEllipse(QPointF(q.x() + n[0] * ext, q.y() + n[1] * ext), 1.6 * w, 1.6 * w)
            p.setPen(_solid(color, w * 1.4, flat=True))
            for q in (a, b):
                p.drawLine(QPointF(q.x() - n[0] * (band + 3 * w), q.y() - n[1] * (band + 3 * w)),
                           QPointF(q.x() + n[0] * 3 * w, q.y() + n[1] * 3 * w))
            return
        # Caliper: a hairline spine, ticks on the outer side, landmarks as dots.
        p.setPen(_solid(color, w))
        p.drawLine(a, b)
        for i, t in enumerate(bounds):
            q = _lerp(a, b, t)
            long = 6 * w if 0 < i < len(bounds) - 1 else 0
            if long:
                p.drawLine(q, QPointF(q.x() - n[0] * long, q.y() - n[1] * long))
            if i < len(segs):
                m = _lerp(a, b, (bounds[i] + bounds[i + 1]) / 2)
                p.drawLine(m, QPointF(m.x() - n[0] * 3 * w, m.y() - n[1] * 3 * w))
        p.setPen(_solid(color, w * 1.4, flat=True))
        for q in (a, b):
            p.drawLine(QPointF(q.x() - n[0] * 7 * w, q.y() - n[1] * 7 * w), QPointF(q.x() + n[0] * 3 * w,
                                                                                    q.y() + n[1] * 3 * w))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        for at, _label in marks:
            p.drawEllipse(_lerp(a, b, at / total), 1.8 * w, 1.8 * w)

    def labels(self, st):
        if st.variant == "heads":
            return self._heads_labels(st)
        segs = self.segs(st)
        bounds = lib.boundaries(segs)
        total = sum(segs)
        marks = st.extra.get("marks") or ()
        out = []
        unit = st.extra.get("unit", "")
        if st.variant == "frame":
            r = self._rect(st)
            across = tuple(st.extra.get("across") or segs)
            for i, v in enumerate(segs):
                y = r.top() + r.height() * (bounds[i] + bounds[i + 1]) / 2
                out.append(Label(QPointF(r.left(), y), f"{v:g}", (-1, 0), 6, "num"))
            ab = lib.boundaries(across)
            for i, v in enumerate(across):
                x = r.left() + r.width() * (ab[i] + ab[i + 1]) / 2
                out.append(Label(QPointF(x, r.top()), f"{v:g}", (0, -1), 5, "num"))
            out.append(Label(r.bottomRight(), f"W:H {r.width() / max(r.height(), 1e-6):.2f}", (0, 1), 6, "readout"))
            return out
        a, b, u, n, L = self._span(st)
        if len(segs) <= 40:
            for i in range(len(segs)):
                m = _lerp(a, b, (bounds[i] + bounds[i + 1]) / 2)
                if st.variant == "rod":
                    out.append(Label(m, f"{i + 1}", (-n[0], -n[1]), 13, "num"))
                else:
                    out.append(Label(m, f"{i + 1:02d}", n, 5, "num"))
        ext = st.extra.get("ext", 0.35) * L if st.variant == "rod" else 0
        for at, text in marks:
            if not text:
                continue
            q = _lerp(a, b, at / total)
            if st.variant == "rod":
                out.append(Label(QPointF(q.x() + n[0] * ext, q.y() + n[1] * ext), text, n, 6, "mark"))
            else:
                out.append(Label(q, text, (-n[0], -n[1]), 11, "mark"))
        unit_txt = f" {unit.upper()}S" if unit and total != 1 else (f" {unit.upper()}" if unit else "")
        out.append(Label(a, f"{total:g}{unit_txt}", (-u[0], -u[1]), 10, "readout"))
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
    variants = ("chevrons", "arrow", "dashes")
    variant_labels = {"chevrons": "Chevrons", "arrow": "Arrow", "dashes": "Dashes"}
    npoints = 3          # start, end, bend (the curve passes through it)
    text_field = True
    hint = "Flow: drag the direction the eye or form should travel; bend it with the middle handle"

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
        p.drawPath(path)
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
    variants = ("value", "temperature", "focus")
    variant_labels = {"value": "Value", "temperature": "Temp", "focus": "Focus"}
    ENDS = {"value": ("LIGHT", "DARK"), "temperature": ("WARM", "COOL"), "focus": ("SHARP", "SOFT")}
    hint = "Gradient: drag from where it should start to where it should end"

    def paint(self, p, st, color):
        w = _w(st)
        a, b = pt(st, 0), pt(st, 1)
        L = _len(a, b)
        ux, uy = _unit(b.x() - a.x(), b.y() - a.y())
        n = max(4, min(60, int(L / (5.5 * w))))
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(n + 1):
            t = i / n
            q = _lerp(a, b, t)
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
        return [Label(a, start, (-ux, -uy), 8, "mark"), Label(b, end, (ux, uy), 8, "mark")]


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
            p.setPen(_solid(_faint(color, 0.8), w * 0.7))
            step = 5.5 * w
            k = -r.height()
            while k < r.width():
                p.drawLine(QPointF(r.left() + k, r.bottom()), QPointF(r.left() + k + r.height(), r.top()))
                if v == "cross":
                    p.drawLine(QPointF(r.left() + k, r.top()), QPointF(r.left() + k + r.height(), r.bottom()))
                k += step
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
            for _ in range(min(count, 900)):
                q = QPointF(rng.uniform(r.left(), r.right()), rng.uniform(r.top(), r.bottom()))
                ang = rng.uniform(0, math.pi)
                ln = rng.uniform(1.5, 6.5) * w
                p.drawLine(q, QPointF(q.x() + math.cos(ang) * ln, q.y() + math.sin(ang) * ln))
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
        p.drawPath(region)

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
        p.drawPath(curve)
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


KINDS = {k.key: k for k in (Measure(), Angle(), Flow(), Gradient(), Zone(), Push(), Align(), Tag())}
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
        variant = "frame" if entry.get("layout") == "frame" else entry.get("variant", "caliper")
        extra = {"seg": tuple(entry["segments"]), "marks": tuple((m["at"], m["label"]) for m in entry.get("marks", [])),
                 "unit": entry.get("unit", ""), "title": entry.get("name", "")}
        if entry.get("across"):
            extra["across"] = tuple(entry["across"])
        if entry.get("unit") == "head":
            extra["heads"] = float(sum(entry["segments"]))   # the Heads mode reads the canon too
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
    """A library entry that recreates `st`'s settings (not its position)."""
    params = {}
    for key, value in st.extra.items():
        if key in ("outline", "reach", "body", "code", "text", "discipline", "preset"):
            continue
        params[key] = [list(v) if isinstance(v, tuple) else v for v in value] if isinstance(value, tuple) else value
    disc = st.extra.get("discipline", "general")
    entry = {"kind": "instrument", "tool": st.shape, "variant": st.variant, "name": name, "params": params,
             "discipline": disc if disc in lib.DISCIPLINES else "general"}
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
