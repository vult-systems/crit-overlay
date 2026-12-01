"""Small reusable controls for the floating toolbar and its popups.

ScrubField is the pattern from Blender, Figma and Photoshop's scrubby
sliders: a compact value you drag sideways to change, scroll to step, or
click to open a popup with a slider and a text entry. It takes far less room
than a permanent slider and suits a pen (one drag, no tiny handle).

Built on plain Qt; see the UI notes in the commit for why no widget library.
"""

import re
import weakref

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QIcon, QPainter, QPen, QValidator
from PySide6.QtWidgets import (QAbstractSpinBox, QComboBox, QFrame, QListView, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QSizePolicy, QSlider, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from . import constants as C
from . import brushes
from . import icons
from . import theme


# -- popup placement --------------------------------------------------------

def clamp_popup(size, anchor, avail, gap=6, align="left"):
    """Top-left for a popup of `size` under the global rect `anchor`, kept
    inside `avail` (the anchor monitor's available area): flipped above the
    anchor when there's no room below, and slid sideways to stay on screen."""
    x = anchor.left() if align == "left" else anchor.right() - size.width() + 1
    y = anchor.bottom() + 1 + gap
    if y + size.height() > avail.bottom() + 1 and anchor.top() - gap - size.height() >= avail.top():
        y = anchor.top() - gap - size.height()
    x = max(avail.left() + 4, min(x, avail.right() + 1 - size.width() - 4))
    y = max(avail.top() + 4, min(y, avail.bottom() + 1 - size.height() - 4))
    return QPoint(x, y)


# -- floating panels ------------------------------------------------------------
#
# The toolbar's panels (brush picker, colors, menus, sliders) are tool
# windows, not Qt popups. While a Qt popup is open, Qt's Windows backend
# turns pen contact into mouse input, so the stroke that dismissed a popup
# (the first after picking a brush) drew without pressure. A panel closes
# on Esc, when it loses activation, or when the canvas is pressed
# (close_panels), and the press still reaches the canvas as a pen.

PANEL_FLAGS = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
_panels = weakref.WeakSet()


class _PanelFilter(QObject):
    def eventFilter(self, obj, event):
        t = event.type()
        if t == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            obj.close()
            return True
        if t == QEvent.Type.WindowDeactivate and obj.isVisible():
            # Deferred: activation can pass between the panel's own widgets.
            QTimer.singleShot(0, lambda o=obj: o.isVisible() and not o.isActiveWindow() and o.close())
        return False


_filter = _PanelFilter()


def make_panel(frame):
    """Give a top-level QFrame the floating-panel behavior."""
    frame.setWindowFlags(PANEL_FLAGS)
    frame.installEventFilter(_filter)
    _panels.add(frame)
    return frame


def close_panels(keep=None):
    """Close every open panel (except `keep`). Returns True if any was open."""
    closed = False
    for p in list(_panels):
        if p is not keep and p.isVisible():
            p.close()
            closed = True
    return closed


def place_popup(popup, anchor_widget, align="left", gap=6):
    """Show `popup` below `anchor_widget`, entirely on the anchor's monitor
    (popups are top-level windows; with monitors at different scales Qt
    would otherwise let them spill onto a neighbour). One panel at a time.
    A PanelFrame is placed by its painted body; its shadow margin may
    overhang the anchor and the monitor edge."""
    if popup not in _panels:
        make_panel(popup)
    close_panels(keep=popup)
    popup.adjustSize()
    top_left = anchor_widget.mapToGlobal(QPoint(0, 0))
    anchor = QRect(top_left, anchor_widget.size())
    screen = QGuiApplication.screenAt(anchor.center()) or anchor_widget.screen() or QGuiApplication.primaryScreen()
    size = popup.sizeHint().expandedTo(popup.size())
    left, top, right, bottom = popup.margins_for_shadow() if isinstance(popup, PanelFrame) else (0, 0, 0, 0)
    body = QSize(size.width() - left - right, size.height() - top - bottom)
    popup.move(clamp_popup(body, anchor, screen.availableGeometry(), gap, align) - QPoint(left, top))
    popup.show()
    popup.raise_()
    popup.activateWindow()


def popup_frame():
    frame = PanelFrame()
    theme.style(frame, theme.toolbar_style, theme.field_style)
    return frame


# -- scrubbable numeric field ------------------------------------------------

class ScrubField(QWidget):
    """A value with a caption. Drag left/right to scrub (Shift for fine),
    wheel to step, click to open a slider and an entry box.

    The value maps to integer slider positions through to_pos/from_pos, so
    size can be logarithmic and opacity linear with the same widget.
    """

    valueChanged = Signal(float)
    DRAG_THRESHOLD = 3
    PX_PER_RANGE = 260  # dragging this far covers the whole range

    resetRequested = Signal()

    def __init__(self, caption, lo, hi, to_pos, from_pos, fmt, parse, step, tooltip="", parent=None,
                 positions=1000, width=88, title=None, reset_label=None, track=False, icon=None, limit=None,
                 step_px=None):
        super().__init__(parent)
        self.caption = caption
        # limit: the highest value at all, past the track's hi, reached by
        # typing (and the wheel); the track and drags cover lo..hi.
        self.limit = hi if limit is None else limit
        # step_px: drags move one step per this many pixels (on the rail
        # too), for whole-number values that need precision; None scrubs
        # the range over PX_PER_RANGE and follows the knob on the rail.
        self.step_px = step_px
        # mixed: the selection holds different values; the readout says so
        # until one is set.
        self.mixed = False
        # An icon in place of the caption (compact style), for a quantity
        # with no short word: Rotation.
        self._caption_icon = icons.build_icon(icon, "ink_muted", size=14, weight="bold") if icon else None
        # Track: caption, a minimal slider rail and a readout (the
        # reference's SIZE / OPACITY rows). Pressing the rail sets the value
        # there; anywhere else scrubs, and a click opens the entry.
        self.track = track
        self._on_rail = False
        self.lo, self.hi = lo, hi
        self._to_pos, self._from_pos = to_pos, from_pos
        self._fmt, self._parse, self._step = fmt, parse, step
        self._value = lo
        self._press = None
        self._press_value = None
        self._scrubbing = False
        self._hover = False
        # Flat: no box until hovered or scrubbed (the Canvas HUD).
        self.flat = False
        # Track style: the least room the caption takes, so the rails of a
        # column of sliders line up.
        self.caption_width = 0
        self.value_width = 0
        self.setFixedSize(width, 30)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip(tooltip)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

        # The popup: slider plus entry. Built now so its slider exists for
        # callers that drive it directly (self-test, tests).
        self.popup = popup_frame()
        lay = QVBoxLayout(self.popup)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(6)
        head = QHBoxLayout()
        cap = QLabel((title or caption).upper(), self.popup)
        cap.setObjectName("SliderCaption")
        head.addWidget(cap)
        head.addStretch(1)
        self.entry = QLineEdit(self.popup)
        self.entry.setFixedWidth(70)
        self.entry.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.entry.returnPressed.connect(self._apply_entry)
        head.addWidget(self.entry)
        lay.addLayout(head)
        self.slider = DotSlider(Qt.Orientation.Horizontal, self.popup)
        self.slider.setRange(to_pos(lo), to_pos(hi))
        self.slider.setFixedWidth(200)
        self.slider.valueChanged.connect(lambda p: self.setValue(self._from_pos(p), emit=True))
        lay.addWidget(self.slider)
        self.reset_btn = None
        if reset_label:
            # A way back to the neutral value, as one deliberate step.
            self.reset_btn = QPushButton(reset_label, self.popup)
            self.reset_btn.setObjectName("MenuRow")
            self.reset_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.reset_btn.clicked.connect(self._reset_clicked)
            lay.addWidget(self.reset_btn)

    def _reset_clicked(self):
        self.popup.close()
        self.resetRequested.emit()

    # value
    def value(self):
        return self._value

    def text(self):
        return "MIXED" if self.mixed else self._fmt(self._value)

    def setValue(self, value, emit=True):
        value = max(self.lo, min(self.limit, value))
        if emit:
            self.mixed = False   # set by hand: one value now
        changed = value != self._value
        self._value = value
        self.slider.blockSignals(True)
        self.slider.setValue(self._to_pos(value))
        self.slider.blockSignals(False)
        if not self.entry.hasFocus():
            self.entry.setText(self._fmt(value))
        self.update()
        if changed and emit and not self.signalsBlocked():
            self.valueChanged.emit(value)

    def stepBy(self, steps):
        self.setValue(self._step(self._value, steps))

    def _apply_entry(self):
        v = self._parse(self.entry.text())
        if v is not None:
            self.setValue(v)
        self.popup.close()

    def open_popup(self):
        self.entry.setText(self._fmt(self._value))
        place_popup(self.popup, self)
        self.entry.setFocus()
        self.entry.selectAll()

    # interaction
    def _caption_text(self):
        return self.caption.upper() if self.track else self.caption

    def _fonts(self):
        cap = QFont(self.font())
        cap.setFamily(theme.FONT_FAMILY)
        cap.setPixelSize(theme.T.caption_px)
        cap.setWeight(QFont.Weight.Normal)
        if self.track:
            cap.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.3)
        val = QFont(cap)
        val.setFamily(theme.MONO_FAMILY)   # numbers in IBM Plex Mono
        val.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0)
        val.setPixelSize(theme.T.value_px if self.track else 13)
        if not self.track:
            val.setWeight(QFont.Weight.DemiBold)
        return cap, val

    def _rail(self):
        """(left, right) x of the slider rail, for the track style."""
        cap, val = self._fonts()
        fm_c, fm_v = QFontMetricsF(cap), QFontMetricsF(val)
        widest = max(fm_v.horizontalAdvance(self._fmt(v)) for v in (self.lo, self.hi, self._value))
        if self.limit > self.hi:
            widest = max(widest, fm_v.horizontalAdvance(self._fmt(self.limit)))
        left = 4 + max(fm_c.horizontalAdvance(self._caption_text()), self.caption_width) + 12
        right = self.width() - 4 - max(widest, self.value_width) - 14
        return left, max(left + 24, right)

    def _value_at(self, x):
        left, right = self._rail()
        frac = max(0.0, min(1.0, (x - left) / (right - left)))
        lo, hi = self.slider.minimum(), self.slider.maximum()
        return self._from_pos(round(lo + frac * (hi - lo)))

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press = (e.position().x(), self._to_pos(self._value))
            self._press_value = self._value
            self._scrubbing = False
            # On the rail: the drag follows the knob 1:1, and a click
            # without a drag jumps there. Elsewhere: the usual scrub.
            self._on_rail = False
            if self.track:
                left, right = self._rail()
                self._on_rail = left - 6 <= e.position().x() <= right + 6
        e.accept()

    def mouseMoveEvent(self, e):
        if self._press is None:
            return
        x0, pos0 = self._press
        dx = e.position().x() - x0
        if not self._scrubbing and abs(dx) < self.DRAG_THRESHOLD:
            return
        self._scrubbing = True
        if self.step_px:
            # One step per step_px from where the press started, never
            # past the track's end by dragging.
            fine = 3.0 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1.0
            start = self._from_pos(pos0) if self._press_value is None else self._press_value
            steps = int(dx / (self.step_px * fine))
            target = self._step(start, steps)
            self.setValue(max(self.lo, min(max(self.hi, start), target)))
            e.accept()
            return
        span = self.slider.maximum() - self.slider.minimum()
        if self._on_rail:
            left, right = self._rail()
            px = right - left
        else:
            px = self.PX_PER_RANGE
        scale = span / px * (0.2 if e.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1.0)
        pos = max(self.slider.minimum(), min(self.slider.maximum(), round(pos0 + dx * scale)))
        self.setValue(self._from_pos(pos))
        e.accept()

    def mouseReleaseEvent(self, e):
        if self._press is not None and not self._scrubbing and e.button() == Qt.MouseButton.LeftButton:
            if self._on_rail:
                self.setValue(self._value_at(e.position().x()))
            else:
                self.open_popup()
        self._press = None
        self._scrubbing = False
        self._on_rail = False
        self.update()
        e.accept()

    def wheelEvent(self, e):
        steps = 1 if e.angleDelta().y() > 0 else -1 if e.angleDelta().y() < 0 else 0
        if steps:
            self.stepBy(steps)
        e.accept()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, e):
        pal = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        active = enabled and (self._hover or self._scrubbing)
        cap_font, val_font = self._fonts()
        cap_color = QColor(pal.ink if enabled else pal.ink_disabled)
        val_color = QColor(pal.ink_muted if enabled else pal.ink_disabled)
        span = max(1, self.slider.maximum() - self.slider.minimum())
        frac = max(0.0, min(1.0, (self._to_pos(self._value) - self.slider.minimum()) / span))
        if self.track:
            if active:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(*theme.rgba_tuple(pal.ink, pal.hover_a // 2)))
                p.drawRoundedRect(r, theme.M.radius_chip, theme.M.radius_chip)
            cy = r.center().y()
            p.setFont(cap_font)
            p.setPen(cap_color)
            p.drawText(r.adjusted(4, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       self._caption_text())
            # A dot track: fine dots for the range, the filled part in ink,
            # a ring knob at the exact value. The dots are texture only:
            # the knob moves continuously, nothing snaps to them.
            left, right = self._rail()
            x = left + (right - left) * frac
            ink = QColor(pal.ink if enabled else pal.ink_disabled)
            rest = QColor(pal.border_strong if enabled else pal.ink_disabled)
            p.setPen(Qt.PenStyle.NoPen)
            d = left
            while d <= right + 0.01:
                filled = d <= x
                p.setBrush(ink if filled else rest)
                rr = 1.25 if filled else 0.95
                p.drawEllipse(QPointF(d, cy), rr, rr)
                d += 4.0
            k = 5.6 if active else 5.0
            p.setPen(QPen(ink, 1.6))
            p.setBrush(QColor(pal.surface))
            p.drawEllipse(QPointF(x, cy), k, k)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ink)
            p.drawEllipse(QPointF(x, cy), 1.6, 1.6)
            p.setFont(val_font)
            p.setPen(val_color)
            p.drawText(r.adjusted(0, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                       self.text())
            p.end()
            return
        if active or not self.flat:
            p.setPen(QColor(pal.border_strong if active else pal.border))
            p.setBrush(QColor(pal.surface_alt if active else pal.surface))
            p.drawRoundedRect(r, theme.M.radius_chip, theme.M.radius_chip)
        p.setPen(Qt.PenStyle.NoPen)
        # A hairline showing where the value sits in its range.
        p.setBrush(QColor(pal.ink if enabled else pal.ink_disabled))
        p.drawRoundedRect(QRectF(r.left() + 6, r.bottom() - 4, (r.width() - 12) * frac, 2), 1, 1)
        if self._caption_icon is not None:
            mode = QIcon.Mode.Normal if enabled else QIcon.Mode.Disabled
            self._caption_icon.paint(p, QRect(round(r.left()) + 7, round(r.center().y()) - 8, 14, 14),
                                     Qt.AlignmentFlag.AlignCenter, mode)
        else:
            p.setFont(cap_font)
            p.setPen(val_color)
            p.drawText(r.adjusted(8, 0, 0, -2), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       self.caption)
        p.setFont(val_font)
        p.setPen(cap_color)
        p.drawText(r.adjusted(0, 0, -8, -2), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                   self.text())
        p.end()


def size_field(tooltip, parent=None, **kw):
    def parse(text):
        try:
            return float(text.lower().replace("px", "").strip())
        except ValueError:
            return None
    return ScrubField("Size", C.MIN_SIZE, C.MAX_SIZE, brushes.size_to_slider, brushes.slider_to_size, brushes.format_size,
                      parse, brushes.step_size, tooltip, parent, **kw)


def percent_field(caption, lo, hi, tooltip, parent=None, **kw):
    def parse(text):
        try:
            return int(round(float(text.replace("%", "").strip())))
        except ValueError:
            return None
    return ScrubField(caption, lo, hi, lambda v: int(round(v)), lambda p: int(p), lambda v: f"{int(round(v))}%",
                      parse, lambda v, s: int(round(v)) + s * 5, tooltip, parent, **kw)


def px_field(caption, lo, hi, tooltip, parent=None, width=88, **kw):
    def parse(text):
        try:
            return int(round(float(text.lower().replace("px", "").strip())))
        except ValueError:
            return None
    return ScrubField(caption, lo, hi, lambda v: int(round(v)), lambda p: int(p), lambda v: f"{int(round(v))}px",
                      parse, lambda v, s: int(round(v)) + s * 2, tooltip, parent, width=width, **kw)


def angle_field(tooltip, parent=None):
    """Rotation in whole degrees, -180 to 180."""
    def parse(text):
        try:
            return int(round(float(text.replace("\u00b0", "").strip())))
        except ValueError:
            return None
    return ScrubField("Rotation", -180, 180, lambda v: int(round(v)), lambda p: int(p),
                      lambda v: f"{int(round(v))}\u00b0", parse, lambda v, s: int(round(v)) + s * 15,
                      tooltip, parent, width=72, title="Rotation", reset_label="Reset to 0\u00b0", icon="rotation")


# -- collapsible section -------------------------------------------------------

class Collapsible(QWidget):
    """A header you click to show or hide its content."""

    toggled = Signal(bool)

    def __init__(self, title, content, expanded=False, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self._title = title
        self.header = QToolButton(self)
        self.header.setObjectName("Disclosure")
        self.header.setCheckable(True)
        self.header.setChecked(expanded)
        self.header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.header.setIconSize(QSize(14, 14))
        self.header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.header.clicked.connect(self._toggle)
        lay.addWidget(self.header)
        self.content = content
        content.setParent(self)
        lay.addWidget(content)
        self._apply(expanded)

    def _apply(self, expanded):
        self.header.setIcon(icons.build_icon("chevron_down" if expanded else "chevron_right", "ink_muted"))
        self.header.setText(self._title)
        self.content.setVisible(expanded)

    def _toggle(self, checked):
        self._apply(checked)
        self.toggled.emit(checked)
        w = self.window()
        if w is not None:
            w.adjustSize()

    def expanded(self):
        return self.header.isChecked()


# -- kept for the numeric needs elsewhere ------------------------------------------

_NUMBER = re.compile(r"^\s*\d*(\.\d*)?\s*(px)?\s*$", re.IGNORECASE)


class IntField(QSpinBox):
    """A compact integer field with a unit suffix (%, px)."""

    def __init__(self, lo, hi, suffix, parent=None, width=50):
        super().__init__(parent)
        self.setRange(lo, hi)
        self.setSuffix(suffix)
        self.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.setKeyboardTracking(False)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.setFixedWidth(width)


class HexValidator(QValidator):
    def validate(self, text, pos):
        t = text.strip()
        if re.fullmatch(r"#?[0-9a-fA-F]{0,6}", t):
            ok = re.fullmatch(r"#?[0-9a-fA-F]{6}", t)
            return (QValidator.State.Acceptable if ok else QValidator.State.Intermediate), text, pos
        return QValidator.State.Invalid, text, pos




class MenuRow(QPushButton):
    """A menu line: icon, label, and the keyboard shortcut right-aligned in
    a dimmer color, the way desktop menus show them."""

    def __init__(self, parent, icon, text, shortcut=""):
        super().__init__(text, parent)
        self.setObjectName("MenuRow")
        if icon is not None:
            self.setIcon(icon)
            self.setIconSize(QSize(16, 16))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._shortcut = shortcut

    def set_shortcut(self, text):
        self._shortcut = text
        self.update()

    def set_indicator(self, kind, checked):
        """Show a check box ("check", for options that combine) or a radio
        dot ("radio", for one choice of several) as the row's icon."""
        if self.property("indicator") is not True:
            self.setProperty("indicator", True)
            self.style().unpolish(self)
            self.style().polish(self)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setIcon(icons.indicator_icon(kind, checked))

    def make_sub(self):
        """Indent the row under the one it belongs to (dimmer, no icon)."""
        self.setProperty("sub", True)
        self.style().unpolish(self)
        self.style().polish(self)
        return self

    def shortcut_text(self):
        return self._shortcut

    def paintEvent(self, e):
        super().paintEvent(e)
        if self._shortcut:
            p = QPainter(self)
            p.setPen(QColor(theme.P.ink_subtle))
            p.drawText(self.rect().adjusted(0, 0, -10, 0), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       self._shortcut)
            p.end()


class ToolbarGrip(QWidget):
    """The toolbar's drag handle: a standalone capsule with its own hairline,
    straddling the toolbar's top edge (D's handle), a row of capsule marks
    inside. Drag to move the toolbar, double-click to put it back."""

    def __init__(self, parent, on_move, on_release, on_reset):
        super().__init__(parent)
        self._on_move, self._on_release, self._on_reset = on_move, on_release, on_reset
        self._grab = None
        self._hover = False
        self.setFixedSize(theme.M.tab_width, theme.M.tab_height + 6)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    # The capsule: 12 px tall, fully rounded, its top 9 px above the
    # toolbar's edge (the widget's top is 11 px above it; see _place_grip).
    CAPSULE_TOP, CAPSULE_H = 2.0, 12.0

    def capsule_rect(self):
        return QRectF(0.5, self.CAPSULE_TOP + 0.5, self.width() - 1, self.CAPSULE_H - 1)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.capsule_rect()
        p.setPen(QPen(QColor(theme.P.border_strong if (self._hover or self._grab) else theme.P.border), 1))
        p.setBrush(QColor(theme.P.surface))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        # Seven capsule marks, darker while hovered or dragged.
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.P.ink_muted if (self._hover or self._grab) else theme.P.ink_subtle))
        n, w, gap = 7, 3.0, 4.0
        x = (self.width() - (n * w + (n - 1) * gap)) / 2
        for i in range(n):
            p.drawRoundedRect(QRectF(x + i * (w + gap), self.CAPSULE_TOP + 3, w, 6), 1.5, 1.5)
        p.end()

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            # Where in the toolbar the press landed, so it doesn't jump.
            self._grab = self.mapTo(self.parentWidget(), e.position().toPoint())
        e.accept()

    def mouseMoveEvent(self, e):
        if self._grab is not None:
            self._on_move(e.globalPosition().toPoint(), self._grab)
        e.accept()

    def mouseReleaseEvent(self, e):
        if self._grab is not None:
            self._grab = None
            self._on_release()
        self.update()
        e.accept()

    def mouseDoubleClickEvent(self, e):
        self._grab = None
        self._on_reset()
        e.accept()


# -- chrome: panels, rules and chips from the visual system ----------------------

class ChromeFrame(QFrame):
    """A floating panel (the toolbar, the Canvas HUD) painted by the theme:
    shadow, warm surface, hairline edge and, with `tab`, the drag tab on its
    top edge. Its contents margins leave room for both; presses on that
    transparent border fall through to the canvas."""

    def __init__(self, parent=None, tab=False):
        super().__init__(parent)
        self.setObjectName("Toolbar")
        self.setProperty("chrome", True)
        self._tab = tab
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    @staticmethod
    def pads(tab=False):
        """(left, top, right, bottom) between the widget edge and the body."""
        s, d = theme.M.shadow_pad, theme.M.shadow_drop
        return s, s + (theme.M.tab_height if tab else 0), s, s + d

    def body_rect(self):
        left, top, right, bottom = self.pads(self._tab)
        return QRectF(self.rect()).adjusted(left + 0.5, top + 0.5, -right - 0.5, -bottom - 0.5)

    def tab_rect(self):
        if not self._tab:
            return None
        body = self.body_rect()
        w, h = theme.M.tab_width, theme.M.tab_height
        return QRectF(body.center().x() - w / 2, body.top() - h, w, h)

    def paintEvent(self, e):
        # The body only: the drag handle is a standalone capsule
        # (ToolbarGrip) over the top edge, not a tab merged into the outline.
        p = QPainter(self)
        theme.paint_chrome(p, self.body_rect())
        p.end()

    def _outside(self, pos):
        body = self.body_rect()
        tab = self.tab_rect()
        return not body.contains(pos) and not (tab is not None and tab.contains(pos))

    def mousePressEvent(self, e):
        if self._outside(e.position()):
            e.ignore()
            return
        super().mousePressEvent(e)

    def tabletEvent(self, e):
        if self._outside(e.position()):
            e.ignore()
            return
        super().tabletEvent(e)


class HatchRule(QWidget):
    """The technical separator: a dot rule (theme.paint_dot_rule). The name
    stays from the first redesign, which drew it as diagonal hatch."""

    def __init__(self, parent=None, height=None, expand=True):
        super().__init__(parent)
        self.setFixedHeight(height or theme.M.hatch_height)
        if expand:
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, e):
        p = QPainter(self)
        theme.paint_dot_rule(p, QRectF(self.rect()))
        p.end()


class PanelFrame(ChromeFrame):
    """A floating panel window (pickers, menus, Preferences): the same
    painted body and shadow as the toolbar, as a frameless tool window.
    The shadow margin is part of the widget, outside its layout."""

    def __init__(self, parent=None):
        super().__init__(None)
        make_panel(self)
        self.setContentsMargins(*self.margins_for_shadow())

    def margins_for_shadow(self):
        return self.pads(False)

    def setFixedWidth(self, w):
        """Widths given for the body; the shadow margin is added."""
        left, _t, right, _b = self.margins_for_shadow()
        super().setFixedWidth(w + left + right)


class _IconTile(QWidget):
    """The full header's mark: the panel's icon in a small inset tile."""

    def __init__(self, parent, icon, size=28):
        super().__init__(parent)
        self._icon = icon
        self.setFixedSize(size, size)

    def set_icon(self, icon):
        self._icon = icon
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(theme.P.border), 1))
        p.setBrush(QColor(theme.P.surface_alt))
        p.drawRoundedRect(r, theme.M.radius_chip, theme.M.radius_chip)
        if self._icon is not None:
            s = theme.M.icon_small
            self._icon.paint(p, QRect((self.width() - s) // 2, (self.height() - s) // 2, s, s))
        p.end()


class PanelHeader(QWidget):
    """The header of a contextual panel, from the toolbar's and Canvas HUD's
    visual language. Three levels, by how substantial the panel is:

    - "full": icon tile, title over a descriptor, panel ID; a hatch rule
      under it (Preferences).
    - "compact": icon, title, a hatch band to the panel ID, one line
      (pickers and the Canvas HUD's panels).
    - "minimal": a caption and the panel ID (small one-row pickers).

    `key` names the panel in theme.PANEL_IDS.
    """

    def __init__(self, parent, title, key, icon=None, descriptor="", level="compact"):
        super().__init__(parent)
        self.setObjectName("PanelHeader")
        self.setProperty("level", level)
        self.level = level
        self._icon_label = None
        self._tile = None
        self.title = QLabel(title.upper() if level == "minimal" else title, self)
        self.title.setObjectName("PanelCaption" if level == "minimal" else "PanelTitle")
        self.meta = QLabel(theme.panel_id(key, prefix=level == "full"), self)
        self.meta.setObjectName("PanelMeta")
        if level == "full":
            v = QVBoxLayout(self)
            v.setContentsMargins(0, 0, 0, 2)
            v.setSpacing(8)
            row = QHBoxLayout()
            row.setSpacing(10)
            self._tile = _IconTile(self, icon)
            row.addWidget(self._tile, 0, Qt.AlignmentFlag.AlignVCenter)
            text = QVBoxLayout()
            text.setSpacing(0)
            text.addWidget(self.title)
            self.descriptor = QLabel(descriptor, self)
            self.descriptor.setObjectName("PanelDescriptor")
            text.addWidget(self.descriptor)
            row.addLayout(text, 1)
            row.addWidget(self.meta, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignRight)
            v.addLayout(row)
            v.addWidget(HatchRule(self, theme.M.hatch_height))
            return
        h = QHBoxLayout(self)
        h.setSpacing(8)
        if level == "compact":
            h.setContentsMargins(2, 0, 2, 2)
            self.setFixedHeight(24)
            if icon is not None:
                self._icon_label = QLabel(self)
                s = theme.M.icon_small
                self._icon_label.setFixedSize(s, s)
                self._icon = icon
                theme.bind(self._icon_label, lambda w: w.setPixmap(self._icon.pixmap(QSize(s, s), 3.0)))
                h.addWidget(self._icon_label)
            h.addWidget(self.title)
            h.addWidget(HatchRule(self, theme.M.hatch_height + 1), 1, Qt.AlignmentFlag.AlignVCenter)
        else:
            h.setContentsMargins(4, 0, 4, 2)
            self.setFixedHeight(18)
            h.addWidget(self.title)
            h.addStretch(1)
        h.addWidget(self.meta)

    def set_icon(self, icon):
        """Change the mark (the color panel shows the current color)."""
        if self._tile is not None:
            self._tile.set_icon(icon)
        elif self._icon_label is not None:
            s = theme.M.icon_small
            self._icon = icon
            self._icon_label.setPixmap(icon.pixmap(QSize(s, s), 3.0))


class ChipButton(QToolButton):
    """An understated dropdown: optional icon, optional caption, and a caret.

    With `split`, the caret is its own target: clicking it emits
    menuRequested, clicking the rest works as a normal (checkable) button.
    Otherwise the whole chip clicks."""

    menuRequested = Signal()
    CARET = 18

    def __init__(self, parent=None, text="", icon=None, icon_size=None, split=False, object_name="Chip",
                 on_style="tile"):
        super().__init__(parent)
        # How a checked HUD chip shows "on": "tile" (amber behind the icon,
        # for view aids) or "inset" (neutral, for canvas settings).
        self.on_style = on_style
        if on_style != "tile":
            self.setProperty("onstyle", on_style)
        self.setObjectName(object_name)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if text
                                else Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.setText(self._display(text))
        if icon is not None:
            self.setIcon(icon)
        s = icon_size or theme.M.icon_hud
        self.setIconSize(QSize(s, s) if not isinstance(s, QSize) else s)
        self.setFixedHeight(theme.M.chip_height)
        self._split = split
        self._label = text
        self.setStyleSheet(f"QToolButton#{object_name} {{ padding-right: {self.CARET + 4}px; }}")

    @staticmethod
    def _display(text):
        # QToolButton has no icon-to-text spacing property; a little room
        # keeps the caption clear of an "on" tile.
        return f" {text}" if text else ""

    def set_compact(self, compact):
        """Hide the caption (constrained displays); the tooltip still names it."""
        self.setText("" if compact else self._display(self._label))
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly if compact or not self._label
                                else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)

    def _caret_rect(self):
        return QRectF(self.width() - self.CARET - 4, 0, self.CARET, self.height())

    def mouseReleaseEvent(self, e):
        if self._split and e.button() == Qt.MouseButton.LeftButton and self._caret_rect().contains(e.position()):
            self.setDown(False)
            e.accept()
            self.menuRequested.emit()
            return
        super().mouseReleaseEvent(e)

    def _tile(self):
        """True when "on" shows as an amber tile behind the icon (HUD
        chips) rather than an amber chip."""
        return self.objectName() == "HudChip" and self.on_style == "tile"

    # Where QToolButton puts the icon (the HUD chip's style sheet): border 1
    # + padding 6 on the left, the caret's room on the right. Beside a
    # caption the icon is centered in a box 4 px wider than itself; alone,
    # it is centered in the label area.
    _LEFT = 7

    def icon_rect(self):
        s = self.iconSize()
        right = self.width() - 1 - (self.CARET + 4)
        if self.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonIconOnly:
            x = self._LEFT + (right - self._LEFT - s.width()) // 2
        else:
            x = self._LEFT + 2
        return QRectF(x, (self.height() - s.height()) // 2, s.width(), s.height())

    def paintEvent(self, e):
        if self.isChecked() and self._tile() and not self.icon().isNull():
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            r = self.icon_rect().adjusted(-3, -3, 3, 3)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.P.active))
            p.drawRoundedRect(r, 4, 4)
            p.end()
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self._caret_rect()
        # Only a plain chip turns amber when checked; HUD chips stay neutral
        # (an amber tile behind the icon, or an inset).
        on_amber = self.isChecked() and self.objectName() != "HudChip"
        color = QColor(theme.P.active_ink if on_amber else theme.P.ink_muted)
        if not self.isEnabled():
            color = QColor(theme.P.ink_disabled)
        if self._split:
            p.setPen(QPen(QColor(theme.P.active_ink if on_amber else theme.P.border_strong
                             if self.isChecked() else theme.P.border), 1))
            x = r.left() - 0.5
            p.drawLine(QPointF(x, 6), QPointF(x, self.height() - 6))
        paint_caret(p, r.center(), color)
        p.end()


