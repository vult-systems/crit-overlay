"""Micrographics studies (lab only): how the visual language of the
micrographic references (assets/design/references/micrographics) could be
taken further in CritOverlay. Original interpretations, drawn with QPainter
from the theme's tokens, so each study renders on a Light and a Dark plate
side by side whatever the lab's appearance. Nothing here is used by the app.

The plates show the light and dark variants of the palette in use (the
approved theme, a palette study and its overrides: studies.variants) and are
cached as pixmaps (layout.Plate), so scrolling never redraws a study. Shape
work that doesn't depend on the palette (stipple coverage, halftone
sampling) is computed once and shared by every palette.

Motifs, and the function each could carry:
- dot-matrix glyphs on a faint grid: tool icons that feel native to the
  halftone mark; stippling Phosphor icons automatically;
- halftone: tone as dot size (opacity, value groups, previews);
- dot meters and dot plots: values read as counts (size, opacity,
  pressure response, undo history);
- capsule code strips: an identity "fingerprint" for a capture or export;
- concentric dotted rings and leader lines: technical illustrations of
  what a tool does (spotlight, callout, margin dimensions);
- monospaced spec sheets and big identifiers: capture metadata, SYS IDs;
- hatch, dot and dash rules, capsule handles, soft status glows.
"""

import math
import random
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QWidget

from crit_overlay import guides as guides_mod
from crit_overlay import icons, theme
from crit_overlay.ui_widgets import ChipButton

from .layout import FlowLayout, Plate, card, specimen
from .sandbox import sample_image

MONO = "IBM Plex Mono"


def mono(px, weight=QFont.Weight.Medium, spacing=0.6):
    f = QFont(MONO)
    f.setPixelSize(px)
    f.setWeight(weight)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def sans(px, weight=QFont.Weight.Normal):
    f = QFont(theme.FONT_FAMILY)
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def rgba(color, alpha):
    c = QColor(color)
    c.setAlpha(alpha)
    return c


# -- dot-matrix glyphs ------------------------------------------------------------------
# 9 x 9, '#' a dot. Drawn on their own grid: the faint dots behind are part of
# the glyph, as on a dot-matrix display.

GLYPHS = {
    "brush": [".......##", "......###", ".....###.", "....###..", "...###...", "..##.....", ".###.....",
              "####.....", "##......."],
    "eraser": [".........", "....###..", "...#####.", "..#####..", ".#####...", "..###....", "...#.....",
               ".........", "#########"],
    "select": ["#........", "##.......", "###......", "####.....", "#####....", "######...", "###......",
               "#.##.....", "...##...."],
    "rect": [".........", "#########", "#.......#", "#.......#", "#.......#", "#.......#", "#.......#",
             "#########", "........."],
    "text": ["#########", "#########", "....#....", "....#....", "....#....", "....#....", "....#....",
             "...###...", "........."],
    "marker": ["..#####..", ".#.....#.", "#...#...#", "#..##...#", "#...#...#", "#...#...#", "#..###..#",
               ".#.....#.", "..#####.."],
    "spotlight": ["...#.#...", ".#.....#.", ".........", "#..###..#", "...###...", "#..###..#", ".........",
                  ".#.....#.", "...#.#..."],
    "callout": ["..####...", ".#....#..", "#......#.", "#..##..#.", "#..##..#.", ".#....#..", "..####.#.",
                ".......##", "........#"],
    "guides": ["...#..#..", "...#..#..", "...#..#..", "#########", "...#..#..", "...#..#..", "#########",
               "...#..#..", "...#..#.."],
    "analysis": ["..#####..", ".###...#.", "####....#", "####....#", "####....#", "####....#", "####....#",
                 ".###...#.", "..#####.."],
    "margin": ["#########", "#.......#", "#.#####.#", "#.#####.#", "#.#####.#", "#.#####.#", "#.#####.#",
               "#.......#", "#########"],
    "capture": ["###...###", "#.......#", "#.......#", ".........", "....#....", ".........", "#.......#",
                "#.......#", "###...###"],
    "undo": ["...#.....", "..##.....", ".#######.", "..##....#", "...#....#", "........#", "........#",
             ".......#.", ".#####..."],
    # The rest of the toolbar and HUD, so one family can cover the whole app
    # (Applied design studies, direction B).
    "line": ["........#", ".......#.", "......#..", ".....#...", "....#....", "...#.....", "..#......", ".#.......",
             "#........"],
    "arrow": ["....#####", ".......##", "......#.#", ".....#..#", "....#...#", "...#.....", "..#......",
              ".#.......", "#........"],
    "ellipse": ["..#####..", ".#.....#.", "#.......#", "#.......#", "#.......#", "#.......#", "#.......#",
                ".#.....#.", "..#####.."],
    "shapes": ["....#....", "...#.#...", "..#...#..", ".#######.", ".........", ".###.####", "#...##..#",
               "#...##..#", ".###.####"],
    "trash": ["..#####..", "#########", ".#.....#.", ".#.#.#.#.", ".#.#.#.#.", ".#.#.#.#.", ".#.#.#.#.",
              ".#.....#.", "..#####.."],
    "save": ["########.", "#.#####.#", "#.#####.#", "#.......#", "#.......#", "#.#####.#", "#.#...#.#",
             "#.#...#.#", "#########"],
    "monitor": ["#########", "#.......#", "#.......#", "#.......#", "#.......#", "#########", "....#....",
                "...###...", "........."],
    "more": [".........", ".........", ".........", ".........", "##..#..##", ".........", ".........",
             ".........", "........."],
    "hide": ["....#....", "....#....", "....#....", "..#####..", "...###...", "....#....", ".........",
             "#.......#", "#########"],
    "settings": ["....#....", ".#.###.#.", "..#...#..", ".#.....#.", "##..#..##", ".#.....#.", "..#...#..",
                 ".#.###.#.", "....#...."],
    "backdrop": ["#########", "##......#", "#.#.....#", "#..#....#", "#...#...#", "#....#..#", "#.....#.#",
                 "#......##", "#########"],
    "link": [".........", ".###.....", "#...#....", "#..###...", ".###.###.", "...###..#", "....#...#",
             ".....###.", "........."],
    "swatch": ["..#####..", ".#######.", "#########", "#########", "#########", "#########", "#########",
               ".#######.", "..#####.."],
    "eye": [".........", "..#####..", ".#.....#.", "#..###..#", "#..###..#", ".#.....#.", "..#####..",
            ".........", "........."],
}
GLYPHS["redo"] = [row[::-1] for row in GLYPHS["undo"]]


