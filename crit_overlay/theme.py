"""The visual system: design tokens, the style sheets built from them, and
the few decorative elements the chrome paints (hatch rules, the panel body
with its drag tab, the halftone mark).

Every color in the interface is a semantic token from a Palette; widgets
never hard-code one. The palettes are Study D from the curated colors
(palettes.py): Stone surfaces, Graphite ink and Sage for what is active,
in light and dark, over the art direction in assets/design. Both use the
same tokens, so dark is a different Palette, not a second implementation;
metrics and type are shared. ("Amber" in comments elsewhere means the
active color, which the first redesign drew in amber.)

Style sheets and painters read the current palette (`P`), chosen from the
Appearance preference (use_appearance). Painters read it when they paint
and theme icons when they draw; style sheets and cached pixmaps register
with `bind`/`style`, so `refresh_widgets` switches the running interface.
"""

from dataclasses import dataclass, replace
from pathlib import Path

from . import palettes as _pal

# Stdlib only at import time: constants.py (and so the stdlib-only
# launcher) reads the style sheets from here. Painters import Qt lazily.

_HERE = Path(__file__).resolve().parent
LOGO_SVG = _HERE / "branding" / "crit-overlay-logo.svg"
FONT_FAMILY = "Inter"
FONT_STACK = '"Inter", "Segoe UI", "IBM Plex Sans"'
# Numbers, readouts and technical identifiers (bundled, like Inter).
MONO_FAMILY = "IBM Plex Mono"
MONO_STACK = '"IBM Plex Mono", "Cascadia Mono", "Consolas"'


# -- tokens ---------------------------------------------------------------------

@dataclass(frozen=True)
class Palette:
    name: str
    surface: str          # panel bodies
    surface_alt: str      # wells, hovered rows
    surface_inset: str    # pressed
    border: str           # hairlines: panel edge, chips, separators
    border_strong: str    # focus and hovered chip edges
    hatch: str            # diagonal hatch rules
    ink: str              # text and icons
    ink_muted: str        # secondary text: descriptor, values
    ink_subtle: str       # captions, chevrons
    ink_disabled: str
    active: str           # the current tool, features that are on (Sage)
    active_hover: str
    active_ink: str       # icons and text on the active color
    accent: str           # red for alerts (the pass-through badge edge)
    track: str            # slider rail
    focus: str            # keyboard focus ring
    shadow: str           # panel shadow (alpha carries the strength)
    tooltip_bg: str
    tooltip_ink: str
    hover_a: int          # ink overlay alpha for hover
    pressed_a: int        # ink overlay alpha for pressed
    shadow_scale: float = 1.0  # panel shadow strength (dark surfaces need more to lift)

    def ink_rgba(self, alpha):
        return rgba(self.ink, alpha)


def rgba_tuple(hex_color, alpha):
    """'#rrggbb' plus alpha as an (r, g, b, a) tuple, for QColor(*t)."""
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha


def rgba(hex_color, alpha):
    """'#rrggbb' with an alpha (0-255) as a style sheet rgba()."""
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)},{int(h[2:4], 16)},{int(h[4:6], 16)},{alpha})"


# The first redesign's palettes: warm off-white or graphite with amber.
# Superseded by Study D below; kept as reference baselines (UI Lab).
CLASSIC_LIGHT = Palette(
    name="classic-light",
    surface="#f6f3f2",
    surface_alt="#efecea",
    surface_inset="#e7e3e1",
    border="#d5d5d5",
    border_strong="#b9b6b4",
    hatch="#bcbcbb",
    ink="#252525",
    ink_muted="#5d5c5b",
    ink_subtle="#8b8987",
    ink_disabled="#bdbab8",
    active="#ffd06b",
    active_hover="#f8c552",
    active_ink="#252525",
    accent="#e83232",
    track="#8f8d8b",
    focus="#c9932a",
    shadow="#000000",
    tooltip_bg="#252525",
    tooltip_ink="#f6f3f2",
    hover_a=14,
    pressed_a=24,
)

