"""The stage the showcase is filmed on: the real Overlay, run offscreen on a
fake monitor, fed a synthetic desktop and synthetic pen input.

Nothing here changes the app. Every frame is the app's own rendering
(QWidget.grab of the overlay and of its floating panels), composited over
the desktop it would sit on, exactly as Windows would show it.

    import showcase.stage as stage     # first: it picks the Qt platform
    s = stage.Stage()
    s.capture(QRect(...)); s.pen_stroke([...]); s.frame().save("x.png")
"""

import json
import math
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

# One 1440 x 900 monitor at 200%: frames come out 2880 x 1800, crisp for
# stills and downscaled for the loops.
LOGICAL_W, LOGICAL_H, DPR = 1440, 900, 2.0
_cfg = Path(tempfile.gettempdir()) / "crit-showcase-screens.json"
_cfg.write_text(json.dumps({"screens": [{
    "name": "showcase", "x": 0, "y": 0, "width": LOGICAL_W, "height": LOGICAL_H, "dpr": DPR,
    "logicalDpi": 96, "logicalBaseDpi": 96}]}))
# Qt splits platform options on ':', so pass the path relative, forward slashes.
try:
    _rel = os.path.relpath(_cfg).replace("\\", "/")
except ValueError:   # another drive
    os.chdir(_cfg.parent)
    _rel = _cfg.name
os.environ["QT_QPA_PLATFORM"] = "offscreen:configfile=" + _rel

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtGui import (QColor, QFont, QImage, QInputDevice, QLinearGradient,  # noqa: E402
                           QMouseEvent, QPainter, QPen, QPixmap, QPointingDevice,
                           QScreen, QTabletEvent)
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([sys.argv[0]])


def _destroy_windows():
    """As tests/qt_env.py: destroy leftover windows while Qt and Python are
    both alive, or the offscreen platform can crash at interpreter exit."""
    for w in app.topLevelWidgets():
        w.deleteLater()
    app.processEvents()
    app.processEvents()


import atexit  # noqa: E402

atexit.register(_destroy_windows)

from crit_overlay import overlay as overlay_module  # noqa: E402
from crit_overlay.config import AppConfig  # noqa: E402

PEN = QPointingDevice("showcase pen", 4243, QInputDevice.DeviceType.Stylus, QPointingDevice.PointerType.Pen,
                      QInputDevice.Capability.Position | QInputDevice.Capability.Pressure, 1, 2)


# -- the scene ------------------------------------------------------------------------------


