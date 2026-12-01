"""Toolbar icons: Phosphor SVGs recolored to the theme, with procedural
vector glyphs as a fallback.

Drawn with QPainter at a fixed logical size instead of shipping binary
assets, so every icon shares the same stroke weight and rounding and scales
cleanly with the toolbar's style. Each builder takes a foreground color so
the same glyph can be recolored for hover/checked/disabled states.
"""

import math
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QIconEngine, QPainter, QPainterPath, QPen, QPixmap

from . import glyphs, theme

SIZE = 22


def _canvas(size):
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    return pm, painter


def _stroke_pen(color, width):
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _finish(pixmap, painter):
    painter.end()
    return QIcon(pixmap)


def brush_glyph(painter, color, size):
    painter.setPen(_stroke_pen(color, size * 0.09))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawLine(QPointF(size * 0.74, size * 0.16), QPointF(size * 0.42, size * 0.48))

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor(color)))
    tip = QPainterPath()
    tip.moveTo(size * 0.46, size * 0.42)
    tip.lineTo(size * 0.62, size * 0.58)
    tip.lineTo(size * 0.32, size * 0.86)
    tip.lineTo(size * 0.20, size * 0.74)
    tip.closeSubpath()
    painter.drawPath(tip)


def eraser_glyph(painter, color, size):
    painter.translate(size / 2, size / 2)
    painter.rotate(-28)
    painter.translate(-size / 2, -size / 2)
    rect = QRectF(size * 0.22, size * 0.36, size * 0.56, size * 0.34)
    painter.setPen(_stroke_pen(color, size * 0.09))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(rect, size * 0.06, size * 0.06)
    painter.drawLine(
        QPointF(rect.left(), rect.top() + rect.height() * 0.5),
        QPointF(rect.right(), rect.top() + rect.height() * 0.5),
    )


def _arrow_arc(painter, color, size, clockwise):
    pen = _stroke_pen(color, size * 0.09)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    cx, cy = size / 2, size / 2
    r = size * 0.30
    rect = QRectF(cx - r, cy - r, r * 2, r * 2)
    start_deg = 60 if clockwise else 120
    span_deg = -260 if clockwise else 260
    painter.drawArc(rect, int(start_deg * 16), int(span_deg * 16))

    end_deg = start_deg + span_deg
    ang = math.radians(end_deg)
    tip = QPointF(cx + r * math.cos(ang), cy - r * math.sin(ang))

    # Direction of travel along the arc at its end point (screen coords, y
    # down): for increasing theta (span_deg > 0) that's (-sin, -cos); for
    # decreasing theta it's the negation.
    dir_x, dir_y = -math.sin(ang), -math.cos(ang)
    if span_deg < 0:
        dir_x, dir_y = -dir_x, -dir_y

    head_len = size * 0.24
    head_width = size * 0.17
    back = QPointF(tip.x() - head_len * dir_x, tip.y() - head_len * dir_y)
    perp_x, perp_y = -dir_y, dir_x
    left = QPointF(back.x() + head_width / 2 * perp_x, back.y() + head_width / 2 * perp_y)
    right = QPointF(back.x() - head_width / 2 * perp_x, back.y() - head_width / 2 * perp_y)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor(color)))
    path = QPainterPath()
    path.moveTo(tip)
    path.lineTo(left)
    path.lineTo(right)
    path.closeSubpath()
    painter.drawPath(path)


def undo_glyph(painter, color, size):
    _arrow_arc(painter, color, size, clockwise=False)


def redo_glyph(painter, color, size):
    _arrow_arc(painter, color, size, clockwise=True)


def clear_glyph(painter, color, size):
    pen = _stroke_pen(color, size * 0.09)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    body = QRectF(size * 0.28, size * 0.40, size * 0.44, size * 0.42)
    painter.drawRoundedRect(body, size * 0.04, size * 0.04)
    painter.drawLine(QPointF(size * 0.22, size * 0.34), QPointF(size * 0.78, size * 0.34))
    painter.drawLine(QPointF(size * 0.40, size * 0.34), QPointF(size * 0.44, size * 0.22))
    painter.drawLine(QPointF(size * 0.44, size * 0.22), QPointF(size * 0.56, size * 0.22))
    painter.drawLine(QPointF(size * 0.56, size * 0.22), QPointF(size * 0.60, size * 0.34))
    painter.drawLine(QPointF(size * 0.40, size * 0.50), QPointF(size * 0.40, size * 0.72))
    painter.drawLine(QPointF(size * 0.50, size * 0.50), QPointF(size * 0.50, size * 0.72))
    painter.drawLine(QPointF(size * 0.60, size * 0.50), QPointF(size * 0.60, size * 0.72))


