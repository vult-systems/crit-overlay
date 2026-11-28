"""The Canvas HUD: controls for the canvas itself, docked under a capture.

The main toolbar holds the creative tools and the selected tool's
properties; the More menu holds application commands. What belongs to the
canvas sits here, next to the canvas it changes:

- Margin: the band around the image for written notes, saved with it. On
  or off, linked width or one width per side, any color, opacity, Reset.
  Hovering here also shows the margin's edge handles (Overlay).
- Backdrop: a wash over the image so notes stand out on busy pages. Off,
  white or black, and its strength. Shown even with no margin, and on the
  full monitor (with nothing else to dock to, the HUD sits at the bottom).

A child widget of the overlay, like the toolbar: no separate window, so it
never takes focus or pen input away from the canvas, and it hides with the
rest of the interface.
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from . import constants as C
from . import icons
from .color_popup import swatch_icon
from .ui_widgets import percent_field, px_field

_SIDE_CAPTION = {"top": "Top", "right": "Right", "bottom": "Bottom", "left": "Left"}


class CanvasStrip(QFrame):
    ROW = 32
    HEIGHT = 2 * ROW + 2 + 8  # both rows; the capture fit keeps room for it

    def __init__(self, overlay):
        super().__init__(overlay)
        self._overlay = overlay
        self.setObjectName("Toolbar")
        self.setStyleSheet(C.TOOLBAR_STYLE + C.FIELD_STYLE)
        v = QVBoxLayout(self)
        v.setContentsMargins(6, 4, 6, 4)
        v.setSpacing(2)

        def row():
            w = QWidget(self)
            w.setFixedHeight(self.ROW)
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(4)
            v.addWidget(w)
            return w, h

        # -- margin ---------------------------------------------------------
        self.margin_row, h = row()
        # Says its state in words: a checked button alone didn't read as an
        # on/off switch (#13).
        self.toggle = QToolButton(self)
        self.toggle.setObjectName("Chip")
        self.toggle.setCheckable(True)
        self.toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.toggle.setIcon(icons.build_icon("margin"))
        self.toggle.setIconSize(QSize(16, 16))
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setFixedWidth(104)
        self.toggle.toggled.connect(overlay.set_margin_enabled)
        overlay._hoverable(self.toggle, "Margin: a band around the image for notes, saved with it")
        h.addWidget(self.toggle)

        self.link_btn = QToolButton(self)
        self.link_btn.setCheckable(True)
        self.link_btn.setAutoRaise(True)
        self.link_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.link_btn.setIconSize(QSize(16, 16))
        self.link_btn.toggled.connect(overlay.set_margin_linked)
        overlay._hoverable(self.link_btn, "Linked: one width for every side. Unlinked: each side on its own")
        h.addWidget(self.link_btn)

        self.size_field = px_field("Width", C.MARGIN_MIN_SIZE, C.MARGIN_MAX_SIZE,
                                   "Margin width, all sides: drag, scroll or click", self)
        self.size_field.valueChanged.connect(overlay.set_margin_size)
        h.addWidget(self.size_field)
        self.side_fields = {}
        for side in C.MARGIN_SIDES:
            f = px_field(_SIDE_CAPTION[side], C.MARGIN_SIDE_MIN, C.MARGIN_MAX_SIZE,
                         f"{_SIDE_CAPTION[side]} margin: drag, scroll or click", self, width=94)
            f.valueChanged.connect(lambda value, s=side: overlay.set_margin_side(s, value))
            h.addWidget(f)
            self.side_fields[side] = f

        self.color_btn = QToolButton(self)
        self.color_btn.setObjectName("Swatch")
        self.color_btn.setIconSize(QSize(20, 20))
        self.color_btn.setAutoRaise(True)
        self.color_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.color_btn.clicked.connect(lambda: overlay._show_margin_color_popup(self.color_btn))
        overlay._hoverable(self.color_btn, "Margin color: any color, HEX, recent, favorites")
        h.addWidget(self.color_btn)

        self.opacity_field = percent_field("Opacity", 10, 100, "Margin opacity on screen (saved solid)", self)
        self.opacity_field.setFixedWidth(104)
        self.opacity_field.valueChanged.connect(lambda v: overlay.set_margin_opacity(v / 100.0))
        h.addWidget(self.opacity_field)

        self.reset_btn = QToolButton(self)
        self.reset_btn.setObjectName("Link")
        self.reset_btn.setText("Reset")
        self.reset_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.reset_btn.clicked.connect(overlay.reset_margin)
        overlay._hoverable(self.reset_btn, "Default margin: linked width, white, opaque")
        h.addWidget(self.reset_btn)
        h.addStretch(1)

        # -- backdrop -------------------------------------------------------
        self.backdrop_row, h = row()
        cap = QLabel("Backdrop", self)
        cap.setObjectName("HudCaption")
        cap.setFixedWidth(104)
        cap.setToolTip("A wash over the image so notes stand out (not the margin)")
        h.addWidget(cap)
        self.backdrop_btns = {}
        for value, label in ((None, "Off"), ("white", "White"), ("black", "Black")):
            b = QToolButton(self)
            b.setObjectName("Seg")
            b.setText(label)
            b.setCheckable(True)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setIcon(overlay._backdrop_icon(value))
            b.setIconSize(QSize(14, 14))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            b.clicked.connect(lambda checked=False, val=value: overlay._set_backdrop(val))
            overlay._hoverable(b, f"Backdrop: {label.lower()}")
            h.addWidget(b)
            self.backdrop_btns[value] = b
        self.backdrop_opacity_field = percent_field("Strength", 10, 100, "Backdrop strength", self)
        self.backdrop_opacity_field.setFixedWidth(104)
        self.backdrop_opacity_field.valueChanged.connect(overlay._set_backdrop_opacity)
        h.addWidget(self.backdrop_opacity_field)
        h.addStretch(1)
        self.sync()

    # Hovering the HUD shows the margin's edge handles.
    def enterEvent(self, event):
        self._overlay._set_hud_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._overlay._set_hud_hover(False)
        super().leaveEvent(event)

    def sync(self):
        """Show the overlay's current canvas settings (they also change by
        handle, hotkey, Reset and loaded settings)."""
        o = self._overlay
        has_area = o.capture is not None or o.region is not None
        widgets = (self.toggle, self.link_btn, self.size_field, self.opacity_field, self.backdrop_opacity_field,
                   *self.side_fields.values(), *self.backdrop_btns.values())
        for w in widgets:
            w.blockSignals(True)
        self.margin_row.setVisible(has_area)
        self.toggle.setChecked(o.margin_enabled)
        self.toggle.setText("Margin on" if o.margin_enabled else "Margin off")
        self.link_btn.setChecked(o.margin_linked)
        self.link_btn.setIcon(icons.build_icon("link" if o.margin_linked else "unlink"))
        self.size_field.setVisible(o.margin_linked)
        self.size_field.setValue(max(o.margins), emit=False)
        for side, f in zip(C.MARGIN_SIDES, o.margins):
            self.side_fields[side].setVisible(not o.margin_linked)
            self.side_fields[side].setValue(f, emit=False)
        self.color_btn.setIcon(swatch_icon(o.margin_color, 20))
        self.opacity_field.setValue(int(round(o.margin_opacity * 100)), emit=False)
        self.reset_btn.setEnabled((tuple(o.margins), o.margin_linked, o.margin_color, o.margin_opacity) !=
                                  ((C.DEFAULT_MARGIN_SIZE,) * 4, True, C.DEFAULT_MARGIN_COLOR,
                                   C.DEFAULT_MARGIN_OPACITY))
        for value, b in self.backdrop_btns.items():
            b.setChecked(value == o.backdrop)
        self.backdrop_opacity_field.setValue(int(round(o.backdrop_opacity * 100)), emit=False)
        self.backdrop_opacity_field.setEnabled(o.backdrop is not None)
        for w in widgets:
            w.blockSignals(False)
        self.setFixedHeight(self.HEIGHT if has_area else self.ROW + 8)
        self.adjustSize()
