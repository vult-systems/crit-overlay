"""Canvas HUD and asymmetric margins (exp/shape-tools prototype)."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPointF, QRect  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402

from crit_overlay import constants as C  # noqa: E402
from tests.test_capture import GRAB_COLOR, CaptureCase  # noqa: E402

APP = qt_env.app


class MarginHudTests(CaptureCase):
    def setUp(self):
        super().setUp()
        o = self.o
        o.set_margin_size(60)
        o.set_margin_color("#3366cc")
        o.set_margin_opacity(1.0)
        self.capture(QRect(300, 300, 600, 400))

    def handle(self, side):
        o = self.o
        o._margin_input("hover", o._margin_handle_rects()[side].center())
        return o._margin_handle_rects()[side].center()

    def drag_handle(self, side, dx, dy, release=True):
        o = self.o
        p = self.handle(side)
        self.assertTrue(o._margin_handles_shown(), "handles show near the edge")
        self.mouse("press", p.x(), p.y())
        self.assertIsNotNone(o._margin_drag)
        for i in range(1, 5):
            self.mouse("move", p.x() + dx * i / 4, p.y() + dy * i / 4)
        if release:
            self.mouse("release", p.x() + dx, p.y() + dy)

    def test_asymmetric_margins_export_at_full_resolution(self):
        o = self.o
        o.set_margin_linked(False)
        for side, value in zip(C.MARGIN_SIDES, (10, 80, 0, 140)):
            o.set_margin_side(side, value)
        self.assertEqual(o.margins, [10, 80, 0, 140])
        shot = o.capture_export().toImage()
        d = o.capture.dpr
        w, h = o.capture.image.width(), o.capture.image.height()
        t, r, b, left = (round(v * d) for v in (10, 80, 0, 140))
        self.assertEqual((shot.width(), shot.height()), (w + left + r, h + t + b))
        self.assertEqual(shot.pixelColor(left + 5, t + 5).getRgb()[:3], GRAB_COLOR.getRgb()[:3], "image at its offset")
        self.assertEqual(shot.pixelColor(left // 2, shot.height() // 2).name(), "#3366cc", "any margin color")
        self.assertEqual(shot.pixelColor(shot.width() - r // 2, 5).name(), "#3366cc")

    def test_linked_handle_drag_moves_every_side_and_keeps_the_image(self):
        o = self.o
        image_at = o.capture.to_view(QPointF(0, 0))
        self.drag_handle("right", 30, 0)
        expect = 60 + round(30 / o.capture.scale)
        self.assertEqual(o.margins, [expect] * 4)
        self.assertEqual(o.capture.to_view(QPointF(0, 0)), image_at, "the image never moves")
        self.assertIsNone(o._margin_drag)

    def test_unlinked_handle_moves_one_side(self):
        o = self.o
        o.set_margin_linked(False)
        image_at = o.capture.to_view(QPointF(0, 0))
        self.drag_handle("left", -40, 0)
        self.assertEqual(o.margins, [60, 60, 60, 60 + round(40 / o.capture.scale)])
        self.drag_handle("top", 0, 25)
        self.assertEqual(o.margins[0], 60 - round(25 / o.capture.scale))
        self.assertEqual(o.capture.to_view(QPointF(0, 0)), image_at)
        self.assertEqual(o.canvas_strip.side_fields["left"].value(), o.margins[3], "the HUD follows")

    def test_drag_follows_the_pointer_when_zoomed(self):
        o = self.o
        o.set_margin_linked(False)
        o.zoom_at(QPointF(960, 600), 2.0)
        self.drag_handle("bottom", 0, 40)
        self.assertEqual(o.margins[2], 60 + round(40 / o.capture.scale))
        edge = o._margin_handle_rects()["bottom"].center()
        self.assertAlmostEqual(edge.y(), self.handle("bottom").y(), delta=1)

    def test_esc_cancels_a_margin_drag(self):
        o = self.o
        self.drag_handle("right", 50, 0, release=False)
        self.assertNotEqual(o.margins, [60] * 4)
        o._escape()
        self.assertEqual(o.margins, [60] * 4)
        self.assertIsNone(o._margin_drag)

    def test_handles_stay_out_of_drawing_and_exports(self):
        o = self.o
        o._set_mode("brush")
        o._margin_input("hover", QPointF(960, 600))  # middle of the image
        self.assertFalse(o._margin_handles_shown(), "not shown away from the edge")
        p = self.handle("right")
        self.assertTrue(o._margin_handles_shown())
        clean = o.capture_export().toImage()
        o._capturing = True
        self.assertFalse(o._margin_handles_shown() and not o._capturing)
        o._capturing = False
        self.assertEqual(o.capture_export().toImage(), clean, "handles never reach exports")
        # A stroke that starts away from the handles draws as usual.
        self.draw_line((p.x() - 120, p.y() - 120), (p.x() - 60, p.y() - 120))
        self.assertEqual(len(o.history), 1)
        o.toggle_interface()
        self.handle("right")
        self.assertFalse(o._margin_handles_shown(), "Tab hides the handles too")

    def test_hud_hover_shows_handles(self):
        o = self.o
        o._margin_input("hover", QPointF(960, 600))
        self.assertFalse(o._margin_handles_shown())
        o._set_hud_hover(True)
        self.assertTrue(o._margin_handles_shown())
        o._set_hud_hover(False)

    def test_margin_color_popup_sets_any_color(self):
        o = self.o
        o._show_margin_color_popup(o.canvas_strip.color_btn)
        popup = o._margin_color_popup
        self.addCleanup(popup.close)
        self.assertTrue(popup.custom_btn.isHidden(), "the system dialog stays a brush tool")
        brush = QColor(o.color)
        popup.hex.setText("#AA5500")
        popup._apply_hex()
        self.assertEqual(o.margin_color, "#aa5500")
        self.assertEqual(QColor(o.color), brush, "the brush color is untouched")
        self.assertIn("#aa5500", o.recent_colors)


    def test_hud_is_a_header_and_one_row_of_chips(self):
        hud = self.o.canvas_strip
        self.assertEqual(hud.height(), hud.HEIGHT)
        self.assertEqual(hud.margin_row.y(), hud.backdrop_row.y(), "margin and backdrop side by side")
        self.assertFalse(hud.sep.isHidden(), "a separator between the groups")
        for b in (hud.toggle, hud.link_btn, hud.color_btn, hud.backdrop_btn):
            self.assertTrue(b.toolTip(), "controls explain themselves")
        self.assertIn("MARGIN", hud.toggle.text())
        self.assertTrue(hud.opacity_field.flat and hud.backdrop_opacity_field.flat)
        self.assertTrue(hud.backdrop_opacity_field.isHidden(), "strength only while a backdrop is on")
        hud.fit(300)
        self.assertEqual(hud.toggle.text(), "", "a narrow monitor drops the captions")
        hud.fit(4000)
        self.assertIn("MARGIN", hud.toggle.text())
        for f in (hud.size_field, *hud.side_fields.values()):
            self.assertIs(f.window(), hud.dims_popup, "exact widths live in the ruler's panel")

    def test_ruler_panel_has_exact_widths_and_reset(self):
        o = self.o
        hud = o.canvas_strip
        image_at = o.capture.to_view(QPointF(0, 0))
        hud.toggle.menuRequested.emit()  # the MARGIN chip's caret
        self.addCleanup(hud.dims_popup.close)
        self.assertFalse(hud.size_field.isHidden(), "linked: one width")
        self.assertTrue(hud.sides_box.isHidden())
        hud.size_field.setValue(90)
        self.assertEqual(o.margins, [90] * 4)
        self.assertEqual(o.capture.to_view(QPointF(0, 0)), image_at, "numbers keep the image still too")
        hud.link_btn.click()
        hud.sync_dims()
        self.assertTrue(hud.size_field.isHidden())
        hud.side_fields["right"].setValue(200)
        self.assertEqual(o.margins, [90, 200, 90, 90])
        self.assertTrue(hud.reset_btn.isEnabled())
        hud.reset_btn.click()
        self.assertEqual((o.margins, o.margin_linked), ([C.DEFAULT_MARGIN_SIZE] * 4, True))

    def test_backdrop_is_one_button_with_a_mode_menu(self):
        o = self.o
        hud = o.canvas_strip
        hud.backdrop_btn.click()
        self.assertTrue(hud.backdrop_menu.isVisible())
        hud.backdrop_btns["white"].click()
        self.assertEqual(o.backdrop, "white")
        self.assertFalse(hud.backdrop_menu.isVisible())
        self.assertIn("White", hud.backdrop_btn.toolTip())
        self.assertTrue(hud.backdrop_opacity_field.isEnabled())
        hud.backdrop_btns[None].click()
        self.assertFalse(hud.backdrop_opacity_field.isEnabled(), "no strength to set when off")

    def test_hovering_a_handle_shows_its_width(self):
        o = self.o
        o.set_margin_linked(False)
        o.set_margin_side("left", 75)
        self.handle("left")
        self.assertEqual(o._margin_hover_side, "left")
        self.assertTrue(o._margin_handles_shown())


if __name__ == "__main__":
    unittest.main()
