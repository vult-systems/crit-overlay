"""The lab window: category navigation, the page area over a choice of
backgrounds, and reload.

Reload (F5, or automatically when a source file changes) restarts the
lab process on the same page, size, background, width and appearance. A
fresh process is the only reload that is always right: widgets hold
references to the old classes. Appearance switches live, through the
app's own Preferences path (Overlay._set_appearance).

Screenshot (Ctrl+Shift+S) saves the whole current page, on its background,
as a PNG under Pictures\\CritOverlay UI Lab and copies it to the clipboard.
"""

import re
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QPoint, QPointF, QRectF, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow,
                               QScrollArea, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from crit_overlay import constants as C
from crit_overlay import icons, theme
from crit_overlay.ui_widgets import HatchRule, paint_caret

from .pages import PAGES
from .sandbox import WIDTHS, Sandbox, sample_image

ROOT = Path(__file__).resolve().parent.parent
WATCHED = (ROOT / "crit_overlay", ROOT / "ui_lab")
BACKGROUNDS = ("Mockup", "Surface", "Dark", "Artwork")
REFRESH_MS = 300  # how often the open page re-reads the sandbox state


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
    QLabel#LabTitle {{ font-size: {theme.T.heading_px}px; font-weight: 600; color: {p.ink}; }}
    QLabel#LabMeta {{ font-size: {theme.T.meta_px}px; color: {p.ink_muted}; letter-spacing: 0.3px; }}
    QToolButton#LabButton {{ border: 1px solid {p.border}; border-radius: {theme.M.radius_chip}px;
                             padding: 4px 10px; background: {p.surface}; color: {p.ink}; }}
    QCheckBox {{ color: {p.ink}; }}
    QToolButton#LabButton:hover {{ background: {p.surface_alt}; border-color: {p.border_strong}; }}
    QToolButton#LabButton:checked {{ background: {p.surface_inset}; border-color: {p.border_strong}; }}
    QWidget#LabSeg {{ background: {p.surface_inset}; border: 1px solid {p.border};
                      border-radius: {theme.M.radius_chip + 1}px; }}
    QToolButton#LabSegButton {{ border: none; border-radius: {theme.M.radius_chip}px; padding: 3px 10px;
                                background: transparent; color: {p.ink_muted}; }}
    QToolButton#LabSegButton:hover {{ background: {p.ink_rgba(p.hover_a)}; color: {p.ink}; }}
    QToolButton#LabSegButton:checked {{ background: {p.active}; color: {p.active_ink}; font-weight: 600; }}
    QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
    QLabel#LabPageTitle {{ font-size: 20px; font-weight: 600; color: {p.ink}; }}
    QLabel#LabBlurb {{ color: {p.ink_muted}; }}
    QLabel#LabCaption {{ color: {p.ink_muted}; font-size: {theme.T.caption_px}px; }}
    QComboBox#LabCombo {{ padding: 3px 24px 3px 8px; border-radius: {theme.M.radius_chip}px; }}
    QComboBox#LabCombo::drop-down {{ border: none; width: 20px; }}
    QComboBox#LabCombo::down-arrow {{ image: none; width: 0px; height: 0px; }}
    QStatusBar {{ background: {p.surface}; color: {p.ink_muted}; border-top: 1px solid {p.border}; }}
""" + theme.field_style(p)


class LabCombo(QComboBox):
    """A combo box with the chrome's own caret (as the font list draws)."""

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        paint_caret(p, QPointF(self.width() - 12, self.height() / 2), QColor(theme.P.ink_muted))
        p.end()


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

    def paint(self, p, rect):
        """The background over `rect` (also used for screenshots)."""
        if self.mode == "Artwork":
            if self._art is None:
                self._art = sample_image(1600, 1000)
            src = QRectF(self._art.rect())
            scale = max(rect.width() / src.width(), rect.height() / src.height())
            p.drawImage(QRectF(0, 0, src.width() * scale, src.height() * scale), self._art, src)
        else:
            # The mockup's grey has a graphite counterpart, so page text
            # (in the palette's ink) stays readable in either appearance.
            mockup = "#c4c4c4" if theme.P.name == "light" else "#38383b"
            p.fillRect(rect, QColor({"Mockup": mockup, "Surface": theme.P.surface_alt,
                                     "Dark": "#1e1e1e"}[self.mode]))

    def paintEvent(self, e):
        p = QPainter(self)
        self.paint(p, self.rect())
        p.end()


