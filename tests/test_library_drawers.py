"""The Crit Library in three drawers (#37): Instruments (one strong version
of each, its variant in the properties row), Crit notes (shorthand, then
notes by discipline), Presets (starting points with content, then yours),
and one search across them."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from crit_overlay import crit_kinds as ck  # noqa: E402
from crit_overlay import library_builtin  # noqa: E402
from crit_overlay.library_panel import LibraryPanel  # noqa: E402
from tests.test_context_controls import LibraryCase  # noqa: E402

APP = qt_env.app


class DrawerTests(LibraryCase):
    def panel(self):
        p = LibraryPanel(self.o)
        self.addCleanup(p.popup.close)
        p.show_at(self.o.library_btn)
        return p

    def listed(self, p):
        return [e["id"] for e, _row in p.rows]

    def test_instruments_one_per_instrument(self):
        p = self.panel()
        p._set_drawer("instruments")
        names = [row.text() for _e, row in p.rows]
        expected = [ck.KINDS[t].name for _f, tools in (("", ("measure", "angle", "rhythm", "align")),
                                                         ("", ("taper", "shape", "plane", "bevel", "push")),
                                                         ("", ("zone", "gradient", "light")), ("", ("flow",)))
                    for t in tools]
        self.assertEqual(names, expected, "13 instruments, by family")
        plane = next(e for e, row in p.rows if row.text() == ck.KINDS["plane"].name)
        p._pick(plane)
        self.assertEqual(self.o.mode, "plane")
        self.assertEqual(self.o._kit_settings("plane")[0], "hard", "the default; others in the row")

    def test_variants_are_the_rows_not_entries_yet_still_resolve(self):
        p = self.panel()
        shown = set()
        for key, _label in (("instruments", ""), ("notes", ""), ("presets", "")):
            p._set_drawer(key)
            shown |= set(self.listed(p))
        for hidden in ("plane-ridge", "light-rim", "measuring-rod", "taper-bulge", "rhythm-grow"):
            self.assertNotIn(hidden, shown, hidden)
            self.assertIsNotNone(self.o.library().get(hidden), "kept for saved settings and shared files")
        self.o.use_preset(self.o.library().get("light-rim"))
        self.assertEqual(self.o._kit_settings("light")[0], "rim", "an old preset id still arms its variant")

    def test_crit_notes_shorthand_then_disciplines(self):
        p = self.panel()
        p._set_drawer("notes")
        ids = self.listed(p)
        self.assertIn("tag-tangent", ids)
        self.assertTrue(any(self.o.library().get(i).get("kind") == "note" for i in ids))
        self.assertFalse(p.disc_chips.isHidden(), "the discipline chips: here")
        p._set_drawer("instruments")
        self.assertTrue(p.disc_chips.isHidden(), "and only here")

    def test_presets_starting_points_then_yours(self):
        o = self.o
        o.use_preset(o.library().get("proportion"))
        self.drag_doc((100, 40), (100, 360))
        p = self.panel()
        self.assertEqual(p.drawer, "presets", "an instrument selected to save: the Presets drawer")
        self.assertFalse(p.save_btn.isHidden())
        self.assertEqual(set(self.listed(p)), set(library_builtin.STARTING_POINTS))
        p.name_field.setText("My canon")
        p._save_selected()
        self.assertIn("my-canon", self.listed(p))
        p._set_drawer("instruments")
        self.assertTrue(p.save_btn.isHidden(), "saving lives with Presets")

    def test_one_search_across_the_drawers(self):
        p = self.panel()
        p.search.setText("rim")
        ids = self.listed(p)
        self.assertNotIn("light-rim", ids, "an instrument is found as itself, not a variant")
        p.search.setText("light")
        self.assertIn("light-key", self.listed(p), "the Light instrument, by its name")
        p.search.setText("tangent")
        self.assertIn("tag-tangent", self.listed(p))

    def test_every_drawers_rows_take_the_panel_style(self):
        o = self.o
        o._set_appearance("dark")
        self.addCleanup(o._set_appearance, "light")
        p = self.panel()
        APP.processEvents()
        row = p.plates_row   # shown by the first drawer before the panel was
        im = row.grab().toImage()
        self.assertEqual(im.pixelColor(im.width() // 2, 3).alpha(), 0, "themed, not a native button")

if __name__ == "__main__":
    unittest.main()
