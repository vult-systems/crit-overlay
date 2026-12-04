"""The critique panel, D's critique panels made one: every setting of the
current critique tool. The properties row picks the tool (its three tool
buttons: picking one opens this panel, the active one again opens or
closes it) and carries quick controls for the most used settings; the
toolbar's grouped critique tool opens it too. With a critique annotation
selected it shows and edits that one.

    [icon] Detail callout ··························· 001.4
    (illustration of what the tool will do, from its settings)
    the tool's settings, in D's order and rhythm

- Detail callout: Ellipse / Rect, Zoom, the view's Size (a callout that
  exists: selected or just made), Connector lines; the outline's line style
  and width.
- Spotlight: Ellipse / Rect, Dim, the edge outline, its line style and
  width, Single / Multiple.
- Numbered marker: Circle / Square, Dotted / Solid / Filled, Size, the
  outline's width, number color, Next, Restart.

The outline width is the frame's stroke only, apart from the annotation's
size (a callout's view, a marker's size); it is what is drawn, so a
dotted outline's dots are that wide. Every control calls the overlay's own
setters, the same ones as the properties row's quick controls, so both
show one state and edits to a selected or just-made annotation stay single
undo steps.
"""

import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QStackedWidget, QToolButton, QVBoxLayout, QWidget

from . import brush
from . import icons
from . import strokes
from . import theme
from .instrument import CritiqueDiagram
from .ui_widgets import HatchRule, MenuRow, PanelFrame, PanelHeader, ScrubField, percent_field, place_popup, px_field

CRITIQUE_NAMES = {"callout": "Detail callout", "spotlight": "Spotlight", "marker": "Numbered marker"}
SHORT_NAMES = {"callout": "Callout", "spotlight": "Spotlight", "marker": "Marker"}
CRITIQUE_LABELS = {
    "callout": "Detail callout: drag a region to magnify",
    "spotlight": "Spotlight: drag a region; the rest of the image dims",
    "marker": "Numbered marker: click to place the next number",
}
MARKER_LOOK_LABELS = {"dotted": "Dotted", "solid": "Solid", "filled": "Filled"}
PANEL_WIDTH = 236           # the body inside D's 16 px edge
CAPTION_WIDTH = 68          # every track's rail starts here
VALUE_WIDTH = 44            # and its readout ends here
OUTLINE_RANGE = (0.5, 48)   # outline widths, on-screen px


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


def _parse_px(text):
    try:
        return float(text.lower().replace("px", "").strip())
    except ValueError:
        return None


def _parse_zoom(text):
    t = text.lower().replace("x", "").strip()
    try:
        return int(round(float(t) * 100))
    except ValueError:
        return None


# The controls the panel and the properties row's quick controls share.

def outline_field(parent, tip, caption="Outline", width=PANEL_WIDTH):
    """An outline width (on-screen px, half-pixel steps)."""
    lo, hi = OUTLINE_RANGE
    return ScrubField(caption, lo, hi, lambda v: int(round(v * 10)), lambda pos: pos / 10.0,
                      lambda v: f"{v:g}px", _parse_px, lambda v, st: max(lo, round(v * 2 + st) / 2), tip, parent,
                      positions=int(hi * 10), width=width, track=True)


def zoom_field(parent, width=PANEL_WIDTH):
    """A callout's magnification, in hundredths."""
    return ScrubField("Zoom", 100, 1200, lambda val: int(round(val)), lambda pos: int(pos),
                      lambda val: f"{val / 100:.1f}x", _parse_zoom, lambda val, st: int(round(val)) + st * 25,
                      "Magnification: drag, scroll or click to type. Keeps the view's size", parent, width=width,
                      track=True)


NEXT_TRACK = 99     # the Next track covers 1..99: a critique's numbers
NEXT_LIMIT = 999    # higher numbers by typing (or the wheel)
NEXT_STEP_PX = 10   # a drag moves one number per 10 px (Shift: 30)


def next_field(parent, width=PANEL_WIDTH):
    """The number the next marker gets (a selected marker's own number).
    The dot track covers 1 to 99 and a drag steps one number at a time;
    click to type up to 999."""
    return ScrubField("Next", 1, NEXT_TRACK, lambda val: int(round(val)), lambda pos: int(pos),
                      lambda val: f"{int(val):02d}", lambda t: int(t) if t.strip().isdigit() else None,
                      lambda val, st: int(round(val)) + st,
                      "The number the next marker gets: drag or scroll for one at a time, click to type (up to 999)",
                      parent, width=width, track=True, limit=NEXT_LIMIT, step_px=NEXT_STEP_PX)


def dim_field(parent, width=PANEL_WIDTH):
    return percent_field("Dim", 10, 95, "How much the rest of the image dims (all spotlights)", parent,
                         width=width, track=True)


def marker_size_field(parent, width=PANEL_WIDTH):
    return px_field("Size", 12, 120, "Marker size on screen", parent, width=width, track=True)


