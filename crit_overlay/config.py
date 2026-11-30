"""Persisted brush settings, stored as INI via QSettings.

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
from . import theme as _theme

logger = logging.getLogger(f"{C.ORG_NAME}.config")

_BACKDROP_NONE = "none"
_BACKDROPS = (None, "white", "black")


def _clamp(value, lo, hi):
    return max(lo, min(hi, value))


# 1: v1.0-v1.4.2 and early 1.5.0 development builds (no version key).
# 2: v1.5.0, overlay always on one monitor.
# 3: text tool fonts with real weights (text/weight replaces text/bold).
# 4: margin sides (margin/top, right, bottom, left, linked) replace
#    margin/size; margin/color is #RRGGBB instead of white or black.
SETTINGS_VERSION = 4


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
        backdrop = self._value("brush/backdrop", _BACKDROP_NONE, str)
        backdrop = None if backdrop == _BACKDROP_NONE else backdrop
        if backdrop not in _BACKDROPS:
            backdrop = C.DEFAULT_BACKDROP
        color = self._value("brush/color", C.DEFAULT_COLOR, str)
        if not QColor(color).isValid():
            color = C.DEFAULT_COLOR
        return {
            "color": color,
            "size": round(_clamp(self._value("brush/size", C.DEFAULT_SIZE, float), C.MIN_SIZE, C.MAX_SIZE), 2),
            "opacity": _clamp(self._value("brush/opacity", C.DEFAULT_OPACITY, float), 0.05, 1.0),
            "smoothing": _clamp(self._value("brush/smoothing", C.DEFAULT_SMOOTHING, float), 0.0, 0.9),
            "backdrop": backdrop,
            "backdrop_opacity": _clamp(
                self._value("brush/backdrop_opacity", C.DEFAULT_BACKDROP_OPACITY, float), 0.1, 1.0
            ),
            **self._load_margin(),
            **self._load_text(),
            **self._load_brush(),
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
        enabled = str(self._value("margin/enabled", C.DEFAULT_MARGIN_ENABLED, str)).strip().lower()
        linked = str(self._value("margin/linked", C.DEFAULT_MARGIN_LINKED, str)).strip().lower()
        color = QColor(str(self._value("margin/color", C.DEFAULT_MARGIN_COLOR, str)).strip())
        uniform = self._value("margin/size", C.DEFAULT_MARGIN_SIZE, int)  # files not yet migrated
        sides = [int(_clamp(self._value(f"margin/{side}", uniform, int), C.MARGIN_SIDE_MIN, C.MARGIN_MAX_SIZE))
                 for side in C.MARGIN_SIDES]
        linked = linked in ("1", "true", "yes", "on")
        if linked:
            sides = [max(C.MARGIN_MIN_SIZE, max(sides))] * 4
        return {
            "margin_enabled": enabled in ("1", "true", "yes", "on"),
            "margins": sides,
            "margin_linked": linked,
            "margin_color": color.name() if color.isValid() else C.DEFAULT_MARGIN_COLOR,
            "margin_opacity": _clamp(self._value("margin/opacity", C.DEFAULT_MARGIN_OPACITY, float), 0.1, 1.0),
        }

    def save(self, *, color, size, opacity, smoothing, backdrop, backdrop_opacity,
             margin_enabled=C.DEFAULT_MARGIN_ENABLED, margins=(C.DEFAULT_MARGIN_SIZE,) * 4,
             margin_linked=C.DEFAULT_MARGIN_LINKED,
             margin_color=C.DEFAULT_MARGIN_COLOR, margin_opacity=C.DEFAULT_MARGIN_OPACITY,
             text_family=None, text_size=C.DEFAULT_TEXT_SIZE, text_weight=400, text_align="left",
             eraser_size=None, brush_preset=None, brush_pressure=None, pressure_curve=None,
             eraser_style=None, eraser_opacity=None, recent_colors=None, favorite_colors=None,
             toolbar_positions=None, brush_cursor=None, appearance=None):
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
        for key, (size_p, opacity_p) in (brush_pressure or {}).items():
            self._settings.setValue(f"brush/{key}_pressure", f"{int(bool(size_p))},{int(bool(opacity_p))}")
        self._settings.setValue("brush/opacity", float(opacity))
        self._settings.setValue("brush/smoothing", float(smoothing))
        self._settings.setValue("brush/backdrop", backdrop or _BACKDROP_NONE)
        self._settings.setValue("brush/backdrop_opacity", float(backdrop_opacity))
        self._settings.setValue("margin/enabled", "true" if margin_enabled else "false")
        for side, value in zip(C.MARGIN_SIDES, margins):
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
