"""The lab window: category navigation, the page area over a choice of
backgrounds, and reload.

Reload (F5, or automatically when a source file changes) restarts the
lab process on the same page, size and background. A fresh process is
the only reload that is always right: style sheets, icons and constants
are computed at import, and widgets hold references to the old classes.
"""

import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
                               QScrollArea, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from crit_overlay import constants as C
from crit_overlay import icons, theme
from crit_overlay.ui_widgets import HatchRule

from .pages import PAGES
from .sandbox import Sandbox, sample_image

ROOT = Path(__file__).resolve().parent.parent
WATCHED = (ROOT / "crit_overlay", ROOT / "ui_lab")
BACKGROUNDS = ("Mockup", "Surface", "Dark", "Artwork")


def lab_style(p=None):
    p = p or theme.P
    return f"""
    QWidget#LabRoot {{ background: {p.surface}; font-family: {theme.FONT_STACK}; font-size: {theme.T.body_px}px;
                       color: {p.ink}; }}
    QListWidget#LabNav {{ background: {p.surface}; border: none; border-right: 1px solid {p.border};
                          padding: 8px 6px; outline: 0; }}
    QListWidget#LabNav::item {{ padding: 6px 10px; border-radius: {theme.M.radius_chip}px; color: {p.ink}; }}
    QListWidget#LabNav::item:hover {{ background: {p.ink_rgba(p.hover_a)}; }}
    QListWidget#LabNav::item:selected {{ background: {p.active}; color: {p.active_ink}; }}
    QListWidget#LabNav::item:disabled {{ color: {p.ink_subtle}; font-size: 10px; font-weight: 600;
                                        letter-spacing: 1px; padding-top: 12px; }}
    QWidget#LabBar {{ background: {p.surface}; border-bottom: 1px solid {p.border}; }}
    QLabel#LabTitle {{ font-size: {theme.T.heading_px}px; font-weight: 600; }}
    QLabel#LabMeta {{ font-size: {theme.T.meta_px}px; color: {p.ink_muted}; letter-spacing: 0.3px; }}
    QToolButton#LabButton {{ border: 1px solid {p.border}; border-radius: {theme.M.radius_chip}px;
                             padding: 4px 10px; background: {p.surface}; }}
    QToolButton#LabButton:hover {{ background: {p.surface_alt}; border-color: {p.border_strong}; }}
    QToolButton#LabButton:checked {{ background: {p.surface_inset}; border-color: {p.border_strong}; }}
    QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
    QLabel#LabPageTitle {{ font-size: 20px; font-weight: 600; color: {p.ink}; }}
    QLabel#LabBlurb {{ color: {p.ink_muted}; }}
    QLabel#LabCaption {{ color: {p.ink_muted}; font-size: {theme.T.caption_px}px; }}
"""


