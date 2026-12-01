"""Callout connector geometry, shape fills, the marker Next slider and the
geometric defaults as saved preferences."""

import math
import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPointF, QRectF  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402

from crit_overlay import brush  # noqa: E402
from crit_overlay import overlay as overlay_module  # noqa: E402
from crit_overlay.config import AppConfig  # noqa: E402
from crit_overlay.critique_popup import NEXT_STEP_PX  # noqa: E402
from tests.test_critique import CritiqueCase  # noqa: E402
from tests.test_ui_polish import mouse  # noqa: E402

APP = qt_env.app


def _distance(p, a, b):
    """Signed distance from p to the line through a and b."""
    dx, dy = b.x() - a.x(), b.y() - a.y()
    return ((p.x() - a.x()) * dy - (p.y() - a.y()) * dx) / math.hypot(dx, dy)


class ConnectorTests(unittest.TestCase):
    def test_circles_get_their_outer_tangents(self):
        for src, dest in ((QRectF(10, 60, 20, 20), QRectF(80, 0, 80, 80)),      # different sizes
                          (QRectF(0, 0, 30, 30), QRectF(100, 100, 30, 30)),     # equal, diagonal
                          (QRectF(200, 50, 16, 16), QRectF(20, 10, 96, 96))):   # view on the left
            lines = brush.connector_lines("ellipse", src, dest)
            self.assertEqual(len(lines), 2)
            sides = []
            for a, b in lines:
                d_src = _distance(src.center(), a, b)
                d_dest = _distance(dest.center(), a, b)
                self.assertAlmostEqual(abs(d_src), src.width() / 2, delta=src.width() * 1e-3, msg="touches the source")
                self.assertAlmostEqual(abs(d_dest), dest.width() / 2, delta=dest.width() * 1e-3,
                                       msg="touches the view")
                self.assertGreater(d_src * d_dest, 0, "outer: both circles on one side")
                sides.append(math.copysign(1, d_src))
            self.assertEqual(sorted(sides), [-1, 1], "one tangent on each side")

    def test_rects_join_their_outer_corners(self):
        src, dest = QRectF(10, 60, 20, 16), QRectF(80, 0, 100, 80)
        lines = brush.connector_lines("rect", src, dest)
        self.assertEqual(len(lines), 2)
        src_corners = {(c.x(), c.y()) for c in (src.topLeft(), src.topRight(), src.bottomLeft(), src.bottomRight())}
        dest_corners = {(c.x(), c.y()) for c in (dest.topLeft(), dest.topRight(), dest.bottomLeft(),
                                                 dest.bottomRight())}
        for a, b in lines:
            self.assertIn((a.x(), a.y()), src_corners)
            self.assertIn((b.x(), b.y()), dest_corners)
            for r in (src, dest):   # neither line enters a rect
                for t in (0.25, 0.5, 0.75):
                    p = QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t)
                    self.assertFalse(r.adjusted(0.01, 0.01, -0.01, -0.01).contains(p))

    def test_overlapping_regions_have_no_connectors(self):
        self.assertEqual(brush.connector_lines("ellipse", QRectF(0, 0, 50, 50), QRectF(30, 30, 80, 80)), [])

    def test_the_canvas_uses_the_same_geometry(self):
        from crit_overlay.models import Stroke
        st = Stroke(QColor("red"), 1, 1, shape="callout")
        st.variant = "ellipse"
        st.points = [(QPointF(30, 70), brush.SHAPE_PRESSURE)]
        st.extra = {"src_size": (20, 20), "dest": QRectF(80, 0, 80, 80)}
        self.assertEqual(brush.callout_lines(st), brush.connector_lines("ellipse", QRectF(20, 60, 20, 20),
                                                                        QRectF(80, 0, 80, 80)))


