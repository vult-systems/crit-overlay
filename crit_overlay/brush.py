"""Shapes, text and the layer helpers they share.

Freehand painting is libmypaint (mypaint_engine.py, brushes.py). This module
draws the editable annotations: shapes and text, each flattened opaque on its
own small layer so a translucent annotation never darkens where it overlaps
itself; callers apply stroke.opacity once when compositing.

Layers are allocated at the monitor's device pixel ratio (new_layer), so on
a 150% or 200% display they render at full physical resolution. All
coordinates stay logical; QPainter applies the ratio.
"""

import math
from collections import OrderedDict

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import (QAbstractTextDocumentLayout, QColor, QFont, QFontMetricsF, QPainter, QPainterPath,
                           QPalette, QPen, QPixmap, QTextDocument, QTextOption, QTransform)

from . import crit_kinds
from . import strokes

MIN_WIDTH_FACTOR = 0.35
PRESSURE_WIDTH_FACTOR = 1.15

# Shape outlines use the width a constant-pressure line had in the first
# engine, so shape sizes stay as they were.
SPEED_THIN_PX_PER_S = 2600.0
SPEED_WIDTH_FLOOR = 0.55


def effective_pressure(pressure, speed_px_s):
    """Blend raw pressure with movement speed into one width-driving value."""
    pressure = max(0.1, min(1.0, pressure))
    speed_t = max(0.0, min(1.0, speed_px_s / SPEED_THIN_PX_PER_S))
    return pressure * (1.0 - speed_t * (1.0 - SPEED_WIDTH_FLOOR))


def width_for(base_size, blended_pressure):
    return base_size * (MIN_WIDTH_FACTOR + blended_pressure * PRESSURE_WIDTH_FACTOR)


def new_layer(logical_size, dpr=1.0):
    """Transparent pixmap covering logical_size at device pixel ratio dpr.

    Filled transparent explicitly because QPixmap(size) can come back in the
    screen's opaque format, which turns CompositionMode_Clear into a no-op.
    """
    dpr = max(1.0, float(dpr))
    w = max(1, math.ceil(logical_size.width() * dpr))
    h = max(1, math.ceil(logical_size.height() * dpr))
    pixmap = QPixmap(w, h)
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(Qt.GlobalColor.transparent)
    return pixmap


def logical_rect(origin, pixmap):
    """The logical-coordinate rect a layer covers when drawn at origin."""
    dpr = pixmap.devicePixelRatio() or 1.0
    return QRect(origin, QSize(math.ceil(pixmap.width() / dpr), math.ceil(pixmap.height() / dpr)))


# -- shapes ------------------------------------------------------------------
#
# A shape is a Stroke with .shape set and two points, start and end. It is
# rendered through the same opaque-layer path as a freehand stroke, at the
# constant width a mouse stroke gets, so it composites, erases, undoes and
# exports like any other stroke.

SHAPE_PRESSURE = 0.65
ARROW_HEAD_ANGLE = math.radians(28)


def shape_width(size):
    return width_for(size, effective_pressure(SHAPE_PRESSURE, 0.0))


# Outlined geometry. Annotations made now carry extra["outline"]: their
# size is the drawn line width (a dotted line's dot diameter), the number
# the Width and Outline fields show. Older ones (no key) keep the first
# engine's width (shape_width) and wider dots, so they never change.

def is_outlined(stroke):
    return bool(stroke.extra.get("outline"))


def line_width(stroke):
    """The width a shape or critique outline is drawn at, in stroke
    coordinates."""
    return max(0.05, stroke.size) if is_outlined(stroke) else shape_width(stroke.size)


def dot_weight(stroke):
    return 1.0 if is_outlined(stroke) else strokes.LEGACY_DOT_WEIGHT


def constrain_end(shape, start, end):
    """Shift-constraint: squares and circles for rect/ellipse, 45-degree
    steps for line/arrow."""
    dx, dy = end.x() - start.x(), end.y() - start.y()
    if shape not in ("line", "arrow"):
        side = max(abs(dx), abs(dy))
        return QPointF(start.x() + math.copysign(side, dx or 1.0), start.y() + math.copysign(side, dy or 1.0))
    length = math.hypot(dx, dy)
    step = math.pi / 4
    angle = round(math.atan2(dy, dx) / step) * step
    return QPointF(start.x() + length * math.cos(angle), start.y() + length * math.sin(angle))


