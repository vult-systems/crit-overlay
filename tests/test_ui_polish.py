"""Second UI pass: scrub fields, one fixed-width toolbar, brush previews,
color popup, popups kept on screen."""

import unittest

from tests import qt_env  # noqa: F401  must come before other PySide6 imports

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt  # noqa: E402
from PySide6.QtGui import QColor, QMouseEvent, QWheelEvent  # noqa: E402

from crit_overlay import brush_preview, brushes  # noqa: E402
from crit_overlay.ui_widgets import clamp_popup  # noqa: E402
from tests.test_capture import CaptureCase  # noqa: E402

APP = qt_env.app


def mouse(widget, kind, x, mods=Qt.KeyboardModifier.NoModifier):
    etype = {"press": QEvent.Type.MouseButtonPress, "move": QEvent.Type.MouseMove,
             "release": QEvent.Type.MouseButtonRelease}[kind]
    pos = QPointF(x, widget.height() / 2)
    buttons = Qt.MouseButton.NoButton if kind == "release" else Qt.MouseButton.LeftButton
    ev = QMouseEvent(etype, pos, widget.mapToGlobal(pos), Qt.MouseButton.LeftButton, buttons, mods)
    {"press": widget.mousePressEvent, "move": widget.mouseMoveEvent, "release": widget.mouseReleaseEvent}[kind](ev)


class PlacementTests(unittest.TestCase):
    def test_popup_stays_on_its_monitor(self):
        avail = QRect(1920, 0, 1280, 680)        # e.g. a 2560x1440 monitor at 200%, minus the taskbar
        size = QSize(300, 400)
        # Near the right edge: slides left to stay inside.
        p = clamp_popup(size, QRect(3150, 40, 30, 30), avail)
        self.assertLessEqual(p.x() + size.width(), avail.right() + 1)
        self.assertGreaterEqual(p.x(), avail.left())
        # Near the bottom: flips above the anchor.
        p = clamp_popup(size, QRect(2000, 600, 30, 30), avail)
        self.assertLess(p.y() + size.height(), 600)
        # Taller than the screen: pinned to the top, never off it.
        p = clamp_popup(QSize(300, 900), QRect(2000, 40, 30, 30), avail)
        self.assertGreaterEqual(p.y(), avail.top())
        # Right-aligned to the anchor when asked (More menu under its button).
        p = clamp_popup(size, QRect(2500, 40, 30, 30), avail, align="right")
        self.assertEqual(p.x() + size.width() - 1, 2529)


class PreviewTests(unittest.TestCase):
    def test_every_brush_has_a_rendered_preview(self):
        for key in list(brushes.PRESETS) + list(brushes.ERASERS):
            with self.subTest(key=key):
                img = brush_preview.preview(key, "#ffffff", 84, 28, 1.0).toImage()
                inked = sum(1 for x in range(0, 84, 2) for y in range(0, 28, 2) if img.pixelColor(x, y).alpha() > 10)
                self.assertGreater(inked, 8)

    def test_brush_specimens_are_distinct_and_share_a_frame(self):
        imgs = {k: brush_preview.specimen(k, "#000000", 104, 40, 1.0).toImage() for k in brushes.PRESETS}
        boxes = {}
        for key, img in imgs.items():
            xs = [x for x in range(104) for y in range(0, 40, 2) if img.pixelColor(x, y).alpha() > 20]
            with self.subTest(key=key):
                self.assertTrue(xs, "painted by the engine")
                boxes[key] = (min(xs), max(xs))
                self.assertLess(min(xs), 30, "starts on the left of the shared frame")
                self.assertGreater(max(xs), 74, "runs across the frame")
        self.assertEqual(len({img.bits().tobytes() for img in imgs.values()}), len(imgs), "one gesture per brush")
        self.assertIs(brush_preview.preview("ink", "#000000", 104, 40, 1.0),
                      brush_preview.specimen("ink", "#000000", 104, 40, 1.0), "tiles and chip share the cache")

    def test_previews_are_cached(self):
        a = brush_preview.preview("studio_pen", "#ffffff", 60, 20, 1.0)
        self.assertIs(brush_preview.preview("studio_pen", "#ffffff", 60, 20, 1.0), a)


