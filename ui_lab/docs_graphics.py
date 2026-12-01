"""Render the usage guide's toolbar diagram and key map.

    python -m ui_lab.docs_graphics [--browser PATH] [--skip-toolbar]

1. Renders the real toolbar (light and dark) through the lab's Sandbox, on
   the offscreen platform at 2x, as on a 1440 px wide monitor, and measures
   where each labelled control sits. Writes docs/images/src/toolbar-*.png
   and toolbar-geometry.js, so the callouts follow the toolbar if it
   changes.
2. Screenshots docs/images/src/toolbar-and-keys.html in a headless Edge or
   Chrome, one section and theme at a time, at 2x, and trims each to its
   content with a 48 px margin: docs/images/toolbar-anatomy-*.png and
   docs/images/keys-first-*.png.

Development only, like the rest of ui_lab. The labels and keys live in the
HTML; check them against Overlay._install_shortcuts when they change.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "images" / "src"
OUT = ROOT / "docs" / "images"
DPR = 2.0
MONITOR_WIDTH = 1440
BACKGROUNDS = {"light": "#fbf6ed", "dark": "#1f1e1c"}
# Output name, section id, browser width in CSS px (as first published).
SECTIONS = (("toolbar-anatomy", "toolbar", 1040), ("keys-first", "keys", 1304))
PAD = 48

# Each callout's control: (id, how to find it). Tooltips are the app's own.
PRIMARY = (("select", "Select and move"), ("brush", "Brush (B)"), ("eraser", "Eraser (E)"),
           ("shapes", "Shapes (U"), ("text", "Text (T)"), ("critique", "(K)"), ("undo", "Undo"),
           ("redo", "Redo"), ("history", "HistoryStrip"), ("clear", "Clear all"),
           ("area", "Capture an area"), ("monitor", "Capture the whole monitor"),
           ("save", "Save the annotated image"), ("more", "More:"))
CONTEXT = (("brush_chip", "Brush:"), ("size", "Size:"), ("opacity", "Opacity:"), ("color", "Color:"))


def _controls(panel):
    from PySide6.QtWidgets import QWidget
    for w in panel.findChildren(QWidget):
        if w.isVisible():
            yield w, type(w).__name__, (w.toolTip() or "").split("\n")[0]


def _find(panel, needle, row):
    """The visible control in `row` ('primary' or 'context') whose tooltip
    holds `needle` (or whose class is named `needle`)."""
    h = panel.height()
    for w, cls, tip in _controls(panel):
        c = w.mapTo(panel, w.rect().center())
        in_row = c.y() < h * 0.55 if row == "primary" else c.y() > h * 0.55
        if not in_row:
            continue
        if cls == needle or (cls not in ("QWidget", "QLabel") and needle in tip and w.width() < 300):
            return w
    raise LookupError(f"no {row} control matching {needle!r}")


def render_toolbar():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QColor, QFont, QPixmap, QRegion
    from PySide6.QtWidgets import QApplication, QWidget

    app = QApplication.instance() or QApplication([sys.argv[0]])
    from crit_overlay import text_fonts, theme
    text_fonts.load()
    font = QFont(theme.FONT_FAMILY)
    font.setPixelSize(theme.T.body_px)
    app.setFont(font)
    from .sandbox import Sandbox

    geometry = None
    for appearance in ("light", "dark"):
        box = Sandbox(appearance)
        try:
            o = box.overlay
            box.set_width(MONITOR_WIDTH)
            box.set_capture(True)
            o._set_mode("brush")
            o._set_color(QColor("#d95450"))   # Crimson 500, as in the published diagram
            o.show()
            app.processEvents()
            app.processEvents()
            panel = o.panel
            pm = QPixmap(round(panel.width() * DPR), round(panel.height() * DPR))
            pm.setDevicePixelRatio(DPR)
            pm.fill(Qt.GlobalColor.transparent)
            panel.render(pm, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
            if not pm.save(str(SRC / f"toolbar-{appearance}.png")):
                raise OSError(f"couldn't write toolbar-{appearance}.png")
            if geometry is None:
                pw, ph = panel.width(), panel.height()

                def pct(w):
                    return round(w.mapTo(panel, w.rect().center()).x() / pw * 100, 2)
                prim = {key: _find(panel, needle, "primary") for key, needle in PRIMARY}
                ctx = {key: _find(panel, needle, "context") for key, needle in CONTEXT}
                buttons = [w for k, w in prim.items() if k != "history"]
                geometry = {
                    "x": {k: pct(w) for k, w in {**prim, **ctx}.items()},
                    # Leaders stop at the primary buttons' top edge and the
                    # properties row's bottom edge.
                    "primary_top": round(min(w.mapTo(panel, w.rect().topLeft()).y() for w in buttons) / ph, 4),
                    "context_bottom": round(max(w.mapTo(panel, w.rect().bottomLeft()).y() + 1
                                                for w in ctx.values()) / ph, 4),
                }
            o.hide()
        finally:
            box.close()
            app.processEvents()
    (SRC / "toolbar-geometry.js").write_text(
        "// Generated by `python -m ui_lab.docs_graphics` from the real toolbar; don't edit.\n"
        f"window.TOOLBAR_GEOMETRY = {json.dumps(geometry, indent=2)};\n", encoding="utf-8")
    print("toolbar:", json.dumps(geometry))


def find_browser(explicit=None):
    candidates = [explicit, os.environ.get("CHROME"), shutil.which("msedge"), shutil.which("chrome"),
                  shutil.which("chromium")]
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            candidates += [str(Path(base) / "Microsoft/Edge/Application/msedge.exe"),
                           str(Path(base) / "Google/Chrome/Application/chrome.exe")]
    for c in candidates:
        if c and Path(c).is_file():
            return c
    raise FileNotFoundError("No Edge or Chrome found; pass --browser")


def trim(src, dst, background):
    """Crop to everything that isn't the page background, plus PAD px."""
    from PySide6.QtGui import QColor, QImage, QPainter
    img = QImage(str(src)).convertToFormat(QImage.Format.Format_RGB32)
    w, h = img.width(), img.height()
    row = QImage(w, 1, QImage.Format.Format_RGB32)
    row.fill(QColor(background))
    blank = bytes(row.constScanLine(0))[: w * 4]
    px = blank[:4]
    used = [(y, bytes(img.constScanLine(y))[: w * 4]) for y in range(h)]
    used = [(y, data) for y, data in used if data != blank]
    if not used:
        raise ValueError(f"{src} is blank")
    top, bottom = used[0][0], used[-1][0]
    left, right = w, -1
    for _y, data in used:
        lo = next(i for i in range(w) if data[i * 4:i * 4 + 4] != px)
        hi = next(i for i in range(w - 1, -1, -1) if data[i * 4:i * 4 + 4] != px)
        left, right = min(left, lo), max(right, hi)
    out = QImage(right - left + 1 + 2 * PAD, bottom - top + 1 + 2 * PAD, QImage.Format.Format_RGB32)
    out.fill(QColor(background))
    p = QPainter(out)
    p.drawImage(PAD, PAD, img, left, top, right - left + 1, bottom - top + 1)
    p.end()
    if not out.save(str(dst)):
        raise OSError(f"couldn't write {dst}")


