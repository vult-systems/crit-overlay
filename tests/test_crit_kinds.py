"""Crit Library instruments (experimental, #37): geometry, labels, presets,
and the real overlay placing, adjusting and exporting them."""

import math
import tempfile
import unittest
from pathlib import Path

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPointF, QRectF  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QTransform  # noqa: E402

from crit_overlay import crit_kinds as ck  # noqa: E402
from crit_overlay import library as lib  # noqa: E402
from crit_overlay import library_builtin  # noqa: E402
from crit_overlay import selection as sel_mod  # noqa: E402
from crit_overlay.models import Stroke  # noqa: E402
from tests.test_critique import CritiqueCase  # noqa: E402

APP = qt_env.app


def make(tool, a, b, variant=None, **extra):
    kind = ck.KINDS[tool]
    st = Stroke(QColor(255, 0, 0), 1.5, 1.0, shape=tool)
    st.variant = variant or kind.variants[0]
    st.extra = dict(extra, outline=True)
    kind.create(st, QPointF(*a), {"reach": QRectF(0, 0, 1000, 800)})
    kind.drag(st, QPointF(*b), False)
    return st


class GeometryTests(unittest.TestCase):
    def test_every_kind_creates_paints_and_labels(self):
        img = QImage(400, 300, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        try:
            for tool, kind in ck.KINDS.items():
                for variant in kind.variants:
                    st = make(tool, (50, 60), (300, 240), variant, seg=(1.0,) * 8, text="LABEL")
                    self.assertEqual(len(st.points), kind.npoints, tool)
                    kind.paint(p, st, QColor(255, 0, 0))
                    self.assertFalse(kind.path(st).isEmpty(), tool)
                    self.assertTrue(kind.handles(st), tool)
                    kind.labels(st)
        finally:
            p.end()

    def test_measure_divides_by_its_segments(self):
        st = make("measure", (100, 0), (100, 800), seg=(1.0,) * 8, marks=((4.0, "Crotch"),), unit="head")
        labels = ck.KINDS["measure"].labels(st)
        nums = [lb.text for lb in labels if lb.role == "num"]
        self.assertEqual(nums, [f"{i:02d}" for i in range(1, 9)])
        crotch = next(lb for lb in labels if lb.text == "Crotch")
        self.assertAlmostEqual(crotch.at.y(), 400.0)
        self.assertIn("8 HEADS", [lb.text for lb in labels])

    def test_frame_and_zone_resize_by_corner(self):
        for tool, variant in (("measure", "frame"), ("zone", "hatch")):
            st = make(tool, (10, 10), (110, 60), variant)
            kind = ck.KINDS[tool]
            self.assertEqual(set(kind.handles(st)), {"tl", "tr", "bl", "br"})
            moved = sel_mod.resized(st, "br", QPointF(210, 160))
            self.assertEqual(QRectF(moved.points[0][0], moved.points[1][0]).normalized(), QRectF(10, 10, 200, 150))
            self.assertEqual(st.points[1][0], QPointF(110, 60), "the original is untouched")

    def test_rod_side_flips_when_its_lines_are_dragged_across(self):
        st = make("measure", (100, 0), (100, 400), "rod")
        h = ck.KINDS["measure"].handles(st)["ext"]
        across = QPointF(2 * 100 - h.x() - 60, h.y())
        moved = sel_mod.resized(st, "ext", across)
        self.assertEqual(moved.extra.get("side"), -st.extra.get("side", 1))

    def test_angles(self):
        right = make("angle", (0, 0), (0, -100), "angle")
        ck.set_pt(right, 2, QPointF(100, 0))
        self.assertAlmostEqual(ck.KINDS["angle"].degrees(right), 90.0)
        tilt = make("angle", (0, 0), (100, -100 * math.tan(math.radians(12))), "tilt")
        self.assertAlmostEqual(ck.KINDS["angle"].degrees(tilt), 12.0, places=4)
        level = make("align", (0, 0), (-100, 0), "segment")
        self.assertAlmostEqual(ck.KINDS["align"].degrees(level), 0.0)

    def test_alignment_reaches_across_the_image_only(self):
        st = make("align", (100, 100), (200, 100), "through")
        r = ck.KINDS["align"].path(st).boundingRect()
        self.assertAlmostEqual(r.left(), 0.0, places=3)
        self.assertAlmostEqual(r.right(), 1000.0, places=3)

    def test_tag_click_without_drag_still_places_a_label(self):
        st = make("tag", (100, 100), (100, 100), text="SOFTEN")
        self.assertFalse(ck.KINDS["tag"].degenerate(st, 2.0))
        self.assertNotEqual(st.points[1][0], st.points[0][0])

    def test_copies_never_share_settings(self):
        st = make("measure", (0, 0), (0, 100), seg=(1.0, 1.0))
        dup = sel_mod.translated(st, 5, 5)
        dup.extra["seg"] = (3.0,)
        self.assertEqual(st.extra["seg"], (1.0, 1.0))


class HeadsTallTests(unittest.TestCase):
    def test_the_art_sets_the_head_and_the_height_reads_in_heads(self):
        st = make("measure", (100, 0), (100, 800), "heads")
        kind = ck.KINDS["measure"]
        self.assertAlmostEqual(kind.heads(st), 8.0)
        self.assertAlmostEqual(kind.chin(st).y(), 100.0)
        moved = sel_mod.resized(st, "chin", QPointF(140, 105))   # the chin on the concept
        self.assertAlmostEqual(kind.heads(moved), 800 / 105)
        readout = [lb.text for lb in kind.labels(moved) if lb.role == "readout"]
        self.assertEqual(readout, ["7.62 HEADS TALL"])
        nums = [lb.text for lb in kind.labels(moved) if lb.role == "num"]
        self.assertEqual(nums, [str(i) for i in range(1, 9)], "the last, partial head is numbered too")

    def test_ends_change_the_height_and_shift_keeps_the_canon(self):
        kind = ck.KINDS["measure"]
        st = make("measure", (100, 0), (100, 800), "heads", heads=7.5)
        unit = 800 / 7.5
        taller = sel_mod.resized(st, "p1", QPointF(100, 900))
        self.assertAlmostEqual(kind.heads(taller), 900 / unit, msg="head unit kept, height in heads follows")
        fitted = sel_mod.resized(st, "p1", QPointF(100, 400), constrain=True)
        self.assertAlmostEqual(kind.heads(fitted), 7.5, msg="Shift: the canon scales with the body")
        self.assertAlmostEqual(kind.chin(fitted).y(), 400 / 7.5)

    def test_a_character_canon_saves_and_fits_a_sculpt_at_another_scale(self):
        kind = ck.KINDS["measure"]
        concept = make("measure", (100, 0), (100, 800), "heads")
        concept = sel_mod.resized(concept, "chin", QPointF(100, 120))
        concept.extra = dict(concept.extra, marks=((1.0, "Chin"), (3.4, "Belt")))
        entry = ck.preset_from_stroke(concept, "Hero canon")
        entry["id"] = "hero-canon"
        tool, variant, extra = ck.preset_settings(lib.normalize(entry))
        self.assertEqual((tool, variant), ("measure", "heads"))
        sculpt = make("measure", (500, 100), (500, 400), variant, **extra)   # a smaller sculpt
        self.assertAlmostEqual(kind.heads(sculpt), 800 / 120)
        self.assertAlmostEqual(kind.chin(sculpt).y(), 100 + 300 * 120 / 800)
        belt = next(lb for lb in kind.labels(sculpt) if lb.text == "Belt")
        self.assertAlmostEqual(belt.at.y(), 100 + 3.4 * 300 * 120 / 800)

    def test_guide_width_has_its_own_handle(self):
        st = make("measure", (100, 0), (100, 800), "heads")
        wider = sel_mod.resized(st, "ext", QPointF(300, 50))
        self.assertAlmostEqual(abs(ck.KINDS["measure"].handles(wider)["ext"].x() - 100), 200)

    def test_landmarks_from_text(self):
        self.assertEqual(ck.parse_marks("1 Chin, 3.2 Navel,, nonsense, 4 Crotch"),
                         ((1.0, "Chin"), (3.2, "Navel"), (4.0, "Crotch")))
        self.assertEqual(ck.format_marks(((1.0, "Chin"), (3.25, "Navel"))), "1 Chin, 3.25 Navel")


class LabelTests(unittest.TestCase):
    def _ink_span(self, transform, label):
        img = QImage(400, 100, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        ck.paint_labels(p, [(label, QColor(255, 0, 0), 1.0)], transform, 1.0, plates=False)
        p.end()
        xs = [x for x in range(img.width()) for y in range(img.height()) if QColor(img.pixel(x, y)).red() > 200
              and QColor(img.pixelColor(x, y)).alpha() > 200]
        return min(xs), max(xs)

    def test_mirrored_labels_move_to_the_facing_side_and_read_forwards(self):
        label = ck.Label(QPointF(100, 50), "Knee", (1, 0), 8, "title")
        left, right = self._ink_span(QTransform(), label)
        self.assertGreater(left, 100, "right of the anchor in the normal view")
        flip = QTransform(-1, 0, 0, 1, 400, 0)   # mirrored about x = 200: the anchor lands at 300
        m_left, m_right = self._ink_span(flip, label)
        self.assertLess(m_right, 300, "left of the flipped anchor")
        self.assertAlmostEqual(m_right - m_left, right - left, delta=2, msg="same text, same width")

    def test_mirrored_text_is_not_flipped(self):
        """The glyphs read the same way: the ink of 'L' (a vertical stroke on
        its left) stays on the left of its box in a mirrored view."""
        label = ck.Label(QPointF(100, 50), "L", (1, 0), 8, "title")
        def stem_side(transform):
            img = QImage(400, 100, QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(0)
            p = QPainter(img)
            ck.paint_labels(p, [(label, QColor(255, 0, 0), 1.0)], transform, 1.0, plates=False)
            p.end()
            cols = {}
            for x in range(400):
                for y in range(100):
                    c = img.pixelColor(x, y)
                    if c.red() > 200 and c.alpha() > 200:
                        cols[x] = cols.get(x, 0) + 1
            xs = sorted(cols)
            tallest = max(cols, key=cols.get)
            return (tallest - xs[0]) < (xs[-1] - tallest)
        self.assertTrue(stem_side(QTransform()))
        self.assertTrue(stem_side(QTransform(-1, 0, 0, 1, 400, 0)))


class LegendLayoutTests(unittest.TestCase):
    def notes(self):
        out = []
        for eid in ("an-proportion", "an-extremities", "an-landmarks", "lt-separation", "tx-history"):
            st = Stroke(QColor(255, 0, 0), 1.5, 1.0, shape="tag")
            _t, st.variant, st.extra = ck.preset_settings(lib.normalize(next(
                e for e in library_builtin.ENTRIES if e["id"] == eid)))
            out.append(st)
        return out

    def test_rows_are_drawn_whole_and_the_rest_counted(self):
        notes = self.notes()
        img = QImage(700, 900, QImage.Format.Format_ARGB32_Premultiplied)
        for cols in (1, 2):
            need = ck.legend_height(notes, 500, 1.0, cols)
            img.fill(0)
            p = QPainter(img)
            _h, drawn = ck.paint_legend(p, QRectF(10, 10, 500, need), notes, 1.0, cols)
            p.end()
            self.assertEqual(drawn, len(notes), f"all fit in the height they need ({cols} columns)")
            img.fill(0)
            p = QPainter(img)
            _h, drawn = ck.paint_legend(p, QRectF(10, 10, 500, need * 0.6), notes, 1.0, cols)
            p.end()
            self.assertLess(drawn, len(notes))
            self.assertEqual(drawn % cols, 0, "whole rows only")


class PresetTests(unittest.TestCase):
    def test_every_builtin_sets_up_a_known_instrument(self):
        for e in library_builtin.ENTRIES:
            tool, variant, extra = ck.preset_settings(lib.normalize(e))
            self.assertIn(tool, ck.KINDS, e["id"])
            self.assertIn(variant, ck.KINDS[tool].variants, e["id"])
            for v in extra.values():
                hash(v)   # immutable: copies of a stroke share their extra values

    def test_a_placed_instrument_becomes_a_valid_preset(self):
        st = make("zone", (0, 0), (50, 50), "breakup", text="BREAK UP", form="rect")
        entry = ck.preset_from_stroke(st, "My breakup")
        entry["id"] = "my-breakup"
        e = lib.normalize(entry)
        tool, variant, extra = ck.preset_settings(e)
        self.assertEqual((tool, variant, extra["text"], extra["form"]), ("zone", "breakup", "BREAK UP", "rect"))


class OverlayTests(CritiqueCase):
    def setUp(self):
        super().setUp()
        self._lib_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._lib_tmp.cleanup)
        self.o._library = lib.Library(library_builtin.ENTRIES, Path(self._lib_tmp.name) / "Library")

    def test_place_select_adjust_and_undo(self):
        o = self.o
        o._set_mode("measure")
        self.drag_doc((100, 40), (100, 360))
        self.assertEqual(len(o.history), 1)
        st = o.history.strokes[0]
        self.assertEqual((st.shape, st.variant), ("measure", "caliper"))
        self.assertIs(o.selection, st, "selected at once, handles ready")
        self.assertEqual(o._props_context(), "kit")
        # Drag its lower handle without changing tools.
        self.drag_doc((100, 360), (100, 300))
        adjusted = o.history.strokes[0]
        self.assertAlmostEqual(adjusted.points[1][0].y(), 300, delta=1.5)
        self.assertEqual(len(o.history), 1)
        o.undo()
        self.assertAlmostEqual(o.history.strokes[0].points[1][0].y(), 360, delta=1.5)

    def test_click_selects_and_drag_over_makes_a_new_one(self):
        o = self.o
        o._set_mode("align")
        self.drag_doc((50, 100), (450, 100))
        first = o.history.strokes[0]
        o._set_mode("measure")
        self.assertIsNone(o.selection)
        self.click_doc(250, 100)              # on the alignment line: selects it
        self.assertIs(o.selection, first)
        self.assertEqual(len(o.history), 1)
        self.drag_doc((300, 40), (300, 300))  # a drag across it: a new instrument
        self.assertEqual([s.shape for s in o.history], ["align", "measure"])

    def test_a_press_away_places_another(self):
        o = self.o
        o.use_preset(o.library().get("tag-tangent"))
        self.click_doc(200, 200)
        self.click_doc(400, 250)
        self.assertEqual([s.extra.get("text") for s in o.history], ["TANGENT", "TANGENT"])

    def test_variant_text_and_parts_edit_the_selection(self):
        o = self.o
        o._set_mode("measure")
        self.drag_doc((100, 40), (100, 360))
        o._set_kit_variant_index(1)
        self.assertEqual(o.selection.variant, "rod")
        o._set_kit_parts(5)
        self.assertEqual(len(ck.Measure.segs(o.selection)), 5)
        o._set_mode("zone")
        self.drag_doc((200, 100), (300, 200))
        o._set_kit_text("WEAR")
        self.assertEqual(o.selection.extra["text"], "WEAR")

    def test_renders_on_screen_mirrored_and_in_the_export(self):
        o = self.o
        o.use_preset(o.library().get("an-proportion"))   # a note: a tag with an explanation
        self.drag_doc((300, 200), (380, 150))
        o._set_mode("measure")
        self.drag_doc((100, 40), (100, 360))
        self.assertTrue(o.grab().toImage().width() > 0)
        o.set_analysis(flip_h=True)
        self.assertTrue(o.grab().toImage().width() > 0)
        plain = o.capture_export()
        o.kit_legend = True
        with_legend = o.capture_export()
        self.assertGreater(with_legend.width() * with_legend.height(), plain.width() * plain.height(),
                           "no margin for it: the export grows to hold the legend")

    def _place_note(self, eid, a=(300, 200), b=(380, 150)):
        o = self.o
        o.use_preset(o.library().get(eid))
        self.drag_doc(a, b)
        return o.history.strokes[-1]

    def _ink_in(self, view_rect, background):
        """How many pixels in a window rect differ clearly from the margin."""
        self.o.toast_label.hide()
        img = self.o.grab().toImage()
        d = img.devicePixelRatio()
        bg = QColor(background)
        n = 0
        r = view_rect.toAlignedRect()
        for y in range(r.top(), r.bottom(), 3):
            for x in range(r.left(), r.right(), 3):
                c = img.pixelColor(int(x * d), int(y * d))
                if abs(c.red() - bg.red()) + abs(c.green() - bg.green()) + abs(c.blue() - bg.blue()) > 120:
                    n += 1
        return n

    def test_legend_follows_the_notes_on_the_canvas(self):
        o = self.o
        self._place_note("tx-edge-wear")
        self._place_note("an-balance", (100, 300), (160, 260))
        o.use_preset(o.library().get("tag-soften"))   # shorthand without a code: not a note
        self.click_doc(200, 100)
        entries = ck.legend_entries(o.history)
        self.assertEqual([e.extra["code"] for e in entries], ["TX-02", "AN-02"])
        self.assertEqual(entries[1].extra["discipline"], "anatomy")
        o._set_selection(entries[0])
        o._set_kit_text("Corners first")
        self.assertEqual(ck.legend_entries(o.history)[0].extra["text"], "Corners first")
        o.undo()   # the edit
        o.undo()   # the tag
        o.undo()   # AN-02
        self.assertEqual([e.extra["code"] for e in ck.legend_entries(o.history)], ["TX-02"])

    def test_showing_the_legend_makes_room_in_the_right_margin(self):
        o = self.o
        self.assertFalse(o.margin_enabled)
        self._place_note("tx-edge-wear")
        o.set_kit_legend(shown=True)
        self.assertTrue(o.margin_enabled)
        self.assertGreaterEqual(o.margins[1], int(o._legend_needed(ck.legend_entries(o.history))))
        area, _cols = o._legend_plan(ck.legend_entries(o.history))
        view = o.capture.transform().mapRect(area)
        self.assertGreater(self._ink_in(view, o.margin_color), 20, "the legend is drawn in the margin")
        o.set_kit_legend(shown=False)
        self.assertLess(self._ink_in(view, o.margin_color), 3, "hidden: the margin is empty again")
        self.assertTrue(o.margin_enabled, "hiding it leaves the margin as it is")

    def test_bottom_margin_grows_as_notes_are_added(self):
        o = self.o
        o.set_kit_legend(shown=True, side="bottom")
        self._place_note("tx-edge-wear")
        APP.processEvents()
        one = o.margins[2]
        for i, eid in enumerate(("tx-wear-reason", "tx-history", "lt-key")):
            self._place_note(eid, (100 + 100 * i, 300), (150 + 100 * i, 260))
        APP.processEvents()
        self.assertGreater(o.margins[2], one)
        rect, cols = o._legend_plan(ck.legend_entries(o.history))
        self.assertGreaterEqual(cols, 2, "columns across this capture's width")
        outer = o._legend_outer()
        self.assertLessEqual(rect.bottom(), outer.bottom(), "the grown margin holds every note")

    def test_legend_shown_and_exported_are_independent(self):
        o = self.o
        self._place_note("tx-edge-wear")
        o.set_kit_legend(shown=True)
        shown_only = o.capture_export().toImage()
        o.set_kit_legend(shown=False)
        plain = o.capture_export().toImage()
        self.assertEqual(shown_only, plain, "showing it on screen leaves the export alone")
        o.set_kit_legend(export=True)
        exported = o.capture_export().toImage()
        self.assertEqual(exported.size(), plain.size(), "in its margin: no band added")
        self.assertNotEqual(exported, plain)

    def test_mirrored_view_keeps_the_legend_readable_in_its_margin(self):
        o = self.o
        self._place_note("tx-edge-wear")
        o.set_kit_legend(shown=True)
        o.set_analysis(flip_h=True)
        view = o.capture.transform().mapRect(o._legend_plan(ck.legend_entries(o.history))[0])
        self.assertLess(view.center().x(), o.capture.transform().mapRect(o.capture.image_rect()).center().x(),
                        "the right margin is on the left in a mirrored view")
        self.assertGreater(self._ink_in(view, o.margin_color), 20)

    def test_a_placed_note_is_edited_on_its_own(self):
        o = self.o
        st = self._place_note("tx-edge-wear")
        o.edit_note(text="Corners", body="My words")
        o.edit_note(body="My words, refined")      # typing in one field: one step
        entry = ck.legend_entries(o.history)[0]
        self.assertEqual((entry.extra["text"], entry.extra["body"]), ("Corners", "My words, refined"))
        self.assertEqual(o.library().get("tx-edge-wear")["name"], "Edges wear first", "the library is untouched")
        o._show_note_editor(o.kit_note_btn)
        editor = o._note_editor
        self.addCleanup(editor.popup.close)
        self.assertEqual(editor.body.toPlainText(), "My words, refined")
        editor.code.setText("TX-99")
        editor._edit(code="TX-99")
        self.assertEqual(ck.legend_entries(o.history)[0].extra["code"], "TX-99")
        self.assertTrue(o.reset_note())
        self.assertEqual(o.selection.extra["body"], st.extra["body"])
        o.undo()   # the reset
        self.assertEqual(o.history.strokes[-1].extra["code"], "TX-99")

    def test_any_tag_becomes_a_note_with_a_code_or_text(self):
        o = self.o
        o.use_preset(o.library().get("tag-soften"))
        self.click_doc(200, 100)
        self.assertEqual(ck.legend_entries(o.history), [])
        o.edit_note(body="Soften the far edges so the near ones read.")
        self.assertEqual(len(ck.legend_entries(o.history)), 1)

    def test_export_holds_every_note_in_full(self):
        o = self.o
        ids = ("an-gesture", "an-balance", "an-landmarks", "an-proportion", "an-extremities", "an-overlap",
               "md-silhouette", "md-bevels", "tx-wear-reason", "tx-history", "lt-key", "cp-focal")
        for i, eid in enumerate(ids):
            self._place_note(eid, (40 + 40 * i, 60 + 20 * i), (60 + 40 * i, 40 + 20 * i))
        o.set_kit_legend(shown=True, side="right")
        APP.processEvents()
        plain_w = o.capture_export().width()
        o.set_kit_legend(export=True)
        out = o.capture_export()
        entries = ck.legend_entries(o.history)
        rect, cols = o._legend_plan(entries)
        self.assertGreater(cols, 1, "more columns rather than cut notes")
        self.assertGreaterEqual(out.width(), plain_w, "the export grows when the margin can't")
        img = QImage(round(rect.width() + 40), round(rect.height() + 40), QImage.Format.Format_ARGB32_Premultiplied)
        p = QPainter(img)
        _h, drawn = ck.paint_legend(p, QRectF(20, 20, rect.width(), rect.height()), entries, o._legend_scale(), cols)
        p.end()
        self.assertEqual(drawn, len(entries), "every note fits the planned rect")

    def test_heads_tall_on_the_canvas(self):
        o = self.o
        o.use_preset(o.library().get("heads-tall"))
        self.drag_doc((200, 20), (200, 380))
        st = o.selection
        self.assertEqual((st.shape, st.variant), ("measure", "heads"))
        self.assertIn("kit_marks", o._props_for(o._props_context()))
        self.assertNotIn("kit_parts", o._props_for(o._props_context()))
        chin = ck.KINDS["measure"].handles(st)["chin"]
        self.drag_doc((chin.x(), chin.y()), (chin.x(), chin.y() + 8))
        self.assertLess(ck.KINDS["measure"].heads(o.selection), 8.0)
        o._set_kit_marks("1 Chin, 4 Crotch")
        self.assertEqual(o.selection.extra["marks"], ((1.0, "Chin"), (4.0, "Crotch")))

    def test_every_instrument_fits_the_compact_toolbar(self):
        """A 1280-wide monitor at 200% (see test_ui_polish)."""
        o = self.o
        for tool in ck.ORDER:
            o._set_mode(tool)
            o._set_density("compact")
            top, row = o._row_widths()
            m = o.panel.layout().contentsMargins()
            self.assertLessEqual(max(top, row) + m.left() + m.right(), 640, tool)
        o._set_density("full")

    def test_save_the_selection_as_a_preset(self):
        o = self.o
        o._set_mode("flow")
        self.drag_doc((100, 300), (400, 200))
        o._set_kit_variant_index(1)
        o._show_library_panel(o.library_btn)
        panel = o._library_panel
        self.addCleanup(panel.popup.close)
        panel.name_field.setText("Lead to the face")
        panel._save_selected()
        saved = o.library().get("lead-to-the-face")
        self.assertIsNotNone(saved)
        self.assertEqual((saved["tool"], saved["variant"]), ("flow", "arrow"))
        self.assertTrue((Path(self._lib_tmp.name) / "Library" / lib.USER_FILE).is_file())


if __name__ == "__main__":
    unittest.main()
