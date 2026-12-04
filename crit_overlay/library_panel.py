"""The Crit Library panel (#37): three drawers and one search, and a
specimen of the selected entry drawn by the instrument's own code, as it
will be placed.

    [library] Crit Library ··························· 003.1
    [ search everything ]
    Instruments | Crit notes | Presets
    Instruments: one row per instrument, by family (Measurement, Form,
        Surface, Direction); its variant is picked in the properties row
    Crit notes: shorthand, then notes by discipline (the discipline chips,
        + New); the notes legend in the margin
    Presets: built-in starting points, then yours; Save the instrument
        selected on the canvas, Delete
    specimen: the entry drawn, its explanation, where it comes from

Clicking an entry arms its instrument (the panel stays open until the next
press on the canvas). Saving makes a user entry from the instrument
selected on the canvas: its kind, variant, divisions and label, so any
configuration becomes reusable shorthand.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QTransform
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from . import crit_kinds
from . import icons
from . import library as library_mod
from . import library_builtin
from . import theme
from .models import Stroke
from .ui_widgets import MenuRow, PanelHeader, place_popup, popup_frame, seg_button, seg_row

PANEL_WIDTH = 344
ALL_AREAS = ""   # the discipline filter: every discipline


class DisciplineChips(QWidget):
    """The disciplines as text chips in a grid, rebuilt when the library's
    list changes (the user's own come and go). `extra`: chips before
    ("All areas") and after ("+ New") the disciplines, as (key, label)."""

    COLUMNS = 3

    def __init__(self, parent, on_pick, before=(), after=()):
        super().__init__(parent)
        self._on_pick = on_pick
        self._before, self._after = tuple(before), tuple(after)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(3)
        self._grid.setVerticalSpacing(3)
        self._keys = None
        self.buttons = {}

    def rebuild(self, disciplines):
        items = list(self._before) + [(d["id"], d["label"]) for d in disciplines] + list(self._after)
        keys = tuple(items)
        if keys == self._keys:
            return
        self._keys = keys
        while self._grid.count():
            w = self._grid.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        self.buttons = {}
        for i, (key, label) in enumerate(items):
            b = seg_button(self, label, label, lambda checked=False, k=key: self._on_pick(k), checkable=True,
                           fill=True)
            self._grid.addWidget(b, i // self.COLUMNS, i % self.COLUMNS)
            self.buttons[key] = b

    def set_current(self, key):
        for k, b in self.buttons.items():
            b.setChecked(k == key)


# The three drawers, and the instruments' families in the first.
DRAWERS = (("instruments", "Instruments"), ("notes", "Crit notes"), ("presets", "Presets"))
FAMILIES = (("Measurement", ("measure", "angle", "rhythm", "align")),
            ("Form", ("taper", "shape", "plane", "bevel", "push")),
            ("Surface", ("zone", "gradient", "light")),
            ("Direction", ("flow",)))


def drawer_of(entry, source=None):
    """Which drawer an entry is in: a note or shorthand tag in Crit notes;
    the user's own and the built-in starting points in Presets; every other
    built-in is an instrument's variant (its row in Instruments)."""
    if entry.get("kind") == "note" or (entry.get("tool") == "tag" and source != "user"):
        return "notes"
    if source == "user" or entry.get("id") in library_builtin.STARTING_POINTS:
        return "presets"
    return "instruments"


def _show(widget, visible):
    """Show or hide only on a change: an explicit show before the panel's
    first one would polish the widget before its style sheet applies."""
    if widget.isHidden() == bool(visible):
        widget.setVisible(bool(visible))


def _demo_points(tool, variant, r):
    """Where the specimen places an instrument (start, end) in rect r."""
    def at(fx, fy):
        return QPointF(r.left() + r.width() * fx, r.top() + r.height() * fy)
    if tool == "measure":
        return (at(0.3, 0.12), at(0.7, 0.88)) if variant == "frame" else (at(0.42, 0.1), at(0.42, 0.9))
    return {"angle": (at(0.3, 0.78), at(0.72, 0.28)), "flow": (at(0.12, 0.72), at(0.86, 0.42)),
            "rhythm": (at(0.1, 0.62), at(0.9, 0.62)), "taper": (at(0.12, 0.5), at(0.88, 0.5)),
            "plane": (at(0.12, 0.62), at(0.88, 0.5)), "bevel": (at(0.2, 0.75), at(0.62, 0.42)),
            "light": (at(0.15, 0.2), at(0.7, 0.6)), "shape": (at(0.25, 0.25), at(0.75, 0.8)),
            "gradient": (at(0.22, 0.5), at(0.78, 0.5)), "zone": (at(0.25, 0.18), at(0.75, 0.84)),
            "push": (at(0.14, 0.7), at(0.86, 0.7)), "align": (at(0.25, 0.62), at(0.75, 0.42)),
            "tag": (at(0.12, 0.72), at(0.24, 0.3))}.get(tool, (at(0.2, 0.5), at(0.8, 0.5)))


class Specimen(QWidget):
    """The selected entry drawn by its instrument, on the panel's inset."""

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self._o = overlay
        self.entry = None
        self.setFixedHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.fillRect(r, QColor(P.surface_alt))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.border))
        y = r.top() + 6
        while y < r.bottom():   # a faint dot grid: the canvas, not artwork
            x = r.left() + 6
            while x < r.right():
                p.drawEllipse(QPointF(x, y), 0.6, 0.6)
                x += 8
            y += 8
        if self.entry is not None:
            tool, variant, extra = crit_kinds.preset_settings(self.entry)
            kind = crit_kinds.KINDS[tool]
            st = Stroke(QColor(self._o.color), 1.5, 1.0, shape=tool)
            st.variant = variant
            st.extra = dict(extra, outline=True)
            a, b = _demo_points(tool, variant, r.adjusted(20, 12, -20, -12))
            kind.create(st, a, {"reach": r})
            if tool == "shape":   # a freehand shape: an irregular loop to show it
                c = QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2)
                rx, ry = abs(b.x() - a.x()) / 2, abs(b.y() - a.y()) / 2
                for k in range(1, 25):
                    ang = k / 24 * 6.2832
                    f = 1 + 0.18 * ((k * 7) % 5 - 2) / 2
                    kind.drag(st, QPointF(c.x() + rx * f * math.cos(ang), c.y() + ry * f * math.sin(ang)), False)
            else:
                kind.drag(st, b, False)
            kind.paint(p, st, QColor(self._o.color))
            crit_kinds.paint_labels(p, crit_kinds.all_labels([st]), QTransform(), 1.0, self._o.kit_plates, bounds=r)
        p.setPen(QPen(QColor(P.border_strong), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(r)
        p.end()


class LibraryPanel:
    def __init__(self, overlay):
        o = self._o = overlay
        pop = self.popup = popup_frame()
        theme.style(pop, theme.toolbar_style, theme.field_style, theme.menu_style)
        v = QVBoxLayout(pop)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)
        v.addWidget(PanelHeader(pop, "Crit Library", "library", icons.build_icon("library", size=16)))
        self.search = QLineEdit(pop)
        self.search.setPlaceholderText("Search everything: instruments, notes, presets")
        self.search.textChanged.connect(lambda _t: self.refresh())
        v.addWidget(self.search)
        self.drawer = "instruments"
        tabs, self.drawer_btns = seg_row(pop, DRAWERS, self._set_drawer)
        v.addLayout(tabs)
        # Disciplines: browse one, or make your own.
        self.discipline = ALL_AREAS
        self.disc_chips = DisciplineChips(pop, self._set_discipline, before=((ALL_AREAS, "All areas"),),
                                          after=(("+new", "+ New"),))
        v.addWidget(self.disc_chips)
        new_row = QHBoxLayout()
        new_row.setSpacing(4)
        self.new_disc_field = QLineEdit(pop)
        self.new_disc_field.setPlaceholderText("New discipline (VFX, Props, Hair...)")
        self.new_disc_field.setMaxLength(40)
        self.new_disc_field.returnPressed.connect(self._add_discipline)
        new_row.addWidget(self.new_disc_field, 1)
        self.new_disc_btn = seg_button(pop, "Add", slot=self._add_discipline)
        new_row.addWidget(self.new_disc_btn)
        self.new_disc_host = QWidget(pop)
        self.new_disc_host.setLayout(new_row)
        self.new_disc_host.setVisible(False)
        v.addWidget(self.new_disc_host)
        self.delete_disc_row = MenuRow(pop, None, "Delete this discipline")
        self.delete_disc_row.setToolTip("Removes the discipline from My library. Entries filed under it keep it")
        self.delete_disc_row.clicked.connect(self._delete_discipline)
        v.addWidget(self.delete_disc_row)
        self.collapsed = set()   # discipline headers folded in the list
        self.scroll = QScrollArea(pop)
        theme.style(self.scroll, theme.scroll_style)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setFixedHeight(220)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_host = QWidget()
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(0)
        self.scroll.setWidget(self.list_host)
        self.list_host.setAutoFillBackground(False)   # setWidget turns it on: the app palette, light in dark mode
        v.addWidget(self.scroll)
        self.specimen = Specimen(pop, o)
        v.addWidget(self.specimen)
        self.meta = QLabel("", pop)
        self.meta.setObjectName("MenuHeading")
        v.addWidget(self.meta)
        self.body = QLabel("", pop)
        self.body.setWordWrap(True)
        self.body.setFixedWidth(PANEL_WIDTH - 16)
        v.addWidget(self.body)
        save = QHBoxLayout()
        save.setSpacing(4)
        self.name_field = QLineEdit(pop)
        self.name_field.setPlaceholderText("Name for the selected instrument")
        self.name_field.returnPressed.connect(self._save_selected)
        save.addWidget(self.name_field, 1)
        self.save_btn = seg_button(pop, "Save preset", "Save the instrument selected on the canvas (its kind, "
                                   "variant, divisions and label) to My library", self._save_selected)
        save.addWidget(self.save_btn)
        v.addLayout(save)
        self.delete_row = MenuRow(pop, None, "Delete from My library")
        self.delete_row.clicked.connect(self._delete)
        v.addWidget(self.delete_row)
        self.plates_row = MenuRow(pop, None, "Label plates")
        self.plates_row.setToolTip("Labels on paper plates (off: text with a thin halo)")
        self.plates_row.clicked.connect(lambda: (o._set_kit_plates(not o.kit_plates), self.sync()))
        v.addWidget(self.plates_row)
        cap = self.legend_cap = QLabel("NOTES LEGEND", pop)
        cap.setObjectName("MenuHeading")
        v.addWidget(cap)
        self.legend_shown_row = MenuRow(pop, None, "Show in the margin")
        self.legend_shown_row.setToolTip("The notes on the canvas (tags with a code or an explanation), listed "
                                         "in the margin as you place, edit or remove them. The margin side grows "
                                         "to fit")
        self.legend_shown_row.clicked.connect(lambda: (o.set_kit_legend(shown=not o.kit_legend_shown), self.sync()))
        v.addWidget(self.legend_shown_row)
        side = QHBoxLayout()
        side.setSpacing(3)
        self.side_btns = {}
        for key, label in (("right", "Right margin"), ("bottom", "Bottom margin")):
            b = seg_button(pop, label, slot=lambda checked=False, k=key: (o.set_kit_legend(side=k), self.sync()),
                           checkable=True, fill=True)
            side.addWidget(b)
            self.side_btns[key] = b
        v.addLayout(side)
        self.legend_side = side
        self.legend_row = MenuRow(pop, None, "Include in export")
        self.legend_row.setToolTip("Save the legend with the image (F9): in its margin, or below the image when "
                                   "there is no margin for it. Independent of showing it")
        self.legend_row.clicked.connect(lambda: (o.set_kit_legend(export=not o.kit_legend), self.sync()))
        v.addWidget(self.legend_row)
        self.status = QLabel("", pop)
        self.status.setObjectName("MenuHeading")
        self.status.setWordWrap(True)   # a reason for not saving shows in full
        self.status.setFixedWidth(PANEL_WIDTH - 16)
        v.addWidget(self.status)
        pop.setFixedWidth(PANEL_WIDTH)
        self.selected = None
        self.rows = []
        self.target = None   # the instrument Save keeps: selected when the panel opened or since

    # -- contents ------------------------------------------------------------------------------

    def _set_drawer(self, key):
        self.drawer = key
        self.refresh()

    def _set_discipline(self, key):
        if key == "+new":
            self.new_disc_host.setVisible(not self.new_disc_host.isVisible())
            if self.new_disc_host.isVisible():
                self.new_disc_field.setFocus()
            self.disc_chips.set_current(self.discipline)
            self.sync()
            return
        self.discipline = key
        self.refresh()

    def _add_discipline(self):
        name = self.new_disc_field.text().strip()
        if not name:
            return
        try:
            d = self._o.library().add_discipline(name)
        except (OSError, library_mod.EntryError) as err:
            self.status.setText(f"NOT ADDED: {err}")
            return
        self.new_disc_field.clear()
        self.new_disc_host.setVisible(False)
        self.status.setText(f"ADDED {d['label'].upper()}. SAVE A PRESET WHILE IT IS PICKED TO FILE IT THERE")
        self.discipline = d["id"]
        self.refresh()

    def _delete_discipline(self):
        lib = self._o.library()
        d = lib.discipline(self.discipline)
        if d is None or d.get("source") != "user":
            return
        try:
            lib.remove_discipline(d["id"])
        except OSError as err:
            self.status.setText(f"NOT DELETED: {err}")
            return
        self.status.setText(f"DELETED {d['label'].upper()}")
        self.discipline = ALL_AREAS
        self.refresh()

    def _toggle_group(self, did):
        if did in self.collapsed:
            self.collapsed.discard(did)
        else:
            self.collapsed.add(did)
        self.refresh()

    def _drawer(self, e):
        coll = self._o.library().source_of(e["id"])
        return drawer_of(e, coll.source if coll is not None else None)

    def _groups(self):
        """[(group id, heading, entries)] for the list: the drawer's, or a
        search's across every drawer."""
        lib = self._o.library()
        needle = self.search.text().strip().lower()
        entries = lib.entries()
        if needle:
            defaults = set(library_builtin.INSTRUMENT_DEFAULTS.values())

            def found(e):
                tool = crit_kinds.preset_settings(e)[0]
                hay = " ".join([e.get("name", ""), e.get("code", ""), e.get("text", ""), e.get("body", ""),
                                tool, crit_kinds.KINDS[tool].name, " ".join(e.get("tags", []))]).lower()
                return needle in hay

            # An instrument is found as itself (its variants are the row's).
            return [(key, label, [e for e in entries if self._drawer(e) == key and found(e)
                                  and (key != "instruments" or e["id"] in defaults)])
                    for key, label in DRAWERS]
        if self.drawer == "instruments":
            groups = []
            for family, tools in FAMILIES:
                rows = [lib.get(library_builtin.INSTRUMENT_DEFAULTS[t]) for t in tools]
                groups.append((family, family, [e for e in rows if e is not None]))
            return groups
        mine = [e for e in entries if self._drawer(e) == self.drawer]
        if self.drawer == "notes":
            shorthand = [e for e in mine if e.get("kind") != "note"]
            notes = [e for e in mine if e.get("kind") == "note"
                     and (not self.discipline or e.get("discipline", "general") == self.discipline)]
            groups = [("shorthand", "Shorthand", shorthand)] if shorthand and not self.discipline else []
            for d in lib.disciplines():
                group = [e for e in notes if e.get("discipline", "general") == d["id"]]
                if group:
                    groups.append((d["id"], d["label"], group))
            return groups
        starts = [e for e in mine if e.get("id") in library_builtin.STARTING_POINTS]
        yours = [e for e in mine if e.get("id") not in library_builtin.STARTING_POINTS]
        return [("starts", "Starting points", starts), ("yours", "Yours", yours)]

    def _entries(self):
        return [e for _key, _label, group in self._groups() for e in group]

    def _source(self, e):
        coll = self._o.library().source_of(e["id"])
        if coll is None:
            return ""
        if coll.source == "builtin":
            return "BUILT IN"
        if coll.source == "user":
            return "EDITED" if e.get("replaces") else "YOURS"
        return coll.name.upper()

    def refresh(self):
        lib = self._o.library()
        searching = bool(self.search.text().strip())
        for key, b in self.drawer_btns.items():
            b.setChecked(key == self.drawer and not searching)
        notes = self.drawer == "notes" and not searching
        self.disc_chips.setVisible(notes)
        self.disc_chips.rebuild(lib.disciplines())
        if self.discipline and self.discipline not in self.disc_chips.buttons:
            self.discipline = ALL_AREAS
        self.disc_chips.set_current(self.discipline)
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()          # gone now, not when the event loop deletes it
                item.widget().deleteLater()
        self.rows = []
        groups = self._groups()
        entries = [e for _key, _label, group in groups for e in group]
        for key, label, group in groups:
            if not group:
                continue
            head = MenuRow(self.list_host, None, label.upper(), f"{len(group):02d}")
            head.setProperty("heading", True)   # themed as a heading (theme.menu_style)
            head.set_indicator("check", key not in self.collapsed)
            head.setToolTip("Fold or unfold")
            head.clicked.connect(lambda checked=False, k=key: self._toggle_group(k))
            self.list_layout.addWidget(head)
            if key in self.collapsed:
                continue
            for e in group:
                self._add_row(e)
        self.list_layout.addStretch(1)
        # The list's height now, so it scrolls instead of squeezing the new
        # rows into the old one's (a drawer switched while shown).
        self.list_layout.activate()
        self.list_host.adjustSize()
        if not entries:
            self.status.setText("NOTHING HERE YET: SAVE AN INSTRUMENT FROM THE CANVAS" if self.drawer == "presets"
                                and not searching else "NOTHING MATCHES")
        self.sync()

    def _add_row(self, e):
        """One entry: an instrument by its name (its variant is the row's),
        anything else by its own."""
        tool = crit_kinds.preset_settings(e)[0]
        instrument = self.drawer == "instruments" and not self.search.text().strip()
        name = crit_kinds.KINDS[tool].name if instrument else e.get("name", "")
        meta = e.get("code") or self._source(e).replace("BUILT IN", "")
        row = MenuRow(self.list_host, icons.build_icon(crit_kinds.KINDS[tool].glyph, size=16), name,
                      "" if instrument else meta)
        row.setCheckable(True)
        row.setChecked(self.selected is not None and e["id"] == self.selected["id"])
        row.setToolTip(e.get("body") or crit_kinds.KINDS[tool].hint)
        row.clicked.connect(lambda checked=False, e=e: self._pick(e))
        self.list_layout.addWidget(row)
        self.rows.append((e, row))

    def _pick(self, e):
        self.selected = e
        for entry, row in self.rows:
            row.setChecked(entry["id"] == e["id"])
        self._o.use_preset(e)
        self.sync()

    def sync(self):
        o = self._o
        e = self.selected
        self.specimen.entry = e
        self.specimen.update()
        if e is not None:
            tool = crit_kinds.preset_settings(e)[0]
            src = self._source(e)
            self.meta.setText(" · ".join(x for x in (dict(DRAWERS)[self._drawer(e)].upper(),
                                                     crit_kinds.KINDS[tool].name.upper(), src) if x))
            self.body.setText(e.get("body") or crit_kinds.KINDS[tool].hint)
        else:
            self.meta.setText("PICK AN ENTRY TO PLACE IT")
            self.body.setText("Instruments measure and explain; shorthand tags say it in a word. Select anything you "
                              "placed and save it as your own preset.")
        lib = o.library()
        coll = lib.source_of(e["id"]) if e is not None else None
        searching = bool(self.search.text().strip())
        drawer = None if searching else self.drawer
        self.delete_row.setVisible(coll is not None and coll.source == "user")
        d = lib.discipline(self.discipline) if self.discipline else None
        self.delete_disc_row.setVisible(drawer == "notes" and d is not None and d.get("source") == "user")
        if drawer != "notes":
            self.new_disc_host.setVisible(False)
        # Each drawer's own controls: saving with Presets, the legend with
        # Crit notes, label plates with Instruments.
        for w in (self.name_field, self.save_btn):
            _show(w, drawer in ("presets", None))
        _show(self.plates_row, drawer in ("instruments", None))
        for w in (self.legend_cap, self.legend_shown_row, self.legend_row, *self.side_btns.values()):
            _show(w, drawer == "notes")
        target = self._save_target()
        can_save = target is not None and lib.user.writable
        self.save_btn.setEnabled(can_save)
        self.name_field.setEnabled(can_save)
        if target is not None:
            kind = crit_kinds.KINDS[target.shape]
            where = f" TO {lib.discipline_label(self.discipline).upper()}" if self.discipline else ""
            self.name_field.setPlaceholderText(f"Name this {kind.name.lower()} preset{where.lower()}")
        else:
            self.name_field.setPlaceholderText("Select an instrument on the canvas to save it")
        if not lib.user.writable and not self.status.text():
            self.status.setText(f"SAVING IS OFF: {lib.not_writable}".upper())
        self.plates_row.set_indicator("check", o.kit_plates)
        self.legend_row.set_indicator("check", o.kit_legend)
        self.legend_shown_row.set_indicator("check", o.kit_legend_shown)
        for key, b in self.side_btns.items():
            b.setChecked(key == o.kit_legend_side)
        problems = o.library().problems
        if problems and not self.status.text():
            self.status.setText(f"{len(problems)} LIBRARY ENTRIES SKIPPED (SEE THE LOG)")
        self.popup.adjustSize()

    # -- editing -------------------------------------------------------------------------------

    def _save_target(self):
        """The instrument Save saves: the one selected on the canvas, or
        the one that was selected when the panel opened (picking an entry
        to look at it clears the canvas selection)."""
        o = self._o
        sel = o.selection
        if sel is not None and sel.shape in crit_kinds.KINDS and o.history.contains(sel):
            self.target = sel
        elif self.target is not None and not o.history.contains(self.target):
            # Changed since (an edit replaces the stroke): follow it if it is
            # still the one selected, else let it go.
            self.target = None
        return self.target

    def _save_selected(self):
        o = self._o
        sel = self._save_target()
        if sel is None:
            self.status.setText("SELECT AN INSTRUMENT ON THE CANVAS TO SAVE IT")
            return
        kind = crit_kinds.KINDS[sel.shape]
        name = self.name_field.text().strip() or (sel.extra.get("text") or kind.name)
        entry = crit_kinds.preset_from_stroke(sel, name[:80])
        if self.discipline:   # filed under the discipline being browsed
            entry["discipline"] = self.discipline
        lib = o.library()
        entry["id"] = lib.new_id(name)
        try:
            saved = lib.save_entry(entry)
        except (OSError, library_mod.EntryError) as err:
            self.status.setText(f"NOT SAVED: {err}".upper())
            return
        self.name_field.clear()
        self.status.setText(f"SAVED TO MY LIBRARY: {saved['name']}".upper())
        self.selected = saved
        o.kit_presets[saved["tool"]] = saved
        self.refresh()

    def _delete(self):
        e = self.selected
        if e is None:
            return
        try:
            self._o.library().delete_entry(e["id"])
        except OSError as err:
            self.status.setText(f"NOT DELETED: {err}".upper())
            return
        self.status.setText("DELETED")
        self.selected = None
        self.refresh()

    def show_at(self, anchor):
        o = self._o
        self.status.setText("")
        self.target = None
        self._save_target()
        if self.selected is None and o.mode in crit_kinds.KINDS and "id" in o.kit_preset(o.mode):
            self.selected = o.kit_preset(o.mode)
        # The drawer for what is at hand: an instrument selected on the
        # canvas to save (Presets), a note (Crit notes), else Instruments.
        if self.target is not None:
            self.drawer = "presets"
        elif self.selected is not None:
            self.drawer = self._drawer(self.selected)
        self.refresh()
        place_popup(self.popup, anchor)


# -- the note editor ------------------------------------------------------------------------------

class _TagPreview(QWidget):
    """The selected tag's stamp, drawn by its own code as it reads now."""

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self._o = overlay
        self.setFixedHeight(46)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.fillRect(r, QColor(P.surface_alt))
        sel = self._o.selection
        if sel is not None and sel.shape == "tag":
            st = sel.copy()
            st.size = 1.5
            st.points = [(QPointF(r.left() + 16, r.center().y() + 6), 0.65), (QPointF(r.left() + 30, r.center().y()),
                                                                                0.65)]
            kind = crit_kinds.KINDS["tag"]
            kind.paint(p, st, QColor(st.color))
            crit_kinds.paint_labels(p, crit_kinds.all_labels([st]), QTransform(), 1.0, self._o.kit_plates, bounds=r)
        p.setPen(QPen(QColor(P.border_strong), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(r)
        p.end()


class NoteEditor:
    """A placed note's own words: code, title, discipline and explanation.
    Edits change that tag only (never its library entry) and show at once
    on the canvas, in the margin legend and in exports."""

    CAPTION = 64

    def __init__(self, overlay):
        o = self._o = overlay
        self._syncing = False
        pop = self.popup = popup_frame()
        theme.style(pop, theme.toolbar_style, theme.field_style, theme.menu_style)
        v = QVBoxLayout(pop)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(6)
        v.addWidget(PanelHeader(pop, "Crit note", "note", icons.build_icon("note", size=16)))
        self.meta = QLabel("", pop)
        self.meta.setObjectName("MenuHeading")
        v.addWidget(self.meta)
        self.preview = _TagPreview(pop, o)
        v.addWidget(self.preview)
        self.code = QLineEdit(pop)
        self.code.setPlaceholderText("TX-08")
        self.code.setMaxLength(12)
        self.code.textEdited.connect(lambda t: self._edit(code=t.strip()))
        v.addLayout(self._row("Code", self.code))
        self.title = QLineEdit(pop)
        self.title.setPlaceholderText("Short title on the canvas")
        self.title.setMaxLength(60)
        self.title.textEdited.connect(lambda t: self._edit(text=t))
        v.addLayout(self._row("Title", self.title))
        self.area_chips = DisciplineChips(pop, lambda d: self._edit(discipline=d))
        self.area_chips.rebuild(o.library().disciplines())
        v.addLayout(self._row("Area", self.area_chips, top=True))
        self.body = QPlainTextEdit(pop)
        self.body.setPlaceholderText("The full explanation, for the legend and the export")
        self.body.setFixedHeight(120)
        self.body.textChanged.connect(lambda: None if self._syncing else self._edit(body=self.body.toPlainText()))
        v.addLayout(self._row("Text", self.body, top=True))
        buttons = QHBoxLayout()
        buttons.setSpacing(4)
        self.reset_btn = self._button(pop, "Reset to library", "Back to the words of the library entry this tag "
                                                               "was placed from", self._reset)
        self.save_btn = self._button(pop, "Save as preset", "Save these words as a new note in My library (the "
                                                            "original entry is unchanged)", self._save)
        for b in (self.reset_btn, self.save_btn):
            buttons.addWidget(b)
        buttons.addStretch(1)
        v.addLayout(buttons)
        self.status = QLabel("", pop)
        self.status.setObjectName("MenuHeading")
        v.addWidget(self.status)
        pop.setFixedWidth(PANEL_WIDTH + 20)

    def _row(self, caption, widget, top=False):
        row = QHBoxLayout()
        row.setSpacing(6)
        cap = QLabel(caption.upper(), self.popup)
        cap.setObjectName("MenuHeading")
        cap.setFixedWidth(self.CAPTION)
        row.addWidget(cap, 0, Qt.AlignmentFlag.AlignTop if top else Qt.AlignmentFlag.AlignVCenter)
        if isinstance(widget, QHBoxLayout):
            row.addLayout(widget, 1)
        else:
            row.addWidget(widget, 1)
        return row

    @staticmethod
    def _button(parent, text, tip, slot):
        return seg_button(parent, text, tip, slot)

    def _target(self):
        return self._o._kit_target("tag")

    def _edit(self, **values):
        if self._syncing or self._target() is None:
            return
        self._o.edit_note(**values)
        self.status.setText("")
        self.sync(keep_fields=True)

    def _reset(self):
        if self._o.reset_note():
            self.status.setText("BACK TO THE LIBRARY'S WORDS")
        else:
            self.status.setText("NO LIBRARY ENTRY TO GO BACK TO")
        self.sync()

    def _save(self):
        st = self._target()
        if st is None:
            return
        lib = self._o.library()
        name = st.extra.get("text") or "Note"
        entry = {"kind": "note", "id": lib.new_id(name), "name": name[:80], "code": st.extra.get("code", ""),
                 "body": st.extra.get("body", ""), "discipline": st.extra.get("discipline", "general")}
        try:
            saved = lib.save_entry(entry)
        except (OSError, library_mod.EntryError) as err:
            self.status.setText(f"NOT SAVED: {err}".upper())
            return
        self.status.setText(f"SAVED TO MY LIBRARY: {saved['name']}".upper())

    def sync(self, keep_fields=False):
        st = self._target()
        self._syncing = True
        try:
            on = st is not None
            self.area_chips.rebuild(self._o.library().disciplines())
            for w in (self.code, self.title, self.body, self.reset_btn, self.save_btn, self.area_chips):
                w.setEnabled(on)
            if not on:
                self.meta.setText("SELECT A PLACED TAG")
                return
            extra = st.extra
            src = self._o.library().get(extra.get("preset", ""))
            edited = src is not None and any(
                extra.get(k, "") != crit_kinds.preset_settings(src)[2].get(k, "") for k in ("code", "text", "body"))
            self.meta.setText(" · ".join(x for x in (
                "IN THE LEGEND" if (extra.get("code") or extra.get("body")) else "NOT IN THE LEGEND (ADD A CODE OR TEXT)",
                ("EDITED HERE" if edited else "AS IN THE LIBRARY") if src is not None else "YOUR OWN") if x))
            self.reset_btn.setEnabled(src is not None and edited)
            if not keep_fields or not self.code.hasFocus():
                if self.code.text() != extra.get("code", ""):
                    self.code.setText(extra.get("code", ""))
            if not keep_fields or not self.title.hasFocus():
                if self.title.text() != extra.get("text", ""):
                    self.title.setText(extra.get("text", ""))
            if not keep_fields or not self.body.hasFocus():
                if self.body.toPlainText() != extra.get("body", ""):
                    self.body.setPlainText(extra.get("body", ""))
            self.area_chips.set_current(extra.get("discipline", "general"))
        finally:
            self._syncing = False
            self.preview.update()

    def show_at(self, anchor):
        self.status.setText("")
        self.sync()
        place_popup(self.popup, anchor)
        self.title.setFocus()