def shape_path(stroke):
    """The shape's outline as a QPainterPath, in stroke coordinates."""
    kind = crit_kinds.get(stroke.shape)
    if kind is not None:
        return kind.path(stroke)
    if stroke.shape == "callout":
        path = QPainterPath()
        if stroke.extra.get("dest") is not None:
            path.addPath(_region_path(stroke.variant, stroke.extra["dest"]))
        path.addPath(_region_path(stroke.variant, callout_source_rect(stroke)))
        return path
    if is_lasso(stroke):   # freehand, closed: the freehand instrument's smoothing
        return crit_kinds.stroke_smooth_path(stroke, True)
    if stroke.shape == "marker":
        (a, _), (b, _) = stroke.points[0], stroke.points[-1]
        kind = "ellipse" if stroke.variant in ("circle", "ellipse") else "rect"
        return _region_path(kind, QRectF(a, b).normalized())
    (a, _), (b, _) = stroke.points[0], stroke.points[-1]
    path = QPainterPath()
    if stroke.shape == "rect":
        path.addRect(QRectF(a, b).normalized())
    elif stroke.shape == "ellipse":
        path.addEllipse(QRectF(a, b).normalized())
    else:
        path.moveTo(a)
        path.lineTo(b)
        if stroke.shape == "arrow":
            dx, dy = b.x() - a.x(), b.y() - a.y()
            length = math.hypot(dx, dy)
            if length > 0:
                w = line_width(stroke)
                head = min(max(w * 3.0, 10.0), length * 0.5)
                back = math.atan2(-dy, -dx)
                for side in (-1, 1):
                    ang = back + side * ARROW_HEAD_ANGLE
                    path.moveTo(b)
                    path.lineTo(b.x() + head * math.cos(ang), b.y() + head * math.sin(ang))
    return path


ROTATABLE = ("rect", "ellipse", "text")


def local_rect(stroke):
    """The annotation's unrotated box, in local coordinates."""
    if stroke.shape == "text":
        return text_rect(stroke)
    if stroke.shape in ("line", "arrow") or crit_kinds.get(stroke.shape) is not None:
        return shape_path(stroke).boundingRect()
    if is_lasso(stroke):   # its points' box: the curve stays inside it
        return points_rect(stroke)
    if stroke.shape == "callout":
        return callout_bounds(stroke)
    return QRectF(stroke.points[0][0], stroke.points[-1][0]).normalized()


def rotation_pivot(stroke):
    """The local point rotation turns about. Text turns about its anchor,
    so typing into rotated text grows it along its baseline instead of
    shifting it; shapes turn about their center. (Interactive rotation
    keeps the visual center still either way; see selection.rotated.)"""
    if stroke.shape == "text":
        return stroke.points[0][0]
    return local_rect(stroke).center()


def local_transform(stroke):
    """Local (unrotated) coordinates to canvas coordinates. Identity for an
    unrotated annotation. Rendering, export, hit testing, handles and text
    editing all go through this one transform."""
    angle = getattr(stroke, "rotation", 0.0) or 0.0
    if not angle or stroke.shape not in ROTATABLE or not stroke.points:
        return QTransform()
    p = rotation_pivot(stroke)
    return QTransform().translate(p.x(), p.y()).rotate(angle).translate(-p.x(), -p.y())


def shape_bounds(stroke, margin=3.0):
    if stroke.shape == "callout":
        pad = line_width(stroke) + margin
        return callout_bounds(stroke).adjusted(-pad, -pad, pad, pad).toAlignedRect()
    if stroke.shape == "text":
        margin = max(margin, text_margin(stroke))
        local = text_rect(stroke).adjusted(-margin, -margin, margin, margin)
    else:
        pad = line_width(stroke) / 2 + margin
        kind = crit_kinds.get(stroke.shape)
        if kind is not None:
            pad += kind.pad(stroke)
        local = shape_path(stroke).boundingRect().adjusted(-pad, -pad, pad, pad)
    return local_transform(stroke).mapRect(local).toAlignedRect()


