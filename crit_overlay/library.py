"""The Crit Library: instruments and crit notes as data.

An entry is a plain dict, the same for built-in and user entries, so a
user can duplicate any built-in, edit it, or write new ones, and share them
as a file. Entries come in collections:

- Built in: library_builtin.ENTRIES, read only.
- The user's own collection, `My library.json` in the library folder next
  to the settings file (it travels with a roaming profile). Created on the
  first save. Editing a built-in saves a user entry with `replaces` set to
  the built-in's id; it then stands in for the built-in until it is reset.
- Shared collections: any other `*.json` in the library folder (and, later,
  folders an administrator lists in CritOverlay.ini), read only. Drop a
  colleague's or a course's file in to use it.

Collection file:

    {"format": "crit-overlay-library", "version": 1, "name": "My library",
     "entries": [ {entry}, ... ]}

Entry fields (unknown fields are kept, so files written by a newer version
survive a round trip through an older one):

    id           unique, letters, digits, - and _ ("tx-wear-reason")
    kind         "proportion" or "note"
    name         the title shown on the canvas and in the library
    discipline   one of DISCIPLINES
    code         optional short code, "TX-01"
    body         the full explanation (notes) or what it measures (instruments)
    tags         optional list of words, for search
    replaces     optional: the built-in id this entry stands in for

    proportion:  layout   "span" (a measured line, any angle) or "frame"
                          (a box divided on both axes)
                 segments relative lengths along the span (or the frame's
                          height): [1]*8 is eight equal units, [1, 1.618]
                          a golden split
                 across   frame only: relative widths across
                 marks    optional [{"at": units from the start, "label": ...}]
                 unit     optional name of one unit ("head")
    note:        glyph    a NOTE_GLYPHS name

Loading never raises for a bad file or entry: it is skipped and reported in
Library.problems, so one broken shared file can't stop the app starting.

Kept free of Qt and Overlay state so it can be unit-tested directly.
"""

import json
import logging
import os
import re
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

FORMAT = "crit-overlay-library"
FORMAT_VERSION = 1
USER_FILE = "My library.json"
USER_NAME = "My library"

KINDS = ("proportion", "note", "instrument")
# The canvas instruments an "instrument" preset can configure (crit_kinds).
TOOLS = ("measure", "angle", "flow", "gradient", "zone", "push", "align", "tag")
DISCIPLINES = ("anatomy", "modeling", "texturing", "lighting", "composition", "general")
DISCIPLINE_LABELS = {"anatomy": "Anatomy", "modeling": "Modeling", "texturing": "Texturing", "lighting": "Lighting",
                     "composition": "Composition", "general": "General"}
# Two-letter codes, used when a new note is given its first code.
DISCIPLINE_CODES = {"anatomy": "AN", "modeling": "MD", "texturing": "TX", "lighting": "LT", "composition": "CP",
                    "general": "GN"}
LAYOUTS = ("span", "frame")
NOTE_GLYPHS = ("note", "anatomy", "modeling", "texturing", "lighting", "composition", "general")

MAX_SEGMENTS = 64
_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_TEXT_LIMITS = {"name": 80, "code": 12, "body": 4000, "unit": 24, "text": 60}


class EntryError(ValueError):
    pass


