"""Caret, selection and editing for text being typed on the canvas.

A QTextDocument and QTextCursor do the editing, so word movement, wrapped
Home/End and Up/Down, surrogate pairs and in-edit undo behave as they do in
any Qt text field. The editor's document is configured exactly like the one
brush.text_document() lays out for drawing (brush.configure_document), and
every geometry query here goes through brush's text space helpers, so the
caret and highlight always line up with the glyphs.
"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QTextCursor, QTextDocument

from . import brush

_PARA = " "  # QTextCursor.selectedText() paragraph separator

_MOVES = {
    "left": QTextCursor.MoveOperation.Left,
    "right": QTextCursor.MoveOperation.Right,
    "up": QTextCursor.MoveOperation.Up,
    "down": QTextCursor.MoveOperation.Down,
    "home": QTextCursor.MoveOperation.StartOfLine,
    "end": QTextCursor.MoveOperation.EndOfLine,
    "start": QTextCursor.MoveOperation.Start,
    "finish": QTextCursor.MoveOperation.End,
    "word_left": QTextCursor.MoveOperation.WordLeft,
    "word_right": QTextCursor.MoveOperation.WordRight,
}


class TextEditor:
    def __init__(self, stroke):
        self.stroke = stroke
        self.doc = QTextDocument()
        self.doc.setPlainText(stroke.text)
        self.doc.setUndoRedoEnabled(True)
        self.doc.clearUndoRedoStacks()
        self.cursor = QTextCursor(self.doc)
        self.cursor.movePosition(QTextCursor.MoveOperation.End)
        self._relayout()

    @property
    def text(self):
        return self.stroke.text

    @property
    def caret(self):
        return self.cursor.position()

    @property
    def anchor(self):
        return self.cursor.anchor()

    def _relayout(self):
        brush.configure_document(self.doc, self.stroke)

    def _changed(self):
        self.stroke.text = self.doc.toPlainText()
        self._relayout()

    # -- selection --------------------------------------------------------

    def has_selection(self):
        return self.cursor.hasSelection()

    def selection(self):
        return self.cursor.selectionStart(), self.cursor.selectionEnd()

    def selected_text(self):
        return self.cursor.selectedText().replace(_PARA, "\n")

    def select_all(self):
        self.cursor.select(QTextCursor.SelectionType.Document)

    def select_word_at(self, point):
        self.place(point)
        self.cursor.select(QTextCursor.SelectionType.WordUnderCursor)

    def select_line_at(self, point):
        self.place(point)
        self.cursor.select(QTextCursor.SelectionType.BlockUnderCursor)
        if self.selected_text().startswith("\n"):  # BlockUnderCursor takes the break before
            end = self.cursor.selectionEnd()
            self.cursor.setPosition(self.cursor.selectionStart() + 1)
            self.cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)

    # -- editing ----------------------------------------------------------

    def insert(self, s):
        self.cursor.insertText(s)
        self._changed()

    def backspace(self, word=False):
        if word and not self.cursor.hasSelection():
            self.cursor.movePosition(QTextCursor.MoveOperation.PreviousWord, QTextCursor.MoveMode.KeepAnchor)
            self.cursor.removeSelectedText()
        else:
            self.cursor.deletePreviousChar()
        self._changed()

    def delete(self, word=False):
        if word and not self.cursor.hasSelection():
            self.cursor.movePosition(QTextCursor.MoveOperation.NextWord, QTextCursor.MoveMode.KeepAnchor)
            self.cursor.removeSelectedText()
        else:
            self.cursor.deleteChar()
        self._changed()

    def undo(self):
        if self.doc.isUndoAvailable():
            self.doc.undo(self.cursor)
            self._changed()

    def redo(self):
        if self.doc.isRedoAvailable():
            self.doc.redo(self.cursor)
            self._changed()

    # -- movement ---------------------------------------------------------

    def move(self, kind, extend=False):
        if kind not in _MOVES:
            raise ValueError(kind)
        self._relayout()  # style may have changed from the toolbar
        if self.cursor.hasSelection() and not extend and kind in ("left", "right"):
            lo, hi = self.selection()
            self.cursor.setPosition(lo if kind == "left" else hi)
            return
        mode = QTextCursor.MoveMode.KeepAnchor if extend else QTextCursor.MoveMode.MoveAnchor
        self.cursor.movePosition(_MOVES[kind], mode)

    def place(self, point, extend=False):
        """Caret to the character boundary nearest `point` (stroke coords)."""
        doc = brush.text_document(self.stroke)
        pos = doc.documentLayout().hitTest(brush.to_text_space(self.stroke, point), Qt.HitTestAccuracy.FuzzyHit)
        pos = max(0, min(pos, self.doc.characterCount() - 1))
        mode = QTextCursor.MoveMode.KeepAnchor if extend else QTextCursor.MoveMode.MoveAnchor
        self.cursor.setPosition(pos, mode)

    # -- geometry (stroke coordinates) ------------------------------------

    def _line_at(self, doc, pos):
        block = doc.findBlock(pos)
        layout = block.layout()
        rel = pos - block.position()
        line = layout.lineForTextPosition(rel)
        if not line.isValid():
            line = layout.lineAt(max(0, layout.lineCount() - 1))
        return block, layout, line, rel

    def caret_line(self):
        doc = brush.text_document(self.stroke)
        rect = brush.text_rect(self.stroke)
        _block, layout, line, rel = self._line_at(doc, self.caret)
        origin = layout.position()
        x, _ = line.cursorToX(rel)
        top = QPointF(origin.x() + x, origin.y() + line.y())
        bottom = QPointF(top.x(), top.y() + line.height())
        return brush.from_text_space(self.stroke, top, rect), brush.from_text_space(self.stroke, bottom, rect)

    def selection_rects(self):
        if not self.has_selection():
            return []
        doc = brush.text_document(self.stroke)
        rect = brush.text_rect(self.stroke)
        s = brush.text_scale(self.stroke)
        lo, hi = self.selection()
        out = []
        block = doc.findBlock(lo)
        while block.isValid() and block.position() <= hi:
            layout = block.layout()
            origin = layout.position()
            for i in range(layout.lineCount()):
                line = layout.lineAt(i)
                start = block.position() + line.textStart()
                end = start + line.textLength()
                if end < lo or start > hi:
                    continue
                a, b = max(lo, start), min(hi, end)
                x0, _ = line.cursorToX(a - block.position())
                x1, _ = line.cursorToX(b - block.position())
                if hi > end and i == layout.lineCount() - 1:
                    x1 += line.height() * 0.25  # show the selected line break
                tl = brush.from_text_space(self.stroke, QPointF(origin.x() + min(x0, x1), origin.y() + line.y()), rect)
                out.append(QRectF(tl.x(), tl.y(), max(1.0, abs(x1 - x0) * s), line.height() * s))
            block = block.next()
        return out
