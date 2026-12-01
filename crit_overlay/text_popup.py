"""The typography panel: every setting of the Text tool, or of the selected
text, in the critique panels' language. Opened by clicking the Text tool
again or the properties row's font chip.

    [icon] Typography ······························· 001.7
    live specimen: the face at its weight and color, on dotted guides
    FAMILY   the curated faces, each set in itself; More fonts
    STYLE    the family's real weights
    SIZE / OPACITY dot tracks, ALIGN glyphs, ROTATION (selected text), COLOR

Every control calls the overlay's own text setters, the same ones as the
properties row, so the panel, the row and the text being edited show one
state."""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from . import constants as C
from . import icons
from . import text_fonts
from . import theme
from .color_popup import swatch_icon
from .critique_popup import PANEL_WIDTH, _labelled, _style, _track
from .instrument import mono
from .ui_widgets import Collapsible, MenuRow, PanelFrame, PanelHeader, ScrubField, percent_field, place_popup, px_field

ALIGN_NAMES = {"left": "Align left", "center": "Align center", "right": "Align right"}


def face(family, weight, px):
    f = QFont(family)
    f.setPixelSize(px)
    f.setWeight(QFont.Weight(int(weight)))
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def rotation_track(parent, width, tooltip="Rotation: drag, scroll (15° steps), or click to type or reset"):
    """Rotation, -180 to 180 degrees, as a dot track (the panel and the
    properties row)."""
    def parse(text):
        try:
            return int(round(float(text.replace("°", "").strip())))
        except ValueError:
            return None
    return ScrubField("Rotation", -180, 180, lambda v: int(round(v)), lambda p: int(p),
                      lambda v: f"{int(round(v))}°", parse, lambda v, s: int(round(v)) + s * 15,
                      tooltip, parent, width=width, title="Rotation", reset_label="Reset to 0°", track=True)


class Specimen(QWidget):
    """The live specimen: "Ag" large and a sample line in the face, weight
    and color the next text (or the one edited) gets, on dotted ascender,
    x-height and baseline guides, with its size and style in mono."""

    def __init__(self, parent, overlay):
        super().__init__(parent)
        self._o = overlay
        self.setFixedHeight(92)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sample(self):
        o = self._o
        s = o.selection if o.mode == "select" and o.selection is not None and o.selection.shape == "text" else None
        te = o._text_edit or s
        text = (te.text if te is not None else "").strip().split("\n")[0]
        return text[:28] or "Edge too sharp 02"

    def paintEvent(self, e):
        o, P = self._o, theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(QPen(QColor(P.border), 1))
        p.setBrush(QColor(P.surface_alt))
        p.drawRoundedRect(r, 4, 4)
        big = face(o.text_family, o.text_weight, 46)
        fm = QFontMetricsF(big)
        base = r.top() + 16 + fm.ascent()
        guides = (("CAP", base - fm.capHeight()), ("", base - fm.xHeight()), ("BASE", base))
        dot = QPen(QColor(P.ink_subtle), 1, Qt.PenStyle.DotLine)
        label = mono(7, QFont.Weight.Medium, 0.4)
        p.setFont(label)
        for name, y in guides:
            p.setPen(dot)
            p.drawLine(QPointF(r.left() + 8, y), QPointF(r.right() - 8, y))
            if name:
                p.setPen(QColor(P.ink_subtle))
                p.drawText(QRectF(r.right() - 40, y - 11, 32, 10),
                           Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom, name)
        color = QColor(o.color)
        color.setAlphaF(max(0.15, min(1.0, o.opacity)))
        p.setFont(big)
        p.setPen(color)
        p.drawText(QPointF(r.left() + 12, base), "Ag")
        x = r.left() + 12 + fm.horizontalAdvance("Ag") + 12
        small = face(o.text_family, o.text_weight, 15)
        p.setFont(small)
        avail = r.right() - 48 - x   # clear of the guide labels
        p.drawText(QPointF(x, base), QFontMetricsF(small).elidedText(self.sample(), Qt.TextElideMode.ElideRight, avail))
        p.setFont(mono(9, QFont.Weight.Medium, 0.3))
        p.setPen(QColor(P.ink_muted))
        meta = (f"{o.text_size:03d}PX  ·  {text_fonts.WEIGHT_SHORT.get(o.text_weight, o.text_weight)}  "
                f"·  {o.text_align.upper()}")
        p.drawText(QRectF(r.left() + 12, r.bottom() - 18, r.width() - 24, 14),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, meta.upper())
        p.end()


