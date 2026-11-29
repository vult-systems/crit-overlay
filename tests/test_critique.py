"""Critique tools (exp/shape-tools prototype): numbered markers, spotlights
and detail callouts."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPointF, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QRegion  # noqa: E402

from crit_overlay import brush  # noqa: E402
from crit_overlay import selection as sel_mod  # noqa: E402
from crit_overlay.models import Stroke  # noqa: E402
from tests.test_capture import GRAB_COLOR, CaptureCase  # noqa: E402

APP = qt_env.app


class CritiqueCase(CaptureCase):
    def setUp(self):
        super().setUp()
        self.capture(QRect(300, 300, 600, 400))
        o = self.o
        # Shown: grabbing a hidden window resizes it and refits the capture.
        o.show()
        self.addCleanup(o.hide)
        APP.processEvents()
        o._set_color(QColor(255, 0, 0))
        o._set_opacity(100)

    def view(self, x, y):
        return self.o.capture.to_view(QPointF(x, y))

    def click_doc(self, x, y):
        v = self.view(x, y)
        self.mouse("press", v.x(), v.y())
        self.mouse("release", v.x(), v.y())

    def drag_doc(self, a, b, steps=4):
        va, vb = self.view(*a), self.view(*b)
        self.mouse("press", va.x(), va.y())
        for i in range(1, steps + 1):
            self.mouse("move", va.x() + (vb.x() - va.x()) * i / steps, va.y() + (vb.y() - va.y()) * i / steps)
        self.mouse("release", vb.x(), vb.y())

    def shown(self, x, y):
        self.o.toast_label.hide()
        v = self.view(x, y)
        return self.painted(v.x(), v.y())


class MarkerTests(CritiqueCase):
    def test_markers_number_themselves_and_restart(self):
        o = self.o
        o._set_mode("marker")
        for x in (100, 200, 300):
            self.click_doc(x, 100)
        self.assertEqual([s.text for s in o.history], ["1", "2", "3"])
        self.assertGreater(self.shown(100, 100 - 10)[0], 200, "drawn in the color")
        o.restart_numbering()
        self.click_doc(400, 100)
        self.assertEqual(o.history.strokes[-1].text, "1")
        o.undo()
        self.assertEqual(len(o.history), 3)

    def test_select_edit_number_style_size_and_duplicate(self):
        o = self.o
        o._set_mode("marker")
        self.click_doc(150, 150)
        o._set_mode("select")
        self.click_doc(150, 150)
        self.assertEqual(o.selection.shape, "marker")
        self.assertEqual(o._props_context(), "select_marker")
        o.marker_number.setValue(7)
        self.assertEqual(o.selection.text, "7")
        o._set_marker_style("square")
        self.assertEqual(o.selection.variant, "square")
        o.marker_size_field.setValue(56)
        r = brush.local_rect(o.selection)
        self.assertAlmostEqual(r.width(), 56 / o._view_scale(), delta=0.01)
        self.assertAlmostEqual(r.center().x(), 150, delta=0.5, msg="resizes about its center")
        o.duplicate_selection()
        self.assertEqual(o.selection.text, "7")
        self.assertEqual(o.marker_next, 2, "editing a marker leaves the sequence alone")

    def test_text_contrast(self):
        m = Stroke(QColor("#ffe066"), 1, 1, shape="marker")
        self.assertEqual(brush.marker_text_color(m).name(), "#111113", "dark on a light marker")
        m.color = QColor("#1c3faa")
        self.assertEqual(brush.marker_text_color(m).name(), "#ffffff")
        m.extra["text"] = "dark"
        self.assertEqual(brush.marker_text_color(m).name(), "#111113")


class SpotlightTests(CritiqueCase):
    def test_spotlights_dim_the_rest_and_export(self):
        o = self.o
        o._set_mode("spotlight")
        o._set_spot(dim=0.8, edge=False)
        self.drag_doc((50, 50), (150, 150))
        self.drag_doc((400, 200), (550, 350))
        self.assertEqual([s.shape for s in o.history], ["spotlight", "spotlight"])
        self.assertEqual(self.shown(100, 100)[:3], GRAB_COLOR.getRgb()[:3], "full strength inside")
        self.assertLess(self.shown(300, 100)[1], 80, "dimmed outside")
        self.assertEqual(self.shown(475, 275)[:3], GRAB_COLOR.getRgb()[:3], "every spotlight is a hole")
        shot = o.capture_export().toImage()
        d = o.capture.dpr
        self.assertEqual(shot.pixelColor(round(100 * d), round(100 * d)).getRgb()[:3], GRAB_COLOR.getRgb()[:3])
        self.assertLess(shot.pixelColor(round(300 * d), round(100 * d)).green(), 80)

    def test_move_resize_rotate_and_undo(self):
        o = self.o
        o._set_mode("spotlight")
        self.drag_doc((50, 50), (150, 150))
        o._set_mode("select")
        self.click_doc(100, 100)
        self.assertEqual(o.selection.shape, "spotlight")
        self.drag_doc((100, 100), (300, 120))
        self.assertEqual(self.shown(300, 120)[:3], GRAB_COLOR.getRgb()[:3], "the hole moved")
        o._set_rotation(30)
        self.assertEqual(o.selection.rotation, 30)
        o.undo()
        o.undo()
        self.assertEqual(self.shown(100, 100)[:3], GRAB_COLOR.getRgb()[:3])


class CalloutTests(CritiqueCase):
    def setUp(self):
        super().setUp()
        # A two-color image so magnification is visible: left half blue.
        cap = self.o.capture
        img = QImage(cap.image.size(), QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(GRAB_COLOR)
        p = QPainter(img)
        p.fillRect(0, 0, img.width() // 2, img.height(), QColor(20, 40, 220))
        p.end()
        pm = QPixmap.fromImage(img)
        pm.setDevicePixelRatio(cap.dpr)
        cap.image = pm
        self.o._display_key = None
        self.o._refresh_analysis()

    def test_callout_magnifies_the_image_not_itself(self):
        o = self.o
        o._set_mode("callout")
        o._set_callout(mag=3.0, shape="rect")
        self.drag_doc((280, 150), (320, 190))  # straddles the blue/green edge at x=300
        co = o.history.strokes[-1]
        dest = co.extra["dest"]
        self.assertAlmostEqual(dest.width(), 120, delta=0.5)
        src = brush.callout_source_rect(co)
        self.assertAlmostEqual(src.center().x(), 300, delta=0.5)
        self.assertFalse(dest.intersects(src), "placed beside its source")
        left = self.shown(dest.left() + dest.width() * 0.2, dest.center().y())
        right = self.shown(dest.left() + dest.width() * 0.8, dest.center().y())
        self.assertGreater(left[2], 150, "the blue side, magnified")
        self.assertGreater(right[1], 150, "the green side, magnified")
        shot = o.capture_export().toImage()
        d = o.capture.dpr
        px = shot.pixelColor(round((dest.left() + dest.width() * 0.2) * d), round(dest.center().y() * d))
        self.assertGreater(px.blue(), 150, "in the export at full resolution")

    def test_a_new_callout_is_repainted_whole(self):
        """The magnified view and its lines appear on release, not only
        once the pointer happens to repaint them."""
        o = self.o
        o._set_mode("callout")
        dirty = []
        real_update = o.update

        def spy(*args):
            dirty.append(QRect(o.rect()) if not args else QRect(args[0]) if len(args) == 1 else QRect(*args))
            real_update(*args)
        o.update = spy
        try:
            self.drag_doc((100, 150), (140, 190))
        finally:
            o.update = real_update
        co = o.history.strokes[-1]
        view = o.capture.transform().mapRect(brush.callout_bounds(co)).toAlignedRect()
        covered = QRegion()
        for r in dirty:
            covered = covered.united(QRegion(r))
        missed = QRegion(view.adjusted(1, 1, -1, -1)).subtracted(covered)
        self.assertTrue(missed.isEmpty(), "the whole callout was invalidated")

    def test_parts_move_independently_and_mag_handle(self):
        o = self.o
        o._set_mode("callout")
        self.drag_doc((100, 150), (140, 190))
        co = o.history.strokes[-1]
        dest = co.extra["dest"]
        o._set_mode("select")
        self.click_doc(dest.center().x(), dest.center().y())
        self.drag_doc((dest.center().x(), dest.center().y()), (dest.center().x() + 40, dest.center().y() + 30))
        moved = o.selection
        self.assertAlmostEqual(moved.extra["dest"].left(), dest.left() + 40, delta=1)
        self.assertEqual(moved.points[0][0], co.points[0][0], "the source stays")
        self.drag_doc((120, 170), (140, 200))
        self.assertAlmostEqual(o.selection.points[0][0].x(), 140, delta=1, msg="the source moves alone")
        self.assertEqual(o.selection.extra["dest"], moved.extra["dest"])
        handle = sel_mod.handles(o.selection)["src"]
        c = o.selection.points[0][0]
        target = (c.x() + (handle.x() - c.x()) / 2, c.y() + (handle.y() - c.y()) / 2)
        self.drag_doc((handle.x(), handle.y()), target)
        self.assertAlmostEqual(o.selection.extra["mag"], 4.0, delta=0.3, msg="a smaller source magnifies more")

    def test_callout_follows_the_analysis_view(self):
        o = self.o
        o._set_mode("callout")
        self.drag_doc((100, 150), (140, 190))
        dest = o.history.strokes[-1].extra["dest"]
        o.set_analysis(mode="grayscale")
        o._refresh_analysis()
        px = self.shown(dest.center().x(), dest.center().y())
        self.assertEqual(px[0], px[1], "gray like the image around it")
        shot = o.capture_export().toImage()
        d = o.capture.dpr
        c = shot.pixelColor(round(dest.center().x() * d), round(dest.center().y() * d))
        self.assertGreater(c.blue(), 150, "an export of the original magnifies the original")


class ToolTests(CritiqueCase):
    def test_k_cycles_and_toolbar_group(self):
        o = self.o
        acts = {a.shortcut().toString(): a for a in o.actions()}
        acts["K"].trigger()
        self.assertEqual(o.mode, "marker")
        acts["K"].trigger()
        self.assertEqual(o.mode, "spotlight")
        acts["K"].trigger()
        self.assertEqual(o.mode, "callout")
        self.assertTrue(o.critique_btn.isChecked())
        o.critique_btn.click()  # again: the picker
        self.addCleanup(lambda: o._critique_popup and o._critique_popup.close())
        self.assertTrue(o._critique_popup.isVisible())
        o._critique_popup.buttons["marker"].click()
        self.assertEqual(o.mode, "marker")
        self.assertEqual(o.cursor().shape(), Qt.CursorShape.CrossCursor)

    def test_spotlight_and_callout_need_a_capture(self):
        o = self.o
        o.end_capture()
        o._set_mode("spotlight")
        self.mouse("press", 500, 500)
        self.mouse("release", 520, 520)
        self.assertEqual(len(o.history), 0)


if __name__ == "__main__":
    unittest.main()
