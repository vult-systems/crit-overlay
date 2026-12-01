"""Stroke previews for brush tiles, drawn by the brush engines themselves.

Brushes show a designed specimen each (specimen(): a gesture that shows the
brush's character, in one shared frame). Erasers paint one standardized
stroke: a light entry, a firm downstroke, a dip at a change of direction, a
second swell and a long taper, at a hand-like varying speed. Either way,
what shows is what the engine really paints. Cached per brush, color, size
and pixel density.
"""

import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap

from . import brushes
from . import mypaint_engine as mp
from .models import Stroke

_cache = {}


def _pressure(t):
    """Light entry, firm, a dip at the turn, a second swell, a long taper."""
    def bump(c, width):
        return math.exp(-((t - c) / width) ** 2)
    p = 0.95 * bump(0.28, 0.17) + 0.8 * bump(0.68, 0.16) + 0.25 * bump(0.48, 0.3)
    return max(0.04, min(1.0, p)) * min(1.0, t / 0.06 + 0.2) * min(1.0, (1 - t) / 0.18 + 0.05)


def _stroke(key, color, w, h, size):
    s = Stroke(QColor(color), size, 1.0)
    n = 160
    pad = size * 0.9 + 2
    amp = (h / 2 - pad)
    pts, dts = [], []
    prev = None
    for i in range(n + 1):
        t = i / n
        # One and a half waves, the second smaller: down, up, and a hook.
        x = pad + t * (w - 2 * pad)
        y = h / 2 + amp * 0.75 * math.sin(t * math.pi * 3) * (1 - 0.45 * t)
        p = QPointF(x, y)
        pts.append((p, _pressure(t)))
        # Time steps follow the speed a hand would have: slower at the turns.
        step = 0.0 if prev is None else math.hypot(x - prev.x(), y - prev.y())
        dts.append(0.0 if prev is None else 0.004 + step * 0.0012)
        prev = p
    if not mp.available():
        return None
    s.brush = brushes.spec_for(brushes.PRESETS.get(key) or brushes.ERASERS[key])
    s.points = pts
    s.dtimes = dts
    return s


# -- brush specimens ---------------------------------------------------------------
#
# The brush tiles and the toolbar's brush chip show each brush as a designed
# specimen: one gesture per brush, chosen to show what sets it apart, still
# painted by the brush engine itself (nothing is faked). All five share one
# frame: left to right across the same width, centered on the same line,
# sized from the tile's height, so they read as a set.
#
# A gesture is a list of passes: (size as a share of the height, opacity,
# [(x, y, pressure, dt), ...]) in unit coordinates.

def _ease(t):
    return t * t * (3 - 2 * t)


def _taper(t, a, b):
    """1 in the middle, 0 at the ends: rising over a, falling over b."""
    return min(1.0, t / a) * min(1.0, (1 - t) / b)


def _studio_pen(n=140):
    # Crisp and controlled: one S-curve, a clean pressure taper at both ends.
    pts = []
    for i in range(n + 1):
        t = i / n
        y = 0.5 - 0.30 * math.sin(t * math.pi * 2) * (1 - 0.25 * t)
        pts.append((0.04 + 0.92 * t, y, max(0.02, math.sin(math.pi * t) ** 1.3), 0.006))
    return [(0.30, 1.0, pts)]


def _pencil(n=160):
    # Dry and grainy: the same S at a light, quick touch, where the
    # graphite's tooth shows (the brush lags a little behind the hand).
    pts = []
    for i in range(n + 1):
        t = i / n
        y = 0.5 - 0.30 * math.sin(t * math.pi * 2) * (1 - 0.25 * t)
        pts.append((0.04 + 0.92 * t, y, 0.8 * _taper(t, 0.12, 0.25) + 0.1, 0.003))
    return [(0.34, 1.0, pts)]


def _ink(n=140):
    # Bold and confident: a rising swoosh, full early, a long flick out.
    pts = []
    for i in range(n + 1):
        t = i / n
        y = 0.62 - 0.42 * _ease(t) + 0.16 * math.sin(math.pi * t)
        p = math.sin(math.pi * t ** 0.7) ** 0.6
        pts.append((0.04 + 0.92 * t, y, max(0.02, p), 0.004 + 0.008 * t))
    return [(0.48, 1.0, pts)]


