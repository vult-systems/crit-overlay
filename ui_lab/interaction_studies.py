"""Interaction model study (#37, product review step 4): one rule for what
a tool does to existing work, one region with treatments instead of four
overlapping region tools, the library split into instruments, Crit notes
and presets, and one place for export.

Built from production code only: the panels are production widgets
(PanelFrame, PanelHeader, MenuRow, seg_row, DisciplineChips, ScrubField),
the region preview paints with production rendering (brush.shape_path,
paint_styled_shape, spotlight_mask, paint_callout, crit_kinds.hatch_brush)
and the library and export panels act on the lab's sandboxed overlay. So
what this page shows is what would ship; nothing here is painted to look
like it. Lab only until the direction is chosen.
"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from crit_overlay import brush, crit_kinds, icons, strokes, theme
from crit_overlay import constants as C
from crit_overlay.library_panel import DisciplineChips
from crit_overlay.models import Stroke
from crit_overlay.ui_widgets import MenuRow, PanelHeader, percent_field, popup_frame, seg_row

from .layout import card, row, specimen
from .sandbox import embed, sample_image

# -- 1. one tool rule ---------------------------------------------------------------------------

RULE = (
    ("Drag on empty canvas", "Draws, in every tool.", "Draws."),
    ("Drag over an annotation", "Shapes and critique tools draw. An instrument tool moves the instrument under "
     "the press instead (Esc first to draw over it).", "Draws, in every tool. A drag is always a new mark."),
    ("Click an annotation of the tool's own kind", "Instruments: selects it. Text: edits it. Shapes, spotlights, "
     "callouts: nothing.", "Selects it (Text: edits it): its handles and its properties row, without changing "
     "tools."),
    ("Click an annotation of another kind", "Marker and Text place on it; the rest do nothing.", "The same: a "
     "marker inside a rectangle is a marker."),
    ("Drag a handle of the selected annotation", "Adjusts it (instruments in their tool; the rest with Select).",
     "Adjusts it, in Select or any tool of its kind."),
    ("Move or resize anything", "Select (V); an instrument by dragging its body in its tool.", "Select (V), or "
     "hold Ctrl in any tool: Select until Ctrl is let go."),
    ("Esc", "Backs out one step (edit, selection), then hides.", "The same. Open: should the Esc right after "
     "a deselect wait before hiding?"),
    ("A setting in the properties row", "One rule, color and opacity included (step 3).", "The same."),
)


def _rule_card(page):
    frame, v = card(page, "One tool rule: a drag draws, a click selects your own kind")
    grid = QGridLayout()
    grid.setHorizontalSpacing(18)
    grid.setVerticalSpacing(8)
    for col, text in enumerate(("GESTURE", "TODAY", "PROPOSED")):
        cap = QLabel(text, frame)
        cap.setObjectName("MenuHeading")
        grid.addWidget(cap, 0, col)
    for r, cells in enumerate(RULE, start=1):
        for col, text in enumerate(cells):
            lab = QLabel(text, frame)
            lab.setWordWrap(True)
            if col == 1:
                lab.setObjectName("Hint")
            lab.setMinimumWidth(180 if col == 0 else 300)
            grid.addWidget(lab, r, col, Qt.AlignmentFlag.AlignTop)
    v.addLayout(grid)
    note = QLabel("Why: intentional drawing never turns into a move (an instrument tool hijacks drags over "
                  "instruments today), every tool reaches its own marks the same way, and Ctrl gives the "
                  "spring-loaded Select other drawing apps have. Ctrl+drag is unused on the canvas today.", frame)
    note.setWordWrap(True)
    note.setObjectName("Hint")
    v.addWidget(note)
    page.body.addWidget(frame)


# -- 2. regions and treatments ------------------------------------------------------------------

# Today's tools as one region with treatments (geometry, treatments).
MAPPING = (
    ("Rectangle, ellipse, lasso (Shapes)", "the region, Outline and Fill"),
    ("Spotlight (rect, ellipse, lasso)", "the region, Dim the rest"),
    ("Detail callout", "the region (rect or ellipse), Magnify"),
    ("Zone (hatch, cross, wear, edges)", "a rectangle region, Pattern"),
    ("Shape: negative space, silhouette, contour", "a lasso region, Pattern or Fill, Outline"),
)


class RegionPreview(QWidget):
    """One region drawn once, its treatments switched on and off: each one
    painted by the production renderer that draws it today."""

    W, H = 600, 380

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.W, self.H)
        self.image = sample_image(self.W, self.H, 1.0)
        self.geometry_kind = "lasso"
        self.treat = {"outline": True, "fill": False, "pattern": "none", "dim": 0, "magnify": False}
        self.line = "dotted"
        self.color = QColor(C.DEFAULT_COLOR)
        self._drag = None
        self.points = self._default_loop()
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setToolTip("Drag to draw the region again")

    def _default_loop(self):
        import math
        c, rx, ry = QPointF(200, 190), 120, 95
        return [QPointF(c.x() + rx * math.cos(t / 40 * 2 * math.pi) * (1 + 0.12 * math.sin(3 * t / 40 * 6.283)),
                        c.y() + ry * math.sin(t / 40 * 2 * math.pi)) for t in range(40)]

    def region(self, shape=None):
        """The region as a production Stroke of `shape` (rect, ellipse,
        lasso, or the spotlight or callout made from it)."""
        st = Stroke(self.color, 1.5, 1.0, shape=shape or self.geometry_kind)
        if self.geometry_kind == "lasso":
            st.points = [(QPointF(p), brush.SHAPE_PRESSURE) for p in self.points]
        else:
            r = QRectF(self.points[0], self.points[-1]).normalized() if len(self.points) > 1 else QRectF()
            st.points = [(r.topLeft(), brush.SHAPE_PRESSURE), (r.bottomRight(), brush.SHAPE_PRESSURE)]
        st.extra = {"outline": True, "line": self.line}
        return st

    # drawing the region again
    def mousePressEvent(self, e):
        self._drag = [QPointF(e.position())]
        self.points = list(self._drag)
        self.update()

    def mouseMoveEvent(self, e):
        if self._drag is None:
            return
        p = QPointF(e.position())
        if self.geometry_kind == "lasso":
            if (p - self._drag[-1]).manhattanLength() >= 4:
                self._drag.append(p)
        else:
            self._drag = [self._drag[0], p]
        self.points = list(self._drag)
        self.update()

    def mouseReleaseEvent(self, e):
        self._drag = None
        if len(self.points) < 3 and self.geometry_kind == "lasso":
            self.points = self._default_loop()
        self.update()

    def set_geometry(self, kind):
        self.geometry_kind = kind
        if kind == "lasso" and len(self.points) < 3:
            self.points = self._default_loop()
        elif kind != "lasso" and len(self.points) > 2:
            xs, ys = [p.x() for p in self.points], [p.y() for p in self.points]
            self.points = [QPointF(min(xs), min(ys)), QPointF(max(xs), max(ys))]
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.drawImage(0, 0, self.image)
        st = self.region()
        if len(st.points) < 2:
            p.end()
            return
        t = self.treat
        if t["dim"]:
            spot = self.region("spotlight")
            spot.variant = self.geometry_kind
            path, strength = brush.spotlight_mask([spot], QRectF(self.rect()), t["dim"] / 100.0)
            if path is not None:
                p.fillPath(path, QColor(0, 0, 0, round(255 * strength)))
        path = brush.shape_path(st)
        if t["pattern"] != "none":
            p.save()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(crit_kinds.hatch_brush(p, self.color, 7.0, 1.1, cross=t["pattern"] == "cross"))
            p.drawPath(path)
            p.restore()
        if t["fill"] or t["outline"]:
            shown = self.region()
            if t["fill"]:
                shown.extra.update(fill=self.color.name(), fill_opacity=0.35, outline_on=t["outline"])
            if t["fill"] or t["outline"]:
                p.save()
                brush.paint_styled_shape(p, shown, QColor(self.color))
                p.restore()
        if t["magnify"]:
            self._paint_magnified(p, st)
        p.end()

    def _paint_magnified(self, p, st):
        """The callout's own rendering, magnifying the region's box."""
        src = brush.shape_path(st).boundingRect()
        if src.width() < 4 or src.height() < 4:
            return
        # The view where there is most room beside the region, as large as
        # fits (up to 2x), keeping its proportions.
        right, left = self.W - src.right() - 20, src.left() - 20
        room = max(right, left)
        zoom = min(2.0, room / src.width(), (self.H - 8) / src.height())
        if zoom < 0.6:
            return
        w, h = src.width() * zoom, src.height() * zoom
        x = src.right() + 16 if right >= left else src.left() - 16 - w
        dest = QRectF(x, max(4.0, min(self.H - h - 4, src.center().y() - h / 2)), w, h)
        call = Stroke(self.color, 1.5, 1.0, shape="callout")
        call.variant = "ellipse" if self.geometry_kind == "ellipse" else "rect"
        call.points = [(src.center(), brush.SHAPE_PRESSURE)]
        call.extra = {"outline": True, "line": self.line, "src_size": (src.width(), src.height()), "dest": dest}
        before = brush._callout_source
        brush.set_callout_source(self.image)
        try:
            p.save()
            brush.paint_callout(p, call, QColor(self.color))
            p.restore()
        finally:
            brush.set_callout_source(before)


def _regions_card(page):
    frame, v = card(page, "Regions and treatments: draw the region once, then choose what it does")
    body = QHBoxLayout()
    body.setSpacing(22)
    preview = RegionPreview(frame)
    body.addWidget(specimen(frame, "Production rendering: shape_path, paint_styled_shape, spotlight_mask, "
                                   "paint_callout, hatch_brush. Drag to redraw.", preview), 0, Qt.AlignmentFlag.AlignTop)

    controls = QVBoxLayout()
    controls.setSpacing(8)

    def caption(text):
        c = QLabel(text, frame)
        c.setObjectName("MenuHeading")
        controls.addWidget(c)

    caption("REGION")
    geo, geo_btns = seg_row(frame, (("rect", "Rect"), ("ellipse", "Ellipse"), ("lasso", "Lasso")),
                            lambda k: (preview.set_geometry(k), sync()))
    controls.addLayout(geo)
    caption("TREATMENTS")
    rows = {}
    for key, label, tip in (("outline", "Outline", "Its edge in the line style below"),
                            ("fill", "Fill", "A tint inside (Shapes' fill)"),
                            ("magnify", "Magnify", "A magnified view beside it (the detail callout)")):
        r = MenuRow(frame, None, label)
        r.setToolTip(tip)
        r.clicked.connect(lambda checked=False, k=key: (preview.treat.__setitem__(k, not preview.treat[k]),
                                                        preview.update(), sync()))
        controls.addWidget(r)
        rows[key] = r
    dim = percent_field("Dim the rest", 0, 90, "Darken everything outside (the spotlight)", frame, track=True,
                        width=250)
    dim.valueChanged.connect(lambda val: (preview.treat.__setitem__("dim", int(val)), preview.update()))
    controls.addWidget(dim)
    caption("PATTERN")
    pat, pat_btns = seg_row(frame, (("none", "None"), ("hatch", "Hatch"), ("cross", "Cross")),
                            lambda k: (preview.treat.__setitem__("pattern", k), preview.update(), sync()))
    controls.addLayout(pat)
    caption("LINE")
    line, line_btns = seg_row(frame, [(s, strokes.LABELS[s]) for s in strokes.STYLES],
                              lambda k: (setattr(preview, "line", k), preview.update(), sync()))
    controls.addLayout(line)

    caption("TODAY'S TOOLS, AS A REGION")
    for tool, as_region in MAPPING:
        lab = QLabel(f"{tool}:  {as_region}", frame)
        lab.setObjectName("Hint")
        lab.setWordWrap(True)
        controls.addWidget(lab)
    controls.addStretch(1)
    host = QWidget(frame)
    host.setLayout(controls)
    host.setFixedWidth(300)
    body.addWidget(host)
    body.addStretch(1)
    v.addLayout(body)
    note = QLabel("One geometry and one set of handles replace four: Shapes' rectangle, ellipse and lasso; the "
                  "spotlight's; the callout's source; Zone and the freehand Shape instrument. A silhouette traced "
                  "once can be dimmed around and filled; today it is traced twice. Data: one stroke kind with a "
                  "treatments map; today's strokes convert on load (format change, so it needs its own issue).",
                  frame)
    note.setWordWrap(True)
    note.setObjectName("Hint")
    v.addWidget(note)

    def sync():
        for k, b in geo_btns.items():
            b.setChecked(k == preview.geometry_kind)
        for k, r in rows.items():
            r.set_indicator("check", preview.treat[k])
        for k, b in pat_btns.items():
            b.setChecked(k == preview.treat["pattern"])
        for k, b in line_btns.items():
            b.setChecked(k == preview.line)

    sync()
    page.body.addWidget(frame)


# -- 3. instruments, Crit notes and presets -----------------------------------------------------

FAMILIES = (("Measurement", ("measure", "angle", "rhythm", "align")),
            ("Form", ("taper", "shape", "plane", "bevel", "push")),
            ("Surface", ("zone", "gradient", "light")),
            ("Direction", ("flow",)))


class LibrarySplit:
    """The library as three drawers in one production panel: Instruments by
    family (one row per instrument, its built-in variants under it),
    Crit notes by discipline, and My presets. Picking a row arms it on
    the sandbox's toolbar, as the real panel does."""

    def __init__(self, overlay):
        self.o = overlay
        self.drawer = "instruments"
        self.discipline = None
        pop = self.popup = popup_frame()
        pop.setFixedWidth(344)
        v = QVBoxLayout(pop)
        v.setContentsMargins(*pop.margins_for_shadow())
        v.setSpacing(8)
        v.addWidget(PanelHeader(pop, "Crit Library", "library", icons.build_icon("library", size=16)))
        self.search = QLineEdit(pop)
        self.search.setPlaceholderText("Search everything: instruments, notes, presets")
        self.search.textChanged.connect(lambda _t: self.refresh())
        v.addWidget(self.search)
        tabs, self.tabs = seg_row(pop, (("instruments", "Instruments"), ("notes", "Crit notes"),
                                        ("presets", "My presets")), self._set_drawer)
        v.addLayout(tabs)
        self.chips = DisciplineChips(pop, self._set_discipline, before=(("", "All areas"),))
        v.addWidget(self.chips)
        self.scroll = QScrollArea(pop)
        theme.style(self.scroll, theme.scroll_style)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFixedHeight(300)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.list = QVBoxLayout(self.host)
        self.list.setContentsMargins(0, 0, 0, 0)
        self.list.setSpacing(0)
        self.scroll.setWidget(self.host)
        self.host.setAutoFillBackground(False)
        v.addWidget(self.scroll)
        self.status = QLabel("", pop)
        self.status.setObjectName("Hint")
        self.status.setWordWrap(True)
        v.addWidget(self.status)
        self.refresh()

    def _set_drawer(self, key):
        self.drawer = key
        self.refresh()

    def _set_discipline(self, key):
        self.discipline = key or None
        self.refresh()

    def _arm(self, entry):
        self.o.use_preset(entry)
        self.status.setText(f"ARMED ON THE TOOLBAR: {entry.get('name', '').upper()}")

    def _heading(self, text, count):
        h = MenuRow(self.host, None, text.upper(), f"{count:02d}")
        h.setProperty("heading", True)
        h.setEnabled(False)
        self.list.addWidget(h)

    def _row(self, entry, sub=False):
        tool = crit_kinds.preset_settings(entry)[0]
        meta = entry.get("code") or ""
        r = MenuRow(self.host, None if sub else icons.build_icon(crit_kinds.KINDS[tool].glyph, size=16),
                    entry.get("name", ""), meta)
        if sub:
            r.make_sub()
        r.clicked.connect(lambda checked=False, e=entry: self._arm(e))
        self.list.addWidget(r)

    def refresh(self):
        lib = self.o.library()
        for k, b in self.tabs.items():
            b.setChecked(k == self.drawer)
        while self.list.count():
            w = self.list.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        needle = self.search.text().strip().lower()
        entries = lib.entries()
        user = {e["id"] for e in entries if (lib.source_of(e["id"]) and lib.source_of(e["id"]).source == "user")}
        if needle:
            hits = [e for e in entries if needle in (e.get("name", "") + " " + e.get("code", "") + " "
                                                     + e.get("body", "")).lower()]
            self._heading("Found", len(hits))
            for e in hits[:60]:
                self._row(e)
        elif self.drawer == "instruments":
            for family, tools in FAMILIES:
                rows = [(t, [e for e in entries if e["id"] not in user and e.get("kind") in ("instrument", "proportion")
                             and crit_kinds.preset_settings(e)[0] == t]) for t in tools]
                self._heading(family, sum(1 for _t, es in rows if es))
                for _tool, es in rows:
                    if es:
                        self._row(es[0])
                        for e in es[1:]:
                            self._row(e, sub=True)
        elif self.drawer == "notes":
            notes = [e for e in entries if e.get("kind") == "note" or crit_kinds.preset_settings(e)[0] == "tag"]
            if self.discipline:
                notes = [e for e in notes if e.get("discipline", "general") == self.discipline]
            for d in lib.disciplines():
                group = [e for e in notes if e.get("discipline", "general") == d["id"]]
                if group:
                    self._heading(d["label"], len(group))
                    for e in group:
                        self._row(e)
        else:
            mine = [e for e in entries if e["id"] in user]
            if not mine:
                hint = MenuRow(self.host, None, "Save an instrument from the canvas to keep it here")
                hint.setEnabled(False)
                self.list.addWidget(hint)
            for tool in crit_kinds.ORDER:
                group = [e for e in mine if crit_kinds.preset_settings(e)[0] == tool]
                if group:
                    self._heading(crit_kinds.KINDS[tool].name, len(group))
                    for e in group:
                        self._row(e)
        self.list.addStretch(1)
        self.chips.setVisible(self.drawer == "notes" and not needle)
        self.chips.rebuild(lib.disciplines())
        self.chips.set_current(self.discipline or "")
        self.popup.adjustSize()