def pass_through_glyph(painter, color, size):
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor(color)))
    cursor = QPainterPath()
    cursor.moveTo(size * 0.24, size * 0.16)
    cursor.lineTo(size * 0.24, size * 0.72)
    cursor.lineTo(size * 0.40, size * 0.58)
    cursor.lineTo(size * 0.50, size * 0.80)
    cursor.lineTo(size * 0.60, size * 0.75)
    cursor.lineTo(size * 0.50, size * 0.53)
    cursor.lineTo(size * 0.68, size * 0.50)
    cursor.closeSubpath()
    painter.drawPath(cursor)

    pen = _stroke_pen(color, size * 0.06)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawArc(QRectF(size * 0.06, size * 0.06, size * 0.42, size * 0.42), 40 * 16, 200 * 16)


def snapshot_glyph(painter, color, size):
    pen = _stroke_pen(color, size * 0.09)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    body = QRectF(size * 0.16, size * 0.32, size * 0.68, size * 0.48)
    painter.drawRoundedRect(body, size * 0.06, size * 0.06)
    painter.drawLine(QPointF(size * 0.38, size * 0.32), QPointF(size * 0.44, size * 0.20))
    painter.drawLine(QPointF(size * 0.44, size * 0.20), QPointF(size * 0.62, size * 0.20))
    painter.drawLine(QPointF(size * 0.62, size * 0.20), QPointF(size * 0.68, size * 0.32))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(QPointF(size * 0.50, size * 0.56), size * 0.15, size * 0.15)


def exit_glyph(painter, color, size):
    pen = _stroke_pen(color, size * 0.1)
    painter.setPen(pen)
    m = size * 0.28
    painter.drawLine(QPointF(m, m), QPointF(size - m, size - m))
    painter.drawLine(QPointF(size - m, m), QPointF(m, size - m))


def hide_glyph(painter, color, size):
    # A chevron dropping onto a bar: put away, not closed.
    pen = _stroke_pen(color, size * 0.1)
    painter.setPen(pen)
    m = size * 0.28
    painter.drawLine(QPointF(m, size * 0.74), QPointF(size - m, size * 0.74))
    painter.drawPolyline([QPointF(m + size * 0.04, size * 0.3), QPointF(size / 2, size * 0.54),
                          QPointF(size - m - size * 0.04, size * 0.3)])


def more_glyph(painter, color, size):
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor(color)))
    r = size * 0.07
    cy = size / 2
    for cx in (size * 0.28, size * 0.5, size * 0.72):
        painter.drawEllipse(QPointF(cx, cy), r, r)


def backdrop_off_glyph(painter, color, size):
    # Circle with a diagonal slash, for the backdrop toggle's "off" state.
    pen = _stroke_pen(color, size * 0.09)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    d = size * 0.6
    painter.drawEllipse(QRectF((size - d) / 2, (size - d) / 2, d, d))
    m = size * 0.24
    painter.drawLine(QPointF(size - m, m), QPointF(m, size - m))


def monitor_glyph(painter, color, size):
    # A display on a stand, with an arrow: "move to the next monitor".
    pen = _stroke_pen(color, size * 0.08)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(QRectF(size * 0.12, size * 0.18, size * 0.76, size * 0.50), size * 0.06, size * 0.06)
    painter.drawLine(QPointF(size * 0.50, size * 0.68), QPointF(size * 0.50, size * 0.80))
    painter.drawLine(QPointF(size * 0.34, size * 0.82), QPointF(size * 0.66, size * 0.82))
    painter.drawLine(QPointF(size * 0.32, size * 0.43), QPointF(size * 0.64, size * 0.43))
    painter.drawLine(QPointF(size * 0.54, size * 0.33), QPointF(size * 0.65, size * 0.43))
    painter.drawLine(QPointF(size * 0.54, size * 0.53), QPointF(size * 0.65, size * 0.43))


def region_glyph(painter, color, size):
    # A dashed selection frame with solid corners: "drawing region".
    pen = _stroke_pen(color, size * 0.08)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    a, b = size * 0.16, size * 0.84
    c = size * 0.20
    painter.setPen(pen)
    for x, y, dx, dy in ((a, a, 1, 1), (b, a, -1, 1), (a, b, 1, -1), (b, b, -1, -1)):
        painter.drawLine(QPointF(x, y), QPointF(x + dx * c, y))
        painter.drawLine(QPointF(x, y), QPointF(x, y + dy * c))
    dashed = _stroke_pen(color, size * 0.06)
    dashed.setStyle(Qt.PenStyle.DotLine)
    painter.setPen(dashed)
    painter.drawRect(QRectF(size * 0.34, size * 0.34, size * 0.32, size * 0.32))


