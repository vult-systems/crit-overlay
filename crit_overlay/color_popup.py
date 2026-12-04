"""Color popup for the swatch in the floating toolbar.

A large swatch of the current color with a HEX entry,
a saturation/value field with a hue strip for any color,
the palette presets (each family's signature tone, white and black, and
every tone under All tones), the colors you used last, and favorites you pin (click
+ to pin the current color, right-click a favorite to remove it). The native
QColorDialog is one click away for anything else. It closes on Esc, on losing activation, or when the canvas is pressed
(ui_widgets.make_panel).
"""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QLineEdit, QToolButton, QVBoxLayout, QWidget

from . import icons, palettes, theme
from .ui_widgets import Collapsible, HexValidator, PanelFrame, PanelHeader, place_popup

# Header title and panel ID for each target.
_HEADERS = {"brush": ("Color", "color"), "margin": ("Margin color", "margin"), "guides": ("Guide color", "guides"),
            "fill": ("Fill color", "fill"), "backdrop": ("Backdrop color", "backdrop")}

_COLUMNS = 6
SWATCH = 18
TONE = 14   # the All tones swatches: ten fit the panel's width


def swatch_icon(color, size=SWATCH, ring=False):
    return icons.themed(lambda: _swatch(color, size, ring))


def _swatch(color, size, ring):
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(QColor(theme.P.border_strong) if not ring else QColor(theme.P.ink))
    p.setBrush(QColor(color))
    p.drawRoundedRect(1, 1, size - 2, size - 2, 4, 4)
    p.end()
    return QIcon(pm)


def mixed_swatch_icon(a, b, size=SWATCH):
    """A swatch split on its diagonal: a selection with different colors."""
    def draw():
        pm = QPixmap(size * 2, size * 2)
        pm.setDevicePixelRatio(2)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(1, 1, size - 2, size - 2)
        clip = QPainterPath()
        clip.addRoundedRect(r, 4, 4)
        p.setClipPath(clip)
        p.fillRect(r, QColor(a))
        half = QPainterPath()
        half.moveTo(r.topRight())
        half.lineTo(r.bottomRight())
        half.lineTo(r.bottomLeft())
        half.closeSubpath()
        p.fillPath(half, QColor(b))
        p.setClipping(False)
        p.setPen(QColor(theme.P.border_strong))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 4, 4)
        p.end()
        return QIcon(pm)
    return icons.themed(draw)


def add_swatch_icon(size=SWATCH):
    """An empty swatch slot with a plus: pin the current color."""
    return icons.themed(lambda: _add_swatch(size))


def _add_swatch(size):
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor(theme.P.border_strong), 1, Qt.PenStyle.DashLine)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(QRectF(1.5, 1.5, size - 3, size - 3), 4, 4)
    p.setPen(QPen(QColor(theme.P.ink_muted), 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    c, a = size / 2, size * 0.2
    p.drawLine(QPointF(c - a, c), QPointF(c + a, c))
    p.drawLine(QPointF(c, c - a), QPointF(c, c + a))
    p.end()
    return QIcon(pm)


class SVPicker(QWidget):
    """Saturation (left to right) and value (bottom to top) for one hue.
    Drag to choose; emits while dragging and once more on release."""

    changed = Signal(QColor, bool)  # color, final (mouse released)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(196)  # fills the panel's width
        self.setFixedHeight(120)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.h, self.s, self.v = 0.0, 1.0, 1.0

    def set_hsv(self, h, s, v):
        self.h, self.s, self.v = h, s, v
        self.update()

    def color(self):
        return QColor.fromHsvF(self.h, self.s, self.v)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 6, 6)
        p.setClipPath(path)
        horiz = QLinearGradient(r.topLeft(), r.topRight())
        horiz.setColorAt(0, QColor(255, 255, 255))
        horiz.setColorAt(1, QColor.fromHsvF(self.h, 1, 1))
        p.fillRect(r, horiz)
        vert = QLinearGradient(r.topLeft(), r.bottomLeft())
        vert.setColorAt(0, QColor(0, 0, 0, 0))
        vert.setColorAt(1, QColor(0, 0, 0, 255))
        p.fillRect(r, vert)
        p.setClipping(False)
        x = r.left() + self.s * r.width()
        y = r.top() + (1 - self.v) * r.height()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 160), 3))
        p.drawEllipse(QPointF(x, y), 6, 6)
        p.setPen(QPen(QColor(255, 255, 255), 1.6))
        p.drawEllipse(QPointF(x, y), 6, 6)
        p.end()

    def _at(self, pos, final):
        self.s = max(0.0, min(1.0, pos.x() / max(1, self.width() - 1)))
        self.v = max(0.0, min(1.0, 1 - pos.y() / max(1, self.height() - 1)))
        self.update()
        self.changed.emit(self.color(), final)

    def mousePressEvent(self, e):
        self._at(e.position(), False)

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self._at(e.position(), False)

    def mouseReleaseEvent(self, e):
        self._at(e.position(), True)