# The same roles over deep graphite, each set for its job rather than
# inverted:
# - Surfaces are near-neutral graphite with a trace of the light theme's
#   warmth. Hover lifts (surface_alt, lighter); inset and selected sink
#   (surface_inset, darker than the panel), as pressing does in the light
#   theme.
# - Ink is the light theme's warm off-white, not pure white, so text is
#   crisp without glare; muted and subtle step down evenly, and the hatch
#   sits between border and subtle so the technical rules stay readable
#   but quiet.
# - Amber stays the product's active color, a touch deeper so it doesn't
#   glow; it still carries dark ink, as in the light theme.
# - Tooltips and canvas readouts stay dark pills (as in the light theme),
#   lifted above the panels with a lighter graphite.
# - Shadows are stronger: on dark surfaces a light-theme shadow vanishes.
CLASSIC_DARK = replace(
    CLASSIC_LIGHT,
    name="classic-dark",
    surface="#1e1e1f",
    surface_alt="#28282a",
    surface_inset="#151516",
    border="#353537",
    border_strong="#4d4d50",
    hatch="#4a4a4d",
    ink="#ecebe8",
    ink_muted="#a9a7a4",
    ink_subtle="#7d7c7a",
    ink_disabled="#4c4c4d",
    active="#f0c060",
    active_hover="#f6cc74",
    active_ink="#1e1e1f",
    accent="#ec3d3d",
    track="#5a5a5d",
    focus="#f0c060",
    tooltip_bg="#38383b",
    tooltip_ink="#f1f0ed",
    hover_a=20,
    pressed_a=34,
    shadow_scale=2.6,
)

# Production: Study D, Graphite / Stone / Sage, from the curated palettes
# (palettes.py). Light is Stone paper with Graphite ink; dark is Graphite
# with Stone ink. Sage marks what is active and carries Graphite ink (the
# better contrast on both sage tones). Where the ramps step too far
# between dark tones, the in-between surfaces are mixes of the two.
def _t(family, tone):
    return _pal.get(family, tone).lower()   # QColor.name() spelling


def _mix(a, b, t):
    return _pal.mix(a, b, t).lower()


LIGHT = Palette(
    name="light",
    surface=_t("stone", 50),
    surface_alt=_t("stone", 100),
    surface_inset=_t("stone", 200),
    border=_t("stone", 200),
    border_strong=_t("stone", 300),
    hatch=_t("stone", 300),
    ink=_t("graphite", 900),
    ink_muted=_t("graphite", 700),
    ink_subtle=_t("graphite", 500),
    ink_disabled=_t("graphite", 300),
    active=_t("sage", 500),
    active_hover=_t("sage", 400),
    active_ink=_t("graphite", 900),
    accent=_t("crimson", 600),
    track=_t("stone", 500),
    focus=_t("sage", 600),
    shadow="#000000",
    tooltip_bg=_t("graphite", 900),
    tooltip_ink=_t("stone", 50),
    hover_a=14,
    pressed_a=24,
)

DARK = replace(
    LIGHT,
    name="dark",
    surface=_t("graphite", 900),
    surface_alt=_mix(_t("graphite", 900), _t("graphite", 800), 0.3),
    surface_inset=_mix(_t("graphite", 900), "#000000", 0.3),
    border=_mix(_t("graphite", 900), _t("graphite", 800), 0.6),
    border_strong=_mix(_t("graphite", 800), _t("graphite", 700), 0.5),
    hatch=_mix(_t("graphite", 800), _t("graphite", 700), 0.4),
    ink=_t("stone", 100),
    ink_muted=_t("stone", 400),
    ink_subtle=_t("stone", 500),
    ink_disabled=_mix(_t("graphite", 800), _t("graphite", 700), 0.6),
    active=_t("sage", 400),
    active_hover=_t("sage", 300),
    active_ink=_t("graphite", 900),
    accent=_t("crimson", 400),
    track=_t("graphite", 700),
    focus=_t("sage", 400),
    tooltip_bg=_mix(_t("graphite", 900), _t("graphite", 800), 0.75),
    tooltip_ink=_t("stone", 50),
    hover_a=20,
    pressed_a=34,
    shadow_scale=2.6,
)

PALETTES = {"light": LIGHT, "dark": DARK}
# Preferences: System follows the Windows app mode (Qt's color scheme).
APPEARANCES = ("system",) + tuple(PALETTES)

P = LIGHT


