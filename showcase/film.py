"""Helpers for filming the stage: gestures that play out over frames, and a
recorder that turns them into stills and looping GIFs (ffmpeg)."""

import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QKeyEvent, QPainter

from . import stage as st

OUT = Path(__file__).resolve().parent / "out"


def ease(t):
    return 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, t)))


def lerp(a, b, t):
    return QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t)


class Recorder:
    """Collects frames of a region of the monitor (logical px) at a given
    output width, then writes a GIF. `hold(n)` repeats the last frame."""

    def __init__(self, s, name, crop=None, width=1200, fps=25):
        self.s, self.name, self.width, self.fps = s, name, width, fps
        self.crop = QRect(crop) if crop is not None else QRect(0, 0, st.LOGICAL_W, st.LOGICAL_H)
        self._dir = Path(tempfile.mkdtemp(prefix=f"crit-{name}-"))
        self.n = 0
        self.cursor = None     # (QPointF window coords, kind) painted on frames
        self.last = None

    def shot(self, panels=True):
        s = self.s
        s.o.toast_label.hide()
        s.o.hover_tip.hide()
        # The app's own brush cursor follows the last pointer position; the
        # recorder paints its own pointer instead, so it's never doubled.
        s.o.cursor_pos = None
        full = s.frame(panels=panels)
        c = self.crop
        pm = full.copy(QRect(round(c.x() * st.DPR), round(c.y() * st.DPR),
                             round(c.width() * st.DPR), round(c.height() * st.DPR)))
        pm.setDevicePixelRatio(1)
        if self.cursor is not None:
            pos, kind = self.cursor
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            draw_pointer(p, (pos - QPointF(c.topLeft())) * st.DPR, kind, st.DPR)
            p.end()
        h = round(pm.height() * self.width / pm.width())
        img = pm.toImage().scaled(self.width, h, Qt.AspectRatioMode.IgnoreAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation)
        self.last = img
        img.save(str(self._dir / f"f{self.n:05d}.png"))
        self.n += 1
        return img

    def fade(self, frames, panels=True):
        """Shoot the current state and cross-dissolve into it from the last frame."""
        before = self.last
        after = self.shot(panels)
        self.n -= 1
        for i in range(1, frames + 1):
            t = ease(i / frames)
            img = before.copy()
            p = QPainter(img)
            p.setOpacity(t)
            p.drawImage(0, 0, after)
            p.end()
            img.save(str(self._dir / f"f{self.n:05d}.png"))
            self.n += 1
        self.last = after

    def hold(self, frames):
        for _ in range(frames):
            self.last.save(str(self._dir / f"f{self.n:05d}.png"))
            self.n += 1

    def still(self, path):
        self.last.save(str(path))

    def gif(self, path, colors=192):
        """Two-pass palette GIF; `-loop 0` loops forever."""
        ff = shutil.which("ffmpeg")
        pattern = str(self._dir / "f%05d.png")
        pal = self._dir / "palette.png"
        subprocess.run([ff, "-v", "error", "-y", "-framerate", str(self.fps), "-i", pattern,
                        "-vf", f"palettegen=max_colors={colors}:stats_mode=diff", str(pal)], check=True)
        subprocess.run([ff, "-v", "error", "-y", "-framerate", str(self.fps), "-i", pattern, "-i", str(pal),
                        "-lavfi", "paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", "-loop", "0", str(path)],
                       check=True)
        return path

    def mp4(self, path):
        ff = shutil.which("ffmpeg")
        subprocess.run([ff, "-v", "error", "-y", "-framerate", str(self.fps), "-i", str(self._dir / "f%05d.png"),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart",
                        "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", str(path)], check=True)

    def cleanup(self):
        shutil.rmtree(self._dir, ignore_errors=True)