def shape_is_degenerate(stroke, min_extent):
    if stroke.shape == "text":
        return not stroke.text.strip()
    kind = crit_kinds.get(stroke.shape)
    if kind is not None:
        return len(stroke.points) < kind.npoints or kind.degenerate(stroke, min_extent)
    if is_lasso(stroke):   # ends where it began: its size, not its ends
        r = points_rect(stroke)
        return len(stroke.points) < 3 or max(r.width(), r.height()) < min_extent
    (a, _), (b, _) = stroke.points[0], stroke.points[-1]
    return max(abs(b.x() - a.x()), abs(b.y() - a.y())) < min_extent


def render_shape_layer(stroke, dpr=1.0):
    """Like render_stroke_layer, for a shape. Returns (pixmap, origin) or
    None."""
    if not stroke.points or (stroke.shape not in ("text", "callout") and len(stroke.points) < 2):
        return None
    bounds = shape_bounds(stroke)
    if bounds.width() <= 0 or bounds.height() <= 0:
        return None
    layer = new_layer(bounds.size(), dpr)
    painter = QPainter(layer)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.translate(-bounds.topLeft())
        color = QColor(stroke.color)
        color.setAlpha(255)
        painter.save()
        painter.setTransform(local_transform(stroke), True)
        if stroke.shape == "text":
            paint_text(painter, stroke, color)
        elif stroke.shape == "marker":
            paint_marker(painter, stroke, color)
        elif stroke.shape == "callout":
            paint_callout(painter, stroke, color)
        elif crit_kinds.get(stroke.shape) is not None:
            crit_kinds.get(stroke.shape).paint(painter, stroke, color)
        else:
            paint_styled_shape(painter, stroke, color)
        painter.restore()
        # Erasers are in canvas coordinates: drawn after the rotation is undone.
        if stroke.erasures:
            from . import brushes
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            for eraser, transform in stroke.erasures:
                found = brushes.freehand_layer(eraser, dpr)
                if found is None:
                    continue
                painter.save()
                painter.setTransform(transform, True)
                painter.setOpacity(max(0.01, min(1.0, eraser.opacity)))
                painter.drawPixmap(found[1], found[0])
                painter.restore()
    finally:
        painter.end()
    return layer, bounds.topLeft()


# -- text ----------------------------------------------------------------------
#
# Text is a Stroke with shape "text": an anchor point, the text, a pixel size
# (stroke.size, in stroke coordinates), a TextStyle and an optional wrap
# width (stroke.box_width, None for one line per paragraph). The anchor is
# the block's top edge at its left, center or right, by alignment, so text
# grows away from where it was clicked.
#
# One QTextDocument lays the text out at a fixed reference pixel size with
# design metrics and no hinting. Everything else (painting, bounds, handles,
# hit testing, the caret, export) reads that layout and scales it by
# size / REF_PX, so a text scales exactly linearly: no whole-pixel font
# steps, and the box that is drawn is the box that is hit and resized.

REF_PX = 100
_DOC_CACHE = OrderedDict()
_DOC_CACHE_SIZE = 128
_ALIGN = {"left": Qt.AlignmentFlag.AlignLeft, "center": Qt.AlignmentFlag.AlignHCenter,
          "right": Qt.AlignmentFlag.AlignRight}


def text_scale(stroke):
    return max(stroke.size, 1e-6) / REF_PX


def _ref_width(stroke):
    if stroke.box_width is None:
        return None
    return max(1.0, stroke.box_width / text_scale(stroke))


