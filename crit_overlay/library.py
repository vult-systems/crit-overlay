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

    {"format": "crit-overlay-library", "version": 2, "name": "My library",
     "disciplines": [{"id": "vfx", "label": "VFX", "code": "VX"}, ...],
     "entries": [ {entry}, ... ]}

Format 2 adds the disciplines list and live Proportion presets (params
div, names, labels). Format 1 files load unchanged: a "proportion" entry's
segments and landmarks become divisions (crit_kinds.preset_settings).

Entry fields (unknown fields are kept, so files written by a newer version
survive a round trip through an older one):

    id           unique, letters, digits, - and _ ("tx-wear-reason")
    kind         "instrument", "note" or (format 1) "proportion"
    name         the title shown on the canvas and in the library
    discipline   a discipline id: a built-in (DISCIPLINES) or one a file
                 defines in its own "disciplines" list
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
import time
from pathlib import Path

logger = logging.getLogger(__name__)

FORMAT = "crit-overlay-library"
FORMAT_VERSION = 2
USER_FILE = "My library.json"
USER_NAME = "My library"

KINDS = ("proportion", "note", "instrument")
# The canvas instruments an "instrument" preset can configure (crit_kinds).
TOOLS = ("measure", "angle", "flow", "gradient", "zone", "push", "align", "tag",
         "rhythm", "taper", "shape", "plane", "bevel", "light")
# Built-in disciplines, in the order the library shows them. A collection
# file can add its own ("disciplines": [{"id", "label", "code"}]); an entry
# may name any discipline id, and one nobody defines shows under its id.
BUILTIN_DISCIPLINES = (
    ("anatomy", "Anatomy", "AN"),
    ("character", "Character Design", "CH"),
    ("modeling", "Box Modeling", "MD"),
    ("sculpting", "Sculpting", "SC"),
    ("texturing", "Texturing", "TX"),
    ("materials", "Materials", "MT"),
    ("lighting", "Lighting", "LT"),
    ("composition", "Composition", "CP"),
    ("general", "General", "GN"),
)
DISCIPLINES = tuple(d[0] for d in BUILTIN_DISCIPLINES)
DISCIPLINE_LABELS = {d[0]: d[1] for d in BUILTIN_DISCIPLINES}
# Two-letter codes, used when a new note is given its first code.
DISCIPLINE_CODES = {d[0]: d[2] for d in BUILTIN_DISCIPLINES}
MAX_CUSTOM_DISCIPLINES = 32
LAYOUTS = ("span", "frame")
NOTE_GLYPHS = ("note",) + DISCIPLINES

MAX_SEGMENTS = 64
_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_TEXT_LIMITS = {"name": 80, "code": 12, "body": 4000, "unit": 24, "text": 60}


class EntryError(ValueError):
    pass


def valid_id(value):
    return isinstance(value, str) and bool(_ID.match(value))


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:40]


def clean_code(code):
    """A discipline's code prefix: up to 4 letters or digits, upper case."""
    return re.sub(r"[^A-Z0-9]", "", str(code or "").upper())[:4]


def _disciplines(raw, where, problems):
    """A collection file's own disciplines, checked."""
    out = []
    if raw is None:
        return out
    if not isinstance(raw, list):
        problems.append((where, "disciplines must be a list"))
        return out
    for d in raw[:MAX_CUSTOM_DISCIPLINES]:
        if not isinstance(d, dict) or not valid_id(d.get("id")) or not isinstance(d.get("label"), str)                 or not d["label"].strip():
            problems.append((where, "a discipline needs an id and a label"))
            continue
        code = d.get("code") if isinstance(d.get("code"), str) else ""
        out.append({"id": d["id"], "label": d["label"].strip()[:40], "code": clean_code(code)})
    return out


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
    e["discipline"] = disc if valid_id(disc) else "general"   # custom disciplines are ids too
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
    if kind == "instrument" and e.get("params", {}).get("div") is not None:
        div = e["params"]["div"]
        if not isinstance(div, list) or len(div) >= MAX_SEGMENTS or any(
                isinstance(t, bool) or not isinstance(t, (int, float)) or not 0 < t < 1 for t in div):
            raise EntryError("div must be positions between 0 and 1")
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


