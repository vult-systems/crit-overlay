"""Persisted preferences, stored as INI via QSettings.

What is saved: preferences (drawing color, brush, eraser, text style,
margin size, color and opacity, backdrop strength, recent and favorite
colors, toolbar positions, cursor, appearance, and the geometric defaults:
line styles, outline widths and the markers' appearance, and the Crit
Library's: the preset each instrument uses, label plates and the notes
legend). Not saved, so
every start is the same: the active tool, whether the margin and backdrop
are on, composition guides, view mode, the critique tools' other settings
(zoom, dim, marker size and numbering), shape fills, zoom and the capture
itself. Factory defaults are what load() returns for an empty
file (constants.py and the modules it names); reset_preferences() goes
back to them.

IniFormat keeps this a plain text file you can open and read, instead of
going into the Windows registry (which some lab images reset at logoff).

The file path comes from paths.py rather than QSettings' own lookup, so it
follows folder redirection fallbacks and portable mode. By default it is the
same file QSettings used before, %APPDATA%\\CritOverlay\\Crit Overlay.ini.
The [compat] section in it is read by compat.py before Qt starts.
"""

import logging

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor

from . import constants as C
from . import paths
from . import strokes
from . import theme as _theme

logger = logging.getLogger(f"{C.ORG_NAME}.config")


def _clamp(value, lo, hi):
    return max(lo, min(hi, value))


# 1: v1.0-v1.4.2 and early 1.5.0 development builds (no version key).
# 2: v1.5.0, overlay always on one monitor.
# 3: text tool fonts with real weights (text/weight replaces text/bold).
# 4: margin sides (margin/top, right, bottom, left, linked) replace
#    margin/size; margin/color is #RRGGBB instead of white or black.
# 5: curated palette defaults. A drawing or margin color still equal to the
#    old factory default (every earlier version saved it whether or not it
#    was chosen) becomes the new default. The linked margin width gets its
#    own key (margin/width), so linking no longer overwrites the sides.
#    Margin and backdrop on/off are no longer saved.
SETTINGS_VERSION = 5

# Factory defaults of earlier versions, recognized by the v5 migration.
_LEGACY_DEFAULT_COLOR = "#ff4b4b"
_LEGACY_DEFAULT_MARGIN_COLOR = "#ffffff"

# The groups reset_preferences() clears. [compat] (input and monitor
# workarounds read before Qt starts) and [meta] stay.
PREFERENCE_GROUPS = ("brush", "margin", "text", "ui", "geometry", "library")

# The Crit Library (experimental, #37): new keys, so older files start
# from these. library/presets is JSON {instrument tool: library entry id}.
LIBRARY_DEFAULTS = {"kit_presets": {}, "kit_plates": False, "kit_legend_shown": False, "kit_legend_side": "right",
                    "kit_legend": False}

# Geometric defaults: dotted lines at 1.5 px. Line styles for shapes
# (rectangles, ellipses, lines, arrows), callouts and spotlight edges;
# outline widths (on-screen px, as drawn) for those and markers; the
# markers' appearance. New keys, so earlier files start from these.
LINE_FAMILIES = ("shape", "callout", "spotlight")
OUTLINE_FAMILIES = ("shape", "callout", "spotlight", "marker")
OUTLINE_LIMITS = (0.5, 48.0)
MARKER_LOOKS = ("dotted", "solid", "filled")
GEOMETRY_DEFAULTS = {
    "line_styles": dict.fromkeys(LINE_FAMILIES, "dotted"),
    "outlines": dict.fromkeys(OUTLINE_FAMILIES, strokes.DEFAULT_WIDTH),
    "marker_look": "dotted",
}


