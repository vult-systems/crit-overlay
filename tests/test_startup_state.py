"""Startup state, factory reset and margin switching (isolated settings).

Fresh settings must always give the same state; session state (tool,
margin and backdrop on/off, guides, view mode) must not carry over; Reset
to factory defaults must give the fresh state back; and switching the
margin off and on, or linked and unlinked, must never change its widths.
"""

import unittest
from unittest import mock

from tests import qt_env  # noqa: F401  must come before other PySide6 imports

from PySide6.QtCore import QRect  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402

from crit_overlay import constants as C  # noqa: E402
from crit_overlay import overlay as overlay_module  # noqa: E402
from crit_overlay import palettes  # noqa: E402
from crit_overlay.config import AppConfig  # noqa: E402
from tests.test_capture import CaptureCase  # noqa: E402

APP = qt_env.app


def snapshot(o):
    """Everything a start should decide, in one comparable tuple."""
    return (
        o.mode, o.color.name(), o.brush_preset, o.brush_size, o.opacity, o.smoothing, o.eraser_size,
        o.eraser_style, o.eraser_opacity, o.pressure_curve, dict(o.brush_pressure), o.brush_cursor, o.appearance,
        o.text_family, o.text_size, o.text_weight, o.text_align,
        o.margin_enabled, o.margin_linked, o.margin_width, tuple(o.margin_sides), o.margin_color, o.margin_opacity,
        o.backdrop, o.backdrop_opacity,
        sorted(o.guides.kinds), o.guides.visible, o.guides.color, o.guides.opacity,
        o.analysis.mode, o.analysis.flip_h,
        o.marker_style, o.marker_next, o.spot_shape, o.spot_dim, o.callout_shape, o.callout_mag,
        list(o.recent_colors), list(o.favorite_colors), dict(o._toolbar_positions),
    )


class StartupTests(CaptureCase):
    def new_overlay(self):
        """A second overlay on the same (isolated) settings file: the next start."""
        self.o._flush_settings()
        with mock.patch.object(overlay_module, "AppConfig", lambda: AppConfig(self.o._config.path)):
            o = overlay_module.Overlay(screen_mode="primary")
        self.addCleanup(lambda: (o._settings_save_timer.stop(), o._pass_through_badge.close(), o.deleteLater()))
        return o

    def test_fresh_settings_give_the_factory_state(self):
        o = self.o
        state = snapshot(o)
        self.assertEqual(state[:2], ("brush", palettes.get("amber", 400).lower()))
        self.assertEqual(o._last_critique, "callout", "detail callout represents the critique tools")
        self.assertTrue(o.guides.include_in_export, "guides go in exports by default (while shown)")
        self.assertEqual((o.margin_enabled, o.backdrop, o.guides.kinds, o.analysis.mode), (False, None, set(),
                                                                                           "original"))
        self.assertEqual((o.margin_width, o.margin_color), (C.DEFAULT_MARGIN_SIZE, palettes.get("paper", 50).lower()))
        self.assertEqual(o.guides.color, palettes.get("amber", 400).lower())
        self.assertEqual(snapshot(self.new_overlay()), state, "the same every time")

    def test_session_state_does_not_carry_over(self):
        o = self.o
        o.set_margin_enabled(True)
        o.set_margin_size(64)
        o._set_backdrop("black")
        o._set_backdrop_opacity(40)
        o.set_guides(kinds={"thirds"}, visible=True)
        o._set_mode("rect")
        o._set_color(QColor("#123456"))
        nxt = self.new_overlay()
        self.assertEqual((nxt.mode, nxt.margin_enabled, nxt.backdrop, nxt.guides.kinds), ("brush", False, None, set()))
        self.assertEqual((nxt.margin_width, nxt.backdrop_opacity, nxt.color.name()), (64, 0.4, "#123456"),
                         "preferences do carry over")

    def test_factory_reset_asks_then_restores_the_fresh_state(self):
        o = self.o
        fresh = snapshot(o)
        path = o._config.path
        with open(path, "a", encoding="utf-8") as f:
            f.write("\n[compat]\ninput=mouse\n")
        o._set_color(QColor("#123456"))
        o._set_size(30)
        o.set_margin_size(48)
        o.set_margin_linked(False)
        o.set_margin_side("left", 10)
        o._set_backdrop("white")
        o._set_brush_cursor("crosshair")
        o._set_pressure_curve("firm")
        o.add_favorite_color("#00ff00")
        o._set_mode("text")
        o._flush_settings()
        self.assertNotEqual(snapshot(o), fresh)
        o._show_prefs()
        self.addCleanup(o.prefs_popup.close)
        o.factory_reset_btn.click()
        self.assertTrue(o.factory_reset_confirm.isVisibleTo(o.prefs_popup), "asks first")
        self.assertEqual(o.color.name(), "#123456", "nothing changes until confirmed")
        o.factory_reset_ok.click()
        self.assertEqual(snapshot(o), fresh)
        self.assertTrue(o.cursor_buttons["outline"].isChecked())
        self.assertEqual(snapshot(self.new_overlay()), fresh, "and it was saved")
        with open(path, encoding="utf-8") as f:
            self.assertIn("input=mouse", f.read(), "hardware workarounds stay")


class MarginSwitchingTests(CaptureCase):
    def setUp(self):
        super().setUp()
        self.capture(QRect(300, 300, 600, 400))

    def outer(self):
        r = self.o._doc_outer()
        return round(r.width()), round(r.height())

    def test_off_and_on_never_changes_the_widths(self):
        o = self.o
        o.set_margin_size(80)
        on = self.outer()
        for _ in range(20):
            o.canvas_strip.toggle.click()
            o.canvas_strip.toggle.click()
        self.assertEqual((o.margins, self.outer()), ([80] * 4, on))
        o.canvas_strip.toggle.click()
        self.assertFalse(o.margin_enabled)
        self.assertEqual((o._margin_px(), o.margin_width), ((0, 0, 0, 0), 80), "off removes it, keeps its size")

    def test_link_and_unlink_keep_both_sets_of_widths(self):
        o = self.o
        o.set_margin_size(60)
        o.set_margin_linked(False)
        self.assertEqual(o.margins, [60] * 4, "the first unlink starts from the linked width")
        o.set_margin_side("left", 300)
        o.set_margin_side("top", 0)
        custom = [0, 60, 60, 300]
        for _ in range(10):
            o.set_margin_linked(True)
            self.assertEqual(o.margins, [60] * 4, "linking doesn't spread the widest side")
            o.set_margin_linked(False)
            self.assertEqual(o.margins, custom, "unlinking brings the custom sides back")
            o.set_margin_enabled(False)
            o.set_margin_enabled(True)
        self.assertEqual((o.margin_width, o.margin_sides), (60, custom))
        o._flush_settings()
        loaded = o._config.load()
        self.assertEqual((loaded["margin_width"], loaded["margin_sides"], loaded["margin_linked"]),
                         (60, custom, False), "saved without drift")

    def test_reset_margin_restores_the_preset(self):
        o = self.o
        o.set_margin_size(200)
        o.set_margin_linked(False)
        o.set_margin_side("right", 5)
        o.reset_margin()
        self.assertEqual((o.margin_linked, o.margins, o.margin_color),
                         (True, [C.DEFAULT_MARGIN_SIZE] * 4, C.DEFAULT_MARGIN_COLOR))
        o.set_margin_linked(False)
        self.assertEqual(o.margins, [C.DEFAULT_MARGIN_SIZE] * 4)


if __name__ == "__main__":
    unittest.main()