def _replace(src, dst, attempts=20, wait=0.05):
    """os.replace, retried while Windows refuses it. Replacing a file fails
    with "Access is denied" while another process has it open for a moment
    (an antivirus scan of the file just written, the search indexer, a sync
    client): measured at about 1 save in 130 on a development machine,
    more where real-time scanning is heavier. A second or so of retries
    rides it out; anything longer is a real error and is raised."""
    for i in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(wait * min(4, 1 + i // 4))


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
        self.not_writable = ""  # why saving is off, for the library panel
        self._shared_disciplines = []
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
        self._shared_disciplines = []
        self.user.writable = self.folder is not None
        self.not_writable = "" if self.folder is not None else "no library folder"
        if self.folder is None or not self.folder.is_dir():
            logger.info("Crit Library: %d built-in entries; library folder %s (not created yet)",
                        len(self.builtin.entries), self.folder)
            return
        user_path = self._user_path()
        if user_path.is_file():
            data = self._read(user_path)
            if data is not None:
                self.user.entries = self._checked(data.get("entries"), user_path.name)
                self._user_extra = {k: v for k, v in data.items() if k not in ("entries",)}
                self._user_extra["disciplines"] = _disciplines(data.get("disciplines"), user_path.name,
                                                               self.problems)
            else:
                # Never overwrite a file we couldn't read: saving stays off
                # until it is fixed or removed.
                self.user.writable = False
                self.not_writable = f"{user_path.name} can't be read (see the log)"
        for path in sorted(self.folder.glob("*.json"), key=lambda p: p.name.lower()):
            if path.name == USER_FILE:
                continue
            data = self._read(path)
            if data is None:
                continue
            self._shared_disciplines += _disciplines(data.get("disciplines"), path.name, self.problems)
            name = data.get("name") if isinstance(data.get("name"), str) else path.stem
            self.shared.append(Collection(name.strip() or path.stem, self._checked(data.get("entries"), path.name),
                                          path, source="shared"))
        for where, msg in self.problems:
            logger.warning("Crit Library: %s: %s", where, msg)
        logger.info("Crit Library: %d built-in, %d own (%s), %d shared collection(s) in %s",
                    len(self.builtin.entries), len(self.user.entries),
                    "writable" if self.user.writable else "read only", len(self.shared), self.folder)

    # -- disciplines ----------------------------------------------------------------------------

    def disciplines(self):
        """Every discipline as {id, label, code, source}: the built-ins,
        the user's own, then shared ones, then any an entry names that
        nobody defines. Ids unique (the first wins)."""
        out, seen = [], set()
        for did, label, code in BUILTIN_DISCIPLINES:
            out.append({"id": did, "label": label, "code": code, "source": "builtin"})
            seen.add(did)
        for source, items in (("user", self._user_extra.get("disciplines") or []),
                              ("shared", self._shared_disciplines)):
            for d in items:
                if d["id"] not in seen:
                    seen.add(d["id"])
                    out.append(dict(d, source=source))
        for e in self.entries():
            if e["discipline"] not in seen:
                seen.add(e["discipline"])
                out.append({"id": e["discipline"], "label": e["discipline"].replace("-", " ").title(),
                            "code": e["discipline"][:2].upper(), "source": "entry"})
        return out

    def discipline(self, did):
        return next((d for d in self.disciplines() if d["id"] == did), None)

    def discipline_label(self, did):
        d = self.discipline(did)
        return d["label"] if d else str(did).replace("-", " ").title()

    def add_discipline(self, label, code=""):
        """A discipline of the user's own, saved in My library. Returns it."""
        label = str(label).strip()[:40]
        if not label:
            raise EntryError("a discipline needs a name")
        if any(d["label"].lower() == label.lower() for d in self.disciplines()):
            raise EntryError(f"{label} is already a discipline")
        did = slug(label) or "discipline"
        existing = {d["id"] for d in self.disciplines()}
        n = 2
        base = did
        while did in existing:
            did = f"{base}-{n}"
            n += 1
        mine = list(self._user_extra.get("disciplines") or [])
        if len(mine) >= MAX_CUSTOM_DISCIPLINES:
            raise EntryError(f"at most {MAX_CUSTOM_DISCIPLINES} disciplines of your own")
        codes = {d["code"] for d in self.disciplines()}
        code = clean_code(code) or re.sub(r"[^A-Z]", "", label.upper())[:2] or "XX"
        first, n = code, 2
        while code in codes:
            code = f"{first[:2]}{n}"
            n += 1
        d = {"id": did, "label": label, "code": code}
        extra = dict(self._user_extra, disciplines=mine + [d])
        self._write(self.user.entries, extra)
        self._user_extra = extra
        return dict(d, source="user")

    def remove_discipline(self, did):
        """Remove one of the user's own disciplines. Entries that use it
        keep its id (and show under it)."""
        mine = list(self._user_extra.get("disciplines") or [])
        kept = [d for d in mine if d["id"] != did]
        if len(kept) == len(mine):
            return False
        extra = dict(self._user_extra, disciplines=kept)
        self._write(self.user.entries, extra)
        self._user_extra = extra
        return True

    def code_for(self, discipline):
        d = self.discipline(discipline)
        return d["code"] if d and d.get("code") else DISCIPLINE_CODES.get(discipline, "GN")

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
        base = slug(base) or "entry"
        taken = {e["id"] for c in self.collections() for e in c.entries}
        if base not in taken:
            return base
        n = 2
        while f"{base}-{n}" in taken:
            n += 1
        return f"{base}-{n}"

    def next_code(self, discipline):
        prefix = self.code_for(discipline)
        used = set()
        for e in self.entries():
            m = re.match(rf"^{re.escape(prefix)}-(\d+)$", e.get("code", ""))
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

    def _write(self, entries, extra=None):
        path = self._user_path()
        if path is None or not self.user.writable:
            raise OSError(f"saving is off: {self.not_writable or 'the library folder cannot be written'}")
        data = dict(self._user_extra if extra is None else extra)
        if not data.get("disciplines"):
            data.pop("disciplines", None)
        data.update({"format": FORMAT, "version": FORMAT_VERSION, "name": data.get("name") or USER_NAME,
                     "entries": entries})
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".library-", suffix=".tmp", dir=str(path.parent))
        except OSError as err:
            logger.warning("Crit Library: can't write in %s: %r", path.parent, err)
            raise
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.write("\n")
            _replace(tmp, path)
        except BaseException as err:
            logger.warning("Crit Library: saving %s failed: %r", path, err)
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        logger.info("Crit Library: saved %d entries to %s", len(entries), path)


def export_collection(entries, path, name):
    """Write entries as a shareable collection file."""
    data = {"format": FORMAT, "version": FORMAT_VERSION, "name": name,
            "entries": [{k: v for k, v in e.items() if k != "replaces"} for e in entries]}
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