def _library_card(page):
    frame, v = card(page, "Instruments, Crit notes and presets: three drawers, one search")
    body = QHBoxLayout()
    body.setSpacing(22)
    split = LibrarySplit(page.o)
    page.library_split = split
    body.addWidget(specimen(frame, "Production widgets on the lab's library. A row arms the sandbox toolbar.",
                            embed(split.popup, frame)))
    text = QVBoxLayout()
    for line in (
            "Instruments: one row per instrument, grouped Measurement, Form, Surface, Direction; its built-in "
            "variants indented under it. Adjustable tools, placed and edited on the canvas.",
            "Crit notes: written critique by discipline (the chips only here). Placed as a tag with its "
            "explanation; the margin legend lists them.",
            "My presets: what you saved from the canvas, by instrument, apart from the built-ins.",
            "One search across all three. Pins on number keys (the Search-first study) can join later.",
            "Compared with today's panel: the six category chips and the discipline grid no longer share one "
            "list; notes and instruments stop interleaving."):
        lab = QLabel(line, frame)
        lab.setWordWrap(True)
        lab.setObjectName("Hint")
        lab.setMaximumWidth(380)
        text.addWidget(lab)
    text.addStretch(1)
    body.addLayout(text)
    body.addStretch(1)
    v.addLayout(body)
    page.body.addWidget(frame)


