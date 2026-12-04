import logging
import math
import os
import subprocess
import time
import weakref
from collections import deque
from datetime import datetime

from PySide6.QtCore import (QLineF, QMimeData, QPoint, QPointF, QRect, QRectF, QSize, QSizeF, Qt, QTimer, Signal,
                            QEvent)
from PySide6.QtGui import (
    QAction,
    QColor,
    QCursor,
    QFont,
    QFontMetricsF,
    QIcon,
    QGuiApplication,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPainterPathStroker,
    QPen,
    QPixmap,
    QPolygonF,
    QRegion,
    QTransform,
    QInputDevice,
    QPointingDevice,
)
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import analysis
from . import guides as guides_mod
from . import brush
from . import brushes
from . import mypaint_engine
from . import capture as capture_mod
from . import compat
from . import constants as C
from . import crit_kinds
from . import icons
from . import library as library_mod
from . import library_builtin
from . import native_windows
from . import strokes
from . import paths
from . import region as region_mod
from . import selection as sel_mod
from . import text_fonts
from . import theme
from .brush_popup import BrushPopup
from .color_popup import ColorPopup
from .config import AppConfig
from .models import CRITIQUE, SHAPES, History, Stroke, TextStyle
from .fill_popup import FillPopup, fill_icon
from .text_popup import TypographyPopup, font_chip_label, rotation_track
from .critique_popup import (CRITIQUE_NAMES, OUTLINE_RANGE, CritiquePopup, dim_field, marker_size_field, next_field,
                             outline_field, zoom_field)
from .instrument import HistoryStrip
from .native_windows import set_click_through
from .pass_through_badge import PassThroughBadge
from .canvas_strip import CanvasStrip
from .shape_popup import SHAPE_LABELS, ShapePopup
from .text_edit import TextEditor
from .ui_widgets import (ChipButton, ChromeFrame, HatchRule, vsep,
                         DotSlider, MenuRow, PanelFrame, PanelHeader, ScrubField, ToolbarGrip, close_panels,
                         percent_field, place_popup, px_field, seg_button, size_field)
from .color_popup import mixed_swatch_icon, swatch_icon
from . import brush_preview

logger = logging.getLogger(f"{C.ORG_NAME}.overlay")


# Above this many device pixels the canvas falls back to 1x resolution
# instead of matching the monitor's scale. Only reachable with
# --screens all across scaled monitors; one 4K monitor at 200% is ~8M.
_MAX_CANVAS_DEVICE_PIXELS = 48_000_000

# Consecutive pen contact events reporting exactly zero pressure before a
# device is treated as having no pressure sensor. Some drivers (and pen
# input forwarded over Remote Desktop) report 0 for the whole stroke, which
# would otherwise draw every line at minimum width.
_ZERO_PRESSURE_EVENTS = 6



def _stub(extra, variant="caliper"):
    """A stand-in stroke for reading an instrument's settings before it is
    placed (crit_kinds reads divisions from a stroke)."""
    st = Stroke(QColor(0, 0, 0), 1.0, 1.0, shape="measure")
    st.variant = variant
    st.extra = dict(extra)
    return st


