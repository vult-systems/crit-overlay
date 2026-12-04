"""Export settings in one place (#37): the Canvas HUD's Export panel holds
every "in the saved image" switch (guides, view mode, the notes legend);
the guides, view mode and library panels no longer repeat them."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from tests.test_context_controls import LibraryCase  # noqa: E402

APP = qt_env.app


class ExportPanelTests(LibraryCase):
    def test_every_export_switch_is_in_the_hud(self):
        o = self.o
        hud = o.canvas_strip
        hud._show_export_menu()
        self.addCleanup(hud.export_menu.close)
        o.set_guides(kinds={"thirds"}, visible=True)
        o.set_analysis(mode="grayscale")
        hud.sync_export()
        before = (o.guides.include_in_export, o.analysis.include_in_export, o.kit_legend)
        for key in ("guides", "analysis", "legend"):
            hud.export_rows[key].click()
        self.assertEqual((o.guides.include_in_export, o.analysis.include_in_export, o.kit_legend),
                         tuple(not b for b in before))
        self.assertEqual([hud.export_rows[k].isChecked() for k in ("guides", "analysis", "legend")],
                         [not b for b in before], "the rows show what was set")

    def test_the_other_panels_no_longer_repeat_them(self):
        hud = self.o.canvas_strip
        self.assertFalse(hasattr(hud.guides_panel, "export_row"))
        self.assertFalse(hasattr(hud.analysis_panel, "export_row"))
        from crit_overlay.library_panel import LibraryPanel
        panel = LibraryPanel(self.o)
        self.addCleanup(panel.popup.close)
        self.assertFalse(hasattr(panel, "legend_row"))

    def test_the_hud_still_fits_a_small_monitor(self):
        hud = self.o.canvas_strip
        hud.fit(640)
        self.assertLessEqual(hud.sizeHint().width(), 640, "compact HUD at 1280 px and 200%")
        self.assertLessEqual(hud.width(), 640, "and it is that wide (each group re-measured)")


if __name__ == "__main__":
    unittest.main()