def _marker(n=140):
    # Broad felt: two even passes at a marker's opacity, darker where they
    # overlap. Pressure plays no part.
    passes = []
    for y0, y1, x0, x1 in ((0.32, 0.36, 0.04, 0.80), (0.70, 0.62, 0.22, 0.96)):
        pts = [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, 1.0, 0.006) for i in range(n + 1)]
        passes.append((0.40, 0.72, pts))
    return passes


def _soft_brush(n=140):
    # Airbrush: a soft trail that builds, faint at the start and dense where
    # the brush slows and presses at the end.
    pts = []
    for i in range(n + 1):
        t = i / n
        y = 0.56 - 0.10 * math.sin(t * math.pi * 1.5)
        pts.append((0.06 + 0.86 * t, y, 0.4 + 0.6 * t ** 1.2, 0.003 + 0.03 * t ** 3))
    return [(0.80, 1.0, pts)]


SPECIMENS = {"studio_pen": _studio_pen, "pencil": _pencil, "ink": _ink, "marker": _marker,
             "soft_brush": _soft_brush}


def specimen(key, color, w, h, dpr=1.0):
    """A QPixmap of w x h logical pixels: `key`'s designed specimen, painted
    by the engine. Cached per brush, color, size and pixel density."""
    ck = ("specimen", key, QColor(color).rgba(), w, h, round(dpr, 2))
    pm = _cache.get(ck)
    if pm is not None:
        return pm
    pm = QPixmap(round(w * dpr), round(h * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    if mp.available():
        passes = SPECIMENS[key]()
        spec = brushes.spec_for(brushes.PRESETS[key])
        # One frame for every pass: the widest pass sets the margin.
        pad = max(h * f for f, _o, _p in passes) * 0.5 + 1
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        for factor, opacity, pts in passes:
            s = Stroke(QColor(color), h * factor, 1.0)
            s.brush = spec
            s.points = [(QPointF(pad + x * (w - 2 * pad), pad + y * (h - 2 * pad)), pr) for x, y, pr, _dt in pts]
            s.dtimes = [0.0] + [dt for *_rest, dt in pts[1:]]
            layer = brushes.freehand_layer(s, dpr, cache=False)
            if layer is not None:
                painter.setOpacity(opacity)
                painter.drawPixmap(layer[1], layer[0])
        painter.end()
    _cache[ck] = pm
    if len(_cache) > 200:
        _cache.pop(next(iter(_cache)))
    return pm


def preview(key, color, w, h, dpr=1.0, size=None):
    """A QPixmap of w x h logical pixels showing `key`'s stroke: a brush's
    designed specimen, or for an eraser the standard stroke."""
    if key in SPECIMENS:
        return specimen(key, color, w, h, dpr)
    size = size if size is not None else max(2.0, h * 0.32)
    ck = (key, QColor(color).rgba(), w, h, round(dpr, 2), round(size, 2))
    pm = _cache.get(ck)
    if pm is not None:
        return pm
    pm = QPixmap(round(w * dpr), round(h * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    s = _stroke(key, color, w, h, size)
    if s is not None:
        layer = brushes.freehand_layer(s, dpr, cache=False)
        if layer is not None:
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            p.drawPixmap(layer[1], layer[0])
            p.end()
    _cache[ck] = pm
    if len(_cache) > 200:
        _cache.pop(next(iter(_cache)))
    return pm


_dabs = {}


def dab(spec, color, diameter, dpr=1.0):
    """One libmypaint dab of `spec` at full pressure, `diameter` logical px
    wide: the brush-size preview."""
    if not mp.available():
        return None
    ck = (spec, QColor(color).rgba(), round(diameter, 1), round(dpr, 2))
    pm = _dabs.get(ck)
    if pm is not None:
        return pm
    s = Stroke(QColor(color), max(0.5, diameter), 1.0)
    s.brush = spec
    # libmypaint paints dabs along movement, so a short stroke (a fifth of
    # the diameter) stands in for a single dab.
    c = diameter * 2 + 16
    n = 6
    s.points = [(QPointF(c - diameter * 0.1 + diameter * 0.2 * i / n, c), 1.0) for i in range(n + 1)]
    s.dtimes = [0.0] + [0.01] * n
    layer = brushes.freehand_layer(s, dpr, cache=False)
    if layer is None:
        return None
    pm = layer[0]
    _dabs[ck] = pm
    if len(_dabs) > 64:
        _dabs.pop(next(iter(_dabs)))
    return pm
