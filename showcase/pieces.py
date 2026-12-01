"""The work being critiqued: CC0 images from The Met's Open Access program
and Poly Haven (see art/CREDITS.md), staged the way each discipline
presents work for review. Product renders sit on a studio sweep; the
sculpture and the painting are shown as photographed.

Critique marks are placed in each subject's own fractions (`at(fx, fy)`),
so they stay on their features whatever size the piece is shown at.
"""

from pathlib import Path

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QRadialGradient

from . import stage as st

ART = Path(__file__).resolve().parent / "art"
CENTER = QPointF(720, 470)     # where the viewer window sits on the desktop


class Piece:
    def __init__(self, image, w, h, title, place=(0.0, 0.0, 1.0, 1.0)):
        self.image, self.w, self.h, self.title, self.place = image, w, h, title, place

    def rect(self):
        return QRect(round(CENTER.x() - self.w / 2), round(CENTER.y() - self.h / 2), self.w, self.h)

    def at(self, fx, fy):
        """A point given in the subject's fractions, in document coordinates."""
        x0, y0, pw, ph = self.place
        return QPointF((x0 + fx * pw) * self.w, (y0 + fy * ph) * self.h)

    def stage(self, appearance="light"):
        return st.Stage(self.image, self.rect(), self.title, appearance)


def _load(name):
    img = QImage(str(ART / name))
    if img.isNull():
        raise FileNotFoundError(ART / name)
    return img


def _fitted(img, w, h):
    out = img.scaled(round(w * st.DPR), round(h * st.DPR), Qt.AspectRatioMode.IgnoreAspectRatio,
                     Qt.TransformationMode.SmoothTransformation)
    out.setDevicePixelRatio(st.DPR)
    return out


def _board(product, w, h, place, top, bottom, shadows):
    """A product render on a seamless sweep with soft contact shadows.
    `shadows`: (fx, fy, rx, ry, alpha) in the product's fractions."""
    img = QImage(round(w * st.DPR), round(h * st.DPR), QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(st.DPR)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    sweep = QLinearGradient(0, 0, 0, h)
    sweep.setColorAt(0, QColor(top))
    sweep.setColorAt(0.62, QColor(top).darker(104))
    sweep.setColorAt(1, QColor(bottom))
    p.fillRect(QRectF(0, 0, w, h), sweep)
    glow = QRadialGradient(QPointF(w * 0.45, h * 0.38), w * 0.6)
    glow.setColorAt(0, QColor(255, 255, 255, 34))
    glow.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillRect(QRectF(0, 0, w, h), glow)
    x0, y0, pw, ph = place
    for fx, fy, rx, ry, alpha in shadows:
        c = QPointF((x0 + fx * pw) * w, (y0 + fy * ph) * h)
        rx, ry = rx * pw * w, ry * ph * h
        g = QRadialGradient(c, rx)
        g.setColorAt(0, QColor(0, 0, 0, alpha))
        g.setColorAt(0.55, QColor(0, 0, 0, alpha // 3))
        g.setColorAt(1, QColor(0, 0, 0, 0))
        p.save()
        p.translate(c)
        p.scale(1, ry / rx)
        p.translate(-c)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawEllipse(c, rx, rx)
        p.restore()
    p.drawImage(QRectF(x0 * w, y0 * h, pw * w, ph * h), product)
    p.end()
    return img


def ugolino():
    """Jean-Baptiste Carpeaux, Ugolino and His Sons, 1865-67 (The Met 204812)."""
    w, h = 420, 560
    return Piece(_fitted(_load("ugolino.jpg"), w, h), w, h, "carpeaux_ugolino_master-study.jpg")


def oxbow():
    """Thomas Cole, View from Mount Holyoke ... The Oxbow, 1836 (The Met 10497)."""
    img = _load("oxbow.jpg")
    w, h = 780, round(780 * img.height() / img.width())
    return Piece(_fitted(img, w, h), w, h, "cole_oxbow_composition-study.jpg")


def drill():
    """Poly Haven Drill_01, on a warm studio sweep for an industrial design review."""
    w, h = 720, 540
    place =(0.5 - 0.84 * (1197 / 1200) * (h / w) / 2, 0.075, 0.84 * (1197 / 1200) * (h / w), 0.84)
    img = _board(_load("drill.png"), w, h, place, "#efede8", "#cbc7bf",
                 [(0.78, 0.985, 0.30, 0.035, 120), (0.78, 0.99, 0.48, 0.06, 50)])
    return Piece(img, w, h, "drill_v07_design-review.png", place)


def megaphone():
    """Poly Haven Megaphone_01, on a neutral lookdev sweep for a material review."""
    w, h = 720, 540
    pw = 0.86
    ph = pw * (w / h) * (1131 / 1599)
    place = ((1 - pw) / 2, 0.06, pw, ph)
    img = _board(_load("megaphone.png"), w, h, place, "#7c7b77", "#3e3d3a",
                 [(0.62, 1.0, 0.10, 0.03, 140), (0.10, 0.88, 0.12, 0.03, 110), (0.45, 0.93, 0.5, 0.05, 60)])
    return Piece(img, w, h, "megaphone_lookdev_v12.png", place)