@dataclass(frozen=True)
class Metrics:
    # radii
    radius_panel: int = 9
    radius_control: int = 6
    radius_chip: int = 5
    # icons
    icon_tool: int = 22      # main toolbar
    icon_hud: int = 18       # Canvas HUD chips
    icon_small: int = 16     # menus, sub-options
    # controls
    tool_button: int = 36    # square hit target of a toolbar tool
    chip_height: int = 28
    # spacing scale
    xs: int = 2
    sm: int = 4
    md: int = 8
    lg: int = 12
    xl: int = 16
    # decoration
    hatch_step: float = 3.5  # px between hatch strokes
    hatch_slant: float = 0.6  # horizontal run of a stroke per px of height
    hatch_height: int = 5
    tab_width: int = 92      # the drag tab on the toolbar's top edge
    tab_height: int = 10
    shadow_pad: int = 6      # room around a panel for its shadow
    shadow_drop: int = 3


M = Metrics()


@dataclass(frozen=True)
class Type:
    title_px: int = 15        # "CritOverlay"
    heading_px: int = 14      # "Canvas / Controls"
    body_px: int = 12
    descriptor_px: int = 12
    caption_px: int = 11      # SIZE, OPACITY, MARGIN...
    value_px: int = 11
    meta_px: int = 11         # CO / 002


T = Type()


# Panel identification (CO: CritOverlay): the toolbar is CO / 001 and
# the Canvas HUD CO / 002. The panels each one opens are numbered under it
# in the order of their controls; a panel opened from another panel takes
# a third level (Shapes 001.3 opens Fill 001.3.1), and a color picker
# opened for a panel shows that panel's number.
PANEL_IDS = {
    "toolbar": "001",
    "brush": "001.1",
    "eraser": "001.2",
    "shapes": "001.3",
    "critique": "001.4",
    "color": "001.5",
    "prefs": "001.6",
    "library": "003.1",
    "note": "003.2",
    "fill": "001.3.1",
    "text": "001.7",
    "hud": "002",
    "margin": "002.1",
    "backdrop": "002.2",
    "guides": "002.3",
    "analysis": "002.4",
    "export": "002.5",
}


def panel_id(key, prefix=True):
    """'CO / 001.1' (or '001.1' without the prefix) for a panel key."""
    n = PANEL_IDS[key]
    return f"CO / {n}" if prefix else n


def color(value):
    """A palette role ("ink", "active_ink") as the current palette's color;
    anything else (a hex color) as given."""
    if isinstance(value, str) and value in Palette.__dataclass_fields__:
        return getattr(P, value)
    return value


def set_palette(palette):
    """Switch the palette (see refresh_widgets for the live interface)."""
    global P
    P = palette


def resolve(name):
    """The palette name for an appearance: "system" asks Qt for the
    Windows app mode (light when it's unknown, as offscreen)."""
    if name == "system":
        try:
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QGuiApplication
            dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        except Exception:
            dark = False
        return "dark" if dark else "light"
    return name if name in PALETTES else "light"


def use_appearance(name):
    """Set the palette for an appearance name ("system", "light", "dark";
    unknown names get light) and return the palette's name. Widgets built
    afterwards use it; refresh_widgets updates the ones already built."""
    set_palette(PALETTES[resolve(name)])
    return P.name


# -- live switching ---------------------------------------------------------------
# A widget whose look is fixed when it's set (a style sheet, a pixmap) binds
# the code that sets it; refresh_widgets runs every live widget's bindings
# again and repaints. Painters and theme icons read P as they draw, so they
# need nothing more than the repaint.

def bind(widget, apply):
    """Run apply(widget) now and again whenever the palette changes."""
    hooks = getattr(widget, "_theme_hooks", None)
    if hooks is None:
        hooks = widget._theme_hooks = []
    hooks.append(apply)
    apply(widget)
    return widget


def style(widget, *builders):
    """Give `widget` the style sheets the builders make (toolbar_style and
    so on), rebuilt from the palette whenever it changes. Replaces an
    earlier style() on the same widget."""
    widget._theme_style = builders
    if not getattr(widget, "_theme_styled", False):
        widget._theme_styled = True
        bind(widget, lambda w: w.setStyleSheet("".join(b() for b in w._theme_style)))
    else:
        widget.setStyleSheet("".join(b() for b in builders))
    return widget


def refresh_widgets():
    """Bring every live widget to the current palette."""
    from PySide6.QtWidgets import QApplication, QWidget
    for w in QApplication.allWidgets():
        for apply in getattr(w, "_theme_hooks", ()):
            apply(w)
    for w in QApplication.allWidgets():
        QWidget.update(w)  # some views overload update(); repaint the widget itself


# -- style sheets -----------------------------------------------------------------

