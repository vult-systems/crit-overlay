"""Margin interaction studies (lab only): three ways the Canvas HUD's margin
control and its panel could work, built from the production widgets and
driving the sandbox overlay's real margin setters, so every study, the
live preview and the production HUD stay in step.

A  Split toggle: the production chip (on/off on the label, the panel on
   the caret) with a clearer panel.
B  Compact disclosure: one chip that shows the state and the width and
   opens the panel; on/off is a switch inside it.
C  Presets: Off / S / M / L / Custom right in the HUD; Custom opens the
   side editor.

All three share EdgeEditor: the four sides laid out around the image they
belong to, with the link in the middle.
"""

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from crit_overlay import constants as C
from crit_overlay import icons, theme
from crit_overlay.canvas_strip import ICON, _icon
from crit_overlay.color_popup import swatch_icon
from crit_overlay.ui_widgets import ChipButton, MenuRow, PanelHeader, percent_field, px_field

from .layout import card
from .sandbox import sample_image

PRESETS = (("S", 60), ("M", 120), ("L", 200))
FIELD = 104   # side field width: room for "Bottom 400px"


class MarginPreview(QWidget):
    """The capture and its margin, scaled, as the canvas would show them."""

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self.o = overlay
        self._img = sample_image(480, 300)
        self.setFixedSize(300, 220)

    def paintEvent(self, e):
        o, P = self.o, theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        m = o.margins if o.margin_enabled else [0, 0, 0, 0]
        iw, ih = 480, 300
        ow, oh = iw + m[1] + m[3], ih + m[0] + m[2]
        s = min((self.width() - 20) / ow, (self.height() - 20) / oh)
        x0 = (self.width() - ow * s) / 2
        y0 = (self.height() - oh * s) / 2
        outer = QRectF(x0, y0, ow * s, oh * s)
        image = QRectF(x0 + m[3] * s, y0 + m[0] * s, iw * s, ih * s)
        if o.margin_enabled:
            fill = QColor(o.margin_color)
            fill.setAlphaF(o.margin_opacity)
            p.fillRect(outer, fill)
            p.setPen(QPen(QColor(P.border_strong), 1, Qt.PenStyle.DashLine))
            p.drawRect(outer)
        p.drawImage(image, self._img)
        p.setPen(QColor(P.ink_muted))
        f = p.font()
        f.setPixelSize(10)
        p.setFont(f)
        state = (f"linked {o.margin_width}px" if o.margin_linked else
                 "sides " + " / ".join(str(v) for v in o.margin_sides)) if o.margin_enabled else "margin off"
        p.drawText(QRectF(0, self.height() - 14, self.width(), 14), Qt.AlignmentFlag.AlignCenter, state)
        p.end()


class EdgeEditor(QWidget):
    """The four sides around a small image, the link in the middle. Linked:
    any side sets all four (they show the same width). Unlinked: each side
    on its own."""

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self.o = overlay
        g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(4)
        self.fields = {}
        spots = {"top": (0, 1), "left": (1, 0), "right": (1, 2), "bottom": (2, 1)}
        for side, (r, c) in spots.items():
            f = px_field(side.capitalize(), C.MARGIN_SIDE_MIN, C.MARGIN_MAX_SIZE,
                         f"{side.capitalize()} margin: drag, scroll or click", self, width=FIELD)
            f.valueChanged.connect(lambda v, s=side: self._set(s, v))
            g.addWidget(f, r, c, Qt.AlignmentFlag.AlignCenter)
            self.fields[side] = f
        self.link = QToolButton(self)
        self.link.setObjectName("HudChip")
        self.link.setProperty("onstyle", "inset")
        self.link.setCheckable(True)
        self.link.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.link.setIconSize(QSize(18, 18))
        self.link.setFixedSize(FIELD, 40)
        self.link.clicked.connect(lambda on: self.o.set_margin_linked(on))
        g.addWidget(self.link, 1, 1, Qt.AlignmentFlag.AlignCenter)
        self.setFixedWidth(3 * FIELD + 2 * 4)   # a compact block, not stretched across the panel

    def _set(self, side, value):
        if self.o.margin_linked:
            self.o.set_margin_size(value)
        else:
            self.o.set_margin_side(side, value)

    def refresh(self):
        o = self.o
        for side, value in zip(C.MARGIN_SIDES, o.margins):
            self.fields[side].setValue(value, emit=False)
        self.link.setChecked(o.margin_linked)
        if getattr(self, "_shown_linked", None) != o.margin_linked:   # only when it changes, not every refresh
            self._shown_linked = o.margin_linked
            self.link.setIcon(icons.build_icon("link" if o.margin_linked else "unlink", size=18, weight="bold",
                                               active_color="ink"))
            self.link.setToolTip("Linked: every side the same (click to set each side)" if o.margin_linked else
                                 "Each side on its own (click to link them)")


