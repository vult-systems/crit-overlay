"""Geometry for the Select tool: hit testing, handles, move, resize and
rotate.

Works on shape and text annotations (Strokes with .shape set) and on
freehand drawings, which move but don't resize or rotate (no handles).
Erasers aren't selectable. Everything is in stroke coordinates and returns
new Strokes; committed strokes are never changed in place (see History).
"""

import math

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath, QPainterPathStroker, QPolygonF, QTransform

from . import brush
from . import brushes
from . import crit_kinds


def selectable(stroke):
    return not stroke.eraser and (stroke.shape is not None or bool(stroke.points))


def freehand_rect(stroke):
    """A drawing's box: its path, out by the brush's radius."""
    xs = [p.x() for p, _ in stroke.points]
    ys = [p.y() for p, _ in stroke.points]
    r = freehand_radius(stroke)
    return QRectF(min(xs) - r, min(ys) - r, max(xs) - min(xs) + 2 * r, max(ys) - min(ys) + 2 * r)


def freehand_radius(stroke):
    return max(0.5, stroke.size * getattr(stroke.brush, "scale", 1.0) / 2)


def bounds(stroke):
    """The annotation's axis-aligned bounding box on the canvas."""
    return brush.local_transform(stroke).mapRect(local_bounds(stroke))


def local_bounds(stroke):
    if stroke.shape is None:
        return freehand_rect(stroke)
    if stroke.shape in ("line", "arrow", "rect", "ellipse"):
        return brush.shape_path(stroke).boundingRect()
    return brush.local_rect(stroke)


def outline(stroke):
    """The annotation's box on the canvas, rotated with it (a QPolygonF)."""
    return brush.local_transform(stroke).map(QPolygonF(local_bounds(stroke)))


def outline_rects(stroke):
    """The boxes the selection outline draws, in local coordinates: one,
    or a callout's region and its magnified view separately."""
    if stroke.shape == "callout" and stroke.extra.get("dest") is not None:
        return [brush.callout_source_rect(stroke), QRectF(stroke.extra["dest"])]
    return [local_bounds(stroke)]


def center(stroke):
    return brush.local_transform(stroke).map(local_bounds(stroke).center())


def to_local(stroke, pos):
    """A canvas point in the annotation's unrotated coordinates."""
    inverse, _ok = brush.local_transform(stroke).inverted()
    return inverse.map(QPointF(pos))


def rotatable(stroke):
    return stroke is not None and stroke.shape in brush.ROTATABLE


FILLED = ("marker", "callout")  # hit anywhere inside, not only on the outline (and regions shown inside)


def hit(stroke, pos, tolerance):
    if stroke.shape is None:
        # A drawing: near its path, within the brush's reach.
        path = QPainterPath(stroke.points[0][0])
        for p, _ in stroke.points[1:]:
            path.lineTo(p)
        if len(stroke.points) == 1:
            path.lineTo(stroke.points[0][0] + QPointF(0.01, 0))
        stroker = QPainterPathStroker()
        stroker.setWidth(2 * (freehand_radius(stroke) + tolerance))
        return stroker.createStroke(path).contains(QPointF(pos))
    pos = to_local(stroke, pos)
    kind = crit_kinds.get(stroke.shape)
    if kind is not None:
        if kind.filled:
            return _filled_hit(kind.path(stroke), pos, tolerance)
        return crit_kinds.hit_path(kind, stroke, tolerance).contains(pos)
    if stroke.shape == "callout":
        return callout_part_at(stroke, pos, tolerance) is not None
    if (stroke.shape in FILLED or brush.fill_color(stroke) is not None or brush.hatch_of(stroke) is not None
            or brush.dims(stroke)):   # shown inside (a fill, hatch, a spotlight): anywhere inside
        return _filled_hit(brush.shape_path(stroke), pos, tolerance)
    if stroke.shape == "text":
        return brush.text_rect(stroke).adjusted(-tolerance, -tolerance, tolerance, tolerance).contains(pos)
    stroker = QPainterPathStroker()
    stroker.setWidth(brush.line_width(stroke) + 2 * tolerance)
    return stroker.createStroke(brush.shape_path(stroke)).contains(pos)