def configure_document(doc, stroke):
    """Give `doc` the layout of `stroke` at the reference size. The editor
    calls this on its own document so its caret moves over the same lines."""
    font = QFont(stroke.font.family)
    font.setPixelSize(REF_PX)
    from . import text_fonts
    font.setWeight(QFont.Weight(text_fonts.weight(stroke.font.family, stroke.font.weight)))
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    doc.setDocumentMargin(0)
    doc.setUseDesignMetrics(True)
    doc.setDefaultFont(font)
    ref_width = _ref_width(stroke)
    option = QTextOption(_ALIGN.get(stroke.font.align, Qt.AlignmentFlag.AlignLeft))
    option.setWrapMode(QTextOption.WrapMode.NoWrap if ref_width is None
                       else QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    doc.setDefaultTextOption(option)
    if ref_width is None:
        doc.setTextWidth(-1)
        # A caret's width at least, so an empty box still has a place to show.
        ref_width = max(doc.idealWidth(), QFontMetricsF(font).averageCharWidth() * 0.5)
    doc.setTextWidth(ref_width)


def text_document(stroke):
    """The laid-out QTextDocument for `stroke`, at the reference size.
    Cached; treat it as read-only."""
    ref_width = _ref_width(stroke)
    key = (stroke.text, stroke.font.family, stroke.font.weight, stroke.font.align,
           None if ref_width is None else round(ref_width, 3))
    doc = _DOC_CACHE.get(key)
    if doc is not None:
        _DOC_CACHE.move_to_end(key)
        return doc
    doc = QTextDocument()
    doc.setUndoRedoEnabled(False)
    doc.setPlainText(stroke.text)
    configure_document(doc, stroke)
    _DOC_CACHE[key] = doc
    while len(_DOC_CACHE) > _DOC_CACHE_SIZE:
        _DOC_CACHE.popitem(last=False)
    return doc


def text_rect(stroke):
    """The text block's layout rect, in stroke coordinates."""
    size = text_document(stroke).size()
    s = text_scale(stroke)
    width, height = size.width() * s, size.height() * s
    anchor = stroke.points[0][0]
    left = {"left": anchor.x(), "center": anchor.x() - width / 2, "right": anchor.x() - width}[stroke.font.align]
    return QRectF(left, anchor.y(), width, height)


def text_anchor(align, left, top, width):
    """The anchor point for a block whose rect starts at (left, top)."""
    x = {"left": left, "center": left + width / 2, "right": left + width}[align]
    return QPointF(x, top)


def to_text_space(stroke, point):
    """A stroke-coordinate point in the reference layout's coordinates."""
    rect = text_rect(stroke)
    s = text_scale(stroke)
    return QPointF((point.x() - rect.left()) / s, (point.y() - rect.top()) / s)


def from_text_space(stroke, point, rect=None):
    rect = rect or text_rect(stroke)
    s = text_scale(stroke)
    return QPointF(rect.left() + point.x() * s, rect.top() + point.y() * s)


def text_margin(stroke):
    """Room around the layout rect for glyphs that overhang it (italics,
    script swashes)."""
    return max(3.0, stroke.size * 0.25)


def paint_text(painter, stroke, color):
    doc = text_document(stroke)
    rect = text_rect(stroke)
    painter.save()
    painter.translate(rect.topLeft())
    s = text_scale(stroke)
    painter.scale(s, s)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
    ctx = QAbstractTextDocumentLayout.PaintContext()
    ctx.palette.setColor(QPalette.ColorRole.Text, color)
    doc.documentLayout().draw(painter, ctx)
    painter.restore()


# -- critique annotations ------------------------------------------------------
#
# Markers, spotlights and callouts are shapes like the others: they render
# into the stroke layer through render_shape_layer, so they stack, select,
# transform, undo and export the same way. A spotlight's dimming is not in
# its layer: it is one mask over the image for every spotlight together
# (spotlight_mask), drawn under the annotations. A callout samples the
# captured image (set_callout_source), never the stroke layer or the
# interface, so it can't magnify itself.

_callout_source = None  # QImage of the capture as shown (analysis view), or None


def set_callout_source(image):
    global _callout_source
    _callout_source = image


def callout_source():
    return _callout_source


def _region_path(kind, rect):
    path = QPainterPath()
    if kind in ("ellipse", "circle"):
        path.addEllipse(rect)
    else:
        path.addRect(rect)
    return path


def callout_source_rect(stroke):
    """The region a callout magnifies: its own size (extra["src_size"]),
    centered on its point. The magnified view has the same proportions, so
    nothing is stretched; zoom is the view's width over this one's."""
    dest = stroke.extra.get("dest")
    if dest is None or "src_size" not in stroke.extra:  # still being drawn: two points
        return QRectF(stroke.points[0][0], stroke.points[-1][0]).normalized()
    c = stroke.points[0][0]
    w, h = stroke.extra["src_size"]
    return QRectF(c.x() - w / 2, c.y() - h / 2, w, h)


def callout_zoom(stroke):
    dest = stroke.extra.get("dest")
    src = callout_source_rect(stroke)
    if dest is None or src.width() <= 1e-9:
        return 1.0
    return dest.width() / src.width()


def callout_bounds(stroke):
    src = callout_source_rect(stroke)
    dest = stroke.extra.get("dest")
    return src.united(dest) if dest is not None else src


def _outline_points(kind, rect, samples=360):
    """A convex outline as points: a rect's corners, or an ellipse sampled
    finely enough that a tangent found on it is off by under 1e-4 of its
    radius."""
    if kind not in ("ellipse", "circle"):
        return [rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft()]
    c, rx, ry = rect.center(), rect.width() / 2, rect.height() / 2
    return [QPointF(c.x() + rx * math.cos(t), c.y() + ry * math.sin(t))
            for t in (2 * math.pi * i / samples for i in range(samples))]


def _hull(points):
    """Convex hull, counter-clockwise (monotone chain). points: (x, y, tag)."""
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for pt in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], pt) <= 0:
            lower.pop()
        lower.append(pt)
    for pt in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], pt) <= 0:
            upper.pop()
        upper.append(pt)
    return lower[:-1] + upper[:-1]