class FillTests(CritiqueCase):
    def rect(self, a=(100, 100), b=(260, 200)):
        self.drag_doc(a, b)
        return self.o.history.strokes[-1]

    def test_fill_is_off_by_default_and_its_own_color_and_opacity(self):
        o = self.o
        o._set_mode("rect")
        self.assertEqual(o.fill_state()["on"], False)
        plain = self.rect()
        self.assertIsNone(brush.fill_color(plain))
        o._set_mode("ellipse")   # nothing just made: the next one
        o._set_fill(on=True, color="#0000ff", opacity=0.4)
        e = self.rect((300, 100), (460, 200))
        self.assertEqual(brush.fill_color(e).name(), "#0000ff")
        self.assertAlmostEqual(brush.fill_color(e).alphaF(), 0.4, places=2)
        self.assertEqual(e.color.name(), "#ff0000", "the outline keeps its own color")
        layer, origin = brush.render_shape_layer(e, 1.0)
        inside = layer.toImage().pixelColor(round(380 - origin.x()), round(150 - origin.y()))
        self.assertEqual((inside.red(), inside.blue()), (0, 255))
        self.assertAlmostEqual(inside.alphaF(), 0.4, delta=0.02, msg="the fill's own opacity")
        self.assertEqual(brush.composite_opacity(e), 1.0)
        # Shown and exported with it.
        self.assertGreater(self.shown(380, 150)[2], 60)
        shot = o.capture_export().toImage()
        d = o.capture.dpr
        self.assertGreater(shot.pixelColor(round(380 * d), round(150 * d)).blue(), 60)

    def test_fill_only_and_lines_have_no_fill(self):
        o = self.o
        o._set_mode("rect")
        o._set_fill(outline=False)
        self.assertTrue(o.fill_state()["outline"], "no fill: the outline stays")
        o._set_fill(on=True, outline=False)
        r = self.rect()
        self.assertFalse(brush.has_outline(r))
        layer, origin = brush.render_shape_layer(r, 1.0)
        edge = layer.toImage().pixelColor(round(100 - origin.x()), round(150 - origin.y()))
        self.assertEqual(edge.red() > 200 and edge.green() < 60 and edge.alpha() > 200, False, "no outline")
        o._set_fill(on=False)
        self.assertTrue(o.fill_state()["outline"], "turning the fill off brings the outline back")
        self.assertIsNone(brush.fill_color(o.history.strokes[-1]), "the rectangle just made follows")
        o._set_mode("line")
        self.assertTrue(o._props_sections["fill"].isHidden(), "lines and arrows: no fill")
        o._set_mode("rect")
        self.assertFalse(o._props_sections["fill"].isHidden())

    def test_select_transform_undo_with_a_fill(self):
        o = self.o
        o._set_mode("rect")
        o._set_fill(on=True, color="#00ff00", opacity=0.5)
        r = self.rect()
        o._set_mode("select")
        self.click_doc(180, 150)   # inside: a filled shape is hit anywhere
        self.assertIs(o.selection, r)
        steps = len(o.history.undo_stack)
        o._set_fill(opacity=0.8)
        self.assertAlmostEqual(brush.fill_color(o.selection).alphaF(), 0.8, places=2)
        self.assertAlmostEqual(o.shape_fill["opacity"], 0.5, msg="editing a selection leaves the next one's")
        self.assertEqual(len(o.history.undo_stack), steps + 1)
        o._set_rotation(30)
        self.assertEqual(o.selection.extra["fill"], "#00ff00", "a transformed copy keeps its fill")
        o.duplicate_selection()
        self.assertEqual(o.selection.extra["fill"], "#00ff00")
        o.undo()
        o.undo()
        o.undo()
        self.assertAlmostEqual(brush.fill_color(o.history.strokes[-1]).alphaF(), 0.5, places=2)

    def test_fill_panel_and_color_picker(self):
        o = self.o
        o._set_mode("ellipse")
        o._show_fill_popup(o.fill_btn)
        pop = o._fill_popup
        self.addCleanup(pop.close)
        self.assertFalse(pop.opacity.isEnabled())
        pop.fill_row.click()
        self.assertTrue(o.shape_fill["on"])
        pop.opacity.setValue(60)
        self.assertAlmostEqual(o.shape_fill["opacity"], 0.6)
        o._show_fill_color_popup(pop.color_row)
        cp = o._fill_color_popup
        self.addCleanup(cp.close)
        cp._set(QColor("#123456"))
        self.assertEqual(o.shape_fill["color"], "#123456")
        self.assertEqual(o.color.name(), "#ff0000", "the drawing color is separate")


class NextSliderTests(CritiqueCase):
    def test_track_covers_a_critique_and_typing_goes_higher(self):
        o = self.o
        o._set_mode("marker")
        f = o.marker_next_field
        self.assertEqual((f.lo, f.hi, f.limit), (1, 99, 999))
        f.setValue(5)
        mouse(f, "press", 60)
        mouse(f, "move", 60 + NEXT_STEP_PX * 3 + 2)
        mouse(f, "release", 60 + NEXT_STEP_PX * 3 + 2)
        self.assertEqual(o.marker_next, 8, "one number per step, not hundreds")
        f.stepBy(1)
        self.assertEqual(o.marker_next, 9)
        f.entry.setText("250")
        f._apply_entry()
        self.assertEqual((o.marker_next, f.value(), f.text()), (250, 250, "250"))
        pop = self.panel()
        self.assertEqual(pop.marker_next.value(), 250, "the panel shows it too")
        pop.marker_next.setValue(12)
        self.assertEqual((o.marker_next, f.value()), (12, 12))
        self.click_doc(150, 150)
        self.assertEqual((o.history.strokes[-1].text, f.value()), ("12", 13))
        self.assertFalse(pop.isVisible(), "placing a marker closed the panel")
        o.restart_numbering()
        self.assertEqual((f.value(), self.panel().marker_next.value()), (1, 1))


class SavedGeometryTests(CritiqueCase):
    def test_choices_survive_a_restart_and_factory_reset_restores_defaults(self):
        o = self.o
        o._set_mode("rect")
        o._set_line_style("solid")
        o._set_outline(3, "shape")
        o._set_line_style("dashed", "callout")
        o._set_outline(2.5, "marker")
        o._set_marker_look("filled")
        o._flush_settings()
        again = overlay_module.Overlay(screen_mode="primary")   # the same settings file
        self.addCleanup(again.deleteLater)
        self.addCleanup(again._pass_through_badge.close)
        self.addCleanup(again._settings_save_timer.stop)
        self.assertEqual(again.line_styles, {"shape": "solid", "callout": "dashed", "spotlight": "dotted"})
        self.assertEqual(again.outlines, {"shape": 3.0, "callout": 1.5, "spotlight": 1.5, "marker": 2.5})
        self.assertEqual(again.marker_look, "filled")
        again.reset_to_factory_defaults()
        self.assertEqual(set(again.line_styles.values()), {"dotted"})
        self.assertEqual(set(again.outlines.values()), {1.5})
        self.assertEqual(again.marker_look, "dotted")
        self.assertEqual(AppConfig(again._config.path).load()["line_styles"]["shape"], "dotted")

    def test_a_fresh_file_starts_dotted(self):
        saved = AppConfig(self.o._config.path + ".fresh.ini").load()
        self.assertEqual(saved["line_styles"], dict.fromkeys(("shape", "callout", "spotlight"), "dotted"))
        self.assertEqual(set(saved["outlines"].values()), {1.5})
        self.assertEqual(saved["marker_look"], "dotted")


if __name__ == "__main__":
    unittest.main()