def erase_hit(stroke, pos, radius):
    """Does an eraser of `radius` at `pos` (canvas coordinates) touch this
    structured annotation? What is drawn counts, not the bounding box: an
    outline (and a callout's connectors) within reach, or anywhere inside
    a filled region (a marker, spotlight, callout region or view, a filled
    rectangle or ellipse), or the text's block."""
    if not selectable(stroke) or not is_annotation(stroke):
        return False
    local = to_local(stroke, pos)
    if stroke.shape == "callout":
        kind = stroke.variant or "ellipse"
        regions = [brush.callout_source_rect(stroke)]
        if stroke.extra.get("dest") is not None:
            regions.append(QRectF(stroke.extra["dest"]))
        for r in regions:
            if _filled_hit(brush._region_path(kind, r), local, radius):
                return True
        if stroke.extra.get("lines", True):
            for a, b in brush.callout_lines(stroke):
                path = QPainterPath(a)
                path.lineTo(b)
                stroker = QPainterPathStroker()
                stroker.setWidth(brush.line_width(stroke) + 2 * radius)
                if stroker.createStroke(path).contains(local):
                    return True
        return False
    return hit(stroke, pos, radius)


def is_annotation(stroke):
    """A structured annotation (shape, text, critique), not a freehand
    stroke: the eraser removes these whole."""
    return stroke.shape is not None


def _filled_hit(path, pos, tolerance):
    if path.contains(pos):
        return True
    stroker = QPainterPathStroker()
    stroker.setWidth(2 * tolerance)
    return stroker.createStroke(path).contains(pos)


def callout_part_at(stroke, pos, tolerance):
    """"dest" (the magnified view), "source" (the region it shows) or
    None. The destination wins where they overlap: it is drawn on top."""
    dest = stroke.extra.get("dest")
    if dest is not None and dest.adjusted(-tolerance, -tolerance, tolerance, tolerance).contains(pos):
        return "dest"
    src = brush.callout_source_rect(stroke)
    if src.adjusted(-tolerance, -tolerance, tolerance, tolerance).contains(pos):
        return "source"
    return None


def topmost_hit(strokes, pos, tolerance):
    for stroke in reversed(list(strokes)):
        if selectable(stroke) and hit(stroke, pos, tolerance):
            return stroke
    return None


def handles(stroke, rotate_distance=None):
    """{name: canvas point}. Lines and arrows have their two ends;
    rectangles and ellipses corners and edges; text its corners (they scale
    it) and its left and right edges (they set the wrap width). With
    rotate_distance, rotatable annotations also get "rotate", that far
    above the middle of the top edge, in the annotation's own up
    direction."""
    if stroke.shape is None:
        return {}   # a drawing moves; it doesn't resize or rotate
    kind = crit_kinds.get(stroke.shape)
    if kind is not None:
        return kind.handles(stroke)
    if stroke.shape in ("line", "arrow"):
        return {"p0": stroke.points[0][0], "p1": stroke.points[-1][0]}
    if stroke.shape == "callout":
        # The destination's corners size it; the source's corner sets the
        # magnification.
        d = stroke.extra.get("dest") or brush.callout_source_rect(stroke)
        src = brush.callout_source_rect(stroke)
        return {"tl": d.topLeft(), "tr": d.topRight(), "bl": d.bottomLeft(), "br": d.bottomRight(),
                "src": src.bottomRight()}
    if stroke.shape == "marker":
        r = brush.local_rect(stroke)
        return {"tl": r.topLeft(), "tr": r.topRight(), "bl": r.bottomLeft(), "br": r.bottomRight()}
    r = brush.local_rect(stroke)
    c = r.center()
    out = {"tl": r.topLeft(), "tr": r.topRight(), "bl": r.bottomLeft(), "br": r.bottomRight(),
           "l": QPointF(r.left(), c.y()), "r": QPointF(r.right(), c.y())}
    if stroke.shape != "text":
        out.update({"t": QPointF(c.x(), r.top()), "b": QPointF(c.x(), r.bottom())})
    if rotate_distance is not None and rotatable(stroke):
        out["rotate"] = QPointF(c.x(), r.top() - rotate_distance)
    m = brush.local_transform(stroke)
    return {name: m.map(p) for name, p in out.items()}


