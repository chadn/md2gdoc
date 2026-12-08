"""Release B of PD-005, part 1, offline: the reading side, ported from the design's simulation into md2gdoc.py.

The simulation under tests/roundtrip/design/ is the reference for R3 to R5 (PD-005, "Which is the product"). Its
reader stands markdown-it-py in for the one reader, and its judge reads with mistune, so it runs only where those
two libraries are; md2gdoc.py has neither, and this file's default run neither. What the default run holds:

- `Reference`: every carry the simulation makes, the 2,468 recorded Doc edits of its part 1, its two made-up edits
  and the 132 carries of its part 6 on the write-side pilot's exports, made again by md2gdoc's own carry and held
  against tests/test_release_b_reference.json, the simulation's outcome of each: its class, its cause, a hash of
  the file it carried or marked and the way it wrote it, and a hash of the three texts it was given. That table is
  written by this file run as a script, with the libraries (see `write_reference`), from the simulation alone.
- `Plants`: each of the simulation's 49 planted faults (tests/roundtrip/design/plants.py), put into md2gdoc's own
  carry by the same text replacements, changes the outcome of an edit the table holds, so `Reference` fails on it.
- `Commands`, `FixedPoint`, `PilotChains`, `Answers`, `PullForce`, `ConflictLayout`: a state file of rules 2, which
  only a test makes in this part, through `sync`, `pull`, `push` and `status`; a conflict answered each of three
  ways, and where its blank lines stand; `pull --force`.
- `TakeOver`: no command makes a state of rules 2 while md2gdoc.TAKE_OVER is off, and `take_over` itself.
- Four KNOWN GAPS, pinned so that a change of any shows: `KnownGapTakeOver`, which part 2 must turn around, the
  record's tool layer synced worse on rules 2 than by 0.1.0 when a Doc md2gdoc made is taken over without R9's whole
  replace; `KnownGapLineEnds`, a lone CR or mixed line ends not kept byte for byte; `KnownGapMixedIndents`, a list
  indented by a tab and by spaces with a level changed is a stop; and in `ConflictLayout`, a third text written in
  place of a conflict last in the file, whose file's side is empty, joins the paragraph above.
- `MovedToTheTop`, `HeadOfList`, `TwoListsAndLevels` and `Fuzz`: a unit added or moved to the top of a list keeps
  the file's form, with no empty line inside the list; units added after a list keep it apart from the next block;
  two lists of different types and nested lists; and seeded fuzzes of short lists, of two lists and nested ones, and
  of units of mixed kinds added between two blocks.
- `OneCarry`: every function of the simulation's carry.py is in md2gdoc.py word for word, bar the renames.

`WithTheLibraries` runs only where markdown-it-py and mistune are installed, as by

    uv run --no-project --with markdown-it-py==4.3.0 --with mistune==3.4.0 python -m unittest tests/test_release_b.py

and holds what the default run takes on trust: the table is the simulation's own output today, md2gdoc's parse is
markdown-it-py's token for token on every text of the record, the pilot and every carried file, and the judge finds
no carried file of md2gdoc's wrong. With MD2GDOC_ROUNDTRIP_ALL every plant runs over every edit, and every case of
the record through the commands; without it, a sample.

No call to Google is made by anything here.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import random
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
DESIGN = ROOT / "tests" / "roundtrip" / "design"
PILOT = ROOT / "tests" / "roundtrip" / "pilot"
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip"), str(DESIGN))
                if p not in sys.path]

import md2gdoc  # noqa: E402
import plants  # noqa: E402  (the simulation's planted faults: plain data, no library)
import store  # noqa: E402
import test_roundtrip as T  # noqa: E402

md2gdoc.READ_GAP = 0
REFERENCE = ROOT / "tests" / "test_release_b_reference.json"
EVERYTHING = bool(os.environ.get("MD2GDOC_ROUNDTRIP_ALL"))
CLASSES = ("clean", "unchanged", "conflict", "by design", "WRONG")


def text(x):
    return x["text"] if isinstance(x, dict) and "text" in x else x


def digest(value: str | None) -> str | None:
    return None if value is None else hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest()[:16]


# The simulation's rows, made the way tests/roundtrip/design/sim.py makes them, with the standard library alone:
# `edits` and `made_rows` are its functions of those names, `pilot_rows` and `chain` too, and `pilot_carries` the
# part of its `part_pilot` that makes rows. A row is (first key, second key, file, the Doc's last export, its new one).

def edits(record):
    """Every applied Doc edit of the raw layer with a changed export, as sim.py's `edits`."""
    for cid, c in record.items():
        o = c.get("raw", {}).get("observed", {})
        if "export" not in o.get("import", {}):
            continue
        for eid, e in o.get("edits", {}).items():
            if "after" in e and "error" not in e and "not_applicable" not in e:
                last, new = text(o["import"]["export"]), text(e["after"]["export"])
                if last != new:
                    yield cid, eid, text(c["input"]), last, new


def made_rows(record):
    """sim.py's two made-up edits: a word that needs an escape, a unit moved."""
    para = record["PA-001"]
    last = text(para["raw"]["observed"]["import"]["export"])
    rows = [("made", "a word that needs an escape", text(para["input"]), last,
             last.replace("before", "\\*before\\*", 1))]
    case = record["TL-001"]
    hand = next(h for h in case["hand"]["edits"] if "before" in h and "after" in h)
    lines = text(hand["before"]["export"]).split("\n")
    items = [k for k, x in enumerate(lines) if x.lstrip().startswith("- [")]
    moved = list(lines)
    moved.insert(items[-1], moved.pop(items[0]))
    mine = [re.sub(r"\[[ xX]\]", "[-]", x, count=1) if "Alpha" in x else x for x in text(case["input"]).split("\n")]
    return rows + [("made", "a unit moved", "\n".join(mine), "\n".join(lines), "\n".join(moved))]


def pilot_rows():
    out = {}
    for p in sorted(PILOT.glob("row-[0-9][0-9].json")):
        rec = store.unpack(json.loads(p.read_text()), share=True)
        out[rec["row"]] = {
            name: (text(m["input"]), [(None, text(m["runs"][0]["before"]["export"]))] +
                   [(x["step"], text(x["after"]["export"])) for x in m["runs"][0]["steps"] if "after" in x])
            for name, m in rec["measurements"].items()}
    return out


def chain(name, file_text, exports, rows, one):
    for k in range(1, len(exports)):
        if exports[k][1] == exports[k - 1][1] or file_text is None:
            continue
        rows.append((name, exports[k][0], file_text, exports[k - 1][1], exports[k][1]))
        got = one(*rows[-1][2:])
        file_text = got[2] if got[0] in ("clean", "unchanged") else None


def pilot_carries(one):
    """The rows of sim.py's part 6: the chains of row 7, the chains of every other row, then the 14 cases of the
    literal form of a tick on its way back. A chain goes on from the file the carry before gave, so `one` is a
    carry's outcome; the hash of the three texts of each row is in the table, so a carry that gave another file
    shows there too."""
    pilot, rows = pilot_rows(), []
    for name, (file_text, exports) in pilot[7].items():
        chain(name, file_text, exports, rows, one)
    for row in sorted(pilot):
        if row != 7:
            for name, (file_text, exports) in pilot[row].items():
                chain(name, file_text, exports, rows, one)

    def after(name, row, step=None):
        return next(e for s, e in pilot[row][name][1] if s == step)

    def made(t, old, new):
        assert old in t, old
        return t.replace(old, new, 1)

    tl = pilot[1]["TL-001 literal tick"][0]
    word = pilot[1]["one-word literal tick"][0]
    ticked, resolved = made(tl, "- [ ] Alpha", "- [x] Alpha"), made(tl, "- [ ] Gamma", "- [-] Gamma")
    e0, e1 = after("TL-001 literal tick", 1), after("TL-001 literal tick", 1, "tick")
    real = after("TL-001 whole replace", 6, "tick")
    l1 = after("TL-001 literal form", 6, "resolve")
    w0, w1 = after("one-word literal tick", 1), after("one-word literal tick", 1, "tick")
    both = made(e1, "- [ ] \\[x\\] Alpha", "- [x] \\[x\\] Alpha")
    own = made(tl, "- [ ] Alpha", "- [ ] [x] Alpha")
    cases = (  # sim.py's fourteen, in its order: the name, the file, the Doc's last export, its new one
        ("the file's tick is in the Doc as the literal form; that text is deleted in the Doc (row 1, untick)",
         ticked, e1, e0),
        ("the same on a list of one-word items (row 1)", made(word, "- [ ] Alpha", "- [x] Alpha"), w1, w0),
        ("the literal form in the Doc; the Doc then holds a real tick and no text (row 6, tick by a whole replace)",
         ticked, e1, real),
        ("the literal form in the Doc; a word of that item changed in the Doc (made up from row 1's export)",
         ticked, e1, made(e1, "Alpha task one", "Alpha CHANGED one")),
        ("the literal form in the Doc; a word of the item after it changed (made up from row 1's export)",
         ticked, e1, made(e1, "Beta task two", "Beta CHANGED two")),
        ("the literal form in the Doc; a person ticks the real box and the text stays (made up from row 1's "
         "export; hole W1)", ticked, e1, both),
        ("a real tick and the tool's text both in the Doc; a person unticks the box (made up; hole W1)",
         ticked, both, e1),
        ("`[-] ` as text in the Doc for the file's `[-]`; that text is deleted in the Doc (row 6's two exports, "
         "turned)", resolved, l1, e0),
        ("`[-] ` as text in the Doc for the file's `[-]`; a word of the item before it changed (made up from row "
         "6's export)", resolved, l1, made(l1, "Beta task two", "Beta CHANGED two")),
        ("a person's own words: the Doc gains `[x] ` in an open box's item and the file's box is open, so it is "
         "text (row 1, tick)", tl, e0, e1),
        ("a person's own words: the Doc gains `[-] ` the same way (row 6, resolve)", tl, e0, l1),
        ("a person's own words: the file itself holds `[x] ` as text in an open box; the Doc deletes it (the "
         "attack's case B2, row 1's exports)", own, e1, e0),
        ("a person's own words: the same file; a word of that item changed in the Doc (made up)", own, e1,
         made(e1, "Alpha task one", "Alpha CHANGED one")),
        ("a person's own words: the same file; a person ticks the real box and deletes that text in the Doc (made "
         "up; hole W1)", own, e1, made(e0, "- [ ] Alpha", "- [x] Alpha")),
    )
    return rows + [("tick", name[:60], f, last, new) for name, f, last, new in cases]


def outcome(module, file_text: str, last: str, new: str) -> tuple:
    """A carry's outcome as sim.py's `one` gives it, the judge aside: class, cause, the file carried or marked
    (None where the whole change stopped), the way of writing."""
    try:
        carried, way, _ = module.carry_checked(file_text, last, new)
    except module.Conflict as x:
        return ("by design" if x.design else "conflict"), x.cause, x.marked, None
    return ("unchanged" if carried == file_text else "clean"), None, carried, way


def rows_of(module) -> list:
    """Every row the simulation carries, in its order, made with `module`'s carry where a chain needs one."""
    record = T.RECORDS
    rows = [(cid, eid, f, s, n) for cid, eid, f, s, n in edits(record)]
    rows += made_rows(record)
    return rows + pilot_carries(lambda f, s, n: outcome(module, f, s, n))


def entry(row, got) -> list:
    """A row of the table: its two keys, the hash of its three texts, then the outcome with the file as a hash."""
    return [row[0], row[1], digest(row[2] + "\0" + row[3] + "\0" + row[4]), got[0], got[1], digest(got[2]), got[3]]


_ROWS: list = []


def product_rows() -> list:
    if not _ROWS:
        _ROWS.extend(rows_of(md2gdoc))
    return _ROWS


def stored() -> dict:
    return json.loads(REFERENCE.read_text(encoding="utf-8"))


# ---- The plants, put into md2gdoc's carry

CARRY_START = 'LEAD = re.compile(r"^([ \\t>]*)((?:[-*+]|\\d+[.)])[ \\t]+)?'
CARRY_END = "\n\n# The footer (PT-031"
RENAMES = (("def _write(", "def _write_units("), ("_write(F, flines", "_write_units(F, flines"),
           ("UNCHECKED", "UNCHECKED_STEP"))


def ported(old: str) -> str:
    """A plant's text in md2gdoc's names: the four the port renames (md2gdoc.py says which)."""
    for a, b in RENAMES:
        old = old.replace(a, b)
    return old


