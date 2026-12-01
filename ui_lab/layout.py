"""Layout helpers for lab pages: a wrapping flow layout, themed cards
(real ChromeFrame bodies, so the toolbar style sheets apply inside them)
and labelled specimens."""

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLayout, QSizePolicy, QVBoxLayout, QWidget

from crit_overlay import theme
from crit_overlay.ui_widgets import ChromeFrame


class FlowLayout(QLayout):
    """Lays items left to right and wraps them (Qt's flow layout example)."""

    def __init__(self, parent=None, spacing=16):
        super().__init__(parent)
        self._items = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _do_layout(self, rect, test):
        m = self.contentsMargins()
        r = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line = r.x(), r.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            if x + hint.width() > r.right() and line > 0:
                x, y, line = r.x(), y + line + self._spacing, 0
            if not test:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line = max(line, hint.height())
        return y + line - rect.y() + m.bottom()


def card(parent, title=None, horizontal=False, spacing=10):
    """A themed body (the toolbar's painted chrome) holding specimens.
    Returns (card, layout)."""
    frame = ChromeFrame(parent)
    theme.style(frame, theme.toolbar_style, theme.field_style, theme.menu_style)
    pad = ChromeFrame.pads()
    outer = QVBoxLayout(frame)
    outer.setContentsMargins(pad[0] + 14, pad[1] + 12, pad[2] + 14, pad[3] + 14)
    outer.setSpacing(spacing)
    if title:
        cap = QLabel(title.upper(), frame)
        cap.setObjectName("MenuHeading")
        outer.addWidget(cap)
    if horizontal:
        row = QHBoxLayout()
        row.setSpacing(spacing)
        outer.addLayout(row)
        return frame, row
    return frame, outer


def specimen(parent, caption, widget):
    """A widget with a small caption under it."""
    box = QWidget(parent)
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(4)
    widget.setParent(box)
    v.addWidget(widget, 0, Qt.AlignmentFlag.AlignLeft)
    cap = QLabel(caption, box)
    cap.setObjectName("LabCaption")
    v.addWidget(cap, 0, Qt.AlignmentFlag.AlignLeft)
    box.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return box


def row(*widgets, spacing=8):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(spacing)
    for x in widgets:
        x.setParent(w)
        h.addWidget(x)
    h.addStretch(1)
    return w
