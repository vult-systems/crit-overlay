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


def constrain_end(shape, start, end):
    """Shift-constraint: squares and circles for rect/ellipse, 45-degree
    steps for line/arrow."""
    dx, dy = end.x() - start.x(), end.y() - start.y()
    if shape in ("rect", "ellipse"):
        side = max(abs(dx), abs(dy))
        return QPointF(start.x() + math.copysign(side, dx or 1.0), start.y() + math.copysign(side, dy or 1.0))
    length = math.hypot(dx, dy)
    step = math.pi / 4
    angle = round(math.atan2(dy, dx) / step) * step
    return QPointF(start.x() + length * math.cos(angle), start.y() + length * math.sin(angle))


def shape_path(stroke):
    """The shape's outline as a QPainterPath, in stroke coordinates."""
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
                w = shape_width(stroke.size)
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
    if stroke.shape in ("line", "arrow"):
        return shape_path(stroke).boundingRect()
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
    if stroke.shape == "text":
        margin = max(margin, text_margin(stroke))
        local = text_rect(stroke).adjusted(-margin, -margin, margin, margin)
    else:
        pad = shape_width(stroke.size) / 2 + margin
        local = shape_path(stroke).boundingRect().adjusted(-pad, -pad, pad, pad)
    return local_transform(stroke).mapRect(local).toAlignedRect()


def shape_is_degenerate(stroke, min_extent):
    if stroke.shape == "text":
        return not stroke.text.strip()
    (a, _), (b, _) = stroke.points[0], stroke.points[-1]
    return max(abs(b.x() - a.x()), abs(b.y() - a.y())) < min_extent


def render_shape_layer(stroke, dpr=1.0):
    """Like render_stroke_layer, for a shape. Returns (pixmap, origin) or
    None."""
    if not stroke.points or (stroke.shape != "text" and len(stroke.points) < 2):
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
        else:
            painter.setPen(QPen(color, shape_width(stroke.size), Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(shape_path(stroke))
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