def rect_glyph(painter, color, size):
    painter.setPen(_stroke_pen(color, size * 0.09))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRect(QRectF(size * 0.20, size * 0.26, size * 0.60, size * 0.48))


def ellipse_glyph(painter, color, size):
    painter.setPen(_stroke_pen(color, size * 0.09))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(QRectF(size * 0.18, size * 0.26, size * 0.64, size * 0.48))


def line_glyph(painter, color, size):
    painter.setPen(_stroke_pen(color, size * 0.09))
    painter.drawLine(QPointF(size * 0.22, size * 0.78), QPointF(size * 0.78, size * 0.22))


def arrow_glyph(painter, color, size):
    painter.setPen(_stroke_pen(color, size * 0.09))
    tip = QPointF(size * 0.78, size * 0.22)
    painter.drawLine(QPointF(size * 0.22, size * 0.78), tip)
    painter.drawLine(tip, QPointF(size * 0.48, size * 0.24))
    painter.drawLine(tip, QPointF(size * 0.76, size * 0.52))


def text_glyph(painter, color, size):
    painter.setPen(_stroke_pen(color, size * 0.10))
    painter.drawLine(QPointF(size * 0.24, size * 0.24), QPointF(size * 0.76, size * 0.24))
    painter.drawLine(QPointF(size * 0.50, size * 0.24), QPointF(size * 0.50, size * 0.80))


def _align_glyph(painter, color, size, align):
    painter.setPen(_stroke_pen(color, size * 0.08))
    for i, frac in enumerate((0.60, 0.40, 0.60, 0.32)):
        w = size * frac
        x = {"left": size * 0.2, "center": (size - w) / 2, "right": size * 0.8 - w}[align]
        y = size * (0.26 + i * 0.16)
        painter.drawLine(QPointF(x, y), QPointF(x + w, y))


def align_left_glyph(painter, color, size):
    _align_glyph(painter, color, size, "left")


def align_center_glyph(painter, color, size):
    _align_glyph(painter, color, size, "center")


def align_right_glyph(painter, color, size):
    _align_glyph(painter, color, size, "right")


def select_glyph(painter, color, size):
    # An outlined pointer: the Select/Move tool.
    painter.setPen(_stroke_pen(color, size * 0.08))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    pointer = QPainterPath()
    pointer.moveTo(size * 0.30, size * 0.16)
    pointer.lineTo(size * 0.30, size * 0.78)
    pointer.lineTo(size * 0.45, size * 0.64)
    pointer.lineTo(size * 0.56, size * 0.86)
    pointer.lineTo(size * 0.65, size * 0.82)
    pointer.lineTo(size * 0.55, size * 0.60)
    pointer.lineTo(size * 0.74, size * 0.58)
    pointer.closeSubpath()
    painter.drawPath(pointer)


_GLYPHS = {
    "select": select_glyph,
    "text": text_glyph,
    "align_left": align_left_glyph,
    "align_center": align_center_glyph,
    "align_right": align_right_glyph,
    "rect": rect_glyph,
    "ellipse": ellipse_glyph,
    "line": line_glyph,
    "arrow": arrow_glyph,
    "brush": brush_glyph,
    "eraser": eraser_glyph,
    "undo": undo_glyph,
    "redo": redo_glyph,
    "clear": clear_glyph,
    "pass_through": pass_through_glyph,
    "snapshot": snapshot_glyph,
    "exit": exit_glyph,
    "hide": hide_glyph,
    "more": more_glyph,
    "backdrop_off": backdrop_off_glyph,
    "monitor": monitor_glyph,
    "region": region_glyph,
}


