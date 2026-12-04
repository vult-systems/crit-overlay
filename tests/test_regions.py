"""Regions with treatments (#37): a rectangle, ellipse or lasso is a region;
its outline, fill, hatch and Dim the rest (a spotlight) change at any time
without redrawing it."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPointF  # noqa: E402

from crit_overlay import brush  # noqa: E402
from crit_overlay import selection as sel_mod  # noqa: E402
from tests.test_context_controls import LibraryCase  # noqa: E402
from tests.test_critique import GRAB_COLOR  # noqa: E402

APP = qt_env.app


class RegionTests(LibraryCase):
    def rect(self, a=(100, 100), b=(260, 220)):
        o = self.o
        o._set_mode("rect")
        self.drag_doc(a, b)
        st = o.history.strokes[-1]
        o._set_mode("select")
        o._set_selection(st)
        return st

    def test_treatments_change_without_redrawing(self):
        o = self.o
        st = self.rect()
        points = [p for p, _ in st.points]
        o._set_fill(hatch="cross")
        o._set_fill(on=True, opacity=0.5)
        new = o.selection
        self.assertEqual((brush.hatch_of(new), brush.fill_color(new) is not None), ("cross", True))
        self.assertEqual([p for p, _ in new.points], points, "the same region")
        self.assertTrue(sel_mod.hit(new, QPointF(180, 160), 2), "shown inside: hit inside")
        o._set_fill(hatch="none", on=False)
        self.assertEqual((brush.hatch_of(o.selection), brush.fill_color(o.selection)), (None, None))

    def test_dim_the_rest_makes_any_region_a_spotlight(self):
        o = self.o
        self.rect()
        o._set_spot(dim=0.8)
        o._set_fill(dim=True)
        self.assertTrue(brush.dims(o.selection))
        self.assertEqual(o._props_context(), "select_spotlight", "its row: the spotlight's")
        self.assertIn("fill", o._props_for("select_spotlight"), "with its treatments")
        self.assertEqual(self.shown(180, 160)[:3], GRAB_COLOR.getRgb()[:3], "lit inside")
        self.assertLess(self.shown(400, 300)[1], 80, "dimmed outside")
        o._set_fill(dim=False)
        self.assertFalse(brush.dims(o.selection))
        self.assertEqual(self.shown(400, 300)[:3], GRAB_COLOR.getRgb()[:3])

    def test_the_outline_goes_only_while_something_else_shows_it(self):
        o = self.o
        self.rect()
        o._set_fill(outline=False)
        self.assertTrue(brush.has_outline(o.selection), "an empty region keeps its outline")
        o._set_fill(hatch="hatch")
        o._set_fill(outline=False)
        self.assertFalse(brush.has_outline(o.selection))
        o._set_fill(hatch="none")
        self.assertTrue(brush.has_outline(o.selection), "nothing else shows it: the outline is back")

    def test_a_spotlight_changes_shape_in_place(self):
        o = self.o
        o._set_mode("spotlight")
        o._set_spot(edge=False)
        self.drag_doc((100, 100), (300, 240))
        st = o.history.strokes[-1]
        box = brush.shape_path(st).boundingRect()
        o._set_spot(shape="lasso")
        lasso = o.history.strokes[-1]
        self.assertEqual(lasso.shape, "lasso")
        self.assertGreater(len(lasso.points), 8, "the ellipse's outline as its points")
        self.assertTrue(brush.dims(lasso))
        o._set_spot(shape="rect")
        r = brush.shape_path(o.history.strokes[-1]).boundingRect()
        self.assertAlmostEqual(r.width(), box.width(), delta=2)
        self.assertEqual(len(o.history), 1, "reshaped, never redrawn")

    def test_the_next_region_takes_the_tools_treatments(self):
        o = self.o
        o._set_mode("ellipse")
        o._set_fill(hatch="hatch")
        self.drag_doc((100, 100), (200, 180))
        self.assertEqual(brush.hatch_of(o.history.strokes[-1]), "hatch")
        o._set_mode("lasso")
        self.assertEqual(o.fill_state()["hatch"], "hatch", "every region tool shares them")


if __name__ == "__main__":
    unittest.main()
