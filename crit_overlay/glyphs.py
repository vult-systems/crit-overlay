"""CritOverlay's own icon family: 11 x 11 dot-matrix glyphs for the toolbar,
the Canvas HUD, the tool pickers and the panel headers.

Rendered to the exact device pixels a widget asks for. Below 1.5x a cell
is drawn whole, its edges snapped to whole device pixels (an 11-cell grid
spread over the icon's width): at 22 px on a 1x screen the glyph is clean
2 px pixel art. From 1.5x every cell is a round dot with a gap around it,
at every icon size (toolbar, HUD chips, pickers, menus), which is where
the dot-matrix texture of the brand shows. This is the approved D study's
rule (dots by pixel density, 0.86 of a cell).

Pure painting: no state, no Qt widgets. icons.build_icon serves these by
name and colors them from the theme when they paint.
"""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

N = 11

GLYPHS = {
    # An upright flat brush: handle, ferrule, the crimp gap, the bristles
    # and their split tips.
    "brush": ["....###....", "....###....", "....###....", "....###....", "...#####...", "...........",
              "..#######..", "..#######..", "..#######..", "..#######..", "...#.#.#..."],
    # A block at 45 degrees: the sleeve solid, the rubber end open.
    "eraser": [".....##....", "....####...", "...######..", "..#.######.", ".#...######", "#.....####.",
               ".#.....##..", "..#...#....", "...#.#.....", "....#......", "..........."],
    # An open circle behind a solid square.
    "shapes": ["..###......", ".#...#.....", "#.....#....", "#.....#....", "#...#######", ".#..#######",
               "..#########", "....#######", "....#######", "....#######", "..........."],
    "rect": ["...........", "###########", "#.........#", "#.........#", "#.........#", "#.........#",
             "#.........#", "#.........#", "#.........#", "###########", "..........."],
    "ellipse": ["...#####...", ".##.....##.", ".#.......#.", "#.........#", "#.........#", "#.........#",
                "#.........#", "#.........#", ".#.......#.", ".##.....##.", "...#####..."],
    "line": ["..........#", ".........#.", "........#..", ".......#...", "......#....", ".....#.....",
             "....#......", "...#.......", "..#........", ".#.........", "#.........."],
    "arrow": [".....######", ".........##", "........#.#", ".......#..#", "......#...#", ".....#....#",
              "....#......", "...#.......", "..#........", ".#.........", "#.........."],
    "text": ["###########", "#....#....#", ".....#.....", ".....#.....", ".....#.....", ".....#.....",
             ".....#.....", ".....#.....", ".....#.....", "....###....", "..........."],
    # The pointer: a solid head with a notch and a tail running down and
    # right (chosen from four candidates at 22 px; the first read as a wedge).
    "select": ["#..........", "##.........", "###........", "####.......", "#####......", "######.....",
               "#######....", "####.......", "#..##......", "...##......", "....##....."],
    # Text alignment (the text properties row).
    "align_left": ["...........", "#########..", "...........", "######.....", "...........", "#########..",
                   "...........", "######.....", "...........", "#########..", "..........."],
    "align_center": ["...........", ".#########.", "...........", "...#####...", "...........", ".#########.",
                     "...........", "...#####...", "...........", ".#########.", "..........."],
    "align_right": ["...........", "..#########", "...........", ".....######", "...........", "..#########",
                    "...........", ".....######", "...........", "..#########", "..........."],
    "callout": ["...#####...", "..#.....#..", ".#.......#.", ".#..###..#.", ".#..###..#.", ".#..###..#.",
                ".#.......#.", "..#.....#..", "...#####.#.", ".........##", "..........#"],
    "spotlight": ["....###....", "..#.....#..", ".#.......#.", ".....#.....", "#...###...#", "#..#####..#",
                  "#...###...#", ".....#.....", ".#.......#.", "..#.....#..", "....###...."],
    "marker": ["...#####...", ".##.....##.", ".#...#...#.", "#...##....#", "#....#....#", "#....#....#",
               "#....#....#", "#...###...#", ".#.......#.", ".##.....##.", "...#####..."],
    "undo": ["...#.......", "..##.......", ".#########.", "..##......#", "...#......#", "..........#",
             "..........#", ".........#.", "...######..", "...........", "..........."],
    "trash": ["....###....", "###########", ".#.......#.", ".#.#.#.#.#.", ".#.#.#.#.#.", ".#.#.#.#.#.",
              ".#.#.#.#.#.", ".#.#.#.#.#.", ".#.......#.", "..#######..", "..........."],
    "capture": ["####...####", "#.........#", "#.........#", "#.........#", "...........", ".....#.....",
                "...........", "#.........#", "#.........#", "#.........#", "####...####"],
    "monitor": ["###########", "#.........#", "#.........#", "#.........#", "#.........#", "#.........#",
                "###########", ".....#.....", ".....#.....", "...#####...", "..........."],
    "save": [".....#.....", ".....#.....", ".....#.....", ".....#.....", "..#..#..#..", "...#.#.#...",
             "....###....", ".....#.....", "#.........#", "#.........#", "###########"],
    # Three square dots, as in D (3 x 3 cells each).
    "more": ["...........", "...........", "...........", "...........", "###.###.###", "###.###.###",
             "###.###.###", "...........", "...........", "...........", "..........."],
    "guides": ["...#...#...", "...#...#...", "...#...#...", "###########", "...#...#...", "...#...#...",
               "...#...#...", "###########", "...#...#...", "...#...#...", "...#...#..."],
    "analysis": ["...#####...", "..###...#..", ".####....#.", "#####.....#", "#####.....#", "#####.....#",
                 "#####.....#", "#####.....#", ".####....#.", "..###...#..", "...#####..."],
    "margin": ["###########", "#.........#", "#.#######.#", "#.#######.#", "#.#######.#", "#.#######.#",
               "#.#######.#", "#.#######.#", "#.#######.#", "#.........#", "###########"],
    "backdrop": ["###########", "##.#.#.#..#", "#.#.#.#...#", "##.#.#....#", "#.#.#.....#", "##.#......#",
                 "#.#.......#", "##........#", "#.........#", "#.........#", "###########"],
    "swatch": ["...#####...", ".#########.", ".#########.", "###########", "###########", "###########",
               "###########", "###########", ".#########.", ".#########.", "...#####..."],
}
GLYPHS["redo"] = [row[::-1] for row in GLYPHS["undo"]]
# Line styles (the properties row of shapes, lines and callouts).
_BLANK = "..........."
GLYPHS["line_solid"] = [_BLANK] * 4 + ["###########", "###########"] + [_BLANK] * 5
GLYPHS["line_dotted"] = [_BLANK] * 4 + ["##..##..##.", "##..##..##."] + [_BLANK] * 5
GLYPHS["line_dashed"] = [_BLANK] * 4 + ["####...####", "####...####"] + [_BLANK] * 5

