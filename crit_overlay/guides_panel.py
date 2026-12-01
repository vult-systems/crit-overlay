"""The Canvas HUD's composition guides panel.

One guide at a time, picked from thumbnails of the real guide geometry
under a larger preview of it over the capture: picking another replaces
it, picking the one that is on turns it off. Its own setting sits right under it and
only while it is on (grid size under Grid, the turn under Golden spiral).
Color, width and opacity are a section below. Show guides (G) hides the
guide without forgetting which one it is. Include in export is on by
default and applies only while a guide is shown."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from . import theme
from . import guides
from . import strokes
from . import icons
from .analysis_panel import CAPTION_WIDTH, PANEL_WIDTH, SUB_WIDTH, TRACK_WIDTH, VALUE_WIDTH, _int_field
from .color_popup import swatch_icon
from .instrument import GuidePreview, GuideThumb
from .ui_widgets import MenuRow, PanelHeader, ScrubField, percent_field, place_popup, popup_frame


def _heading(pop, v, text):
    cap = QLabel(text, pop)
    cap.setObjectName("MenuHeading")
    v.addWidget(cap)
    return cap


def _float_parse(text):
    try:
        return float(text.strip())
    except ValueError:
        return None


def _sub(pop, v, *widgets):
    """A row indented under the option it belongs to."""
    w = QWidget(pop)
    h = QHBoxLayout(w)
    h.setContentsMargins(4, 2, 0, 2)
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
        v.addSpacing(6)
        # The chosen guide over the capture, as it will draw (instrument.GuidePreview).
        self.preview = GuidePreview(pop, o)
        v.addWidget(self.preview)
        v.addSpacing(8)
        self.rows = {}
        self.divisions = _int_field("Cells", 2, 16, lambda val: f"{int(val)} x {int(val)}", 1,
                                    "Grid: cells across and down", pop, width=SUB_WIDTH)
        self.divisions.valueChanged.connect(lambda val: o.set_guides(divisions=int(val)))
        self.turn_row = MenuRow(pop, icons.build_icon("rotate"), "Turn spiral")
        self.turn_row.setToolTip("Wind the golden spiral into the next corner")
        self.turn_row.clicked.connect(lambda: o.set_guides(spiral_turn=(o.guides.spiral_turn + 1) % 4))
        self.turn_row.setMinimumWidth(150)
        # One guide at a time: thumbnails of the real guide geometry.
        thumbs = QGridLayout()
        thumbs.setHorizontalSpacing(6)
        thumbs.setVerticalSpacing(4)
        short = {"thirds": "Thirds", "golden": "Golden ratio", "spiral": "Spiral", "center": "Center",
                 "diagonals": "Diagonals"}
        for i, kind in enumerate(guides.KINDS):
            thumb = GuideThumb(pop, kind, short.get(kind, guides.LABELS[kind]),
                               lambda k=kind: o.set_guide(k, k not in o.guides.kinds))
            thumbs.addWidget(thumb, i // 3, i % 3)
            self.rows[kind] = thumb
        v.addLayout(thumbs)
        # The chosen guide's own setting, right under the thumbnails.
        self.grid_sub = _sub(pop, v, self.divisions)
        self.spiral_sub = _sub(pop, v, self.turn_row)
        self.visible_row = MenuRow(pop, None, "Show guides", "G")
        self.visible_row.setToolTip("Hide or show the guide, keeping which one is chosen")
        self.visible_row.clicked.connect(lambda: o.set_guides(visible=not o.guides.visible))
        v.addWidget(self.visible_row)

        _heading(pop, v, "APPEARANCE")
        # Line style: dotted (the default) or solid, and the dot spacing.
        line = QHBoxLayout()
        line.setContentsMargins(4, 0, 0, 2)
        line.setSpacing(2)
        self.style_btns = {}
        for style in ("dotted", "solid"):
            b = QToolButton(pop)
            b.setObjectName("Seg")
            b.setText(strokes.LABELS[style])
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setToolTip(f"{strokes.LABELS[style]} guide lines")
            b.clicked.connect(lambda checked=False, st=style: o.set_guides(style=st))
            line.addWidget(b)
            self.style_btns[style] = b
        line.addStretch(1)
        v.addLayout(line)
        lo, hi = strokes.SPACING_RANGE
        self.spacing = ScrubField("Spacing", lo, hi, lambda val: round(val * 2), lambda pos: pos / 2,
                                  lambda val: f"{val:.1f}", _float_parse, lambda val, st: val + st * 0.5,
                                  "Dot spacing, in dot widths", pop, positions=int(hi * 2), width=TRACK_WIDTH,
                                  track=True)
        self.spacing.valueChanged.connect(lambda val: o.set_guides(spacing=float(val)))
        self.color_row = MenuRow(pop, None, "Color")
        self.color_row.clicked.connect(lambda: o._show_guides_color_popup(self.color_row))
        v.addWidget(self.color_row)
        self.width = ScrubField("Width", 0.5, 6, lambda val: round(val * 2), lambda pos: pos / 2, lambda val: f"{val:g}px",
                                _float_parse, lambda val, st: round(val * 2 + st) / 2,
                                "Line width on screen (a dotted line's dot size)", pop, positions=12,
                                width=TRACK_WIDTH, track=True)
        self.width.valueChanged.connect(lambda val: o.set_guides(thickness=float(val)))
        self.opacity = percent_field("Opacity", 10, 100, "Guide opacity", pop, width=TRACK_WIDTH, track=True)
        self.opacity.valueChanged.connect(lambda val: o.set_guides(opacity=val / 100.0))
        for f in (self.spacing, self.width, self.opacity):
            f.flat = True
            f.caption_width, f.value_width = CAPTION_WIDTH, VALUE_WIDTH
            row = QWidget(pop)
            h = QHBoxLayout(row)
            h.setContentsMargins(4, 0, 0, 0)
            h.addWidget(f)
            v.addWidget(row)

        self.export_row = MenuRow(pop, None, "Include in export")
        self.export_row.setToolTip("Save the guide with F9 while it is shown (on screen only otherwise)")
        self.export_row.clicked.connect(lambda: o.set_guides(include_in_export=not o.guides.include_in_export))
        v.addWidget(self.export_row)
        pop.setFixedWidth(PANEL_WIDTH)

    def sync(self):
        g = self._overlay.guides
        self.visible_row.set_indicator("check", g.visible)
        for kind, row in self.rows.items():
            row.setChecked(kind in g.kinds)
            row.setEnabled(g.visible)
        self.preview.update()
        self.grid_sub.setVisible("grid" in g.kinds)
        self.spiral_sub.setVisible("spiral" in g.kinds)
        self.divisions.setValue(g.divisions, emit=False)
        self.width.setValue(g.thickness, emit=False)
        for style, b in self.style_btns.items():
            b.setChecked(style == g.style)
        self.spacing.setValue(g.spacing, emit=False)
        self.spacing.parentWidget().setVisible(g.style == "dotted")
        self.opacity.setValue(round(g.opacity * 100), emit=False)
        self.color_row.setIcon(swatch_icon(g.color, 16))
        self.export_row.set_indicator("check", g.include_in_export)
        self.export_row.setEnabled(g.shown())
        self.popup.adjustSize()

    def show_at(self, anchor):
        self.sync()
        place_popup(self.popup, anchor)