def toolbar_style(p=None):
    p = p or P
    hover, pressed = p.ink_rgba(p.hover_a), p.ink_rgba(p.pressed_a)
    return f"""
    QFrame#Toolbar, QFrame#Toolbar QWidget {{
        font-family: {FONT_STACK};
        font-size: {T.body_px}px;
        color: {p.ink};
    }}
    QFrame#Toolbar {{
        background: {p.surface};
        border: 1px solid {p.border};
        border-radius: {M.radius_panel}px;
    }}
    QFrame#Toolbar[chrome="true"] {{ background: transparent; border: none; }}
    QToolTip {{
        font-family: {FONT_STACK}; font-size: {T.body_px}px; color: {p.tooltip_ink};
        background: {p.tooltip_bg}; border: 1px solid {p.tooltip_bg}; padding: 4px 6px;
    }}
    QToolButton {{
        color: {p.ink};
        background: transparent;
        border: none;
        border-radius: {M.radius_control}px;
        padding: 5px;
    }}
    QToolButton:hover {{ background: {hover}; }}
    QToolButton:pressed {{ background: {pressed}; }}
    QToolButton:checked {{ background: {p.active}; color: {p.active_ink}; }}
    /* Outranks the panel-wide text color above: text on amber takes the
       ink for amber (the same color in the light palette, not in dark). */
    QFrame#Toolbar QToolButton:checked {{ color: {p.active_ink}; }}
    QToolButton:checked:hover {{ background: {p.active_hover}; }}
    QToolButton:disabled {{ color: {p.ink_disabled}; }}
    QToolButton:checked:disabled {{ background: {p.surface_alt}; }}
    QToolButton#Chip, QToolButton#HudChip {{
        background: {p.surface};
        border: 1px solid {p.border};
        border-radius: {M.radius_chip}px;
        padding: 3px 8px;
        text-align: left;
    }}
    QToolButton#Chip:hover, QToolButton#HudChip:hover {{ background: {p.surface_alt}; border-color: {p.border_strong}; }}
    QToolButton#Chip:pressed, QToolButton#HudChip:pressed {{ background: {p.surface_inset}; }}
    QFrame#Toolbar QToolButton#HudChip {{
        font-size: {T.caption_px}px;
        letter-spacing: 0.3px;
        padding: 3px 6px 3px 6px;
        min-height: {M.chip_height - 8}px;
    }}
    /* On, for a canvas setting (margin, backdrop): neutral, an inset with a
       firmer edge. On, for a view aid (guides, analysis): ChipButton paints
       an amber tile behind the icon, the chip itself stays neutral. */
    QToolButton#HudChip:checked {{ background: transparent; color: {p.ink}; }}
    QFrame#Toolbar QToolButton#HudChip:checked {{ color: {p.ink}; }}
    QToolButton#HudChip:checked:hover {{ background: {hover}; }}
    QFrame#Toolbar QToolButton#HudChip[onstyle="inset"]:checked {{
        background: {p.surface_inset}; border-color: {p.border_strong};
    }}
    QFrame#Toolbar QToolButton#HudChip[onstyle="inset"]:checked:hover {{ background: {p.surface_alt}; }}
    QToolButton#Seg {{ padding: 4px 10px; border: 1px solid {p.border}; border-radius: {M.radius_chip}px; }}
    QToolButton#Seg:checked {{ border-color: {p.active}; }}
    /* Selected (an option of the current tool) is quieter than active
       (the tool itself, amber): an inset with a hairline. */
    QFrame#Toolbar QWidget#Props QToolButton:checked {{
        background: {p.surface_inset}; color: {p.ink}; border: 1px solid {p.border_strong};
    }}
    QFrame#Toolbar QWidget#Props QToolButton:checked:hover {{ background: {p.surface_alt}; }}
    /* The critique tools in the properties row are tools: active in Sage. */
    QFrame#Toolbar QWidget#Props QToolButton#PropsTool:checked {{
        background: {p.active}; color: {p.active_ink}; border: none;
    }}
    QFrame#Toolbar QWidget#Props QToolButton#PropsTool:checked:hover {{ background: {p.active_hover}; }}
    QToolButton#Swatch {{ padding: 3px; }}
    QToolButton#Tile {{ padding: 6px; border-radius: {M.radius_control + 2}px; }}
    QToolButton#Link {{ color: {p.ink_muted}; padding: 3px 6px; }}
    QToolButton#Disclosure {{ color: {p.ink_muted}; padding: 4px 2px; font-weight: 600; }}
    QFrame#Toolbar QToolButton#Disclosure:checked {{ background: transparent; color: {p.ink}; }}
    QToolButton#Disclosure:hover {{ background: {hover}; }}
    QFrame#Toolbar QLabel#SliderCaption, QFrame#Toolbar QLabel#MenuHeading {{
        color: {p.ink_subtle};
        font-size: 10px;
        font-weight: 600;
        letter-spacing: 1px;
        padding: 2px 4px;
    }}
    QFrame#Toolbar QLabel#SliderValue {{ color: {p.ink_muted}; font-size: {T.value_px}px; min-width: 32px;
                                         font-family: {MONO_STACK}; }}
    QFrame#Toolbar QLabel#HudCaption {{ color: {p.ink_muted}; font-size: {T.caption_px}px; font-weight: 600; padding: 0 8px; }}
    QFrame#Toolbar QLabel#Hint {{ color: {p.ink_muted}; font-size: {T.body_px}px; padding: 0 6px; }}
    QFrame#Toolbar QLabel#BrandTitle {{ font-size: {T.title_px}px; font-weight: 600; color: {p.ink}; }}
    QFrame#Toolbar QLabel#BrandDescriptor {{ font-size: {T.descriptor_px}px; color: {p.ink}; }}
    QFrame#Toolbar QLabel#HudHeading {{ font-size: {T.heading_px}px; font-weight: 600; color: {p.ink}; }}
    QFrame#Toolbar QLabel#HudMeta {{ font-size: {T.meta_px}px; color: {p.ink_muted}; letter-spacing: 0.3px;
                                     font-family: {MONO_STACK}; }}
    QFrame#Toolbar QLabel#BrandMeta {{ font-size: {T.meta_px - 1}px; color: {p.ink_subtle}; letter-spacing: 0.3px;
                                       font-family: {MONO_STACK}; }}
    QWidget#PanelHeader QLabel#PanelTitle {{ font-size: {T.heading_px}px; font-weight: 600; color: {p.ink}; }}
    QWidget#PanelHeader[level="compact"] QLabel#PanelTitle {{ font-size: {T.body_px + 1}px; }}
    QWidget#PanelHeader QLabel#PanelDescriptor {{ font-size: {T.caption_px}px; color: {p.ink_muted}; }}
    QWidget#PanelHeader QLabel#PanelMeta {{ font-size: {T.meta_px - 1}px; color: {p.ink_subtle}; letter-spacing: 0.3px;
                                            font-family: {MONO_STACK}; }}
    QWidget#PanelHeader QLabel#PanelCaption {{
        color: {p.ink_subtle}; font-size: 10px; font-weight: 600; letter-spacing: 1px;
    }}
    QFrame#Sep {{ background: {p.border}; }}
    QFrame#Rule {{ background: {p.border}; }}
    QSlider {{ min-height: 24px; }}
    QSlider::groove:horizontal {{ height: 3px; background: {p.track}; border-radius: 1px; }}
    QSlider::sub-page:horizontal {{ background: {p.ink}; border-radius: 1px; }}
    QSlider::handle:horizontal {{
        width: 11px; height: 11px; margin: -4px 0; border-radius: 5px; background: {p.ink};
    }}
    QSlider::sub-page:horizontal:disabled {{ background: {p.ink_disabled}; }}
    QSlider::handle:horizontal:disabled {{ background: {p.ink_disabled}; }}
    QLabel#SliderCaption:disabled, QLabel#SliderValue:disabled {{ color: {p.ink_disabled}; }}
"""


