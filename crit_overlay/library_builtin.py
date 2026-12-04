"""The Crit Library's built-in entries, in the same format as a user's
library file (see library.py). Users can duplicate and edit any of them;
an edited built-in is saved to the user's own file and stands in for it.

Proportion is a few live instruments rather than many fixed canons: a
span (ticks or a rod), a frame and heads tall, each with divisions the
user drags onto the art, adds and removes, and optional landmark names.
The starting points below are just that; a configuration fitted to a
character is saved as the user's own preset.

LEGACY_PROPORTIONS keeps format 1's fixed proportions: not offered any
more, but still read from older library files (converted to divisions on
load; the tests and the UI Lab studies use them).

Notes are the feedback that comes up in critique again and again, written
so the reasoning travels with the note: in the margin legend of an export,
the explanation is all the artist has.
"""

from .library import equal


def _even(n):
    return [i / n for i in range(1, n)]


def _canon(eid, name, heads, marks, body, tags=()):
    whole = int(heads)
    segments = equal(whole) + ([heads - whole] if heads > whole else [])
    return {"id": eid, "kind": "proportion", "name": name, "discipline": "anatomy", "layout": "span",
            "segments": segments, "unit": "head", "marks": [{"at": at, "label": label} for at, label in marks],
            "body": body, "tags": ["figure", "canon", *tags]}


def _split(eid, name, segments, body, discipline="composition", unit="", marks=(), tags=()):
    return {"id": eid, "kind": "proportion", "name": name, "discipline": discipline, "layout": "span",
            "segments": list(segments), "unit": unit, "marks": [{"at": a, "label": t} for a, t in marks],
            "body": body, "tags": list(tags)}


def _frame(eid, name, segments, across, body, discipline="composition", tags=()):
    return {"id": eid, "kind": "proportion", "name": name, "discipline": discipline, "layout": "frame",
            "segments": list(segments), "across": list(across), "body": body, "tags": list(tags)}


LEGACY_PROPORTIONS = [
    _canon("figure-8", "Idealized figure, 8 heads", 8,
           ((1, "Chin"), (2, "Nipples"), (3, "Navel"), (4, "Crotch"), (5, "Mid-thigh"), (6, "Knee"),
            (7, "Mid-calf"), (8, "Soles")),
           "The fashion and illustration standard: the crotch at half the height, the knee at six heads."),
    _canon("figure-7-5", "Realistic figure, 7.5 heads", 7.5,
           ((1, "Chin"), (2, "Nipples"), (3, "Navel"), (3.75, "Crotch"), (5.5, "Knee"), (7.5, "Soles")),
           "Closer to an average adult. Use it for grounded characters and for checking scans and references.",
           ("realistic",)),
    _canon("figure-8-5", "Heroic figure, 8.5 heads", 8.5,
           ((1, "Chin"), (2, "Nipples"), (3, "Navel"), (4.25, "Crotch"), (6.25, "Knee"), (8.5, "Soles")),
           "Longer legs and a smaller head for heroic or stylized realism.", ("heroic",)),
    _canon("figure-6", "Stylized figure, 6 heads", 6,
           ((1, "Chin"), (2, "Chest"), (3, "Crotch"), (4.5, "Knee"), (6, "Soles")),
           "A larger head for animated and appealing characters.", ("stylized",)),
    _canon("figure-3", "Chibi, 3 heads", 3,
           ((1, "Chin"), (2, "Crotch"), (3, "Soles")),
           "Super-deformed proportions: the head as large as the torso or the legs.", ("stylized", "chibi")),
    _split("head-loomis", "Head, eye line at half", (1, 1),
           "From the top of the skull to the chin, the eyes sit at half the height. Most beginners place them "
           "too high.", discipline="anatomy", marks=((0, "Crown"), (1, "Eyes"), (2, "Chin")), tags=("head", "face")),
    _split("face-thirds", "Face in thirds", (1, 1, 1),
           "Hairline to brow, brow to the base of the nose, nose to chin: three roughly equal parts.",
           discipline="anatomy", marks=((0, "Hairline"), (1, "Brow"), (2, "Nose"), (3, "Chin")),
           tags=("head", "face")),
    _split("face-fifths", "Face in fifths", equal(5),
           "Across the face at the eyes: five eye widths, with one eye width between the eyes.",
           discipline="anatomy", unit="eye", tags=("head", "face", "eyes")),
    _split("halves", "Halves", (1, 1), "Divide any span in two."),
    _split("thirds", "Thirds", (1, 1, 1), "Divide any span in three."),
    _split("quarters", "Quarters", equal(4), "Divide any span in four."),
    _split("equal", "Equal parts", equal(5),
           "Any number of equal parts. Change the count to measure anything against a unit you choose.",
           discipline="general"),
    _split("golden-split", "Golden ratio", (1.618, 1),
           "Divide a span at 1 : 1.618, the golden section.", tags=("golden",)),
    _split("scale-metric", "Scale bar, 10 parts", equal(10),
           "Fit the span to something of known size (a 1 m crate, a 2 m door, a 1.8 m figure) and read other "
           "parts of the model against it.", discipline="modeling", unit="tenth", tags=("scale", "units")),
    _frame("frame-thirds", "Thirds frame", (1, 1, 1), (1, 1, 1),
           "A box fitted around a subject and divided in thirds both ways, for an object's own proportions.",
           tags=("grid",)),
    _frame("frame-golden", "Golden frame", (1.618, 1), (1, 1.618),
           "A box fitted around a subject, divided at the golden section both ways.", tags=("golden", "grid")),
    _frame("frame-grid", "Grid frame", equal(4), equal(4),
           "A box divided into equal cells, to compare the sizes of parts or copy proportions from a "
           "reference.", discipline="general", tags=("grid",)),
]