def draw_matrix(p, rect, rows, ink, grid=None, fill=0.78):
    """A dot-matrix glyph in `rect`; `grid` draws the unlit dots."""
    n = len(rows)
    cell = min(rect.width(), rect.height()) / n
    ox = rect.left() + (rect.width() - cell * n) / 2
    oy = rect.top() + (rect.height() - cell * n) / 2
    p.setPen(Qt.PenStyle.NoPen)
    for r, line in enumerate(rows):
        for c, ch in enumerate(line):
            centre = QPointF(ox + (c + 0.5) * cell, oy + (r + 0.5) * cell)
            if ch == "#":
                p.setBrush(QColor(ink))
                p.drawEllipse(centre, cell * fill / 2, cell * fill / 2)
            elif grid is not None:
                p.setBrush(QColor(grid))
                p.drawEllipse(centre, cell * 0.16, cell * 0.16)


def matrix_icon(name, size=22, grid=False, on="active_ink"):
    """A dot-matrix glyph as a theme icon (ink, `on` when checked: the
    active ink on an accent tile, the ink on a neutral inset), crisp at any
    scale: what a production icon would be."""
    def build():
        icon = QIcon()
        for dpr in (1.0, 2.0, 3.0):
            for color, state in ((theme.P.ink, QIcon.State.Off), (theme.color(on), QIcon.State.On)):
                pm = QPixmap(round(size * dpr), round(size * dpr))
                pm.setDevicePixelRatio(dpr)
                pm.fill(Qt.GlobalColor.transparent)
                q = QPainter(pm)
                q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                draw_matrix(q, QRectF(1, 1, size - 2, size - 2), GLYPHS[name], color,
                            theme.P.border if grid else None)
                q.end()
                icon.addPixmap(pm, QIcon.Mode.Normal, state)
        return icon
    return icons.themed(build)


@lru_cache(maxsize=256)
def _coverage(name, cells, weight):
    """How much of each cell a Phosphor icon covers, 0-1, row by row. Shape
    only (no color), so it is sampled once and serves every palette."""
    src = icons.build_icon(name, "#000000", size=96, weight=weight).pixmap(QSize(96, 96), 1.0).toImage()
    step = src.width() / cells
    last = src.width() - 1
    out = []
    for r in range(cells):
        for c in range(cells):
            total = 0.0
            for sy in range(3):
                for sx in range(3):
                    x = min(last, int((c + (sx + 0.5) / 3) * step))
                    y = min(last, int((r + (sy + 0.5) / 3) * step))
                    total += src.pixelColor(x, y).alphaF()
            out.append(total / 9)
    return tuple(out)


