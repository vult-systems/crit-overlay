"""D / Technical Instrument (lab only): the converged direction. A's
structure (the compact toolbar and HUD, Inter for the interface), B's
micrographic language (dot-matrix icons, dot rules, dot tracks, glows), C's
explanatory panels (diagrams drawn from the tool's settings), made compact.

Icons: one refined 11 x 11 dot-matrix family for the whole toolbar and
Canvas HUD (tools, commands, canvas settings, critique tools, panel
headers). Phosphor remains only in secondary places (the margin link).
"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

from crit_overlay import icons, theme

from . import micrographics as mg

# 11 x 11 at 22 px: a 2 px cell, the stroke weight of Phosphor regular.
# Drawn for silhouette first: one-dot strokes, solid masses where the
# shape needs weight (brush tip, analysis half, image in the margin).
GLYPHS11 = {
    # A flat brush, upright: handle, ferrule, a gap where it crimps, the
    # bristle block and its split tips. Chosen from five candidates
    # (BRUSH_CANDIDATES) as the only one that reads as a brush at 22 px.
    "brush": ["....###....", "....###....", "....###....", "....###....", "...#####...", "...........",
              "..#######..", "..#######..", "..#######..", "..#######..", "...#.#.#..."],
    # A block at 45 degrees: the sleeve solid, the rubber end open.
    "eraser": [".....##....", "....####...", "...######..", "..#.######.", ".#...######", "#.....####.",
               ".#.....##..", "..#...#....", "...#.#.....", "....#......", "..........."],
    # Two shapes, not three: an open circle behind a solid square.
    "shapes": ["..###......", ".#...#.....", "#.....#....", "#.....#....", "#...#######", ".#..#######",
               "..#########", "....#######", "....#######", "....#######", "..........."],
    "text": ["###########", "#....#....#", ".....#.....", ".....#.....", ".....#.....", ".....#.....",
             ".....#.....", ".....#.....", ".....#.....", "....###....", "..........."],
    "callout": ["...#####...", "..#.....#..", ".#.......#.", ".#..###..#.", ".#..###..#.", ".#..###..#.",
                ".#.......#.", "..#.....#..", "...#####.#.", ".........##", "..........#"],
    "spotlight": ["....###....", "..#.....#..", ".#.......#.", ".....#.....", "#...###...#", "#..#####..#",
                  "#...###...#", ".....#.....", ".#.......#.", "..#.....#..", "....###...."],
    "marker": ["...#####...", ".##.....##.", ".#...#...#.", "#...##....#", "#....#....#", "#....#....#",
               "#....#....#", "#...###...#", ".#.......#.", ".##.....##.", "...#####..."],
    "guides": ["...#...#...", "...#...#...", "...#...#...", "###########", "...#...#...", "...#...#...",
               "...#...#...", "###########", "...#...#...", "...#...#...", "...#...#..."],
    "analysis": ["...#####...", "..###...#..", ".####....#.", "#####.....#", "#####.....#", "#####.....#",
                 "#####.....#", "#####.....#", ".####....#.", "..###...#..", "...#####..."],
    "margin": ["###########", "#.........#", "#.#######.#", "#.#######.#", "#.#######.#", "#.#######.#",
               "#.#######.#", "#.#######.#", "#.#######.#", "#.........#", "###########"],
    "capture": ["####...####", "#.........#", "#.........#", "#.........#", "...........", ".....#.....",
                "...........", "#.........#", "#.........#", "#.........#", "####...####"],
    "backdrop": ["###########", "##.#.#.#..#", "#.#.#.#...#", "##.#.#....#", "#.#.#.....#", "##.#......#",
                 "#.#.......#", "##........#", "#.........#", "#.........#", "###########"],
    # Commands, in the same family (they were Phosphor in the first D).
    "select": ["#..........", "##.........", "###........", "####.......", "#####......", "######.....",
               "#######....", "###.##.....", "##..##.....", "#....##....", ".....##...."],
    "undo": ["...#.......", "..##.......", ".#########.", "..##......#", "...#......#", "..........#",
             "..........#", ".........#.", "...######..", "...........", "..........."],
    "trash": ["....###....", "###########", ".#.......#.", ".#.#.#.#.#.", ".#.#.#.#.#.", ".#.#.#.#.#.",
              ".#.#.#.#.#.", ".#.#.#.#.#.", ".#.......#.", "..#######..", "..........."],
    "save": [".....#.....", ".....#.....", ".....#.....", ".....#.....", "..#..#..#..", "...#.#.#...",
             "....###....", ".....#.....", "#.........#", "#.........#", "###########"],
    "monitor": ["###########", "#.........#", "#.........#", "#.........#", "#.........#", "#.........#",
                "###########", ".....#.....", ".....#.....", "...#####...", "..........."],
    "more": ["...........", "...........", "...........", "...........", "###.###.###", "###.###.###",
             "###.###.###", "...........", "...........", "...........", "..........."],
}
GLYPHS11["redo"] = [row[::-1] for row in GLYPHS11["undo"]]

# The first D's weak glyphs, kept for comparison.
FIRST_D = {
    "brush": ["........###", ".......####", "......####.", ".....####..", "....###....", "...##......",
              "..###......", ".####......", "####.......", "###........", "##........."],
    "eraser": [".....###...", "....#..##..", "...#..####.", "..#..######", ".#..######.", "#..######..",
               ".#.#####...", "..####.....", "...##......", "...........", "#########.."],
    "shapes": [".....#.....", "....#.#....", "...#...#...", "..#.....#..", ".#########.", "...........",
               "#####..###.", "#...#.#...#", "#...#.#...#", "#...#.#...#", "#####..###."],
}
# Brush candidates, drawn and judged at 22 px (1x and 2x, on and off).
BRUSH_CANDIDATES = (
    ("Diagonal round", "reads as a feather or leaf", ["........###", ".......###.", "......###..", ".....###...",
                                                      "....####...", "...#####...", "..#####....", "..####.....",
                                                      ".###.......", ".##........", "#.........."]),
    ("Brush and stroke", "a pen with a squiggle", [".........##", "........###", ".......###.", "......###..",
                                                   ".....###...", "....##.....", "...........", ".##........",
                                                   "#..#....##.", "....#..#...", ".....##...."]),
    ("Upright round", "a drop or a bulb", [".....#.....", ".....#.....", ".....#.....", ".....#.....",
                                           "....###....", "....###....", "...#####...", "...#####...",
                                           "...#####...", "....###....", ".....#....."]),
    ("Flat, crimped", "a ghost at 1x", [
        "....###....", "....###....", "....###....", "....###....", "...#####...", "...#.#.#...",
        "..#######..", "..#######..", "..#######..", "..#######..", "..#.#.#.#.."]),
    ("Flat, ferrule gap", "chosen", None),
)


def draw_icon(p, r, name, color):
    """D's icon for `name`: dot-matrix for instruments, Phosphor for
    commands. Dot size follows the painter's pixel density (fill_for)."""
    glyph = GLYPHS11.get(name)
    if glyph is not None:
        dev = p.device()
        mg.draw_matrix(p, r, glyph, color, fill=fill_for(dev.devicePixelRatioF() if dev else 2.0))
        return
    if name == "swatch":   # the color panel's mark: a dot-matrix disc
        mg.draw_matrix(p, r, mg.GLYPHS["swatch"], color)
        return
    pname = {"capture": "region", "margin": "margin_band"}.get(name, name)
    icons.build_icon(pname, color, size=round(r.width())).paint(p, r.toRect())