class HueStrip(QWidget):
    """The hue spectrum; drag along it."""

    changed = Signal(float, bool)  # hue 0..1, final

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(196)
        self.setFixedHeight(14)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.h = 0.0

    def set_hue(self, h):
        self.h = h
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 2.5, -0.5, -2.5)
        g = QLinearGradient(r.topLeft(), r.topRight())
        for i in range(7):
            g.setColorAt(i / 6, QColor.fromHsvF(min(i / 6, 0.9999), 1, 1))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, 4, 4)
        x = r.left() + self.h * r.width()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 160), 3))
        p.drawRoundedRect(QRectF(x - 3, 0.5, 6, self.height() - 1), 2, 2)
        p.setPen(QPen(QColor(255, 255, 255), 1.6))
        p.drawRoundedRect(QRectF(x - 3, 0.5, 6, self.height() - 1), 2, 2)
        p.end()

    def _at(self, pos, final):
        self.h = max(0.0, min(0.9999, pos.x() / max(1, self.width() - 1)))
        self.update()
        self.changed.emit(self.h, final)

    def mousePressEvent(self, e):
        self._at(e.position(), False)

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self._at(e.position(), False)

    def mouseReleaseEvent(self, e):
        self._at(e.position(), True)


class ColorPopup(PanelFrame):
    """target "brush" sets the drawing color; "margin" the capture margin's
    color, "guides" the guides', "fill" a rectangle's or ellipse's fill (same picker, recent colors and favorites; the native dialog
    stays brush-only)."""

    def __init__(self, overlay, target="brush"):
        super().__init__()
        self._overlay = overlay
        self._target = target
        theme.style(self, theme.toolbar_style, theme.field_style)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(10, 8, 10, 10)
        outer.setSpacing(6)
        title, key = _HEADERS.get(target, _HEADERS["brush"])
        self.header = PanelHeader(self, title, key, swatch_icon(self._current(), 16))
        outer.addWidget(self.header)
        outer.addSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.big = QLabel(self)
        self.big.setFixedSize(44, 44)
        top.addWidget(self.big)
        col = QVBoxLayout()
        col.setSpacing(4)
        self.hex = QLineEdit(self)
        self.hex.setValidator(HexValidator(self.hex))
        self.hex.setFixedWidth(92)
        self.hex.setPlaceholderText("#RRGGBB")
        self.hex.setToolTip("HEX color: type and press Enter")
        self.hex.returnPressed.connect(self._apply_hex)
        col.addWidget(self.hex)
        tools = QHBoxLayout()
        tools.setSpacing(2)
        self.custom_btn = QToolButton(self)
        self.custom_btn.setObjectName("Link")
        self.custom_btn.setText("System colors…")
        self.custom_btn.setAutoRaise(True)
        self.custom_btn.setToolTip("The Windows color dialog")
        self.custom_btn.clicked.connect(self._pick_custom)
        tools.addWidget(self.custom_btn)
        tools.addStretch(1)
        col.addLayout(tools)
        if target != "brush":
            self.custom_btn.hide()
        top.addLayout(col)
        top.addStretch(1)
        outer.addLayout(top)

        self.sv = SVPicker(self)
        self.hue = HueStrip(self)
        self.sv.changed.connect(self._sv_changed)
        self.hue.changed.connect(self._hue_changed)
        outer.addWidget(self.sv)
        outer.addWidget(self.hue)

        # Presets: each palette family's signature tone, then white and
        # black. The full ramps are one click away under All tones.
        self.palette_grid = self._grid(outer, "PALETTE")
        presets = [(f.signature_color, f.label(t)) for f, t in palettes.SIGNATURES]
        presets += [(c, f"{name}  ·  {c}") for name, c in palettes.BASICS]
        for i, (hex_color, tip) in enumerate(presets):
            self.palette_grid.addWidget(self._swatch(hex_color, tip=tip), i // _COLUMNS, i % _COLUMNS)
        self.palette_grid.setColumnStretch(_COLUMNS, 1)
        self._build_tones(outer)

        self.recent_label, self.recent_row = self._row(outer, "RECENT")
        self.fav_label, self.fav_row = self._row(outer, "FAVORITES")

    # building blocks
    def _grid(self, outer, title):
        cap = QLabel(title, self)
        cap.setObjectName("SliderCaption")
        outer.addWidget(cap)
        grid = QGridLayout()
        grid.setSpacing(3)
        outer.addLayout(grid)
        return grid

    def _row(self, outer, title):
        cap = QLabel(title, self)
        cap.setObjectName("SliderCaption")
        outer.addWidget(cap)
        host = QWidget(self)
        h = QHBoxLayout(host)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(3)
        outer.addWidget(host)
        return cap, h

    def _build_tones(self, outer):
        """All tones: a row of family dots and the chosen family's ten tones.
        Twenty swatches at most, never all hundred."""
        o = self._overlay
        if getattr(o, "palette_family", None) not in palettes.BY_NAME:
            o.palette_family = "CORAL"
        body = QWidget(self)
        v = QVBoxLayout(body)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        fam = QHBoxLayout()
        fam.setSpacing(1)
        self.family_buttons = {}
        for f in palettes.FAMILIES:
            b = QToolButton(body)
            b.setObjectName("Swatch")
            b.setCheckable(True)
            b.setAutoRaise(True)
            b.setIconSize(QSize(TONE, TONE))
            b.setToolTip(f"{f.name.capitalize()} ({f.role.lower()})")
            b.clicked.connect(lambda checked=False, n=f.name: self._show_family(n))
            fam.addWidget(b)
            self.family_buttons[f.name] = b
        fam.addStretch(1)
        v.addLayout(fam)
        self.tone_row = QHBoxLayout()
        self.tone_row.setSpacing(1)
        v.addLayout(self.tone_row)
        self.tones = Collapsible("ALL TONES", body, getattr(o, "palette_tones_open", False), self)
        self.tones.toggled.connect(lambda on: setattr(o, "palette_tones_open", on))
        outer.addWidget(self.tones)
        self._show_family(o.palette_family)

    def _show_family(self, name):
        self._overlay.palette_family = name
        for n, b in self.family_buttons.items():
            b.setChecked(n == name)
            b.setIcon(swatch_icon(palettes.BY_NAME[n].signature_color, TONE, ring=n == name))
        self._clear(self.tone_row)
        f = palettes.BY_NAME[name]
        for tone in palettes.TONES:
            self.tone_row.addWidget(self._swatch(f.tone(tone), tip=f.label(tone), size=TONE))
        self.tone_row.addStretch(1)

    def _swatch(self, color, favorite=False, tip=None, size=SWATCH):
        b = QToolButton(self)
        b.setObjectName("Swatch")
        b.setIcon(swatch_icon(color, size))
        b.setIconSize(QSize(size, size))
        b.setAutoRaise(True)
        b.setToolTip(f"{tip or QColor(color).name()}{'  (right-click to remove)' if favorite else ''}")
        b.clicked.connect(lambda checked=False, c=color: self._pick(c))
        if favorite:
            b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda _p, c=color: self._unpin(c))
        return b

    @staticmethod
    def _clear(layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _current(self):
        o = self._overlay
        if self._target == "guides":
            return QColor(o.guides.color)
        if self._target == "fill":
            return QColor(o.fill_state()["color"])
        if self._target == "backdrop":
            return QColor(o.backdrop_color)
        return QColor(o.margin_color if self._target == "margin" else o.color)

    def _set(self, color, remember=True):
        o = self._overlay
        if self._target == "guides":
            o.set_guides(color=QColor(color).name())
            if remember:
                o._remember_color(QColor(color))
        elif self._target == "margin":
            o.set_margin_color(QColor(color).name())
            if remember:
                o._remember_color(QColor(color))
        elif self._target == "fill":
            o._set_fill(color=QColor(color).name(), on=True)
            if remember:
                o._remember_color(QColor(color))
        elif self._target == "backdrop":
            o.set_backdrop_color(QColor(color).name())
        else:
            o._set_color(color, remember=remember)

    def sync(self):
        o = self._overlay
        c = self._current()
        pm = QPixmap(88, 88)
        pm.setDevicePixelRatio(2)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(QColor(theme.P.border_strong))
        p.setBrush(c)
        p.drawRoundedRect(1, 1, 42, 42, 8, 8)
        p.end()
        self.big.setPixmap(pm)
        self.header.set_icon(swatch_icon(c, 16))
        self.hex.setText(c.name().upper())
        h, sat, val = c.hsvHueF(), c.hsvSaturationF(), c.valueF()
        h = self.hue.h if h < 0 else h  # greys keep the strip where it was
        self.sv.set_hsv(h, sat, val)
        self.hue.set_hue(h)
        self._clear(self.recent_row)
        for color in o.recent_colors:
            self.recent_row.addWidget(self._swatch(color))
        self.recent_row.addStretch(1)
        self.recent_label.setVisible(bool(o.recent_colors))
        self.recent_row.parentWidget().setVisible(bool(o.recent_colors))
        self._clear(self.fav_row)
        for color in o.favorite_colors:
            self.fav_row.addWidget(self._swatch(color, favorite=True))
        add = QToolButton(self)
        add.setObjectName("Swatch")
        add.setIcon(add_swatch_icon())
        add.setIconSize(QSize(SWATCH, SWATCH))
        add.setAutoRaise(True)
        add.setToolTip("Add the current color to favorites")
        add.clicked.connect(self._pin)
        self.fav_row.addWidget(add)
        self.fav_row.addStretch(1)
        self.adjustSize()

    # actions
    def _live(self, color, final):
        # Live while dragging; only the color you let go on goes to recent.
        self._set(color, remember=final)
        self.hex.setText(QColor(color).name().upper())
        self._paint_big(QColor(color))

    def _sv_changed(self, color, final):
        self._live(color, final)

    def _hue_changed(self, h, final):
        self.sv.set_hsv(h, self.sv.s, self.sv.v)
        self._live(self.sv.color(), final)

    def _paint_big(self, c):
        pm = QPixmap(88, 88)
        pm.setDevicePixelRatio(2)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(QColor(theme.P.border_strong))
        p.setBrush(c)
        p.drawRoundedRect(1, 1, 42, 42, 8, 8)
        p.end()
        self.big.setPixmap(pm)
        self.header.set_icon(swatch_icon(c, 16))

    def _pick(self, color):
        self._set(color)
        self.close()

    def _apply_hex(self):
        text = self.hex.text().strip()
        if not text.startswith("#"):
            text = "#" + text
        c = QColor(text)
        if c.isValid() and len(text) == 7:
            self._pick(c.name())

    def _pin(self):
        self._overlay.add_favorite_color(self._current())
        self.sync()

    def _unpin(self, color):
        self._overlay.remove_favorite_color(color)
        self.sync()

    def _pick_custom(self):
        self.close()
        self._overlay.pick_color()

    def show_below(self, widget):
        self.sync()
        place_popup(self, widget)