# Phosphor (https://phosphoricons.com, MIT; see phosphor/LICENSE.txt): one
# icon family, as in the reference design. Vendored SVGs from
# @phosphor-icons/core 2.1.1, only the ones used: the regular weight for the
# toolbar and menus, bold for the Canvas HUD's chips. The glyphs drawn above
# remain as a fallback.
PHOSPHOR_DIR = Path(__file__).resolve().parent / "phosphor"
PHOSPHOR = {
    "select": "cursor", "brush": "pencil-line", "eraser": "eraser", "text": "text-t", "shapes": "shapes",
    "rect": "square", "ellipse": "circle", "line": "line-segment", "arrow": "arrow-up-right",
    "undo": "arrow-counter-clockwise", "redo": "arrow-clockwise", "more": "dots-three-outline",
    "align_left": "text-align-left", "align_center": "text-align-center", "align_right": "text-align-right",
    "snapshot": "floppy-disk", "pass_through": "cursor-click", "hide_ui": "eye-slash", "monitor": "monitor",
    "region": "selection", "margin": "sliders-horizontal", "folder": "folder-open", "clear": "trash",
    "exit": "x", "hide": "tray-arrow-down", "settings": "gear-six",
    "chevron_down": "caret-down", "chevron_right": "caret-right",
    "fit": "arrows-in", "actual": "magnifying-glass-plus", "link": "link-simple", "unlink": "link-simple-break",
    "margin_band": "square-logo", "close_capture": "image-broken", "backdrop": "placeholder",
    "analysis": "image-square", "mirror_h": "arrows-left-right", "mirror_v": "arrows-down-up", "compare": "eye",
    "guides": "grid-nine", "marker": "number-circle-one", "spotlight": "flashlight", "callout": "magnifying-glass",
    "rotate": "arrow-arc-right", "rotation": "arrow-clockwise", "ruler": "ruler", "preset": "paint-brush",
}
WEIGHTS = ("regular", "bold")
_svg_cache = {}


def _phosphor_file(name, weight):
    file = PHOSPHOR.get(name)
    if not file:
        return None
    path = PHOSPHOR_DIR / weight / (f"{file}.svg" if weight == "regular" else f"{file}-{weight}.svg")
    if not path.exists() and weight != "regular":
        path = PHOSPHOR_DIR / "regular" / f"{file}.svg"
    return path if path.exists() else None


def _svg_pixmap(path, color, size, dpr):
    from PySide6.QtCore import QByteArray
    from PySide6.QtSvg import QSvgRenderer
    key = (path, color, size, dpr)
    pm = _svg_cache.get(key)
    if pm is not None:
        return pm
    svg = path.read_text(encoding="utf-8").replace("currentColor", QColor(color).name())
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pm = QPixmap(round(size * dpr), round(size * dpr))
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter)
    painter.end()
    pm.setDevicePixelRatio(dpr)
    _svg_cache[key] = pm
    return pm


class _ThemeEngine(QIconEngine):
    """An icon that follows the palette: it draws from `factory()`, a plain
    QIcon built for the current palette, rebuilt when the palette changes.
    Buttons holding it update on a repaint, with no new setIcon."""

    def __init__(self, factory):
        super().__init__()
        self._factory = factory
        self._built = None
        self._for = None

    def _icon(self):
        if self._for is not theme.P:
            self._built, self._for = self._factory(), theme.P
        return self._built

    def paint(self, painter, rect, mode, state):
        self._icon().paint(painter, rect, Qt.AlignmentFlag.AlignCenter, mode, state)

    def pixmap(self, size, mode, state):
        return self._icon().pixmap(size, mode, state)

    def scaledPixmap(self, size, mode, state, scale):
        return self._icon().pixmap(size, scale, mode, state)

    def actualSize(self, size, mode, state):
        return self._icon().actualSize(size, mode, state)

    def clone(self):
        return _ThemeEngine(self._factory)


def themed(factory):
    """A QIcon drawn by `factory()` for whichever palette is current."""
    return QIcon(_ThemeEngine(factory))


class _GlyphEngine(QIconEngine):
    """One of CritOverlay's dot-matrix glyphs (glyphs.py), rendered for the
    exact size and pixel density asked for, in colors read from the palette
    as it paints (so appearance changes need only a repaint). Rendered
    images are cached by size, scale and color."""

    _cache = {}

    def __init__(self, glyph, size, color, active_color):
        super().__init__()
        self._glyph, self._size = glyph, size
        self._color, self._active = color, active_color

    def _color_for(self, mode, state):
        if mode == QIcon.Mode.Disabled:
            return theme.P.ink_disabled
        if state == QIcon.State.On and self._active:
            return theme.color(self._active)
        return theme.color(self._color) or theme.P.ink

    def _image(self, w, h, mode, state, dpr):
        color = self._color_for(mode, state)
        dots = glyphs.dotted(dpr)
        key = (id(self._glyph), w, h, color, dots)
        img = self._cache.get(key)
        if img is None:
            if len(self._cache) > 2000:
                self._cache.clear()
            img = self._cache[key] = glyphs.render(self._glyph, w, h, color, dpr)
        return img

    def paint(self, painter, rect, mode, state):
        dev = painter.device()
        dpr = dev.devicePixelRatioF() if dev is not None else 1.0
        img = self._image(round(rect.width() * dpr), round(rect.height() * dpr), mode, state, dpr)
        painter.drawImage(QRectF(rect), img)

    def scaledPixmap(self, size, mode, state, scale):
        w, h = round(size.width() * scale), round(size.height() * scale)
        pm = QPixmap.fromImage(self._image(w, h, mode, state, scale))
        pm.setDevicePixelRatio(scale)
        return pm

    def pixmap(self, size, mode, state):
        return self.scaledPixmap(size, mode, state, 1.0)

    def actualSize(self, size, mode, state):
        return size

    def clone(self):
        return _GlyphEngine(self._glyph, self._size, self._color, self._active)


