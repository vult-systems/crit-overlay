"""A one-row popup for picking the critique tool (numbered marker,
spotlight, detail callout), opened from the toolbar's critique button.
Same pattern as ShapePopup."""

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QFrame, QHBoxLayout, QToolButton

from . import constants as C
from . import icons
from .ui_widgets import make_panel, place_popup

CRITIQUE_LABELS = {
    "marker": "Numbered marker: click to place the next number",
    "spotlight": "Spotlight: drag a region; the rest of the image dims",
    "callout": "Detail callout: drag a region to magnify",
}


class CritiquePopup(QFrame):
    def __init__(self, overlay):
        super().__init__(None)
        make_panel(self)
        self._overlay = overlay
        self.setObjectName("Toolbar")
        self.setStyleSheet(C.TOOLBAR_STYLE)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(2)
        self.buttons = {}
        for tool, label in CRITIQUE_LABELS.items():
            btn = QToolButton(self)
            btn.setIcon(icons.build_icon(tool))
            btn.setIconSize(QSize(20, 20))
            btn.setAutoRaise(True)
            btn.setCheckable(True)
            btn.setToolTip(f"{label} (K cycles)")
            btn.clicked.connect(lambda checked=False, t=tool: self._pick(t))
            layout.addWidget(btn)
            self.buttons[tool] = btn

    def _pick(self, tool):
        self._overlay._set_mode(tool)
        self.close()

    def show_below(self, widget):
        for tool, btn in self.buttons.items():
            btn.setChecked(tool == self._overlay.mode)
        self.adjustSize()
        place_popup(self, widget)
