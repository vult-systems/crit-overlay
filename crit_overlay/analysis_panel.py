"""The Canvas HUD's image analysis panel.

One view mode at a time, picked from D's designed previews of each mode
(original, grayscale, value groups; the value bands follow the group
count), with the group count under them while Value groups is on.
Adjustments (squint, exposure, contrast) apply in every mode and have their
own section and reset. Mirroring flips the whole view; its check boxes say
whether it is on. Hold to see the original, Include in export, and Reset
everything. A frameless panel like the toolbar's menus
(ui_widgets.popup_frame)."""

from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import analysis
from . import theme
from . import icons
from .instrument import ModeThumb
from .ui_widgets import MenuRow, PanelHeader, ScrubField, place_popup, popup_frame

PANEL_WIDTH = 250
TRACK_WIDTH = PANEL_WIDTH - 20   # a slider row across the panel
SUB_WIDTH = TRACK_WIDTH - 26     # indented under its option
CAPTION_WIDTH = 62               # rails line up from here
VALUE_WIDTH = 36                 # to here


def _int_field(caption, lo, hi, fmt, step, tooltip, parent, width=TRACK_WIDTH, track=True):
    """An integer setting as a slider track (caption, rail, readout), the
    same control as the toolbar's and Canvas HUD's sliders."""
    def parse(text):
        try:
            return int(round(float("".join(ch for ch in text if ch in "+-.0123456789") or "x")))
        except ValueError:
            return None
    f = ScrubField(caption, lo, hi, lambda v: int(round(v)), lambda p: int(p), fmt, parse,
                   lambda v, s: int(round(v)) + s * step, tooltip, parent, width=width, track=track)
    f.flat = True
    f.caption_width, f.value_width = CAPTION_WIDTH, VALUE_WIDTH
    return f


def _heading(pop, v, text):
    cap = QLabel(text, pop)
    cap.setObjectName("MenuHeading")
    v.addWidget(cap)


def _row(pop, v, *widgets, indent=0):
    w = QWidget(pop)
    h = QHBoxLayout(w)
    h.setContentsMargins(indent, 0, 0, 2)
    h.setSpacing(4)
    for x in widgets:
        h.addWidget(x)
    h.addStretch(1)
    v.addWidget(w)
    return w


class AnalysisPanel:
    def __init__(self, overlay):
        o = self._overlay = overlay
        pop = self.popup = popup_frame()
        theme.style(pop, theme.toolbar_style, theme.field_style, theme.menu_style)
        v = QVBoxLayout(pop)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(1)

        v.addWidget(PanelHeader(pop, "View mode", "analysis", icons.build_icon("analysis", size=16)))
        v.addSpacing(4)
        _heading(pop, v, "MODE")
        self.mode_rows = {}
        self.steps = _int_field("Groups", 2, 10, lambda val: f"{int(val)}", 1, "How many value bands", pop,
                                width=SUB_WIDTH)
        self.steps.valueChanged.connect(lambda val: o.set_analysis(steps=int(val)))
        # Each mode as D's designed preview (instrument.ModeThumb); the
        # canvas itself shows the real effect.
        thumbs = QHBoxLayout()
        thumbs.setSpacing(6)
        for mode in analysis.MODES:
            thumb = ModeThumb(pop, o, mode, analysis.MODE_LABELS[mode], lambda m=mode: o.set_analysis(mode=m))
            thumbs.addWidget(thumb)
            self.mode_rows[mode] = thumb
        thumbs.addStretch(1)
        v.addLayout(thumbs)
        v.addSpacing(4)
        self.mode_rows["original"].setToolTip("The capture as it is")
        self.mode_rows["grayscale"].setToolTip("Grayscale (Shift+G): values without hue")
        self.mode_rows["values"].setToolTip("Flat value bands, for a notan or value study")
        self.steps_sub = _row(pop, v, self.steps, indent=4)

        _heading(pop, v, "ADJUSTMENTS · ALL MODES")
        self.blur = _int_field("Squint", 0, 60, lambda val: f"{int(val)}px", 2, "Blur, as if squinting", pop)
        self.blur.valueChanged.connect(lambda val: o.set_analysis(blur=float(val)))
        self.exposure = _int_field("Exposure", -200, 200, lambda val: f"{val / 100:+.1f}", 10,
                                   "Exposure in stops", pop)
        self.exposure.valueChanged.connect(lambda val: o.set_analysis(exposure=val / 100.0))
        self.contrast = _int_field("Contrast", -100, 100, lambda val: f"{int(val):+d}", 5, "Contrast", pop)
        self.contrast.valueChanged.connect(lambda val: o.set_analysis(contrast=float(val)))
        for f in (self.blur, self.exposure, self.contrast):
            _row(pop, v, f, indent=4)
        self.reset_adjust_row = MenuRow(pop, None, "Reset adjustments")
        self.reset_adjust_row.setToolTip("Squint, exposure and contrast back to none; the view mode stays")
        self.reset_adjust_row.clicked.connect(lambda: o.set_analysis(blur=0.0, exposure=0.0, contrast=0.0))
        v.addWidget(self.reset_adjust_row)

        _heading(pop, v, "MIRROR · WHOLE VIEW")
        self.mirror_h = MenuRow(pop, None, "Mirror horizontally", "Shift+H")
        self.mirror_v = MenuRow(pop, None, "Mirror vertically")
        for row, name in ((self.mirror_h, "flip_h"), (self.mirror_v, "flip_v")):
            row.setToolTip("Flips the image, margin and annotations together")
            row.clicked.connect(lambda checked=False, n=name: o.set_analysis(**{n: not getattr(o.analysis, n)}))
            v.addWidget(row)

        _heading(pop, v, "COMPARE AND EXPORT")
        self.compare = MenuRow(pop, icons.build_icon("compare"), "Hold to see the original", "O")
        self.compare.setToolTip("Press and hold: the original image while held")
        self.compare.pressed.connect(lambda: o.set_compare_original(True))
        self.compare.released.connect(lambda: o.set_compare_original(False))
        v.addWidget(self.compare)
        self.export_row = MenuRow(pop, None, "Include in export")
        self.export_row.setToolTip("Save the analysis view (and mirroring) with F9 instead of the original")
        self.export_row.clicked.connect(lambda: o.set_analysis(include_in_export=not o.analysis.include_in_export))
        v.addWidget(self.export_row)
        self.reset_row = MenuRow(pop, None, "Reset everything")
        self.reset_row.setToolTip("Original view, no adjustments, not mirrored")
        self.reset_row.clicked.connect(o.reset_analysis)
        v.addWidget(self.reset_row)
        pop.setFixedWidth(PANEL_WIDTH)

    def sync(self):
        a = self._overlay.analysis
        for mode, row in self.mode_rows.items():
            row.setChecked(mode == a.mode)
            row.update()   # the value groups thumbnail follows the group count
        self.steps_sub.setVisible(a.mode == "values")
        for f, value in ((self.steps, a.steps), (self.blur, a.blur), (self.exposure, round(a.exposure * 100)),
                         (self.contrast, a.contrast)):
            f.setValue(value, emit=False)
        self.reset_adjust_row.setEnabled(bool(a.blur or a.exposure or a.contrast))
        self.mirror_h.set_indicator("check", a.flip_h)
        self.mirror_v.set_indicator("check", a.flip_v)
        self.export_row.set_indicator("check", a.include_in_export)
        self.reset_row.setEnabled(a.is_active())
        self.popup.adjustSize()

    def show_at(self, anchor):
        self.sync()
        place_popup(self.popup, anchor)