class AppConfig:
    def __init__(self, path=None):
        self.path = str(path or paths.current().settings_path)
        self._settings = QSettings(self.path, QSettings.Format.IniFormat)
        self._save_failed_logged = False
        if self._settings.status() != QSettings.Status.NoError:
            logger.warning("Settings file %s unreadable (%s); using defaults", self.path, self._settings.status())
        self.migrated_from = self._migrate()

    def _migrate_text_font(self):
        """text/bold becomes text/weight (Bold 700, else Regular 400), and
        a family that is no longer bundled becomes its replacement."""
        from . import text_fonts
        bold = self._settings.value("text/bold", None)
        if bold is not None:
            if self._settings.value("text/weight", None) is None:
                on = str(bold).strip().lower() in ("1", "true", "yes", "on")
                self._settings.setValue("text/weight", 700 if on else 400)
            self._settings.remove("text/bold")
        family = self._settings.value("text/family", None)
        if isinstance(family, str) and family in text_fonts.LEGACY_FAMILIES:
            self._settings.setValue("text/family", text_fonts.LEGACY_FAMILIES[family])

    def _migrate_margin_sides(self):
        """One margin/size becomes four equal sides, linked; a white or
        black margin/color becomes its #RRGGBB."""
        size = self._settings.value("margin/size", None)
        if size is not None:
            if self._settings.value("margin/top", None) is None:
                for side in C.MARGIN_SIDES:
                    self._settings.setValue(f"margin/{side}", size)
                self._settings.setValue("margin/linked", "true")
            self._settings.remove("margin/size")
        color = self._settings.value("margin/color", None)
        if isinstance(color, str) and color.strip().lower() in ("white", "black"):
            self._settings.setValue("margin/color", "#ffffff" if color.strip().lower() == "white" else "#000000")

    def _migrate_palette_defaults(self):
        """Colors that are only the old factory defaults follow the new
        ones; anything else the user picked stays."""
        for key, legacy in (("brush/color", _LEGACY_DEFAULT_COLOR),
                            ("margin/color", _LEGACY_DEFAULT_MARGIN_COLOR)):
            value = self._settings.value(key, None)
            if isinstance(value, str) and QColor(value.strip()).name() == legacy:
                self._settings.remove(key)
                logger.info("Settings migration: %s=%s was the old default; now the palette default", key, value)
        # The linked width: the sides were all set to it while linked.
        if self._settings.value("margin/width", None) is None:
            linked = str(self._settings.value("margin/linked", "true")).strip().lower() in ("1", "true", "yes", "on")
            top = self._settings.value("margin/top", None)
            if linked and top is not None:
                self._settings.setValue("margin/width", top)
        self._settings.remove("margin/enabled")
        self._settings.remove("brush/backdrop")

    def _migrate(self):
        """Bring an older settings file up to SETTINGS_VERSION in place.
        Returns the version it started at, or None if nothing changed.

        Brush keys have kept the same names and formats since v1.0, so files
        from any earlier version load as-is. Early 1.5.0 development
        builds also allowed compat/screens = auto|all, which no longer
        exist; those become the default (cursor). A newer file (from a later version) is left alone.
        """
        try:
            version = int(float(self._settings.value("meta/settings_version", 1)))
        except (TypeError, ValueError):
            version = 1
        if version >= SETTINGS_VERSION:
            return None
        self._migrate_text_font()
        self._migrate_margin_sides()
        self._migrate_palette_defaults()
        screens = self._settings.value("compat/screens", None)
        if isinstance(screens, str) and screens.strip().lower() in ("auto", "all"):
            self._settings.setValue("compat/screens", "cursor")
            logger.info("Settings migration: compat/screens=%s -> cursor", screens)
        self._settings.setValue("meta/settings_version", SETTINGS_VERSION)
        self._settings.sync()
        if self._settings.status() == QSettings.Status.NoError:
            logger.info("Settings migrated from version %s to %s (%s)", version, SETTINGS_VERSION, self.path)
        else:
            logger.warning("Couldn't write migrated settings to %s; using them for this session", self.path)
        return version

    def _value(self, key, default, kind):
        # Read raw and convert here: QSettings' own typed conversion turns
        # unparseable text into 0, which for opacity means an invisible brush.
        raw = self._settings.value(key, None)
        if raw is None:
            return default
        try:
            if kind is int:
                return int(float(raw))
            return kind(raw)
        except (TypeError, ValueError):
            logger.warning("Ignoring invalid setting %s=%r", key, raw)
            return default

    def load(self):
        # Values are validated, because a hand-edited or half-written file
        # (roaming profile synced mid-write) shouldn't stop the app from
        # starting.
        color = self._value("brush/color", C.DEFAULT_COLOR, str)
        if not QColor(color).isValid():
            color = C.DEFAULT_COLOR
        return {
            "color": color,
            "size": round(_clamp(self._value("brush/size", C.DEFAULT_SIZE, float), C.MIN_SIZE, C.MAX_SIZE), 2),
            "opacity": _clamp(self._value("brush/opacity", C.DEFAULT_OPACITY, float), 0.05, 1.0),
            "smoothing": _clamp(self._value("brush/smoothing", C.DEFAULT_SMOOTHING, float), 0.0, 0.9),
            "backdrop_opacity": _clamp(
                self._value("brush/backdrop_opacity", C.DEFAULT_BACKDROP_OPACITY, float), 0.1, 1.0
            ),
            "backdrop_color": self._color_value("brush/backdrop_color", C.DEFAULT_BACKDROP_COLOR),
            **self._load_margin(),
            **self._load_text(),
            **self._load_brush(),
            **self._load_geometry(),
            "library": self._load_library(),
        }

    def _color_value(self, key, default):
        c = QColor(str(self._value(key, default, str)).strip())
        return c.name() if c.isValid() else default

    def _flag(self, key, default):
        raw = str(self._value(key, "true" if default else "false", str)).strip().lower()
        return raw in ("1", "true", "yes", "on")

    def _load_library(self):
        import json
        try:
            raw = json.loads(self._value("library/presets", "{}", str))
            presets = {str(k): str(v) for k, v in raw.items() if isinstance(k, str) and isinstance(v, str)}
        except (ValueError, TypeError, AttributeError):
            presets = {}
        d = LIBRARY_DEFAULTS
        return {
            "kit_presets": presets,
            "kit_plates": self._flag("library/plates", d["kit_plates"]),
            "kit_legend_shown": self._flag("library/legend_shown", d["kit_legend_shown"]),
            "kit_legend_side": self._pick("library/legend_side", d["kit_legend_side"], ("right", "bottom")),
            "kit_legend": self._flag("library/legend_export", d["kit_legend"]),
        }

    def _load_geometry(self):
        lo, hi = OUTLINE_LIMITS
        return {
            "line_styles": {f: self._pick(f"geometry/line_{f}", "dotted", strokes.STYLES) for f in LINE_FAMILIES},
            "outlines": {f: round(_clamp(self._value(f"geometry/outline_{f}", strokes.DEFAULT_WIDTH, float), lo, hi), 2)
                         for f in OUTLINE_FAMILIES},
            "marker_look": self._pick("geometry/marker_look", "dotted", MARKER_LOOKS),
        }

    def _load_brush(self):
        # Brush keys; new, so older files fall back. Presets from earlier
        # prototype engines map to the nearest current brush; their old
        # hardness/spacing keys are simply no longer read.
        from . import brushes
        preset = brushes.migrate_preset(self._value("brush/preset", brushes.DEFAULT_PRESET, str))
        pressure = {}
        for key in brushes.PRESETS:
            raw = self._value(f"brush/{key}_pressure", "", str)
            parts = [p.strip() for p in str(raw).split(",")]
            if len(parts) == 2 and all(p in ("0", "1") for p in parts):
                pressure[key] = (parts[0] == "1", parts[1] == "1")
        return {
            "brush_preset": preset,
            "eraser_size": round(_clamp(self._value("brush/eraser_size", C.DEFAULT_ERASER_SIZE, float),
                                        C.MIN_SIZE, C.MAX_SIZE), 2),
            "brush_pressure": pressure,
            "pressure_curve": self._pick("brush/pressure_curve", "normal", tuple(C.PRESSURE_CURVES)),
            "eraser_style": self._pick("brush/eraser_style", "hard", C.ERASER_STYLES),
            "eraser_opacity": _clamp(self._value("brush/eraser_opacity", 1.0, float), 0.05, 1.0),
            "recent_colors": self._colors("brush/recent_colors", C.RECENT_COLORS),
            "favorite_colors": self._colors("brush/favorite_colors", C.FAVORITE_COLORS),
            "toolbar_positions": self._positions(),
            "brush_cursor": self._pick("ui/brush_cursor", "outline", C.BRUSH_CURSORS),
            # New in the redesign; files without it keep the light look.
            "appearance": self._pick("ui/appearance", "light", _theme.APPEARANCES),
        }

    def _positions(self):
        """Toolbar position per monitor: {monitor key: (x, y)} relative to
        the monitor's top-left."""
        import json
        try:
            raw = json.loads(self._value("ui/toolbar_positions", "{}", str))
            return {str(k): (int(v[0]), int(v[1])) for k, v in raw.items()}
        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
            return {}

    def _colors(self, key, limit):
        raw = self._value(key, "", str)
        out = []
        for part in str(raw).split(","):
            c = QColor(part.strip())
            if part.strip() and c.isValid() and c.name() not in out:
                out.append(c.name())
        return out[:limit]

    def _pick(self, key, default, allowed):
        value = self._value(key, default, str)
        return value if value in allowed else default

    def _load_text(self):
        # Older files without text keys get the defaults; text/bold and
        # retired families are migrated (_migrate_text_font).
        from . import text_fonts
        family = text_fonts.family(self._value("text/family", text_fonts.DEFAULT_FAMILY, str))
        align = self._value("text/align", "left", str)
        return {
            "text_family": family,
            "text_weight": text_fonts.weight(family, self._value("text/weight", text_fonts.DEFAULT_WEIGHT, int)),
            "text_size": int(_clamp(self._value("text/size", C.DEFAULT_TEXT_SIZE, int),
                                    C.MIN_TEXT_SIZE, C.MAX_TEXT_SIZE)),
            "text_align": align if align in C.TEXT_ALIGNS else "left",
        }

    def _load_margin(self):
        """The linked width and the four sides are separate: linking shows
        the width, unlinking the sides, and neither overwrites the other."""
        linked = str(self._value("margin/linked", C.DEFAULT_MARGIN_LINKED, str)).strip().lower()
        color = QColor(str(self._value("margin/color", C.DEFAULT_MARGIN_COLOR, str)).strip())
        uniform = self._value("margin/size", C.DEFAULT_MARGIN_SIZE, int)  # files not yet migrated
        width = int(_clamp(self._value("margin/width", uniform, int), C.MARGIN_MIN_SIZE, C.MARGIN_MAX_SIZE))
        sides = [int(_clamp(self._value(f"margin/{side}", width, int), C.MARGIN_SIDE_MIN, C.MARGIN_MAX_SIZE))
                 for side in C.MARGIN_SIDES]
        return {
            "margin_width": width,
            "margin_sides": sides,
            "margin_linked": linked in ("1", "true", "yes", "on"),
            "margin_color": color.name() if color.isValid() else C.DEFAULT_MARGIN_COLOR,
            "margin_opacity": _clamp(self._value("margin/opacity", C.DEFAULT_MARGIN_OPACITY, float), 0.1, 1.0),
        }

    def save(self, *, color, size, opacity, smoothing, backdrop_opacity,
             margin_width=C.DEFAULT_MARGIN_SIZE, margin_sides=(C.DEFAULT_MARGIN_SIZE,) * 4,
             margin_linked=C.DEFAULT_MARGIN_LINKED,
             margin_color=C.DEFAULT_MARGIN_COLOR, margin_opacity=C.DEFAULT_MARGIN_OPACITY,
             text_family=None, text_size=C.DEFAULT_TEXT_SIZE, text_weight=400, text_align="left",
             eraser_size=None, brush_preset=None, brush_pressure=None, pressure_curve=None,
             eraser_style=None, eraser_opacity=None, recent_colors=None, favorite_colors=None,
             toolbar_positions=None, brush_cursor=None, appearance=None, line_styles=None, outlines=None,
             marker_look=None, library=None, backdrop_color=None):
        self._settings.setValue("brush/color", QColor(color).name())
        self._settings.setValue("brush/size", round(float(size), 2))
        if eraser_size is not None:
            self._settings.setValue("brush/eraser_size", round(float(eraser_size), 2))
        if brush_preset:
            self._settings.setValue("brush/preset", brush_preset)
        if pressure_curve:
            self._settings.setValue("brush/pressure_curve", pressure_curve)
        if eraser_style:
            self._settings.setValue("brush/eraser_style", eraser_style)
        if eraser_opacity is not None:
            self._settings.setValue("brush/eraser_opacity", float(eraser_opacity))
        if recent_colors is not None:
            self._settings.setValue("brush/recent_colors", ",".join(recent_colors))
        if favorite_colors is not None:
            self._settings.setValue("brush/favorite_colors", ",".join(favorite_colors))
        if brush_cursor:
            self._settings.setValue("ui/brush_cursor", brush_cursor)
        if appearance:
            self._settings.setValue("ui/appearance", appearance)
        if toolbar_positions is not None:
            import json
            self._settings.setValue("ui/toolbar_positions",
                                    json.dumps({k: list(v) for k, v in toolbar_positions.items()}))
        for family, style in (line_styles or {}).items():
            self._settings.setValue(f"geometry/line_{family}", style)
        for family, width in (outlines or {}).items():
            self._settings.setValue(f"geometry/outline_{family}", round(float(width), 2))
        if marker_look:
            self._settings.setValue("geometry/marker_look", marker_look)
        if library is not None:
            import json
            self._settings.setValue("library/presets", json.dumps(dict(library.get("kit_presets") or {})))
            for key, name in (("kit_plates", "plates"), ("kit_legend_shown", "legend_shown"),
                              ("kit_legend", "legend_export")):
                self._settings.setValue(f"library/{name}", "true" if library.get(key) else "false")
            if library.get("kit_legend_side") in ("right", "bottom"):
                self._settings.setValue("library/legend_side", library["kit_legend_side"])
        for key, (size_p, opacity_p) in (brush_pressure or {}).items():
            self._settings.setValue(f"brush/{key}_pressure", f"{int(bool(size_p))},{int(bool(opacity_p))}")
        self._settings.setValue("brush/opacity", float(opacity))
        self._settings.setValue("brush/smoothing", float(smoothing))
        self._settings.setValue("brush/backdrop_opacity", float(backdrop_opacity))
        if backdrop_color:
            self._settings.setValue("brush/backdrop_color", QColor(backdrop_color).name())
        self._settings.setValue("margin/width", int(margin_width))
        for side, value in zip(C.MARGIN_SIDES, margin_sides):
            self._settings.setValue(f"margin/{side}", int(value))
        self._settings.setValue("margin/linked", "true" if margin_linked else "false")
        self._settings.setValue("margin/color", margin_color)
        self._settings.setValue("margin/opacity", float(margin_opacity))
        if text_family:
            self._settings.setValue("text/family", text_family)
        self._settings.setValue("text/size", int(text_size))
        self._settings.setValue("text/weight", int(text_weight))
        self._settings.setValue("text/align", text_align)
        self._settings.sync()
        if self._settings.status() != QSettings.Status.NoError and not self._save_failed_logged:
            # Logged once: this is called on every debounced slider change.
            self._save_failed_logged = True
            logger.warning("Couldn't save settings to %s (%s)", self.path, self._settings.status())

    def reset_preferences(self):
        """Back to the factory defaults: clears every saved preference.
        Hardware workarounds ([compat]) stay. Returns the defaults, as
        load() now reads them."""
        for group in PREFERENCE_GROUPS:
            self._settings.remove(group)
        self._settings.setValue("meta/settings_version", SETTINGS_VERSION)
        self._settings.sync()
        logger.info("Preferences reset to factory defaults (%s)", self.path)
        return self.load()