def handle_at(stroke, pos, tolerance, rotate_distance=None):
    best, best_d = None, tolerance
    for name, p in handles(stroke, rotate_distance).items():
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
    pad = brush.line_width(stroke) / 2 + 2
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


def translated(stroke, dx, dy, part=None):
    """A copy moved by (dx, dy). For a callout, part "dest" or "source"
    moves only that piece (the magnified view, or the region it shows)."""
    dup = stroke.copy()
    if stroke.shape == "callout" and part == "dest":
        dup.extra["dest"] = dup.extra["dest"].translated(dx, dy)
        return dup
    dup.points = [(QPointF(p.x() + dx, p.y() + dy), pr) for p, pr in dup.points]
    if stroke.shape == "callout" and part is None and dup.extra.get("dest") is not None:
        dup.extra["dest"] = dup.extra["dest"].translated(dx, dy)
    if stroke.shape == "callout" and part == "source":
        return dup
    return _transform_erasures(dup, QTransform.fromTranslate(dx, dy))


MIN_ZOOM, MAX_ZOOM = 1.0, 12.0
MIN_CALLOUT = 6.0  # smallest source or view side, in image px


def _projected_scale(pos, fixed, corner):
    """How far along the fixed-to-corner diagonal the pointer is (1 = the
    corner itself), so a corner follows the pointer wherever it drifts."""
    vx, vy = corner.x() - fixed.x(), corner.y() - fixed.y()
    d = vx * vx + vy * vy
    if d < 1e-12:
        return 1.0
    return ((pos.x() - fixed.x()) * vx + (pos.y() - fixed.y()) * vy) / d


def _resized_callout(orig, handle, pos, constrain):
    """Each handle changes only its own part, in proportion, so the image
    in the view is never stretched: a view corner scales the view about
    the opposite corner, the region's corner scales the region about its
    center. The other part stays; the zoom (view / region) follows,
    within MIN_ZOOM..MAX_ZOOM."""
    dup = orig.copy()
    dest = QRectF(orig.extra["dest"])
    src = brush.callout_source_rect(orig)
    if handle == "src":
        c = src.center()
        s = _projected_scale(pos, c, src.bottomRight())
        lo = max(MIN_CALLOUT / max(min(src.width(), src.height()), 1e-6), dest.width() / MAX_ZOOM / src.width())
        hi = dest.width() / MIN_ZOOM / src.width()
        s = max(lo, min(hi, s))
        dup.extra["src_size"] = (src.width() * s, src.height() * s)
        return dup
    fixed = QPointF(dest.right() if "l" in handle else dest.left(), dest.bottom() if "t" in handle else dest.top())
    corner = QPointF(dest.left() if "l" in handle else dest.right(), dest.top() if "t" in handle else dest.bottom())
    s = _projected_scale(pos, fixed, corner)
    lo = max(MIN_CALLOUT / max(min(dest.width(), dest.height()), 1e-6), src.width() * MIN_ZOOM / dest.width())
    hi = src.width() * MAX_ZOOM / dest.width()
    s = max(lo, min(hi, s))
    w, h = dest.width() * s, dest.height() * s
    left = fixed.x() - w if "l" in handle else fixed.x()
    top = fixed.y() - h if "t" in handle else fixed.y()
    dup.extra["dest"] = QRectF(left, top, w, h)
    return dup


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
        return dup, QTransform.fromTranslate(left - r.left(), 0)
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
    return dup, QTransform(s, 0, 0, s, fixed.x() * (1 - s), fixed.y() * (1 - s))


