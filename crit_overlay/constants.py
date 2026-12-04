"""Constants, defaults, and style sheets.

Keeps naming and versioning in one place for config.py and packaging.
"""

from . import theme as _theme

APP_NAME = "Crit Overlay"
ORG_NAME = "CritOverlay"
APP_VERSION = "2.1.0"
APP_DESCRIPTOR = "Visual Critique Toolkit"  # the product line under the name

from . import palettes as _pal

# Factory default colors, from the curated palettes (palettes.py). Saved
# preferences keep whatever the user chose.
# Drawing (brush, shapes, lines, arrows, text, markers, callouts): Amber
# 400, a warm critique mark that reads on light, mid-tone and dark artwork.
ACCENT = _pal.get("amber", 400).lower()   # QColor.name() spelling

# Annotation presets live in palettes.py (the curated families).

# Brush defaults
DEFAULT_COLOR = ACCENT
DEFAULT_SIZE = 12
MIN_SIZE = 0.5
MAX_SIZE = 160
DEFAULT_ERASER_SIZE = 24
# Pen pressure response: raw pressure is raised to this power before any
# brush sees it. Soft reaches full strength with a light touch; firm needs
# more force.
PRESSURE_CURVES = {"soft": 0.6, "normal": 1.0, "firm": 1.7}
ERASER_STYLES = ("hard", "soft")
BRUSH_CURSORS = ("outline", "crosshair", "hidden")
DEFAULT_OPACITY = 1.0
DEFAULT_SMOOTHING = 0.0
DEFAULT_PRESSURE = 0.65
DEFAULT_BACKDROP = None  # None | "white" | "black" | "color" (BACKDROP_COLOR)
# The Color backdrop: the capture fades toward this instead of a white or
# black wash. Paper: a warm off-white, softer on the eyes than pure white.
DEFAULT_BACKDROP_COLOR = "#f3f1ec"
BACKDROP_PRESETS = (("Paper", "#f3f1ec"), ("Gray", "#8a8a8a"), ("Slate", "#2b2e33"))
DEFAULT_BACKDROP_OPACITY = 0.5

# Drawing region (see region.py). Sizes are logical pixels, so they look the
# same at any display scale.
MIN_REGION_SIZE = 32  # a smaller drag means "full monitor"
MARGIN_MIN_SIZE = 16   # the linked width
MARGIN_SIDE_MIN = 0    # one side on its own can be dropped entirely
MARGIN_MAX_SIZE = 400
MARGIN_SIDES = ("top", "right", "bottom", "left")
DEFAULT_MARGIN_ENABLED = False
DEFAULT_MARGIN_SIZE = 120
DEFAULT_MARGIN_LINKED = True
DEFAULT_MARGIN_COLOR = _pal.get("paper", 50).lower()  # Paper 50, the canvas tone; any #RRGGBB
DEFAULT_MARGIN_OPACITY = 1.0

# Text tool (on-screen pixel size, like the brush).
DEFAULT_TEXT_SIZE = 32
MIN_TEXT_SIZE = 8
MAX_TEXT_SIZE = 200
TEXT_ALIGNS = ("left", "center", "right")

# Global show/hide hotkey (hotkeys.py). Configurable as [compat] hotkey or
# --hotkey; "none" turns it off.
DEFAULT_HOTKEY = "Ctrl+Alt+D"

# Past this many strokes the oldest is dropped, so a long session doesn't
# grow memory without limit.
MAX_STROKE_HISTORY = 300

# Minimum distance (px) the cursor must move before a new point is recorded,
# so tiny jitter doesn't bloat the point list. Coarse on purpose: brush.py
# resamples every point through a ~6x Catmull-Rom spline, so denser sampling
# costs per-frame work without looking any smoother.
MIN_POINT_SPACING = 0.6

# Seconds to suppress synthesized mouse events that some Wacom/Windows
# configurations emit right after a real tablet event, so one pen stroke
# can't become two history entries.
TABLET_MOUSE_GUARD_S = 0.35

PANEL_MARGIN_TOP = 16
RECENT_COLORS = 10
FAVORITE_COLORS = 10
ICON_SIZE = _theme.M.icon_tool
TOAST_GAP = 10
TOAST_DURATION_MS = 1600
STARTUP_HINT_MS = 3200

# Interface styles come from the design tokens in theme.py (stdlib only,
# so the launcher can still import this module before Qt loads). Built
# when read, from the current palette, so the appearance chosen at startup
# (theme.set_palette) reaches every widget: C.TOOLBAR_STYLE and so on.
# FIELD_STYLE: numeric fields and the font list in the context bar and menus.
_STYLES = {
    "TOOLBAR_STYLE": _theme.toolbar_style,
    "MENU_STYLE": _theme.menu_style,
    "FIELD_STYLE": _theme.field_style,
    "TOAST_STYLE": _theme.toast_style,
    "PASS_THROUGH_BADGE_STYLE": _theme.badge_style,
}


def __getattr__(name):
    if name in _STYLES:
        return _STYLES[name]()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
