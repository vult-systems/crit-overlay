"""Fonts for the text tool.

Bundled (crit_overlay/fonts, each family's license beside it: SIL OFL
1.1, Apache 2.0 for Permanent Marker) and registered with Qt for this
process only, so nothing is installed on the workstation. Each family
ships real static weights; the text tool only offers those, so Qt never
synthesizes a bold.

CURATED is the typography panel's own list, chosen from rendered
specimens to sit with the interface: IBM Plex Sans (clean sans, the
default), IBM Plex Sans Condensed, IBM Plex Mono (technical), IBM Plex
Serif (editorial) and Kalam (a handwritten note). The other bundled
families stay loadable, so text set in them and saved choices keep
their look, and are offered under More fonts with the installed system
fonts (their own real weights)."""

import logging
from pathlib import Path

from PySide6.QtGui import QFontDatabase

from . import constants as C

logger = logging.getLogger(f"{C.ORG_NAME}.text_fonts")

FONT_DIR = Path(__file__).with_name("fonts")

# family: the weights bundled for it (CSS numbers).
WEIGHTS = {
    "IBM Plex Sans": (400, 500, 600, 700),
    "IBM Plex Sans Condensed": (400, 500, 600, 700),
    "IBM Plex Mono": (400, 500, 600, 700),
    "IBM Plex Serif": (400, 500, 600, 700),
    "Barlow Condensed": (400, 500, 600, 700),
    "Kalam": (400, 700),
    "Architects Daughter": (400,),
    "Permanent Marker": (400,),
}
FAMILIES = tuple(WEIGHTS)
DEFAULT_FAMILY = FAMILIES[0]
DEFAULT_WEIGHT = 400
WEIGHT_NAMES = {100: "Thin", 200: "ExtraLight", 300: "Light", 400: "Regular", 500: "Medium", 600: "SemiBold",
                700: "Bold", 800: "ExtraBold", 900: "Black"}
# The panel's style buttons: short enough never to truncate.
WEIGHT_SHORT = {100: "Thin", 200: "XLight", 300: "Light", 400: "Regular", 500: "Medium", 600: "Semi", 700: "Bold",
                800: "XBold", 900: "Black"}
# The curated list, in the panel's order, with what each is for.
CURATED = {
    "IBM Plex Sans": "SANS",
    "IBM Plex Sans Condensed": "COND",
    "IBM Plex Mono": "MONO",
    "IBM Plex Serif": "SERIF",
    "Kalam": "HAND",
}
MORE_BUNDLED = tuple(f for f in FAMILIES if f not in CURATED)

# Families earlier prototype builds bundled, and what replaces them.
LEGACY_FAMILIES = {"Inter": "IBM Plex Sans", "Caveat": "Kalam"}

_loaded = False


def system_families():
    """Installed fonts beyond the bundle, for More fonts: no vertical (@)
    or private faces."""
    load()
    bundled = set(WEIGHTS) | set(LEGACY_FAMILIES)   # retired prototype faces map to bundled ones
    return [f for f in QFontDatabase.families()
            if f not in bundled and not f.startswith(("@", ".")) and not QFontDatabase.isPrivateFamily(f)]


def weights(family_name):
    """The real weights of a family: bundled ones as listed, a system
    font's upright styles as it has them."""
    if family_name in WEIGHTS:
        return WEIGHTS[family_name]
    found = set()
    for style in QFontDatabase.styles(family_name):
        if QFontDatabase.italic(family_name, style):
            continue
        w = QFontDatabase.weight(family_name, style)
        if 100 <= w <= 900:
            found.add(int(round(w / 100.0)) * 100)
    return tuple(sorted(found)) or (DEFAULT_WEIGHT,)


def family(name):
    """The family for a saved or legacy name: bundled, or an installed
    system font; otherwise the default."""
    name = LEGACY_FAMILIES.get(name, name)
    if name in WEIGHTS:
        return name
    if isinstance(name, str) and name and name in QFontDatabase.families():
        return name
    return DEFAULT_FAMILY


def weight(family_name, value):
    """The family's real weight nearest `value` (ties go heavier, so a
    saved Bold stays as bold as the family allows)."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        value = DEFAULT_WEIGHT
    return min(weights(family_name), key=lambda w: (abs(w - value), -w))


def load():
    """Register the bundled fonts once. Missing files are logged; Qt then
    substitutes a system font, so text still draws."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    files = sorted(FONT_DIR.glob("*/*.ttf"))
    if not files:
        logger.warning("No bundled fonts found in %s", FONT_DIR)
    for path in files:
        if QFontDatabase.addApplicationFont(str(path)) < 0:
            logger.warning("Couldn't load font %s", path)
