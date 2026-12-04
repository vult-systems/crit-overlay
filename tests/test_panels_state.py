"""Guide and analysis panels say what is on (exp/shape-tools prototype)."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QRect, QSize  # noqa: E402

from PySide6.QtGui import QColor  # noqa: E402
from crit_overlay import icons  # noqa: E402
from tests.test_capture import CaptureCase  # noqa: E402

APP = qt_env.app


def corner_dot(button):
    """Whether the HUD chip shows its feature as on. Guides and View mode
    are canvas display settings: on is the neutral inset (as Margin and
    Backdrop), and the active color never appears."""
    from crit_overlay import theme
    img = button.grab().toImage()
    pixels = [img.pixelColor(x, y) for x in range(0, img.width(), 2) for y in range(0, img.height(), 2)]
    assert QColor(theme.P.active) not in pixels, "no active-color tile behind the icon"
    return button.isChecked() and QColor(theme.P.surface_inset) in pixels


class PanelStateTests(CaptureCase):
    def setUp(self):
        super().setUp()
        self.capture(QRect(300, 300, 600, 400))
        self.hud = self.o.canvas_strip

    def test_analysis_modes_are_exclusive_and_settings_contextual(self):
        o, hud = self.o, self.hud
        self.assertFalse(corner_dot(hud.analysis_btn), "no dot while nothing is on")
        hud.analysis_btn.click()
        panel = hud.analysis_panel
        self.addCleanup(panel.popup.close)
        self.assertTrue(panel.mode_rows["original"].isChecked())
        self.assertTrue(panel.steps_sub.isHidden(), "the group count only with Value groups")
        panel.mode_rows["values"].click()
        self.assertEqual([m for m, r in panel.mode_rows.items() if r.isChecked()], ["values"], "one mode at a time")
        self.assertFalse(panel.steps_sub.isHidden())
        self.assertIsNotNone(o._display_image, "applied at once, no wait")
        self.assertTrue(corner_dot(hud.analysis_btn), "the HUD icon says analysis is on")
        panel.blur.setValue(10)
        panel.mirror_h.click()
        self.assertTrue(panel.mirror_h.isChecked())
        self.assertTrue(o.capture.flip_h)
        panel.reset_adjust_row.click()
        self.assertEqual((o.analysis.blur, o.analysis.mode, o.analysis.flip_h), (0.0, "values", True),
                         "Reset adjustments keeps the mode and the mirror")
        panel.reset_row.click()
        self.assertFalse(o.analysis.is_active())
        self.assertFalse(panel.mirror_h.isChecked())
        self.assertFalse(corner_dot(hud.analysis_btn))

    def test_one_guide_at_a_time_with_contextual_settings(self):
        o, hud = self.o, self.hud
        hud.guides_btn.click()
        panel = hud.guides_panel
        self.addCleanup(panel.popup.close)
        self.assertTrue(panel.grid_sub.isHidden() and panel.spiral_sub.isHidden())
        hud.sync_export()
        self.assertFalse(hud.export_rows["guides"].isEnabled(), "export applies only while a guide is shown")
        panel.rows["grid"].click()
        self.assertFalse(panel.grid_sub.isHidden(), "grid size under Grid")
        hud.sync_export()
        self.assertTrue(hud.export_rows["guides"].isEnabled())
        panel.rows["spiral"].click()
        self.assertEqual(o.guides.kinds, {"spiral"}, "the new guide replaces the old one")
        self.assertTrue(panel.rows["spiral"].isChecked() and not panel.rows["grid"].isChecked())
        self.assertTrue(panel.grid_sub.isHidden())
        self.assertFalse(panel.spiral_sub.isHidden(), "the turn under Golden spiral")
        self.assertTrue(corner_dot(hud.guides_btn))
        panel.visible_row.click()
        self.assertFalse(o.guides.shown())
        self.assertFalse(corner_dot(hud.guides_btn), "hidden guides: no dot")
        self.assertEqual(o.guides.kinds, {"spiral"}, "hiding keeps which one is on")
        panel.visible_row.click()
        panel.rows["spiral"].click()
        self.assertEqual(o.guides.kinds, set(), "picking the guide that is on turns it off")

    def test_indicator_icons_differ_by_state(self):
        on = icons.indicator_icon("check", True).pixmap(QSize(16, 16), 2.0).toImage()
        off = icons.indicator_icon("check", False).pixmap(QSize(16, 16), 2.0).toImage()
        self.assertNotEqual(on, off)
        radio_on = icons.indicator_icon("radio", True).pixmap(QSize(16, 16), 2.0).toImage()
        self.assertGreater(radio_on.pixelColor(16, 16).alpha(), 200, "a filled dot")


if __name__ == "__main__":
    unittest.main()
