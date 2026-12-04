"""Crit Library studies (lab only): the interface and on-canvas designs for
the library of critique instruments and notes (issue #37), in the D /
Technical Instrument language.

- Glyphs: candidates for the Library tool, the Proportion instrument, the
  crit note and the five disciplines, in the 11 x 11 dot-matrix family.
- Library panel: three ways to browse built-in, user and shared entries.
- Proportion on the canvas: three treatments of the same measured span
  (rod, caliper, frame), each with its handles and readout while selected.
- Crit notes on the canvas: tag, code pin and zone stamps, and the margin
  legend that explains them in an export.
- Editing: the Proportion panel (canon, equal parts, ratio) and the note
  editor, because user entries are first-class.
- In context: the system over a clay figure, toolbar above, panel open.

Everything is painted from the palette in use, except annotation colors,
which come from palettes.py as on the real canvas. Entries come from the
real library (crit_overlay.library_builtin), so wording is what ships.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QLabel

from crit_overlay import library as lib
from crit_overlay import library_builtin, palettes

from . import applied
from . import instrument as ins
from . import micrographics as mg
from .applied import Panel, chrome, mono, sans, text
from .layout import Plate, card

MARK = palettes.get("amber", 400)
MARK_INK = "#1F1E1C"            # text on the annotation color (as the markers' numbers)
PAPER = "#F6F3EC"               # label pills over artwork

# -- glyphs ----------------------------------------------------------------------------------

GLYPHS = {
    # Two index cards, the front one ruled: the library.
    "library": ["..#########", "..#.......#", "#########.#", "#.......#.#", "#.#####.#.#", "#.......#.#",
                "#.####..#.#", "#.......###", "#.#####.#..", "#.......#..", "#########.."],
    # A measuring rod with alternating units, jaws at both ends.
    "proportion": ["#####......", "..#........", "..#####....", "..#........", "..###......", "..#........",
                   "..#####....", "..#........", "..###......", "..#........", "#####......"],
    # The canvas rod itself: alternating solid and open units between jaws,
    # dotted lines running across (candidate).
    "proportion_rod": ["#####......", ".###.......", ".###.#.#.#.", ".#.#.......", ".#.#.#.#.#.", ".###.......",
                       ".###.#.#.#.", ".#.#.......", ".#.#.#.#.#.", ".###.......", "#####......"],
    # A rod beside a figure (candidate).
    "proportion_fig": ["###.....#..", ".#.....###.", ".##.....#..", ".#....#####", ".###...###.", ".#.....###.",
                       ".##....#.#.", ".#.....#.#.", ".###...#.#.", ".#.....#.#.", "###...##.##"],
    # A speech tag with a tail: a crit note.
    "note": ["###########", "#.........#", "#.##.####.#", "#.........#", "#.######..#", "#.........#",
             "###########", "..#.#......", "..##.......", "..#........", "..........."],
    "anatomy": ["....###....", "....###....", ".....#.....", "..#######..", ".#..###..#.", "#...###...#",
                "....###....", "....#.#....", "...#...#...", "...#...#...", "..##...##.."],
    "modeling": [".....#.....", "...##.##...", ".##.....##.", "#.........#", "#.##...##.#", "#...#.#...#",
                 "#....#....#", "#....#....#", "#....#....#", ".##..#..##.", "...#####..."],
    "texturing": ["###########", "#.#.#.#.#.#", "##.#.#.#.##", "#.#.#.#.###", "##.#.#.####", "#.#.#.#####",
                  "##.#.######", "#.#.#######", "##.########", "#.#########", "###########"],
    "lighting": [".....#.....", ".#...#...#.", "..#.....#..", "....###....", "...#####...", "##.#####.##",
                 "...#####...", "....###....", "..#.....#..", ".#...#...#.", ".....#....."],
    "composition": ["###########", "#...#..#..#", "#...#.###.#", "#...#.###.#", "#####.###.#", "#...#..#..#",
                    "#...#..#..#", "###########", "#...#..#..#", "#...#..#..#", "###########"],
    "general": [".....#.....", ".#...#...#.", "..#..#..#..", "...#####...", ".....#.....", "###########",
                ".....#.....", "...#####...", "..#..#..#..", ".#...#...#.", ".....#....."],
}
for _name, _rows in GLYPHS.items():
    ins.GLYPHS11.setdefault(_name, _rows)

DISCIPLINES = ("anatomy", "modeling", "texturing", "lighting", "composition")


def glyph(p, rect, name, color):
    mg.draw_matrix(p, rect, GLYPHS[name], color, fill=ins.fill_for(_dpr(p)))


def _dpr(p):
    dev = p.device()
    return dev.devicePixelRatioF() if dev is not None else 2.0


def _ht(p, rect, pitch, ink):
    """The lab's halftone at a dot pitch (it takes a column count)."""
    mg.halftone(p, rect, max(2, int(rect.width() / pitch)), ink)


def _entry(eid):
    # The studies draw format 1's proportions: those first, as a live
    # instrument preset can share an id with one ("figure-8").
    return next(e for e in library_builtin.LEGACY_PROPORTIONS + library_builtin.ENTRIES if e["id"] == eid)


def _fm(font):
    return QFontMetricsF(font)


# -- stand-in artwork (original, drawn here) -------------------------------------------------

_ART = {}


def _studio(q, w, h):
    bg = QRadialGradient(QPointF(w * 0.5, h * 0.42), max(w, h) * 0.75)
    bg.setColorAt(0, QColor("#6b6d72"))
    bg.setColorAt(1, QColor("#2b2c30"))
    q.fillRect(QRectF(0, 0, w, h), bg)