def _note(eid, code, discipline, name, body, tags=()):
    return {"id": eid, "kind": "note", "code": code, "discipline": discipline, "name": name, "body": body,
            "glyph": discipline, "tags": list(tags)}


NOTES = [
    # Anatomy
    _note("an-gesture", "AN-01", "anatomy", "Find the gesture",
          "The pose reads stiff. Find the line of action through the spine and commit to it before refining "
          "forms, then let the details follow that curve.", ("pose", "gesture")),
    _note("an-balance", "AN-02", "anatomy", "Weight and balance",
          "The figure looks like it would tip over. Drop a plumb line from the pit of the neck: in a standing "
          "pose it lands over the foot that carries the weight, or between the feet.", ("pose", "weight")),
    _note("an-landmarks", "AN-03", "anatomy", "Show the bony landmarks",
          "Clavicles, elbows, wrists, the iliac crest and the knees sit close to the surface. Let them break the "
          "contour and the shading so the form has a skeleton under it.", ("structure",)),
    _note("an-proportion", "AN-04", "anatomy", "Check the proportions",
          "Measure in head heights against the canon you are working in. Departures are fine when they are a "
          "design decision; here they read as accidents.", ("proportion",)),
    _note("an-extremities", "AN-05", "anatomy", "Hands and feet are too small",
          "A hand covers most of the face, chin to hairline; a foot is about as long as the forearm. Undersized "
          "extremities make a figure look weak and unfinished.", ("hands", "feet")),
    _note("an-overlap", "AN-06", "anatomy", "Use overlap for depth",
          "Where one form passes in front of another, let its contour overlap and cut into the one behind. "
          "Continuous outlines flatten the figure.", ("form", "depth")),
    # Character design
    _note("ch-shape-language", "CH-01", "character", "Shape language",
          "Round shapes read friendly, squares sturdy, triangles dangerous. Pick the one this character is and "
          "let it lead the silhouette, the costume and the props.", ("shapes", "appeal")),
    _note("ch-contrast", "CH-02", "character", "Big against small",
          "Every part is about the same size. Contrast a big mass with small details (a large torso, small "
          "hands; a big hat, a narrow face) so the design has rhythm and appeal.", ("proportion", "appeal")),
    _note("ch-read", "CH-03", "character", "Who is this?",
          "The design should say who they are, what they do and where they come from before anything is "
          "explained. Choose two or three details that tell it and drop the rest.", ("story",)),
    _note("ch-value-groups", "CH-04", "character", "Group the values",
          "Costume, skin and hair all sit at similar values, so the character reads as one mass. Group them "
          "into two or three clear value areas.", ("value",)),
    _note("ch-exaggerate", "CH-05", "character", "Push it further",
          "The stylization is halfway: too far from life to be real, not far enough to be a choice. Exaggerate "
          "the defining features and commit.", ("stylization", "exaggeration")),
    # Box modeling
    _note("md-silhouette", "MD-01", "modeling", "Silhouette reads weak",
          "Fill the model in solid black. If you can't tell what it is or what it does at thumbnail size, push "
          "the big shapes before adding any more detail.", ("silhouette", "shape")),
    _note("md-shape-hierarchy", "MD-02", "modeling", "Big, medium, small",
          "Primary forms carry the read, secondary forms support them, small details come last. Here the "
          "detail is spread evenly; cluster it and leave rest areas so it has something to contrast with.",
          ("shape", "detail")),
    _note("md-bevels", "MD-03", "modeling", "Edges need to catch light",
          "Razor-sharp edges vanish in lighting and look CG. A bevel or support loops let an edge hold a "
          "highlight and describe the form.", ("bevel", "edges", "hard surface")),
    _note("md-scale", "MD-04", "modeling", "Check the scale",
          "Compare against something of known size: a 1.8 m figure, a door, a hand. Handles, bolts, panel "
          "lines and thickness give the real scale away when they are wrong.", ("scale",)),
    _note("md-function", "MD-05", "modeling", "How is it built?",
          "Show how the object is made and how it works: seams, fasteners, hinges, material thickness, where "
          "parts join. A believable construction sells the design.", ("design", "hard surface")),
    _note("md-topology", "MD-06", "modeling", "Topology follows form",
          "Edge flow should follow the form and the way it deforms: loops around the eyes, mouth and joints, "
          "even quads where it bends, density where the silhouette curves.", ("topology", "deformation")),
    _note("md-blockout", "MD-07", "modeling", "Block out first",
          "Settle the big shapes with simple primitives at low resolution, check them from every angle and "
          "against the concept, and only then add edges.", ("blockout",)),
    _note("md-quads", "MD-08", "modeling", "Even quads on curved surfaces",
          "N-gons and long thin faces pinch and shade badly where the surface curves or subdivides. Keep quads "
          "even there; triangles and n-gons are fine on flat areas.", ("topology", "subdivision")),
    _note("md-poles", "MD-09", "modeling", "Place the poles",
          "Poles (vertices with three or five edges) disturb shading and deformation. Move them to flat areas "
          "away from joints and highlights.", ("topology",)),
    # Sculpting
    _note("sc-big-forms", "SC-01", "sculpting", "Big forms before detail",
          "Detail is going in before the primary forms are right. Stay at low subdivision until the masses, "
          "proportions and gesture hold up from every angle.", ("forms", "blockout")),
    _note("sc-planes", "SC-02", "sculpting", "Find the planes",
          "The forms read soft and blobby. Find where the planes change (front, side, top) and sharpen those "
          "turns before smoothing them back.", ("planes",)),
    _note("sc-tissue", "SC-03", "sculpting", "Bone, muscle and fat",
          "Hard, firm and soft tissue all read the same. Keep bone sharp and close to the surface, muscle "
          "firm and directional, fat soft and heavy with gravity.", ("anatomy", "surface")),
    _note("sc-gesture", "SC-04", "sculpting", "Keep the gesture",
          "The sculpt has gone symmetrical and stiff. Turn off symmetry once the forms are blocked in and "
          "push the gesture through the whole body.", ("gesture", "symmetry")),
    _note("sc-angles", "SC-05", "sculpting", "Turn it around",
          "It works from the front only. Check the silhouette from the side, the top and three-quarters, and "
          "under a single strong light.", ("silhouette", "lighting")),
    # Texturing
    _note("tx-wear-reason", "TX-01", "texturing", "Wear with a reason",
          "Wear goes where hands, feet, tools and weather touch the object. Picture how it is used and put the "
          "wear there, instead of spreading it evenly over the surface.", ("wear", "storytelling")),
    _note("tx-edge-wear", "TX-02", "texturing", "Edges wear first",
          "Exposed edges and corners chip, scuff and polish first. Recesses and cavities stay protected and "
          "keep their original finish.", ("wear", "edges")),
    _note("tx-grime-gravity", "TX-03", "texturing", "Grime follows gravity",
          "Dirt settles in cavities and on upward-facing surfaces and streaks down from seams, bolts and "
          "overhangs. Uniform noise grime reads as a filter laid over the top.", ("dirt", "grime")),
    _note("tx-history", "TX-04", "texturing", "Tell its history",
          "What has this object been through? Who owned it, how old is it, was it repaired, where has it been? "
          "One or two clear story beats read better than uniform damage.", ("storytelling", "narrative")),
    _note("tx-materials", "TX-05", "texturing", "Separate the materials",
          "Materials should differ in roughness and value as well as color. Check in grayscale: metal, paint, "
          "rubber and cloth should still read as different things.", ("materials", "roughness")),
    _note("tx-detail-scale", "TX-06", "texturing", "Keep detail at one scale",
          "Scratches, grain and noise should match the object's real size and stay consistent across the "
          "asset. Mismatched texel density or oversized detail breaks the sense of scale.",
          ("scale", "texel density")),
    _note("tx-tiling", "TX-07", "texturing", "Break up the tiling",
          "The repeat shows from a distance. Vary it with large-scale value shifts, masks and decals so the "
          "surface stops reading as a pattern.", ("tiling", "environment")),
    # Materials
    _note("mt-roughness", "MT-01", "materials", "Roughness tells the material",
          "Most of what makes a material read is its roughness. Give each material its own roughness and break "
          "it up where it is handled, worn or dirty.", ("roughness",)),
    _note("mt-metal", "MT-02", "materials", "Metal or not",
          "Metalness is a yes or no for clean materials: in-between values only belong where paint, dirt or "
          "oxide covers the metal.", ("metalness", "PBR")),
    _note("mt-albedo", "MT-03", "materials", "Albedo in range",
          "Base colors are too dark or too bright for real materials. Keep them within plausible values "
          "(charcoal and fresh snow are the ends) and let lighting do the rest.", ("albedo", "PBR")),
    _note("mt-layers", "MT-04", "materials", "Build it in layers",
          "Think in the layers a real object has: base material, coating, wear through the coating, dirt on "
          "top. Each layer has its own roughness and color.", ("layers",)),
    _note("mt-spec-breakup", "MT-05", "materials", "Break up the highlights",
          "The reflections are perfectly even, so the surface looks like plastic. Add subtle roughness "
          "variation: smudges, polishing, fine scratches.", ("roughness", "reflections")),
    # Lighting
    _note("lt-key", "LT-01", "lighting", "One clear key light",
          "Establish one dominant light direction. Several lights of similar strength flatten the form and "
          "muddy the shadows.", ("key light",)),
    _note("lt-hierarchy", "LT-02", "lighting", "Value hierarchy",
          "The lightest light and the strongest contrast belong at the focal point. Pull contrast down "
          "everywhere else so the eye knows where to go.", ("value", "focal point")),
    _note("lt-shadow-shapes", "LT-03", "lighting", "Design the shadow shapes",
          "Cast shadows explain the ground and where things touch; core shadows describe the form. Make them "
          "deliberate shapes.", ("shadow",)),
    _note("lt-temperature", "LT-04", "lighting", "Warm and cool",
          "Contrast the temperature of light and shadow (warm light with cool shadows, or the reverse). It "
          "separates planes even where values are close.", ("color", "temperature")),
    _note("lt-separation", "LT-05", "lighting", "Separate from the background",
          "The subject merges with what is behind it. Use a rim light, a value shift or a change in "
          "saturation to pull it forward.", ("rim light", "separation")),
    _note("lt-contact", "LT-06", "lighting", "Ground it with contact shadows",
          "The object floats. Darken where forms meet the ground and each other; ambient occlusion alone is "
          "rarely dark or tight enough.", ("contact shadow", "occlusion")),
    # Composition
    _note("cp-focal", "CP-01", "composition", "Where should I look first?",
          "Decide on one focal point and concentrate contrast, detail, saturation and edge sharpness there. "
          "Right now several areas compete.", ("focal point",)),
    _note("cp-thumbnail", "CP-02", "composition", "Read it as a thumbnail",
          "Squint or shrink it down. The big value shapes alone should tell the story; if they don't, no "
          "amount of rendering will fix it.", ("value", "read")),
    _note("cp-tangents", "CP-03", "composition", "Avoid tangents",
          "Edges that just touch put tension in the wrong place and flatten depth. Overlap them clearly or "
          "separate them.", ("tangents", "edges")),
    _note("cp-leading", "CP-04", "composition", "Lead the eye in",
          "Lines, edges and gazes in the image should lead toward the focal point and keep the eye inside "
          "the frame.", ("leading lines",)),
    _note("cp-rest", "CP-05", "composition", "Give the eye a rest",
          "Every area is equally busy. Quiet areas of simple value and texture make the detailed ones read.",
          ("detail", "rest areas")),
    _note("cp-lens", "CP-06", "composition", "Choose the lens",
          "The camera works against the subject. Wide lenses exaggerate depth and distort near the frame edge; "
          "long lenses flatten and isolate. Pick the one that serves the shot.", ("camera", "lens")),
]