def build_icon(name, color=None, size=SIZE, weight="regular", active_color=None):
    """`name`'s icon in `color` (the theme's ink by default). With
    `active_color`, the checked state (on amber) gets its own pixmaps.
    Colors may be palette roles ("ink_subtle", "active_ink"), which follow
    the palette when it changes. Names in CritOverlay's own family
    (glyphs.py) are its dot-matrix glyphs; everything else is Phosphor."""
    glyph = glyphs.rows(name)
    if glyph is not None:
        return QIcon(_GlyphEngine(glyph, size, color, active_color))
    return themed(lambda: _static_icon(name, theme.color(color), size, weight, theme.color(active_color)))


def _static_icon(name, color, size, weight, active_color):
    color = color or theme.P.ink
    path = _phosphor_file(name, weight)
    if path is not None:
        try:
            icon = QIcon()
            for dpr in (1.0, 2.0, 3.0):   # crisp at any monitor scale
                icon.addPixmap(_svg_pixmap(path, color, size, dpr))
                icon.addPixmap(_svg_pixmap(path, theme.P.ink_disabled, size, dpr), QIcon.Mode.Disabled)
                if active_color:
                    icon.addPixmap(_svg_pixmap(path, active_color, size, dpr), QIcon.Mode.Normal, QIcon.State.On)
            return icon
        except Exception:
            pass
    pixmap, painter = _canvas(size)
    _GLYPHS.get(name, more_glyph)(painter, color, size)
    return _finish(pixmap, painter)


def build_color_swatch_icon(color, size=SIZE):
    return themed(lambda: _static_swatch(color, size))


def _static_swatch(color, size):
    pixmap, painter = _canvas(size)
    painter.setPen(QPen(QColor(theme.P.border_strong), max(1.0, size * 0.05)))
    painter.setBrush(QBrush(QColor(color)))
    d = size * 0.62
    painter.drawEllipse(QRectF((size - d) / 2, (size - d) / 2, d, d))
    return _finish(pixmap, painter)


def indicator_icon(kind, checked, size=16):
    """A check box ("check") or radio dot ("radio") for menu rows, crisp at
    any scale."""
    return themed(lambda: _static_indicator(kind, checked, size))


def _static_indicator(kind, checked, size):
    icon = QIcon()
    for dpr in (1.0, 2.0, 3.0):
        pm = QPixmap(round(size * dpr), round(size * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(2.5, 2.5, size - 5, size - 5)
        if kind == "radio":
            p.setPen(QPen(QColor(theme.P.ink) if checked else QColor(theme.P.ink_subtle), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(r)
            if checked:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.P.ink))
                p.drawEllipse(r.adjusted(3, 3, -3, -3))
        else:
            if checked:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.P.active))
                p.drawRoundedRect(r, 3, 3)
                p.setPen(QPen(QColor(theme.P.active_ink), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                              Qt.PenJoinStyle.RoundJoin))
                path = QPainterPath()
                path.moveTo(r.left() + r.width() * 0.24, r.top() + r.height() * 0.52)
                path.lineTo(r.left() + r.width() * 0.43, r.top() + r.height() * 0.72)
                path.lineTo(r.left() + r.width() * 0.77, r.top() + r.height() * 0.30)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)
            else:
                p.setPen(QPen(QColor(theme.P.ink_subtle), 1.4))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(r, 3, 3)
        p.end()
        icon.addPixmap(pm)
    return icon


def build_badged_icon(name, size=SIZE, weight="regular"):
    """`name`'s icon with a small accent dot in its top-right corner: the
    Canvas HUD's way of saying a feature is on."""
    return themed(lambda: _static_badged(name, size, weight))


def _static_badged(name, size, weight):
    base = build_icon(name, size=size, weight=weight)
    icon = QIcon()
    for dpr in (1.0, 2.0, 3.0):
        pm = base.pixmap(QSize(size, size), dpr)
        pm.setDevicePixelRatio(dpr)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        d = size * 0.34
        p.setPen(QPen(QColor(theme.P.surface), 1.5))
        p.setBrush(QColor(theme.P.active))
        p.drawEllipse(QRectF(size - d - 0.5, 0.5, d, d))
        p.end()
        icon.addPixmap(pm)
    return icon
