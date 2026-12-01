"""Bake crit_overlay/icon.py's application icon to assets/icon.ico.

Run once (or whenever the icon design changes) before packaging.exe build:
    python packaging/build_icon.py

The .ico holds every size in icon.SIZES as PNG images (Vista+ format), so
Explorer, the taskbar and the title bar each get a crisp one, including
the simplified small-size mark.
"""

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QGuiApplication

from crit_overlay.icon import SIZES, app_pixmap


def _png(pixmap):
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buf, "PNG")
    buf.close()
    return bytes(data)


def ico_bytes(images):
    """images: [(size, png bytes)] -> a multi-resolution .ico."""
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for size, png in images:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
        blobs += png
    return header + entries + blobs


def main():
    # QPainter needs a QGuiApplication alive while the icon is rendered.
    app = QGuiApplication(sys.argv)
    assets_dir = Path(__file__).resolve().parent.parent / "assets"
    assets_dir.mkdir(exist_ok=True)
    out = assets_dir / "icon.ico"
    images = [(s, _png(app_pixmap(s))) for s in SIZES]
    out.write_bytes(ico_bytes(images))
    print(f"Wrote {out} ({', '.join(str(s) for s in SIZES)})")
    del app
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