def _inst(eid, name, tool, variant, body="", text="", discipline="general", params=None, tags=()):
    return {"id": eid, "kind": "instrument", "tool": tool, "variant": variant, "name": name, "body": body,
            "text": text, "discipline": discipline, "params": dict(params or {}), "tags": list(tags)}


# Visual shorthand: instruments set up for what they say. Users add their own
# from anything on the canvas (Library > Save selected).
# Proportion: a few live instruments. Every division moves on its own.
MEASURES = [
    _inst("proportion", "Proportion", "measure", "caliper",
          "Fit the span to what you measure, then drag each division onto the art: parts read against the "
          "first one (a head, a window). Double-click the span to add a division, a division to remove it; the "
          "ends resize it and keep the divisions in place.", params={"div": _even(4)}, tags=("ticks", "divide")),
    _inst("measuring-rod", "Measuring rod", "measure", "rod",
          "The same live divisions as a banded rod, with guides reaching across the work.",
          params={"div": _even(4)}, tags=("rod", "divide")),
    _inst("proportion-frame", "Proportion frame", "measure", "frame",
          "A box fitted around a subject. Drag any row or column line; double-click a side to add a row, the "
          "top or bottom to add a column.", discipline="composition", params={"div": _even(3), "div_x": _even(3)},
          tags=("grid", "frame")),
    _inst("heads-tall", "Heads tall, from the art", "measure", "heads",
          "Set the head on the concept (crown to chin) and the body's height; the head repeats down the body and "
          "the height reads in heads, fractions included. Save it as the character's canon and fit it over the "
          "sculpt.", discipline="anatomy", params={"heads": 8, "marks": [[1, "Chin"]]}),
    _inst("figure-8", "Figure landmarks, heads tall", "measure", "heads",
          "Heads tall with the usual landmarks to start from. Move the chin and each landmark to the character; "
          "hide the names when they get in the way.", discipline="anatomy",
          params={"heads": 8, "marks": [[1, "Chin"], [2, "Nipples"], [3, "Navel"], [4, "Crotch"], [6, "Knee"]]},
          tags=("figure", "canon")),
    _inst("face-thirds", "Face", "measure", "caliper",
          "Hairline, brow, nose and chin. Move each division to the face: stylized faces rarely split in equal "
          "thirds, and the parts read against the first.", discipline="anatomy",
          params={"div": _even(3), "names": ["Hairline", "Brow", "Nose", "Chin"]}, tags=("head", "face")),
]

