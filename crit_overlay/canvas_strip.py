"""The Canvas HUD: controls for the canvas itself, docked under a capture.

The main toolbar holds the creative tools and the selected tool's
properties; the More menu holds application commands. What belongs to the
canvas sits here, next to the canvas it changes:

    [mark] Canvas / Controls ///////////////////////////////// CO / 002
    [MARGIN v] [# v] OPACITY --o-- | [BACKDROP v] (STRENGTH) | [GUIDES v] | [VIEW MODE v]

- Margin: the band around the image for written notes, saved with it. The
  MARGIN chip turns it on and off; its caret opens exact widths (linked or
  per side), the link and Reset. The edge handles on the canvas are the
  main way to size it (shown while this HUD or the margin edge is hovered).
- Backdrop: a wash over the image so notes stand out on busy pages. One
  chip shows the mode and opens Off / White / Black; its strength shows
  only while one is on. Shown even with no margin, and on the full monitor
  (then the HUD sits at the bottom).
- Composition guides and image analysis (VIEW MODE) open their panels.
  Like Backdrop they are canvas display settings, not tools: on shows as
  a neutral inset with the icon in full ink. Margin is the exception: its
  chip switches it on and opens its settings, so on shows the active
  color's tile behind the icon.

A child widget of the overlay, like the toolbar: no separate window, so it
never takes focus or pen input away from the canvas, and it hides with the
rest of the interface. Its menus are the same frameless panels as the
toolbar's (ui_widgets.popup_frame). On a narrow monitor the chips drop
their captions (fit()).
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from . import constants as C
from . import icons
from . import theme
from .color_popup import swatch_icon
from .analysis_panel import AnalysisPanel
from .guides_panel import GuidesPanel
from .instrument import MarginDiagram
from .ui_widgets import (ChipButton, ChromeFrame, HatchRule, MenuRow, PanelHeader, percent_field, place_popup,
                         popup_frame, px_field, seg_button, vsep)


def guides_labels(g):
    from .guides import KINDS, LABELS
    return [LABELS[k] for k in KINDS if k in g.kinds]


def analysis_label(a):
    from .analysis import MODE_LABELS
    parts = [MODE_LABELS[a.mode]]
    if a.blur:
        parts.append("squint")
    if a.exposure or a.contrast:
        parts.append("adjusted")
    if a.flip_h or a.flip_v:
        parts.append("mirrored")
    return ", ".join(parts)


_SIDE_CAPTION = {"top": "Top", "right": "Right", "bottom": "Bottom", "left": "Left"}
_BACKDROP_LABEL = {None: "Off", "white": "White", "black": "Black", "color": "Color"}
ICON = theme.M.icon_hud
_PAD = ChromeFrame.pads()
_INNER = (12, 8, 12, 8)
_HEADER = 18
_GAP = 8


def _icon(name, muted_off=False):
    """A HUD chip icon. muted_off: dimmer while off, ink while on (the
    neutral on-state of canvas settings)."""
    if muted_off:
        return icons.build_icon(name, "ink_subtle", size=ICON, weight="bold", active_color="ink")
    return icons.build_icon(name, size=ICON, weight="bold", active_color="active_ink")


class CanvasStrip(ChromeFrame):
    ROW = theme.M.chip_height
    # Fixed, so the capture fit keeps exactly this much room for it.
    HEIGHT = _PAD[1] + _INNER[1] + _HEADER + _GAP + ROW + _INNER[3] + _PAD[3]

    def __init__(self, overlay):
        super().__init__(overlay)
        self._overlay = overlay
        self._compact = None
        theme.style(self, theme.toolbar_style, theme.field_style)
        self.setFixedHeight(self.HEIGHT)
        v = QVBoxLayout(self)
        v.setContentsMargins(_PAD[0] + _INNER[0], _PAD[1] + _INNER[1], _PAD[2] + _INNER[2], _PAD[3] + _INNER[3])
        v.setSpacing(_GAP)

        # -- header: mark, title, hatch, panel number -------------------------
        head = QHBoxLayout()
        head.setSpacing(10)
        mark = QLabel(self)
        mw, mh = theme.logo_size(15, mark=True)
        mark.setFixedSize(mw, mh)
        theme.bind(mark, lambda w: w.setPixmap(theme.logo_pixmap(15, 3.0, mark=True)))
        head.addWidget(mark)
        title = QLabel("Canvas /  Controls", self)
        title.setObjectName("HudHeading")
        head.addWidget(title)
        head.addWidget(HatchRule(self, 6), 1, Qt.AlignmentFlag.AlignVCenter)
        self.meta = QLabel(theme.panel_id("hud"), self)
        self.meta.setObjectName("HudMeta")
        head.addWidget(self.meta)
        header = QWidget(self)
        header.setFixedHeight(_HEADER)
        header.setLayout(head)
        head.setContentsMargins(0, 0, 0, 0)
        v.addWidget(header)

        h = QHBoxLayout()
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(_GAP)
        v.addLayout(h)
        self._chips = []

        def group():
            w = QWidget(self)
            g = QHBoxLayout(w)
            g.setContentsMargins(0, 0, 0, 0)
            g.setSpacing(_GAP)
            h.addWidget(w)
            return w, g

        def chip(parent, layout, text, icon_name, tip, checkable=False, split=False, on_style="tile"):
            icon = _icon(icon_name, muted_off=on_style == "inset") if icon_name else None
            b = ChipButton(parent, text, icon, ICON, split=split, object_name="HudChip", on_style=on_style)
            b.setCheckable(checkable)
            overlay._hoverable(b, tip)
            layout.addWidget(b)
            if text:
                self._chips.append(b)
            return b

        def divider():
            sep = vsep(self, 22)
            h.addWidget(sep)
            return sep

        # -- margin -------------------------------------------------------------
        self.margin_row, g = group()
        self.toggle = chip(self.margin_row, g, "MARGIN", "margin_band",
                           "Margin (on/off): a band around the image for notes, saved with it. Drag its "
                           "edge handles to size it; the caret has exact widths and Reset",
                           checkable=True, split=True, on_style="tile")
        # Margin is a setting you switch on and then edit, so "on" must be
        # unmistakable: the active color's tile behind its icon. The view
        # chips (guides, view mode) stay neutral.
        self.toggle.toggled.connect(overlay.set_margin_enabled)
        self.toggle.menuRequested.connect(self._show_dims)
        self.dims_btn = self.toggle  # the caret opens the exact widths
        self.color_btn = chip(self.margin_row, g, "", None, "Margin color: any color, HEX, recent, favorites")
        self.color_btn.setFixedWidth(52)
        self.color_btn.clicked.connect(lambda: overlay._show_margin_color_popup(self.color_btn))
        self.opacity_field = percent_field("Opacity", 10, 100, "Margin opacity on screen (saved solid)",
                                           self.margin_row, track=True, width=176)
        self.opacity_field.flat = True
        self.opacity_field.valueChanged.connect(lambda v: overlay.set_margin_opacity(v / 100.0))
        g.addWidget(self.opacity_field)
        self.sep = divider()

        # -- backdrop -------------------------------------------------------------
        self.backdrop_row, g = group()
        self.backdrop_btn = chip(self.backdrop_row, g, "BACKDROP", None, "", checkable=True, on_style="inset")
        self.backdrop_btn.clicked.connect(self._show_backdrop_menu)
        self.backdrop_opacity_field = percent_field("Strength", 10, 100, "Backdrop strength", self.backdrop_row,
                                                    track=True, width=176)
        self.backdrop_opacity_field.flat = True
        self.backdrop_opacity_field.valueChanged.connect(overlay._set_backdrop_opacity)
        g.addWidget(self.backdrop_opacity_field)

        # -- view: composition guides and image analysis --------------------------
        self.sep2 = divider()
        self.view_row, g = group()
        self.guides_btn = chip(self.view_row, g, "COMPOSITION GUIDES", "guides", "", checkable=True,
                               on_style="inset")
        self.guides_btn.clicked.connect(self._show_guides)
        self.guides_panel = GuidesPanel(overlay)
        g.addWidget(vsep(self.view_row, 22))
        self.analysis_btn = chip(self.view_row, g, "VIEW MODE", "analysis", "", checkable=True,
                                 on_style="inset")
        self.analysis_btn.clicked.connect(self._show_analysis)
        self.analysis_panel = AnalysisPanel(overlay)

        # -- export: what goes into the saved image, in one place ---------------------
        self.sep3 = divider()
        self.export_row, g = group()
        self.export_btn = chip(self.export_row, g, "EXPORT", "save",
                               "What the saved image (F9) includes: guides, view mode, the notes legend")
        self.export_btn.clicked.connect(self._show_export_menu)
        h.addStretch(1)

        self._build_dims_panel()
        self._build_backdrop_menu()
        self._build_export_menu()
        self.sync()

    # -- constrained displays -----------------------------------------------------

    def fit(self, available):
        """Drop the chip captions when the full HUD is wider than
        `available` logical px (a small or high-scale monitor)."""
        self._set_compact(False)
        if self.sizeHint().width() > available:
            self._set_compact(True)

    def _set_compact(self, compact):
        if compact == self._compact:
            return
        self._compact = compact
        for b in self._chips:
            b.set_compact(compact)
            b.updateGeometry()
        self.meta.setVisible(not compact)
        # Each group keeps its own layout: re-measure them, or the HUD keeps
        # its full width with the captions gone.
        for row in (self.margin_row, self.backdrop_row, self.view_row, self.export_row):
            row.layout().invalidate()
            row.updateGeometry()
        self.layout().invalidate()
        self.layout().activate()
        self.adjustSize()

    # -- the margin caret's panel: exact widths, link and Reset ---------------------

    # Margin presets (linked widths, document px). Off turns the margin off
    # and keeps its widths; Custom keeps whatever widths are set, each side
    # on its own.
    PRESETS = (("off", "Off", None), ("s", "S", 60), ("m", "M", 120), ("l", "L", 200), ("custom", "Custom", None))

    def _build_dims_panel(self):
        o = self._overlay
        pop = self.dims_popup = popup_frame()
        theme.style(pop, theme.toolbar_style, theme.field_style, theme.menu_style)
        v = QVBoxLayout(pop)
        v.setContentsMargins(14, 12, 14, 14)
        v.setSpacing(8)
        v.addWidget(PanelHeader(pop, "Margin", "margin", icons.build_icon("margin_band", size=16)))
        # The margin as a diagram you drag (instrument.MarginDiagram).
        self.diagram = MarginDiagram(pop, o)
        v.addWidget(self.diagram)
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        cap = QLabel("WIDTH", pop)
        cap.setObjectName("MenuHeading")
        head.addWidget(cap)
        head.addStretch(1)
        self.link_btn = QToolButton(pop)
        self.link_btn.setObjectName("HudChip")
        self.link_btn.setCheckable(True)
        self.link_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.link_btn.setIconSize(QSize(16, 16))
        self.link_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.link_btn.toggled.connect(o.set_margin_linked)
        head.addWidget(self.link_btn)
        v.addLayout(head)
        # Exact widths: drag, scroll, or click to type.
        self.size_field = px_field("All sides", C.MARGIN_MIN_SIZE, C.MARGIN_MAX_SIZE,
                                   "Margin width, all sides: drag, scroll or click to type", pop, width=232)
        self.size_field.valueChanged.connect(o.set_margin_size)
        v.addWidget(self.size_field)
        self.sides_box = QWidget(pop)
        grid = QVBoxLayout(self.sides_box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(4)
        self.side_fields = {}
        for pair in (("top", "bottom"), ("left", "right")):
            row = QHBoxLayout()
            row.setSpacing(4)
            for side in pair:
                f = px_field(_SIDE_CAPTION[side], C.MARGIN_SIDE_MIN, C.MARGIN_MAX_SIZE,
                             f"{_SIDE_CAPTION[side]} margin: drag, scroll or click to type", self.sides_box, width=114)
                f.valueChanged.connect(lambda value, s=side: o.set_margin_side(s, value))
                row.addWidget(f)
                self.side_fields[side] = f
            grid.addLayout(row)
        v.addWidget(self.sides_box)
        presets = QHBoxLayout()
        presets.setSpacing(3)
        self.preset_btns = {}
        for key, label, width in self.PRESETS:
            b = seg_button(pop, label, {"off": "No margin (its widths are kept)",
                                        "custom": "Your own widths, each side on its own"}
                           .get(key, f"{label}: {width}px on every side"),
                           lambda checked=False, k=key: self._pick_preset(k), checkable=True)
            # Content-aware: each button at least as wide as its text needs,
            # so Custom keeps its padding; the short ones share the rest.
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(label) + 24)
            presets.addWidget(b, 0 if key == "custom" else 1)
            self.preset_btns[key] = b
        v.addLayout(presets)
        v.addWidget(HatchRule(pop, 6))
        color_row = QHBoxLayout()
        color_row.setSpacing(8)
        cap = QLabel("COLOR", pop)
        cap.setObjectName("SliderCaption")
        color_row.addWidget(cap)
        self.dims_color_btn = ChipButton(pop, "", None, 16, object_name="HudChip")
        self.dims_color_btn.setFixedWidth(52)
        self.dims_color_btn.setToolTip("Margin color: any color, HEX, recent, favorites")
        self.dims_color_btn.clicked.connect(lambda: o._show_margin_color_popup(self.dims_color_btn))
        color_row.addWidget(self.dims_color_btn)
        self.dims_color_value = QLabel("", pop)
        self.dims_color_value.setObjectName("SliderValue")
        color_row.addWidget(self.dims_color_value, 1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        v.addLayout(color_row)
        self.dims_opacity = percent_field("Opacity", 10, 100, "Margin opacity on screen (saved solid)", pop,
                                          track=True, width=232)
        self.dims_opacity.flat = True
        self.dims_opacity.valueChanged.connect(lambda val: o.set_margin_opacity(val / 100.0))
        v.addWidget(self.dims_opacity)
        self.reset_btn = MenuRow(pop, None, "Reset margin")
        self.reset_btn.setToolTip(f"Linked {C.DEFAULT_MARGIN_SIZE}px, the default color (Paper 50), opaque. "
                                  "On/off stays as it is")
        self.reset_btn.clicked.connect(lambda: (o.reset_margin(), self.sync_dims()))
        v.addWidget(self.reset_btn)
        pop.setFixedWidth(268)

    def _preset_now(self):
        o = self._overlay
        if not o.margin_enabled:
            return "off"
        if o.margin_linked:
            for key, _label, width in self.PRESETS:
                if width == o.margin_width:
                    return key
        return "custom"

    def _pick_preset(self, key):
        o = self._overlay
        width = dict((k, w) for k, _l, w in self.PRESETS)[key]
        if key == "off":
            o.set_margin_enabled(False)
        elif key == "custom":
            if o.margin_linked:
                o.set_margin_linked(False)
            o.set_margin_enabled(True)
        else:
            if not o.margin_linked:
                o.set_margin_linked(True)
            o.set_margin_size(width)
        self.sync_dims()

    def _show_dims(self):
        self.sync_dims()
        place_popup(self.dims_popup, self.toggle)

    def sync_dims(self):
        o = self._overlay
        fields = (self.size_field, *self.side_fields.values())
        for f in fields:
            f.blockSignals(True)
        self.size_field.setVisible(o.margin_linked)
        self.sides_box.setVisible(not o.margin_linked)
        self.link_btn.blockSignals(True)
        self.link_btn.setChecked(o.margin_linked)
        self.link_btn.setText(" Linked" if o.margin_linked else " Each side")
        self.link_btn.blockSignals(False)
        now = self._preset_now()
        for key, b in self.preset_btns.items():
            b.setChecked(key == now)
        self.dims_color_btn.setIcon(swatch_icon(o.margin_color, 16))
        self.dims_color_value.setText(o.margin_color.upper())
        self.dims_opacity.setValue(int(round(o.margin_opacity * 100)), emit=False)
        self.diagram.update()
        self.size_field.setValue(max(o.margins), emit=False)
        for side, value in zip(C.MARGIN_SIDES, o.margins):
            self.side_fields[side].setValue(value, emit=False)
        for f in fields:
            f.blockSignals(False)
        self.reset_btn.setEnabled((o.margin_width, tuple(o.margin_sides), o.margin_linked, o.margin_color,
                                   o.margin_opacity) !=
                                  (C.DEFAULT_MARGIN_SIZE, (C.DEFAULT_MARGIN_SIZE,) * 4, True, C.DEFAULT_MARGIN_COLOR,
                                   C.DEFAULT_MARGIN_OPACITY))
        self.dims_popup.adjustSize()

    # -- the backdrop mode menu ---------------------------------------------------

    def _build_backdrop_menu(self):
        o = self._overlay
        pop = self.backdrop_menu = popup_frame()
        theme.style(pop, theme.toolbar_style, theme.field_style, theme.menu_style)
        v = QVBoxLayout(pop)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(1)
        v.addWidget(PanelHeader(pop, "Backdrop", "backdrop", level="minimal"))
        v.addSpacing(2)
        self.backdrop_btns = {}
        for value, label in _BACKDROP_LABEL.items():
            if value == "color":
                continue
            b = MenuRow(pop, o._backdrop_icon(value), label)
            b.setCheckable(True)
            b.clicked.connect(lambda checked=False, val=value: (o._set_backdrop(val), pop.close()))
            v.addWidget(b)
            self.backdrop_btns[value] = b
        # The capture fading toward a color of your choosing instead of a
        # white or black wash: presets, the margin's color, or any color.
        cap = QLabel("FADE TOWARD", pop)
        cap.setObjectName("MenuHeading")
        v.addSpacing(4)
        v.addWidget(cap)
        self.backdrop_color_rows = []
        for label, color in C.BACKDROP_PRESETS:
            b = MenuRow(pop, swatch_icon(color, 16), label)
            b.setCheckable(True)
            b.clicked.connect(lambda checked=False, c=color: (o.set_backdrop_color(c), pop.close()))
            v.addWidget(b)
            self.backdrop_color_rows.append((color, b))
        self.backdrop_margin_row = MenuRow(pop, None, "Margin color")
        self.backdrop_margin_row.setCheckable(True)
        self.backdrop_margin_row.clicked.connect(lambda: (o.set_backdrop_color(o.margin_color), pop.close()))
        v.addWidget(self.backdrop_margin_row)
        pick = MenuRow(pop, None, "Choose color\u2026")
        pick.clicked.connect(lambda: (pop.close(), o._show_backdrop_color_popup(self.backdrop_btn)))
        v.addWidget(pick)
        self.backdrop_btns["color"] = self.backdrop_margin_row   # disabled with the others in pass-through
        pop.setFixedWidth(170)

    def _build_export_menu(self):
        """Everything that can go into the saved image beyond the capture and
        its annotations, each switch once: composition guides and the view
        mode (the analysis view and mirroring) while they are shown, and the
        Crit notes legend. The margin and backdrop are saved as shown."""
        o = self._overlay
        pop = self.export_menu = popup_frame()
        theme.style(pop, theme.toolbar_style, theme.field_style, theme.menu_style)
        v = QVBoxLayout(pop)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(1)
        v.addWidget(PanelHeader(pop, "Export", "export", level="minimal"))
        v.addSpacing(2)
        cap = QLabel("IN THE SAVED IMAGE", pop)
        cap.setObjectName("MenuHeading")
        v.addWidget(cap)
        self.export_rows = {}
        for key, label, tip, toggle in (
                ("guides", "Composition guides", "The guide, while it is shown (on screen only otherwise)",
                 lambda: o.set_guides(include_in_export=not o.guides.include_in_export)),
                ("analysis", "View mode and mirroring", "The analysis view and mirroring instead of the original",
                 lambda: o.set_analysis(include_in_export=not o.analysis.include_in_export)),
                ("legend", "Crit notes legend", "The notes legend: in its margin, or below the image when there is "
                 "no margin for it. Independent of showing it",
                 lambda: o.set_kit_legend(export=not o.kit_legend))):
            row = MenuRow(pop, None, label)
            row.setToolTip(tip)
            row.clicked.connect(lambda checked=False, t=toggle: (t(), self.sync_export()))
            v.addWidget(row)
            self.export_rows[key] = row
        note = MenuRow(pop, None, "Margin and backdrop: as shown")
        note.setEnabled(False)
        v.addWidget(note)
        v.addSpacing(4)
        save = MenuRow(pop, icons.build_icon("save"), "Save image", "F9")
        save.setToolTip("Save the capture with its annotations, as set here")
        save.clicked.connect(lambda: (pop.close(), o.capture_annotated()))
        v.addWidget(save)
        self.export_save_row = save
        pop.setFixedWidth(250)

    def sync_export(self):
        o = self._overlay
        state = {"guides": o.guides.include_in_export, "analysis": o.analysis.include_in_export,
                 "legend": o.kit_legend}
        for key, row in self.export_rows.items():
            row.set_indicator("check", bool(state[key]))
        # A guide or the view mode goes in only while it is shown.
        self.export_rows["guides"].setEnabled(o.guides.shown())
        self.export_rows["analysis"].setEnabled(o.analysis.is_active())
        self.export_save_row.setEnabled(o.capture is not None)

    def _show_export_menu(self):
        self.sync_export()
        place_popup(self.export_menu, self.export_btn)

    def _show_guides(self):
        self.guides_btn.setChecked(self._overlay.guides.shown())
        self.guides_panel.show_at(self.guides_btn)

    def _show_analysis(self):
        # A checkable chip only to show the state; clicking opens the panel.
        self.analysis_btn.setChecked(self._overlay.analysis.is_active())
        self.analysis_panel.show_at(self.analysis_btn)

    def _show_backdrop_menu(self):
        self.backdrop_btn.setChecked(self._overlay.backdrop is not None)
        place_popup(self.backdrop_menu, self.backdrop_btn)

    # Hovering the HUD shows the margin's edge handles.
    def enterEvent(self, event):
        self._overlay._set_hud_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._overlay._set_hud_hover(False)
        super().leaveEvent(event)

    def sync_meta(self):
        """Technical capture information, in mono, beside the HUD's ID: the
        image's real pixel size and the current zoom. Cheap; called on zoom."""
        o = self._overlay
        if o.capture is not None:
            size = o.capture.image.size()
            self.meta.setText(f"{size.width()} × {size.height()} PX   {round(o.capture.scale * 100)}%   "
                              f"{theme.panel_id('hud')}")
            self.meta.setToolTip("Capture: image size in pixels and the current zoom")
        else:
            self.meta.setText(theme.panel_id("hud"))
            self.meta.setToolTip("")

    def sync(self):
        """Show the overlay's current canvas settings (they also change by
        handle, hotkey, Reset and loaded settings)."""
        o = self._overlay
        has_area = o.capture is not None or o.region is not None
        widgets = (self.toggle, self.link_btn, self.opacity_field, self.backdrop_opacity_field,
                   *self.backdrop_btns.values())
        for w in widgets:
            w.blockSignals(True)
        self.margin_row.setVisible(has_area)
        self.sep.setVisible(has_area)
        self.toggle.setChecked(o.margin_enabled)
        self.link_btn.setChecked(o.margin_linked)
        self.link_btn.setIcon(icons.build_icon("link" if o.margin_linked else "unlink", size=16, weight="bold",
                                               active_color="ink"))  # a neutral chip when on
        self.link_btn.setToolTip("Linked: every side the same width (click to size each side on its own)"
                                 if o.margin_linked else
                                 "Unlinked: each side on its own (click to link them)")
        self.color_btn.setIcon(swatch_icon(o.margin_color, 16))
        self.opacity_field.setValue(int(round(o.margin_opacity * 100)), emit=False)
        for value, b in self.backdrop_btns.items():
            if value != "color":
                b.setChecked(value == o.backdrop)
        is_color = o.backdrop == "color"
        for color, b in self.backdrop_color_rows:
            b.setChecked(is_color and o.backdrop_color == color)
        self.backdrop_margin_row.setIcon(swatch_icon(o.margin_color, 16))
        self.backdrop_margin_row.setChecked(is_color and o.backdrop_color == o.margin_color
                                            and all(o.backdrop_color != c for c, _b in self.backdrop_color_rows))
        label = _BACKDROP_LABEL.get(o.backdrop, "Off")
        self.backdrop_btn.setIcon(o._backdrop_icon(o.backdrop))
        self.backdrop_btn.setChecked(o.backdrop is not None)
        self.backdrop_btn.setToolTip(f"Backdrop: {label}. The capture fades toward white, black or a color "
                                     "of your choosing, so notes stand out (click to choose)")
        self.backdrop_opacity_field.setValue(int(round(o.backdrop_opacity * 100)), emit=False)
        self.backdrop_opacity_field.setEnabled(o.backdrop is not None)
        # Strength only matters while a backdrop is on.
        self.backdrop_opacity_field.setVisible(o.backdrop is not None)
        for w in widgets:
            w.blockSignals(False)
        has_capture = o.capture is not None
        self.sync_meta()
        self.view_row.setVisible(has_capture)
        self.sep2.setVisible(has_capture)
        self.export_row.setVisible(has_capture)
        self.sep3.setVisible(has_capture)
        if getattr(self, "export_menu", None) is not None and self.export_menu.isVisible():
            self.sync_export()
        a = o.analysis
        self.analysis_btn.setChecked(a.is_active())
        self.analysis_btn.setToolTip(
            f"View mode (image analysis): {analysis_label(a)}. Grayscale (Shift+G), value groups, "
            "squint, mirror (Shift+H); hold O for the original")
        if self.analysis_panel.popup.isVisible():
            self.analysis_panel.sync()
        gd = o.guides
        self.guides_btn.setChecked(gd.shown())
        names = ", ".join(guides_labels(gd)) or "none"
        self.guides_btn.setToolTip(f"Composition guides ({names}). G shows and hides them")
        if self.guides_panel.popup.isVisible():
            self.guides_panel.sync()
        self.sync_dims()
        self.adjustSize()
