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


def mix(a, b, t):
    """`t` of the way from color a to color b."""
    ca, cb = _rgb(a), _rgb(b)
    return "#%02X%02X%02X" % tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def luminance(h):
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in _rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def on(color, dark, light):
    """The better-reading of `dark` and `light` on `color`."""
    return dark if contrast(color, dark) >= contrast(color, light) else light


def _step(t, d):
    i = palettes.TONES.index(t) + d
    return palettes.TONES[max(0, min(len(palettes.TONES) - 1, i))]


def light(name, surface, ink, accent, accent_tone):
    s = lambda t: tone(surface, t)  # noqa: E731
    i = lambda t: tone(ink, t)  # noqa: E731
    a = tone(accent, accent_tone)
    return replace(
        theme.LIGHT, name=name,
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
        theme.DARK, name=name,
        surface=s(900), surface_alt=mix(s(900), s(800), 0.3), surface_inset=mix(s(900), "#000000", 0.3),
        border=mix(s(900), s(800), 0.6), border_strong=mix(s(800), s(700), 0.5), hatch=mix(s(800), s(700), 0.4),
        ink=i(100), ink_muted=i(400), ink_subtle=i(500), ink_disabled=mix(s(800), s(700), 0.6),
        active=a, active_hover=tone(accent, _step(accent_tone, -1)), active_ink=on(a, s(900), i(50)),
        track=s(700), focus=a,
        tooltip_bg=mix(s(900), s(800), 0.75), tooltip_ink=i(50))


# (key, title, note, palette). The approved themes come first as baselines.
STUDIES = (
    ("light", "Approved light", "Current production theme", theme.LIGHT),
    ("dark", "Approved dark", "Current production theme", theme.DARK),
    ("a-light", "A  Paper / Graphite / Amber", "Warm neutral, restrained amber",
     light("a-light", "PAPER", "GRAPHITE", "AMBER", 300)),
    ("a-dark", "A  Paper / Graphite / Amber", "Dark interpretation", dark("a-dark", "GRAPHITE", "PAPER", "AMBER", 400)),
    ("b-light", "B  Stone / Graphite / Coral", "Warmer, editorial",
     light("b-light", "STONE", "GRAPHITE", "CORAL", 500)),
    ("b-dark", "B  Stone / Graphite / Coral", "Dark interpretation", dark("b-dark", "STONE", "STONE", "CORAL", 400)),
    ("c-light", "C  Paper / Slate / Indigo", "Cool, professional",
     light("c-light", "PAPER", "SLATE", "INDIGO", 600)),
    ("c-dark", "C  Paper / Slate / Indigo", "Dark interpretation", dark("c-dark", "SLATE", "SLATE", "INDIGO", 400)),
    ("d-dark", "D  Graphite / Stone / Sage", "Deep neutral, muted green",
     dark("d-dark", "GRAPHITE", "STONE", "SAGE", 400)),
    ("d-light", "D  Graphite / Stone / Sage", "Light interpretation", light("d-light", "STONE", "GRAPHITE", "SAGE", 500)),
    ("e-dark", "E  Slate / Paper / Sky", "Graphite-blue, subtle sky",
     dark("e-dark", "SLATE", "PAPER", "SKY", 400)),
    ("e-light", "E  Slate / Paper / Sky", "Light interpretation", light("e-light", "SLATE", "SLATE", "SKY", 500)),
)
BY_KEY = {k: (title, note, p) for k, title, note, p in STUDIES}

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