def matrix_icon(name, size=22, on="active_ink"):
    """D's icon as a production theme icon (for real tool buttons)."""
    if name not in GLYPHS11:
        return icons.build_icon({"trash": "clear", "save": "snapshot"}.get(name, name), active_color=on)

    def build():
        from PySide6.QtGui import QIcon, QPixmap
        icon = QIcon()
        for dpr in (1.0, 2.0, 3.0):
            for color, state in ((theme.P.ink, QIcon.State.Off), (theme.color(on), QIcon.State.On)):
                pm = QPixmap(round(size * dpr), round(size * dpr))
                pm.setDevicePixelRatio(dpr)
                pm.fill(Qt.GlobalColor.transparent)
                q = QPainter(pm)
                q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                mg.draw_matrix(q, QRectF(0, 0, size, size), GLYPHS11[name], color, fill=fill_for(dpr))
                q.end()
                icon.addPixmap(pm, QIcon.Mode.Normal, state)
        return icon
    return icons.themed(build)


def fill_for(dpr):
    """Dot size by pixel density. At 1x a 2 px cell has no room for a gap:
    full cells render as crisp, full-contrast pixels instead of grey,
    half-covered dots. From 2x the dots separate and the texture shows."""
    return 1.0 if dpr < 1.5 else 0.86