class Backdrop(QWidget):
    """What the pages sit on: the mockup's grey, the surface, dark, or a
    sample artwork (chrome over an image, as in use)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mode = "Mockup"
        self._art = None

    def set_mode(self, mode):
        self.mode = mode
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        if self.mode == "Artwork":
            if self._art is None:
                self._art = sample_image(1600, 1000)
            src = QRectF(self._art.rect())
            scale = max(self.width() / src.width(), self.height() / src.height())
            p.drawImage(QRectF(0, 0, src.width() * scale, src.height() * scale), self._art, src)
        else:
            p.fillRect(self.rect(), QColor({"Mockup": "#c4c4c4", "Surface": theme.P.surface_alt,
                                            "Dark": "#1e1e1e"}[self.mode]))
        p.end()


class LabWindow(QMainWindow):
    def __init__(self, page=0, background="Mockup", auto=False):
        super().__init__()
        self.setWindowTitle("CritOverlay UI Lab")
        self.setWindowIcon(icons.build_icon("settings"))
        self.sandbox = Sandbox()
        self.pages = [None] * len(PAGES)

        root = QWidget(self)
        root.setObjectName("LabRoot")
        root.setStyleSheet(lab_style())
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._bar(background, auto))
        body = QHBoxLayout()
        body.setSpacing(0)
        v.addLayout(body, 1)

        self.nav = QListWidget(root)
        self.nav.setObjectName("LabNav")
        self.nav.setFixedWidth(210)
        group = None
        self._rows = []
        for i, cls in enumerate(PAGES):
            if cls.group != group:
                group = cls.group
                head = QListWidgetItem(group.upper())
                head.setFlags(Qt.ItemFlag.NoItemFlags)
                self.nav.addItem(head)
            item = QListWidgetItem(cls.title)
            item.setData(Qt.ItemDataRole.UserRole, i)
            self.nav.addItem(item)
            self._rows.append(item)
        self.nav.currentItemChanged.connect(lambda item, _old: item and self.show_page(
            item.data(Qt.ItemDataRole.UserRole)))
        body.addWidget(self.nav)

        self.backdrop = Backdrop(root)
        self.backdrop.set_mode(background)
        b = QVBoxLayout(self.backdrop)
        b.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget(self.backdrop)
        b.addWidget(self.stack)
        body.addWidget(self.backdrop, 1)
        for i in range(len(PAGES)):
            area = QScrollArea(self.stack)
            area.setWidgetResizable(True)
            area.viewport().setAutoFillBackground(False)
            self.stack.addWidget(area)

        QShortcut(QKeySequence("F5"), self, activated=self.reload)
        QShortcut(QKeySequence("Ctrl+R"), self, activated=self.reload)
        self._watcher = QFileSystemWatcher(self)
        self._reload_timer = QTimer(self, singleShot=True, interval=350, timeout=self.reload)
        self._watcher.fileChanged.connect(self._source_changed)
        self._watcher.directoryChanged.connect(self._source_changed)
        self.auto.setChecked(auto)
        self.nav.setCurrentItem(self._rows[max(0, min(page, len(PAGES) - 1))])

    def _bar(self, background, auto):
        bar = QWidget(self)
        bar.setObjectName("LabBar")
        h = QHBoxLayout(bar)
        h.setContentsMargins(16, 10, 16, 10)
        h.setSpacing(12)
        mark = QLabel(bar)
        mark.setPixmap(theme.logo_pixmap(15, 3.0, mark=True))
        mark.setFixedSize(*theme.logo_size(15, mark=True))
        h.addWidget(mark)
        title = QLabel("CritOverlay /  UI Lab", bar)
        title.setObjectName("LabTitle")
        h.addWidget(title)
        h.addWidget(HatchRule(bar, 6), 1, Qt.AlignmentFlag.AlignVCenter)
        for name in BACKGROUNDS:
            b = QToolButton(bar)
            b.setObjectName("LabButton")
            b.setText(name)
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setChecked(name == background)
            b.clicked.connect(lambda checked=False, n=name: self.backdrop.set_mode(n))
            h.addWidget(b)
        h.addSpacing(8)
        self.auto = QCheckBox("Auto reload", bar)
        self.auto.setToolTip("Reload when a file in crit_overlay or ui_lab is saved")
        self.auto.toggled.connect(self._watch)
        h.addWidget(self.auto)
        reload = QToolButton(bar)
        reload.setObjectName("LabButton")
        reload.setText("Reload  F5")
        reload.setToolTip("Restart the lab from source on this page")
        reload.clicked.connect(self.reload)
        h.addWidget(reload)
        meta = QLabel(f"DEV / LAB   v{C.APP_VERSION}", bar)
        meta.setObjectName("LabMeta")
        h.addWidget(meta)
        return bar

    def show_page(self, index):
        area = self.stack.widget(index)
        if self.pages[index] is None:
            self.pages[index] = PAGES[index](self.sandbox)
            area.setWidget(self.pages[index])
        self.stack.setCurrentIndex(index)
        self.pages[index].shown()

    # -- reload -------------------------------------------------------------------------

    def _watch(self, on):
        files = [str(f) for d in WATCHED for f in d.glob("*.py")]
        dirs = [str(d) for d in WATCHED]
        if on:
            self._watcher.addPaths(files + dirs)
        elif self._watcher.files() or self._watcher.directories():
            self._watcher.removePaths(self._watcher.files() + self._watcher.directories())

    def _source_changed(self, _path):
        if self.auto.isChecked():
            self._reload_timer.start()  # editors save in bursts

    def reload(self):
        g = self.geometry()
        args = [sys.executable, "-m", "ui_lab", "--page", str(self.stack.currentIndex()),
                "--background", self.backdrop.mode, "--geometry", f"{g.x()},{g.y()},{g.width()},{g.height()}"]
        if self.auto.isChecked():
            args.append("--auto")
        subprocess.Popen(args, cwd=str(ROOT))
        self.close()

    def closeEvent(self, e):
        self.sandbox.close()
        super().closeEvent(e)
