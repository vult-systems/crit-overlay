"""Interface color studies built from the curated palettes (lab only).

Each study maps palette tones onto theme.Palette's semantic roles with the
same rules the approved themes follow: a light surface family steps 50 /
100 / 200 for surface, hover and inset, borders and hatch at 200-300, ink
900 down to 300 for text levels; dark ones mirror that from 900. Where the
ramps are too coarse (the step from 900 to 800 is large), tones are mixed.
The text on an accent is whichever of the study's darkest and lightest
neutrals reads better on it (WCAG contrast).

Nothing here is used by the app: a study is applied with theme.set_palette
in the lab's own process and never saved (the lab's settings are a
temporary file).
"""

from dataclasses import fields, replace

from crit_overlay import palettes, theme

F = palettes.BY_NAME


def tone(family, t):
    return F[family].tone(t)


mix, luminance, contrast, on = palettes.mix, palettes.luminance, palettes.contrast, palettes.on


def _step(t, d):
    i = palettes.TONES.index(t) + d
    return palettes.TONES[max(0, min(len(palettes.TONES) - 1, i))]


def light(name, surface, ink, accent, accent_tone):
    s = lambda t: tone(surface, t)  # noqa: E731
    i = lambda t: tone(ink, t)  # noqa: E731
    a = tone(accent, accent_tone)
    return replace(
        theme.CLASSIC_LIGHT, name=name,
        surface=s(50), surface_alt=s(100), surface_inset=s(200),
        border=s(200), border_strong=s(300), hatch=s(300),
        ink=i(900), ink_muted=i(700), ink_subtle=i(500), ink_disabled=i(300),
        active=a, active_hover=tone(accent, _step(accent_tone, -1)), active_ink=on(a, i(900), s(50)),
        track=s(500), focus=tone(accent, _step(accent_tone, 1)),
        tooltip_bg=i(900), tooltip_ink=s(50))


def dark(name, surface, ink, accent, accent_tone):
    s = lambda t: tone(surface, t)  # noqa: E731
    i = lambda t: tone(ink, t)  # noqa: E731
    a = tone(accent, accent_tone)
    return replace(
        theme.CLASSIC_DARK, name=name,
        surface=s(900), surface_alt=mix(s(900), s(800), 0.3), surface_inset=mix(s(900), "#000000", 0.3),
        border=mix(s(900), s(800), 0.6), border_strong=mix(s(800), s(700), 0.5), hatch=mix(s(800), s(700), 0.4),
        ink=i(100), ink_muted=i(400), ink_subtle=i(500), ink_disabled=mix(s(800), s(700), 0.6),
        active=a, active_hover=tone(accent, _step(accent_tone, -1)), active_ink=on(a, s(900), i(50)),
        track=s(700), focus=a,
        tooltip_bg=mix(s(900), s(800), 0.75), tooltip_ink=i(50))


# (key, title, note, palette). The production themes (Study D since it was
# approved) and the first redesign's themes come first as baselines.
STUDIES = (
    ("light", "Production light", "D  Graphite / Stone / Sage", theme.LIGHT),
    ("dark", "Production dark", "D  Graphite / Stone / Sage", theme.DARK),
    ("classic-light", "Previous light", "First redesign, amber", theme.CLASSIC_LIGHT),
    ("classic-dark", "Previous dark", "First redesign, amber", theme.CLASSIC_DARK),
    ("a-light", "A  Paper / Graphite / Amber", "Warm neutral, restrained amber",
     light("a-light", "PAPER", "GRAPHITE", "AMBER", 300)),
    ("a-dark", "A  Paper / Graphite / Amber", "Dark interpretation", dark("a-dark", "GRAPHITE", "PAPER", "AMBER", 400)),
    ("b-light", "B  Stone / Graphite / Coral", "Warmer, editorial",
     light("b-light", "STONE", "GRAPHITE", "CORAL", 500)),
    ("b-dark", "B  Stone / Graphite / Coral", "Dark interpretation", dark("b-dark", "STONE", "STONE", "CORAL", 400)),
    ("c-light", "C  Paper / Slate / Indigo", "Cool, professional",
     light("c-light", "PAPER", "SLATE", "INDIGO", 600)),
    ("c-dark", "C  Paper / Slate / Indigo", "Dark interpretation", dark("c-dark", "SLATE", "SLATE", "INDIGO", 400)),
    ("e-dark", "E  Slate / Paper / Sky", "Graphite-blue, subtle sky",
     dark("e-dark", "SLATE", "PAPER", "SKY", 400)),
    ("e-light", "E  Slate / Paper / Sky", "Light interpretation", light("e-light", "SLATE", "SLATE", "SKY", 500)),
)
BY_KEY = {k: (title, note, p) for k, title, note, p in STUDIES}

# The study being previewed (its key), or None for the approved theme. Set by
# the Palette studies page; kept across a lab reload (--study).
current = None


def variants(palette=None, key=None):
    """(light, dark): the two variants of the palette family in use, for
    pages that show both side by side. `palette` (theme.P by default, role
    overrides included) takes its own slot; the other slot is its family's
    other variant, with the same accent if the accent was overridden."""
    palette = palette or theme.P
    key = current if key is None else key
    if key in (None, "light", "dark"):
        pair = ("light", "dark")
    else:
        family = key.rsplit("-", 1)[0]
        pair = (f"{family}-light", f"{family}-dark")
    if pair[0] not in BY_KEY or pair[1] not in BY_KEY:
        pair = ("light", "dark")
    light, dark = BY_KEY[pair[0]][2], BY_KEY[pair[1]][2]
    slot = 1 if luminance(palette.surface) < 0.2 else 0
    base = (light, dark)[slot]
    other = (dark, light)[slot]
    if palette.active.lower() != base.active.lower():
        other = override(other, "active", palette.active)
    return (palette, other) if slot == 0 else (other, palette)


# Roles the lab lets you override, and what follows each.
ROLES = ("surface", "ink", "border", "active")


def override(palette, role, color):
    """`palette` with one role changed; an accent also re-picks its text."""
    p = replace(palette, **{role: color})
    if role == "active":
        p = replace(p, active_hover=mix(color, "#FFFFFF", 0.15), focus=color,
                    active_ink=on(color, min((p.ink, p.surface), key=luminance),
                                  max((p.ink, p.surface), key=luminance)))
    return p


def as_code(palette):
    """The palette as a theme.py Palette definition, to copy."""
    lines = [f"{palette.name.upper().replace('-', '_')} = Palette("]
    for f in fields(palette):
        v = getattr(palette, f.name)
        lines.append(f"    {f.name}={v!r},")
    lines.append(")")
    return "\n".join(lines)
