"""Critique tools (exp/shape-tools prototype): numbered markers, spotlights
and detail callouts."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

from PySide6.QtCore import QPointF, QRect, QRectF, Qt  # noqa: E402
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

    def panel(self):
        """The critique panel, opened from the properties row's chip."""
        o = self.o
        o._show_critique_panel(o.critique_chip)
        self.addCleanup(o._critique_popup.close)
        return o._critique_popup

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

    def test_next_number_follows_undo_and_redo(self):
        o = self.o
        o._set_mode("marker")
        self.click_doc(100, 100)
        self.click_doc(200, 100)
        self.assertEqual((o.marker_next, self.panel().marker_next.value()), (3, 3))
        o._set_mode("rect")
        self.drag_doc((50, 250), (150, 300))
        o.undo()                                   # an unrelated step
        self.assertEqual(o.marker_next, 3, "undoing a shape leaves the numbering alone")
        o.undo()
        self.assertEqual((o.marker_next, len(o.history)), (2, 1), "undoing marker 2 gives its number back")
        o.undo()
        self.assertEqual(o.marker_next, 1)
        o.redo()
        self.assertEqual(o.marker_next, 2)
        o.redo()
        self.assertEqual(o.marker_next, 3)
        o.redo()                                   # the rectangle again
        self.assertEqual(o.marker_next, 3)
        # A chosen starting number: undo returns to it, not to 1.
        o._set_mode("marker")
        o._set_marker_next(10)
        self.click_doc(300, 100)
        self.assertEqual((o.history.strokes[-1].text, o.marker_next), ("10", 11))
        o.undo()
        self.assertEqual(o.marker_next, 10)
        o._set_mode("marker")
        self.assertEqual(self.panel().marker_next.value(), 10, "the Next field shows it")

    def test_select_edit_number_style_size_and_duplicate(self):
        o = self.o
        o._set_mode("marker")
        self.click_doc(150, 150)
        o._set_mode("select")
        self.click_doc(150, 150)
        self.assertEqual(o.selection.shape, "marker")
        self.assertEqual(o._props_context(), "select_marker")
        pop = self.panel()
        self.assertEqual(pop.tool(), "marker", "the panel edits the selected marker")
        self.assertEqual((pop.marker_next.caption, pop.marker_next.value()), ("No.", 1))
        pop.marker_next.setValue(7)
        self.assertEqual(o.selection.text, "7")
        pop.marker_style["square"].click()
        self.assertEqual(o.selection.variant, "square")
        self.assertTrue(pop.marker_style["square"].isChecked())
        pop.marker_text["dark"].click()
        self.assertEqual(o.selection.extra["text"], "dark")
        pop.marker_size.setValue(56)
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
        o._set_spot(dim=0.8, edge=False, multi=True)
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

    def test_single_replaces_and_multiple_adds(self):
        o = self.o
        o._set_mode("spotlight")
        self.assertFalse(o.spot_multi, "Single to start")
        self.drag_doc((50, 50), (150, 150))
        first = o.history.strokes[-1]
        self.drag_doc((300, 100), (400, 200))
        self.assertEqual(len([st for st in o.history if st.shape == "spotlight"]), 1)
        self.assertLess(self.shown(100, 100)[1], 120, "the first one is gone")
        o.undo()
        self.assertIs(o.history.strokes[-1], first, "one undo step brings it back")
        self.panel().spot_multi[True].click()
        self.drag_doc((300, 100), (400, 200))
        self.assertEqual(len([st for st in o.history if st.shape == "spotlight"]), 2)

    def test_overlapping_spotlights_dim_once(self):
        o = self.o
        o._set_mode("spotlight")
        o._set_spot(dim=0.5, edge=False, multi=True)
        self.drag_doc((50, 50), (200, 200))
        self.drag_doc((150, 150), (300, 300))
        self.assertEqual(self.shown(175, 175)[:3], GRAB_COLOR.getRgb()[:3], "the overlap is lit, not dimmed twice")
        outside = self.shown(450, 100)
        self.assertAlmostEqual(outside[1], round(200 * 0.5), delta=3, msg="dimmed once, at the set strength")

    def test_settings_edit_live(self):
        o = self.o
        o._set_mode("spotlight")
        o._set_spot(dim=0.4, edge=False)
        self.drag_doc((50, 50), (150, 150))
        before = self.shown(300, 100)[1]
        pop = self.panel()
        pop.spot_dim.setValue(80)
        self.assertLess(self.shown(300, 100)[1], before - 40, "Dim repaints every spotlight at once")
        o._set_spot(shape="rect")
        self.assertEqual(o.history.strokes[-1].variant, "rect", "the one just drawn changes")
        self.assertEqual(self.shown(55, 55)[:3], GRAB_COLOR.getRgb()[:3], "its corner is lit now")
        pop.sync()
        pop.spot_edge.click()
        self.assertTrue(o.history.strokes[-1].extra["edge"])
        o._set_mode("select")
        self.click_doc(100, 100)
        pop.sync()
        self.assertEqual(pop.tool(), "spotlight")
        self.assertTrue(pop.spot_shape["rect"].isChecked(), "the panel shows the selected one")
        pop.spot_shape["ellipse"].click()
        self.assertEqual(o.selection.variant, "ellipse", "and edits it")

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
        self.assertAlmostEqual(brush.callout_zoom(o.selection), 4.0, delta=0.3, msg="a smaller source magnifies more")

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



