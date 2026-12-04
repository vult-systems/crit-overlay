"""The lab's pages. Each is a Page subclass registered in PAGES; it builds
its content once (build) and may refresh or borrow live widgets each time
it is shown (shown). To add one, subclass Page and append it to PAGES."""

from dataclasses import fields

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QToolButton, QVBoxLayout,
                               QWidget)

from crit_overlay import constants as C
from crit_overlay import crit_kinds
from crit_overlay import guides as guides_mod
from crit_overlay import icons, theme
from crit_overlay.analysis_panel import AnalysisPanel
from crit_overlay.brush_popup import BrushPopup, EraserPopup
from crit_overlay.canvas_strip import CanvasStrip
from crit_overlay.color_popup import ColorPopup, swatch_icon
from crit_overlay.critique_popup import CritiquePopup
from crit_overlay.fill_popup import FillPopup
from crit_overlay.text_popup import TypographyPopup
from crit_overlay.guides_panel import GuidesPanel
from crit_overlay.library_panel import LibraryPanel
from crit_overlay.shape_popup import ShapePopup
from crit_overlay.ui_widgets import (ChipButton, Collapsible, HatchRule, HexValidator, IntField,
                                     MenuRow, PanelHeader, ToolbarGrip, percent_field, px_field, seg_row,
                                     size_field)

from .layout import FlowLayout, Plate, card, row, specimen
from .sandbox import KIT_MODES, MODES, embed, fresh, sample_image


class Page(QWidget):
    title = ""
    group = ""
    blurb = ""

    def __init__(self, sandbox):
        super().__init__()
        self.sandbox = sandbox
        self.o = sandbox.overlay
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 22, 28, 28)
        v.setSpacing(18)
        head = QLabel(self.title, self)
        head.setObjectName("LabPageTitle")
        v.addWidget(head)
        if self.blurb:
            b = QLabel(self.blurb, self)
            b.setObjectName("LabBlurb")
            b.setWordWrap(True)
            v.addWidget(b)
        self.body = v
        self.build()
        v.addStretch(1)

    def build(self):
        pass

    def shown(self):
        pass

    def refresh(self):
        """Bring this page's controls in step with the sandbox. Called on
        show and a few times a second while the page is open, so it only
        reads state and updates controls that changed."""
        for seg in self.findChildren(Seg):
            seg.refresh()

    def flow(self, spacing=16):
        host = QWidget(self)
        f = FlowLayout(host, spacing)
        self.body.addWidget(host)
        return host, f


def tool_button(icon_name, checked=False, enabled=True, checkable=True):
    b = QToolButton()
    b.setIcon(icons.build_icon(icon_name, active_color="active_ink"))
    b.setIconSize(QSize(C.ICON_SIZE, C.ICON_SIZE))
    b.setFixedSize(theme.M.tool_button, theme.M.tool_button)
    b.setCheckable(checkable)
    b.setChecked(checked)
    b.setEnabled(enabled)
    b.setAutoRaise(True)
    return b


class Seg(QWidget):
    """A row of the app's segmented buttons (#Seg). With `state`, a getter
    for the value it shows, refresh() keeps it in step with the sandbox
    however that changed (this control, the real widgets, another page)."""

    def __init__(self, parent, labels, on_pick, current=None, state=None):
        super().__init__(parent)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        self._group = QButtonGroup(self)
        self._buttons = {}
        self._state = state
        for value, label in labels:
            b = QToolButton(self)
            b.setObjectName("Seg")
            b.setText(label)
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda checked=False, v=value: on_pick(v))
            self._group.addButton(b)
            self._buttons[value] = b
            h.addWidget(b)
        h.addStretch(1)
        self.set(state() if state else current)

    def set(self, value):
        """Check `value`'s button; none for a value it has no button for."""
        self._group.setExclusive(False)
        for v, b in self._buttons.items():
            if b.isChecked() != (v == value):
                b.setChecked(v == value)
        self._group.setExclusive(True)

    def refresh(self):
        if self._state is not None:
            self.set(self._state())


def seg_group(parent, labels, on_pick, current=None, state=None):
    return Seg(parent, labels, on_pick, current, state)


# -- foundations ------------------------------------------------------------------------