def figure_path(cx, top, u):
    """A clay mannequin about 7.9 heads tall, from crown `top`, head
    height `u`. Slightly short in the leg on purpose: the instrument shows
    it."""
    path = QPainterPath()
    path.addEllipse(QPointF(cx, top + 0.5 * u), 0.36 * u, 0.5 * u)
    path.addRect(QRectF(cx - 0.17 * u, top + 0.85 * u, 0.34 * u, 0.45 * u))
    torso = QPainterPath(QPointF(cx - 0.95 * u, top + 1.32 * u))
    torso.cubicTo(cx - 0.4 * u, top + 1.18 * u, cx + 0.4 * u, top + 1.18 * u, cx + 0.95 * u, top + 1.32 * u)
    torso.cubicTo(cx + 0.9 * u, top + 2.2 * u, cx + 0.58 * u, top + 2.7 * u, cx + 0.62 * u, top + 2.95 * u)
    torso.cubicTo(cx + 0.75 * u, top + 3.3 * u, cx + 0.84 * u, top + 3.6 * u, cx + 0.78 * u, top + 3.85 * u)
    torso.lineTo(cx, top + 4.05 * u)
    torso.lineTo(cx - 0.78 * u, top + 3.85 * u)
    torso.cubicTo(cx - 0.84 * u, top + 3.6 * u, cx - 0.75 * u, top + 3.3 * u, cx - 0.62 * u, top + 2.95 * u)
    torso.cubicTo(cx - 0.58 * u, top + 2.7 * u, cx - 0.9 * u, top + 2.2 * u, cx - 0.95 * u, top + 1.32 * u)
    path.addPath(torso)

    def limb(points):
        # points: (x, y, half width) along the limb
        left, right = [], []
        for i, (x, y, hw) in enumerate(points):
            a = points[max(0, i - 1)]
            b = points[min(len(points) - 1, i + 1)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            n = math.hypot(dx, dy) or 1
            nx, ny = -dy / n, dx / n
            left.append(QPointF(x + nx * hw, y + ny * hw))
            right.append(QPointF(x - nx * hw, y - ny * hw))
        lp = QPainterPath(left[0])
        for pt in left[1:]:
            lp.lineTo(pt)
        for pt in reversed(right):
            lp.lineTo(pt)
        lp.closeSubpath()
        return lp

    for s in (-1, 1):
        path.addPath(limb([(cx + s * 0.42 * u, top + 3.7 * u, 0.36 * u), (cx + s * 0.42 * u, top + 5.0 * u, 0.3 * u),
                           (cx + s * 0.4 * u, top + 5.75 * u, 0.22 * u), (cx + s * 0.38 * u, top + 6.8 * u, 0.2 * u),
                           (cx + s * 0.36 * u, top + 7.6 * u, 0.12 * u)]))
        path.addEllipse(QRectF(cx + s * 0.36 * u - (0.1 if s > 0 else 0.42) * u, top + 7.55 * u, 0.52 * u, 0.32 * u))
        path.addPath(limb([(cx + s * 0.9 * u, top + 1.42 * u, 0.2 * u), (cx + s * 1.1 * u, top + 2.4 * u, 0.17 * u),
                           (cx + s * 1.17 * u, top + 3.05 * u, 0.15 * u), (cx + s * 1.24 * u, top + 4.0 * u, 0.11 * u)]))
        path.addEllipse(QPointF(cx + s * 1.26 * u, top + 4.3 * u), 0.14 * u, 0.3 * u)
    # One outline: union the parts so no seams show inside the figure.
    out = QPainterPath()
    out.setFillRule(Qt.FillRule.WindingFill)
    for poly in path.toSubpathPolygons():
        part = QPainterPath()
        part.addPolygon(poly)
        part.closeSubpath()
        out = out.united(part)
    return out


def figure_art(w, h):
    """A clay figure in a 3D viewport, cached per size. Head height and
    position are returned so the instruments can be fitted to it."""
    key = ("figure", w, h)
    if key not in _ART:
        img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        _studio(q, w, h)
        u = h * 0.86 / 7.9
        top, cx = h * 0.06, w * 0.5
        shadow = QRadialGradient(QPointF(cx, top + 7.88 * u), 1.4 * u)
        shadow.setColorAt(0, QColor(0, 0, 0, 120))
        shadow.setColorAt(1, QColor(0, 0, 0, 0))
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(shadow)
        q.drawEllipse(QPointF(cx, top + 7.88 * u), 1.5 * u, 0.3 * u)
        path = figure_path(cx, top, u)
        clay = QLinearGradient(QPointF(cx - 1.3 * u, top), QPointF(cx + 1.3 * u, top + 2 * u))
        clay.setColorAt(0, QColor("#d9cfc4"))
        clay.setColorAt(0.55, QColor("#a99d92"))
        clay.setColorAt(1, QColor("#6c635c"))
        q.setBrush(clay)
        q.drawPath(path)
        q.setPen(QPen(QColor(255, 248, 238, 70), 1.2))
        q.setBrush(Qt.BrushStyle.NoBrush)
        q.drawPath(path)
        q.end()
        _ART[key] = (img, u, top, cx)
    return _ART[key]


def prop_art(w, h):
    """A worn wooden crate with steel corners, three-quarter view."""
    key = ("prop", w, h)
    if key not in _ART:
        img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        q = QPainter(img)
        q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        _studio(q, w, h)
        s = min(w, h) * 0.5
        ox, oy = w * 0.5 - s * 0.6, h * 0.32
        front = [QPointF(ox, oy + s * 0.25), QPointF(ox + s * 0.8, oy + s * 0.45), QPointF(ox + s * 0.8, oy + s * 1.2),
                 QPointF(ox, oy + s * 1.0)]
        side = [front[1], QPointF(ox + s * 1.35, oy + s * 0.2), QPointF(ox + s * 1.35, oy + s * 0.92), front[2]]
        top = [front[0], QPointF(ox + s * 0.55, oy), side[1], front[1]]
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(QColor(0, 0, 0, 90))
        q.drawEllipse(QPointF(ox + s * 0.7, oy + s * 1.18), s * 0.85, s * 0.12)
        for poly, c in ((front, "#8a6a48"), (side, "#6a4f36"), (top, "#a58260")):
            path = QPainterPath(poly[0])
            for pt in poly[1:]:
                path.lineTo(pt)
            path.closeSubpath()
            q.setBrush(QColor(c))
            q.drawPath(path)
        q.setPen(QPen(QColor(40, 28, 18, 120), 1.4))
        for k in (1, 2, 3):   # planks
            t = k / 4
            q.drawLine(QPointF(front[0].x(), front[0].y() + (front[3].y() - front[0].y()) * t),
                       QPointF(front[1].x(), front[1].y() + (front[2].y() - front[1].y()) * t))
            q.drawLine(QPointF(side[0].x(), side[0].y() + (side[3].y() - side[0].y()) * t),
                       QPointF(side[1].x(), side[1].y() + (side[2].y() - side[1].y()) * t))
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(QColor("#70757b"))
        for c in (front[0], front[1], front[2], front[3], side[1], side[2], top[1]):
            q.drawRoundedRect(QRectF(c.x() - 7, c.y() - 7, 14, 14), 3, 3)
        q.setBrush(QColor(236, 220, 196, 150))   # edge wear on the exposed corners
        for c in (front[1], side[1], top[1]):
            q.drawEllipse(c, 5, 3)
        q.end()
        _ART[key] = (img, front, side, top)
    return _ART[key]


# -- on-canvas instruments -------------------------------------------------------------------

def _pill(p, x, y, label, font, fill, ink, right=True, pad=5, h=15):
    """A label capsule anchored at its left (or right) middle."""
    w = _fm(font).horizontalAdvance(label) + 2 * pad
    r = QRectF(x if right else x - w, y - h / 2, w, h)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(fill))
    p.drawRoundedRect(r, h / 2 if h < 18 else 4, h / 2 if h < 18 else 4)
    p.setFont(font)
    p.setPen(QColor(ink))
    p.drawText(r, Qt.AlignmentFlag.AlignCenter, label)
    return r


def _dots(p, a, b, color, spacing=4.2, radius=1.05):
    path = QPainterPath(a)
    path.lineTo(b)
    mg.dotted_path(p, path, spacing, radius, color)


def _handle(p, c, square=False):
    p.setPen(QPen(QColor("#1F1E1C"), 1.2))
    p.setBrush(QColor("#FFFFFF"))
    if square:
        p.drawRect(QRectF(c.x() - 4, c.y() - 4, 8, 8))
    else:
        p.drawEllipse(c, 4.5, 4.5)


def _readout(p, at, parts, right=True):
    """The selected instrument's readout: mono caps in a dark capsule."""
    f = mono(9, QFont.Weight.DemiBold, 0.6)
    return _pill(p, at.x(), at.y(), "  ·  ".join(parts), f, "#1F1E1C", "#F3F1EC", right, pad=7, h=18)