def planted(name: str):
    """md2gdoc with plant `name` put into its carry: each of the plant's replacements made in the carry's part of the
    file alone, where it must stand as often as in the simulation's carry.py."""
    source = (ROOT / "md2gdoc.py").read_text(encoding="utf-8")
    start, end = source.index(CARRY_START), source.index(CARRY_END)
    carry = source[start:end]
    for old, new in plants.PLANTS[name]:
        assert carry.count(ported(old)) == plants.SOURCE.count(old) >= 1, (name, old)
        carry = carry.replace(ported(old), ported(new))
    module = types.ModuleType("md2gdoc_planted")
    module.__dict__["__file__"] = str(ROOT / "md2gdoc.py")
    exec(compile(source[:start] + carry + source[end:], "md2gdoc.py planted: " + name, "exec"), module.__dict__)
    return module


def plant_outcome(module, row) -> tuple:
    try:
        return outcome(module, *row[2:])
    except Exception as e:  # noqa: BLE001 - a plant may break the carry outright: a stop, as plants.py counts it
        return ("conflict", type(e).__name__, None, None)


class Reference(unittest.TestCase):
    """PD-005's measured properties are the simulation's; md2gdoc's carry gives them edit for edit."""

    def test_the_rows_are_the_simulation_s_rows(self):
        table = stored()["rows"]
        rows = product_rows()
        self.assertEqual(len(rows), len(table))
        self.assertEqual(len(rows), 2468 + 2 + 132)
        for row, want in zip(rows, table):
            self.assertEqual([row[0], row[1], digest(row[2] + "\0" + row[3] + "\0" + row[4])], want[:3])

    def test_every_carry_is_the_simulation_s(self):
        """Class, cause, the bytes of the file carried or marked, and the way of writing, for each row."""
        differ = []
        for row, want in zip(product_rows(), stored()["rows"]):
            got = entry(row, outcome(md2gdoc, *row[2:]))
            if got != want:
                differ.append((row[0], row[1], want[3:], got[3:]))
        self.assertEqual(differ, [])

    def test_the_counts_are_pd005_s(self):
        """PD-005's table of measured properties, all edits: 2,230 carried, 54 unchanged, 39 conflicts, 145 stopped
        by rule, 0 wrong (the judge's verdict is the table's, held by `WithTheLibraries`)."""
        table = stored()["rows"][:2468]
        counts = {c: sum(1 for r in table if r[3] == c) for c in CLASSES}
        self.assertEqual(counts, {"clean": 2230, "unchanged": 54, "conflict": 39, "by design": 145, "WRONG": 0})
        chains = [r for r in stored()["rows"][2470:] if r[0] != "tick"]
        self.assertEqual(sum(1 for r in chains if r[3] == "clean"), 113)


class Plants(unittest.TestCase):
    """Each planted fault of the simulation, put into md2gdoc's carry, changes an outcome `Reference` holds, so the
    default run fails on it. Without MD2GDOC_ROUNDTRIP_ALL each plant runs on the rows the table names for it (where
    the simulation's own plant changed the outcome) and a sample of others; with it, on every row, and the edits it
    changes are then as many as the simulation's plant changes."""

    def test_every_plant_is_caught(self):
        table = stored()
        rows, ref = product_rows(), table["rows"]
        sample = random.Random(66).sample(range(len(rows)), 20)
        missed = []
        for name in plants.PLANTS:
            with self.subTest(plant=name):
                module = planted(name)
                bites = table["plants"][name.split()[0]]
                at = range(len(rows)) if EVERYTHING else sorted(set(bites["first"]) | set(sample))
                changed = [k for k in at if entry(rows[k], plant_outcome(module, rows[k])) != ref[k]]
                if not changed:
                    missed.append(name)
                if EVERYTHING:
                    self.assertEqual(len(changed), bites["changed"], "as many as the simulation's plant changes")
        self.assertEqual(missed, [])
        self.assertEqual(len(plants.PLANTS), 49)


# ---- The commands on a state of rules 2

class ExportDrive:
    """A Doc that is its export: `text` is what `files.export` gives until a write, which makes it what was sent.
    `documents.get` holds no paragraph, so the write path plans no edit and writes by `files.update` (release A's
    whole replace); the fake's export is then the markdown sent, not what Google's import would make of it. That is
    enough for what is held here, what the tool stores and reads back, and says nothing of Google."""

    def __init__(self, export: str):
        self.text, self.revision, self.calls = export, 1, []

    def export(self, doc_id):
        self.calls.append("export")
        return self.text

    def get_doc(self, doc_id, comments=False):
        self.calls.append("get_doc")
        body = {"content": []}
        if comments:
            return {"tabs": [{"documentTab": {"body": body, "commentAnchors": {}}}], "comments": []}
        return {"body": body, "revisionId": f"rev-{self.revision}"}

    def version(self, doc_id):
        return self.revision

    def update(self, doc_id, markdown):
        self.calls.append("update")
        self.text, self.revision = markdown, self.revision + 1
        return self.revision

    def batch_update(self, doc_id, requests, revision_id=None):
        self.calls.append("batch_update")
        self.revision += 1
        return {"writeControl": {"requiredRevisionId": f"rev-{self.revision}"}}


WRITES = ("update", "batch_update", "create")


def state_b(file_text: str, export: str, **more) -> dict:
    """A state file of rules 2 for a file and its Doc's export, as a take-over leaves it: the footer on where the
    file holds one (FT-562's does), else off, as release A's paths leave a file before the take-over."""
    file_text = file_text.replace("\r\n", "\n").replace("\r", "\n")
    body, footer = md2gdoc.split_footer(file_text, "doc-1")
    return {"doc_id": "doc-1", "link": "https://docs.google.com/document/d/doc-1/edit", "version": 1,
            "snapshot": md2gdoc.split_footer(export, "doc-1")[0], "local": body, "rules": md2gdoc.RULES_B,
            "footer": footer is not None, **more}


class _Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.md = Path(self.tmp.name) / "case.md"

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, file_text: str, state: dict) -> None:
        self.md.write_bytes(file_text.encode("utf-8", "surrogatepass"))
        md2gdoc.state_path(self.md).write_text(json.dumps(state), encoding="utf-8")

    def run_cmd(self, drive, *argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = md2gdoc.main([*argv[:1], str(self.md), *argv[1:]], drive=lambda account, scope: drive)
        return code, out.getvalue(), err.getvalue()

    def files(self) -> tuple[bytes, bytes]:
        return self.md.read_bytes(), md2gdoc.state_path(self.md).read_bytes()

    def again_quiet(self, drive) -> None:
        """A second sync after a command that ended exit 0: in sync, and nothing written, file, state or Doc."""
        before, calls = self.files(), len(drive.calls)
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("in sync", out)
        self.assertEqual(self.files(), before)
        self.assertEqual([c for c in drive.calls[calls:] if c in WRITES], [])


def doc_rows(record):
    for cid, eid, f, s, n in edits(record):
        yield cid, eid, f, s, n


def file_rows(record):
    """Every file edit of the tool layer, as (case, edit, the file as edited, the raw layer's export of the case,
    the Doc's export when the edit comes with a Doc edit, else that same export)."""
    for cid, c in record.items():
        o = c.get("raw", {}).get("observed", {})
        if "export" not in o.get("import", {}):
            continue
        last = text(o["import"]["export"])
        for eid, e in sorted(((c.get("tool", {}).get("observed") or {}).get("file_edits") or {}).items()):
            if "file_before_sync" not in e:
                continue
            new = last
            with_doc = (e.get("edit") or {}).get("with_doc")
            if with_doc:
                d = o.get("edits", {}).get(with_doc["id"])
                if not d or "after" not in d or "error" in d:
                    continue
                new = text(d["after"]["export"])
            yield cid, eid, text(e["file_before_sync"]), last, new


def chosen(rows: list, n: int) -> list:
    return rows if EVERYTHING else random.Random(66).sample(rows, min(n, len(rows)))


class FixedPoint(_Folder):
    """PD-005, R2: after any command that ends exit 0 on a state of rules 2, a second sync writes nothing. Over the
    record's cases: each Doc edit of the raw layer as `sync` and as `pull`, each file edit of the tool layer as
    `sync` and as `push`, the Doc first as the raw layer's import gave the case's file. One exception, the footer's
    and release A's: `push` never writes the file, so where a file edit took out the footer the state has on
    (FT-562 F41, everything deleted), the next sync writes the footer into the file and nothing else, and the sync
    after it nothing."""

    def check(self, rows, commands) -> dict:
        ran = {}
        for cid, eid, file_text, last, new in rows:
            for command in commands:
                with self.subTest(case=cid, edit=eid, command=command):
                    state = state_b(T.RECORDS[cid]["input"]["text"], last)
                    self.put(file_text, state)
                    drive = ExportDrive(new)
                    code, _, err = self.run_cmd(drive, command)
                    ran[code] = ran.get(code, 0) + 1
                    if code == 0 and command == "push" and state["footer"] and \
                            md2gdoc.split_footer(self.md.read_text(encoding="utf-8"), "doc-1")[1] is None:
                        calls = len(drive.calls)
                        self.assertEqual(self.run_cmd(drive, "sync")[0], 0)
                        self.assertIsNotNone(md2gdoc.split_footer(self.md.read_text(encoding="utf-8"), "doc-1")[1])
                        self.assertEqual([c for c in drive.calls[calls:] if c in WRITES], [])
                        ran["the footer written back"] = ran.get("the footer written back", 0) + 1
                    if code == 0:
                        self.again_quiet(drive)
        return ran

    def test_after_a_doc_edit(self):
        ran = self.check(chosen(list(doc_rows(T.RECORDS)), 120), ("sync", "pull"))
        self.assertGreater(ran.get(0, 0), 0)

    def test_after_a_file_edit(self):
        ran = self.check(chosen(list(file_rows(T.RECORDS)), 120), ("sync", "push"))
        self.assertGreater(ran.get(0, 0), 0)


class PilotChains(_Folder):
    """The pilot's real chains of edits on one unit (row 7), each step a `sync` of a state of rules 2: 38 carried,
    each the file the carry gives, and every sync after them quiet."""

    def test_row_7(self):
        pilot = pilot_rows()[7]
        clean = 0
        for name, (file_text, exports) in pilot.items():
            self.put(file_text, state_b(file_text, exports[0][1]))
            drive, now = ExportDrive(exports[0][1]), file_text
            for k in range(1, len(exports)):
                if exports[k][1] == exports[k - 1][1]:
                    continue
                with self.subTest(measurement=name, step=exports[k][0]):
                    want = md2gdoc.carry_checked(now, exports[k - 1][1], exports[k][1])[0]
                    drive.text = exports[k][1]
                    code, out, err = self.run_cmd(drive, "sync")
                    self.assertEqual((code, err), (0, ""))
                    self.assertEqual(self.md.read_text(encoding="utf-8"), want)
                    self.assertEqual([c for c in drive.calls if c in WRITES], [])
                    clean += want != now
                    now = want
                    self.again_quiet(drive)
        self.assertEqual(clean, 38)


TL = "# Tasks\n\nSome prose here.\n\n- [ ] Alpha task one\n- [x] Beta task two\n- [ ] Gamma task three\n\nEnd.\n"
TL_DOC = TL.replace("# Tasks", "# **Tasks**")  # as Google exports a heading


class Commands(_Folder):
    """What a state of rules 2 does in each of four situations, and with a stop."""

    def test_neither_side_changed_is_in_sync_and_writes_nothing(self):
        self.put(TL, state_b(TL, TL_DOC))
        drive, before = ExportDrive(TL_DOC), self.files()
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("in sync", out)
        self.assertEqual((self.files(), drive.calls), (before, ["export", "get_doc", "export"]))

    def test_the_doc_changed_alone_is_carried_into_the_file_s_own_lines(self):
        mine = TL.replace("# Tasks", "Tasks\n=====")  # a setext heading only the file holds
        self.put(mine, state_b(mine, TL_DOC))
        drive = ExportDrive(TL_DOC.replace("Beta task two", "Beta task CHANGED"))
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.md.read_text(encoding="utf-8"), mine.replace("Beta task two", "Beta task CHANGED"))
        self.assertEqual([c for c in drive.calls if c in WRITES], [])
        state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual((state["local"], state["snapshot"]), (self.md.read_text(encoding="utf-8"), drive.text))
        self.again_quiet(drive)

    def test_the_file_changed_alone_is_written_to_the_doc_by_release_a_s_path(self):
        self.put(TL.replace("Gamma", "Delta"), state_b(TL, TL_DOC))
        drive = ExportDrive(TL_DOC)
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual(code, 0, err)
        self.assertIn("by a whole replace", out)  # the fake holds no paragraph to plan edits on
        self.assertIn("Delta task three", drive.text)
        state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual((state["local"], state["snapshot"]), (TL.replace("Gamma", "Delta"), drive.text))
        self.again_quiet(drive)

    def test_both_changed_apart_are_merged_and_the_merge_written_to_the_doc(self):
        self.put(TL.replace("Gamma", "Delta"), state_b(TL, TL_DOC))
        drive = ExportDrive(TL_DOC.replace("Some prose", "Other prose"))
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.md.read_text(encoding="utf-8"),
                         TL.replace("Gamma", "Delta").replace("Some prose", "Other prose"))
        self.assertIn("update", drive.calls)
        self.again_quiet(drive)

    def test_both_changed_in_one_place_is_a_conflict_and_the_file_s_side_kept_goes_to_the_doc(self):
        self.put(TL.replace("Beta task two", "Beta task MINE"), state_b(TL, TL_DOC))
        drive = ExportDrive(TL_DOC.replace("Beta task two", "Beta task THEIRS"))
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT)
        marked = self.md.read_text(encoding="utf-8")
        self.assertIn(f"<<<<<<< {md2gdoc.OURS}\n- [x] Beta task MINE\n=======\n- [x] Beta task THEIRS\n", marked)
        self.assertEqual([c for c in drive.calls if c in WRITES], [])
        code, _, _ = self.run_cmd(drive, "sync")
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT, "markers nobody answered are refused")
        self.md.write_text(TL.replace("Beta task two", "Beta task MINE"), encoding="utf-8")  # the file's side kept
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual(code, 0, err)
        self.assertIn("Beta task MINE", drive.text)
        self.again_quiet(drive)

    def test_a_stop_is_a_conflict_on_its_stretch_and_the_rest_is_carried(self):
        mine = "Alpha para.\n\n<div>\nquiet html\n</div>\n\nMiddle para stays.\n\nOmega para here.\n"
        doc = "Alpha para.\n\nquiet html\n\nMiddle para stays.\n\nOmega para here.\n"
        self.put(mine, state_b(mine, doc))
        drive = ExportDrive(doc.replace("quiet html", "quiet\n\nhtml").replace("Omega", "Zeta"))
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT, err)
        marked = self.md.read_text(encoding="utf-8")
        self.assertIn("Zeta para here.", marked)  # the stretch apart from the stop is carried
        self.assertIn(f"<<<<<<< {md2gdoc.OURS}\n<div>\nquiet html\n</div>\n=======\n", marked)
        state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual(state["pending"]["snapshot"], drive.text)
        self.assertNotIn("<<<<<<<", state["pending"]["local"])

    def test_a_doc_emptied_of_words_is_exit_3_and_nothing_written(self):
        self.put(TL, state_b(TL, TL_DOC))
        drive, before = ExportDrive(""), self.files()
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual(code, md2gdoc.EXIT_MOVED)
        self.assertIn("pull --force", err)
        self.assertEqual(self.files(), before)

    def test_a_file_changed_while_the_command_ran_is_exit_3(self):
        self.put(TL, state_b(TL, TL_DOC))
        drive = ExportDrive(TL_DOC.replace("Beta task two", "Beta task CHANGED"))
        export = drive.export

        def late(doc_id):  # the file edited between the command's read of it and its write
            if len(drive.calls) == 2:
                self.md.write_text(TL + "\nTyped meanwhile.\n", encoding="utf-8")
            return export(doc_id)

        drive.export = late
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual(code, md2gdoc.EXIT_MOVED)
        self.assertEqual(self.md.read_text(encoding="utf-8"), TL + "\nTyped meanwhile.\n")

    def test_another_writer_between_the_write_and_the_read_leaves_the_state(self):
        self.put(TL.replace("Gamma", "Delta"), state_b(TL, TL_DOC))
        drive = ExportDrive(TL_DOC)
        drive.get_doc = lambda doc_id, comments=False: {"body": {"content": [
            {"paragraph": {"elements": []}, "startIndex": 1, "endIndex": 2}]}, "revisionId": "rev-other"}
        before = md2gdoc.state_path(self.md).read_bytes()
        md2gdoc_write = md2gdoc.write_doc

        def by_edits(d, *a, **k):  # the write as a batch, whose reply names a revision the next read does not hold
            d.batch_update("doc-1", [], "rev-1")
            return {"write": "edits", "requests": 0}

        md2gdoc.write_doc = by_edits
        try:
            code, out, err = self.run_cmd(drive, "sync")
        finally:
            md2gdoc.write_doc = md2gdoc_write
        self.assertEqual(code, 0)
        self.assertIn("by another writer", err)
        self.assertEqual(md2gdoc.state_path(self.md).read_bytes(), before)

    def test_pull_and_status_and_push(self):
        self.put(TL, state_b(TL, TL_DOC))
        drive = ExportDrive(TL_DOC.replace("End.", "The end."))
        code, out, _ = self.run_cmd(drive, "status")
        self.assertIn("unchanged since the last sync", out)
        self.assertIn(": changed (version", out)
        code, out, err = self.run_cmd(drive, "push")
        self.assertEqual(code, 0)
        self.assertIn("nothing to push", out)
        code, out, err = self.run_cmd(drive, "pull")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("The end.", self.md.read_text(encoding="utf-8"))
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("Alpha", "Omega"), encoding="utf-8")
        code, out, err = self.run_cmd(drive, "push")
        self.assertEqual(code, 0, err)
        self.assertIn("Omega task one", drive.text)
        self.again_quiet(drive)

    def test_a_state_of_rules_2_is_read_as_written(self):
        state = state_b(TL, TL_DOC.replace("R&D", "R\\&D"))
        self.put(TL, state)
        self.assertEqual({k: v for k, v in md2gdoc.load_state(self.md).items()}, state)


