"""The Canvas HUD's image analysis panel: one view mode at a time
(original, grayscale, value groups, saturation), squint blur, exposure and
contrast, mirroring, a hold-to-compare button, Reset and whether the
analysis view goes into exports. A frameless panel like the toolbar's
menus (ui_widgets.popup_frame)."""

from PySide6.QtWidgets import QGridLayout, QLabel, QVBoxLayout

from . import analysis
from . import constants as C
from . import icons
from .ui_widgets import MenuRow, ScrubField, place_popup, popup_frame


def _int_field(caption, lo, hi, fmt, step, tooltip, parent, width=112):
    def parse(text):
        try:
            return int(round(float("".join(ch for ch in text if ch in "+-.0123456789") or "x")))
        except ValueError:
            return None
    return ScrubField(caption, lo, hi, lambda v: int(round(v)), lambda p: int(p), fmt, parse,
                      lambda v, s: int(round(v)) + s * step, tooltip, parent, width=width)


class AnalysisPanel:
    def __init__(self, overlay):
        o = self._overlay = overlay
        pop = self.popup = popup_frame()
        pop.setStyleSheet(C.TOOLBAR_STYLE + C.FIELD_STYLE + C.MENU_STYLE)
        v = QVBoxLayout(pop)
        v.setContentsMargins(8, 8, 8, 8)
        v.setSpacing(2)

        def heading(text):
            cap = QLabel(text, pop)
            cap.setObjectName("MenuHeading")
            v.addWidget(cap)

        heading("IMAGE ANALYSIS")
        self.mode_rows = {}
        for mode in analysis.MODES:
            row = MenuRow(pop, None, analysis.MODE_LABELS[mode])
            row.setCheckable(True)
            row.clicked.connect(lambda checked=False, m=mode: o.set_analysis(mode=m))
            v.addWidget(row)
            self.mode_rows[mode] = row
        self.mode_rows["values"].setToolTip("Flat value bands, for a notan or value study")
        self.mode_rows["saturation"].setToolTip("Brighter where colors are more saturated")

        grid = QGridLayout()
        grid.setSpacing(4)
        grid.setContentsMargins(0, 4, 0, 4)
        self.steps = _int_field("Steps", 2, 10, lambda v: f"{int(v)}", 1, "Value groups: how many bands", pop)
        self.steps.valueChanged.connect(lambda val: o.set_analysis(steps=int(val)))
        self.blur = _int_field("Squint", 0, 60, lambda v: f"{int(v)}px", 2, "Blur, as if squinting", pop)
        self.blur.valueChanged.connect(lambda val: o.set_analysis(blur=float(val)))
        self.exposure = _int_field("Exposure", -200, 200, lambda v: f"{v / 100:+.1f}", 10,
                                   "Exposure in stops", pop)
        self.exposure.valueChanged.connect(lambda val: o.set_analysis(exposure=val / 100.0))
        self.contrast = _int_field("Contrast", -100, 100, lambda v: f"{int(v):+d}", 5, "Contrast", pop)
        self.contrast.valueChanged.connect(lambda val: o.set_analysis(contrast=float(val)))
        for i, f in enumerate((self.steps, self.blur, self.exposure, self.contrast)):
            f.flat = True
            grid.addWidget(f, i // 2, i % 2)
        v.addLayout(grid)

        heading("VIEW")
        self.mirror_h = MenuRow(pop, icons.build_icon("mirror_h"), "Mirror horizontally", "Shift+H")
        self.mirror_v = MenuRow(pop, icons.build_icon("mirror_v"), "Mirror vertically")
        for row, name in ((self.mirror_h, "flip_h"), (self.mirror_v, "flip_v")):
            row.setCheckable(True)
            row.setToolTip("Flips the whole view: image, margin and annotations")
            row.clicked.connect(lambda checked=False, n=name: o.set_analysis(**{n: not getattr(o.analysis, n)}))
            v.addWidget(row)
        self.compare = MenuRow(pop, icons.build_icon("compare"), "Hold to see the original", "O")
        self.compare.setToolTip("Press and hold: the original image while held")
        self.compare.pressed.connect(lambda: o.set_compare_original(True))
        self.compare.released.connect(lambda: o.set_compare_original(False))
        v.addWidget(self.compare)
        self.export_row = MenuRow(pop, None, "Include in export")
        self.export_row.setCheckable(True)
        self.export_row.setToolTip("Save the analysis view (and mirroring) with F9 instead of the original")
        self.export_row.clicked.connect(lambda checked: o.set_analysis(include_in_export=checked))
        v.addWidget(self.export_row)
        self.reset_row = MenuRow(pop, None, "Reset")
        self.reset_row.clicked.connect(o.reset_analysis)
        v.addWidget(self.reset_row)
        pop.setFixedWidth(250)

    def sync(self):
        a = self._overlay.analysis
        for mode, row in self.mode_rows.items():
            row.setChecked(mode == a.mode)
        for f, value in ((self.steps, a.steps), (self.blur, a.blur), (self.exposure, round(a.exposure * 100)),
                         (self.contrast, a.contrast)):
            f.setValue(value, emit=False)
        self.steps.setEnabled(a.mode == "values")
        self.mirror_h.setChecked(a.flip_h)
        self.mirror_v.setChecked(a.flip_v)
        self.export_row.setChecked(a.include_in_export)
        self.reset_row.setEnabled(a.is_active())

    def show_at(self, anchor):
        self.sync()
        place_popup(self.popup, anchor)