def _seg(parent, labels, on_pick):
    w = QWidget(parent)
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(2)
    buttons = {}
    for value, label in labels:
        b = QToolButton(w)
        b.setObjectName("Seg")
        b.setText(label)
        b.setCheckable(True)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(lambda checked=False, v=value: on_pick(v))
        h.addWidget(b)
        buttons[value] = b
    h.addStretch(1)
    w.buttons = buttons
    return w


def _appearance_rows(parent, v, o):
    """Color and opacity, as in the production panel."""
    r = QHBoxLayout()
    r.setSpacing(6)
    color = ChipButton(parent, "", None, 16, object_name="HudChip")
    color.setFixedWidth(52)
    color.setToolTip("Margin color")
    color.clicked.connect(lambda: o._show_margin_color_popup(color))
    r.addWidget(color)
    opacity = percent_field("Opacity", 10, 100, "Margin opacity on screen (saved solid)", parent, track=True,
                            width=180)
    opacity.flat = True
    opacity.valueChanged.connect(lambda val: o.set_margin_opacity(val / 100.0))
    r.addWidget(opacity)
    r.addStretch(1)
    v.addLayout(r)
    return color, opacity


class _Study:
    """One study: the HUD control and its panel (shown open for review)."""

    def __init__(self, page, title, verdict):
        self.o = page.o
        self.frame, v = card(page, title)
        note = QLabel(verdict, self.frame)
        note.setObjectName("LabBlurb")
        note.setWordWrap(True)
        note.setMaximumWidth(560)
        v.addWidget(note)
        self.hud = QHBoxLayout()
        self.hud.setSpacing(6)
        cap = QLabel("IN THE HUD", self.frame)
        cap.setObjectName("MenuHeading")
        v.addWidget(cap)
        v.addLayout(self.hud)
        cap = QLabel("ITS PANEL (OPEN)", self.frame)
        cap.setObjectName("MenuHeading")
        v.addWidget(cap)
        self.panel = QWidget(self.frame)
        self.pv = QVBoxLayout(self.panel)
        self.pv.setContentsMargins(0, 0, 0, 0)
        self.pv.setSpacing(6)
        self.pv.addWidget(PanelHeader(self.panel, "Margin", "margin", icons.build_icon("margin_band", size=16)))
        v.addWidget(self.panel)
        self.frame.setMaximumWidth(600)

    def finish(self, o):
        self.edges = EdgeEditor(self.panel, o)
        self.pv.addWidget(self.edges)
        self.color, self.opacity = _appearance_rows(self.panel, self.pv, o)
        reset = MenuRow(self.panel, None, "Reset margin")
        reset.clicked.connect(o.reset_margin)
        self.pv.addWidget(reset)

    def refresh(self):
        o = self.o
        self.edges.refresh()
        self.color.setIcon(swatch_icon(o.margin_color, 16))
        self.opacity.setValue(int(round(o.margin_opacity * 100)), emit=False)