def _actual(name, painter_fn, size, dpr, color):
    """Render an icon exactly as a toolbar would at `dpr` (a size x size
    logical pixmap), to inspect it magnified without smoothing."""
    img = QImage(round(size * dpr), round(size * dpr), QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(dpr)
    img.fill(Qt.GlobalColor.transparent)
    q = QPainter(img)
    q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter_fn(q, QRectF(0, 0, size, size), name, color, dpr)
    q.end()
    return img


def _b_icon(p, r, name, color, dpr=2.0):
    g = mg.GLYPHS.get(name)
    if g:
        mg.draw_matrix(p, r, g, color)


def _phosphor(p, r, name, color, dpr=2.0):
    pname = {"trash": "clear", "save": "snapshot", "capture": "region", "margin": "margin_band",
             "shapes": "shapes"}.get(name, name)
    icons.build_icon(pname, color, size=round(r.width())).paint(p, r.toRect())


def study_icons(p, r, pal):
    """Each instrument at its real toolbar size: B's 9 x 9, D's 11 x 11 and
    Phosphor, rendered at 1x and 2x and magnified pixel for pixel."""
    x0, y0 = r.left() + 14, r.top() + 18
    mg.caption(p, x0, y0, "AT ACTUAL SIZE  ·  22 PX  ·  RENDERED AT 1X AND 2X, SHOWN 3X AND 1.5X WITHOUT SMOOTHING",
               pal)
    cols = (("B  9 x 9", _b_icon),
            ("D  11 x 11, TUNED PER DENSITY", lambda q, rr, n, c, dpr=2.0: mg.draw_matrix(q, rr, GLYPHS11[n], c,
                                                                                         fill=fill_for(dpr))),
            ("PHOSPHOR", _phosphor))
    names = list(GLYPHS11)
    for ci, (label, fn) in enumerate(cols):
        mg.caption(p, x0 + 120 + ci * 250, y0 + 22, label, pal, muted=False)
    for i, name in enumerate(names):
        y = y0 + 34 + i * 74
        mg.caption(p, x0, y + 36, name.upper(), pal)
        for ci, (label, fn) in enumerate(cols):
            x = x0 + 120 + ci * 250
            for k, dpr in enumerate((1.0, 2.0)):
                img = _actual(name, fn, 22, dpr, pal.ink)
                p.save()
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
                p.drawImage(QRectF(x + k * 76, y, 66, 66), img, QRectF(img.rect()))
                p.restore()
            # and the true size, for the eye
            fn(p, QRectF(x + 160, y + 22, 22, 22), name, pal.ink, 2.0)
    mg.caption(p, x0, r.bottom() - 10, "D KEEPS PHOSPHOR FOR SELECT, UNDO, REDO, DELETE, SAVE, MONITOR AND MORE", pal)


class DotTrack(QWidget):
    """D's slider: a fine dot track with the filled part in ink, a ring
    knob and a mono readout. Drag or click anywhere on the track (the whole
    width is the pen target), Shift for fine, scroll to step, double-click
    the readout to type an exact value."""

    def __init__(self, parent, label, get, set_, lo, hi, fmt, parse, step):
        super().__init__(parent)
        self.label, self.get, self.set_, self.lo, self.hi = label, get, set_, lo, hi
        self.fmt, self.parse, self.step = fmt, parse, step
        self.setFixedSize(300, 28)
        self._press = None
        self._entry = QLineEdit(self)
        self._entry.setGeometry(244, 2, 56, 24)
        self._entry.hide()
        self._entry.returnPressed.connect(self._commit)
        self._entry.editingFinished.connect(self._entry.hide)

    def _rail(self):
        return 76, self.width() - 66

    def _frac(self):
        return (self.get() - self.lo) / (self.hi - self.lo)

    def mousePressEvent(self, e):
        x = e.position().x()
        left, right = self._rail()
        if x > right + 8:
            return
        self._press = (x, self._frac())
        self._apply(x, e.modifiers())

    def mouseMoveEvent(self, e):
        if self._press is not None:
            self._apply(e.position().x(), e.modifiers())

    def mouseReleaseEvent(self, e):
        self._press = None

    def _apply(self, x, mods):
        left, right = self._rail()
        if mods & Qt.KeyboardModifier.ShiftModifier and self._press:
            x0, f0 = self._press
            t = f0 + (x - x0) / (right - left) * 0.2
        else:
            t = (x - left) / (right - left)
        self.set_(self.lo + max(0.0, min(1.0, t)) * (self.hi - self.lo))
        self.update()

    def wheelEvent(self, e):
        self.set_(max(self.lo, min(self.hi, self.get() + (self.step if e.angleDelta().y() > 0 else -self.step))))
        self.update()

    def mouseDoubleClickEvent(self, e):
        if e.position().x() > self._rail()[1] + 8:
            self._entry.setText(self.fmt(self.get()))
            self._entry.show()
            self._entry.selectAll()
            self._entry.setFocus()

    def _commit(self):
        v = self.parse(self._entry.text())
        if v is not None:
            self.set_(max(self.lo, min(self.hi, v)))
        self._entry.hide()
        self.update()

    def paintEvent(self, e):
        paint_track(self, theme.P, QRectF(self.rect()), self.label, self._frac(), self.fmt(self.get()))


def paint_track(widget, pal, r, label, frac, value):
    p = QPainter(widget)
    track(p, pal, r, label, frac, value)
    p.end()


def track(p, pal, r, label, frac, value, label_w=76, value_w=58):
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    f = QFont(theme.FONT_FAMILY)
    f.setPixelSize(10)
    f.setWeight(QFont.Weight.DemiBold)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
    p.setFont(f)
    p.setPen(QColor(pal.ink))
    p.drawText(QRectF(r.left(), r.top(), label_w, r.height()), Qt.AlignmentFlag.AlignVCenter, label.upper())
    left, right = r.left() + label_w, r.right() - value_w - 8
    cy = r.center().y()
    x = left + (right - left) * max(0.0, min(1.0, frac))
    p.setPen(Qt.PenStyle.NoPen)
    step = 4.0
    d = left
    while d <= right + 0.1:
        filled = d <= x
        p.setBrush(QColor(pal.ink if filled else pal.border_strong))
        p.drawEllipse(QPointF(d, cy), 1.25 if filled else 0.95, 1.25 if filled else 0.95)
        d += step
    p.setPen(QPen(QColor(pal.ink), 1.6))
    p.setBrush(QColor(pal.surface))
    p.drawEllipse(QPointF(x, cy), 5.2, 5.2)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(pal.ink))
    p.drawEllipse(QPointF(x, cy), 1.6, 1.6)
    p.setFont(mg.mono(11, QFont.Weight.Medium, 0.3))
    p.setPen(QColor(pal.ink_muted))
    p.drawText(QRectF(r.right() - value_w, r.top(), value_w, r.height()),
               Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, value)


