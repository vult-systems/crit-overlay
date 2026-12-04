"""The sample state the lab's widgets run against.

One real Overlay, never shown, with its settings in a temporary file. Its
toolbar and Canvas HUD are borrowed into lab pages (claim()), and its
methods drive them, so every state shown is one the app can reach.
"""

import tempfile
from pathlib import Path
from unittest import mock

from PySide6.QtCore import QPointF, QRect, QRectF, QSettings, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPixmap, QRadialGradient
from crit_overlay import crit_kinds
from crit_overlay import library as library_mod
from crit_overlay import library_builtin
from crit_overlay import overlay as overlay_module
from crit_overlay import ui_widgets
from crit_overlay.capture import Capture
from crit_overlay.config import AppConfig

MODES = ("select", "brush", "eraser", "rect", "ellipse", "lasso", "line", "arrow", "text", "marker", "spotlight",
         "callout")
# The Crit Library instruments, in the library's order.
KIT_MODES = tuple(crit_kinds.ORDER)

# Simulated monitor widths (logical px) for constrained layouts. None is
# the real monitor the lab runs on.
WIDTHS = (
    (None, "Monitor"),
    (2560, "2560  ·  1440p 100%"),
    (1920, "1920  ·  1080p 100%"),
    (1536, "1536  ·  1080p 125%"),
    (1280, "1280  ·  1080p 150%"),
    (1024, "1024  ·  projector"),
    (960, "960  ·  1080p 200%"),
    (768, "768  ·  1080p 250%"),
)


class Sandbox:
    def __init__(self, appearance="light"):
        self._tmp = tempfile.TemporaryDirectory(prefix="crit-ui-lab-")
        settings = Path(self._tmp.name) / "settings.ini"
        # The appearance goes in through the settings file, so the overlay
        # applies it exactly as the app does at startup.
        ini = QSettings(str(settings), QSettings.Format.IniFormat)
        ini.setValue("ui/appearance", appearance)
        ini.sync()
        with mock.patch.object(overlay_module, "AppConfig", lambda: AppConfig(settings)):
            o = self.overlay = overlay_module.Overlay(screen_mode="primary")
        # The overlay is never shown: keep it from placing its chrome on a
        # monitor while its toolbar and HUD live in lab pages.
        for name in ("_place_chrome", "_place_canvas_strip", "_position_toast", "_position_pass_through_badge"):
            setattr(o, name, lambda *a, **k: None)
        o._settings_save_timer.stop()
        # The lab's own Crit Library, so presets and disciplines saved here
        # stay out of the user's library.
        o._library = library_mod.Library(library_builtin.ENTRIES, Path(self._tmp.name) / "Library")
        self.width = None
        self._monitor_rect = o._anchor_local_rect

    # -- simulated monitor width ------------------------------------------------------------

    def set_width(self, width):
        """Fit the toolbar and HUD as on a monitor `width` logical px wide
        (None: the real one), through the app's own fitting."""
        self.width = width
        o = self.overlay
        if width is None:
            o.__dict__.pop("_anchor_local_rect", None)
        else:
            o._anchor_local_rect = lambda: QRect(0, 0, width, round(width * 10 / 16))
        o._fit_panel_width()
        o._sync_canvas_strip()

    def monitor_width(self):
        return self.width or self._monitor_rect().width()

    # -- sample state ---------------------------------------------------------------

    def set_mode(self, mode):
        self.overlay._set_mode(mode)

    def set_capture(self, on):
        o = self.overlay
        if on and o.capture is None:
            pm = QPixmap.fromImage(sample_image())  # captures hold a pixmap, as grabWindow returns
            o._enter_capture(Capture(pm, QRect(0, 0, 960, 600)))
        elif not on and o.capture is not None:
            o.set_region(None)
        o._sync_canvas_strip()

    # -- borrowing widgets ------------------------------------------------------------

    @staticmethod
    def claim(widget, host_layout, *args):
        """Move a live production widget (the toolbar, the HUD) into a lab
        page's layout. Pages call this when shown, so each widget lives in
        whichever page is open."""
        if widget.parentWidget() is not host_layout.parentWidget():
            widget.setParent(host_layout.parentWidget())
        if host_layout.indexOf(widget) < 0:
            host_layout.addWidget(widget, *args)
        widget.show()

    def close(self):
        self.overlay._settings_save_timer.stop()
        self.overlay._pass_through_badge.close()
        self.overlay.deleteLater()
        self._tmp.cleanup()


def embed(frame, parent):
    """Show a floating panel (a PanelFrame) inside a page instead of as a
    tool window: no popup behaviour, and picks don't close it."""
    ui_widgets._panels.discard(frame)
    frame.removeEventFilter(ui_widgets._filter)
    frame.setParent(parent, Qt.WindowType.Widget)
    frame.close = lambda: False  # pickers close themselves after a pick
    frame.show()
    return frame


def fresh(overlay, build):
    """Build a second copy of a panel the overlay builds for itself (More
    menu, Preferences) without the overlay losing its own references."""
    before = dict(overlay.__dict__)
    widget = build()
    for key, value in before.items():
        if overlay.__dict__.get(key) is not value:
            setattr(overlay, key, value)
    return widget


def sample_image(w=960, h=600, dpr=1.0):
    """An original stand-in artwork: a warm-cool gradient study with simple
    forms, so view modes, guides and the backdrop have something to act on."""
    img = QImage(round(w * dpr), round(h * dpr), QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(dpr)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    sky = QLinearGradient(0, 0, 0, h)
    sky.setColorAt(0, QColor("#2c3e57"))
    sky.setColorAt(0.6, QColor("#c98d63"))
    sky.setColorAt(1, QColor("#f1d9b5"))
    p.fillRect(QRectF(0, 0, w, h), sky)
    sun = QRadialGradient(QPointF(w * 0.68, h * 0.42), h * 0.25)
    sun.setColorAt(0, QColor(255, 236, 190, 255))
    sun.setColorAt(1, QColor(255, 236, 190, 0))
    p.fillRect(QRectF(0, 0, w, h), sun)
    p.setPen(Qt.PenStyle.NoPen)
    for i, (x, y, r, c) in enumerate(((0.22, 0.78, 0.30, "#3b2f3a"), (0.55, 0.88, 0.38, "#4a3b42"),
                                       (0.86, 0.82, 0.26, "#2f2830"))):
        p.setBrush(QColor(c))
        p.drawEllipse(QPointF(w * x, h * y), w * r, h * r * 0.9)
    p.end()
    return img