def _text(entry, key, required=False):
    value = entry.get(key, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise EntryError(f"{key} must be text")
    value = value.strip()
    if required and not value:
        raise EntryError(f"{key} is required")
    if len(value) > _TEXT_LIMITS.get(key, 200):
        raise EntryError(f"{key} is longer than {_TEXT_LIMITS.get(key, 200)} characters")
    return value


def _lengths(value, key):
    if not isinstance(value, (list, tuple)) or not value:
        raise EntryError(f"{key} must be a list of lengths")
    if len(value) > MAX_SEGMENTS:
        raise EntryError(f"{key} has more than {MAX_SEGMENTS} parts")
    out = []
    for v in value:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not (0 < float(v) < 1e6):
            raise EntryError(f"{key} must hold positive numbers")
        out.append(float(v))
    return out


def normalize(raw):
    """A checked copy of an entry dict, or EntryError. Known fields are
    cleaned (trimmed, typed, defaults filled in); unknown ones are kept."""
    if not isinstance(raw, dict):
        raise EntryError("an entry must be an object")
    e = dict(raw)
    eid = raw.get("id")
    if not isinstance(eid, str) or not _ID.match(eid):
        raise EntryError("id must be 1-64 letters, digits, - or _")
    kind = raw.get("kind")
    if kind not in KINDS:
        raise EntryError(f"kind must be one of {', '.join(KINDS)}")
    e["name"] = _text(raw, "name", required=True)
    e["code"] = _text(raw, "code")
    e["body"] = _text(raw, "body")
    disc = raw.get("discipline", "general")
    e["discipline"] = disc if disc in DISCIPLINES else "general"
    tags = raw.get("tags", [])
    e["tags"] = [t.strip() for t in tags if isinstance(t, str) and t.strip()][:16] if isinstance(tags, list) else []
    rep = raw.get("replaces")
    if rep is not None and not (isinstance(rep, str) and _ID.match(rep)):
        raise EntryError("replaces must be an entry id")
    if kind == "proportion":
        layout = raw.get("layout", "span")
        if layout not in LAYOUTS:
            raise EntryError(f"layout must be one of {', '.join(LAYOUTS)}")
        e["layout"] = layout
        e["segments"] = _lengths(raw.get("segments"), "segments")
        if layout == "frame":
            e["across"] = _lengths(raw.get("across", [1.0]), "across")
        else:
            e.pop("across", None)
        total = sum(e["segments"])
        marks = []
        for m in raw.get("marks", []) or []:
            if not isinstance(m, dict):
                raise EntryError("marks must be objects")
            at = m.get("at")
            if isinstance(at, bool) or not isinstance(at, (int, float)) or not (0 <= at <= total):
                raise EntryError("a mark's at must be within the span")
            label = m.get("label", "")
            if not isinstance(label, str) or len(label) > 40:
                raise EntryError("a mark's label must be short text")
            marks.append({"at": float(at), "label": label.strip()})
        e["marks"] = sorted(marks, key=lambda m: m["at"])
        e["unit"] = _text(raw, "unit")
    elif kind == "instrument":
        tool = raw.get("tool")
        if tool not in TOOLS:
            raise EntryError(f"tool must be one of {', '.join(TOOLS)}")
        variant = raw.get("variant", "")
        if not isinstance(variant, str) or len(variant) > 24:
            raise EntryError("variant must be a short name")
        params = raw.get("params", {}) or {}
        if not isinstance(params, dict) or len(params) > 24 or not _plain(params):
            raise EntryError("params must be an object of plain values")
        e["text"] = _text(raw, "text")
        e["params"] = params
    else:
        glyph = raw.get("glyph", e["discipline"])
        e["glyph"] = glyph if glyph in NOTE_GLYPHS else "note"
    return e


def _plain(value, depth=0):
    """JSON-style values only (no deep nesting), so presets round-trip."""
    if depth > 3:
        return False
    if value is None or isinstance(value, (bool, int, float)):
        return True
    if isinstance(value, str):
        return len(value) <= 400
    if isinstance(value, (list, tuple)):
        return len(value) <= 64 and all(_plain(v, depth + 1) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _plain(v, depth + 1) for k, v in value.items())
    return False


def boundaries(segments):
    """Cumulative positions 0..1 of a span's divisions, both ends included:
    [1, 1, 2] -> [0, 0.25, 0.5, 1]."""
    total = float(sum(segments))
    out, acc = [0.0], 0.0
    for s in segments:
        acc += s
        out.append(acc / total)
    out[-1] = 1.0
    return out


def equal(n):
    """n equal parts (arbitrary subdivision)."""
    return [1.0] * max(1, min(MAX_SEGMENTS, int(n)))


def ratio(text):
    """Parse "1:1.618" or "2 : 1 : 2" into segments, or None."""
    parts = [p.strip() for p in str(text).split(":")]
    try:
        out = [float(p) for p in parts if p]
    except ValueError:
        return None
    if not out or len(out) > MAX_SEGMENTS or any(v <= 0 for v in out):
        return None
    return out


class Collection:
    """One source of entries: built in, the user's file or a shared file."""

    def __init__(self, name, entries, path=None, writable=False, source="shared"):
        self.name, self.entries, self.path, self.writable, self.source = name, entries, path, writable, source


class Library:
    """Every entry the app can use, from built-ins, the user's file and
    shared files, in that order of precedence for display. `folder` is the
    library folder (None: built-ins only, nothing saved)."""

    def __init__(self, builtin, folder=None):
        self.folder = Path(folder) if folder else None
        self.problems = []   # (where, message) for the log and the library panel
        self.builtin = Collection("Built in", self._checked(builtin, "built in"), source="builtin")
        self.user = Collection(USER_NAME, [], self._user_path(), writable=self.folder is not None, source="user")
        self._user_extra = {}   # top-level fields of the user file to keep on save
        self.shared = []
        self.reload()

    def _user_path(self):
        return self.folder / USER_FILE if self.folder else None

    def _checked(self, raws, where):
        out, seen = [], set()
        for raw in raws or []:
            try:
                e = normalize(raw)
            except EntryError as err:
                rid = raw.get("id") if isinstance(raw, dict) else None
                self.problems.append((where, f"{rid or 'entry'}: {err}"))
                continue
            if e["id"] in seen:
                self.problems.append((where, f"{e['id']}: duplicate id, later one skipped"))
                continue
            seen.add(e["id"])
            out.append(e)
        return out

    def _read(self, path):
        try:
            with open(path, encoding="utf-8-sig") as f:
                data = json.load(f)
        except (OSError, ValueError) as err:
            self.problems.append((path.name, f"can't be read: {err}"))
            return None
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            self.problems.append((path.name, "not a Crit Library file"))
            return None
        version = data.get("version", 1)
        if not isinstance(version, int) or version > FORMAT_VERSION:
            # Newer files still load: unknown fields are kept and ignored.
            logger.info("Library file %s is format version %s (this app reads %s)", path, version, FORMAT_VERSION)
        return data

    def reload(self):
        """Read the user and shared files again."""
        self.problems = [p for p in self.problems if p[0] == "built in"]
        self.user.entries, self._user_extra, self.shared = [], {}, []
        if self.folder is None or not self.folder.is_dir():
            return
        user_path = self._user_path()
        if user_path.is_file():
            data = self._read(user_path)
            if data is not None:
                self.user.entries = self._checked(data.get("entries"), user_path.name)
                self._user_extra = {k: v for k, v in data.items() if k not in ("entries",)}
            else:
                # Never overwrite a file we couldn't read: saving goes
                # elsewhere until it is fixed or removed.
                self.user.writable = False
        for path in sorted(self.folder.glob("*.json"), key=lambda p: p.name.lower()):
            if path.name == USER_FILE:
                continue
            data = self._read(path)
            if data is None:
                continue
            name = data.get("name") if isinstance(data.get("name"), str) else path.stem
            self.shared.append(Collection(name.strip() or path.stem, self._checked(data.get("entries"), path.name),
                                          path, source="shared"))
        for where, msg in self.problems:
            logger.warning("Crit Library: %s: %s", where, msg)

    # -- what the app shows --------------------------------------------------------------------

    def collections(self):
        return [self.builtin, self.user] + self.shared

    def entries(self, kind=None, discipline=None):
        """Every usable entry: user entries first, then built-ins they don't
        replace, then shared ones; ids unique (the first wins)."""
        replaced = {e.get("replaces") for e in self.user.entries if e.get("replaces")}
        out, seen = [], set()
        for coll in (self.user, self.builtin, *self.shared):
            for e in coll.entries:
                if coll is self.builtin and e["id"] in replaced:
                    continue
                if e["id"] in seen:
                    continue
                if kind and e["kind"] != kind:
                    continue
                if discipline and e["discipline"] != discipline:
                    continue
                seen.add(e["id"])
                out.append(e)
        return out

    def get(self, entry_id):
        """The entry for an id, following a user replacement of a built-in."""
        for e in self.user.entries:
            if e["id"] == entry_id or e.get("replaces") == entry_id:
                return e
        for coll in (self.builtin, *self.shared):
            for e in coll.entries:
                if e["id"] == entry_id:
                    return e
        return None

    def source_of(self, entry_id):
        for coll in self.collections():
            if any(e["id"] == entry_id for e in coll.entries):
                return coll
        return None

    def builtin_entry(self, entry_id):
        return next((e for e in self.builtin.entries if e["id"] == entry_id), None)

    # -- editing (the user's collection only) -------------------------------------------------

    def new_id(self, base):
        slug = re.sub(r"[^a-z0-9]+", "-", str(base).lower()).strip("-")[:40] or "entry"
        taken = {e["id"] for c in self.collections() for e in c.entries}
        if slug not in taken:
            return slug
        n = 2
        while f"{slug}-{n}" in taken:
            n += 1
        return f"{slug}-{n}"

    def next_code(self, discipline):
        prefix = DISCIPLINE_CODES.get(discipline, "GN")
        used = set()
        for e in self.entries():
            m = re.match(rf"^{prefix}-(\d+)$", e.get("code", ""))
            if m:
                used.add(int(m.group(1)))
        n = 1
        while n in used:
            n += 1
        return f"{prefix}-{n:02d}"

    def save_entry(self, entry):
        """Add or update an entry in the user's collection and write the
        file. A built-in or shared id is saved as the user's own copy
        (replacing the built-in). Returns the saved entry."""
        e = normalize(entry)
        if self.builtin_entry(e["id"]) is not None and not e.get("replaces"):
            e["replaces"] = e["id"]
            e["id"] = self.new_id(e["id"] + "-mine")
        entries = [x for x in self.user.entries if x["id"] != e["id"]]
        if e.get("replaces"):
            entries = [x for x in entries if x.get("replaces") != e["replaces"]]
        pos = next((i for i, x in enumerate(self.user.entries) if x["id"] == e["id"]), len(entries))
        entries.insert(min(pos, len(entries)), e)
        self._write(entries)
        self.user.entries = entries
        return e

    def delete_entry(self, entry_id):
        """Remove a user entry (a replaced built-in comes back)."""
        entries = [x for x in self.user.entries if x["id"] != entry_id]
        if len(entries) != len(self.user.entries):
            self._write(entries)
            self.user.entries = entries

    def duplicate(self, entry_id, name=None):
        src = self.get(entry_id)
        if src is None:
            raise KeyError(entry_id)
        e = {k: v for k, v in src.items() if k != "replaces"}
        e["name"] = (name or f"{src['name']} copy")[:_TEXT_LIMITS["name"]]
        e["id"] = self.new_id(e["name"])
        if e["kind"] == "note":
            e["code"] = self.next_code(e["discipline"])
        return self.save_entry(e)

    def _write(self, entries):
        path = self._user_path()
        if path is None or not self.user.writable:
            raise OSError("The library folder can't be written")
        path.parent.mkdir(parents=True, exist_ok=True)
        data = dict(self._user_extra)
        data.update({"format": FORMAT, "version": FORMAT_VERSION, "name": data.get("name") or USER_NAME,
                     "entries": entries})
        fd, tmp = tempfile.mkstemp(prefix=".library-", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.write("\n")
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def export_collection(entries, path, name):
    """Write entries as a shareable collection file."""
    data = {"format": FORMAT, "version": FORMAT_VERSION, "name": name,
            "entries": [{k: v for k, v in e.items() if k != "replaces"} for e in entries]}
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