def menu_style(p=None):
    p = p or P
    hover = p.ink_rgba(p.hover_a)
    return f"""
    QPushButton#MenuRow {{
        color: {p.ink};
        background: transparent;
        border: none;
        border-radius: {M.radius_chip}px;
        padding: 6px 10px;
        text-align: left;
    }}
    QPushButton#MenuRow:hover {{ background: {hover}; }}
    QPushButton#MenuRow:checked {{ background: {p.active}; color: {p.active_ink}; }}
    QPushButton#MenuRow:disabled {{ color: {p.ink_disabled}; }}
    /* Rows with a check box or radio dot show their state with it alone. */
    QPushButton#MenuRow[indicator="true"]:checked {{ background: transparent; color: {p.ink}; }}
    QPushButton#MenuRow[indicator="true"]:checked:hover {{ background: {hover}; }}
    QPushButton#MenuRow[sub="true"] {{ padding-left: 34px; color: {p.ink_muted}; }}
    /* A foldable group heading in a list (the Crit Library's disciplines). */
    QPushButton#MenuRow[heading="true"] {{ color: {p.ink_muted}; padding: 4px 10px; }}
"""


def scroll_style(p=None):
    """A list that scrolls inside a panel: the panel's surface and a slim
    bar. Set on the QScrollArea itself (theme.style): a panel's own sheet
    doesn't reach its scroll bars."""
    p = p or P
    return f"""
    QScrollArea {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; border: none; width: 8px; margin: 0; }}
    QScrollBar::handle:vertical {{
        background: {p.border_strong}; border-radius: 3px; min-height: 24px; margin: 0 2px;
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: none; height: 0;
    }}
"""


