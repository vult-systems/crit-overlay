"""The critique panel, D's critique panels made one, and the critique
tools' only settings surface: opened by clicking the critique tool again or
the properties row's critique chip (as the brush tool and chip open Brush
options). With a critique annotation selected it shows and edits that one.

    [icon] Detail callout ··························· 001.4
    [ (o) ][ (+) ][ (1) ]                    the three critique tools
    (illustration of what the tool will do, from its settings)
    the tool's settings, in D's order and rhythm

- Detail callout: Ellipse / Rect, Zoom, the view's Size (a callout that
  exists: selected or just made), Connector lines; the outline's line style
  and width.
- Spotlight: Ellipse / Rect, Dim, the edge outline and its width, Single /
  Multiple.
- Numbered marker: Circle / Square, Size, number color, Next, Restart.

The outline width is the frame's stroke only, apart from the annotation's
size (a callout's view, a marker's size). Every control calls the overlay's
own setters, the same ones as the toolbar's properties row, so both show
one state and edits to a selected or just-made annotation stay single undo
steps.
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget

from . import icons
from . import strokes
from . import theme
from .instrument import CritiqueDiagram
from .models import CRITIQUE
from .ui_widgets import HatchRule, MenuRow, PanelFrame, PanelHeader, ScrubField, percent_field, place_popup, px_field

CRITIQUE_NAMES = {"callout": "Detail callout", "spotlight": "Spotlight", "marker": "Numbered marker"}
SHORT_NAMES = {"callout": "Callout", "spotlight": "Spotlight", "marker": "Marker"}
CRITIQUE_LABELS = {
    "callout": "Detail callout: drag a region to magnify",
    "spotlight": "Spotlight: drag a region; the rest of the image dims",
    "marker": "Numbered marker: click to place the next number",
}
PANEL_WIDTH = 236           # the body inside D's 16 px edge
CAPTION_WIDTH = 68          # every track's rail starts here
VALUE_WIDTH = 44            # and its readout ends here


def _style():
    # Equal segments across the panel need less side padding than free-width
    # ones; check rows start on the tracks' left edge; a row's caption reads
    # like a track's.
    return f'''
    QToolButton#Seg {{ padding: 4px 2px; }}
    QPushButton#MenuRow[toggle="true"] {{ padding-left: 2px; }}
    QLabel#SliderCaption[track="true"] {{ color: {theme.P.ink}; }}
'''


def _seg(parent, options, on_pick, tip=""):
    """D's segmented row: equal segments across the panel. {value: button}."""
    row = QHBoxLayout()
    row.setSpacing(3)
    buttons = {}
    for value, label in options:
        b = QToolButton(parent)
        b.setObjectName("Seg")
        b.setText(label)
        b.setCheckable(True)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        b.setMinimumWidth(0)
        if tip:
            b.setToolTip(tip)
        b.clicked.connect(lambda checked=False, v=value: on_pick(v))
        row.addWidget(b)
        buttons[value] = b
    return row, buttons


def _labelled(parent, caption, row):
    """A segmented row after a caption in the tracks' label column."""
    cap = QLabel(caption, parent)
    cap.setObjectName("SliderCaption")
    cap.setProperty("track", True)
    cap.setFixedWidth(CAPTION_WIDTH)
    row.insertWidget(0, cap)
    return row


def _track(field):
    field.flat = True
    field.caption_width, field.value_width = CAPTION_WIDTH - 12, VALUE_WIDTH
    return field


def _toggle(parent, text, tip, on_click):
    """D's toggle: a check box and its label."""
    row = MenuRow(parent, None, text)
    row.setProperty("toggle", True)   # the check box on the tracks' left edge (_STYLE)
    row.setToolTip(tip)
    row.set_indicator("check", False)
    row.clicked.connect(lambda checked=False: on_click())
    return row


def _page(parent):
    page = QWidget(parent)
    v = QVBoxLayout(page)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(8)
    return page, v


def outline_field(parent, tip):
    """The outline width (on-screen px, half-pixel steps)."""
    def parse(text):
        try:
            return float(text.lower().replace("px", "").strip())
        except ValueError:
            return None
    return _track(ScrubField("Outline", 1, 24, lambda v: int(round(v * 10)), lambda pos: pos / 10.0,
                             lambda v: f"{v:g}px", parse, lambda v, st: round(v * 2 + st) / 2, tip, parent,
                             positions=240, width=PANEL_WIDTH, track=True))


