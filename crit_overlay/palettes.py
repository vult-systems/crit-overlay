"""The curated color palettes: ten families of ten tones each.

The single source for the annotation presets in the color picker and for
the interface color studies in the UI Lab. Annotation colors come from
here and never follow the interface theme.

Palette reference: https://x.com/volkanakielle/status/2127090722142892328

Stdlib only, like theme.py.
"""

from dataclasses import dataclass

TONES = (50, 100, 200, 300, 400, 500, 600, 700, 800, 900)


@dataclass(frozen=True)
class Family:
    name: str
    role: str
    signature: int
    colors: tuple   # one HEX per tone, in TONES order

    def tone(self, tone):
        return self.colors[TONES.index(tone)]

    @property
    def signature_color(self):
        return self.tone(self.signature)

    def label(self, tone):
        """'Coral 500 · #E2664B', for tooltips."""
        return f"{self.name.capitalize()} {tone}  ·  {self.tone(tone)}"


FAMILIES = (
    Family("PAPER", "Canvas", 50, (
        "#F3F1EC", "#EDEBE6", "#D9D7D2", "#BFBDB9", "#A3A19D", "#888681", "#6D6C67", "#54524E", "#3C3A36", "#252420")),
    Family("STONE", "Surface", 200, (
        "#FBF6ED", "#EFEBE2", "#DAD6CD", "#C1BDB5", "#A5A199", "#89867E", "#6F6B63", "#56524B", "#3D3A33", "#27241D")),
    Family("SLATE", "Muted", 600, (
        "#F3F7FE", "#E7EBF3", "#D3D8E0", "#B9BEC6", "#9DA2A9", "#82868E", "#6B6F76", "#4F5359", "#373B41", "#21242A")),
    Family("GRAPHITE", "Ink", 900, (
        "#F8F7F4", "#ECEBE8", "#D9D7D4", "#BFBDBB", "#A3A19F", "#878683", "#6D6C69", "#535250", "#3B3A38", "#1F1E1C")),
    Family("INDIGO", "Primary", 600, (
        "#F4F7FF", "#E4EBFE", "#C9D6FE", "#A5BBFF", "#7E9AFF", "#5B78FA", "#3A4FD1", "#3245AC", "#202E84", "#10175F")),
    Family("SKY", "Information", 500, (
        "#F0F8FE", "#DBEEFE", "#B5DDFF", "#8EC4F1", "#6BA8D9", "#4C93C9", "#3071A1", "#1E5780", "#0A3E60", "#01263F")),
    Family("CORAL", "Accent", 500, (
        "#FFF4F1", "#FFE4DE", "#FEC9BD", "#FFA28C", "#EC7E65", "#E2664B", "#B1432C", "#8D2E1A", "#6A1A08", "#470A01")),
    Family("AMBER", "Warning", 400, (
        "#FFF5E8", "#FFE7C7", "#FCD090", "#E5B46C", "#E0A23A", "#B27901", "#906102", "#6F4A03", "#503400", "#332001")),
    Family("SAGE", "Success", 500, (
        "#EBFDE8", "#DEF2DB", "#CADFC6", "#AEC5AB", "#90AA8D", "#6E8A6A", "#5B7457", "#445941", "#2E402C", "#1A2818")),
    Family("CRIMSON", "Danger", 600, (
        "#FEF4F3", "#FFE4E1", "#FFC8C3", "#FFA099", "#F17771", "#D95450", "#C23B3B", "#912727", "#6D1216", "#4A0107")),
)
BY_NAME = {f.name: f for f in FAMILIES}


def get(family, tone):
    """The HEX for ("CORAL", 500)."""
    return BY_NAME[family.upper()].tone(tone)


def find(hex_color):
    """(family, tone) for a palette HEX, or None."""
    h = hex_color.upper()
    for f in FAMILIES:
        for tone, c in zip(TONES, f.colors):
            if c == h:
                return f, tone
    return None


# The picker's presets: each family's signature, then pure white and black.
SIGNATURES = tuple((f, f.signature) for f in FAMILIES)
BASICS = (("White", "#FFFFFF"), ("Black", "#000000"))
