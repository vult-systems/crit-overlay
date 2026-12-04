"""Data model for strokes and a bounded undo/redo history."""

from collections import deque

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QTransform


class Stroke:
    __slots__ = ("color", "size", "opacity", "eraser", "points", "shape", "text", "font", "erasures", "brush", "dtimes", "tilts", "box_width", "rotation", "variant", "extra", "__weakref__")

    def __init__(self, color, size, opacity, eraser=False, shape=None):
        self.color = QColor(color)
        self.size = float(size)
        self.opacity = float(opacity)
        self.eraser = eraser
        self.points = []
        # None for a freehand stroke. Otherwise one of SHAPES, and points
        # holds exactly two entries: the drag's start and (constrained) end.
        self.shape = shape
        # Text annotations (shape "text"): one point, the anchor. size is
        # the font's pixel size; font is a TextStyle.
        self.text = ""
        self.font = None
        # Text only: the wrap width in stroke coordinates, or None to keep
        # each paragraph on one line (the box fits the text).
        self.box_width = None
        # Rectangles, ellipses and text: degrees clockwise. Points and text
        # layout stay unrotated ("local" coordinates); brush.local_transform
        # maps them onto the canvas.
        self.rotation = 0.0
        # Critique annotations (CRITIQUE): the shape variant ("circle" or
        # "square" for a marker, "ellipse" or "rect" for a spotlight or
        # callout) and their own settings (marker text color, spotlight dim
        # and edge, callout destination rect, magnification and lines).
        self.variant = None
        self.extra = {}
        # Annotations only: eraser strokes that erased this annotation, each
        # with the transform from where it was drawn to where the annotation
        # is now. They keep erased parts with the annotation when it is moved
        # or resized (see selection.absorb and brush.render_shape_layer).
        self.erasures = ()
        # Freehand only: a dab.BrushSpec for the raster dab engine, or None
        # for the classic segment engine. points then hold (position,
        # smoothed pen pressure) instead of the classic blended pressure.
        self.brush = None
        # MyPaint engine strokes: the time step before each point, so the
        # stroke replays exactly (libmypaint's dynamics depend on timing).
        self.dtimes = None
        self.tilts = None  # MyPaint strokes: (xtilt, ytilt) per point, -1..1

    def copy(self):
        dup = Stroke(self.color, self.size, self.opacity, self.eraser, self.shape)
        dup.points = [(QPointF(p), pr) for p, pr in self.points]
        dup.text = self.text
        dup.box_width = self.box_width
        dup.rotation = self.rotation
        dup.variant = self.variant
        dup.extra = {k: (QRectF(v) if isinstance(v, QRectF) else v) for k, v in self.extra.items()}
        if self.font is not None:
            dup.font = TextStyle(self.font.family, self.font.weight, self.font.align)
        dup.brush = self.brush
        dup.dtimes = None if self.dtimes is None else list(self.dtimes)
        dup.tilts = None if self.tilts is None else list(self.tilts)
        dup.erasures = tuple((e, QTransform(t)) for e, t in self.erasures)
        return dup


class TextStyle:
    """family, weight (a bundled CSS weight, see text_fonts.WEIGHTS) and
    alignment of a text annotation."""
    __slots__ = ("family", "weight", "align")

    def __init__(self, family, weight=400, align="left"):
        self.family = family
        self.weight = int(weight)
        self.align = align


SHAPES = ("rect", "ellipse", "lasso", "line", "arrow")
# Critique annotations: numbered markers, spotlights (the image dims around
# them) and magnified detail callouts.
CRITIQUE = ("callout", "spotlight", "marker")   # toolbar order and K's cycle; the first is the default


