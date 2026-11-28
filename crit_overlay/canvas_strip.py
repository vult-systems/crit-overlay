"""The canvas strip: controls for the captured canvas itself, docked under
it.

The main toolbar holds the creative tools and the selected tool's
properties; the More menu holds application commands. Settings that belong
to the capture's canvas (today the annotation margin) sit in this small
strip next to the canvas they change, so they are in view as soon as a
capture opens.

A child widget of the overlay, like the toolbar: no separate window, so it
never takes focus or pen input away from the canvas (see ui_widgets'
popups for why that matters), and it hides with the rest of the interface.
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QToolButton

from . import constants as C
from . import icons
from .ui_widgets import percent_field, px_field


class CanvasStrip(QFrame):
    HEIGHT = 40  # fixed, so the capture fit can keep room for it

    def __init__(self, overlay):
        super().__init__(overlay)
        self.setFixedHeight(self.HEIGHT)
        self._overlay = overlay
        self.setObjectName("Toolbar")
        self.setStyleSheet(C.TOOLBAR_STYLE + C.FIELD_STYLE)
        h = QHBoxLayout(self)
        h.setContentsMargins(6, 4, 6, 4)
        h.setSpacing(4)

        # Says its state in words: a checked button alone didn't read as an
        # on/off switch (#13).
        self.toggle = QToolButton(self)
        self.toggle.setObjectName("Chip")
        self.toggle.setCheckable(True)
        self.toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.toggle.setIcon(icons.build_icon("margin"))
        self.toggle.setIconSize(QSize(16, 16))
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setFixedWidth(104)
        self.toggle.toggled.connect(overlay.set_margin_enabled)
        overlay._hoverable(self.toggle, "Annotation margin around the capture: room to write notes")
        h.addWidget(self.toggle)

        self.size_field = px_field("Width", C.MARGIN_MIN_SIZE, C.MARGIN_MAX_SIZE,
                                   "Margin width: drag, scroll or click", self)
        self.size_field.valueChanged.connect(overlay.set_margin_size)
        h.addWidget(self.size_field)

        self.swatches = {}
        for name, hex_color in (("white", "#ffffff"), ("black", "#000000")):
            b = QToolButton(self)
            b.setObjectName("Swatch")
            b.setIcon(icons.build_color_swatch_icon(hex_color))
            b.setIconSize(QSize(18, 18))
            b.setCheckable(True)
            b.setAutoRaise(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda checked=False, n=name: overlay.set_margin_color(n))
            overlay._hoverable(b, f"{name.capitalize()} margin")
            h.addWidget(b)
            self.swatches[name] = b

        self.opacity_field = percent_field("Opacity", 10, 100, "Margin opacity: drag, scroll or click", self)
        self.opacity_field.setFixedWidth(104)
        self.opacity_field.valueChanged.connect(lambda v: overlay.set_margin_opacity(v / 100.0))
        h.addWidget(self.opacity_field)

        self.reset_btn = QToolButton(self)
        self.reset_btn.setObjectName("Link")
        self.reset_btn.setText("Reset")
        self.reset_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.reset_btn.clicked.connect(overlay.reset_margin)
        overlay._hoverable(self.reset_btn, "Default margin width, color and opacity")
        h.addWidget(self.reset_btn)
        self.sync()
        self.adjustSize()

    def sync(self):
        """Show the overlay's current margin settings (they also change by
        hotkey, Reset and loaded settings)."""
        o = self._overlay
        widgets = (self.toggle, self.size_field, self.opacity_field, *self.swatches.values())
        for w in widgets:
            w.blockSignals(True)
        self.toggle.setChecked(o.margin_enabled)
        self.toggle.setText("Margin on" if o.margin_enabled else "Margin off")
        self.size_field.setValue(o.margin_size, emit=False)
        self.opacity_field.setValue(int(round(o.margin_opacity * 100)), emit=False)
        for name, b in self.swatches.items():
            b.setChecked(name == o.margin_color)
        for w in widgets:
            w.blockSignals(False)
        self.reset_btn.setEnabled((o.margin_size, o.margin_color, o.margin_opacity) !=
                                  (C.DEFAULT_MARGIN_SIZE, C.DEFAULT_MARGIN_COLOR, C.DEFAULT_MARGIN_OPACITY))