class CurvePicker(QWidget):
    """Pressure response as three small line plots; click one to use it."""

    CURVES = (("soft", "Soft", 0.55), ("normal", "Normal", 1.0), ("firm", "Firm", 1.8))

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self.o = overlay
        self.setFixedSize(3 * 70, 74)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        i = int(e.position().x() // 70)
        if 0 <= i < 3:
            self.o._set_pressure_curve(self.CURVES[i][0])
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        paint_curves(p, theme.P, QRectF(self.rect()), self.o.pressure_curve)
        p.end()


def paint_curves(p, pal, r, current):
    from .applied import _curve
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    w = r.width() / 3
    for i, (key, label, g) in enumerate(CurvePicker.CURVES):
        on = key == current
        box = QRectF(r.left() + i * w + 2, r.top() + 2, w - 8, r.height() - 22)
        p.setPen(QPen(QColor(pal.active if on else pal.border), 1.5 if on else 1))
        p.setBrush(QColor(pal.surface_alt) if on else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, 5, 5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.border_strong))
        for gx in range(1, 4):
            for gy in range(1, 4):
                p.drawEllipse(QPointF(box.left() + box.width() * gx / 4, box.top() + box.height() * gy / 4), 0.8, 0.8)
        _curve(p, box.adjusted(6, 6, -6, -6), g, pal.ink, pal.border, dots=False, lw=1.8 if on else 1.2)
        f = QFont(theme.FONT_FAMILY)
        f.setPixelSize(10)
        f.setWeight(QFont.Weight.DemiBold if on else QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(QColor(pal.ink if on else pal.ink_muted))
        p.drawText(QRectF(box.left(), box.bottom() + 2, box.width(), 16), Qt.AlignmentFlag.AlignCenter, label)



def _specimen_glyph(p, x, y, glyph, pal, label, note):
    """One glyph: 1x and 2x renders magnified pixel for pixel, then the
    true 22 px size inactive and on the active tile, a name and a verdict."""
    for k, dpr in enumerate((1.0, 2.0)):
        img = QImage(round(22 * dpr), round(22 * dpr), QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.GlobalColor.transparent)
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        mg.draw_matrix(q, QRectF(0, 0, 22, 22), glyph, pal.ink, fill=fill_for(dpr))
        q.end()
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.drawImage(QRectF(x + k * 62, y, 56, 56), img, QRectF(img.rect()))
        p.restore()
    mg.draw_matrix(p, QRectF(x + 128, y + 4, 22, 22), glyph, pal.ink, fill=0.86)
    tile = QRectF(x + 124, y + 30, 30, 30)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(pal.active))
    p.drawRoundedRect(tile, 6, 6)
    mg.draw_matrix(p, tile.adjusted(4, 4, -4, -4), glyph, pal.active_ink, fill=0.86)
    mg.caption(p, x, y + 76, label.upper(), pal, muted=False)
    mg.caption(p, x, y + 90, note.upper(), pal)


