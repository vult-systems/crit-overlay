"""One properties row, one meaning: [ and ] step the size the row shows,
a mixed selection keeps the settings its kinds share, and the compact
toolbar keeps opacity for every tool."""

import unittest

from tests import qt_env  # must come before other PySide6 imports

import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

from crit_overlay import brush  # noqa: E402
from crit_overlay import crit_kinds as ck  # noqa: E402
from crit_overlay import library as lib  # noqa: E402
from crit_overlay import library_builtin  # noqa: E402
from tests.test_critique import CritiqueCase  # noqa: E402

APP = qt_env.app


class LibraryCase(CritiqueCase):
    """An overlay with its own Crit Library (the user's stays untouched)."""

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.o._library = lib.Library(library_builtin.ENTRIES, Path(tmp.name) / "Library")


class SizeKeyTests(LibraryCase):
    def test_brackets_step_the_size_the_row_shows(self):
        o = self.o
        brush_size = o.brush_size
        o._set_mode("text")
        before = o.text_size
        o.change_size(1)
        self.assertGreater(o.text_size, before, "text: its size")
        o._set_mode("marker")
        before = o.marker_size
        o.change_size(1)
        self.assertGreater(o.marker_size, before, "marker: its size")
        o._set_mode("spotlight")
        before = o.outlines["spotlight"]
        o.change_size(1)
        self.assertGreater(o.outlines["spotlight"], before, "spotlight: its outline")
        o._set_mode("measure")
        o.change_size(1)                     # an instrument's line is fixed
        self.assertEqual(o.brush_size, brush_size, "the brush size never moved behind the row's back")
        o._set_mode("brush")
        o.change_size(1)
        self.assertGreater(o.brush_size, brush_size)


class SharedSettingsTests(LibraryCase):
    def test_a_shape_and_a_spotlight_share_their_line_style(self):
        o = self.o
        o._set_mode("rect")
        self.drag_doc((100, 100), (200, 180))
        o._set_mode("spotlight")
        self.drag_doc((300, 100), (420, 200))
        o._set_mode("select")
        o._set_selected(list(o.history.strokes))
        self.assertIn("line_style", o._props_for("select_group"))
        o._set_line_style("dashed")
        self.assertEqual({brush.line_style(s) for s in o.history.strokes}, {"dashed"})

    def test_compact_keeps_opacity_for_divided_instruments(self):
        o = self.o
        for tool in ("measure", "rhythm"):
            o._set_mode(tool)
            o._set_density("compact")
            self.assertIn("opacity", o._props_for("kit"), tool)
        o._set_density("full")
        o._set_mode("measure")
        self.assertIn("kit_marks", o._props_for("kit"), "names come back on a wider toolbar")


class EveryContextFitsCompactTests(LibraryCase):
    def width(self):
        top, row = self.o._row_widths()
        m = self.o.panel.layout().contentsMargins()
        return max(top, row) + m.left() + m.right()

    def test_tools_and_selections_fit_a_1280_monitor_at_200(self):
        o = self.o
        for tool in ("rect", "lasso", "text", "marker", "spotlight", "callout") + tuple(ck.ORDER):
            o._set_mode(tool)
            o._set_density("compact")   # the mode refits the toolbar to the monitor
            self.assertLessEqual(self.width(), 640, tool)
        for tool, a, b in (("spotlight", (100, 100), (300, 250)), ("callout", (400, 100), (500, 200)),
                           ("measure", (600, 100), (600, 500)), ("rhythm", (700, 100), (900, 100))):
            o._set_mode(tool)
            self.drag_doc(a, b)
            o._set_mode("select")
            o._set_selection(o.history.strokes[-1])
            o._set_density("compact")
            self.assertLessEqual(self.width(), 640, "selected " + tool)
        o._set_density("full")


if __name__ == "__main__":
    unittest.main()