def stipple(p, rect, name, cells, ink, grid=None, weight="bold"):
    """Any Phosphor icon as dots: rendered large, sampled per cell, each
    dot sized by how much of its cell the icon covers."""
    cover_of = _coverage(name, cells, weight)
    n = cells
    cell = min(rect.width(), rect.height()) / n
    p.setPen(Qt.PenStyle.NoPen)
    for r in range(n):
        for c in range(n):
            cover = cover_of[r * n + c]
            centre = QPointF(rect.left() + (c + 0.5) * cell, rect.top() + (r + 0.5) * cell)
            if cover > 0.08:
                p.setBrush(QColor(ink))
                rad = cell * 0.46 * min(1.0, math.sqrt(cover) * 1.15)
                p.drawEllipse(centre, rad, rad)
            elif grid is not None:
                p.setBrush(QColor(grid))
                p.drawEllipse(centre, cell * 0.13, cell * 0.13)


@lru_cache(maxsize=64)
def _tones(cols, w, h):
    """The sample image's lightness at each halftone cell: ((x, y,
    lightness), ...) relative to the rect. Sampled once per grid, for every
    palette."""
    image = sample_image(320, 200).convertToFormat(QImage.Format.Format_Grayscale8)
    cell = w / cols
    rows = int(h / cell)
    out = []
    for r in range(rows):
        for c in range(cols):
            x, y = (c + 0.5) * cell, (r + 0.5) * cell
            ix = min(image.width() - 1, int(x / w * image.width()))
            iy = min(image.height() - 1, int(y / h * image.height()))
            out.append((x, y, QColor(image.pixel(ix, iy)).lightnessF()))
    return cell, tuple(out)


def halftone(p, rect, cols, ink, gamma=1.0):
    """Tone as dot size: darker areas, larger dots (ink on the surface)."""
    cell, tones = _tones(cols, round(rect.width(), 1), round(rect.height(), 1))
    # Ink dots carry the ink's side of the tones: dark areas on a light
    # plate, light areas on a dark one, so the picture reads the same way
    # round in both appearances.
    light_ink = QColor(ink).lightnessF() > 0.5
    p.save()
    p.setClipRect(rect)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(ink))
    for x, y, light in tones:
        amount = light if light_ink else 1.0 - light
        rad = cell * 0.55 * (amount ** gamma)
        if rad > 0.25:
            p.drawEllipse(QPointF(rect.left() + x, rect.top() + y), rad, rad)
    p.restore()


def capsules(p, rect, seed, ink, count=None):
    """A capsule code strip: rounded bars of a few widths, from a seed (a
    capture's or export's identity, readable at a glance)."""
    rnd = random.Random(seed)
    widths = []
    count = count or 16
    for _ in range(count):
        widths.append(rnd.choice((1.0, 1.0, 1.6, 2.2)))
    gap = 0.55
    unit = rect.width() / (sum(widths) + gap * (count - 1))
    x = rect.left()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(ink))
    for w in widths:
        r = QRectF(x, rect.top(), w * unit, rect.height())
        p.drawRoundedRect(r, r.width() / 2, r.width() / 2)
        x += (w + gap) * unit


def dashes(p, rect, seed, ink, rows=2):
    """Dot-and-dash code: two staggered rows of dots and bars."""
    rnd = random.Random(seed)
    h = rect.height() / (rows * 2 - 1)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(ink))
    for row in range(rows):
        x = rect.left() + (h if row else 0)
        y = rect.top() + row * 2 * h
        while x < rect.right() - h:
            w = rnd.choice((h, h, h * 4, h * 7))
            w = min(w, rect.right() - x)
            p.drawRoundedRect(QRectF(x, y, w, h), h / 2, h / 2)
            x += w + rnd.choice((h * 1.2, h * 2.5, h * 4))


def leader(p, anchor, elbow, end, text, pal, right=True):
    """A technical leader line: dot at the subject, elbow, label."""
    p.setPen(QPen(QColor(pal.ink), 1.0))
    p.drawLine(anchor, elbow)
    p.drawLine(elbow, end)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(pal.ink))
    p.drawEllipse(anchor, 2.6, 2.6)
    p.setPen(QColor(pal.ink))
    p.setFont(mono(9))
    fm = QFontMetricsF(p.font())
    w = fm.horizontalAdvance(text)
    x = end.x() + 5 if right else end.x() - 5 - w
    p.drawText(QPointF(x, end.y() + fm.capHeight() / 2), text)