def field_style(p=None):
    p = p or P
    hover = p.ink_rgba(p.hover_a)
    return f"""
    QAbstractSpinBox, QLineEdit, QPlainTextEdit {{
        color: {p.ink};
        background: {p.surface};
        border: 1px solid {p.border};
        border-radius: {M.radius_chip}px;
        padding: 2px 6px;
        min-height: 22px;
        selection-background-color: {p.active};
        selection-color: {p.active_ink};
    }}
    QAbstractSpinBox:focus, QLineEdit:focus, QPlainTextEdit:focus {{ border: 1px solid {p.focus}; }}
    QComboBox {{ color: {p.ink}; background: {p.surface}; border: 1px solid {p.border};
                border-radius: {M.radius_chip}px; padding: 3px 8px; min-width: 120px; min-height: 22px; }}
    QComboBox:hover {{ border-color: {p.border_strong}; }}
    QComboBox QAbstractItemView {{ color: {p.ink}; background: {p.surface};
                                   selection-background-color: {p.active}; selection-color: {p.active_ink}; }}
    /* The typography panel's More fonts list: rows in their own face. */
    QListWidget#FontList {{ background: {p.surface}; border: 1px solid {p.border}; border-radius: {M.radius_chip}px;
                            padding: 3px; outline: 0; }}
    QListWidget#FontList::item {{ min-height: 24px; padding: 0 6px; border-radius: {M.radius_chip}px; color: {p.ink}; }}
    QListWidget#FontList::item:hover {{ background: {hover}; }}
    QListWidget#FontList::item:selected {{ background: {p.surface_inset}; color: {p.ink}; }}
"""


def qmenu_style(p=None):
    """Native QMenus (the tray menu) in the chrome's language."""
    p = p or P
    return f"""
    QMenu {{
        font-family: {FONT_STACK};
        font-size: {T.body_px}px;
        color: {p.ink};
        background: {p.surface};
        border: 1px solid {p.border};
        border-radius: {M.radius_control}px;
        padding: 5px;
    }}
    QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: {M.radius_chip}px; background: transparent; }}
    QMenu::item:selected {{ background: {p.ink_rgba(p.hover_a)}; color: {p.ink}; }}
    QMenu::item:disabled {{ color: {p.ink_disabled}; }}
    QMenu::separator {{ height: 1px; background: {p.border}; margin: 4px 6px; }}
    QMenu::indicator {{ width: 14px; height: 14px; margin-left: 4px; }}
"""


def toast_style(p=None):
    p = p or P
    return f"""
    QLabel {{
        font-family: {FONT_STACK};
        font-size: {T.body_px}px;
        color: {p.tooltip_ink};
        background: {p.tooltip_bg};
        border: none;
        border-radius: {M.radius_chip}px;
        padding: 6px 10px;
    }}
"""


def badge_style(p=None):
    p = p or P
    return f"""
    QLabel {{
        font-family: {FONT_STACK};
        color: {p.ink};
        background: {p.surface};
        border: 1px solid {p.accent};
        border-radius: 14px;
        padding: 7px 14px;
        font-weight: 600;
    }}
    QLabel:hover {{ background: {p.surface_alt}; }}
"""


# -- decorative painting --------------------------------------------------------

