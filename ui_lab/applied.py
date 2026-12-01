"""Applied design studies (lab only): three complete design directions for
CritOverlay, each shown as a whole interface: toolbar, Canvas HUD, every
contextual panel, capture information and shared controls, and the lot in
context over sample artwork. Plus live, experimental controls that act on
the sandbox overlay where their behavior matters to the design.

A  Refined Instrument: today's interface, tightened. Phosphor stays; mono
   for numbers and metadata; guide thumbnails; small technical
   illustrations in the critique panels; capsule tab and status glow.
B  Micrographic System: one handcrafted dot-matrix icon family for the
   whole app, dot meters instead of sliders, pressure plots, an undo
   history strip, dot rules and graduated handles, mono caps throughout,
   the accent only where something is on.
C  Technical Specimen: panels that explain the tool. Each critique and
   canvas panel is led by a diagram drawn from its actual settings (callout
   magnification, spotlight dimming, margin widths); spec-sheet capture
   card, large identifiers, halftone thumbnails.

Every graphic is painted from the palette in use (the approved theme or a
palette study with its overrides), cached by layout.Plate. Annotation
colors in the previews come from palettes.py and never follow the theme.
"""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from crit_overlay import brush_preview, palettes, theme
from crit_overlay import guides as guides_mod
from crit_overlay import icons
from crit_overlay.models import Stroke

from . import instrument as ins
from . import micrographics as mg
from .layout import FlowLayout, Plate, card
from .sandbox import sample_image

# Annotation colors (independent of the interface theme).
MARK = palettes.get("amber", 400)
MARK_ALT = palettes.get("sky", 300)

PHOSPHOR = {"capture": "region", "save": "snapshot", "trash": "clear", "swatch": None, "margin": "margin_band"}


def _font(family, px, weight=QFont.Weight.Normal, spacing=0.0):
    f = QFont(family)
    f.setPixelSize(px)
    f.setWeight(weight)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def sans(px, weight=QFont.Weight.Normal, spacing=0.0):
    return _font(theme.FONT_FAMILY, px, weight, spacing)


def mono(px, weight=QFont.Weight.Medium, spacing=0.4):
    return _font(mg.MONO, px, weight, spacing)


def text(p, x, y, s, font, color, align=None, w=0):
    p.setFont(font)
    p.setPen(QColor(color))
    if align is None:
        p.drawText(QPointF(x, y), s)
    else:
        p.drawText(QRectF(x, y - 12, w, 16), align | Qt.AlignmentFlag.AlignVCenter, s)


def advance(s, font):
    return QFontMetricsF(font).horizontalAdvance(s)


def chrome(p, r, pal, radius=10, shadow=True, hairline=False):
    if shadow:
        for i, a in ((6, 10), (3, 16)):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, int(a * pal.shadow_scale)))
            p.drawRoundedRect(r.adjusted(-1, i - 1, 1, i + 1), radius + 2, radius + 2)
    p.setPen(QPen(QColor(pal.border_strong if hairline else pal.border), 1))
    p.setBrush(QColor(pal.surface))
    p.drawRoundedRect(r, radius, radius)


# -- the three design languages ----------------------------------------------------------

class Style:
    key = ""
    radius = 10
    icon_size = 22
    hud_icon = 18
    # Panel rhythm (px): edge padding, space after the header, between
    # rows, under a section caption, extra space above a section, and the
    # heights of control rows.
    pad = 12
    header_gap = 8
    gap = 6
    caption_gap = 4
    section_top = 0
    control_h = 20
    seg_h = 24

    def __init__(self, pal):
        self.pal = pal

    # icons
    def icon(self, p, r, name, color):
        pname = PHOSPHOR.get(name, name)
        if pname is None:
            return
        icons.build_icon(pname, color, size=round(r.width()), weight=self.weight).paint(p, r.toRect())

    weight = "regular"

    # type
    def label_font(self):
        return sans(11)

    def value_font(self):
        return mono(11)

    def caps_font(self):
        return sans(9, QFont.Weight.DemiBold, 0.8)

    # controls
    def header(self, p, r, title, sysid, icon):
        P = self.pal
        self.icon(p, QRectF(r.left(), r.top() + 2, 14, 14), icon, P.ink)
        text(p, r.left() + 20, r.top() + 13, title, sans(12, QFont.Weight.DemiBold), P.ink)
        tw = advance(title, sans(12, QFont.Weight.DemiBold))
        idw = advance(sysid, mono(9))
        theme.paint_hatch(p, QRectF(r.left() + 28 + tw, r.top() + 7, r.width() - tw - idw - 40, 5), P.hatch)
        text(p, r.right() - idw, r.top() + 13, sysid, mono(9), P.ink_subtle)
        return 22

    def caption(self, p, x, y, s):
        text(p, x, y, s.upper(), self.caps_font(), self.pal.ink_subtle)

    def slider(self, p, r, label, frac, value):
        P = self.pal
        text(p, r.left(), r.center().y() + 4, label.upper(), self.caps_font(), P.ink)
        left, right = r.left() + 72, r.right() - 46
        cy = r.center().y()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.track))
        p.drawRoundedRect(QRectF(left, cy - 1.5, right - left, 3), 1.5, 1.5)
        x = left + (right - left) * frac
        p.setBrush(QColor(P.ink))
        p.drawRoundedRect(QRectF(left, cy - 1.5, x - left, 3), 1.5, 1.5)
        p.drawEllipse(QPointF(x, cy), 5, 5)
        text(p, r.right() - 40, cy + 4, value, self.value_font(), P.ink_muted, Qt.AlignmentFlag.AlignRight, 40)

    def seg(self, p, r, options, selected):
        P = self.pal
        f = sans(11)
        x = r.left()
        for opt in options:
            w = advance(opt, f) + 18
            b = QRectF(x, r.top(), w, r.height())
            on = opt == selected
            p.setPen(QPen(QColor(P.active if on else P.border), 1))
            p.setBrush(QColor(P.active) if on else Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(b.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
            text(p, b.left(), b.center().y() + 4, opt, f, P.active_ink if on else P.ink, Qt.AlignmentFlag.AlignCenter,
                 w)
            x += w + 2

    def toggle(self, p, r, label, on):
        P = self.pal
        box = QRectF(r.left() + 1, r.center().y() - 6, 12, 12)
        p.setPen(QPen(QColor(P.active if on else P.ink_subtle), 1.3))
        p.setBrush(QColor(P.active) if on else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(box, 3, 3)
        if on:
            p.setPen(QPen(QColor(P.active_ink), 1.5))
            p.drawLine(box.left() + 3, box.center().y(), box.center().x() - 1, box.bottom() - 3)
            p.drawLine(box.center().x() - 1, box.bottom() - 3, box.right() - 2.5, box.top() + 3)
        text(p, r.left() + 22, r.center().y() + 4, label, self.label_font(), P.ink)

    def rule(self, p, r):
        theme.paint_hatch(p, QRectF(r.left(), r.center().y() - 2.5, r.width(), 5), self.pal.hatch)

    def vsep(self, p, x, top, bottom):
        p.setPen(QPen(QColor(self.pal.border), 1))
        p.drawLine(QPointF(x, top), QPointF(x, bottom))

    def tool(self, p, r, name, on=False):
        P = self.pal
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(P.active))
            p.drawRoundedRect(r, 6, 6)
        s = self.icon_size
        self.icon(p, QRectF(r.center().x() - s / 2, r.center().y() - s / 2, s, s), name,
                  P.active_ink if on else P.ink)

    def handle(self, p, cx, top):
        """The drag tab above a floating panel."""
        P = self.pal
        tab = QRectF(cx - 46, top - 9, 92, 12)
        p.setPen(QPen(QColor(P.border), 1))
        p.setBrush(QColor(P.surface))
        p.drawRoundedRect(tab, 6, 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.ink_subtle))
        for i in range(7):
            p.drawRoundedRect(QRectF(cx - 23 + i * 7, top - 6, 3, 6), 1.5, 1.5)

    def status(self, p, c, on=True):
        mg.glow(p, c, 6, self.pal.active if on else self.pal.ink_subtle)


class Refined(Style):
    key = "A"


class Micro(Style):
    key = "B"
    radius = 8

    def icon(self, p, r, name, color):
        glyph = mg.GLYPHS.get(name)
        if glyph is None:
            return super().icon(p, r, name, color)
        mg.draw_matrix(p, r, glyph, color)

    def label_font(self):
        return mono(10, QFont.Weight.Medium, 0.6)

    def caps_font(self):
        return mono(9, QFont.Weight.Medium, 0.9)

    def header(self, p, r, title, sysid, icon):
        P = self.pal
        mg.draw_matrix(p, QRectF(r.left(), r.top() + 1, 15, 15), mg.GLYPHS.get(icon, mg.GLYPHS["capture"]), P.ink,
                       P.border)
        f = mono(11, QFont.Weight.DemiBold, 1.0)
        text(p, r.left() + 22, r.top() + 13, title.upper(), f, P.ink)
        tw = advance(title.upper(), f)
        idw = advance(sysid, mono(9))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.border_strong))
        x = r.left() + 30 + tw
        while x < r.right() - idw - 10:
            p.drawEllipse(QPointF(x, r.top() + 9.5), 1.0, 1.0)
            x += 5
        text(p, r.right() - idw, r.top() + 13, sysid, mono(9), P.ink_subtle)
        return 22

    def slider(self, p, r, label, frac, value):
        """A dot meter: the value as a count of lit dots."""
        P = self.pal
        text(p, r.left(), r.center().y() + 4, label.upper(), self.caps_font(), P.ink)
        left, right = r.left() + 72, r.right() - 40
        n = max(6, int((right - left) / 8))
        lit = round(frac * n)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(n):
            c = QPointF(left + (i + 0.5) * (right - left) / n, r.center().y())
            if i < lit:
                p.setBrush(QColor(P.ink))
                p.drawEllipse(c, 2.4, 2.4)
            else:
                p.setBrush(QColor(P.border_strong))
                p.drawEllipse(c, 1.2, 1.2)
        text(p, r.right() - 34, r.center().y() + 4, value, mono(10), P.ink, Qt.AlignmentFlag.AlignRight, 34)

    def seg(self, p, r, options, selected):
        P = self.pal
        f = mono(10, QFont.Weight.Medium, 0.8)
        x = r.left()
        for opt in options:
            w = advance(opt.upper(), f) + 18
            b = QRectF(x, r.top(), w, r.height())
            on = opt == selected
            p.setPen(Qt.PenStyle.NoPen if on else QPen(QColor(P.border_strong), 1, Qt.PenStyle.DotLine))
            p.setBrush(QColor(P.active) if on else Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(b.adjusted(0.5, 0.5, -0.5, -0.5), b.height() / 2, b.height() / 2)
            text(p, b.left(), b.center().y() + 4, opt.upper(), f, P.active_ink if on else P.ink,
                 Qt.AlignmentFlag.AlignCenter, w)
            x += w + 3

    def toggle(self, p, r, label, on):
        P = self.pal
        c = QPointF(r.left() + 6, r.center().y())
        if on:
            mg.glow(p, c, 6.5, P.active)
        else:
            p.setPen(QPen(QColor(P.ink_subtle), 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, 3.2, 3.2)
        text(p, r.left() + 20, r.center().y() + 4, label.upper(), self.label_font(), P.ink)

    def rule(self, p, r):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.pal.border_strong))
        x = r.left()
        while x < r.right():
            p.drawEllipse(QPointF(x, r.center().y()), 1.0, 1.0)
            x += 5

    def vsep(self, p, x, top, bottom):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self.pal.border_strong))
        y = top + 2
        while y < bottom:
            p.drawEllipse(QPointF(x, y), 0.9, 0.9)
            y += 4

    def tool(self, p, r, name, on=False):
        P = self.pal
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(P.active))
            p.drawRoundedRect(r, 6, 6)
        s = self.icon_size - 2
        self.icon(p, QRectF(r.center().x() - s / 2, r.center().y() - s / 2, s, s), name,
                  P.active_ink if on else P.ink)

    def handle(self, p, cx, top):
        P = self.pal
        tab = QRectF(cx - 40, top - 10, 80, 13)
        p.setPen(QPen(QColor(P.border), 1))
        p.setBrush(QColor(P.surface))
        p.drawRoundedRect(tab, 6, 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.ink_subtle))
        for i in range(11):
            h = 7 if i % 5 == 0 else 3.5
            p.drawRoundedRect(QRectF(cx - 25 + i * 5, top - 3 - h, 1.6, h), 0.8, 0.8)