def draw_pointer(p, at, kind, scale):
    """A cursor stand-in (the real one isn't in a window grab): a pen nib
    dot while drawing, an arrow pointer otherwise."""
    p.save()
    p.translate(at)
    p.scale(scale, scale)
    if kind == "pen":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 230))
        p.drawEllipse(QPointF(0, 0), 4.2, 4.2)
        p.setBrush(QColor(31, 30, 28))
        p.drawEllipse(QPointF(0, 0), 2.4, 2.4)
    elif kind == "cross":
        p.setPen(Qt.PenStyle.NoPen)
        for col, w in ((QColor(255, 255, 255), 3.2), (QColor(31, 30, 28), 1.4)):
            p.setBrush(col)
            p.drawRect(QRectF(-9, -w / 2, 18, w))
            p.drawRect(QRectF(-w / 2, -9, w, 18))
    else:
        from PySide6.QtGui import QPainterPath, QPen
        path = QPainterPath(QPointF(0, 0))
        for x, y in ((0, 17), (4.2, 13.2), (7, 19.6), (9.8, 18.4), (7.1, 12.2), (12.4, 12.2)):
            path.lineTo(x, y)
        path.closeSubpath()
        p.setPen(QPen(QColor(255, 255, 255), 1.4))
        p.setBrush(QColor(31, 30, 28))
        p.drawPath(path)
    p.restore()


# -- gestures ------------------------------------------------------------------------------------

def pen_path(s, rec, pts, pressures=None, every=1, doc=True):
    """Draw through `pts` (document coords if `doc`) with the synthetic pen,
    shooting a frame every `every` samples."""
    view = (lambda p: s.view(p.x(), p.y())) if doc else (lambda p: QPointF(p))
    n = len(pts)
    pr = pressures or [0.25 + 0.6 * math.sin(math.pi * i / max(1, n - 1)) for i in range(n)]
    v0 = view(pts[0])
    s.pen("press", v0.x(), v0.y(), pr[0])
    for i in range(1, n):
        v = view(pts[i])
        s.pen("move", v.x(), v.y(), pr[i])
        if rec is not None and i % every == 0:
            rec.cursor = (v, "pen")
            rec.shot()
    v = view(pts[-1])
    s.pen("release", v.x(), v.y(), 0)
    s.pump()


def mouse_drag(s, rec, a, b, steps=14, doc=True, kind="arrow", mods=Qt.KeyboardModifier.NoModifier):
    view = (lambda p: s.view(p.x(), p.y())) if doc else (lambda p: QPointF(p))
    va, vb = view(a), view(b)
    s.mouse("press", va.x(), va.y(), mods)
    for i in range(1, steps + 1):
        v = lerp(va, vb, ease(i / steps))
        s.mouse("move", v.x(), v.y(), mods)
        if rec is not None:
            rec.cursor = (v, kind)
            rec.shot()
    s.mouse("release", vb.x(), vb.y(), mods)
    s.pump()


def click(s, p, doc=True):
    v = s.view(p.x(), p.y()) if doc else QPointF(p)
    s.mouse("press", v.x(), v.y())
    s.mouse("release", v.x(), v.y())
    s.pump()
    return v


def type_text(s, rec, text, every=1):
    for i, ch in enumerate(text):
        if ch == "\n":
            ev = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier, "\r")
        else:
            ev = QKeyEvent(QEvent.Type.KeyPress, 0, Qt.KeyboardModifier.NoModifier, ch)
        s.o.keyPressEvent(ev)
        if rec is not None and i % every == 0:
            rec.shot()


def curve(points, spacing=5.0):
    """A smooth pen path through `points` (Catmull-Rom), evenly sampled."""
    pts = [QPointF(p) for p in points]
    pts = [pts[0]] + pts + [pts[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        d = math.hypot(p2.x() - p1.x(), p2.y() - p1.y())
        k = max(2, int(d / spacing))
        for j in range(k):
            t = j / k
            t2, t3 = t * t, t * t * t
            out.append(QPointF(
                0.5 * (2 * p1.x() + (-p0.x() + p2.x()) * t + (2 * p0.x() - 5 * p1.x() + 4 * p2.x() - p3.x()) * t2
                       + (-p0.x() + 3 * p1.x() - 3 * p2.x() + p3.x()) * t3),
                0.5 * (2 * p1.y() + (-p0.y() + p2.y()) * t + (2 * p0.y() - 5 * p1.y() + 4 * p2.y() - p3.y()) * t2
                       + (-p0.y() + 3 * p1.y() - 3 * p2.y() + p3.y()) * t3)))
    out.append(pts[-2])
    return out