class PolishTests(CaptureCase):
    def setUp(self):
        super().setUp()
        self.o._set_opacity(100)

    def test_appearance_switches_live_and_saves(self):
        from crit_overlay import capture as capture_mod
        from crit_overlay import theme
        from crit_overlay.config import AppConfig
        from crit_overlay.models import Stroke
        from PySide6.QtGui import QPixmap
        self.addCleanup(lambda: (theme.use_appearance("light"), theme.refresh_widgets()))
        o = self.o
        pm = QPixmap(200, 150)
        pm.fill(QColor("#808080"))
        o._enter_capture(capture_mod.Capture(pm, QRect(0, 0, 200, 150)))
        o.history.commit(Stroke("#ff0000", 4, 1.0))
        o._set_mode("rect")
        cap, strokes, undo = o.capture, list(o.history.strokes), len(o.history.undo_stack)

        def ink(button):
            img = button.icon().pixmap(QSize(22, 22)).toImage()
            return {img.pixelColor(x, y).name() for x in range(22) for y in range(22)
                    if img.pixelColor(x, y).alpha() > 250}

        o._sync_prefs()
        self.assertTrue(o.appearance_buttons["light"].isChecked())
        light = ink(o.undo_btn)
        self.assertIn(theme.LIGHT.ink, light)
        o.appearance_buttons["dark"].click()
        o._flush_settings()
        self.assertEqual((o.appearance, theme.P.name), ("dark", "dark"), "applies now, no restart")
        self.assertEqual(ink(o.undo_btn), {theme.DARK.ink}, "icons redraw from the new palette")
        self.assertIn(theme.DARK.surface, o.panel.styleSheet(), "style sheets are rebuilt")
        self.assertIn(theme.DARK.tooltip_bg, o.hover_tip.styleSheet())
        self.assertIs(o.capture, cap)
        self.assertEqual((o.history.strokes, len(o.history.undo_stack), o.mode), (strokes, undo, "rect"))
        self.assertEqual(AppConfig(o._config.path).load()["appearance"], "dark")
        # A popup built later is built in the current palette.
        o._show_brush_popup(o.preset_btn)
        self.assertIn(theme.DARK.surface, o._brush_popup.styleSheet())
        o._brush_popup.close()
        # System follows Windows; offscreen there's no scheme, so light.
        o.appearance_buttons["system"].click()
        self.assertEqual((o.appearance, theme.P.name), ("system", "light"))
        self.assertEqual(ink(o.undo_btn), light)
        o._flush_settings()
        self.assertEqual(AppConfig(o._config.path).load()["appearance"], "system")

    def test_scrub_drag_wheel_and_entry(self):
        o = self.o
        o._set_mode("brush")
        f = o.size_value_label
        start = o.brush_size
        mouse(f, "press", 10)
        mouse(f, "move", 70)
        mouse(f, "release", 70)
        self.assertGreater(o.brush_size, start, "dragging right grows the size")
        self.assertFalse(f.popup.isVisible(), "a drag doesn't open the popup")
        mid = o.brush_size
        mouse(f, "press", 70)
        mouse(f, "move", 10, Qt.KeyboardModifier.ShiftModifier)
        mouse(f, "release", 10, Qt.KeyboardModifier.ShiftModifier)
        self.assertLess(o.brush_size, mid)
        self.assertGreater(o.brush_size, start * 0.9, "Shift scrubs finely")
        before = o.brush_size
        f.wheelEvent(QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(0, 0), QPoint(0, 120), Qt.MouseButton.NoButton,
                                 Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False))
        self.assertAlmostEqual(o.brush_size, brushes.step_size(before, 1), places=2)
        mouse(f, "press", 20)
        mouse(f, "release", 20)
        self.assertTrue(f.popup.isVisible(), "a click opens slider and entry")
        f.entry.setText("3.5")
        f._apply_entry()
        self.assertEqual(o.brush_size, 3.5)
        self.assertFalse(f.popup.isVisible())
        o.opacity_slider.setValue(40)
        self.assertAlmostEqual(o.opacity, 0.4)
        self.assertEqual(o.opacity_value_label.text(), "40%")

    def test_toolbar_fits_its_contents_and_keeps_its_center(self):
        o = self.o
        o.show()
        self.addCleanup(o.hide)
        widths, rest = {}, set()
        for mode in ("brush", "eraser", "rect", "line", "text", "select", "marker", "spotlight", "callout"):
            o._set_mode(mode)
            APP.processEvents()
            widths[mode] = o.panel.width()
            rest.add((o.panel.height(), o.panel.y(), round(o.panel.geometry().center().x() / 2)))
        self.assertEqual(len(rest), 1, "same height, row and center for every tool")
        m = o.panel.layout().contentsMargins()
        top = o.panel.layout().itemAt(0).layout().sizeHint().width() + m.left() + m.right()
        self.assertEqual(widths["brush"], top, "no empty space past the tool row")
        self.assertGreaterEqual(widths["text"], widths["brush"], "the text controls may widen it")
        # A 1280-wide monitor at 200%: the compact density fits every tool.
        compact = {}
        for mode in widths:
            o._set_mode(mode)
            o._set_density("compact")
            top, row = o._row_widths()
            m = o.panel.layout().contentsMargins()
            compact[mode] = max(top, row) + m.left() + m.right()
        self.assertLessEqual(max(compact.values()), 640, "fits a 1280-wide monitor at 200%")
        o._fit_panel_width()
        self.assertLessEqual(o.panel.height(), 140, "branded header, hatch rule and properties, with tab and shadow")
        o._set_mode("select")
        self.assertGreaterEqual(o.props_hint.width(), o.props_hint.sizeHint().width(), "the hint isn't clipped")

    def test_color_popup_recent_favorites_hex(self):
        o = self.o
        o._set_color(QColor("#112233"))
        o._set_color(QColor("#445566"))
        self.assertEqual(o.recent_colors[:2], ["#445566", "#112233"])
        o._show_color_popup()
        pop = o._color_popup
        self.assertEqual(pop.hex.text(), "#445566")
        pop.hex.setText("abcdef")
        pop._apply_hex()
        self.assertEqual(o.color.name(), "#abcdef")
        o._show_color_popup()
        pop._pin()
        self.assertIn("#abcdef", o.favorite_colors)
        pop._unpin("#abcdef")
        self.assertNotIn("#abcdef", o.favorite_colors)
        o.add_favorite_color("#00ff00")
        o.save_settings_now()
        from crit_overlay.config import AppConfig
        loaded = AppConfig(o._config.path).load()
        self.assertEqual(loaded["favorite_colors"], ["#00ff00"])
        self.assertEqual(loaded["recent_colors"][0], "#abcdef")
        self.assertFalse(hasattr(pop, "pick_btn"), "no eyedropper")
        pop.close()

    def test_palette_presets_and_tones(self):
        from crit_overlay import palettes
        self.assertEqual([len(f.colors) for f in palettes.FAMILIES], [10] * 10)
        self.assertEqual(palettes.get("coral", 500), "#E2664B")
        self.assertEqual([f.signature_color for f, _t in palettes.SIGNATURES],
                         ["#F3F1EC", "#DAD6CD", "#6B6F76", "#1F1E1C", "#3A4FD1", "#4C93C9", "#E2664B", "#E0A23A",
                          "#6E8A6A", "#C23B3B"])
        o = self.o
        o.add_favorite_color("#123456")
        o._show_color_popup()
        pop = o._color_popup
        grid = pop.palette_grid
        swatches = [grid.itemAt(i).widget() for i in range(grid.count())]
        self.assertEqual(len(swatches), 12, "ten signatures, white and black")
        self.assertIn("Coral 500", swatches[6].toolTip())
        self.assertIn("#E2664B", swatches[6].toolTip())
        self.assertFalse(pop.tones.expanded(), "the ramps start folded away")
        pop.family_buttons["INDIGO"].click()
        tones = [pop.tone_row.itemAt(i).widget() for i in range(pop.tone_row.count())]
        tones = [t for t in tones if t is not None]
        self.assertEqual(len(tones), 10)
        self.assertIn("Indigo 900", tones[-1].toolTip())
        tones[-1].click()
        self.assertEqual(o.color.name(), "#10175f")
        self.assertIn("#123456", o.favorite_colors, "favorites are kept")
        pop.close()

    def test_brush_picker_tiles(self):
        o = self.o
        o._set_mode("brush")
        o._show_brush_popup(o.preset_btn)
        pop = o._brush_popup
        self.assertEqual(list(pop.buttons), list(brushes.PRESETS))
        for key in brushes.PRESETS:
            self.assertFalse(pop.buttons[key].icon().isNull(), "a rendered stroke, not just a name")
        pop.buttons["marker"].click()
        self.assertEqual(o.brush_preset, "marker")
        self.assertIn("Marker", o.preset_btn.toolTip())
        pop.close()

    def test_more_menu_and_preferences(self):
        o = self.o
        self.assertIs(o.snap_btn.parent().window(), o, "screenshot stays one click away on the toolbar")
        self.assertIs(o.capture_btn.parent().window(), o)
        o._show_prefs()
        self.assertTrue(o.prefs_popup.isVisible())
        o.appearance_buttons["dark"].click()
        self.assertEqual(o.appearance, "dark")
        self.assertTrue(o.appearance_buttons["dark"].isChecked())
        self.assertFalse(hasattr(o, "pressure_buttons"),
                         "brush feel (pressure, stabilizer, cursor) is only in Brush options")
        o.prefs_popup.close()
        self.assertTrue(o.monitor_btn.toolTip())


if __name__ == "__main__":
    unittest.main()