def glow(p, centre, radius, color):
    """The soft status dot of the references, in a palette color."""
    g = QRadialGradient(centre, radius)
    g.setColorAt(0.0, rgba(color, 255))
    g.setColorAt(0.45, rgba(color, 210))
    g.setColorAt(1.0, rgba(color, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawEllipse(centre, radius, radius)


def dotted_path(p, path, spacing, radius, color):
    """Dots along a path (guides and rings drawn as dot rules)."""
    length = path.length()
    if length <= 0:
        return
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    n = max(2, int(length / spacing))
    for i in range(n + 1):
        pt = path.pointAtPercent(path.percentAtLength(min(length, i * spacing)))
        p.drawEllipse(pt, radius, radius)


def caption(p, x, y, text, pal, muted=True, px=9):
    p.setFont(mono(px))
    p.setPen(QColor(pal.ink_subtle if muted else pal.ink))
    p.drawText(QPointF(x, y), text)


# -- studies: each paints into a rect with a palette --------------------------------------

def study_matrix_glyphs(p, r, pal):
    names = list(GLYPHS)[:13]   # the original study; the rest serve the Applied studies
    x0, y = r.left() + 14, r.top() + 22
    caption(p, x0, y - 8, "DOT-MATRIX GLYPHS  9 x 9  ·  22 PX / 40 PX", pal)
    for i, name in enumerate(names):
        x = x0 + (i % 7) * 84
        yy = y + (i // 7) * 92
        draw_matrix(p, QRectF(x, yy, 40, 40), GLYPHS[name], pal.ink, pal.border)
        draw_matrix(p, QRectF(x + 44, yy + 18, 22, 22), GLYPHS[name], pal.ink)
        caption(p, x, yy + 56, name.upper(), pal)
    # active state on the accent, as a tool button would show it
    yy = y + 196
    caption(p, x0, yy, "ACTIVE (ACCENT TILE)  ·  INK FOR THE ACCENT", pal)
    for i, name in enumerate(("brush", "spotlight", "callout", "marker")):
        tile = QRectF(x0 + i * 40, yy + 10, 32, 32)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.active))
        p.drawRoundedRect(tile, 6, 6)
        draw_matrix(p, tile.adjusted(5, 5, -5, -5), GLYPHS[name], pal.active_ink)


def study_stipple(p, r, pal):
    caption(p, r.left() + 14, r.top() + 14, "PHOSPHOR, STIPPLED AUTOMATICALLY  ·  8 / 11 / 16 CELLS", pal)
    for i, name in enumerate(("brush", "eraser", "text", "guides", "analysis", "callout", "spotlight")):
        x = r.left() + 14 + i * 64
        for j, cells in enumerate((8, 11, 16)):
            stipple(p, QRectF(x, r.top() + 26 + j * 58, 48, 48), name, cells, pal.ink,
                    pal.border if cells == 11 else None)
        caption(p, x, r.top() + 204, name.upper(), pal)


def study_halftone(p, r, pal):
    caption(p, r.left() + 14, r.top() + 14, "HALFTONE  ·  TONE AS DOT SIZE", pal)
    for i, cols in enumerate((26, 40, 64)):
        rect = QRectF(r.left() + 14 + i * 150, r.top() + 26, 138, 86)
        halftone(p, rect, cols, pal.ink)
        caption(p, rect.left(), rect.bottom() + 12, f"{cols} COLS", pal)
    # functional: opacity as a halftone ramp, value groups as halftone steps
    y = r.top() + 150
    caption(p, r.left() + 14, y, "OPACITY RAMP", pal)
    n = 34
    for i in range(n):
        t = i / (n - 1)
        rad = 0.6 + 3.0 * t
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.ink))
        p.drawEllipse(QPointF(r.left() + 110 + i * 9, y - 3), rad, rad)
    y += 30
    caption(p, r.left() + 14, y, "VALUE GROUPS", pal)
    for k in range(5):
        sq = QRectF(r.left() + 110 + k * 44, y - 14, 36, 22)
        p.setPen(QPen(QColor(pal.border), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(sq)
        p.save()
        p.setClipRect(sq)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.ink))
        rad = 0.4 + k * 0.85
        for gx in range(8):
            for gy in range(5):
                p.drawEllipse(QPointF(sq.left() + 2.5 + gx * 4.6, sq.top() + 2.5 + gy * 4.6), rad, rad)
        p.restore()
        caption(p, sq.left(), sq.bottom() + 11, f"0{k + 1}", pal)