def rod(p, x, top, bottom, entry, extent=0.0, color=MARK, selected=False, unit_labels=True, landmarks=True,
        segments=None, mirror_axis=None):
    """Study P1, the rod: alternating units like a surveyor's rod, numbered
    in mono, dotted cross lines over the subject at every division and
    landmark labels at their far end. Jaws at both ends are the handles.

    mirror_axis: the view is mirrored about this x. Geometry flips with the
    image (it stays on the features it measures); labels are drawn in a
    second pass at the flipped anchors, upright and reading forwards, on
    the side they now face."""
    segs = segments or entry["segments"]
    bounds = lib.boundaries(segs)
    total = sum(segs)
    L = bottom - top
    w = 12
    c = QColor(color)
    faint = QColor(color)
    faint.setAlphaF(0.22)
    mirrored = mirror_axis is not None

    def fx(v):
        return 2 * mirror_axis - v if mirrored else v

    labels = []   # (kind, x, y, data) in unmirrored coordinates
    p.save()
    if mirrored:
        p.translate(2 * mirror_axis, 0)
        p.scale(-1, 1)
    for i in range(len(segs)):
        y0, y1 = top + L * bounds[i], top + L * bounds[i + 1]
        cell = QRectF(x - w, y0, w, y1 - y0)
        p.setPen(QPen(c, 1.2))
        p.setBrush(c if i % 2 == 0 else faint)
        p.drawRect(cell)
        if unit_labels and cell.height() > 12:
            labels.append(("num", x - w / 2, (y0 + y1) / 2, (i, len(segs))))
    if extent > 0:
        line = QColor(color)
        line.setAlphaF(0.85)
        for b in bounds[1:-1]:
            y = top + L * b
            _dots(p, QPointF(x + 4, y), QPointF(x + extent, y), line)
    if landmarks:
        for m in entry.get("marks", []):
            y = top + L * (m["at"] / total)
            p.setPen(QPen(c, 1.6))
            p.drawLine(QPointF(x - w - 4, y), QPointF(x + 4, y))
            if extent > 0:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c)
                p.drawEllipse(QPointF(x + extent, y), 2.2, 2.2)
                labels.append(("mark", x + extent + 6, y, m["label"]))
    p.setPen(QPen(c, 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
    for y in (top, bottom):
        p.drawLine(QPointF(x - w - 7, y), QPointF(x + 7, y))
    p.restore()
    # The label pass: never mirrored.
    num = mono(9, QFont.Weight.Bold, 0)
    f = sans(10, QFont.Weight.DemiBold)
    for kind, lx, ly, data in labels:
        if kind == "num":
            i, n = data
            p.setFont(num)
            p.setPen(QColor(MARK_INK) if i % 2 == 0 else QColor(PAPER))
            p.drawText(QRectF(fx(lx) - 10, ly - 8, 20, 16), Qt.AlignmentFlag.AlignCenter, str(i + 1) if n > 1 else "1")
        else:
            _pill(p, fx(lx), ly, data, f, PAPER, MARK_INK, right=not mirrored)
    if selected:
        for y in (top, bottom):
            _handle(p, QPointF(fx(x - w / 2), y))
        if extent > 0:
            _handle(p, QPointF(fx(x + extent), top + L * bounds[1] if len(bounds) > 2 else top), square=True)
        unit = L / total
        _readout(p, QPointF(fx(x - w - 7), top - 16), [entry["name"].split(",")[0].upper(),
                                                         f"{total:g} {(entry.get('unit') or 'part').upper()}S",
                                                         f"1 = {unit:.0f} PX"], right=not mirrored)


def caliper(p, x, top, bottom, entry, color=MARK, selected=False):
    """Study P2, the caliper: a thin spine with long ticks at units and
    short ones at halves; unit numbers between the spine and the subject,
    landmarks on the outer side. Nothing crosses the subject."""
    segs = entry["segments"]
    bounds = lib.boundaries(segs)
    total = sum(segs)
    L = bottom - top
    c = QColor(color)
    p.setPen(QPen(c, 1.6))
    p.drawLine(QPointF(x, top), QPointF(x, bottom))
    num = mono(8, QFont.Weight.DemiBold, 0)
    for i, b in enumerate(bounds):
        y = top + L * b
        p.setPen(QPen(c, 1.6))
        p.drawLine(QPointF(x - 12, y), QPointF(x, y))
        if i < len(segs):
            mid = top + L * (bounds[i] + bounds[i + 1]) / 2
            p.setPen(QPen(c, 1.1))
            p.drawLine(QPointF(x - 6, mid), QPointF(x, mid))
            p.setFont(num)
            p.setPen(c)
            p.drawText(QRectF(x + 4, mid - 7, 20, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       f"{i + 1:02d}")
    f = mono(9, QFont.Weight.DemiBold, 0.5)
    for m in entry.get("marks", []):
        y = top + L * (m["at"] / total)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawEllipse(QPointF(x, y), 2.6, 2.6)
        p.setFont(f)
        label = m["label"].upper()
        lw = _fm(f).horizontalAdvance(label)
        p.setPen(c)
        p.drawText(QPointF(x - 16 - lw, y + 3.5), label)
    if selected:
        for y in (top, bottom):
            _handle(p, QPointF(x, y))
        _readout(p, QPointF(x - 12, top - 16), [f"{total:g} H", f"1 H = {L / total:.0f} PX"])


def frame(p, r, segments, across, color=MARK, selected=False, label="THIRDS"):
    """Study P3, the frame: a box fitted to a subject, divided on both axes
    by any ratios, with technical dimension lines outside it."""
    c = QColor(color)
    line = QColor(color)
    line.setAlphaF(0.9)
    for b in lib.boundaries(across)[1:-1]:
        x = r.left() + r.width() * b
        _dots(p, QPointF(x, r.top()), QPointF(x, r.bottom()), line)
    for b in lib.boundaries(segments)[1:-1]:
        y = r.top() + r.height() * b
        _dots(p, QPointF(r.left(), y), QPointF(r.right(), y), line)
    p.setPen(QPen(c, 1.6))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(r)
    # dimension lines: across above, segments at the left
    f = mono(9, QFont.Weight.DemiBold, 0.2)
    p.setFont(f)
    y = r.top() - 12
    xs = [r.left() + r.width() * b for b in lib.boundaries(across)]
    p.setPen(QPen(c, 1))
    p.drawLine(QPointF(xs[0], y), QPointF(xs[-1], y))
    for x in xs:
        p.drawLine(QPointF(x, y - 4), QPointF(x, y + 4))
    for i, v in enumerate(across):
        p.drawText(QRectF(xs[i], y - 16, xs[i + 1] - xs[i], 12), Qt.AlignmentFlag.AlignCenter, f"{v:g}")
    x = r.left() - 12
    ys = [r.top() + r.height() * b for b in lib.boundaries(segments)]
    p.drawLine(QPointF(x, ys[0]), QPointF(x, ys[-1]))
    for yy in ys:
        p.drawLine(QPointF(x - 4, yy), QPointF(x + 4, yy))
    for i, v in enumerate(segments):
        p.drawText(QRectF(x - 40, ys[i], 34, ys[i + 1] - ys[i]),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"{v:g}")
    if selected:
        for pt in (r.topLeft(), r.topRight(), r.bottomLeft(), r.bottomRight()):
            _handle(p, pt, square=True)
        _readout(p, QPointF(r.left(), r.bottom() + 16), [label, f"W : H  {r.width() / r.height():.2f}"])


# -- crit notes on the canvas ----------------------------------------------------------------

def _tile(p, c, entry, color=MARK, r=11.0, ring=False):
    """The note's anchor: a disc in the annotation color with the
    discipline glyph in dark ink, like the numbered markers."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(c, r, r)
    if ring:
        p.setPen(QPen(QColor(PAPER), 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(c, r + 2, r + 2)
    g = r * 1.15
    glyph(p, QRectF(c.x() - g / 2, c.y() - g / 2, g, g), entry["glyph"], MARK_INK)


def note_tag(p, anchor, label_at, entry, color=MARK, selected=False):
    """N1, the tag: anchor disc, an elbow leader, and a two-part label:
    the code on the annotation color, the title on paper."""
    _tile(p, anchor, entry, color)
    elbow = QPointF(label_at.x() - 10 if label_at.x() > anchor.x() else label_at.x() + 10, label_at.y())
    p.setPen(QPen(QColor(color), 1.4))
    p.drawLine(anchor, QPointF(elbow.x(), label_at.y()) if abs(anchor.y() - label_at.y()) > 2 else elbow)
    p.drawLine(elbow, label_at)
    code_f = mono(10, QFont.Weight.Bold, 0.4)
    title_f = sans(12, QFont.Weight.DemiBold)
    cw = _fm(code_f).horizontalAdvance(entry["code"]) + 12
    tw = _fm(title_f).horizontalAdvance(entry["name"]) + 14
    right = label_at.x() >= anchor.x()
    x = label_at.x() if right else label_at.x() - cw - tw
    box = QRectF(x, label_at.y() - 11, cw + tw, 22)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(PAPER))
    p.drawRoundedRect(box, 4, 4)
    code = QPainterPath()
    code.addRoundedRect(QRectF(box.left(), box.top(), cw + 4, box.height()), 4, 4)
    p.setBrush(QColor(color))
    p.drawRect(QRectF(box.left() + cw - 2, box.top(), 6, box.height()))
    p.drawPath(code)
    p.setFont(code_f)
    p.setPen(QColor(MARK_INK))
    p.drawText(QRectF(box.left(), box.top(), cw, box.height()), Qt.AlignmentFlag.AlignCenter, entry["code"])
    p.setFont(title_f)
    p.drawText(QRectF(box.left() + cw + 2, box.top(), tw, box.height()), Qt.AlignmentFlag.AlignCenter, entry["name"])
    if selected:
        _handle(p, anchor)
        _handle(p, QPointF(box.right(), box.center().y()), square=True)
    return box


def note_pin(p, anchor, entry, color=MARK, up=True):
    """N2, the code pin: a compact capsule with the code; the title and the
    explanation live in the margin legend. For dense draw-overs."""
    end = QPointF(anchor.x() + 14, anchor.y() + (-18 if up else 18))
    p.setPen(QPen(QColor(color), 1.4))
    p.drawLine(anchor, end)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(anchor, 3, 3)
    f = mono(10, QFont.Weight.Bold, 0.4)
    w = _fm(f).horizontalAdvance(entry["code"]) + 30
    box = QRectF(end.x(), end.y() - 10, w, 20)
    p.drawRoundedRect(box, 10, 10)
    glyph(p, QRectF(box.left() + 6, box.top() + 4, 12, 12), entry["glyph"], MARK_INK)
    p.setFont(f)
    p.setPen(QColor(MARK_INK))
    p.drawText(QRectF(box.left() + 20, box.top(), w - 24, box.height()), Qt.AlignmentFlag.AlignCenter, entry["code"])
    return box


def note_zone(p, path, anchor, label_at, entry, color=MARK):
    """N3, the zone: an area the note is about (where wear belongs, a
    region of competing detail), dotted and hatched, with its tag anchored
    on its edge."""
    p.save()
    p.setClipPath(path)
    hatch = QColor(color)
    hatch.setAlphaF(0.55)
    p.setPen(QPen(hatch, 1.1))
    br = path.boundingRect()
    step = 7
    k = -br.height()
    while k < br.width():
        p.drawLine(QPointF(br.left() + k, br.bottom()), QPointF(br.left() + k + br.height(), br.top()))
        k += step
    p.restore()
    mg.dotted_path(p, path, 4.5, 1.25, color)
    return note_tag(p, anchor, label_at, entry, color)


def legend(p, r, entries, pal_ink="#2a2826", muted="#5f5a54", cols=2, color=MARK):
    """The margin legend: every note on the image with its full
    explanation, so an export stands alone. Painted on the margin color."""
    head = mono(9, QFont.Weight.DemiBold, 1.0)
    p.setFont(head)
    p.setPen(QColor(pal_ink))
    p.drawText(QPointF(r.left(), r.top() + 10), "CRIT NOTES")
    hw = _fm(head).horizontalAdvance("CRIT NOTES")
    count = f"{len(entries):02d}"
    p.drawText(QPointF(r.right() - _fm(head).horizontalAdvance(count), r.top() + 10), count)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(muted))
    x = r.left() + hw + 10
    while x < r.right() - 26:
        p.drawEllipse(QPointF(x, r.top() + 6.5), 0.8, 0.8)
        x += 4
    gap = 18
    cw = (r.width() - gap * (cols - 1)) / cols
    title_f = sans(11, QFont.Weight.DemiBold)
    code_f = mono(9, QFont.Weight.Bold, 0.3)
    body_f = sans(10)
    # Row by row, in reading order: TX-01, TX-02 / TX-03, TX-04.
    row_top, row_bottom = r.top() + 24, r.top() + 24
    for i, e in enumerate(entries):
        col = i % cols
        if col == 0:
            row_top = row_bottom
        cx, cy = r.left() + col * (cw + gap), row_top
        _tile(p, QPointF(cx + 8, cy + 8), e, color, r=8)
        p.setFont(code_f)
        p.setPen(QColor(pal_ink))
        p.drawText(QPointF(cx + 22, cy + 12), e["code"])
        p.setFont(title_f)
        p.drawText(QPointF(cx + 22 + _fm(code_f).horizontalAdvance(e["code"]) + 8, cy + 12), e["name"])
        p.setFont(body_f)
        p.setPen(QColor(muted))
        box = QRectF(cx + 22, cy + 18, cw - 22, 200)
        used = p.boundingRect(box, int(Qt.TextFlag.TextWordWrap), e["body"])
        p.drawText(box, int(Qt.TextFlag.TextWordWrap), e["body"])
        row_bottom = max(row_bottom, used.bottom() + 12)


# -- panels ----------------------------------------------------------------------------------

def _search(p, r, pal, hint, count):
    p.setPen(QPen(QColor(pal.border), 1))
    p.setBrush(QColor(pal.surface_alt))
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
    mg.draw_matrix(p, QRectF(r.left() + 8, r.center().y() - 5, 10, 10),
                   [".###.", "#...#", "#...#", ".###.", "....#"], pal.ink_subtle)
    text(p, r.left() + 24, r.center().y() + 4, hint, sans(11), pal.ink_subtle)
    text(p, r.right() - 30, r.center().y() + 4, count, mono(9), pal.ink_subtle, Qt.AlignmentFlag.AlignRight, 22)


def _disc_chips(p, r, pal, current, with_all=True, labels=False):
    names = (("all",) if with_all else ()) + DISCIPLINES
    n = len(names)
    w = (r.width() - 3 * (n - 1)) / n
    for i, name in enumerate(names):
        b = QRectF(r.left() + i * (w + 3), r.top(), w, r.height())
        on = name == current
        p.setPen(QPen(QColor(pal.active if on else pal.border), 1))
        p.setBrush(QColor(pal.active) if on else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(b.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        ink = pal.active_ink if on else pal.ink
        if name == "all":
            text(p, b.left(), b.center().y() + 4, "All", sans(11), ink, Qt.AlignmentFlag.AlignCenter, w)
        else:
            glyph(p, QRectF(b.center().x() - 7, b.center().y() - 7 - (5 if labels else 0), 14, 14), name, ink)
            if labels:
                short = {"anatomy": "ANAT", "modeling": "MODL", "texturing": "TEXR", "lighting": "LGHT",
                         "composition": "COMP"}[name]
                text(p, b.left(), b.bottom() - 5, short, mono(7), ink, Qt.AlignmentFlag.AlignCenter, w)


def _rod_thumb(p, r, entry, ink, faint):
    """An instrument as a small dot-drawn specimen (like the guide thumbs)."""
    if entry["layout"] == "frame":
        box = r.adjusted(4, 4, -4, -4)
        for b in lib.boundaries(entry["across"])[1:-1]:
            x = box.left() + box.width() * b
            _dots(p, QPointF(x, box.top()), QPointF(x, box.bottom()), faint, 2.6, 0.6)
        for b in lib.boundaries(entry["segments"])[1:-1]:
            y = box.top() + box.height() * b
            _dots(p, QPointF(box.left(), y), QPointF(box.right(), y), faint, 2.6, 0.6)
        p.setPen(QPen(QColor(ink), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(box)
        return
    bounds = lib.boundaries(entry["segments"])
    top, bottom = r.top() + 3, r.bottom() - 3
    x = r.left() + r.width() * 0.32
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(len(bounds) - 1):
        y0, y1 = top + (bottom - top) * bounds[i], top + (bottom - top) * bounds[i + 1]
        p.setBrush(QColor(ink) if i % 2 == 0 else QColor(faint))
        p.drawRect(QRectF(x - 2.5, y0, 5, max(0.8, y1 - y0 - 0.6)))
    total = sum(entry["segments"])
    for m in entry.get("marks", []):
        y = top + (bottom - top) * m["at"] / total
        _dots(p, QPointF(x + 4, y), QPointF(r.right() - 3, y), faint, 2.6, 0.55)


def _row(p, r, pal, lead, title, meta, on=False, badge=None):
    if on:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.active))
        p.drawRoundedRect(r, 5, 5)
    ink = pal.active_ink if on else pal.ink
    lead(QRectF(r.left() + 6, r.top() + 4, r.height() - 8, r.height() - 8), ink)
    text(p, r.left() + r.height() + 4, r.center().y() + 4, title, sans(11), ink)
    if badge:
        f = mono(7, QFont.Weight.DemiBold, 0.8)
        bw = _fm(f).horizontalAdvance(badge) + 10
        b = QRectF(r.right() - bw - 6 - (_fm(mono(9)).horizontalAdvance(meta) + 8 if meta else 0),
                   r.center().y() - 6.5, bw, 13)
        p.setPen(QPen(QColor(pal.active_ink if on else pal.border_strong), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(b, 6.5, 6.5)
        text(p, b.left(), b.center().y() + 3, badge, f, ink if on else pal.ink_muted, Qt.AlignmentFlag.AlignCenter, bw)
    if meta:
        text(p, r.right() - 66, r.center().y() + 4, meta, mono(9), pal.active_ink if on else pal.ink_subtle,
             Qt.AlignmentFlag.AlignRight, 60)


def _buttons(p, r, pal, labels, primary=None):
    f = sans(11)
    x = r.left()
    for lab in labels:
        w = _fm(f).horizontalAdvance(lab) + 22
        b = QRectF(x, r.top(), w, r.height())
        on = lab == primary
        p.setPen(QPen(QColor(pal.active if on else pal.border), 1))
        p.setBrush(QColor(pal.active) if on else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(b.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        text(p, b.left(), b.center().y() + 4, lab, f, pal.active_ink if on else pal.ink, Qt.AlignmentFlag.AlignCenter,
             w)
        x += w + 6


def _note_lead(p, entry, pal):
    def lead(box, ink):
        c = box.center()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(MARK))
        p.drawEllipse(c, box.height() / 2, box.height() / 2)
        g = box.height() * 0.62
        glyph(p, QRectF(c.x() - g / 2, c.y() - g / 2, g, g), entry["glyph"], MARK_INK)
    return lead


def library_index(s, w, current="texturing"):
    """L1, the index: search, discipline chips, instruments as dot-drawn
    specimens, notes as coded rows, a badge for what is yours or shared,
    and the commands that make the library the user's own."""
    P = s.pal
    pn = Panel(s, w, "Crit Library", "003.1", "library")
    pn.add(28, lambda p, r: _search(p, r, P, "Search notes and instruments", "47"))
    pn.add(26, lambda p, r: _disc_chips(p, r, P, current))
    pn.caption("Instruments  ·  proportion")
    inst = [("figure-8", "8 H", None, True), ("figure-7-5", "7.5 H", None, False),
            ("frame-thirds", "3 × 3", None, False), ("equal", "5", "YOURS", False)]
    for eid, meta, badge, on in inst:
        e = lib.normalize(_entry(eid))
        name = "Equal parts, 5" if eid == "equal" else e["name"]
        pn.add(28, lambda p, r, e=e, name=name, meta=meta, badge=badge, on=on: _row(
            p, r, P, lambda box, ink, e=e: _rod_thumb(p, box, e, ink, P.ink_subtle), name, meta, on, badge), gap=2)
    pn.caption(f"Notes  ·  {current}")
    if current == "anatomy":
        notes = [("an-gesture", None), ("an-balance", None), ("an-landmarks", "EDITED"), ("an-proportion", None),
                 ("an-extremities", None)]
        mine = ("Neck too long for the canon", "AN-07")
    else:
        notes = [("tx-wear-reason", None), ("tx-edge-wear", "EDITED"), ("tx-grime-gravity", None),
                 ("tx-history", None), ("tx-materials", None)]
        mine = ("Rust needs a source", "TX-08")
    for eid, badge in notes:
        e = _entry(eid)
        pn.add(26, lambda p, r, e=e, badge=badge: _row(p, r, P, _note_lead(p, e, P), e["name"], e["code"],
                                                        badge=badge), gap=2)
    pn.add(26, lambda p, r: _row(p, r, P, _note_lead(p, dict(_entry("tx-history"), glyph="note"), P),
                                 mine[0], mine[1], badge="YOURS"), gap=2)
    pn.rule()
    pn.add(26, lambda p, r: _buttons(p, r, P, ("New note", "Edit", "Duplicate")))
    return pn


def library_drawer(s, w, current="texturing"):
    """L2, the specimen drawer: everything as tiles. Instruments as dot
    specimens, notes as cards led by their code."""
    P = s.pal
    pn = Panel(s, w, "Crit Library", "003.1", "library")
    pn.add(34, lambda p, r: _disc_chips(p, r, P, current, labels=True))
    pn.caption("Instruments")

    def tiles(p, r):
        ids = ("figure-8", "head-loomis", "thirds", "frame-golden")
        tw = (r.width() - 3 * 6) / 4
        for i, eid in enumerate(ids):
            e = lib.normalize(_entry(eid))
            b = QRectF(r.left() + i * (tw + 6), r.top(), tw, 44)
            on = i == 0
            p.setPen(QPen(QColor(P.active if on else P.border_strong), 2 if on else 1))
            p.setBrush(QColor(P.surface_alt))
            p.drawRoundedRect(b, 4, 4)
            _rod_thumb(p, b.adjusted(10, 3, -10, -3), e, P.ink, P.ink_subtle)
            short = {"figure-8": "8 heads", "head-loomis": "Head", "thirds": "Thirds", "frame-golden": "Golden"}[eid]
            text(p, b.left(), b.bottom() + 12, short, sans(9, QFont.Weight.DemiBold if on else QFont.Weight.Normal),
                 P.ink if on else P.ink_muted)
    pn.add(58, tiles)
    pn.caption("Notes")

    def cards(p, r):
        ids = ("tx-wear-reason", "tx-edge-wear", "tx-grime-gravity", "tx-history", "tx-materials", "tx-tiling")
        cw = (r.width() - 6) / 2
        for i, eid in enumerate(ids):
            e = _entry(eid)
            b = QRectF(r.left() + (i % 2) * (cw + 6), r.top() + (i // 2) * 52, cw, 46)
            on = i == 0
            p.setPen(QPen(QColor(P.active if on else P.border), 2 if on else 1))
            p.setBrush(QColor(P.surface_alt) if not on else QColor(P.surface))
            p.drawRoundedRect(b, 5, 5)
            glyph(p, QRectF(b.right() - 20, b.top() + 6, 13, 13), e["glyph"], P.ink_subtle)
            text(p, b.left() + 8, b.top() + 18, e["code"], mono(12, QFont.Weight.Medium, 0.4), P.ink)
            p.setFont(sans(10))
            p.setPen(QColor(P.ink_muted))
            p.drawText(QRectF(b.left() + 8, b.top() + 22, b.width() - 14, 22),
                       int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignTop), e["name"])
    pn.add(52 * 3 - 6, cards)
    pn.rule()
    pn.add(26, lambda p, r: _buttons(p, r, P, ("New note", "Edit", "Duplicate")))
    return pn


def library_specimen(s, w):
    """L3, index and specimen: a compact list with the selected entry
    explained below it, exactly as it will be placed and as the legend will
    read. Nothing is placed blind."""
    P = s.pal
    pn = Panel(s, w, "Crit Library", "003.1", "library")
    pn.add(28, lambda p, r: _search(p, r, P, "wear", "04"))
    pn.add(26, lambda p, r: _disc_chips(p, r, P, "all"))
    rows = (("tx-wear-reason", True), ("tx-edge-wear", False), ("tx-detail-scale", False), ("tx-grime-gravity", False))
    pn.space(4)
    for eid, on in rows:
        e = _entry(eid)
        pn.add(26, lambda p, r, e=e, on=on: _row(p, r, P, _note_lead(p, e, P), e["name"], e["code"], on), gap=2)
    pn.rule()

    def specimen(p, r):
        e = _entry("tx-wear-reason")
        p.fillRect(r, QColor(P.surface_alt))
        p.setPen(QPen(QColor(P.border), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(r)
        p.save()
        p.setClipRect(r)
        ins_r = QRectF(r.left() + 10, r.top() + 10, r.width() - 20, 46)
        p.fillRect(ins_r, QColor("#3a3b3f"))
        _ht(p, ins_r, 3.2, "#8e8780")
        note_tag(p, QPointF(ins_r.left() + 26, ins_r.center().y()), QPointF(ins_r.left() + 58, ins_r.center().y()), e)
        p.restore()
        text(p, r.left() + 10, r.top() + 74, "TEXTURING  ·  BUILT IN", mono(8, QFont.Weight.DemiBold, 0.8),
             P.ink_subtle)
        p.setFont(sans(11))
        p.setPen(QColor(P.ink))
        p.drawText(QRectF(r.left() + 10, r.top() + 80, r.width() - 20, 80), int(Qt.TextFlag.TextWordWrap), e["body"])
    pn.add(158, specimen)
    pn.add(26, lambda p, r: _buttons(p, r, P, ("Place", "Edit", "Duplicate"), primary="Place"))
    return pn


def proportion_panel(s, w, mode="Canon"):
    """The Proportion panel: a diagram drawn from the settings, the preset,
    and the three ways to divide (a canon, equal parts, a ratio), each
    savable as the user's own preset."""
    P = s.pal
    e = lib.normalize(_entry("figure-8"))
    pn = Panel(s, w, "Proportion", "004.1", "proportion")

    def diagram(p, r):
        # The designed figure as a dot field (D's illustrations never show
        # the capture), the rod fitted to it, every other landmark named.
        p.fillRect(r, QColor(P.surface_alt))
        u = (r.height() - 14) / 8
        top = r.top() + 7
        cx = r.left() + r.width() * 0.36
        fig = figure_path(cx, top, u)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.ink))
        pitch = 3.0
        yy = r.top() + pitch / 2
        while yy < r.bottom():
            xx = r.left() + pitch / 2
            while xx < r.right():
                if fig.contains(QPointF(xx, yy)):
                    p.drawEllipse(QPointF(xx, yy), 0.95, 0.95)
                xx += pitch
            yy += pitch
        x = cx - 1.9 * u
        rod(p, x, top, top + 8 * u, e, extent=3.3 * u, color=MARK, unit_labels=False, landmarks=False)
        f = mono(8, QFont.Weight.DemiBold, 0.4)
        for m in e["marks"][::2]:
            y = top + u * m["at"]
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(MARK))
            p.drawEllipse(QPointF(x + 3.3 * u, y), 1.8, 1.8)
            text(p, x + 3.3 * u + 6, y + 3, m["label"].upper(), f, P.ink_muted)
        text(p, r.right() - 40, r.top() + 16, "8 H", mono(12, QFont.Weight.Medium), P.ink)
    pn.add(132, diagram)

    def preset(p, r):
        p.setPen(QPen(QColor(P.border), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        _rod_thumb(p, QRectF(r.left() + 6, r.top() + 3, 18, r.height() - 6), e, P.ink, P.ink_subtle)
        text(p, r.left() + 30, r.center().y() + 4, e["name"], sans(11), P.ink)
        p.setPen(QPen(QColor(P.ink_muted), 1.2))
        p.drawLine(QPointF(r.right() - 16, r.center().y() - 2), QPointF(r.right() - 12, r.center().y() + 2))
        p.drawLine(QPointF(r.right() - 12, r.center().y() + 2), QPointF(r.right() - 8, r.center().y() - 2))
    pn.add(28, preset)
    pn.caption("Divide by")
    pn.seg(("Canon", "Equal", "Ratio"), mode)
    if mode == "Equal":
        pn.slider("Parts", 0.25, "05")
    elif mode == "Ratio":
        pn.add(s.control_h, lambda p, r: s.labelled(p, r, "Ratio", lambda v: (
            p.setPen(QPen(QColor(P.border), 1)), p.setBrush(QColor(P.surface_alt)),
            p.drawRoundedRect(v.adjusted(0, 0, 0, 0), 5, 5),
            text(p, v.left() + 8, v.center().y() + 4, "1 : 1.618", mono(11), P.ink))))
    else:
        pn.slider("Units", 0.5, "8.0 H")
    pn.caption("Show")
    pn.toggle("Unit numbers", True).toggle("Landmarks", True).toggle("Lines across the subject", True)
    pn.seg(("Rod", "Ticks", "Frame"), "Rod")
    pn.rule()
    pn.add(26, lambda p, r: _buttons(p, r, P, ("Save as preset", "Reset")))
    return pn


def note_editor(s, w, edited=True):
    """The note editor: everything about a note the user can change, with
    the stamp drawn as it will look. Built-ins save as the user's version
    and can be reset."""
    P = s.pal
    e = dict(_entry("tx-edge-wear"), body="Corners and edges take the knocks first: chips, scuffs, bare metal. "
                                          "Keep recesses clean so the wear reads as use.")
    pn = Panel(s, w, "Crit note", "005.2", "note")

    def status(p, r):
        f = mono(8, QFont.Weight.DemiBold, 0.8)
        label = "BUILT IN  ·  EDITED  ·  SAVED IN MY LIBRARY" if edited else "MY LIBRARY"
        text(p, r.left(), r.center().y() + 3, label, f, P.ink_subtle)
    pn.add(14, status, gap=6)

    def preview(p, r):
        p.fillRect(r, QColor("#3a3b3f"))
        _ht(p, r, 3.2, "#8e8780")
        note_tag(p, QPointF(r.left() + 24, r.center().y()), QPointF(r.left() + 54, r.center().y()), e)
    pn.add(46, preview)

    def field(label, value, h=None, mono_value=False):
        def paint(p, r):
            def draw(v):
                p.setPen(QPen(QColor(P.border), 1))
                p.setBrush(QColor(P.surface_alt))
                p.drawRoundedRect(v.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
                p.setFont(mono(11) if mono_value else sans(11))
                p.setPen(QColor(P.ink))
                p.drawText(v.adjusted(8, 4, -8, -4), int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignTop
                                                                                         if h else
                                                                                         Qt.AlignmentFlag.AlignVCenter),
                           value)
            s.labelled(p, QRectF(r.left(), r.top(), r.width(), s.control_h + 4), label, lambda v: draw(
                QRectF(v.left(), r.top(), v.width(), r.height())))
        pn.add(h or s.control_h + 4, paint)

    field("Code", "TX-02", mono_value=True)
    field("Title", e["name"])
    pn.add(26, lambda p, r: s.labelled(p, r, "Area", lambda v: _disc_chips(p, QRectF(v.left(), r.top(), v.width(),
                                                                                       r.height()), P, "texturing",
                                                                            with_all=False)))
    field("Text", e["body"], h=74)
    field("Tags", "wear, edges")
    pn.rule()
    pn.add(26, lambda p, r: _buttons(p, r, P, ("Save", "Cancel", "Reset to built-in"), primary="Save"))
    return pn


# -- plates ----------------------------------------------------------------------------------

def plate_glyphs(p, r, pal):
    names = ("library", "proportion", "proportion_rod", "proportion_fig", "note") + DISCIPLINES + ("general",)
    x = r.left() + 24
    for name in names:
        big = QRectF(x, r.top() + 24, 66, 66)
        p.setPen(QPen(QColor(pal.border), 1))
        p.setBrush(QColor(pal.surface_alt))
        p.drawRoundedRect(big.adjusted(-6, -6, 6, 6), 6, 6)
        mg.draw_matrix(p, big, GLYPHS[name], pal.ink, pal.border)
        for i, (size, on) in enumerate(((22, False), (22, True), (16, False))):
            box = QRectF(x + i * 24 - 2, r.top() + 108, size + 4 if size == 22 else 20, 26)
            c = QRectF(box.left(), box.top(), 24, 24)
            if on:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(pal.active))
                p.drawRoundedRect(c, 5, 5)
            g = QRectF(c.center().x() - size / 2, c.center().y() - size / 2, size, size)
            glyph(p, g, name, pal.active_ink if on else pal.ink)
        text(p, x - 4, r.top() + 154, {"proportion_fig": "rod + figure", "proportion_rod": "rod, banded"}.get(
            name, name), mono(8), pal.ink_muted)
        x += 98


def plate_panels(p, r, pal):
    s = applied.Instrument(pal)
    x, y = r.left() + 18, r.top() + 34
    for title, pn in (("L1  INDEX", library_index(s, 300)), ("L2  SPECIMEN DRAWER", library_drawer(s, 300)),
                      ("L3  INDEX AND SPECIMEN", library_specimen(s, 300))):
        text(p, x, r.top() + 18, title, mono(9, QFont.Weight.DemiBold, 0.8), pal.ink_muted)
        pn.paint(p, x, y)
        x += 300 + 24


def plate_editing(p, r, pal):
    s = applied.Instrument(pal)
    x, y = r.left() + 18, r.top() + 34
    for title, pn in (("PROPORTION  ·  CANON", proportion_panel(s, 270)),
                      ("PROPORTION  ·  RATIO", proportion_panel(s, 270, "Ratio")),
                      ("NOTE EDITOR", note_editor(s, 330))):
        text(p, x, r.top() + 18, title, mono(9, QFont.Weight.DemiBold, 0.8), pal.ink_muted)
        pn.paint(p, x, y)
        x += pn.w + 24


def _canvas(p, rect, art):
    p.save()
    p.setClipRect(rect)
    p.drawImage(rect, art)
    p.restore()


def plate_instruments(p, r, pal):
    w, h = 340, 500
    img, u, top, cx = figure_art(w, h)
    e8 = lib.normalize(_entry("figure-8"))
    y = r.top() + 30
    for i, (title, fn) in enumerate((("P1  ROD  ·  SELECTED", "rod"), ("P2  CALIPER  ·  SELECTED", "caliper"),
                                     ("P3  FRAME  ·  ANY RATIO", "frame"))):
        x = r.left() + 18 + i * (w + 22)
        text(p, x, r.top() + 18, title, mono(9, QFont.Weight.DemiBold, 0.8), pal.ink_muted)
        box = QRectF(x, y, w, h)
        if fn == "frame":
            pimg, front, side, tp = prop_art(w, h)
            _canvas(p, box, pimg)
            b = QRectF(x + front[0].x() - 8, y + tp[1].y() - 8, side[1].x() - front[0].x() + 16,
                       front[2].y() - tp[1].y() + 16)
            frame(p, b, [1, 1, 1], [1, 1.618], selected=True, label="1 : 1.618  ×  THIRDS")
        else:
            _canvas(p, box, img)
            p.save()
            p.setClipRect(box)
            if fn == "rod":
                rod(p, x + cx - 1.9 * u, y + top, y + top + 8 * u, e8, extent=3.2 * u, selected=True)
            else:
                caliper(p, x + cx - 1.7 * u, y + top, y + top + 8 * u, e8, selected=True)
            p.restore()


def plate_subdivisions(p, r, pal):
    """The same rod with arbitrary divisions: equal parts, a ratio, a
    user preset with its own marks."""
    w, h = 250, 360
    img, u, top, cx = figure_art(w, h)
    cases = (("EQUAL  ·  5 PARTS", lib.normalize(_entry("equal")), None),
             ("RATIO  ·  1 : 2 : 1", {"name": "Ratio", "segments": [1, 2, 1], "marks": [], "unit": "part"}, None),
             ("GOLDEN  ·  1.618 : 1", lib.normalize(_entry("golden-split")), None),
             ("YOURS  ·  LEG LENGTH", {"name": "Leg length", "segments": [4, 4], "unit": "head",
                                        "marks": [{"at": 4, "label": "Half height"}]}, None))
    for i, (title, e, _segs) in enumerate(cases):
        x = r.left() + 18 + i * (w + 16)
        y = r.top() + 30
        text(p, x, r.top() + 18, title, mono(9, QFont.Weight.DemiBold, 0.8), pal.ink_muted)
        box = QRectF(x, y, w, h)
        _canvas(p, box, img)
        p.save()
        p.setClipRect(box)
        rod(p, x + cx - 1.9 * u, y + top, y + top + 7.9 * u, e, extent=3.3 * u, landmarks=True)
        p.restore()


def plate_notes(p, r, pal):
    w, h = 520, 360
    pimg, front, side, tp = prop_art(w, h)
    x, y = r.left() + 18, r.top() + 30
    text(p, x, r.top() + 18, "N1 TAG  ·  N2 CODE PIN  ·  N3 ZONE", mono(9, QFont.Weight.DemiBold, 0.8),
         pal.ink_muted)
    box = QRectF(x, y, w, h)
    _canvas(p, box, pimg)
    p.save()
    p.setClipRect(box)
    zone = QPainterPath()
    zc = QPointF(x + side[1].x() - 6, y + side[1].y() + 30)
    zone.addEllipse(zc, 34, 52)
    note_zone(p, zone, QPointF(zc.x(), zc.y() - 52), QPointF(zc.x() - 70, y + 30), _entry("tx-wear-reason"))
    note_tag(p, QPointF(x + front[1].x(), y + front[1].y()), QPointF(x + front[1].x() + 14, y + h - 30),
             _entry("tx-edge-wear"), selected=True)
    note_pin(p, QPointF(x + front[3].x() + 40, y + front[3].y() - 50), _entry("tx-grime-gravity"))
    note_pin(p, QPointF(x + tp[1].x() - 20, y + tp[1].y() + 20), _entry("tx-history"))
    p.restore()
    # the margin legend, as it exports
    mx = x + w + 24
    margin = QRectF(mx, y, r.right() - mx - 18, h)
    p.fillRect(margin, QColor(palettes.get("paper", 50)))
    text(p, mx, r.top() + 18, "MARGIN LEGEND  ·  AS EXPORTED", mono(9, QFont.Weight.DemiBold, 0.8), pal.ink_muted)
    legend(p, margin.adjusted(18, 16, -18, -12), [_entry(i) for i in ("tx-wear-reason", "tx-edge-wear",
                                                                      "tx-grime-gravity", "tx-history")], cols=2)


def _crit_scene(p, box, mirror_axis=None):
    """A figure with a rod and a note, in a canvas `box`; mirrored about
    `mirror_axis` (the view's flip) when given."""
    img, u, top, cx = figure_art(int(box.width()), int(box.height()))
    mirrored = mirror_axis is not None
    p.save()
    p.setClipRect(box)
    p.drawImage(box, img.mirrored(True, False) if mirrored else img)

    def fx(v):
        return 2 * mirror_axis - v if mirrored else v
    e8 = lib.normalize(_entry("figure-8"))
    rod(p, box.left() + cx - 1.9 * u, box.top() + top, box.top() + top + 8 * u, e8, extent=3.2 * u,
        mirror_axis=mirror_axis)
    anchor = QPointF(fx(box.left() + cx + 0.85 * u), box.top() + top + 5.9 * u)
    note_tag(p, anchor, QPointF(fx(box.left() + cx + 1.0 * u), box.top() + top + 6.6 * u), _entry("an-gesture"))
    p.restore()


def plate_mirror(p, r, pal):
    """Mirroring flips the image and every annotation's geometry, so marks
    stay on the features they measure; every label is drawn upright and
    forwards at its flipped anchor, on the side it now faces."""
    w, h = 440, 500
    cases = (("NORMAL VIEW", None), ("MIRRORED  ·  LABELS READ FORWARDS", "rule"),
             ("MIRRORED  ·  EVERYTHING FLIPPED (AVOIDED)", "avoid"))
    for i, (title, mode) in enumerate(cases):
        x = r.left() + 18 + i * (w + 22)
        y = r.top() + 30
        text(p, x, r.top() + 18, title, mono(9, QFont.Weight.DemiBold, 0.8),
             pal.accent if mode == "avoid" else pal.ink_muted)
        box = QRectF(x, y, w, h)
        if mode is None:
            _crit_scene(p, box)
        elif mode == "rule":
            _crit_scene(p, box, mirror_axis=box.center().x())
        else:
            img = QImage(round(w * 1.5), round(h * 1.5), QImage.Format.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(1.5)
            img.fill(Qt.GlobalColor.transparent)
            q = QPainter(img)
            q.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            _crit_scene(q, QRectF(0, 0, w, h))
            q.end()
            flipped = img.mirrored(True, False)
            flipped.setDevicePixelRatio(1.5)
            p.drawImage(box, flipped)


def plate_legend_option(p, r, pal):
    """The legend is optional: one setting decides whether an export
    carries it. On: the notes' full explanations in the margin. Off: the
    tags alone, as placed."""
    s = applied.Instrument(pal)
    for i, (title, on) in enumerate((("INCLUDE NOTES LEGEND  ·  ON", True), ("INCLUDE NOTES LEGEND  ·  OFF", False))):
        x = r.left() + 18 + i * 540
        y = r.top() + 30
        text(p, x, r.top() + 18, title, mono(9, QFont.Weight.DemiBold, 0.8), pal.ink_muted)
        s.toggle(p, QRectF(x, y, 240, 22), "Include notes legend in export", on)
        art = QRectF(x + 16, y + 52, 210, 230)
        margin = art.adjusted(-16, -16, 270 if on else 16, 16)
        p.fillRect(margin, QColor(palettes.get("paper", 50)))
        p.setPen(QPen(QColor(pal.border_strong), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(margin)
        img, u, top, cx = figure_art(int(art.width()), int(art.height()))
        p.drawImage(art, img)
        p.save()
        p.setClipRect(margin)
        note_pin(p, QPointF(art.left() + cx + 0.8 * u, art.top() + top + 5.9 * u), _entry("an-proportion"))
        note_pin(p, QPointF(art.left() + cx - 1.2 * u, art.top() + top + 4.3 * u), _entry("an-extremities"), up=False)
        p.restore()
        if on:
            legend(p, QRectF(art.right() + 18, art.top(), 240, art.height()),
                   [_entry("an-proportion"), _entry("an-extremities")], cols=1)
        text(p, margin.left(), margin.bottom() + 18, "SAVED PNG" + ("  ·  MARGIN WIDENED FOR THE LEGEND" if on else ""),
             mono(8, QFont.Weight.DemiBold, 0.8), pal.ink_subtle)


def _kit_cell(p, box, tool, variant, plates, art):
    """One production instrument (crit_kinds) in `box` over artwork."""
    from crit_overlay import crit_kinds as ck
    from crit_overlay.library_panel import _demo_points
    from crit_overlay.models import Stroke
    from PySide6.QtGui import QTransform
    p.save()
    p.setClipRect(box)
    p.drawImage(box, art)
    kind = ck.KINDS[tool]
    st = Stroke(QColor(MARK), 1.5, 1.0, shape=tool)
    st.variant = variant
    extra = {"outline": True}
    if tool == "measure":
        extra.update(seg=(1.0,) * 6, marks=((1.0, "Chin"), (3.0, "Navel"), (6.0, "Soles")), unit="head")
    if kind.text_field and tool != "flow":
        extra["text"] = {"zone": variant.upper() if variant != "stipple" else "WEAR", "push": "PUSH",
                         "tag": "SOFTEN"}.get(tool, "")
    if tool == "tag":
        extra["code"] = "TX-02" if variant == "pin" else ""
    st.extra = extra
    a, b = _demo_points(tool, variant, box.adjusted(24, 22, -24, -22))
    kind.create(st, a, {"reach": box})
    kind.drag(st, b, False)
    kind.paint(p, st, QColor(MARK))
    ck.paint_labels(p, ck.all_labels([st]), QTransform(), 1.0, plates, bounds=box)
    p.restore()


def plate_kits(p, r, pal):
    """Every production instrument and variant, as the running app draws
    it (crit_kinds), halo labels above and plates below."""
    from crit_overlay import crit_kinds as ck
    cw, chh = 196, 150
    art, *_ = prop_art(cw, chh)
    y = r.top() + 14
    for tool in ck.ORDER:
        kind = ck.KINDS[tool]
        text(p, r.left() + 18, y + 12, kind.name.upper(), mono(9, QFont.Weight.DemiBold, 0.8), pal.ink_muted)
        for i, variant in enumerate(kind.variants):
            x = r.left() + 130 + i * (cw + 10)
            box = QRectF(x, y, cw, chh)
            _kit_cell(p, box, tool, variant, plates=(i % 2 == 1), art=art)
            text(p, x, y + chh + 13, kind.variant_labels.get(variant, variant).upper() + (
                "  ·  PLATES" if i % 2 == 1 else ""), mono(8, QFont.Weight.DemiBold, 0.6), pal.ink_subtle)
        y += chh + 26


def plate_live_legend(p, r, pal):
    """The production legend (crit_kinds.paint_legend), as the app draws it
    in the right margin (one column) and the bottom margin (two)."""
    from crit_overlay import crit_kinds as ck
    from crit_overlay import library as lib_
    from crit_overlay.models import Stroke
    notes = []
    for eid in ("an-proportion", "an-extremities", "tx-edge-wear", "lt-separation"):
        st = Stroke(QColor(MARK), 1.5, 1.0, shape="tag")
        _t, st.variant, st.extra = ck.preset_settings(lib_.normalize(_entry(eid)))
        notes.append(st)
    paper = palettes.get("paper", 50)
    right = QRectF(r.left() + 18, r.top() + 30, 300, r.height() - 48)
    bottom = QRectF(right.right() + 30, r.top() + 30, r.right() - right.right() - 48, r.height() - 48)
    for box, cols, title in ((right, 1, "RIGHT MARGIN  ·  ONE COLUMN"), (bottom, 2, "BOTTOM MARGIN  ·  TWO COLUMNS")):
        text(p, box.left(), r.top() + 18, title, mono(9, QFont.Weight.DemiBold, 0.8), pal.ink_muted)
        p.fillRect(box, QColor(paper))
        ck.paint_legend(p, box.adjusted(14, 14, -14, -14), notes, 1.0, cols, paper)


def plate_props(p, r, pal):
    """The properties row for each new tool, in the production rhythm."""
    s = applied.Instrument(pal)
    rows = (("PROPORTION", "proportion"), ("CRIT NOTE", "note"))
    for i, (title, kind) in enumerate(rows):
        y = r.top() + 22 + i * 64
        text(p, r.left() + 18, y, title, mono(9, QFont.Weight.DemiBold, 0.8), pal.ink_muted)
        bar = QRectF(r.left() + 18, y + 8, r.width() - 36, 42)
        chrome(p, bar, pal, 8, shadow=False)
        cx = bar.left() + 10
        chip = QRectF(cx, bar.top() + 8, 214, 26)
        p.setPen(QPen(QColor(pal.border), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(chip.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
        if kind == "proportion":
            e = lib.normalize(_entry("figure-8"))
            _rod_thumb(p, QRectF(chip.left() + 6, chip.top() + 3, 16, 20), e, pal.ink, pal.ink_subtle)
            text(p, chip.left() + 28, chip.center().y() + 4, "Idealized figure, 8 heads", sans(11), pal.ink)
        else:
            e = _entry("tx-wear-reason")
            _note_lead(p, e, pal)(QRectF(chip.left() + 5, chip.top() + 4, 18, 18), pal.ink)
            text(p, chip.left() + 28, chip.center().y() + 4, e["code"], mono(10, QFont.Weight.DemiBold), pal.ink)
            text(p, chip.left() + 74, chip.center().y() + 4, e["name"], sans(11), pal.ink)
        p.setPen(QPen(QColor(pal.ink_muted), 1.2))
        p.drawLine(QPointF(chip.right() - 16, chip.center().y() - 2), QPointF(chip.right() - 12, chip.center().y() + 2))
        p.drawLine(QPointF(chip.right() - 12, chip.center().y() + 2), QPointF(chip.right() - 8, chip.center().y() - 2))
        cx = chip.right() + 12
        s.vsep(p, cx, bar.top() + 10, bar.bottom() - 10)
        cx += 12
        if kind == "proportion":
            s.seg(p, QRectF(cx, bar.top() + 8, 180, 26), ("Canon", "Equal", "Ratio"), "Canon")
            cx += 192
            s.vsep(p, cx, bar.top() + 10, bar.bottom() - 10)
            s.slider(p, QRectF(cx + 12, bar.top() + 8, 220, 26), "Units", 0.5, "8.0 H")
            cx += 244
            s.vsep(p, cx, bar.top() + 10, bar.bottom() - 10)
            s.seg(p, QRectF(cx + 12, bar.top() + 8, 150, 26), ("Rod", "Ticks", "Frame"), "Rod")
            cx += 174
        else:
            s.seg(p, QRectF(cx, bar.top() + 8, 180, 26), ("Tag", "Code", "Zone"), "Tag")
            cx += 192
            s.vsep(p, cx, bar.top() + 10, bar.bottom() - 10)
            s.toggle(p, QRectF(cx + 12, bar.top() + 8, 160, 26), "Show in legend", True)
            cx += 184
        s.vsep(p, cx, bar.top() + 10, bar.bottom() - 10)
        sw = QRectF(bar.right() - 64, bar.top() + 8, 54, 26)
        p.setPen(QPen(QColor(pal.border), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(sw.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(MARK))
        p.drawRoundedRect(QRectF(sw.left() + 9, sw.top() + 6, 16, 14), 3, 3)


def plate_context(p, r, pal):
    """The system in use: a clay figure with a proportion rod and two notes,
    the toolbar with the Library tool, the library panel open, the legend in
    the margin."""
    s = applied.Instrument(pal)
    p.fillRect(r, QColor("#c4c4c4") if QColor(pal.surface).lightnessF() > 0.5 else QColor("#38383b"))
    art = QRectF(r.left() + 64, r.top() + 150, 520, 560)
    margin = art.adjusted(-24, -24, 320, 24)
    p.fillRect(margin, QColor(palettes.get("paper", 50)))
    img, u, top, cx = figure_art(int(art.width()), int(art.height()))
    p.drawImage(art, img)
    e8 = lib.normalize(_entry("figure-8"))
    p.save()
    p.setClipRect(margin)   # annotations may run onto the margin, as on the real canvas
    rod(p, art.left() + cx - 1.9 * u, art.top() + top, art.top() + top + 8 * u, e8, extent=3.2 * u)
    note_tag(p, QPointF(art.left() + cx + 0.85 * u, art.top() + top + 5.9 * u),
             QPointF(art.left() + cx + 1.6 * u, art.top() + top + 6.6 * u), _entry("an-proportion"))
    note_pin(p, QPointF(art.left() + cx - 1.2 * u, art.top() + top + 4.3 * u), _entry("an-extremities"), up=False)
    p.restore()
    legend(p, QRectF(art.right() + 24, art.top() + 4, 280, art.height()),
           [_entry("an-proportion"), _entry("an-extremities")], cols=1)
    saved = applied.TOOLS
    applied.TOOLS = saved + ("library",)
    try:
        tb = applied.toolbar(s, p, r.left() + 40, r.top() + 18, 900)
    finally:
        applied.TOOLS = saved
    pn = library_index(s, 300, "anatomy")
    pn.paint(p, r.right() - 300 - 24, tb.bottom() + 22)


def plate_toolbar(p, r, pal):
    s = applied.Instrument(pal)
    saved = applied.TOOLS
    applied.TOOLS = saved + ("library",)
    try:
        applied.toolbar(s, p, r.left() + 14, r.top() + 18, r.width() - 28)
    finally:
        applied.TOOLS = saved


PLATES = (
    ("Instruments in the prototype", "Drawn by the running app's own code (crit_kinds): proportion (caliper by "
     "default, rod, frame), angle and tilt, flow, gradients, zones (hatch, cross-hatch, wear stipple, material "
     "breakup, edge wear), form correction, alignment and shorthand tags. Hairline and dotted geometry; labels in "
     "the annotation color with a thin halo, or on paper plates (every second column). Edit crit_kinds.py and "
     "this page reloads.", plate_kits, 1180, 1420),
    ("Notes legend in the prototype", "The live legend as the app paints it into the margin: built from the notes "
     "on the canvas each time, shown or hidden apart from whether exports include it, right or bottom.",
     plate_live_legend, 1100, 520),
    ("Glyphs", "The Library tool, the Proportion instrument, the crit note and the five disciplines, in the 11 x 11 "
     "family: enlarged, then at 22 px off and on, and at 16 px. Proportion has three candidates: the rod alone, "
     "the banded rod with lines across, and the rod beside a figure (recommended: it reads at 16 px).", plate_glyphs, 1240, 172),
    ("The Library tool in the toolbar", "One new tool after the critique tools. L opens the library; the "
     "properties row then follows the entry in use (below).", plate_toolbar, 960, 130),
    ("Library panel: three ways to browse", "L1 is a dense index: search, discipline chips, instruments as "
     "dot-drawn specimens and notes as coded rows, with a badge for entries that are yours, edited or shared. L2 "
     "shows everything as tiles and cards. L3 keeps the index short and explains the selected entry below it, as "
     "it will be placed and as the legend will read it. Recommended: L3's specimen added to L1's index.",
     plate_panels, 1000, 600),
    ("Proportion on the canvas", "One measured span, three treatments. P1 rod: alternating units numbered in "
     "mono, dotted lines across the subject at every unit, landmarks labelled at their far end; it reads at a "
     "glance in a live crit. P2 caliper: ticks and labels only, nothing over the subject, for close work. P3 frame: "
     "a box around an object divided by any ratio on both axes, with dimension lines. Shown selected: handles at "
     "the jaws and corners, and the readout.", plate_instruments, 1100, 545),
    ("Arbitrary subdivisions", "The rod divides by anything: equal parts, a typed ratio, the golden section, or a "
     "preset of your own with its own landmarks. Same drawing rules every time.", plate_subdivisions, 1100, 405),
    ("Crit notes and the margin legend", "N1 tag: the note's anchor in the annotation color with its discipline "
     "glyph, a leader, and the code and title on paper so it reads over any artwork. N2 code pin: only the code, for "
     "dense draw-overs; the legend carries the rest. N3 zone: a hatched area the note is about. The legend is built "
     "from the notes on the image, in the margin, with each full explanation: the exported PNG explains itself.",
     plate_notes, 1100, 410),
    ("Mirrored views keep labels readable", "Mirroring flips the image and the geometry of every instrument and "
     "note, so they stay on the features they mark. Labels are drawn in a separate pass: upright, reading "
     "forwards, at the flipped anchor and on the side they now face. The third view is what this rule avoids.",
     plate_mirror, 1400, 545),
    ("The export legend is optional", "One setting decides whether an export carries the notes legend. On, the "
     "margin holds every note's full explanation (and widens to fit it). Off, the image keeps only the tags as "
     "placed.", plate_legend_option, 1100, 360),
    ("Properties row", "The selected entry as a chip (it opens the library on its kind), then the settings used "
     "most. Everything else is in the panel.", plate_props, 1100, 150),
    ("Editing: Proportion panel and note editor", "Every built-in can be edited or duplicated, and edits save to "
     "My library. The Proportion panel divides by a canon, equal parts or a ratio and saves the result as a preset. "
     "The note editor shows the stamp as it will look; an edited built-in keeps a way back.", plate_editing,
     1000, 600),
    ("In context", "A live crit: the rod fitted to a figure, an anatomy note and a code pin placed, the legend in "
     "the margin, the library open on Anatomy.", plate_context, 1320, 760),
)


def build(page):
    intro, v = card(page, "How to read this page")
    note = QLabel("Studies for the Crit Library (issue #37): the library panel, the Proportion instrument and crit "
                  "notes, in the Technical Instrument language. The entries are the real built-ins. Instruments and "
                  "notes draw in the annotation color (Amber 400 here) with labels on paper, so they read over any "
                  "artwork; panels follow the palette in use.", intro)
    note.setObjectName("LabBlurb")
    note.setWordWrap(True)
    v.addWidget(note)
    page.body.addWidget(intro)
    for title, blurb, paint, w, h in PLATES:
        frame_, v = card(page, title)
        lab = QLabel(blurb, frame_)
        lab.setObjectName("LabBlurb")
        lab.setWordWrap(True)
        lab.setMaximumWidth(1060)
        v.addWidget(lab)
        v.addWidget(Plate(frame_, paint, None, w, h, key=f"library_{paint.__name__}"))
        page.body.addWidget(frame_)
