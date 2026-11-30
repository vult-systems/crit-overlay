"""The small badge shown while pass-through mode is on.

WA_TransparentForMouseEvents applies to a whole top-level window, so during
pass-through the main overlay (toolbar included) stops taking clicks, and
clicking into the app underneath moves keyboard focus away, which stops F8
from reaching us. This badge is a separate top-level window, so it stays
clickable regardless and gives you a way back to drawing.

Drawn in the chrome's language: a floating panel with the halftone mark,
an amber dot (a mode is active) and a caption over the action.
"""

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QLabel

from . import theme

_CAPTION = "PASS-THROUGH"
_ACTION = "Click to return to drawing  ·  F8"


class PassThroughBadge(QLabel):
    clicked = Signal()

    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool,
        )
        # The text stays for accessibility and the tests; paintEvent draws.
        self.setText("Pass-through ON. Click to return to drawing")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = False
        self._cap_font = QFont(theme.FONT_FAMILY)
        self._cap_font.setPixelSize(theme.T.caption_px - 1)
        self._cap_font.setWeight(QFont.Weight.DemiBold)
        self._cap_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
        self._act_font = QFont(theme.FONT_FAMILY)
        self._act_font.setPixelSize(theme.T.body_px)
        self._mark = theme.logo_size(12, mark=True)
        w = max(QFontMetricsF(self._cap_font).horizontalAdvance(_CAPTION) + 16,
                QFontMetricsF(self._act_font).horizontalAdvance(_ACTION))
        s = theme.M.shadow_pad
        self.setFixedSize(round(s * 2 + 14 + self._mark[0] + 12 + w + 16), s * 2 + theme.M.shadow_drop + 44)

    def sizeHint(self):
        return self.size()

    def adjustSize(self):
        pass  # fixed size, computed from the fonts

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, e):
        P, M = theme.P, theme.M
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        s = M.shadow_pad
        body = QRectF(self.rect()).adjusted(s + 0.5, s + 0.5, -s - 0.5, -s - M.shadow_drop - 0.5)
        theme.paint_chrome(p, body)
        if self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(*theme.rgba_tuple(P.ink, P.hover_a)))
            p.drawRoundedRect(body.adjusted(1, 1, -1, -1), M.radius_panel - 1, M.radius_panel - 1)
        mw, mh = self._mark
        x = body.left() + 14
        p.drawPixmap(QRectF(x, body.center().y() - mh / 2, mw, mh), theme.logo_pixmap(12, 3.0, mark=True),
                     QRectF(0, 0, mw * 3, mh * 3))
        x += mw + 12
        top = body.top() + 7
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(P.active))
        p.drawEllipse(QPointF(x + 4, top + 8), 4, 4)
        p.setFont(self._cap_font)
        p.setPen(QColor(P.ink))
        p.drawText(QRectF(x + 14, top, body.right() - x, 16), Qt.AlignmentFlag.AlignVCenter, _CAPTION)
        p.setFont(self._act_font)
        p.setPen(QColor(P.ink_muted))
        p.drawText(QRectF(x, top + 16, body.right() - x, 18), Qt.AlignmentFlag.AlignVCenter, _ACTION)
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)