def connector_lines(kind, src, dest):
    """The two lines that join a magnifier's source to its view: the outer
    common tangents of the two outlines (ellipses), or the edges joining
    their outer corners (rects). Each line touches both outlines and
    crosses neither. [(on src, on dest)], or [] when the two overlap.
    Shared by the canvas and the critique panel's illustration."""
    if src.intersects(dest):
        return []
    pts = [(p.x(), p.y(), 0) for p in _outline_points(kind, src)]
    pts += [(p.x(), p.y(), 1) for p in _outline_points(kind, dest)]
    hull = _hull(pts)
    lines = []
    for i, a in enumerate(hull):
        b = hull[(i + 1) % len(hull)]
        if a[2] != b[2]:
            on_src, on_dest = (a, b) if a[2] == 0 else (b, a)
            lines.append((QPointF(on_src[0], on_src[1]), QPointF(on_dest[0], on_dest[1])))
    return lines if len(lines) == 2 else []


def callout_lines(stroke):
    """The callout's connector lines (connector_lines)."""
    dest = stroke.extra.get("dest")
    if dest is None:
        return []
    return connector_lines(stroke.variant or "ellipse", callout_source_rect(stroke), dest)


def line_style(stroke):
    """A geometric annotation's line style (strokes.STYLES); solid unless set."""
    style = stroke.extra.get("line", "solid")
    return style if style in strokes.STYLES else "solid"


def styled_pen(color, width, style, weight=1.0):
    pen = QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    return strokes.apply(pen, style, weight=weight)


def stroke_pen(stroke, color, style=None, width=None):
    """The pen for an annotation's outline: its own width and line style
    (or the ones given), dots weighted as its convention draws them."""
    return styled_pen(color, line_width(stroke) if width is None else width,
                      line_style(stroke) if style is None else style, dot_weight(stroke))


# -- regions -------------------------------------------------------------------------------
#
# A rectangle, ellipse or lasso is a region; what it does is its treatments,
# changed at any time without redrawing it: an outline, a fill, a hatch and
# dimming everything outside it (the spotlight). They live in its extra:
# "outline_on", "fill" with "fill_opacity", "hatch", "dim".

REGIONS = ("rect", "ellipse", "lasso")
FILLABLE = REGIONS
HATCHES = ("hatch", "cross")


def is_region(stroke):
    return stroke is not None and stroke.shape in REGIONS


def dims(stroke):
    """A region that dims everything outside it (a spotlight)."""
    return is_region(stroke) and bool(stroke.extra.get("dim"))


def hatch_of(stroke):
    h = stroke.extra.get("hatch") if is_region(stroke) else None
    return h if h in HATCHES else None


def treatments(stroke, defaults):
    """A region's treatments as one dict (on: the fill), `defaults` for what
    it doesn't set."""
    fill = stroke.extra.get("fill")
    return {"on": bool(fill), "color": fill or defaults["color"],
            "opacity": float(stroke.extra.get("fill_opacity", defaults["opacity"])),
            "outline": has_outline(stroke), "hatch": hatch_of(stroke) or "none", "dim": dims(stroke)}


def apply_treatments(extra, t):
    """Write treatments `t` into a region's extra. The outline turns off
    only while something else shows the region (a fill, hatch or dim)."""
    for key in ("fill", "fill_opacity", "outline_on", "hatch", "dim"):
        extra.pop(key, None)
    if t.get("on"):
        extra.update(fill=QColor(t["color"]).name(), fill_opacity=float(t["opacity"]))
    if t.get("hatch") in HATCHES:
        extra["hatch"] = t["hatch"]
    if t.get("dim"):
        extra["dim"] = True
    if not t.get("outline", True) and (t.get("on") or t.get("hatch") in HATCHES or t.get("dim")):
        extra["outline_on"] = False


