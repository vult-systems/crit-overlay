"""A one-row popup for picking the shape tool, opened from the toolbar's
shape button. Same pattern as ColorPopup."""

from PySide6.QtCore import QSize
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QVBoxLayout

from . import constants as C
from . import icons
from . import theme
from .ui_widgets import PanelFrame, PanelHeader, place_popup

SHAPE_LABELS = {
    "rect": "Rectangle",
    "ellipse": "Ellipse",
    "line": "Line",
    "arrow": "Arrow",
}


def tool_row(popup, title, key, tools, tooltip):
    """A small picker: a minimal header over one row of tool icons.
    Returns {tool: button}; each button calls popup._pick(tool)."""
    outer = QVBoxLayout(popup)
    outer.setContentsMargins(6, 6, 6, 6)
    outer.setSpacing(4)
    outer.addWidget(PanelHeader(popup, title, key, level="minimal"))
    layout = QHBoxLayout()
    layout.setSpacing(2)
    outer.addLayout(layout)
    buttons = {}
    for tool, label in tools.items():
        btn = QToolButton(popup)
        btn.setIcon(icons.build_icon(tool, active_color=theme.P.active_ink))
        btn.setIconSize(QSize(20, 20))
        btn.setAutoRaise(True)
        btn.setCheckable(True)
        btn.setToolTip(tooltip(label))
        btn.clicked.connect(lambda checked=False, t=tool: popup._pick(t))
        layout.addWidget(btn)
        buttons[tool] = btn
    return buttons


class ShapePopup(PanelFrame):
    def __init__(self, overlay):
        super().__init__()
        self._overlay = overlay
        self.setStyleSheet(C.TOOLBAR_STYLE)
        self.buttons = tool_row(self, "Shapes", "shapes", SHAPE_LABELS, lambda label: f"{label} (Shift constrains)")

    def _pick(self, shape):
        self._overlay._set_mode(shape)
        self.close()

    def show_below(self, widget):
        for shape, btn in self.buttons.items():
            btn.setChecked(shape == self._overlay.mode)
        self.adjustSize()
        place_popup(self, widget)