class TakeOver(unittest.TestCase):
    """PD-005, R9: a state of rules 1 is synced by release A's paths. In this part no command a user can run makes it
    one of rules 2: the take-over is R9's announced whole replace, which is the writer's (part 2), so `take_over` is
    called only where md2gdoc.TAKE_OVER is on, and it is off. With it on, a sync that ends in sync on both sides
    takes the state over."""

    def setUp(self):
        import test_cli
        self.C = test_cli
        self.tmp = tempfile.TemporaryDirectory()
        self.md = Path(self.tmp.name) / "tasks.md"
        self.md.write_text(TL, encoding="utf-8")
        self.drive = test_cli.FakeDrive()

    def tearDown(self):
        self.tmp.cleanup()

    def run_cmd(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = md2gdoc.main([*argv] + (["--no-footer"] if argv[0] != "status" else []),
                                drive=lambda account, scope: self.drive)
        return code, out.getvalue(), err.getvalue()

    def state(self):
        return json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))

    def test_the_switch_is_off(self):
        self.assertIs(md2gdoc.TAKE_OVER, False)
        self.assertNotIn("take-over", md2gdoc.HELP.lower())
        self.assertNotIn("take over", md2gdoc.HELP.lower())

    def test_no_command_makes_a_state_of_rules_2(self):
        """init, then every command in sync and after each kind of change, stays on rules 1."""
        self.run_cmd("init", str(self.md))
        self.assertEqual(self.state()["rules"], md2gdoc.RULES)
        runs = [("sync",), ("status",), ("push",), ("pull",), ("sync", "--replace"), ("sync", "--edits-only"),
                ("sync",), ("pull", "--force")]
        for argv in runs:
            self.run_cmd(argv[0], str(self.md), *argv[1:])
            self.assertEqual(self.state()["rules"], md2gdoc.RULES, argv)
        self.drive.edit_in_ui("doc-1", "Beta task two", "Beta task CHANGED")
        self.assertEqual(self.run_cmd("sync", str(self.md))[0], 0)
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("Alpha", "Omega"), encoding="utf-8")
        self.assertEqual(self.run_cmd("sync", str(self.md))[0], 0)
        for argv in runs:
            self.run_cmd(argv[0], str(self.md), *argv[1:])
            self.assertEqual(self.state()["rules"], md2gdoc.RULES, argv)

    def test_take_over_itself(self):
        state = {"doc_id": "doc-1", "link": "l", "version": 3, "snapshot": "old", "local": "old", "rules": 1,
                 "pending": {"local": "x"}}
        md2gdoc.take_over(state, TL, TL_DOC)
        self.assertEqual(state, {"doc_id": "doc-1", "link": "l", "version": 3, "snapshot": TL_DOC, "local": TL,
                                 "rules": md2gdoc.RULES_B})

    def switched_on(self):
        on = mock.patch.object(md2gdoc, "TAKE_OVER", True)
        on.start()
        self.addCleanup(on.stop)

    def test_with_the_switch_on_the_first_sync_in_sync_takes_it_over(self):
        self.switched_on()
        self.run_cmd("init", str(self.md))
        self.assertEqual(self.state()["rules"], md2gdoc.RULES)
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertIn("in sync", out)
        state = self.state()
        self.assertEqual((state["rules"], state["local"], state["snapshot"]),
                         (md2gdoc.RULES_B, TL, self.drive.export("doc-1")))
        self.drive.calls.clear()
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertIn("in sync", out)
        self.assertEqual([c for c in self.drive.calls if c in WRITES], [])

    def test_with_the_switch_on_a_change_is_synced_by_release_a_s_paths_until_then(self):
        self.switched_on()
        self.run_cmd("init", str(self.md))
        self.drive.edit_in_ui("doc-1", "Beta task two", "Beta task CHANGED")
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, 0, err)
        self.assertEqual(self.state()["rules"], md2gdoc.RULES)
        self.assertIn("Beta task CHANGED", self.md.read_text(encoding="utf-8"))
        self.run_cmd("sync", str(self.md))
        self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)

    def test_with_the_switch_on_an_edits_only_file_and_a_dry_run_stay(self):
        self.switched_on()
        self.run_cmd("init", str(self.md))
        self.run_cmd("sync", str(self.md), "--dry-run")
        self.assertEqual(self.state()["rules"], md2gdoc.RULES)
        self.run_cmd("sync", str(self.md), "--edits-only")
        self.assertEqual(self.state()["rules"], md2gdoc.RULES)
        self.run_cmd("sync", str(self.md), "--replace")
        self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)


def tool_rows(record):
    """Every Doc edit of the record's tool layer whose sync 0.1.0 recorded, on a Doc as md2gdoc's init made it: (case,
    edit, the file, the Doc's export after init, its export after the edit, the exit 0.1.0's sync gave)."""
    for cid, c in record.items():
        o = (c.get("tool") or {}).get("observed") or {}
        init = o.get("init") or {}
        if not init.get("export_after"):
            continue
        last = text(init["export_after"])
        for eid, e in (o.get("doc_edits") or {}).items():
            if not isinstance(e, dict) or "export_after_edit" not in e or not e.get("before_equals_init") \
                    or not isinstance(e.get("sync"), dict) or "exit" not in e["sync"]:
                continue
            new = text(e["export_after_edit"])
            if new != last:
                yield cid, eid, text(c["input"]), last, new, e["sync"]["exit"]


class InitDrive(ExportDrive):
    """An ExportDrive that `init` can create a Doc on: the Doc is the export given, whatever `init` sends, as the
    record's tool layer read the Doc md2gdoc's init made of the file."""

    def __init__(self, made: str):
        super().__init__(made)

    def create(self, name, markdown, folder):
        self.calls.append("create")
        return {"doc_id": "doc-1", "link": "https://docs.google.com/document/d/doc-1/edit", "version": 1}