def paint_caret(painter, center, color):
    """The understated dropdown caret of chips and pickers."""
    pen = QPen(QColor(color), 1.2)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    cx, cy = center.x(), center.y()
    painter.drawPolyline([QPointF(cx - 4, cy - 2), QPointF(cx, cy + 2), QPointF(cx + 4, cy - 2)])


class DotSlider(QSlider):
    """A QSlider drawn as a dot track: Qt's slider in every behavior
    (continuous value, drag, keys, wheel, page steps, accessibility), only
    the painting changes. Horizontal only."""

    def __init__(self, orientation=Qt.Orientation.Horizontal, parent=None):
        super().__init__(orientation, parent)
        self.setMinimumHeight(20)
        self.setMouseTracking(True)
        self._hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    # The pointer follows the painted track exactly (not the native style's
    # handle metrics): press anywhere to put the value there, drag to move
    # it. Keys and the wheel stay QSlider's.
    def _set_from(self, x):
        left, right = 6.0, self.width() - 6.0
        t = max(0.0, min(1.0, (x - left) / max(1.0, right - left)))
        self.setValue(round(self.minimum() + t * (self.maximum() - self.minimum())))

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(e)
        self.setSliderDown(True)
        self._set_from(e.position().x())
        e.accept()

    def mouseMoveEvent(self, e):
        if self.isSliderDown():
            self._set_from(e.position().x())
            e.accept()
        else:
            super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.isSliderDown():
            self.setSliderDown(False)
            e.accept()
        else:
            super().mouseReleaseEvent(e)

    def paintEvent(self, e):
        pal = theme.P
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        left, right = 6.0, self.width() - 6.0
        cy = self.height() / 2
        span = max(1, self.maximum() - self.minimum())
        x = left + (right - left) * (self.value() - self.minimum()) / span
        enabled = self.isEnabled()
        ink = QColor(pal.ink if enabled else pal.ink_disabled)
        rest = QColor(pal.border_strong if enabled else pal.ink_disabled)
        p.setPen(Qt.PenStyle.NoPen)
        d = left
        while d <= right + 0.01:
            filled = d <= x
            p.setBrush(ink if filled else rest)
            r = 1.25 if filled else 0.95
            p.drawEllipse(QPointF(d, cy), r, r)
            d += 4.0
        k = 5.6 if (self._hover or self.isSliderDown()) and enabled else 5.0
        p.setPen(QPen(ink, 1.6))
        p.setBrush(QColor(pal.surface))
        p.drawEllipse(QPointF(x, cy), k, k)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ink)
        p.drawEllipse(QPointF(x, cy), 1.6, 1.6)
        if self.hasFocus():
            p.setPen(QPen(QColor(pal.focus), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(x, cy), k + 2.5, k + 2.5)
        p.end()


class _DotSep(QWidget):
    """A column of small dots between groups of controls."""

    def paintEvent(self, e):
        p = QPainter(self)
        theme.paint_dot_rule(p, QRectF(self.rect()).adjusted(0, 2, 0, -2), vertical=True, radius=0.75)
        p.end()


def vsep(parent, height=None):
    """A thin vertical divider between groups of controls: a dot column."""
    line = _DotSep(parent)
    line.setObjectName("Sep")
    line.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    line.setFixedSize(1, height or 28)   # as wide as the hairline it replaces: layouts are unchanged
    line.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
    return line


def face(family, weight=400, px=13):
    """A QFont for one bundled face at a pixel size."""
    font = QFont(family)
    font.setPixelSize(px)
    font.setWeight(QFont.Weight(int(weight)))
    return font


class FontCombo(QComboBox):
    """A compact font or weight picker whose entries are drawn in their own
    face. The closed box shows the current face too."""

    ROW_PX = 15

    def __init__(self, width, parent=None):
        super().__init__(parent)
        self.setObjectName("FontPick")
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedWidth(width)
        self.setView(QListView(self))
        self.setMaxVisibleItems(10)

    def showPopup(self):
        # The list is as wide as its widest name, not the compact box.
        view = self.view()
        view.setMinimumWidth(max(self.width(), view.sizeHintForColumn(0) + 32))
        super().showPopup()

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = theme.P.ink_muted if self.isEnabled() else theme.P.ink_disabled
        paint_caret(p, QPointF(self.width() - 11, self.height() / 2), color)
        p.end()

    def add_face(self, label, family, weight, data=None):
        self.addItem(label, data)
        self.setItemData(self.count() - 1, face(family, weight, self.ROW_PX), Qt.ItemDataRole.FontRole)

    def show_face(self, family, weight):
        """Draw the closed box in `family` at `weight`. A widget's own style
        sheet wins over the toolbar's font rule."""
        self.setStyleSheet(f'QComboBox#FontPick {{ font-family: "{family}"; font-size: 13px; font-weight: {int(weight)}; }}')