def desktop(art_rect, art, title):
    """The desktop the overlay sits on: a quiet wallpaper and a neutral image
    viewer window showing the artwork at `art_rect` (logical px)."""
    img = QImage(round(LOGICAL_W * DPR), round(LOGICAL_H * DPR), QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(DPR)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    g = QLinearGradient(0, 0, LOGICAL_W, LOGICAL_H)
    g.setColorAt(0, QColor("#5b6a66"))
    g.setColorAt(1, QColor("#2b3231"))
    p.fillRect(QRectF(0, 0, LOGICAL_W, LOGICAL_H), g)
    # Viewer window around the artwork.
    win = QRectF(art_rect).adjusted(-14, -46, 14, 14)
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(14, 0, -1):   # soft shadow
        p.setBrush(QColor(0, 0, 0, 7))
        p.drawRoundedRect(win.adjusted(-i, -i + 6, i, i + 6), 10 + i, 10 + i)
    p.setBrush(QColor("#202020"))
    p.drawRoundedRect(win, 8, 8)
    p.setBrush(QColor("#2c2c2c"))
    p.drawRoundedRect(QRectF(win.x(), win.y(), win.width(), 36), 8, 8)
    p.fillRect(QRectF(win.x(), win.y() + 28, win.width(), 8), QColor("#2c2c2c"))
    f = QFont("Inter")
    f.setPixelSize(12)
    p.setFont(f)
    p.setPen(QColor("#bdbdbd"))
    p.drawText(QRectF(win.x() + 16, win.y(), 400, 36), Qt.AlignmentFlag.AlignVCenter,
               "still-life_v3_render.png")
    for k, x in enumerate((win.right() - 22, win.right() - 50, win.right() - 78)):
        p.setPen(QPen(QColor("#9a9a9a"), 1.2))
        c = QPointF(x, win.y() + 18)
        if k == 0:
            p.drawLine(c + QPointF(-5, -5), c + QPointF(5, 5))
            p.drawLine(c + QPointF(-5, 5), c + QPointF(5, -5))
        elif k == 1:
            p.drawRect(QRectF(c.x() - 5, c.y() - 5, 10, 10))
        else:
            p.drawLine(c + QPointF(-5, 0), c + QPointF(5, 0))
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    p.drawImage(QRectF(art_rect), art)
    p.end()
    return QPixmap.fromImage(img)


# -- the stage ------------------------------------------------------------------------------

class Stage:
    def __init__(self, art, art_rect, title, appearance="light"):
        """`art`: the QImage shown in the viewer at `art_rect` (logical px)."""
        self._tmp = tempfile.TemporaryDirectory(prefix="crit-showcase-")
        settings = Path(self._tmp.name) / "settings.ini"
        ini = QSettings(str(settings), QSettings.Format.IniFormat)
        ini.setValue("ui/appearance", appearance)
        ini.sync()
        self._patch = mock.patch.object(overlay_module, "AppConfig", lambda: AppConfig(settings))
        self._patch.start()
        self.art_rect = art_rect
        self.art = art
        self.desk = desktop(art_rect, art, title)
        o = self.o = overlay_module.Overlay(screen_mode="primary", select_on_show=False)
        o._settings_save_timer.stop()
        o.show_overlay()
        self.pump()

    # -- time and events ---------------------------------------------------------------------

    def pump(self, ms=0):
        """Let queued work (timers, deferred layouts) run."""
        if ms:
            done = []
            QTimer.singleShot(ms, lambda: done.append(1))
            while not done:
                app.processEvents()
        app.processEvents()
        app.processEvents()

    def _grab(self, _screen, _wid=0, x=0, y=0, w=-1, h=-1):
        if w < 0:
            pm = self.desk.copy()
        else:
            pm = self.desk.copy(round(x * DPR), round(y * DPR), math.ceil(w * DPR), math.ceil(h * DPR))
        pm.setDevicePixelRatio(DPR)
        return pm

    def grabbing(self):
        """QScreen.grabWindow returns our desktop while this is active."""
        return mock.patch.object(QScreen, "grabWindow", self._grab)

    def mouse(self, kind, x, y, mods=Qt.KeyboardModifier.NoModifier, button=Qt.MouseButton.LeftButton):
        o = self.o
        local = QPointF(x, y)
        glob = QPointF(o.mapToGlobal(QPoint(int(x), int(y))))
        etype, handler, b, bs = {
            "press": (QEvent.Type.MouseButtonPress, o.mousePressEvent, button, button),
            "move": (QEvent.Type.MouseMove, o.mouseMoveEvent, Qt.MouseButton.NoButton, button),
            "hover": (QEvent.Type.MouseMove, o.mouseMoveEvent, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton),
            "release": (QEvent.Type.MouseButtonRelease, o.mouseReleaseEvent, button, Qt.MouseButton.NoButton),
        }[kind]
        o._last_tablet_time = 0.0
        handler(QMouseEvent(etype, local, glob, b, bs, mods))

    def pen(self, kind, x, y, pressure=0.6):
        o = self.o
        etype = {"press": QEvent.Type.TabletPress, "move": QEvent.Type.TabletMove,
                 "hover": QEvent.Type.TabletMove, "release": QEvent.Type.TabletRelease}[kind]
        down = kind in ("press", "move")
        glob = QPointF(o.mapToGlobal(QPoint(int(x), int(y))))
        ev = QTabletEvent(etype, PEN, QPointF(x, y), glob, pressure if down else 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                          Qt.KeyboardModifier.NoModifier,
                          Qt.MouseButton.LeftButton if kind in ("press", "release") else Qt.MouseButton.NoButton,
                          Qt.MouseButton.LeftButton if down else Qt.MouseButton.NoButton)
        o.tabletEvent(ev)

    # -- document coordinates ------------------------------------------------------------------

    def view(self, x, y):
        """A point in the capture's image coordinates, in window coordinates."""
        return self.o.capture.transform().map(QPointF(x, y))

    # -- frames --------------------------------------------------------------------------------

    def floating(self):
        """The app's visible floating panels (pickers, critique panel, menus)."""
        o = self.o
        return [w for w in app.topLevelWidgets()
                if w is not o and w.isVisible() and w.windowType() != Qt.WindowType.Desktop
                and w.width() > 1 and w.height() > 1]

    def frame(self, desktop_pm=None, panels=True):
        """The monitor as Windows would show it: desktop, overlay, panels."""
        o = self.o
        out = QPixmap(round(LOGICAL_W * DPR), round(LOGICAL_H * DPR))
        out.setDevicePixelRatio(DPR)
        out.fill(QColor("black"))
        p = QPainter(out)
        p.drawPixmap(0, 0, desktop_pm or self.desk)
        if o.isVisible():
            p.drawPixmap(o.geometry().topLeft(), o.grab())
            if panels:
                for w in self.floating():
                    p.drawPixmap(w.geometry().topLeft(), w.grab())
        p.end()
        return out

    def close(self):
        self.o._settings_save_timer.stop()
        self.o._pass_through_badge.close()
        self.o.hide()
        self.o.deleteLater()
        self.pump()
        self._patch.stop()
        self._tmp.cleanup()