class FontRow(QToolButton):
    """A family in the list: its name set in itself, and what it is for."""

    def __init__(self, parent, family, tag, on_pick):
        super().__init__(parent)
        self.family, self.tag = family, tag
        self.setCheckable(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedHeight(28)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setToolTip(family)
        self.setAccessibleName(family)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.clicked.connect(lambda checked=False: on_pick(family))

    def paintEvent(self, e):
        P = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        on = self.isChecked()
        if on or self.underMouse():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(P.surface_inset) if on else QColor(*theme.rgba_tuple(P.ink, P.hover_a // 2)))
            p.drawRoundedRect(r, theme.M.radius_chip, theme.M.radius_chip)
        if on:
            p.setBrush(QColor(P.active))
            p.drawRoundedRect(QRectF(r.left(), r.top() + 5, 3, r.height() - 10), 1.5, 1.5)
        name = face(self.family, text_fonts.DEFAULT_WEIGHT if self.family != "Kalam" else 400, 15)
        p.setFont(name)
        p.setPen(QColor(P.ink))
        p.drawText(r.adjusted(12, 0, -48, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   QFontMetricsF(name).elidedText(self.family, Qt.TextElideMode.ElideRight, r.width() - 60))
        p.setFont(mono(9, QFont.Weight.Medium, 0.4))
        p.setPen(QColor(P.ink_muted if on else P.ink_subtle))
        p.drawText(r.adjusted(0, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, self.tag)
        p.end()


class TypographyPopup(PanelFrame):
    def __init__(self, overlay):
        super().__init__()
        o = self._overlay = overlay
        theme.style(self, theme.toolbar_style, theme.field_style, theme.menu_style, _style)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 16)
        v.setSpacing(8)
        v.addWidget(PanelHeader(self, "Typography", "text", icons.build_icon("text", size=theme.M.icon_small)))
        v.addSpacing(4)
        self.specimen = Specimen(self, o)
        v.addWidget(self.specimen)

        cap = QLabel("FAMILY", self)
        cap.setObjectName("SliderCaption")
        cap.setProperty("track", True)
        v.addWidget(cap)
        self.rows = {}
        rows = QVBoxLayout()
        rows.setSpacing(1)
        for family, tag in text_fonts.CURATED.items():
            row = FontRow(self, family, tag, self._pick)
            rows.addWidget(row)
            self.rows[family] = row
        v.addLayout(rows)

        # More fonts: the other bundled faces and the installed system fonts.
        more = QWidget()
        mv = QVBoxLayout(more)
        mv.setContentsMargins(0, 0, 0, 0)
        mv.setSpacing(4)
        self.filter = QLineEdit(more)
        self.filter.setPlaceholderText("Filter fonts")
        self.filter.textChanged.connect(self._fill_more)
        mv.addWidget(self.filter)
        self.more_list = QListWidget(more)
        self.more_list.setObjectName("FontList")
        self.more_list.setFixedHeight(132)
        self.more_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.more_list.itemClicked.connect(lambda item: self._pick(item.data(Qt.ItemDataRole.UserRole)))
        mv.addWidget(self.more_list)
        self.more = Collapsible("More fonts", more, False, self)
        self.more.toggled.connect(lambda on: on and self._fill_more())
        v.addWidget(self.more)

        cap = QLabel("STYLE", self)
        cap.setObjectName("SliderCaption")
        cap.setProperty("track", True)
        v.addWidget(cap)
        self.style_host = QWidget(self)
        self.style_layout = QVBoxLayout(self.style_host)
        self.style_layout.setContentsMargins(0, 0, 0, 0)
        self.style_layout.setSpacing(3)
        v.addWidget(self.style_host)
        self.style_btns = {}

        self.size_field = _track(px_field("Size", C.MIN_TEXT_SIZE, C.MAX_TEXT_SIZE, "Text size on screen", self,
                                    width=PANEL_WIDTH, track=True))
        self.size_field.valueChanged.connect(lambda val: self._do(o._set_text_size, val))
        v.addWidget(self.size_field)
        self.opacity_field = _track(percent_field("Opacity", 5, 100, "Text opacity", self, width=PANEL_WIDTH, track=True))
        self.opacity_field.valueChanged.connect(lambda val: self._do(o._set_opacity, val))
        v.addWidget(self.opacity_field)
        align = QHBoxLayout()
        align.setSpacing(3)
        self.align_btns = {}
        for a in C.TEXT_ALIGNS:
            b = QToolButton(self)
            b.setObjectName("Seg")
            b.setIcon(icons.build_icon(f"align_{a}", "ink"))
            b.setIconSize(QSize(16, 16))
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            b.setToolTip(ALIGN_NAMES[a])
            b.setAccessibleName(ALIGN_NAMES[a])
            b.clicked.connect(lambda checked=False, al=a: self._do(o._set_text_align, al))
            align.addWidget(b)
            self.align_btns[a] = b
        v.addLayout(_labelled(self, "ALIGN", align))
        self.rotation = _track(rotation_track(self, PANEL_WIDTH))
        self.rotation.valueChanged.connect(lambda val: self._do(o._set_rotation, val, "rotation"))
        self.rotation.resetRequested.connect(lambda: self._do(o._set_rotation, 0))
        v.addWidget(self.rotation)
        self.color_row = MenuRow(self, None, "Color")
        self.color_row.setToolTip("Text color: palette, any color, HEX, recent, favorites")
        self.color_row.clicked.connect(lambda: o._show_text_color_popup(self.color_row))
        v.addWidget(self.color_row)
        self.setFixedWidth(PANEL_WIDTH + 32)

    def _do(self, fn, *args):
        fn(*args)
        self.sync()

    def _pick(self, family):
        if family:
            self._overlay._set_text_family(family)
            self.sync()

    def _fill_more(self, *_):
        needle = self.filter.text().strip().lower()
        self.more_list.clear()
        families = list(text_fonts.MORE_BUNDLED) + text_fonts.system_families()
        for family in families:
            if needle and needle not in family.lower():
                continue
            item = QListWidgetItem(family)
            item.setData(Qt.ItemDataRole.UserRole, family)
            item.setFont(face(family, 400, 13))
            if family in text_fonts.MORE_BUNDLED:
                item.setToolTip(f"{family} (bundled)")
            self.more_list.addItem(item)

    def _rebuild_styles(self):
        """The family's real weights as segments, four to a row."""
        o = self._overlay
        weights = text_fonts.weights(o.text_family)
        if tuple(self.style_btns) == weights:
            return
        while self.style_layout.count():
            item = self.style_layout.takeAt(0)
            lay = item.layout()
            if lay is not None:
                while lay.count():
                    w = lay.takeAt(0).widget()
                    if w is not None:
                        w.deleteLater()
        self.style_btns = {}
        for start in range(0, len(weights), 4):
            row = QHBoxLayout()
            row.setSpacing(3)
            for w in weights[start:start + 4]:
                b = QToolButton(self.style_host)
                b.setObjectName("Seg")
                b.setText(text_fonts.WEIGHT_SHORT.get(w, str(w)))
                b.setToolTip(text_fonts.WEIGHT_NAMES.get(w, str(w)))
                b.setCheckable(True)
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                b.setMinimumWidth(0)
                b.clicked.connect(lambda checked=False, wt=w: self._do(o._set_text_weight, wt))
                row.addWidget(b)
                self.style_btns[w] = b
            self.style_layout.addLayout(row)

    def sync(self):
        o = self._overlay
        for family, row in self.rows.items():
            row.setChecked(family == o.text_family)
        self._rebuild_styles()
        for w, b in self.style_btns.items():
            b.setChecked(w == o.text_weight)
            b.setEnabled(len(self.style_btns) > 1)
        self.size_field.setValue(o.text_size, emit=False)
        self.opacity_field.setValue(round(o._active_opacity() * 100), emit=False)
        for a, b in self.align_btns.items():
            b.setChecked(a == o.text_align)
        sel = o.selection if o.mode == "select" and o.selection is not None and o.selection.shape == "text" else None
        self.rotation.setVisible(sel is not None)
        if sel is not None:
            self.rotation.setValue(round(sel.rotation), emit=False)
        self.color_row.setIcon(swatch_icon(o.selection.color if sel is not None else o.color, 16))
        if self.more.content.isVisible() and o.text_family not in text_fonts.CURATED:
            for i in range(self.more_list.count()):
                item = self.more_list.item(i)
                item.setSelected(item.data(Qt.ItemDataRole.UserRole) == o.text_family)
        self.specimen.update()
        self.adjustSize()

    def show_below(self, widget):
        self.sync()
        place_popup(self, widget)


def font_chip_label(family, weight):
    """The row's font chip: the family's short name and the style."""
    short = family.replace("IBM Plex ", "Plex ").replace(" Condensed", " Cond")
    return f"{short} · {text_fonts.WEIGHT_SHORT.get(weight, weight)}"
