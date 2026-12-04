"""Dotted geometry by default, marker appearances, the critique tools in
the properties row with their quick controls, and one editing rule for
geometric and critique settings."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402

from crit_overlay import brush, strokes  # noqa: E402
from crit_overlay import guides as guides_mod  # noqa: E402
from crit_overlay.models import CRITIQUE, SHAPES, Stroke  # noqa: E402
from tests.test_critique import CritiqueCase  # noqa: E402

APP = qt_env.app


class DefaultsTests(CritiqueCase):
    def made(self, mode, a=(100, 100), b=(220, 180)):
        o = self.o
        o._set_mode(mode)
        if mode == "marker":
            self.click_doc(*a)
        else:
            self.drag_doc(a, b)
        return o.history.strokes[-1]

    def test_every_geometric_tool_starts_dotted_at_one_and_a_half_px(self):
        o = self.o
        for mode in SHAPES + CRITIQUE:
            with self.subTest(mode=mode):
                st = self.made(mode)
                self.assertEqual(o._tool_of(st), mode)
                self.assertTrue(brush.is_outlined(st))
                self.assertAlmostEqual(brush.line_width(st) * o._view_scale(), 1.5, places=6)
                if mode == "marker":
                    self.assertEqual(brush.marker_look(st), "dotted")
                else:
                    self.assertEqual(brush.line_style(st), "dotted")
                # The pen draws dots exactly the width: no multiplier.
                pen = brush.stroke_pen(st, QColor("red"), "dotted")
                self.assertAlmostEqual(pen.widthF(), brush.line_width(st), places=6)
                self.assertEqual(list(pen.dashPattern())[1], strokes.DEFAULT_SPACING)
        g = guides_mod.GuideSettings()
        self.assertEqual((g.style, g.thickness), ("dotted", 1.5))
        self.assertAlmostEqual(g.pen(g.thickness, True).widthF(), 1.5)

    def test_factory_reset_brings_the_dotted_defaults_back(self):
        o = self.o
        o._set_mode("rect")
        o._set_line_style("solid")
        o._set_outline(6, "shape")
        o._set_marker_look("filled")
        o._set_outline(4, "callout")
        o.reset_to_factory_defaults()
        self.assertEqual(o.line_styles, {"shape": "dotted", "callout": "dotted", "spotlight": "dotted"})
        self.assertEqual(set(o.outlines.values()), {1.5})
        self.assertEqual(o.marker_look, "dotted")

    def test_existing_annotations_keep_their_look(self):
        """Annotations made before outlines (no "outline" key) draw as they
        did: the first engine's width and 1.5x dots."""
        legacy = Stroke(QColor("red"), 6, 1.0, shape="rect")
        legacy.points = [(QPointF(10, 10), brush.SHAPE_PRESSURE), (QPointF(90, 60), brush.SHAPE_PRESSURE)]
        legacy.extra["line"] = "dotted"
        self.assertAlmostEqual(brush.line_width(legacy), brush.shape_width(6))
        pen = brush.stroke_pen(legacy, QColor("red"))
        self.assertAlmostEqual(pen.widthF(), brush.shape_width(6) * strokes.LEGACY_DOT_WEIGHT)
        marker = Stroke(QColor("red"), 6, 1.0, shape="marker")
        self.assertEqual(brush.marker_look(marker), "filled", "markers made before appearances stay filled")
        spot = Stroke(QColor("red"), 2, 1.0, shape="spotlight")
        self.assertEqual(brush.line_style(spot), "solid")

    def test_dots_keep_their_size_and_spacing_in_the_export(self):
        o = self.o
        o._set_mode("line")
        o._set_outline(3, "shape")
        self.drag_doc((60, 200), (540, 200))
        line = o.history.strokes[-1]
        self.assertEqual(brush.line_style(line), "dotted")
        shot = o.capture_export().toImage()
        d = o.capture.dpr
        y = round(200 * d)
        on = [shot.pixelColor(x, y).red() > 200 and shot.pixelColor(x, y).green() < 100
              for x in range(round(80 * d), round(520 * d))]
        starts = [i for i in range(1, len(on)) if on[i] and not on[i - 1]]
        self.assertGreater(len(starts), 20, "separate dots")
        runs = []
        for s in starts:
            n = 0
            while s + n < len(on) and on[s + n]:
                n += 1
            runs.append(n)
        diameter = sum(runs) / len(runs)
        width = brush.line_width(line) * d   # export px
        self.assertAlmostEqual(diameter, width, delta=1.2, msg="dots as wide as the outline")
        gaps = [b - a for a, b in zip(starts, starts[1:])]
        self.assertLessEqual(max(gaps) - min(gaps), 1, "evenly spaced")
        self.assertAlmostEqual(sum(gaps) / len(gaps), width * strokes.DEFAULT_SPACING, delta=1.0)


