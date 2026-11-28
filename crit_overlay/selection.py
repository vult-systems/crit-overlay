"""Geometry for the Select tool: hit testing, handles, move and resize.

Works on shape and text annotations (Strokes with .shape set). Freehand
strokes aren't selectable. Everything is in stroke coordinates and returns
new Strokes; committed strokes are never changed in place (see History).
"""

import math

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QTransform
from PySide6.QtGui import QPainterPathStroker

from . import brush
from . import brushes


def selectable(stroke):
    return stroke.shape is not None and not stroke.eraser


def bounds(stroke):
    if stroke.shape == "text":
        return brush.text_rect(stroke)
    return brush.shape_path(stroke).boundingRect()


def hit(stroke, pos, tolerance):
    if stroke.shape == "text":
        return brush.text_rect(stroke).adjusted(-tolerance, -tolerance, tolerance, tolerance).contains(pos)
    stroker = QPainterPathStroker()
    stroker.setWidth(brush.shape_width(stroke.size) + 2 * tolerance)
    return stroker.createStroke(brush.shape_path(stroke)).contains(pos)


def topmost_hit(strokes, pos, tolerance):
    for stroke in reversed(list(strokes)):
        if selectable(stroke) and hit(stroke, pos, tolerance):
            return stroke
    return None


def handles(stroke):
    """{name: point}. Lines and arrows have their two ends; rectangles and
    ellipses corners and edges; text its corners (they scale it) and its
    left and right edges (they set the wrap width)."""
    if stroke.shape in ("line", "arrow"):
        return {"p0": stroke.points[0][0], "p1": stroke.points[-1][0]}
    r = bounds(stroke) if stroke.shape == "text" else QRectF(stroke.points[0][0], stroke.points[-1][0]).normalized()
    out = {"tl": r.topLeft(), "tr": r.topRight(), "bl": r.bottomLeft(), "br": r.bottomRight()}
    c = r.center()
    out.update({"l": QPointF(r.left(), c.y()), "r": QPointF(r.right(), c.y())})
    if stroke.shape != "text":
        out.update({"t": QPointF(c.x(), r.top()), "b": QPointF(c.x(), r.bottom())})
    return out


def handle_at(stroke, pos, tolerance):
    best, best_d = None, tolerance
    for name, p in handles(stroke).items():
        d = max(abs(p.x() - pos.x()), abs(p.y() - pos.y()))
        if d <= best_d:
            best, best_d = name, d
    return best


def absorb(strokes, stroke):
    """A copy of committed `stroke` that also carries the eraser strokes
    drawn over it later, so its erased parts travel with it when it is moved,
    resized or duplicated. The erasers stay in the history as they were; the
    canvas rebuild re-reveals an absorbing annotation inside them (see
    Overlay._restore_under_eraser), so nothing is erased twice."""
    strokes = list(strokes)
    dup = stroke.copy()
    idx = next((i for i, s in enumerate(strokes) if s is stroke), None)
    if idx is None:
        return dup
    have = {id(e) for e, _t in dup.erasures}
    pad = brush.shape_width(stroke.size) / 2 + 2
    area = bounds(stroke).adjusted(-pad, -pad, pad, pad)
    added = []
    for e in strokes[idx + 1:]:
        if not e.eraser or id(e) in have:
            continue
        if e.points and brushes.freehand_bounds(e).intersects(area):
            added.append((e, QTransform()))
    dup.erasures = dup.erasures + tuple(added)
    return dup


def _transform_erasures(dup, m):
    if dup.erasures:
        dup.erasures = tuple((e, t * m) for e, t in dup.erasures)
    return dup


def translated(stroke, dx, dy):
    dup = stroke.copy()
    dup.points = [(QPointF(p.x() + dx, p.y() + dy), pr) for p, pr in dup.points]
    return _transform_erasures(dup, QTransform.fromTranslate(dx, dy))


MIN_TEXT_SIZE = 2.0
MIN_TEXT_WIDTH_EMS = 1.0  # narrowest wrap width, in font sizes


def _similarity(a0, a1, b0, b1):
    """The rotation + uniform scale + translation taking a0->b0, a1->b1."""
    ax, ay = a1.x() - a0.x(), a1.y() - a0.y()
    bx, by = b1.x() - b0.x(), b1.y() - b0.y()
    d = ax * ax + ay * ay
    if d < 1e-12:
        return QTransform.fromTranslate(b0.x() - a0.x(), b0.y() - a0.y())
    # Complex division (b / a).
    re, im = (bx * ax + by * ay) / d, (by * ax - bx * ay) / d
    dx = b0.x() - (re * a0.x() - im * a0.y())
    dy = b0.y() - (im * a0.x() + re * a0.y())
    return QTransform(re, im, -im, re, dx, dy)


