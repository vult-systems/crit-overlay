"""The Canvas HUD's composition guides panel: which guides are on (any
combination), grid divisions, line width and opacity, color, which corner
the golden spiral winds into, and whether guides go into exports."""

from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout

from . import constants as C
from . import guides
from . import icons
from .analysis_panel import _int_field
from .color_popup import swatch_icon
from .ui_widgets import MenuRow, percent_field, place_popup, popup_frame


class GuidesPanel:
    def __init__(self, overlay):
        o = self._overlay = overlay
        pop = self.popup = popup_frame()
        pop.setStyleSheet(C.TOOLBAR_STYLE + C.FIELD_STYLE + C.MENU_STYLE)
        v = QVBoxLayout(pop)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(2)
        cap = QLabel("COMPOSITION GUIDES", pop)
        cap.setObjectName("MenuHeading")
        v.addWidget(cap)
        self.rows = {}
        for kind in guides.KINDS:
            row = MenuRow(pop, None, guides.LABELS[kind])
            row.setCheckable(True)
            row.clicked.connect(lambda checked, k=kind: o.set_guide(k, checked))
            v.addWidget(row)
            self.rows[kind] = row
        self.turn_row = MenuRow(pop, icons.build_icon("rotate"), "Turn the spiral")
        self.turn_row.setToolTip("Wind the golden spiral into the next corner")
        self.turn_row.clicked.connect(lambda: o.set_guides(spiral_turn=(o.guides.spiral_turn + 1) % 4))
        v.addWidget(self.turn_row)

        grid = QGridLayout()
        grid.setSpacing(4)
        grid.setContentsMargins(0, 4, 0, 4)
        self.divisions = _int_field("Grid", 2, 16, lambda val: f"{int(val)}x{int(val)}", 1, "Grid cells per side", pop)
        self.divisions.valueChanged.connect(lambda val: o.set_guides(divisions=int(val)))
        self.width = _int_field("Width", 1, 6, lambda val: f"{int(val)}px", 1, "Line width on screen", pop)
        self.width.valueChanged.connect(lambda val: o.set_guides(thickness=float(val)))
        self.opacity = percent_field("Opacity", 10, 100, "Guide opacity", pop)
        self.opacity.setFixedWidth(112)
        self.opacity.valueChanged.connect(lambda val: o.set_guides(opacity=val / 100.0))
        for i, f in enumerate((self.divisions, self.width, self.opacity)):
            f.flat = True
            grid.addWidget(f, i // 2, i % 2)
        v.addLayout(grid)
        self.color_row = MenuRow(pop, None, "Color")
        self.color_row.clicked.connect(lambda: o._show_guides_color_popup(self.color_row))
        v.addWidget(self.color_row)
        self.export_row = MenuRow(pop, None, "Include in export")
        self.export_row.setCheckable(True)
        self.export_row.setToolTip("Save the guides with F9 (they are on screen only otherwise)")
        self.export_row.clicked.connect(lambda checked: o.set_guides(include_in_export=checked))
        v.addWidget(self.export_row)
        pop.setFixedWidth(250)

    def sync(self):
        g = self._overlay.guides
        for kind, row in self.rows.items():
            row.setChecked(kind in g.kinds)
        self.turn_row.setEnabled("spiral" in g.kinds)
        self.divisions.setValue(g.divisions, emit=False)
        self.divisions.setEnabled("grid" in g.kinds)
        self.width.setValue(round(g.thickness), emit=False)
        self.opacity.setValue(round(g.opacity * 100), emit=False)
        self.color_row.setIcon(swatch_icon(g.color, 16))
        self.export_row.setChecked(g.include_in_export)

    def show_at(self, anchor):
        self.sync()
        place_popup(self.popup, anchor)