class CritiquePopup(PanelFrame):
    def __init__(self, overlay):
        super().__init__()
        o = self._overlay = overlay
        self._hidden_at = 0.0
        theme.style(self, theme.toolbar_style, theme.field_style, theme.menu_style, _style)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(8)
        self.header = PanelHeader(self, CRITIQUE_NAMES["callout"], "critique",
                                  icons.build_icon("callout", size=theme.M.icon_small))
        self.name = self.header.title
        v.addWidget(self.header)
        v.addSpacing(4)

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
        self.callout_zoom = _track(zoom_field(page))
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
                                       lambda st: self._do(o._set_line_style, st, "callout"),
                                       "Outline and connector lines")
        pv.addLayout(_labelled(page, "LINE", row))
        self.callout_outline = _track(outline_field(page, "Outline width of the region, its view and the "
                                                    "connectors (not the view's size)"))
        self.callout_outline.valueChanged.connect(lambda val: self._do(o._set_outline, val, "callout"))
        pv.addWidget(self.callout_outline)
        self._add("callout", page)

        # -- spotlight ----------------------------------------------------------------------
        page, pv = _page(self)
        row, self.spot_shape = _seg(page, (("ellipse", "Ellipse"), ("rect", "Rect"), ("lasso", "Lasso")),
                                    lambda s: self._do(o._set_spot, shape=s))
        pv.addLayout(row)
        self.spot_dim = _track(dim_field(page))
        self.spot_dim.valueChanged.connect(lambda val: self._do(o._set_spot, dim=val / 100.0))
        pv.addWidget(self.spot_dim)
        self.spot_edge = _toggle(page, "Edge outline", "Outline the spotlight in the current color",
                                 lambda: self._do(o._set_spot, edge=not o.critique_state()["spot_edge"]))
        pv.addWidget(self.spot_edge)
        row, self.spot_style = _seg(page, [(st, strokes.LABELS[st]) for st in strokes.STYLES],
                                    lambda st: self._do(o._set_line_style, st, "spotlight"), "The edge outline's line")
        pv.addLayout(_labelled(page, "LINE", row))
        self.spot_outline = _track(outline_field(page, "Width of the spotlight's edge outline"))
        self.spot_outline.valueChanged.connect(lambda val: self._do(o._set_outline, val, "spotlight"))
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
        row, self.marker_look = _seg(page, [(k, MARKER_LOOK_LABELS[k]) for k in brush.MARKER_LOOKS],
                                     lambda k: self._do(o._set_marker_look, k),
                                     "Dotted or solid outline, or filled")
        pv.addLayout(row)
        self.marker_size = _track(marker_size_field(page))
        self.marker_size.valueChanged.connect(lambda val: self._do(o._set_marker_size, val))
        pv.addWidget(self.marker_size)
        self.marker_outline = _track(outline_field(page, "Width of an outlined marker's line (not its size)"))
        self.marker_outline.valueChanged.connect(lambda val: self._do(o._set_outline, val, "marker"))
        pv.addWidget(self.marker_outline)
        row, self.marker_text = _seg(page, (("auto", "Auto"), ("light", "Light"), ("dark", "Dark")),
                                     lambda m: self._do(o._set_marker_text, m),
                                     "Number color. Auto: contrasting on a filled marker, the marker's color "
                                     "on an outlined one")
        pv.addLayout(row)
        self.marker_next = _track(next_field(page))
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

    def _do(self, fn, *args, **kw):
        fn(*args, **kw)
        self.sync()

    def tool(self):
        return self.diagram.tool()

    def hideEvent(self, e):
        self._hidden_at = time.monotonic()
        super().hideEvent(e)

    def just_closed(self, within=0.35):
        """Closed a moment ago: a click on the toolbar outside the panel
        closes it (it loses activation) just before the click lands, so a
        toggle button reads this as open."""
        return time.monotonic() - self._hidden_at < within

    def sync(self):
        o = self._overlay
        tool = self.tool()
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
        self.callout_outline.setValue(o.outline_for("callout"), emit=False)
        check(self.spot_shape, st["spot_shape"])
        self.spot_dim.setValue(round(o.spot_dim * 100), emit=False)
        self.spot_edge.set_indicator("check", bool(st["spot_edge"]))
        check(self.spot_style, st["spot_line"])
        self.spot_outline.setValue(o.outline_for("spotlight"), emit=False)
        for b in self.spot_style.values():
            b.setEnabled(bool(st["spot_edge"]))
        self.spot_outline.setEnabled(bool(st["spot_edge"]))
        check(self.spot_multi, o.spot_multi)
        check(self.marker_look, st["marker_look"])
        check(self.marker_style, st["marker_style"])
        self.marker_outline.setValue(st["marker_outline"], emit=False)
        self.marker_outline.setEnabled(st["marker_look"] != "filled")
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