class KnownGapTakeOver(_Folder):
    """A KNOWN GAP that part 2 must turn around (PD-005, "The build order"; R9): the carry is proven on a Doc that
    Google's import made of the file as written, and every real Doc was made by md2gdoc's init and push, code as code
    runs. Driven through the commands with md2gdoc.TAKE_OVER on, as part 2 will have it: `init` on the Doc the record's
    init made, a `sync` that finds both sides in sync and takes the state over, then the recorded Doc edit and a
    `sync`. Today the take-over has no whole replace, and such a Doc's recorded edits sync worse than 0.1.0 synced
    them: pinned here by (0.1.0's exit, the last sync's exit). Part 2's take-over writes the Doc from the file as
    written; this test then changes to hold that every pair is (0, 0) or no worse than 0.1.0's.
    Over every edit with MD2GDOC_ROUNDTRIP_ALL, else a fixed sample of 300."""

    # (0.1.0's exit, the rules number after the first sync, the last sync's exit): 22 edits whose first sync did not
    # find both sides in sync stay on rules 1; of the rest, 1,171 recorded edits sync worse than 0.1.0
    ALL = {(0, 1, 0): 22, (0, 2, 0): 1599, (0, 2, 2): 1092, (0, 2, 3): 79, (2, 2, 2): 4}
    SAMPLE = {(0, 1, 0): 2, (0, 2, 0): 171, (0, 2, 2): 118, (0, 2, 3): 9}  # the default run's 300

    def test_the_tool_layer_through_init_sync_and_sync_with_the_take_over_on(self):
        rows = list(tool_rows(T.RECORDS))
        self.assertEqual(len(rows), 2796)
        pairs: dict = {}
        on = mock.patch.object(md2gdoc, "TAKE_OVER", True)
        on.start()
        self.addCleanup(on.stop)
        for cid, eid, file_text, last, new, was in chosen(rows, 300):
            md2gdoc.state_path(self.md).unlink(missing_ok=True)
            self.md.write_bytes(file_text.encode("utf-8", "surrogatepass"))
            drive = InitDrive(last)
            try:
                self.run_cmd(drive, "init", "--no-footer")
                self.run_cmd(drive, "sync")
                rules = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))["rules"]
                drive.text = new
                code = self.run_cmd(drive, "sync")[0]
            except BaseException as e:  # noqa: BLE001 - a crash is counted, never hidden
                rules, code = None, type(e).__name__
            pairs[(was, rules, code)] = pairs.get((was, rules, code), 0) + 1
        self.assertEqual(pairs, self.ALL if EVERYTHING else self.SAMPLE)


class Answers(_Folder):
    """A conflict on rules 2, a stretch the carry stopped or a place both sides changed, made by sync or by pull, and
    answered in the file each of three ways (PD-005, R5: "keeps a side or writes the unit, removes the markers,
    syncs; the file's unit then goes to the Doc"): the file's side kept goes to the Doc, the Doc's side kept is no
    change and the file keeps it, a third text goes to both. Each time with a Doc change elsewhere carried clean
    beside the conflict, and after it every sync is quiet."""

    MINE = "Alpha para.\n\n<div>\nquiet html\n</div>\n\nMiddle para stays.\n\nOmega para here.\n"
    DOC = "Alpha para.\n\nquiet html\n\nMiddle para stays.\n\nOmega para here.\n"
    STOP_DOC = DOC.replace("quiet html", "quiet\n\nhtml").replace("Omega", "Zeta")  # a stop, and a clean change

    def stopped(self, command: str) -> ExportDrive:
        self.put(self.MINE, state_b(self.MINE, self.DOC))
        drive = ExportDrive(self.STOP_DOC)
        code, out, err = self.run_cmd(drive, command)
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT, err)
        self.assertIn(f"<<<<<<< {md2gdoc.OURS}\n<div>\nquiet html\n</div>\n=======\nquiet\n\nhtml\n>>>>>>> "
                      f"{md2gdoc.THEIRS}", self.md.read_text(encoding="utf-8"))
        self.assertIn("Zeta para here.", self.md.read_text(encoding="utf-8"))
        self.assertEqual([c for c in drive.calls if c in WRITES], [])
        return drive

    def answer(self, side: str) -> str:
        """The file with each marked place answered: `file`, `doc`, or a third text."""
        marked = self.md.read_text(encoding="utf-8")
        block = re.compile(r"<<<<<<< .*?\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n", re.S)
        third = "<div>\nthird words\n</div>\n" if "<div>" in marked else "- [x] Beta task THIRD\n"
        answered = block.sub(lambda m: {"file": m.group(1), "doc": m.group(2), "third": third}[side], marked)
        self.assertNotIn("<<<<<<<", answered)
        self.md.write_text(answered, encoding="utf-8")
        return answered

    def synced(self, drive, answered: str, doc_has: str, doc_writes: bool) -> None:
        calls = len(drive.calls)
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual((code, err), (0, ""), out)
        self.assertEqual(self.md.read_text(encoding="utf-8"), answered, "the file keeps the answer")
        self.assertIn(doc_has, drive.text)
        self.assertEqual(bool([c for c in drive.calls[calls:] if c in WRITES]), doc_writes)
        state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
        self.assertNotIn("pending", state, "the conflict is resolved")
        self.assertEqual((state["local"], state["snapshot"]), (answered, drive.text))
        self.again_quiet(drive)

    def test_a_stop_answered_with_the_file_s_side_goes_to_the_doc(self):
        for command in ("sync", "pull"):
            with self.subTest(command=command):
                drive = self.stopped(command)
                answered = self.answer("file")
                self.assertEqual(answered, self.MINE.replace("Omega", "Zeta"))
                code, out, _ = self.run_cmd(drive, "status")
                self.assertIn("the next sync sends what", out)
                self.synced(drive, answered, "<div>", True)
                self.assertIn("Zeta para here.", drive.text)

    def test_a_stop_answered_with_the_doc_s_side_is_no_change(self):
        for command in ("sync", "pull"):
            with self.subTest(command=command):
                drive = self.stopped(command)
                answered = self.answer("doc")
                self.synced(drive, answered, "quiet\n\nhtml", False)

    def test_a_stop_answered_with_a_third_text_goes_to_both(self):
        for command in ("sync", "pull"):
            with self.subTest(command=command):
                drive = self.stopped(command)
                answered = self.answer("third")
                self.synced(drive, answered, "third words", True)

    def test_a_stop_answered_then_pull(self):
        """pull after the answer: the Doc's side kept is in sync and clears `pending`; the file's side kept is a
        change of the file, refused by pull, nothing written, and sent by the next sync."""
        drive = self.stopped("sync")
        answered = self.answer("doc")
        code, out, err = self.run_cmd(drive, "pull")
        self.assertEqual((code, err), (0, ""))
        self.assertNotIn("pending", json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8")))
        self.assertEqual(self.md.read_text(encoding="utf-8"), answered)
        self.again_quiet(drive)
        drive = self.stopped("sync")
        answered = self.answer("file")
        before = self.files()
        code, out, err = self.run_cmd(drive, "pull")
        self.assertEqual(code, md2gdoc.EXIT_MOVED)
        self.assertEqual(self.files(), before)
        self.synced(drive, answered, "<div>", True)

    def test_a_stop_and_a_file_change_inside_its_stretch(self):
        """The file changed the lines a stop covers: one conflict, the file's lines as they are now above, never a
        conflict inside a conflict; the file's side kept then goes to the Doc."""
        for lines in ("<div>\nquiet FILE html\nand more\n</div>\n", "<p>quiet FILE html</p>\n"):
            with self.subTest(lines=lines):
                mine = self.MINE.replace("<div>\nquiet html\n</div>\n", lines)
                self.put(mine, state_b(self.MINE, self.DOC))
                drive = ExportDrive(self.STOP_DOC)
                code, out, err = self.run_cmd(drive, "sync")
                self.assertEqual(code, md2gdoc.EXIT_CONFLICT, err)
                marked = self.md.read_text(encoding="utf-8")
                self.assertEqual(marked, mine.replace("Omega", "Zeta").replace(lines, (
                    f"<<<<<<< {md2gdoc.OURS}\n{lines}=======\nquiet\n\nhtml\n>>>>>>> {md2gdoc.THEIRS}: "
                    f"{md2gdoc.HTML}\n")))
                answered = self.answer("file")
                self.synced(drive, answered, "quiet FILE html", True)

    def test_a_stretch_deleted_answered_each_way(self):
        """The file deleted the stretch, the Doc deleted it, or both, for a stop and for an ordinary conflict, each
        answered three ways: the blank lines that part a block from its neighbours stand outside its markers, so a
        side kept, or a third text, is never a line joined to the one above it; the Doc's side kept reads as the
        Doc's text, with two blank lines where that side is empty (`_spaced_alike`); where the answer is no change
        the Doc is not written and reads as before."""
        div, plain = "<div>\nquiet html\n</div>\n\n", "Alpha para.\n\nBeta para.\n\nGamma para.\n"
        cases = {
            "stop, the file deleted it": (self.MINE.replace(div, ""), self.MINE, self.DOC, self.STOP_DOC),
            "stop, the Doc deleted it": (self.MINE.replace("quiet html", "quiet FILE html"), self.MINE, self.DOC,
                                         self.DOC.replace("quiet html\n\n", "").replace("Omega", "Zeta")),
            "stop, both deleted it": (self.MINE.replace(div, ""), self.MINE, self.DOC,
                                      self.DOC.replace("quiet html\n\n", "").replace("Omega", "Zeta")),
            "conflict, the file deleted it": (plain.replace("Beta para.\n\n", ""), plain, plain,
                                              plain.replace("Beta para.", "Beta CHANGED.")),
            "conflict, the Doc deleted it": (plain.replace("Beta para.", "Beta MINE."), plain, plain,
                                             plain.replace("Beta para.\n\n", "")),
        }
        for name, (mine, last, last_doc, doc) in cases.items():
            for side in ("file", "doc", "third"):
                with self.subTest(case=name, side=side):
                    self.put(mine, state_b(last, last_doc))
                    drive = ExportDrive(doc)
                    self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
                    marked = self.md.read_text(encoding="utf-8")
                    upper, lower = re.search(r"<<<<<<< .*?\n(.*?)=======\n(.*?)>>>>>>> ", marked, re.S).groups()
                    answered = self.answer(side)
                    self.assertNotRegex(answered, r"para\.\n(quiet|Beta|<div>|- )", "an answer is never joined")
                    same = side == "doc" or side == "file" and not upper.strip() and not lower.strip()
                    if side == "doc":
                        self.assertTrue(answered == doc or md2gdoc._spaced_alike(answered, doc),
                                        "the Doc's side kept reads as the Doc's text")
                    before, calls = drive.text, len(drive.calls)
                    code, out, err = self.run_cmd(drive, "sync")
                    self.assertEqual((code, err), (0, ""))
                    self.assertEqual(self.md.read_text(encoding="utf-8"), answered)
                    writes = [c for c in drive.calls[calls:] if c in WRITES]
                    if same:
                        self.assertEqual((drive.text, writes), (before, []), "no change: the Doc as before")
                    else:
                        self.assertEqual(writes, ["update"])
                    self.again_quiet(drive)
        self.put(plain.replace("Beta para.\n\n", ""), state_b(plain, plain))  # deleted on both sides: no conflict
        drive = ExportDrive(plain.replace("Beta para.\n\n", ""))
        self.assertEqual(self.run_cmd(drive, "sync")[0], 0)
        self.assertEqual([c for c in drive.calls if c in WRITES], [])

    def test_a_new_image_unit_beside_a_file_change(self):
        """A stop where the Doc gained an image, beside a file change: the stop's block is put around the merge's
        lines whole, its `>>>>>>>` and the Doc's lines after the image kept; where the file added a paragraph
        at the place the block goes, or at the end, the block stands after it, apart, its blank line outside the
        markers (`_apart`), and never joined to it."""
        mine = "Alpha para.\n\nBeta para.\n\nGamma para.\n\nDelta para.\n"
        image = "![][image1]\n\n[image1]: <data:image/png;base64,AAA>\n"
        block = (f"<<<<<<< {md2gdoc.OURS}\n%s=======\n![][image1]\n%s>>>>>>> {md2gdoc.THEIRS}: an image added in "
                 f"the Doc\n")
        apart = "\n" + block % ("", "")  # the file's side empty: the blank line outside, above the block
        cases = (
            (mine.replace("Alpha", "Alpha MINE"), mine.replace("Gamma para.\n", "Gamma para.\n\n" + image).replace(
                "Delta", "Zeta"), mine.replace("Alpha", "Alpha MINE").replace(
                "Delta para.\n", block % ("Delta para.\n", "\nZeta para.\n"))),
            (mine.replace("Beta para.\n", "Beta para.\n\nFile para.\n"), mine.replace("Beta para.\n", "Beta para.\n\n" +
             image), mine.replace("Beta para.\n", "Beta para.\n\nFile para.\n" + apart)),
            (mine + "\nFile end.\n", mine + "\n" + image,  # at the end: the blank inside (`_apart`)
             mine + "\nFile end.\n" + block.replace("=======\n", "=======\n\n") % ("", "")),
        )
        for file_text, doc, want in cases:
            with self.subTest(doc=doc):
                self.put(file_text, state_b(mine, mine))
                drive = ExportDrive(doc)
                self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
                self.assertEqual(self.md.read_text(encoding="utf-8"), want)

    def test_a_file_put_back_after_a_conflict_on_repeated_lines(self):
        """`_steps_b`'s two guards, release A's (PT-071 keeps them as they are), on lists whose items repeat. A file
        put back to what it was before the conflict: where putting the Doc's changes back would write a line more
        often than the file or the Doc holds it, nothing is put back, and the file's lines go to the Doc. And a
        conflict answered with the file's side while the Doc changes the place again, twice, then the file put
        back: an older step loses what it would put back of a line the Doc has changed since, so the last conflict
        is the one place, not the whole list."""
        base = "- d a\n- d a\n- a c\n- a d\n- d b\n- a c\n"
        mine = "- d a\n- d a\n- a c\n- a d\n- d b\n- d b\n"
        self.put(mine, state_b(base, base))
        drive = ExportDrive("- d a\n- d b\n- a c\n- a d\n- a c\n")
        self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
        self.md.write_text(mine, encoding="utf-8")
        drive.text = "- d a\n- d b\n- a c\n- b c D0\n- a d\n- a c\n"
        self.assertEqual(self.run_cmd(drive, "sync")[0], 0)
        self.assertEqual((self.md.read_text(encoding="utf-8"), drive.text),
                         ("- d a\n- d a\n- a c\n- b c D0\n- a d\n- d b\n- d b\n",) * 2)
        base, mine = "- c d\n- a b\n- b a\n- b c\n", "- c d F1\n- a b\n- b a\n- b c\n"
        self.put(mine, state_b(base, base))
        drive = ExportDrive("- c d\n- b a\n- b a\n- b c D1b\n")
        self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
        for doc in ("- c d\n- b c D1b\n- b a\n- b c D1b\n", "- c d\n- b c D1b\n- b a D1\n- b c D1b\n"):
            self.answer("file")
            drive.text = doc
            self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
        self.md.write_text(mine, encoding="utf-8")
        drive.text = "- c d\n- b c D1b\n- b a D1\n- b c D1b D2\n"
        self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
        self.assertEqual(self.md.read_text(encoding="utf-8"), "- c d F1\n- a b\n- b a\n<<<<<<< api-edited\n- b c\n"
                                                              "=======\n- b c D1b D2\n>>>>>>> hand-edited\n")

    def test_a_conflict_inside_a_stop_is_one_conflict(self):
        """Both sides changed a place the carry also stopped: never a conflict inside a conflict, but one, the file's
        side above, the Doc's below; either kept is that side's text and leaves no marker line."""
        base = "- d d\n- b b\n- b c\n- c b\n"
        self.put(base.replace("- c b", "- c b F1"), state_b(base, base))
        drive = ExportDrive("- d d\n- b b\n- b c\n- a b D1\n- b c\n")
        self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
        marked = self.md.read_text(encoding="utf-8")
        self.assertEqual(marked.count("<<<<<<<"), 1)
        self.assertEqual(marked, f"- d d\n- b b\n- b c\n<<<<<<< {md2gdoc.OURS}\n- c b F1\n=======\n- a b D1\n\n- b c\n"
                                 f">>>>>>> {md2gdoc.THEIRS}: {md2gdoc.REWRITTEN}\n")
        answered = self.answer("doc")
        self.synced(drive, answered, "- a b D1", False)

    def test_a_push_while_a_conflict_waits_is_refused(self):
        """Never "nothing to push" for a file whose kept side the Doc does not hold: here the file answered is the
        file of the last sync byte for byte, the stop being the Doc's only change."""
        for doc in (self.STOP_DOC, self.STOP_DOC.replace("Zeta", "Omega")):
            with self.subTest(doc=doc):
                self.put(self.MINE, state_b(self.MINE, self.DOC))
                drive = ExportDrive(doc)
                self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
                self.answer("file")
                before = self.files()
                code, out, err = self.run_cmd(drive, "push")
                self.assertEqual(code, md2gdoc.EXIT_MOVED)
                self.assertIn("pull or sync first", err)
                self.assertEqual(self.files(), before)
                self.assertEqual([c for c in drive.calls if c in WRITES], [])

    def both(self) -> ExportDrive:
        self.put(TL.replace("Beta task two", "Beta task MINE"), state_b(TL, TL_DOC))
        drive = ExportDrive(TL_DOC.replace("Beta task two", "Beta task THEIRS").replace("End.", "The end."))
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT, err)
        marked = self.md.read_text(encoding="utf-8")
        self.assertIn(f"<<<<<<< {md2gdoc.OURS}\n- [x] Beta task MINE\n=======\n- [x] Beta task THEIRS\n", marked)
        self.assertIn("The end.", marked)
        return drive

    def test_both_sides_changed_one_place_answered_each_way(self):
        for side, doc_has, writes in (("file", "Beta task MINE", True), ("doc", "Beta task THEIRS", False),
                                      ("third", "Beta task THIRD", True)):
            with self.subTest(side=side):
                drive = self.both()
                answered = self.answer(side)
                self.synced(drive, answered, doc_has, writes)
                self.assertIn("The end.", drive.text)

    def test_a_second_conflict_on_the_same_stretch(self):
        """Answered, and before the sync that sends the answer, the Doc changes the same place again: a second
        conflict there, answered, then sent; and once more after that sync, a third."""
        drive = self.both()
        self.answer("file")
        drive.text = drive.text.replace("Beta task THEIRS", "Beta task AGAIN")
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT, err)
        self.assertIn("- [x] Beta task MINE\n=======\n- [x] Beta task AGAIN\n", self.md.read_text(encoding="utf-8"))
        answered = self.answer("file")
        self.synced(drive, answered, "Beta task MINE", True)
        self.md.write_text(answered.replace("Beta task MINE", "Beta task MINE2"), encoding="utf-8")
        drive.text = drive.text.replace("Beta task MINE", "Beta task THEIRS2")
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT, err)
        answered = self.answer("doc")
        self.synced(drive, answered, "Beta task THEIRS2", False)

    def test_a_stop_while_a_stop_waits(self):
        """The Doc changes the stopped stretch again before the answer: a second stop there, then answered."""
        drive = self.stopped("sync")
        self.answer("file")
        drive.text = drive.text.replace("quiet\n\nhtml", "quiet\n\nHTML")
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT, err)
        self.assertEqual(self.md.read_text(encoding="utf-8").count("<<<<<<<"), 1)
        answered = self.answer("file")
        self.synced(drive, answered, "<div>", True)

    def test_a_conflict_under_dry_run_writes_nothing(self):
        for make in ("stop", "both"):
            with self.subTest(conflict=make):
                if make == "stop":
                    self.put(self.MINE, state_b(self.MINE, self.DOC))
                    drive = ExportDrive(self.STOP_DOC)
                else:
                    self.put(TL.replace("Beta task two", "Beta task MINE"), state_b(TL, TL_DOC))
                    drive = ExportDrive(TL_DOC.replace("Beta task two", "Beta task THEIRS"))
                for command in ("sync", "pull"):
                    before = self.files()
                    code, out, err = self.run_cmd(drive, command, "--dry-run")
                    self.assertEqual(self.files(), before, command)
                    self.assertEqual([c for c in drive.calls if c in WRITES], [])
                    if command == "sync":
                        self.assertEqual(code, md2gdoc.EXIT_CONFLICT)
                        self.assertIn("would write", err)

    def test_push_refuses_a_changed_doc(self):
        self.put(TL.replace("Alpha", "Omega"), state_b(TL, TL_DOC))
        drive = ExportDrive(TL_DOC.replace("End.", "The end."))
        before = self.files()
        for argv in (("push",), ("push", "--dry-run")):
            code, out, err = self.run_cmd(drive, *argv)
            self.assertEqual(code, md2gdoc.EXIT_MOVED, argv)
            self.assertIn("push refused: the Doc changed since the last sync", err)
        self.assertEqual((self.files(), drive.text), (before, TL_DOC.replace("End.", "The end.")))
        self.assertEqual([c for c in drive.calls if c in WRITES], [])


