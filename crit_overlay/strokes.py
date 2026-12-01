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
"""

from PySide6.QtCore import Qt

STYLES = ("solid", "dotted", "dashed")
LABELS = {"solid": "Solid", "dotted": "Dotted", "dashed": "Dashed"}
DEFAULT_SPACING = 2.5          # dot spacing, in dot diameters
SPACING_RANGE = (1.5, 6.0)
DOT_WEIGHT = 1.5               # dots are 1.5 x the line width: a dotted line weighs about what a solid one does


def apply(pen, style, spacing=DEFAULT_SPACING):
    """Give `pen` a line style (its width and color stay as set, except
    that dotted lines draw their dots DOT_WEIGHT times wider)."""
    if style == "dotted":
        pen.setWidthF(pen.widthF() * DOT_WEIGHT)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setDashPattern([0.0001, max(1.0, float(spacing))])
    elif style == "dashed":
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setDashPattern([3.0, max(1.0, float(spacing) * 0.8)])
    else:
        pen.setStyle(Qt.PenStyle.SolidLine)
    return pen