class CalloutSizingTests(CritiqueCase):
    def make(self, a, b):
        o = self.o
        o._set_mode("callout")
        self.drag_doc(a, b)
        return o.history.strokes[-1]

    def assertNoStretch(self, co):
        src, dest = brush.callout_source_rect(co), co.extra["dest"]
        self.assertAlmostEqual(dest.width() / dest.height(), src.width() / src.height(), places=4)

    def test_defaults_are_compact(self):
        co = self.make((50, 50), (450, 350))  # most of the 600 x 400 image
        dest = co.extra["dest"]
        self.assertLessEqual(max(dest.width(), dest.height()), 600 * 0.4 + 0.01)
        self.assertGreaterEqual(brush.callout_zoom(co), 1.25)
        self.assertNoStretch(co)
        o = self.o
        self.click_doc(300, 200)
        co = o.history.strokes[-1]
        self.assertEqual(co.shape, "callout", "a click makes a default region")
        self.assertAlmostEqual(brush.callout_source_rect(co).width(), 400 * 0.12, delta=0.01)
        self.assertAlmostEqual(brush.callout_zoom(co), 2.0, delta=0.01)

    def test_view_corner_follows_the_pointer_in_proportion(self):
        o = self.o
        for zoom in (1.0, 2.0):
            co = self.make((100, 150), (140, 180))
            o._set_mode("select")
            dest = co.extra["dest"]
            self.click_doc(dest.center().x(), dest.center().y())
            if zoom != 1.0:
                o.zoom_at(o.capture.to_view(dest.center()), zoom)
            src_before = brush.callout_source_rect(o.selection)
            target = (dest.right() + dest.width() * 0.5, dest.bottom() + dest.height() * 0.5)
            self.drag_doc((dest.right(), dest.bottom()), target)
            got = o.selection.extra["dest"]
            self.assertAlmostEqual(got.right(), target[0], delta=1.0, msg=f"at {zoom}x")
            self.assertAlmostEqual(got.bottom(), target[1], delta=1.0)
            self.assertEqual(got.topLeft(), dest.topLeft(), "the opposite corner stays")
            self.assertEqual(brush.callout_source_rect(o.selection), src_before, "the region stays")
            self.assertAlmostEqual(brush.callout_zoom(o.selection), 3.0, delta=0.05)
            self.assertNoStretch(o.selection)
            o.frame_capture()

    def test_region_resizes_alone_and_lines_stay_attached(self):
        o = self.o
        co = self.make((100, 150), (140, 190))
        o._set_mode("select")
        dest = QRectF(co.extra["dest"])
        self.click_doc(dest.center().x(), dest.center().y())
        h = sel_mod.handles(o.selection)["src"]
        c = brush.callout_source_rect(o.selection).center()
        self.drag_doc((h.x(), h.y()), (c.x() + (h.x() - c.x()) * 1.5, c.y() + (h.y() - c.y()) * 1.5))
        self.assertEqual(o.selection.extra["dest"], dest, "the view stays")
        self.assertAlmostEqual(brush.callout_source_rect(o.selection).width(), 60, delta=1)
        for a, b in brush.callout_lines(o.selection):
            for point, rect in ((a, brush.callout_source_rect(o.selection)), (b, o.selection.extra["dest"])):
                # On the ellipse's edge: (x/rx)^2 + (y/ry)^2 == 1.
                rx, ry = rect.width() / 2, rect.height() / 2
                ex = ((point.x() - rect.center().x()) / rx) ** 2 + ((point.y() - rect.center().y()) / ry) ** 2
                self.assertAlmostEqual(ex, 1.0, places=4)

    def test_zoom_and_size_fields_are_independent_and_live(self):
        o = self.o
        co = self.make((100, 150), (140, 190))
        dest = QRectF(co.extra["dest"])
        pop = self.panel()
        self.assertTrue(pop.callout_size.isEnabled(), "View size: the callout just made")
        pop.callout_zoom.setValue(400)
        co = o.history.strokes[-1]
        self.assertEqual(co.extra["dest"], dest, "Zoom keeps the view")
        self.assertAlmostEqual(brush.callout_zoom(co), 4.0, places=6)
        pop.callout_size.setValue(200)
        co = o.history.strokes[-1]
        self.assertAlmostEqual(max(co.extra["dest"].width(), co.extra["dest"].height()), 200 / o._view_scale(), delta=0.01)
        self.assertAlmostEqual(brush.callout_zoom(co), 4.0, places=6, msg="Size keeps the zoom")
        self.assertEqual(co.extra["dest"].center(), dest.center())
        steps = len(o.history.undo_stack)
        pop.callout_size.setValue(210)
        self.assertEqual(len(o.history.undo_stack), steps, "scrubbing is one undo step")

    def test_outline_width_is_its_own_setting(self):
        o = self.o
        co = self.make((100, 150), (140, 190))
        self.assertAlmostEqual(co.size * o._view_scale(), o.CRITIQUE_OUTLINE, places=6)
        dest = QRectF(co.extra["dest"])
        o._on_critique_button()   # the tool again: the critique panel
        pop = o._critique_popup
        self.addCleanup(pop.close)
        steps = len(o.history.undo_stack)
        pop.callout_outline.setValue(6.0)
        pop.callout_outline.setValue(6.5)
        co = o.history.strokes[-1]
        self.assertAlmostEqual(co.size * o._view_scale(), 6.5, places=6, msg="the callout just made")
        self.assertEqual(co.extra["dest"], dest, "the outline is not the view's size")
        self.assertEqual(len(o.history.undo_stack), steps + 1, "a scrub is one undo step")
        self.assertAlmostEqual(o.critique_outline, 6.5)
        o.undo()
        self.assertAlmostEqual(o.history.strokes[-1].size * o._view_scale(), o.CRITIQUE_OUTLINE, places=6)
        # The next spotlight takes the width too, and its panel edits it.
        o._set_mode("spotlight")
        self.drag_doc((300, 100), (380, 160))
        sp = o.history.strokes[-1]
        self.assertEqual(sp.shape, "spotlight")
        self.assertAlmostEqual(sp.size * o._view_scale(), 6.5, places=6)
        pop.sync()
        pop.spot_outline.setValue(3.0)
        self.assertAlmostEqual(o.history.strokes[-1].size * o._view_scale(), 3.0, places=6)

    def test_placed_in_an_asymmetric_margin(self):
        o = self.o
        o.set_margin_linked(False)
        o.set_margin_side("right", 260)
        o.set_margin_side("left", 0)
        co = self.make((540, 180), (580, 220))  # at the image's right edge
        dest = co.extra["dest"]
        self.assertGreater(dest.left(), 580, "beside it, in the right margin")
        self.assertTrue(o._doc_outer().contains(dest))


