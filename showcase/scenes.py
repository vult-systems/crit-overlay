"""Films every showcase asset from the real app.

    python -m showcase.scenes            # all scenes
    python -m showcase.scenes hero ...   # some

Writes to showcase/out/. Run from the repository root.

Each piece gets the review its discipline would give it: a master study of
a figure sculpture, an industrial design review, a lookdev material pass
and a composition study of a landscape painting.
"""

import sys

from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QPixmap, QRegion
from PySide6.QtWidgets import QWidget

from . import pieces
from . import stage as st
from .film import OUT, Recorder, click, curve, ease, lerp, mouse_drag, pen_path, type_text

RED = QColor("#d95450")      # Crimson 500, from the app's curated palettes
INK = QColor("#1f1e1c")      # Graphite 900
PAPER = QColor("#f6f0e4")    # light notes on dark passages
SPIRAL_TURN = 0              # winds into the river's bend (see the `spirals` scene)
LOOP_W = 1080                # loop width in px (crops are downscaled to this)


def capture_now(s):
    with s.grabbing():
        s.o._start_capture(QRect(s.art_rect))
        s.pump(400)
    assert s.o.capture is not None


def margin_on(s, right):
    o = s.o
    o.set_margin_enabled(True)
    o.set_margin_linked(False)
    for side in ("left", "top", "bottom"):
        o.set_margin_side(side, 36)
    o.set_margin_side("right", right)
    o.frame_capture()
    s.pump()


def capture_view_rect(s, pad=24):
    """The capture (with its margin) on screen, padded, in window px."""
    o = s.o
    r = o.capture.transform().mapRect(o.capture.outer_rect(o._margin_px())).toAlignedRect()
    return r.adjusted(-pad, -pad, pad, pad).intersected(QRect(0, 0, st.LOGICAL_W, st.LOGICAL_H))


def stage_rect(s, pad=18):
    """Toolbar, capture and Canvas HUD together: the part of the monitor a
    loop shows, so tool changes in the toolbar are part of the story."""
    o = s.o
    r = capture_view_rect(s, 0)
    for w in (o.panel, o.canvas_strip):
        if w.isVisible():
            r = r.united(w.geometry())
    return r.adjusted(-pad, -pad, pad, pad).intersected(QRect(0, 0, st.LOGICAL_W, st.LOGICAL_H))


def finish(rec, name):
    rec.gif(OUT / f"loop-{name}.gif")
    rec.mp4(OUT / f"loop-{name}.mp4")
    rec.cleanup()


# -- annotation gestures -------------------------------------------------------------------------

def pen(s, rec, pts, color=RED, size=4, every=2):
    s.o._set_color(color)
    s.o._set_mode("brush")
    s.o._set_size(size)
    pen_path(s, rec, curve(pts), every=every)
    if rec is not None:
        rec.hold(5)


def line(s, rec, a, b, color=INK, width=2.0, shape="line", steps=10):
    o = s.o
    o._set_color(color)
    o._set_mode(shape)
    o._set_outline(width, "shape")
    mouse_drag(s, rec, a, b, steps=steps)
    if rec is not None:
        rec.hold(4)


def markers(s, rec, points, size=24):
    o = s.o
    o._set_color(RED)
    o._set_mode("marker")
    o._set_marker_look("filled")
    o._set_marker_size(size)
    for at in points:
        click(s, at)
        if rec is not None:
            rec.cursor = (s.view(at.x(), at.y()), "arrow")
            rec.shot()
            rec.hold(5)


def note(s, rec, at, text, color=INK, size=14, every=2):
    o = s.o
    o._set_mode("text")
    o._set_color(color)
    o._set_text_size(size)
    v = s.view(at.x(), at.y())
    s.mouse("press", v.x(), v.y())
    s.mouse("release", v.x(), v.y())
    if rec is not None:
        rec.cursor = None
    type_text(s, rec, text, every=every)
    o._commit_text()
    s.pump()


# -- the critiques -------------------------------------------------------------------------------

UGOLINO_NOTES = (
    "Master study\n"
    "Carpeaux, Ugolino, 1865–67\n\n"
    "1  Hand to mouth is the focal\n    point: the deepest darks\n    gather here. Keep them.\n\n"
    "2  The son's upturned face\n    answers the father's gaze.\n\n"
    "3  Flat key light: his torso\n    loses its plane change.\n    Rake the key to model it.\n\n"
    "4  The pyramid holds the\n    group; the gesture spirals\n    down through it.")