# Canvas, export and application commands (More menu, Preferences, the
# view mode panel), in the same family.
GLYPHS.update({
    # The capture's corners with a cross: leave the capture.
    "close_capture": ["####...####", "#.........#", "#.........#", "#..#...#..#", "....#.#....", ".....#.....",
                      "....#.#....", "#..#...#..#", "#.........#", "#.........#", "####...####"],
    # Four arrows pointing in: frame the whole capture.
    "fit": ["#.........#", ".#.#...#.#.", "..##...##..", ".###...###.", "...........", "...........",
            "...........", ".###...###.", "..##...##..", ".#.#...#.#.", "#.........#"],
    # A magnifier with a plus: one image pixel per screen pixel.
    "actual": ["..#####....", ".#.....#...", "#...#...#..", "#...#...#..", "#.#####.#..", "#...#...#..",
               "#...#...#..", ".#.....#...", "..#####.#..", ".........#.", "..........#"],
    "folder": ["...........", "####.......", "#...#......", "#....######", "#.........#", "#.........#",
               "#.........#", "#.........#", "#.........#", "###########", "..........."],
    # The pointer with the rays of a click.
    "pass_through": ["...#.......", ".#...#.....", "...........", "#..#.......", "...##......", "...###.....",
                     "...####....", "...#####...", "...###.....", "...#.##....", ".....##...."],
    "compare": ["...........", "...........", "...#####...", ".##.....##.", "#...###...#", "#..#####..#",
                "#...###...#", ".##.....##.", "...#####...", "...........", "..........."],
    "settings": [".....#.....", "..#.###.#..", "...#####...", ".##.....##.", "..#.....#..", "###..#..###",
                 "..#.....#..", ".##.....##.", "...#####...", "..#.###.#..", ".....#....."],
    "exit": ["...........", ".#.......#.", "..#.....#..", "...#...#...", "....#.#....", ".....#.....",
             "....#.#....", "...#...#...", "..#.....#..", ".#.......#.", "..........."],
    # Down into the tray: hide to the notification area.
    "hide": [".....#.....", ".....#.....", ".....#.....", "...#.#.#...", "....###....", ".....#.....",
             "#.........#", "#.........#", "#..#####..#", "#.........#", "###########"],
    "mirror_h": ["...........", "...........", "...........", "..#.....#..", ".##.....##.", "###########",
                 ".##.....##.", "..#.....#..", "...........", "...........", "..........."],
})
# Crit Library (experimental): the library, its instruments and the zone
# patterns' discipline glyph.
GLYPHS.update({
    # Two index cards, the front one ruled.
    "library": ["..#########", "..#.......#", "#########.#", "#.......#.#", "#.#####.#.#", "#.......#.#",
                "#.####..#.#", "#.......###", "#.#####.#..", "#.......#..", "#########.."],
    # A measuring rod beside a figure (chosen over the rod alone: it reads at 16 px).
    "proportion": ["###.....#..", ".#.....###.", ".##.....#..", ".#....#####", ".###...###.", ".#.....###.",
                   ".##....#.#.", ".#.....#.#.", ".###...#.#.", ".#.....#.#.", "###...##.##"],
    "note": ["###########", "#.........#", "#.##.####.#", "#.........#", "#.######..#", "#.........#",
             "###########", "..#.#......", "..##.......", "..#........", "..........."],
    "angle": ["...........", "........#..", ".......#...", "......#....", ".....#.....", "....#..#...",
              "...#....#..", "..#.....#..", ".#......#..", "###########", "..........."],
    "flow": ["...........", "...........", "...........", "#...#...#..", ".#...#...#.", "..#...#...#",
             ".#...#...#.", "#...#...#..", "...........", "...........", "..........."],
    "gradient": ["...........", "...........", "...........", "....##..###", ".#..##..###", "........###",
                 "...........", "#.........#", "###########", "#.........#", "..........."],
    "push": ["...........", "...#####...", ".##.....##.", "#....#....#", "....###....", "...#.#.#...",
             ".....#.....", ".....#.....", "...........", "#.#.#.#.#.#", "..........."],
    "align": ["...........", "...........", "...........", "..###.###..", "#.#.#.#.#.#", "..###.###..",
              "...........", "...........", "...........", "...........", "..........."],
    "texturing": ["###########", "#.#.#.#.#.#", "##.#.#.#.##", "#.#.#.#.###", "##.#.#.#.##", "#.#.#.#####",
                  "##.#.######", "#.#.#######", "##.########", "#.#########", "###########"],
})
GLYPHS["mirror_v"] =["".join(row[c] for row in GLYPHS["mirror_h"]) for c in range(N)]
# The eye, struck through: hide the interface. The eye's dots beside the
# stroke drop out so the stroke reads.
GLYPHS["hide_ui"] = ["".join("#" if r == c else "." if abs(r - c) == 1 else ch for c, ch in enumerate(row))
                     for r, row in enumerate(GLYPHS["compare"])]