class PullForce(_Folder):
    """`pull --force` on rules 2: the Doc's change carried into the file's own lines as `pull` carries it, the Doc's
    side of a stretch that stops or that both sides changed, every other line as the file holds it; what the file
    keeps of its own change goes to the Doc at the next sync."""

    def test_the_breaker_s_input_changes_only_the_line_the_doc_changed(self):
        fixture = (ROOT / "tests" / "fixtures" / "04-task-list.in.md").read_text(encoding="utf-8")
        export = fixture.replace("# Shared Tasks", "# **Shared Tasks**").replace("a_snake", "a\\_snake")
        mine = fixture.replace("Plain paragraph", "Plain X")
        self.put(mine, state_b(fixture, export))
        drive = ExportDrive(export.replace("Call the vendor", "Call Y"))
        code, out, err = self.run_cmd(drive, "pull", "--force")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.md.read_text(encoding="utf-8"), mine.replace("Call the vendor", "Call Y"))
        state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual((state["local"], state["snapshot"]), (fixture.replace("Call the vendor", "Call Y"),
                                                               drive.text))
        code, out, err = self.run_cmd(drive, "sync")  # the file's own change, kept, goes to the Doc
        self.assertEqual(code, 0, err)
        self.assertIn("Plain X", drive.text)
        self.assertEqual(self.md.read_text(encoding="utf-8"), mine.replace("Call the vendor", "Call Y"))
        self.again_quiet(drive)

    def test_both_sides_changed_one_place_takes_the_doc_s_side_there_only(self):
        self.put(TL.replace("Beta task two", "Beta task MINE").replace("Alpha", "Omega"), state_b(TL, TL_DOC))
        drive = ExportDrive(TL_DOC.replace("Beta task two", "Beta task THEIRS"))
        code, out, err = self.run_cmd(drive, "pull", "--force")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.md.read_text(encoding="utf-8"),
                         TL.replace("Beta task two", "Beta task THEIRS").replace("Alpha", "Omega"))
        self.assertEqual(self.run_cmd(drive, "sync")[0], 0)
        self.assertIn("Omega task one", drive.text)
        self.again_quiet(drive)

    def test_a_stop_takes_the_doc_s_side_of_its_stretch_only(self):
        mine = Answers.MINE.replace("Middle para", "Middle FILE para")
        self.put(mine, state_b(Answers.MINE, Answers.DOC))
        drive = ExportDrive(Answers.STOP_DOC)
        code, out, err = self.run_cmd(drive, "pull", "--force")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.md.read_text(encoding="utf-8"),
                         mine.replace("<div>\nquiet html\n</div>", "quiet\n\nhtml").replace("Omega", "Zeta"))
        self.assertEqual(self.run_cmd(drive, "sync")[0], 0)
        self.assertIn("Middle FILE para", drive.text)
        self.again_quiet(drive)

    def test_markers_left_take_the_doc_s_side(self):
        self.put(TL.replace("Beta task two", "Beta task MINE"), state_b(TL, TL_DOC))
        drive = ExportDrive(TL_DOC.replace("Beta task two", "Beta task THEIRS"))
        self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
        code, out, err = self.run_cmd(drive, "pull", "--force")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.md.read_text(encoding="utf-8"), TL.replace("Beta task two", "Beta task THEIRS"))
        self.again_quiet(drive)

    def test_a_doc_emptied_is_written_as_it_is(self):
        self.put(TL, state_b(TL, TL_DOC))
        drive = ExportDrive("")
        self.assertEqual(self.run_cmd(drive, "pull")[0], md2gdoc.EXIT_MOVED)
        code, out, err = self.run_cmd(drive, "pull", "--force")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.md.read_text(encoding="utf-8"), "")
        self.again_quiet(drive)


class KnownGapLineEnds(_Folder):
    """A KNOWN GAP of R2 ("the file is read and written byte for byte"): every command reads the file with universal
    newlines, so where a command of rules 2 writes the file, a lone CR becomes LF and a file of mixed line ends gets
    CRLF throughout (`write_md`: CRLF wherever the file holds one). A file of CRLF alone, or LF alone, keeps its
    bytes. Reading and writing bytes on the rules-2 paths reaches the footer, the marker lines, the file group's
    split and the push, so it waits for the writer; this test pins today's bytes."""

    def carried(self, file_bytes: bytes) -> bytes:
        body = file_bytes.decode("utf-8")
        self.md.write_bytes(file_bytes)
        md2gdoc.state_path(self.md).write_text(json.dumps(state_b(body, TL_DOC)), encoding="utf-8")
        drive = ExportDrive(TL_DOC.replace("End.", "The end."))
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual((code, err), (0, ""))
        self.again_quiet(drive)
        return self.md.read_bytes()

    def test_crlf_alone_is_kept(self):
        self.assertEqual(self.carried(TL.replace("\n", "\r\n").encode()),
                         TL.replace("End.", "The end.").replace("\n", "\r\n").encode())

    def test_a_lone_cr_becomes_lf(self):
        got = self.carried(TL.replace("Some prose here.", "Some prose\rhere.").encode())
        self.assertEqual(got, TL.replace("End.", "The end.").replace("Some prose here.", "Some prose\nhere.").encode())

    def test_mixed_line_ends_become_crlf(self):
        mixed = TL.replace("\n", "\r\n", 3).encode()
        self.assertEqual(self.carried(mixed), TL.replace("End.", "The end.").replace("\n", "\r\n").encode())


