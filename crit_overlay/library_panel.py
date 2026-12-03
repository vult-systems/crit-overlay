"""The Crit Library panel (experimental, #37), after the UI Lab's L3 study:
an index with search and filters, and a specimen of the selected entry
drawn by the instrument's own code, as it will be placed.

    [library] Crit Library ··························· 003.1
    [ search ]
    All  Measure  Form  Surface  Tags  Notes
    rows: glyph, name, code or source
    specimen: the instrument drawn, its explanation, where it comes from
    Save the selected instrument as a preset · Delete
    Label plates · Include notes legend in export

Clicking an entry arms its instrument (the panel stays open until the next
press on the canvas). Saving makes a user entry from the instrument
selected on the canvas: its kind, variant, divisions and label, so any
configuration becomes reusable shorthand.
"""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QTransform
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QScrollArea, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from . import crit_kinds
from . import icons
from . import library as library_mod
from . import theme
from .models import Stroke
from .ui_widgets import MenuRow, PanelHeader, place_popup, popup_frame

PANEL_WIDTH = 344
CATEGORIES = ("All", "Measure", "Form", "Surface", "Tags", "Notes")
CATEGORY_GLYPHS = {"Measure": "proportion", "Form": "push", "Surface": "texturing", "Tags": "note",
                   "Notes": "library"}


def category(entry):
    kind = entry.get("kind")
    if kind == "proportion":
        return "Measure"
    if kind == "note":
        return "Notes"
    tool = entry.get("tool")
    if tool in ("measure", "angle", "align"):
        return "Measure"
    if tool in ("flow", "push", "gradient"):
        return "Form"
    if tool == "zone":
        return "Surface"
    return "Notes" if entry.get("body") and tool == "tag" and entry.get("code") else "Tags"


