"""The Treatments panel: what a region (rectangle, ellipse or lasso) does,
changed at any time without redrawing it. Opened from the properties
row's treatments chip. The outline, a fill (its own color and opacity), a
hatch (diagonal or crossed) and Dim the rest (a spotlight: everything
outside it dims, at the one strength all spotlights share). The outline's
color, width and line style stay in the properties row.

Every control calls Overlay._set_fill (or _set_spot for the strength), so
the chip, this panel and the region they edit (the next one, the one just
made, or the selected one) show one state."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QVBoxLayout

from . import icons
from . import theme
from .color_popup import swatch_icon
from .critique_popup import CAPTION_WIDTH, PANEL_WIDTH, VALUE_WIDTH, _labelled, _style, _toggle
from .ui_widgets import HatchRule, MenuRow, PanelFrame, PanelHeader, percent_field, place_popup, seg_row

HATCH_LABELS = (("none", "None"), ("hatch", "Hatch"), ("cross", "Cross"))


def fill_icon(state, size=16):
    """The treatments chip's swatch: the fill at its opacity over a checker,
    its hatch over that, a dimmed frame for a spotlight; struck through when
    nothing fills it."""
    def draw():
        pm = QPixmap(size * 2, size * 2)
        pm.setDevicePixelRatio(2)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1, 1, size - 2, size - 2)
        p.setPen(QColor(theme.P.border_strong))
        p.setBrush(QColor(theme.P.ink_subtle) if state.get("dim") else QColor(theme.P.surface))
        p.drawRoundedRect(r, 4, 4)
        inner = r.adjusted(3, 3, -3, -3) if state.get("dim") else r
        if state.get("dim"):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.P.surface))
            p.drawRoundedRect(inner, 2, 2)
        if state["on"]:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.P.surface_inset))
            half = inner.width() / 2
            p.drawRect(QRectF(inner.left() + half, inner.top(), half, half))
            p.drawRect(QRectF(inner.left(), inner.top() + half, half, half))
            c = QColor(state["color"])
            c.setAlphaF(state["opacity"])
            p.setBrush(c)
            p.drawRoundedRect(inner, 3, 3)
        hatch = state.get("hatch", "none")
        if hatch != "none":
            p.save()
            p.setClipRect(inner)
            p.setPen(QPen(QColor(theme.P.ink_muted), 1.0))
            step = 4.0
            k = -inner.height()
            while k < inner.width():
                p.drawLine(QPointF(inner.left() + k, inner.bottom()), QPointF(inner.left() + k + inner.height(),
                                                                              inner.top()))
                if hatch == "cross":
                    p.drawLine(QPointF(inner.left() + k, inner.top()), QPointF(inner.left() + k + inner.height(),
                                                                               inner.bottom()))
                k += step
            p.restore()
        if not state["on"] and hatch == "none" and not state.get("dim"):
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
        self.header = PanelHeader(self, "Treatments", "fill", fill_icon(o.fill_state()))
        v.addWidget(self.header)
        v.addSpacing(4)
        self.outline_row = _toggle(self, "Outline", "The region's edge in the row's color, width and line style",
                                   lambda: self._do(o._set_fill, outline=not o.fill_state()["outline"]))
        v.addWidget(self.outline_row)
        v.addWidget(HatchRule(self))
        self.fill_row = _toggle(self, "Fill", "Fill the region",
                                lambda: self._do(o._set_fill, on=not o.fill_state()["on"]))
        v.addWidget(self.fill_row)
        self.color_row = MenuRow(self, None, "Color")
        self.color_row.setToolTip("The fill's own color: palette, any color, HEX, recent, favorites")
        self.color_row.clicked.connect(lambda: o._show_fill_color_popup(self.color_row))
        v.addWidget(self.color_row)
        self.opacity = self._track("Opacity", 5, 100, "The fill's own opacity (the outline keeps its own)",
                                   lambda val: self._do(o._set_fill, opacity=val / 100.0))
        v.addWidget(self.opacity)
        v.addWidget(HatchRule(self))
        row, self.hatch_btns = seg_row(self, HATCH_LABELS, lambda h: self._do(o._set_fill, hatch=h),
                                       "Lines across the region in its color")
        v.addLayout(_labelled(self, "HATCH", row))
        v.addWidget(HatchRule(self))
        self.dim_row = _toggle(self, "Dim the rest", "A spotlight: everything outside the region dims",
                               lambda: self._do(o._set_fill, dim=not o.fill_state()["dim"]))
        v.addWidget(self.dim_row)
        self.strength = self._track("Strength", 0, 90, "How far everything outside dims (one strength for every "
                                    "spotlight)", lambda val: self._do(o._set_spot, dim=val / 100.0))
        v.addWidget(self.strength)
        self.setFixedWidth(PANEL_WIDTH + 32)

    def _track(self, caption, lo, hi, tip, slot):
        f = percent_field(caption, lo, hi, tip, self, width=PANEL_WIDTH, track=True)
        f.flat = True
        f.caption_width, f.value_width = CAPTION_WIDTH - 12, VALUE_WIDTH
        f.valueChanged.connect(slot)
        return f

    def _do(self, fn, **kw):
        fn(**kw)
        self.sync()

    def sync(self):
        o = self._overlay
        st = o.fill_state()
        self.header.set_icon(fill_icon(st))
        self.fill_row.set_indicator("check", st["on"])
        self.color_row.setIcon(swatch_icon(st["color"], 16))
        self.color_row.setEnabled(st["on"])
        self.opacity.setValue(round(st["opacity"] * 100), emit=False)
        self.opacity.setEnabled(st["on"])
        for key, b in self.hatch_btns.items():
            b.setChecked(key == st["hatch"])
        self.dim_row.set_indicator("check", st["dim"])
        self.strength.setValue(round(o.spot_dim * 100), emit=False)
        self.strength.setEnabled(st["dim"])
        self.outline_row.set_indicator("check", st["outline"])
        # The outline turns off only while something else shows the region.
        self.outline_row.setEnabled(st["on"] or st["hatch"] != "none" or st["dim"])
        self.adjustSize()

    def show_below(self, widget):
        self.sync()
        place_popup(self, widget)