class ToolTests(CritiqueCase):
    def test_k_cycles_and_toolbar_group(self):
        o = self.o
        acts = {a.shortcut().toString(): a for a in o.actions()}
        self.assertIn("Detail callout (K)", o.critique_btn.toolTip(), "callout represents the group at first")
        acts["K"].trigger()
        self.assertEqual(o.mode, "callout")
        acts["K"].trigger()
        self.assertEqual(o.mode, "spotlight")
        acts["K"].trigger()
        self.assertEqual(o.mode, "marker")
        self.assertIn("Numbered marker (K)", o.critique_btn.toolTip())
        self.assertTrue(o.critique_btn.isChecked())
        o.critique_btn.click()  # again: the picker
        self.addCleanup(lambda: o._critique_popup and o._critique_popup.close())
        self.assertTrue(o._critique_popup.isVisible())
        self.assertEqual(list(o._critique_popup.buttons), ["callout", "spotlight", "marker"])
        # One critique surface: the row keeps only the panel's chip.
        self.assertFalse(hasattr(o, "critique_type_btns") or hasattr(o, "callout_mag_field"))
        self.assertEqual(o._PROPS["marker"], ("critique", "opacity", "color"))
        self.assertIn("Numbered marker", o.critique_chip.text())
        o._critique_popup.buttons["marker"].click()
        self.assertEqual(o.mode, "marker")
        self.assertEqual(o.cursor().shape(), Qt.CursorShape.CrossCursor)

    def test_one_tooltip_per_control(self):
        """Toolbar and HUD controls show the overlay's own tip only: Qt's
        native tip is swallowed, and a press (which opens a picker where
        the tip would be) cancels it."""
        from PySide6.QtCore import QEvent, QPoint
        from PySide6.QtGui import QEnterEvent, QHelpEvent, QMouseEvent
        o = self.o
        for widget in (o.critique_btn, o.shape_btn, o.canvas_strip.toggle, o.canvas_strip.guides_btn):
            with self.subTest(widget=widget.toolTip()[:30]):
                self.assertTrue(o.eventFilter(widget, QHelpEvent(QEvent.Type.ToolTip, QPoint(4, 4),
                                                                 widget.mapToGlobal(QPoint(4, 4)))),
                                "no native tooltip as well")
        b = o.critique_btn
        o.eventFilter(b, QEnterEvent(QPointF(4, 4), QPointF(4, 4), QPointF(b.mapToGlobal(QPoint(4, 4)))))
        self.assertTrue(o._hover_tip_timer.isActive())
        o.eventFilter(b, QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(4, 4), QPointF(4, 4),
                                     Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                                     Qt.KeyboardModifier.NoModifier))
        self.assertFalse(o._hover_tip_timer.isActive() or o.hover_tip.isVisible(), "a press cancels the tip")

    def test_spotlight_and_callout_need_a_capture(self):
        o = self.o
        o.end_capture()
        o._set_mode("spotlight")
        self.mouse("press", 500, 500)
        self.mouse("release", 520, 520)
        self.assertEqual(len(o.history), 0)


if __name__ == "__main__":
    unittest.main()