def _demo_points(tool, variant, r):
    """Where the specimen places an instrument (start, end) in rect r."""
    def at(fx, fy):
        return QPointF(r.left() + r.width() * fx, r.top() + r.height() * fy)
    if tool == "measure":
        return (at(0.3, 0.12), at(0.7, 0.88)) if variant == "frame" else (at(0.42, 0.1), at(0.42, 0.9))
    return {"angle": (at(0.3, 0.78), at(0.72, 0.28)), "flow": (at(0.12, 0.72), at(0.86, 0.42)),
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
        self.search.setPlaceholderText("Search instruments, shorthand and notes")
        self.search.textChanged.connect(lambda _t: self.refresh())
        v.addWidget(self.search)
        chips = QHBoxLayout()
        chips.setSpacing(3)
        self.category = "All"
        self.chips = {}
        for name in CATEGORIES:
            b = QToolButton(pop)
            b.setObjectName("Seg")
            if name == "All":
                b.setText(name)
            else:   # glyph chips, as in the L3 study: the names fit nowhere else
                b.setIcon(icons.build_icon(CATEGORY_GLYPHS[name], active_color="active_ink"))
                b.setIconSize(QSize(16, 16))
                b.setToolTip(name)
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            b.setMinimumWidth(0)
            b.clicked.connect(lambda checked=False, n=name: self._set_category(n))
            chips.addWidget(b)
            self.chips[name] = b
        v.addLayout(chips)
        self.scroll = QScrollArea(pop)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setFixedHeight(232)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list_host = QWidget()
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(0)
        self.scroll.setWidget(self.list_host)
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
        self.save_btn = QToolButton(pop)
        self.save_btn.setObjectName("Seg")
        self.save_btn.setText("Save preset")
        self.save_btn.setToolTip("Save the instrument selected on the canvas (its kind, variant, divisions and "
                                 "label) to My library")
        self.save_btn.clicked.connect(self._save_selected)
        save.addWidget(self.save_btn)
        v.addLayout(save)
        self.delete_row = MenuRow(pop, None, "Delete from My library")
        self.delete_row.clicked.connect(self._delete)
        v.addWidget(self.delete_row)
        self.plates_row = MenuRow(pop, None, "Label plates")
        self.plates_row.setToolTip("Labels on paper plates (off: text with a thin halo)")
        self.plates_row.clicked.connect(lambda: (o._set_kit_plates(not o.kit_plates), self.sync()))
        v.addWidget(self.plates_row)
        cap = QLabel("NOTES LEGEND", pop)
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
            b = QToolButton(pop)
            b.setObjectName("Seg")
            b.setText(label)
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            b.clicked.connect(lambda checked=False, k=key: (o.set_kit_legend(side=k), self.sync()))
            side.addWidget(b)
            self.side_btns[key] = b
        v.addLayout(side)
        self.legend_row = MenuRow(pop, None, "Include in export")
        self.legend_row.setToolTip("Save the legend with the image (F9): in its margin, or below the image when "
                                   "there is no margin for it. Independent of showing it")
        self.legend_row.clicked.connect(lambda: (o.set_kit_legend(export=not o.kit_legend), self.sync()))
        v.addWidget(self.legend_row)
        self.status = QLabel("", pop)
        self.status.setObjectName("MenuHeading")
        v.addWidget(self.status)
        pop.setFixedWidth(PANEL_WIDTH)
        self.selected = None
        self.rows = []

    # -- contents ------------------------------------------------------------------------------

    def _set_category(self, name):
        self.category = name
        self.refresh()

    def _entries(self):
        lib = self._o.library()
        needle = self.search.text().strip().lower()
        out = []
        for e in lib.entries():
            if self.category != "All" and category(e) != self.category:
                continue
            if needle:
                hay = " ".join([e.get("name", ""), e.get("code", ""), e.get("text", ""), e.get("body", ""),
                                e.get("tool", ""), " ".join(e.get("tags", []))]).lower()
                if needle not in hay:
                    continue
            out.append(e)
        return out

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
        for b_name, b in self.chips.items():
            b.setChecked(b_name == self.category)
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.rows = []
        entries = self._entries()
        for e in entries:
            tool = crit_kinds.preset_settings(e)[0]
            meta = e.get("code") or self._source(e).replace("BUILT IN", "")
            row = MenuRow(self.list_host, icons.build_icon(crit_kinds.KINDS[tool].glyph, size=16), e.get("name", ""),
                          meta)
            row.setCheckable(True)
            row.setChecked(self.selected is not None and e["id"] == self.selected["id"])
            row.setToolTip(e.get("body") or crit_kinds.KINDS[tool].hint)
            row.clicked.connect(lambda checked=False, e=e: self._pick(e))
            self.list_layout.addWidget(row)
            self.rows.append((e, row))
        self.list_layout.addStretch(1)
        if not entries:
            self.status.setText("NOTHING MATCHES")
        self.sync()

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
            self.meta.setText(" · ".join(x for x in (category(e).upper(), crit_kinds.KINDS[tool].name.upper(), src) if x))
            self.body.setText(e.get("body") or crit_kinds.KINDS[tool].hint)
        else:
            self.meta.setText("PICK AN ENTRY TO PLACE IT")
            self.body.setText("Instruments measure and explain; shorthand tags say it in a word. Select anything you "
                              "placed and save it as your own preset.")
        coll = o.library().source_of(e["id"]) if e is not None else None
        self.delete_row.setVisible(coll is not None and coll.source == "user")
        sel = o.selection
        can_save = sel is not None and sel.shape in crit_kinds.KINDS and o.library().user.writable
        self.save_btn.setEnabled(can_save)
        self.name_field.setEnabled(can_save)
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

    def _save_selected(self):
        o = self._o
        sel = o.selection
        if sel is None or sel.shape not in crit_kinds.KINDS:
            return
        kind = crit_kinds.KINDS[sel.shape]
        name = self.name_field.text().strip() or (sel.extra.get("text") or kind.name)
        entry = crit_kinds.preset_from_stroke(sel, name[:80])
        lib = o.library()
        entry["id"] = lib.new_id(name)
        try:
            saved = lib.save_entry(entry)
        except (OSError, library_mod.EntryError) as err:
            self.status.setText(f"NOT SAVED: {err}".upper()[:60])
            return
        self.name_field.clear()
        self.status.setText(f"SAVED TO MY LIBRARY: {saved['name']}".upper()[:60])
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
            self.status.setText(f"NOT DELETED: {err}".upper()[:60])
            return
        self.status.setText("DELETED")
        self.selected = None
        self.refresh()

    def show_at(self, anchor):
        o = self._o
        self.status.setText("")
        if self.selected is None and o.mode in crit_kinds.KINDS and "id" in o.kit_preset(o.mode):
            self.selected = o.kit_preset(o.mode)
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
        chips = QHBoxLayout()
        chips.setSpacing(3)
        self.areas = {}
        for disc in library_mod.DISCIPLINES:
            b = QToolButton(pop)
            b.setObjectName("Seg")
            b.setIcon(icons.build_icon(disc, active_color="active_ink"))
            b.setIconSize(QSize(16, 16))
            b.setToolTip(library_mod.DISCIPLINE_LABELS[disc])
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            b.setMinimumWidth(0)
            b.clicked.connect(lambda checked=False, d=disc: self._edit(discipline=d))
            chips.addWidget(b)
            self.areas[disc] = b
        v.addLayout(self._row("Area", chips))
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
        b = QToolButton(parent)
        b.setObjectName("Seg")
        b.setText(text)
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(slot)
        return b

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
            self.status.setText(f"NOT SAVED: {err}".upper()[:60])
            return
        self.status.setText(f"SAVED TO MY LIBRARY: {saved['name']}".upper()[:60])

    def sync(self, keep_fields=False):
        st = self._target()
        self._syncing = True
        try:
            on = st is not None
            for w in (self.code, self.title, self.body, self.reset_btn, self.save_btn, *self.areas.values()):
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
            for disc, b in self.areas.items():
                b.setChecked(disc == extra.get("discipline", "general"))
        finally:
            self._syncing = False
            self.preview.update()

    def show_at(self, anchor):
        self.status.setText("")
        self.sync()
        place_popup(self.popup, anchor)
        self.title.setFocus()
