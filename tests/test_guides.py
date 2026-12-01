"""Composition guides (exp/shape-tools prototype)."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPointF, QRect, QRectF  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402

from crit_overlay import guides  # noqa: E402
from tests.test_capture import GRAB_COLOR, CaptureCase  # noqa: E402

APP = qt_env.app


class GuideGeometryTests(unittest.TestCase):
    def test_lines_fall_where_they_should(self):
        g = guides.GuideSettings()
        rect = QRectF(0, 0, 300, 200)
        thirds = guides.guide_path("thirds", rect, g).boundingRect()
        self.assertEqual(thirds, rect)
        xs = {round(guides.guide_path("thirds", rect, g).elementAt(i).x) for i in range(4)}
        self.assertEqual(xs, {100, 0, 300})
        golden = guides.guide_path("golden", rect, g)
        self.assertAlmostEqual(golden.elementAt(0).x, 300 * (1 - 1 / guides.PHI), places=6)
        g.divisions = 6
        self.assertEqual(guides.guide_path("grid", rect, g).elementCount(), 2 * 2 * 5)

    def test_spiral_fills_the_image_and_turns(self):
        g = guides.GuideSettings()
        for rect in (QRectF(10, 20, 400, 250), QRectF(0, 0, 200, 500)):
            for turn in range(4):
                g.spiral_turn = turn
                box = guides.guide_path("spiral", rect, g).boundingRect()
                self.assertAlmostEqual(box.width(), rect.width(), delta=0.5)
                self.assertAlmostEqual(box.height(), rect.height(), delta=0.5)
        squares, arc = guides.spiral_path()
        self.assertGreater(arc.length(), 2.0)


class GuideOverlayTests(CaptureCase):
    def setUp(self):
        super().setUp()
        self.capture(QRect(300, 300, 600, 400))
        o = self.o
        # Solid here: these tests sample single pixels on the line (dotted has gaps).
        o.set_guides(color="#ff00ff", opacity=1.0, thickness=3.0, style="solid")
        o.set_guide("center", True)
        # Shown: grabbing a hidden window resizes it, which refits the
        # capture and would undo the zoom under test.
        o.show()
        self.addCleanup(o.hide)
        APP.processEvents()
        o.toast_label.hide()

    def magenta(self, x, y):
        r, g, b, _a = self.painted(x, y)
        return r > 200 and g < 80 and b > 200

    def test_guides_stay_on_the_image_through_zoom_pan_and_mirror(self):
        o = self.o
        for step in ("fit", "zoom", "pan", "mirror"):
            if step == "zoom":
                o.zoom_at(QPointF(700, 500), 1.6)
            elif step == "pan":
                o._pan_input("press", QPointF(600, 600))
                o._pan_input("move", QPointF(640, 630))
                o._pan_input("release", QPointF(640, 630))
            elif step == "mirror":
                o.set_analysis(flip_h=True)
            c = o.capture.to_view(QPointF(o.capture.size().width() / 2, 60))
            self.assertTrue(self.magenta(c.x(), c.y()), f"center line on the image after {step}")

    def test_viewport_only_unless_included(self):
        o = self.o
        self.assertTrue(o.guides.include_in_export, "in exports by default")
        shot = o.capture_export().toImage()
        mid = shot.width() // 2
        self.assertEqual(shot.pixelColor(mid, 30).name(), "#ff00ff")
        o.set_guides(include_in_export=False)
        shot = o.capture_export().toImage()
        self.assertEqual(shot.pixelColor(mid, 30).getRgb()[:3], GRAB_COLOR.getRgb()[:3], "left out when unticked")
        o.set_guides(include_in_export=True, visible=False)
        shot = o.capture_export().toImage()
        self.assertEqual(shot.pixelColor(mid, 30).getRgb()[:3], GRAB_COLOR.getRgb()[:3], "only while shown")

    def test_dotted_is_the_default_and_dots_are_even_on_screen_and_in_export(self):
        from crit_overlay import guides as guides_mod
        self.assertEqual(guides_mod.GuideSettings().style, "dotted")
        o = self.o
        self.assertEqual(guides_mod.GuideSettings().thickness, 1.5, "1.5 px dots by default")
        o.set_guides(style="dotted", spacing=3.0, thickness=3.0)
        shot = o.capture_export().toImage()
        mid = shot.width() // 2
        column = [shot.pixelColor(mid, y) for y in range(10, shot.height() - 10)]
        on = [c.red() > 200 and c.green() < 100 and c.blue() > 200 for c in column]
        starts = [i for i in range(1, len(on)) if on[i] and not on[i - 1]]
        self.assertGreater(len(starts), 10, "dots, not a solid line")
        gaps = [b - a for a, b in zip(starts, starts[1:])]
        self.assertLessEqual(max(gaps) - min(gaps), 1, "evenly spaced")
        # Spacing is in dot widths, at whatever resolution the export uses.
        runs = []
        for st in starts:
            n = 0
            while st + n < len(on) and on[st + n]:
                n += 1
            runs.append(n)
        diameter = sum(runs) / len(runs)
        self.assertAlmostEqual(gaps[0] / diameter, 3.0, delta=0.8, msg="spacing in dot widths")
        o.set_guides(style="solid")
        shot = o.capture_export().toImage()
        self.assertTrue(all(shot.pixelColor(mid, y).red() > 200 for y in range(20, 60)), "solid is continuous")

    def test_g_toggles_and_panel_sets(self):
        o = self.o
        acts = {a.shortcut().toString(): a for a in o.actions()}
        acts["G"].trigger()
        self.assertFalse(o.guides.shown())
        acts["G"].trigger()
        self.assertTrue(o.guides.shown())
        hud = o.canvas_strip
        hud.guides_btn.click()
        panel = hud.guides_panel
        self.addCleanup(panel.popup.close)
        panel.rows["thirds"].click()
        self.assertEqual(o.guides.kinds, {"thirds"}, "one guide at a time: it replaces the current one")
        panel.rows["spiral"].click()
        self.assertEqual(o.guides.kinds, {"spiral"})
        panel.turn_row.click()
        self.assertEqual(o.guides.spiral_turn, 1)
        panel.divisions.setValue(8)
        self.assertEqual(o.guides.divisions, 8)
        self.assertTrue(hud.guides_btn.isChecked())
        o._show_guides_color_popup(panel.color_row)
        self.addCleanup(o._guides_color_popup.close)
        o._guides_color_popup.hex.setText("#00FF00")
        o._guides_color_popup._apply_hex()
        self.assertEqual(o.guides.color, "#00ff00")
        self.assertNotEqual(QColor(o.color).name(), "#00ff00", "the brush color stays")


if __name__ == "__main__":
    unittest.main()