def paint_hatch(painter, rect, color=None, step=None, width=1.0):
    """Diagonal hatch strokes ('/') filling `rect`: the technical rule from
    the reference, used as a separator and as header fill."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QPainter, QPen
    rect = QRectF(rect)
    if rect.width() <= 0 or rect.height() <= 0:
        return
    step = step or M.hatch_step
    run = rect.height() * M.hatch_slant
    painter.save()
    painter.setClipRect(rect)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor(color or P.hatch), width)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    painter.setPen(pen)
    x = rect.left() - run
    while x < rect.right() + run:
        painter.drawLine(QPointF(x, rect.bottom()), QPointF(x + run, rect.top()))
        x += step
    painter.restore()


def paint_dot_rule(painter, rect, color=None, step=4.0, radius=0.9, vertical=False):
    """A row (or column) of small dots: the separator of the Technical
    Instrument design, where the first redesign used diagonal hatch."""
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QPainter
    rect = QRectF(rect)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color or P.border_strong))
    if vertical:
        x, y = rect.center().x(), rect.top() + radius
        while y <= rect.bottom() - radius:
            painter.drawEllipse(QPointF(x, y), radius, radius)
            y += step
    else:
        x, y = rect.left() + radius, rect.center().y()
        while x <= rect.right() - radius:
            painter.drawEllipse(QPointF(x, y), radius, radius)
            x += step
    painter.restore()


def chrome_path(body, radius, tab=None):
    """The outline of a panel body, with an optional drag tab (QRectF) rising
    from its top edge."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainterPath
    path = QPainterPath()
    path.addRoundedRect(body, radius, radius)
    if tab is not None:
        t = QPainterPath()
        r = min(radius, tab.height())
        # rounded top corners, square bottom (merges into the body)
        t.addRoundedRect(QRectF(tab.left(), tab.top(), tab.width(), tab.height() + r * 2), r, r)
        path = path.united(t)
    return path.simplified()


def paint_chrome(painter, body, tab=None, p=None, radius=None):
    """A floating panel: soft shadow, warm surface, hairline edge."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QPainter, QPen
    p = p or P
    radius = M.radius_panel if radius is None else radius
    body = QRectF(body)
    path = chrome_path(body, radius, tab)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    # Shadow: a few widening, fading copies, offset down. Cheap and crisp
    # at any scale (no QGraphicsEffect on a widget with children).
    painter.setPen(Qt.PenStyle.NoPen)
    base = QColor(p.shadow)
    for i, a in enumerate((26, 16, 10, 6)):
        grow = 0.5 + i * 1.25
        base.setAlpha(min(255, round(a * p.shadow_scale)))
        painter.setBrush(base)
        painter.drawPath(chrome_path(body.adjusted(-grow, -grow + M.shadow_drop, grow, grow + M.shadow_drop),
                                     radius + grow, None))
    painter.setBrush(QColor(p.surface))
    painter.setPen(QPen(QColor(p.border), 1))
    painter.drawPath(path)
    painter.restore()


# -- the halftone mark -------------------------------------------------------------

_LOGO_VIEW = (0, 0, 184, 176)
# The HUD's mark is the top three rows of the same artwork.
_MARK_VIEW = (0, 0, 184, 88)
_logo_cache = {}


def _logo_svg(color):
    svg = LOGO_SVG.read_text(encoding="utf-8")
    return svg.replace("#252525", color)


def logo_pixmap(height, dpr=1.0, color=None, mark=False):
    """The supplied CritOverlay logo (or, with mark=True, its top rows as a
    wide mark) at `height` logical px. Rendered from the original SVG."""
    from PySide6.QtCore import QByteArray, QRectF, Qt
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer
    color = color or P.ink
    view = _MARK_VIEW if mark else _LOGO_VIEW
    key = (height, dpr, color, mark)
    pm = _logo_cache.get(key)
    if pm is not None:
        return pm
    width = height * view[2] / view[3]
    pm = QPixmap(max(1, round(width * dpr)), max(1, round(height * dpr)))
    pm.fill(Qt.GlobalColor.transparent)
    try:
        renderer = QSvgRenderer(QByteArray(_logo_svg(color).encode("utf-8")))
        renderer.setViewBox(QRectF(*view))
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        renderer.render(painter)
        painter.end()
    except OSError:
        pass
    pm.setDevicePixelRatio(dpr)
    _logo_cache[key] = pm
    return pm


def logo_size(height, mark=False):
    view = _MARK_VIEW if mark else _LOGO_VIEW
    return round(height * view[2] / view[3]), height