# ---- A unit moved to the top (PT-066 step 3): a fuzz run found the carry crash on it, then lose the file's form

MOVE_LAST, MOVE_NEW = "- d c\n- d b\n- a c\n", "- d c D1b\n- d b\n- d c\n"  # read as: a unit added at the top, the
# old first unit moved to third, the old third deleted


def carried(file_text: str, last: str, new: str) -> str:
    return md2gdoc.carry_checked(file_text, last, new)[0]


class MovedToTheTop(unittest.TestCase):
    """A unit the Doc adds or moves to the top of a list or a table keeps the file's form: a new list item takes the
    marker and indent of the file's item beside it, the one after it where none of its kind is before it, and a
    moved unit is the file's own lines."""

    def test_the_fuzz_run_s_crash(self):
        self.assertEqual(carried(MOVE_LAST, MOVE_LAST, MOVE_NEW), MOVE_NEW)

    def test_the_new_first_item_takes_the_file_s_bullet(self):
        self.assertEqual(carried("* d c\n* d b\n* a c\n", MOVE_LAST, MOVE_NEW), "* d c D1b\n* d b\n* d c\n")

    def test_a_numbered_list(self):
        last, new = "1. d c\n2. d b\n3. a c\n", "1. d c D1b\n2. d b\n3. d c\n"
        self.assertEqual(carried(last, last, new), "1. d c D1b\n2. d b\n1. d c\n")

    def test_a_numbered_list_s_delimiter_is_the_file_s(self):
        """`1.` and `1)` are two lists in markdown: the new item keeps its number and takes the file's `)`."""
        last, new = "1. d c\n2. d b\n3. a c\n", "1. d c D1b\n2. d b\n3. d c\n"
        self.assertEqual(carried("1) d c\n2) d b\n3) a c\n", last, new), "1) d c D1b\n2) d b\n1) d c\n")

    def test_a_table_row_moved_to_the_top(self):
        last = "| h | k |\n| :---- | :---- |\n| a | 1 |\n| b | 2 |\n| c | 3 |\n"
        new = "| h | k |\n| :---- | :---- |\n| c | 3 |\n| a | 1 |\n| b | 2 |\n"
        self.assertEqual(carried("Intro\n\n| h | k |\n|---|---|\n| a | 1 |\n| b | 2 |\n| c | 3 |\n",
                                 "Intro\n\n" + last, "Intro\n\n" + new),
                         "Intro\n\n| h | k |\n|---|---|\n| c | 3 |\n| a | 1 |\n| b | 2 |\n")

    def test_a_paragraph_moved_to_the_top(self):
        self.assertEqual(carried("_One_ para.\n\nTwo para.\n\n_Three_ para.\n",
                                 "*One* para.\n\nTwo para.\n\n*Three* para.\n",
                                 "*Three* para.\n\n*One* para.\n\nTwo para.\n"),
                         "_Three_ para.\n\n_One_ para.\n\nTwo para.\n")
        self.assertEqual(carried("d c\n\nd b\n\na c\n", "d c\n\nd b\n\na c\n", "d c D1b\n\nd b\n\nd c\n"),
                         "d c D1b\n\nd b\n\nd c\n")

    def test_a_move_to_the_top_of_a_file_with_front_matter(self):
        front = "---\ntitle: x\n---\n\n"
        self.assertEqual(carried(front + "* a\n* b\n* c\n", "- a\n- b\n- c\n", "- c\n- a\n- b\n"),
                         front + "* c\n* a\n* b\n")

    def test_a_unit_added_at_the_top_of_a_file_with_front_matter_is_a_stop(self):
        """R5's rule: what the Doc adds before its first paired unit may be the front matter's own showing."""
        with self.assertRaises(md2gdoc.Conflict) as c:
            carried("---\ntitle: x\n---\n\n* d c\n* d b\n* a c\n", MOVE_LAST, MOVE_NEW)
        self.assertEqual(c.exception.cause, "front matter")


class HeadOfList(unittest.TestCase):
    """Units the Doc puts at the head of a list that follows another block go after the empty line that sets the
    list off, so no empty line is written inside the list (`_write_units`)."""

    def test_the_three_with_an_intro(self):
        intro = "Intro\n\n"
        self.assertEqual(carried(intro + "* d c\n* d b\n* a c\n", intro + MOVE_LAST, intro + MOVE_NEW),
                         intro + "* d c D1b\n* d b\n* d c\n")
        self.assertEqual(carried(intro + MOVE_LAST, intro + MOVE_LAST, intro + MOVE_NEW),
                         intro + "- d c D1b\n- d b\n- d c\n")
        last, new = intro + "1. d c\n2. d b\n3. a c\n", intro + "1. d c D1b\n2. d b\n3. d c\n"
        self.assertEqual(carried(last, last, new), intro + "1. d c D1b\n2. d b\n1. d c\n")

    def test_a_new_item_at_the_head(self):
        self.assertEqual(carried("Intro\n\n  * a\n  * b\n", "Intro\n\n- a\n- b\n", "Intro\n\n- z\n- a\n- b\n"),
                         "Intro\n\n  * z\n  * a\n  * b\n")


FUZZ_WORDS = ("a", "b", "c", "d")


def fuzz_case(r: random.Random):
    """A list of 3 to 5 items of one or two words drawn from four, so lines repeat; one or two Doc edits (change,
    delete, duplicate, move); the file's bullet `*` or `-`, with an intro paragraph or without."""
    items = [" ".join(r.choice(FUZZ_WORDS) for _ in range(r.randint(1, 2))) for _ in range(r.randint(3, 5))]
    new = list(items)
    for _ in range(r.randint(1, 2)):
        edit, k = r.choice(("change", "delete", "duplicate", "move")), r.randrange(len(new))
        if edit == "change":
            word = r.choice(FUZZ_WORDS)
            new[k] = new[k] + " " + word.upper() if r.random() < 0.5 else word + new[k][1:]
        elif edit == "delete" and len(new) > 1:
            new.pop(k)
        elif edit == "duplicate":
            new.insert(k + 1, new[k])
        elif edit == "move":
            x = new.pop(k)
            new.insert(r.randrange(len(new) + 1), x)
    bullet, head = r.choice("*-"), r.choice(("", "Intro\n\n"))
    return (head + "".join(f"{bullet} {x}\n" for x in items), head + "".join(f"- {x}\n" for x in items),
            head + "".join(f"- {x}\n" for x in new), bullet)


def fuzz_fault(file_text: str, last: str, new: str, bullet: str) -> str | None:
    """What is wrong with the carry of one case, or None: a stop is a Conflict, and a carry keeps the file's bullet,
    no empty line inside the list, and reads as the Doc's new export."""
    try:
        got = carried(file_text, last, new)
    except md2gdoc.Conflict:
        return None
    lines = got.split("\n")
    at = [k for k, x in enumerate(lines) if x[:2] in ("* ", "- ", "+ ")]
    if any(lines[k][0] != bullet for k in at):
        return "bullet"
    if at and any(not x.strip() for x in lines[at[0]:at[-1]]):
        return "empty line in the list"
    reading = [[(u["kind"], u["tokens"]) for u in md2gdoc.units(t)[0]] for t in (got, new)]
    return "reading" if reading[0] != reading[1] else None