# -- 4. contextual controls and export ----------------------------------------------------------

class ExportPanel:
    """Everything that can go into a saved image, in one production panel,
    bound to the sandbox: today these switches live in the Composition
    guides, View mode and Crit Library panels."""

    ROWS = (("margin", "Margin", "The capture's margin (on the canvas, it is always exported)"),
            ("guides", "Composition guides", "Today: the Composition guides panel"),
            ("analysis", "View mode and mirroring", "Today: the View mode panel"),
            ("legend", "Crit notes legend", "Today: the Crit Library panel"))

    def __init__(self, overlay):
        self.o = overlay
        pop = self.popup = popup_frame()
        pop.setFixedWidth(280)
        v = QVBoxLayout(pop)
        v.setContentsMargins(*pop.margins_for_shadow())
        v.setSpacing(4)
        v.addWidget(PanelHeader(pop, "Export", "hud", icons.build_icon("save", size=16)))
        cap = QLabel("IN THE SAVED IMAGE", pop)
        cap.setObjectName("MenuHeading")
        v.addWidget(cap)
        self.rows = {}
        for key, label, tip in self.ROWS:
            r = MenuRow(pop, None, label)
            r.setToolTip(tip)
            r.clicked.connect(lambda checked=False, k=key: self._toggle(k))
            v.addWidget(r)
            self.rows[key] = r
        fixed = MenuRow(pop, None, "Backdrop and labels: as shown")
        fixed.setEnabled(False)
        v.addWidget(fixed)
        self.sync()

    def _state(self, key):
        o = self.o
        return {"margin": o.margin_enabled, "guides": o.guides.include_in_export,
                "analysis": o.analysis.include_in_export, "legend": o.kit_legend}[key]

    def _toggle(self, key):
        on = not self._state(key)
        o = self.o
        if key == "margin":
            o.set_margin_enabled(on)
        elif key == "guides":
            o.set_guides(include_in_export=on)
        elif key == "analysis":
            o.set_analysis(include_in_export=on)
        else:
            o.set_kit_legend(export=on)
        self.sync()

    def sync(self):
        for key, r in self.rows.items():
            r.set_indicator("check", bool(self._state(key)))


