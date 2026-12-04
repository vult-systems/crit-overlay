"""Crit Library organization studies (lab only, issue #37): three ways to
separate adjustable instruments, categorized crit notes and the user's
own presets once the library outgrows one chip and one list, without
adding toolbar buttons.

- O1 Three drawers: the panel switches between Instruments (by family),
  Notes (by discipline) and Presets (yours, by instrument).
- O2 Family rail: a narrow rail of families; each instrument is a row
  with its variants inline and its presets folded under it.
- O3 Search first: one field over everything, results grouped by what
  they are, with a strip of pinned favorites.
- Entry points: how each model reaches the existing properties row (one
  chip now; family, instrument and preset chips after).

Families: Measurement (Proportion, Angle, Alignment, Rhythm), Form
(Taper, Shape, Form, Plane break, Bevel), Surface (Zone, Gradient) and
Direction (Flow, Light). Entries, glyphs and counts come from the real
library, so wording is what ships.
"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPen
from PySide6.QtWidgets import QLabel

from crit_overlay import crit_kinds as ck
from crit_overlay import glyphs as prod_glyphs
from crit_overlay import library as lib
from crit_overlay import library_builtin, palettes

from . import applied
from . import instrument as ins
from . import micrographics as mg
from .applied import Panel, mono, sans, text
from .layout import Plate, card

MARK = palettes.get("amber", 400)
FAMILIES = (
    ("Measurement", "proportion", ("measure", "angle", "align", "rhythm")),
    ("Form", "push", ("taper", "shape", "push", "plane", "bevel")),
    ("Surface", "texturing", ("zone", "gradient")),
    ("Direction", "flow", ("flow", "light")),
)
LIBRARY = lib.Library(library_builtin.ENTRIES)
# A few presets of the user's own, as they would sit in My library.
MINE = (("measure", "Hero, 6.5 heads", "anatomy"), ("measure", "Creature quadruped", "creatures"),
        ("taper", "Horn, 4 : 1", "sculpting"), ("shape", "Silhouette, thumbnail", "character"),
        ("bevel", "Panel edge 2 mm", "modeling"))


def _glyph(p, rect, name, color):
    rows = prod_glyphs.GLYPHS.get(name) or prod_glyphs.GLYPHS["note"]
    mg.draw_matrix(p, rect, rows, color, fill=ins.fill_for(p.device().devicePixelRatioF() if p.device() else 1.0))


def _fm(font):
    from PySide6.QtGui import QFontMetricsF
    return QFontMetricsF(font)


def _seg(p, r, pal, labels, current, counts=None):
    n = len(labels)
    w = (r.width() - 3 * (n - 1)) / n
    for i, lab in enumerate(labels):
        b = QRectF(r.left() + i * (w + 3), r.top(), w, r.height())
        on = lab == current
        p.setPen(QPen(QColor(pal.active if on else pal.border), 1))
        p.setBrush(QColor(pal.active) if on else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(b.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        ink = pal.active_ink if on else pal.ink
        label = lab.upper()
        if counts:
            label += f"  {counts[i]:02d}"
        text(p, b.left(), b.center().y() + 3.5, label, mono(8, QFont.Weight.DemiBold, 0.8), ink,
             Qt.AlignmentFlag.AlignCenter, w)


def _search(p, r, pal, hint):
    p.setPen(QPen(QColor(pal.border), 1))
    p.setBrush(QColor(pal.surface_alt))
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
    mg.draw_matrix(p, QRectF(r.left() + 8, r.center().y() - 5, 10, 10),
                   [".###.", "#...#", "#...#", ".###.", "....#"], pal.ink_subtle)
    text(p, r.left() + 24, r.center().y() + 4, hint, sans(11), pal.ink_subtle)


def _tile(p, r, pal, kind, on=False):
    """An instrument tile: glyph, name, its variants as a dot count."""
    p.setPen(QPen(QColor(pal.active if on else pal.border), 1))
    p.setBrush(QColor(pal.active) if on else QColor(pal.surface_alt))
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
    ink = pal.active_ink if on else pal.ink
    _glyph(p, QRectF(r.left() + 8, r.top() + 8, 16, 16), kind.glyph, ink)
    text(p, r.left() + 30, r.top() + 20, kind.name, sans(11, QFont.Weight.DemiBold), ink)
    x = r.left() + 30
    for i, v in enumerate(kind.variants):
        lab = kind.variant_labels.get(v, v).upper()
        w = _fm(mono(7)).horizontalAdvance(lab)
        if x + w > r.right() - 8:   # the rest as a count
            text(p, x, r.bottom() - 7, f"+{len(kind.variants) - i}", mono(7), pal.active_ink if on
                 else pal.ink_subtle)
            break
        text(p, x, r.bottom() - 7, lab, mono(7), pal.active_ink if on else pal.ink_subtle)
        x += w + 6


def _row(p, r, pal, glyph_name, title, meta="", on=False, indent=0, badge=None, lead_disc=False):
    if on:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.active))
        p.drawRoundedRect(r, 5, 5)
    ink = pal.active_ink if on else pal.ink
    x = r.left() + 6 + indent
    if lead_disc:
        c = QPointF(x + 8, r.center().y())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(MARK))
        p.drawEllipse(c, 8, 8)
        _glyph(p, QRectF(c.x() - 5, c.y() - 5, 10, 10), glyph_name, "#1F1E1C")
    elif glyph_name:
        _glyph(p, QRectF(x, r.center().y() - 7, 14, 14), glyph_name, ink)
    room = r.right() - (x + 22) - (70 if meta else 8) - (60 if badge else 0)
    title = _fm(sans(11)).elidedText(title, Qt.TextElideMode.ElideRight, room)
    text(p, x + 22, r.center().y() + 4, title, sans(11), ink)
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


def _chips(p, r, pal, labels, current):
    x, y = r.left(), r.top()
    f = mono(8, QFont.Weight.DemiBold, 0.6)
    for lab in labels:
        w = _fm(f).horizontalAdvance(lab.upper()) + 14
        if x + w > r.right():
            x, y = r.left(), y + 21
        b = QRectF(x, y, w, 18)
        on = lab == current
        p.setPen(QPen(QColor(pal.active if on else pal.border), 1))
        p.setBrush(QColor(pal.active) if on else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(b.adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)
        text(p, b.left(), b.center().y() + 3, lab.upper(), f, pal.active_ink if on else pal.ink,
             Qt.AlignmentFlag.AlignCenter, w)
        x += w + 4


def _notes(discipline, n=5):
    return [e for e in LIBRARY.entries(kind="note", discipline=discipline)][:n]


# -- O1: three drawers --------------------------------------------------------------------

def drawers(s, w, tab):
    P = s.pal
    pn = Panel(s, w, "Crit Library", "003.1", "library")
    counts = (sum(len(f[2]) for f in FAMILIES), len(LIBRARY.entries(kind="note")), len(MINE))
    pn.add(24, lambda p, r: _seg(p, r, P, ("Instruments", "Notes", "Presets"), tab, counts))
    if tab == "Instruments":
        for fam, _g, tools in FAMILIES:
            pn.caption(fam)
            rows = [tools[i:i + 2] for i in range(0, len(tools), 2)]
            for pair in rows:
                def paint(p, r, pair=pair):
                    tw = (r.width() - 6) / 2
                    for i, t in enumerate(pair):
                        _tile(p, QRectF(r.left() + i * (tw + 6), r.top(), tw, r.height()), P, ck.KINDS[t],
                              on=t == "taper")
                pn.add(40, paint, gap=4)
    elif tab == "Notes":
        pn.add(26, lambda p, r: _search(p, r, P, "Search notes"))
        labels = ["All"] + [d["label"] for d in LIBRARY.disciplines() if d["id"] != "general"]
        pn.add(84, lambda p, r: _chips(p, r, P, labels, "Sculpting"))
        pn.caption("Sculpting  ·  05")
        for e in _notes("sculpting"):
            pn.add(26, lambda p, r, e=e: _row(p, r, P, e["glyph"], e["name"], e["code"], lead_disc=True), gap=2)
        pn.rule()
        pn.add(22, lambda p, r: text(p, r.left(), r.center().y() + 4, "+ New note   ·   + New discipline",
                                     mono(9, QFont.Weight.DemiBold, 0.6), P.ink_muted))
    else:
        pn.caption("Yours  ·  by instrument")
        last = None
        for tool, name, disc in sorted(MINE):
            if tool != last:
                last = tool
                pn.add(20, lambda p, r, k=ck.KINDS[tool]: text(p, r.left() + 4, r.center().y() + 4, k.name.upper(),
                                                               mono(8, QFont.Weight.DemiBold, 0.8), P.ink_muted))
            pn.add(26, lambda p, r, n=name, k=ck.KINDS[tool], d=disc: _row(
                p, r, P, k.glyph, n, d[:10].upper(), on=n.startswith("Hero"), indent=8), gap=2)
        pn.rule()
        pn.add(22, lambda p, r: text(p, r.left(), r.center().y() + 4, "SAVE SELECTED  ·  IMPORT  ·  SHARE",
                                     mono(9, QFont.Weight.DemiBold, 0.6), P.ink_muted))
    return pn


# -- O2: family rail -------------------------------------------------------------------------

def rail(p, r, pal, current):
    """A narrow rail: families, then Notes and Presets, glyph over label."""
    items = [(f[0], f[1]) for f in FAMILIES] + [("Notes", "note"), ("Presets", "library")]
    y = r.top()
    for name, g in items:
        b = QRectF(r.left(), y, r.width(), 46)
        on = name == current
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(pal.active))
            p.drawRoundedRect(b, 6, 6)
        ink = pal.active_ink if on else pal.ink
        _glyph(p, QRectF(b.center().x() - 8, b.top() + 7, 16, 16), g, ink)
        short = {"Measurement": "MEASURE", "Direction": "DIRECTN"}.get(name, name.upper())
        text(p, b.left(), b.bottom() - 8, short, mono(7, QFont.Weight.DemiBold, 0.2), ink,
             Qt.AlignmentFlag.AlignCenter, b.width())
        y += 50
        if name == "Direction":
            p.setPen(QPen(QColor(pal.border), 1, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(b.left() + 6, y - 2), QPointF(b.right() - 6, y - 2))


def family_rail(s, w, family="Form"):
    P = s.pal
    pn = Panel(s, w, "Crit Library", "003.1", "library")
    tools = next(f[2] for f in FAMILIES if f[0] == family)
    mine = {}
    for tool, name, _d in MINE:
        mine.setdefault(tool, []).append(name)

    def body(p, r):
        rail(p, QRectF(r.left(), r.top(), 58, r.height()), P, family)
        x = r.left() + 66
        y = r.top()
        text(p, x, y + 10, family.upper() + f"  ·  {len(tools):02d}", mono(8, QFont.Weight.DemiBold, 0.8), P.ink_muted)
        y += 18
        for t in tools:
            k = ck.KINDS[t]
            on = t == "taper"
            row = QRectF(x, y, r.right() - x, 26)
            _row(p, row, P, k.glyph, k.name, on=on)
            y += 28
            # variants inline, as small segments
            vx = x + 28
            f = mono(7, QFont.Weight.DemiBold, 0.5)
            for i, v in enumerate(k.variants):
                lab = k.variant_labels.get(v, v).upper()
                vw = _fm(f).horizontalAdvance(lab) + 10
                b = QRectF(vx, y, vw, 15)
                sel = on and i == 0
                p.setPen(QPen(QColor(P.active if sel else P.border), 1))
                p.setBrush(QColor(P.active) if sel else Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(b.adjusted(0.5, 0.5, -0.5, -0.5), 7.5, 7.5)
                text(p, b.left(), b.center().y() + 3, lab, f, P.active_ink if sel else P.ink_subtle,
                     Qt.AlignmentFlag.AlignCenter, vw)
                vx += vw + 3
            y += 19
            for name in mine.get(t, []):
                _row(p, QRectF(x, y, r.right() - x, 22), P, "library", name, "", indent=22, badge="YOURS")
                y += 24
            y += 4

    pn.add(470, body)
    return pn


# -- O3: search first --------------------------------------------------------------------

def search_first(s, w):
    P = s.pal
    pn = Panel(s, w, "Crit Library", "003.1", "library")

    def pins(p, r):
        text(p, r.left(), r.top() + 9, "PINNED  ·  1-6", mono(8, QFont.Weight.DemiBold, 0.8), P.ink_muted)
        names = (("measure", "proportion"), ("shape", "shape"), ("taper", "taper"), ("light", "light_dir"),
                 ("tag", "note"), ("rhythm", "rhythm"))
        bw = (r.width() - 5 * 4) / 6
        for i, (_t, g) in enumerate(names):
            b = QRectF(r.left() + i * (bw + 4), r.top() + 16, bw, 34)
            p.setPen(QPen(QColor(P.border), 1))
            p.setBrush(QColor(P.surface_alt))
            p.drawRoundedRect(b.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
            _glyph(p, QRectF(b.center().x() - 8, b.top() + 5, 16, 16), g, P.ink)
            text(p, b.left(), b.bottom() - 4, str(i + 1), mono(7), P.ink_subtle, Qt.AlignmentFlag.AlignCenter, bw)

    pn.add(52, pins)
    pn.add(28, lambda p, r: _search(p, r, P, "thick"))
    pn.add(20, lambda p, r: _chips(p, r, P, ["All", "Instruments", "Notes", "Presets", "#sculpting"], "All"))
    pn.caption("Instruments")
    pn.add(26, lambda p, r: _row(p, r, P, "taper", "Taper  ·  Even thickness", "FORM", on=True), gap=2)
    pn.caption("Presets")
    pn.add(26, lambda p, r: _row(p, r, P, "taper", "Horn, 4 : 1", "", badge="YOURS"), gap=2)
    pn.caption("Notes")
    for e in [x for x in LIBRARY.entries(kind="note") if "thick" in (x["body"] + x["name"]).lower()][:3]:
        pn.add(26, lambda p, r, e=e: _row(p, r, P, e["glyph"], e["name"], e["code"], lead_disc=True), gap=2)
    pn.rule()
    pn.add(22, lambda p, r: text(p, r.left(), r.center().y() + 4, "ENTER PLACES  ·  TAB: NEXT GROUP",
                                 mono(8, QFont.Weight.DemiBold, 0.6), P.ink_muted))
    return pn


# -- entry points in the properties row ----------------------------------------------------

def _chip(p, x, y, pal, glyph_name, label, caret=True, on=False):
    f = sans(11)
    w = _fm(f).horizontalAdvance(label) + 40 + (10 if caret else 0)
    b = QRectF(x, y, w, 26)
    p.setPen(QPen(QColor(pal.active if on else pal.border), 1))
    p.setBrush(QColor(pal.active) if on else QColor(pal.surface))
    p.drawRoundedRect(b.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
    ink = pal.active_ink if on else pal.ink
    if glyph_name:
        _glyph(p, QRectF(b.left() + 8, b.center().y() - 7, 14, 14), glyph_name, ink)
    text(p, b.left() + 28, b.center().y() + 4, label, f, ink)
    if caret:   # the dot-matrix caret of the app's chips
        mg.draw_matrix(p, QRectF(b.right() - 15, b.center().y() - 2, 7, 4), ["#####", ".###.", "..#.."],
                       pal.ink_subtle)
    return x + w + 6


def plate_entry(p, r, pal):
    rows = (
        ("NOW", (("library", "Check th…portions"),), "one chip names the preset; the library holds everything"),
        ("O1 / O2", (("push", "Form"), ("taper", "Taper"), ("library", "Horn, 4 : 1")),
         "family › instrument › preset: each chip opens its own level"),
        ("O3", (("taper", "Taper"), ("library", "Horn, 4 : 1")),
         "instrument and preset chips; 1-6 pick a pinned one without opening anything"),
    )
    y = r.top() + 18
    for tag, chips, note in rows:
        text(p, r.left() + 18, y + 17, tag, mono(9, QFont.Weight.DemiBold, 0.8), pal.ink_muted)
        x = r.left() + 100
        for g, lab in chips:
            x = _chip(p, x, y, pal, g, lab)
            if len(chips) > 1 and (g, lab) != chips[-1]:
                text(p, x - 3, y + 17, "›", sans(12), pal.ink_subtle)
                x += 6
        # the rest of the row, as it is today
        x += 10
        for lab in ("Taper", "Bulge", "Even"):
            x = _chip(p, x, y, pal, None, lab, caret=False, on=lab == "Taper") - 3
        text(p, r.left() + 100, y + 44, note, sans(11), pal.ink_muted)
        y += 70


def plate_models(p, r, pal):
    s = applied.Instrument(pal)
    x, y = r.left() + 18, r.top() + 34
    for title, pn in (("O1  THREE DRAWERS  ·  INSTRUMENTS", drawers(s, 300, "Instruments")),
                      ("O1  ·  NOTES", drawers(s, 300, "Notes")),
                      ("O1  ·  PRESETS", drawers(s, 300, "Presets"))):
        text(p, x, r.top() + 18, title, mono(9, QFont.Weight.DemiBold, 0.8), pal.ink_muted)
        pn.paint(p, x, y)
        x += 300 + 24


def plate_alternatives(p, r, pal):
    s = applied.Instrument(pal)
    x, y = r.left() + 18, r.top() + 34
    for title, pn in (("O2  FAMILY RAIL", family_rail(s, 340)), ("O3  SEARCH FIRST, PINNED", search_first(s, 320))):
        text(p, x, r.top() + 18, title, mono(9, QFont.Weight.DemiBold, 0.8), pal.ink_muted)
        pn.paint(p, x, y)
        x += pn.w + 28


PLATES = (
    ("O1  Three drawers", "Instruments, Notes and Presets are separate drawers of one panel. Instruments sit in four "
     "families as tiles that list their variants; Notes browse by discipline with search; Presets are yours, "
     "grouped by the instrument they set up.", plate_models, 1000, 760),
    ("O2 and O3", "O2: a rail of families on the left, each instrument a row with its variants inline and your "
     "presets folded under it, so a preset is always found next to its instrument. O3: search first over "
     "everything, grouped by kind, with six pinned favorites on number keys for the ones used every crit.",
     plate_alternatives, 760, 640),
    ("Entry points", "How each model reaches the properties row without new toolbar buttons: today's single chip, "
     "a family › instrument › preset breadcrumb of chips, or instrument and preset chips with pinned numbers.",
     plate_entry, 1000, 240),
)


def build(page):
    intro, v = card(page, "How to read this page")
    note = QLabel("Ways to organize the Crit Library now that it holds 14 instruments, 50 notes in 9 disciplines "
                  "and the user's own presets (issue #37). Lab only: nothing here changes the app until one "
                  "direction is chosen. Instruments, notes and glyphs are the real ones.", intro)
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
        v.addWidget(Plate(frame_, paint, None, w, h, key=f"organize_{paint.__name__}"))
        page.body.addWidget(frame_)