def resized(orig, handle, pos, constrain=False, centered=False):
    """A copy of orig with `handle` dragged to canvas point pos. With
    constrain (Shift), rectangles and ellipses keep their proportions and
    line or arrow ends snap to 45-degree steps. With centered (Alt),
    rectangles, ellipses and text resize about their center. Text corners
    always scale proportionally.

    A rotated annotation is resized in its own unrotated coordinates, then
    shifted so the point that should stay still (the opposite corner or
    edge, or the center) stays where it was on the canvas."""
    if orig.shape == "callout":
        return _resized_callout(orig, handle, pos, constrain)
    kind = crit_kinds.get(orig.shape)
    if kind is not None:
        # Each handle moves its own control point; the kind keeps the rest.
        dup = orig.copy()
        kind.move_handle(dup, handle, QPointF(pos), constrain)
        return dup
    if orig.shape == "marker":
        constrain = True  # markers stay round (or square)
    before = brush.local_transform(orig)
    inverse, _ok = before.inverted()
    flat = orig.copy()
    flat.rotation = 0.0
    flat.erasures = ()
    fixed = _fixed_point(flat, handle, centered)
    dup, m = _resized_local(flat, handle, inverse.map(QPointF(pos)), constrain, centered)
    dup.rotation = orig.rotation
    shift = before.map(fixed) - brush.local_transform(dup).map(fixed)
    if abs(shift.x()) > 1e-9 or abs(shift.y()) > 1e-9:
        dup.points = [(p + shift, pr) for p, pr in dup.points]
        m = m * QTransform.fromTranslate(shift.x(), shift.y())
    dup.erasures = orig.erasures
    return _transform_erasures(dup, inverse * m * brush.local_transform(dup))


def _fixed_point(flat, handle, centered):
    """The local point a resize from `handle` keeps still."""
    if flat.shape in ("line", "arrow"):
        return QPointF(flat.points[-1 if handle == "p0" else 0][0])
    r = brush.local_rect(flat)
    c = r.center()
    if flat.shape == "text" and handle in ("l", "r"):
        # Rewrapping changes the height; the top edge stays put.
        x = c.x() if centered else (r.right() if handle == "l" else r.left())
        return QPointF(x, r.top())
    if centered:
        return c
    x = r.right() if "l" in handle else r.left() if "r" in handle else c.x()
    y = r.bottom() if "t" in handle else r.top() if "b" in handle else c.y()
    return QPointF(x, y)


def rotated(orig, angle):
    """A copy of orig turned to `angle` degrees about its visual center."""
    dup = orig.copy()
    dup.rotation = normalize_angle(angle)
    before = brush.local_transform(orig)
    c = brush.local_rect(orig).center()
    shift = before.map(c) - brush.local_transform(dup).map(c)
    dup.points = [(p + shift, pr) for p, pr in dup.points]
    inverse, _ok = before.inverted()
    return _transform_erasures(dup, inverse * brush.local_transform(dup))


def normalize_angle(angle):
    """Degrees in (-180, 180], with -0 and float dust cleaned up."""
    a = math.fmod(float(angle), 360.0)
    if a > 180.0:
        a -= 360.0
    elif a <= -180.0:
        a += 360.0
    a = round(a, 6)
    return 0.0 if a == 0 else a


def snap_angle(angle, step=15.0):
    return normalize_angle(round(angle / step) * step)


def _resized_local(orig, handle, pos, constrain, centered):
    """resized() in unrotated coordinates: (new stroke, the local
    transform from the old geometry to the new, for erasers)."""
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
        return dup, _similarity(a[0], a[1], b[0], b[1])
    lasso = brush.is_lasso(orig)
    r = brush.points_rect(orig) if lasso else QRectF(orig.points[0][0], orig.points[-1][0]).normalized()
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
    sx = (right - left) / w if w > 1e-6 else 1.0
    sy = (bottom - top) / h if h > 1e-6 else 1.0
    m = QTransform(sx, 0, 0, sy, left - r.left() * sx, top - r.top() * sy)
    if lasso:   # every point scales with the box
        dup.points = [(m.map(p), pr) for p, pr in dup.points]
        return dup, m
    dup.points = [(QPointF(left, top), dup.points[0][1]), (QPointF(right, bottom), dup.points[-1][1])]
    return dup, m
