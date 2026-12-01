"""CritOverlay's own icon family: 11 x 11 dot-matrix glyphs for the toolbar,
the Canvas HUD, the tool pickers and the panel headers.

Rendered to the exact device pixels a widget asks for. Cell edges are
snapped to whole device pixels (an 11-cell grid spread over the icon's
width), so every cell is crisp. Below 3 device pixels a cell is drawn
whole: at 22 px on a 1x screen the glyph is clean 2 px pixel art. From 3
px a cell is drawn as a round dot with a gap around it, which is where the
dot-matrix texture of the brand shows (1.5x screens and up).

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
    # Three round dots (a plus of five cells reads as a dot when small).
    "more": ["...........", "...........", "...........", "...........", ".#...#...#.", "###.###.###",
             ".#...#...#.", "...........", "...........", "...........", "..........."],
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

# Production icon names that are the same glyph.
ALIASES = {"clear": "trash", "region": "capture", "snapshot": "save", "margin_band": "margin", "preset": "brush"}


def rows(name):
    """The glyph for an icon name, or None (then it stays Phosphor)."""
    return GLYPHS.get(ALIASES.get(name, name))


def _edges(size):
    return [round(i * size / N) for i in range(N + 1)]


def render(glyph, w, h, color):
    """`glyph` drawn into a w x h device-pixel image, in `color`."""
    img = QImage(max(1, w), max(1, h), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    side = min(w, h)
    ox, oy = (w - side) // 2, (h - side) // 2
    edges = _edges(side)
    dots = side / N >= 3.0
    p = QPainter(img)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.setRenderHint(QPainter.RenderHint.Antialiasing, dots)
    for r, line in enumerate(glyph):
        y0, y1 = edges[r], edges[r + 1]
        for c, ch in enumerate(line):
            if ch != "#":
                continue
            x0, x1 = edges[c], edges[c + 1]
            cell = QRectF(ox + x0, oy + y0, x1 - x0, y1 - y0)
            if dots:
                g = cell.width() * 0.09
                p.drawEllipse(cell.adjusted(g, g, -g, -g))
            else:
                p.fillRect(cell, QColor(color))
    p.end()
    return img


def paint(painter, rect, glyph, color):
    """Draw `glyph` into `rect` (logical) at the painter's pixel density."""
    dev = painter.device()
    dpr = dev.devicePixelRatioF() if dev is not None else 1.0
    w, h = round(rect.width() * dpr), round(rect.height() * dpr)
    img = render(glyph, w, h, color)
    img.setDevicePixelRatio(dpr)
    painter.drawImage(QRectF(rect.left(), rect.top(), w / dpr, h / dpr), img)