def study_refinement(p, r, pal):
    """The brush candidates, the revised weak glyphs against the first D,
    and the whole family at 22 px, inactive and active."""
    x0, y0 = r.left() + 16, r.top() + 22
    mg.caption(p, x0, y0, "BRUSH CANDIDATES  ·  1X AND 2X MAGNIFIED, THEN 22 PX OFF AND ON", pal)
    for i, (label, note, glyph) in enumerate(BRUSH_CANDIDATES):
        _specimen_glyph(p, x0 + i * 176, y0 + 14, glyph or GLYPHS11["brush"], pal, label, note)
    chosen = QRectF(x0 + 4 * 176 - 6, y0 + 6, 176, 118)
    p.setPen(QPen(QColor(pal.active), 1.5))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(chosen, 6, 6)
    y1 = y0 + 150
    mg.caption(p, x0, y1, "REVISED  ·  FIRST D, THEN NOW", pal)
    for i, name in enumerate(("eraser", "shapes")):
        _specimen_glyph(p, x0 + i * 352, y1 + 14, FIRST_D[name], pal, f"{name}, first", "weak at 1x")
        _specimen_glyph(p, x0 + i * 352 + 176, y1 + 14, GLYPHS11[name], pal, f"{name}, now",
                        "sleeve and rubber" if name == "eraser" else "circle and square")
    y2 = y1 + 150
    mg.caption(p, x0, y2, "THE FAMILY AT 22 PX  ·  TOOLBAR AND HUD", pal)
    for i, name in enumerate(GLYPHS11):
        x = x0 + i * 46
        on = name in ("brush", "guides")
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(pal.active))
            p.drawRoundedRect(QRectF(x - 4, y2 + 10, 30, 30), 6, 6)
        mg.draw_matrix(p, QRectF(x, y2 + 14, 22, 22), GLYPHS11[name], pal.active_ink if on else pal.ink, fill=0.86)
        p.save()
        p.translate(x + 2, y2 + 58)
        p.rotate(-90)
        p.setFont(mg.mono(8))
        p.setPen(QColor(pal.ink_subtle))
        p.drawText(QPointF(-14, 8), name)
        p.restore()
