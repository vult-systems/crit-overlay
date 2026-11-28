"""Capture-aware chrome (exp/shape-tools prototype): the toolbar docks above
a new capture and the canvas strip (margin controls) sits under it."""

import unittest
from pathlib import Path
from unittest import mock

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPoint, QPointF, QRect  # noqa: E402
from PySide6.QtGui import QPixmap  # noqa: E402

from crit_overlay import constants as C  # noqa: E402
from crit_overlay import overlay as overlay_module  # noqa: E402
from tests import test_capture  # noqa: E402
from tests.test_capture import GRAB_COLOR, CaptureCase  # noqa: E402

APP = qt_env.app


class CanvasChromeTests(CaptureCase):
    def shown(self, w):
        return not w.isHidden()

    def test_toolbar_docks_above_and_strip_below_a_new_capture(self):
        o = self.o
        self.capture(QRect(300, 300, 700, 400))
        outer = o._capture_view_rect()
        panel, strip = o.panel.geometry(), o.canvas_strip.geometry()
        self.assertTrue(self.shown(o.canvas_strip), "margin controls visible as soon as the capture opens")
        self.assertEqual(panel.bottom() + 1 + o._CHROME_GAP, outer.top(), "toolbar right above the canvas")
        self.assertAlmostEqual(panel.center().x(), outer.center().x(), delta=1)
        self.assertEqual(strip.top(), outer.bottom() + 1 + o._CHROME_GAP, "strip right under it")
        self.assertAlmostEqual(strip.center().x(), outer.center().x(), delta=1)
        self.assertEqual(o.capture.scale, 1.0, "room for the chrome without shrinking the image")
        for w in (panel, strip):
            self.assertTrue(o.rect().contains(w))
            self.assertFalse(w.intersects(o._artwork_view_rect()))

    def test_a_full_screen_capture_keeps_pixels_and_falls_back(self):
        o = self.o
        self.capture(QRect(0, 0, 1919, 1199))
        local = o._anchor_local_rect()
        self.assertEqual(o.panel.y(), local.y() + C.PANEL_MARGIN_TOP, "no room above: the default spot")
        strip = o.canvas_strip.geometry()
        self.assertTrue(local.contains(strip), "strip stays on the monitor")
        self.assertFalse(strip.intersects(o.panel.geometry()))

    def test_toolbar_stays_put_while_panning_and_zooming(self):
        o = self.o
        self.capture(QRect(300, 300, 700, 400))
        where = o.panel.pos()
        strip_before = o.canvas_strip.pos()
        o._pan_input("press", QPointF(600, 600))
        o._pan_input("move", QPointF(640, 650))
        o._pan_input("release", QPointF(640, 650))
        o.zoom_at(QPointF(700, 600), 1.25)
        self.assertEqual(o.panel.pos(), where)
        self.assertNotEqual(o.canvas_strip.pos(), strip_before, "the strip stays with the canvas")

    def test_a_moved_toolbar_is_left_alone_until_the_next_capture(self):
        o = self.o
        self.capture(QRect(300, 300, 700, 400))
        o._grip_moved(o.mapToGlobal(QPoint(100, 900)), QPoint(0, 0))
        o._grip_released()
        moved = o.panel.pos()
        o.set_margin_size(150)  # refits the capture
        self.assertEqual(o.panel.pos(), moved)
        o.frame_capture()
        self.assertEqual(o.panel.pos(), moved)
        self.capture(QRect(200, 200, 500, 300))
        self.assertNotEqual(o.panel.pos(), moved, "a new capture docks again")

    def test_tab_pass_through_and_selection_hide_the_strip(self):
        o = self.o
        self.capture(QRect(300, 300, 700, 400))
        o.toggle_interface()
        self.assertTrue(o.canvas_strip.isHidden(), "Tab hides every piece of interface")
        o.toggle_interface()
        self.assertFalse(o.canvas_strip.isHidden())
        o.toggle_pass_through()
        self.assertTrue(o.canvas_strip.isHidden())
        o.toggle_pass_through()
        self.assertFalse(o.canvas_strip.isHidden())
        o.begin_region_selection()
        self.assertTrue(o.canvas_strip.isHidden(), "not while choosing a new area")
        o._escape()

    def test_strip_is_hidden_from_screenshots(self):
        o = self.o
        self.capture(QRect(300, 300, 700, 400))
        seen = {}
        out = Path(self.tmp.name) / "shot.png"
        save, startfile, hide = test_capture.CaptureTests.f9_patches(self, out)
        screen = o._target_screen

        def grab(_screen, _wid=0, *args):
            seen["strip"] = not o.canvas_strip.isHidden()
            pm = QPixmap(100, 100)
            pm.fill(GRAB_COLOR)
            return pm
        o.set_tray_available(False)
        o.set_region(QRect(300, 300, 700, 400))  # a live-screen grab, where chrome could leak in
        self.assertFalse(o.canvas_strip.isHidden())
        with save, startfile, hide, mock.patch.object(overlay_module.QTimer, "singleShot") as later, \
                mock.patch.object(type(screen), "grabWindow", grab):
            o.capture_annotated()
            later.call_args[0][1]()
        self.assertEqual(seen, {"strip": False})
        self.assertFalse(o.canvas_strip.isHidden(), "back afterwards")

    def test_clicks_on_the_strip_never_draw(self):
        o = self.o
        self.capture(QRect(300, 300, 700, 400))
        o._set_mode("brush")
        c = o.canvas_strip.geometry().center()
        self.assertTrue(o._point_over_ui(QPointF(c)))

    def test_margin_controls_left_the_more_menu(self):
        o = self.o
        names = [b.text() for b in o.more_menu.findChildren(type(o.region_btn))]
        self.assertFalse(any("Margin" in n for n in names))
        self.assertIn("Close capture", names)
        self.assertFalse(any(n in ("Capture area", "Screenshot") for n in names), "on the toolbar instead")
        self.capture(QRect(300, 300, 700, 400))
        self.assertTrue(o.region_btn.isEnabled())
        o.region_btn.click()
        self.assertIsNone(o.capture)
        self.assertTrue(o.canvas_strip.margin_row.isHidden(), "full monitor: backdrop only")
        self.assertFalse(o.canvas_strip.backdrop_row.isHidden())


if __name__ == "__main__":
    unittest.main()
