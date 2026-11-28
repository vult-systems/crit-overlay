"""Fonts bundled for the text tool (crit_overlay/fonts, each family's
license beside it: SIL OFL 1.1, Apache 2.0 for Permanent Marker).
Registered with Qt for this process only, so nothing is installed on the
workstation.

Each family ships real static weights; the text tool only offers those, so
Qt never synthesizes a bold."""

import logging
from pathlib import Path

from PySide6.QtGui import QFontDatabase

from . import constants as C

logger = logging.getLogger(f"{C.ORG_NAME}.text_fonts")

FONT_DIR = Path(__file__).with_name("fonts")

# family: the weights bundled for it (CSS numbers).
WEIGHTS = {
    "IBM Plex Sans": (400, 500, 600, 700),
    "IBM Plex Mono": (400, 500, 600, 700),
    "Barlow Condensed": (400, 500, 600, 700),
    "Kalam": (400, 700),
    "Architects Daughter": (400,),
    "Permanent Marker": (400,),
}
FAMILIES = tuple(WEIGHTS)
DEFAULT_FAMILY = FAMILIES[0]
DEFAULT_WEIGHT = 400
WEIGHT_NAMES = {400: "Regular", 500: "Medium", 600: "SemiBold", 700: "Bold"}

# Families earlier prototype builds bundled, and what replaces them.
LEGACY_FAMILIES = {"Inter": "IBM Plex Sans", "Caveat": "Kalam"}

_loaded = False


def family(name):
    """A bundled family for a saved or legacy name."""
    name = LEGACY_FAMILIES.get(name, name)
    return name if name in WEIGHTS else DEFAULT_FAMILY


def weight(family_name, value):
    """The bundled weight of `family_name` nearest `value` (ties go
    heavier, so a saved Bold stays as bold as the family allows)."""
    try:
        value = int(value)
    except (TypeError, ValueError):
        value = DEFAULT_WEIGHT
    weights = WEIGHTS.get(family_name, (DEFAULT_WEIGHT,))
    return min(weights, key=lambda w: (abs(w - value), -w))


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