def reshape(stroke, shape):
    """The same region as another geometry, about the same place: a lasso
    takes the rectangle's or ellipse's outline as its points, a rectangle or
    ellipse the lasso's box. In place, on a copy."""
    if shape == stroke.shape or shape not in REGIONS or not stroke.points:
        return
    if shape == "lasso":
        # Where it is drawn, rotation included: a lasso doesn't rotate.
        poly = local_transform(stroke).map(shape_path(stroke)).toFillPolygon()
        stroke.points = [(QPointF(p), SHAPE_PRESSURE) for p in list(poly)[:-1]]
        stroke.rotation = 0.0
    elif stroke.shape == "lasso":
        r = points_rect(stroke)
        stroke.points = [(r.topLeft(), SHAPE_PRESSURE), (r.bottomRight(), SHAPE_PRESSURE)]
    stroke.shape = shape


def is_lasso(stroke):
    """A freehand region."""
    return stroke.shape == "lasso"


def points_rect(stroke):
    xs = [p.x() for p, _ in stroke.points]
    ys = [p.y() for p, _ in stroke.points]
    return QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


def fill_color(stroke):
    """A region's fill, its own color and opacity, or None."""
    fill = stroke.extra.get("fill") if stroke.shape in FILLABLE else None
    if not fill:
        return None
    c = QColor(fill)
    c.setAlphaF(max(0.0, min(1.0, float(stroke.extra.get("fill_opacity", 1.0)))))
    return c


def has_outline(stroke):
    """False only for a region shown another way (a fill, hatch or dim)."""
    return (stroke.extra.get("outline_on", True)
            or (fill_color(stroke) is None and hatch_of(stroke) is None and not dims(stroke)))


def composite_opacity(stroke):
    """The opacity a shape's layer is composited at. A filled shape carries
    its outline's and its fill's opacities in the layer itself, so the two
    stay independent."""
    return 1.0 if fill_color(stroke) is not None else stroke.opacity


def paint_styled_shape(painter, stroke, color):
    """Rectangles, ellipses, lassos, lines and arrows in their line style.
    An arrow's head stays solid, so it always reads as a head. A region:
    its fill, its hatch, then its outline (if any) over them; a filled one
    carries each part's opacity in the layer (composite_opacity)."""
    style = line_style(stroke)
    if is_region(stroke):
        path = shape_path(stroke)
        fill = fill_color(stroke)
        ink = QColor(color)
        if fill is not None:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.fillPath(path, fill)
            ink.setAlphaF(max(0.01, min(1.0, stroke.opacity)))
        hatch = hatch_of(stroke)
        if hatch is not None:
            w = line_width(stroke)
            painter.save()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(crit_kinds.hatch_brush(painter, ink, max(4.0 * w, 1.0) * 1.6, w * 0.8,
                                                    cross=hatch == "cross"))
            painter.drawPath(path)
            painter.restore()
        if has_outline(stroke):
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(stroke_pen(stroke, ink))
            strokes.draw_path(painter, path)
        return
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if stroke.shape == "arrow" and style != "solid":
        (a, _), (b, _) = stroke.points[0], stroke.points[-1]
        painter.setPen(stroke_pen(stroke, color))
        painter.drawLine(a, b)
        painter.setPen(stroke_pen(stroke, color, "solid"))
        painter.drawPath(_arrow_head(stroke))
        return
    painter.setPen(stroke_pen(stroke, color))
    strokes.draw_path(painter, shape_path(stroke))


def _arrow_head(stroke):
    (a, _), (b, _) = stroke.points[0], stroke.points[-1]
    path = QPainterPath()
    dx, dy = b.x() - a.x(), b.y() - a.y()
    length = math.hypot(dx, dy)
    if length > 0:
        w = line_width(stroke)
        head = min(max(w * 3.0, 10.0), length * 0.5)
        back = math.atan2(-dy, -dx)
        for side in (-1, 1):
            ang = back + side * ARROW_HEAD_ANGLE
            path.moveTo(b)
            path.lineTo(b.x() + head * math.cos(ang), b.y() + head * math.sin(ang))
    return path


