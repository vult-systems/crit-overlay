"""Image analysis for critique: non-destructive views of the captured image.

Grayscale, value grouping, a saturation map, squint blur, exposure and
contrast. Each works on a copy and never on the capture itself or the
annotations above it.

Done with Qt alone: per-channel tone curves go through bytes.translate (a
256-entry lookup applied to the raw pixels in C), and the channel math
(weighted sums, per-pixel max and min) through QPainter composition modes.
That keeps a 4K capture well under a second without bundling numpy.

Kept free of Overlay state so it can be unit-tested directly.
"""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter

MODES = ("original", "grayscale", "values", "saturation")
MODE_LABELS = {"original": "Original", "grayscale": "Grayscale", "values": "Value groups",
               "saturation": "Saturation"}
# Rec. 709 luma weights: green carries most of the lightness we see.
LUMA = (0.2126, 0.7152, 0.0722)


class Adjustments:
    """What the analysis view shows. Mirroring is a view flip of the whole
    canvas (capture.Capture.flip_h / flip_v), so annotations stay on the
    features they mark; it is kept here with the rest of the view state."""

    __slots__ = ("mode", "steps", "blur", "exposure", "contrast", "flip_h", "flip_v", "include_in_export")

    def __init__(self):
        self.reset()
        self.include_in_export = False

    def reset(self):
        self.mode = "original"
        self.steps = 5          # value groups
        self.blur = 0.0         # squint, in image logical px
        self.exposure = 0.0     # stops, -2..2
        self.contrast = 0.0     # -100..100
        self.flip_h = False
        self.flip_v = False

    def key(self):
        """What the processed image depends on (not the flips)."""
        return (self.mode, self.steps if self.mode == "values" else 0, round(self.blur, 2),
                round(self.exposure, 3), round(self.contrast, 2))

    def is_identity(self):
        return self.key() == ("original", 0, 0.0, 0.0, 0.0)

    def is_active(self):
        return not self.is_identity() or self.flip_h or self.flip_v


def _bytes_of(image):
    """(bytearray of RGBX8888 pixels, width, height): 4 bytes a pixel, no
    row padding."""
    img = image.convertToFormat(QImage.Format.Format_RGBX8888)
    w, h = img.width(), img.height()
    return bytearray(img.constBits()[:w * h * 4]), w, h


def _from_bytes(buf, w, h, fmt, dpr, stride=None):
    img = QImage(bytes(buf), w, h, stride or w * (4 if fmt != QImage.Format.Format_Grayscale8 else 1), fmt)
    img = img.copy()  # own the pixels
    img.setDevicePixelRatio(dpr)
    return img


def _gray(channel, w, h, dpr):
    """A Grayscale8 image of one channel's bytes (rows padded as Qt wants)."""
    stride = (w + 3) // 4 * 4
    if stride != w:
        pad = bytes(stride - w)
        channel = b"".join(channel[y * w:(y + 1) * w] + pad for y in range(h))
    return _from_bytes(channel, w, h, QImage.Format.Format_Grayscale8, dpr, stride)


def _gray_bytes(image):
    """Grayscale8 image to unpadded bytes."""
    w, h = image.width(), image.height()
    bpl = image.bytesPerLine()
    raw = bytes(image.constBits()[:bpl * h])
    if bpl == w:
        return raw
    return b"".join(raw[y * bpl:y * bpl + w] for y in range(h))


def _combine(images, mode, w, h, dpr):
    """Composite gray images (pixel ratio 1, so they line up pixel for
    pixel) with a QPainter composition mode, first one as the base.
    Returns a Grayscale8 image at `dpr`."""
    out = QImage(w, h, QImage.Format.Format_RGB32)
    out.fill(QColor(0, 0, 0))
    p = QPainter(out)
    try:
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        p.drawImage(0, 0, images[0])
        p.setCompositionMode(mode)
        for img in images[1:]:
            p.drawImage(0, 0, img)
    finally:
        p.end()
    gray = out.convertToFormat(QImage.Format.Format_Grayscale8)  # all channels equal
    gray.setDevicePixelRatio(dpr)
    return gray