class Overlay(QWidget):
    status_changed = Signal(str)
    autostart_toggled = Signal(bool)
    # Emitted when Esc or the toolbar hides the overlay to the tray, so the
    # tray can say once where it went.
    hidden_to_tray = Signal()

    def __init__(self, screen_mode="cursor", input_mode="auto", screenshot_dir=None, select_on_show=False):
        super().__init__()
        logger.debug("Overlay init start")
        # Start every show in area selection (the centered capture
        # workflow). Off for self-test and unit tests, which draw directly.
        self.select_on_show = select_on_show

        self._requested_screen_mode = screen_mode
        self._target_screen = None
        self._target_lost = False
        self._user_chose_screen = False
        self._screen_count = len(QGuiApplication.screens())
        # Display changes arrive in bursts (a projector plugging in fires
        # screenAdded, several geometryChanged and a primaryScreenChanged).
        # Handle the burst once, after it settles.
        self._screen_change_timer = QTimer(self)
        self._screen_change_timer.setSingleShot(True)
        self._screen_change_timer.timeout.connect(self._apply_screen_change)
        self._alignment_timer = QTimer(self)
        self._alignment_timer.setSingleShot(True)
        self._alignment_timer.timeout.connect(self._check_alignment)
        self._alignment_retries = 0
        self._input_mode = input_mode
        self._screenshot_dir_override = screenshot_dir
        self._last_good_screenshot_dir = None
        self._no_pressure_devices = set()
        self._zero_pressure_run = 0
        self._click_through_native_ok = None

        self._config = AppConfig()
        saved = self._config.load()
        # Preferences first (appearance included): every widget below is
        # built from them. Session state starts from fixed defaults below.
        self._apply_preferences(saved)
        theme.use_appearance(self.appearance)
        # System follows Windows' app mode while running.
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._apply_appearance)

        self.setWindowTitle(f"{C.APP_NAME} v{C.APP_VERSION}")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.history = History(C.MAX_STROKE_HISTORY)
        self.current = None
        # Live preview of the stroke being drawn: libmypaint's surface so far
        # (_feed_mypaint), composited by paintEvent at the stroke's opacity.
        self._live_layer = None
        self._live_layer_origin = None
        self._live_shape_stale = False   # the live instrument changed; render it at the next paint
        self._kit_dirty_old = None       # the window area it covered at the last move
        self._float_dirty_old = None     # the same for a dragged annotation

        self.mode = "brush"
        # The shape the toolbar's shape button selects (see _set_mode).
        self._last_shape = "rect"
        # Critique tools (session settings; see models.CRITIQUE).
        self._last_critique = CRITIQUE[0]   # detail callout on a fresh start
        self._critique_popup = None
        self._reset_critique_settings()
        self._last_made = None  # the annotation just made: its tool's settings edit it until another tool is picked
        self._shape_popup = None
        # Unconstrained drag end of the shape being drawn, so pressing or
        # releasing Shift mid-drag can re-apply the constraint.
        self._shape_raw_end = None
        # Text tool. _text_edit is the text being typed (a Stroke with shape
        # "text"), drawn live and committed to history like any stroke.
        self._text_edit = None
        self._editor = None          # TextEditor for _text_edit
        self._text_clicks = (0.0, 0)  # (time, count) of clicks inside the text being edited
        self._text_original = None   # committed text being re-edited
        self._text_dragging = False  # dragging a text selection
        # Select tool. selection is a committed shape or text annotation.
        # While it is dragged, _floating is its moved/resized preview and
        # the canvas is rebuilt without _hidden_stroke (the original).
        self.selection = None
        # Two or more selected (Shift+click, marquee): the group, in history
        # order. self.selection is None meanwhile; one selected is
        # self.selection alone.
        self.group = []
        self._floating = None
        self._floating_group = []   # the group (or a drawing) where a move drags it
        self._marquee = None        # (start, end, additive, base) in stroke coordinates
        self._lasso = None          # the lasso's points (stroke coordinates) while one is drawn
        self.select_shape = "rect"  # the Select tool's drag on empty canvas: "rect" or "lasso" (Alt: the other)
        self._hidden_stroke = None
        # ids of strokes left out of the canvas for now: annotations an
        # eraser gesture has touched (removed when it ends).
        self._hidden_ids = set()
        self._erased = []   # what the eraser gesture under way removes, in history order
        self._drag = None
        self._last_select_press = (0.0, None)
        self._annotation_clipboard = None
        self._paste_count = 0
        # Brushes (brushes.py; libmypaint draws every freehand stroke): the
        # preset, per-preset pressure controls, a separate eraser size.
        self._brush_popup = None
        self._input_has_pressure = False
        self._size_preview_until = 0.0
        self._eraser_popup = None
        self._tilt = (0.0, 0.0)      # last pen tilt, libmypaint units
        self._mp = None              # mypaint_engine.StrokePainter while drawing
        self._mp_last_time = 0.0
        self._mp_has_pressure = False
        self._stroke_pressure = 1.0  # pressure at the latest point of the stroke being drawn
        # Input diagnostic (Ctrl+Shift+I): what the last input event really
        # carried, to check a pen end to end.
        self.show_input_diag = False
        self._diag = {}
        self._seen_devices = set()
        # Recent input events, for logging the sequence of a stroke that
        # came without pressure next to one that had it.
        self._input_log = deque(maxlen=96)
        self._pen_seen = False
        self._strokes_to_log = 5      # summaries for the first strokes after each show
        self._stroke_log_start = 0
        self._stroke_foreground = None
        self._pen_gestures_logged = False
        # The brush cursor is a transient overlay: where it was last painted
        # (window rect), so every move clears exactly that and nothing else
        # lingers. Style: outline (the brush's size), crosshair, hidden.
        self._cursor_drawn = None
        # The capture and history set aside while selecting a new area, so
        # Esc (or a failed grab) can bring them back; dropped when the new
        # capture or full-monitor drawing actually starts.
        self._stashed_session = None
        # A capture with annotations that a new capture (or full-monitor
        # drawing) replaced: kept so Ctrl+Z can bring it back. Critique work
        # is never discarded silently (accidental R, a stray tap after it).
        self._previous_session = None
        self._kit_label_memo = {}     # id(instrument) -> (weakref, its labels): _kit_label_items
        self._spring_from = None      # the tool Ctrl was held in (Select until it is let go)
        self._made_with = None        # the tool that made _last_made (its settings keep editing it)
        # Whether a backdrop is on is session state: each start has none.
        self.backdrop = C.DEFAULT_BACKDROP
        self.pass_through = False

        # Drawing region (region.py): None is the full monitor. Per session,
        # as is whether the margin is on; its size, color and opacity are
        # preferences (_apply_preferences).
        self.region = None
        self.margin_enabled = C.DEFAULT_MARGIN_ENABLED
        self._selecting = False
        self._selection_anchor = None
        self._selection_point = None
        self._capturing = False
        # Centered capture (capture.py): a still image of a selected area,
        # centered as a drawing workspace. While set, strokes are in its
        # document coordinates and self.region is None.
        self.capture = None
        self._canvas_origin = QPointF(0, 0)
        self._grabbing = False
        self._space_held = False
        self._panning = None  # (press pos, offset at press) during Space+drag
        # Set when F9 hides the overlay after saving: the next show resumes
        # the session instead of starting a new selection.
        self._resume_on_show = False
        # The user dragged the toolbar since this capture opened: leave it
        # there instead of docking it above the canvas.
        self._panel_moved_in_capture = False
        # Margin edge handles: shown while the HUD is hovered or the
        # pointer is near the margin's outer edge; a drag moves one side.
        self._margin_drag = None   # {"side", "start", "orig"} while dragging
        self._margin_hover = False
        self._margin_hover_side = None  # the handle under the pointer
        self._hud_hover = False
        self._margin_color_popup = None
        # Image analysis (analysis.py): a non-destructive view of the
        # capture. _display_image is the processed image (unmirrored, in
        # document orientation); _view_image_cache the flipped copy drawn on
        # screen. Recomputed shortly after a change, so scrubbing stays
        # responsive on big captures.
        self.analysis = analysis.Adjustments()
        self.guides = guides_mod.GuideSettings()   # composition guides (guides.py)
        self._guides_color_popup = None
        # Crit Library (experimental, #37): canvas instruments (crit_kinds)
        # and the presets that set them up. Saved (config [library]): the
        # preset each tool uses, label plates (kit_plates), the notes legend
        # shown in the margin (kit_legend_shown, kit_legend_side) and in
        # exports (kit_legend). The rest is for the session.
        self.kit_variants = {}       # tool -> a variant picked in the properties row
        self.kit_texts = {}          # tool -> a label typed in the properties row
        self.kit_parts = {}          # Proportion, Rhythm: equal parts instead of the preset's divisions
        self.kit_marks = None        # Proportion (heads): landmarks typed in the properties row
        self.kit_marks_names = None  # Proportion (spans): names typed for the stops
        self.kit_labels = None       # Proportion: landmark names shown (None: the preset's)
        self._kit_last_div = None    # the division moved or added last (for the - button)
        self._note_editor = None
        self._kit_preset_ids = {}    # saved: tool -> the id of the preset it used last
        self._apply_library_settings()
        self._legend_timer = QTimer(self)
        self._legend_timer.setSingleShot(True)
        self._legend_timer.timeout.connect(self._ensure_legend_room)
        self._last_kit = "measure"
        self._library = None
        self._library_panel = None
        self._display_image = None
        self._display_key = None
        self._view_image_cache = (None, None)
        self._compare_original = False   # O held, or the HUD's compare button
        self._analysis_timer = QTimer(self)
        self._analysis_timer.setSingleShot(True)
        self._analysis_timer.timeout.connect(self._refresh_analysis)
        # Set by app.py when there is a tray icon to come back from. Without
        # one, Esc exits: a hidden overlay with no tray would be an
        # invisible process nobody can reach (#14).
        self._tray_available = False

        self.raw_pos = None
        self.lazy_pos = None
        self.cursor_pos = None
        self.pressure = C.DEFAULT_PRESSURE
        self._last_effective_pressure = C.DEFAULT_PRESSURE
        self._last_point_time = 0.0
        self._last_tablet_time = 0.0
        self._tablet_contact = False

        self._settings_save_timer = QTimer(self)
        self._settings_save_timer.setSingleShot(True)
        self._settings_save_timer.timeout.connect(self._flush_settings)

        self._canvas = None
        self._select_monitor()
        n, total = self._monitor_position()
        logger.info(
            "Covering monitor %s (%d of %d, start mode %s)",
            self._target_screen.name() if self._target_screen else "?", n, total, self._requested_screen_mode,
        )
        self._update_geometry()
        self._rebuild_canvas()

        app = QGuiApplication.instance()
        app.screenAdded.connect(self._on_screen_added)
        app.screenRemoved.connect(self._on_screen_removed)
        app.primaryScreenChanged.connect(self._on_screens_changed)
        for screen in QGuiApplication.screens():
            self._watch_screen(screen)

        self.hover_tip = QLabel("", self)
        theme.style(self.hover_tip, theme.toast_style)
        self.hover_tip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hover_tip.hide()
        self._hover_tip_timer = QTimer(self)
        self._hover_tip_timer.setSingleShot(True)
        self._hover_tip_timer.timeout.connect(self._commit_hover_tip)
        self._pending_hover = None

        self._backdrop_rebuild_timer = QTimer(self)
        self._backdrop_rebuild_timer.setSingleShot(True)
        self._backdrop_rebuild_timer.timeout.connect(self._apply_debounced_backdrop_rebuild)

        self._color_popup = None
        text_fonts.load()
        self._ui_hidden = False
        self._adjust = None          # Alt+right-drag size/opacity, {"anchor", "size", "opacity"}
        self._peek = False           # H held: annotations hidden (before/after)
        self._mid_pan = False        # middle-button pan in progress
        # self._toolbar_positions: a preference (_apply_preferences)
        self.panel = self._build_panel()
        self.prefs_popup = self._build_prefs()
        self.more_menu = self._build_more_menu()
        self._fix_panel_width()
        self._sync_text_bar()
        self.panel.installEventFilter(self)
        self._refresh_monitor_button()
        self.panel.adjustSize()
        self.canvas_strip = CanvasStrip(self)
        self.canvas_strip.hide()
        self._refresh_region_button()
        self._sync_canvas_strip()
        self._refresh_history_buttons()

        self.toast_label = QLabel("", self)
        theme.style(self.toast_label, theme.toast_style)
        self.toast_label.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self.toast_label.hide)
        self._toast_anchor = (self._anchor_local_rect(), C.PANEL_MARGIN_TOP)

        self._place_chrome()

        # A separate top-level window, so it stays clickable while self is
        # WA_TransparentForMouseEvents and has lost focus. Only shown during
        # pass-through.
        self._pass_through_badge = PassThroughBadge()
        self._pass_through_badge.clicked.connect(self.toggle_pass_through)

        self.status_changed.connect(self._toast)
        self._install_shortcuts()

        hint = "B Brush • E Eraser • F8 Pass-through • F9 Snapshot"
        if len(QGuiApplication.screens()) > 1:
            hint += " • F7 Next monitor"
        self._toast(hint, ms=C.STARTUP_HINT_MS)

        logger.debug("Overlay init complete")

    # -- monitors -------------------------------------------------------
    #
    # The overlay is one window covering exactly one monitor, on every
    # display configuration (see compat.choose_monitor for why spanning
    # monitors can't be made accurate). F7, the toolbar's monitor button or
    # the tray move it to the next monitor. Annotations stay in the window,
    # so they move with it.

    def _ordered_screens(self):
        return sorted(QGuiApplication.screens(), key=lambda s: (s.geometry().x(), s.geometry().y()))

    def _monitor_position(self, screen=None):
        """(1-based position left to right, total), or (0, total)."""
        screen = screen or self._target_screen
        ordered = self._ordered_screens()
        n = next((i + 1 for i, s in enumerate(ordered) if s is screen), 0)
        return n, len(ordered)

    def _select_monitor(self, previous_lost=False):
        target = compat.choose_monitor(
            QGuiApplication.screens(),
            QGuiApplication.primaryScreen(),
            QGuiApplication.screenAt(QCursor.pos()),
            self._requested_screen_mode,
            previous=self._target_screen,
            previous_lost=previous_lost,
            user_chose=self._user_chose_screen,
        )
        if previous_lost:
            self._user_chose_screen = False
        changed = target is not self._target_screen
        self._target_screen = target
        return changed

    def _apply_geometry(self):
        target = self._target_screen or QGuiApplication.primaryScreen()
        if target is None:
            # No monitors at all, e.g. briefly while a docking station
            # reconnects. The next screenAdded puts us back.
            logger.warning("No monitors reported; leaving the overlay where it is")
            return
        # Tell Qt which monitor this window belongs to before moving it, so
        # it picks up that monitor's scale factor instead of the one it was
        # last on.
        handle = self.windowHandle()
        if handle is not None:
            handle.setScreen(target)
        elif hasattr(self, "setScreen"):
            self.setScreen(target)
        self.setGeometry(target.geometry())
        # The resize above can rebuild the canvas before the new monitor's
        # scale has reached the widget; match it now rather than on the
        # next paint.
        if self._canvas is not None and abs(self._canvas.devicePixelRatio() - self._target_dpr()) > 1e-3:
            self._rebuild_canvas()
        # Keep a drawing region on the monitor after a switch or a
        # resolution change (same logical coordinates where they fit).
        if getattr(self, "region", None) is not None:
            clamped = region_mod.clamp_region(self.region, self.rect())
            if clamped != self.region:
                logger.info("Drawing region adjusted to the new monitor size")
                self.set_region(clamped)
        # A capture is recentered and refitted on the new monitor.
        self._fit_capture()

    def _update_geometry(self):
        self._apply_geometry()
        self._alignment_retries = 1
        self._alignment_timer.start(250)

    def showEvent(self, event):
        super().showEvent(event)
        if QGuiApplication.platformName() == "windows":
            if native_windows.disable_pen_gestures(int(self.winId())) and not self._pen_gestures_logged:
                self._pen_gestures_logged = True
                logger.info("Pen press-and-hold, flicks and pen feedback off for the overlay")
        self._alignment_retries = 1
        self._alignment_timer.start(250)
        if self._resume_on_show:
            # Back from a screenshot: the session as it was, no new selection.
            self._resume_on_show = False
        elif self.select_on_show and self.capture is None and not self._selecting and not self.pass_through:
            QTimer.singleShot(0, self.begin_region_selection)

    def _check_alignment(self):
        """Compare where Windows actually put the window with where it
        should be. Moving between monitors of different scale goes through
        a WM_DPICHANGED round trip that can, rarely, leave the window sized
        for the old scale; one re-apply fixes that."""
        if not self.isVisible():
            return
        try:
            ok, actual, expected = self.native_geometry_ok()
        except Exception:
            logger.exception("Couldn't check native overlay geometry")
            return
        if ok is None:
            return
        if ok:
            logger.info("Overlay native rect %s matches the monitor", actual)
            return
        if self._alignment_retries > 0:
            self._alignment_retries -= 1
            logger.info("Overlay native rect %s, expected %s; re-applying geometry", actual, expected)
            # Natively, not via setGeometry: when Qt's cached geometry
            # already equals the target (it hasn't caught up with what
            # Windows did), setGeometry is a no-op. Qt syncs from the
            # resulting window messages.
            if not native_windows.set_window_rect(int(self.winId()), expected):
                self._apply_geometry()
            self._alignment_timer.start(250)
            return
        logger.warning(
            "Overlay native rect %s differs from expected %s. Drawing may be offset from the "
            "screen; press F7 to move monitors, or see TROUBLESHOOTING.md", actual, expected,
        )

    def log_native_geometry(self):
        # Kept for callers outside this class; same as an immediate check.
        self._check_alignment()

    def _watch_screen(self, screen):
        # A display-scale or resolution change in Settings while running
        # changes geometry without adding or removing a screen.
        screen.geometryChanged.connect(self._on_screens_changed)
        screen.logicalDotsPerInchChanged.connect(self._on_screens_changed)

    def _on_screen_added(self, screen):
        logger.info("Monitor connected: %s", screen.name())
        self._watch_screen(screen)
        self._screen_change_timer.start(200)

    def _on_screen_removed(self, screen):
        logger.info("Monitor disconnected: %s", screen.name())
        if screen is self._target_screen:
            # Drop the reference now: Qt deletes this QScreen right after
            # the signal, and touching it later would raise.
            self._target_screen = None
            self._target_lost = True
        self._screen_change_timer.start(200)

    def _on_screens_changed(self, *_args):
        self._screen_change_timer.start(200)

    def _apply_screen_change(self):
        lost, self._target_lost = self._target_lost, False
        before_count, self._screen_count = self._screen_count, len(QGuiApplication.screens())
        self._select_monitor(previous_lost=lost)
        n, total = self._monitor_position()
        logger.info(
            "Display configuration changed: %d monitor(s), covering %s (%d of %d)",
            total, self._target_screen.name() if self._target_screen else "none", n, total,
        )
        self._update_geometry()
        self._refresh_monitor_button()
        self._place_chrome()
        if lost:
            self.status_changed.emit(f"Monitor disconnected. Now on monitor {n} of {total}")
        elif total > before_count:
            self.status_changed.emit(f"Monitor connected. F7 switches monitors ({n} of {total})")

    def move_to_next_screen(self):
        self._commit_text()
        target = compat.next_monitor(self._ordered_screens(), self._target_screen)
        if target is None:
            self.status_changed.emit("Only one monitor connected")
            return
        if self.current is not None:
            # Don't carry a half-drawn stroke across monitors.
            self._end_stroke()
        if self._selecting:
            self._cancel_selection_state()
        self._target_screen = target
        # Stay on the chosen monitor across display changes, even with
        # --screens primary.
        self._user_chose_screen = True
        n, total = self._monitor_position()
        logger.info("Moving overlay to %s (%d of %d)", target.name(), n, total)
        self._update_geometry()
        self._refresh_monitor_button()
        self._place_chrome()
        if self.pass_through:
            self._pass_through_badge.show()
            self._pass_through_badge.raise_()
        else:
            self.raise_()
            self.activateWindow()
            self.claim_foreground("monitor switch")
        self.status_changed.emit(f"Monitor {n} of {total}")

    def _refresh_monitor_button(self):
        if not hasattr(self, "monitor_btn"):
            return
        n, total = self._monitor_position()
        self.monitor_btn.setVisible(total > 1)
        self.monitor_btn.setToolTip(f"Next monitor (F7). On {n} of {total}")
        self.panel.adjustSize()

    def expected_native_rect(self):
        """Where the window should be in physical pixels. Qt keeps each
        monitor's physical top-left as its logical origin and scales only
        the size, which is what makes this computable from QScreen."""
        s = self._target_screen or QGuiApplication.primaryScreen()
        g, dpr = s.geometry(), s.devicePixelRatio()
        return (g.x(), g.y(), g.x() + round(g.width() * dpr), g.y() + round(g.height() * dpr))

    def native_geometry_ok(self, tolerance=3):
        actual = native_windows.window_rect(int(self.winId()))
        expected = self.expected_native_rect()
        if actual is None:
            return None, actual, expected
        ok = all(abs(a - e) <= tolerance for a, e in zip(actual, expected))
        return ok, actual, expected

    def diagnostic_lines(self):
        n, total = self._monitor_position()
        covers = self._target_screen.name() if self._target_screen else "none"
        lines = [
            f"Overlay covers: {covers} (monitor {n} of {total}; start mode {self._requested_screen_mode}"
            f"{'; moved by user' if self._user_chose_screen else ''}), logical {self.geometry().getRect()}",
            f"Overlay input mode: {self._input_mode}",
        ]
        if self._canvas is not None:
            null_note = " (NULL, allocation failed)" if self._canvas.isNull() else ""
            lines.append(
                f"Canvas: {self._canvas.width()}x{self._canvas.height()} device px "
                f"at {self._canvas.devicePixelRatio():g}x{null_note}"
            )
        if self.isVisible():
            ok, actual, expected = self.native_geometry_ok()
            lines.append(f"Native window rect: {actual}, expected {expected}, ok={ok}")
        if self._no_pressure_devices:
            lines.append(f"Pen devices treated as pressure-less: {sorted(self._no_pressure_devices)}")
        return lines

    def resizeEvent(self, event):
        # Guarded because Qt can fire an initial resizeEvent from within
        # QWidget's own constructor, before __init__ below has created
        # self.history to rebuild the canvas from.
        if hasattr(self, "history"):
            self._rebuild_canvas()
            self._fit_capture()
        super().resizeEvent(event)

    def _anchor_screen(self):
        # The monitor the toolbar, toast and pass-through badge dock to.
        return self._target_screen or QGuiApplication.primaryScreen()

    def _anchor_local_rect(self):
        return self._anchor_screen().geometry().translated(-self.geometry().topLeft())

    def _monitor_key(self):
        s = self._anchor_screen()
        g = s.geometry()
        return f"{s.name()}@{g.x()},{g.y()},{g.width()}x{g.height()}"

    def _clamp_panel(self, x, y, local):
        x = max(local.x() + 4, min(x, local.x() + local.width() - self.panel.width() - 4))
        y = max(local.y() + 4, min(y, local.y() + local.height() - self.panel.height() - 4))
        return x, y

    def _place_chrome(self):
        local = self._anchor_local_rect()
        saved = self._toolbar_positions.get(self._monitor_key())
        docked = self._panel_over_capture(local)
        if docked is not None:
            panel_x, panel_y = docked
        elif saved is not None:
            panel_x, panel_y = self._clamp_panel(local.x() + saved[0], local.y() + saved[1], local)
        else:
            panel_x = local.x() + max(16, (local.width() - self.panel.width()) // 2)
            panel_y = local.y() + C.PANEL_MARGIN_TOP
        self.panel.move(panel_x, panel_y)
        below = panel_y + self.panel.height()
        self._toast_anchor = (local, below + C.TOAST_GAP)
        if self.toast_label.isVisible():
            self._position_toast()
        if hasattr(self, "_pass_through_badge"):
            self._position_pass_through_badge()

    _CHROME_GAP = 10  # logical px between the canvas and the toolbar or strip

    def _capture_view_rect(self):
        """The capture's image plus margin on screen (a QRect), or None."""
        if getattr(self, "capture", None) is None:
            return None
        return self.capture.transform().mapRect(QRectF(self._doc_outer())).toAlignedRect()

    def _panel_over_capture(self, local):
        """(x, y) docking the toolbar above the capture, centered on it, or
        None to use the saved or default position: no capture, the user
        moved the toolbar during this capture, or no room above it (then
        the default top position, which the fit keeps clear when it can)."""
        outer = self._capture_view_rect()
        if outer is None or self._panel_moved_in_capture:
            return None
        y = outer.top() - self._CHROME_GAP - self.panel.height()
        if y < local.y() + 4:
            return None
        x = outer.center().x() - self.panel.width() // 2
        return self._clamp_panel(x, y, local)

    def _chrome_reserve(self):
        """(top, bottom) logical px the capture fit keeps free for the docked
        toolbar and the canvas strip, beyond the fit's own padding."""
        if getattr(self, "panel", None) is None or self._panel_moved_in_capture:
            return 0, 0
        pad = capture_mod.FIT_PADDING
        # Fixed heights (the panel's is set once, the strip's is constant),
        # so the fit never shifts when a widget gets polished or resized.
        top = self.panel.height() + 2 * self._CHROME_GAP - pad
        bottom = CanvasStrip.HEIGHT + 2 * self._CHROME_GAP - pad
        return max(0, top), max(0, bottom)

    # -- canvas strip ------------------------------------------------------

    def _canvas_strip_wanted(self):
        return (not self._ui_hidden and not self.pass_through and not self._grabbing and not getattr(self, "_capturing", False)
                and not self._selecting)

    def _sync_capture_button(self):
        """Region Capture shows as active (amber) while its selection drag
        is pending."""
        btn = getattr(self, "capture_btn", None)
        if btn is not None and btn.isChecked() != bool(self._selecting):
            btn.setChecked(bool(self._selecting))

    def _sync_canvas_strip(self):
        self._sync_capture_button()
        strip = getattr(self, "canvas_strip", None)
        if strip is None:
            return
        strip.sync()
        show = self._canvas_strip_wanted()
        if show:
            strip.fit(self._anchor_local_rect().width() - 8)
            strip.adjustSize()
            self._place_canvas_strip()
        strip.setVisible(show)

    def _place_canvas_strip(self):
        """Under the canvas, centered on it; above it, or along the bottom of
        the monitor, when there is no room. Never over the toolbar if
        another spot is free. Not moved while it is being used: a scrub
        that changes the margin also moves the canvas edge."""
        strip = getattr(self, "canvas_strip", None)
        if strip is None:
            return
        if strip.underMouse() and QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            QTimer.singleShot(150, self._place_canvas_strip)
            return
        outer = self._capture_view_rect()
        local = self._anchor_local_rect()
        if outer is None:
            if self.region is None:
                # Full monitor: bottom center, out of the way.
                x = local.x() + (local.width() - strip.width()) // 2
                strip.move(x, local.bottom() - strip.height() - 16)
                strip.raise_()
                return
            outer = self.drawable_rect()
        w, h, gap = strip.width(), strip.height(), self._CHROME_GAP
        x = max(local.x() + 4, min(outer.center().x() - w // 2, local.right() - w - 4))
        candidates = [
            QPoint(x, outer.bottom() + 1 + gap),
            QPoint(x, outer.top() - gap - h),
            QPoint(x, local.bottom() - h - 12),
        ]
        panel = self.panel.geometry() if not self.panel.isHidden() else QRect()
        art = self._artwork_view_rect() or QRect()

        def cost(c):
            r = QRect(c, strip.size())
            if not local.contains(r):
                return 1 << 30
            # Covering the image is worst, then the toolbar.
            i, j = r.intersected(art), r.intersected(panel)
            return (0 if i.isEmpty() else i.width() * i.height() * 4) + (0 if j.isEmpty() else j.width() * j.height())

        best = min(candidates, key=cost)  # the first wins ties
        if cost(best) >= 1 << 30:
            best = QPoint(x, max(local.y() + 4, min(best.y(), local.bottom() - h - 4)))
        strip.move(best)
        strip.raise_()

    # -- margin edge handles --------------------------------------------------
    #
    # One handle at the middle of each outer margin edge. They show while
    # the Canvas HUD is hovered or the pointer is within reach of the edge
    # (never while drawing), and a drag sets that side's width, or every
    # side while linked. The image stays where it is: document coordinates
    # are anchored to it, so only the margin's edge moves, and the stroke
    # layer is rebuilt for the new extent on release.

    _MARGIN_REACH = 16   # view px from the outer edge that show the handles
    _MARGIN_HANDLE = (30, 8)  # long and short side, view px
    _MARGIN_GRAB = 6     # extra view px around a handle that still grabs it

    def _margin_outer_view(self):
        if self.capture is None:
            return None
        return self.capture.transform().mapRect(self._doc_outer())

    def _margin_handle_rects(self):
        """{side: QRectF} in window coordinates, straddling the outer edge."""
        if self.capture is None:
            return {}
        # Each side's midpoint in document coordinates, then on screen, so
        # the right handle moves the right margin in a mirrored view too.
        o = self._doc_outer()
        c = o.center()
        long_, short = self._MARGIN_HANDLE
        mids = {"top": QPointF(c.x(), o.top()), "bottom": QPointF(c.x(), o.bottom()),
                "left": QPointF(o.left(), c.y()), "right": QPointF(o.right(), c.y())}
        out = {}
        for side, p in mids.items():
            v = self.capture.to_view(p)
            w, h = (long_, short) if side in ("top", "bottom") else (short, long_)
            out[side] = QRectF(v.x() - w / 2, v.y() - h / 2, w, h)
        return out

    def _margin_handles_allowed(self):
        return (self.capture is not None and self.margin_enabled and not self._ui_hidden and not self.pass_through
                and not self._grabbing and not self._capturing and not self._selecting
                and self._text_edit is None and self.current is None and self._drag is None)

    def _margin_handles_shown(self):
        return self._margin_drag is not None or (
            self._margin_handles_allowed() and (self._margin_hover or self._hud_hover))

    def _set_hud_hover(self, on):
        if on != self._hud_hover:
            self._hud_hover = on
            self.update()

    def _margin_handle_at(self, pos):
        g = self._MARGIN_GRAB
        for side, rect in self._margin_handle_rects().items():
            if rect.adjusted(-g, -g, g, g).contains(QPointF(pos)):
                return side
        return None

    def _margin_input(self, kind, pos):
        """Margin handle input in window coordinates. kind: hover, press,
        move, release, cancel. Returns True when it took the input."""
        if kind == "hover":
            near = False
            if self._margin_handles_allowed():
                r = self._margin_outer_view()
                reach = self._MARGIN_REACH
                outside = r.adjusted(-reach, -reach, reach, reach).contains(pos)
                inside = r.adjusted(reach, reach, -reach, -reach).contains(pos)
                near = outside and not inside
            side = self._margin_handle_at(pos) if near else None
            if near != self._margin_hover or side != self._margin_hover_side:
                self._margin_hover = near
                self._margin_hover_side = side
                self.update()
            return False
        if kind == "press":
            if not self._margin_handles_shown():
                return False
            side = self._margin_handle_at(pos)
            if side is None:
                return False
            self._margin_drag = {"side": side, "start": self._to_doc(pos), "orig": list(self.margins),
                                 "pos": QPointF(pos)}
            self.cursor_pos = None
            self.update()
            return True
        drag = self._margin_drag
        if drag is None:
            return False
        if kind == "move":
            doc = self._to_doc(pos)
            start, side = drag["start"], drag["side"]
            delta = {"top": start.y() - doc.y(), "bottom": doc.y() - start.y(),
                     "left": start.x() - doc.x(), "right": doc.x() - start.x()}[side]
            i = C.MARGIN_SIDES.index(side)
            lo = C.MARGIN_MIN_SIZE if self.margin_linked else C.MARGIN_SIDE_MIN
            value = max(lo, min(C.MARGIN_MAX_SIZE, int(round(drag["orig"][i] + delta))))
            if self.margin_linked:
                self.margins = [value] * 4
            else:
                sides = list(drag["orig"])
                sides[i] = value
                self.margins = sides
            drag["pos"] = QPointF(pos)
            self.canvas_strip.sync()
            self.update()
            return True
        if kind == "cancel":
            self.margins = list(drag["orig"])
        self._margin_drag = None
        # The stroke layer covers the image plus margin: rebuild it for the
        # new extent. The view (and so the image) stays where it is.
        self._rebuild_canvas()
        self._place_chrome()
        self._sync_canvas_strip()
        self._save_settings()
        self.update()
        return True

    def _paint_margin_handles(self, painter):
        """Window coordinates, fixed on-screen size; never in exports or
        screenshots (not painted while capturing)."""
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        drag = self._margin_drag
        active = drag["side"] if drag is not None else None
        pal = theme.P
        for side, rect in self._margin_handle_rects().items():
            linked_active = drag is not None and self.margin_linked
            on = side == active or linked_active or side == self._margin_hover_side
            painter.setPen(QPen(QColor(*theme.rgba_tuple(pal.shadow, 70)), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            r = min(rect.width(), rect.height()) / 2
            painter.drawRoundedRect(rect, r, r)
            painter.setPen(QPen(QColor(pal.ink), 1.2))
            painter.setBrush(QColor(pal.active if on else pal.surface))
            painter.drawRoundedRect(rect, r, r)
        # The width of the side being dragged, or of the handle under the
        # pointer.
        if drag is not None:
            value = self.margins[C.MARGIN_SIDES.index(drag["side"])]
            self._paint_readout(painter, drag["pos"], f"{value}px")
        elif self._margin_hover_side is not None:
            rect = self._margin_handle_rects()[self._margin_hover_side]
            value = self.margins[C.MARGIN_SIDES.index(self._margin_hover_side)]
            self._paint_readout(painter, rect.center(), f"{value}px")
        painter.restore()

    def reset_margin(self):
        """Default margin: linked width, color and opacity. On/off stays as
        it is."""
        before = self.drawable_rect()
        self.margin_linked = True
        self.margin_width = C.DEFAULT_MARGIN_SIZE
        self.margin_sides = [C.DEFAULT_MARGIN_SIZE] * 4
        self.margin_color = C.DEFAULT_MARGIN_COLOR
        self.margin_opacity = C.DEFAULT_MARGIN_OPACITY
        self._region_settings_changed(before)

    # The margin keeps two sets of widths: margin_width, used while linked,
    # and margin_sides, each side on its own while unlinked. Linking and
    # unlinking switch between them and change neither, so repeated
    # switching (or turning the margin off and on) never grows it.
    @property
    def margins(self):
        """(top, right, bottom, left) in effect, in document px."""
        return [self.margin_width] * 4 if self.margin_linked else list(self.margin_sides)

    @margins.setter
    def margins(self, values):
        values = [int(v) for v in values]
        if self.margin_linked:
            self.margin_width = max(values)
        else:
            self.margin_sides = values

    @property
    def margin_size(self):
        """The linked width (the widest side when unlinked)."""
        return max(self.margins)

    @margin_size.setter
    def margin_size(self, value):
        self.margins = [int(value)] * 4

    def _reset_critique_settings(self):
        """The critique tools' starting settings (session state, not saved)."""
        self.marker_style = "circle"     # or "square"
        self.marker_size = 28            # on-screen px, like the brush
        self.marker_next = 1             # the number the next marker gets
        self.marker_text = "auto"        # number color: auto, light, dark
        self.spot_shape = "ellipse"      # or "rect"
        self.spot_dim = 0.6
        self.spot_edge = True
        self.spot_multi = False          # Single: a new spotlight replaces the last
        self.callout_shape = "ellipse"   # or "rect"
        self.callout_mag = 2.0
        self.callout_lines = True
        # A rectangle's or ellipse's fill: off to start, its own color and
        # opacity; outline False draws the fill alone.
        # The next region's treatments (Shapes tool): fill, outline, hatch, dim.
        self.shape_fill = {"on": False, "color": C.DEFAULT_COLOR, "opacity": 0.3, "outline": True,
                           "hatch": "none", "dim": False}

    @property
    def line_style(self):
        """The next shape's line style (rectangles, ellipses, lines, arrows)."""
        return self.line_styles["shape"]

    def _apply_preferences(self, saved):
        """Set every saved preference from AppConfig.load(): at startup
        and after Reset to factory defaults (an empty file's values)."""
        self.appearance = saved["appearance"]
        self.text_family = saved["text_family"]
        self.text_size = saved["text_size"]
        self.text_weight = saved["text_weight"]
        self.text_align = saved["text_align"]
        self.color = QColor(saved["color"])
        # Named brush_size (not `size`) so it never shadows QWidget.size().
        self.brush_size = saved["size"]
        self.opacity = saved["opacity"]
        self.smoothing = saved["smoothing"]
        # Brushes (brushes.py; libmypaint draws every freehand stroke): the
        # preset, per-preset pressure controls, a separate eraser size.
        self.eraser_size = saved["eraser_size"]
        self.brush_preset = saved["brush_preset"]
        self.brush_pressure = dict(saved["brush_pressure"])  # key -> (size, opacity)
        self.pressure_curve = saved["pressure_curve"]
        self.eraser_opacity = saved["eraser_opacity"]
        self.eraser_style = saved["eraser_style"]
        self.recent_colors = list(saved["recent_colors"])
        self.favorite_colors = list(saved["favorite_colors"])
        # The brush cursor: outline (the brush's size), crosshair, hidden.
        self.brush_cursor = saved["brush_cursor"]
        self.backdrop_opacity = saved["backdrop_opacity"]
        self.backdrop_color = saved["backdrop_color"]   # the Color backdrop's color
        self.margin_linked = saved["margin_linked"]
        self.margin_width = saved["margin_width"]
        self.margin_sides = list(saved["margin_sides"])
        self.margin_color = saved["margin_color"]  # #RRGGBB
        self.margin_opacity = saved["margin_opacity"]
        self._toolbar_positions = dict(saved["toolbar_positions"])
        # Geometric defaults (config.GEOMETRY_DEFAULTS: dotted, 1.5 px): line
        # styles of shapes, callouts and spotlight edges; outline widths
        # (on-screen px, as drawn: a dotted line's dots are this wide) of
        # shapes, callouts, spotlights and markers; the markers' appearance.
        self.line_styles = dict(saved["line_styles"])
        self.outlines = dict(saved["outlines"])
        self.marker_look = saved["marker_look"]
        # The Crit Library's: presets in use (by id, looked up when the
        # library first loads), label plates and the notes legend.
        self._saved_library = dict(saved["library"])
        if hasattr(self, "kit_presets"):   # Reset to factory defaults, after startup
            self._apply_library_settings()

    def _apply_library_settings(self):
        lib_saved = getattr(self, "_saved_library", None) or {}
        self.kit_presets = {}
        self._kit_preset_ids = dict(lib_saved.get("kit_presets") or {})
        self.kit_plates = bool(lib_saved.get("kit_plates", False))
        self.kit_legend = bool(lib_saved.get("kit_legend", False))
        self.kit_legend_shown = bool(lib_saved.get("kit_legend_shown", False))
        self.kit_legend_side = lib_saved.get("kit_legend_side", "right")

    def _position_pass_through_badge(self):
        # A separate top-level window, so this uses global screen
        # coordinates directly rather than the overlay-local coordinates
        # _place_chrome's other targets use.
        anchor = self._anchor_screen().geometry()
        badge = self._pass_through_badge
        x = anchor.x() + max(16, (anchor.width() - badge.width()) // 2)
        y = anchor.y() + C.PANEL_MARGIN_TOP
        badge.move(x, y)

    def _position_toast(self):
        """Under the toolbar, unless that would cover the captured artwork;
        then above the toolbar or at the bottom of the monitor, whichever
        stays clear of it."""
        local, y_below = self._toast_anchor
        t = self.toast_label
        x = local.x() + max(16, (local.width() - t.width()) // 2)
        panel = self.panel.geometry()
        candidates = [
            QPoint(panel.x() + (panel.width() - t.width()) // 2, y_below),
            QPoint(panel.x() + (panel.width() - t.width()) // 2, panel.y() - C.TOAST_GAP - t.height()),
            QPoint(x, local.y() + local.height() - t.height() - 24),
        ]
        art = self._artwork_view_rect()
        chosen = candidates[0]
        if art is not None:
            def overlap(c):
                r = QRect(c, t.size())
                if not local.contains(r):
                    return 1 << 30
                i = r.intersected(art)
                return 0 if i.isEmpty() else i.width() * i.height()
            chosen = min(candidates, key=overlap)  # first wins ties
        chosen.setX(max(local.x() + 8, min(chosen.x(), local.x() + local.width() - t.width() - 8)))
        t.move(chosen)

    def _artwork_view_rect(self):
        """The captured image on screen (the margin around it is fine to
        cover)."""
        if getattr(self, "capture", None) is None:
            return None
        return self.capture.transform().mapRect(QRectF(self.capture.image_rect())).toAlignedRect()

    def _grip_moved(self, global_pos, grab_offset):
        local = self._anchor_local_rect()
        p = self.mapFromGlobal(global_pos) - grab_offset
        x, y = self._clamp_panel(p.x(), p.y(), local)
        self.panel.move(x, y)
        self._toast_anchor = (local, y + self.panel.height() + C.TOAST_GAP)
        if self.toast_label.isVisible():
            self._position_toast()
        if not self.canvas_strip.isHidden():
            self._place_canvas_strip()  # stays off the toolbar

    def _grip_released(self):
        if self.capture is not None:
            self._panel_moved_in_capture = True
        local = self._anchor_local_rect()
        self._toolbar_positions[self._monitor_key()] = (self.panel.x() - local.x(), self.panel.y() - local.y())
        self._save_settings()

    def _grip_reset(self):
        self._toolbar_positions.pop(self._monitor_key(), None)
        self._panel_moved_in_capture = False
        self._place_chrome()
        self._save_settings()

    # -- UI construction -----------------------------------------------

    def _build_slider_row(self, parent, caption, minimum, maximum, initial, formatter, on_change, tooltip):
        row = QWidget(parent)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(6, 0, 2, 0)
        layout.setSpacing(6)

        cap = QLabel(caption, row)
        cap.setObjectName("SliderCaption")
        layout.addWidget(cap)

        slider = DotSlider(Qt.Orientation.Horizontal, row)
        slider.setRange(minimum, maximum)
        slider.setValue(initial)
        slider.setFixedWidth(70)
        layout.addWidget(slider)

        value_label = QLabel(formatter(initial), row)
        value_label.setObjectName("SliderValue")
        layout.addWidget(value_label)

        slider.valueChanged.connect(on_change)
        if tooltip:
            self._hoverable(row, tooltip)
        return row, slider, value_label

    def _hoverable(self, widget, tooltip):
        # Native QToolTip popups can render behind this window, since it's
        # WindowStaysOnTopHint. Track the text ourselves and draw our own
        # tip (self.hover_tip, a child of this window) from eventFilter()
        # instead.
        # The text stays in toolTip() (it changes with state, and tests and
        # accessibility read it); eventFilter() swallows Qt's own ToolTip
        # event for these widgets, so only one tip ever shows.
        widget.setToolTip(tooltip)
        widget.setProperty("crit_hover_tip", True)
        widget.installEventFilter(self)
        return widget

    def eventFilter(self, obj, event):
        if obj is getattr(self, "panel", None) and event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
            self._sync_text_bar()
            return False
        if obj is getattr(self, "panel", None) and event.type() == QEvent.Type.Resize:
            self._place_grip()
            return False
        if event.type() == QEvent.Type.ToolTip and obj.property("crit_hover_tip"):
            return True   # hover_tip shows it; a native tip as well would be a second one
        if event.type() == QEvent.Type.Enter:
            tip = obj.toolTip()
            if tip:
                self._pending_hover = (obj, tip)
                self._hover_tip_timer.start(400)
        elif event.type() == QEvent.Type.Leave or (
                event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.TabletPress)
                and obj.property("crit_hover_tip")):
            # Leaving, or pressing: a press opens a picker right where the
            # tip would appear (the critique and shape pickers), and the
            # picker's own buttons have tips of their own.
            self._hover_tip_timer.stop()
            self._pending_hover = None
            self.hover_tip.hide()
        return super().eventFilter(obj, event)

    def _commit_hover_tip(self):
        if self._pending_hover:
            widget, text = self._pending_hover
            self._show_hover_tip(widget, text)

    def _show_hover_tip(self, widget, text):
        self.hover_tip.setText(text)
        self.hover_tip.adjustSize()
        anchor = widget.mapTo(self, widget.rect().bottomLeft())
        x = anchor.x() + (widget.width() - self.hover_tip.width()) // 2
        y = anchor.y() + 8
        self.hover_tip.move(x, y)
        self.hover_tip.show()
        self.hover_tip.raise_()

    # -- chrome: one floating toolbar ------------------------------------------
    #
    # One component: tools on top, the current tool's (or selection's)
    # properties underneath, at a fixed width so switching tools never moves
    # or resizes anything. Values are scrub fields (drag, scroll, or click
    # for a slider and entry). Canvas, export and app commands are in the
    # More menu; persistent preferences in a small Preferences popup. Tab
    # hides the toolbar.

    def _tool_button(self, parent, icon_name, tooltip, checkable=False, layout=None, size=None, amber=False):
        """amber: a tool (amber when active). Otherwise an option in the
        properties row, which shows selected as a neutral inset."""
        btn = QToolButton(parent)
        btn.setIcon(icons.build_icon(icon_name, active_color="active_ink" if amber else "ink"))
        btn.setIconSize(QSize(C.ICON_SIZE, C.ICON_SIZE))
        if size:
            btn.setFixedSize(size, size)
        btn.setCheckable(checkable)
        btn.setAutoRaise(True)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._hoverable(btn, tooltip)
        if layout is not None:
            layout.addWidget(btn)
        return btn

    @staticmethod
    def _separator(parent, layout, height=28):
        layout.addSpacing(theme.M.sm)
        layout.addWidget(vsep(parent, height))
        layout.addSpacing(theme.M.sm)

    def _build_brand(self, panel):
        """The branded header: the halftone logo, wordmark and descriptor
        over a hatch rule. The text collapses on narrow monitors
        (_fit_panel_width), leaving the logo."""
        brand = QWidget(panel)
        h = QHBoxLayout(brand)
        h.setContentsMargins(2, 0, 6, 0)
        h.setSpacing(10)
        logo = QLabel(brand)
        logo.setObjectName("BrandLogo")
        lw, lh = theme.logo_size(36)
        logo.setFixedSize(lw, lh)
        dpr = max(1.0, float(self.devicePixelRatioF()))
        theme.bind(logo, lambda w, d=max(2.0, dpr): w.setPixmap(theme.logo_pixmap(36, d)))
        h.addWidget(logo)
        text = QWidget(brand)
        grid = QGridLayout(text)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(0)
        title = QLabel("CritOverlay", text)
        title.setObjectName("BrandTitle")
        desc = QLabel(C.APP_DESCRIPTOR, text)
        desc.setObjectName("BrandDescriptor")
        # Identification, right-aligned on the title and descriptor lines.
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom
        self.brand_version = QLabel(f"v{C.APP_VERSION}", text)
        self.brand_version.setObjectName("BrandMeta")
        sys_id = QLabel("CO/001", text)
        sys_id.setObjectName("BrandMeta")
        grid.addWidget(title, 0, 0, Qt.AlignmentFlag.AlignBottom)
        grid.addWidget(self.brand_version, 0, 1, right)
        grid.addWidget(desc, 1, 0)
        grid.addWidget(sys_id, 1, 1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        grid.setRowMinimumHeight(2, 5)
        grid.addWidget(HatchRule(text, 5), 3, 0, 1, 2)
        h.addWidget(text)
        self.brand_text = text
        self._hoverable(logo, f"{C.APP_NAME} {C.APP_VERSION}")
        return brand

    def _build_panel(self):
        panel = ChromeFrame(self, tab=True)
        theme.style(panel, theme.toolbar_style, theme.field_style)
        v = QVBoxLayout(panel)
        left, top_pad, right, bottom = ChromeFrame.pads(tab=True)
        v.setContentsMargins(left + 12, top_pad + 9, right + 12, bottom + 6)
        v.setSpacing(7)
        top = QHBoxLayout()
        top.setSpacing(6)
        v.addLayout(top)

        def tool(icon_name, tooltip, checkable=False):
            return self._tool_button(panel, icon_name, tooltip, checkable, top, size=theme.M.tool_button, amber=True)

        # The drag tab sits on the top edge, centered (placed in resizeEvent
        # of the panel via _place_grip); not part of the rows.
        self.grip = ToolbarGrip(panel, self._grip_moved, self._grip_released, self._grip_reset)
        self._hoverable(self.grip, "Drag to move the toolbar (remembered per monitor). Double-click to reset")
        panel.installEventFilter(self)
        self.brand = self._build_brand(panel)
        top.addWidget(self.brand)
        self._separator(panel, top, 40)
        self.select_btn = tool("select", "Select and move (V)", True)
        self.brush_btn = tool("brush", "Brush (B). Click again to choose a brush", True)
        self.eraser_btn = tool("eraser", "Eraser (E). Click again for hard or soft", True)
        self.shape_btn = tool("shapes", "Shapes (U cycles). Click again to choose", True)
        self.text_btn = tool("text", "Text (T). Click again for typography. Enter accepts, Shift+Enter breaks a "
                                     "line, Esc cancels", True)
        self.critique_btn = tool(self._last_critique, self._critique_tip(self._last_critique), True)
        self.critique_btn.clicked.connect(self._on_critique_button)
        # Crit Library (experimental): instruments and presets.
        self.library_btn = tool("library", "Crit Library (L): instruments and presets. Click again to browse", True)
        self.library_btn.clicked.connect(self._on_library_button)
        self.select_btn.clicked.connect(lambda: self._set_mode("select"))
        self.brush_btn.clicked.connect(self._on_brush_button)
        self.eraser_btn.clicked.connect(self._on_eraser_button)
        self.shape_btn.clicked.connect(self._on_shape_button)
        self.text_btn.clicked.connect(self._on_text_button)
        for btn, mode in ((self.select_btn, "select"), (self.brush_btn, "brush"), (self.eraser_btn, "eraser"),
                          (self.text_btn, "text")):
            btn.setChecked(self.mode == mode)
        self.shape_btn.setChecked(self.mode in SHAPES)

        self._separator(panel, top)
        self.undo_btn = tool("undo", "Undo (Ctrl+Z)")
        self.redo_btn = tool("redo", "Redo (Ctrl+Shift+Z)")
        self.undo_btn.clicked.connect(self.undo)
        self.redo_btn.clicked.connect(self.redo)
        # The history as dots, beside undo and redo (instrument.HistoryStrip).
        self.history_strip = HistoryStrip(panel, self)
        top.addWidget(self.history_strip)
        self._separator(panel, top)
        self.clear_btn = tool("clear", "Clear all annotations (Shift+Delete; Ctrl+Z brings them back)")
        self.clear_btn.clicked.connect(self.clear)
        top.addStretch(1)
        self._separator(panel, top)
        # Capture group: an area, the whole monitor, then save.
        self.capture_btn = tool("region", "Capture an area to annotate (R)", True)
        self.full_capture_btn = tool("monitor", "Capture the whole monitor (Shift+R)")
        self.snap_btn = tool("snapshot", "Save the annotated image (F9)")
        self.capture_btn.clicked.connect(lambda: (self.begin_region_selection(), self._sync_capture_button()))
        self.full_capture_btn.clicked.connect(self.capture_full_monitor)
        self.snap_btn.clicked.connect(self.capture_annotated)
        self._separator(panel, top)
        self.more_btn = tool("more", "More: canvas, export, app")
        self.more_btn.clicked.connect(self._show_more_menu)

        rule = HatchRule(panel)
        rule.setObjectName("Rule")
        v.addWidget(rule)
        self.props_bar = self._build_props_bar(panel)
        v.addWidget(self.props_bar)
        return panel

    def _place_grip(self):
        panel = getattr(self, "panel", None)
        if panel is None:
            return
        tab = panel.tab_rect()
        self.grip.move(round(tab.center().x() - self.grip.width() / 2), round(tab.top()) - 1)
        self.grip.raise_()

    # -- properties row ----------------------------------------------------------

    _PROPS = {
        "brush": ("preset", "size", "opacity", "color"),
        "eraser": ("eraser_style", "size", "opacity"),
        "shape": ("shape_type", "line_style", "outline", "opacity", "color", "fill"),
        "text": ("text", "text_size", "opacity", "color"),
        "select_text": ("text", "text_size", "rotation", "opacity", "color"),
        "select_shape": ("line_style", "outline", "rotation", "opacity", "color", "fill"),
        "select_line": ("line_style", "outline", "opacity", "color"),
        # Critique tools: the three tools (each opens its panel, where every
        # setting is) and quick controls for the ones used most.
        "marker": ("critique", "marker_size", "marker_next", "opacity", "color"),
        "spotlight": ("critique", "spot_dim", "line_style", "outline", "color"),
        "callout": ("critique", "callout_zoom", "line_style", "outline", "color"),
        "select_marker": ("critique", "marker_size", "marker_next", "opacity", "color"),
        "select_spotlight": ("critique", "spot_dim", "line_style", "outline", "rotation", "color", "fill"),
        "select_callout": ("critique", "callout_zoom", "line_style", "outline", "color"),
        "select_freehand": ("opacity", "color"),
        "select_none": ("select_shape", "hint"),
        # Crit Library instruments (experimental).
        "kit": ("kit_preset", "kit_variant", "kit_text", "kit_note", "kit_parts", "kit_div", "kit_marks",
                "kit_labels", "opacity", "color"),
        "select_kit": ("kit_variant", "kit_text", "kit_note", "kit_parts", "kit_div", "kit_marks", "kit_labels",
                       "opacity", "color"),
    }
    # What a multi-selection can edit at once: the properties every selected
    # kind shares, among these.
    _GROUP_PROPS = ("line_style", "outline", "opacity", "color", "fill")
    _HINTS = {
        "select_none": "Click an annotation to select it",
    }

    def _build_props_bar(self, parent):
        """The properties row. Nothing in it takes keyboard focus, so typing
        text annotations and tool shortcuts keep working."""
        bar = QWidget(parent)
        bar.setObjectName("Props")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 0)
        self._props_gap = self._PROPS_GAP
        layout.setSpacing(self._props_gap)
        bar.setFixedHeight(34)
        sections = {}

        def section(name):
            # Each section after the first opens with a hairline divider, as
            # in the reference; the divider hides with its section.
            w = QWidget(bar)
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(theme.M.sm)
            div = vsep(w, 22)
            div.setObjectName("Sep")
            h.addWidget(div)
            h.addSpacing(self._PROPS_GAP - theme.M.sm)
            w.divider = div
            layout.addWidget(w)
            sections[name] = w
            return w, h

        w, h = section("preset")
        # The brush as a stroke preview with a caret; its name is in the
        # tooltip and the picker.
        self.preset_btn = ChipButton(w, icon_size=QSize(48, 22))
        self.preset_btn.setFixedWidth(88)
        self.preset_btn.clicked.connect(lambda: self._show_brush_popup(self.preset_btn))
        self._hoverable(self.preset_btn, "Choose a brush (or click the Brush tool again)")
        h.addWidget(self.preset_btn)

        w, h = section("eraser_style")
        self.eraser_style_btns = {}
        for style, label, tip in (("hard", "Hard", "Hard eraser: clean, solid edge"),
                                  ("soft", "Soft", "Soft eraser: feathered edge, light pressure erases partly")):
            b = seg_button(w, label, slot=lambda checked=False, s=style: self._set_eraser_style(s), checkable=True)
            self._hoverable(b, tip)
            h.addWidget(b)
            self.eraser_style_btns[style] = b

        w, h = section("shape_type")
        self.shape_type_btns = {}
        for shape in SHAPES:
            b = self._tool_button(w, shape, f"{SHAPE_LABELS[shape]} (U cycles, Shift constrains)", True, h)
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(lambda checked=False, s=shape: self._set_mode(s))
            self.shape_type_btns[shape] = b

        w, h = section("critique")
        # The three critique tools, each its own glyph (the toolbar keeps
        # them grouped under one tool and K): picking one opens its panel,
        # the active one again opens or closes it. Active in Sage, like the
        # tools (theme: #PropsTool).
        self.critique_tool_btns = {}
        for tool in CRITIQUE:
            b = self._tool_button(w, tool, f"{CRITIQUE_NAMES[tool]} (K cycles). Click again for its settings", True, h,
                                  amber=True)
            b.setObjectName("PropsTool")
            b.setIconSize(QSize(18, 18))
            b.setAccessibleName(CRITIQUE_NAMES[tool])
            b.clicked.connect(lambda checked=False, t=tool: self._on_critique_tool(t))
            self.critique_tool_btns[tool] = b

        # Quick controls: the same setters as the critique panel's.
        w, h = section("callout_zoom")
        self.callout_zoom_field = zoom_field(w, 150)
        self.callout_zoom_field.valueChanged.connect(lambda val: self._set_callout(mag=val / 100.0))
        h.addWidget(self.callout_zoom_field)
        w, h = section("spot_dim")
        self.spot_dim_field = dim_field(w, 150)
        self.spot_dim_field.valueChanged.connect(lambda val: self._set_spot(dim=val / 100.0))
        h.addWidget(self.spot_dim_field)
        w, h = section("marker_size")
        self.marker_size_field = marker_size_field(w, 150)
        self.marker_size_field.valueChanged.connect(self._set_marker_size)
        h.addWidget(self.marker_size_field)
        w, h = section("marker_next")
        self.marker_next_field = next_field(w, 124)
        self.marker_next_field.valueChanged.connect(self._set_marker_next)
        h.addWidget(self.marker_next_field)

        # Crit Library instruments (experimental): the preset as a chip
        # (opens the library), the instrument's variants, a short label,
        # Proportion's equal parts, and label plates.
        w, h = section("kit_preset")
        self.kit_chip = ChipButton(w, "", None, QSize(18, 18))
        self.kit_chip.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.kit_chip.setFixedWidth(170)
        self.kit_chip.clicked.connect(lambda: self._show_library_panel(self.kit_chip))
        self._hoverable(self.kit_chip, "The preset in use: click to browse the Crit Library (L)")
        h.addWidget(self.kit_chip)
        w, h = section("kit_variant")
        self.kit_variant_btns = []
        for i in range(5):
            b = seg_button(w, slot=lambda checked=False, i=i: self._set_kit_variant_index(i), checkable=True)
            h.addWidget(b)
            self.kit_variant_btns.append(b)
        # Compact density: one chip that steps through the variants.
        self.kit_variant_chip = ChipButton(w, "")
        self.kit_variant_chip.setFixedWidth(96)
        self.kit_variant_chip.clicked.connect(self._next_kit_variant)
        h.addWidget(self.kit_variant_chip)
        w, h = section("kit_text")
        self.kit_text_field = QLineEdit(w)
        self.kit_text_field.setPlaceholderText("Label")
        self.kit_text_field.setFixedWidth(120)
        self.kit_text_field.setToolTip("A short label (Enter to apply). Empty for none")
        self.kit_text_field.editingFinished.connect(lambda: self._set_kit_text(self.kit_text_field.text()))
        self.kit_text_field.returnPressed.connect(self._return_focus)
        h.addWidget(self.kit_text_field)
        w, h = section("kit_parts")

        def parse_parts(text):
            try:
                return int(round(float("".join(ch for ch in text if ch in "0123456789.") or "x")))
            except ValueError:
                return None
        self.kit_parts_field = ScrubField("Parts", 1, library_mod.MAX_SEGMENTS, lambda v: int(round(v)),
                                          lambda p: int(p), lambda v: f"{int(v)}", parse_parts,
                                          lambda v, s: int(round(v)) + s,
                                          "Parts: more adds a division in the longest part, fewer removes the one "
                                          "moved last. Double-click the span to add one where you want it, a "
                                          "division to remove it", w, width=112, track=True)
        self.kit_parts_field.valueChanged.connect(lambda v: self._set_kit_parts(int(v)))
        h.addWidget(self.kit_parts_field)
        w, h = section("kit_marks")
        self.kit_marks_field = QLineEdit(w)
        self.kit_marks_field.setPlaceholderText("Names: Crown, Chin, ...")
        self.kit_marks_field.setFixedWidth(132)
        self.kit_marks_field.setToolTip("Landmark names for the stops in order, start to end, by commas (leave one "
                                        "empty to skip it). Heads: a position in heads and a name, 1 Chin, 4 "
                                        "Crotch. Enter to apply")
        self.kit_marks_field.editingFinished.connect(lambda: self._set_kit_marks(self.kit_marks_field.text()))
        self.kit_marks_field.returnPressed.connect(self._return_focus)
        h.addWidget(self.kit_marks_field)
        w, h = section("kit_div")
        self.kit_even_btn = seg_button(w, "Even", "Space the divisions evenly again", self._kit_even)
        h.addWidget(self.kit_even_btn)
        w, h = section("kit_labels")
        self.kit_labels_btn = seg_button(w, "Names", "Show the landmark names (Head, Chin, ...). Off keeps the "
                                         "divisions and the measurements",
                                         lambda checked: self._set_kit_labels(checked), checkable=True)
        h.addWidget(self.kit_labels_btn)
        w, h = section("kit_note")
        self.kit_note_btn = ChipButton(w, "Note", icons.build_icon("note"), QSize(16, 16))
        self.kit_note_btn.setToolTip("Write this tag's code, title and explanation (this tag only; the library "
                                     "preset stays as it is). Double-click a tag to open it too")
        self.kit_note_btn.clicked.connect(lambda: self._show_note_editor(self.kit_note_btn))
        h.addWidget(self.kit_note_btn)

        w, h = section("line_style")
        self.line_style_btns = {}
        for style in strokes.STYLES:
            b = self._tool_button(w, f"line_{style}", f"{strokes.LABELS[style]} line", True, h)
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(lambda checked=False, st=style: self._set_line_style(st))
            self.line_style_btns[style] = b

        w, h = section("text")
        # The face as a chip ("Aa" in it, its short name and style, a caret)
        # opening the typography panel, as the brush chip opens Brush options.
        self.font_chip = ChipButton(w, "", None, QSize(20, 16))
        self.font_chip.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.font_chip.setFixedWidth(200)
        self.font_chip.clicked.connect(lambda: self._show_text_popup(self.font_chip))
        self._hoverable(self.font_chip, "Typography: family, style, size, alignment (or click the Text tool again)")
        h.addWidget(self.font_chip)
        self._sync_font_widgets()
        self.align_btns = {}
        for align in C.TEXT_ALIGNS:
            b = self._tool_button(w, f"align_{align}", f"Align {align}", True, h)
            b.setIconSize(QSize(16, 16))
            b.setFixedWidth(26)
            b.setChecked(align == self.text_align)
            b.clicked.connect(lambda checked=False, a=align: self._set_text_align(a))
            self.align_btns[align] = b
        self.text_bar = w

        w, h = section("outline")
        # The outline width of shapes and critique frames (what is drawn: a
        # dotted line's dots are this wide). Captioned Width for shapes.
        self.outline_field = outline_field(w, "Outline width", width=164)
        self.outline_field.valueChanged.connect(lambda val: self._set_outline(val, self._context_family()))
        h.addWidget(self.outline_field)

        w, h = section("size")
        self.size_value_label = size_field("Size: drag, scroll or click. [ and ] step", w, track=True, width=176)
        self.size_value_label.setValue(self.brush_size, emit=False)
        self.size_value_label.valueChanged.connect(self._set_size)
        self.size_slider = self.size_value_label.slider
        h.addWidget(self.size_value_label)

        w, h = section("text_size")
        self.text_size_label = px_field("Size", C.MIN_TEXT_SIZE, C.MAX_TEXT_SIZE, "Text size: drag, scroll or click", w,
                                        width=168, track=True)
        self.text_size_label.setValue(self.text_size, emit=False)
        self.text_size_label.valueChanged.connect(self._set_text_size)
        self.text_size_slider = self.text_size_label.slider
        h.addWidget(self.text_size_label)

        w, h = section("rotation")
        self.angle_field = rotation_track(w, 180)
        self.angle_field.setValue(0, emit=False)
        self.angle_field.valueChanged.connect(lambda v: self._set_rotation(v, merge_key="rotation"))
        self.angle_field.resetRequested.connect(lambda: self._set_rotation(0))
        self.angle_reset = self.angle_field.reset_btn
        h.addWidget(self.angle_field)

        w, h = section("opacity")
        self.opacity_value_label = percent_field("Opacity", 5, 100, "Opacity: drag, scroll or click", w,
                                                 track=True, width=196)
        self.opacity_value_label.setValue(int(self.opacity * 100), emit=False)
        self.opacity_value_label.valueChanged.connect(self._set_opacity)
        self.opacity_slider = self.opacity_value_label.slider
        h.addWidget(self.opacity_value_label)

        w, h = section("color")
        self.color_btn = ChipButton(w, icon_size=16)
        self.color_btn.setFixedWidth(56)
        self.color_btn.clicked.connect(self._show_color_popup)
        self._hoverable(self.color_btn, "Color: palette, any color, HEX, recent, favorites")
        h.addWidget(self.color_btn)

        w, h = section("fill")
        # Rectangles and ellipses: the fill as a swatch (struck through when
        # off) opening the Fill panel. The outline keeps the row's color,
        # opacity, width and line style.
        self.fill_btn = ChipButton(w, icon_size=16)
        self.fill_btn.setFixedWidth(56)
        self.fill_btn.clicked.connect(lambda: self._show_fill_popup(self.fill_btn))
        self._hoverable(self.fill_btn, "Treatments: outline, fill, hatch, dim the rest (a spotlight)")
        h.addWidget(self.fill_btn)

        w, h = section("select_shape")
        self.select_shape_btns = {}
        for key, label, tip in (("rect", "Rect", "Drag a rectangle over what to select"),
                                ("lasso", "Lasso", "Draw around what to select (Alt+drag: the other one)")):
            b = seg_button(w, label, tip, lambda checked=False, k=key: self._set_select_shape(k), checkable=True)
            b.setChecked(key == "rect")
            h.addWidget(b)
            self.select_shape_btns[key] = b
        w, h = section("hint")
        self.props_hint = QLabel("", w)
        self.props_hint.setObjectName("Hint")
        h.addWidget(self.props_hint)

        layout.addStretch(1)
        self._props_sections = sections
        return bar

    _PROPS_GAP = 12  # between property sections, split by a hairline

    def _fix_panel_width(self):
        """One height for every tool (the properties row is always shown
        with the bar); the width fits the current row (_fit_panel_width)."""
        was_hidden = self.props_bar.isHidden()
        self.props_bar.setVisible(True)
        self.panel.setFixedHeight(self.panel.layout().sizeHint().height())
        self.props_bar.setVisible(not was_hidden)
        self._fit_panel_width()

    def _fit_panel_width(self):
        """The toolbar is as wide as its tool row, or the current properties
        row when that is wider (the text controls), and keeps its center
        when that changes, so a docked or centered toolbar stays put."""
        panel = getattr(self, "panel", None)
        if panel is None or not hasattr(self, "_props_sections"):
            return
        m = panel.layout().contentsMargins()
        room = self._anchor_local_rect().width() - 32
        # On a narrow monitor the wordmark gives way first, then the rows
        # tighten (compact fields, closer tools).
        for density in ("full", "no_brand", "compact"):
            self._set_density(density)
            top, row = self._row_widths()
            width = max(top, row) + m.left() + m.right()
            if width <= room:
                break
        if width == panel.width():
            return
        center = panel.geometry().center().x()
        panel.setFixedWidth(width)
        if panel.x() or panel.y():  # already placed
            x, y = self._clamp_panel(center - width // 2, panel.y(), self._anchor_local_rect())
            panel.move(x, y)

    _TRACK_WIDTHS = {"size_value_label": (176, 88), "opacity_value_label": (196, 110),
                     "text_size_label": (168, 88), "outline_field": (164, 88), "angle_field": (180, 96), "callout_zoom_field": (150, 84),
                     "spot_dim_field": (150, 84), "marker_size_field": (150, 84), "marker_next_field": (124, 76),
                     "kit_parts_field": (150, 84)}

    def _set_density(self, density):
        """full: the reference layout; no_brand: without wordmark and
        descriptor; compact: also compact value fields and tighter spacing,
        for small or high-scale monitors."""
        compact = density == "compact"
        self.brand_text.setVisible(density == "full")
        self.history_strip.setVisible(not compact)   # the undo/redo buttons stay
        self.brand.layout().invalidate()  # its cached hint still counts hidden text
        self.brand.updateGeometry()
        top = self.panel.layout().itemAt(0).layout()
        top.setSpacing(1 if compact else 6)
        # The space either side of each separator: tighter in compact, so
        # every tool still fits a 1280-wide monitor at 200%.
        gap = 3 if compact else theme.M.sm
        for i in range(top.count()):
            w = top.itemAt(i).widget()
            if w is None or type(w).__name__ != "_DotSep":
                continue
            for j in (i - 1, i + 1):
                spacer = top.itemAt(j).spacerItem() if 0 <= j < top.count() else None
                if spacer is not None and spacer.sizeHint().height() == 0:
                    spacer.changeSize(gap, 0)
        top.invalidate()
        m = self.panel.layout().contentsMargins()
        left, _, right, _ = ChromeFrame.pads(tab=True)
        inner = 8 if compact else 12
        self.panel.layout().setContentsMargins(left + inner, m.top(), right + inner, m.bottom())
        self._props_gap = 6 if compact else self._PROPS_GAP
        self.props_bar.layout().setSpacing(self._props_gap)
        for name, (wide, narrow) in self._TRACK_WIDTHS.items():
            f = getattr(self, name)
            f.track = not compact
            f.setFixedWidth(narrow if compact else wide)
            f.update()
        self._density = density
        # Compact: the shape and line-style icon groups sit closer, so a
        # filled shape's row (five shape types since Lasso) still fits.
        for name in ("shape_type", "line_style"):
            sec = getattr(self, "_props_sections", {}).get(name)
            if sec is not None:
                sec.layout().setSpacing(1 if compact else theme.M.sm)
        for b in (*getattr(self, "shape_type_btns", {}).values(), *getattr(self, "line_style_btns", {}).values()):
            if compact:
                b.setFixedWidth(27)
            else:
                b.setMinimumWidth(0)
                b.setMaximumWidth(16777215)
        if hasattr(self, "kit_chip"):
            self.kit_chip.setFixedWidth(96 if compact else 170)
            self.kit_marks_field.setFixedWidth(96 if compact else 170)
            self.kit_text_field.setFixedWidth(96 if compact else 120)
            self.kit_note_btn.setText("" if compact else "Note")   # the glyph alone; the tooltip says it
        self._sync_kit_widgets()   # variants: segments, or one stepping chip in compact

    def _props_for(self, ctx):
        """The sections a context shows: the fill only for rectangles and
        ellipses; for a multi-selection, what all of it shares."""
        if ctx == "select_group":
            shared = None
            for m in self.group:
                names = set(self._PROPS.get(self._stroke_context(m), ()))
                shared = names if shared is None else shared & names
            return tuple(n for n in self._GROUP_PROPS if n in (shared or ()))
        names = self._PROPS.get(ctx, ())
        if ctx == "shape" and self.mode not in brush.REGIONS:
            names = tuple(n for n in names if n != "fill")
        if ctx == "select_shape" and not brush.is_region(self.selection):
            names = tuple(n for n in names if n != "fill")
        if ctx in ("kit", "select_kit"):
            tool = self._kit_tool()
            kind = crit_kinds.get(tool)
            target = self._kit_target(tool)
            variant = target.variant if target is not None else self._kit_settings(tool)[0] if kind else None
            divided = (tool == "measure" and variant != "heads") or tool == "rhythm"
            names = tuple(n for n in names if (n != "kit_text" or (kind is not None and kind.text_field))
                          and (n != "kit_parts" or divided)
                          and (n != "kit_div" or divided)
                          and (n != "kit_marks" or (tool == "measure" and variant != "frame"))
                          and (n != "kit_labels" or (tool == "measure" and variant != "frame"))
                          and (n != "kit_note" or tool == "tag"))
            if getattr(self, "_density", "full") == "compact" and divided:
                # Compact (a narrow monitor): the divisions, opacity and color
                # first; naming (names, label text, the Names switch) waits
                # for a wider toolbar.
                names = tuple(n for n in names if n not in ("kit_marks", "kit_labels", "kit_text"))
        if ctx == "select_spotlight" and not sel_mod.rotatable(self.selection):
            names = tuple(n for n in names if n != "rotation")   # a lasso spotlight turns with its points
        if ctx == "select_spotlight" and getattr(self, "_density", "full") == "compact":
            # Compact: its rotation handle turns it; the field waits for a wider toolbar.
            names = tuple(n for n in names if n != "rotation")
        return names

    def _row_widths(self):
        """(tool row, current properties row) widths, laid out as shown."""
        shown = [self._props_sections[n] for n in self._props_for(self._props_context())]
        for i, w in enumerate(shown):
            w.divider.setVisible(i > 0)
            # the first section starts flush (no divider, no gap)
            w.layout().itemAt(1).changeSize(0 if i == 0 else self._props_gap - theme.M.sm, 0)
            w.layout().invalidate()  # a changed hint text, a hidden field
            w.updateGeometry()       # and the bar's cached size for it
        row = sum(w.sizeHint().width() for w in shown) + self._props_gap * max(0, len(shown) - 1)
        top_layout = self.panel.layout().itemAt(0).layout()
        top_layout.invalidate()
        return top_layout.sizeHint().width(), row

    def _return_focus(self):
        self.setFocus()

    def _props_context(self):
        if self._text_edit is not None or self.mode == "text":
            return "text"
        if self.mode == "select":
            if self.group:
                return "select_group"
            return "select_none" if self.selection is None else self._stroke_context(self.selection)
        if self.mode in SHAPES:
            return "shape"
        if self.mode in crit_kinds.KINDS:
            return "kit"
        return self.mode

    @staticmethod
    def _stroke_context(s):
        """The properties context of one selected stroke."""
        if s.shape is None:
            return "select_freehand"
        if s.shape in crit_kinds.KINDS:
            return "select_kit"
        if s.shape == "text":
            return "select_text"
        if brush.dims(s):
            return "select_spotlight"   # a region that dims: the spotlight's row
        if s.shape in CRITIQUE:
            return "select_" + s.shape
        return "select_shape" if sel_mod.rotatable(s) else "select_line"

    def selected(self):
        """Everything selected: the group, the one selection, or nothing."""
        return list(self.group) if self.group else [self.selection] if self.selection is not None else []

    def _set_selected(self, items):
        """Select `items` (any number), in history order."""
        order = {id(st): i for i, st in enumerate(self.history)}
        items = sorted({id(st): st for st in items if id(st) in order}.values(), key=lambda st: order[id(st)])
        if len(items) <= 1:
            self.group = []
            self.selection = None
            if items:
                self._set_selection(items[0])
            else:
                self._sync_text_bar()
                self.update()
            return
        self.group = items
        self.selection = None
        self._sync_text_bar()
        self.update()

    def _update_preset_chip(self):
        key = self.brush_preset
        dpr = max(1.0, float(self.devicePixelRatioF()))
        # In ink, like the rest of the chrome: the stroke shows the brush,
        # the swatch beside it the color.
        self.preset_btn.setIcon(icons.themed(lambda: QIcon(brush_preview.preview(key, theme.P.ink, 48, 22, dpr,
                                                                                 size=3.0))))
        self.preset_btn.setToolTip(f"Brush: {self._preset_label(key)} (click to choose, or click the Brush "
                                   "tool again)")

    def _sync_text_bar(self):
        """Show the properties for the current tool or selection, and none
        while the toolbar is hidden on purpose (Tab, screenshots,
        pass-through)."""
        bar = getattr(self, "props_bar", None)
        if bar is None or not hasattr(self, "_props_sections"):
            return
        self._sync_line_style()
        panel_off = self.panel.isHidden() and self.panel.testAttribute(Qt.WidgetAttribute.WA_WState_ExplicitShowHide)
        ctx = self._props_context()
        wanted = set() if panel_off else set(self._props_for(ctx))
        for name, w in self._props_sections.items():
            w.setVisible(name in wanted)
        if wanted:
            self._update_preset_chip()
            for style, b in self.eraser_style_btns.items():
                b.setChecked(style == self.eraser_style)
            for shape, b in self.shape_type_btns.items():
                b.setChecked(shape == self.mode)
            self._sync_critique_widgets()
            self._sync_kit_widgets()
            self._sync_outline_field()
            self._sync_fill()
            self._sync_angle_field(self.selection)
            self.props_hint.setText(self._HINTS.get(ctx, ""))
            self._sync_size_slider()
            self._sync_opacity_slider()
            self._sync_color_swatch()
        bar.setVisible(bool(wanted))
        self._fit_panel_width()
        # Lay the row out for its new sections now. The bar keeps its size
        # when only a section's text or visibility changes, and Qt then
        # leaves the old geometry in place (a clipped hint).
        bar.layout().invalidate()
        bar.layout().setGeometry(bar.rect())
        if hasattr(self, "toast_label"):
            self._place_chrome()

    # -- More menu and Preferences ----------------------------------------------

    def _menu_popup(self):
        menu = PanelFrame()
        theme.style(menu, theme.toolbar_style, theme.field_style, theme.menu_style)
        v = QVBoxLayout(menu)
        v.setContentsMargins(6, 6, 6, 6)
        v.setSpacing(1)
        return menu, v

    def _menu_item(self, menu, layout, icon_name, text, shortcut, tooltip, slot, checkable=False, close=True):
        b = MenuRow(menu, icons.build_icon(icon_name) if icon_name else None, text, shortcut)
        b.setCheckable(checkable)
        b.setToolTip(tooltip)

        def run(checked=False, slot=slot):
            if close and menu.isVisible():
                # Close first: a screenshot or selection must not see the
                # menu, and the next popup opens from the toolbar.
                menu.close()
                QTimer.singleShot(0, slot)
            else:
                slot()
        b.clicked.connect(run)
        layout.addWidget(b)
        return b

    @staticmethod
    def _menu_heading(menu, layout, text, first=False):
        if not first:
            rule = QFrame(menu)
            rule.setObjectName("Rule")
            rule.setFixedHeight(1)
            layout.addSpacing(3)
            layout.addWidget(rule)
            layout.addSpacing(3)
        label = QLabel(text, menu)
        label.setObjectName("MenuHeading")
        layout.addWidget(label)

    def _build_more_menu(self):
        """Canvas, export and application commands, menu style: icon, name,
        shortcut on the right."""
        menu, v = self._menu_popup()
        item = lambda *a, **k: self._menu_item(menu, v, *a, **k)  # noqa: E731

        self._menu_heading(menu, v, "CANVAS", first=True)
        self.region_btn = item("close_capture", "Close capture", "", "Close the capture and draw on the live screen",
                               lambda: self.set_region(None))
        self.fit_btn = item("fit", "Fit capture to screen", "Ctrl+0", "Frame the whole capture", self.frame_capture)
        self.actual_btn = item("actual", "Actual pixels", "Ctrl+1", "One image pixel per screen pixel",
                               self.actual_pixels)

        self._menu_heading(menu, v, "EXPORT")
        self.folder_btn = item("folder", "Screenshots folder", "", "Open the folder screenshots are saved to",
                               self.open_screenshot_folder)

        self._menu_heading(menu, v, "APPLICATION")
        self.pass_btn = item("pass_through", "Pass-through", "F8", "Click through to the desktop",
                             self.toggle_pass_through, checkable=True)
        self.hide_ui_btn = item("hide_ui", "Hide interface", "Tab", "Hide the toolbar", self.toggle_interface)
        self.monitor_btn = item("monitor", "Next monitor", "F7", "Move to the next monitor", self.move_to_next_screen)
        self.prefs_btn = item("settings", "Preferences…", "", "Pen pressure, stabilizer, startup",
                              self._show_prefs)
        self.exit_btn = item("exit", "Exit", "Esc", "Exit (Esc)", self.dismiss)
        menu.setFixedWidth(250)
        return menu

    def _build_prefs(self):
        """Persistent preferences for the whole app: appearance, diagnostics,
        startup and reset. How the brush feels (pressure response,
        stabilizer, brush cursor) is in Brush options, beside the brushes."""
        pop, v = self._menu_popup()
        v.setContentsMargins(12, 10, 12, 12)
        v.setSpacing(6)
        v.addWidget(PanelHeader(pop, "Preferences", "prefs", icons.build_icon("settings", size=16),
                                "App-wide settings", level="full"))
        v.addSpacing(2)
        self._menu_heading(pop, v, "APPEARANCE", first=True)
        r = QHBoxLayout()
        r.setSpacing(2)
        self.appearance_buttons = {}
        for name in theme.APPEARANCES:
            b = seg_button(pop, name.capitalize(),
                           "Follow the Windows app mode" if name == "system" else f"{name.capitalize()} interface",
                           lambda checked=False, n=name: self._set_appearance(n), checkable=True)
            r.addWidget(b)
            self.appearance_buttons[name] = b
        r.addStretch(1)
        v.addLayout(r)
        self._menu_heading(pop, v, "DIAGNOSTICS")
        self.diag_btn = MenuRow(pop, None, "Show input diagnostic", "Ctrl+Shift+I")
        self.diag_btn.setCheckable(True)
        self.diag_btn.setToolTip("Raw and processed pen pressure, tilt, device and brush diameter")
        self.diag_btn.clicked.connect(lambda checked: self.toggle_input_diag())
        v.addWidget(self.diag_btn)
        self.startup_heading = QWidget(pop)
        sh = QVBoxLayout(self.startup_heading)
        sh.setContentsMargins(0, 0, 0, 0)
        self._menu_heading(self.startup_heading, sh, "STARTUP")
        v.addWidget(self.startup_heading)
        self.autostart_btn = MenuRow(pop, None, "Start with Windows", "")
        self.autostart_btn.setCheckable(True)
        self.autostart_btn.setToolTip("Start Crit Overlay when you sign in")
        self.autostart_btn.clicked.connect(lambda checked: self.autostart_toggled.emit(checked))
        v.addWidget(self.autostart_btn)
        self.autostart_btn.hide()  # until app.py says autostart is available
        self.startup_heading.hide()
        self._menu_heading(pop, v, "RESET")
        self.factory_reset_btn = MenuRow(pop, icons.build_icon("rotate"), "Reset to factory defaults…")
        self.factory_reset_btn.setToolTip("Every preference back to how Crit Overlay ships (asks first)")
        self.factory_reset_btn.clicked.connect(lambda: self._ask_factory_reset(True))
        v.addWidget(self.factory_reset_btn)
        # Confirmation in place (no dialog: a modal would take the pen's
        # focus away from the overlay).
        self.factory_reset_confirm = QWidget(pop)
        c = QVBoxLayout(self.factory_reset_confirm)
        c.setContentsMargins(4, 2, 0, 2)
        c.setSpacing(6)
        note = QLabel("Reset every preference? Colors, brushes, text, margin, recent colors, favorites and "
                      "toolbar positions go back to the defaults. The capture and its annotations stay.",
                      self.factory_reset_confirm)
        note.setObjectName("Hint")
        note.setWordWrap(True)
        c.addWidget(note)
        r = QHBoxLayout()
        r.setSpacing(2)
        for text, slot in (("Reset", self._confirm_factory_reset), ("Cancel", lambda: self._ask_factory_reset(False))):
            b = seg_button(self.factory_reset_confirm, text, slot=slot)
            r.addWidget(b)
            if text == "Reset":
                self.factory_reset_ok = b
        r.addStretch(1)
        c.addLayout(r)
        v.addWidget(self.factory_reset_confirm)
        self.factory_reset_confirm.hide()
        pop.setFixedWidth(276)
        return pop

    def _ask_factory_reset(self, ask):
        self.factory_reset_btn.setVisible(not ask)
        self.factory_reset_confirm.setVisible(ask)
        self.prefs_popup.adjustSize()

    def _confirm_factory_reset(self):
        self._ask_factory_reset(False)
        self.reset_to_factory_defaults()

    def _sync_prefs(self):
        for name, b in self.appearance_buttons.items():
            b.setChecked(name == self.appearance)

    def _set_appearance(self, name):
        """Save the appearance and switch the running interface to it."""
        if name not in theme.APPEARANCES:
            return
        self.appearance = name
        self._save_settings()
        self._sync_prefs()
        self._apply_appearance()

    def reset_to_factory_defaults(self):
        """Every preference back to its factory default (AppConfig) and the
        session to its starting state: brush tool, margin, backdrop, guides
        and view mode off. The capture and its annotations stay; they are
        work, not settings. Preferences asks for confirmation first."""
        self._commit_text()
        self._set_selection(None)
        self._apply_preferences(self._config.reset_preferences())
        self.margin_enabled = C.DEFAULT_MARGIN_ENABLED
        self.backdrop = C.DEFAULT_BACKDROP
        fresh = guides_mod.GuideSettings()
        self.set_guides(**{name: getattr(fresh, name) for name in guides_mod.GuideSettings.__slots__})
        self.analysis.include_in_export = False
        self.reset_analysis()
        self._reset_critique_settings()
        self._sync_critique_widgets()
        self._set_mode("brush")
        self._apply_appearance()
        self._update_preset_chip()
        self._sync_size_slider()
        self._sync_opacity_slider()
        self._sync_color_swatch()
        self._set_smoothing(int(round(self.smoothing * 100)))
        self._sync_font_widgets()
        self._sync_text_size_widgets()
        self._sync_text_bar()
        self._sync_prefs()
        self._region_settings_changed(self.drawable_rect())
        self._place_chrome()
        self.update()
        self._flush_settings()
        self._toast("Preferences reset to factory defaults")

    def _apply_appearance(self, *_scheme):
        """Repaint the interface in the palette the appearance resolves to
        (System changes with Windows). Widgets stay as they are, so the
        capture, annotations, history, tools and panel positions do too."""
        if theme.resolve(self.appearance) == theme.P.name:
            return
        theme.use_appearance(self.appearance)
        theme.refresh_widgets()
        self.update()

    def _show_prefs(self):
        self._ask_factory_reset(False)
        self._sync_prefs()
        place_popup(self.prefs_popup, self.more_btn, align="right")

    def _show_more_menu(self):
        # With a capture, Esc first backs out a step (a text edit, a
        # selection), so it is shown as the shortcut only when it hides at once.
        self.exit_btn.set_shortcut("" if self.capture is not None else "Esc")
        for b in (self.fit_btn, self.actual_btn):
            b.setEnabled(self.capture is not None)
        self.pass_btn.setChecked(self.pass_through)
        self._refresh_region_button()
        place_popup(self.more_menu, self.more_btn, align="right")

    def set_autostart_checked(self, checked):
        """Called by app.py: offer Start with Windows in Preferences with its
        current state."""
        self.startup_heading.show()
        self.autostart_btn.show()
        self.autostart_btn.setChecked(bool(checked))

    def open_screenshot_folder(self):
        folder = self._last_good_screenshot_dir or paths.current().screenshot_dir_candidates(
            self._screenshot_dir_override)[0]
        try:
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))  # noqa: S606 - user action, our own folder
        except Exception:
            logger.warning("Couldn't open %s", folder, exc_info=True)
            self.status_changed.emit(f"Couldn't open {folder}")

    def toggle_interface(self):
        """Tab: hide or show the toolbar. Drawing and every shortcut keep
        working while hidden."""
        if self.pass_through or self.capture_pending():
            return
        self._ui_hidden = not self._ui_hidden
        self.hover_tip.hide()
        self.panel.setVisible(not self._ui_hidden)
        self._sync_canvas_strip()
        self._sync_text_bar()
        if self._ui_hidden:
            self.status_changed.emit("Interface hidden. Tab shows it")

    def capture_pending(self):
        return self._grabbing or self._capturing

    def _text_style_changed(self, what=None):
        te = self._text_edit
        style = TextStyle(self.text_family, self.text_weight, self.text_align)
        size = self.text_size / self._view_scale()
        if te is not None:
            te.font = style
            te.size = size
            self.setFocus()
            self.update()
        elif self.selection is not None and self.selection.shape == "text" and what is not None:
            def apply(s):
                if what == "size":
                    s.size = size
                else:
                    s.font = style
            self._modify_selection(apply, merge_key="text_" + what)
        self._save_settings()

    def _set_text_family(self, family):
        self.text_family = text_fonts.family(family)
        # Keep the weight where the new family has it, else the nearest.
        self.text_weight = text_fonts.weight(self.text_family, self.text_weight)
        self._sync_font_widgets()
        self._text_style_changed("family")

    def _sync_font_widgets(self):
        """The font chip shows text_family at text_weight; the typography
        panel, while open, follows."""
        family, weight = self.text_family, self.text_weight
        chip = getattr(self, "font_chip", None)
        if chip is not None:
            def glyph():
                pm = QPixmap(40, 32)
                pm.setDevicePixelRatio(2)
                pm.fill(Qt.GlobalColor.transparent)
                p = QPainter(pm)
                p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
                f = QFont(family)
                f.setPixelSize(14)
                f.setWeight(QFont.Weight(int(weight)))
                p.setFont(f)
                p.setPen(QColor(theme.P.ink))
                p.drawText(QRectF(0, 0, 20, 16), Qt.AlignmentFlag.AlignCenter, "Aa")
                p.end()
                return QIcon(pm)
            chip.setIcon(icons.themed(glyph))
            label = font_chip_label(family, weight)
            chip.setText(ChipButton._display(label))
            chip._label = label
            chip.setToolTip(f"{family} {text_fonts.WEIGHT_NAMES.get(weight, weight)}: typography panel "
                            "(or click the Text tool again)")
        self._sync_text_popup()

    def _sync_text_popup(self):
        pop = getattr(self, "_text_popup", None)
        if pop is not None and pop.isVisible():
            pop.sync()

    def _on_text_button(self):
        was_text = self.mode == "text"
        self._set_mode("text")
        if was_text:
            self._show_text_popup(self.text_btn)

    def _show_text_popup(self, anchor):
        if getattr(self, "_text_popup", None) is None:
            self._text_popup = TypographyPopup(self)
        self._text_popup.show_below(anchor)

    def _show_text_color_popup(self, anchor):
        if getattr(self, "_text_color_popup", None) is None:
            self._text_color_popup = ColorPopup(self)
        self._text_color_popup.show_below(anchor)

    def _set_text_size(self, value):
        self.text_size = int(value)
        self._sync_text_size_widgets()
        self._text_style_changed("size")

    def _sync_text_size_widgets(self):
        for widget in (self.text_size_slider, self.text_size_label):
            widget.blockSignals(True)
            widget.setValue(self.text_size)
            widget.blockSignals(False)
        self._sync_text_popup()

    def _set_text_weight(self, weight):
        self.text_weight = text_fonts.weight(self.text_family, weight)
        self._sync_font_widgets()
        self._text_style_changed("weight")

    def _set_text_align(self, align):
        self.text_align = align
        for a, btn in self.align_btns.items():
            btn.setChecked(a == align)
        self._text_style_changed("align")
        self._sync_text_popup()

    # -- text editing -------------------------------------------------------

    def _in_drawable(self, pos):
        if self.capture is not None:
            return self._doc_outer().contains(QPointF(pos))
        return self.region is None or self.drawable_rect().contains(QPointF(pos).toPoint())

    def _begin_text(self, stroke, original=None, caret_at=None):
        """Start typing into `stroke`. With `original`, it is a copy of that
        committed annotation, which is hidden from the canvas meanwhile."""
        self._text_edit = stroke
        self._editor = TextEditor(stroke)
        self._text_original = original
        if original is not None:
            self._hidden_stroke = original
            self._rebuild_canvas()
            if caret_at is not None:
                self._editor.place(sel_mod.to_local(stroke, caret_at))
        self.history.redo_stack.clear()
        self._refresh_history_buttons()
        self.activateWindow()
        self.setFocus()
        self.update()

    def _end_text_edit(self):
        te, original = self._text_edit, self._text_original
        self._text_edit = self._editor = self._text_original = None
        self._text_dragging = False
        if self._hidden_stroke is not None:
            self._hidden_stroke = None
            self._rebuild_canvas()
        return te, original

    def _commit_text(self):
        if self._text_edit is None:
            return
        te, original = self._end_text_edit()
        keep = bool(te.text.strip())
        if original is not None:
            if keep:
                self.history.replace(original, te)
            else:
                self.history.change([original], [])
            self._rebuild_canvas()
            self.selection = te if keep and self.mode == "select" else None
        elif keep:
            self.history.commit(te)
            self._commit_stroke_to_canvas(te)
        self._refresh_history_buttons()
        self._sync_text_bar()
        self.update()

    def _cancel_text(self):
        if self._text_edit is not None:
            self._end_text_edit()
            self.update()

    def _annotation_press(self, pos, modifiers=Qt.KeyboardModifier.NoModifier):
        """A press in stroke coordinates for the text and select tools.
        Returns True if handled (the press must not start a stroke)."""
        te = self._text_edit
        if te is not None:
            outer = pos
            pos = sel_mod.to_local(te, pos)
            if brush.text_rect(te).adjusted(-8, -8, 8, 8).contains(pos):
                # Double-click selects a word, triple-click a line.
                now = time.monotonic()
                last, clicks = self._text_clicks
                clicks = clicks + 1 if now - last < QApplication.doubleClickInterval() / 1000.0 else 1
                self._text_clicks = (now, clicks)
                if clicks == 2:
                    self._editor.select_word_at(pos)
                elif clicks >= 3:
                    self._editor.select_line_at(pos)
                else:
                    self._editor.place(pos, extend=bool(modifiers & Qt.KeyboardModifier.ShiftModifier))
                    self._text_dragging = True
                self.update()
                return True
            self._commit_text()
            pos = outer
            if self.mode != "select":
                return True  # a click outside only commits
        shift = bool(modifiers & Qt.KeyboardModifier.ShiftModifier)
        if (modifiers & Qt.KeyboardModifier.ControlModifier and self.mode != "select" and not self.pass_through
                and self.capture is not None
                and (self.mode not in ("brush", "eraser")
                     or sel_mod.topmost_hit(self.history, pos, self._select_tolerance()) is not None)):
            # (Brush and eraser: only on an annotation, so a stroke begun with
            # Ctrl still held, after Ctrl+Z, paints.)
            # Ctrl: Select until Ctrl is let go (keyReleaseEvent), in any tool.
            self._spring_select()
        if self.mode == "select":
            self._select_press(pos, shift)
            return True
        if self.mode in crit_kinds.KINDS:
            return self._kit_press(pos)
        if self.mode in SHAPES or self.mode in CRITIQUE:
            return self._own_press(pos)
        if self.mode != "text":
            return False
        if self.pass_through or not self._in_drawable(pos):
            return True
        # With the Text tool, clicking an existing text edits it (so does a
        # double-click with Select) instead of starting another on top.
        hit = sel_mod.topmost_hit(self.history, pos, self._select_tolerance())
        if hit is not None and hit.shape == "text":
            self._begin_text(sel_mod.absorb(self.history, hit), original=hit, caret_at=pos)
            return True
        stroke = Stroke(self.color, self.text_size / self._view_scale(), self.opacity, shape="text")
        stroke.font = TextStyle(self.text_family, self.text_weight, self.text_align)
        stroke.points = [(QPointF(pos), brush.SHAPE_PRESSURE)]
        self._begin_text(stroke)
        return True

    def _text_key(self, event):
        ed = self._editor
        key = event.key()
        mods = event.modifiers()
        ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
        shift = bool(mods & Qt.KeyboardModifier.ShiftModifier)
        moves = {
            Qt.Key.Key_Left: "word_left" if ctrl else "left",
            Qt.Key.Key_Right: "word_right" if ctrl else "right",
            Qt.Key.Key_Up: "up",
            Qt.Key.Key_Down: "down",
            Qt.Key.Key_Home: "start" if ctrl else "home",
            Qt.Key.Key_End: "finish" if ctrl else "end",
        }
        clipboard = QApplication.clipboard()
        if key == Qt.Key.Key_Escape:
            self._cancel_text()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            # Enter accepts (Ctrl+Enter too); Shift+Enter breaks the line.
            if shift and not ctrl:
                ed.insert("\n")
            else:
                self._commit_text()
        elif key == Qt.Key.Key_Backspace:
            ed.backspace(word=ctrl)
        elif key == Qt.Key.Key_Delete:
            ed.delete(word=ctrl)
        elif ctrl and key == Qt.Key.Key_Z:
            (ed.redo if shift else ed.undo)()
        elif ctrl and key == Qt.Key.Key_Y:
            ed.redo()
        elif key in moves:
            ed.move(moves[key], extend=shift)
        elif ctrl and key == Qt.Key.Key_A:
            ed.select_all()
        elif ctrl and key in (Qt.Key.Key_C, Qt.Key.Key_X):
            if ed.has_selection():
                clipboard.setText(ed.selected_text())
                if key == Qt.Key.Key_X:
                    ed.insert("")
        elif ctrl and key == Qt.Key.Key_V:
            pasted = clipboard.text().replace("\r\n", "\n").replace("\r", "\n")
            ed.insert("".join(ch for ch in pasted if ch == "\n" or ch.isprintable()))
        else:
            typed = event.text()
            if typed and typed.isprintable():
                ed.insert(typed)
        event.accept()
        self.update()

    # Keys that keep their shortcut while typing: they commit the text
    # first (see the methods they call).
    _TEXT_PASSTHROUGH_KEYS = (Qt.Key.Key_F7, Qt.Key.Key_F8, Qt.Key.Key_F9)

    def event(self, event):
        # Trackpad pinch zooms a capture around the fingers.
        if (event.type() == QEvent.Type.NativeGesture and getattr(self, "capture", None) is not None
                and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture):
            self.zoom_at(event.position(), 1.0 + event.value())
            return True
        # While typing, claim every key before the application shortcuts
        # see it, so B, E, [ and the rest type instead of switching tools.
        if (event.type() == QEvent.Type.ShortcutOverride and getattr(self, "_text_edit", None) is not None
                and event.key() not in self._TEXT_PASSTHROUGH_KEYS):
            event.accept()
            return True
        return super().event(event)

    def _paint_live_text(self, painter):
        te = self._text_edit
        layer = brush.render_shape_layer(te, self._canvas_dpr())
        painter.save()
        if layer is not None:
            pixmap, origin = layer
            painter.setOpacity(max(0.01, min(1.0, te.opacity)))
            painter.drawPixmap(origin, pixmap)
            painter.setOpacity(1.0)
        # Frame, highlight and caret are in the text's local coordinates.
        painter.setTransform(brush.local_transform(te), True)
        frame = QPen(QColor(255, 255, 255, 170), 1, Qt.PenStyle.DashLine)
        frame.setCosmetic(True)
        painter.setPen(frame)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        pad = 4 / self._view_scale()
        painter.drawRect(brush.text_rect(te).adjusted(-pad, -pad, pad, pad))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(*theme.rgba_tuple(theme.P.active, 120)))
        for rect in self._editor.selection_rects():
            painter.drawRect(rect)
        caret = QPen(QColor(te.color), 2)
        caret.setCosmetic(True)
        painter.setPen(caret)
        painter.drawLine(*self._editor.caret_line())
        painter.restore()

    def _paint_floating_group(self, painter):
        """A dragged multi-selection or drawing. Drawings show the layer
        rendered at the press, moved; the brush engine repaints them once,
        where they land."""
        drag = self._drag or {}
        dx, dy = drag.get("delta", (0.0, 0.0))
        layers = drag.get("layers", {})
        for src, item in zip(drag.get("srcs", ()), self._floating_group):
            found = layers.get(id(src))
            if item.shape is not None:
                self._paint_floating(painter, item)
            elif found is not None:
                pixmap, origin = found
                painter.save()
                painter.setOpacity(max(0.01, min(1.0, item.opacity)))
                painter.drawPixmap(QPointF(origin) + QPointF(dx, dy), pixmap)
                painter.restore()
            else:
                self._draw_stroke(painter, item)

    def _paint_floating(self, painter, stroke):
        layer = brush.render_shape_layer(stroke, self._canvas_dpr())
        if layer is None:
            return
        pixmap, origin = layer
        painter.save()
        painter.setOpacity(max(0.01, min(1.0, brush.composite_opacity(stroke))))
        painter.drawPixmap(origin, pixmap)
        painter.restore()

    _HANDLE_PX = 7

    def _paint_selection(self, painter):
        """Outline and handles, in window coordinates at a fixed on-screen
        size. Painted on the window only, never into the canvas, and not
        while capturing, so they never reach a screenshot."""
        stroke = self._floating or self.selection
        angle = stroke.rotation if sel_mod.rotatable(stroke) else 0.0
        pad = 3 / self._view_scale()
        m = brush.local_transform(stroke)
        outlines = [QPolygonF([self._to_view(p) for p in m.map(QPolygonF(r.adjusted(-pad, -pad, pad, pad)))])
                    for r in sel_mod.outline_rects(stroke)]
        outline = outlines[0]
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, bool(angle) or self.capture is not None
                              and (self.capture.flip_h or self.capture.flip_v))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        pal = theme.P
        # Ink dashes on a light halo: readable over dark and light artwork.
        for poly in outlines:
            painter.setPen(QPen(QColor(*theme.rgba_tuple(pal.surface, 190)), 3))
            painter.drawPolygon(poly)
            painter.setPen(QPen(QColor(pal.ink), 1, Qt.PenStyle.DashLine))
            painter.drawPolygon(poly)
        points = sel_mod.handles(stroke, self._rotate_distance())
        rotate = points.pop("rotate", None)
        drag = self._drag
        rotating = drag is not None and drag["kind"] == "rotate"
        if rotate is not None:
            # A stem from the top edge to the round rotation handle, amber
            # while it turns.
            top = (outline[0] + outline[1]) / 2
            v = self._to_view(rotate)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(QPen(QColor(*theme.rgba_tuple(pal.surface, 190)), 3))
            painter.drawLine(top, v)
            painter.setPen(QPen(QColor(pal.ink), 1))
            painter.drawLine(top, v)
            painter.setBrush(QColor(pal.active if rotating else pal.surface))
            r = self._HANDLE_PX / 2 + 1.5
            painter.drawEllipse(v, r, r)
        h = self._HANDLE_PX
        painter.setPen(QPen(QColor(pal.ink), 1))
        painter.setBrush(QColor(pal.surface))
        for point in points.values():
            v = self._to_view(point)
            painter.save()
            painter.translate(v)
            painter.rotate(angle)
            painter.drawRect(QRectF(-h / 2, -h / 2, h, h))
            painter.restore()
        if rotating and drag["moved"] and "pos" in drag:
            self._paint_angle_readout(painter, self._to_view(drag["pos"]), stroke.rotation)
        painter.restore()

    def _paint_group(self, painter):
        """A multi-selection: each member's outline as a single selection
        draws it, without handles, inside one box with corner ticks and a
        count. Window coordinates, never in a screenshot."""
        members = self._floating_group or self.group
        if not members:
            return
        pal = theme.P
        pad = 3 / self._view_scale()
        box = QRectF()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for m in members:
            for r in sel_mod.outline_rects(m):
                poly = QPolygonF([self._to_view(q) for q in
                                  brush.local_transform(m).map(QPolygonF(r.adjusted(-pad, -pad, pad, pad)))])
                box = box.united(poly.boundingRect())
                painter.setPen(QPen(QColor(*theme.rgba_tuple(pal.surface, 190)), 3))
                painter.drawPolygon(poly)
                painter.setPen(QPen(QColor(pal.ink), 1, Qt.PenStyle.DotLine))
                painter.drawPolygon(poly)
        if len(members) > 1:
            box = box.adjusted(-4, -4, 4, 4)
            tick = 8
            for corner, (sx, sy) in ((box.topLeft(), (1, 1)), (box.topRight(), (-1, 1)),
                                     (box.bottomLeft(), (1, -1)), (box.bottomRight(), (-1, -1))):
                for width, color in ((3, QColor(*theme.rgba_tuple(pal.surface, 190))), (1.4, QColor(pal.ink))):
                    painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.SquareCap))
                    painter.drawLine(corner, corner + QPointF(tick * sx, 0))
                    painter.drawLine(corner, corner + QPointF(0, tick * sy))
            if not self._floating_group:
                self._paint_pill(painter, QPointF(box.left(), box.top() - 26), f"{len(members):02d} SELECTED")
        painter.restore()

    def _paint_marquee(self, painter):
        """The marquee: a dotted ink frame on a halo over a faint tint (the
        lasso: the same, along the line drawn)."""
        start, end, _additive, _base = self._marquee
        pal = theme.P
        if self._lasso is not None:
            poly = QPolygonF([self._to_view(q) for q in self._lasso] + [self._to_view(end)])
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(*theme.rgba_tuple(pal.active, 36)))
            painter.drawPolygon(poly)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(*theme.rgba_tuple(pal.surface, 190)), 3))
            painter.drawPolygon(poly)
            painter.setPen(QPen(QColor(pal.ink), 1, Qt.PenStyle.DotLine))
            painter.drawPolygon(poly)
            painter.restore()
            return
        r = QRectF(self._to_view(start), self._to_view(end)).normalized()
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.fillRect(r, QColor(*theme.rgba_tuple(pal.active, 36)))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(*theme.rgba_tuple(pal.surface, 190)), 3))
        painter.drawRect(r)
        painter.setPen(QPen(QColor(pal.ink), 1, Qt.PenStyle.DotLine))
        painter.drawRect(r)
        painter.restore()

    def _paint_angle_readout(self, painter, at, angle):
        """A small pill beside the pointer showing the angle while rotating."""
        self._paint_readout(painter, at, f"{angle:.0f}\u00b0")

    def _paint_readout(self, painter, at, text):
        """A small pill beside the pointer (rotation angle, margin width,
        selection size)."""
        self._paint_pill(painter, QPointF(at.x() + 16, at.y() + 14), text)

    @staticmethod
    def _paint_pill(painter, top_left, text, center=False, right=False):
        """A readout in the tooltip's colors and the interface face, with
        tabular figures so a changing value doesn't jitter. `center` puts
        `top_left`'s x at the middle of the pill, `right` at its right."""
        pal = theme.P
        font = QFont(theme.MONO_FAMILY)   # canvas readouts are numbers: IBM Plex Mono
        font.setPixelSize(theme.T.value_px + 1)
        font.setWeight(QFont.Weight.Medium)
        try:  # tabular figures; QFont.Tag("tnum") needs PySide6 6.8 (6.7 has the type, not this constructor)
            font.setFeature(QFont.Tag("tnum"), 1)
        except (AttributeError, TypeError):
            pass
        painter.save()
        painter.setFont(font)
        fm = QFontMetricsF(font)
        w, h = fm.horizontalAdvance(text) + 16, fm.height() + 8
        x = top_left.x() - (w / 2 if center else w if right else 0)
        box = QRectF(x, top_left.y(), w, h)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(*theme.rgba_tuple(pal.tooltip_bg, 238)))
        painter.drawRoundedRect(box, theme.M.radius_chip, theme.M.radius_chip)
        painter.setPen(QColor(pal.tooltip_ink))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    _ROTATE_HANDLE_PX = 22

    def _rotate_distance(self):
        """How far the rotation handle sits above the top edge, in canvas
        units, for a fixed on-screen distance."""
        return self._ROTATE_HANDLE_PX / self._view_scale()

    # -- select tool ----------------------------------------------------------

    def _select_tolerance(self):
        return 6 / self._view_scale()

    def _set_selection(self, stroke):
        if stroke is self.selection and not self.group:
            return
        self.group = []
        self.selection = stroke
        if stroke is not None and stroke.shape == "text":
            self._show_text_style(stroke)
        self._sync_text_bar()
        self.update()

    def _show_text_style(self, stroke):
        """Point the text bar at a selected text, without editing it."""
        self.text_family = stroke.font.family
        self.text_weight = stroke.font.weight
        self.text_align = stroke.font.align
        self.text_size = int(max(C.MIN_TEXT_SIZE, min(C.MAX_TEXT_SIZE, round(stroke.size * self._view_scale()))))
        self._sync_font_widgets()
        for widget in (self.text_size_slider, self.text_size_label, *self.align_btns.values()):
            widget.blockSignals(True)
        self.text_size_slider.setValue(self.text_size)
        self.text_size_label.setValue(self.text_size)
        for a, btn in self.align_btns.items():
            btn.setChecked(a == self.text_align)
        for widget in (self.text_size_slider, self.text_size_label, *self.align_btns.values()):
            widget.blockSignals(False)

    def _set_rotation(self, angle, merge_key=None):
        """Turn the selection to `angle` degrees about its center. Scrubbing
        the field folds into one undo step (merge_key)."""
        sel = self.selection
        if not sel_mod.rotatable(sel) or self._drag is not None:
            return
        angle = sel_mod.normalize_angle(angle)
        if angle != sel.rotation:
            self._replace_selection(sel_mod.rotated(sel_mod.absorb(self.history, sel), angle), merge_key)
        self._sync_angle_field(self.selection)

    def _sync_angle_field(self, stroke):
        field = getattr(self, "angle_field", None)
        if field is None:
            return
        angle = stroke.rotation if sel_mod.rotatable(stroke) else 0.0
        field.blockSignals(True)
        field.setValue(round(angle), emit=False)
        field.blockSignals(False)
        self.angle_reset.setEnabled(bool(angle))

    def _modify_selection(self, fn, merge_key=None):
        old = self.selection
        new = old.copy()
        fn(new)
        self._replace_selection(new, merge_key)

    def _replace_selection(self, new, merge_key=None):
        self.history.replace(self.selection, new, merge_key)
        self.selection = new
        self._rebuild_canvas()
        self._refresh_history_buttons()
        self.update()

    def _select_press(self, pos, shift=False):
        """Select tool press. Shift+click adds or removes one; a press on
        empty canvas starts a marquee (Shift+marquee adds to the selection)
        and otherwise clears it; a press on something selected moves all of
        it; a drawing moves (no handles)."""
        now = time.monotonic()
        last_time, last_hit = self._last_select_press
        tol = self._select_tolerance()
        current = self.selected()
        if shift:
            hit = sel_mod.topmost_hit(self.history, pos, tol)
            if hit is None:
                self._marquee = (QPointF(pos), QPointF(pos), True, current)
                self._begin_lasso(pos)
                return
            members = [m for m in current if m is not hit] if any(m is hit for m in current) else current + [hit]
            self._set_selected(members)
            if any(m is hit for m in self.selected()):
                self._start_group_move(pos)
            return
        if self._handle_press(pos):
            return
        hit = sel_mod.topmost_hit(self.history, pos, tol)
        self._last_select_press = (now, hit)
        if hit is not None and self.group and any(m is hit for m in self.group):
            self._start_group_move(pos)   # all of the selection moves together
            return
        self._set_selection(hit)
        if hit is None:
            self._marquee = (QPointF(pos), QPointF(pos), False, [])
            self._begin_lasso(pos)
            return
        if hit.shape is None:
            self._start_group_move(pos)   # a drawing moves as its own layer
            return
        double = hit is last_hit and now - last_time < QApplication.doubleClickInterval() / 1000.0
        if double and hit.shape == "text":
            self._last_select_press = (0.0, None)
            self._begin_text(sel_mod.absorb(self.history, hit), original=hit, caret_at=pos)
            return
        if double and hit.shape == "tag":
            self._last_select_press = (0.0, None)
            self._show_note_editor(self.kit_note_btn)
            return
        # A callout's magnified view and its source region move on their own.
        part = sel_mod.callout_part_at(hit, sel_mod.to_local(hit, pos), tol) if hit.shape == "callout" else None
        self._drag = {"kind": "move", "handle": None, "start": QPointF(pos), "orig": hit, "moved": False,
                      "part": part}

    def _handle_press(self, pos):
        """A press on a handle of the selected annotation starts adjusting
        it: resizing, or rotating with the rotation handle. Returns whether
        it did. Select uses it, and so does each tool on its own kind."""
        sel = self.selection
        if sel is None or sel.shape is None or not self.history.contains(sel):
            return False
        handle = sel_mod.handle_at(sel, pos, self._select_tolerance(), self._rotate_distance())
        if handle is None:
            return False
        if handle == "rotate":
            c = sel_mod.center(sel)
            self._drag = {"kind": "rotate", "handle": handle, "start": QPointF(pos), "center": c,
                          "start_angle": math.degrees(math.atan2(pos.y() - c.y(), pos.x() - c.x())),
                          "orig": sel, "moved": False}
            return True
        # Keep where on the handle it was grabbed, so the handle stays under
        # the pointer instead of jumping to it.
        grip = sel_mod.handles(sel)[handle]
        self._drag = {"kind": "resize", "handle": handle, "start": QPointF(pos),
                      "offset": QPointF(grip.x() - pos.x(), grip.y() - pos.y()), "orig": sel, "moved": False}
        return True

    # -- the tool rule ------------------------------------------------------------------------
    #
    # Every drawing tool works the same way on existing work: a drag always
    # draws something new (over anything), a click on an annotation of the
    # tool's own kind selects it (its handles and its properties row,
    # without changing tools), and that annotation's handles adjust it.
    # Moving, a marquee and other kinds are Select's: V, or Ctrl held in any
    # tool (Select until Ctrl is let go).

    @staticmethod
    def _tool_kind(shape):
        """What a tool counts as its own: every instrument for an instrument
        tool, every shape for a shape tool, and the same critique tool."""
        if shape in crit_kinds.KINDS:
            return "instrument"
        if shape in SHAPES:
            return "shape"
        return shape

    def _own_hit(self, pos):
        """The topmost annotation of the active tool's own kind at pos."""
        kind = self._tool_kind(self.mode)
        tol = self._select_tolerance()
        return next((st for st in reversed(list(self.history))
                     if self._tool_kind(self._tool_of(st)) == kind and sel_mod.hit(st, pos, tol)), None)

    def _pick(self, st):
        """Select `st` in its own tool: its settings edit it alone."""
        self._set_selection(st)
        self._last_made = None
        self._sync_critique_widgets()
        self._sync_line_style()
        self._sync_size_slider()
        self._sync_opacity_slider()
        self._sync_color_swatch()
        self.update()

    def _own_press(self, pos):
        """A press with a shape or critique tool: a handle of the selected
        annotation of its kind adjusts it; a marker on a marker selects it
        (markers go down on the press); anything else draws (False)."""
        if self.pass_through:
            return True
        sel = self.selection
        if (sel is not None and self._tool_kind(self._tool_of(sel)) == self._tool_kind(self.mode)
                and self._handle_press(pos)):
            return True
        if self.mode == "marker":
            hit = self._own_hit(pos)
            if hit is not None:
                self._pick(hit)
                return True
        return False

    def _spring_select(self):
        """Ctrl held with a drawing tool: Select for as long as Ctrl is."""
        tool = self.mode
        self._set_mode("select")
        self._spring_from = tool

    def _spring_back(self):
        """Ctrl let go: back to the tool it was held in. An annotation of
        that tool's kind stays selected there; others are let go."""
        tool, self._spring_from = self._spring_from, None
        if tool is None or self.mode != "select":
            return
        if self._drag is not None or self._marquee is not None:
            self._spring_from = tool   # mid-gesture: when it ends
            return
        keep = self.selection if (self.selection is not None and not self.group
                                  and self._tool_kind(self._tool_of(self.selection)) == self._tool_kind(tool)) else None
        self._set_mode(tool)
        if keep is not None and self.history.contains(keep):
            self._pick(keep)

    def _start_group_move(self, pos):
        self._drag = {"kind": "group", "start": QPointF(pos), "moved": False, "orig": self.selected()}

    def _snap_delta(self, dx, dy, members):
        """A move that takes a drawing goes in whole canvas pixels, so the
        brush engine repaints it pixel for pixel (its replay is
        deterministic) on screen and in the export alike."""
        if not any(m.shape is None for m in members):
            return dx, dy
        dpr = self._canvas_dpr()
        return round(dx * dpr) / dpr, round(dy * dpr) / dpr

    def _annotation_move(self, pos):
        if self._text_dragging and self._editor is not None:
            self._editor.place(sel_mod.to_local(self._text_edit, pos), extend=True)
            self.update()
            return
        if self._marquee is not None:
            start, _end, additive, base = self._marquee
            self._marquee = (start, QPointF(pos), additive, base)
            if self._lasso is not None:
                last = self._lasso[-1]
                if math.hypot(pos.x() - last.x(), pos.y() - last.y()) * self._view_scale() >= 2:
                    self._lasso.append(QPointF(pos))
            self.update()
            return
        drag = self._drag
        if drag is not None and drag["kind"] == "group":
            dx, dy = pos.x() - drag["start"].x(), pos.y() - drag["start"].y()
            if not drag["moved"]:
                if max(abs(dx), abs(dy)) * self._view_scale() < 3:
                    return
                drag["moved"] = True
                drag["srcs"] = [sel_mod.absorb(self.history, m) for m in drag["orig"]]
                # Drawings drag as their rendered layer (the brush engine
                # repaints them once, where they land).
                dpr = self._canvas_dpr()
                drag["layers"] = {id(src): brushes.freehand_layer(src, dpr, cache=False)
                                  for src in drag["srcs"] if src.shape is None}
                self._hidden_ids = {id(m) for m in drag["orig"]}
                self._rebuild_canvas()
            dx, dy = self._snap_delta(dx, dy, drag["orig"])
            drag["delta"] = (dx, dy)
            self._floating_group = [sel_mod.translated(src, dx, dy) for src in drag["srcs"]]
            self.update()
            return
        if drag is None:
            return
        drag["pos"] = QPointF(pos)
        dx, dy = pos.x() - drag["start"].x(), pos.y() - drag["start"].y()
        if not drag["moved"]:
            if max(abs(dx), abs(dy)) * self._view_scale() < 3:
                return
            drag["moved"] = True
            self._float_dirty_old = None
            drag["src"] = sel_mod.absorb(self.history, drag["orig"])
            self._hidden_stroke = drag["orig"]
            self._rebuild_canvas()
        if drag["kind"] == "move":
            self._floating = sel_mod.translated(drag["src"], dx, dy, part=drag.get("part"))
        elif drag["kind"] == "rotate":
            c = drag["center"]
            turned = math.degrees(math.atan2(pos.y() - c.y(), pos.x() - c.x())) - drag["start_angle"]
            angle = drag["src"].rotation + turned
            if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
                angle = sel_mod.snap_angle(angle)
            self._floating = sel_mod.rotated(drag["src"], angle)
            self._sync_angle_field(self._floating)
        else:
            mods = QApplication.keyboardModifiers()
            target = QPointF(pos.x() + drag["offset"].x(), pos.y() + drag["offset"].y())
            self._floating = sel_mod.resized(drag["src"], drag["handle"], target,
                                             constrain=bool(mods & Qt.KeyboardModifier.ShiftModifier),
                                             centered=bool(mods & Qt.KeyboardModifier.AltModifier))
        if drag["kind"] in ("move", "resize") and self._floating is not None and self._floating.shape is not None \
                and not brush.dims(self._floating):
            new = self._stroke_window_rect(self._floating)
            old = self._float_dirty_old
            if old is None:   # the first move: the original leaves its place
                old = self._stroke_window_rect(drag["orig"])
            self.update(old.united(new))
            self._float_dirty_old = new
            return
        self.update()

    def _annotation_release(self):
        self._text_dragging = False
        try:
            self._annotation_release_inner()
        finally:
            if (self._spring_from is not None
                    and not QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier):
                self._spring_back()   # Ctrl was let go during the gesture

    def _annotation_release_inner(self):
        if self._marquee is not None:
            self._finish_marquee()
            return
        drag, self._drag = self._drag, None
        if drag is not None and drag["kind"] == "group":
            if drag["moved"]:
                moved, self._floating_group = self._floating_group, []
                self._hidden_ids = set()
                self.history.replace_many(drag["orig"], moved)
                self._set_selected(moved)
                self._rebuild_canvas()
                self._refresh_history_buttons()
                self.update()
            return
        if drag is None or not drag["moved"]:
            return
        floating, self._floating = self._floating, None
        self._hidden_stroke = None
        if floating is not None:
            self._replace_selection(floating)
            self._sync_angle_field(floating)
        else:
            self._rebuild_canvas()
            self.update()

    def _finish_marquee(self):
        """Select what the marquee touches (added to the selection with
        Shift). A click without a drag only clears it."""
        start, end, additive, base = self._marquee
        self._marquee = None
        lasso, self._lasso = self._lasso, None
        if lasso is not None:
            area = QPainterPath(lasso[0])
            for q in lasso[1:]:
                area.lineTo(q)
            area.closeSubpath()
            box = area.boundingRect()
            if len(lasso) < 3 or max(box.width(), box.height()) * self._view_scale() < 3:
                self.update()
                return
            caught = [st for st in self.history if sel_mod.selectable(st) and self._lasso_touches(st, area)]
            self._set_selected((base + caught) if additive else caught)
            self.update()
            return
        rect = QRectF(start, end).normalized()
        if rect.width() * self._view_scale() < 3 and rect.height() * self._view_scale() < 3:
            self.update()
            return
        caught = [st for st in self.history if sel_mod.selectable(st) and self._touches(st, rect)]
        self._set_selected((base + caught) if additive else caught)

    def _begin_lasso(self, pos):
        alt = bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.AltModifier)
        lasso = (self.select_shape == "lasso") != alt
        self._lasso = [QPointF(pos)] if lasso else None

    def _set_select_shape(self, shape):
        self.select_shape = shape if shape in ("rect", "lasso") else "rect"
        for k, b in self.select_shape_btns.items():
            b.setChecked(k == self.select_shape)

    @staticmethod
    def _lasso_touches(stroke, area):
        """Whether a lasso catches something: a drawing with any of its
        points inside, an annotation whose outline it crosses or holds."""
        if stroke.shape is None:
            if not area.boundingRect().intersects(sel_mod.freehand_rect(stroke)):
                return False
            return any(area.contains(p) for p, _ in stroke.points)
        box = QPainterPath()
        box.addPolygon(sel_mod.outline(stroke))
        box.closeSubpath()
        if not area.boundingRect().intersects(box.boundingRect().adjusted(-1, -1, 1, 1)):
            return False
        if stroke.shape in ("line", "arrow") or brush.is_lasso(stroke):
            # What is drawn, not its box: a diagonal line's box is mostly empty.
            drawn = brush.local_transform(stroke).map(brush.shape_path(stroke))
            if stroke.shape in ("line", "arrow"):
                stroker = QPainterPathStroker()
                stroker.setWidth(brush.line_width(stroke) + 1.0)
                drawn = stroker.createStroke(drawn)
            return area.intersects(drawn)
        return area.intersects(box)

    @staticmethod
    def _touches(stroke, rect):
        """Whether a marquee touches what is drawn: a drawing's path, an
        annotation's outline box."""
        if stroke.shape is None:
            if not sel_mod.freehand_rect(stroke).intersects(rect):
                return False
            r = sel_mod.freehand_radius(stroke)
            grown = rect.adjusted(-r, -r, r, r)
            return any(grown.contains(p) for p, _ in stroke.points)
        # Out by the line's reach: a level line's box has no height.
        w = brush.line_width(stroke) / 2 + 0.5 if stroke.shape != "text" else 0.5
        return sel_mod.outline(stroke).boundingRect().adjusted(-w, -w, w, w).intersects(rect)

    def _offset_copy(self, stroke):
        self._paste_count += 1
        step = 16 * self._paste_count / self._view_scale()
        return sel_mod.translated(stroke, step, step)

    def _add_annotation(self, stroke):
        self.history.commit(stroke)
        self._commit_stroke_to_canvas(stroke)
        if self.mode != "select":
            self._set_mode("select")
        self._set_selection(stroke)
        self._refresh_history_buttons()
        self.update()

    _MIME = "application/x-crit-overlay-annotation"

    def copy_selection(self):
        members = self.selected()
        if not members:
            return
        self._annotation_clipboard = [sel_mod.absorb(self.history, m) for m in members]
        self._paste_count = 0
        mime = QMimeData()
        mime.setData(self._MIME, b"1")
        texts = [m.text for m in members if m.shape == "text"]
        if texts:
            mime.setText("\n".join(texts))
        QApplication.clipboard().setMimeData(mime)

    def _add_copies(self, copies):
        """Paste or duplicate: the copies go on top as one undo step and
        become the selection."""
        step_count = self._paste_count = self._paste_count + 1
        step = 16 * step_count / self._view_scale()
        dx, dy = self._snap_delta(step, step, copies)
        placed = [sel_mod.translated(c, dx, dy) for c in copies]
        if len(placed) == 1:
            self._add_annotation(placed[0])
            return
        self.history.change([], placed)
        if self.mode != "select":
            self._set_mode("select")
        self._set_selected(placed)
        self._rebuild_canvas()
        self._refresh_history_buttons()
        self.update()

    def cut_selection(self):
        if self.selected():
            self.copy_selection()
            self.delete_selection()

    def paste(self):
        """Annotations copied here paste as annotations; any other text on
        the Windows clipboard becomes a new text annotation at the cursor."""
        if self._text_edit is not None:
            return
        mime = QApplication.clipboard().mimeData()
        if mime is not None and mime.hasFormat(self._MIME) and self._annotation_clipboard:
            self._add_copies(list(self._annotation_clipboard))
            return
        text = QApplication.clipboard().text().replace("\r\n", "\n").replace("\r", "\n")
        text = "".join(ch for ch in text if ch == "\n" or ch.isprintable()).strip("\n")
        if not text.strip():
            return
        pos = self.cursor_pos or self._to_doc(QPointF(self.width() / 2, self.height() / 2))
        stroke = Stroke(self.color, self.text_size / self._view_scale(), self.opacity, shape="text")
        stroke.font = TextStyle(self.text_family, self.text_weight, self.text_align)
        stroke.points = [(QPointF(pos), brush.SHAPE_PRESSURE)]
        stroke.text = text
        self._add_annotation(stroke)

    def duplicate_selection(self):
        members = self.selected()
        if members:
            self._paste_count = 0
            self._add_copies([sel_mod.absorb(self.history, m) for m in members])

    def delete_selection(self):
        members = self.selected()
        if not members or self._drag is not None:
            return
        self.history.change(members, [])
        self.selection = None
        self.group = []
        self._rebuild_canvas()
        self._refresh_history_buttons()
        self._sync_text_bar()
        self.update()

    def _nudge(self, key, big):
        step = (10 if big else 1) / self._view_scale()
        dx, dy = {Qt.Key.Key_Left: (-step, 0), Qt.Key.Key_Right: (step, 0),
                  Qt.Key.Key_Up: (0, -step), Qt.Key.Key_Down: (0, step)}[key]
        members = self.selected()
        dx, dy = self._snap_delta(dx, dy, members)
        moved = [sel_mod.translated(sel_mod.absorb(self.history, m), dx, dy) for m in members]
        if len(members) == 1:
            self._replace_selection(moved[0], merge_key="nudge")
            return
        self.history.replace_many(members, moved, merge_key="nudge")
        self.group = moved
        self._rebuild_canvas()
        self._refresh_history_buttons()
        self.update()

    def _install_shortcuts(self):
        def add(seq, fn):
            a = QAction(self)
            a.setShortcut(QKeySequence(seq))
            a.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
            a.triggered.connect(fn)
            self.addAction(a)

        add("B", lambda: self._set_mode("brush"))
        add("E", lambda: self._set_mode("eraser"))
        add("U", self._cycle_shape)
        add("K", self._cycle_critique)
        add("L", self._on_library_button)
        add("Shift+N", self.restart_numbering)
        add("T", lambda: self._set_mode("text"))
        add("V", lambda: self._set_mode("select"))
        add("Ctrl+C", self.copy_selection)
        add("Ctrl+X", self.cut_selection)
        add("Ctrl+V", self.paste)
        add("Ctrl+D", self.duplicate_selection)
        add("Delete", self.delete_selection)
        add("Tab", self.toggle_interface)
        add("Ctrl+Shift+I", self.toggle_input_diag)
        add("Ctrl+0", self.frame_capture)
        add("Ctrl+1", self.actual_pixels)
        add("Ctrl+=", lambda: self.zoom_by(1.25))
        add("Ctrl++", lambda: self.zoom_by(1.25))
        add("Ctrl+-", lambda: self.zoom_by(0.8))
        add("Ctrl+Z", self.undo)
        add("Ctrl+Shift+Z", self.redo)
        add("F7", self.move_to_next_screen)
        add("F8", self.toggle_pass_through)
        add("F9", self.capture_annotated)
        add("[", lambda: self.change_size(-1))
        add("]", lambda: self.change_size(1))
        add("R", self.begin_region_selection)
        add("Shift+R", self.capture_full_monitor)
        add("Shift+Delete", self.clear)
        add("M", self.toggle_margin)
        add("Shift+B", self.cycle_backdrop)
        add("G", self.toggle_guides)
        add("Shift+G", self.toggle_grayscale)
        add("Shift+H", self.toggle_mirror)
        add("Esc", self._escape)

    def _toast(self, text, ms=C.TOAST_DURATION_MS):
        self.toast_label.setText(text)
        self.toast_label.adjustSize()
        self._position_toast()
        self.toast_label.show()
        self.toast_label.raise_()
        self._toast_timer.start(ms)

    # -- settings persistence -------------------------------------------

    def _save_settings(self):
        # Debounced. Every setter calls this, including on each valueChanged
        # tick while a slider is dragged, and QSettings.sync() forces a disk
        # flush that stutters the UI at that rate. In-memory state is
        # already current; only the write is deferred.
        self._settings_save_timer.start(300)

    def save_settings_now(self):
        """Write pending settings immediately (hide, quit)."""
        self._settings_save_timer.stop()
        self._flush_settings()

    def _flush_settings(self):
        self._config.save(
            color=self.color,
            size=self.brush_size,
            opacity=self.opacity,
            smoothing=self.smoothing,
            backdrop_opacity=self.backdrop_opacity,
            backdrop_color=self.backdrop_color,
            margin_width=self.margin_width,
            margin_sides=tuple(self.margin_sides),
            margin_linked=self.margin_linked,
            margin_color=self.margin_color,
            margin_opacity=self.margin_opacity,
            text_family=self.text_family,
            text_size=self.text_size,
            text_weight=self.text_weight,
            text_align=self.text_align,
            eraser_size=self.eraser_size,
            brush_preset=self.brush_preset,
            brush_pressure=self.brush_pressure,
            pressure_curve=self.pressure_curve,
            eraser_style=self.eraser_style,
            eraser_opacity=self.eraser_opacity,
            recent_colors=self.recent_colors,
            favorite_colors=self.favorite_colors,
            toolbar_positions=self._toolbar_positions,
            brush_cursor=self.brush_cursor,
            appearance=self.appearance,
            line_styles=self.line_styles,
            outlines=self.outlines,
            marker_look=self.marker_look,
            library={"kit_presets": {**self._kit_preset_ids,
                                     **{t: e["id"] for t, e in self.kit_presets.items() if e.get("id")}},
                     "kit_plates": self.kit_plates, "kit_legend_shown": self.kit_legend_shown,
                     "kit_legend_side": self.kit_legend_side, "kit_legend": self.kit_legend},
        )

    # State setters. Every mutable tool property goes through one of these,
    # which updates the model and the widget showing it together, so a
    # hotkey and a toolbar control can't disagree about what's selected.

    def _set_mode(self, mode):
        self._spring_from = None   # a tool picked (or the spring's own switch, which sets it after)
        if mode != getattr(self, "mode", None):
            self._last_made = None
        if mode != "text":
            self._commit_text()
        if mode != "select":
            self._set_selection(None)
        self.mode = mode
        self.text_btn.setChecked(mode == "text")
        self.select_btn.setChecked(mode == "select")
        if mode == "text":
            self.setCursor(Qt.CursorShape.IBeamCursor)
        elif mode == "select":
            self.setCursor(Qt.CursorShape.ArrowCursor)
        elif not self._wants_pan() and not self._selecting:
            self.unsetCursor()
        self._sync_text_bar()
        self.brush_btn.setChecked(mode == "brush")
        self.eraser_btn.setChecked(mode == "eraser")
        if mode in SHAPES and mode != self._last_shape:
            self._last_shape = mode
        self.shape_btn.setChecked(mode in SHAPES)
        if mode in CRITIQUE and mode != self._last_critique:
            self._last_critique = mode
            self.critique_btn.setIcon(icons.build_icon(mode, active_color="active_ink"))
            self.critique_btn.setToolTip(self._critique_tip(mode))
        self.critique_btn.setChecked(mode in CRITIQUE)
        popup = getattr(self, "_critique_popup", None)
        if popup is not None and popup.isVisible() and mode in CRITIQUE:
            popup.sync()
        if mode in CRITIQUE:
            self.setCursor(Qt.CursorShape.CrossCursor)
        if hasattr(self, "library_btn"):
            self.library_btn.setChecked(mode in crit_kinds.KINDS)
        if mode in crit_kinds.KINDS:
            self._last_kit = mode
            self.setCursor(Qt.CursorShape.CrossCursor)
            self._sync_text_bar()
        if getattr(self, "size_slider", None) is not None:
            self._sync_size_slider()
        self.update()

    def _on_brush_button(self):
        was_brush = self.mode == "brush"
        self._set_mode("brush")
        if was_brush:
            self._show_brush_popup(self.brush_btn)

    def _show_brush_popup(self, anchor):
        if self._brush_popup is None:
            self._brush_popup = BrushPopup(self)
        self._brush_popup.show_below(anchor)

    def _on_eraser_button(self):
        was_eraser = self.mode == "eraser"
        self._set_mode("eraser")
        if was_eraser:
            if self._eraser_popup is None:
                from .brush_popup import EraserPopup
                self._eraser_popup = EraserPopup(self)
            self._eraser_popup.show_below(self.eraser_btn)

    def _set_eraser_style(self, style):
        if style not in C.ERASER_STYLES:
            return
        self.eraser_style = style
        self.status_changed.emit("Soft eraser" if style == "soft" else "Hard eraser")
        self._sync_text_bar()
        self._show_size_preview()
        self._save_settings()

    def _set_pressure_curve(self, name):
        if name in C.PRESSURE_CURVES:
            self.pressure_curve = name
            self.status_changed.emit(f"Pressure: {name}")
            self._save_settings()

    def _curved(self, pressure):
        return max(0.0, min(1.0, pressure)) ** C.PRESSURE_CURVES.get(self.pressure_curve, 1.0)

    def _preset_label(self, key):
        return brushes.LABELS.get(key, key)

    def _set_brush_preset(self, key):
        if key not in brushes.PRESETS:
            return
        self.brush_preset = key
        if self.mode != "brush":
            self._set_mode("brush")
        self.status_changed.emit(self._preset_label(key))
        self._show_size_preview()
        self._sync_text_bar()
        self._save_settings()

    def pressure_flags(self, key=None):
        """(pressure drives size, pressure drives opacity) for a preset."""
        key = key or self.brush_preset
        p = brushes.PRESETS[key]
        return self.brush_pressure.get(key, (p.size_pressure, p.opacity_pressure))

    def set_brush_pressure(self, size=None, opacity=None):
        """Turn pressure-driven size or opacity on or off for the current
        brush (each brush remembers its own)."""
        s, o = self.pressure_flags()
        self.brush_pressure[self.brush_preset] = (s if size is None else bool(size),
                                                  o if opacity is None else bool(opacity))
        self._save_settings()

    def _stroke_spec(self, eraser):
        if eraser:
            return brushes.spec_for(brushes.ERASERS[self.eraser_style])
        size_p, opacity_p = self.pressure_flags()
        return brushes.spec_for(brushes.PRESETS[self.brush_preset], size_p, opacity_p)

    def _show_size_preview(self):
        """Show the brush at its real size and softness for a moment, at
        the last canvas position (or the center), while size or tuning
        changes."""
        self._size_preview_until = time.monotonic() + 0.9
        QTimer.singleShot(950, self.update)
        self.update()

    def _on_shape_button(self):
        # clicked fires after the checkable button toggles itself, so read
        # the mode rather than the button state.
        was_shape = self.mode in SHAPES
        self._set_mode(self._last_shape)
        if was_shape:
            if self._shape_popup is None:
                self._shape_popup = ShapePopup(self)
            self._shape_popup.show_below(self.shape_btn)

    def _cycle_shape(self):
        if self.mode in SHAPES:
            nxt = SHAPES[(SHAPES.index(self.mode) + 1) % len(SHAPES)]
        else:
            nxt = self._last_shape
        self._set_mode(nxt)
        self.status_changed.emit(SHAPE_LABELS[nxt])

    # -- critique tools and geometry settings --------------------------------------------
    #
    # One rule for every geometric and critique setting (line style, outline
    # width, fill, a tool's own options): with nothing to edit it sets the
    # next annotation; an annotation just made with the tool, while the tool
    # is still active, takes it and so does the next; a selected annotation
    # takes it alone. Markers are placed in runs, so theirs only ever set
    # the next one unless a marker is selected. Edits are single undo steps
    # (merged while scrubbed).

    CRITIQUE_CONTEXTS = ("callout", "spotlight", "marker", "select_callout", "select_spotlight", "select_marker")

    def _on_critique_button(self):
        """The toolbar's grouped critique tool: the last one used; clicked
        again, its panel."""
        was = self.mode in CRITIQUE
        self._set_mode(self._last_critique)
        if was:
            self._toggle_critique_panel(self.critique_btn)

    def _on_critique_tool(self, tool):
        """A critique tool in the properties row: picking it opens its
        panel, the active one again opens or closes it."""
        anchor = self.critique_tool_btns[tool]
        if self._props_context() in self.CRITIQUE_CONTEXTS and self.critique_tool() == tool:
            self._toggle_critique_panel(anchor)
        else:
            self._set_mode(tool)
            self._show_critique_panel(anchor)
        self._sync_critique_widgets()   # the button checked itself on click

    def _toggle_critique_panel(self, anchor):
        pop = self._critique_popup
        if pop is not None and (pop.isVisible() or pop.just_closed()):
            pop.close()
        else:
            self._show_critique_panel(anchor)

    def _show_critique_panel(self, anchor):
        """The critique panel: every setting of the current critique tool."""
        if self._critique_popup is None:
            self._critique_popup = CritiquePopup(self)
        self._critique_popup.show_below(anchor)

    # -- Crit Library (experimental, #37) ---------------------------------------
    #
    # Canvas instruments (crit_kinds) are shapes with a few control points.
    # Their presets come from the library (library.py): built in, the user's
    # own and shared files. With an instrument tool active, a press on an
    # instrument's handle adjusts it, on the instrument moves it, and
    # anywhere else places a new one; the new one is selected at once.

    KIT_WIDTH = 1.5   # on-screen px: the instruments' hairline
    _KIT_DEFAULTS = library_builtin.INSTRUMENT_DEFAULTS

    def library(self):
        """The Crit Library, loaded on first use."""
        if self._library is None:
            folder = None
            try:
                folder = paths.current().settings_path.parent / "Library"
            except Exception:
                logger.exception("No folder for the Crit Library; built-in entries only")
            self._library = library_mod.Library(library_builtin.ENTRIES, folder)
        return self._library

    def _kit_tool(self):
        """The instrument the properties row edits: the selected one's, or
        the active tool, or the last one used."""
        s = self.selection
        if s is not None and s.shape in crit_kinds.KINDS:
            return s.shape
        return self.mode if self.mode in crit_kinds.KINDS else self._last_kit

    def kit_preset(self, tool):
        entry = self.kit_presets.get(tool)
        if entry is None and tool in self._kit_preset_ids:
            # The preset this tool used in an earlier session (gone if it was
            # deleted since: then the default).
            entry = self.library().get(self._kit_preset_ids[tool])
            if entry is not None:
                self.kit_presets[tool] = entry
        if entry is None:
            entry = self.library().get(self._KIT_DEFAULTS[tool]) or {
                "kind": "instrument", "tool": tool, "name": crit_kinds.KINDS[tool].name}
        return entry

    def _kit_settings(self, tool):
        """(variant, extra) the next instrument of `tool` gets."""
        _tool, variant, extra = crit_kinds.preset_settings(self.kit_preset(tool))
        extra = dict(extra)
        variant = self.kit_variants.get(tool, variant)
        if tool in self.kit_texts:
            extra["text"] = self.kit_texts[tool]
        parts = self.kit_parts.get(tool) if tool in ("measure", "rhythm") else None
        if parts:
            extra = {k: v for k, v in extra.items() if k not in ("seg", "marks", "names")}
            extra["div"] = crit_kinds.even(parts)
        if tool == "measure":
            if variant == "heads" and self.kit_marks is not None:
                extra["marks"] = self.kit_marks
            elif variant != "heads" and self.kit_marks_names is not None:
                # The preset's divisions (an older preset has only "seg")
                # before its segments go.
                extra.setdefault("div", crit_kinds.Measure.divs(_stub(extra, variant)))
                extra.pop("seg", None)
                extra["names"] = self.kit_marks_names
        if tool == "measure" and self.kit_labels is not None:
            extra["labels"] = self.kit_labels
        return variant, extra

    def use_preset(self, entry):
        """Arm the instrument a library entry sets up."""
        tool, _variant, _extra = crit_kinds.preset_settings(entry)
        self.kit_presets[tool] = entry
        self._save_settings()
        self.kit_variants.pop(tool, None)
        self.kit_texts.pop(tool, None)
        self.kit_parts.pop(tool, None)
        if tool == "measure":
            self.kit_marks = None
            self.kit_marks_names = None
            self.kit_labels = None
        if self.mode != tool:
            self._set_mode(tool)
        else:
            self._set_selection(None)
            self._sync_text_bar()
        heads = tool == "measure" and _variant == "heads"
        self._toast(crit_kinds.Measure.HEADS_HINT if heads else crit_kinds.KINDS[tool].hint)

    def _on_library_button(self):
        sel = self.selection
        if self.mode == "select" and sel is not None and sel.shape in crit_kinds.KINDS:
            # An instrument selected with the Select tool: switch to its own
            # tool and keep it selected, so the library can save it.
            self._set_mode(sel.shape)
            self._set_selection(sel)
            self._show_library_panel(self.library_btn)
        elif self.mode in crit_kinds.KINDS:
            self._show_library_panel(self.library_btn)
        else:
            self._set_mode(self._last_kit)
            self._toast(crit_kinds.KINDS[self.mode].hint)
        self.library_btn.setChecked(self.mode in crit_kinds.KINDS)

    def _show_library_panel(self, anchor):
        if self._library_panel is None:
            from .library_panel import LibraryPanel
            self._library_panel = LibraryPanel(self)
        self._library_panel.show_at(anchor)

    def _begin_kit(self, pos):
        tool = self.mode
        kind = crit_kinds.KINDS[tool]
        variant, extra = self._kit_settings(tool)
        st = Stroke(self.color, self.KIT_WIDTH / self._view_scale(), self.opacity, shape=tool)
        st.variant = variant if variant in kind.variants else kind.variants[0]
        st.extra = dict(extra, outline=True, preset=str(self.kit_preset(tool).get("id", "")))
        reach = QRectF(self.capture.image_rect()) if self.capture is not None else QRectF(self.rect())
        kind.create(st, QPointF(pos), {"reach": reach})
        self._set_selection(None)
        self.current = st
        self._live_layer = None
        self._live_layer_origin = None
        self._kit_dirty_old = None
        self.lazy_pos = None
        self._shape_raw_end = QPointF(pos)
        self.history.redo_stack.clear()
        self._refresh_history_buttons()
        self._update_shape_end()

    def _kit_press(self, pos):
        """A press with an instrument tool. The selected instrument's
        handles adjust it; anywhere else, its body too, a drag makes a new
        one (returns False), so instruments can be drawn over each other. A
        click without a drag selects what it lands on (_end_stroke)."""
        if self.pass_through:
            return True
        tol = self._select_tolerance()
        sel = self.selection
        if sel is not None and sel.shape in crit_kinds.KINDS and self.history.contains(sel):
            handle = sel_mod.handle_at(sel, pos, tol)
            kind = crit_kinds.KINDS[sel.shape]
            now = time.monotonic()
            last_time, last_hit = getattr(self, "_kit_last_press", (0.0, None))
            double = last_hit is sel and now - last_time < QApplication.doubleClickInterval() / 1000.0
            divided = hasattr(kind, "add_division")
            on_division = divided and handle is not None and kind.handle_division(handle)
            if double and divided and (on_division or (handle is None and sel_mod.hit(sel, pos, tol))):
                # Double-click: a division (or landmark) goes, or a new one
                # comes where the span was clicked.
                self._kit_last_press = (0.0, None)
                if on_division:
                    self._modify_selection(lambda st: kind.remove_division(st, handle))
                    self._kit_last_div = None
                else:
                    added = {}
                    self._modify_selection(lambda st: added.setdefault("h", kind.add_division(st, QPointF(pos))))
                    self._kit_last_div = added.get("h")
                self._sync_kit_widgets()
                return True
            if handle is not None:
                self._kit_last_press = (now, sel)
                if kind.handle_division(handle) if hasattr(kind, "handle_division") else False:
                    self._kit_last_div = handle
                grip = sel_mod.handles(sel)[handle]
                self._drag = {"kind": "resize", "handle": handle, "start": QPointF(pos),
                              "offset": QPointF(grip.x() - pos.x(), grip.y() - pos.y()), "orig": sel, "moved": False}
                return True
            if (sel.shape == "tag" and last_hit is sel and sel_mod.hit(sel, pos, tol)
                    and now - last_time < QApplication.doubleClickInterval() / 1000.0):
                self._kit_last_press = (0.0, None)
                self._show_note_editor(self.kit_note_btn)   # double-click: write the note
                return True
            # The body: a drag draws a new instrument over it (the tool rule);
            # a click selects (_end_stroke). Moving is Select's (or Ctrl).
        return False

    def _kit_at(self, pos):
        tol = self._select_tolerance()
        return next((st for st in reversed(list(self.history))
                     if st.shape in crit_kinds.KINDS and sel_mod.hit(st, pos, tol)), None)

    def _kit_target(self, tool):
        s = self.selection
        return s if s is not None and s.shape == tool and self.history.contains(s) else None

    def _set_kit_variant_index(self, i):
        tool = self._kit_tool()
        kind = crit_kinds.KINDS[tool]
        if i >= len(kind.variants):
            return
        v = kind.variants[i]
        target = self._kit_target(tool)
        if target is not None and target.variant != v:
            self._modify_selection(lambda st: setattr(st, "variant", v))
        self.kit_variants[tool] = v
        self._sync_text_bar()
        self.update()

    def _next_kit_variant(self):
        tool = self._kit_tool()
        kind = crit_kinds.KINDS[tool]
        target = self._kit_target(tool)
        current = target.variant if target is not None else self._kit_settings(tool)[0]
        i = kind.variants.index(current) if current in kind.variants else -1
        self._set_kit_variant_index((i + 1) % len(kind.variants))

    def _set_kit_text(self, text):
        tool = self._kit_tool()
        text = text.strip()[:60]
        target = self._kit_target(tool)
        if target is not None:
            if target.extra.get("text", "") != text:
                self._modify_selection(lambda st: setattr(st, "extra", dict(st.extra, text=text)))
        else:
            self.kit_texts[tool] = text
        self.update()

    def _set_kit_parts(self, n):
        """How many parts. On a placed instrument the divisions it has stay
        where they are: more adds one in the longest part, fewer removes
        the one moved last. Before placing, n equal parts."""
        n = max(1, min(library_mod.MAX_SEGMENTS, int(n)))
        tool = self._kit_tool()
        target = self._kit_target(tool) if tool in ("measure", "rhythm") else None
        if target is None:
            self.kit_parts[tool] = n
            self.update()
            return
        kind = crit_kinds.KINDS[tool]
        have = len(kind.divs(target)) + 1
        if have == n:
            return

        def apply(st):
            for _ in range(64):
                count = len(kind.divs(st)) + 1
                if count < n:
                    stops = kind.stops(st)
                    i = max(range(len(stops) - 1), key=lambda k: stops[k + 1] - stops[k])
                    kind.add_division(st, self._kit_stop_point(st, (stops[i] + stops[i + 1]) / 2))
                elif count > n:
                    handle = self._kit_last_div
                    if not handle or handle[0] != "d" or not handle[1:].isdigit() or int(handle[1:]) >= count - 1:
                        handle = f"d{count - 2}"
                    kind.remove_division(st, handle)
                    self._kit_last_div = None
                else:
                    break
        self._modify_selection(apply, merge_key="kit_parts")
        self._sync_kit_widgets()
        self.update()

    @staticmethod
    def _kit_stop_point(st, t):
        """Where position t (0..1) along an instrument's span (a frame's
        rows) is, for adding a division there."""
        a, b = st.points[0][0], st.points[1][0]
        if st.variant == "frame":
            r = QRectF(a, b).normalized()
            return QPointF(r.left(), r.top() + r.height() * t)
        return QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t)

    def _kit_even(self):
        tool = self._kit_tool()
        target = self._kit_target(tool) if tool in ("measure", "rhythm") else None
        if target is None:
            return
        kind = crit_kinds.KINDS[tool]
        n = len(kind.divs(target)) + 1
        if tool == "rhythm":
            self._modify_selection(lambda st: setattr(st, "extra", dict(st.extra, div=crit_kinds.even(n))))
        else:
            self._modify_selection(lambda st: kind.evenly(st, n))
        self.update()

    def _set_kit_marks(self, text):
        """Landmark names: for the stops in order (heads tall: a position
        in heads and a name)."""
        target = self._kit_target("measure")
        variant = target.variant if target is not None else self._kit_settings("measure")[0]
        if variant == "heads":
            marks = crit_kinds.parse_marks(text)
            if target is not None:
                if tuple(target.extra.get("marks") or ()) != marks:
                    self._modify_selection(lambda st: setattr(st, "extra", dict(st.extra, marks=marks)))
            else:
                self.kit_marks = marks
            self.update()
            return
        names = tuple(part.strip()[:40] for part in str(text).split(","))
        if target is not None:
            kind = crit_kinds.KINDS["measure"]
            count = len(kind.stops(target))
            names = tuple((list(names) + [""] * count)[:count])
            if kind.names(target) != names:
                def apply(st):
                    kind._freeze(st)
                    st.extra = dict(st.extra, names=names)
                self._modify_selection(apply)
        else:
            self.kit_marks_names = names
        self.update()

    def _set_kit_labels(self, on):
        target = self._kit_target("measure")
        if target is not None:
            if crit_kinds.Measure.labels_on(target) != bool(on):
                self._modify_selection(lambda st: setattr(st, "extra", dict(st.extra, labels=bool(on))))
        else:
            self.kit_labels = bool(on)
        self._sync_kit_widgets()
        self.update()

    # A placed note's own words: its code, title, explanation and
    # discipline, edited on that tag only (the library entry is untouched).
    # Each field's edits fold into one undo step while typing.

    _NOTE_FIELDS = ("code", "text", "body", "discipline")

    def edit_note(self, **values):
        target = self._kit_target("tag")
        if target is None:
            return
        values = {k: v for k, v in values.items() if k in self._NOTE_FIELDS and target.extra.get(k, "") != v}
        if not values:
            return
        # Typing in one field merges with the previous step on the same tag
        # (History only merges when it replaces the stroke it just added).
        key = ("note",) + tuple(sorted(values)) if len(values) == 1 else None
        self._modify_selection(lambda st: setattr(st, "extra", dict(st.extra, **values)), merge_key=key)
        self._sync_kit_widgets()

    def reset_note(self):
        """The selected tag's words back to its library entry's."""
        target = self._kit_target("tag")
        entry = self.library().get(target.extra.get("preset", "")) if target is not None else None
        if entry is None:
            return False
        _tool, _variant, extra = crit_kinds.preset_settings(entry)
        self.edit_note(**{k: extra.get(k, "") for k in self._NOTE_FIELDS if k != "discipline"},
                       discipline=extra.get("discipline", "general"))
        return True

    def _show_note_editor(self, anchor):
        if self._kit_target("tag") is None:
            return
        if self._note_editor is None:
            from .library_panel import NoteEditor
            self._note_editor = NoteEditor(self)
        self._note_editor.show_at(anchor)

    def _set_kit_plates(self, on):
        self.kit_plates = bool(on)
        self._save_settings()
        self.update()

    def _sync_kit_widgets(self):
        if not hasattr(self, "kit_chip"):
            return
        tool = self._kit_tool()
        kind = crit_kinds.KINDS.get(tool)
        if kind is None:
            return
        entry = self.kit_preset(tool)
        self.kit_chip.setText(entry.get("name", kind.name))
        self.kit_chip.setIcon(icons.build_icon(kind.glyph))
        target = self._kit_target(tool)
        variant, extra = self._kit_settings(tool)
        if target is not None:
            variant, extra = target.variant, target.extra
        compact = getattr(self, "_density", "full") == "compact"
        for i, b in enumerate(self.kit_variant_btns):
            b.setVisible(not compact and i < len(kind.variants))
            if i < len(kind.variants):
                v = kind.variants[i]
                b.setText(kind.variant_labels.get(v, v.title()))
                b.setChecked(v == variant)
        self.kit_variant_chip.setVisible(compact)
        self.kit_variant_chip.setText(kind.variant_labels.get(variant, variant.title()))
        self.kit_variant_chip.setToolTip("Click for the next: " + ", ".join(kind.variant_labels.get(v, v)
                                                                          for v in kind.variants))
        if not self.kit_text_field.hasFocus():
            self.kit_text_field.setText(extra.get("text", ""))
        if tool in ("measure", "rhythm"):
            probe = target if target is not None else _stub(extra, variant)
            self.kit_parts_field.setValue(len(kind.divs(probe)) + 1, emit=False)
            if tool == "measure":
                heads = variant == "heads"
                self.kit_marks_field.setPlaceholderText("Landmarks: 1 Chin, 4 Crotch" if heads
                                                        else "Names: Crown, Chin, ...")
                if not self.kit_marks_field.hasFocus():
                    self.kit_marks_field.setText(crit_kinds.format_marks(extra.get("marks")) if heads
                                                 else ", ".join(kind.names(probe)).rstrip(", "))
                self.kit_labels_btn.setChecked(crit_kinds.Measure.labels_on(probe))
        self.kit_note_btn.setEnabled(target is not None and tool == "tag")
        editor = getattr(self, "_note_editor", None)
        if editor is not None and editor.popup.isVisible():
            editor.sync()

    def _kit_strokes(self):
        """The instruments on screen now: committed (less any being moved),
        the one being drawn, and the ones being dragged."""
        hidden = getattr(self, "_hidden_stroke", None)
        out = [st for st in self.history if st.shape in crit_kinds.KINDS and st is not hidden
               and id(st) not in self._hidden_ids]
        for st in (self.current, self._floating, *self._floating_group):
            if st is not None and st.shape in crit_kinds.KINDS:
                out.append(st)
        return out

    def _kit_label_items(self):
        """Every instrument label on screen. A committed instrument's labels
        are worked out once (it never changes; an edit replaces it), not on
        every frame: with a page of instruments that was most of each
        repaint while drawing. The ones being drawn or dragged are fresh."""
        live = {id(s) for s in (self.current, self._floating, *self._floating_group) if s is not None}
        cache = self._kit_label_memo
        items = []
        for st in self._kit_strokes():
            if id(st) in live:
                items.extend(crit_kinds.all_labels([st]))
                continue
            hit = cache.get(id(st))
            if hit is None or hit[0]() is not st:
                hit = (weakref.ref(st, lambda _r, k=id(st): cache.pop(k, None)), crit_kinds.all_labels([st]))
                cache[id(st)] = hit
            items.extend(hit[1])
        return items

    def _paint_kit_labels(self, painter, clip=None):
        """clip: the window area being repainted (labels clear of it are
        skipped)."""
        items = self._kit_label_items()
        if not items:
            return
        transform = self.capture.transform() if self.capture is not None else QTransform()
        if getattr(self, "_label_cache", None) is None:
            self._label_cache = crit_kinds.LabelCache()
        crit_kinds.paint_labels(painter, items, transform, 1.0, self.kit_plates, cache=self._label_cache,
                                clip=clip)

    def _export_kit_labels(self, out, shown):
        """Instrument labels on an export, after its mirroring (so they read
        forwards), at their on-screen size relative to the image; then the
        notes legend below the image when it is on."""
        kits = [st for st in self.history if st.shape in crit_kinds.KINDS]
        if not kits:
            return out
        dpr = out.devicePixelRatio() or 1.0
        top, _r, _b, left = (self.capture.margin_px(self._margin_px()) if self.margin_enabled else (0, 0, 0, 0))
        size = QSizeF(out.width() / dpr, out.height() / dpr)
        transform = crit_kinds.label_transform_for_export(
            self.capture, left / self.capture.dpr, top / self.capture.dpr,
            shown and self.analysis.flip_h, shown and self.analysis.flip_v, size)
        scale = 1.0 / max(1e-6, self._view_scale())
        painter = QPainter(out)
        try:
            crit_kinds.paint_labels(painter, crit_kinds.all_labels(kits), transform, scale, self.kit_plates,
                                    bounds=QRectF(0, 0, size.width(), size.height()))
        finally:
            painter.end()
        entries = crit_kinds.legend_entries(kits) if self.kit_legend else []
        if not entries:
            return out
        # Every note in full: the legend goes where it does on screen, and
        # the export grows past the margin when it needs more room (the
        # export's mirroring moves it with its margin; it still reads
        # forwards).
        rect, cols = self._legend_plan(entries)
        s = self._legend_scale()
        pad = self._LEGEND_PAD * s
        legend = transform.mapRect(rect)
        room = transform.mapRect(rect.adjusted(-pad, -pad, pad, pad))
        page = QRectF(0, 0, size.width(), size.height())
        bounds = page.united(room)
        if bounds != page:
            full = QPixmap(round(bounds.width() * dpr), round(bounds.height() * dpr))
            full.setDevicePixelRatio(dpr)
            full.fill(self._legend_background())
            painter = QPainter(full)
            try:
                painter.drawPixmap(QPointF(-bounds.left(), -bounds.top()), out)
            finally:
                painter.end()
            out = full
            legend.translate(-bounds.left(), -bounds.top())
        painter = QPainter(out)
        try:
            crit_kinds.paint_legend(painter, legend, entries, s, cols, self._legend_background())
        finally:
            painter.end()
        return out

    # -- the notes legend in the margin (experimental, #37) ----------------------
    #
    # Non-destructive: painted from the notes on the canvas each time (never
    # stored, never in the canvas), in the right or bottom margin. Laid out
    # in document units, so it zooms with the capture and the export
    # matches the screen. Every note shows in full: crit_kinds.legend_plan
    # picks the columns and the size, the margin grows to fit (up to its
    # maximum) and past that the legend's own room extends it, on screen
    # and in the export.

    _LEGEND_PAD = 14

    def _legend_scale(self):
        """Legend units per document unit: larger on big captures, so it
        stays readable when they are fitted to the monitor."""
        if self.capture is None:
            return 1.0
        s = self.capture.size()
        return min(1.4, max(1.0, max(s.width(), s.height()) / 1600))

    def _legend_outer(self):
        img = self.capture.image_rect()
        return self.capture.outer_rect(self._margin_px()) if self.margin_enabled else img

    def _legend_plan(self, entries):
        """(rect in document coordinates, columns) for these notes. Laying
        out every note is the slow part, so the last plan is kept until the
        notes, the side or the margin change."""
        s = self._legend_scale()
        image, outer = self.capture.image_rect(), self._legend_outer()
        key = (crit_kinds.legend_key(entries), self.kit_legend_side, image.getRect(), outer.getRect(), s)
        cached = getattr(self, "_legend_plan_cache", None)
        if cached is not None and cached[0] == key:
            return cached[1]
        plan = crit_kinds.legend_plan(entries, self.kit_legend_side, image, outer, s, self._LEGEND_PAD * s)
        self._legend_plan_cache = (key, plan)
        return plan

    def _legend_background(self):
        return region_mod.margin_color(self.margin_color) if self.margin_enabled else QColor("#F3F1EC")

    def _legend_needed(self, entries):
        """The margin the legend's side needs, in document units."""
        rect, _cols = self._legend_plan(entries)
        pad = self._LEGEND_PAD * self._legend_scale()
        return (rect.height() if self.kit_legend_side == "bottom" else rect.width()) + 2 * pad

    def _ensure_legend_room(self):
        """Grow the legend's margin side to fit it (never shrinks it, at most
        the margin's maximum), with the margin's own setters: the margin
        stays the user's to change."""
        if not self.kit_legend_shown or self.capture is None:
            return
        entries = crit_kinds.legend_entries([st for st in self.history if st.shape == "tag"])
        if not entries:
            return
        side = self.kit_legend_side
        need = min(C.MARGIN_MAX_SIZE, int(math.ceil(self._legend_needed(entries))))
        current = self.margins[C.MARGIN_SIDES.index(side)] if self.margin_enabled else 0
        if self.margin_enabled and current >= need:
            return
        if self.margin_linked:
            self.set_margin_linked(False)
        self.set_margin_side(side, max(current, need))

    def set_kit_legend(self, shown=None, side=None, export=None):
        """The notes legend: shown in the margin, which margin, in exports."""
        if side in ("right", "bottom"):
            self.kit_legend_side = side
        if shown is not None:
            self.kit_legend_shown = bool(shown)
        if export is not None:
            self.kit_legend = bool(export)
        self._save_settings()
        self._ensure_legend_room()
        self.update()

    def _paint_margin_legend(self, painter):
        if not self.kit_legend_shown or self.capture is None:
            return
        entries = crit_kinds.legend_entries(self._kit_strokes())
        if not entries:
            return
        rect, cols = self._legend_plan(entries)
        pad = self._LEGEND_PAD * self._legend_scale()
        t = self.capture.transform()
        room = t.mapRect(rect.adjusted(-pad, -pad, pad, pad)).toAlignedRect()
        outer = t.mapRect(self._legend_outer()).toAlignedRect()
        bg = self._legend_background()
        beyond = QRegion(room).subtracted(QRegion(outer))
        if not beyond.isEmpty():
            # Past the margin's maximum: the legend's own room continues it.
            painter.save()
            painter.setClipRegion(beyond)
            painter.fillRect(room, bg)
            painter.restore()
        # Drawn once into a pixmap and reused until the notes or the view
        # change: the legend's text layout is too slow to redo every frame.
        view = t.mapRect(rect)
        dpr = painter.device().devicePixelRatioF()
        s = self._legend_scale() * self._view_scale()
        key = (crit_kinds.legend_key(entries), round(view.width(), 2), round(view.height(), 2), s, cols,
               QColor(bg).rgba(), dpr)
        cached = getattr(self, "_legend_pixmap", None)
        if cached is None or cached[0] != key:
            pm = QPixmap(max(1, math.ceil((view.width() + 2) * dpr)), max(1, math.ceil((view.height() + 2) * dpr)))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            try:
                crit_kinds.paint_legend(p, QRectF(1, 1, view.width(), view.height()), entries, s, cols, bg)
            finally:
                p.end()
            cached = self._legend_pixmap = (key, pm)
        x = round((view.left() - 1) * dpr) / dpr
        y = round((view.top() - 1) * dpr) / dpr
        painter.drawPixmap(QPointF(x, y), cached[1])

    def critique_tool(self):
        """The critique tool the panel shows: the selected critique
        annotation's, the active tool, or the last one used."""
        s = self.selection
        if self.mode == "select" and s is not None and s.shape in CRITIQUE:
            return s.shape
        return self.mode if self.mode in CRITIQUE else self._last_critique

    @staticmethod
    def _family(shape):
        """Settings families: the four shapes share one, each critique tool
        has its own."""
        return "shape" if shape in SHAPES else shape

    def _stroke_family(self, st):
        """An annotation's settings family: a region that dims is the
        spotlight's (its edge's line and width), the rest by shape."""
        return "spotlight" if brush.dims(st) else self._family(st.shape)

    @staticmethod
    def _tool_of(st):
        """The tool that makes an annotation like `st`."""
        return "spotlight" if brush.dims(st) else st.shape

    def _context_family(self):
        """The family the properties row edits: the selection's, or the
        active tool's."""
        if self.mode == "select":
            s = self.selection
            return self._stroke_family(s) if s is not None and s.shape not in (None, "text") else None
        if self.mode in SHAPES or self.mode in CRITIQUE:
            return self._family(self.mode)
        return None

    def _edit_target(self, family):
        """The annotation a family's settings edit: the selected one of that
        family, or with its tool active, the one just made; else None."""
        s = self.selection
        if self.mode == "select" or (s is not None and self._is_selected(s)):
            return s if s is not None and self._stroke_family(s) == family and self.history.contains(s) else None
        t = self._last_made
        if (family != "marker" and t is not None and self._made_with == self.mode and self._family(self.mode) == family
                and self.history.contains(t)):
            return t
        return None

    def _is_selected(self, st):
        """Selected to be edited alone: with Select, or picked by a click in
        its own tool (not one just made, which its tool's settings follow)."""
        return st is not None and st is self.selection and (self.mode == "select" or st is not self._last_made)

    def _edit(self, family, set_default, apply=None, merge_key=None, group_filter=None):
        """A setting by the rule above: set_default() for the next
        annotation unless a selection is edited, apply(copy) on the target.
        A multi-selection takes it on every member it fits (group_filter,
        or the same family), as one undo step."""
        if self.group:
            if apply is not None:
                fits = group_filter or (lambda m: self._stroke_family(m) == family)
                self._modify_group(apply, fits, merge_key)
            self._sync_critique_widgets()
            self.update()
            return
        target = self._edit_target(family)
        if not self._is_selected(target):
            set_default()
            self._save_settings()   # the geometric defaults are preferences
        if target is not None and apply is not None:
            self._modify_target(target, apply, merge_key)
        self._sync_critique_widgets()
        self.update()

    def _modify_group(self, fn, fits=None, merge_key=None):
        """Apply fn to copies of the selected members that fit, as one undo
        step (merged while a field is scrubbed)."""
        olds = [m for m in self.group if fits is None or fits(m)]
        if not olds:
            return
        news = []
        for m in olds:
            new = m.copy()
            fn(new)
            news.append(new)
        self.history.replace_many(olds, news, merge_key)
        swap = {id(o): n for o, n in zip(olds, news)}
        self.group = [swap.get(id(m), m) for m in self.group]
        self._rebuild_canvas()
        self._refresh_history_buttons()
        self.update()

    def _modify_target(self, st, fn, merge_key=None):
        """Apply fn to a copy of committed `st` as one undo step (merged
        while a field is scrubbed) and show it at once."""
        if st is self.selection:
            self._modify_selection(fn, merge_key)
            return
        new = st.copy()
        fn(new)
        self.history.replace(st, new, merge_key)
        self._last_made = new
        self._rebuild_canvas()
        self._refresh_history_buttons()
        self.update()

    def critique_state(self):
        """What the critique panel and the quick controls show: the
        settings of the annotation they edit (selected, or just made with
        the tool) where it has its own, otherwise the next one's."""
        m = self._edit_target("marker")
        sel_m = m if self._is_selected(m) else None
        sp = self._edit_target("spotlight")
        co = self._edit_target("callout")
        number = int(sel_m.text) if sel_m is not None and sel_m.text.isdigit() else self.marker_next
        return {
            "marker_style": m.variant if m is not None else self.marker_style,
            "marker_look": brush.marker_look(m) if m is not None else self.marker_look,
            "marker_text": m.extra.get("text", "auto") if m is not None else self.marker_text,
            "marker_number": number,
            "marker_selected": sel_m is not None,
            "marker_size": round(brush.local_rect(m).height() * self._view_scale()) if m is not None
            else self.marker_size,
            "marker_outline": self.outline_for("marker"),
            "spot_shape": sp.shape if sp is not None else self.spot_shape,
            "spot_edge": brush.has_outline(sp) if sp is not None else self.spot_edge,
            "spot_line": brush.line_style(sp) if sp is not None else self.line_styles["spotlight"],
            "callout_shape": co.variant if co is not None else self.callout_shape,
            "callout_mag": brush.callout_zoom(co) if co is not None else self.callout_mag,
            "callout_lines": co.extra.get("lines", True) if co is not None else self.callout_lines,
            "callout_view": round(max(co.extra["dest"].width(), co.extra["dest"].height()) * self._view_scale())
            if co is not None else None,
            "line_style": brush.line_style(co) if co is not None else self.line_styles["callout"],
        }

    def _cycle_critique(self):
        """K: the critique tool, then the next one."""
        if self.mode in CRITIQUE:
            nxt = CRITIQUE[(CRITIQUE.index(self.mode) + 1) % len(CRITIQUE)]
        else:
            nxt = self._last_critique
        self._set_mode(nxt)
        self._toast(CRITIQUE_NAMES[nxt], 900)

    @staticmethod
    def _critique_tip(tool):
        names = ", ".join(CRITIQUE_NAMES[t].lower() for t in CRITIQUE)
        return f"{CRITIQUE_NAMES[tool]} (K). K cycles {names}; click again for its settings"

    def restart_numbering(self):
        """Shift+N: the next marker is 1 again."""
        self._set_marker_next(1)
        self._toast("Markers restart at 1", 900)

    def _selected_critique(self, shape):
        s = self.selection
        return s if self.mode == "select" and s is not None and s.shape == shape else None

    def _set_marker_next(self, value):
        """The next marker's number, or a selected marker's own."""
        value = max(1, int(round(value)))
        sel = self._selected_critique("marker")
        if sel is not None:
            self._modify_selection(lambda s: setattr(s, "text", str(value)), merge_key="marker_number")
        else:
            self.marker_next = value
        self._sync_critique_widgets()

    def _set_marker_style(self, style):
        if style in ("circle", "square"):
            self._edit("marker", lambda: setattr(self, "marker_style", style), lambda s: setattr(s, "variant", style))

    def _set_marker_look(self, look):
        """Dotted or solid outline, or filled. A marker made before outlines
        takes the outline width when it gets one."""
        if look not in brush.MARKER_LOOKS:
            return
        width = self.outlines["marker"] / self._view_scale()

        def apply(s):
            s.extra["look"] = look
            if look != "filled" and not brush.is_outlined(s):
                s.extra["outline"] = True
                s.size = width
        self._edit("marker", lambda: setattr(self, "marker_look", look), apply)

    def _set_marker_text(self, mode):
        if mode in ("auto", "light", "dark"):
            self._edit("marker", lambda: setattr(self, "marker_text", mode),
                       lambda s: s.extra.__setitem__("text", mode))

    def _cycle_marker_text(self):
        order = ("auto", "light", "dark")
        current = self.critique_state()["marker_text"]
        self._set_marker_text(order[(order.index(current) + 1) % 3])

    def _set_marker_size(self, value):
        value = int(round(value))
        side = value / self._view_scale()

        def resize(s):
            c = brush.local_rect(s).center()
            s.points = [(QPointF(c.x() - side / 2, c.y() - side / 2), brush.SHAPE_PRESSURE),
                        (QPointF(c.x() + side / 2, c.y() + side / 2), brush.SHAPE_PRESSURE)]
        self._edit("marker", lambda: setattr(self, "marker_size", value), resize, "marker_size")

    def _set_spot(self, **values):
        """Spotlight settings. Dim is one strength for the whole
        composition and repaints at once; Multiple decides whether a new
        region joins the others or replaces them. Shape, edge and its line
        belong to each region (the rule above)."""
        if "dim" in values:
            self.spot_dim = values["dim"]
        if "multi" in values:
            self.spot_multi = values["multi"]
        own = {k: values[k] for k in ("shape", "edge") if k in values}
        if not own:
            self._sync_critique_widgets()
            self.update()
            return

        def defaults():
            for k, v in own.items():
                setattr(self, {"shape": "spot_shape", "edge": "spot_edge"}[k], v)

        def apply(st):
            if "shape" in own:
                brush.reshape(st, own["shape"])   # the same place, without redrawing it
            if "edge" in own:
                t = brush.treatments(st, self.shape_fill)
                t["outline"] = own["edge"]
                brush.apply_treatments(st.extra, t)
        self._edit("spotlight", defaults, apply)

    def _set_callout(self, **values):
        """Shape, zoom, view size (longer side, on-screen px) or lines (the
        rule above; Size only for a callout that exists). Zoom keeps the
        view's size and changes the region; Size keeps the zoom and changes
        both about their centers."""
        names = {"shape": "callout_shape", "mag": "callout_mag", "lines": "callout_lines"}

        def defaults():
            for name, attr in names.items():
                if name in values:
                    setattr(self, attr, values[name])

        def apply(st):
            if "shape" in values:
                st.variant = values["shape"]
            if "lines" in values:
                st.extra["lines"] = values["lines"]
            dest = QRectF(st.extra["dest"])
            if "mag" in values:
                zoom = max(sel_mod.MIN_ZOOM, min(sel_mod.MAX_ZOOM, values["mag"]))
                st.extra["src_size"] = (dest.width() / zoom, dest.height() / zoom)
            if "size" in values:
                zoom = brush.callout_zoom(st)
                k = (values["size"] / self._view_scale()) / max(dest.width(), dest.height())
                c = dest.center()
                w, h = dest.width() * k, dest.height() * k
                st.extra["dest"] = QRectF(c.x() - w / 2, c.y() - h / 2, w, h)
                st.extra["src_size"] = (w / zoom, h / zoom)
        merge = "callout_mag" if "mag" in values else "callout_size" if "size" in values else None
        self._edit("callout", defaults, apply, merge)

    OUTLINE_RANGE = OUTLINE_RANGE

    def outline_for(self, family):
        """The outline width (on-screen px, as drawn) a family's controls
        show: the annotation they edit, or the next one's."""
        t = self._edit_target(family)
        if t is not None:
            return round(brush.line_width(t) * self._view_scale(), 2)
        return self.outlines[family]

    def _set_outline(self, px, family):
        """Outline width (on-screen px) by the rule above: what is drawn, so
        a dotted outline's dots are this wide. A callout's connectors follow
        it. An annotation made before outlines takes this convention when
        its width is set."""
        if family not in self.outlines and not self.group:
            return
        lo, hi = self.OUTLINE_RANGE
        px = round(max(lo, min(hi, float(px))), 2)
        size = px / self._view_scale()

        def apply(st):
            st.size = size
            st.extra["outline"] = True
        self._edit(family, lambda: self.outlines.__setitem__(family, px), apply, "outline",
                   group_filter=lambda m: m.shape in SHAPES or m.shape in CRITIQUE)

    def _region_target(self):
        """The region the treatments edit: the selected one (with Select, or
        picked in its tool), or the one just made with the active tool."""
        s = self.selection
        if brush.is_region(s) and self.history.contains(s) and (self.mode == "select" or self._is_selected(s)):
            return s
        t = self._last_made
        if self.mode != "select" and brush.is_region(t) and self._made_with == self.mode and self.history.contains(t):
            return t
        return None

    def fill_state(self):
        """A region's treatments, which the Treatments panel and the row's
        chip show: the region they edit, otherwise the next one's (the
        Shapes tool's). Keys: on (the fill), color, opacity, outline, hatch,
        dim."""
        t = self._region_target()
        if self.group:
            t = next((m for m in self.group if brush.is_region(m)), None)
        if t is not None:
            return brush.treatments(t, self.shape_fill)
        return dict(self.shape_fill)

    def _set_fill(self, **values):
        """Change a region's treatments without redrawing it, by the rule
        above: the fill (on, color, opacity), the outline, the hatch, the
        dim (a spotlight). The outline turns off only while something else
        shows the region."""
        merge = "fill_opacity" if set(values) == {"opacity"} else None

        def apply(s):
            if not brush.is_region(s):
                return
            # Each region keeps what wasn't changed (a multi-selection's
            # members their own colors when only the opacity moves).
            own = brush.treatments(s, self.shape_fill)
            own.update(values)
            brush.apply_treatments(s.extra, own)

        if self.group:
            self._modify_group(apply, brush.is_region, merge)
        else:
            target = self._region_target()
            if not self._is_selected(target):
                # The next region's: only what was changed here.
                self.shape_fill.update(values)
                f = self.shape_fill
                if not (f["on"] or f["hatch"] in brush.HATCHES or f["dim"]):
                    f["outline"] = True
            if target is not None:
                self._modify_target(target, apply, merge)
        self._sync_fill()
        self._sync_critique_widgets()
        self.update()

    def _sync_fill(self):
        btn = getattr(self, "fill_btn", None)
        if btn is None:
            return
        st = self.fill_state()
        btn.setIcon(fill_icon(st))
        pop = getattr(self, "_fill_popup", None)
        if pop is not None and pop.isVisible():
            pop.sync()

    def _show_fill_popup(self, anchor):
        if getattr(self, "_fill_popup", None) is None:
            self._fill_popup = FillPopup(self)
        self._fill_popup.show_below(anchor)

    def _show_fill_color_popup(self, anchor):
        if getattr(self, "_fill_color_popup", None) is None:
            self._fill_color_popup = ColorPopup(self, target="fill")
        self._fill_color_popup.show_below(anchor)

    def _set_line_style(self, style, family=None):
        """Solid, dotted or dashed, for a family (the properties row's: the
        selection's or the active tool's), by the rule above."""
        family = family or self._context_family()
        if style not in strokes.STYLES or (family not in self.line_styles and not self.group):
            return
        self._edit(family, lambda: self.line_styles.__setitem__(family, style),
                   lambda s: s.extra.__setitem__("line", style),
                   group_filter=lambda m: self._family(m.shape) in self.line_styles)
        self._sync_line_style()

    def _sync_line_style(self):
        if not hasattr(self, "line_style_btns"):
            return
        if self.group:
            # Every member's style, or none checked when they differ.
            styles = {brush.line_style(m) for m in self.group if self._family(m.shape) in self.line_styles}
            for style, b in self.line_style_btns.items():
                b.setChecked(styles == {style})
            return
        family = self._context_family()
        family = family if family in self.line_styles else "shape"
        t = self._edit_target(family)
        current = brush.line_style(t) if t is not None else self.line_styles[family]
        for style, b in self.line_style_btns.items():
            b.setChecked(style == current)

    def _sync_outline_field(self):
        field = getattr(self, "outline_field", None)
        if field is not None and self.group:
            widths = [round(brush.line_width(m) * self._view_scale(), 2) for m in self.group
                      if m.shape in SHAPES or m.shape in CRITIQUE]
            if widths:
                field.caption = "Width" if all(m.shape in SHAPES for m in self.group) else "Outline"
                field.mixed = len(set(widths)) > 1
                field.setValue(widths[0], emit=False)
                field.setEnabled(True)
                field.update()
            return
        if field is not None:
            field.mixed = False
        family = self._context_family()
        if field is None or family not in self.outlines:
            return
        field.caption = "Width" if family == "shape" else "Outline"
        field.setToolTip("Line width: drag, scroll or click. A dotted line's dots are this wide" if family == "shape"
                         else f"{CRITIQUE_NAMES[family]} outline width: drag, scroll or click")
        field.setValue(self.outline_for(family), emit=False)
        st = self.critique_state()
        field.setEnabled(not (family == "spotlight" and not st["spot_edge"])
                         and not (family == "marker" and st["marker_look"] == "filled"))
        field.update()

    def _sync_critique_widgets(self):
        """The critique tool buttons, the quick controls and the panel (while
        open) show one state."""
        if not hasattr(self, "critique_tool_btns"):
            return
        popup = getattr(self, "_critique_popup", None)
        if popup is not None and popup.isVisible():
            popup.sync()
        tool = self.critique_tool()
        on = self._props_context() in self.CRITIQUE_CONTEXTS
        for t, b in self.critique_tool_btns.items():
            b.setChecked(on and t == tool)
        st = self.critique_state()
        self.callout_zoom_field.setValue(round(st["callout_mag"] * 100), emit=False)
        self.spot_dim_field.setValue(round(self.spot_dim * 100), emit=False)
        self.marker_size_field.setValue(st["marker_size"], emit=False)
        self.marker_next_field.caption = "No." if st["marker_selected"] else "Next"
        self.marker_next_field.setValue(st["marker_number"], emit=False)
        self._sync_outline_field()

    def _callout_image(self):
        """What callouts magnify: the image as shown (the analysis view
        when one is on), never the annotations or the interface."""
        if self.capture is None:
            return None
        if self._display_image is not None:
            return self._display_image
        return self.capture.image.toImage()

    CALLOUT_CLICK = 0.12   # a click's region: this share of the image's shorter side
    CALLOUT_VIEW_MAX = 0.4  # a new view's longer side: at most this share of the image's

    def _finish_callout(self, st):
        """Turn the dragged region into a callout (a click takes a default
        square region there). The view is compact: the chosen zoom (2x to
        start) unless that would make it larger than CALLOUT_VIEW_MAX of
        the image, then less zoom, never under 1.25x; past that the region
        itself is trimmed about its center."""
        src = QRectF(st.points[0][0], st.points[-1][0]).normalized()
        image = self.capture.image_rect()
        if max(src.width(), src.height()) < 4.0 / self._view_scale():
            side = min(image.width(), image.height()) * self.CALLOUT_CLICK
            c = src.center()
            src = QRectF(c.x() - side / 2, c.y() - side / 2, side, side)
        cap = max(image.width(), image.height()) * self.CALLOUT_VIEW_MAX
        longest = max(src.width(), src.height())
        zoom = max(1.25, min(self.callout_mag, cap / longest))
        if longest * zoom > cap:
            k = cap / (longest * zoom)
            c = src.center()
            src = QRectF(c.x() - src.width() * k / 2, c.y() - src.height() * k / 2, src.width() * k, src.height() * k)
        st.extra["src_size"] = (src.width(), src.height())
        st.extra["dest"] = self._place_callout(src, zoom)
        st.extra.pop("mag", None)
        st.points = [(src.center(), brush.SHAPE_PRESSURE)]

    def _place_callout(self, src, mag):
        """The magnified view for a source region: beside it, toward the
        side with the most room inside the canvas (the margin counts),
        overlapping only when nothing else fits."""
        w, h = src.width() * mag, src.height() * mag
        area = self._doc_outer() if self.capture is not None else QRectF(self.rect())
        gap = 16 / self._view_scale()
        c = src.center()
        spots = [QRectF(src.right() + gap, c.y() - h / 2, w, h), QRectF(src.left() - gap - w, c.y() - h / 2, w, h),
                 QRectF(c.x() - w / 2, src.bottom() + gap, w, h), QRectF(c.x() - w / 2, src.top() - gap - h, w, h)]

        def overflow(r):
            inter = r.intersected(area)
            return r.width() * r.height() - inter.width() * inter.height()
        best = min(spots, key=overflow)
        # Keep it on the canvas as far as it fits.
        dx = max(area.left() - best.left(), min(0.0, area.right() - best.right()))
        dy = max(area.top() - best.top(), min(0.0, area.bottom() - best.bottom()))
        return best.translated(dx, dy)

    def _visible_spotlights(self):
        hidden = self._hidden_stroke
        out = [st for st in self.history if brush.dims(st) and st is not hidden
               and id(st) not in self._hidden_ids]
        for extra in (self._floating, self.current, *self._floating_group):
            if extra is not None and brush.dims(extra) and len(extra.points) >= 2:
                out.append(extra)
        return out

    def _paint_spotlights(self, painter):
        """The dimming around every spotlight, over the image and under the
        annotations, in document coordinates."""
        spots = self._visible_spotlights()
        if not spots or self.capture is None:
            return
        path, strength = brush.spotlight_mask(spots, self.capture.image_rect(), self.spot_dim)
        if path is None:
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillPath(path, QColor(0, 0, 0, int(round(strength * 255))))
        painter.restore()

    def _selected_shape(self):
        s = self.selection if self.mode == "select" else None
        return s if s is not None and s.shape not in (None, "text") else None

    def _active_size(self):
        if self.mode == "eraser":
            return self.eraser_size
        if self.mode == "select" and self.group:
            widths = [brush.line_width(m) for m in self.group if m.shape in SHAPES or m.shape in CRITIQUE]
            return round(widths[0] * self._view_scale(), 2) if widths else self.brush_size
        if self._context_family() == "shape":
            return self.outline_for("shape")
        shape = self._selected_shape()
        if shape is not None:
            return round(max(C.MIN_SIZE, min(C.MAX_SIZE, shape.size * self._view_scale())), 2)
        return self.brush_size

    def _sync_size_slider(self):
        value = self._active_size()
        for widget, v in ((self.size_slider, brushes.size_to_slider(value)), (self.size_value_label, value)):
            widget.blockSignals(True)
            widget.setValue(v)
            widget.blockSignals(False)

    def _active_opacity(self):
        if self.mode == "eraser":
            return self.eraser_opacity
        if self.mode == "select" and self.group:
            return self.group[0].opacity
        if self.mode == "select" and self.selection is not None:
            return self.selection.opacity
        return self.opacity

    def _sync_opacity_slider(self):
        percent = int(round(self._active_opacity() * 100))
        for widget in (self.opacity_slider, self.opacity_value_label):
            widget.blockSignals(True)
            widget.setValue(percent)
            widget.blockSignals(False)
        self.opacity_value_label.mixed = (self.mode == "select"
                                          and len({round(m.opacity, 3) for m in self.group}) > 1)
        self.opacity_value_label.update()
        self._sync_text_popup()

    def _sync_color_swatch(self):
        if self.mode == "select" and self.group:
            colors = list(dict.fromkeys(m.color.name() for m in self.group))
            self.color_btn.setIcon(swatch_icon(colors[0], 16) if len(colors) == 1
                                   else mixed_swatch_icon(colors[0], colors[1], 16))
            return
        color = self.selection.color if (self.mode == "select" and self.selection is not None) else self.color
        self.color_btn.setIcon(swatch_icon(color, 16))

    def _set_size(self, value):
        value = round(max(C.MIN_SIZE, min(C.MAX_SIZE, float(value))), 2)
        if self.mode == "select" and self.group:
            if "outline" in self._props_for("select_group"):
                self._set_outline(value, None)
            return
        if self.mode != "eraser" and self._context_family() == "shape":
            # Shapes: their outline width, apart from the brush size.
            self._set_outline(value, "shape")
            return
        if self.mode == "eraser":
            self.eraser_size = value
        else:
            self.brush_size = value
        if self.mode in ("brush", "eraser"):
            self._show_size_preview()
        if self.selection is not None and self.selection.shape != "text":
            size = value / self._view_scale()
            self._modify_selection(lambda s: setattr(s, "size", size), merge_key="size")
        self._sync_size_slider()
        self._save_settings()

    def _on_size_slider_changed(self, v):
        self._set_size(brushes.slider_to_size(v))

    def change_size(self, delta):
        """[ and ]: the size the properties row shows: the brush or eraser,
        a shape or frame's outline, text, a marker. Nothing when the row has
        none (an instrument's line is fixed)."""
        ctx = self._props_context()
        shown = self._props_for(ctx)
        fields = (("size", self.size_value_label), ("outline", self.outline_field),
                  ("text_size", self.text_size_label), ("marker_size", self.marker_size_field))
        for name, field in fields:
            if name in shown:
                value = brushes.step_size(field.value(), delta)
                if name in ("text_size", "marker_size"):   # whole pixels, at least one a press
                    value = field.value() + (1 if delta > 0 else -1) * max(1, round(abs(value - field.value())))
                field.setValue(value)
                return
        if ctx == "select_freehand":
            self._set_size(brushes.step_size(self._active_size(), delta))

    def _edit_look(self, set_default, apply, merge_key):
        """Color and opacity, by the rule every other setting follows (see
        the critique tools' rule): a selection, one or many, takes it alone
        and the next annotation keeps the color it had; with a tool active,
        the annotation just made with it takes it too, and so does the next.
        A brush stroke is never recolored after it is painted."""
        if self.group:
            self._modify_group(apply, None, merge_key)
            return
        if self.mode == "select":
            if self.selection is not None:
                self._modify_selection(apply, merge_key)
            else:
                set_default()
            return
        target = self._edit_target(self._family(self.mode))
        if not self._is_selected(target):
            set_default()
        if target is not None:
            self._modify_target(target, apply, merge_key)

    def _set_opacity(self, percent):
        percent = max(5, min(100, int(round(percent))))
        if self.mode == "eraser":
            self.eraser_opacity = percent / 100.0
            self._sync_opacity_slider()
            self._save_settings()
            return
        opacity = percent / 100.0
        if self._text_edit is not None:
            self.opacity = opacity   # the text being typed, and the next
            self._text_edit.opacity = opacity
            self.setFocus()
        else:
            self._edit_look(lambda: setattr(self, "opacity", opacity), lambda s: setattr(s, "opacity", opacity),
                            "opacity")
        self._sync_opacity_slider()
        self.update()
        self._save_settings()

    def _on_opacity_slider_changed(self, v):
        self._set_opacity(v)

    def _set_smoothing(self, percent):
        percent = max(0, min(90, int(round(percent))))
        self.smoothing = percent / 100.0
        self._sync_brush_popup()
        self._save_settings()

    def _sync_brush_popup(self):
        """Brush options, while open, follows changes made elsewhere."""
        pop = getattr(self, "_brush_popup", None)
        if pop is not None and pop.isVisible():
            pop.sync()

    def _set_color(self, color, remember=True):
        """The drawing color, by the same rule as opacity (_edit_look)."""
        color = QColor(color)
        if remember:
            self._remember_color(color)
        if self._text_edit is not None:
            self.color = QColor(color)   # the text being typed, and the next
            self._text_edit.color = QColor(color)
            self.setFocus()
        else:
            self._edit_look(lambda: setattr(self, "color", QColor(color)), lambda s: setattr(s, "color", QColor(color)),
                            "color")
        self._sync_color_swatch()
        if hasattr(self, "preset_btn"):
            self._update_preset_chip()
        self._save_settings()
        self.update()

    def _remember_color(self, color):
        name = QColor(color).name()
        recent = [c for c in self.recent_colors if c != name]
        self.recent_colors = [name] + recent[:C.RECENT_COLORS - 1]

    def add_favorite_color(self, color):
        name = QColor(color).name()
        if name not in self.favorite_colors:
            self.favorite_colors = (self.favorite_colors + [name])[-C.FAVORITE_COLORS:]
            self._save_settings()

    def remove_favorite_color(self, color):
        name = QColor(color).name()
        self.favorite_colors = [c for c in self.favorite_colors if c != name]
        self._save_settings()

    def pick_color(self):
        c = QColorDialog.getColor(self.color, self, "Color")   # the drawing color: brush, shapes, text, notes
        if c.isValid():
            self._set_color(c)

    def _show_color_popup(self):
        if self._color_popup is None:
            self._color_popup = ColorPopup(self)
        self._color_popup.show_below(self.color_btn)

    _BACKDROP_CYCLE = [None, "white", "black", "color"]
    _BACKDROP_LABEL = {None: "Off", "white": "White", "black": "Black", "color": "Color"}

    def _backdrop_icon(self, value):
        if value is None:
            return icons.build_icon("backdrop", "ink_subtle", weight="bold", size=18)
        if value == "color":
            return swatch_icon(self.backdrop_color, 16)
        return swatch_icon("#ffffff" if value == "white" else "#000000", 16)

    def set_backdrop_color(self, color):
        """The Color backdrop: the capture fades toward `color` (its
        strength is how far). Picking one turns it on."""
        c = QColor(color)
        if not c.isValid():
            return
        self.backdrop_color = c.name()
        self._set_backdrop("color")

    def _show_backdrop_color_popup(self, anchor):
        if getattr(self, "_backdrop_color_popup", None) is None:
            self._backdrop_color_popup = ColorPopup(self, target="backdrop")
        self._backdrop_color_popup.show_below(anchor)

    def _set_backdrop(self, value):
        self.backdrop = value
        self._sync_canvas_strip()
        self._save_settings()
        # The backdrop is its own layer, painted underneath the canvas on
        # every paintEvent (see _paint_backdrop), so this only needs a
        # repaint.
        self.update()

    def _cycle_backdrop(self):
        cycle = self._BACKDROP_CYCLE
        idx = (cycle.index(self.backdrop) + 1) % len(cycle) if self.backdrop in cycle else 0
        self._set_backdrop(cycle[idx])

    def _set_backdrop_opacity(self, percent):
        percent = max(10, min(100, int(round(percent))))
        self.backdrop_opacity = percent / 100.0
        strip = getattr(self, "canvas_strip", None)
        if strip is not None:
            strip.sync()
        self._save_settings()
        # Still debounced. The backdrop covers the whole virtual desktop, so
        # a full-window repaint per slider tick is more than needed.
        self._backdrop_rebuild_timer.start(60)

    def _apply_debounced_backdrop_rebuild(self):
        self.update()

    # -- drawing region and margin -----------------------------------------
    #
    # Everything is in this window's logical coordinates, which are the
    # covered monitor's own (the window is exactly one monitor), so painting,
    # input and screen grabs all map through that one monitor's scale.

    def drawable_rect(self):
        """Where strokes can start and are shown: the region plus its
        margin, or the whole window with no region. During a capture, the
        image plus margin in document coordinates (a QRectF)."""
        if self.capture is not None:
            return self._doc_outer()
        return region_mod.outer_rect(self.region, self._margin_px(), self.rect())

    def _refresh_region_button(self):
        """"Full monitor" in More: only while there is a capture or region
        to leave."""
        if self.capture is not None:
            s = self.capture.size()
            tip = f"Close the {round(s.width())} x {round(s.height())} capture and draw on the whole monitor"
        elif self.region is not None:
            tip = f"Drop the {self.region.width()} x {self.region.height()} region and draw on the whole monitor"
        else:
            tip = "Already drawing on the whole monitor (R captures an area)"
        self.region_btn.setEnabled(self.capture is not None or self.region is not None)
        self.region_btn.setToolTip(tip)

    def set_region(self, rect):
        if self.current is not None:
            self._end_stroke()
        if self.capture is not None:
            self.end_capture()
        rect = region_mod.clamp_region(rect, self.rect()) if rect is not None else None
        changed = rect != self.region
        self.region = rect
        self._refresh_region_button()
        if changed:
            logger.info("Drawing region %s", "full monitor" if rect is None else
                        f"{rect.x()},{rect.y()} {rect.width()}x{rect.height()} on {self._anchor_screen().name()}")
        self._sync_canvas_strip()
        self.update()

    def _drawing_now(self):
        """A stroke or a drag in progress (the pen is down): R and Shift+R
        then are almost always an accident (a key brushed, an ExpressKey),
        and would clear the canvas mid-stroke."""
        return (self.current is not None and self._shape_raw_end is not None or
                self.current is not None and self.current.shape is None and bool(self.current.points)
                or self._drag is not None)

    def begin_region_selection(self):
        if self._drawing_now():
            logger.info("R ignored: a stroke is in progress")
            return
        self._commit_text()
        if self.pass_through or self._grabbing or self._selecting:
            return
        if self.current is not None:
            self._end_stroke()
        # Selecting again replaces the capture, like a new snip, once the new
        # area is actually captured. Until then the old capture and its
        # history are kept aside, so Esc can return to them.
        if self.capture is not None:
            self._stash_session()
        self._selecting = True
        self._selection_anchor = None
        self._selection_point = None
        self._sync_canvas_strip()
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.status_changed.emit("Drag to capture an area. Click to draw on the full monitor, Esc to go back")

    def capture_full_monitor(self):
        """Shift+R: capture the whole monitor at once, no selection drag.
        Like a new area, it replaces the current capture once the grab
        succeeds."""
        if self._drawing_now():
            logger.info("Shift+R ignored: a stroke is in progress")
            return
        self._commit_text()
        if self.pass_through or self._grabbing:
            return
        if self._selecting:
            self._cancel_selection_state()
        if self.current is not None:
            self._end_stroke()
        if self.capture is not None:
            self._stash_session()
        self._start_capture(QRect(self.rect()))

    def toggle_margin(self):
        """M: margin on or off. Its widths, color and opacity stay as set."""
        if self.capture is None and self.region is None:
            self._toast("Capture an area first (R or Shift+R)")
            return
        self.set_margin_enabled(not self.margin_enabled)
        self._toast("Margin on" if self.margin_enabled else "Margin off", 900)

    def cycle_backdrop(self):
        """Shift+B: backdrop Off, White, Black, Color. Its strength stays as set."""
        self._cycle_backdrop()
        self._toast(f"Backdrop: {self._BACKDROP_LABEL[self.backdrop]}", 900)

    # -- image analysis -------------------------------------------------------
    #
    # Original, grayscale or value groups, with squint blur,
    # exposure and contrast, all on a copy of the image (analysis.py).
    # Annotations sit on their own layer and never change. Mirroring flips
    # the whole view, so annotations, guides and callouts stay on the
    # features they mark. Exports show the original unless "Include in
    # export" is on.

    def set_analysis(self, **values):
        """Change analysis settings (mode, steps, blur, exposure, contrast,
        flip_h, flip_v, include_in_export) and refresh the view."""
        a = self.analysis
        for name, value in values.items():
            setattr(a, name, value)
        if self.capture is not None and ("flip_h" in values or "flip_v" in values):
            # The image stays where it is on screen; only its content (and
            # the margin and annotations) mirror around its center.
            image_view = self.capture.transform().mapRect(self.capture.image_rect())
            self.capture.flip_h, self.capture.flip_v = a.flip_h, a.flip_v
            moved = self.capture.transform().mapRect(self.capture.image_rect())
            self.capture.offset += image_view.topLeft() - moved.topLeft()
            if not self.canvas_strip.isHidden():
                self._place_canvas_strip()
        if set(values) & {"blur", "exposure", "contrast"} and not set(values) & {"mode", "steps"}:
            # Scrubbed: recompute once the drag pauses, so a big capture
            # stays smooth to scrub.
            self._analysis_timer.start(30)
        else:
            self._analysis_timer.stop()
            self._refresh_analysis()
        self._sync_canvas_strip()
        self.update()

    def reset_analysis(self):
        include = self.analysis.include_in_export
        self.set_analysis(mode="original", steps=5, blur=0.0, exposure=0.0, contrast=0.0, flip_h=False,
                          flip_v=False, include_in_export=include)

    def toggle_grayscale(self):
        """Shift+G: grayscale on or off (from any analysis mode)."""
        if self.capture is None:
            self._toast("Capture an area first (R or Shift+R)")
            return
        mode = "original" if self.analysis.mode == "grayscale" else "grayscale"
        self.set_analysis(mode=mode)
        self._toast(analysis.MODE_LABELS[mode], 900)

    def toggle_mirror(self):
        """Shift+H: mirror the view left to right."""
        if self.capture is None:
            self._toast("Capture an area first (R or Shift+R)")
            return
        self.set_analysis(flip_h=not self.analysis.flip_h)
        self._toast("Mirrored" if self.analysis.flip_h else "Not mirrored", 900)

    def set_compare_original(self, held):
        """Hold O (or the HUD's compare button): the original image, for a
        before/after look at the analysis view."""
        if held != self._compare_original:
            self._compare_original = held
            self.update()

    def _refresh_analysis(self):
        cap = self.capture
        if cap is None:
            self._display_image = None
            brush.set_callout_source(None)
            return
        key = (id(cap), self.analysis.key())
        if key == self._display_key:
            return
        self._display_key = key
        if self.analysis.is_identity():
            self._display_image = None
        else:
            self._display_image = analysis.apply(cap.image, self.analysis)
        self._view_image_cache = (None, None)
        brush.set_callout_source(self._callout_image())
        if any(st.shape == "callout" for st in self.history):
            self._rebuild_canvas()
        self.update()

    def _view_image(self):
        """The image as drawn on screen: processed (unless comparing) and
        mirrored with the view."""
        cap = self.capture
        base = cap.image if (self._compare_original or self._display_image is None) else self._display_image
        if not (cap.flip_h or cap.flip_v):
            return base
        key = (id(base), cap.flip_h, cap.flip_v)
        cached_key, cached = self._view_image_cache
        if cached_key != key:
            cached = analysis.mirrored(base, cap.flip_h, cap.flip_v)
            self._view_image_cache = (key, cached)
        return cached

    # -- composition guides -------------------------------------------------

    def set_guide(self, kind, on):
        """One guide at a time: turning one on replaces the current one."""
        self.set_guides(kinds={kind} if on else set(), visible=True)

    def set_guides(self, **values):
        for name, value in values.items():
            setattr(self.guides, name, value)
        self._sync_canvas_strip()
        self.update()

    def toggle_guides(self):
        """G: guides on and off (the rule of thirds the first time)."""
        if self.capture is None:
            self._toast("Capture an area first (R or Shift+R)")
            return
        if not self.guides.kinds:
            self.set_guides(kinds={"thirds"}, visible=True)
        else:
            self.set_guides(visible=not self.guides.visible)
        self._toast("Guides on" if self.guides.shown() else "Guides off", 900)

    def _show_guides_color_popup(self, anchor):
        if self._guides_color_popup is None:
            self._guides_color_popup = ColorPopup(self, target="guides")
        self._guides_color_popup.show_below(anchor)

    def _finish_region_selection(self, end_pos):
        anchor = self._selection_anchor
        self._cancel_selection_state()
        if anchor is None:
            return
        rect = region_mod.selection_rect(anchor, end_pos, self.rect())
        if region_mod.is_usable(rect):
            self._start_capture(rect)
        else:
            # A click: full-monitor drawing. The capture set aside stays
            # recoverable (Ctrl+Z): a tap after an accidental R is common.
            self._retire_session(self._stashed_session)
            self._stashed_session = None
            self.set_region(None)
            self.status_changed.emit("Drawing on the full monitor. R to capture an area")

    # -- centered capture ---------------------------------------------------

    def _margin_px(self):
        """(top, right, bottom, left), all 0 with the margin off."""
        return tuple(self.margins) if self.margin_enabled else (0, 0, 0, 0)

    def _doc_outer(self):
        return self.capture.outer_rect(self._margin_px())

    def _to_doc(self, pos):
        """Window position to stroke coordinates."""
        return self.capture.to_doc(pos) if self.capture is not None else QPointF(pos)

    def _to_view(self, pos):
        """Stroke coordinates to window position."""
        return self.capture.to_view(pos) if self.capture is not None else pos

    def _view_scale(self):
        return self.capture.scale if self.capture is not None else 1.0

    def _fit_capture(self):
        """Center the capture (image plus margin) on the monitor, shrunk
        only if it doesn't fit. The image keeps its own resolution."""
        if getattr(self, "capture", None) is None:
            return
        dpr = max(1.0, float(self.devicePixelRatioF()))
        full = QRectF(self.rect())
        scale, offset = capture_mod.fit(self.capture.flip_rect(self._doc_outer()), full, dpr)
        # Leave room above for the toolbar and below for the canvas strip,
        # unless that would shrink the capture: image pixels 1:1 matter
        # more than the chrome sitting off the margin.
        top, bottom = self._chrome_reserve()
        if top or bottom:
            r_scale, r_offset = capture_mod.fit(self.capture.flip_rect(self._doc_outer()),
                                                full.adjusted(0, top, 0, -bottom), dpr)
            if r_scale >= scale - 1e-9:
                scale, offset = r_scale, r_offset
        self.capture.scale = scale
        self.capture.offset = offset
        if getattr(self, "canvas_strip", None) is not None:
            self.canvas_strip.sync_meta()
        if getattr(self, "canvas_strip", None) is not None and not self.canvas_strip.isHidden():
            self._place_canvas_strip()
        self.update()

    def _start_capture(self, rect):
        """Grab `rect` (window coordinates) from the screen once nothing of
        ours is painted over it, then enter the capture."""
        panel_vis = not self.panel.isHidden()  # its own flag; see #25
        self._grabbing = True
        self.panel.hide()
        self.canvas_strip.hide()
        self.toast_label.hide()
        self.hover_tip.hide()
        self.cursor_pos = None
        self.repaint()
        QApplication.processEvents()
        QTimer.singleShot(capture_mod.GRAB_DELAY_MS, lambda: self._finish_start_capture(rect, panel_vis))

    def _finish_start_capture(self, rect, panel_vis):
        grab = None
        try:
            screen = self._target_screen or QGuiApplication.primaryScreen()
            r = rect.translated(self.geometry().topLeft() - screen.geometry().topLeft())
            full = screen.grabWindow(0)
            if full.isNull():
                logger.error("Capture: screen grab returned nothing for %s", screen.name())
            else:
                # The screen's own ratio: full width / logical width is off
                # at 175% when the logical width was rounded (1097 for 1920).
                grab = capture_mod.crop_grab(full, r, screen.devicePixelRatio())
                if grab.isNull():
                    logger.error("Capture: %s is outside the grab of %s", r, screen.name())
        except Exception:
            logger.exception("Capture grab failed")
        finally:
            self._grabbing = False
            if panel_vis and not self.pass_through:
                self.panel.show()
            self.update()
            self.claim_foreground("new capture")
        if grab is None or grab.isNull():
            self.begin_region_selection()
            # After the selection prompt, so it isn't replaced by it.
            self.status_changed.emit("Capture failed, see log. Drag to try again")
            return
        self._enter_capture(capture_mod.Capture(grab, rect))

    def _stash_session(self):
        self._cancel_text()
        if self.current is not None:
            self._end_stroke()
        self._set_selection(None)
        self._stashed_session = (self.capture, self.history)
        self.history = History(C.MAX_STROKE_HISTORY)
        self.capture = None
        self._live_layer = None
        self._panning = None
        self.cursor_pos = None
        self.lazy_pos = None
        self._rebuild_canvas()
        self._refresh_history_buttons()
        self._refresh_region_button()
        self._sync_canvas_strip()
        self.update()

    def _restore_stashed_session(self):
        """Back to the capture and history that were set aside when a new
        selection started. Returns True if there was one."""
        if self._stashed_session is None:
            return False
        self.capture, self.history = self._stashed_session
        self._stashed_session = None
        self.region = None
        self._rebuild_canvas()
        self._refresh_history_buttons()
        self._refresh_region_button()
        self._sync_canvas_strip()
        self.update()
        return True

    def _retire_session(self, session):
        """Keep a replaced (capture, history) for Ctrl+Z when it holds any
        annotations; one level, the latest."""
        if session is None:
            return
        capture, history = session
        n = len(history) if history is not None else 0
        if capture is None or n == 0:
            return
        self._previous_session = (capture, history)
        self.undo_btn.setEnabled(True)
        logger.info("Capture with %d annotation(s) replaced; kept for Ctrl+Z", n)
        self._toast(f"Previous capture kept: Ctrl+Z brings it back ({n} annotation{'s' if n != 1 else ''})", 4000)

    def _restore_previous_session(self):
        """Ctrl+Z with nothing left to undo: back to the capture a new one
        replaced. The current one is kept in its place if it has work."""
        prev = self._previous_session
        if prev is None:
            return False
        if self._selecting:
            self._cancel_selection_state()
        self._cancel_text()
        self._set_selection(None)
        current = (self.capture, self.history)
        self.capture, self.history = prev
        self._previous_session = current if (current[0] is not None and len(current[1])) else None
        self._stashed_session = None
        self.region = None
        self.current = None
        self._erased = []
        self._hidden_ids.clear()
        self.cursor_pos = None
        self.lazy_pos = None
        # The processed image and the callouts' source follow the capture,
        # as for a new one (_enter_capture).
        self.capture.flip_h, self.capture.flip_v = self.analysis.flip_h, self.analysis.flip_v
        self._display_key = None
        self._refresh_analysis()
        self._fit_capture()
        self._place_chrome()
        self._rebuild_canvas()
        self._refresh_history_buttons()
        self._refresh_region_button()
        self._sync_canvas_strip()
        self.update()
        logger.info("Previous capture restored (%d annotations)", len(self.history))
        swap = self._previous_session is not None and not self.history.undo_stack
        self._toast("Previous capture back" + (": Ctrl+Z again to swap" if swap else ""), 2500)
        return True

    def _enter_capture(self, cap):
        self._retire_session(self._stashed_session)
        self._stashed_session = None
        if self.current is not None:
            self._end_stroke()
        self.region = None
        self.capture = cap
        cap.flip_h, cap.flip_v = self.analysis.flip_h, self.analysis.flip_v
        self._display_key = None
        self._refresh_analysis()
        self._panel_moved_in_capture = False
        self.history.clear()
        self.current = None
        self._erased = []
        self._hidden_ids.clear()
        self.cursor_pos = None  # window coordinates until the next move
        self.lazy_pos = None
        self._fit_capture()
        self._place_chrome()  # dock the toolbar above the new canvas
        self._rebuild_canvas()
        self._refresh_history_buttons()
        self._refresh_region_button()
        self._sync_canvas_strip()
        self.update()
        s = cap.size()
        logger.info("Captured %dx%d at %gx from %s", round(s.width()), round(s.height()), cap.dpr,
                    f"{cap.source_rect.x()},{cap.source_rect.y()}")
        self.status_changed.emit("Space+drag moves it. F9 saves, R captures again, Esc hides")

    def end_capture(self):
        """Discard the capture and its strokes."""
        self._cancel_text()
        if self.capture is None:
            return
        self.current = None
        self._live_layer = None
        self._panning = None
        brush.set_callout_source(None)
        # In the capture's coordinates; meaningless once it's gone.
        self.cursor_pos = None
        self.lazy_pos = None
        self.capture = None
        self.history.clear()
        self._rebuild_canvas()
        self._refresh_history_buttons()
        self._refresh_region_button()
        self._sync_canvas_strip()
        self.update()

    def capture_export(self):
        margin_fill = region_mod.margin_color(self.margin_color) if self.margin_enabled else None
        # The backdrop as set, also during pass-through (which only hides
        # it on screen).
        backdrop = self._backdrop_fill(ignore_pass_through=True)
        # The analysis view goes into the export only when asked for: the
        # processed image and the mirroring, exactly as on screen.
        shown = self.analysis.include_in_export and self.analysis.is_active()
        canvas = self._canvas
        if not shown and self._display_image is not None and any(st.shape == "callout" for st in self.history):
            # Callouts show the analysis view on screen; an export of the
            # original magnifies the original.
            brush.set_callout_source(self.capture.image.toImage())
            try:
                canvas = self._build_canvas()
            finally:
                brush.set_callout_source(self._callout_image())
        spots = [st for st in self.history if brush.dims(st)]
        dim = brush.spotlight_mask(spots, self.capture.image_rect(), self.spot_dim)
        out = capture_mod.compose_export(self.capture, canvas, self._canvas_origin, self._margin_px(),
                                         margin_fill, backdrop,
                                         source_image=self._display_image if shown else None, dim=dim)
        if self.guides.include_in_export and self.guides.shown():
            # The image's own top-left in the export (margins in whole
            # image pixels, as compose_export placed them).
            top, _r, _b, left = (self.capture.margin_px(self._margin_px()) if self.margin_enabled else (0, 0, 0, 0))
            painter = QPainter(out)
            try:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                painter.translate(left / self.capture.dpr, top / self.capture.dpr)
                guides_mod.paint(painter, self.capture.image_rect(), self.guides, self.guides.thickness,
                                 cosmetic=False)
            finally:
                painter.end()
        if shown and (self.analysis.flip_h or self.analysis.flip_v):
            dpr = out.devicePixelRatio()
            out = QPixmap.fromImage(analysis.mirrored(out.toImage(), self.analysis.flip_h, self.analysis.flip_v))
            out.setDevicePixelRatio(dpr)
        return self._export_kit_labels(out, shown)

    def _stop_panning(self):
        """Forget Space and any drag in progress. Called when the key or
        mouse release may never arrive here: focus loss, pass-through, a
        release over the toolbar."""
        self._space_held = False
        if self._panning is not None:
            self._panning = None
        if not self._selecting:
            self.unsetCursor()

    def focusOutEvent(self, event):
        self.focusOutEvent_reset_temporary()
        # Space released after Alt+Tab never reaches us; without this every
        # click would keep panning.
        if self._space_held or self._panning is not None:
            self._stop_panning()
        super().focusOutEvent(event)

    def changeEvent(self, event):
        if (event.type() == QEvent.Type.ActivationChange and not self.isActiveWindow()
                and (self._space_held or self._panning is not None)):
            self._stop_panning()
        super().changeEvent(event)

    def _pan_input(self, kind, pos):
        """Space+drag moves the whole capture: image, margin and strokes."""
        if kind == "press":
            self._panning = (QPointF(pos), QPointF(self.capture.offset))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        elif kind == "move" and self._panning is not None:
            start, offset = self._panning
            dpr = max(1.0, float(self.devicePixelRatioF()))
            self.capture.offset = QPointF(capture_mod.snap(offset.x() + pos.x() - start.x(), dpr),
                                          capture_mod.snap(offset.y() + pos.y() - start.y(), dpr))
            if not self.canvas_strip.isHidden():
                self._place_canvas_strip()
            self.update()
        elif kind == "release":
            self._panning = None
            if self._space_held:
                self.setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.unsetCursor()

    def _wants_pan(self):
        return self.capture is not None and (self._space_held or self._panning is not None)

    def keyPressEvent(self, event):
        if self._text_edit is not None:
            self._text_key(event)
            return
        if (self.selected() and self._drag is None and event.key() in
                (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down)):
            self._nudge(event.key(), bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
            event.accept()
            return
        if event.key() == Qt.Key.Key_Shift:
            self._shift_changed()
        if event.key() == Qt.Key.Key_Alt and not event.isAutoRepeat():
            self._shift_changed()
        if event.key() == Qt.Key.Key_H and not event.modifiers() and not event.isAutoRepeat():
            self._set_peek(True)
            event.accept()
            return
        if event.key() == Qt.Key.Key_O and not event.modifiers() and not event.isAutoRepeat():
            self.set_compare_original(True)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Space:
            if not event.isAutoRepeat() and self.capture is not None and not self._selecting:
                self._space_held = True
                if self._panning is None:
                    self.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        super().keyPressEvent(event)

    def _shift_changed(self):
        """Shift or Alt went down or up: re-apply or drop the constraint on a shape
        being drawn or a handle being dragged, without waiting for a move."""
        if self.current is not None and self.current.shape is not None:
            self._update_shape_end()
        drag = self._drag
        if drag is not None and drag["kind"] in ("resize", "rotate") and drag["moved"] and "pos" in drag:
            self._annotation_move(drag["pos"])

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key.Key_Control and not event.isAutoRepeat() and self._spring_from is not None:
            self._spring_back()
        if event.key() == Qt.Key.Key_Shift:
            self._shift_changed()
        if event.key() == Qt.Key.Key_Alt and not event.isAutoRepeat():
            self._shift_changed()
        if event.key() == Qt.Key.Key_O and not event.isAutoRepeat():
            self.set_compare_original(False)
        if event.key() == Qt.Key.Key_H and not event.isAutoRepeat():
            self._set_peek(False)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Space:
            if not event.isAutoRepeat():
                self._space_held = False
                if self._panning is None and not self._selecting:
                    self.unsetCursor()
            event.accept()
            return
        super().keyReleaseEvent(event)

    def _cancel_selection_state(self):
        self._selecting = False
        self._selection_anchor = None
        self._selection_point = None
        self._sync_canvas_strip()
        self.unsetCursor()
        self.update()

    # -- canvas view: zoom, frame, actual pixels -----------------------------
    #
    # Only the view changes (capture.scale and offset). Strokes stay in the
    # image's own coordinates and the canvas stays at the image's pixel
    # density, so exports are full resolution at any zoom.

    ZOOM_MIN, ZOOM_MAX = 0.05, 16.0

    def _zoom_anchor(self):
        p = self.mapFromGlobal(QCursor.pos())
        return QPointF(p) if self.rect().contains(p) else QPointF(self.width() / 2, self.height() / 2)

    def zoom_percent(self):
        """Zoom relative to actual pixels (one image pixel per screen pixel)."""
        if self.capture is None:
            return 100.0
        return self.capture.scale * self._window_dpr() / max(1e-6, self.capture.dpr) * 100.0

    def zoom_at(self, view_pos, factor):
        cap = self.capture
        if cap is None or self._grabbing or self._capturing:
            return
        doc = cap.to_doc(view_pos)
        scale = max(self.ZOOM_MIN, min(self.ZOOM_MAX, cap.scale * factor))
        self._set_view(scale, cap.offset_for(view_pos, doc, scale))

    def zoom_by(self, factor):
        self.zoom_at(self._zoom_anchor(), factor)

    def _set_view(self, scale, offset):
        cap = self.capture
        if cap is None:
            return
        cap.scale = scale
        cap.offset = offset
        self.canvas_strip.sync_meta()
        self._toast(f"{self.zoom_percent():.0f}%", 700)
        if not self.canvas_strip.isHidden():
            self._place_canvas_strip()
        self.update()

    def frame_capture(self):
        """Ctrl+0: the whole capture centered on the monitor."""
        if self.capture is None:
            return
        self._fit_capture()
        self._place_chrome()
        self._toast(f"Fit: {self.zoom_percent():.0f}%", 700)

    def actual_pixels(self):
        """Ctrl+1: one image pixel per screen pixel, around the cursor."""
        cap = self.capture
        if cap is None:
            return
        anchor = self._zoom_anchor()
        doc = cap.to_doc(anchor)
        scale = cap.dpr / self._window_dpr()
        d = self._window_dpr()
        offset = cap.offset_for(anchor, doc, scale)
        self._set_view(scale, QPointF(capture_mod.snap(offset.x(), d), capture_mod.snap(offset.y(), d)))

    def wheelEvent(self, event):
        # Wheel zooms around the cursor, on a capture (a live screen can't
        # be zoomed). Trackpad pixel deltas zoom smoothly.
        pos = self._overlay_pos(event)
        if self.capture is None or self.pass_through or self._point_over_ui(pos):
            event.ignore()
            return
        dy = event.angleDelta().y()
        if dy:
            self.zoom_at(pos, 1.25 ** (dy / 120.0))
        event.accept()

    # -- on-canvas size and opacity (Alt+right-drag), like Photoshop ------------

    def _adjust_input(self, kind, view_pos):
        if kind == "press":
            if self.mode not in ("brush", "eraser") and self.mode not in SHAPES:
                return
            self._adjust = {"anchor": QPointF(view_pos), "size": self._active_size(),
                            "opacity": self._active_opacity()}
            self._move_cursor(self._to_doc(view_pos))
            self.setCursor(Qt.CursorShape.BlankCursor)
            self._show_size_preview()
        elif kind == "move" and self._adjust is not None:
            a = self._adjust
            dx = view_pos.x() - a["anchor"].x()
            dy = view_pos.y() - a["anchor"].y()
            # Sideways: size, by ratio (100 px doubles it). Up: more opaque.
            self._set_size(a["size"] * 2 ** (dx / 100.0))
            self._set_opacity(a["opacity"] * 100 - dy / 2.0)
            self._show_size_preview()
        elif kind == "release":
            self._adjust = None
            self.unsetCursor()
            self._size_preview_until = 0.0
            self.update()

    def _paint_adjust_hud(self, painter):
        a = self._adjust
        text = f"SIZE {brushes.format_size(self._active_size())}   OPACITY {int(round(self._active_opacity() * 100))}%"
        self._paint_pill(painter, QPointF(a["anchor"].x(), a["anchor"].y() + self._ring_diameter() / 2 + 10),
                         text, center=True)

    # -- temporary tools ------------------------------------------------------------

    def _set_peek(self, held):
        """Hold H to see the artwork without annotations (before/after).
        View only: nothing changes and exports are unaffected."""
        if held == self._peek:
            return
        self._peek = held
        if held:
            self._toast("Annotations hidden while H is held", 60000)
        else:
            self.toast_label.hide()
        self.update()

    def focusOutEvent_reset_temporary(self):
        if self._spring_from is not None:
            self._spring_back()   # Ctrl's release may never arrive now
        self._set_peek(False)
        self.set_compare_original(False)
        if self._adjust is not None:
            self._adjust_input("release", QPointF())

    def _escape(self):
        """Esc backs out of whatever is in progress, one thing at a time,
        and otherwise hides to the tray. It never discards a capture or
        switches to full-monitor drawing; those take a deliberate action.
        (Text editing handles its own Esc: cancel the edit.)"""
        if self._grabbing:
            return
        if close_panels():
            return  # an open panel (brush picker, menu, colors) closes first
        if self._adjust is not None:
            self._adjust_input("release", QPointF())
            return
        if self._margin_drag is not None:
            self._margin_input("cancel", QPointF())
            return
        if self._drag is not None or self._marquee is not None:
            self._cancel_manipulation()
            return
        if self.current is not None and self.current.shape is not None:
            self.current = None
            self._live_layer = None
            self._shape_raw_end = None
            self.update()
            return
        if self.selected():
            self._set_selection(None)
            return
        if self._selecting:
            self._cancel_selection_state()
            self._restore_stashed_session()
        self.dismiss()

    def _cancel_manipulation(self):
        """Put a moved, resized or rotated annotation back where it was."""
        self._drag = None
        self._sync_angle_field(self.selection)
        self._floating = None
        self._floating_group = []
        self._marquee = None
        self._lasso = None
        if self._hidden_ids:
            self._hidden_ids = set()
            self._rebuild_canvas()
        self._text_dragging = False
        if self._hidden_stroke is not None:
            self._hidden_stroke = None
            self._rebuild_canvas()
        self.update()

    def _selection_input(self, kind, pos):
        """Mouse or pen input while selecting an area. kind: press, move,
        release."""
        pos = QPointF(max(0.0, min(pos.x(), self.width())), max(0.0, min(pos.y(), self.height())))
        before = self._selection_dirty_rect()
        if kind == "press":
            self._selection_anchor = pos
            self._selection_point = pos
        elif kind == "move" and self._selection_anchor is not None:
            self._selection_point = pos
        elif kind == "release" and self._selection_anchor is not None:
            self._finish_region_selection(pos)
            return
        # Repaint only around the old and new outline, not the whole monitor.
        after = self._selection_dirty_rect()
        dirty = before.united(after) if before is not None and after is not None else (before or after)
        if dirty is not None:
            self.update(dirty)

    def _selection_dirty_rect(self):
        if self._selection_anchor is None:
            return None
        rect = region_mod.selection_rect(self._selection_anchor, self._selection_point, self.rect())
        # Room for the corner marks and the size readout under the corner.
        return rect.adjusted(-140, -4, 4, 44)

    def set_margin_enabled(self, enabled):
        before = self.drawable_rect()
        self.margin_enabled = bool(enabled)
        self._region_settings_changed(before)

    # Adjusting thickness, color or opacity turns the margin on: those
    # controls are only ever touched to see a margin, and leaving it off
    # made them look broken (#13).

    def set_margin_size(self, value):
        """Every side to one width."""
        before = self.drawable_rect()
        self.margin_size = max(C.MARGIN_MIN_SIZE, min(C.MARGIN_MAX_SIZE, int(round(value))))
        self.margin_enabled = True
        self._region_settings_changed(before)

    def set_margin_side(self, side, value):
        """One side (top, right, bottom or left); all of them while
        linked."""
        if self.margin_linked:
            self.set_margin_size(value)
            return
        before = self.drawable_rect()
        sides = list(self.margin_sides)
        sides[C.MARGIN_SIDES.index(side)] = max(C.MARGIN_SIDE_MIN, min(C.MARGIN_MAX_SIZE, int(round(value))))
        self.margin_sides = sides
        self.margin_enabled = True
        self._region_settings_changed(before)

    def set_margin_linked(self, linked):
        """Linked uses the one width, unlinked the four sides; switching
        keeps both as they were. Sides never set on their own start from
        the width, so the first unlink doesn't jump."""
        before = self.drawable_rect()
        linked = bool(linked)
        if not linked and self.margin_linked and len(set(self.margin_sides)) == 1:
            self.margin_sides = [self.margin_width] * 4
        self.margin_linked = linked
        self._region_settings_changed(before)

    def set_margin_color(self, name):
        before = self.drawable_rect()
        color = QColor(name)
        self.margin_color = color.name() if color.isValid() else C.DEFAULT_MARGIN_COLOR
        self.margin_enabled = True
        self._region_settings_changed(before)

    def _show_margin_color_popup(self, anchor):
        if self._margin_color_popup is None:
            self._margin_color_popup = ColorPopup(self, target="margin")
        self._margin_color_popup.show_below(anchor)

    def set_margin_opacity(self, value):
        before = self.drawable_rect()
        self.margin_opacity = max(0.1, min(1.0, float(value)))
        self.margin_enabled = True
        self._region_settings_changed(before)

    def _region_settings_changed(self, before):
        self._save_settings()
        self._sync_canvas_strip()
        # Repaint the old and new margin area now. A restarting debounce
        # timer here meant no redraw at all while a slider was being
        # dragged (#13); Qt already merges update() calls into one paint
        # per event-loop pass. Fills and the clip only; the canvas is
        # untouched.
        if self.capture is not None:
            # Thickness changes the canvas extent: rebuild the stroke layer
            # for it. The image stays where it is, as when dragging an edge
            # handle (Ctrl+0 fits the whole canvas again). Color and opacity
            # are fills only.
            if before != self._doc_outer():
                self._rebuild_canvas()
                self._place_chrome()  # the toolbar stays docked above the new edge
            self.update()
        elif self.region is not None:
            self.update(before.united(self.drawable_rect()).adjusted(-2, -2, 2, 2))


    # -- window / mode actions ---------------------------------------------

    def set_tray_available(self, available, hotkey_text=None):
        """Called by app.py once the tray icon exists. Esc and the toolbar's
        last button then hide to the tray instead of exiting."""
        self._tray_available = bool(available)
        if self._tray_available:
            shows = f"{hotkey_text} or the tray icon" if hotkey_text else "the tray icon"
            self.exit_btn.setIcon(icons.build_icon("hide"))
            self.exit_btn.setText("Hide to tray")
            self.exit_btn.setToolTip(f"Hide (Esc). {shows} shows it again")
        else:
            self.exit_btn.setIcon(icons.build_icon("exit"))
            self.exit_btn.setText("Exit")
            self.exit_btn.setToolTip("Exit (Esc)")

    def dismiss(self):
        """Esc / toolbar: hide to the tray, or exit when there's no tray."""
        if self._tray_available:
            self.hide_to_tray()
            self.hidden_to_tray.emit()
        else:
            logger.info("Exit requested from the overlay (no tray icon)")
            QApplication.quit()

    def hide_to_tray(self):
        """Hide everything this window shows, keeping all state: strokes,
        undo history, region, margin, backdrop and pass-through all come
        back as they were. Nothing repaints or polls while hidden."""
        close_panels()
        self._commit_text()
        if not self.isVisible():
            return
        if self._selecting:
            self._cancel_selection_state()
        if self.current is not None:
            self._end_stroke()
        self._panning = None
        self._space_held = False
        for popup in (self._color_popup, self._margin_color_popup, self.canvas_strip.dims_popup,
                      self.canvas_strip.backdrop_menu, self.canvas_strip.analysis_panel.popup,
                      self.canvas_strip.guides_panel.popup, self._guides_color_popup):
            if popup is not None and popup.isVisible():
                popup.close()
        self._pass_through_badge.hide()
        self._hover_tip_timer.stop()
        self.hover_tip.hide()
        self._toast_timer.stop()
        self.toast_label.hide()
        self._alignment_timer.stop()
        self.save_settings_now()
        self.hide()
        # After the hide has been processed, so the window's buffers are
        # released first.
        QTimer.singleShot(0, native_windows.trim_working_set)
        logger.info("Overlay hidden")

    def claim_foreground(self, reason):
        """Become the foreground window, and log whether that worked. Tablet
        drivers choose Windows Ink (pressure) or mouse emulation from the
        foreground application's settings, so until the overlay is
        foreground a pen can reach it as a plain mouse: the first strokes
        after showing it came without pressure until a click activated it."""
        if not self.isVisible() or self.pass_through:
            return False
        self._strokes_to_log = 5
        if QGuiApplication.platformName() != "windows":
            return False  # offscreen tests: no real window to bring forward
        ok = native_windows.claim_foreground(int(self.winId()))
        if ok:
            logger.info("Foreground: overlay (%s)", reason)
        else:
            _hwnd, _pid, name = native_windows.foreground_info()
            logger.warning("Foreground: still %s after %s; a pen may draw without pressure until the overlay is "
                           "clicked", name or "another window", reason)
        return ok

    def show_overlay(self):
        if self.isVisible():
            self.raise_()
            self.activateWindow()
            self.claim_foreground("show")
            return
        self.show()
        if self.pass_through:
            self._position_pass_through_badge()
            self._pass_through_badge.show()
            self._pass_through_badge.raise_()
        else:
            self.raise_()
            self.activateWindow()
            self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
            self.claim_foreground("show")
        logger.info("Overlay shown")

    def toggle_visibility(self):
        if self.isVisible():
            self.hide_to_tray()
        else:
            self.show_overlay()

    def toggle_pass_through(self):
        self._commit_text()
        if not self.isVisible():
            # From the tray while hidden: come back first, so the badge
            # isn't left floating over nothing.
            self.show_overlay()
        if self._selecting:
            self._cancel_selection_state()
        # A pan's release is ignored once clicks pass through.
        self._stop_panning()
        self.pass_through = not self.pass_through

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, self.pass_through)
        # The Qt attribute above doesn't reach the native WS_EX_TRANSPARENT
        # style for this window's flags, so clicks keep landing here. Set
        # the native style directly. See native_windows.py.
        ok = set_click_through(int(self.winId()), self.pass_through)
        if not ok and self._click_through_native_ok is not False:
            logger.warning("Couldn't set native click-through; relying on Qt's attribute only")
        self._click_through_native_ok = ok
        self.panel.setVisible(not self.pass_through and not self._ui_hidden)
        self._sync_canvas_strip()
        self.pass_btn.setChecked(self.pass_through)
        focus = QApplication.focusWindow()
        # One line per transition, so a report of "toolbar stopped
        # responding" (#3) comes with the click-through state in the log.
        logger.info(
            "Pass-through %s: Qt transparent=%s, native WS_EX_TRANSPARENT=%s, focus=%s",
            "on" if self.pass_through else "off",
            self.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents),
            bool(native_windows.get_ex_style(int(self.winId())) & native_windows.WS_EX_TRANSPARENT),
            focus.objectName() or type(focus).__name__ if focus is not None else None,
        )

        if self.pass_through:
            self.status_changed.emit("Pass-through ON. Click the badge or F8 to return")
            self._position_pass_through_badge()
            self._pass_through_badge.show()
            self._pass_through_badge.raise_()
        else:
            self._pass_through_badge.hide()
            self.status_changed.emit("Draw mode")
            self.raise_()
            self.activateWindow()
            self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
            self.claim_foreground("pass-through off")

        # The backdrop layer checks self.pass_through itself every repaint
        # (see _paint_backdrop), so no canvas rebuild is needed here either.
        self.update()
        QApplication.processEvents()

    def _restore_step_state(self, entry, index):
        """Tool state recorded with an undo step: index 0 before, 1 after."""
        for name, values in entry.state.items():
            setattr(self, name, values[index])
        if entry.state:
            self._sync_critique_widgets()

    def undo(self):
        self._commit_text()
        if not self.history.undo_stack and self._previous_session is not None:
            self._restore_previous_session()
            return
        entry = self.history.undo()
        if entry:
            self._restore_step_state(entry, 0)
            self._rebuild_canvas()
            self._refresh_history_buttons()
            self.update()

    def redo(self):
        self._commit_text()
        entry = self.history.redo()
        if entry:
            self._restore_step_state(entry, 1)
            self._rebuild_canvas()
            self._refresh_history_buttons()
            self.update()

    def clear(self):
        """Remove every annotation as one undoable step. The captured image,
        margin and backdrop stay."""
        self._cancel_text()
        if self.current is not None:
            self.current = None
            self._live_layer = None
            self._drop_erasing()
        if len(self.history) == 0:
            self.update()
            return
        self._set_selection(None)
        self.history.change(list(self.history.strokes), [])
        self._rebuild_canvas()
        self._refresh_history_buttons()
        self.update()
        self.status_changed.emit("Cleared. Ctrl+Z brings it back")

    def _refresh_history_buttons(self):
        if self.selection is not None and not self.history.contains(self.selection):
            self.selection = None
            self._sync_text_bar()
        if self.group and not all(self.history.contains(m) for m in self.group):
            self._set_selected([m for m in self.group if self.history.contains(m)])
        self.undo_btn.setEnabled(len(self.history.undo_stack) > 0 or getattr(self, "_previous_session", None) is not None)
        self.redo_btn.setEnabled(len(self.history.redo_stack) > 0)
        strip = getattr(self, "history_strip", None)
        if strip is not None:
            strip.sync()
        if getattr(self, "kit_legend_shown", False):
            self._legend_timer.start(0)   # a note placed, edited or removed: make room for the legend
        if hasattr(self, "kit_chip"):
            self._sync_kit_widgets()      # undo and redo bring a selected instrument's settings back

    # -- stroke lifecycle --------------------------------------------------

    def _begin_stroke(self, pos, pressure, eraser=None):
        # pos is in stroke coordinates (see _to_doc).
        if self.pass_through:
            return
        if self.capture is not None:
            if not self._doc_outer().contains(QPointF(pos)):
                return
        elif self.region is not None and not self.drawable_rect().contains(QPointF(pos).toPoint()):
            return
        self.raw_pos = QPointF(pos)
        self.lazy_pos = QPointF(pos)
        self._move_cursor(QPointF(pos))
        self.pressure = pressure if pressure > 0 else C.DEFAULT_PRESSURE
        use_eraser = self.mode == "eraser" if eraser is None else (eraser or self.mode == "eraser")
        if self.mode in CRITIQUE and not use_eraser:
            self._begin_critique(QPointF(pos))
            return
        if self.mode in crit_kinds.KINDS and not use_eraser:
            self._begin_kit(QPointF(pos))
            return
        # Brush size is on-screen size; a fitted (shrunk) capture gets a
        # proportionally larger stroke in image pixels.
        shape = self.mode if self.mode in SHAPES and not use_eraser else None
        base = self.eraser_size if use_eraser else self.outlines["shape"] if shape is not None else self.brush_size
        strength = self.eraser_opacity if use_eraser else self.opacity
        self.current = Stroke(self.color, base / self._view_scale(), strength, use_eraser, shape)
        if shape is not None:
            self.current.extra = {"line": self.line_styles["shape"], "outline": True}
            if shape in brush.REGIONS:
                brush.apply_treatments(self.current.extra, self.shape_fill)
        self._live_layer = None
        self._live_layer_origin = None
        if shape is not None:
            # Two points, start and end, both at the press. No lazy brush.
            self.lazy_pos = None
            self._shape_raw_end = QPointF(pos)
            self._last_effective_pressure = brush.SHAPE_PRESSURE
            self.current.points = [(QPointF(pos), brush.SHAPE_PRESSURE), (QPointF(pos), brush.SHAPE_PRESSURE)]
            self.history.redo_stack.clear()
            self._refresh_history_buttons()
            return
        # Freehand, brush or eraser: libmypaint gets every input event with
        # its time step, pressure and tilt, and does its own dynamics. A
        # mouse (no pressure sensor) paints at full pressure.
        self.current.brush = self._stroke_spec(use_eraser)
        if use_eraser:
            self._erased = []
            self._erase_objects(QPointF(pos), QPointF(pos))
        self.current.dtimes = [0.0]
        self.current.tilts = [self._tilt]
        self._mp_has_pressure = self._input_has_pressure
        first = self.pressure if self._mp_has_pressure else mypaint_engine.MOUSE_PRESSURE
        self._stroke_pressure = first
        self.current.points.append((QPointF(pos), first))
        self._mp_last_time = time.monotonic()
        self._mp = mypaint_engine.StrokePainter(self.current, self._canvas_dpr())
        self._feed_mypaint([(pos.x(), pos.y(), first, 0.0, *self._tilt)])
        self._note_stroke_pressure(first)
        self._stroke_log_start = max(0, len(self._input_log) - 4)
        self._stroke_foreground = (native_windows.is_foreground(int(self.winId()))
                                   if self.isVisible() and QGuiApplication.platformName() == "windows" else None)
        self.history.redo_stack.clear()
        self._refresh_history_buttons()

    def _begin_critique(self, pos):
        """A press with a critique tool. A marker goes down at once with the
        next number; a spotlight or callout is dragged like a shape."""
        if self.mode == "marker":
            side = self.marker_size / self._view_scale()
            st = Stroke(self.color, self.outlines["marker"] / self._view_scale(), self.opacity, shape="marker")
            st.variant = self.marker_style
            st.text = str(self.marker_next)
            st.extra = {"text": self.marker_text, "look": self.marker_look, "outline": True}
            st.points = [(QPointF(pos.x() - side / 2, pos.y() - side / 2), brush.SHAPE_PRESSURE),
                         (QPointF(pos.x() + side / 2, pos.y() + side / 2), brush.SHAPE_PRESSURE)]
            # The next number belongs to this undo step: undoing the marker
            # gives its number back, redo takes it again. Other steps
            # (strokes, edits) don't touch it.
            before = self.marker_next
            self.marker_next += 1
            self.history.commit(st, state={"marker_next": (before, self.marker_next)})
            self._commit_stroke_to_canvas(st)
            self._refresh_history_buttons()
            self._last_made, self._made_with = st, self.mode
            self._sync_critique_widgets()
            self.update()
            return
        if self.capture is None:
            self._toast("Spotlights and callouts work on a capture (R or Shift+R)")
            return
        # A thin outline (the tool's Outline), not the brush size: a
        # spotlight edge or callout ring is a frame.
        st = Stroke(self.color, self.outlines[self.mode] / self._view_scale(), 1.0, shape=self.mode)
        if self.mode == "spotlight":
            # A region (its shape the tool's) whose treatment is the dimming.
            st.shape = self.spot_shape if self.spot_shape in brush.REGIONS else "ellipse"
            st.extra = {"line": self.line_styles["spotlight"], "outline": True}
            brush.apply_treatments(st.extra, {"dim": True, "outline": self.spot_edge})
        else:
            st.variant = self.callout_shape
            st.extra = {"lines": self.callout_lines, "line": self.line_styles["callout"], "outline": True}
        st.points = [(QPointF(pos), brush.SHAPE_PRESSURE), (QPointF(pos), brush.SHAPE_PRESSURE)]
        self.current = st
        self._live_layer = None
        self._live_layer_origin = None
        self.lazy_pos = None
        self._shape_raw_end = QPointF(pos)
        self.history.redo_stack.clear()
        self._refresh_history_buttons()

    def _add_point(self, pos, pressure):
        if self.pass_through or not self.current:
            return
        if self.current.shape is not None:
            self._move_cursor(QPointF(pos))
            self._shape_raw_end = QPointF(pos)
            self._update_shape_end()
            return
        if self._mp is None:
            return
        # The stabilizer (SMOOTH) moves a lazy point after the pen; every
        # event still goes to libmypaint with its time step, so its own
        # dynamics see a steady stream even while the lazy point rests.
        prev_cursor = self.cursor_pos
        self._move_cursor(QPointF(pos))
        if self.smoothing > 0.02:
            self._advance_lazy(QPointF(pos))
        else:
            self.lazy_pos = QPointF(pos)
        at = QPointF(self.lazy_pos)
        now = time.monotonic()
        dt = max(1e-4, now - self._mp_last_time)
        self._mp_last_time = now
        pr = (pressure if pressure > 0 else 0.0) if self._mp_has_pressure else mypaint_engine.MOUSE_PRESSURE
        self._stroke_pressure = pr
        if self.current.eraser:
            self._erase_objects(self.current.points[-1][0], at)
        self.current.points.append((at, pr))
        self.current.dtimes.append(dt)
        self.current.tilts.append(self._tilt)
        self._feed_mypaint([(at.x(), at.y(), pr, dt, *self._tilt)])
        self._note_stroke_pressure(pr)
        self._mark_dirty(prev_cursor, self.cursor_pos, at)

    def _advance_lazy(self, raw):
        """The stabilizer shared by all engines: a lazy point trails the pen
        on a string whose length grows with SMOOTH, and eases toward it.
        Returns False while the pen is still within the string's slack."""
        radius = (2 + self.smoothing * 44) / self._view_scale()
        dx = raw.x() - self.lazy_pos.x()
        dy = raw.y() - self.lazy_pos.y()
        dist = (dx * dx + dy * dy) ** 0.5
        if dist <= radius:
            return False
        pull = (dist - radius) / dist
        target = QPointF(self.lazy_pos.x() + dx * pull, self.lazy_pos.y() + dy * pull)
        ease = 0.72 - self.smoothing * 0.22
        self.lazy_pos = QPointF(
            self.lazy_pos.x() + (target.x() - self.lazy_pos.x()) * ease,
            self.lazy_pos.y() + (target.y() - self.lazy_pos.y()) * ease,
        )
        return True

    def _update_shape_end(self):
        """Re-place the live shape's end from the raw drag point and the
        current Shift state, and refresh its preview layer."""
        stroke = self.current
        if stroke is None or stroke.shape is None or self._shape_raw_end is None:
            return
        old = self._shape_dirty_rect()
        start = stroke.points[0][0]
        end = self._shape_raw_end
        shift = bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)
        kind = crit_kinds.get(stroke.shape)
        if kind is not None:
            kind.drag(stroke, QPointF(end), shift)
        elif brush.is_lasso(stroke):
            crit_kinds.freehand_add(stroke, QPointF(end), 2.5 / self._view_scale())
        else:
            if shift:
                end = brush.constrain_end(stroke.shape, start, end)
            stroke.points[-1] = (QPointF(end), brush.SHAPE_PRESSURE)
        if kind is not None or stroke.shape == "lasso":
            # Rendered when the next frame paints (_render_live_shape): a pen
            # sends several moves per frame, and an instrument (a freehand
            # shape with hundreds of points) needn't render for each. Only
            # the area it and its labels cover repaints.
            self._live_shape_stale = True
            if brush.dims(stroke):
                self.update()   # a lasso spotlight: the dimming covers the whole image
                return
            new = self._stroke_window_rect(stroke)
            self.update(self._kit_dirty_old.united(new) if self._kit_dirty_old is not None else new)
            self._kit_dirty_old = new
            return
        layer = brush.render_shape_layer(stroke, self._canvas_dpr())
        self._live_layer, self._live_layer_origin = layer if layer else (None, None)
        if brush.dims(stroke):
            self.update()  # the dimming covers the whole image
        else:
            self.update(old.united(self._shape_dirty_rect()))

    def _render_live_shape(self):
        self._live_shape_stale = False
        stroke = self.current
        if stroke is None or stroke.shape is None:
            return
        layer = brush.render_shape_layer(stroke, self._canvas_dpr())
        self._live_layer, self._live_layer_origin = layer if layer else (None, None)

    def _stroke_window_rect(self, st):
        """The window area an annotation covers, its instrument labels
        included, with room for its selection handles. A note on the canvas
        changes the margin legend too: then the whole window."""
        if st.shape == "tag" and self.kit_legend_shown and (st.extra.get("body") or st.extra.get("code")):
            return QRect(self.rect())
        t = self.capture.transform() if self.capture is not None else QTransform()
        r = t.mapRect(QRectF(brush.shape_bounds(st)))
        if st.shape in crit_kinds.KINDS:
            if getattr(self, "_label_cache", None) is None:
                self._label_cache = crit_kinds.LabelCache()
            labels = crit_kinds.labels_rect(crit_kinds.all_labels([st]), t, self._label_cache, self.kit_plates,
                                            self.devicePixelRatioF())
            if not labels.isNull():
                r = r.united(labels)
        pad = self._HANDLE_PX + 6
        if sel_mod.rotatable(st):
            # The rotation handle: a stem and knob beyond the (rotated) top edge.
            pad += self._ROTATE_HANDLE_PX
        return r.toAlignedRect().adjusted(-pad, -pad, pad, pad)

    def _shape_dirty_rect(self):
        """Window rect covering the live shape (arrowheads can reach past
        the dirty margin around its two points)."""
        if self.current is None or self.current.shape is None or not self.current.points:
            return QRect()
        bounds = QRectF(brush.shape_bounds(self.current))
        if self.capture is not None:
            bounds = self.capture.transform().mapRect(bounds)
        return bounds.toAlignedRect().adjusted(-2, -2, 2, 2)

    def _feed_mypaint(self, events):
        changed = self._mp.add(events)
        if changed is None:
            return
        piece = self._mp.read(changed)
        if piece is not None:
            # The surface holds the stroke so far; a piece replaces what the
            # live layer had there.
            self._merge_live(*piece, replace=True)
            self._update_doc_rect(QRectF(brush.logical_rect(piece[1], piece[0])))

    def _update_doc_rect(self, rect):
        """Repaint a stroke-coordinate rect."""
        if self.capture is not None:
            rect = self.capture.transform().mapRect(rect)
        self.update(rect.toAlignedRect().adjusted(-2, -2, 2, 2))

    def _paint_live(self, painter):
        if self._live_layer is not None:
            painter.drawPixmap(self._live_layer_origin, self._live_layer)

    def _merge_live(self, new_pixmap, new_origin, replace=False):
        """Composite a freshly rendered piece onto the live stroke layer,
        growing the layer when the piece falls outside it. With replace the
        piece overwrites that area instead of blending over it."""
        dpr = self._canvas_dpr()
        new_rect = brush.logical_rect(new_origin, new_pixmap)
        if self._live_layer is None:
            self._live_layer, self._live_layer_origin = new_pixmap, new_origin
            return
        mode = (QPainter.CompositionMode.CompositionMode_Source if replace
                else QPainter.CompositionMode.CompositionMode_SourceOver)
        old_rect = brush.logical_rect(self._live_layer_origin, self._live_layer)
        if old_rect.contains(new_rect):
            painter = QPainter(self._live_layer)
            try:
                painter.setCompositionMode(mode)
                painter.drawPixmap(new_origin - self._live_layer_origin, new_pixmap)
            finally:
                painter.end()
        else:
            # Grow with headroom, so a stroke heading off the layer doesn't
            # reallocate and copy the whole layer on every event. On the
            # 4 px grid that keeps copies on whole device pixels.
            union = old_rect.united(new_rect)
            pad = 192
            union = QRect(union.left() - pad, union.top() - pad, union.width() + 2 * pad, union.height() + 2 * pad)
            union = QRect(union.left() // 4 * 4, union.top() // 4 * 4,
                          (union.width() + 7) // 4 * 4, (union.height() + 7) // 4 * 4)
            merged = brush.new_layer(union.size(), dpr)
            painter = QPainter(merged)
            try:
                painter.drawPixmap(old_rect.topLeft() - union.topLeft(), self._live_layer)
                painter.setCompositionMode(mode)
                painter.drawPixmap(new_rect.topLeft() - union.topLeft(), new_pixmap)
            finally:
                painter.end()
            self._live_layer, self._live_layer_origin = merged, union.topLeft()

    def _end_stroke(self):
        if self.current:
            finished = self.current
            if self._mp is not None:
                self._log_stroke(finished)
                # The live surface is the final stroke: cache it rather than
                # replaying every event on pen-up.
                layer = self._mp.layer()
                if layer is not None:
                    brushes.layer_cache.put(finished, self._canvas_dpr(), layer)
                else:
                    finished.points = []  # libmypaint painted nothing
                self._mp.close()
                self._mp = None
            shape_rect = self._shape_dirty_rect()
            raw_end = self._shape_raw_end
            self._shape_raw_end = None
            clicked = (finished.shape is not None and raw_end is not None and finished.points
                       and QLineF(finished.points[0][0], raw_end).length() * self._view_scale() < 4)
            if clicked:
                # A click on an annotation of the tool's own kind selects it.
                hit = self._own_hit(finished.points[0][0])
                if hit is not None:
                    finished.points = []
                    self._pick(hit)
                    self._kit_last_press = (time.monotonic(), hit)   # an instrument's double-click
                elif self.selection is not None:
                    self._set_selection(None)   # a click on nothing lets it go
            if finished.shape == "callout" and finished.points:
                self._finish_callout(finished)
            elif (finished.shape is not None and finished.points
                  and brush.shape_is_degenerate(finished, 2.0 / self._view_scale())):
                # A click without a drag: nothing to commit.
                finished.points = []
            self.current = None
            self.lazy_pos = None
            self._live_layer = None
            self._live_layer_origin = None
            erased, self._erased = self._erased, []
            if finished.eraser and erased:
                # One undo step: the touched annotations out, the eraser
                # (what it erased of the drawings) in.
                self._hidden_ids.clear()
                self.history.change(erased, [finished] if finished.points else [])
                if self.selection is not None and not self.history.contains(self.selection):
                    self.selection = None
                self._rebuild_canvas()
                self._refresh_history_buttons()
                self._sync_text_bar()
                self.update()
                return
            replaced = ([st for st in self.history if brush.dims(st)]
                        if finished.points and brush.dims(finished) and not self.spot_multi else [])
            if replaced:
                self.history.change(replaced, [finished])
                self._rebuild_canvas()
                self._refresh_history_buttons()
                self._last_made, self._made_with = finished, self.mode
                self._sync_critique_widgets()
                self.update()
            elif finished.points:
                self.history.commit(finished)
                self._commit_stroke_to_canvas(finished)
                self._refresh_history_buttons()
                if finished.shape in CRITIQUE or finished.shape in SHAPES:
                    if self.selection is not None:
                        self._set_selection(None)   # the one picked before: a new one is made
                    self._last_made, self._made_with = finished, self.mode
                    self._sync_critique_widgets()
                    self._sync_line_style()
                    self._sync_size_slider()
                if finished.shape in crit_kinds.KINDS:
                    # Selected at once, so its handles can be adjusted
                    # without changing tools.
                    self._last_made, self._made_with = finished, self.mode
                    self._set_selection(finished)
                    self.update()
                self._mark_dirty(*(p for p, _ in finished.points))
                if finished.shape is not None:
                    # The finished shape's own bounds, not just the live
                    # preview's: a callout gains its magnified view and
                    # connecting lines only now, outside what was drawn.
                    self.update(shape_rect.united(self._stroke_view_rect(finished)))
            else:
                self.update()

    def _erase_objects(self, a, b):
        """Structured annotations the eraser touches between a and b (stroke
        coordinates) leave the canvas now and the history when the gesture
        ends (_end_stroke). Freehand strokes are erased partly, as drawn."""
        radius = max(0.5 / self._view_scale(), self.current.size / 2)
        candidates = [st for st in self.history if sel_mod.is_annotation(st) and not st.eraser
                      and id(st) not in self._hidden_ids]
        if not candidates:
            return
        dist = math.hypot(b.x() - a.x(), b.y() - a.y())
        steps = max(1, int(math.ceil(dist / max(radius * 0.5, 0.5 / self._view_scale()))))
        reach = QRectF(a, b).normalized().adjusted(-radius, -radius, radius, radius)
        touched = []
        for st in candidates:
            if not sel_mod.bounds(st).adjusted(-radius, -radius, radius, radius).intersects(reach):
                continue
            for i in range(steps + 1):
                t = i / steps
                if sel_mod.erase_hit(st, QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t), radius):
                    touched.append(st)
                    break
        if touched:
            self._hidden_ids.update(id(st) for st in touched)
            order = {id(st): i for i, st in enumerate(self.history)}
            self._erased = sorted(self._erased + touched, key=lambda st: order[id(st)])
            self._rebuild_canvas()
            self.update()

    def _drop_erasing(self):
        """An eraser gesture that ends without committing: what it touched
        comes back."""
        if self._erased or self._hidden_ids:
            self._erased = []
            self._hidden_ids.clear()
            self._rebuild_canvas()

    def _stroke_view_rect(self, stroke):
        """Window rect covering a shape annotation as drawn (rotation,
        margins of its layer, a callout's view and lines)."""
        bounds = QRectF(brush.shape_bounds(stroke))
        if self.capture is not None:
            bounds = self.capture.transform().mapRect(bounds)
        return bounds.toAlignedRect().adjusted(-2, -2, 2, 2)

    def _point_over_ui(self, pos):
        # Don't let input create hidden zero-length strokes while the user
        # is working the toolbar, toast, or hover tip. hover_tip is itself
        # WA_TransparentForMouseEvents, so without this a click on a visible
        # tip would start a stroke on the canvas underneath it.
        if self.panel.isVisible() and self.panel.geometry().contains(pos.toPoint()):
            return True
        strip = getattr(self, "canvas_strip", None)
        if strip is not None and not strip.isHidden() and strip.geometry().contains(pos.toPoint()):
            return True
        if self.toast_label.isVisible() and self.toast_label.geometry().contains(pos.toPoint()):
            return True
        if self.hover_tip.isVisible() and self.hover_tip.geometry().contains(pos.toPoint()):
            return True
        return False

    # -- input events -----------------------------------------------------

    def _overlay_pos(self, event):
        # position() is relative to whichever widget originally received the
        # event; if a child toolbar/control receives it, coordinates look
        # "stuck" near the toolbar. globalPosition() is desktop-relative, so
        # translate that into this overlay's local coordinate system.
        gp = event.globalPosition()
        geo = self.geometry()
        return QPointF(gp.x() - geo.x(), gp.y() - geo.y())

    def tabletEvent(self, event):
        if self._input_mode == "mouse":
            # Mouse-only fallback for misbehaving tablet drivers. Ignoring
            # the tablet event makes Qt deliver it again as an ordinary
            # synthesized mouse event, which the mouse handlers draw with
            # (no pressure, but speed still varies the width).
            event.ignore()
            return
        try:
            self._handle_tablet_event(event)
        except Exception:
            logger.exception("Error handling tablet event")
            event.accept()

    def _device_key(self, event):
        try:
            dev = event.pointingDevice()
            return f"{dev.name()}#{dev.uniqueId().numericId()}" if dev is not None else "unknown"
        except Exception:
            return "unknown"

    def _tablet_pressure(self, event):
        """Pen pressure in 0..1, or the mouse default for devices without a
        working pressure sensor."""
        raw = float(event.pressure())
        key = self._device_key(event)
        if key in self._no_pressure_devices:
            if raw > 0.0 and (self._tablet_contact or event.type() == QEvent.Type.TabletPress):
                self._no_pressure_devices.discard(key)
                logger.info("Pen %s reports pressure again; using it", key)
            else:
                return C.DEFAULT_PRESSURE
        dev = event.pointingDevice()
        self._input_has_pressure = False
        if dev is not None and not (dev.capabilities() & QInputDevice.Capability.Pressure):
            self._mark_no_pressure(key, "driver reports no pressure capability")
            return C.DEFAULT_PRESSURE
        # A pen with a dead pressure sensor reports 0 for a whole stroke;
        # only then fall back to fixed pressure. Zeros while the tip lands
        # (common with Windows Ink) don't count, as long as the stroke
        # reports pressure at some point.
        etype = event.type()
        if etype == QEvent.Type.TabletPress:
            self._zero_pressure_run = 0
            self._stroke_events = 0
        if self._tablet_contact or etype == QEvent.Type.TabletPress:
            self._stroke_events = getattr(self, "_stroke_events", 0) + 1
            if raw <= 0.0:
                self._zero_pressure_run += 1
        if etype == QEvent.Type.TabletRelease:
            if self._zero_pressure_run >= _ZERO_PRESSURE_EVENTS and                     self._zero_pressure_run >= getattr(self, "_stroke_events", 0):
                self._mark_no_pressure(key, "pressure stayed at 0 for a whole stroke")
            self._zero_pressure_run = 0
        self._input_has_pressure = True
        return max(0.01, self._curved(raw))

    def _mark_no_pressure(self, key, why):
        if key not in self._no_pressure_devices:
            self._no_pressure_devices.add(key)
            logger.warning("Pen %s: %s; drawing with default pressure. If this tablet normally has "
                           "pressure, enable Windows Ink for this app in the tablet driver settings.", key, why)

    def _handle_tablet_event(self, event):
        event_type = event.type()
        raw_pressure = float(event.pressure())
        if event.type() == QEvent.Type.TabletPress:
            close_panels()
        pressure = self._tablet_pressure(event)
        self._tilt = mypaint_engine.tilt(event.xTilt(), event.yTilt())
        self._diag_event("tablet", event, raw_pressure, pressure)
        pos = self._overlay_pos(event)
        is_eraser_tip = event.pointerType() == QPointingDevice.PointerType.Eraser

        self._last_tablet_time = time.monotonic()

        if self.pass_through:
            event.ignore()
            return

        # Tablet input on our own controls belongs to the controls, not the
        # drawing engine.
        if self._point_over_ui(pos):
            if event_type == QEvent.Type.TabletRelease:
                self._tablet_contact = False
                if self.current is not None:
                    self._drop_erasing()
                    self.current = None
                    self.lazy_pos = None
                    self.update()
                if self._panning is not None:
                    # A pen pan that ended over the toolbar: end it here, or
                    # pen hover would keep moving the capture.
                    self._pan_input("release", pos)
            event.ignore()
            return

        if self._selecting:
            kind = {QEvent.Type.TabletPress: "press", QEvent.Type.TabletMove: "move",
                    QEvent.Type.TabletRelease: "release"}.get(event_type)
            if kind == "press":
                self._tablet_contact = True
            elif kind == "release":
                self._tablet_contact = False
            if kind is not None and (kind != "move" or self._tablet_contact):
                self._selection_input(kind, pos)
            event.accept()
            return

        if self._wants_pan() and self.current is None:
            kind = {QEvent.Type.TabletPress: "press", QEvent.Type.TabletMove: "move",
                    QEvent.Type.TabletRelease: "release"}.get(event_type)
            if kind == "press":
                self._tablet_contact = True
            elif kind == "release":
                self._tablet_contact = False
            if kind is not None and (kind == "press" or self._panning is not None):
                self._pan_input(kind, pos)
            event.accept()
            return

        if self._adjust is not None or (event_type == QEvent.Type.TabletPress
                                        and event.button() == Qt.MouseButton.RightButton
                                        and event.modifiers() & Qt.KeyboardModifier.AltModifier):
            kind = {QEvent.Type.TabletPress: "press", QEvent.Type.TabletMove: "move",
                    QEvent.Type.TabletRelease: "release"}.get(event_type)
            if kind is not None:
                self._adjust_input(kind, pos)
            event.accept()
            return

        if self._margin_drag is not None or (event_type == QEvent.Type.TabletPress
                                             and self._margin_input("press", pos)):
            if event_type == QEvent.Type.TabletPress:
                self._tablet_contact = True
            elif event_type == QEvent.Type.TabletMove and self._tablet_contact:
                self._margin_input("move", pos)
            elif event_type == QEvent.Type.TabletRelease:
                self._tablet_contact = False
                self._margin_input("release", pos)
            event.accept()
            return
        if event_type == QEvent.Type.TabletMove and not self._tablet_contact:
            self._margin_input("hover", pos)

        pos = self._to_doc(pos)
        if event_type == QEvent.Type.TabletPress:
            if is_eraser_tip:
                self._commit_text()
            elif self._annotation_press(pos, event.modifiers()):
                self._tablet_contact = True
                event.accept()
                return
            self._tablet_contact = True
            self._begin_stroke(pos, pressure, eraser=is_eraser_tip)
        elif event_type == QEvent.Type.TabletMove:
            if self._tablet_contact and self.current is not None:
                self._add_point(pos, pressure)
            elif self._tablet_contact and (self._drag is not None or self._text_dragging or self._marquee is not None):
                self._annotation_move(pos)
            elif not self._tablet_contact and self.current is None:
                self._move_cursor(pos)
        elif event_type == QEvent.Type.TabletRelease:
            self._tablet_contact = False
            self._annotation_release()
            self._end_stroke()

        event.accept()

    def _is_tablet_synthesized(self):
        # Some Wacom/Windows configurations emit a compatibility mouse event
        # immediately after the real tablet event. Ignore it so one pen
        # stroke can't become two history entries.
        return self._tablet_contact or (time.monotonic() - self._last_tablet_time) < C.TABLET_MOUSE_GUARD_S

    def mousePressEvent(self, event):
        self._diag_event("mouse", event)
        close_panels()
        try:
            if self._is_tablet_synthesized():
                event.accept()
                return
            pos = self._overlay_pos(event)
            if self.pass_through:
                event.ignore()
                return
            if (event.button() == Qt.MouseButton.RightButton and event.modifiers() & Qt.KeyboardModifier.AltModifier
                    and not self._point_over_ui(pos)):
                self._adjust_input("press", pos)
                event.accept()
                return
            if event.button() == Qt.MouseButton.MiddleButton and self.capture is not None:
                self._mid_pan = True
                self._pan_input("press", pos)
                event.accept()
                return
            if event.button() == Qt.MouseButton.LeftButton and not self._point_over_ui(pos):
                if self._selecting:
                    self._selection_input("press", pos)
                    event.accept()
                    return
                if self._wants_pan():
                    self._pan_input("press", pos)
                    event.accept()
                    return
                if self._margin_input("press", pos):
                    event.accept()
                    return
                if self._annotation_press(self._to_doc(pos), event.modifiers()):
                    event.accept()
                    return
                self._input_has_pressure = False
                self._tilt = (0.0, 0.0)
                self._begin_stroke(self._to_doc(pos), 0.65)
                event.accept()
        except Exception:
            logger.exception("Error handling mouse press")
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons():
            self._diag_event("mouse", event)
        try:
            if self._is_tablet_synthesized():
                event.accept()
                return
            if self.pass_through:
                event.ignore()
                return
            pos = self._overlay_pos(event)
            if self._adjust is not None:
                self._adjust_input("move", pos)
            elif self._selecting:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    self._selection_input("move", pos)
            elif self._panning is not None:
                self._pan_input("move", pos)
            elif self._margin_drag is not None:
                self._margin_input("move", pos)
            elif self._drag is not None or self._text_dragging or self._marquee is not None:
                self._annotation_move(self._to_doc(pos))
            elif event.buttons() & Qt.MouseButton.LeftButton and not self._point_over_ui(pos):
                self._add_point(self._to_doc(pos), 0.65)
            else:
                self._margin_input("hover", pos)
                self._move_cursor(self._to_doc(pos))
        except Exception:
            logger.exception("Error handling mouse move")
            event.accept()

    def mouseReleaseEvent(self, event):
        try:
            if self._is_tablet_synthesized():
                event.accept()
                return
            if self.pass_through:
                event.ignore()
                return
            if self._adjust is not None and event.button() == Qt.MouseButton.RightButton:
                self._adjust_input("release", self._overlay_pos(event))
                event.accept()
                return
            if self._mid_pan and event.button() == Qt.MouseButton.MiddleButton:
                self._mid_pan = False
                self._pan_input("release", self._overlay_pos(event))
                event.accept()
                return
            if event.button() == Qt.MouseButton.LeftButton:
                if self._selecting:
                    self._selection_input("release", self._overlay_pos(event))
                elif self._panning is not None:
                    self._pan_input("release", self._overlay_pos(event))
                elif self._margin_drag is not None:
                    self._margin_input("release", self._overlay_pos(event))
                else:
                    self._annotation_release()
                    self._end_stroke()
                event.accept()
        except Exception:
            logger.exception("Error handling mouse release")
            event.accept()

    # -- painting -----------------------------------------------------------

    def _dirty_margin(self):
        # Generously covers stroke width, the brush-size cursor ring, and
        # the smoothing guide line so a dirty rect never clips live drawing.
        return max(self.brush_size, self.eraser_size) * 1.6 + 12

    def _mark_dirty(self, *points):
        # Points are in stroke coordinates; repaint where they show.
        pts = [self._to_view(p) for p in points if p is not None]
        if not pts:
            return
        margin = self._dirty_margin()
        xs = [p.x() for p in pts]
        ys = [p.y() for p in pts]
        rect = QRect(
            int(min(xs) - margin),
            int(min(ys) - margin),
            int(max(xs) - min(xs) + margin * 2),
            int(max(ys) - min(ys) + margin * 2),
        )
        self.update(rect)

    def _shape_layer(self, stroke, committed):
        """An annotation's rendered layer. A committed one comes from the
        shared layer cache (brushes.layer_cache, byte-bounded, weakly held):
        edits replace an annotation rather than change it, so its layer
        stays right, and a canvas rebuild (undo, the end of a drag) reuses
        it instead of re-rendering everything. Callouts magnify the capture
        as shown, so they are drawn fresh."""
        dpr = self._canvas_dpr()
        if not committed or stroke.shape == "callout":
            return brush.render_shape_layer(stroke, dpr)
        layer = brushes.layer_cache.get(stroke, dpr)
        if layer is None:
            layer = brush.render_shape_layer(stroke, dpr)
            if layer is not None:
                brushes.layer_cache.put(stroke, dpr, layer)
        return layer

    def _draw_stroke(self, painter, stroke, committed=False):
        """committed: `stroke` is in the history (its layer can be cached)."""
        if stroke.shape is not None:
            layer = self._shape_layer(stroke, committed)
            if layer is not None:
                pixmap, origin = layer
                painter.save()
                painter.setOpacity(max(0.01, min(1.0, brush.composite_opacity(stroke))))
                painter.drawPixmap(origin, pixmap)
                painter.restore()
            return
        # Either engine flattens the stroke on its own layer (cached for dab
        # strokes), blended once at stroke.opacity so it never doubles up
        # where it overlaps itself. An eraser's layer is its coverage mask,
        # removed from what is below with DestinationOut.
        layer = brushes.freehand_layer(stroke, self._canvas_dpr())
        if layer is None:
            return
        pixmap, origin = layer
        if stroke.eraser:
            painter.save()
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
            painter.setOpacity(max(0.01, min(1.0, stroke.opacity)))
            painter.drawPixmap(origin, pixmap)
            painter.restore()
            return
        painter.save()
        painter.setOpacity(max(0.01, min(1.0, stroke.opacity)))
        painter.drawPixmap(origin, pixmap)
        painter.restore()

    def _paint_backdrop(self, painter):
        # Its own layer, painted under the canvas each paintEvent rather
        # than baked into the canvas pixmap, so the eraser reveals it the
        # way erasing a layer works in any editor, and toggling it is a
        # fill instead of a full canvas rebuild.
        #
        # Every pixel needs nonzero alpha regardless: Windows
        # layered-window hit testing can ignore fully transparent pixels
        # and let clicks fall through the window. With no backdrop this
        # paints a 1/255 alpha fill for that. Suppressed during
        # pass-through.
        #
        # With a drawing region, the backdrop covers only the region and the
        # margin band gets its own color and opacity; both stay layers under
        # the canvas, so the eraser works the same on them.
        floor = QColor(0, 0, 0, 1)
        fill = self._backdrop_fill()
        painter.save()
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        if self.region is None:
            painter.fillRect(self.rect(), fill or floor)
        else:
            painter.fillRect(self.rect(), floor)
            if fill is not None:
                painter.fillRect(self.region, fill)
            if self.margin_enabled and not self.pass_through:
                # One shape (outer minus region), not four bands: separate
                # rects each round their own edges at fractional scales and
                # left empty pixel seams where they met at the corners.
                band = region_mod.margin_color(self.margin_color, self.margin_opacity)
                path = QPainterPath()
                path.setFillRule(Qt.FillRule.OddEvenFill)
                path.addRect(QRectF(self.drawable_rect()))
                path.addRect(QRectF(self.region))
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
                painter.fillPath(path, band)
        painter.restore()

    def _backdrop_fill(self, ignore_pass_through=False):
        if self.backdrop is None or (self.pass_through and not ignore_pass_through):
            return None
        if self.backdrop == "white":
            return QColor(255, 255, 255, int(self.backdrop_opacity * 255))
        if self.backdrop == "color":
            c = QColor(self.backdrop_color)
            c.setAlpha(int(self.backdrop_opacity * 255))
            return c
        return QColor(0, 0, 0, int(self.backdrop_opacity * 255))

    def _paint_capture_layers(self, painter):
        """Everything under the strokes during a capture, each its own
        layer: dimmed surround, margin, image, backdrop wash.

        The margin and image are painted into whole device-pixel rects from
        one edge-rounding rule (capture.view_device_rects), with
        antialiasing off. They share their edges exactly, so no pixel along
        an edge or corner is part-image, part-margin or empty, at any fit
        scale or monitor scale."""
        cap = self.capture
        wdpr = self._window_dpr()
        outer_dev, image_dev = cap.view_device_rects(self._margin_px(), wdpr)
        painter.save()
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        if self.pass_through:
            # Clicks go to the apps underneath, so show them: no surround,
            # image or margin, only the strokes (as with a drawing region).
            painter.fillRect(self.rect(), QColor(0, 0, 0, 1))
            painter.restore()
            return
        painter.fillRect(self.rect(), capture_mod.SURROUND)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.scale(1.0 / wdpr, 1.0 / wdpr)  # device pixels from here
        resampled = image_dev.size() != cap.image.size()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, resampled)
        if self.margin_enabled:
            painter.fillRect(QRectF(outer_dev), region_mod.margin_color(self.margin_color, self.margin_opacity))
        shown = self._view_image()
        if hasattr(shown, "toImage"):
            painter.drawPixmap(QRectF(image_dev), shown, QRectF(shown.rect()))
        else:
            painter.drawImage(QRectF(image_dev), shown, QRectF(shown.rect()))
        fill = self._backdrop_fill()
        if fill is not None:
            painter.fillRect(QRectF(image_dev), fill)
        painter.restore()

    def _window_dpr(self):
        return max(1.0, float(self.devicePixelRatioF()))

    def _capture_clip(self):
        """Window-coordinate clip for strokes: the margin's device rect."""
        outer_dev, _ = self.capture.view_device_rects(self._margin_px(), self._window_dpr())
        d = self._window_dpr()
        return QRectF(outer_dev.x() / d, outer_dev.y() / d, outer_dev.width() / d, outer_dev.height() / d)

    def _commit_stroke_to_canvas(self, stroke):
        painter = QPainter(self._canvas)
        try:
            painter.translate(-self._canvas_origin)
            self._draw_stroke(painter, stroke, committed=True)
        finally:
            painter.end()

    def _rebuild_canvas(self):
        # The persistent canvas keeps repainting cheap: committed strokes
        # are baked in once instead of the whole history being replayed
        # every paintEvent. Undo/redo/clear/resize replace the stroke set
        # and rebuild; a new stroke just paints on top.
        #
        # Holds strokes only, at the monitor's pixel density (see
        # _target_dpr), transparent so the eraser's CompositionMode_Clear
        # works.
        #
        # During a capture it covers the image plus margin in document
        # coordinates, at the image's pixel density (the export resolution).
        dpr = self._target_dpr()
        if getattr(self, "capture", None) is not None:
            outer = self._doc_outer()
            size = capture_mod.canvas_size(outer)
            self._canvas_origin = outer.topLeft()
        else:
            size = self.size()
            self._canvas_origin = QPointF(0, 0)
        canvas = brush.new_layer(size, dpr)
        if canvas.isNull() and dpr > 1.0:
            logger.warning("Couldn't allocate a %gx canvas for %s; falling back to 1x", dpr, size)
            canvas = brush.new_layer(size, 1.0)
        if canvas.isNull():
            logger.error("Couldn't allocate the drawing canvas (%s). Try --screens primary.", size)
        self._canvas = canvas
        self._paint_history(canvas)

    def _build_canvas(self):
        """A separate stroke layer like the canvas (an export with another
        callout source)."""
        canvas = brush.new_layer(self._canvas.size() / max(1.0, self._canvas.devicePixelRatio()),
                                 self._canvas.devicePixelRatio())
        self._paint_history(canvas)
        return canvas

    def _paint_history(self, canvas):
        painter = QPainter(canvas)
        try:
            painter.translate(-self._canvas_origin)
            hidden = getattr(self, "_hidden_stroke", None)
            absorbers = {}
            for stroke in self.history:
                for eraser, _t in stroke.erasures:
                    absorbers.setdefault(id(eraser), []).append(stroke)
            drawn = set()
            for stroke in self.history:
                if stroke is hidden or id(stroke) in self._hidden_ids:
                    continue
                self._draw_stroke(painter, stroke, committed=True)
                drawn.add(id(stroke))
                if stroke.eraser and id(stroke) in absorbers:
                    below = [a for a in absorbers[id(stroke)] if id(a) in drawn]
                    if below:
                        self._restore_under_eraser(painter, stroke, below)
        finally:
            painter.end()

    def _restore_under_eraser(self, painter, eraser, annotations):
        """Inside `eraser`, put back the annotations below it that carry it
        in their own erasures (selection.absorb). They draw their erased
        parts where they are now, so this eraser must not also clear them
        where it was drawn. Exact under antialiasing: Clear left
        dst * (1 - coverage), and this adds annotation * coverage."""
        dpr = self._canvas_dpr()
        found = brushes.freehand_layer(eraser, dpr)
        if found is None:
            return
        mask, origin = found
        bounds = brush.logical_rect(origin, mask)
        layer = brush.new_layer(bounds.size(), dpr)
        p = QPainter(layer)
        try:
            p.translate(-QPointF(bounds.topLeft()))
            for stroke in annotations:
                self._draw_stroke(p, stroke, committed=True)
            p.resetTransform()
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            p.setOpacity(max(0.01, min(1.0, eraser.opacity)))
            p.drawPixmap(0, 0, mask)
        finally:
            p.end()
        painter.save()
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        painter.drawPixmap(bounds.topLeft(), layer)
        painter.restore()

    def _target_dpr(self):
        """Pixel density for the canvas: the monitor's scale factor, unless
        that would make the canvas unreasonably large."""
        if getattr(self, "capture", None) is not None:
            dpr = max(1.0, self.capture.dpr)
            size = capture_mod.canvas_size(self._doc_outer())
        else:
            dpr = max(1.0, float(self.devicePixelRatioF()))
            size = self.size()
        if size.width() * size.height() * dpr * dpr > _MAX_CANVAS_DEVICE_PIXELS:
            return 1.0
        return dpr

    def _canvas_dpr(self):
        return self._canvas.devicePixelRatio() if self._canvas is not None else self._target_dpr()

    def paintEvent(self, event):
        if self._live_shape_stale:
            self._render_live_shape()
        if self._canvas is not None and abs(self._canvas.devicePixelRatio() - self._target_dpr()) > 1e-3:
            # Moved to a monitor with a different scale.
            self._rebuild_canvas()
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            if self._grabbing:
                # Nothing of ours in the screen grab for a new capture; the
                # 1/255 floor keeps the window hit-testable.
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
                painter.fillRect(self.rect(), QColor(0, 0, 0, 1))
                return
            clipped = self.capture is not None or self.region is not None
            if self.capture is not None:
                self._paint_capture_layers(painter)
                painter.save()
                # Clip in window space to the margin's own device rect, then
                # switch to document coordinates for the strokes.
                painter.setClipRect(self._capture_clip())
                painter.setTransform(self.capture.transform(), combine=True)
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.capture.scale != 1.0)
                if not self._peek and not self.pass_through:
                    self._paint_spotlights(painter)
            else:
                self._paint_backdrop(painter)
                if self.region is not None:
                    painter.save()
                    painter.setClipRect(self.drawable_rect())

            live_eraser = (
                self.current is not None and self.current.eraser
                and self._live_layer is not None
            )
            if self._peek:
                pass  # H held: the artwork alone, for a before/after look
            elif live_eraser:
                # The live eraser preview should reveal the backdrop through
                # the drawing layer only. A plain DestinationOut against
                # this shared painter would punch through the backdrop too,
                # since by then both are pixels on the same surface.
                # Composite canvas plus live mask in an isolated buffer
                # scoped to the dirty rect, then draw that over the
                # backdrop. Stroke coordinates throughout (the painter
                # carries any capture transform).
                dirty = event.rect()
                if self.capture is not None:
                    inverse, _ok = self.capture.transform().inverted()
                    dirty = inverse.mapRect(QRectF(dirty)).toAlignedRect().adjusted(-1, -1, 1, 1)
                temp = brush.new_layer(dirty.size(), self._canvas_dpr())
                tp = QPainter(temp)
                try:
                    tp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                    tp.translate(-dirty.topLeft())
                    tp.drawPixmap(self._canvas_origin, self._canvas)
                    tp.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
                    tp.setOpacity(max(0.01, min(1.0, self.current.opacity)))
                    self._paint_live(tp)
                finally:
                    tp.end()
                painter.drawPixmap(dirty.topLeft(), temp)
            else:
                painter.drawPixmap(self._canvas_origin, self._canvas)
                if self.current and self._live_layer is not None:
                    # Brush preview: SourceOver only adds color on top, so
                    # it can't reach through to the backdrop the way the
                    # eraser does. No buffer needed.
                    painter.save()
                    live = brush.composite_opacity(self.current) if self.current.shape else self.current.opacity
                    painter.setOpacity(max(0.01, min(1.0, live)))
                    self._paint_live(painter)
                    painter.restore()

            if self._floating is not None and not self._peek:
                self._paint_floating(painter, self._floating)
            if self._floating_group:
                self._paint_floating_group(painter)
            if self._text_edit is not None and not self._capturing and not self._peek:
                self._paint_live_text(painter)
            if self.capture is not None and not self._capturing and not self.pass_through:
                # Composition guides on the image, in its own coordinates.
                guides_mod.paint(painter, self.capture.image_rect(), self.guides, self.guides.thickness)

            if clipped:
                painter.restore()
            if not self._peek:
                # The notes legend in the margin, then instrument labels:
                # upright and readable in any view, so separate passes in
                # window coordinates (crit_kinds). Neither is in the canvas.
                self._paint_margin_legend(painter)
                self._paint_kit_labels(painter, QRectF(event.rect()))
            if (self.selection is not None and self._text_edit is None and not self._capturing
                    and not self.pass_through and not self._peek and not self._floating_group):
                self._paint_selection(painter)
            if ((self.group or self._floating_group) and not self._capturing and not self.pass_through
                    and not self._peek):
                self._paint_group(painter)
            if self._marquee is not None and not self._capturing:
                self._paint_marquee(painter)
            if self._margin_handles_shown():
                self._paint_margin_handles(painter)
            if self._adjust is not None and not self._capturing:
                self._paint_adjust_hud(painter)
            if self.show_input_diag and not self._capturing:
                self._paint_input_diag(painter)
            if self.region is not None and not self._capturing and not self.pass_through:
                self._paint_region_frame(painter, self.region)
            if self._selecting and self._selection_anchor is not None and not self._capturing:
                rect = region_mod.selection_rect(self._selection_anchor, self._selection_point, self.rect())
                self._paint_region_frame(painter, rect, selecting=True)

            # Not while capturing: a real mouse move during the capture delay
            # sets cursor_pos again and would put the ring in the screenshot.
            self._cursor_drawn = None
            if (not self.pass_through and self.cursor_pos and not self._selecting and not self._capturing
                    and not self._wants_pan() and self.mode not in ("text", "select") + CRITIQUE + crit_kinds.ORDER
                    and self.brush_cursor != "hidden"):
                self._cursor_drawn = self._cursor_rect()
                painter.save()
                # Ring and guide in window coordinates, at on-screen size.
                cursor_view = self._to_view(self.cursor_pos)
                lazy_view = self._to_view(self.lazy_pos) if self.lazy_pos else None
                d = self._ring_diameter()
                if (time.monotonic() < self._size_preview_until and self.current is None
                        and self.mode in ("brush", "eraser")):
                    self._paint_size_preview(painter, cursor_view, d)
                if self.mode == "eraser":
                    ring_color = QColor(*theme.rgba_tuple(theme.P.surface, 230))
                else:
                    ring_color = QColor(self.color)
                    ring_color.setAlpha(220)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                if self.brush_cursor != "crosshair":
                    # A soft halo keeps the ring visible on any artwork,
                    # whatever the brush color.
                    painter.setPen(QPen(QColor(*theme.rgba_tuple(theme.P.shadow, 90)), 3))
                    painter.drawEllipse(cursor_view, d / 2, d / 2)
                painter.setPen(QPen(ring_color, 1.4))
                if self.brush_cursor == "crosshair":
                    arm = self._CROSSHAIR / 2
                    painter.setPen(QPen(QColor(0, 0, 0, 150), 3))
                    painter.drawLine(QPointF(cursor_view.x() - arm, cursor_view.y()),
                                     QPointF(cursor_view.x() + arm, cursor_view.y()))
                    painter.drawLine(QPointF(cursor_view.x(), cursor_view.y() - arm),
                                     QPointF(cursor_view.x(), cursor_view.y() + arm))
                    painter.setPen(QPen(QColor(255, 255, 255, 230), 1.2))
                    painter.drawLine(QPointF(cursor_view.x() - arm, cursor_view.y()),
                                     QPointF(cursor_view.x() + arm, cursor_view.y()))
                    painter.drawLine(QPointF(cursor_view.x(), cursor_view.y() - arm),
                                     QPointF(cursor_view.x(), cursor_view.y() + arm))
                else:
                    painter.drawEllipse(cursor_view, d / 2, d / 2)
                if lazy_view is not None and self.smoothing > 0.02:
                    painter.setPen(QPen(QColor(255, 255, 255, 95), 1))
                    painter.drawLine(lazy_view, cursor_view)
                painter.restore()
        finally:
            painter.end()

    _CROSSHAIR = 16

    def _cursor_rect(self):
        """Window rect the brush cursor covers now: the ring (or crosshair),
        the size preview, and the stabilizer guide to the lazy point."""
        if self.cursor_pos is None:
            return None
        c = self._to_view(self.cursor_pos)
        r = max(self._ring_diameter(), self._CROSSHAIR) / 2 + 4
        rect = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
        if self.lazy_pos is not None and self.smoothing > 0.02:
            lz = self._to_view(self.lazy_pos)
            rect = rect.united(QRectF(lz.x() - 2, lz.y() - 2, 4, 4))
        return rect.toAlignedRect()

    def _move_cursor(self, doc_pos):
        """Move the brush cursor: repaint where it was last drawn and where
        it goes, so only one is ever visible."""
        old = self._cursor_drawn
        self.cursor_pos = doc_pos
        if old is not None:
            self.update(old.adjusted(-2, -2, 2, 2))
        new = self._cursor_rect()
        if new is not None:
            self.update(new.adjusted(-2, -2, 2, 2))

    def _set_brush_cursor(self, style):
        if style in C.BRUSH_CURSORS:
            self.brush_cursor = style
            self._sync_brush_popup()
            self._save_settings()
            self.update()

    def _ring_diameter(self):
        """On-screen diameter of the brush ring: the size under the pen
        while drawing (with pressure-driven size), full size hovering."""
        size = self._active_size()
        stroke = self.current
        if stroke is not None and mypaint_engine.is_spec(stroke.brush):
            return brushes.diameter(stroke.brush, size, self._stroke_pressure)
        if self.mode in SHAPES:
            return brush.width_for(size, self._last_effective_pressure)
        return size

    def _paint_size_preview(self, painter, center, d):
        """The brush as it will paint at full pressure: a real libmypaint
        dab, at its size."""
        painter.save()
        spec = self._stroke_spec(self.mode == "eraser")
        color = QColor(255, 255, 255) if self.mode == "eraser" else self.color
        pm = brush_preview.dab(spec, color, d, self._window_dpr())
        if pm is not None:
            painter.setOpacity(0.6 if self.mode == "eraser" else self.opacity)
            r = pm.deviceIndependentSize()
            painter.drawPixmap(QPointF(center.x() - r.width() / 2, center.y() - r.height() / 2), pm)
        painter.restore()

    # -- input diagnostic -------------------------------------------------------------

    def toggle_input_diag(self):
        self.show_input_diag = not self.show_input_diag
        if hasattr(self, "diag_btn"):
            self.diag_btn.setChecked(self.show_input_diag)
        self.status_changed.emit("Input diagnostic on (Ctrl+Shift+I)" if self.show_input_diag
                                 else "Input diagnostic off")
        self.update()

    def _note_device(self, event, via):
        """Log each input device once, as Qt reports it: the first thing to
        look at when a pen draws without pressure."""
        try:
            dev = event.pointingDevice()
            name = dev.name() if dev is not None else "?"
            key = (via, name, dev.type().name if dev else "?", dev.pointerType().name if dev else "?")
        except Exception:
            return
        if key in self._seen_devices:
            return
        self._seen_devices.add(key)
        caps = []
        try:
            c = dev.capabilities()
            for flag in ("Pressure", "XTilt", "YTilt", "Rotation", "TangentialPressure", "MouseEmulation"):
                if c & getattr(QInputDevice.Capability, flag):
                    caps.append(flag)
        except Exception:
            pass
        logger.info("Input seen via %s events: device %r type=%s pointer=%s caps=%s", via, key[1], key[2], key[3],
                    "+".join(caps) or "none")

    def _diag_event(self, via, event, raw=None, processed=None):
        self._note_device(event, via)
        try:
            dev = event.pointingDevice()
            dev_name = dev.name() if dev is not None else "?"
            pointer = dev.pointerType().name if dev is not None else "?"
            if pointer in ("Pen", "Eraser"):
                self._pen_seen = True
            self._input_log.append((time.monotonic(), via, event.type().name, dev_name, pointer,
                                    raw, event.source().name if via == "mouse" else ""))
        except Exception:
            pass
        if not self.show_input_diag:
            return
        try:
            dev = event.pointingDevice()
            caps = dev.capabilities() if dev is not None else 0
            d = self._diag
            d["via"] = via
            d["device"] = f"{dev.name() if dev else '?'} ({dev.type().name if dev else '?'}, " \
                          f"{dev.pointerType().name if dev else '?'})"
            d["pressure_cap"] = bool(caps & QInputDevice.Capability.Pressure) if dev is not None else False
            d["event"] = event.type().name
            if via == "mouse":
                d["source"] = event.source().name
            if raw is not None:
                d["raw"] = raw
                d["processed"] = processed
                d["tilt"] = (event.xTilt(), event.yTilt())
            d[via + "_count"] = d.get(via + "_count", 0) + 1
            self.update(self._diag_rect())
        except Exception:
            logger.debug("input diagnostic", exc_info=True)

    def _log_stroke(self, stroke):
        """One line per stroke for the first strokes after each show, and
        for any stroke that came as mouse input after a pen has been seen
        (the case where pressure was missing), with its event sequence."""
        if not stroke.points:
            return
        via = "tablet" if self._mp_has_pressure else "mouse"
        pressures = [pr for _p, pr in stroke.points]
        suspicious = via == "mouse" and self._pen_seen
        if not suspicious and self._strokes_to_log <= 0:
            return
        self._strokes_to_log -= 1
        fg = {True: "yes", False: "NO", None: "?"}[self._stroke_foreground]
        logger.info("Stroke via %s: %d points, pressure %.2f..%.2f, overlay foreground=%s, %s%s", via,
                    len(pressures), min(pressures), max(pressures), fg, self._stroke_timing(),
                    "  [pen seen, but no pressure]" if suspicious else "")
        if suspicious or self.show_input_diag:
            events = list(self._input_log)[self._stroke_log_start:]
            t0 = events[0][0] if events else 0
            for t, v, kind, dev, pointer, raw, src in events[:24]:
                logger.info("    %+6.0f ms  %-6s %-22s %-14s %-7s %s %s", (t - t0) * 1000, v, kind, dev, pointer,
                            "" if raw is None else f"p={raw:.3f}", src)
        if self.show_input_diag:
            self._diag["last_stroke"] = f"via {via}, pressure {min(pressures):.2f}..{max(pressures):.2f}, " \
                                        f"foreground {fg}"

    def _stroke_timing(self):
        """How the input arrived during the stroke: delay from press to the
        first movement, and the largest gap between events. A long first
        delay or gap with fast drawing means input was held back before it
        reached the app."""
        events = [e for e in list(self._input_log)[self._stroke_log_start:]
                  if e[2] in ("TabletPress", "TabletMove", "MouseButtonPress", "MouseMove")]
        if len(events) < 2:
            return "timing n/a"
        times = [e[0] for e in events]
        gaps = [b - a for a, b in zip(times, times[1:])]
        rate = (len(times) - 1) / max(1e-6, times[-1] - times[0])
        return (f"first move after {gaps[0] * 1000:.0f} ms, largest gap {max(gaps) * 1000:.0f} ms, "
                f"{rate:.0f} events/s")

    def _note_stroke_pressure(self, pr):
        if self.show_input_diag:
            self._diag["stroke_pressure"] = pr
            self.update(self._diag_rect())

    def _foreground_text(self):
        if native_windows.is_foreground(int(self.winId())):
            return "this overlay"
        _hwnd, _pid, name = native_windows.foreground_info()
        return f"{name or 'another window'}  (the tablet driver follows that app's pen settings)"

    def _diag_rect(self):
        local = self._anchor_local_rect()
        return QRect(local.x() + 16, local.y() + local.height() - 240, 560, 224)

    def _paint_input_diag(self, painter):
        d = self._diag
        size = self._active_size()
        spec = self.current.brush if (self.current is not None and self.current.brush is not None) \
            else self._stroke_spec(self.mode == "eraser")
        pr = d.get("stroke_pressure", 1.0)
        size_p = getattr(spec, "size_pressure", False)
        lines = [
            "INPUT DIAGNOSTIC  (Ctrl+Shift+I)",
            f"Last event   {d.get('event', '-')} via {d.get('via', '-')}"
            + (f"  [{d.get('source')}]" if d.get('via') == 'mouse' else ""),
            f"Device       {d.get('device', '-')}",
            f"Pressure cap {'yes' if d.get('pressure_cap') else 'NO'}    tablet events {d.get('tablet_count', 0)}"
            f"   mouse events {d.get('mouse_count', 0)}",
            f"Raw pressure {d['raw']:.3f}   processed {d['processed']:.3f} ({self.pressure_curve})"
            if "raw" in d else "Raw pressure -   (no tablet events yet)",
            f"Tilt         x {d['tilt'][0]:+.0f}°  y {d['tilt'][1]:+.0f}°" if "tilt" in d else "Tilt         -",
            f"Stroke       pressure {pr:.3f}  ->  diameter {brushes.diameter(spec, size, pr):.1f}px of {size:g}px"
            f"   (size by pressure {'on' if size_p else 'off'})",
            f"Last stroke  {d.get('last_stroke', '-')}",
            f"Foreground   {self._foreground_text()}",
        ]
        if d.get("mouse_count", 0) and not d.get("tablet_count", 0):
            lines.append("Pen arriving as a mouse: enable Windows Ink for this app in the tablet driver.")
        r = QRectF(self._diag_rect())
        painter.save()
        pal = theme.P
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(*theme.rgba_tuple(pal.tooltip_bg, 235)))
        painter.drawRoundedRect(r, theme.M.radius_panel, theme.M.radius_panel)
        f = QFont("Consolas")
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setPixelSize(12)
        painter.setFont(f)
        y = r.top() + 20
        for i, line in enumerate(lines):
            painter.setPen(QColor(pal.ink_subtle if i == 0 else pal.tooltip_ink))
            painter.drawText(QPointF(r.left() + 12, y), line)
            y += 21
        painter.restore()

    def _paint_region_frame(self, painter, rect, selecting=False):
        # Dashed light-on-dark outline, visible over any content. Not part of
        # screenshots (hidden while capturing).
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        outline = QRectF(rect).adjusted(-0.5, -0.5, 0.5, 0.5)
        painter.setPen(QPen(QColor(0, 0, 0, 170), 1))
        painter.drawRect(outline)
        dash = QPen(QColor(255, 255, 255, 230), 1, Qt.PenStyle.DashLine)
        painter.setPen(dash)
        painter.drawRect(outline)
        if selecting:
            pal = theme.P
            r = QRectF(rect)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(*theme.rgba_tuple(pal.surface, 28)))
            painter.drawRect(r)
            # Amber corner marks, the active color of the visual system.
            if r.width() >= 8 and r.height() >= 8:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                arm = min(14.0, r.width() / 2, r.height() / 2)
                corners = ((r.topLeft(), 1, 1), (r.topRight(), -1, 1), (r.bottomLeft(), 1, -1),
                           (r.bottomRight(), -1, -1))
                for width, color in ((4, QColor(*theme.rgba_tuple(pal.shadow, 120))), (2, QColor(pal.active))):
                    pen = QPen(color, width)
                    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
                    painter.setPen(pen)
                    for c, dx, dy in corners:
                        painter.drawPolyline([QPointF(c.x() + dx * arm, c.y()), c, QPointF(c.x(), c.y() + dy * arm)])
                # The size being captured, under the corner (inside it at the
                # bottom of the monitor).
                text = f"{round(r.width())} × {round(r.height())}"
                y = r.bottom() + 10 if r.bottom() + 40 < self.height() else r.bottom() - 34
                self._paint_pill(painter, QPointF(r.right() - 4, y), text, right=True)
        painter.restore()

    # -- screenshot -----------------------------------------------------------

    def _active_screen(self, cursor_pos):
        # The overlay spans every monitor, but a screenshot should be one
        # picture of the monitor the cursor is on, not a composite of all of
        # them.
        return QGuiApplication.screenAt(cursor_pos) or QGuiApplication.primaryScreen()

    def capture_annotated(self):
        """F9. A saved screenshot opens in the default image viewer and the
        overlay hides to the tray with everything kept; the hotkey brings
        the session back. A failed one leaves the overlay up and says so."""
        self._commit_text()
        if self._capturing or self._grabbing:
            return
        if self.capture is not None:
            # Rendered from the layers at the image's resolution, not
            # grabbed from the screen: no desktop, no fit scaling, and no
            # toolbar or other chrome (they're never part of the layers).
            out = None
            try:
                out = self._save_and_report(self.capture_export())
            except Exception:
                logger.exception("Error exporting capture")
                self.status_changed.emit("Screenshot failed, see log")
            if out is not None:
                self._after_screenshot_saved(out)
            return
        try:
            # Everything of ours that isn't the drawing: toolbar, toast, hover
            # tip, popups, and the pass-through badge (its own window).
            # The toolbar's own hidden flag, not isVisible(): from the tray
            # while the overlay is hidden, isVisible() is False and the
            # toolbar would never come back.
            chrome = {
                "panel": not self.panel.isHidden(),
                "toast": self.toast_label.isVisible(),
                "badge": self._pass_through_badge.isVisible(),
            }
            cursor_pos = QCursor.pos()
            self.panel.hide()
            self.canvas_strip.hide()
            self.toast_label.hide()
            self._hover_tip_timer.stop()
            self.hover_tip.hide()
            self._pass_through_badge.hide()
            for popup in (self._color_popup, self._margin_color_popup, self.canvas_strip.dims_popup,
                          self.canvas_strip.backdrop_menu, self.canvas_strip.analysis_panel.popup,
                      self.canvas_strip.guides_panel.popup, self._guides_color_popup):
                if popup is not None and popup.isVisible():
                    popup.close()
            saved_cursor = self.cursor_pos
            self.cursor_pos = None
            self._capturing = True
            self.update()
            QApplication.processEvents()
            QTimer.singleShot(100, lambda: self._finish_capture(chrome, saved_cursor, cursor_pos))
        except Exception:
            logger.exception("Failed to start screenshot capture")
            self._capturing = False
            self.status_changed.emit("Screenshot failed, see log")

    def capture_region_pixmap(self):
        """Screenshot of the drawing region plus margin, from the covered
        monitor. Region coordinates are this window's, which are that
        monitor's logical coordinates."""
        screen = self._target_screen or QGuiApplication.primaryScreen()
        r = self.region.translated(self.geometry().topLeft() - screen.geometry().topLeft())
        grab = screen.grabWindow(0, r.x(), r.y(), r.width(), r.height())
        if grab.isNull():
            return grab
        margin = region_mod.margin_color(self.margin_color) if self.margin_enabled else None
        return region_mod.compose_capture(grab, self._canvas, self.region, self.drawable_rect(), margin)

    def _finish_capture(self, chrome, saved_cursor, cursor_pos):
        out = None
        try:
            if self.region is not None:
                screen = self._target_screen or QGuiApplication.primaryScreen()
                pixmap = self.capture_region_pixmap()
            else:
                screen = self._active_screen(cursor_pos)
                pixmap = screen.grabWindow(0)
            if pixmap.isNull():
                logger.error("Screen grab returned nothing for %s", screen.name())
                self.status_changed.emit("Screenshot failed, see log")
                return
            out = self._save_and_report(pixmap)
        except Exception:
            logger.exception("Error finishing screenshot capture")
            self.status_changed.emit("Screenshot failed, see log")
        finally:
            # Put the chrome back first, so a restored session has it.
            self._capturing = False
            self.cursor_pos = saved_cursor
            if chrome["panel"] and not self.pass_through:
                self.panel.show()
            if chrome["toast"] and out is None:
                self.toast_label.show()
            if chrome["badge"] and self.pass_through:
                self._position_pass_through_badge()
                self._pass_through_badge.show()
            self._sync_canvas_strip()
            self.update()
            if out is not None:
                self._after_screenshot_saved(out)

    def _save_and_report(self, pixmap):
        """Save; returns the path, or None after reporting the failure."""
        if pixmap is None or pixmap.isNull():
            self.status_changed.emit("Screenshot failed, see log")
            return None
        out = self._save_screenshot(pixmap, f"crit_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png")
        if out is not None:
            logger.info("Saved screenshot to %s", out)
            preferred = paths.current().screenshot_dir_candidates(self._screenshot_dir_override)[0]
            if out.parent == preferred:
                self.status_changed.emit(f"Saved {out.name}")
            else:
                self.status_changed.emit(f"Saved to {out.parent}")
        else:
            self.status_changed.emit("Screenshot failed, see log")
        return out

    # How long after opening the viewer to open Explorer, so Explorer's
    # window arrives last and ends up in front for drag-and-drop. Covers a
    # typical viewer start; a slower cold start can still land on top.
    EXPLORER_AFTER_VIEWER_MS = 1200

    def _after_screenshot_saved(self, out):
        """Hide to the tray (keeping the canvas, strokes, margin and undo
        history), open the image in the default viewer, then Explorer with
        it selected, in front. The next show resumes this session instead
        of starting a new selection. Without a tray the overlay stays up:
        there'd be no way back to it."""
        if self._tray_available:
            was_visible = self.isVisible()
            self._resume_on_show = True
            self.hide_to_tray()
            if was_visible:
                self.hidden_to_tray.emit()
        if self._open_in_viewer(out):
            QTimer.singleShot(self.EXPLORER_AFTER_VIEWER_MS, lambda: self._reveal_in_explorer(out))
        else:
            self._reveal_in_explorer(out)

    def _open_in_viewer(self, path):
        """The default app for .png, through the shell (os.startfile), the
        same way app.py opens diagnostics reports. True if it launched."""
        native_windows.allow_foreground_handoff()
        try:
            os.startfile(str(path))  # noqa: S606 - user-initiated, our own screenshot
            return True
        except Exception:
            logger.warning("Couldn't open %s in the default viewer", path, exc_info=True)
            return False

    def _save_screenshot(self, pixmap, name):
        """Try each candidate folder in turn (Pictures first). On managed
        machines Pictures may be redirected to an unavailable share or
        blocked by Controlled Folder Access; a write that fails there falls
        through to %LOCALAPPDATA% and then %TEMP%. The folder that worked is
        tried first next time, so a blocked one doesn't raise a Defender
        notification on every screenshot."""
        candidates = paths.current().screenshot_dir_candidates(self._screenshot_dir_override)
        if self._last_good_screenshot_dir in candidates:
            candidates.remove(self._last_good_screenshot_dir)
            candidates.insert(0, self._last_good_screenshot_dir)
        for folder in candidates:
            try:
                folder.mkdir(parents=True, exist_ok=True)
            except Exception as exc:
                logger.warning("Can't use screenshot folder %s: %s", folder, exc)
                continue
            out = folder / name
            if pixmap.save(str(out), "PNG"):
                self._last_good_screenshot_dir = folder
                return out
            logger.warning(
                "Couldn't write %s (folder redirected/offline, read-only, or blocked by "
                "Controlled Folder Access); trying the next location", out,
            )
        logger.error("No screenshot location was writable. Tried: %s", [str(c) for c in candidates])
        return None

    def _reveal_in_explorer(self, path):
        # Still allowed to hand over the foreground: F9 was the last input
        # this session received, unless the user has clicked elsewhere
        # since, in which case Explorer opens behind and flashes.
        native_windows.allow_foreground_handoff()
        explorer = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "explorer.exe")
        try:
            subprocess.Popen([explorer, f"/select,{path}"])
        except Exception:
            logger.warning("Couldn't open Explorer for %s (blocked by policy?)", path, exc_info=True)

    # -- lifecycle -----------------------------------------------------------

    def closeEvent(self, event):
        # Alt+F4 (a spontaneous close from Windows) hides like Esc when
        # there's a tray. Closes Qt sends while quitting are not
        # spontaneous; ignoring those would cancel the quit.
        if self._tray_available and event.spontaneous():
            event.ignore()
            self.hide_to_tray()
            return
        # Flush now rather than through the debounced _save_settings().
        # There's no later tick to save on.
        self._settings_save_timer.stop()
        self._flush_settings()
        self._pass_through_badge.close()
        logger.info("Overlay closing")
        super().closeEvent(event)