class Specimen(Style):
    key = "C"
    radius = 4
    weight = "regular"

    def caps_font(self):
        return mono(9, QFont.Weight.Medium, 1.0)

    def header(self, p, r, title, sysid, icon):
        """A large identifier, the title, a restrained capsule tag."""
        P = self.pal
        num = SPECIMEN_NUMBERS.get(title, "00")
        text(p, r.left(), r.top() + 22, num, mono(24, QFont.Weight.Medium, 0.5), P.ink)
        text(p, r.left() + 42, r.top() + 10, title, sans(12, QFont.Weight.DemiBold), P.ink)
        text(p, r.left() + 42, r.top() + 24, f"SYS / {sysid}", mono(9), P.ink_subtle)
        tag = icon.upper()
        w = advance(tag, mono(8, QFont.Weight.DemiBold, 1.0)) + 14
        pill = QRectF(r.right() - w, r.top() + 4, w, 14)
        p.setPen(QPen(QColor(P.border_strong), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(pill, 7, 7)
        text(p, pill.left(), pill.center().y() + 3.5, tag, mono(8, QFont.Weight.DemiBold, 1.0), P.ink_muted,
             Qt.AlignmentFlag.AlignCenter, w)
        p.setPen(QPen(QColor(P.ink), 1))
        p.drawLine(QPointF(r.left(), r.top() + 32), QPointF(r.right(), r.top() + 32))
        return 40

    def rule(self, p, r):
        p.setPen(QPen(QColor(self.pal.border), 1))
        p.drawLine(QPointF(r.left(), r.center().y()), QPointF(r.right(), r.center().y()))


class Instrument(Style):
    """D / Technical Instrument: A's structure and Inter, B's micrographic
    language, C's diagrams made compact."""
    key = "D"
    # One rhythm for every panel: 16 edge, 12 after the header, 8 between
    # rows, 10 above a section and 6 under its caption.
    pad = 16
    header_gap = 12
    gap = 8
    caption_gap = 6
    section_top = 10
    control_h = 22
    seg_h = 26

    def icon(self, p, r, name, color):
        ins.draw_icon(p, r, name, color)

    def seg(self, p, r, options, selected):
        """Equal-width segments that fill the row, so every group in every
        panel shares its edges."""
        P = self.pal
        f = sans(11)
        n = len(options)
        w = (r.width() - 3 * (n - 1)) / n
        for i, opt in enumerate(options):
            b = QRectF(r.left() + i * (w + 3), r.top(), w, r.height())
            on = opt == selected
            p.setPen(QPen(QColor(P.active if on else P.border), 1))
            p.setBrush(QColor(P.active) if on else Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(b.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
            text(p, b.left(), b.center().y() + 4, opt, f, P.active_ink if on else P.ink, Qt.AlignmentFlag.AlignCenter,
                 w)

    def toggle(self, p, r, label, on):
        Style.toggle(self, p, r, label, on)

    def labelled(self, p, r, label, draw_value):
        """A label in the track's label column, its control after it: keeps
        every row's labels and readouts on the same edges."""
        f = QFont(theme.FONT_FAMILY)
        f.setPixelSize(10)
        f.setWeight(QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        text(p, r.left(), r.center().y() + 4, label.upper(), f, self.pal.ink)
        draw_value(QRectF(r.left() + 76, r.top(), r.width() - 76, r.height()))

    def value_font(self):
        return mono(11, QFont.Weight.Medium, 0.3)

    def header(self, p, r, title, sysid, icon):
        P = self.pal
        ins.draw_icon(p, QRectF(r.left(), r.top() + 2, 14, 14), icon, P.ink)
        f = sans(12, QFont.Weight.DemiBold)
        text(p, r.left() + 21, r.top() + 13, title, f, P.ink)
        tw = advance(title, f)
        idw = advance(sysid, mono(9))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.border_strong))
        x = r.left() + 30 + tw
        while x < r.right() - idw - 8:
            p.drawEllipse(QPointF(x, r.top() + 9.5), 0.9, 0.9)
            x += 4
        text(p, r.right() - idw, r.top() + 13, sysid, mono(9), P.ink_subtle)
        return 22

    def slider(self, p, r, label, frac, value):
        ins.track(p, self.pal, r, label, frac, value)

    def rule(self, p, r):
        Micro.rule(self, p, r)

    def vsep(self, p, x, top, bottom):
        Micro.vsep(self, p, x, top, bottom)


STYLES = {"A": Refined, "B": Micro, "C": Specimen, "D": Instrument}
# Direction C numbers its panels like plates in a specimen book.
SPECIMEN_NUMBERS = {"Brushes": "01", "Color": "02", "Margin": "03", "Composition guides": "04", "View mode": "05",
                    "Detail callout": "06", "Spotlight": "07", "Numbered marker": "08", "Capture": "09"}
SHORT_GUIDES = {"grid": "Grid", "thirds": "Thirds", "golden": "Golden", "spiral": "Spiral", "center": "Center",
                "diagonals": "Diagonal"}


# -- a panel built from rows, sized before it is painted --------------------------------------

class Panel:
    def __init__(self, style, w, title, sysid, icon):
        self.s, self.w = style, w
        self.ops = []
        self.add(40 if style.key == "C" else 22, lambda p, r: style.header(p, r, title, sysid, icon),
                 gap=style.header_gap)

    def add(self, h, fn, gap=None):
        self.ops.append((h, fn, self.s.gap if gap is None else gap))
        return self

    def space(self, h):
        """Extra room between sections (the style's section_top by default)."""
        return self.add(0, lambda p, r: None, gap=h)

    def caption(self, s):
        if self.s.section_top:
            self.space(self.s.section_top)
        return self.add(12, lambda p, r: self.s.caption(p, r.left(), r.bottom() - 1, s), gap=self.s.caption_gap)

    def slider(self, label, frac, value):
        return self.add(self.s.control_h, lambda p, r: self.s.slider(p, r, label, frac, value))

    def seg(self, options, selected):
        return self.add(self.s.seg_h, lambda p, r: self.s.seg(p, r, options, selected))

    def toggle(self, label, on):
        return self.add(self.s.control_h, lambda p, r: self.s.toggle(p, r, label, on))

    def rule(self):
        if self.s.section_top:
            self.space(self.s.section_top // 2)
        return self.add(8, lambda p, r: self.s.rule(p, r), gap=self.s.gap + self.s.section_top // 2)

    def height(self):
        body = sum(h + g for h, _f, g in self.ops) - (self.ops[-1][2] if self.ops else 0)
        return self.s.pad + body + self.s.pad

    def paint(self, p, x, y):
        s = self.s
        r = QRectF(x, y, self.w, self.height())
        chrome(p, r, s.pal, s.radius, shadow=s.key != "C", hairline=s.key == "C")
        cy = y + s.pad
        for h, fn, gap in self.ops:
            if h:
                fn(p, QRectF(x + s.pad, cy, self.w - 2 * s.pad, h))
            cy += h + gap
        return r


# -- panels ---------------------------------------------------------------------------------

def _brush_tiles(p, r, s):
    P = s.pal
    keys = list(__import__("crit_overlay.brushes", fromlist=["PRESETS"]).PRESETS)[:4]
    w = (r.width() - 6) / 4
    for i, key in enumerate(keys):
        t = QRectF(r.left() + i * (w + 2), r.top(), w, r.height())
        on = i == 0
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(P.active))
            p.drawRoundedRect(t, 5, 5)
        elif s.key == "B":
            p.setPen(QPen(QColor(P.border_strong), 1, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(t.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
        pm = brush_preview.preview(key, P.active_ink if on else P.ink, int(w - 8), int(r.height() - 10), 2.0)
        p.drawPixmap(QRectF(t.left() + 4, t.top() + 5, w - 8, r.height() - 10), pm, QRectF(pm.rect()))


def _curve(p, r, gamma, color, faint, dots=True, lw=1.6):
    P_ink = QColor(color)
    if dots:
        n = 10
        cell = r.width() / n
        p.setPen(Qt.PenStyle.NoPen)
        for gx in range(n):
            for gy in range(n):
                p.setBrush(QColor(faint))
                p.drawEllipse(QPointF(r.left() + (gx + 0.5) * cell, r.top() + (gy + 0.5) * cell), 0.7, 0.7)
        p.setBrush(P_ink)
        for gx in range(n):
            t = (gx + 0.5) / n
            gy = n - 1 - min(n - 1, int(t ** gamma * n))
            p.drawEllipse(QPointF(r.left() + (gx + 0.5) * cell, r.top() + (gy + 0.5) * cell), 1.9, 1.9)
    else:
        path = QPainterPath()
        for i in range(41):
            t = i / 40
            pt = QPointF(r.left() + t * r.width(), r.bottom() - (t ** gamma) * r.height())
            path.moveTo(pt) if i == 0 else path.lineTo(pt)
        p.setPen(QPen(P_ink, lw))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)


def brush_panel(s, w):
    P = s.pal
    pn = Panel(s, w, "Brushes", "001.1", "brush")
    pn.add(46, lambda p, r: _brush_tiles(p, r, s))
    pn.slider("Size", 0.42, {"A": "12px", "D": "12.0 px"}.get(s.key, "012.0"))
    pn.slider("Opacity", 0.8, "80%" if s.key == "D" else "080%")
    pn.caption("Pressure response")
    if s.key == "D":
        pn.add(66, lambda p, r: ins.paint_curves(p, P, QRectF(r.left(), r.top(), r.width() + 6, r.height()),
                                                 "normal"))
    elif s.key == "A":
        def row(p, r):
            s.seg(p, QRectF(r.left(), r.top(), 150, 24), ("Soft", "Normal", "Firm"), "Normal")
            box = QRectF(r.right() - 34, r.top(), 34, 24)
            p.setPen(QPen(QColor(P.border), 1))
            p.drawRect(box)
            _curve(p, box.adjusted(3, 3, -3, -3), 1.0, P.ink, P.border, dots=False, lw=1.3)
        pn.add(24, row)
    elif s.key == "B":
        def plots(p, r):
            for i, (name, g) in enumerate((("Soft", 0.55), ("Normal", 1.0), ("Firm", 1.8))):
                b = QRectF(r.left() + i * (r.height() + 22), r.top(), r.height() - 12, r.height() - 12)
                _curve(p, b, g, P.active if name == "Normal" else P.ink, P.border)
                text(p, b.left(), r.bottom(), name.upper(), mono(8, QFont.Weight.Medium, 0.8),
                     P.ink if name == "Normal" else P.ink_subtle)
        pn.add(64, plots)
    else:
        def plot(p, r):
            box = QRectF(r.left() + 16, r.top(), r.width() - 70, r.height() - 14)
            p.setPen(QPen(QColor(P.border), 1))
            for i in range(1, 4):
                p.drawLine(QPointF(box.left() + box.width() * i / 4, box.top()),
                           QPointF(box.left() + box.width() * i / 4, box.bottom()))
            p.setPen(QPen(QColor(P.ink_muted), 1))
            p.drawLine(box.bottomLeft(), box.bottomRight())
            p.drawLine(box.bottomLeft(), box.topLeft())
            for g, c in ((0.55, P.ink_subtle), (1.8, P.ink_subtle), (1.0, P.ink)):
                _curve(p, box, g, c, P.border, dots=False, lw=1.0 if c == P.ink_subtle else 2.0)
            text(p, box.left(), r.bottom(), "PEN", mono(8), P.ink_subtle)
            text(p, box.right() + 8, box.top() + 8, "NORMAL", mono(9, QFont.Weight.DemiBold), P.ink)
            text(p, box.right() + 8, box.top() + 22, "y = x^1.0", mono(9), P.ink_muted)
            text(p, box.right() + 8, box.top() + 36, "SOFT  FIRM", mono(8), P.ink_subtle)
        pn.add(78, plot)
    return pn


def color_panel(s, w):
    P = s.pal
    pn = Panel(s, w, "Color", "001.5", "swatch")

    def head(p, r):
        sw = QRectF(r.left(), r.top(), 40, 40)
        p.setPen(QPen(QColor(P.border_strong), 1))
        p.setBrush(QColor(MARK))
        p.drawRoundedRect(sw, 7 if s.key != "B" else 20, 7 if s.key != "B" else 20)
        text(p, r.left() + 52, r.top() + 15, MARK.upper(), mono(13, QFont.Weight.Medium), P.ink)
        plain = s.key in ("A", "D")
        text(p, r.left() + 52, r.top() + 33, "Amber 400" if plain else "AMBER 400",
             sans(11) if plain else s.caps_font(), P.ink_muted)
    pn.add(40, head, gap=8)

    def sv(p, r):
        g = QLinearGradient(r.topLeft(), r.topRight())
        g.setColorAt(0, QColor("#ffffff"))
        g.setColorAt(1, QColor.fromHsvF(QColor(MARK).hsvHueF(), 1, 1))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, 4, 4)
        g2 = QLinearGradient(r.topLeft(), r.bottomLeft())
        g2.setColorAt(0, QColor(0, 0, 0, 0))
        g2.setColorAt(1, QColor(0, 0, 0, 255))
        p.setBrush(g2)
        p.drawRoundedRect(r, 4, 4)
    pn.add(64, sv)
    pn.caption("Palette")

    def swatches(p, r):
        cols = [f.signature_color for f, _t in palettes.SIGNATURES] + [c for _n, c in palettes.BASICS]
        n = 6
        cw = r.width() / n
        for i, c in enumerate(cols):
            cx = (r.left() + 9 + (i % n) * (r.width() - 18) / (n - 1)) if s.key == "D" else \
                r.left() + (i % n) * cw + cw / 2
            cy = r.top() + (i // n) * (22 if s.key != "C" else 30) + 10
            p.setPen(QPen(QColor(P.border_strong), 1))
            p.setBrush(QColor(c))
            if s.key == "B":
                p.drawEllipse(QPointF(cx, cy), 8, 8)
            else:
                p.drawRoundedRect(QRectF(cx - 9, cy - 9, 18, 18), 4, 4)
            if s.key == "C" and i < 10:
                f, t = palettes.SIGNATURES[i]
                text(p, cx - 15, cy + 18, f"{f.name[:2]}{t}", mono(7), P.ink_subtle, Qt.AlignmentFlag.AlignCenter,
                     30)
            if c == MARK:
                p.setPen(QPen(QColor(P.ink), 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(cx, cy), 12, 12) if s.key == "B" else p.drawRoundedRect(
                    QRectF(cx - 12, cy - 12, 24, 24), 5, 5)
    pn.add(44 if s.key != "C" else 60, swatches)
    return pn


def margin_panel_d(s, w, sides=(120, 90, 120, 90), linked=False):
    """D's margin panel: the diagram carries the widths (each inside its
    own band, so nothing overhangs the panel), a Width row with the link
    state, the presets, then color and opacity on the shared label column."""
    P = s.pal
    pn = Panel(s, w, "Margin", "002.1", "margin")
    band_ink = palettes.get("graphite", 700)   # on the margin color (paper), whatever the theme

    def diagram(p, r):
        k = 0.2
        img = QRectF(r.center().x() - 48, r.center().y() - 28, 96, 56)
        t, rt, b, lt = (v * k for v in sides)
        outer = img.adjusted(-lt, -t, rt, b)
        p.setPen(QPen(QColor(P.ink), 1))
        p.setBrush(QColor(palettes.get("paper", 50)))
        p.drawRect(outer)
        mg.halftone(p, img, 24, "#1F1E1C")   # the artwork: not theme ink
        p.setPen(QPen(QColor(P.border_strong), 1, Qt.PenStyle.DotLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(img)
        f = mono(9, QFont.Weight.DemiBold, 0.2)
        for label, box in ((str(sides[0]), QRectF(img.left(), outer.top(), img.width(), t)),
                           (str(sides[2]), QRectF(img.left(), img.bottom(), img.width(), b)),
                           (str(sides[3]), QRectF(outer.left(), img.top(), lt, img.height())),
                           (str(sides[1]), QRectF(img.right(), img.top(), rt, img.height()))):
            p.setFont(f)
            p.setPen(QColor(band_ink))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
        # edge handles: the edges are what you drag
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.ink))
        for c, horiz in ((QPointF(outer.center().x(), outer.top()), True),
                         (QPointF(outer.center().x(), outer.bottom()), True),
                         (QPointF(outer.left(), outer.center().y()), False),
                         (QPointF(outer.right(), outer.center().y()), False)):
            p.drawRoundedRect(QRectF(c.x() - (8 if horiz else 1.5), c.y() - (1.5 if horiz else 8),
                                     16 if horiz else 3, 3 if horiz else 16), 1.5, 1.5)
    pn.add(120, diagram)

    def width_row(p, r):
        def chip(rr):
            label = "Linked" if linked else "Each side"
            f = sans(11)
            cw = advance(label, f) + 34
            box = QRectF(rr.right() - cw, rr.top(), cw, rr.height())
            p.setPen(QPen(QColor(P.border_strong), 1))
            p.setBrush(QColor(P.surface_inset) if linked else Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
            icons.build_icon("link" if linked else "unlink", P.ink, size=14, weight="bold").paint(
                p, QRectF(box.left() + 8, box.center().y() - 7, 14, 14).toRect())
            text(p, box.left() + 26, box.center().y() + 4, label, f, P.ink)
        s.labelled(p, r, "Width", chip)
    pn.add(s.control_h, width_row)
    pn.seg(("Off", "S", "M", "L", "Custom"), "Custom")
    pn.rule()

    def color_row(p, r):
        def value(rr):
            sw = QRectF(rr.left(), rr.center().y() - 9, 30, 18)
            p.setPen(QPen(QColor(P.border_strong), 1))
            p.setBrush(QColor(palettes.get("paper", 50)))
            p.drawRoundedRect(sw, 4, 4)
            text(p, rr.left() + 40, rr.center().y() + 4, "Paper 50", sans(11), P.ink_muted)
            text(p, rr.right() - 70, rr.center().y() + 4, palettes.get("paper", 50), s.value_font(), P.ink_muted,
                 Qt.AlignmentFlag.AlignRight, 70)
        s.labelled(p, r, "Color", value)
    pn.add(s.control_h, color_row)
    pn.slider("Opacity", 1.0, "100%")
    return pn


def margin_panel(s, w):
    if s.key == "D":
        return margin_panel_d(s, w)
    P = s.pal
    pn = Panel(s, w, "Margin", "002.1", "margin")
    if s.key == "C":
        def diagram(p, r):
            img = QRectF(r.center().x() - 46, r.top() + 26, 92, 56)
            outer = img.adjusted(-24, -18, 24, 18)
            p.setPen(QPen(QColor(P.ink), 1))
            p.setBrush(QColor(palettes.get("paper", 50)))
            p.drawRect(outer)
            mg.halftone(p, img, 24, "#1F1E1C")   # the artwork, on paper: not theme ink
            p.setPen(QPen(QColor(P.ink_muted), 1))
            for a, b, lab in ((QPointF(outer.left(), outer.top() - 8), QPointF(img.left(), outer.top() - 8), "120"),
                              (QPointF(img.right(), outer.top() - 8), QPointF(outer.right(), outer.top() - 8), "120")):
                p.drawLine(a, b)
                p.drawLine(QPointF(a.x(), a.y() - 3), QPointF(a.x(), a.y() + 3))
                p.drawLine(QPointF(b.x(), b.y() - 3), QPointF(b.x(), b.y() + 3))
                text(p, (a.x() + b.x()) / 2 - 12, a.y() - 3, lab, mono(8), P.ink, Qt.AlignmentFlag.AlignCenter, 24)
            for lab, (x, y) in (("90", (outer.left() - 18, outer.center().y() + 3)),
                                ("90", (outer.right() + 4, outer.center().y() + 3))):
                text(p, x, y, lab, mono(8), P.ink)
            mg.leader(p, QPointF(outer.right() - 4, outer.bottom() - 4), QPointF(outer.right() + 8, r.bottom() - 6),
                      QPointF(outer.right() + 14, r.bottom() - 6), "UNLINKED", P)
        pn.add(116, diagram)
        pn.caption("Drag an edge to size it")
        pn.seg(("Off", "S", "M", "L", "Custom"), "Custom")
    else:
        pn.seg(("Off", "S", "M", "L", "Custom") if s.key == "B" else ("Off", "60", "120", "200", "Custom"),
               "M" if s.key == "B" else "120")
        pn.slider("All sides", 0.3, "120px" if s.key == "A" else "120")
        pn.toggle("Linked", True)
    pn.rule()

    def appearance(p, r):
        sw = QRectF(r.left(), r.top() + 2, 30, 18)
        p.setPen(QPen(QColor(P.border_strong), 1))
        p.setBrush(QColor(palettes.get("paper", 50)))
        p.drawRoundedRect(sw, 4, 4)
        s.slider(p, QRectF(r.left() + 40, r.top(), r.width() - 40, r.height()), "Opacity", 1.0, "100%")
    pn.add(22, appearance)
    return pn


def guides_panel(s, w):
    P = s.pal
    pn = Panel(s, w, "Composition guides", "002.3", "guides")
    settings = guides_mod.GuideSettings()
    if s.key == "C":
        def big(p, r):
            box = QRectF(r.left(), r.top(), r.width(), r.height())
            mg.halftone(p, box, 48, P.ink_subtle)
            path = guides_mod.guide_path("spiral", box, settings)
            p.setPen(QPen(QColor(MARK), 1.4))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            text(p, box.left() + 4, box.bottom() - 4, "GOLDEN SPIRAL  ·  TURN 1", mono(8, QFont.Weight.DemiBold),
                 P.ink)
        pn.add(110, big)

    def thumbs(p, r):
        kinds = guides_mod.KINDS
        cw = (r.width() - 10) / 3
        for i, kind in enumerate(kinds):
            b = QRectF(r.left() + (i % 3) * (cw + 5), r.top() + (i // 3) * 54, cw, 34)
            on = kind == ("spiral" if s.key == "C" else "thirds")
            p.setPen(QPen(QColor(P.active if on else P.border_strong), 2 if on else 1))
            p.setBrush(QColor(P.surface_alt))
            p.drawRect(b)
            path = guides_mod.guide_path(kind, b.adjusted(3, 3, -3, -3), settings)
            if s.key in ("B", "D"):
                for sub in path.toSubpathPolygons():
                    sp = QPainterPath()
                    sp.addPolygon(sub)
                    mg.dotted_path(p, sp, 3.2, 0.8, P.ink)
            else:
                p.setPen(QPen(QColor(P.ink), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)
            plain = s.key in ("A", "D")
            lab = guides_mod.LABELS[kind] if s.key == "A" else SHORT_GUIDES[kind]
            f = sans(9) if plain else s.caps_font()
            text(p, b.left(), b.bottom() + 11, lab if plain else lab.upper(), f,
                 P.ink if on else P.ink_subtle)
    pn.add(104, thumbs)
    pn.rule()
    pn.slider("Opacity", 0.8, "80%")
    pn.toggle("Include in export", True)
    return pn


def view_panel(s, w):
    P = s.pal
    pn = Panel(s, w, "View mode", "002.4", "analysis")

    def modes(p, r):
        cw = (r.width() - 8) / 3
        for i, (mode, label) in enumerate((("original", "Original"), ("grayscale", "Grayscale"),
                                           ("values", "Value groups"))):
            b = QRectF(r.left() + i * (cw + 4), r.top(), cw, r.height() - 14)
            on = mode == "values"
            p.save()
            p.setClipRect(b)
            if mode == "original":
                p.drawImage(b, sample_image(200, 120))
            elif mode == "grayscale":
                p.fillRect(b, QColor(P.surface_alt))
                mg.halftone(p, b, 22, P.ink)
            else:
                p.fillRect(b, QColor(P.surface_alt))
                for k in range(4):
                    band = QRectF(b.left(), b.top() + k * b.height() / 4, b.width(), b.height() / 4)
                    p.fillRect(band, QColor.fromHsvF(0, 0, 0.85 - k * 0.22))
            p.restore()
            p.setPen(QPen(QColor(P.active if on else P.border_strong), 2 if on else 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(b)
            plain = s.key in ("A", "D")
            f = sans(9) if plain else s.caps_font()
            text(p, b.left(), r.bottom(), label if plain else label.upper(), f, P.ink if on else P.ink_subtle)
    pn.add(64, modes)
    if s.key == "C":
        def legend(p, r):
            text(p, r.left(), r.top() + 10, "GROUPS", s.caps_font(), P.ink_subtle)
            for k in range(5):
                b = QRectF(r.left() + 60 + k * 30, r.top(), 26, 14)
                p.fillRect(b, QColor.fromHsvF(0, 0, 0.92 - k * 0.2))
                p.setPen(QPen(QColor(P.border_strong), 1))
                p.drawRect(b)
                text(p, b.left(), b.bottom() + 10, f"0{k + 1}", mono(8), P.ink_subtle)
        pn.add(28, legend)
    pn.caption("Adjustments")
    pn.slider("Squint", 0.2, "06px" if s.key != "A" else "6px").slider("Exposure", 0.5, "+0.0")
    pn.slider("Contrast", 0.55, "+10")
    pn.toggle("Include in export", False)
    return pn


def callout_panel(s, w, mag=2.0):
    P = s.pal
    pn = Panel(s, w, "Detail callout", "001.4", "callout")

    def illustration(p, r):
        sr = 10
        br = sr * mag * {"C": 1.9, "D": 1.5}.get(s.key, 1.4)
        sx, sy = r.left() + (18 if s.key == "D" else 30), r.bottom() - 16
        bx = r.center().x() + 18 if s.key == "D" else r.right() - br - 52
        by = r.top() + br + 4
        p.setPen(QPen(QColor(P.ink_subtle), 1, Qt.PenStyle.DashLine))
        p.drawLine(QPointF(sx, sy - sr), QPointF(bx - br * 0.7, by + br * 0.7))
        p.drawLine(QPointF(sx + sr, sy), QPointF(bx + br * 0.2, by + br * 0.98))
        for cx, cy, rr in ((sx, sy, sr), (bx, by, br)):
            ring = QPainterPath()
            ring.addEllipse(QPointF(cx, cy), rr, rr)
            if s.key == "B":
                mg.dotted_path(p, ring, 4, 1.1, P.ink)
            else:
                p.setPen(QPen(QColor(MARK), 1.6))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(ring)
        p.save()
        clip = QPainterPath()
        clip.addEllipse(QPointF(bx, by), br - 3, br - 3)
        p.setClipPath(clip)
        mg.halftone(p, QRectF(bx - br, by - br, br * 2, br * 2), 16, P.ink)
        p.restore()
        if s.key in ("B", "C", "D"):
            mg.leader(p, QPointF(bx + br * 0.7, by - br * 0.7), QPointF(bx + br + 6, by - br - 2),
                      QPointF(bx + br + 12, by - br - 2), f"x{mag:.1f}", P)
    if s.key in ("A", "C", "D"):
        pn.add({"A": 58, "C": 92, "D": 72}[s.key], illustration)
    pn.seg(("Ellipse", "Rect"), "Ellipse")
    pn.slider("Zoom", (mag - 1) / 3, f"{mag:.1f}x")
    pn.toggle("Connector lines", True)
    return pn


def spotlight_panel(s, w, dim=0.6):
    P = s.pal
    pn = Panel(s, w, "Spotlight", "001.4", "spotlight")

    def illustration(p, r):
        c = QPointF(r.center().x(), r.center().y())
        p.save()
        clip = QPainterPath()
        clip.addRect(r)
        hole = QPainterPath()
        hole.addEllipse(c, r.height() * 0.32, r.height() * 0.32)
        p.setClipPath(clip.subtracted(hole))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.ink))
        step = 4.2
        rad = 0.35 + 1.5 * dim       # dot size is the dim strength
        y = r.top() + 2
        while y < r.bottom():
            x = r.left() + 2
            while x < r.right():
                p.drawEllipse(QPointF(x, y), rad, rad)
                x += step
            y += step
        p.restore()
        ring = QPainterPath()
        ring.addEllipse(c, r.height() * 0.32, r.height() * 0.32)
        p.setPen(QPen(QColor(MARK), 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(ring)
        if s.key in ("C", "D"):
            edge = QPointF(c.x() + r.height() * 0.23, c.y() - r.height() * 0.23)
            p.fillRect(QRectF(r.right() - 66, r.top(), 66, 16), QColor(P.surface))
            mg.leader(p, edge, QPointF(r.right() - 64, r.top() + 8), QPointF(r.right() - 58, r.top() + 8),
                      f"DIM {round(dim * 100)}%", P)
    if s.key in ("A", "C", "D"):
        pn.add({"A": 56, "C": 84, "D": 66}[s.key], illustration)
    pn.seg(("Ellipse", "Rect"), "Ellipse")
    pn.slider("Dim", dim, f"{round(dim * 100)}%")
    pn.toggle("Soft edge", True)
    pn.seg(("Single", "Multiple"), "Single")
    return pn


def marker_panel(s, w):
    P = s.pal
    pn = Panel(s, w, "Numbered marker", "001.4", "marker")

    def seq(p, r):
        for i in range(4):
            c = QPointF(r.left() + 14 + i * 34, r.center().y())
            nxt = i == 3
            if nxt:
                ring = QPainterPath()
                ring.addEllipse(c, 12, 12)
                mg.dotted_path(p, ring, 4.5, 1.0, P.ink_subtle)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(MARK))
                p.drawEllipse(c, 12, 12)
            text(p, c.x() - 12, c.y() + 4, str(i + 1), mono(11, QFont.Weight.Bold, 0),
                 P.ink_subtle if nxt else "#1F1E1C", Qt.AlignmentFlag.AlignCenter, 24)
        text(p, r.right() - 72, r.center().y() - 2, "NEXT", s.caps_font(), P.ink_subtle)
        text(p, r.right() - 72, r.center().y() + 14, "04", mono(18 if s.key == "C" else 14, QFont.Weight.Medium),
             P.ink)
    pn.add(36, seq)
    pn.seg(("Circle", "Square"), "Circle")
    pn.slider("Size", 0.3, "028")
    pn.seg(("Auto", "Light", "Dark"), "Auto")
    pn.toggle("Restart at 1  (Shift+N)", False)
    return pn


def capture_panel(s, w):
    P = s.pal
    pn = Panel(s, w, "Capture", "000.7", "capture")
    rows = (("Size", "1280 x 720 px"), ("Scale", "150%"), ("Zoom", "100%"), ("Margin", "120 px linked"),
            ("View", "Value groups 05"), ("Saved", "13 11 2026  14:02"))
    if s.key == "C":
        def card_(p, r):
            text(p, r.left(), r.top() + 26, "CAP / 0007", mono(20, QFont.Weight.Medium, 0.6), P.ink)
            thumb = QRectF(r.right() - 56, r.top(), 56, 36)
            mg.halftone(p, thumb, 20, P.ink)
        pn.add(44, card_)

    def table(p, r):
        for i, (k, v) in enumerate(rows):
            y = r.top() + 11 + i * 17
            plain = s.key in ("A", "D")
            kf = sans(11) if plain else mono(10)
            text(p, r.left(), y, k if plain else k.upper(), kf, P.ink_subtle)
            text(p, r.left() + 70, y, v if plain else v.upper(), mono(10), P.ink)
    pn.add(len(rows) * 17 + 2, table)
    if s.key in ("B", "C", "D"):
        pn.rule()
        pn.add(14, lambda p, r: mg.capsules(p, QRectF(r.left(), r.top(), r.width() - 70, r.height()), 7, P.ink))
        pn.add(10, lambda p, r: (text(p, r.left(), r.bottom(), "FINGERPRINT", mono(8), P.ink_subtle),
                                 text(p, r.right() - 70, r.bottom(), "11C4 · 0007", mono(8), P.ink,
                                      Qt.AlignmentFlag.AlignRight, 70)))
    return pn


PANELS = (brush_panel, color_panel, margin_panel, guides_panel, view_panel, callout_panel, spotlight_panel,
          marker_panel, capture_panel)


# -- toolbar and HUD ---------------------------------------------------------------------------

TOOLS = ("select", "brush", "eraser", "shapes", "text", "callout")
HISTORY = ("undo", "redo", "trash")
CAPTURE = ("capture", "monitor", "save")


def toolbar(s, p, x, y, w=860):
    P = s.pal
    h = 96
    r = QRectF(x, y, w, h)
    chrome(p, r, P, s.radius, shadow=s.key != "C", hairline=s.key == "C")
    s.handle(p, r.center().x(), r.top())
    top = QRectF(r.left() + 12, r.top() + 10, r.width() - 24, 40)
    cx = top.left()
    if s.key == "C":
        text(p, cx, top.top() + 26, "T / 01", mono(22, QFont.Weight.Medium, 0.6), P.ink)
        text(p, cx + 92, top.top() + 14, "CritOverlay", sans(12, QFont.Weight.DemiBold), P.ink)
        text(p, cx + 92, top.top() + 30, "BRUSH  ·  SYS / 001", mono(9), P.ink_subtle)
        cx += 210
    else:
        plain = s.key in ("A", "D")
        lw, lh = theme.logo_size(30 if plain else 26)
        logo = theme.logo_pixmap(30 if plain else 26, 3.0, color=P.ink)
        p.drawPixmap(QRectF(cx, top.top() + 5, lw, lh), logo, QRectF(logo.rect()))
        nf = sans(13, QFont.Weight.DemiBold) if plain else mono(12, QFont.Weight.DemiBold, 1.0)
        text(p, cx + lw + 8, top.top() + 17, "CritOverlay" if plain else "CRITOVERLAY", nf, P.ink)
        text(p, cx + lw + 8, top.top() + 32, "Visual Critique Toolkit" if plain else "SYS / 001  V2.0.0",
             sans(10) if plain else mono(9), P.ink_muted)
        if s.key == "D":
            text(p, cx + lw + 136, top.top() + 17, "v2.0.0", mono(9), P.ink_subtle)
            text(p, cx + lw + 136, top.top() + 32, "SYS/001", mono(9), P.ink_subtle)
            cx += 40
        cx += lw + 150
    s.vsep(p, cx, top.top() + 6, top.bottom() - 4)
    cx += 8

    def group(names, active=None):
        nonlocal cx
        for n in names:
            s.tool(p, QRectF(cx, top.top() + 2, 36, 36), n, n == active)
            cx += 38
        cx += 4
        s.vsep(p, cx, top.top() + 6, top.bottom() - 4)
        cx += 8

    group(TOOLS, "brush")
    group(HISTORY)
    if s.key in ("B", "D"):       # the undo history strip, right after undo/redo
        steps, at = 10, 7
        for i in range(steps):
            c = QPointF(cx + i * 7, top.center().y())
            p.setPen(Qt.PenStyle.NoPen)
            if i < at - 1:
                p.setBrush(QColor(P.ink))
                p.drawEllipse(c, 1.9, 1.9)
            elif i == at - 1:
                mg.glow(p, c, 5, P.active)
            else:
                p.setPen(QPen(QColor(P.ink_subtle), 0.9))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(c, 1.7, 1.7)
        text(p, cx, top.center().y() + 15, "07/10" if s.key == "B" else "7 / 10", mono(8), P.ink_subtle)
        cx += steps * 7 + 6
        s.vsep(p, cx, top.top() + 6, top.bottom() - 4)
        cx += 8
    group(CAPTURE)
    s.tool(p, QRectF(r.right() - 48, top.top() + 2, 36, 36), "more")
    # rule and properties row
    ry = r.top() + 56
    s.rule(p, QRectF(r.left() + 12, ry - 4, r.width() - 24, 8))
    row = QRectF(r.left() + 12, ry + 8, r.width() - 24, 26)
    pm = brush_preview.preview("studio_pen", P.ink, 44, 18, 2.0, size=3.0)
    chip = QRectF(row.left(), row.top(), 76, 26)
    p.setPen(QPen(QColor(P.border) if s.key != "B" else QColor(P.border_strong), 1,
                  Qt.PenStyle.DotLine if s.key == "B" else Qt.PenStyle.SolidLine))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(chip.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
    p.drawPixmap(QRectF(chip.left() + 6, chip.top() + 4, 44, 18), pm, QRectF(pm.rect()))
    mg.draw_matrix(p, QRectF(chip.right() - 18, chip.top() + 9, 8, 8), ["#####", ".###.", "..#.."], P.ink_muted) \
        if s.key == "B" else (p.setPen(QPen(QColor(P.ink_muted), 1.2)),
                              p.drawLine(QPointF(chip.right() - 17, chip.top() + 11),
                                         QPointF(chip.right() - 13, chip.top() + 15)),
                              p.drawLine(QPointF(chip.right() - 13, chip.top() + 15),
                                         QPointF(chip.right() - 9, chip.top() + 11)))
    sx = chip.right() + 14
    if s.key == "C":
        # the brush as a dimensioned specimen: diameter line and opacity halftone
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.ink))
        p.drawEllipse(QPointF(sx + 13, row.center().y()), 6, 6)
        p.setPen(QPen(QColor(P.ink_muted), 1))
        p.drawLine(QPointF(sx + 7, row.bottom()), QPointF(sx + 19, row.bottom()))
        text(p, sx + 26, row.center().y() + 4, "Ø 12.0 PX", mono(10), P.ink)
        s.slider(p, QRectF(sx + 100, row.top(), 200, 26), "Size", 0.42, "")
        s.slider(p, QRectF(sx + 330, row.top(), 230, 26), "Opacity", 0.8, "080%")
    else:
        s.slider(p, QRectF(sx, row.top(), 230, 26), "Size", 0.42, {"A": "12px", "D": "12.0 px"}.get(s.key, "012.0"))
        s.slider(p, QRectF(sx + 250, row.top(), 240, 26), "Opacity", 1.0, "100%")
    sw = QRectF(row.right() - 54, row.top(), 54, 26)
    p.setPen(QPen(QColor(P.border), 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(sw.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(MARK))
    if s.key == "B":
        p.drawEllipse(QPointF(sw.left() + 17, sw.center().y()), 7, 7)
    else:
        p.drawRoundedRect(QRectF(sw.left() + 9, sw.top() + 6, 16, 14), 3, 3)
    return r


def hud(s, p, x, y, w=860):
    P = s.pal
    r = QRectF(x, y, w, 64)
    chrome(p, r, P, s.radius, shadow=s.key != "C", hairline=s.key == "C")
    head = QRectF(r.left() + 12, r.top() + 8, r.width() - 24, 16)
    mark = theme.logo_pixmap(13, 3.0, mark=True, color=P.ink)
    mw, mh = theme.logo_size(13, mark=True)
    p.drawPixmap(QRectF(head.left(), head.top() + 1, mw, mh), mark, QRectF(mark.rect()))
    title = "Canvas /  Controls" if s.key != "B" else "CANVAS / CONTROLS"   # D keeps A's title
    f = sans(12, QFont.Weight.DemiBold) if s.key != "B" else mono(10, QFont.Weight.DemiBold, 1.0)
    text(p, head.left() + mw + 8, head.top() + 12, title, f, P.ink)
    tw = advance(title, f)
    s.rule(p, QRectF(head.left() + mw + 18 + tw, head.top() + 4, head.width() - mw - tw - 90, 8))
    text(p, head.right() - 56, head.top() + 12, "SYS / 002", mono(9), P.ink_subtle)
    row = QRectF(r.left() + 12, r.top() + 30, r.width() - 24, 26)
    cx = row.left()

    def chip(label, icon, on, style="inset", w_=None):
        nonlocal cx
        f2 = sans(10, QFont.Weight.Medium, 0.4) if s.key in ("A", "D") else s.caps_font()
        w_ = w_ or advance(label, f2) + 54
        b = QRectF(cx, row.top(), w_, row.height())
        tile_on = on and style == "tile"
        p.setPen(QPen(QColor(P.border_strong if on else P.border), 1,
                      Qt.PenStyle.DotLine if s.key == "B" and not on else Qt.PenStyle.SolidLine))
        p.setBrush(QColor(P.surface_inset) if on and style == "inset" else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(b.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
        t = QRectF(b.left() + 4, b.top() + 3, 20, 20)
        if tile_on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(P.active))
            p.drawRoundedRect(t, 4, 4)
        s.icon(p, t.adjusted(2, 2, -2, -2), icon, P.active_ink if tile_on else (P.ink if on else P.ink_subtle))
        text(p, b.left() + 30, b.center().y() + 4, label, f2, P.ink)
        p.setPen(QPen(QColor(P.ink_muted), 1.1))
        p.drawLine(QPointF(b.right() - 14, b.center().y() - 2), QPointF(b.right() - 10, b.center().y() + 2))
        p.drawLine(QPointF(b.right() - 10, b.center().y() + 2), QPointF(b.right() - 6, b.center().y() - 2))
        cx += w_ + 6

    chip("MARGIN", "margin", True, "tile")
    sw = QRectF(cx, row.top(), 40, row.height())
    p.setPen(QPen(QColor(P.border), 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(sw.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
    p.setBrush(QColor(palettes.get("paper", 50)))
    p.setPen(QPen(QColor(P.border_strong), 1))
    p.drawRoundedRect(QRectF(sw.left() + 8, sw.top() + 6, 14, 14), 3, 3)
    cx += 46
    s.slider(p, QRectF(cx, row.top(), 170, row.height()), "Opacity", 1.0, "100%")
    cx += 180
    s.vsep(p, cx, row.top() + 3, row.bottom() - 3)
    cx += 8
    chip("BACKDROP", "backdrop", False)
    s.vsep(p, cx, row.top() + 3, row.bottom() - 3)
    cx += 8
    chip("GUIDES", "guides", True)
    chip("VIEW MODE", "analysis", False)
    if s.key != "A":
        s.status(p, QPointF(row.right() - 8, row.center().y()))
        text(p, row.right() - 64, row.center().y() + 4, "LIVE", mono(9), P.ink_muted)
    return r


# -- composed plates -------------------------------------------------------------------------

PANEL_W = 252
COLS = 4


def _sheet_layout(s):
    panels = [fn(s, PANEL_W) for fn in PANELS]
    cols = [0] * COLS
    spots = []
    for pn in panels:
        i = cols.index(min(cols))
        spots.append((pn, i * (PANEL_W + 16), cols[i]))
        cols[i] += pn.height() + 16
    return spots, max(cols)


def sheet_size(key):
    _spots, h = _sheet_layout(STYLES[key](theme.P))
    return COLS * (PANEL_W + 16) + 20, 20 + 100 + 14 + 70 + 22 + h + 10


def paint_sheet(key):
    def paint(p, r, pal):
        s = STYLES[key](pal)
        x, y = r.left() + 18, r.top() + 22
        toolbar(s, p, x, y)
        hud(s, p, x, y + 112)
        spots, _h = _sheet_layout(s)
        for pn, px, py in spots:
            pn.paint(p, x + px, y + 200 + py)
    paint.__qualname__ = f"applied_sheet_{key}"
    return paint


_ART = {}


def paint_context(key, panel):
    """The system in use: a capture with annotations, the toolbar docked
    above, the HUD below, one panel open."""
    def paint(p, r, pal):
        s = STYLES[key](pal)
        p.fillRect(r, QColor("#c4c4c4") if QColor(pal.surface).lightnessF() > 0.5 else QColor("#38383b"))
        art = QRectF(r.left() + 120, r.top() + 132, 700, 400)
        if "img" not in _ART:
            _ART["img"] = sample_image(1400, 800)
        margin = art.adjusted(-36, -36, 36, 36)
        p.fillRect(margin, QColor(palettes.get("paper", 50)))
        p.drawImage(art, _ART["img"])
        spot = QPointF(art.left() + 520, art.top() + 150)
        p.save()
        clip = QPainterPath()
        clip.addRect(art)
        hole = QPainterPath()
        hole.addEllipse(spot, 70, 54)
        p.setClipPath(clip.subtracted(hole))
        p.fillRect(art, QColor(0, 0, 0, 90))
        p.restore()
        # annotations: the drawing color, independent of the theme
        pen = QPen(QColor(MARK), 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath(QPointF(art.left() + 120, art.top() + 280))
        path.cubicTo(art.left() + 200, art.top() + 200, art.left() + 300, art.top() + 330, art.left() + 400,
                     art.top() + 250)
        p.drawPath(path)
        p.setPen(QPen(QColor(MARK), 2))
        p.drawEllipse(spot, 70, 54)
        for i, (mx, my) in enumerate(((art.left() + 90, art.top() + 80), (art.left() + 330, art.top() + 120))):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(MARK))
            p.drawEllipse(QPointF(mx, my), 13, 13)
            text(p, mx - 13, my + 4, str(i + 1), mono(12, QFont.Weight.Bold, 0), "#1F1E1C", Qt.AlignmentFlag.AlignCenter,
                 26)
        text(p, margin.left() + 8, margin.bottom() - 10, "Check the horizon line", sans(13), MARK)
        tb = toolbar(s, p, r.left() + 40, r.top() + 18, 860)   # the sheet's width: room for every group
        hud(s, p, r.left() + 40, margin.bottom() + 16, 860)
        pn = panel(s, PANEL_W)
        pn.paint(p, r.right() - PANEL_W - 24, tb.bottom() + 24)
    paint.__qualname__ = f"applied_context_{key}_{panel.__name__}"
    return paint


# -- live, experimental controls (act on the sandbox) -----------------------------------------------

class DotMeter(QWidget):
    """A dot meter you drag, click or scroll: the value as a count of lit
    dots, a mono readout beside it (direction B)."""

    def __init__(self, parent, label, get, set_, lo, hi, n=20, fmt="{:03.0f}"):
        super().__init__(parent)
        self.label, self.get, self.set_, self.lo, self.hi, self.n, self.fmt = label, get, set_, lo, hi, n, fmt
        self.setFixedSize(320, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _rail(self):
        return 84, self.width() - 52

    def _set_from(self, x):
        left, right = self._rail()
        t = max(0.0, min(1.0, (x - left) / (right - left)))
        self.set_(self.lo + t * (self.hi - self.lo))
        self.update()

    def mousePressEvent(self, e):
        self._set_from(e.position().x())

    def mouseMoveEvent(self, e):
        if e.buttons():
            self._set_from(e.position().x())

    def wheelEvent(self, e):
        step = (self.hi - self.lo) / self.n
        self.set_(max(self.lo, min(self.hi, self.get() + (step if e.angleDelta().y() > 0 else -step))))
        self.update()

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        text(p, 0, 17, self.label.upper(), mono(9, QFont.Weight.Medium, 0.9), P.ink)
        left, right = self._rail()
        v = self.get()
        lit = round((v - self.lo) / (self.hi - self.lo) * self.n)
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(self.n):
            c = QPointF(left + (i + 0.5) * (right - left) / self.n, 13)
            if i < lit:
                p.setBrush(QColor(P.active if i == lit - 1 else P.ink))
                p.drawEllipse(c, 2.6, 2.6)
            else:
                p.setBrush(QColor(P.border_strong))
                p.drawEllipse(c, 1.3, 1.3)
        text(p, right + 8, 17, self.fmt.format(v), mono(11), P.ink)
        p.end()


class PressurePicker(QWidget):
    """Pressure response as three dot plots; click one to use it."""

    CURVES = (("soft", 0.55), ("normal", 1.0), ("firm", 1.8))

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self.o = overlay
        self.setFixedSize(300, 96)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        i = int(e.position().x() // 100)
        if 0 <= i < 3:
            self.o._set_pressure_curve(self.CURVES[i][0])
            self.update()

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for i, (name, g) in enumerate(self.CURVES):
            on = self.o.pressure_curve == name
            b = QRectF(i * 100 + 8, 4, 70, 70)
            _curve(p, b, g, P.active if on else P.ink, P.border)
            text(p, b.left(), 90, name.upper(), mono(9, QFont.Weight.DemiBold if on else QFont.Weight.Medium, 0.8),
                 P.ink if on else P.ink_subtle)
        p.end()


class HistoryStrip(QWidget):
    """The undo history as dots: done steps filled, the current one
    glowing, undone ones hollow. Click a dot to undo or redo to it."""

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self.o = overlay
        self.setFixedSize(320, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _counts(self):
        h = self.o.history
        return len(h.undo_stack), len(h.redo_stack)

    def mousePressEvent(self, e):
        done, undone = self._counts()
        i = int((e.position().x() - 6) // 12)
        target = i + 1
        while self._counts()[0] > target and self.o.history.undo_stack:
            self.o.undo()
        while self._counts()[0] < target and self.o.history.redo_stack:
            self.o.redo()
        self.update()

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        done, undone = self._counts()
        total = max(1, done + undone)
        for i in range(min(total, 18)):
            c = QPointF(12 + i * 12, 12)
            if i < done - 1:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(P.ink))
                p.drawEllipse(c, 2.8, 2.8)
            elif i == done - 1:
                mg.glow(p, c, 6.5, P.active)
            else:
                p.setPen(QPen(QColor(P.ink_subtle), 1))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(c, 2.5, 2.5)
        text(p, 236, 16, f"STEP {done:02d} / {total:02d}", mono(9), P.ink)
        p.end()


class GuidePicker(QWidget):
    """Guide thumbnails you click: one guide at a time (direction A)."""

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self.o = overlay
        self.setFixedSize(6 * 74, 62)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        i = int(e.position().x() // 74)
        if 0 <= i < len(guides_mod.KINDS):
            kind = guides_mod.KINDS[i]
            self.o.set_guide(kind, kind not in self.o.guides.kinds)
            self.update()

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for i, kind in enumerate(guides_mod.KINDS):
            on = kind in self.o.guides.kinds
            b = QRectF(i * 74 + 1, 1, 66, 40)
            p.setPen(QPen(QColor(P.active if on else P.border_strong), 2 if on else 1))
            p.setBrush(QColor(P.surface_alt))
            p.drawRoundedRect(b, 3, 3)
            p.setPen(QPen(QColor(P.ink), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(guides_mod.guide_path(kind, b.adjusted(4, 4, -4, -4), self.o.guides))
            text(p, b.left(), 56, guides_mod.LABELS[kind], sans(9), P.ink if on else P.ink_subtle)
        p.end()


class SpatialMargin(QWidget):
    """Margin set by dragging the edges of a diagram (direction C). Linked:
    any edge sets all four; click the middle to link or unlink."""

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self.o = overlay
        self.setFixedSize(300, 190)
        self._drag = None

    def _img(self):
        return QRectF(100, 70, 100, 56)

    def _scale(self):
        return 0.22   # diagram px per document px

    def _outer(self):
        m = [v * self._scale() for v in self.o.margins]
        return self._img().adjusted(-m[3], -m[0], m[1], m[2])

    def _side_at(self, pos):
        o, img = self._outer(), self._img()
        if img.contains(pos):
            return "link"
        if not o.adjusted(-8, -8, 8, 8).contains(pos):
            return None
        d = {"top": abs(pos.y() - o.top()), "bottom": abs(pos.y() - o.bottom()),
             "left": abs(pos.x() - o.left()), "right": abs(pos.x() - o.right())}
        return min(d, key=d.get)

    def mousePressEvent(self, e):
        side = self._side_at(e.position())
        if side == "link":
            self.o.set_margin_linked(not self.o.margin_linked)
        elif side:
            self._drag = side
            if not self.o.margin_enabled:
                self.o.set_margin_enabled(True)
        self.update()

    def mouseMoveEvent(self, e):
        if not self._drag:
            self.setCursor(Qt.CursorShape.SizeAllCursor if self._side_at(e.position()) else Qt.CursorShape.ArrowCursor)
            return
        img, pos = self._img(), e.position()
        d = {"top": img.top() - pos.y(), "bottom": pos.y() - img.bottom(), "left": img.left() - pos.x(),
             "right": pos.x() - img.right()}[self._drag]
        self.o.set_margin_side(self._drag, max(0, d / self._scale()))
        self.update()

    def mouseReleaseEvent(self, e):
        self._drag = None

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        img, outer = self._img(), self._outer()
        on = self.o.margin_enabled
        p.setPen(QPen(QColor(P.ink if on else P.ink_subtle), 1, Qt.PenStyle.SolidLine if on else Qt.PenStyle.DashLine))
        p.setBrush(QColor(self.o.margin_color) if on else Qt.BrushStyle.NoBrush)
        p.drawRect(outer)
        mg.halftone(p, img, 26, "#1F1E1C")
        p.setPen(QPen(QColor(P.border_strong), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(img)
        icons.build_icon("link" if self.o.margin_linked else "unlink", P.ink, size=16, weight="bold").paint(
            p, QRectF(img.center().x() - 8, img.center().y() - 8, 16, 16).toRect())
        m = self.o.margins
        for side, v, (x, y) in (("top", m[0], (img.center().x() - 20, outer.top() - 6)),
                                ("bottom", m[2], (img.center().x() - 20, outer.bottom() + 14)),
                                ("left", m[3], (outer.left() - 44, img.center().y() + 4)),
                                ("right", m[1], (outer.right() + 6, img.center().y() + 4))):
            text(p, x, y, f"{v:03d}", mono(10, QFont.Weight.DemiBold), P.ink)
        text(p, 0, self.height() - 4, ("LINKED" if self.o.margin_linked else "EACH SIDE") +
             ("" if on else "  ·  OFF"), mono(9), P.ink_subtle)
        p.end()


def paint_toolbar_only(key):
    def paint(p, r, pal):
        s = STYLES[key](pal)
        toolbar(s, p, r.left() + 14, r.top() + 18, r.width() - 28)
        hud(s, p, r.left() + 14, r.top() + 128, r.width() - 28)
    paint.__qualname__ = f"applied_bars_{key}"
    return paint


def converged(page):
    """D / Technical Instrument: sheet, in context, icons at real size, the
    production interface beside it, and its controls working."""
    o = page.o
    frame, v = card(page, "D  Technical Instrument  (converged)")
    lab = QLabel(
        "A's structure, B's language, C's diagrams. The compact toolbar and HUD keep their footprint and grouping. "
        "Instruments (the tools and canvas settings) are a refined 11 x 11 dot-matrix family; universal commands "
        "keep Phosphor. Inter for the interface, IBM Plex Mono for every number, identifier and spec. Sliders become "
        "dot tracks that still scrub and take typed values. Pressure is chosen by its curve, undo history is a "
        "strip, and the margin, callout, spotlight and marker panels are led by compact diagrams drawn from their "
        "settings.", frame)
    lab.setObjectName("LabBlurb")
    lab.setWordWrap(True)
    lab.setMaximumWidth(1060)
    v.addWidget(lab)
    w, h = sheet_size("D")
    v.addWidget(Plate(frame, paint_sheet("D"), None, w, h))
    cap = QLabel("IN CONTEXT  ·  DETAIL CALLOUT, THEN MARGIN", frame)
    cap.setObjectName("MenuHeading")
    v.addWidget(cap)
    v.addWidget(Plate(frame, paint_context("D", callout_panel), None, 1140, 720))
    v.addWidget(Plate(frame, paint_context("D", margin_panel), None, 1140, 720))
    page.body.addWidget(frame)

    frame, v = card(page, "D  against production")
    lab = QLabel("The production toolbar and Canvas HUD (live, the real widgets) above D's: same footprint and "
                 "grouping, a new voice.", frame)
    lab.setObjectName("LabBlurb")
    v.addWidget(lab)
    slot = QWidget(frame)
    QVBoxLayout(slot).setContentsMargins(0, 0, 0, 0)
    page.applied_slots.append(slot)
    v.addWidget(slot)
    v.addWidget(Plate(frame, paint_toolbar_only("D"), None, 900, 214))
    page.body.addWidget(frame)

    frame, v = card(page, "D  icon refinement at actual size")
    lab = QLabel("One 11 x 11 family for the whole toolbar and HUD. The brush was chosen from five candidates drawn "
                 "and judged at 22 px; eraser and shapes are redrawn; select, undo, redo, delete, save, monitor and "
                 "more join the family. 1x renders use full cells (crisp pixels), 2x and up separate the dots.",
                 frame)
    lab.setObjectName("LabBlurb")
    lab.setWordWrap(True)
    lab.setMaximumWidth(1060)
    v.addWidget(lab)
    v.addWidget(Plate(frame, ins.study_refinement, None, 920, 448))
    row = QWidget(frame)
    hl = QHBoxLayout(row)
    hl.setContentsMargins(0, 0, 0, 0)
    hl.setSpacing(2)
    cap = QLabel("REAL TOOL BUTTONS", row)
    cap.setObjectName("MenuHeading")
    cap.setFixedWidth(150)
    hl.addWidget(cap)
    for name in ("select", "brush", "eraser", "shapes", "text", "callout", "spotlight", "marker", "undo", "redo",
                 "trash", "capture", "monitor", "save"):
        b = QToolButton(row)
        b.setIcon(ins.matrix_icon(name))
        b.setIconSize(QSize(22, 22))
        b.setFixedSize(theme.M.tool_button, theme.M.tool_button)
        b.setCheckable(True)
        b.setChecked(name == "brush")
        b.setAutoRaise(True)
        hl.addWidget(b)
    hl.addStretch(1)
    v.addWidget(row)
    page.body.addWidget(frame)

    frame, v = card(page, "D  live controls (on the sandbox)")
    host = QWidget(frame)
    flow = FlowLayout(host, 22)

    def add(caption_, wdg):
        box = QWidget(host)
        bv = QVBoxLayout(box)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(4)
        c = QLabel(caption_, box)
        c.setObjectName("MenuHeading")
        bv.addWidget(c)
        wdg.setParent(box)
        bv.addWidget(wdg)
        flow.addWidget(box)
        page.live_widgets.append(wdg)

    def num(text_, lo, hi):
        try:
            return float(text_.lower().replace("px", "").replace("%", "").replace("x", "").strip())
        except ValueError:
            return None
    add("SIZE: DRAG, SHIFT FOR FINE, SCROLL, DOUBLE-CLICK THE VALUE TO TYPE",
        ins.DotTrack(None, "Size", lambda: o.brush_size, o._set_size, 0.5, 60, lambda val: f"{val:.1f} px",
                     lambda t: num(t, 0.5, 60), 0.5))
    add("OPACITY", ins.DotTrack(None, "Opacity", lambda: o.opacity * 100, o._set_opacity, 5, 100,
                                lambda val: f"{val:.0f}%", lambda t: num(t, 5, 100), 5))
    add("PRESSURE RESPONSE: CLICK A CURVE", ins.CurvePicker(None, o))
    add("HISTORY: CLICK A STEP", HistoryStrip(None, o))
    add("MARGIN: DRAG AN EDGE, CLICK THE IMAGE TO LINK", SpatialMargin(None, o))
    add("GUIDES", GuidePicker(None, o))
    add("CALLOUT ZOOM (STEPPED)", DotMeter(None, "Zoom", lambda: o.callout_mag,
                                          lambda val: setattr(o, "callout_mag", round(val * 2) / 2), 1.0, 4.0, n=7,
                                          fmt="{:.1f}x"))
    v.addWidget(host)
    page.body.addWidget(frame)


def live_controls(page, key):
    """The interactive controls a direction is evaluated on."""
    o = page.o
    frame, v = card(page, f"{key}  live controls (on the sandbox)")
    host = QWidget(frame)
    flow = FlowLayout(host, 18)
    widgets = []

    def add(caption_, w):
        box = QWidget(host)
        bv = QVBoxLayout(box)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(4)
        lab = QLabel(caption_, box)
        lab.setObjectName("MenuHeading")
        bv.addWidget(lab)
        w.setParent(box)
        bv.addWidget(w)
        flow.addWidget(box)
        widgets.append(w)

    if key == "A":
        add("GUIDES: CLICK A THUMBNAIL", GuidePicker(None, o))
        note = QLabel("A keeps the production toolbar and HUD: see D against production, above.", host)
        note.setObjectName("LabBlurb")
        flow.addWidget(note)
    elif key == "B":
        add("OPACITY: DRAG, CLICK OR SCROLL", DotMeter(None, "Opacity", lambda: o.opacity * 100,
                                                         lambda val: o._set_opacity(val), 5, 100))
        add("SIZE", DotMeter(None, "Size", lambda: o.brush_size, lambda val: o._set_size(val), 0.5, 60,
                             fmt="{:05.1f}"))
        add("PRESSURE RESPONSE: CLICK A PLOT", PressurePicker(None, o))
        strip = HistoryStrip(None, o)
        add("HISTORY: CLICK A STEP", strip)
        b = QToolButton(host)
        b.setObjectName("Seg")
        b.setText("Add a step")
        b.setToolTip("Commit a sample stroke to the sandbox's history")

        def add_step():
            st = Stroke(o.color, 4, 1.0, shape="line")
            n = len(o.history)
            st.points = [(QPointF(40 + n * 6, 40), 1.0), (QPointF(120 + n * 6, 80), 1.0)]
            o.history.commit(st)
            o._refresh_history_buttons()
        b.clicked.connect(add_step)
        flow.addWidget(b)
    else:
        add("MARGIN: DRAG AN EDGE, CLICK THE IMAGE TO LINK", SpatialMargin(None, o))
        add("CALLOUT ZOOM", DotMeter(None, "Zoom", lambda: o.callout_mag, lambda val: setattr(o, "callout_mag", val),
                                     1.0, 4.0, n=12, fmt="x{:.1f}"))
        add("SPOTLIGHT DIM", DotMeter(None, "Dim", lambda: o.spot_dim * 100,
                                      lambda val: setattr(o, "spot_dim", val / 100), 10, 90, n=16, fmt="{:.0f}%"))
    v.addWidget(host)
    page.live_widgets.extend(widgets)
    return frame


DIRECTIONS = (
    ("A", "A  Refined Instrument",
     "Today's interface, tightened rather than replaced. Phosphor stays the icon family. IBM Plex Mono carries every "
     "number and identifier, so readouts no longer jitter as values change. Guides become thumbnails. The critique "
     "panels gain a small diagram of what the tool does. The drag tab becomes a capsule row, and live states get a "
     "soft status glow. Density is unchanged.", guides_panel),
    ("B", "B  Micrographic System",
     "One handcrafted 9 x 9 dot-matrix family for every tool and HUD control. Sliders become dot meters (the value is a "
     "count you can read), pressure response is a choice of dot plots, and an undo history strip sits beside undo and "
     "redo. Dot rules, graduated handles and capsule IDs carry the identity, labels are mono caps, and the accent only "
     "marks what is on.", brush_panel),
    ("C", "C  Technical Specimen",
     "Panels that explain the tool. Each critique and canvas panel is led by a diagram drawn from its settings: the "
     "callout's magnified halftone at its zoom, spotlight stipple whose dot size is the dim strength, a dimensioned "
     "margin you drag. Large mono identifiers number the panels, a spec-sheet capture card carries a capsule "
     "fingerprint, and hairline chrome replaces shadows.", margin_panel),
)


def build(page):
    page.live_widgets = []
    page.applied_slots = []
    intro, v = card(page, "How to read this page")
    note = QLabel("Three complete design directions for the same product. Each shows the full toolbar, the Canvas "
                  "HUD and every contextual panel on one sheet, the system in context over a capture, and the "
                  "controls whose behavior matters, working on the sandbox. Sheets follow the palette in use "
                  "(Palette studies, overrides, Light and Dark); annotation colors stay Amber 400.", intro)
    note.setObjectName("LabBlurb")
    note.setWordWrap(True)
    v.addWidget(note)
    page.body.addWidget(intro)
    converged(page)
    for key, title, blurb, ctx_panel in DIRECTIONS:
        frame, v = card(page, title)
        lab = QLabel(blurb, frame)
        lab.setObjectName("LabBlurb")
        lab.setWordWrap(True)
        lab.setMaximumWidth(1060)
        v.addWidget(lab)
        w, h = sheet_size(key)
        row = QWidget(frame)
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(16)
        hl.addWidget(Plate(row, paint_sheet(key), None, w, h), 0, Qt.AlignmentFlag.AlignTop)
        hl.addStretch(1)
        v.addWidget(row)
        cap = QLabel("IN CONTEXT", frame)
        cap.setObjectName("MenuHeading")
        v.addWidget(cap)
        v.addWidget(Plate(frame, paint_context(key, ctx_panel), None, 1140, 720))
        page.body.addWidget(frame)
        page.body.addWidget(live_controls(page, key))

