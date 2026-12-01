"""Brush options and the eraser popup, opened by clicking the Brush or
Eraser button while that tool is active (or the brush chip in the toolbar).

Brush options gathers what changes the drawing: the five brushes, each
shown by a stroke libmypaint actually painted (brush_preview, cached); size
and opacity; the selected brush's pressure controls; the pressure response
(every curve on one graph, instrument.PressureGraph); the stabilizer and
the brush cursor. Everything about how the brush feels is here, in view
(Preferences keeps only app-wide settings). Every control calls the
overlay's own setters, so the toolbar and this panel show one state.
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QVBoxLayout

from . import theme
from . import brush_preview
from . import brushes
from . import icons
from . import constants as C
from .instrument import PressureGraph
from .ui_widgets import PanelFrame, PanelHeader, percent_field, place_popup, size_field


def label_for(key):
    return brushes.LABELS.get(key, key)


def _button(parent, text, tooltip, slot):
    btn = QToolButton(parent)
    btn.setText(text)
    btn.setAutoRaise(True)
    btn.setCheckable(True)
    btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
    btn.setToolTip(tooltip)
    btn.clicked.connect(slot)
    return btn


class BrushPopup(PanelFrame):
    def __init__(self, overlay):
        super().__init__()
        self._overlay = overlay
        theme.style(self, theme.toolbar_style)
        dpr = max(1.0, float(overlay.devicePixelRatioF()))

        o = overlay
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 14)
        outer.setSpacing(8)
        self.buttons = {}
        self.header = PanelHeader(self, "Brush options", "brush", icons.build_icon("preset", size=16))
        outer.addWidget(self.header)
        row = QHBoxLayout()
        row.setSpacing(4)
        for key, preset in brushes.PRESETS.items():
            row.addWidget(self._tile(key, preset.label, 104, 40, dpr))
        outer.addLayout(row)

        body = QHBoxLayout()
        body.setSpacing(20)
        left = QVBoxLayout()
        left.setSpacing(8)
        # Size and opacity: the same setters as the toolbar's fields.
        self.size_field = size_field("Brush size: drag, scroll or click to type", self, track=True, width=250)
        self.size_field.valueChanged.connect(o._set_size)
        self.opacity_field = percent_field("Opacity", 5, 100, "Brush opacity", self, track=True, width=250)
        self.opacity_field.valueChanged.connect(o._set_opacity)
        for f in (self.size_field, self.opacity_field):
            f.flat = True
            left.addWidget(f)
        prow = QHBoxLayout()
        prow.setSpacing(2)
        cap = QLabel("PRESSURE CONTROLS", self)
        cap.setObjectName("SliderCaption")
        prow.addWidget(cap)
        prow.addSpacing(6)
        self.size_pressure_btn = _button(self, "Size", "Pen pressure changes the brush size",
                                         lambda checked=False: self._toggle(size=True))
        self.opacity_pressure_btn = _button(self, "Opacity", "Pen pressure changes the opacity",
                                            lambda checked=False: self._toggle(opacity=True))
        for b in (self.size_pressure_btn, self.opacity_pressure_btn):
            b.setObjectName("Seg")
            prow.addWidget(b)
        prow.addStretch(1)
        left.addLayout(prow)
        # The stabilizer (all brushes) as a track like size and opacity.
        self.smoothing = percent_field("Stabilizer", 0, 90, "Steadier lines that trail the pen (all brushes)",
                                       self, track=True, width=250)
        self.smoothing.flat = True
        self.smoothing.valueChanged.connect(lambda v: o._set_smoothing(v))
        left.addWidget(self.smoothing)
        # One label column and readout edge for the three tracks (D's rhythm).
        for f in (self.size_field, self.opacity_field, self.smoothing):
            f.caption_width, f.value_width = 84, 40
        crow = QHBoxLayout()
        crow.setSpacing(2)
        cap = QLabel("CURSOR", self)
        cap.setObjectName("SliderCaption")
        crow.addWidget(cap)
        crow.addSpacing(6)
        self.cursor_btns = {}
        for name, label, tip in (("outline", "Outline", "A circle the size of the brush"),
                                 ("crosshair", "Cross", "A small crosshair"), ("hidden", "Hidden", "No brush cursor")):
            b = _button(self, label, f"Brush cursor: {tip.lower()}",
                        lambda checked=False, n=name: (o._set_brush_cursor(n), self.sync()))
            b.setObjectName("Seg")
            crow.addWidget(b)
            self.cursor_btns[name] = b
        crow.addStretch(1)
        left.addLayout(crow)
        left.addStretch(1)
        body.addLayout(left)

        right = QVBoxLayout()
        right.setSpacing(4)
        cap = QLabel("PRESSURE RESPONSE  ·  ALL BRUSHES", self)
        cap.setObjectName("SliderCaption")
        right.addWidget(cap)
        self.pressure_graph = PressureGraph(self, lambda: o.pressure_curve, self._set_curve)
        self.pressure_graph.setFixedWidth(250)
        right.addWidget(self.pressure_graph)
        curves = QHBoxLayout()
        curves.setSpacing(2)
        self.curve_btns = {}
        for name in C.PRESSURE_CURVES:
            b = _button(self, name.capitalize(), f"Pressure response: {name}",
                        lambda checked=False, n=name: self._set_curve(n))
            b.setObjectName("Seg")
            curves.addWidget(b)
            self.curve_btns[name] = b
        curves.addStretch(1)
        right.addLayout(curves)
        body.addLayout(right)
        outer.addLayout(body)

    def _tile(self, key, label, w, h, dpr):
        btn = QToolButton(self)
        btn.setObjectName("Tile")
        btn.setCheckable(True)
        btn.setAutoRaise(True)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        # In the theme ink, so brushes compare on shape and texture; the
        # selected tile is amber, so its stroke takes the ink for amber.
        def icon(key=key):
            i = QIcon(brush_preview.preview(key, theme.P.ink, w, h, dpr))
            i.addPixmap(brush_preview.preview(key, theme.P.active_ink, w, h, dpr), QIcon.Mode.Normal,
                        QIcon.State.On)
            return i
        btn.setIcon(icons.themed(icon))
        btn.setIconSize(QSize(w, h))
        btn.setText(label)
        btn.setToolTip(label)
        f = QFont(btn.font())
        f.setBold(True)
        btn.setFont(f)
        btn.clicked.connect(lambda checked=False, k=key: self._pick(k))
        self.buttons[key] = btn
        return btn

    def _pick(self, key):
        self._overlay._set_brush_preset(key)
        self.sync()

    def _set_curve(self, name):
        self._overlay._set_pressure_curve(name)
        self.sync()

    def _toggle(self, size=False, opacity=False):
        s, o = self._overlay.pressure_flags()
        self._overlay.set_brush_pressure(size=(not s) if size else None, opacity=(not o) if opacity else None)
        self.sync()

    def sync(self):
        key = self._overlay.brush_preset
        for k, btn in self.buttons.items():
            btn.setChecked(k == key)
        s, o = self._overlay.pressure_flags()
        self.size_pressure_btn.setChecked(s)
        self.opacity_pressure_btn.setChecked(o)
        ov = self._overlay
        self.size_field.setValue(ov.brush_size, emit=False)
        self.opacity_field.setValue(round(ov.opacity * 100), emit=False)
        for name, b in self.curve_btns.items():
            b.setChecked(name == ov.pressure_curve)
        self.pressure_graph.update()
        self.smoothing.setValue(round(ov.smoothing * 100), emit=False)
        for name, b in self.cursor_btns.items():
            b.setChecked(name == ov.brush_cursor)
        self.adjustSize()

    def show_below(self, widget):
        self.sync()
        place_popup(self, widget)


class EraserPopup(PanelFrame):
    def __init__(self, overlay):
        super().__init__()
        self._overlay = overlay
        theme.style(self, theme.toolbar_style)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        outer.setSpacing(4)
        outer.addWidget(PanelHeader(self, "Eraser", "eraser", level="minimal"))
        layout = QHBoxLayout()
        layout.setSpacing(2)
        outer.addLayout(layout)
        self.buttons = {}
        for style, label, tip in (("hard", "Hard", "Clean, solid edge"),
                                  ("soft", "Soft", "Feathered edge; light pressure erases partly")):
            btn = _button(self, label, tip, lambda checked=False, s=style: self._pick(s))
            btn.setObjectName("Seg")
            layout.addWidget(btn)
            self.buttons[style] = btn
        layout.addStretch(1)

    def _pick(self, style):
        self._overlay._set_eraser_style(style)
        self.close()

    def show_below(self, widget):
        for style, btn in self.buttons.items():
            btn.setChecked(style == self._overlay.eraser_style)
        place_popup(self, widget)