INSTRUMENTS = [
    _inst("angle", "Angle", "angle", "angle", "The angle between two edges or limbs. Move either arm."),
    _inst("tilt", "Tilt from level", "angle", "tilt", "How far a line leaves level: shoulders, hips, a horizon, a "
          "tabletop.", discipline="anatomy"),
    _inst("align-through", "Alignment line", "align", "through", "A line through two features, across the whole "
          "image: eyes, a horizon, a row of windows.", discipline="composition"),
    _inst("align-segment", "Measured segment", "align", "segment", "A measured segment with its angle from level."),
    _inst("flow-chevrons", "Flow", "flow", "chevrons", "The direction the form or the eye should travel.",
          discipline="composition"),
    _inst("flow-arrow", "Lead the eye", "flow", "arrow", "Where the eye should go next.", discipline="composition"),
    _inst("flow-dashes", "Line of action", "flow", "dashes", "The line of action through the pose, to follow.",
          discipline="anatomy"),
    _inst("push-form", "Push the form", "push", "push", "The contour as it is (dotted) and where it should go, with "
          "arrows for the direction.", discipline="modeling"),
    _inst("redraw-contour", "Redraw contour", "push", "redraw", "The contour as it is and as it should be.",
          discipline="modeling"),
    _inst("silhouette-fix", "Silhouette fix", "push", "push", "Push the silhouette here so it reads at a glance.",
          text="SILHOUETTE", discipline="modeling"),
    _inst("gradient-value", "Value gradient", "gradient", "value", "Light to dark, in the direction drawn.",
          discipline="lighting"),
    _inst("gradient-temp", "Temperature shift", "gradient", "temperature", "Warm to cool across the form or the "
          "scene.", discipline="lighting"),
    _inst("gradient-focus", "Focus falloff", "gradient", "focus", "Sharp to soft: where detail and edges should "
          "fade.", discipline="composition"),
    _inst("gradient-wear", "Wear gradient", "gradient", "value", "Worn where it is handled, clean where it isn't.",
          discipline="texturing", params={"from": "CLEAN", "to": "WORN"}),
    _inst("zone-hatch", "Hatch zone", "zone", "hatch", "An area to look at: shadow shape, a region to simplify.",
          discipline="general"),
    _inst("zone-cross", "Shadow mass", "zone", "cross", "Group these darks into one shadow shape.",
          text="SHADOW", discipline="lighting"),
    _inst("zone-wear", "Wear zone", "zone", "stipple", "Wear belongs here, where hands, feet and tools touch.",
          text="WEAR", discipline="texturing"),
    _inst("zone-breakup", "Material breakup", "zone", "breakup", "Break up this surface: variation in roughness, "
          "value and color.", text="BREAK UP", discipline="texturing"),
    _inst("zone-edge", "Edge wear", "zone", "edge", "Chips and scuffs on the exposed edges, clean in the recesses.",
          discipline="texturing"),
    _inst("zone-rest", "Rest area", "zone", "hatch", "Keep this area quiet so the detail elsewhere reads.",
          text="REST", discipline="composition", params={"form": "rect"}),
    _inst("falloff", "Gradient falloff", "gradient", "falloff", "How fast it falls off: move the middle handle to "
          "where it should be half way.", discipline="lighting", tags=("falloff", "light", "wear")),
    # Contour and silhouette
    _inst("negative-space", "Negative space", "shape", "negative", "Draw around the space between forms: the "
          "shapes it makes should be as designed as the forms.", discipline="composition", tags=("silhouette",)),
    _inst("silhouette-mass", "Silhouette mass", "shape", "silhouette", "Mass in the silhouette as it should read: "
          "compare it with the drawing's.", discipline="character", tags=("silhouette", "contour")),
    _inst("contour-compare", "Contour as it should be", "shape", "contour", "Draw the contour as it should be over "
          "the one there now.", discipline="character", tags=("contour", "silhouette")),
    # Form
    _inst("taper", "Taper", "taper", "taper", "How a limb, horn, strap or tentacle should narrow along its spine; "
          "the readout gives the ratio.", discipline="sculpting", tags=("thickness",)),
    _inst("taper-bulge", "Swell", "taper", "bulge", "A form that swells and narrows again: a muscle belly, a "
          "calf, a handle.", discipline="anatomy", tags=("thickness", "muscle")),
    _inst("thickness-even", "Even thickness", "taper", "even", "A panel, strap or shell that should keep one "
          "thickness all the way.", discipline="modeling", tags=("thickness", "hard surface")),
    _inst("plane-hard", "Plane break, hard", "plane", "hard", "Where one plane turns sharply into the next; the "
          "hachures run down the plane that turns away.", discipline="sculpting", tags=("planes",)),
    _inst("plane-soft", "Plane change, soft", "plane", "soft", "A gradual turn of the form.",
          discipline="sculpting", tags=("planes",)),
    _inst("plane-ridge", "Ridge", "plane", "ridge", "A ridge that turns away on both sides: a brow, a shin, a "
          "crease.", discipline="sculpting", tags=("planes",)),
    _inst("bevel-chamfer", "Chamfer", "bevel", "chamfer", "The edge's profile as a flat bevel. Size it with the "
          "corner handle.", discipline="modeling", tags=("bevel", "hard surface")),
    _inst("bevel-round", "Rounded edge", "bevel", "round", "The edge's profile as a round.",
          discipline="modeling", tags=("bevel", "hard surface")),
    _inst("bevel-loops", "Support loops", "bevel", "loops", "Hold a tight edge with support loops before "
          "subdividing.", discipline="modeling", tags=("bevel", "subdivision", "topology")),
    _inst("edge-loops", "Edge loops", "flow", "loops", "How the edge loops should run around the form: the eyes, "
          "the mouth, a joint.", discipline="modeling", tags=("topology", "edge flow")),
    # Spacing and light
    _inst("rhythm-even", "Even spacing", "rhythm", "even", "Marks on repeated features; each gap reads against "
          "the average.", discipline="composition", tags=("spacing", "rhythm")),
    _inst("rhythm-grow", "Progression", "rhythm", "grow", "Gaps that should grow or shrink steadily (perspective, "
          "spikes, scales): each reads against the one before.", discipline="character", tags=("spacing", "rhythm")),
    _inst("light-key", "Key light", "light", "key", "Where the key light comes from and the side of the form it "
          "leaves in shadow.", discipline="lighting", tags=("light", "direction")),
    _inst("light-rim", "Rim light", "light", "rim", "A light from behind that rims the form.",
          discipline="lighting", tags=("light", "rim")),
    _inst("light-fill", "Fill light", "light", "fill", "A soft fill from the other side.", discipline="lighting",
          tags=("light",)),
]