class History:
    """The strokes on the canvas plus an undo/redo stack of changes.

    A change removes some strokes (remembering where they were) and appends
    others. That one shape covers drawing a stroke, deleting, cutting,
    pasting, duplicating, and editing an annotation (old version out, new
    version in at the top). Strokes are never mutated once committed;
    edits replace them with a copy.

    The undo stack is capped at max_size changes. Past the cap the oldest
    change stops being undoable; its strokes stay on the canvas.
    """

    def __init__(self, max_size):
        self.strokes = []
        self.undo_stack = deque(maxlen=max_size)
        self.redo_stack = []

    def _index(self, stroke):
        for i, s in enumerate(self.strokes):
            if s is stroke:
                return i
        raise ValueError("stroke not in history")

    def _apply(self, change):
        for i, _stroke in sorted(change.removed, key=lambda e: e[0], reverse=True):
            del self.strokes[i]
        if change.positions is None:
            self.strokes.extend(change.added)
        else:
            for i, stroke in sorted(zip(change.positions, change.added), key=lambda e: e[0]):
                self.strokes.insert(i, stroke)

    def _revert(self, change):
        for stroke in change.added:
            del self.strokes[self._index(stroke)]
        for i, stroke in sorted(change.removed, key=lambda e: e[0]):
            self.strokes.insert(i, stroke)

    def contains(self, stroke):
        return any(s is stroke for s in self.strokes)

    def commit(self, stroke, state=None):
        self.change([], [stroke], state=state)

    def change(self, removed, added, merge_key=None, state=None):
        """Remove `removed` strokes and append `added` as one undo step.
        With merge_key, a change that continues the previous one (same key,
        replacing what it added) folds into it, so dragging a slider over a
        selection is one undo step.

        state: tool state that belongs to this step, {attribute: (before,
        after)} on the owner (the marker tool's next number). Undo puts
        back the befores and redo the afters; steps without it leave that
        state alone."""
        last = self.undo_stack[-1] if self.undo_stack else None
        if (merge_key is not None and last is not None and last.merge_key == merge_key
                and len(removed) == 1 and len(last.added) == 1 and last.added[0] is removed[0]):
            del self.strokes[self._index(removed[0])]
            self.strokes.extend(added)
            last.added = list(added)
        else:
            entry = _Change([(self._index(s), s) for s in removed], list(added), merge_key, state=state)
            self._apply(entry)
            self.undo_stack.append(entry)
        self.redo_stack.clear()

    def replace(self, old, new, merge_key=None):
        """Swap committed `old` for `new` in the same stacking position, as
        one undo step (merged like change())."""
        i = self._index(old)
        last = self.undo_stack[-1] if self.undo_stack else None
        if (merge_key is not None and last is not None and last.merge_key == merge_key
                and len(last.added) == 1 and last.added[0] is old):
            self.strokes[i] = new
            last.added = [new]
        else:
            entry = _Change([(i, old)], [new], merge_key, positions=[i])
            self._apply(entry)
            self.undo_stack.append(entry)
        self.redo_stack.clear()

    def replace_many(self, olds, news, merge_key=None):
        """Swap each committed stroke in `olds` for its counterpart in `news`,
        every one in its own stacking position, as one undo step (merged
        like change(): a multi-selection edit scrubbed, or moved)."""
        if len(olds) == 1:
            self.replace(olds[0], news[0], merge_key)
            return
        last = self.undo_stack[-1] if self.undo_stack else None
        if (merge_key is not None and last is not None and last.merge_key == merge_key
                and len(last.added) == len(olds) and all(a is o for a, o in zip(last.added, olds))):
            for old, new in zip(olds, news):
                self.strokes[self._index(old)] = new
            last.added = list(news)
            return
        positions = [self._index(s) for s in olds]
        order = sorted(range(len(olds)), key=lambda i: positions[i])
        entry = _Change([(positions[i], olds[i]) for i in order], [news[i] for i in order], merge_key,
                        positions=[positions[i] for i in order])
        self._apply(entry)
        self.undo_stack.append(entry)
        self.redo_stack.clear()

    def undo(self):
        """Undo the last step; returns it (truthy), or None."""
        if not self.undo_stack:
            return None
        entry = self.undo_stack.pop()
        self._revert(entry)
        entry.merge_key = None
        self.redo_stack.append(entry)
        return entry

    def redo(self):
        """Redo the last undone step; returns it (truthy), or None."""
        if not self.redo_stack:
            return None
        entry = self.redo_stack.pop()
        self._apply(entry)
        self.undo_stack.append(entry)
        return entry

    def clear(self):
        self.strokes.clear()
        self.undo_stack.clear()
        self.redo_stack.clear()

    def __iter__(self):
        return iter(self.strokes)

    def __len__(self):
        return len(self.strokes)


class _Change:
    __slots__ = ("removed", "added", "merge_key", "positions", "state")

    def __init__(self, removed, added, merge_key=None, positions=None, state=None):
        self.state = state or {}  # {attribute: (before, after)}, see History.change
        self.removed = removed  # [(index before the change, stroke)]
        self.added = added
        self.merge_key = merge_key
        # Where each added stroke goes (indices after the removal), or None
        # to append on top.
        self.positions = positions
