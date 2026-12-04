"""Line styles for drawn geometry: solid, dotted, dashed. Shared by the
composition guides and the geometric annotations (rectangles, ellipses,
lines, arrows, callout outlines and connectors). Freehand brush strokes
are libmypaint's and never use this.

Built on QPen's own dash patterns, whose lengths are in pen widths: they
follow any path (the golden spiral included) with even spacing, scale with
the pen, so screen zoom, monitor scale and full-resolution exports all
keep the same proportions, and restart at each subpath, so every guide
line starts on a dot.

- dotted: zero-length dashes with round caps, which Qt draws as round
  dots one pen width across, `spacing` widths apart (center to center).
- dashed: flat-capped dashes three widths long, `spacing` widths of gap.

One convention for everything drawn now: the width you set is what is
drawn, so a dotted line's dots are exactly its width across (weight 1).
Geometric annotations made before it kept their dots DOT_WEIGHT times the
line width, and still draw that way (brush.dot_weight), so existing
artwork never changes.
"""

from PySide6.QtCore import Qt

STYLES = ("solid", "dotted", "dashed")
LABELS = {"solid": "Solid", "dotted": "Dotted", "dashed": "Dashed"}
DEFAULT_SPACING = 2.5          # dot spacing, in dot diameters
SPACING_RANGE = (1.5, 6.0)
DEFAULT_WIDTH = 1.5            # on-screen px: the default outline, so dots 1.5 px across
LEGACY_DOT_WEIGHT = 1.5        # annotations made before DEFAULT_WIDTH drew their dots this much wider


def apply(pen, style, spacing=DEFAULT_SPACING, weight=1.0):
    """Give `pen` a line style. Its width and color stay as set; `weight`
    widens dotted lines' dots (legacy annotations only)."""
    if style == "dotted":
        pen.setWidthF(pen.widthF() * weight)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setDashPattern([0.0001, max(1.0, float(spacing))])
    elif style == "dashed":
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setDashPattern([3.0, max(1.0, float(spacing) * 0.8)])
    else:
        pen.setStyle(Qt.PenStyle.SolidLine)
    return pen


def is_dotted(pen):
    """A pen from apply(.., "dotted"): near-zero dashes with round caps."""
    pattern = pen.dashPattern() if pen.style() == Qt.PenStyle.CustomDashLine else ()
    return len(pattern) == 2 and pattern[0] < 0.01 and pen.capStyle() == Qt.PenCapStyle.RoundCap


def dot_centers(path, period):
    """Where a dotted pen's dots fall along `path`, `period` apart, from
    each subpath's start (as Qt's dasher places them)."""
    import math
    from PySide6.QtCore import QPointF
    out = []
    for poly in path.toSubpathPolygons():
        n = poly.size()
        if not n:
            continue
        px, py = poly[0].x(), poly[0].y()
        out.append(QPointF(px, py))
        need = period
        for k in range(1, n):
            q = poly[k]
            qx, qy = q.x(), q.y()
            seg = math.hypot(qx - px, qy - py)
            while seg >= need > 0:
                f = need / seg
                px += (qx - px) * f
                py += (qy - py) * f
                out.append(QPointF(px, py))
                seg -= need
                need = period
            need -= seg
            px, py = qx, qy
    return out


def draw_path(painter, path):
    """painter.drawPath(path), with dotted pens drawn fast. Qt dashes a
    curve's every flattened segment and caps each dot on its own: about
    40 ms for a long freehand outline, against a few ms for the same dots
    placed here and drawn as points in one call. Fill (the painter's
    brush) and solid or dashed pens go to Qt as they are."""
    pen = painter.pen()
    if pen.style() == Qt.PenStyle.NoPen or not is_dotted(pen):
        painter.drawPath(path)
        return
    from PySide6.QtGui import QPen, QPolygonF
    painter.save()
    if painter.brush().style() != Qt.BrushStyle.NoBrush:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(path)
    w = pen.widthF() or 1.0
    dots = dot_centers(path, sum(pen.dashPattern()) * w)
    painter.setPen(QPen(pen.brush(), w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.drawPoints(QPolygonF(dots))
    painter.restore()