class MarkerAppearanceTests(CritiqueCase):
    def test_three_appearances_for_circles_and_squares(self):
        o = self.o
        o._set_mode("marker")
        o._set_marker_size(40)
        o._set_outline(3, "marker")
        for variant in ("circle", "square"):
            o._set_mode("marker")
            o._set_marker_style(variant)
            for i, look in enumerate(("dotted", "solid", "filled")):
                with self.subTest(variant=variant, look=look):
                    o._set_mode("marker")
                    o._set_marker_look(look)
                    x = 80 + i * 120 + (0 if variant == "circle" else 40)
                    y = 100 if variant == "circle" else 260
                    self.click_doc(x, y)
                    m = o.history.strokes[-1]
                    self.assertEqual((m.variant, brush.marker_look(m)), (variant, look))
                    layer, origin = brush.render_shape_layer(m, 1.0)
                    img = layer.toImage()
                    r = brush.local_rect(m).translated(-origin.x(), -origin.y())
                    # Inside, off the number: filled only.
                    inside = img.pixelColor(round(r.center().x() - r.width() * 0.3), round(r.center().y()))
                    self.assertEqual(inside.alpha() > 128, look == "filled")
                    # Along the left edge: every appearance draws there;
                    # dotted leaves gaps, solid none.
                    edge_x = round(r.left() + brush.line_width(m) / 2)
                    column = [img.pixelColor(edge_x, round(r.center().y() + dy)).alpha() > 128
                              for dy in range(-6, 7)]
                    if look == "dotted":
                        self.assertTrue(any(column) and not all(column), "dots along the outline")
                    else:
                        self.assertTrue(all(column), "a continuous edge")

    def test_auto_number_color_follows_the_appearance(self):
        m = Stroke(QColor("#1c3faa"), 1, 1, shape="marker")
        m.extra["look"] = "dotted"
        self.assertEqual(brush.marker_text_color(m).name(), "#1c3faa", "the outline's color")
        m.extra["look"] = "filled"
        self.assertEqual(brush.marker_text_color(m).name(), "#ffffff", "contrasting on a fill")
        m.extra["look"] = "solid"
        m.extra["text"] = "dark"
        self.assertEqual(brush.marker_text_color(m).name(), "#111113")

    def test_marker_settings_configure_the_next_marker_only(self):
        o = self.o
        o._set_mode("marker")
        self.click_doc(100, 100)
        self.click_doc(200, 100)
        m = o.history.strokes[-1]
        steps = len(o.history.undo_stack)
        # Appearance, shape, size, color, opacity: the next marker, never
        # the one just placed.
        o._set_marker_look("solid")
        o._set_marker_style("square")
        o._set_marker_size(48)
        o._set_outline(3, "marker")
        o._set_marker_text("dark")
        o._set_color(QColor(0, 0, 255))
        o._set_opacity(50)
        self.assertIs(o.history.strokes[-1], m, "the placed marker is untouched")
        self.assertEqual((brush.marker_look(m), m.variant, m.opacity), ("dotted", "circle", 1.0))
        self.assertEqual(len(o.history.undo_stack), steps, "no edit steps")
        self.assertEqual(o.marker_next, 3, "the numbering goes on")
        self.click_doc(300, 100)
        n = o.history.strokes[-1]
        self.assertEqual((n.text, brush.marker_look(n), n.variant, n.extra["text"]), ("3", "solid", "square", "dark"))
        self.assertAlmostEqual(brush.local_rect(n).width() * o._view_scale(), 48, delta=0.01)
        self.assertAlmostEqual(n.size * o._view_scale(), 3, places=6)
        self.assertEqual((n.color.name(), n.opacity), ("#0000ff", 0.5))
        o.undo()
        self.assertEqual(o.marker_next, 3, "undoing marker 3 gives its number back")
        # A selected marker: only it changes.
        o._set_mode("select")
        self.click_doc(100, 100)
        o._set_marker_look("filled")
        self.assertEqual(brush.marker_look(o.selection), "filled")
        self.assertEqual(o.marker_look, "solid", "editing a selection leaves the next marker's")

    def test_panel_diagram_and_outline_follow_the_appearance(self):
        o = self.o
        o._set_mode("marker")
        pop = self.panel()
        self.assertTrue(pop.marker_look["dotted"].isChecked())
        self.assertTrue(pop.marker_outline.isEnabled())
        pop.marker_look["filled"].click()
        self.assertEqual(o.marker_look, "filled")
        self.assertFalse(pop.marker_outline.isEnabled(), "no outline to size on a filled marker")
        pop.marker_look["solid"].click()
        pop.marker_outline.setValue(2.5)
        self.assertEqual(o.outlines["marker"], 2.5)
        self.click_doc(300, 300)
        m = o.history.strokes[-1]
        self.assertAlmostEqual(m.size * o._view_scale(), 2.5, places=6)
        self.assertEqual(brush.marker_look(m), "solid")
        pop.diagram.grab()   # paints every appearance branch without error


