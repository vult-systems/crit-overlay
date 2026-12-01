"""The critique tool panel: the three critique tools (detail callout,
spotlight, numbered marker: models.CRITIQUE's order), a diagram of what the
current tool will do drawn from its settings (instrument.CritiqueDiagram),
and that tool's settings beside it. Opened by clicking the critique tool
again (as the shape and brush tools open theirs).

Every control calls the overlay's own setters, the same ones as the
toolbar's properties row (which stays the quick way to the common
settings), so both always show one state and edits to a selected or
just-made annotation stay single undo steps.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QStackedWidget, QToolButton, QVBoxLayout, QWidget

from . import strokes
from . import theme
from .instrument import CritiqueDiagram
from .shape_popup import tool_row
from .ui_widgets import PanelFrame, ScrubField, percent_field, place_popup, px_field

CRITIQUE_NAMES = {"callout": "Detail callout", "spotlight": "Spotlight", "marker": "Numbered marker"}
CRITIQUE_LABELS = {
    "callout": "Detail callout: drag a region to magnify",
    "spotlight": "Spotlight: drag a region; the rest of the image dims",
    "marker": "Numbered marker: click to place the next number",
}
PANEL_WIDTH = 300


def _seg(parent, options, on_pick, tip=""):
    """A row of segmented buttons: {value: button}."""
    row = QHBoxLayout()
    row.setSpacing(2)
    buttons = {}
    for value, label in options:
        b = QToolButton(parent)
        b.setObjectName("Seg")
        b.setText(label)
        b.setCheckable(True)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if tip:
            b.setToolTip(tip)
        b.clicked.connect(lambda checked=False, v=value: on_pick(v))
        row.addWidget(b)
        buttons[value] = b
    row.addStretch(1)
    return row, buttons


def _caption(parent, text):
    cap = QLabel(text, parent)
    cap.setObjectName("SliderCaption")
    return cap


class CritiquePopup(PanelFrame):
    def __init__(self, overlay):
        super().__init__()
        o = self._overlay = overlay
        theme.style(self, theme.toolbar_style, theme.field_style)
        self.buttons = tool_row(self, "Critique", "critique", CRITIQUE_LABELS, lambda label: f"{label} (K cycles)")
        v = self.layout()
        v.setContentsMargins(12, 10, 12, 12)
        v.setSpacing(8)
        self.name = QLabel("", self)
        self.name.setObjectName("PanelTitle")
        v.addWidget(self.name)
        self.diagram = CritiqueDiagram(self, overlay)
        v.addWidget(self.diagram)
        self.stack = QStackedWidget(self)
        v.addWidget(self.stack)
        self.pages = {}

        # -- detail callout ---------------------------------------------------------------
        page = QWidget(self)
        pv = QVBoxLayout(page)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(6)
        row, self.callout_shape = _seg(page, (("ellipse", "Ellipse"), ("rect", "Rect")),
                                       lambda s: self._do(o._set_callout, shape=s))
        pv.addLayout(row)
        self.callout_zoom = ScrubField("Zoom", 100, 1200, lambda val: int(round(val)), lambda pos: int(pos),
                                       lambda val: f"{val / 100:g}x", self._parse_zoom,
                                       lambda val, st: int(round(val)) + st * 25,
                                       "Magnification: drag, scroll or click to type", page, width=PANEL_WIDTH - 24,
                                       track=True)
        self.callout_zoom.valueChanged.connect(lambda val: self._do(o._set_callout, mag=val / 100.0))
        pv.addWidget(self.callout_zoom)
        row, self.callout_lines = _seg(page, ((True, "Connector lines"),), lambda _v: self._do(
            o._set_callout, lines=not o.callout_lines))
        pv.addLayout(row)
        row, self.callout_style = _seg(page, [(st, strokes.LABELS[st]) for st in strokes.STYLES],
                                       lambda st: self._do(o._set_line_style, st), "Outline and connector lines")
        row.insertWidget(0, _caption(page, "LINE"))
        pv.addLayout(row)
        self._add("callout", page)

        # -- spotlight ----------------------------------------------------------------------
        page = QWidget(self)
        pv = QVBoxLayout(page)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(6)
        row, self.spot_shape = _seg(page, (("ellipse", "Ellipse"), ("rect", "Rect")),
                                    lambda s: self._do(o._set_spot, shape=s))
        pv.addLayout(row)
        self.spot_dim = percent_field("Dim", 10, 95, "How much the rest of the image dims", page,
                                      width=PANEL_WIDTH - 24, track=True)
        self.spot_dim.valueChanged.connect(lambda val: self._do(o._set_spot, dim=val / 100.0))
        pv.addWidget(self.spot_dim)
        row, self.spot_edge = _seg(page, ((True, "Soft edge"),), lambda _v: self._do(o._set_spot,
                                                                                     edge=not o.spot_edge))
        pv.addLayout(row)
        row, self.spot_multi = _seg(page, ((False, "Single"), (True, "Multiple")),
                                    lambda m: self._do(o._set_spot, multi=m),
                                    "Single: a new spotlight replaces the last. Multiple: they add up")
        pv.addLayout(row)
        self._add("spotlight", page)

        # -- numbered marker ------------------------------------------------------------------
        page = QWidget(self)
        pv = QVBoxLayout(page)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(6)
        row, self.marker_style = _seg(page, (("circle", "Circle"), ("square", "Square")),
                                      lambda s: self._do(o._set_marker_style, s))
        pv.addLayout(row)
        self.marker_next = ScrubField("Next", 1, 999, lambda val: int(round(val)), lambda pos: int(pos),
                                      lambda val: f"{int(val)}", lambda t: int(t) if t.strip().isdigit() else None,
                                      lambda val, st: int(round(val)) + st, "The number the next marker gets",
                                      page, width=PANEL_WIDTH - 24, track=True)
        self.marker_next.valueChanged.connect(lambda val: self._do(o._set_marker_next, val))
        pv.addWidget(self.marker_next)
        self.marker_size = px_field("Size", 12, 120, "Marker size on screen", page, width=PANEL_WIDTH - 24,
                                    track=True)
        self.marker_size.valueChanged.connect(lambda val: self._do(o._set_marker_size, val))
        pv.addWidget(self.marker_size)
        row, self.marker_text = _seg(page, (("auto", "Auto"), ("light", "Light"), ("dark", "Dark")),
                                     self._set_marker_text, "Number color")
        row.insertWidget(0, _caption(page, "NUMBER"))
        pv.addLayout(row)
        restart = QToolButton(page)
        restart.setObjectName("Seg")
        restart.setText("Restart at 1  (Shift+N)")
        restart.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        restart.clicked.connect(lambda: self._do(o.restart_numbering))
        pv.addWidget(restart)
        self._add("marker", page)
        self.setFixedWidth(PANEL_WIDTH + self.contentsMargins().left() + self.contentsMargins().right())

    def _add(self, tool, page):
        self.pages[tool] = page
        self.stack.addWidget(page)

    @staticmethod
    def _parse_zoom(text):
        t = text.lower().replace("x", "").strip()
        try:
            return int(round(float(t) * 100))
        except ValueError:
            return None

    def _do(self, fn, *args, **kw):
        fn(*args, **kw)
        self.sync()

    def _set_marker_text(self, target):
        o = self._overlay
        for _ in range(3):
            if o.marker_text == target:
                break
            o._cycle_marker_text()
        self.sync()

    def _pick(self, tool):
        self._overlay._set_mode(tool)
        self.sync()

    def tool(self):
        return self.diagram.tool()

    def sync(self):
        o = self._overlay
        tool = self.tool()
        for t, btn in self.buttons.items():
            btn.setChecked(t == o.mode)
        self.name.setText(CRITIQUE_NAMES[tool])
        self.stack.setCurrentWidget(self.pages[tool])
        for widget in self.pages.values():
            widget.setVisible(widget is self.pages[tool])

        def check(buttons, value):
            for k, b in buttons.items():
                b.setChecked(k == value)
        check(self.callout_shape, o.callout_shape)
        self.callout_zoom.setValue(round(o.callout_mag * 100), emit=False)
        check(self.callout_lines, True if o.callout_lines else None)
        check(self.callout_style, o.line_style)
        check(self.spot_shape, o.spot_shape)
        self.spot_dim.setValue(round(o.spot_dim * 100), emit=False)
        check(self.spot_edge, True if o.spot_edge else None)
        check(self.spot_multi, o.spot_multi)
        check(self.marker_style, o.marker_style)
        self.marker_next.setValue(o.marker_next, emit=False)
        self.marker_size.setValue(o.marker_size, emit=False)
        check(self.marker_text, o.marker_text)
        self.diagram.update()
        self.stack.adjustSize()
        self.adjustSize()

    def show_below(self, widget):
        self.sync()
        place_popup(self, widget)