REGION_TOOLS = (("rect", "Rect"), ("lasso", "Lasso"), ("spotlight", "Spotlight"), ("callout", "Callout"),
                ("zone", "Zone"), ("shape", "Shape"))


def _controls_card(page):
    frame, v = card(page, "Contextual controls and export: one row per selection, one place for export")
    tools, page.region_tool_btns = seg_row(frame, REGION_TOOLS, lambda m: page.sandbox.set_mode(m))
    v.addWidget(row(QLabel("Today's region tools", frame), _wrap(frame, tools), spacing=12))
    page.controls_slot = QVBoxLayout()
    v.addLayout(page.controls_slot)
    hint = QLabel("The real toolbar above: compare the rows. Shapes and critique tools now share line style "
                  "and outline width (step 1); instruments keep a fixed line. With regions, all six become one "
                  "row: Region, treatments, Line, Width, Opacity, Color.", frame)
    hint.setWordWrap(True)
    hint.setObjectName("Hint")
    v.addWidget(hint)
    export = ExportPanel(page.o)
    page.export_panel = export
    v.addWidget(specimen(frame, "Production widgets, acting on the sandbox: one Export panel for the Canvas HUD "
                                "instead of three switches in three panels.", embed(export.popup, frame)))
    page.body.addWidget(frame)