class CritiqueRowTests(CritiqueCase):
    def top_row(self):
        lay = self.o.panel.layout().itemAt(0).layout()
        return [lay.itemAt(i).widget() for i in range(lay.count()) if lay.itemAt(i).widget() is not None]

    def test_three_tools_in_the_row_and_the_toolbar_keeps_one(self):
        o = self.o
        o._set_mode("brush")
        before = self.top_row()
        for mode in CRITIQUE + ("select",):
            o._set_mode(mode)
            self.assertEqual(self.top_row(), before, "the main toolbar's tools are unchanged")
        for mode in CRITIQUE:
            o._set_mode(mode)
            with self.subTest(mode=mode):
                self.assertFalse(o._props_sections["critique"].isHidden())
                self.assertEqual(list(o.critique_tool_btns), ["callout", "spotlight", "marker"])
                self.assertTrue(all(not b.isHidden() for b in o.critique_tool_btns.values()), "all three visible")
                self.assertEqual([t for t, b in o.critique_tool_btns.items() if b.isChecked()], [mode])
                self.assertEqual(o.critique_tool_btns[mode].objectName(), "PropsTool", "Sage when active")

    def test_picking_toggling_and_switching_panels(self):
        o = self.o
        o._set_mode("brush")
        o.critique_tool_btns["spotlight"].click()
        pop = o._critique_popup
        self.addCleanup(pop.close)
        self.assertEqual((o.mode, pop.isVisible(), pop.name.text()), ("spotlight", True, "Spotlight"))
        pop._hidden_at = 0.0
        o.critique_tool_btns["spotlight"].click()           # the active one again: closes
        self.assertFalse(pop.isVisible())
        self.assertTrue(o.critique_tool_btns["spotlight"].isChecked(), "and stays the tool")
        pop._hidden_at = 0.0
        o.critique_tool_btns["spotlight"].click()           # and opens
        self.assertTrue(pop.isVisible())
        o.critique_tool_btns["marker"].click()              # another: its panel
        self.assertEqual((o.mode, pop.isVisible(), pop.name.text()), ("marker", True, "Numbered marker"))
        o._cycle_critique()                                 # K still cycles, and the panel follows
        self.assertEqual((o.mode, pop.name.text()), ("callout", "Detail callout"))
        self.assertTrue(o.critique_tool_btns["callout"].isChecked())
        # Starting an annotation dismisses the panel; the tool stays.
        o._set_mode("marker")
        self.assertTrue(pop.isVisible())
        self.click_doc(150, 150)
        self.assertFalse(pop.isVisible())
        self.assertEqual(o.mode, "marker")
        self.assertEqual(o.history.strokes[-1].shape, "marker")

    def test_quick_controls_share_the_panels_state(self):
        o = self.o
        o.critique_tool_btns["callout"].click()
        pop = o._critique_popup
        self.addCleanup(pop.close)
        self.assertEqual({n for n, w in o._props_sections.items() if not w.isHidden()},
                         {"critique", "callout_zoom", "line_style", "outline", "color"})
        o.callout_zoom_field.setValue(350)
        self.assertEqual((o.callout_mag, pop.callout_zoom.value()), (3.5, 350))
        o.outline_field.setValue(4.0)
        self.assertEqual(o.outlines["callout"], 4.0)
        self.assertFalse(hasattr(pop, "callout_outline"), "one place for it: the row")
        o.critique_tool_btns["spotlight"].click()
        self.assertEqual({n for n, w in o._props_sections.items() if not w.isHidden()},
                         {"critique", "spot_dim", "line_style", "outline", "color"})
        o.spot_dim_field.setValue(30)
        self.assertEqual((o.spot_dim, pop.spot_dim.value()), (0.3, 30))
        self.assertEqual(o.outline_field.value(), 1.5, "the spotlight's own outline")
        pop.spot_edge.click()                                # edge off: no outline to size
        self.assertFalse(o.outline_field.isEnabled())
        o.critique_tool_btns["marker"].click()
        self.assertEqual({n for n, w in o._props_sections.items() if not w.isHidden()},
                         {"critique", "marker_size", "marker_next", "opacity", "color"})
        o.marker_size_field.setValue(44)
        self.assertEqual((o.marker_size, pop.marker_size.value()), (44, 44))
        pop.marker_next.setValue(9)
        self.assertEqual(o.marker_next_field.value(), 9)
        self.click_doc(200, 200)
        self.assertEqual((o.history.strokes[-1].text, o.marker_next_field.value()), ("9", 10))