_SHORTHAND = (
    ("soften", "Soften edge", "SOFTEN", "lighting"), ("sharpen", "Sharpen edge", "SHARPEN", "lighting"),
    ("tangent", "Tangent", "TANGENT", "composition"), ("simplify", "Simplify", "SIMPLIFY", "general"),
    ("too-even", "Too even", "TOO EVEN", "texturing"), ("break-up", "Break up", "BREAK UP", "texturing"),
    ("match-ref", "Match the reference", "MATCH REF", "general"), ("scale", "Check scale", "SCALE?", "modeling"),
    ("focal", "Focal point", "FOCAL", "composition"), ("value", "Value", "VALUE", "lighting"),
    ("works", "Working well", "WORKS", "general"), ("question", "Question", "?", "general"),
)
TAGS = [_inst("tag-" + key, name, "tag", "leader", text=text, discipline=disc, tags=("shorthand",))
        for key, name, text, disc in _SHORTHAND]

ENTRIES = MEASURES + INSTRUMENTS + TAGS + NOTES

# One strong version of each instrument: what its row in the Instruments
# drawer (and its tool) places. Its variant is picked in the properties row,
# so presets that only set a variant aren't listed; they stay here, so ids
# saved in settings and shared files keep working.
INSTRUMENT_DEFAULTS = {"measure": "proportion", "angle": "tilt", "flow": "flow-chevrons",
                       "gradient": "gradient-value", "zone": "zone-hatch", "push": "push-form",
                       "align": "align-through", "tag": "tag-soften", "rhythm": "rhythm-even", "taper": "taper",
                       "shape": "negative-space", "plane": "plane-hard", "bevel": "bevel-chamfer",
                       "light": "light-key"}

# Built-in presets with content of their own (landmarks, names, a label, a
# range): starting points, listed in the Presets drawer with the user's.
STARTING_POINTS = ("heads-tall", "figure-8", "face-thirds", "silhouette-fix", "gradient-wear", "zone-cross",
                   "zone-wear", "zone-breakup", "zone-rest")
