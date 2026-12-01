"""The Technical Instrument controls on the real overlay: the history strip
(through the real undo and redo), the pressure graph (the real curves),
the glyph icons and the dot-track slider."""

import unittest

from tests import qt_env  # noqa: F401  must come before other PySide6 imports

from PySide6.QtCore import QEvent, QPointF, QSize, Qt  # noqa: E402
from PySide6.QtGui import QIcon, QMouseEvent  # noqa: E402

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
        o._show_prefs()
        self.addCleanup(o.prefs_popup.close)
        g = o.pressure_graph
        box = g._box()
        t = 0.5
        for name in ("firm", "soft", "normal"):
            y = box.bottom() - (t ** C.PRESSURE_CURVES[name]) * box.height()
            click(g, box.left() + t * box.width(), y)
            self.assertEqual(o.pressure_curve, name)
            self.assertTrue(o.pressure_buttons[name].isChecked())

    def test_family_glyphs_render_crisp_in_the_palette(self):
        icon = icons.build_icon("brush", active_color="active_ink")
        img = icon.pixmap(QSize(22, 22), 1.0).toImage()
        colors = {img.pixelColor(x, y).name() for x in range(22) for y in range(22) if img.pixelColor(x, y).alpha()}
        self.assertEqual(colors, {theme.P.ink.lower()}, "whole cells at 1x: no grey edges")
        on = icon.pixmap(QSize(22, 22), 1.0, QIcon.Mode.Normal, QIcon.State.On).toImage()
        on_colors = {on.pixelColor(x, y).name() for x in range(22) for y in range(22) if on.pixelColor(x, y).alpha()}
        self.assertEqual(on_colors, {theme.P.active_ink.lower()})
        self.assertIsNotNone(glyphs.rows("clear"), "toolbar names map to the family")

    def test_dot_slider_keeps_continuous_values(self):
        s = DotSlider()
        s.setRange(0, 1000)
        s.resize(212, 24)
        click(s, 6 + 200 * 0.3337, 12)
        self.assertEqual(s.value(), round(1000 * 0.3337), "a value between dots, not snapped to one")


if __name__ == "__main__":
    unittest.main()