class EditRuleTests(CritiqueCase):
    def test_just_made_callout_takes_line_style_and_so_does_the_next(self):
        """The reported bug: a just-made callout's line style changed only
        the next one."""
        o = self.o
        o._set_mode("callout")
        self.drag_doc((100, 150), (140, 190))
        co = o.history.strokes[-1]
        steps = len(o.history.undo_stack)
        o._set_line_style("solid")                 # the row's (the active tool's) family
        self.assertEqual(brush.line_style(o.history.strokes[-1]), "solid", "the callout just made")
        self.assertEqual(o.line_styles["callout"], "solid", "and the next")
        self.assertEqual(o.line_style, "dotted", "shapes keep theirs")
        self.assertEqual(len(o.history.undo_stack), steps + 1)
        o.undo()
        self.assertIs(o.history.strokes[-1], co)

    def test_shapes_follow_the_same_rule(self):
        o = self.o
        o._set_mode("rect")
        o._set_line_style("dashed")                # nothing made: the next one
        self.assertEqual(o.line_style, "dashed")
        self.drag_doc((100, 100), (200, 160))
        self.assertEqual(brush.line_style(o.history.strokes[-1]), "dashed")
        o._set_line_style("solid")                 # just made: it and the next
        o.outline_field.setValue(4)
        rect = o.history.strokes[-1]
        self.assertEqual((brush.line_style(rect), o.line_style), ("solid", "solid"))
        self.assertAlmostEqual(rect.size * o._view_scale(), 4, places=6)
        self.assertEqual(o.outlines["shape"], 4)
        o._set_mode("select")                      # selected: only it
        o._set_selection(rect)
        o._set_line_style("dotted")
        o.outline_field.setValue(2)
        self.assertEqual(brush.line_style(o.selection), "dotted")
        self.assertAlmostEqual(o.selection.size * o._view_scale(), 2, places=6)
        self.assertEqual((o.line_style, o.outlines["shape"]), ("solid", 4))
        o._set_mode("ellipse")                     # another tool: nothing just made
        o._set_line_style("dashed")
        self.assertEqual(brush.line_style(o.history.strokes[-1]), "dotted", "the rectangle is left alone")

    def test_spotlight_line_style_and_outline(self):
        o = self.o
        o._set_mode("spotlight")
        self.drag_doc((100, 100), (220, 200))
        o.line_style_btns["dashed"].click()        # the properties row
        o.outline_field.setValue(3)
        sp = o.history.strokes[-1]
        self.assertEqual(brush.line_style(sp), "dashed")
        self.assertAlmostEqual(brush.line_width(sp) * o._view_scale(), 3, places=6)
        self.assertEqual((o.line_styles["spotlight"], o.outlines["spotlight"]), ("dashed", 3))


if __name__ == "__main__":
    unittest.main()