def paint_callout(painter, stroke, color):
    kind = stroke.variant or "ellipse"
    src = callout_source_rect(stroke)
    dest = stroke.extra.get("dest")
    pen = stroke_pen(stroke, color)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if dest is None:  # being drawn: the source region only
        painter.setPen(pen)
        strokes.draw_path(painter, _region_path(kind, src))
        return
    if stroke.extra.get("lines", True):
        # Outlined callouts join with the outline's own dots; older ones
        # with a thinner line.
        thin = pen if is_outlined(stroke) else stroke_pen(stroke, color,
                                                          width=max(1.0, shape_width(stroke.size) * 0.6))
        painter.setPen(thin)
        for a, b in callout_lines(stroke):
            painter.drawLine(a, b)
    painter.setPen(pen)
    strokes.draw_path(painter, _region_path(kind, src))
    image = _callout_source
    painter.save()
    painter.setClipPath(_region_path(kind, dest), Qt.ClipOperation.IntersectClip)
    painter.fillRect(dest, QColor(24, 24, 27))
    if image is not None and not image.isNull():
        d = image.devicePixelRatio() or 1.0
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.drawImage(dest, image, QRectF(src.x() * d, src.y() * d, src.width() * d, src.height() * d))
    painter.restore()
    painter.setPen(pen)
    strokes.draw_path(painter, _region_path(kind, dest))


MARKER_LOOKS = ("dotted", "solid", "filled")   # outline dotted (the default), outline solid, filled


def marker_look(stroke):
    """A marker's appearance; filled for markers made before outlines."""
    look = stroke.extra.get("look", "filled")
    return look if look in MARKER_LOOKS else "filled"


def marker_text_color(stroke):
    """Light and Dark are fixed; Auto contrasts with a filled marker's
    color and takes an outlined marker's own color, like its outline."""
    mode = stroke.extra.get("text", "auto")
    if mode == "light":
        return QColor(255, 255, 255)
    if mode == "dark":
        return QColor(17, 17, 19)
    c = QColor(stroke.color)
    if marker_look(stroke) != "filled":
        c.setAlpha(255)
        return c
    lum = 0.2126 * c.redF() + 0.7152 * c.greenF() + 0.0722 * c.blueF()
    return QColor(17, 17, 19) if lum > 0.55 else QColor(255, 255, 255)


def marker_outline_rect(stroke):
    """Where an outlined marker's line runs: inset by half its width, so
    the marker keeps its size whatever the outline."""
    rect = QRectF(stroke.points[0][0], stroke.points[-1][0]).normalized()
    half = min(line_width(stroke), rect.height() * 0.25) / 2
    return rect.adjusted(half, half, -half, -half)


def paint_marker(painter, stroke, color):
    rect = QRectF(stroke.points[0][0], stroke.points[-1][0]).normalized()
    look = marker_look(stroke)
    if look == "filled":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        shape = rect
    else:
        painter.setPen(stroke_pen(stroke, color, look))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        shape = marker_outline_rect(stroke)
    outline = QPainterPath()
    if stroke.variant == "square":
        r = shape.height() * 0.2
        outline.addRoundedRect(shape, r, r)
    else:
        outline.addEllipse(shape)
    strokes.draw_path(painter, outline)
    text = stroke.text or ""
    if not text:
        return
    font = QFont("IBM Plex Sans")
    font.setWeight(QFont.Weight.Bold)
    scale = {1: 0.58, 2: 0.5}.get(len(text), 0.38)
    font.setPixelSize(max(1, round(rect.height() * scale)))
    painter.setFont(font)
    painter.setPen(marker_text_color(stroke))
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


def spotlight_mask(spotlights, area, strength):
    """(path, strength): `area` minus the union of every spotlight region
    (in their rotated places). One fill for all of them, so overlapping
    spotlights never dim twice or leave seams."""
    holes = QPainterPath()
    holes.setFillRule(Qt.FillRule.WindingFill)
    for s in spotlights:
        holes.addPath(local_transform(s).map(shape_path(s)))
    if strength <= 0.0 or not spotlights:
        return None, 0.0
    outer = QPainterPath()
    outer.addRect(QRectF(area))
    return outer.subtracted(holes.simplified()), strength
