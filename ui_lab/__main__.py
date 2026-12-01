"""python -m ui_lab [--page N] [--background Mockup|Surface|Dark|Artwork] [--auto]"""

import argparse
import sys

from PySide6.QtWidgets import QApplication


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m ui_lab", description="CritOverlay UI Lab (development only)")
    parser.add_argument("--page", type=int, default=0, help="page to open (0 is the first)")
    parser.add_argument("--background", default="Mockup", help="Mockup, Surface, Dark or Artwork")
    parser.add_argument("--auto", action="store_true", help="reload when a source file is saved")
    parser.add_argument("--appearance", default="light", help="system, light or dark")
    parser.add_argument("--width", type=int, default=None,
                        help="lay out as on a monitor this many logical px wide (e.g. 1280)")
    parser.add_argument("--study", default="", help="interface color study to preview (Palette studies page)")
    parser.add_argument("--geometry", default="", help=argparse.SUPPRESS)
    args, qt_args = parser.parse_known_args(argv)

    app = QApplication([sys.argv[0]] + qt_args)
    from PySide6.QtGui import QFont
    from crit_overlay import text_fonts, theme
    text_fonts.load()  # the bundled faces, Inter included
    font = QFont(theme.FONT_FAMILY)
    font.setPixelSize(theme.T.body_px)
    app.setFont(font)
    from .pages import PaletteStudiesPage
    from .studies import BY_KEY
    from .window import BACKGROUNDS, LabWindow
    PaletteStudiesPage.current = args.study if args.study in BY_KEY else None
    window = LabWindow(args.page, args.background if args.background in BACKGROUNDS else "Mockup", args.auto,
                       args.width, args.appearance)
    if PaletteStudiesPage.current:   # the page applies it when built; the other pages need it now
        theme.set_palette(BY_KEY[args.study][2])
        theme.refresh_widgets()
    try:
        x, y, w, h = (int(n) for n in args.geometry.split(","))
        window.setGeometry(x, y, w, h)
        window.show()
    except ValueError:
        window.resize(1360, 900)
        window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
