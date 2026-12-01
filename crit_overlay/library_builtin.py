"""The Crit Library's built-in entries, in the same format as a user's
library file (see library.py). Users can duplicate and edit any of them;
an edited built-in is saved to the user's own file and stands in for it.

Proportion presets measure a span the user fits to the work (top of the
head to the soles, a face, a prop against a known size) or a frame around
it. Landmarks are positions in units from the start of the span.

Notes are the feedback that comes up in critique again and again, written
so the reasoning travels with the note: in the margin legend of an export,
the explanation is all the artist has.
"""

from .library import equal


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


PROPORTIONS = [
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
    # Modeling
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

ENTRIES = PROPORTIONS + NOTES