class Fuzz(unittest.TestCase):
    """A seeded fuzz of the carry on short lists: it finds no fault."""

    SEED, CASES = 66, 1500

    def test_the_fuzz(self):
        r, faults = random.Random(self.SEED), []
        for _ in range(self.CASES):
            case = fuzz_case(r)
            try:
                fault = fuzz_fault(*case)
            except Exception as e:  # noqa: BLE001 - anything but a Conflict is a fault
                fault = type(e).__name__
            if fault:
                faults.append((fault, case[:3]))
        self.assertEqual(faults, [])

    def test_two_lists_and_nested_lists(self):
        """Two lists of different types, touching or apart, and nested lists indented by 2 or 4 spaces with levels
        changed: a carry reads as the Doc's new export, levels included; on the two lists it keeps the file's
        bullet, its `.` or `)`, and its empty lines."""
        r, faults = random.Random(self.SEED), []
        for _ in range(self.CASES // 3):
            case = (two_lists if r.random() < 0.5 else nested_list)(r)
            try:
                fault = lists_fault(*case)
            except Exception as e:  # noqa: BLE001 - anything but a Conflict is a fault
                fault = type(e).__name__
            if fault:
                faults.append((fault, case[:3]))
        self.assertEqual(faults, [])

    def test_units_of_mixed_kinds_added_between_two_blocks(self):
        """Several units added at once, of mixed kinds, between two blocks (`mixed_added`): a carry reads as the
        Doc's new export, and none stops."""
        r, faults = random.Random(self.SEED), []
        for _ in range(self.CASES // 3):
            case = mixed_added(r)
            try:
                got = carried(*case)
                fault = None if [(u["kind"], u["tokens"]) for u in md2gdoc.units(got)[0]] == \
                    [(u["kind"], u["tokens"]) for u in md2gdoc.units(case[2])[0]] else "reading"
            except md2gdoc.Conflict as c:
                fault = "stop: " + c.cause
            except Exception as e:  # noqa: BLE001
                fault = type(e).__name__
            if fault:
                faults.append((fault, case))
        self.assertEqual(faults, [])


def _blocks(seq: list, doc: bool, form: dict) -> str:
    """Blocks as text: ("item", list type, words, start), ("para", words) or ("head", words); items of one type
    side by side are one list, numbered from its first item's start, and every other pair of blocks is apart."""
    out, prev, n = [], None, 0
    for b in seq:
        if b[0] == "item":
            same = prev is not None and prev[0] == "item" and prev[1] == b[1]
            n = n + 1 if same else b[3]
            mark = ("-" if doc else form["bullet"]) if b[1] == "bullet" else f"{n}{'.' if doc else form['delim']}"
            line, sep = f"{mark} {b[2]}", "\n" if same else "\n\n"
        else:
            line, sep = b[1] if b[0] == "para" else "# " + b[1], "\n\n"
        out.append((sep if out else "") + line)
        prev = b
    return "".join(out) + "\n"


def mixed_added(r: random.Random):
    """A list, then a list of the other type, touching or apart, or a paragraph; the Doc adds two or three units at
    once, of mixed kinds (an item of the first list, a paragraph, a heading), after its last item or inside it."""
    ta = r.choice(("bullet", "ordered"))
    tb = "ordered" if ta == "bullet" else "bullet"
    a = [("item", ta, _words(r), 1) for _ in range(r.randint(2, 3))]
    b = [("item", tb, _words(r), r.choice((1, 10))) for _ in range(r.randint(1, 2))] if r.random() < 2 / 3 else \
        [("para", _words(r) + " para.")]
    form = {"bullet": r.choice("*-+"), "delim": r.choice(".)")}
    touch = b[0][0] == "item" and r.random() < 0.5
    added = [r.choice((("item", ta, "new " + _words(r), 1), ("para", "New " + _words(r) + "."),
                       ("head", "New " + _words(r)))) for _ in range(r.randint(2, 3))]
    at = r.choice((len(a), len(a), r.randint(1, len(a))))
    return _blocks(a, False, form) + ("" if touch else "\n") + _blocks(b, False, form), _blocks(a + b, True, form), \
        _blocks(a[:at] + added + a[at:] + b, True, form)


def _list_edit(r: random.Random, items: list, nested: bool) -> list:
    """One or two Doc edits on a list of [words, level]: change, delete, duplicate, move, a new item at the top, and
    on a nested list a level changed; the levels then made a list's."""
    new = [list(x) for x in items]
    for _ in range(r.randint(1, 2)):
        edit, k = r.choice(("change", "delete", "dup", "move", "top") + (("level",) if nested else ())), \
            r.randrange(len(new))
        if edit == "change":
            new[k][0] += " " + r.choice(FUZZ_WORDS).upper()
        elif edit == "delete" and len(new) > 1:
            new.pop(k)
        elif edit == "dup":
            new.insert(k + 1, list(new[k]))
        elif edit == "move" and len(new) > 1:
            x = new.pop(k)
            new.insert(r.randrange(len(new) + 1), x)
        elif edit == "top":
            new.insert(0, ["new " + r.choice(FUZZ_WORDS), 0])
        elif edit == "level":
            new[k][1] = max(0, new[k][1] + r.choice((-1, 1)))
    for k in range(len(new)):
        new[k][1] = min(new[k][1], new[k - 1][1] + 1) if k else 0
    return new


def _words(r: random.Random) -> str:
    return " ".join(r.choice(FUZZ_WORDS) for _ in range(r.randint(1, 2)))


def two_lists(r: random.Random):
    """A bullet list and a numbered one, either first, touching or apart in the file; the Doc's export has them
    apart, with `-` and `.`; one of them edited."""
    a, b = ([[_words(r), 0] for _ in range(r.randint(2, 4))] for _ in range(2))
    bullet, delim, first, touch = r.choice("*-+"), r.choice(".)"), r.random() < 0.5, r.random() < 0.5

    def render(a, b, doc):
        ul = "".join(f"{'-' if doc else bullet} {w}\n" for w, _ in a)
        ol = "".join(f"{k + 1}{'.' if doc else delim} {w}\n" for k, (w, _) in enumerate(b))
        return (ul if first else ol) + ("\n" if doc or not touch else "") + (ol if first else ul)

    na, nb = (_list_edit(r, a, False), b) if r.random() < 0.5 else (a, _list_edit(r, b, False))
    return render(a, b, False), render(a, b, True), render(na, nb, True), {"bullet": bullet, "delim": delim}


def nested_list(r: random.Random):
    """A nested list, its sublists indented by 2 or 4 spaces in the file and by 2 in the Doc's export, with or
    without an intro paragraph; one or two edits, a level changed among them."""
    items = [[_words(r), 0]]
    for _ in range(r.randint(2, 5)):
        items.append([_words(r), r.randint(0, min(items[-1][1] + 1, 2))])
    indent, bullet, head = r.choice((2, 4)), r.choice("*-"), r.choice(("", "Intro\n\n"))

    def render(items, doc):
        return head + "".join(" " * ((2 if doc else indent) * level) + f"{'-' if doc else bullet} {w}\n"
                              for w, level in items)

    return render(items, False), render(items, True), render(_list_edit(r, items, True), True), {}


def lists_fault(file_text: str, last: str, new: str, form: dict) -> str | None:
    try:
        got = carried(file_text, last, new)
    except md2gdoc.Conflict:
        return None
    if [(u["kind"], u["tokens"]) for u in md2gdoc.units(got)[0]] != \
            [(u["kind"], u["tokens"]) for u in md2gdoc.units(new)[0]]:
        return "reading"
    if form:
        marks = [re.match(r"\s*(?:([-*+])|\d+([.)])) ", x) for x in got.split("\n")]
        if any(m and m.group(1) and m.group(1) != form["bullet"] for m in marks):
            return "bullet"
        if any(m and m.group(2) and m.group(2) != form["delim"] for m in marks):
            return "delimiter"
        if got.count("\n\n") != file_text.count("\n\n"):
            return "empty lines"
    return None


class TwoListsAndLevels(unittest.TestCase):
    """A list that follows a list of the other type is another list, so an item the Doc adds at its head joins it
    and not the list before (`_tight`); and a level the Doc changed in a file whose sublists are indented by 4
    spaces, where the Doc's 2 would make the next items children of the changed one, is a stop (the check); units
    added after a list that touches the next are set off from it unless the last is the list's own item."""

    ORDERED, BULLET = "1. gamma\n2. delta\n", "- alpha\n- beta\n"

    def test_a_bullet_list_after_a_numbered_one(self):
        o, b = self.ORDERED, self.BULLET
        self.assertEqual(carried(o + "\n* alpha\n* beta\n", o + "\n" + b, o + "\n- new\n" + b),
                         o + "\n* new\n* alpha\n* beta\n")
        self.assertEqual(carried(o + "* alpha\n* beta\n", o + "\n" + b, o + "\n- new\n" + b),
                         o + "* new\n* alpha\n* beta\n")

    def test_a_numbered_list_after_a_bullet_one(self):
        o, b = self.ORDERED, self.BULLET
        self.assertEqual(carried("* alpha\n* beta\n\n" + o, b + "\n" + o, b + "\n1. new\n2. gamma\n3. delta\n"),
                         "* alpha\n* beta\n\n1. new\n1. gamma\n2. delta\n")
        self.assertEqual(carried("* alpha\n* beta\n" + o, b + "\n" + o, b + "- beta2\n\n" + o),
                         "* alpha\n* beta\n* beta2\n" + o)

    def test_a_level_changed_under_sublists_of_4_spaces_is_a_stop(self):
        with self.assertRaises(md2gdoc.Conflict) as c:
            carried("- eps\n    - beta\n    - gamma\n", "- eps\n  - beta\n  - gamma\n",
                    "- new alpha\n  - eps\n  - beta\n  - gamma\n")
        self.assertEqual(c.exception.cause, "a unit the Doc did not change reads as another kind")
        self.assertEqual(carried("- eps\n  - beta\n  - gamma\n", "- eps\n  - beta\n  - gamma\n",
                                 "- new alpha\n  - eps\n  - beta\n  - gamma\n"),
                         "- new alpha\n  - eps\n  - beta\n  - gamma\n")

    def test_a_level_changed_keeps_the_file_s_bullet(self):
        self.assertEqual(carried("* eps\n  * beta\n* gamma\n", "- eps\n  - beta\n- gamma\n",
                                 "- eps\n  - beta\n  - gamma\n"), "* eps\n  * beta\n  * gamma\n")

    def test_units_of_mixed_kinds_added_after_a_list_that_touches_the_next(self):
        """Units the Doc adds after the last item of a list that touches the list after it, the last of them not an
        item of the first list, are set off from the next list by an empty line (`_write_units`); where the last is
        such an item, it touches the next list as the file's last item did. With `10)` a paragraph touching the next
        list would take it in, so the carry stopped."""
        for first, second, doc1, doc2, new in (("* beta\n* alpha\n", "{}) gamma\n", "- beta\n- alpha\n",
                                                 "{}. gamma\n", "* new"),
                                                ("1) beta\n2) alpha\n", "* gamma\n", "1. beta\n2. alpha\n",
                                                 "- gamma\n", "1) new")):
            for start in ("1", "10"):
                with self.subTest(first=first, start=start):
                    f, s2, d2 = first, second.format(start), doc2.format(start)
                    item = "- new\n" if new[0] == "*" else "3. new\n"
                    self.assertEqual(carried(f + s2, doc1 + "\n" + d2, doc1 + item + "\nNew para.\n\n" + d2),
                                     f + new.replace("1)", "3)") + "\n\nNew para.\n\n" + s2)
                    item = "- new\n" if new[0] == "*" else "1. new\n"
                    self.assertEqual(carried(f + s2, doc1 + "\n" + d2, doc1 + "\nNew para.\n\n" + item + "\n" + d2),
                                     f + "\nNew para.\n\n" + new + "\n" + s2)
        self.assertEqual(carried("Para.\n# H\n", "Para.\n\n# H\n", "Para.\n\n- new\n\n# H\n"),
                         "Para.\n\n- new\n\n# H\n", "an item that joins no list is set off from what touched it")


class KnownGapMixedIndents(unittest.TestCase):
    """A KNOWN GAP, pinned so that a change shows: a list indented by a tab in one line and by spaces in another,
    with a level the Doc changed, is a stop; the confirmation review found commit 484fbff's sync carried it right."""

    def test_a_tab_and_spaces_in_one_list_with_a_level_changed_is_a_stop(self):
        with self.assertRaises(md2gdoc.Conflict) as c:
            carried("+ gamma eps\n\t+ beta alpha\n+ eps\n", "- gamma eps\n  - beta alpha\n- eps\n",
                    "- gamma eps\n  - beta alpha\n  - eps\n  - eps\n")
        self.assertEqual(c.exception.cause, "a changed unit does not read as the change asks: kind")


class ConflictLayout(_Folder):
    """A conflict on rules 2, on the first, a middle or the last of four paragraphs, both sides changed, one
    deleted, or a stop: the blank lines that part a block from its neighbours stand outside its markers
    (`_apart`), so a side kept or a third text in its place reads apart from them; the text ends with its line
    end; the Doc's side kept is no change, even where an empty side leaves two blank lines, or one at the file's
    end (`_spaced_alike`). A KNOWN GAP: a block last in the file whose file's side is empty keeps the blank line
    above inside the Doc's side, so that the file's side kept ends the file with one line end, and a third text there
    must open with its own (`_apart`)."""

    P = ["Alpha para.", "Beta para.", "Gamma para.", "Delta para."]
    DIV = "<div>\nquiet html\n</div>"
    THIRD = "Third words here."

    @staticmethod
    def text(paras) -> str:
        return "\n\n".join(x for x in paras if x is not None) + "\n"

    @staticmethod
    def paras(text: str) -> list[str]:
        return [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]

    def cases(self):
        for k, at in enumerate(("first", "second", "third", "last")):
            def w(v, base=self.P):
                return self.text([v if i == k else x for i, x in enumerate(base)])
            div = [self.DIV if i == k else x for i, x in enumerate(self.P)]
            base, sb, sd, sdn = w(self.P[k]), w(self.DIV), w("quiet html"), w("quiet\n\nhtml")
            yield f"{at}: both changed", w("MINE words."), base, base, w("DOC words.")
            yield f"{at}: the file deleted it", w(None), base, base, w("DOC words.")
            yield f"{at}: the Doc deleted it", w("MINE words."), base, base, w(None)
            yield f"{at}: a stop", sb, sb, sd, sdn
            yield f"{at}: a stop the file deleted", w(None), sb, sd, sdn
            yield f"{at}: a stop the file changed in", w("<div>\nquiet FILE\n</div>", div), sb, sd, sdn
            yield f"{at}: a stop the Doc deleted, the file changed", w("<div>\nquiet FILE\n</div>", div), sb, sd, \
                w(None)

    def answer(self, side: str) -> str:
        block = re.compile(r"<<<<<<< .*?\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n", re.S)
        answered = block.sub(lambda m: {"file": m.group(1), "doc": m.group(2)}.get(side, self.THIRD + "\n"),
                             self.md.read_text(encoding="utf-8"))
        self.assertNotIn("<<<<<<<", answered)
        self.md.write_text(answered, encoding="utf-8")
        return answered

    def test_every_answer_reads_apart(self):
        for name, mine, last, last_doc, doc in self.cases():
            for side in ("file", "doc", "third"):
                with self.subTest(case=name, side=side):
                    self.put(mine, state_b(last, last_doc))
                    drive = ExportDrive(doc)
                    self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
                    marked = self.md.read_text(encoding="utf-8")
                    self.assertTrue(marked.endswith("\n") and not marked.startswith("\n"), marked)
                    upper, lower = re.search(r"<<<<<<< .*?\n(.*?)=======\n(.*?)>>>>>>> ", marked, re.S).groups()
                    answered = self.answer(side)
                    if side == "file" and upper.strip() or side == "doc" and lower.strip():
                        self.assertEqual(answered, mine if side == "file" else doc, "a side kept is its text")
                    calls = len(drive.calls)
                    code, out, err = self.run_cmd(drive, "sync")
                    self.assertEqual((code, err), (0, ""))
                    self.assertEqual(self.md.read_text(encoding="utf-8"), answered)
                    got = self.paras(answered)
                    gap = side == "third" and name.startswith("last") and "file deleted" in name  # the KNOWN GAP
                    if gap:
                        self.assertIn("para.\n" + self.THIRD, answered, "at the end it opens with its own blank")
                    elif side == "third":
                        self.assertIn(self.THIRD, got, "a third text is a paragraph of its own")
                    else:
                        self.assertEqual(got, self.paras(mine if side == "file" else doc))
                    self.assertTrue(gap or all("\n" not in x or x.startswith("<div>") for x in got), got)
                    if "<div>" not in answered and not gap:
                        self.assertEqual(self.paras(drive.text), got, "the Doc reads as the file")
                    if side == "doc":
                        self.assertEqual([c for c in drive.calls[calls:] if c in WRITES], [], "no change")
                    self.again_quiet(drive)

    def test_an_empty_side_kept_then_pull(self):
        """The Doc's side kept where it is empty leaves two blank lines, which read as the Doc's text: pull is in
        sync, writes nothing and clears the conflict."""
        base = self.text(self.P)
        self.put(self.text(self.P[:1] + ["MINE words."] + self.P[2:]), state_b(base, base))
        drive = ExportDrive(self.text(self.P[:1] + self.P[2:]))
        self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
        answered = self.answer("doc")
        self.assertTrue(md2gdoc._spaced_alike(answered, drive.text), answered)
        calls = len(drive.calls)
        self.assertEqual(self.run_cmd(drive, "pull")[::2], (0, ""))
        self.assertEqual(self.md.read_text(encoding="utf-8"), answered)
        self.assertNotIn("pending", json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8")))
        self.assertEqual([c for c in drive.calls[calls:] if c in WRITES], [])
        self.again_quiet(drive)

    def test_a_blank_line_added_inside_a_unit_while_a_conflict_waits_is_sent(self):
        """A unit whose reading drops blank lines, an HTML block, a code block or the front matter, given one more
        while a conflict waits: a change, not the Doc's text spaced otherwise (`_spaced_alike`), so it is synced."""
        for name, was, now in (("pre", "<pre>\nx\n\ny\n</pre>", "<pre>\nx\n\n\ny\n</pre>"),
                               ("script", "<script>\nx\n\ny\n</script>", "<script>\nx\n\n\ny\n</script>"),
                               ("comment", "<!--\nx\n\ny\n-->", "<!--\nx\n\n\ny\n-->"),
                               ("front", "---\nk: |\n  a\n\n  b\n---", "---\nk: |\n  a\n\n\n  b\n---"),
                               ("code", "```\nx\n\ny\n```", "```\nx\n\n\ny\n```")):
            with self.subTest(unit=name):
                def w(v):
                    return self.text([was, "Alpha para.", v] if name == "front" else ["Alpha para.", v, was])
                self.put(w("B MINE."), state_b(w("Beta para."), w("Beta para.")))
                drive = ExportDrive(w("B DOC."))
                self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
                answered = self.answer("doc")
                self.assertEqual(answered, w("B DOC."))
                self.md.write_text(answered.replace(was, now), encoding="utf-8")
                self.assertFalse(md2gdoc._spaced_alike(answered.replace(was, now), answered))
                calls = len(drive.calls)
                code, out, err = self.run_cmd(drive, "sync")
                self.assertEqual(code, 0, err)
                self.assertNotIn("in sync", out)
                state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
                self.assertEqual(state["local"], answered.replace(was, now))
                self.assertNotIn("pending", state)
                if name in ("pre", "script"):
                    self.assertIn("x\n\n\ny", drive.text)
                if name in ("pre", "script", "code"):  # what the Doc holds of the unit
                    self.assertTrue([c for c in drive.calls[calls:] if c in WRITES])
                self.again_quiet(drive)

    def test_spaced_alike_compares_each_unit_s_lines(self):
        """Blank lines between units, and at the text's start or end, are spacing; inside a unit, or where they
        part one unit into two, or turn a table row into a paragraph, they are a change."""
        base = self.text(self.P)
        self.assertTrue(md2gdoc._spaced_alike("\n" + base.replace("\n\n", "\n\n\n") + "\n", base))
        self.assertFalse(md2gdoc._spaced_alike(base, base))
        self.assertFalse(md2gdoc._spaced_alike("```\nx\n\n\ny\n```\n", "```\nx\n\ny\n```\n"))
        self.assertFalse(md2gdoc._spaced_alike("Alpha\n\nBeta\n", "Alpha\nBeta\n"))
        self.assertFalse(md2gdoc._spaced_alike("| a |\n| --- |\n\n| 1 |\n", "| a |\n| --- |\n| 1 |\n"))

    def test_the_three_answers_at_the_last_unit_with_each_side_empty(self):
        """Each answer ends the file with one line end, or with a blank line more that reads as the Doc's text and
        that the sync after it does not send. The KNOWN GAP: where the file's side is empty, a third text joins the
        paragraph above unless it opens with its own blank line."""
        base = self.text(self.P)
        for empty, mine, doc in (("file", self.text(self.P[:3]), self.text(self.P[:3] + ["DOC words."])),
                                 ("doc", self.text(self.P[:3] + ["MINE words."]), self.text(self.P[:3]))):
            for side in ("file", "doc", "third"):
                with self.subTest(empty=empty, side=side):
                    self.put(mine, state_b(base, base))
                    drive = ExportDrive(doc)
                    self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
                    answered = self.answer(side)
                    calls = len(drive.calls)
                    self.assertEqual(self.run_cmd(drive, "sync")[::2], (0, ""))
                    self.assertEqual(self.md.read_text(encoding="utf-8"), answered)
                    writes = [c for c in drive.calls[calls:] if c in WRITES]
                    if answered.endswith("\n\n"):
                        self.assertEqual((empty, side, writes), ("doc", "doc", []))
                        self.assertTrue(md2gdoc._spaced_alike(answered, doc))
                    else:
                        self.assertTrue(answered.endswith("\n"), answered)
                    if side == "third" and empty == "file":
                        self.assertTrue(answered.endswith("Gamma para.\n" + self.THIRD + "\n"), answered)
                    elif side == "third":
                        self.assertEqual(self.paras(answered), self.P[:3] + [self.THIRD])
                    self.again_quiet(drive)

    def test_a_conflict_on_the_last_unit_ends_with_its_line_end(self):
        base, doc = self.text(self.P), self.text(self.P[:3] + ["DOC words."])
        self.put(self.text(self.P[:3]), state_b(base, base))
        self.assertEqual(self.run_cmd(ExportDrive(doc), "sync")[0], md2gdoc.EXIT_CONFLICT)
        self.assertEqual(self.md.read_text(encoding="utf-8"), "Alpha para.\n\nBeta para.\n\nGamma para.\n"
                         f"<<<<<<< {md2gdoc.OURS}\n=======\n\nDOC words.\n>>>>>>> {md2gdoc.THEIRS}\n")
        marked = self.md.read_text(encoding="utf-8")
        self.assertEqual(self.answer("doc"), doc)
        self.md.write_text(marked, encoding="utf-8")
        self.assertEqual(self.answer("file"), self.text(self.P[:3]))

    def test_a_stop_on_the_first_unit_the_doc_deleted(self):
        """The file's side kept is the file's text, no empty line before it; the Doc's side kept leaves one at the
        file's start, which reads as the Doc's text and is no change."""
        mine, sb = self.text(["<div>\nquiet FILE\n</div>"] + self.P[1:]), self.text([self.DIV] + self.P[1:])
        self.put(mine, state_b(sb, self.text(["quiet html"] + self.P[1:])))
        drive = ExportDrive(self.text(self.P[1:]))
        self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
        self.assertEqual(self.md.read_text(encoding="utf-8"), f"<<<<<<< {md2gdoc.OURS}\n<div>\nquiet FILE\n</div>\n"
                         f"=======\n>>>>>>> {md2gdoc.THEIRS}: {md2gdoc.HTML}\n\n" + self.text(self.P[1:]))
        marked = self.md.read_text(encoding="utf-8")
        self.assertEqual(self.answer("file"), mine)
        self.md.write_text(marked, encoding="utf-8")
        self.assertEqual(self.answer("doc"), "\n" + self.text(self.P[1:]))

    def test_the_doc_s_side_kept_where_the_file_deleted_a_stop(self):
        """`_with_stops` puts back the blank line the file deleted with the stretch (`_kept_apart`), so the Doc's
        side, two units, kept is never joined to the paragraph after it."""
        for k in (0, 2):
            with self.subTest(k=k):
                def w(v):
                    return self.text([v if i == k else x for i, x in enumerate(self.P)])
                self.put(w(None), state_b(w(self.DIV), w("quiet html")))
                self.assertEqual(self.run_cmd(ExportDrive(w("quiet\n\nhtml")), "sync")[0], md2gdoc.EXIT_CONFLICT)
                self.assertEqual(self.paras(self.answer("doc")), self.paras(w("quiet\n\nhtml")))


# ---- With the simulation's libraries

def libraries() -> bool:
    try:
        import markdown_it  # noqa: F401
        import mistune  # noqa: F401
    except ImportError:
        return False
    return True


def simulation():
    import carry
    import judge
    import sim
    return sim, carry, judge


def sim_table() -> dict:
    """The table, from the simulation alone: its rows and its outcomes (sim.py's `one`, judge included), and for
    each plant the edits its own planted carry changes."""
    sim, carry, _ = simulation()
    record = sim.load()
    rows = [(cid, eid, f, s, n) for cid, _, eid, _, f, s, n in sim.edits(record)]
    rows += sim.made_rows(record)
    rows += sim.part_pilot([])[0]
    out = []
    for row in rows:
        got = sim.one(*row[2:])
        marked = got[4].marked if got[2] is None and got[4] is not None else got[2]
        out.append(entry(row, (got[0], got[1], marked, got[3])))
    bites = {}
    for name in plants.PLANTS:
        module = plants.planted(name)
        changed = [k for k, row in enumerate(rows) if entry(row, plant_outcome(module, row)) != out[k]]
        bites[name.split()[0]] = {"changed": len(changed), "first": changed[:3]}
    return {"made_by": "tests/test_release_b.py --write, from tests/roundtrip/design/ (markdown-it-py 4.3.0, "
                       "mistune 3.4.0)", "rows": out, "plants": bites}


def write_reference() -> None:
    REFERENCE.write_text(json.dumps(sim_table(), ensure_ascii=False, indent=0) + "\n", encoding="utf-8")


class OneCarry(unittest.TestCase):
    """The carry is one text in two files: every function of the simulation's carry.py is in md2gdoc.py word for
    word, bar the product's renames. A repair made in one file alone fails here."""

    RENAMES = ((r"\bmarks\(", "lead_marks("), (r"\bUNCHECKED\b", "UNCHECKED_STEP"), (r"\b_write\(", "_write_units("))

    @staticmethod
    def functions(path: Path) -> dict:
        import ast
        text = path.read_text(encoding="utf-8")
        return {n.name: ast.get_source_segment(text, n) for n in ast.parse(text).body
                if isinstance(n, ast.FunctionDef)}

    def test_every_function_of_the_simulation_s_carry_is_the_product_s(self):
        sim = self.functions(ROOT / "tests" / "roundtrip" / "design" / "carry.py")
        product = self.functions(ROOT / "md2gdoc.py")
        self.assertGreater(len(sim), 30)
        for name, text in sim.items():
            for old, to in self.RENAMES:
                text = re.sub(old, to, text)
            renamed = re.match(r"def (\w+)", text).group(1)
            with self.subTest(function=name):
                self.assertEqual(product.get(renamed), text)


@unittest.skipUnless(libraries(), "markdown-it-py and mistune are not installed: run with uv, as the docstring says")
class WithTheLibraries(unittest.TestCase):
    def test_the_table_is_the_simulation_s_own_output_today(self):
        self.assertEqual(sim_table(), stored())

    def test_md2gdoc_parses_as_markdown_it_on_every_text(self):
        from markdown_it import MarkdownIt
        md = MarkdownIt("commonmark").enable("table").enable("strikethrough")

        def sig(tokens):
            return [(t.type, t.tag, list(t.map) if t.map else None, t.content, t.info if t.type == "fence" else "",
                     None if t.children is None else [(c.type, c.content, c.attrGet("href") if c.type == "link_open"
                                                       else None) for c in t.children]) for t in tokens]

        texts = set()

        def walk(node):
            if isinstance(node, dict):
                if isinstance(node.get("text"), str):
                    texts.add(node["text"])
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)

        walk(T.RECORDS)
        for p in sorted(PILOT.glob("row-[0-9][0-9].json")):
            walk(store.unpack(json.loads(p.read_text()), share=True))
        for row in product_rows():
            got = outcome(md2gdoc, *row[2:])
            if got[2] is not None:
                texts.add(got[2])
        differ = [t[:80] for t in sorted(texts) if sig(md.parse(t)) != sig(md2gdoc.md_parse(t))]
        self.assertEqual(differ, [])
        self.assertGreater(len(texts), 18000)

    def test_the_judge_finds_no_carry_of_md2gdoc_s_wrong(self):
        _, _, judge = simulation()
        wrong = []
        for row in product_rows():
            got = outcome(md2gdoc, *row[2:])
            if got[0] in ("clean", "unchanged") and judge.wrong(*row[2:], got[2]):
                wrong.append((row[0], row[1]))
        self.assertEqual(wrong, [])

    def test_each_plant_in_md2gdoc_does_what_it_does_in_the_simulation(self):
        """A plant put into md2gdoc's carry gives, edit for edit, what the same plant gives in the simulation's."""
        rows = product_rows()
        sample = range(len(rows)) if EVERYTHING else random.Random(66).sample(range(len(rows)), 60)
        for name in plants.PLANTS:
            with self.subTest(plant=name):
                ours, theirs = planted(name), plants.planted(name)
                self.assertEqual([entry(rows[k], plant_outcome(ours, rows[k])) for k in sample],
                                 [entry(rows[k], plant_outcome(theirs, rows[k])) for k in sample])


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        write_reference()
        print(f"wrote {REFERENCE}")
    else:
        unittest.main()