def critique_ugolino(s, piece, rec=None):
    """A figure master study: gesture, the compositional pyramid, a detail
    callout on the focal passage, numbered notes in the margin."""
    a = piece.at
    o = s.o
    # The gesture: one spiral from the father's head down to the fallen son.
    pen(s, rec, [a(0.62, 0.12), a(0.60, 0.22), a(0.55, 0.33), a(0.49, 0.43), a(0.41, 0.52),
                 a(0.35, 0.62), a(0.29, 0.72), a(0.19, 0.80)], size=4)
    # The pyramid, as dotted construction lines.
    apex, left, right = a(0.60, 0.09), a(0.09, 0.81), a(0.89, 0.79)
    line(s, rec, apex, left, INK)
    line(s, rec, apex, right, INK)
    line(s, rec, left, right, INK)
    # Magnify the focal passage.
    o._set_color(RED)
    o._set_mode("callout")
    o._set_callout(mag=2.4)
    mouse_drag(s, rec, a(0.545, 0.165), a(0.685, 0.275), steps=12)
    if rec is not None:
        rec.hold(6)
    markers(s, rec, [a(0.73, 0.21), a(0.30, 0.37), a(0.24, 0.56), a(0.81, 0.61)])
    note(s, rec, QPointF(piece.w + 50, 10), UGOLINO_NOTES)


DRILL_NOTES = (
    "Design review\n"
    "Cordless drill, v07\n\n"
    "1  Fill the palm (red line).\n    The grip stands nearly\n    upright to the bore: rake\n    it back a few degrees.\n\n"
    "2  The trigger guard steps the\n    parting line. Make it one\n    continuous sweep.\n\n"
    "3  The pack reads as an add-on.\n    Carry the housing's draft\n    and radii into it.")


def critique_drill(s, piece, rec=None, every=2):
    """An industrial design review: axes, a red-line proposal, notes."""
    a = piece.at
    line(s, rec, a(-0.04, 0.165), a(1.06, 0.165), INK, 1.5)             # bore axis
    line(s, rec, a(0.715, 0.24), a(0.83, 0.72), INK, 1.5)               # grip axis
    pen(s, rec, [a(0.885, 0.27), a(0.925, 0.36), a(0.93, 0.47), a(0.905, 0.56), a(0.87, 0.62)],
        size=4, every=every)                                            # palm swell proposal
    line(s, rec, a(0.36, 0.50), a(0.52, 0.385), RED, 2.5, "arrow")      # to the parting-line step
    markers(s, rec, [a(1.07, 0.40), a(0.31, 0.53), a(0.45, 0.72)])
    note(s, rec, QPointF(piece.w + 22, 10), DRILL_NOTES, every=every)


def board_caption(piece):
    return QPointF(26, piece.h - 66)


# -- stills ----------------------------------------------------------------------------------------

def hero(appearance="light"):
    piece = pieces.ugolino()
    s = piece.stage(appearance)
    capture_now(s)
    margin_on(s, 300)
    critique_ugolino(s, piece)
    s.o._set_mode("brush")
    s.o._set_color(RED)
    s.pump()
    rec = Recorder(s, f"hero-{appearance}", width=2880)
    rec.shot()
    rec.still(OUT / f"hero-{appearance}.png")
    rec.cleanup()
    s.close()


