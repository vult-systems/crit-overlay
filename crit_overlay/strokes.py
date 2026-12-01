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