class LabWindow(QMainWindow):
    def __init__(self, page=0, background="Mockup", auto=False, width=None, appearance="light"):
        super().__init__()
        self.setWindowTitle("CritOverlay UI Lab")
        # First: the sandbox's overlay sets the palette everything else is built from.
        self.sandbox = Sandbox(appearance)
        self.appearance = self.sandbox.overlay.appearance
        self.setWindowIcon(icons.build_icon("settings"))
        self.pages = [None] * len(PAGES)
        self._width = width

        root = QWidget(self)
        root.setObjectName("LabRoot")
        theme.style(root, lab_style)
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
        QShortcut(QKeySequence("Ctrl+Shift+S"), self, activated=self.screenshot)
        self._refresh_timer = QTimer(self, interval=REFRESH_MS, timeout=self._refresh)
        self._refresh_timer.start()
        if width is not None:
            self.sandbox.set_width(width)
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
        theme.bind(mark, lambda w: w.setPixmap(theme.logo_pixmap(15, 3.0, mark=True)))
        mark.setFixedSize(*theme.logo_size(15, mark=True))
        h.addWidget(mark)
        title = QLabel("CritOverlay /  UI Lab", bar)
        title.setObjectName("LabTitle")
        h.addWidget(title)
        h.addWidget(HatchRule(bar, 6), 1, Qt.AlignmentFlag.AlignVCenter)
        h.addWidget(self._segmented(bar, BACKGROUNDS, background, self.backdrop_mode,
                                    lambda n: f"Show the components on the {n.lower()} background"))
        # Appearance: switched live, as Preferences does in the app.
        self.appearance_buttons = self._segmented(
            bar, theme.APPEARANCES, self.appearance, self._set_appearance,
            lambda n: "Follow the Windows app mode" if n == "system" else f"Show the {n} appearance").buttons
        h.addWidget(self.appearance_buttons["light"].parentWidget())
        self.widths = LabCombo(bar)
        self.widths.setObjectName("LabCombo")
        self.widths.setToolTip("Lay out the toolbar and Canvas HUD as on a monitor this wide (logical px)")
        for value, label in WIDTHS:
            self.widths.addItem(label, value)
        self.widths.setCurrentIndex(max(0, self.widths.findData(self._width)))
        self.widths.currentIndexChanged.connect(lambda i: self._set_width(self.widths.itemData(i)))
        h.addWidget(self.widths)
        shot = QToolButton(bar)
        shot.setObjectName("LabButton")
        shot.setText("Screenshot")
        shot.setToolTip("Save this page as a PNG and copy it (Ctrl+Shift+S)")
        shot.clicked.connect(self.screenshot)
        h.addWidget(shot)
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

    def _segmented(self, parent, names, current, on_pick, tip):
        """One choice from a few: an inset group whose selection is amber,
        as the app marks what's active."""
        group = QWidget(parent)
        group.setObjectName("LabSeg")
        group.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        h = QHBoxLayout(group)
        h.setContentsMargins(2, 2, 2, 2)
        h.setSpacing(2)
        group.buttons = {}
        for name in names:
            b = QToolButton(group)
            b.setObjectName("LabSegButton")
            b.setText(name.capitalize())
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setChecked(name == current)
            b.setToolTip(tip(name))
            b.clicked.connect(lambda checked=False, n=name: on_pick(n))
            h.addWidget(b)
            group.buttons[name] = b
        return group

    def backdrop_mode(self, mode):
        self.backdrop.set_mode(mode)

    def show_page(self, index):
        area = self.stack.widget(index)
        if self.pages[index] is None:
            self.pages[index] = PAGES[index](self.sandbox)
            area.setWidget(self.pages[index])
        self.stack.setCurrentIndex(index)
        self.pages[index].shown()
        self.pages[index].refresh()

    def current_page(self):
        return self.pages[self.stack.currentIndex()]

    def _refresh(self):
        page = self.current_page()
        # Not while a button is held: a scrub or drag is still changing state.
        if page is not None and self.isVisible() and QGuiApplication.mouseButtons() == Qt.MouseButton.NoButton:
            page.refresh()

    def _set_width(self, width):
        self._width = width
        self.sandbox.set_width(width)
        page = self.current_page()
        if page is not None:
            page.shown()
            page.refresh()

    # -- screenshot -----------------------------------------------------------------------

    def screenshot(self):
        """The whole current page (not just what is scrolled into view) on
        its background, at the screen's scale: saved and copied."""
        page = self.current_page()
        if page is None:
            return None
        dpr = self.devicePixelRatioF()
        pm = QPixmap(round(page.width() * dpr), round(page.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        p = QPainter(pm)
        self.backdrop.paint(p, page.rect())
        page.render(p, QPoint())
        p.end()
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)) \
            / "CritOverlay UI Lab"
        folder.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", page.title.lower()).strip("-")
        width = f"-{self._width}" if self._width else ""
        path = folder / f"{slug}-{self.backdrop.mode.lower()}{width}-{time.strftime('%Y%m%d-%H%M%S')}.png"
        if not pm.save(str(path)):
            self.statusBar().showMessage(f"Couldn't save {path}", 8000)
            return None
        QGuiApplication.clipboard().setPixmap(pm)
        self.statusBar().showMessage(f"Saved and copied: {path}", 8000)
        return path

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

    def _set_appearance(self, name):
        """Switch live, through the app's own Preferences path."""
        self.appearance = name
        self.sandbox.overlay._set_appearance(name)
        self.appearance_buttons[name].setChecked(True)
        page = self.current_page()
        if page is not None:
            page.refresh()

    def reload(self, appearance=None):
        g = self.geometry()
        args = [sys.executable, "-m", "ui_lab", "--page", str(self.stack.currentIndex()),
                "--background", self.backdrop.mode, "--geometry", f"{g.x()},{g.y()},{g.width()},{g.height()}",
                "--appearance", appearance or self.appearance]
        if self.auto.isChecked():
            args.append("--auto")
        if self._width:
            args += ["--width", str(self._width)]
        subprocess.Popen(args, cwd=str(ROOT))
        self.close()

    def closeEvent(self, e):
        self.sandbox.close()
        super().closeEvent(e)