def save_widget(w, path):
    """A widget on its own at the stage's 2x, transparent around its shadow."""
    pm = QPixmap(round(w.width() * st.DPR), round(w.height() * st.DPR))
    pm.setDevicePixelRatio(st.DPR)
    pm.fill(Qt.GlobalColor.transparent)
    w.render(pm, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    pm.save(str(path))


def chrome():
    """The toolbar, Canvas HUD and panels on their own, transparent PNGs."""
    piece = pieces.drill()
    for appearance in ("light", "dark"):
        s = piece.stage(appearance)
        capture_now(s)
        o = s.o
        o._set_color(RED)
        o._set_mode("brush")
        s.pump()
        save_widget(o.panel, OUT / f"toolbar-{appearance}.png")
        save_widget(o.canvas_strip, OUT / f"hud-{appearance}.png")
        if appearance == "light":
            for name, show in (("brush", lambda: o._show_brush_popup(o.preset_btn)),
                               ("critique", lambda: (o._set_mode("marker"),
                                                     o._show_critique_panel(o.critique_tool_btns[o.critique_tool()]))),
                               ("type", lambda: (o._set_mode("text"), o._show_text_popup(o.font_chip))),
                               ("guides", o.canvas_strip._show_guides),
                               ("analysis", o.canvas_strip._show_analysis)):
                show()
                s.pump(50)
                for w in s.floating():
                    save_widget(w, OUT / f"panel-{name}.png")
                    w.close()
        s.close()


def spirals():
    """The golden spiral's four turns over the painting, to choose SPIRAL_TURN."""
    piece = pieces.oxbow()
    s = piece.stage()
    capture_now(s)
    (OUT / "review").mkdir(exist_ok=True)
    for turn in range(4):
        s.o.set_guides(thickness=2.5, opacity=1.0, spiral_turn=turn)
        s.o.set_guide("spiral", True)
        s.pump()
        rec = Recorder(s, "spiral", crop=capture_view_rect(s), width=500)
        rec.shot()
        rec.still(OUT / "review" / f"spiral-{turn}.png")
        rec.cleanup()
    s.close()


# -- loops -------------------------------------------------------------------------------------

def loop_capture():
    """R: drag a rectangle over the review render; the capture docks under the toolbar."""
    piece = pieces.drill()
    s = piece.stage()
    o = s.o
    art = s.art_rect
    rec = Recorder(s, "capture", width=LOOP_W)
    o.begin_region_selection()
    s.pump()
    start = QPointF(art.left() - 6, art.top() - 6)
    end = QPointF(art.right() + 7, art.bottom() + 7)
    rest = QPointF(start.x() - 140, start.y() + 120)
    for i in range(10):
        rec.cursor = (lerp(rest, start, ease(i / 9)), "cross")
        s.mouse("hover", rec.cursor[0].x(), rec.cursor[0].y())
        rec.shot()
    rec.hold(6)
    s.mouse("press", start.x(), start.y())
    for i in range(1, 29):
        v = lerp(start, end, ease(i / 28))
        s.mouse("move", v.x(), v.y())
        rec.cursor = (v, "cross")
        rec.shot()
    rec.hold(8)
    with s.grabbing():
        s.mouse("release", end.x(), end.y())
        s.pump(400)
    rec.cursor = None
    o._set_mode("brush")
    s.pump()
    rec.fade(8)
    rec.hold(40)
    finish(rec, "capture")
    s.close()


def loop_markup():
    """The design review drawn in, then what F9 saves."""
    piece = pieces.drill()
    s = piece.stage()
    capture_now(s)
    margin_on(s, 270)
    rec = Recorder(s, "markup", crop=stage_rect(s), width=LOOP_W)
    rec.shot()
    rec.hold(10)
    critique_drill(s, piece, rec)
    rec.cursor = None
    s.o._set_mode("select")
    rec.shot()
    rec.hold(50)
    s.o.capture_export().save(str(OUT / "export.png"))
    finish(rec, "markup")
    s.close()


def loop_critique():
    """K: a lookdev pass. Spotlight the enamel, then a callout on its wear."""
    piece = pieces.megaphone()
    a = piece.at
    s = piece.stage()
    capture_now(s)
    o = s.o
    rec = Recorder(s, "critique", crop=stage_rect(s), width=LOOP_W)
    rec.shot()
    rec.hold(10)
    o._set_color(PAPER)
    o._set_mode("spotlight")
    o._set_spot(dim=0.74)
    mouse_drag(s, rec, a(0.545, 0.11), a(0.975, 0.62), steps=18)
    rec.hold(6)
    note(s, rec, board_caption(piece), "Enamel wear is too even. Cluster it\non the edges and around the mounts.",
         PAPER, 15)
    rec.shot()
    rec.hold(34)
    o.undo()
    o.undo()
    s.pump()
    rec.fade(8)
    o._set_color(RED)
    o._set_mode("callout")
    o._set_callout(mag=3.0)
    mouse_drag(s, rec, a(0.70, 0.27), a(0.79, 0.40), steps=14)
    rec.hold(6)
    note(s, rec, board_caption(piece), "Scratches share one depth and one\nroughness. Vary both; break up the spec.",
         PAPER, 15)
    rec.shot()
    rec.hold(40)
    o.undo()
    o.undo()
    s.pump()
    rec.fade(8)
    finish(rec, "critique")
    s.close()


def loop_analysis():
    """A composition study: thirds, the spiral, grayscale, value groups."""
    piece = pieces.oxbow()
    s = piece.stage()
    capture_now(s)
    o = s.o
    rec = Recorder(s, "analysis", crop=stage_rect(s), width=LOOP_W)
    o.set_guides(thickness=2.5, opacity=1.0, spiral_turn=SPIRAL_TURN)
    rec.shot()
    rec.hold(14)
    states = [
        lambda: o.set_guide("thirds", True),
        lambda: o.set_guide("spiral", True),
        lambda: (o.set_guide("spiral", False), o.set_analysis(mode="grayscale")),
        lambda: o.set_analysis(mode="values", steps=3),
        lambda: o.set_guide("thirds", True),
        lambda: (o.set_guide("thirds", False), o.set_analysis(mode="original")),
    ]
    for change in states:
        change()
        s.pump(40)
        rec.fade(9)
        rec.hold(26)
    finish(rec, "analysis")
    s.close()


SCENES = {
    "hero": lambda: hero("light"),
    "hero-dark": lambda: hero("dark"),
    "chrome": chrome,
    "spirals": spirals,
    "capture": loop_capture,
    "markup": loop_markup,
    "critique": loop_critique,
    "analysis": loop_analysis,
}


def main(argv):
    OUT.mkdir(parents=True, exist_ok=True)
    names = argv or [n for n in SCENES if n != "spirals"]
    for name in names:
        print("scene", name, flush=True)
        SCENES[name]()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
