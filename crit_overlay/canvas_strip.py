"""The Canvas HUD: controls for the canvas itself, docked under a capture.

The main toolbar holds the creative tools and the selected tool's
properties; the More menu holds application commands. What belongs to the
canvas sits here, in one row next to the canvas it changes:

    [margin] [link] [ruler] [color] opacity  |  [backdrop] strength

- Margin: the band around the image for written notes, saved with it. The
  edge handles on the canvas are the main way to size it (shown while this
  HUD or the margin edge is hovered); the ruler opens exact widths, linked
  or per side, and Reset.
- Backdrop: a wash over the image so notes stand out on busy pages. One
  button shows the mode and opens Off / White / Black. Shown even with no
  margin, and on the full monitor (then the HUD sits at the bottom).

A child widget of the overlay, like the toolbar: no separate window, so it
never takes focus or pen input away from the canvas, and it hides with the
rest of the interface. Its two small menus are the same frameless panels
as the toolbar's (ui_widgets.popup_frame).
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from . import constants as C
from . import icons
from .color_popup import swatch_icon
from .analysis_panel import AnalysisPanel
from .guides_panel import GuidesPanel
from .ui_widgets import MenuRow, percent_field, place_popup, popup_frame, px_field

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
_BACKDROP_LABEL = {None: "Off", "white": "White", "black": "Black"}
ICON = 18


class CanvasStrip(QFrame):
    ROW = 32
    HEIGHT = ROW + 8  # the capture fit keeps room for it

    def __init__(self, overlay):
        super().__init__(overlay)
        self._overlay = overlay
        self.setObjectName("Toolbar")
        self.setStyleSheet(C.TOOLBAR_STYLE + C.FIELD_STYLE)
        self.setFixedHeight(self.HEIGHT)
        h = QHBoxLayout(self)
        h.setContentsMargins(6, 4, 6, 4)
        h.setSpacing(2)

        def group():
            w = QWidget(self)
            g = QHBoxLayout(w)
            g.setContentsMargins(0, 0, 0, 0)
            g.setSpacing(2)
            h.addWidget(w)
            return w, g

        def button(parent, layout, icon_name, tip, checkable=False):
            b = QToolButton(parent)
            if icon_name:
                b.setIcon(icons.build_icon(icon_name))
            b.setIconSize(QSize(ICON, ICON))
            b.setCheckable(checkable)
            b.setAutoRaise(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            overlay._hoverable(b, tip)
            layout.addWidget(b)
            return b

        # -- margin ---------------------------------------------------------
        self.margin_row, g = group()
        self.toggle = button(self.margin_row, g, "margin_band",
                             "Margin (on/off): a band around the image for notes, saved with it. "
                             "Drag its edge handles to size it", checkable=True)
        self.toggle.toggled.connect(overlay.set_margin_enabled)
        self.link_btn = button(self.margin_row, g, None, "", checkable=True)
        self.link_btn.toggled.connect(overlay.set_margin_linked)
        self.dims_btn = button(self.margin_row, g, "ruler", "Exact margin widths and Reset")
        self.dims_btn.clicked.connect(self._show_dims)
        self.color_btn = button(self.margin_row, g, None, "Margin color: any color, HEX, recent, favorites")
        self.color_btn.setObjectName("Swatch")
        self.color_btn.clicked.connect(lambda: overlay._show_margin_color_popup(self.color_btn))
        self.opacity_field = percent_field("Opacity", 10, 100, "Margin opacity on screen (saved solid)",
                                           self.margin_row)
        self.opacity_field.flat = True
        self.opacity_field.setFixedWidth(100)
        self.opacity_field.valueChanged.connect(lambda v: overlay.set_margin_opacity(v / 100.0))
        g.addWidget(self.opacity_field)

        self.sep = QFrame(self)
        self.sep.setObjectName("Sep")
        self.sep.setFixedSize(1, 18)
        h.addSpacing(4)
        h.addWidget(self.sep)
        h.addSpacing(4)

        # -- backdrop -------------------------------------------------------
        self.backdrop_row, g = group()
        self.backdrop_btn = button(self.backdrop_row, g, None, "")
        self.backdrop_btn.clicked.connect(self._show_backdrop_menu)
        self.backdrop_opacity_field = percent_field("Strength", 10, 100, "Backdrop strength", self.backdrop_row)
        self.backdrop_opacity_field.flat = True
        self.backdrop_opacity_field.setFixedWidth(100)
        self.backdrop_opacity_field.valueChanged.connect(overlay._set_backdrop_opacity)
        g.addWidget(self.backdrop_opacity_field)

        # -- view: image analysis (and composition guides) -------------------
        self.sep2 = QFrame(self)
        self.sep2.setObjectName("Sep")
        self.sep2.setFixedSize(1, 18)
        h.addSpacing(4)
        h.addWidget(self.sep2)
        h.addSpacing(4)
        self.view_row, g = group()
        self.guides_btn = button(self.view_row, g, "guides", "", checkable=True)
        self.guides_btn.clicked.connect(self._show_guides)
        self.guides_panel = GuidesPanel(overlay)
        self.analysis_btn = button(self.view_row, g, "analysis", "", checkable=True)
        self.analysis_btn.clicked.connect(self._show_analysis)
        self.analysis_panel = AnalysisPanel(overlay)

        self._build_dims_panel()
        self._build_backdrop_menu()
        self.sync()

    # -- the ruler's panel: exact widths and Reset ------------------------

    def _build_dims_panel(self):
        o = self._overlay
        pop = self.dims_popup = popup_frame()
        pop.setStyleSheet(C.TOOLBAR_STYLE + C.FIELD_STYLE + C.MENU_STYLE)
        v = QVBoxLayout(pop)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(4)
        cap = QLabel("MARGIN", pop)
        cap.setObjectName("MenuHeading")
        v.addWidget(cap)
        self.size_field = px_field("All sides", C.MARGIN_MIN_SIZE, C.MARGIN_MAX_SIZE,
                                   "Margin width, all sides: drag, scroll or click", pop, width=184)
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
                             f"{_SIDE_CAPTION[side]} margin: drag, scroll or click", self.sides_box, width=90)
                f.valueChanged.connect(lambda value, s=side: o.set_margin_side(s, value))
                row.addWidget(f)
                self.side_fields[side] = f
            grid.addLayout(row)
        v.addWidget(self.sides_box)
        self.reset_btn = MenuRow(pop, None, "Reset margin")
        self.reset_btn.setToolTip("Linked 120px, white, opaque. On/off stays as it is")
        self.reset_btn.clicked.connect(lambda: (o.reset_margin(), self.sync_dims()))
        v.addWidget(self.reset_btn)

    def _show_dims(self):
        self.sync_dims()
        place_popup(self.dims_popup, self.dims_btn)

    def sync_dims(self):
        o = self._overlay
        fields = (self.size_field, *self.side_fields.values())
        for f in fields:
            f.blockSignals(True)
        self.size_field.setVisible(o.margin_linked)
        self.sides_box.setVisible(not o.margin_linked)
        self.size_field.setValue(max(o.margins), emit=False)
        for side, value in zip(C.MARGIN_SIDES, o.margins):
            self.side_fields[side].setValue(value, emit=False)
        for f in fields:
            f.blockSignals(False)
        self.reset_btn.setEnabled((tuple(o.margins), o.margin_linked, o.margin_color, o.margin_opacity) !=
                                  ((C.DEFAULT_MARGIN_SIZE,) * 4, True, C.DEFAULT_MARGIN_COLOR,
                                   C.DEFAULT_MARGIN_OPACITY))
        self.dims_popup.adjustSize()

    # -- the backdrop mode menu -------------------------------------------

    def _build_backdrop_menu(self):
        o = self._overlay
        pop = self.backdrop_menu = popup_frame()
        pop.setStyleSheet(C.TOOLBAR_STYLE + C.FIELD_STYLE + C.MENU_STYLE)
        v = QVBoxLayout(pop)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(1)
        cap = QLabel("BACKDROP", pop)
        cap.setObjectName("MenuHeading")
        v.addWidget(cap)
        self.backdrop_btns = {}
        for value, label in _BACKDROP_LABEL.items():
            b = MenuRow(pop, o._backdrop_icon(value), label)
            b.setCheckable(True)
            b.clicked.connect(lambda checked=False, val=value: (o._set_backdrop(val), pop.close()))
            v.addWidget(b)
            self.backdrop_btns[value] = b
        pop.setFixedWidth(150)

    def _show_guides(self):
        self.guides_btn.setChecked(self._overlay.guides.shown())
        self.guides_panel.show_at(self.guides_btn)

    def _show_analysis(self):
        # A checkable button only to show the state; clicking opens the panel.
        self.analysis_btn.setChecked(self._overlay.analysis.is_active())
        self.analysis_panel.show_at(self.analysis_btn)

    def _show_backdrop_menu(self):
        place_popup(self.backdrop_menu, self.backdrop_btn)

    # Hovering the HUD shows the margin's edge handles.
    def enterEvent(self, event):
        self._overlay._set_hud_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._overlay._set_hud_hover(False)
        super().leaveEvent(event)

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
        self.link_btn.setIcon(icons.build_icon("link" if o.margin_linked else "unlink"))
        self.link_btn.setToolTip("Linked: every side the same width (click to size each side on its own)"
                                 if o.margin_linked else
                                 "Unlinked: each side on its own (click to link them)")
        self.color_btn.setIcon(swatch_icon(o.margin_color, ICON))
        self.opacity_field.setValue(int(round(o.margin_opacity * 100)), emit=False)
        for value, b in self.backdrop_btns.items():
            b.setChecked(value == o.backdrop)
        label = _BACKDROP_LABEL.get(o.backdrop, "Off")
        self.backdrop_btn.setIcon(o._backdrop_icon(o.backdrop))
        self.backdrop_btn.setToolTip(f"Backdrop: {label}. A wash over the image so notes stand out "
                                     "(click to choose Off, White or Black)")
        self.backdrop_opacity_field.setValue(int(round(o.backdrop_opacity * 100)), emit=False)
        self.backdrop_opacity_field.setEnabled(o.backdrop is not None)
        for w in widgets:
            w.blockSignals(False)
        has_capture = o.capture is not None
        self.view_row.setVisible(has_capture)
        self.sep2.setVisible(has_capture)
        a = o.analysis
        self.analysis_btn.setChecked(a.is_active())
        # An accent dot on the icon while the feature is on.
        self.analysis_btn.setIcon(icons.build_badged_icon("analysis") if a.is_active()
                                  else icons.build_icon("analysis"))
        self.analysis_btn.setToolTip(
            f"Image analysis: {analysis_label(a)}. Grayscale (Shift+G), value groups, saturation, squint, "
            "mirror (Shift+H); hold O for the original")
        if self.analysis_panel.popup.isVisible():
            self.analysis_panel.sync()
        gd = o.guides
        self.guides_btn.setChecked(gd.shown())
        self.guides_btn.setIcon(icons.build_badged_icon("guides") if gd.shown() else icons.build_icon("guides"))
        names = ", ".join(guides_labels(gd)) or "none"
        self.guides_btn.setToolTip(f"Composition guides ({names}). G shows and hides them")
        if self.guides_panel.popup.isVisible():
            self.guides_panel.sync()
        self.sync_dims()
        self.adjustSize()