def _wrap(parent, layout):
    w = QWidget(parent)
    w.setLayout(layout)
    return w


# -- 5. the lab's own fidelity ------------------------------------------------------------------

FIDELITY = (
    ("Production (the real widgets and code paths)", "Main toolbar, Canvas HUD, Contextual panels (now with the "
     "Crit Library panel), Capture layout, Icons, Headers, most of Controls, and this page."),
    ("Schematic (painted to look like the app)", "Crit Library studies, Crit Library organization, Margin, "
     "Micrographics, Applied A-D. Their widths, tool order, shadow and glyphs differ from production: read "
     "them for ideas, not for sizes."),
    ("Proposed", "Once a direction here is chosen: retire the schematic studies it supersedes (the global "
     "standard), keep studies built from production widgets as this one is, and move the helpers the active "
     "studies share out of applied.py first."),
)


def _fidelity_card(page):
    frame, v = card(page, "Source of truth: what in the lab is production")
    for title, text in FIDELITY:
        t = QLabel(title, frame)
        v.addWidget(t)
        lab = QLabel(text, frame)
        lab.setWordWrap(True)
        lab.setObjectName("Hint")
        v.addWidget(lab)
    page.body.addWidget(frame)


def build(page):
    _rule_card(page)
    _regions_card(page)
    _library_card(page)
    _controls_card(page)
    _fidelity_card(page)


def shown(page):
    page.sandbox.claim(page.o.panel, page.controls_slot, 0, Qt.AlignmentFlag.AlignLeft)
    page.library_split.refresh()
    page.export_panel.sync()


def refresh(page):
    for k, b in page.region_tool_btns.items():
        b.setChecked(k == page.o.mode)
    page.export_panel.sync()

