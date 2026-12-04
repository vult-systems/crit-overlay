"""The Technical Instrument controls on the real overlay: the history strip
(through the real undo and redo), the pressure graph (the real curves),
the glyph icons and the dot-track slider."""

import unittest

from tests import qt_env  # noqa: F401  must come before other PySide6 imports

import PySide6  # noqa: E402
from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt  # noqa: E402
from PySide6.QtGui import QIcon, QImage, QMouseEvent, QPainter  # noqa: E402

from crit_overlay import constants as C  # noqa: E402
from crit_overlay import glyphs, icons, theme  # noqa: E402
from crit_overlay.models import Stroke  # noqa: E402
from crit_overlay.ui_widgets import DotSlider  # noqa: E402
from tests.test_capture import CaptureCase  # noqa: E402

APP = qt_env.app


def click(widget, x, y):
    for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
        widget.event(QMouseEvent(kind, QPointF(x, y), QPointF(x, y), Qt.MouseButton.LeftButton,
                                 Qt.MouseButton.LeftButton if kind == QEvent.Type.MouseButtonPress
                                 else Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))


class InstrumentTests(CaptureCase):
    def commit(self, n):
        o = self.o
        for i in range(n):
            st = Stroke("#ff0000", 4, 1.0, shape="line")
            st.points = [(QPointF(10 + i, 10), 1.0), (QPointF(50 + i, 40), 1.0)]
            o.history.commit(st)
        o._refresh_history_buttons()

    def test_history_strip_follows_and_drives_undo(self):
        o = self.o
        strip = o.history_strip
        self.commit(5)
        self.assertEqual(strip._window()[:2], (5, 5))
        self.assertIn("step 5 of 5", strip.toolTip())
        click(strip, 8 + 1 * strip.STEP, 14)          # the second dot: back to step 2
        self.assertEqual((len(o.history.undo_stack), len(o.history.redo_stack)), (2, 3))
        click(strip, 8 + 4 * strip.STEP, 14)          # the last dot: forward again
        self.assertEqual((len(o.history.undo_stack), len(o.history.redo_stack)), (5, 0))
        o.undo()
        self.assertIn("step 4 of 5", strip.toolTip(), "the strip follows Ctrl+Z")

    def test_history_scrubs_by_dragging_without_repeats(self):
        o = self.o
        strip = o.history_strip
        self.commit(6)
        calls = []
        real_undo, real_redo = o.undo, o.redo
        o.undo = lambda: (calls.append("u"), real_undo())
        o.redo = lambda: (calls.append("r"), real_redo())
        self.addCleanup(lambda: (setattr(o, "undo", real_undo), setattr(o, "redo", real_redo)))

        def ev(kind, x):
            t = {"press": QEvent.Type.MouseButtonPress, "move": QEvent.Type.MouseMove,
                 "release": QEvent.Type.MouseButtonRelease}[kind]
            buttons = Qt.MouseButton.NoButton if kind == "release" else Qt.MouseButton.LeftButton
            strip.event(QMouseEvent(t, QPointF(x, 14), QPointF(x, 14), Qt.MouseButton.LeftButton, buttons,
                                    Qt.KeyboardModifier.NoModifier))

        x = lambda i: 8 + i * strip.STEP  # noqa: E731  dot i
        ev("press", x(5))
        self.assertEqual(calls, [], "pressing on the current step changes nothing")
        for i in (5, 4, 4, 4, 3, 1):
            ev("move", x(i))
        self.assertEqual(len(o.history.undo_stack), 2)
        self.assertEqual(calls, ["u"] * 4, "one undo per step crossed, none while still")
        self.assertEqual(len(o.history.redo_stack), 4, "redo kept while scrubbing")
        ev("move", x(4))
        ev("release", x(4))
        self.assertEqual((len(o.history.undo_stack), len(o.history.redo_stack)), (5, 1), "scrubbed back forward")
        self.commit(1)
        self.assertEqual((len(o.history.undo_stack), len(o.history.redo_stack)), (6, 0),
                         "a new edit after undo drops the redo steps, as Ctrl+Z history does")

    def test_select_glyph_renders_at_every_scale(self):
        from crit_overlay import glyphs
        for dpr in (1.0, 1.25, 1.5, 2.0, 3.0):
            w = round(22 * dpr)
            img = glyphs.render(glyphs.rows("select"), w, w, "#000000")
            inked = sum(1 for x in range(w) for y in range(w) if img.pixelColor(x, y).alpha() > 128)
            self.assertGreater(inked, w * w * 0.12, f"a solid silhouette at {dpr}x")
            # the tail: ink in the lower right quarter, below the head
            tail = sum(1 for x in range(w // 3, w // 2 + 2) for y in range(w * 3 // 4, w)
                       if img.pixelColor(x, y).alpha() > 128)
            self.assertGreater(tail, 0, f"the tail shows at {dpr}x")

    def test_long_history_shows_a_window_around_the_current_step(self):
        o = self.o
        strip = o.history_strip
        self.commit(40)
        done, total, start, end = strip._window()
        self.assertEqual((done, total, end - start), (40, 40, strip.WINDOW))
        self.assertIn(done - 1, range(start, end), "the current step is in view")
        for _ in range(20):
            o.undo()
        done, total, start, end = strip._window()
        self.assertIn(done - 1, range(start, end))
        self.assertLess(end, total + 1)

    def test_pressure_graph_picks_the_curve_clicked(self):
        o = self.o
        o._set_mode("brush")
        o._show_brush_popup(o.preset_btn)
        pop = o._brush_popup
        self.addCleanup(pop.close)
        g = pop.pressure_graph
        box = g._box()
        t = 0.5
        for name in ("firm", "soft", "normal"):
            y = box.bottom() - (t ** C.PRESSURE_CURVES[name]) * box.height()
            click(g, box.left() + t * box.width(), y)
            self.assertEqual(o.pressure_curve, name)
            self.assertTrue(pop.curve_btns[name].isChecked())

    def test_family_glyphs_render_crisp_in_the_palette(self):
        icon = icons.build_icon("brush", active_color="active_ink")
        img = icon.pixmap(QSize(22, 22), 1.0).toImage()
        colors = {img.pixelColor(x, y).name() for x in range(22) for y in range(22) if img.pixelColor(x, y).alpha()}
        self.assertEqual(colors, {theme.P.ink.lower()}, "whole cells at 1x: no grey edges")
        on = icon.pixmap(QSize(22, 22), 1.0, QIcon.Mode.Normal, QIcon.State.On).toImage()
        on_colors = {on.pixelColor(x, y).name() for x in range(22) for y in range(22) if on.pixelColor(x, y).alpha()}
        self.assertEqual(on_colors, {theme.P.active_ink.lower()})
        self.assertIsNotNone(glyphs.rows("clear"), "toolbar names map to the family")

    def test_glyphs_are_dots_from_150_percent_at_every_icon_size(self):
        # A 20 px picker icon at 1.5x is 30 device px (cells under 3 px): it
        # must still be dotted like the 22 px toolbar icons, not solid.
        def gaps(img):
            # transparent pixels between two inked ones along the rect's top row
            y = round(img.height() * 1.5 / 11)
            alpha = [img.pixelColor(x, y).alpha() for x in range(img.width())]
            inked = [i for i, a in enumerate(alpha) if a > 128]
            # pixels thinned between dots (at 33 px a gap is under a pixel wide)
            return sum(1 for i in range(inked[0], inked[-1]) if alpha[i] < 200) if inked else 0
        for size in (16, 18, 20, 22):
            solid = glyphs.render(glyphs.rows("rect"), size, size, "#000000", 1.0)
            self.assertEqual(gaps(solid), 0, f"{size} px at 1x: whole cells")
            dotted = glyphs.render(glyphs.rows("rect"), round(size * 1.5), round(size * 1.5), "#000000", 1.5)
            self.assertGreaterEqual(gaps(dotted), 3, f"{size} px at 1.5x: dots")
        for name in ("close_capture", "fit", "actual", "folder", "pass_through", "hide_ui", "settings", "exit",
                     "hide", "compare", "mirror_h", "mirror_v", "rotate"):
            rows = glyphs.rows(name)
            self.assertTrue(rows and len(rows) == 11 and all(len(r) == 11 for r in rows), name)

    @unittest.skipIf(tuple(int(n) for n in PySide6.__version__.split(".")[:2]) < (6, 8),
                     "PySide6 6.7 lays tool-button icons out a few px further right, so the tile sits off "
                     "the icon there (a known limitation for source runs on 6.7; builds bundle 6.8)")
    def test_margin_chip_tile_sits_under_its_icon(self):
        o = self.o
        self.capture(QRect(300, 300, 600, 400))
        chip = o.canvas_strip.toggle
        chip.blockSignals(True)
        chip.setChecked(False)   # the icon in ink (on, it takes the active ink)
        chip.blockSignals(False)
        for compact in (False, True):
            chip.set_compact(compact)
            chip.ensurePolished()
            chip.resize(chip.sizeHint())
            r = chip.icon_rect()
            s = chip.iconSize()
            img = chip.grab().toImage()
            k = img.devicePixelRatio()   # the grab is in device px
            ink = [x / k for x in range(round((r.right() + 2) * k)) for y in range(img.height())
                   if img.pixelColor(x, y).name() == theme.P.ink.lower()]
            self.assertTrue(ink)
            self.assertLessEqual(abs(min(ink) - r.left()), 1.5, f"compact={compact}: icon where the tile goes")
            self.assertLessEqual(max(ink) - r.left(), s.width())

    def test_margin_presets_and_diagram_drag(self):
        o = self.o
        self.capture(QRect(300, 300, 600, 400))
        hud = o.canvas_strip
        hud._show_dims()
        self.addCleanup(hud.dims_popup.close)
        hud.preset_btns["s"].click()
        self.assertEqual((o.margin_enabled, o.margin_linked, o.margin_width), (True, True, 60))
        self.assertTrue(hud.preset_btns["s"].isChecked())
        hud.preset_btns["custom"].click()
        self.assertEqual((o.margin_enabled, o.margin_linked), (True, False))
        self.assertEqual(o.margin_width, 60, "the linked width is kept")
        hud.preset_btns["off"].click()
        self.assertFalse(o.margin_enabled)
        self.assertTrue(hud.preset_btns["off"].isChecked())
        d = hud.diagram
        d.resize(240, d.height())
        img = d._img()
        bh, _bv = d._bmax()
        d.drag_to("left", QPointF(img.left() - bh * 0.5, img.center().y()))
        self.assertAlmostEqual(o.margins[3], round(C.MARGIN_MAX_SIZE * 0.25), delta=2,
                               msg="the band's square-root scale: half the room is a quarter of the range")
        o.set_margin_linked(True)
        d.drag_to("top", QPointF(img.center().x(), img.top() - bh * 0.1))
        self.assertEqual(len(set(o.margins)), 1, "linked: every side moves together")

    def test_view_mode_thumbnails_are_designed_previews(self):
        o = self.o
        panel = o.canvas_strip.analysis_panel

        def shots():
            out = {}
            for mode, t in panel.mode_rows.items():
                img = QImage(68, 44, QImage.Format.Format_ARGB32_Premultiplied)
                img.fill(0)
                p = QPainter(img)
                t.paint_preview(p, QRectF(0, 0, 68, 44))
                p.end()
                out[mode] = img
            return out
        before = shots()
        self.capture(QRect(300, 300, 600, 400))
        panel.show_at(o.canvas_strip.analysis_btn)
        self.addCleanup(panel.popup.close)
        after = shots()
        for mode in panel.mode_rows:
            self.assertEqual(before[mode], after[mode], f"{mode}: the same with or without a capture")
        # One plate: every preview is dots on the same grid. The Original is
        # in the scene's colors (it reads as the full image), Grayscale in ink.
        orig, gray = after["original"], after["grayscale"]
        hues = {orig.pixelColor(x, y).hue() for x in range(0, 68, 3) for y in range(0, 44, 3)
                if orig.pixelColor(x, y).saturation() > 40}
        self.assertGreater(len(hues), 3, "Original shows the scene's color")
        self.assertFalse(any(gray.pixelColor(x, y).saturation() > 40 for x in range(68) for y in range(44)))
        thumb = panel.mode_rows["values"]
        o.set_analysis(steps=6)
        self.assertEqual(len(thumb.bands()), 6, "the value bands follow the group count")
        self.assertEqual(thumb.bands(), sorted(thumb.bands(), reverse=True), "light to dark")
        thumb.click()
        self.assertEqual(o.analysis.mode, "values")
        panel.sync()
        self.assertTrue(thumb.isChecked())
        self.assertIsNotNone(o._display_image, "the canvas shows the real effect")

    def test_critique_diagram_follows_the_numbering(self):
        from crit_overlay.instrument import CritiqueDiagram
        o = self.o
        self.capture(QRect(300, 300, 600, 400))
        d = CritiqueDiagram(None, o, "marker")
        d.resize(240, 104)
        o._set_mode("marker")
        o._set_marker_next(4)
        img = d.grab().toImage()
        self.assertFalse(img.isNull())
        o._begin_critique(QPointF(50, 50))
        self.assertEqual(o.marker_next, 5)
        o.undo()
        self.assertEqual(o.marker_next, 4, "the diagram reads the live numbering, undo included")

    def test_hud_shows_real_capture_metadata(self):
        o = self.o
        self.capture(QRect(300, 300, 600, 400))
        size = o.capture.image.size()
        self.assertIn(f"{size.width()} × {size.height()} PX", o.canvas_strip.meta.text())
        o.zoom_at(QPointF(500, 500), 2.0)
        self.assertIn(f"{round(o.capture.scale * 100)}%", o.canvas_strip.meta.text(), "follows the zoom")

    def test_brush_options_share_one_state_with_the_toolbar(self):
        o = self.o
        o._set_mode("brush")
        o._show_brush_popup(o.preset_btn)
        pop = o._brush_popup
        self.addCleanup(pop.close)
        pop.size_field.setValue(24.0)
        self.assertEqual((o.brush_size, o.size_value_label.value()), (24.0, 24.0), "the toolbar field follows")
        pop.opacity_field.setValue(60)
        self.assertAlmostEqual(o.opacity, 0.6)
        self.assertEqual(o.opacity_slider.value(), 60)
        pop.curve_btns["firm"].click()
        self.assertEqual(o.pressure_curve, "firm")
        box = pop.pressure_graph._box()
        click(pop.pressure_graph, box.left() + box.width() * 0.5, box.bottom() - 0.5 ** 0.6 * box.height())
        self.assertEqual(o.pressure_curve, "soft", "the graph picks the curve clicked")
        self.assertTrue(pop.smoothing.isVisible() and pop.cursor_btns["crosshair"].isVisible(),
                        "stabilizer and cursor in view, not folded away")
        pop.smoothing.setValue(40)
        self.assertAlmostEqual(o.smoothing, 0.4)
        o._set_smoothing(25)
        self.assertEqual(pop.smoothing.value(), 25, "the open panel follows changes made elsewhere")
        pop.cursor_btns["crosshair"].click()
        self.assertEqual(o.brush_cursor, "crosshair")
        self.assertTrue(pop.cursor_btns["crosshair"].isChecked())
        self.assertTrue(all(not b.icon().isNull() for b in pop.buttons.values()), "real stroke samples")

    def test_critique_panel_controls_are_the_real_settings(self):
        o = self.o
        self.capture(QRect(300, 300, 600, 400))
        o._set_mode("callout")
        o._on_critique_button()          # again: the panel
        pop = o._critique_popup
        self.addCleanup(pop.close)
        self.assertEqual(pop.name.text(), "Detail callout")
        pop.callout_zoom.setValue(300)
        self.assertAlmostEqual(o.callout_mag, 3.0)
        pop.callout_shape["rect"].click()
        self.assertEqual(o.callout_shape, "rect")
        o.line_style_btns["solid"].click()       # the row: a callout's line style is there
        self.assertEqual((o.line_styles["callout"], o.line_style), ("solid", "dotted"), "the callout's own")
        o.critique_tool_btns["spotlight"].click()
        self.assertEqual((o.mode, pop.name.text()), ("spotlight", "Spotlight"))
        self.assertTrue(pop.isVisible(), "picking a tool shows its settings")
        pop.spot_dim.setValue(40)
        self.assertAlmostEqual(o.spot_dim, 0.4)
        pop.spot_multi[True].click()
        self.assertTrue(o.spot_multi)
        o.critique_tool_btns["marker"].click()
        pop.marker_next.setValue(12)
        self.assertEqual(o.marker_next, 12)
        pop.marker_text["dark"].click()
        self.assertEqual(o.marker_text, "dark")
        o.marker_next_field.setValue(3)  # from the properties row
        self.assertEqual((o.marker_next, pop.marker_next.value()), (3, 3), "the panel follows the properties row")
        o._cycle_critique()              # K: on to the next tool
        self.assertEqual(pop.name.text(), "Detail callout")

    def test_dot_slider_keeps_continuous_values(self):
        s = DotSlider()
        s.setRange(0, 1000)
        s.resize(212, 24)
        click(s, 6 + 200 * 0.3337, 12)
        self.assertEqual(s.value(), round(1000 * 0.3337), "a value between dots, not snapped to one")


if __name__ == "__main__":
    unittest.main()
