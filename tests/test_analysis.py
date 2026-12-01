"""Image analysis (exp/shape-tools prototype): pure-Qt processing and the
overlay's non-destructive analysis view."""

import unittest
from unittest import mock

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPointF, QRect  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402

from crit_overlay import analysis  # noqa: E402
from crit_overlay import constants as C  # noqa: E402
from tests.test_capture import GRAB_COLOR, CaptureCase  # noqa: E402

APP = qt_env.app


def solid(color, w=7, h=5, dpr=1.5):
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(color))
    img.setDevicePixelRatio(dpr)
    return img


class ProcessingTests(unittest.TestCase):
    def test_luma_uses_rec709_weights(self):
        for color, expect in (("#ff0000", 54), ("#00ff00", 182), ("#0000ff", 18), ("#808080", 128)):
            self.assertAlmostEqual(analysis.luma(solid(color)).pixelColor(3, 2).red(), expect, delta=1, msg=color)

    def test_value_groups_and_saturation(self):
        curve = analysis.value_curve(3)
        self.assertEqual((curve[0], curve[128], curve[255]), (0, 128, 255))
        self.assertEqual(len(set(analysis.value_curve(5))), 5)
        self.assertEqual(analysis.chroma(solid("#c86432")).pixelColor(1, 1).red(), 200 - 50)
        self.assertEqual(analysis.chroma(solid("#777777")).pixelColor(1, 1).red(), 0, "gray has no saturation")

    def test_apply_keeps_size_ratio_and_the_original(self):
        src = solid("#3366cc", 801, 333)
        before = src.copy()
        a = analysis.Adjustments()
        for mode in analysis.MODES:
            a.mode, a.blur, a.exposure, a.contrast = mode, 6.0, 0.5, 20.0
            out = analysis.apply(src, a)
            self.assertEqual((out.size(), out.devicePixelRatio()), (src.size(), 1.5), mode)
            # The right edge too: the parts must line up pixel for pixel.
            self.assertGreater(out.pixelColor(799, 300).alpha(), 0, mode)
        self.assertEqual(src, before, "never changes the capture")

    def test_tone_curve_identity_and_exposure(self):
        self.assertEqual(analysis.tone_curve(0, 0), bytes(range(256)))
        self.assertEqual(analysis.tone_curve(1, 0)[64], 128, "one stop doubles")


class AnalysisViewTests(CaptureCase):
    def setUp(self):
        super().setUp()
        self.capture(QRect(300, 300, 600, 400))
        self.o._set_mode("brush")

    def shown(self, doc):
        v = self.o.capture.to_view(doc)
        return self.painted(v.x(), v.y())

    def test_grayscale_view_export_option_and_compare(self):
        o = self.o
        original = o.capture.image.toImage()
        o.set_analysis(mode="grayscale")
        o._refresh_analysis()
        gray = round(0.2126 * 10 + 0.7152 * 200 + 0.0722 * 10)
        self.assertAlmostEqual(self.shown(QPointF(50, 50))[0], gray, delta=2)
        self.assertEqual(o.capture.image.toImage(), original, "the capture is untouched")
        shot = o.capture_export().toImage()
        self.assertEqual(shot.pixelColor(20, 20).getRgb()[:3], GRAB_COLOR.getRgb()[:3], "exports the original")
        o.set_analysis(include_in_export=True)
        self.assertAlmostEqual(o.capture_export().toImage().pixelColor(20, 20).red(), gray, delta=2)
        o.set_compare_original(True)
        self.assertEqual(self.shown(QPointF(50, 50))[:3], GRAB_COLOR.getRgb()[:3], "hold O: the original")
        o.set_compare_original(False)
        o.reset_analysis()
        o._refresh_analysis()
        self.assertEqual(self.shown(QPointF(50, 50))[:3], GRAB_COLOR.getRgb()[:3])
        self.assertTrue(o.analysis.include_in_export, "Reset keeps the export choice")

    def test_mirror_flips_the_view_and_keeps_annotations_on_their_spot(self):
        o = self.o
        image_view = o.capture.transform().mapRect(o.capture.image_rect())
        a = o.capture.to_view(QPointF(40, 200))
        self.draw_line((a.x(), a.y()), (a.x() + 30, a.y()))
        o.set_analysis(flip_h=True)
        self.assertEqual(o.capture.transform().mapRect(o.capture.image_rect()), image_view, "image stays put")
        mirrored = o.capture.to_view(QPointF(40, 200))
        self.assertAlmostEqual(mirrored.x(), image_view.right() - (a.x() - image_view.left()), delta=1)
        self.assertGreater(self.painted(mirrored.x() - 10, mirrored.y())[0], 200, "the stroke moved with the image")
        doc = o.capture.to_doc(QPointF(700, 500))
        self.assertAlmostEqual(o.capture.to_view(doc).x(), 700, delta=1e-6)
        o.zoom_at(QPointF(700, 500), 2.0)
        self.assertAlmostEqual(o.capture.to_view(doc).x(), 700, delta=1e-6, msg="zooms about the cursor")

    def test_mirrored_margin_handles_move_the_right_side(self):
        o = self.o
        o.set_margin_linked(False)
        o.set_margin_size(60)
        o.set_margin_linked(False)
        o.set_analysis(flip_h=True)
        rects = o._margin_handle_rects()
        self.assertGreater(rects["left"].center().x(), rects["right"].center().x(), "doc left is on the right")
        p = rects["left"].center()
        o._margin_input("hover", p)
        self.mouse("press", p.x(), p.y())
        self.mouse("move", p.x() + 30, p.y())
        self.mouse("release", p.x() + 30, p.y())
        self.assertGreater(o.margins[3], 60, "dragging outward widens the left margin")

    def test_mirrored_export_when_included(self):
        o = self.o
        o.set_margin_linked(False)
        o.set_margin_side("left", 100)
        o.set_margin_side("right", 0)
        o.set_analysis(flip_h=True, include_in_export=True)
        shot = o.capture_export().toImage()
        self.assertEqual(shot.pixelColor(shot.width() - 5, 50).getRgb(), QColor(C.DEFAULT_MARGIN_COLOR).getRgb(),
                         "margin mirrored")

    def test_shortcuts(self):
        o = self.o
        acts = {a.shortcut().toString(): a for a in o.actions()}
        acts["Shift+G"].trigger()
        self.assertEqual(o.analysis.mode, "grayscale")
        acts["Shift+G"].trigger()
        self.assertEqual(o.analysis.mode, "original")
        acts["Shift+H"].trigger()
        self.assertTrue(o.capture.flip_h)
        self.assertFalse(o.canvas_strip.view_row.isHidden())
        self.assertTrue(o.canvas_strip.analysis_btn.isChecked(), "the HUD shows the analysis is on")

    def test_panel_drives_the_settings(self):
        o = self.o
        hud = o.canvas_strip
        with mock.patch.object(o, "_analysis_timer"):
            hud.analysis_btn.click()
            panel = hud.analysis_panel
            self.addCleanup(panel.popup.close)
            panel.mode_rows["values"].click()
            panel.steps.setValue(3)
            panel.blur.setValue(10)
            panel.exposure.setValue(-50)
        self.assertEqual((o.analysis.mode, o.analysis.steps, o.analysis.blur, o.analysis.exposure),
                         ("values", 3, 10.0, -0.5))


if __name__ == "__main__":
    unittest.main()
