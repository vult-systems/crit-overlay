"""The application icon (window, taskbar, tray, .exe), from the supplied
CritOverlay halftone logo (branding/crit-overlay-logo.svg).

The mark sits in ink on a warm off-white tile with a hairline edge, so it
reads on light and dark taskbars alike. At 32 px and below the full 8 x 10
dot field turns to grey; there the icon uses an optically simplified
variant taken from the artwork's own dots: four of its eight rows (the
long top and bottom rows and two inner ones, keeping the C) and every
other column from the right, each dot enlarged so it holds its own pixel.

packaging/build_icon.py bakes the same builder into assets/icon.ico.
"""

import re

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

from . import theme

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
SMALL = 32           # this size and below use the simplified mark
_dots = None


def logo_dots():
    """[(cx, cy, r)] of the logo's circles, in its 184 x 176 viewBox, read
    from the SVG paths (each path is one circle)."""
    global _dots
    if _dots is None:
        svg = theme.LOGO_SVG.read_text(encoding="utf-8")
        out = []
        for d in re.findall(r'd="([^"]+)"', svg):
            nums = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?", d)]
            xs, ys = nums[0::2], nums[1::2]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            out.append(((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2))
        _dots = out
    return _dots


def _simplified():
    """The small-size mark: a subset of the artwork's dots (its first and
    last rows and two inner ones; every other column from the largest,
    dropping the faintest), set on an even grid over the same area."""
    dots = logo_dots()
    rows = sorted({round(cy) for _, cy, _ in dots})
    keep_rows = [rows[0], rows[2], rows[5], rows[-1]]
    cols = sorted({round(cx) for cx, _, _ in dots})
    keep_cols = cols[::-1][::2][:4][::-1]
    y_at = {r: rows[0] + k * (rows[-1] - rows[0]) / 3 for k, r in enumerate(keep_rows)}
    x_at = {c: cols[-1] - (len(keep_cols) - 1 - k) * (cols[-1] - cols[0]) / 3 for k, c in enumerate(keep_cols)}
    return [(x_at[round(cx)], y_at[round(cy)], r) for cx, cy, r in dots
            if round(cy) in y_at and round(cx) in x_at]


def _paint_mark(p, rect, small):
    dots = _simplified() if small else logo_dots()
    vx0, vy0, vw, vh = 0.0, 0.0, 184.0, 176.0
    scale = min(rect.width() / vw, rect.height() / vh)
    ox = rect.left() + (rect.width() - vw * scale) / 2
    oy = rect.top() + (rect.height() - vh * scale) / 2
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(theme.P.ink))
    for cx, cy, r in dots:
        # The simplified mark spaces its dots twice as far apart; let them
        # grow into that room, keeping the small-to-large progression.
        rr = r * (2.2 if small else 1.0)
        p.drawEllipse(QPointF(ox + (cx - vx0) * scale, oy + (cy - vy0) * scale), rr * scale, rr * scale)


def app_pixmap(size, dpr=1.0):
    pm = QPixmap(round(size * dpr), round(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    edge = max(1.0, size / 32)
    tile = QRectF(edge / 2, edge / 2, size - edge, size - edge)
    radius = size * 0.2
    p.setPen(QPen(QColor(theme.P.border_strong), edge))
    p.setBrush(QColor(theme.P.surface))
    p.drawRoundedRect(tile, radius, radius)
    pad = size * (0.16 if size <= SMALL else 0.19)
    _paint_mark(p, tile.adjusted(pad, pad, -pad, -pad), size * dpr <= SMALL)
    p.end()
    return pm


def build_app_icon(size=None):
    """Every standard size, so Windows picks a crisp one for the tray,
    taskbar and title bar. `size` (legacy) is ignored."""
    icon = QIcon()
    for s in SIZES:
        icon.addPixmap(app_pixmap(s))
    return icon