def render_pages(browser):
    page = (SRC / "toolbar-and-keys.html").resolve().as_uri()
    with tempfile.TemporaryDirectory(prefix="crit-docs-") as tmp:
        for name, section, width in SECTIONS:
            for theme in ("light", "dark"):
                shot = Path(tmp) / f"{name}-{theme}.png"
                cmd = [browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                       "--allow-file-access-from-files", f"--user-data-dir={Path(tmp) / 'profile'}",
                       f"--force-device-scale-factor={DPR:g}", f"--window-size={width},1000",
                       "--virtual-time-budget=5000", f"--screenshot={shot}",
                       f"{page}?section={section}&theme={theme}"]
                subprocess.run(cmd, check=True, timeout=120, capture_output=True)
                if not shot.is_file():
                    raise RuntimeError(f"the browser wrote no screenshot for {name}-{theme}")
                trim(shot, OUT / f"{name}-{theme}.png", BACKGROUNDS[theme])
                print("wrote", (OUT / f"{name}-{theme}.png").relative_to(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m ui_lab.docs_graphics", description=__doc__.split("\n")[0])
    parser.add_argument("--browser", help="Edge or Chrome executable (default: found automatically)")
    parser.add_argument("--skip-toolbar", action="store_true", help="reuse the toolbar images and geometry")
    args = parser.parse_args(argv)
    if not args.skip_toolbar:
        render_toolbar()
    render_pages(find_browser(args.browser))
    return 0


if __name__ == "__main__":
    sys.exit(main())