def tone_curve(exposure, contrast):
    """256-byte lookup: exposure in stops (gain on the encoded value), then
    contrast around mid-gray."""
    gain = 2.0 ** exposure
    c = max(0.0, (100.0 + contrast) / 100.0)
    out = bytearray(256)
    for v in range(256):
        x = (v / 255.0) * gain
        x = (x - 0.5) * c + 0.5
        out[v] = max(0, min(255, int(round(x * 255))))
    return bytes(out)


def value_curve(steps):
    """Lookup that groups 0..255 into `steps` flat values, each shown at the
    middle of its band, black and white at the ends."""
    steps = max(2, int(steps))
    out = bytearray(256)
    for v in range(256):
        band = min(steps - 1, v * steps // 256)
        out[v] = int(round(band * 255 / (steps - 1)))
    return bytes(out)


def luma(image):
    """Rec. 709 luma as a Grayscale8 image: R, G and B each through a
    weighted lookup, then added with the Plus composition mode."""
    dpr = image.devicePixelRatio()
    buf, w, h = _bytes_of(image)
    parts = []
    for i, weight in enumerate(LUMA):
        table = bytes(int(round(v * weight)) for v in range(256))
        parts.append(_gray(bytes(buf[i::4]).translate(table), w, h, 1.0))
    return _combine(parts, QPainter.CompositionMode.CompositionMode_Plus, w, h, dpr)


def chroma(image):
    """Colorfulness: max(R, G, B) - min(R, G, B) per pixel, as Grayscale8
    (white is fully saturated, black is neutral gray)."""
    dpr = image.devicePixelRatio()
    buf, w, h = _bytes_of(image)
    chans = [_gray(bytes(buf[i::4]), w, h, 1.0) for i in range(3)]
    hi = _combine(chans, QPainter.CompositionMode.CompositionMode_Lighten, w, h, 1.0)
    lo = _combine(chans, QPainter.CompositionMode.CompositionMode_Darken, w, h, 1.0)
    return _combine([hi, lo], QPainter.CompositionMode.CompositionMode_Difference, w, h, dpr)


def blur(image, radius):
    """Squint: an area-averaged downscale and a smooth upscale. radius in
    logical px; about a box blur that wide."""
    if radius <= 0.25:
        return image
    dpr = image.devicePixelRatio()
    w, h = image.width(), image.height()
    f = 1.0 + radius * dpr / 2.0
    small = image.scaled(QSize(max(1, round(w / f)), max(1, round(h / f))),
                         Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    out = small.scaled(QSize(w, h), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    out.setDevicePixelRatio(dpr)
    return out


def apply(image, adj):
    """The analysis view of `image` (a QImage or QPixmap at its own pixel
    ratio). Never changes `image`. Returns a QImage, ARGB32 premultiplied,
    at the same size and ratio."""
    img = image.toImage() if hasattr(image, "toImage") else QImage(image)
    dpr = img.devicePixelRatio() or 1.0
    if adj.exposure or adj.contrast:
        buf, w, h = _bytes_of(img)
        buf = bytearray(buf.translate(tone_curve(adj.exposure, adj.contrast)))
        buf[3::4] = b"\xff" * (w * h)
        img = _from_bytes(buf, w, h, QImage.Format.Format_RGBX8888, dpr)
    img = blur(img, adj.blur)
    if adj.mode == "grayscale":
        img = luma(img)
    elif adj.mode == "values":
        gray = luma(img)
        w, h = gray.width(), gray.height()
        img = _gray(_gray_bytes(gray).translate(value_curve(adj.steps)), w, h, dpr)
    elif adj.mode == "saturation":
        img = chroma(img)
    out = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    out.setDevicePixelRatio(dpr)
    return out


def mirrored(image, flip_h, flip_v):
    """The image flipped for the view (QImage.flipped needs Qt 6.9; the
    build ships 6.8, where it is mirrored)."""
    if not (flip_h or flip_v):
        return image
    img = image.toImage() if hasattr(image, "toImage") else image
    flip = getattr(img, "flipped", None)
    if flip is not None:
        o = Qt.Orientation
        orient = (o.Horizontal if flip_h else o(0)) | (o.Vertical if flip_v else o(0))
        out = flip(orient)
    else:
        out = img.mirrored(flip_h, flip_v)
    out.setDevicePixelRatio(img.devicePixelRatio())
    return out