def paint_tokens(p, r, pal):
    """Every color role of `pal` as a chip with its name and HEX."""
    roles = [f.name for f in fields(pal) if isinstance(getattr(pal, f.name), str)
             and getattr(pal, f.name).startswith("#")]
    title = QFont(theme.FONT_FAMILY)
    title.setPixelSize(12)
    title.setWeight(QFont.Weight.DemiBold)
    small = QFont(theme.FONT_FAMILY)
    small.setPixelSize(10)
    p.setFont(title)
    p.setPen(QColor(pal.ink))
    p.drawText(QPointF(r.left() + 14, r.top() + 22), f"{pal.name} palette")
    for i, role in enumerate(roles):
        x = r.left() + 14 + (i % 6) * 112
        y = r.top() + 38 + (i // 6) * 78
        chip = QRectF(x, y, 96, 36)
        p.setPen(QPen(QColor(pal.border), 1))
        p.setBrush(QColor(getattr(pal, role)))
        p.drawRoundedRect(chip, 4, 4)
        p.setFont(small)
        p.setPen(QColor(pal.ink))
        p.drawText(QPointF(x, y + 50), role)
        p.setPen(QColor(pal.ink_muted))
        p.drawText(QPointF(x, y + 64), getattr(pal, role).upper())
    p.setPen(QColor(pal.ink_muted))
    p.drawText(QPointF(r.left() + 14, r.bottom() - 12),
               f"hover_a {pal.hover_a}   pressed_a {pal.pressed_a}   shadow_scale {pal.shadow_scale}")


class TokensPage(Page):
    title, group = "Color tokens", "Foundations"
    blurb = ("Every color role in theme.Palette, for the light and dark variants of the palette in use: the "
             "approved theme, or the palette study and overrides chosen on Palette studies.")

    def build(self):
        host, f = self.flow(16)
        for variant in ("light", "dark"):
            f.addWidget(Plate(host, paint_tokens, variant, 690, 380))


class TypePage(Page):
    title, group = "Typography and metrics", "Foundations"
    blurb = "Inter at the sizes in theme.Type, shown through the style sheet roles that use them."

    def build(self):
        frame, v = card(self, "Type roles")
        for name, text in (("BrandTitle", "CritOverlay"), ("BrandDescriptor", C.APP_DESCRIPTOR),
                           ("BrandMeta", "v2.0.0   CO/001"), ("HudHeading", "Canvas /  Controls"),
                           ("HudMeta", "CO / 002"), ("SliderCaption", "OPACITY"), ("MenuHeading", "PRESSURE RESPONSE"),
                           ("SliderValue", "100%"), ("Hint", "Drag to capture an area")):
            lab = QLabel(text, frame)
            lab.setObjectName(name)
            v.addWidget(row(lab, QLabel(f"#{name}"), spacing=24))
        self.body.addWidget(frame)

        frame, v = card(self, "Scale (theme.T)")
        for f in fields(theme.T):
            px = getattr(theme.T, f.name)
            lab = QLabel("The quick brown fox, 0123456789", frame)
            lab.setStyleSheet(f'font-family: "Inter"; font-size: {px}px;')
            v.addWidget(row(lab, QLabel(f"{f.name}  {px}px"), spacing=24))
        self.body.addWidget(frame)

        frame, v = card(self, "Metrics (theme.M)")
        grid = QGridLayout()
        grid.setHorizontalSpacing(20)
        for i, f in enumerate(fields(theme.M)):
            value = getattr(theme.M, f.name)
            grid.addWidget(QLabel(f.name, frame), i // 3, (i % 3) * 2)
            val = QLabel(str(value), frame)
            val.setObjectName("SliderValue")
            grid.addWidget(val, i // 3, (i % 3) * 2 + 1)
        v.addLayout(grid)
        self.body.addWidget(frame)


class IconsPage(Page):
    title, group = "Icons and branding", "Foundations"
    blurb = ("CritOverlay's own 11 x 11 glyph family (glyphs.py) as real tool buttons, at the toolbar size and "
             "enlarged; the halftone logo, mark, drag tab and dot rule; and the Phosphor icons kept where no glyph "
             "exists (menus and secondary controls).")

    def build(self):
        from crit_overlay import glyphs
        frame, v = card(self, "Glyph family (production)")
        host = QWidget(frame)
        f = FlowLayout(host, 6)
        for name in sorted(glyphs.GLYPHS):
            b = QToolButton(host)
            b.setIcon(icons.build_icon(name, active_color="active_ink"))
            b.setIconSize(QSize(C.ICON_SIZE, C.ICON_SIZE))
            b.setFixedSize(theme.M.tool_button, theme.M.tool_button)
            b.setCheckable(True)
            b.setAutoRaise(True)
            b.setToolTip(name)
            f.addWidget(specimen(host, name, b))
        v.addWidget(host)
        big = QWidget(frame)
        f = FlowLayout(big, 14)
        for name in ("select", "brush", "eraser", "shapes", "text", "callout", "spotlight", "marker", "more"):
            lab = QLabel(big)
            icon = icons.build_icon(name, size=44)
            theme.bind(lab, lambda w, i=icon: w.setPixmap(i.pixmap(QSize(44, 44), 2.0)))
            lab.setFixedSize(44, 44)
            f.addWidget(specimen(big, f"{name} 44", lab))
        v.addWidget(big)
        self.body.addWidget(frame)

        frame, v = card(self, "Branding")
        logo = QLabel(frame)
        theme.bind(logo, lambda w: w.setPixmap(theme.logo_pixmap(36, 3.0)))
        logo.setFixedSize(*theme.logo_size(36))
        mark = QLabel(frame)
        theme.bind(mark, lambda w: w.setPixmap(theme.logo_pixmap(15, 3.0, mark=True)))
        mark.setFixedSize(*theme.logo_size(15, mark=True))
        big = QLabel(frame)
        theme.bind(big, lambda w: w.setPixmap(theme.logo_pixmap(96, 3.0)))
        big.setFixedSize(*theme.logo_size(96))
        grip = ToolbarGrip(frame, lambda *a: None, lambda: None, lambda: None)
        hatch = HatchRule(frame)
        hatch.setFixedWidth(240)
        v.addWidget(row(specimen(frame, "logo 96", big), specimen(frame, "logo 36 (toolbar)", logo),
                        specimen(frame, "mark 15 (HUD)", mark), specimen(frame, "drag tab", grip),
                        specimen(frame, "dot rule", hatch), spacing=28))
        self.body.addWidget(frame)

        for weight in icons.WEIGHTS:
            frame, v = card(self, f"Phosphor, {weight} (where no glyph exists)")
            host = QWidget(frame)
            f = FlowLayout(host, 10)
            for name in sorted(icons.PHOSPHOR):
                if icons._phosphor_file(name, weight) is None or glyphs.rows(name) is not None:
                    continue
                lab = QLabel(host)
                icon = icons.build_icon(name, size=22, weight=weight)
                theme.bind(lab, lambda w, i=icon: w.setPixmap(i.pixmap(QSize(22, 22), 3.0)))
                lab.setFixedSize(22, 22)
                f.addWidget(specimen(host, name, lab))
            v.addWidget(host)
            self.body.addWidget(frame)


# -- components ----------------------------------------------------------------------------

class HeadersPage(Page):
    title, group = "Panel headers", "Components"
    blurb = ("PanelHeader at its three levels. Full for major surfaces, compact for substantial panels, "
             "minimal for small pickers. IDs come from theme.PANEL_IDS.")

    def build(self):
        host, f = self.flow(20)
        samples = (("full", "Preferences", "prefs", "settings", "Pen, cursor and startup", 276),
                   ("compact", "Composition guides", "guides", "guides", "", 250),
                   ("compact", "Brushes", "brush", "preset", "", 320),
                   ("minimal", "Shapes", "shapes", None, "", 180),
                   ("minimal", "Backdrop", "backdrop", None, "", 150))
        for level, title, key, icon, desc, width in samples:
            frame, v = card(host, spacing=6)
            frame.setFixedWidth(width + 12)
            header = PanelHeader(frame, title, key, icons.build_icon(icon, size=16) if icon else None, desc, level)
            v.addWidget(header)
            filler = MenuRow(frame, None, "Sample row", "Ctrl+K")
            v.addWidget(filler)
            f.addWidget(specimen(host, f"{level}  ·  {key}", frame))

        frame, v = card(self, "Identifiers")
        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        for i, (key, value) in enumerate(theme.PANEL_IDS.items()):
            grid.addWidget(QLabel(key, frame), i % 6, (i // 6) * 2)
            meta = QLabel(f"CO / {value}", frame)
            meta.setObjectName("HudMeta")
            grid.addWidget(meta, i % 6, (i // 6) * 2 + 1)
        v.addLayout(grid)
        self.body.addWidget(frame)


class ControlsPage(Page):
    title, group = "Buttons, toggles and fields", "Components"
    blurb = "The shared controls in their states. All are live: click, scrub, scroll and open their popups."

    def build(self):
        frame, v = card(self, "Tool buttons")
        v.addWidget(row(specimen(frame, "normal", tool_button("brush")),
                        specimen(frame, "active", tool_button("brush", checked=True)),
                        specimen(frame, "disabled", tool_button("undo", enabled=False, checkable=False)),
                        specimen(frame, "active, disabled", tool_button("region", checked=True, enabled=False)),
                        spacing=24))
        self.body.addWidget(frame)

        frame, v = card(self, "Segmented (seg_row, seg_button)")
        segs, buttons = seg_row(frame, (("soft", "Soft"), ("normal", "Normal"), ("firm", "Firm")), lambda k: None)
        buttons["normal"].setChecked(True)
        host = QWidget(frame)
        host.setLayout(segs)
        host.setFixedWidth(300)
        v.addWidget(host)
        self.body.addWidget(frame)

        frame, v = card(self, "Chips (ChipButton)")
        bold = lambda n, muted=False: icons.build_icon(  # noqa: E731
            n, "ink_subtle" if muted else None, size=theme.M.icon_hud, weight="bold",
            active_color="ink" if muted else "active_ink")
        chips = []
        for caption, kw, checked in (
                ("HUD, off", dict(text="COMPOSITION GUIDES", icon=bold("guides", True), on_style="inset"), False),
                ("HUD, on (inset)", dict(text="COMPOSITION GUIDES", icon=bold("guides", True), on_style="inset"),
                 True),
                ("HUD split, on (inset)", dict(text="MARGIN", icon=bold("margin_band", True), split=True,
                                               on_style="inset"), True),
                ("HUD, compact", dict(text="VIEW MODE", icon=bold("analysis")), False),
                ("swatch chip", dict(icon=swatch_icon(C.DEFAULT_COLOR, 16)), False)):
            b = ChipButton(frame, kw.pop("text", ""), kw.pop("icon", None), theme.M.icon_hud, object_name="HudChip",
                           **kw)
            b.setCheckable(True)
            b.setChecked(checked)
            if caption == "HUD, compact":
                b.set_compact(True)
            chips.append(specimen(frame, caption, b))
        v.addWidget(row(*chips, spacing=16))
        self.body.addWidget(frame)

        frame, v = card(self, "Menu rows (MenuRow)")
        frame.setFixedWidth(300)
        plain = MenuRow(frame, icons.build_icon("folder", size=16), "Screenshots folder")
        short = MenuRow(frame, icons.build_icon("monitor", size=16), "Next monitor", "F7")
        check_on = MenuRow(frame, None, "Show guides", "G")
        check_on.set_indicator("check", True)
        check_off = MenuRow(frame, None, "Include in export")
        check_off.set_indicator("check", False)
        radio = MenuRow(frame, None, "Grayscale", "Shift+G")
        radio.set_indicator("radio", True)
        sub = MenuRow(frame, None, "Turn spiral").make_sub()
        off = MenuRow(frame, None, "Reset everything")
        off.setEnabled(False)
        for w in (plain, short, check_on, check_off, radio, sub, off):
            v.addWidget(w)
        self.body.addWidget(frame)

        frame, v = card(self, "Sliders and scrub fields (ScrubField)")
        track = percent_field("Opacity", 10, 100, "Track style (HUD, toolbar)", frame, track=True, width=176)
        track.flat = True
        track.setValue(80, emit=False)
        boxed = size_field("Boxed: drag, scroll or click", frame)
        flat = px_field("All sides", 4, 400, "Flat until hovered", frame, width=184)
        flat.flat = True
        flat.setValue(120, emit=False)
        disabled = percent_field("Strength", 10, 100, "Disabled", frame, track=True, width=176)
        disabled.setEnabled(False)
        v.addWidget(row(specimen(frame, "track", track), specimen(frame, "track, disabled", disabled),
                        specimen(frame, "boxed (size)", boxed), specimen(frame, "flat", flat), spacing=20))
        self.body.addWidget(frame)

        frame, v = card(self, "Text fields and disclosure")
        # Rotation as a dot track (the font chip is the overlay's own: Main
        # toolbar, Text tool).
        from crit_overlay.text_popup import rotation_track
        weight = rotation_track(frame, 180)
        hex_field = QLineEdit("#E83232", frame)
        hex_field.setValidator(HexValidator(hex_field))
        hex_field.setFixedWidth(92)
        intf = IntField(1, 400, "px", frame)
        intf.setValue(120)
        body = QLabel("Collapsed content", frame)
        coll = Collapsible("Advanced", body, expanded=True)
        coll.setFixedWidth(200)
        v.addWidget(row(specimen(frame, "rotation track", weight), specimen(frame, "HEX", hex_field),
                        specimen(frame, "IntField", intf), specimen(frame, "Collapsible", coll), spacing=20))
        self.body.addWidget(frame)

        # The Technical Instrument controls (crit_overlay.instrument), live on the sandbox.
        from crit_overlay.instrument import HistoryStrip, PressureGraph
        from crit_overlay.ui_widgets import DotSlider
        frame, v = card(self, "Instrument controls")
        dot = DotSlider()
        dot.setRange(0, 100)
        dot.setValue(64)
        dot.setFixedWidth(220)
        strip = HistoryStrip(frame, self.o)
        strip.sync()
        graph = PressureGraph(frame, lambda: self.o.pressure_curve, self.o._set_pressure_curve)
        graph.setFixedWidth(260)
        v.addWidget(row(specimen(frame, "DotSlider (a QSlider)", dot),
                        specimen(frame, "HistoryStrip (drag to scrub)", strip),
                        specimen(frame, "PressureGraph (click a curve)", graph), spacing=24))
        self.body.addWidget(frame)
        self._live = (strip, graph)


# -- composites: the real toolbar, HUD and panels ----------------------------------------------

class ToolbarPage(Page):
    title, group = "Main toolbar", "Production"
    blurb = ("The app's own toolbar, driven by a sandboxed overlay. Pick a tool here or on the toolbar; "
             "clicking an active tool opens its real picker.")

    def build(self):
        o = self.o
        frame, v = card(self, "State")
        v.addWidget(row(QLabel("Tool"), seg_group(frame, [(m, m.capitalize()) for m in MODES],
                                                    self.sandbox.set_mode, state=lambda: o.mode), spacing=12))
        v.addWidget(row(QLabel("Instrument"), seg_group(frame, [(m, crit_kinds.KINDS[m].name) for m in KIT_MODES],
                                                          self.sandbox.set_mode, state=lambda: o.mode), spacing=12))
        v.addWidget(row(QLabel("Capture"), seg_group(frame, ((False, "None"), (True, "Sample capture")),
                                                       self.sandbox.set_capture,
                                                       state=lambda: o.capture is not None), spacing=12))
        self.body.addWidget(frame)
        self.slot = QVBoxLayout()
        self.body.addLayout(self.slot)

    def shown(self):
        self.sandbox.claim(self.o.panel, self.slot, 0, Qt.AlignmentFlag.AlignLeft)


class HudPage(Page):
    title, group = "Canvas HUD", "Production"
    blurb = ("The app's own Canvas HUD. Margin and the view chips need a capture. "
             "Compact is how it fits a narrow or high-scale monitor.")

    def build(self):
        o = self.o
        strip = o.canvas_strip
        self._compact = False
        original_fit = strip.fit
        strip.fit = lambda available: original_fit(0 if self._compact else available)
        frame, v = card(self, "State")

        def control(label, options, pick, state):
            v.addWidget(row(QLabel(label), seg_group(frame, options, lambda val: (pick(val), o._sync_canvas_strip()),
                                                       state=state), spacing=12))
        control("Capture", ((False, "None"), (True, "Sample capture")), self.sandbox.set_capture,
                lambda: o.capture is not None)
        control("Margin", ((False, "Off"), (True, "On")), o.set_margin_enabled, lambda: o.margin_enabled)
        control("Backdrop", ((None, "Off"), ("white", "White"), ("black", "Black"), ("color", "Color")),
                o._set_backdrop,
                lambda: o.backdrop)
        # Guides and view mode have more states than these switches; any
        # other combination shows as neither (set in the real panels).
        thirds = guides_mod.KINDS[1]
        control("Guides", ((False, "Off"), (True, "Thirds")),
                lambda on: o.set_guides(kinds={thirds} if on else set(), visible=True),
                lambda: {frozenset(): False, frozenset({thirds}): True}.get(frozenset(o.guides.kinds))
                if o.guides.visible else None)
        control("View mode", ((False, "Original"), (True, "Grayscale")),
                lambda on: o.set_analysis(mode="grayscale" if on else "original"),
                lambda: {"original": False, "grayscale": True}.get(o.analysis.mode))
        control("HUD", ((False, "Fit to width"), (True, "Force compact")), self._set_compact, lambda: self._compact)
        self.body.addWidget(frame)
        self.slot = QVBoxLayout()
        self.body.addLayout(self.slot)

    def _set_compact(self, compact):
        self._compact = compact

    def shown(self):
        self.o._sync_canvas_strip()
        self.sandbox.claim(self.o.canvas_strip, self.slot, 0, Qt.AlignmentFlag.AlignLeft)


class PanelsPage(Page):
    title, group = "Contextual panels", "Production"
    blurb = ("Fresh instances of every picker and panel, embedded so they stay open. "
             "They act on the sandbox: pick a brush here and the toolbar follows.")

    def build(self):
        o = self.o
        host, f = self.flow(22)
        self._strip = CanvasStrip(o)   # a second HUD, only for its margin and backdrop panels
        self._strip.hide()
        self.panels = []

        def add(caption, frame, sync=None, live=True):
            # live: cheap to sync, so it follows the sandbox while shown.
            # The color pickers rebuild their swatches on sync: show only.
            self.panels.append((frame, sync, live))
            f.addWidget(specimen(host, caption, embed(frame, host)))

        add("Brushes  001.1", BrushPopup(o), lambda p: p.sync())
        eraser = EraserPopup(o)
        add("Eraser  001.2", eraser, lambda p: [b.setChecked(s == o.eraser_style) for s, b in p.buttons.items()])
        add("Shapes  001.3", ShapePopup(o), lambda p: [b.setChecked(s == o.mode) for s, b in p.buttons.items()])
        add("Critique  001.4", CritiquePopup(o), lambda p: p.sync())
        add("Treatments  001.3.1", FillPopup(o), lambda p: p.sync())
        add("Typography  001.7", TypographyPopup(o), lambda p: p.sync())
        for target, caption in (("brush", "Color  001.5"), ("margin", "Margin color"), ("guides", "Guide color")):
            add(caption, ColorPopup(o, target), lambda p: p.sync(), live=False)
        guides = GuidesPanel(o)
        add("Composition guides  002.3", guides.popup, lambda p, g=guides: g.sync())
        analysis = AnalysisPanel(o)
        add("View mode  002.4", analysis.popup, lambda p, a=analysis: a.sync())
        add("Margin  002.1", self._strip.dims_popup, lambda p: self._strip.sync_dims())
        add("Backdrop  002.2", self._strip.backdrop_menu, lambda p: self._strip.sync())
        add("Export  002.5", self._strip.export_menu, lambda p: self._strip.sync_export())
        library = LibraryPanel(o)
        add("Crit Library  003", library.popup, lambda p, lp=library: lp.refresh())
        add("Preferences  001.6", fresh(o, o._build_prefs))
        add("More menu", fresh(o, o._build_more_menu))

    def shown(self):
        for frame, sync, _live in self.panels:
            if sync is not None:
                sync(frame)
            frame.adjustSize()
        self.updateGeometry()

    def refresh(self):
        super().refresh()
        for frame, sync, live in self.panels:
            if live and sync is not None:
                sync(frame)


class LayoutPage(Page):
    title, group = "Capture layout", "Production"
    blurb = "Toolbar, a sample capture and the Canvas HUD together, as on screen (scaled preview of the canvas)."

    def build(self):
        self.top = QVBoxLayout()
        self.body.addLayout(self.top)
        self.canvas = QLabel(self)
        self.canvas.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.body.addWidget(self.canvas)
        self.bottom = QVBoxLayout()
        self.body.addLayout(self.bottom)

    def shown(self):
        self.sandbox.set_capture(True)
        img = sample_image()
        margin = 48
        pm = QPixmap(img.width() + 2 * margin, img.height() + 2 * margin)
        pm.fill(QColor(self.o.margin_color) if self.o.margin_enabled else Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.drawImage(margin, margin, img)
        p.end()
        self.canvas.setPixmap(pm.scaledToWidth(min(pm.width(), self.o.panel.width()),
                                               Qt.TransformationMode.SmoothTransformation))
        self.sandbox.claim(self.o.panel, self.top, 0, Qt.AlignmentFlag.AlignLeft)
        self.o._sync_canvas_strip()
        self.sandbox.claim(self.o.canvas_strip, self.bottom, 0, Qt.AlignmentFlag.AlignLeft)


# -- palette studies --------------------------------------------------------------------


PAGES = (TokensPage, TypePage, IconsPage, HeadersPage, ControlsPage, ToolbarPage, HudPage, PanelsPage, LayoutPage)
