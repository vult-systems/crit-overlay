"""A one-row popup for picking the critique tool (detail callout,
spotlight, numbered marker: models.CRITIQUE's order), opened from the
toolbar's critique button. Same pattern as ShapePopup, with a diagram of
what the current tool will do, drawn from its settings."""

from . import theme
from .shape_popup import tool_row
from .instrument import CritiqueDiagram
from .ui_widgets import PanelFrame, place_popup

CRITIQUE_NAMES = {"callout": "Detail callout", "spotlight": "Spotlight", "marker": "Numbered marker"}
CRITIQUE_LABELS = {
    "callout": "Detail callout: drag a region to magnify",
    "spotlight": "Spotlight: drag a region; the rest of the image dims",
    "marker": "Numbered marker: click to place the next number",
}


class CritiquePopup(PanelFrame):
    def __init__(self, overlay):
        super().__init__()
        self._overlay = overlay
        theme.style(self, theme.toolbar_style)
        self.buttons = tool_row(self, "Critique", "critique", CRITIQUE_LABELS, lambda label: f"{label} (K cycles)")
        # What the current tool will do, from its settings (instrument.CritiqueDiagram).
        self.diagram = CritiqueDiagram(self, overlay)
        self.layout().addSpacing(4)
        self.layout().addWidget(self.diagram)

    def _pick(self, tool):
        self._overlay._set_mode(tool)
        self.close()

    def show_below(self, widget):
        for tool, btn in self.buttons.items():
            btn.setChecked(tool == self._overlay.mode)
        self.diagram.update()
        self.adjustSize()
        place_popup(self, widget)