# Production icon names that are the same glyph.
ALIASES = {"clear": "trash", "region": "capture", "snapshot": "save", "margin_band": "margin", "preset": "brush",
           "rotate": "redo", "rotation": "redo"}


def rows(name):
    """The glyph for an icon name, or None (then it stays Phosphor)."""
    return GLYPHS.get(ALIASES.get(name, name))


def _edges(size):
    return [round(i * size / N) for i in range(N + 1)]


DOTS_FROM = 1.5   # pixel density from which cells are dots (D's fill_for)
DOT = 0.86        # a dot's diameter, as a share of its cell


def dotted(dpr, side=None):
    """Dots or whole cells: by pixel density when it is known, otherwise by
    cell size (3 device px and up)."""
    if dpr is not None:
        return dpr >= DOTS_FROM
    return side / N >= 3.0


def render(glyph, w, h, color, dpr=None):
    """`glyph` drawn into a w x h device-pixel image, in `color`, for a
    screen at `dpr` (see dotted)."""
    img = QImage(max(1, w), max(1, h), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    side = min(w, h)
    ox, oy = (w - side) // 2, (h - side) // 2
    dots = dotted(dpr, side)
    p = QPainter(img)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.setRenderHint(QPainter.RenderHint.Antialiasing, dots)
    if dots:
        # Dots on an even pitch. Snapped cells of 2 and 3 px would give
        # dots of two sizes.
        cell = side / N
        d = cell * DOT
        for r, line in enumerate(glyph):
            for c, ch in enumerate(line):
                if ch == "#":
                    p.drawEllipse(QRectF(ox + (c + 0.5) * cell - d / 2, oy + (r + 0.5) * cell - d / 2, d, d))
        p.end()
        return img
    edges = _edges(side)
    for r, line in enumerate(glyph):
        y0, y1 = edges[r], edges[r + 1]
        for c, ch in enumerate(line):
            if ch == "#":
                x0, x1 = edges[c], edges[c + 1]
                p.fillRect(QRectF(ox + x0, oy + y0, x1 - x0, y1 - y0), QColor(color))
    p.end()
    return img


def paint(painter, rect, glyph, color):
    """Draw `glyph` into `rect` (logical) at the painter's pixel density."""
    dev = painter.device()
    dpr = dev.devicePixelRatioF() if dev is not None else 1.0
    w, h = round(rect.width() * dpr), round(rect.height() * dpr)
    img = render(glyph, w, h, color, dpr)
    img.setDevicePixelRatio(dpr)
    painter.drawImage(QRectF(rect.left(), rect.top(), w / dpr, h / dpr), img)