def study_meters(p, r, pal):
    x0 = r.left() + 14
    y = r.top() + 20
    caption(p, x0, y, "DOT METERS  ·  VALUES AS COUNTS", pal)

    def meter(y, label, value, total, grow=False, accent=False):
        caption(p, x0, y + 3, label, pal)
        for i in range(total):
            on = i < value
            rad = (1.4 + 2.2 * i / (total - 1)) if grow else 2.6
            p.setPen(Qt.PenStyle.NoPen)
            if on:
                p.setBrush(QColor(pal.active if accent and i == value - 1 else pal.ink))
            else:
                p.setBrush(QColor(pal.border_strong))
                rad = min(rad, 1.4)
            p.drawEllipse(QPointF(x0 + 86 + i * 11, y), rad, rad)
        caption(p, x0 + 86 + total * 11 + 6, y + 3, f"{value * 100 // total:03d}", pal, muted=False)

    meter(y + 22, "OPACITY", 15, 20)
    meter(y + 44, "SIZE", 9, 20, grow=True)
    meter(y + 66, "STRENGTH", 11, 20, accent=True)

    # pressure response as a dot plot (Preferences)
    y += 96
    caption(p, x0, y, "PRESSURE RESPONSE", pal)
    for k, (name, gamma) in enumerate((("SOFT", 0.55), ("NORMAL", 1.0), ("FIRM", 1.8))):
        box = QRectF(x0 + k * 104, y + 10, 84, 84)
        n = 12
        cell = box.width() / n
        p.setPen(Qt.PenStyle.NoPen)
        for gx in range(n):
            for gy in range(n):
                p.setBrush(QColor(pal.border))
                p.drawEllipse(QPointF(box.left() + (gx + 0.5) * cell, box.top() + (gy + 0.5) * cell), 0.9, 0.9)
        for gx in range(n):
            t = (gx + 0.5) / n
            v = t ** gamma
            gy = n - 1 - min(n - 1, int(v * n))
            p.setBrush(QColor(pal.active if name == "NORMAL" else pal.ink))
            p.drawEllipse(QPointF(box.left() + (gx + 0.5) * cell, box.top() + (gy + 0.5) * cell), 2.6, 2.6)
        caption(p, box.left(), box.bottom() + 12, name, pal, muted=name != "NORMAL")

    # undo history as a step strip
    y += 128
    caption(p, x0, y, "HISTORY", pal)
    steps, at = 14, 9
    for i in range(steps):
        c = QPointF(x0 + 86 + i * 12, y - 3)
        if i < at - 1:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(pal.ink))
            p.drawEllipse(c, 2.8, 2.8)
        elif i == at - 1:
            glow(p, c, 6.5, pal.active)
        else:
            p.setPen(QPen(QColor(pal.ink_subtle), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, 2.4, 2.4)
    caption(p, x0 + 86 + steps * 12 + 6, y, f"STEP {at:02d} / {steps:02d}", pal, muted=False)


def study_guides(p, r, pal):
    caption(p, r.left() + 14, r.top() + 14, "COMPOSITION GUIDES AS DOT RULES  ·  PRODUCTION GEOMETRY", pal)
    settings = guides_mod.GuideSettings()
    for i, kind in enumerate(guides_mod.KINDS):
        box = QRectF(r.left() + 14 + (i % 3) * 112, r.top() + 28 + (i // 3) * 98, 96, 64)
        p.setPen(QPen(QColor(pal.border_strong), 1))
        p.setBrush(QColor(pal.surface_alt))
        p.drawRect(box)
        path = guides_mod.guide_path(kind, box, settings)
        for sub in path.toSubpathPolygons():
            sp = QPainterPath()
            sp.addPolygon(sub)
            dotted_path(p, sp, 4.0, 1.05, pal.ink)
        caption(p, box.left(), box.bottom() + 12, guides_mod.LABELS[kind].upper(), pal)


def study_illustrations(p, r, pal):
    x0, y0 = r.left(), r.top()
    caption(p, x0 + 14, y0 + 14, "TECHNICAL ILLUSTRATIONS  ·  WHAT EACH TOOL DOES", pal)
    # spotlight: a clear centre, dimmed stipple outside, dotted rings
    c = QPointF(x0 + 90, y0 + 112)
    p.save()
    clip = QPainterPath()
    clip.addRect(QRectF(x0 + 20, y0 + 40, 140, 140))
    hole = QPainterPath()
    hole.addEllipse(c, 30, 30)
    p.setClipPath(clip.subtracted(hole))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(pal.ink_subtle))
    for gx in range(30):
        for gy in range(30):
            p.drawEllipse(QPointF(x0 + 22 + gx * 4.7, y0 + 42 + gy * 4.7), 1.0, 1.0)
    p.restore()
    for rad, col in ((30, pal.ink), (44, pal.ink_subtle), (58, pal.ink_subtle)):
        ring = QPainterPath()
        ring.addEllipse(c, rad, rad)
        dotted_path(p, ring, 6 if rad == 30 else 8, 1.4 if rad == 30 else 1.0, col)
    glow(p, c, 7, pal.active)
    leader(p, QPointF(c.x() + 21, c.y() - 21), QPointF(c.x() + 50, c.y() - 58), QPointF(c.x() + 76, c.y() - 58),
           "EDGE", pal)
    leader(p, QPointF(c.x() - 50, c.y() + 40), QPointF(c.x() - 66, c.y() + 70), QPointF(c.x() - 60, c.y() + 70),
           "DIM 60%", pal)
    caption(p, x0 + 20, y0 + 206, "SPOTLIGHT", pal, muted=False)

    # callout: source and magnified circle joined by tangents
    sx, sy, sr = x0 + 220, y0 + 140, 14
    bx, by, br = x0 + 300, y0 + 90, 40
    for (cx, cy, rr) in ((sx, sy, sr), (bx, by, br)):
        ring = QPainterPath()
        ring.addEllipse(QPointF(cx, cy), rr, rr)
        dotted_path(p, ring, 4.5, 1.2, pal.ink)
    p.setPen(QPen(QColor(pal.ink_subtle), 1, Qt.PenStyle.DashLine))
    p.drawLine(QPointF(sx - sr * 0.6, sy - sr * 0.8), QPointF(bx - br * 0.6, by + br * 0.8 - 2))
    p.drawLine(QPointF(sx + sr * 0.8, sy - sr * 0.6), QPointF(bx + br * 0.8 - 2, by + br * 0.6))
    halftone(p, QRectF(bx - 26, by - 26, 52, 52), 13, pal.ink)
    leader(p, QPointF(bx + br * 0.7, by - br * 0.7), QPointF(bx + 52, by - 52), QPointF(bx + 64, by - 52),
           "x2.0", pal)
    caption(p, x0 + 200, y0 + 206, "DETAIL CALLOUT", pal, muted=False)

    # margin: image, band, dimension lines
    img = QRectF(x0 + 432, y0 + 74, 92, 60)
    outer = img.adjusted(-22, -22, 22, 22)
    p.setPen(QPen(QColor(pal.ink), 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(outer)
    halftone(p, img, 24, pal.ink)
    p.setPen(QPen(QColor(pal.border_strong), 1, Qt.PenStyle.DotLine))
    p.drawRect(img)
    p.setPen(QPen(QColor(pal.ink_muted), 1))
    for a, b, lab, horiz in ((QPointF(outer.left(), outer.top() - 10), QPointF(img.left(), outer.top() - 10), "120",
                              True),
                             (QPointF(outer.right() + 10, outer.top()), QPointF(outer.right() + 10, img.top()), "120",
                              False)):
        p.drawLine(a, b)
        for end in (a, b):
            if horiz:
                p.drawLine(QPointF(end.x(), end.y() - 3), QPointF(end.x(), end.y() + 3))
            else:
                p.drawLine(QPointF(end.x() - 3, end.y()), QPointF(end.x() + 3, end.y()))
        mid = (a + b) / 2
        caption(p, mid.x() - 8 if horiz else mid.x() + 6, mid.y() - 4 if horiz else mid.y() + 3, lab, pal, False)
    leader(p, QPointF(outer.right() - 6, outer.bottom() - 6), QPointF(outer.right() + 10, outer.bottom() + 22),
           QPointF(outer.right() + 18, outer.bottom() + 22), "LINKED", pal)
    caption(p, x0 + 410, y0 + 206, "MARGIN", pal, muted=False)

    # markers: dot-matrix numerals in rings, the next one waiting
    for i in range(3):
        cc = QPointF(x0 + 600 + i * 34, y0 + 104)
        p.setPen(QPen(QColor(pal.ink), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush if i == 2 else QColor(pal.ink))
        p.drawEllipse(cc, 13, 13)
        p.setFont(mono(11, QFont.Weight.Bold, 0))
        p.setPen(QColor(pal.ink if i == 2 else pal.surface))
        p.drawText(QRectF(cc.x() - 13, cc.y() - 13, 26, 26), Qt.AlignmentFlag.AlignCenter, f"{i + 1}")
    ring = QPainterPath()
    ring.addEllipse(QPointF(x0 + 668, y0 + 104), 18, 18)
    dotted_path(p, ring, 5, 1.0, pal.ink_subtle)
    leader(p, QPointF(x0 + 680, y0 + 92), QPointF(x0 + 698, y0 + 66), QPointF(x0 + 708, y0 + 66), "NEXT 04", pal)
    caption(p, x0 + 588, y0 + 206, "NUMBERED MARKER", pal, muted=False)


def study_type(p, r, pal):
    x0, y0 = r.left() + 14, r.top()
    caption(p, x0, y0 + 14, "SPEC SHEET  ·  CAPTURE CARD", pal)
    rows = (("CAPTURE", "CAP / 0007"), ("SIZE", "1280 x 720 PX"), ("SCALE", "150%"), ("ZOOM", "100%"),
            ("MARGIN", "120 PX  LINKED"), ("BEARING", "000°"), ("VIEW", "VALUE GROUPS  05"))
    for i, (k, v) in enumerate(rows):
        y = y0 + 40 + i * 19
        caption(p, x0, y, k, pal, px=10)
        caption(p, x0 + 96, y, v, pal, muted=False, px=10)
    p.setPen(QPen(QColor(pal.border), 1))
    p.drawLine(QPointF(x0, y0 + 182), QPointF(x0 + 250, y0 + 182))
    capsules(p, QRectF(x0, y0 + 194, 250, 18), seed=7, ink=pal.ink)
    caption(p, x0, y0 + 230, "THE FINGERPRINT", pal)
    caption(p, x0 + 168, y0 + 230, "11C4 · 0007", pal, muted=False)

    # a big identifier with a pill tag
    x1 = x0 + 300
    caption(p, x1, y0 + 14, "IDENTIFIERS", pal)
    p.setFont(mono(34, QFont.Weight.Medium, 1.0))
    p.setPen(QColor(pal.ink))
    p.drawText(QPointF(x1, y0 + 66), "SYS / 002")
    pill = QRectF(x1 + 2, y0 + 74, 178, 16)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(pal.active))
    p.drawRoundedRect(pill, 8, 8)
    p.setFont(mono(9, QFont.Weight.DemiBold, 1.2))
    p.setPen(QColor(pal.active_ink))
    p.drawText(pill, Qt.AlignmentFlag.AlignCenter, "CANVAS / CONTROLS")
    p.setFont(mono(10))
    p.setPen(QColor(pal.ink_muted))
    for i, line in enumerate(("TOOLBAR      SYS / 001", "HUD          SYS / 002", "MARGIN       002.1",
                              "GUIDES       002.3")):
        p.drawText(QPointF(x1, y0 + 116 + i * 16), line)

    # readout pills, Inter and Plex Mono
    x2 = x1 + 240
    caption(p, x2, y0 + 14, "CANVAS READOUTS", pal)
    for i, (text, font) in enumerate((("45°", sans(12)), ("045°", mono(12, QFont.Weight.Medium, 0.4)),
                                      ("1280 × 720", sans(12)), ("W 1280  H 720", mono(11, QFont.Weight.Medium, 0.4)),
                                      ("12px", sans(12)), ("SIZE 012.0", mono(11, QFont.Weight.Medium, 0.4)))):
        p.setFont(font)
        w = QFontMetricsF(font).horizontalAdvance(text) + 18
        pill = QRectF(x2 + (i % 2) * 96, y0 + 30 + (i // 2) * 34, w, 24)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.tooltip_bg))
        p.drawRoundedRect(pill, 5, 5)
        p.setPen(QColor(pal.tooltip_ink))
        p.drawText(pill, Qt.AlignmentFlag.AlignCenter, text)
    caption(p, x2, y0 + 142, "INTER (CURRENT)   ·   PLEX MONO", pal)


def study_rules(p, r, pal):
    x0, y = r.left() + 14, r.top() + 14
    caption(p, x0, y, "SEPARATORS", pal)
    w = 300
    rules = []
    for i in range(5):
        rules.append(y + 18 + i * 18)
    theme.paint_hatch(p, QRectF(x0, rules[0] - 3, w, 6), pal.hatch)
    theme.paint_hatch(p, QRectF(x0, rules[1] - 3, w, 6), pal.hatch, step=8)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(pal.border_strong))
    for i in range(0, w, 6):
        p.drawEllipse(QPointF(x0 + i, rules[2]), 1.1, 1.1)
    dashes(p, QRectF(x0, rules[3] - 3, w, 6), seed=3, ink=pal.border_strong, rows=1)
    capsules(p, QRectF(x0, rules[4] - 3, w, 6), seed=11, ink=pal.border_strong, count=34)
    for i, lab in enumerate(("HATCH (CURRENT)", "HATCH, OPEN", "DOT RULE", "DASH CODE", "CAPSULE RULE")):
        caption(p, x0 + w + 12, rules[i] + 3, lab, pal)

    # drag handles
    x1 = x0 + 460
    caption(p, x1, y, "DRAG HANDLES", pal)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(pal.ink_subtle))
    for i in range(7):                       # capsule tab
        p.drawRoundedRect(QRectF(x1 + i * 7, y + 14, 4, 12), 2, 2)
    caption(p, x1 + 60, y + 24, "CAPSULE TAB", pal)
    for gx in range(6):                      # dot grip
        for gy in range(2):
            p.drawEllipse(QPointF(x1 + 3 + gx * 6, y + 42 + gy * 6), 1.4, 1.4)
    caption(p, x1 + 60, y + 50, "DOT GRIP", pal)
    for i in range(9):                       # graduated
        h = 4 + (8 if i % 4 == 0 else 3)
        p.drawRoundedRect(QRectF(x1 + i * 5, y + 74 - h, 2, h), 1, 1)
    caption(p, x1 + 60, y + 74, "GRADUATED", pal)

    # status
    x2 = x1 + 200
    caption(p, x2, y, "STATUS", pal)
    for i, (color, label) in enumerate(((pal.active, "LIVE  ·  ON"), (pal.accent, "PASS-THROUGH"),
                                        (pal.ink_subtle, "IDLE"))):
        c = QPointF(x2 + 8, y + 22 + i * 24)
        if i == 2:
            p.setPen(QPen(QColor(color), 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, 3.5, 3.5)
        else:
            glow(p, c, 8, color)
        caption(p, x2 + 22, c.y() + 3, label, pal, muted=False)


STUDIES = (
    ("Dot-matrix iconography", "Custom 9 x 9 glyphs for the tools where a native symbol helps most "
     "(critique tools, guides, view mode, margin, capture), drawn on their own dot grid like the halftone mark.",
     study_matrix_glyphs, 620, 260),
    ("Stippled Phosphor", "Keep Phosphor, but stipple it: every icon sampled into dots automatically, at "
     "three densities. A route to a dot-matrix family without drawing each glyph by hand.",
     study_stipple, 470, 220),
    ("Halftone as function", "Tone carried by dot size: a capture halftoned at three densities, an opacity "
     "ramp, and value groups shown as halftone steps (the View mode legend).", study_halftone, 470, 220),
    ("Dot meters and plots", "Values read as counts: opacity, size and backdrop strength as dot meters, "
     "the pressure response as a dot plot, undo history as a step strip with the current step glowing.",
     study_meters, 400, 300),
    ("Guides as dot rules", "Composition guide thumbnails for the guides panel, drawn as dot rules from "
     "the production guide geometry (guides.guide_path).", study_guides, 360, 230),
    ("Technical illustrations", "What each tool does, drawn like a spec diagram: spotlight rings and dimmed "
     "stipple, the callout's magnified halftone, margin dimension lines, markers with the next number waiting.",
     study_illustrations, 760, 220),
    ("Spec sheets and readouts", "Monospaced metadata: a capture card with a capsule fingerprint, big "
     "identifiers with a pill tag, and canvas readouts in Inter beside IBM Plex Mono (bundled).",
     study_type, 880, 245),
    ("Rules, handles and status", "Separator variants beside today's hatch, drag handles, and the soft "
     "status glow of the references in Sage and Crimson.", study_rules, 860, 126),
)


def applied(page):
    """The ideas on production widgets, in the lab's live appearance: real
    tool buttons and HUD chips with dot-matrix icons beside Phosphor."""
    frame, v = card(page, "Applied to production widgets (live appearance)")
    note = QLabel("Real toolbar buttons and HUD chips (checked = active), with the dot-matrix glyphs as theme "
                  "icons beside today's Phosphor icons. Switch Light and Dark in the top bar.", frame)
    note.setObjectName("LabBlurb")
    note.setWordWrap(True)
    v.addWidget(note)
    for label, factory in (("DOT-MATRIX", lambda n: matrix_icon(n)),
                           ("PHOSPHOR (CURRENT)", lambda n: icons.build_icon(
                               {"rect": "shapes", "guides": "guides", "capture": "region"}.get(n, n),
                               active_color="active_ink"))):
        row = QWidget(frame)
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        cap = QLabel(label, row)
        cap.setObjectName("MenuHeading")
        cap.setFixedWidth(150)
        h.addWidget(cap)
        for i, name in enumerate(("select", "brush", "eraser", "rect", "text", "callout", "spotlight", "marker",
                                  "capture", "undo")):
            b = QToolButton(row)
            b.setIcon(factory(name))
            b.setIconSize(QSize(22, 22))
            b.setFixedSize(theme.M.tool_button, theme.M.tool_button)
            b.setCheckable(True)
            b.setChecked(name in ("brush", "callout"))
            b.setAutoRaise(True)
            h.addWidget(b)
        h.addStretch(1)
        v.addWidget(row)
    chips = QWidget(frame)
    flow = FlowLayout(chips, 10)
    for text, name, on, style in (("COMPOSITION GUIDES", "guides", False, "inset"),
                                  ("COMPOSITION GUIDES", "guides", True, "inset"),
                                  ("VIEW MODE", "analysis", True, "inset"), ("MARGIN", "margin", True, "tile")):
        chip = ChipButton(chips, text, matrix_icon(name, 18, on="active_ink" if style == "tile" else "ink"), 18,
                          object_name="HudChip", on_style=style)
        chip.setCheckable(True)
        chip.setChecked(on)
        flow.addWidget(specimen(chips, f"{text.lower()}, {'on' if on else 'off'}", chip))
    v.addWidget(chips)
    return frame


def build(page):
    """Fill a lab page: an applied card, then each study on Light and Dark."""
    page.body.addWidget(applied(page))
    for title, blurb, paint, w, h in STUDIES:
        frame, v = card(page, title)
        note = QLabel(blurb, frame)
        note.setObjectName("LabBlurb")
        note.setWordWrap(True)
        v.addWidget(note)
        host = QWidget(frame)
        flow = FlowLayout(host, 14)
        for variant, name in (("light", "Light"), ("dark", "Dark")):
            flow.addWidget(specimen(host, name, Plate(host, paint, variant, w, h)))
        v.addWidget(host)
        page.body.addWidget(frame)