def _resized_text(orig, handle, pos, centered):
    """Corners scale the whole text about the opposite corner (or the
    center): the scale is the cursor's projection on the corner's diagonal,
    so the corner tracks the cursor wherever the pointer drifts. Left and
    right edges set the wrap width and keep the glyphs' size."""
    r = brush.text_rect(orig)
    dup = orig.copy()
    if handle in ("l", "r"):
        if centered:
            fixed = r.center().x()
            width = 2 * abs(pos.x() - fixed)
            left = fixed - width / 2
        else:
            fixed = r.right() if handle == "l" else r.left()
            width = fixed - pos.x() if handle == "l" else pos.x() - fixed
        width = max(width, orig.size * MIN_TEXT_WIDTH_EMS)
        if not centered:
            left = fixed - width if handle == "l" else fixed
        else:
            left = fixed - width / 2
        dup.box_width = width
        dup.points = [(brush.text_anchor(dup.font.align, left, r.top(), width), dup.points[0][1])]
        return _transform_erasures(dup, QTransform.fromTranslate(left - r.left(), 0))
    corner = QPointF(r.left() if "l" in handle else r.right(), r.top() if "t" in handle else r.bottom())
    fixed = r.center() if centered else QPointF(r.right() if "l" in handle else r.left(),
                                                 r.bottom() if "t" in handle else r.top())
    vx, vy = corner.x() - fixed.x(), corner.y() - fixed.y()
    d = vx * vx + vy * vy
    s = ((pos.x() - fixed.x()) * vx + (pos.y() - fixed.y()) * vy) / d if d > 1e-12 else 1.0
    s = max(s, MIN_TEXT_SIZE / max(orig.size, 1e-6))
    dup.size = orig.size * s
    if orig.box_width is not None:
        dup.box_width = orig.box_width * s
    left = fixed.x() + (r.left() - fixed.x()) * s
    top = fixed.y() + (r.top() - fixed.y()) * s
    dup.points = [(brush.text_anchor(dup.font.align, left, top, r.width() * s), dup.points[0][1])]
    m = QTransform(s, 0, 0, s, fixed.x() * (1 - s), fixed.y() * (1 - s))
    return _transform_erasures(dup, m)


def resized(orig, handle, pos, constrain=False, centered=False):
    """A copy of orig with `handle` dragged to pos. With constrain (Shift),
    rectangles and ellipses keep their proportions and line or arrow ends
    snap to 45-degree steps. With centered (Alt), rectangles, ellipses and
    text resize about their center. Text corners always scale
    proportionally."""
    if orig.shape == "text":
        return _resized_text(orig, handle, pos, centered)
    dup = orig.copy()
    if orig.shape in ("line", "arrow"):
        last = len(dup.points) - 1
        i, fixed = (0, last) if handle == "p0" else (last, 0)
        anchor = dup.points[fixed][0]
        if constrain:
            pos = brush.constrain_end("line", anchor, pos)
        dup.points[i] = (QPointF(pos), dup.points[i][1])
        a = (orig.points[0][0], orig.points[-1][0])
        b = (dup.points[0][0], dup.points[-1][0])
        return _transform_erasures(dup, _similarity(a[0], a[1], b[0], b[1]))
    r = QRectF(orig.points[0][0], orig.points[-1][0]).normalized()
    left, top, right, bottom = r.left(), r.top(), r.right(), r.bottom()
    c = r.center()
    if "l" in handle:
        left = pos.x()
        if centered:
            right = 2 * c.x() - left
    if "r" in handle:
        right = pos.x()
        if centered:
            left = 2 * c.x() - right
    if "t" in handle:
        top = pos.y()
        if centered:
            bottom = 2 * c.y() - top
    if "b" in handle:
        bottom = pos.y()
        if centered:
            top = 2 * c.y() - bottom
    w, h = r.width(), r.height()
    if constrain and w > 1e-6 and h > 1e-6:
        horiz, vert = ("l" in handle or "r" in handle), ("t" in handle or "b" in handle)
        if horiz and vert:
            fx = c.x() if centered else (r.right() if "l" in handle else r.left())
            fy = c.y() if centered else (r.bottom() if "t" in handle else r.top())
            mx = left if "l" in handle else right
            my = top if "t" in handle else bottom
            k = 0.5 if centered else 1.0
            s = max(abs(mx - fx) / (w * k), abs(my - fy) / (h * k))
            mx = fx + math.copysign(s * w * k, (mx - fx) or (-1 if "l" in handle else 1))
            my = fy + math.copysign(s * h * k, (my - fy) or (-1 if "t" in handle else 1))
            ox, oy = (2 * fx - mx, 2 * fy - my) if centered else (fx, fy)
            left, right = (mx, ox) if "l" in handle else (ox, mx)
            top, bottom = (my, oy) if "t" in handle else (oy, my)
        elif horiz:
            nh = h * abs(right - left) / w
            top, bottom = c.y() - nh / 2, c.y() + nh / 2
        else:
            nw = w * abs(bottom - top) / h
            left, right = c.x() - nw / 2, c.x() + nw / 2
    dup.points = [(QPointF(left, top), dup.points[0][1]), (QPointF(right, bottom), dup.points[-1][1])]
    sx = (right - left) / w if w > 1e-6 else 1.0
    sy = (bottom - top) / h if h > 1e-6 else 1.0
    m = QTransform(sx, 0, 0, sy, left - r.left() * sx, top - r.top() * sy)
    return _transform_erasures(dup, m)
