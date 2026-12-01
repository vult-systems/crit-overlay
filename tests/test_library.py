"""The Crit Library: entry format, loading, merging and the user's edits
(crit_overlay.library). Pure Python, no Qt."""

import json
import tempfile
import unittest
from pathlib import Path

from crit_overlay import library as lib
from crit_overlay import library_builtin


def _write(folder, name, entries, fmt=lib.FORMAT, title=None):
    path = Path(folder) / name
    path.write_text(json.dumps({"format": fmt, "version": 1, "name": title or name, "entries": entries}),
                    encoding="utf-8")
    return path


NOTE = {"id": "my-note", "kind": "note", "name": "Push the silhouette", "discipline": "modeling",
        "code": "MD-90", "body": "Bigger shapes first."}


class FormatTests(unittest.TestCase):
    def test_every_builtin_is_valid_and_unique(self):
        ids = [e["id"] for e in library_builtin.ENTRIES]
        self.assertEqual(len(ids), len(set(ids)))
        for e in library_builtin.ENTRIES:
            lib.normalize(e)   # raises on a bad built-in

    def test_builtins_cover_every_discipline(self):
        notes = {e["discipline"] for e in library_builtin.NOTES}
        self.assertTrue({"anatomy", "modeling", "texturing", "lighting", "composition"} <= notes)
        codes = [e["code"] for e in library_builtin.NOTES]
        self.assertEqual(len(codes), len(set(codes)))

    def test_canon_marks_fall_inside_their_span(self):
        for e in library_builtin.PROPORTIONS:
            n = lib.normalize(e)
            total = sum(n["segments"])
            self.assertTrue(all(0 <= m["at"] <= total for m in n["marks"]), e["id"])
        half = lib.normalize(next(e for e in library_builtin.PROPORTIONS if e["id"] == "figure-7-5"))
        self.assertAlmostEqual(sum(half["segments"]), 7.5)

    def test_bad_entries_are_rejected_with_a_reason(self):
        bad = [
            {**NOTE, "id": "has space"},
            {**NOTE, "kind": "sticker"},
            {**NOTE, "name": "  "},
            {"id": "p", "kind": "proportion", "name": "P", "segments": []},
            {"id": "p", "kind": "proportion", "name": "P", "segments": [1, -2]},
            {"id": "p", "kind": "proportion", "name": "P", "segments": [1, True]},
            {"id": "p", "kind": "proportion", "name": "P", "segments": [1, 1], "marks": [{"at": 3}]},
            {"id": "p", "kind": "proportion", "name": "P", "segments": [1], "layout": "spiral"},
        ]
        for raw in bad:
            with self.assertRaises(lib.EntryError, msg=raw):
                lib.normalize(raw)

    def test_defaults_and_unknown_fields(self):
        e = lib.normalize({"id": "x", "kind": "note", "name": " Title ", "discipline": "cooking", "future": [1]})
        self.assertEqual(e["name"], "Title")
        self.assertEqual(e["discipline"], "general")
        self.assertEqual(e["glyph"], "general")
        self.assertEqual(e["future"], [1])   # kept for newer versions
        frame = lib.normalize({"id": "f", "kind": "proportion", "name": "F", "layout": "frame", "segments": [1, 2]})
        self.assertEqual(frame["across"], [1.0])

    def test_subdivision_helpers(self):
        self.assertEqual(lib.boundaries([1, 1, 2]), [0.0, 0.25, 0.5, 1.0])
        self.assertEqual(lib.equal(3), [1.0, 1.0, 1.0])
        self.assertEqual(lib.equal(0), [1.0])
        self.assertEqual(lib.ratio("1 : 1.618"), [1.0, 1.618])
        self.assertEqual(lib.ratio("2:1:2"), [2.0, 1.0, 2.0])
        self.assertIsNone(lib.ratio("1:0"))
        self.assertIsNone(lib.ratio("a:b"))


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name) / "Library"
        self.addCleanup(self._tmp.cleanup)

    def make(self):
        return lib.Library(library_builtin.ENTRIES, self.folder)

    def test_builtins_only_without_a_folder(self):
        L = lib.Library(library_builtin.ENTRIES, None)
        self.assertEqual(len(L.entries()), len(library_builtin.ENTRIES))
        with self.assertRaises(OSError):
            L.save_entry(NOTE)

    def test_saving_creates_the_user_file_and_reloads(self):
        L = self.make()
        L.save_entry(NOTE)
        path = self.folder / lib.USER_FILE
        self.assertTrue(path.is_file())
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["format"], lib.FORMAT)
        again = self.make()
        self.assertEqual(again.get("my-note")["name"], "Push the silhouette")
        self.assertEqual(again.entries()[0]["id"], "my-note")   # user entries first

    def test_editing_a_builtin_replaces_it_until_deleted(self):
        L = self.make()
        original = L.get("tx-edge-wear")
        edited = dict(original, body="Corners first, in my words.")
        saved = L.save_entry(edited)
        self.assertEqual(saved["replaces"], "tx-edge-wear")
        self.assertNotEqual(saved["id"], "tx-edge-wear")
        self.assertEqual(L.get("tx-edge-wear")["body"], "Corners first, in my words.")
        ids = [e["id"] for e in L.entries(kind="note")]
        self.assertNotIn("tx-edge-wear", ids)
        self.assertEqual(ids.count(saved["id"]), 1)
        # Editing it again updates the same user entry.
        L.save_entry(dict(saved, body="Third take."))
        self.assertEqual(len([e for e in L.user.entries if e.get("replaces") == "tx-edge-wear"]), 1)
        L.delete_entry(saved["id"])
        self.assertEqual(L.get("tx-edge-wear")["body"], original["body"])

    def test_duplicate_gets_a_new_id_and_code(self):
        L = self.make()
        dup = L.duplicate("tx-history")
        self.assertNotEqual(dup["id"], "tx-history")
        self.assertTrue(dup["code"].startswith("TX-"))
        self.assertNotEqual(dup["code"], L.builtin_entry("tx-history")["code"])
        self.assertNotIn("replaces", dup)
        prop = L.duplicate("figure-8", "My canon")
        self.assertEqual(prop["segments"], L.get("figure-8")["segments"])

    def test_shared_files_load_and_bad_ones_are_reported(self):
        self.folder.mkdir(parents=True)
        _write(self.folder, "Course kit.json", [dict(NOTE, id="kit-note"), {"id": "broken", "kind": "note"}],
               title="Texturing 2")
        (self.folder / "garbage.json").write_text("{not json", encoding="utf-8")
        _write(self.folder, "other.json", [NOTE], fmt="something-else")
        L = self.make()
        self.assertEqual([c.name for c in L.shared], ["Texturing 2"])
        self.assertIsNotNone(L.get("kit-note"))
        where = {w for w, _m in L.problems}
        self.assertEqual(where, {"Course kit.json", "garbage.json", "other.json"})
        with self.assertRaises(KeyError):
            L.duplicate("nope")

    def test_unreadable_user_file_is_never_overwritten(self):
        self.folder.mkdir(parents=True)
        path = self.folder / lib.USER_FILE
        path.write_text("{oops", encoding="utf-8")
        L = self.make()
        with self.assertRaises(OSError):
            L.save_entry(NOTE)
        self.assertEqual(path.read_text(encoding="utf-8"), "{oops")

    def test_user_file_keeps_unknown_top_level_fields(self):
        self.folder.mkdir(parents=True)
        path = self.folder / lib.USER_FILE
        path.write_text(json.dumps({"format": lib.FORMAT, "version": 1, "name": "Prof kit", "owner": "x",
                                    "entries": []}), encoding="utf-8")
        L = self.make()
        L.save_entry(NOTE)
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((data["name"], data["owner"]), ("Prof kit", "x"))

    def test_new_ids_and_codes_avoid_collisions(self):
        L = self.make()
        self.assertEqual(L.new_id("Halves"), "halves-2")
        self.assertEqual(L.new_id("Brand new!"), "brand-new")
        self.assertEqual(L.next_code("texturing"), "TX-08")
        self.assertEqual(L.next_code("general"), "GN-01")

    def test_export_round_trip(self):
        L = self.make()
        out = Path(self._tmp.name) / "share.json"
        lib.export_collection(L.entries(kind="note")[:3], out, "Shared")
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "share.json").write_text(out.read_text(encoding="utf-8"), encoding="utf-8")
        again = self.make()
        self.assertEqual(again.shared[0].name, "Shared")
        self.assertEqual(len(again.shared[0].entries), 3)


if __name__ == "__main__":
    unittest.main()
