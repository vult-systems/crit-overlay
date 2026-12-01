"""The Fill panel: a rectangle's or ellipse's optional fill, opened from the
properties row's fill chip. Fill on or off, its own color (the shared
color picker) and opacity, and whether the outline is drawn (off makes a
fill-only shape). The outline's color, width and line style stay in the
properties row.

Every control calls Overlay._set_fill, so the chip, this panel and the
shape they edit (the next one, the one just made, or the selected one)
show one state."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QVBoxLayout

from . import icons
from . import theme
from .color_popup import swatch_icon
from .critique_popup import CAPTION_WIDTH, PANEL_WIDTH, VALUE_WIDTH, _style, _toggle
from .ui_widgets import HatchRule, MenuRow, PanelFrame, PanelHeader, percent_field, place_popup


def fill_icon(state, size=16):
    """The fill chip's swatch: the fill at its opacity over a checker, or an
    empty swatch struck through when there is none."""
    def draw():
        pm = QPixmap(size * 2, size * 2)
        pm.setDevicePixelRatio(2)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1, 1, size - 2, size - 2)
        p.setPen(QColor(theme.P.border_strong))
        p.setBrush(QColor(theme.P.surface))
        p.drawRoundedRect(r, 4, 4)
        if state["on"]:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.P.surface_inset))
            half = r.width() / 2
            p.drawRect(QRectF(r.left() + half, r.top(), half, half))
            p.drawRect(QRectF(r.left(), r.top() + half, half, half))
            c = QColor(state["color"])
            c.setAlphaF(state["opacity"])
            p.setBrush(c)
            p.setPen(QColor(theme.P.border_strong))
            p.drawRoundedRect(r, 4, 4)
        else:
            p.setPen(QPen(QColor(theme.P.ink_subtle), 1.2))
            p.drawLine(QPointF(r.left() + 3, r.bottom() - 3), QPointF(r.right() - 3, r.top() + 3))
        p.end()
        return QIcon(pm)
    return icons.themed(draw)


class FillPopup(PanelFrame):
    def __init__(self, overlay):
        super().__init__()
        o = self._overlay = overlay
        theme.style(self, theme.toolbar_style, theme.field_style, theme.menu_style, _style)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(8)
        self.header = PanelHeader(self, "Fill", "fill", fill_icon(o.fill_state()))
        v.addWidget(self.header)
        v.addSpacing(4)
        self.fill_row = _toggle(self, "Fill", "Fill the rectangle or ellipse",
                                lambda: self._do(o._set_fill, on=not o.fill_state()["on"]))
        v.addWidget(self.fill_row)
        self.color_row = MenuRow(self, None, "Color")
        self.color_row.setToolTip("The fill's own color: palette, any color, HEX, recent, favorites")
        self.color_row.clicked.connect(lambda: o._show_fill_color_popup(self.color_row))
        v.addWidget(self.color_row)
        self.opacity = percent_field("Opacity", 5, 100, "The fill's own opacity (the outline keeps its own)",
                                     self, width=PANEL_WIDTH, track=True)
        self.opacity.flat = True
        self.opacity.caption_width, self.opacity.value_width = CAPTION_WIDTH - 12, VALUE_WIDTH
        self.opacity.valueChanged.connect(lambda val: self._do(o._set_fill, opacity=val / 100.0))
        v.addWidget(self.opacity)
        v.addWidget(HatchRule(self))
        self.outline_row = _toggle(self, "Outline", "Draw the outline; off leaves the fill alone",
                                   lambda: self._do(o._set_fill, outline=not o.fill_state()["outline"]))
        v.addWidget(self.outline_row)
        self.setFixedWidth(PANEL_WIDTH + 32)

    def _do(self, fn, **kw):
        fn(**kw)
        self.sync()

    def sync(self):
        st = self._overlay.fill_state()
        self.header.set_icon(fill_icon(st))
        self.fill_row.set_indicator("check", st["on"])
        self.color_row.setIcon(swatch_icon(st["color"], 16))
        self.color_row.setEnabled(st["on"])
        self.opacity.setValue(round(st["opacity"] * 100), emit=False)
        self.opacity.setEnabled(st["on"])
        self.outline_row.set_indicator("check", st["outline"])
        # Fill-only needs a fill: with none, the outline stays.
        self.outline_row.setEnabled(st["on"])
        self.adjustSize()

    def show_below(self, widget):
        self.sync()
        place_popup(self, widget)
