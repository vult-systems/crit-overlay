"""The Canvas HUD's composition guides panel.

Guides combine, so each has a check box. A guide's own setting sits right
under it and only while it is on (grid size under Grid, the turn under
Golden spiral). What every guide shares (color, width, opacity) is its own
section below. Show guides (G) hides them all without forgetting which are
on; Clear guides turns them all off."""

from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme
from . import guides
from . import icons
from .analysis_panel import CAPTION_WIDTH, PANEL_WIDTH, SUB_WIDTH, TRACK_WIDTH, VALUE_WIDTH, _int_field
from .color_popup import swatch_icon
from .ui_widgets import MenuRow, PanelHeader, percent_field, place_popup, popup_frame


def _heading(pop, v, text):
    cap = QLabel(text, pop)
    cap.setObjectName("MenuHeading")
    v.addWidget(cap)
    return cap


def _sub(pop, v, *widgets):
    """A row indented under the option it belongs to."""
    w = QWidget(pop)
    h = QHBoxLayout(w)
    h.setContentsMargins(26, 0, 0, 2)
    h.setSpacing(4)
    for x in widgets:
        h.addWidget(x)
    h.addStretch(1)
    v.addWidget(w)
    return w


class GuidesPanel:
    def __init__(self, overlay):
        o = self._overlay = overlay
        pop = self.popup = popup_frame()
        theme.style(pop, theme.toolbar_style, theme.field_style, theme.menu_style)
        v = QVBoxLayout(pop)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(1)
        v.addWidget(PanelHeader(pop, "Composition guides", "guides", icons.build_icon("guides", size=16)))
        v.addSpacing(4)
        self.visible_row = MenuRow(pop, None, "Show guides", "G")
        self.visible_row.setToolTip("Hide or show every guide at once, keeping which ones are on")
        self.visible_row.clicked.connect(lambda: o.set_guides(visible=not o.guides.visible))
        v.addWidget(self.visible_row)
        self.rows = {}
        self.divisions = _int_field("Cells", 2, 16, lambda val: f"{int(val)} x {int(val)}", 1,
                                    "Grid: cells across and down", pop, width=SUB_WIDTH)
        self.divisions.valueChanged.connect(lambda val: o.set_guides(divisions=int(val)))
        self.turn_row = MenuRow(pop, icons.build_icon("rotate"), "Turn spiral")
        self.turn_row.setToolTip("Wind the golden spiral into the next corner")
        self.turn_row.clicked.connect(lambda: o.set_guides(spiral_turn=(o.guides.spiral_turn + 1) % 4))
        for kind in guides.KINDS:
            row = MenuRow(pop, None, guides.LABELS[kind])
            row.clicked.connect(lambda checked=False, k=kind: o.set_guide(k, k not in o.guides.kinds))
            v.addWidget(row)
            self.rows[kind] = row
            if kind == "grid":
                self.grid_sub = _sub(pop, v, self.divisions)
            elif kind == "spiral":
                self.spiral_sub = _sub(pop, v, self.turn_row)

        _heading(pop, v, "APPEARANCE · ALL GUIDES")
        self.color_row = MenuRow(pop, None, "Color")
        self.color_row.clicked.connect(lambda: o._show_guides_color_popup(self.color_row))
        v.addWidget(self.color_row)
        self.width = _int_field("Width", 1, 6, lambda val: f"{int(val)}px", 1, "Line width on screen", pop)
        self.width.valueChanged.connect(lambda val: o.set_guides(thickness=float(val)))
        self.opacity = percent_field("Opacity", 10, 100, "Guide opacity", pop, width=TRACK_WIDTH, track=True)
        self.opacity.valueChanged.connect(lambda val: o.set_guides(opacity=val / 100.0))
        for f in (self.width, self.opacity):
            f.flat = True
            f.caption_width, f.value_width = CAPTION_WIDTH, VALUE_WIDTH
            row = QWidget(pop)
            h = QHBoxLayout(row)
            h.setContentsMargins(4, 0, 0, 0)
            h.addWidget(f)
            v.addWidget(row)

        self.export_row = MenuRow(pop, None, "Include in export")
        self.export_row.setToolTip("Save the guides with F9 (on screen only otherwise)")
        self.export_row.clicked.connect(lambda: o.set_guides(include_in_export=not o.guides.include_in_export))
        v.addWidget(self.export_row)
        self.clear_row = MenuRow(pop, None, "Clear guides")
        self.clear_row.setToolTip("Turn every guide off")
        self.clear_row.clicked.connect(lambda: o.set_guides(kinds=set()))
        v.addWidget(self.clear_row)
        pop.setFixedWidth(PANEL_WIDTH)

    def sync(self):
        g = self._overlay.guides
        self.visible_row.set_indicator("check", g.visible)
        for kind, row in self.rows.items():
            row.set_indicator("check", kind in g.kinds)
            row.setEnabled(g.visible)
        self.grid_sub.setVisible("grid" in g.kinds)
        self.spiral_sub.setVisible("spiral" in g.kinds)
        self.divisions.setValue(g.divisions, emit=False)
        self.width.setValue(round(g.thickness), emit=False)
        self.opacity.setValue(round(g.opacity * 100), emit=False)
        self.color_row.setIcon(swatch_icon(g.color, 16))
        self.export_row.set_indicator("check", g.include_in_export)
        self.clear_row.setEnabled(bool(g.kinds))
        self.popup.adjustSize()

    def show_at(self, anchor):
        self.sync()
        place_popup(self.popup, anchor)