class CritiquePopup(PanelFrame):
    def __init__(self, overlay):
        super().__init__()
        o = self._overlay = overlay
        theme.style(self, theme.toolbar_style, theme.field_style, theme.menu_style, _style)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(8)
        self.header = PanelHeader(self, CRITIQUE_NAMES["callout"], "critique",
                                  icons.build_icon("callout", size=theme.M.icon_small))
        self.name = self.header.title
        v.addWidget(self.header)
        v.addSpacing(4)

        # The three tools as their glyphs (the header names the current
        # one), as the brush panel leads with its brushes.
        tools = QHBoxLayout()
        tools.setSpacing(3)
        self.buttons = {}
        for tool in CRITIQUE:
            b = QToolButton(self)
            b.setObjectName("Seg")
            b.setIcon(icons.build_icon(tool, active_color="active_ink"))
            b.setIconSize(QSize(18, 18))
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            b.setToolTip(f"{CRITIQUE_LABELS[tool]} (K cycles)")
            b.setAccessibleName(SHORT_NAMES[tool])
            b.clicked.connect(lambda checked=False, t=tool: self._pick(t))
            tools.addWidget(b)
            self.buttons[tool] = b
        v.addLayout(tools)

        self.diagram = CritiqueDiagram(self, overlay)
        v.addWidget(self.diagram)
        self.stack = QStackedWidget(self)
        v.addWidget(self.stack)
        self.pages = {}

        # -- detail callout ---------------------------------------------------------------
        page, pv = _page(self)
        row, self.callout_shape = _seg(page, (("ellipse", "Ellipse"), ("rect", "Rect")),
                                       lambda s: self._do(o._set_callout, shape=s))
        pv.addLayout(row)
        self.callout_zoom = _track(ScrubField(
            "Zoom", 100, 1200, lambda val: int(round(val)), lambda pos: int(pos), lambda val: f"{val / 100:.1f}x",
            self._parse_zoom, lambda val, st: int(round(val)) + st * 25,
            "Magnification: drag, scroll or click to type. Keeps the view's size", page, width=PANEL_WIDTH,
            track=True))
        self.callout_zoom.valueChanged.connect(lambda val: self._do(o._set_callout, mag=val / 100.0))
        pv.addWidget(self.callout_zoom)
        self.callout_size = _track(px_field("View", 24, 900, "The view's size (longer side). Keeps the zoom. For "
                                            "a callout that exists: selected or just made", page,
                                            width=PANEL_WIDTH, track=True))
        self.callout_size.valueChanged.connect(lambda val: self._do(o._set_callout, size=val))
        pv.addWidget(self.callout_size)
        self.callout_lines = _toggle(page, "Connector lines", "Lines joining the region to its magnified view",
                                     lambda: self._do(o._set_callout, lines=not o.critique_state()["callout_lines"]))
        pv.addWidget(self.callout_lines)
        pv.addWidget(HatchRule(page))
        row, self.callout_style = _seg(page, [(st, strokes.LABELS[st]) for st in strokes.STYLES],
                                       lambda st: self._do(o._set_line_style, st), "Outline and connector lines")
        pv.addLayout(_labelled(page, "LINE", row))
        self.callout_outline = outline_field(page, "Outline width of the region and its view (not the view's size)")
        self.callout_outline.valueChanged.connect(lambda val: self._do(o._set_critique_outline, val, "callout"))
        pv.addWidget(self.callout_outline)
        self._add("callout", page)

        # -- spotlight ----------------------------------------------------------------------
        page, pv = _page(self)
        row, self.spot_shape = _seg(page, (("ellipse", "Ellipse"), ("rect", "Rect")),
                                    lambda s: self._do(o._set_spot, shape=s))
        pv.addLayout(row)
        self.spot_dim = _track(percent_field("Dim", 10, 95, "How much the rest of the image dims (all spotlights)",
                                             page, width=PANEL_WIDTH, track=True))
        self.spot_dim.valueChanged.connect(lambda val: self._do(o._set_spot, dim=val / 100.0))
        pv.addWidget(self.spot_dim)
        self.spot_edge = _toggle(page, "Edge outline", "Outline the spotlight in the current color",
                                 lambda: self._do(o._set_spot, edge=not o.critique_state()["spot_edge"]))
        pv.addWidget(self.spot_edge)
        self.spot_outline = outline_field(page, "Width of the spotlight's edge outline")
        self.spot_outline.valueChanged.connect(lambda val: self._do(o._set_critique_outline, val, "spotlight"))
        pv.addWidget(self.spot_outline)
        row, self.spot_multi = _seg(page, ((False, "Single"), (True, "Multiple")),
                                    lambda m: self._do(o._set_spot, multi=m),
                                    "Single: a new spotlight replaces the last. Multiple: they add up")
        pv.addLayout(row)
        self._add("spotlight", page)

        # -- numbered marker ------------------------------------------------------------------
        page, pv = _page(self)
        row, self.marker_style = _seg(page, (("circle", "Circle"), ("square", "Square")),
                                      lambda s: self._do(o._set_marker_style, s))
        pv.addLayout(row)
        self.marker_size = _track(px_field("Size", 12, 120, "Marker size on screen", page, width=PANEL_WIDTH,
                                           track=True))
        self.marker_size.valueChanged.connect(lambda val: self._do(o._set_marker_size, val))
        pv.addWidget(self.marker_size)
        row, self.marker_text = _seg(page, (("auto", "Auto"), ("light", "Light"), ("dark", "Dark")),
                                     self._set_marker_text, "Number color")
        pv.addLayout(row)
        self.marker_next = _track(ScrubField(
            "Next", 1, 999, lambda val: int(round(val)), lambda pos: int(pos), lambda val: f"{int(val):02d}",
            lambda t: int(t) if t.strip().isdigit() else None, lambda val, st: int(round(val)) + st,
            "The number the next marker gets", page, width=PANEL_WIDTH, track=True))
        self.marker_next.valueChanged.connect(lambda val: self._do(o._set_marker_next, val))
        pv.addWidget(self.marker_next)
        self.restart = MenuRow(page, None, "Restart at 1", "Shift+N")
        self.restart.setToolTip("The next marker gets 1")
        self.restart.clicked.connect(lambda: self._do(o.restart_numbering))
        pv.addWidget(self.restart)
        self._add("marker", page)
        self.setFixedWidth(PANEL_WIDTH + 32)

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
            if o.critique_state()["marker_text"] == target:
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
            btn.setChecked(t == tool)
        self.name.setText(CRITIQUE_NAMES[tool])
        self.header.set_icon(icons.build_icon(tool, size=theme.M.icon_small))
        self.stack.setCurrentWidget(self.pages[tool])
        for widget in self.pages.values():
            widget.setVisible(widget is self.pages[tool])

        def check(buttons, value):
            for k, b in buttons.items():
                b.setChecked(k == value)
        st = o.critique_state()
        check(self.callout_shape, st["callout_shape"])
        self.callout_zoom.setValue(round(st["callout_mag"] * 100), emit=False)
        self.callout_size.setEnabled(st["callout_view"] is not None)
        if st["callout_view"] is not None:
            self.callout_size.setValue(st["callout_view"], emit=False)
        self.callout_lines.set_indicator("check", bool(st["callout_lines"]))
        check(self.callout_style, st["line_style"])
        self.callout_outline.setValue(o.critique_outline_for("callout"), emit=False)
        check(self.spot_shape, st["spot_shape"])
        self.spot_dim.setValue(round(o.spot_dim * 100), emit=False)
        self.spot_edge.set_indicator("check", bool(st["spot_edge"]))
        self.spot_outline.setValue(o.critique_outline_for("spotlight"), emit=False)
        self.spot_outline.setEnabled(bool(st["spot_edge"]))
        check(self.spot_multi, o.spot_multi)
        check(self.marker_style, st["marker_style"])
        # A selected marker's own number; otherwise the next one's.
        self.marker_next.caption = "No." if st["marker_selected"] else "Next"
        self.marker_next.setValue(st["marker_number"], emit=False)
        self.marker_size.setValue(st["marker_size"], emit=False)
        check(self.marker_text, st["marker_text"])
        self.diagram.sync()
        self.stack.adjustSize()
        self.adjustSize()

    def show_below(self, widget):
        self.sync()
        place_popup(self, widget)