class SplitStudy(_Study):
    def __init__(self, page):
        super().__init__(page, "A  Split toggle",
                         "The production pattern, with the active tile so On is obvious. Label toggles, caret "
                         "configures: one click to switch, one to open the panel. Fast once learned, but the two "
                         "targets share one chip, so a pen tap near the caret can toggle by accident, and the "
                         "caret alone doesn't say it opens widths. Widest HUD footprint (chip, color, opacity).")
        o = self.o
        self.chip = ChipButton(self.frame, "MARGIN", _icon("margin_band"), ICON, split=True, object_name="HudChip",
                               on_style="tile")
        self.chip.setCheckable(True)
        self.chip.toggled.connect(o.set_margin_enabled)
        self.hud.addWidget(self.chip)
        self.hud_color = ChipButton(self.frame, "", None, 16, object_name="HudChip")
        self.hud_color.setFixedWidth(52)
        self.hud.addWidget(self.hud_color)
        self.hud.addStretch(1)
        self.finish(o)

    def refresh(self):
        super().refresh()
        self.chip.blockSignals(True)
        self.chip.setChecked(self.o.margin_enabled)
        self.chip.blockSignals(False)
        self.hud_color.setIcon(swatch_icon(self.o.margin_color, 16))


class DisclosureStudy(_Study):
    def __init__(self, page):
        super().__init__(page, "B  Compact disclosure",
                         "One chip that always says the state and width (MARGIN · 120) and opens the panel; On/Off "
                         "is the first row inside. One target, so no accidental toggles and the chip is a single "
                         "pen tap. Switching on costs a second tap, but configuring and switching happen in one "
                         "place, and the HUD keeps only the chip (color and opacity move into the panel).")
        o = self.o
        self.chip = ChipButton(self.frame, "MARGIN", _icon("margin_band"), ICON, object_name="HudChip",
                               on_style="tile")
        self.chip.setCheckable(True)
        self.chip.clicked.connect(lambda: self.refresh())   # opens the panel (shown open here)
        self.hud.addWidget(self.chip)
        self.hud.addStretch(1)
        self.switch = _seg(self.panel, (("off", "Off"), ("on", "On")),
                           lambda v: o.set_margin_enabled(v == "on"))
        self.pv.addWidget(self.switch)
        self.finish(o)

    def refresh(self):
        super().refresh()
        o = self.o
        self.chip.setChecked(o.margin_enabled)
        width = f"{o.margin_width}" if o.margin_linked else "SIDES"
        self.chip.setText(ChipButton._display(f"MARGIN · {width}" if o.margin_enabled else "MARGIN · OFF"))
        for v, b in self.switch.buttons.items():
            b.setChecked((v == "on") == o.margin_enabled)


class PresetStudy(_Study):
    def __init__(self, page):
        super().__init__(page, "C  Presets in the HUD",
                         "Off and three sizes right in the HUD: one tap turns the margin on at a useful width, "
                         "and Off keeps the widths for next time. Custom opens the side editor for anything else. "
                         "Most discoverable and the fewest taps for the common case; the presets take more HUD "
                         "width than a chip, and S/M/L need good default sizes.")
        o = self.o
        labels = [("off", "Off")] + [(v, f"{n} {v}") for n, v in PRESETS] + [("custom", "Custom")]
        self.presets = _seg(self.frame, labels, self._pick)
        self.hud.addWidget(self.presets)
        self.finish(o)

    def _pick(self, value):
        o = self.o
        if value == "off":
            o.set_margin_enabled(False)
        elif value == "custom":
            o.set_margin_enabled(True)
        else:
            if not o.margin_linked:
                o.set_margin_linked(True)
            o.set_margin_size(value)
        self.refresh()

    def current(self):
        o = self.o
        if not o.margin_enabled:
            return "off"
        if o.margin_linked and o.margin_width in dict((v, n) for n, v in PRESETS):
            return o.margin_width
        return "custom"

    def refresh(self):
        super().refresh()
        cur = self.current()
        for v, b in self.presets.buttons.items():
            b.setChecked(v == cur)
        self.panel.setEnabled(cur != "off")


STUDIES = (SplitStudy, DisclosureStudy, PresetStudy)
