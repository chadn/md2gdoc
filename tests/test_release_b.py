"""Release B of PD-005, part 1, offline: the reading side, ported from the design's simulation into md2gdoc.py; the
writer of part 2 is held by tests/test_writer.py, on the model of a Doc of tests/test_docmodel.py.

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
- `Commands`, `FixedPoint`, `PilotChains`, `Answers`, `PullForce`, `ConflictLayout`: a state file of rules 2, made
  by the test as `init` or a take-over leaves one, through `sync`, `pull`, `push` and `status`; a conflict answered
  each of three ways, and where its blank lines stand; `pull --force`. The fake Drive (`ExportDrive`) holds the Doc
  as the model of tests/test_docmodel.py where the model can make one of its text, so a file's change goes to it by
  R6's writer (part 2); where it cannot, by the announced whole replace, which `announced` takes out of stderr.
- `TakeOver`: md2gdoc.TAKE_OVER on, since stage 3c: `init` makes a state of rules 2, a state of rules 1 is taken
  over by a `sync` or `push`, at once where the Doc reads as its snapshot, else once release A's paths end in sync,
  and `take_over` itself; `SwitchedOn`, every command and its options
  on a state of each kind; `TakeOverTurnedAround`: the record's tool layer through release A's `init`, the
  take-over's whole replace and a Doc edit, which part 1's KNOWN GAP pinned worse than 0.1.0 and now syncs as
  PD-005's carry is measured to; `TakeOverKeepsTheMd`, the take-over made at once from the md as written where the
  Doc reads as its snapshot (PT-085); `TakeOverCutShort`, a take-over cut at each of its steps and finished by the next
  run; `SwitchReview`, the Docs API off at `init`, what rules 2 refuse, and the take-over named by a dry run and
  `status`.
- Two KNOWN GAPS of the reading side, pinned so that a change of either shows: `KnownGapMixedIndents`, a list
  indented by a tab and by spaces with a level changed is a stop; and in `ConflictLayout`, a third text written in
  place of a conflict last in the file, whose file's side is empty, joins the paragraph above.
- `MovedToTheTop`, `HeadOfList`, `TwoListsAndLevels` and `Fuzz`: a unit added or moved to the top of a list keeps
  the file's form, with no empty line inside the list; units added after a list keep it apart from the next block;
  two lists of different types and nested lists; and seeded fuzzes of short lists, of two lists and nested ones, and
  of units of mixed kinds added between two blocks.
- `BothAdded` and `BothSidesFuzz`: units both sides added at one place, kept apart or a conflict, never joined
  (`merge_b`); and a seeded fuzz of `sync` with both sides changed, a word changed, a unit added, deleted or moved
  on each, at one place or two: exit 0 only where the file holds both changes, nothing joined, the next sync quiet.
  `Joins`: after any merge every unit is one of the three texts' or the merge of changes inside one unit of the
  base, else a conflict; `MixedBothSidesFuzz`, a second both-sides fuzz of another generator, units of every kind,
  CRLF line ends and none at the end; run as `python3 tests/test_release_b.py --mixed SEED...`, 5,000 trials a
  seed. Both fuzzes hold `sides_fault` too: every change of each side is in the result or in a conflict whose sides
  are true. `InUnitFuzz`, the third, edits of both sides inside one unit (`--in-unit SEED...`); all three hold
  `merge_fault`, the merge's invariants I1 to I5 read with no pairing of units, and `id_fault`, the same read by
  ids each generated unit keeps through every edit and move, so a unit moved and edited is one; `BreakerFuzz`, the
  fourth, the review's own generator (`--breaker SEED...`). `SixthRepair` to `TwentiethRepair`: each repair's inputs,
  one test per item (no eleventh, no fourteenth). The merge's and the carry's own KNOWN GAPS: `KnownGapNearMoves`,
  `KnownGapJoinDoubled`, `KnownGapCarry`.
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

import collections
import contextlib
import hashlib
import io
import json
import os
import random
import re
import shlex
import shutil
import subprocess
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
import test_docmodel as D  # noqa: E402
import test_roundtrip as T  # noqa: E402

UPGRADED = r"(?m)^upgraded .* to md2gdoc 0\.2\.0's way of syncing: "  # the line of an upgrade made (PT-087)

md2gdoc.READ_GAP = 0
REFERENCE = ROOT / "tests" / "test_release_b_reference.json"
EVERYTHING = bool(os.environ.get("MD2GDOC_ROUNDTRIP_ALL"))
# the known gaps of the both-sides fuzzes, by name (`near_gap`): each a flaw of place alone, every line there once
# (the twelfth repair: P1, a near move read as a delete and an add against the other side's delete, and the near
# pairing of two units' lines in `_hunks`, were counts, a delete undone, and are conflicts now)
NEAR_GAPS = ("P4: the place of a unit moved and edited", "P5: the place of a unit moved, read otherwise by each side",
             "the carry writes a list the Doc joined apart")
CLASSES = ("clean", "unchanged", "conflict", "by design", "WRONG")


class Fault(str):
    """An oracle's fault: its text, and its class (`kind`), which `near_gap` reads, never the text: "order" (two
    lines or ids in an order no side made, a flaw of place), "cut" (a unit cut by the file's side kept), and the
    others, each content or form wrong: "count" (a line or an id lost, doubled, a delete or a change undone),
    "conflict" (a conflict's side not that side's own lines), "marker", "join", "exit", "quiet", "error". `all`
    holds every fault the oracle found, this one first (the twelfth repair: no fault hides behind another); `names`
    the lines or ids an order fault names."""

    kind: str
    all: list
    names: tuple

    def __new__(cls, text: str, kind: str = "error", names: tuple = ()):  # the default: as `pickle` makes one
        made = super().__new__(cls, text)
        made.kind, made.all, made.names = kind, [made], tuple(names)
        return made


PLACE = {"order"}  # the classes a known gap may be of; "cut" only as the carry's own writing (`near_gap`)


def worst(*faults) -> Fault | None:
    """The faults found, as one: a fault of another class than place first, with every fault in `all`; None for
    none."""
    every = [x if isinstance(x, Fault) else Fault(x, "error") for f in faults if f for x in getattr(f, "all", [f])]
    if not every:
        return None
    every.sort(key=lambda f: f.kind in PLACE)
    first = Fault(every[0], every[0].kind)
    first.__dict__.update({k: v for k, v in every[0].__dict__.items() if k != "all"})
    first.all = [first] + every[1:]
    return first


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
    """A Doc that is its export: `text` is what `files.export` gives until a write. Its `documents.get` is the model
    of a Doc (tests/test_docmodel.py) made from that text, where the model can make one that reads as it; then the
    writer's requests are applied to the model and the export is the model's after them, as Google's would be. Where
    it cannot (HTML, front matter), the `documents.get` holds no paragraph, the writer finds no place for its requests
    and writes by the announced whole replace, `files.update`, and the export is then the markdown sent, not what
    Google's import would make of it. Enough for what is held here, what the tool stores and reads back."""

    def __init__(self, export: str):
        self.text, self.revision, self.calls = export, 1, []
        self.model, self.modelled = None, None

    def _doc(self):
        if self.modelled != self.text:
            self.model, self.modelled = D.Doc.parse(self.text, exact=False), self.text
            if self.model is not None and not D.reads_as(self.model.export(), self.text):
                self.model = None  # a model that does not read as the text would be a Doc of another text
            if self.model is not None:
                self.model.revision = self.revision
        return self.model

    def export(self, doc_id):
        self.calls.append("export")
        return self.text

    def get_doc(self, doc_id, comments=False):
        self.calls.append("get_doc")
        doc = self._doc()
        body = doc.get()["body"] if doc is not None and not comments else {"content": []}
        if comments:
            return {"tabs": [{"documentTab": {"body": body, "commentAnchors": {}}}], "comments": []}
        out = doc.get() if doc is not None else {"body": body}
        out["revisionId"] = f"rev-{self.revision}"
        return out

    def version(self, doc_id):
        return self.revision

    def update(self, doc_id, markdown):
        self.calls.append("update")
        self.text, self.revision = markdown, self.revision + 1
        return self.revision

    def batch_update(self, doc_id, requests, revision_id=None):
        self.calls.append("batch_update")
        doc = self._doc()
        if doc is not None:
            doc.apply(requests)
            self.text = self.modelled = doc.export() + "\n"
        self.revision += 1
        return {"writeControl": {"requiredRevisionId": f"rev-{self.revision}"}}


WRITES = ("update", "batch_update", "create")


def announced(err: str) -> str:
    """stderr with the writer's announcement of a whole replace taken out (PD-005, R6: each whole replace but a run
    given --replace is said before it is sent): a fake whose Doc the model cannot make, or a change with no measured
    way, writes by it."""
    return "".join(line for line in err.splitlines(True) if not line.startswith("a whole replace of the Doc: "))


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

    def sync_written(self, drive, *more) -> tuple[int, str, str]:
        """`sync` where its write is what PD-006 refuses while no recorded or live case proves the block rewrite (a Doc
        the model cannot make, an HTML block, a change no request writes in place): that refusal held to write
        nothing, then the one way out it names, `sync --replace`, which sends the file as written, as the announced
        whole replace did before PD-006; `replaced` says whether it did, and `refusal` holds what the refusal said.
        For a test of the merge, not the writer."""
        before, calls = self.files(), len(drive.calls)
        code, out, err = self.run_cmd(drive, "sync", *more)
        self.replaced = code == md2gdoc.EXIT_MOVED and md2gdoc.BLOCK_REFUSED in err
        self.refusal = err if self.replaced else ""
        if not self.replaced:
            return code, out, err
        self.assertEqual((self.files(), [c for c in drive.calls[calls:] if c in WRITES]), (before, []), err)
        return self.run_cmd(drive, "sync", "--replace", *more)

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
    after it nothing. A case whose own file holds a control character, CB-567, is R9's refusal (PT-088): `sync` and
    `push` refused, `pull` exit 0, and the sync after either refused, nothing written (`refused`)."""

    def check(self, rows, commands) -> dict:
        ran, self.refused = {}, []
        for cid, eid, file_text, last, new in rows:
            for command in commands:
                with self.subTest(case=cid, edit=eid, command=command):
                    state = state_b(T.RECORDS[cid]["input"]["text"], last)
                    self.put(file_text, state)
                    drive = ExportDrive(new)
                    code, _, err = self.run_cmd(drive, command)
                    ran[code] = ran.get(code, 0) + 1
                    if md2gdoc.CONTROL.search(file_text):  # of the case's own input: R9 refuses it (PT-088)
                        self.assertEqual(code, 0 if command == "pull" else md2gdoc.EXIT_MOVED, err)
                        before, calls = self.files(), len(drive.calls)
                        code, _, err = self.run_cmd(drive, "sync")
                        self.assertEqual((code, self.files(), drive.calls[calls:]), (md2gdoc.EXIT_MOVED, before, []))
                        self.assertIn("holds a control character", err)
                        self.refused.append((cid, eid, command))
                        continue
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

    def refusals(self, rows, commands, every) -> None:
        """The rows R9 refused: those of a file that holds a control character, all of them CB-567's, as named."""
        want = [(cid, eid, c) for cid, eid, f, _, _ in rows if md2gdoc.CONTROL.search(f) for c in commands]
        self.assertEqual(self.refused, want)
        self.assertEqual({cid for cid, _, _ in want}, {"CB-567"} if want else set())
        if EVERYTHING:
            self.assertEqual(want, [("CB-567", eid, c) for eid in every for c in commands])

    def test_after_a_doc_edit(self):
        rows = chosen(list(doc_rows(T.RECORDS)), 120)
        ran = self.check(rows, ("sync", "pull"))
        self.assertGreater(ran.get(0, 0), 0)
        self.refusals(rows, ("sync", "pull"), ("D01", "D03"))

    def test_after_a_file_edit(self):
        rows = chosen(list(file_rows(T.RECORDS)), 120)
        ran = self.check(rows, ("sync", "push"))
        self.assertGreater(ran.get(0, 0), 0)
        self.refusals(rows, ("sync", "push"), ("F01", "F03"))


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

    def test_the_file_changed_alone_is_written_to_the_doc_by_the_writer_s_requests(self):
        self.put(TL.replace("Gamma", "Delta"), state_b(TL, TL_DOC))
        drive = ExportDrive(TL_DOC)
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("by 2 requests", out)  # R6: the word's delete and insert at one index
        self.assertEqual([c for c in drive.calls if c in WRITES], ["batch_update"])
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
        self.assertIn("batch_update", drive.calls)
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
        """The one whole stop (PD-005, R5), refused with exit 3 as every refusal is (the thirteenth repair: the
        twelfth's exit 2 is a conflict's or markers'), nothing written, naming both ways out."""
        self.put(TL, state_b(TL, TL_DOC))
        drive, before = ExportDrive(""), self.files()
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual(code, md2gdoc.EXIT_MOVED)
        self.assertIn("nothing written", err)
        self.assertIn("pull --force", err)
        self.assertIn("sync --replace", err)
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
        get = drive.get_doc

        def moved(doc_id, comments=False):  # after the write, a read whose revision the write's reply does not name
            out = get(doc_id, comments)
            if "batch_update" in drive.calls:
                out["revisionId"] = "rev-other"
            return out

        drive.get_doc = moved
        before = md2gdoc.state_path(self.md).read_bytes()
        code, out, err = self.run_cmd(drive, "sync")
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


class ControlCharacters(_Folder):
    """PD-005, R9 (PT-088): an md that holds U+0000 or any other character below U+0020 but tab, LF and CR is refused
    by every command that sends its text to Google, before any call, exit 3, nothing written on either side; the
    refusal names the file, the line and the character, and prints a command that removes them, which is run here."""

    HELD = TL.replace("Some prose here.", "Some\x0bprose here.").replace("End.", "End\x1b.")  # lines 3 and 9

    def setUp(self):
        super().setUp()
        self.made = []  # each Drive the command asked for: none, for a refusal
        env = mock.patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": str(Path(self.tmp.name) / "cfg")})
        env.start()
        self.addCleanup(env.stop)

    def run_at(self, drive, *argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()

        def made(account, scope, login=True):
            self.made.append(argv[0])
            return drive

        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = md2gdoc.main([*argv[:1], str(self.md), *argv[1:]], drive=made)
        return code, out.getvalue(), err.getvalue()

    def refused(self, *argv, held=None) -> dict:
        """Run the command with --json: refused before any call, no file and no state file changed; its object."""
        before = {p: p.read_bytes() for p in Path(self.tmp.name).iterdir() if p.is_file()}
        drive = ExportDrive(TL_DOC)
        code, out, err = self.run_at(drive, *argv, "--json")
        obj = json.loads(out)
        self.assertEqual((code, obj["reason"], obj["exit"], err), (md2gdoc.EXIT_MOVED, "refused_control_chars", 3, ""))
        self.assertEqual((self.made, drive.calls), ([], []), argv)
        self.assertEqual({p: p.read_bytes() for p in Path(self.tmp.name).iterdir() if p.is_file()}, before, argv)
        return obj

    def test_sync_push_and_auto_run_are_refused_before_any_call_with_the_line_named(self):
        self.put(self.HELD, state_b(TL, TL_DOC))
        for argv in (["sync"], ["push"], ["sync", "--dry-run"], ["sync", "--replace"], ["push", "--edits-only"],
                     ["auto", "--run"]):
            obj = self.refused(*argv)
            self.assertEqual(obj["control"], [{"file": str(self.md), "character": "U+000B", "lines": [3, 9],
                                               "count": 2}])
            verb = "sync" if argv[0] == "auto" else argv[0]
            self.assertEqual(obj["message"], (
                f"{verb} refused: {self.md} holds a control character on lines 3 and 9, the first U+000B; Google's "
                f"import drops such a character or makes it a line break, so nothing was sent and nothing written\n"
                f"to remove them, a vertical tab or form feed becoming a space and tab, LF and CR kept, changing the "
                f"file in place, run: {obj['clean']}"))
        log = md2gdoc.profile_dir(None) / md2gdoc.AUTO_LOG
        self.assertEqual(json.loads(log.read_text(encoding="utf-8").splitlines()[-1])["reason"],
                         "refused_control_chars")  # the unattended run says it in the log, as every result

    def test_prose_names_the_lines_on_stderr_the_first_few(self):
        self.put(TL.replace("End.", "E\x00nd."), state_b(TL, TL_DOC))
        code, out, err = self.run_at(ExportDrive(TL_DOC), "sync")
        self.assertEqual((code, out, self.made), (md2gdoc.EXIT_MOVED, "", []))
        self.assertIn(f"sync refused: {self.md} holds a control character on line 9, U+0000; Google's", err)
        self.put("".join(f"Line\x01 {n}.\n\n" for n in range(1, 9)), state_b(TL, TL_DOC))
        code, out, err = self.run_at(ExportDrive(TL_DOC), "push")
        self.assertIn(f"{self.md} holds a control character on lines 1, 3, 5, 7, 9 and 3 more, the first U+0001;", err)

    def test_status_says_the_next_sync_is_refused(self):
        self.put(self.HELD, state_b(self.HELD, TL_DOC))
        code, out, err = self.run_at(ExportDrive(TL_DOC), "status", "--json")
        obj = json.loads(out)
        self.assertEqual((code, obj["reason"], obj["control"][0]["lines"]), (0, "status", [3, 9]))
        self.assertIn(f"the next sync or push is refused: {self.md} holds a control character on lines 3 and 9",
                      obj["message"])  # the parsed value: JSON escapes a Windows path's backslashes in the raw text

    def test_init_is_refused_and_makes_no_doc_and_no_state_file(self):
        self.md.write_text(TL.replace("Alpha", "Al\x0cpha"), encoding="utf-8")
        obj = self.refused("init")
        self.assertEqual(obj["control"][0]["character"], "U+000C")
        self.assertFalse(md2gdoc.state_path(self.md).exists())

    def test_a_group_names_each_file_that_holds_one(self):
        other, third = Path(self.tmp.name) / "notes.md", Path(self.tmp.name) / "more.md"
        self.md.write_text(TL, encoding="utf-8")
        other.write_text("# Notes\n\nOne.\n\nTwo\x07 three.\n", encoding="utf-8")
        third.write_text("# More\n\nFine.\n", encoding="utf-8")
        obj = self.refused("init", str(other), str(third))
        self.assertEqual(obj["control"], [{"file": str(other), "character": "U+0007", "lines": [5], "count": 1}])
        self.assertIn(f"init refused: {other} holds a control character on line 5, U+0007; Google's", obj["message"])
        self.assertEqual(obj["clean"], md2gdoc.clean_command([other]))
        state = {**state_b(TL, TL_DOC), "files": ["notes.md", "more.md"]}
        self.put(TL.replace("End.", "End\x1f."), state)
        obj = self.refused("sync")
        self.assertEqual([(x["file"], x["character"]) for x in obj["control"]],
                         [(str(self.md), "U+001F"), (str(other), "U+0007")])
        self.assertIn("changing each in place", obj["message"])

    def test_a_tab_lf_and_cr_are_not_refused(self):
        mine = TL.replace("Some prose", "Some\tprose").replace("\n", "\r\n").replace("End.\r\n", "End.\r")
        self.put(mine, state_b(TL.replace("Some prose", "Some\tprose"), TL_DOC.replace("Some prose", "Some\tprose")))
        code, out, err = self.run_at(ExportDrive(TL_DOC.replace("Some prose", "Some\tprose")), "sync")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("in sync", out)

    def test_pull_and_status_send_no_text_of_the_md_and_are_not_refused(self):
        self.put(self.HELD, state_b(self.HELD, TL_DOC))
        for argv in (["status"], ["pull"]):
            code, out, err = self.run_at(ExportDrive(TL_DOC), *argv)
            self.assertEqual((code, err), (0, ""), argv)

    def runnable(self) -> None:
        if not (os.name == "nt" or shutil.which("perl")):
            self.skipTest("no perl on PATH to run the printed command")

    def test_the_printed_command_removes_them_and_nothing_else_then_the_md_syncs(self):
        self.runnable()
        held = TL.replace("Some prose", "So\x00me\x0bprose\x0c").replace("End.", "\x1bEnd.\tok")
        self.md.write_bytes(held.replace("\n", "\r\n").encode("utf-8"))
        mine = TL.replace("Some prose", "Some prose ").replace("End.", "End.\tok")
        state = state_b(mine, TL_DOC.replace("Some prose", "Some prose ").replace("End.", "End.\tok"))
        md2gdoc.state_path(self.md).write_text(json.dumps(state), encoding="utf-8")
        obj = self.refused("sync")
        self.assertEqual(obj["control"][0], {"file": str(self.md), "character": "U+0000", "lines": [3, 9], "count": 2})
        done = subprocess.run(obj["clean"], shell=True, capture_output=True, text=True, cwd=self.tmp.name)
        self.assertEqual((done.returncode, done.stderr), (0, ""), obj["clean"])
        self.assertEqual(self.md.read_bytes(), mine.replace("\n", "\r\n").encode("utf-8"))  # U+000B, U+000C a space
        code, out, err = self.run_at(ExportDrive(state["snapshot"]), "sync")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("in sync", out)

    def test_the_printed_command_quotes_a_path_for_the_shell(self):
        odd = Path(self.tmp.name) / "it's a file & more.md"
        dash = Path("-dash.md")
        command = md2gdoc.clean_command([odd, self.md, dash])
        if os.name == "nt":
            def quoted(p):
                return f'"{p}"' if re.search(r'[\s&()^|<>"]', str(p)) else str(p)
            self.assertEqual(command, f'{quoted(sys.executable)} -c "{md2gdoc.CLEAN_PYTHON}" "{odd}" '
                                      f'{quoted(self.md)} -dash.md')
        else:
            self.assertEqual(shlex.split(command), ["perl", "-pi", "-e",
                                                    "tr/\\x0b\\x0c/  /; tr/\\x00-\\x08\\x0e-\\x1f//d",
                                                    str(odd), str(self.md), "./-dash.md"])
        self.runnable()
        odd.write_bytes(b"a\x01b\r\n")
        self.md.write_bytes(b"a\x0bb c\x0cd\x00\x7f\n")  # U+007F is not below U+0020: kept
        (Path(self.tmp.name) / dash).write_bytes(b"x\x1by\n")
        done = subprocess.run(command, shell=True, capture_output=True, text=True, cwd=self.tmp.name)
        self.assertEqual((done.returncode, done.stderr), (0, ""), command)
        self.assertEqual((odd.read_bytes(), self.md.read_bytes(), (Path(self.tmp.name) / dash).read_bytes()),
                         (b"ab\r\n", b"a b c d\x7f\n", b"xy\n"))


def paragraphs(get: dict):
    """Every paragraph of a `documents.get`, those of its tables' cells too."""
    def walk(content):
        for el in content:
            if "paragraph" in el:
                yield el["paragraph"]
            for row in el.get("table", {}).get("tableRows", []):
                for cell in row["tableCells"]:
                    yield from walk(cell["content"])
    return walk(get["body"]["content"])


class AttachDrive(ExportDrive):
    """An ExportDrive that `init --doc` can attach, which looks the Doc up; each payload sent kept in `sent`."""

    def __init__(self, export: str):
        super().__init__(export)
        self.sent = []

    def lookup(self, doc_id):
        self.calls.append("lookup")
        return {"doc_id": doc_id, "link": f"https://docs.google.com/document/d/{doc_id}/edit", "version": self.revision}

    def create(self, name, markdown, folder):
        self.calls.append("create")
        self.sent.append(markdown)
        return {"doc_id": "doc-1", "link": "https://docs.google.com/document/d/doc-1/edit", "version": 1}

    def update(self, doc_id, markdown):
        self.sent.append(markdown)
        return super().update(doc_id, markdown)

    def batch_update(self, doc_id, requests, revision_id=None):
        self.kinds = [next(iter(r)) for r in requests]  # the kinds of the last batch
        self.sent.extend(r["insertText"]["text"] for r in requests if "insertText" in r)
        return super().batch_update(doc_id, requests, revision_id)


class ControlsTaken(_Folder):
    """md2gdoc writes no control character into an md itself (PT-088, `controls_taken`), so R9's refusal meets only
    one a person typed: a gdoc's export holding a raw U+000B, as Google gives a hard break in a code block or a cell
    (the live run's W8), or another control character, is carried into the md without it, by every command that
    writes the md from the gdoc, on a state of rules 2 and of rules 1, the upgrade included, and the next sync is
    quiet."""

    BASE = ("# T\n\nleft right words.\n\n| a | b |\n| --- | --- |\n| alpha cell | one |\n\n```\ncode line = 1\n```\n\n"
            "After.\n")
    EDITS = (("a paragraph", "left right", "left\x0bright"), ("a cell", "alpha cell", "alpha\x0bcell"),
             ("code", "code line", "code\x0bline"), ("code, a form feed and U+0001", "code line", "co\x01de\x0cline"))

    def test_the_conversion(self):
        export = ("A\x0bb c\x0cd e\x01f\x00g\n\n| x\x0by | z |\n\n```py\nleft\x0bright\x0cx\x1b\n```py\n"
                  "in\x0bcode\n```\n\nAfter\x0bit.\n\n"
                  "- i\n\n    ```\n    a\x0bb\n    ```\n\n> ```\n> c\x0bd\n> ```\n")
        self.assertEqual(md2gdoc.controls_taken(export), (
            "A b c d efg\n\n| x y | z |\n\n```py\nleft\nright x\n```py\nin\ncode\n```\n\nAfter it.\n\n"
            "- i\n\n    ```\n    a\n    b\n    ```\n\n> ```\n> c\n> d\n> ```\n"))
        self.assertIs(md2gdoc.controls_taken(self.BASE), self.BASE)

    def quiet(self, drive, upgrade: bool = False) -> None:
        """The md holds no control character; with `upgrade`, a sync makes the upgrade a `pull` never makes; then a
        sync is quiet, and no payload sent held one."""
        text = self.md.read_text(encoding="utf-8")
        self.assertIsNone(md2gdoc.CONTROL.search(text), text)
        if upgrade:
            code, out, err = self.run_cmd(drive, "sync")
            self.assertEqual((code, json.loads(md2gdoc.state_path(self.md).read_text())["rules"]), (0, 2), err)
            self.assertRegex(out, UPGRADED)
        code, out, err = self.run_cmd(drive, "sync")
        self.assertEqual((code, err), (0, ""), out)
        self.assertIn("in sync", out)
        self.assertFalse([x for x in getattr(drive, "sent", []) if md2gdoc.CONTROL.search(x)], drive.calls)

    def test_rules_2_sync_pull_and_pull_force(self):
        base = ExportDrive(self.BASE).text
        for what, old, new in self.EDITS:
            for argv in (["sync"], ["pull"], ["pull", "--force"]):
                with self.subTest(what, argv=argv):
                    self.put(self.BASE, state_b(self.BASE, base))
                    drive = AttachDrive(base.replace(old, new))
                    self.assertEqual(self.run_cmd(drive, *argv)[0], 0)
                    self.quiet(drive)

    def test_rules_2_a_hard_break_the_gdoc_holds_in_a_cell_stays(self):
        """The writer reads Google's export as it is, so a cell that holds a hard break, U+000B, put in by
        `insertText` on the model, is in sync with the md's `alpha cell`, and an md edit in that cell, in the row's
        other cell or elsewhere is written by the requests the edit needs, the break kept (the confirmation pass's
        cases, as before PT-088)."""
        base = ExportDrive(self.BASE).text
        for beside, edit, old, new, want in (
                (False, "the same cell", "alpha", "ALPHA", ["deleteContentRange", "insertText"]),
                (False, "the row's other cell", "| one |", "| two |", ["deleteContentRange", "insertText"]),
                (False, "elsewhere", "After.", "After more.", ["insertText"]),
                (True, "the same cell", "alpha", "ALPHA", ["deleteContentRange", "insertText"])):
            with self.subTest(edit, beside=beside):
                drive = AttachDrive(base)
                doc = drive._doc()
                at = next(e["startIndex"] + e["textRun"]["content"].index("cell") for p in paragraphs(doc.get())
                          for e in p["elements"] if "cell" in e.get("textRun", {}).get("content", ""))
                doc.apply([{"insertText": {"location": {"index": at}, "text": "\x0b"}}] if beside else [
                    {"deleteContentRange": {"range": {"startIndex": at - 1, "endIndex": at}}},
                    {"insertText": {"location": {"index": at - 1}, "text": "\x0b"}}])
                drive.text = drive.modelled = doc.export() + "\n"
                drive.revision += 1
                doc.revision = drive.revision
                self.assertIn("\x0bcell", drive.text)
                self.put(self.BASE, state_b(self.BASE, base))
                self.assertEqual(self.run_cmd(drive, "sync")[0], 0)
                self.quiet(drive)
                self.assertIn("| alpha cell | one |", self.md.read_text(encoding="utf-8"))
                self.md.write_text(self.md.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
                code, out, err = self.run_cmd(drive, "sync")
                self.assertEqual((code, err), (0, ""), out)
                self.assertIn("\x0bcell", drive.text)
                self.assertEqual(drive.kinds, want)
                self.quiet(drive)

    def test_rules_2_a_conflict_beside_a_hard_break_in_a_cell(self):
        """A conflict on a gdoc whose cell holds a hard break: `pending` keeps Google's export as read, so once the
        markers are answered with the gdoc's side the sync after them is in sync, the gdoc not read as changed for
        the break. (The md's side kept is a table rewrite holding the break, which the writer refuses, as before
        PT-088.)"""
        for keep in ("the gdoc's",):
            with self.subTest(keep):
                base = ExportDrive(self.BASE).text
                drive = AttachDrive(base.replace("alpha cell | one", "alpha\x0bcell | THEIRS"))
                self.put(self.BASE.replace("| one |", "| MINE |"), state_b(self.BASE, base))
                code, out, err = self.run_cmd(drive, "sync")
                self.assertEqual(code, md2gdoc.EXIT_CONFLICT, err)
                marked = self.md.read_text(encoding="utf-8")
                self.assertIsNone(md2gdoc.CONTROL.search(marked))
                self.assertEqual(json.loads(md2gdoc.state_path(self.md).read_text())["pending"]["snapshot"],
                                 md2gdoc.split_footer(drive.text, "doc-1")[0])
                ours, theirs = re.search(r"<<<<<<< .*?\n(.*?)=======\n(.*?)>>>>>>> .*?\n", marked, re.S).groups()
                self.md.write_text(re.sub(r"<<<<<<< .*?>>>>>>> .*?\n", lambda m: theirs if keep == "the gdoc's"
                                          else ours, marked, flags=re.S), encoding="utf-8")
                code, out, err = self.run_cmd(drive, "sync")
                self.assertEqual(code, 0, err)
                self.assertIn("\x0bcell", drive.text)
                code, out, err = self.run_cmd(drive, "sync")
                self.assertEqual((code, err), (0, ""), out)
                self.assertIn("in sync", out)
                self.assertNotIn("pulled", out)

    def test_rules_2_init_doc(self):
        for what, old, new in self.EDITS:
            with self.subTest(what):
                for p in (self.md, md2gdoc.state_path(self.md)):
                    p.unlink(missing_ok=True)
                drive = AttachDrive(ExportDrive(self.BASE).text.replace(old, new))
                code, out, err = self.run_cmd(drive, "init", "--doc", "doc-1", "--no-footer")
                self.assertEqual((code, json.loads(md2gdoc.state_path(self.md).read_text())["rules"]), (0, 2), err)
                self.quiet(drive)

    def test_rules_1_sync_pull_and_the_upgrade(self):
        """A state of rules 1, as release A's `init` made it: its paths' `sync` and `pull` of the gdoc, the upgrade
        after them (at once, or in the same run), sending none."""
        for what, old, new in self.EDITS:
            for argv in (["sync"], ["pull"], ["pull", "--force"]):
                with self.subTest(what, argv=argv):
                    for p in (self.md, md2gdoc.state_path(self.md)):
                        p.unlink(missing_ok=True)
                    self.md.write_text(self.BASE, encoding="utf-8")
                    drive = AttachDrive(self.BASE)
                    self.assertEqual(release_a_init(str(self.md), "--no-footer", drive=drive), 0)
                    self.assertEqual(json.loads(md2gdoc.state_path(self.md).read_text())["rules"], 1)
                    asked(self.md)  # the upgrade is made only where asked (PT-089)
                    drive.text, drive.revision = drive.text.replace(old, new), drive.revision + 1
                    code, out, err = self.run_cmd(drive, *argv)
                    self.assertEqual(code, 0, err)
                    self.quiet(drive, upgrade=argv[0] == "pull")
                    self.assertEqual(json.loads(md2gdoc.state_path(self.md).read_text())["rules"], 2)


def release_a_init(*argv, drive) -> int:
    """`init` as every md2gdoc before release B ran it, md2gdoc.TAKE_OVER off: the state of rules 1 a user has
    today, which the commands with the switch on then take over (PD-005, R9)."""
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(md2gdoc, "TAKE_OVER", False), contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(err):
        return md2gdoc.main(["init", *argv], drive=lambda account, scope: drive)


def asked(md: Path, value: bool = False) -> None:
    """A state of rules 1 whose upgrade is asked for by the option (PT-089): `avoid_whole_replace` set to `value` in
    its state file, the md's own key, which comes before the config file; else it is refused but by --replace."""
    path = md2gdoc.state_path(md)
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "avoid_whole_replace": value}),
                    encoding="utf-8")


class TakeOver(unittest.TestCase):
    """PD-005, R9, with md2gdoc.TAKE_OVER on since stage 3c of PT-066: `init` makes a state of rules 2, and a state
    of rules 1, which every Doc made before release B has, is taken over by one announced whole replace of the Doc
    from the file as written, and the state is of rules 2: at once by a `sync` or `push` whose read finds the Doc as
    its snapshot (PT-085), else after a `sync` or `push` of release A's paths ends at exit 0 with both sides in sync.
    Until stage 3b these tests held the switch off: no command made a state of rules 2."""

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

    def release_a(self):
        self.assertEqual(release_a_init(str(self.md), "--no-footer", drive=self.drive), 0)
        self.assertEqual(self.state()["rules"], md2gdoc.RULES)

    def test_the_switch_is_on(self):
        self.assertIs(md2gdoc.TAKE_OVER, True)

    def test_init_makes_a_state_of_rules_2_and_every_command_keeps_it(self):
        """init, then every command in sync and after each kind of change, stays on rules 2: the turn of stage 3b's
        `test_no_command_makes_a_state_of_rules_2`."""
        self.run_cmd("init", str(self.md))
        self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)
        self.assertNotIn("update", self.drive.calls, "init sends the file once, as written")
        runs = [("sync",), ("status",), ("push",), ("pull",), ("sync", "--replace"), ("sync", "--edits-only"),
                ("sync",), ("pull", "--force")]
        for argv in runs:
            self.run_cmd(argv[0], str(self.md), *argv[1:])
            self.assertEqual(self.state()["rules"], md2gdoc.RULES_B, argv)
        self.drive.edit_in_ui("doc-1", "Beta task two", "Beta task CHANGED")
        self.assertEqual(self.run_cmd("sync", str(self.md))[0], 0)
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("Alpha", "Omega"), encoding="utf-8")
        self.assertEqual(self.run_cmd("sync", str(self.md), "--replace")[0], 0)
        for argv in runs:
            self.run_cmd(argv[0], str(self.md), *argv[1:])
            self.assertEqual(self.state()["rules"], md2gdoc.RULES_B, argv)
        text = self.md.read_text(encoding="utf-8")
        self.assertIn("Beta task CHANGED", text)
        self.assertIn("Omega task one", text)

    def test_take_over_itself(self):
        state = {"doc_id": "doc-1", "link": "l", "version": 3, "snapshot": "old", "local": "old", "rules": 1,
                 "pending": {"local": "x"}}
        md2gdoc.take_over(state, TL, TL_DOC)
        self.assertEqual(state, {"doc_id": "doc-1", "link": "l", "version": 3, "snapshot": TL_DOC, "local": TL,
                                 "rules": md2gdoc.RULES_B})

    def test_the_first_sync_in_sync_takes_it_over(self):
        """Since PT-085 at once, release A's paths not run: the take-over's one whole replace, the file not written."""
        self.release_a()
        before = self.md.read_bytes()
        self.drive.calls.clear()
        code, out, err = self.run_cmd("sync", str(self.md), "--replace")  # asked for (PT-089)
        self.assertNotIn("in sync", out)
        self.assertRegex(out, UPGRADED)
        self.assertIn("a whole replace of the Doc: the one-time upgrade", err)
        self.assertEqual(([c for c in self.drive.calls if c in WRITES], self.md.read_bytes()), (["update"], before))
        state = self.state()
        self.assertEqual((state["rules"], state["local"], state["snapshot"]),
                         (md2gdoc.RULES_B, TL, self.drive.export("doc-1")))
        self.drive.calls.clear()
        code, out, err = self.run_cmd("sync", str(self.md))
        self.assertIn("in sync", out)
        self.assertEqual([c for c in self.drive.calls if c in WRITES], [])

    def test_a_change_is_synced_by_release_a_s_paths_then_taken_over_in_the_same_run(self):
        """The changed case, pinned (brief of stage 3c, item 1): a changed Doc is synced by release A's paths first,
        then the take-over follows in that run, and nothing of either side is lost; until stage 3b it waited for the
        next sync. A file changed alone is taken over at once since PT-085 (`TakeOverKeepsTheMd`)."""
        for side in ("doc", "file", "both"):
            with self.subTest(side=side):
                self.md.write_text(TL, encoding="utf-8")
                md2gdoc.state_path(self.md).unlink(missing_ok=True)
                self.drive = self.C.FakeDrive()
                self.release_a()
                if side in ("doc", "both"):
                    self.drive.edit_in_ui("doc-1", "Beta task two", "Beta task CHANGED")
                if side in ("file", "both"):
                    self.md.write_text(TL.replace("Alpha", "Omega"), encoding="utf-8")
                code, out, err = self.run_cmd("sync", str(self.md), "--replace")  # asked for (PT-089)
                self.assertEqual(code, 0, err)
                self.assertRegex(out, UPGRADED)
                self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)
                for holds in (self.md.read_text(encoding="utf-8"), self.drive.export("doc-1")):
                    self.assertEqual(("Beta task CHANGED" in holds, "Omega task one" in holds),
                                     (side != "file", side != "doc"))
                self.drive.calls.clear()
                self.assertIn("in sync", self.run_cmd("sync", str(self.md))[1])
                self.assertEqual([c for c in self.drive.calls if c in WRITES], [])

    def test_a_conflict_stays_on_rules_1_until_it_is_answered(self):
        self.release_a()
        self.md.write_text(TL.replace("Beta task two", "Beta FILE"), encoding="utf-8")
        self.drive.edit_in_ui("doc-1", "Beta task two", "Beta DOC")
        code, out, err = self.run_cmd("sync", str(self.md), "--replace")  # asked for (PT-089)
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT)
        self.assertEqual(self.state()["rules"], md2gdoc.RULES)
        self.assertNotIn("update", self.drive.calls)
        marked = self.md.read_text(encoding="utf-8")
        self.md.write_text(re.sub(r"<<<<<<< .*?\n(.*?)=======\n.*?>>>>>>> [^\n]*\n", r"\1", marked, flags=re.S),
                           encoding="utf-8")
        code, out, err = self.run_cmd("sync", str(self.md), "--replace")
        self.assertEqual(code, 0, err)
        self.assertRegex(out, UPGRADED)
        self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)
        self.assertIn("Beta FILE", self.drive.export("doc-1"))

    def test_an_edits_only_file_and_a_dry_run_stay(self):
        self.release_a()
        code, out, err = self.run_cmd("sync", str(self.md), "--dry-run")
        self.assertEqual(self.state()["rules"], md2gdoc.RULES)
        self.assertNotRegex(out, UPGRADED)
        asked(self.md)  # the option false: an edits-only file's upgrade still waits for --replace (PT-089)
        code, out, err = self.run_cmd("sync", str(self.md), "--edits-only")
        self.assertEqual(self.state()["rules"], md2gdoc.RULES)
        self.assertIn(f"`md2gdoc sync {self.md} --replace` allows it once", out)
        self.assertNotIn("update", self.drive.calls)
        self.run_cmd("sync", str(self.md), "--replace")
        self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)

    def test_pull_and_status_never_take_it_over(self):
        """They never write the Doc, so a state of rules 1 stays one through them; `push` takes it over as `sync`,
        at once since PT-085: no release A line, one whole replace."""
        self.release_a()
        for argv in (("status",), ("pull",), ("pull", "--force"), ("push", "--dry-run")):
            self.run_cmd(argv[0], str(self.md), *argv[1:])
            self.assertEqual(self.state()["rules"], md2gdoc.RULES, argv)
        self.assertNotIn("update", self.drive.calls)
        self.drive.calls.clear()
        code, out, err = self.run_cmd("push", str(self.md), "--replace")  # asked for (PT-089)
        self.assertEqual(code, 0, err)
        self.assertNotIn("nothing to push", out)
        self.assertRegex(out, UPGRADED)
        self.assertEqual([c for c in self.drive.calls if c in WRITES], ["update"])
        self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)


class SwitchedOn(unittest.TestCase):
    """Every command of the tool and its options, md2gdoc.TAKE_OVER on, on a state of each kind: rules 1, as release
    A's `init` made it (every Doc users have), and rules 2, as `init` makes it now; each on a Doc and a file in sync,
    after a Doc edit, after a file edit, and after both on other lines; on a file of its own and on a file group.
    After each command, whatever its exit: no crash, the state of one kind, rules 1 as release A writes it or rules 2
    holding the two bodies as read; `--json` one object; then at most two plain `sync`s end at exit 0 with both
    sides' changes in the file and in the Doc, but where `pull --force` of rules 1 overwrote the file's change, as it
    says, and the next `sync` is quiet: in sync, nothing written. A dry run, `status` and `pull` never write the Doc,
    and a dry run changes nothing."""

    TEXT = "# Tasks\n\nSome prose here.\n\n- [ ] Alpha task one\n- [x] Beta task two\n\nEnd.\n"
    MORE = "# More\n\nThe other file.\n"
    RUNS = (("sync",), ("sync", "--dry-run"), ("sync", "--replace"), ("sync", "--edits-only"), ("sync", "--json"),
            ("sync", "--no-footer"), ("push",), ("push", "--dry-run"), ("push", "--replace"), ("push", "--edits-only"),
            ("push", "--json"), ("pull",), ("pull", "--force"), ("pull", "--dry-run"), ("pull", "--json"),
            ("status",), ("status", "--dry-run"), ("status", "--json"), ("auto", "--run"),
            ("auto", "--run", "--dry-run"))

    def setUp(self):
        import test_cli
        self.C = test_cli
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        # `auto --run` adds a line to the profile's auto.log: a config folder of its own, never the real one (PT-064)
        env = mock.patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": str(self.dir / "config")})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cmd(self, md: Path, *argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = md2gdoc.main([argv[0], str(md), *argv[1:]],
                                    drive=lambda account, scope, login=True: self.drive)
            except SystemExit as e:  # a message of the tool's own: exit 1
                if not isinstance(e.code, str):
                    raise
                code = 1
                err.write(e.code)
        return code, out.getvalue(), err.getvalue()

    def made(self, rules: int, group: bool) -> tuple[Path, list[Path]]:
        n = len(list(self.dir.iterdir()))
        md = self.dir / f"f{n}.md"
        md.write_text(self.TEXT, encoding="utf-8")
        files = [md]
        argv = [str(md)]
        if group:
            other = self.dir / f"f{n}-more.md"
            other.write_text(self.MORE, encoding="utf-8")
            files.append(other)
            argv.append(str(other))
        self.drive = self.C.FakeDrive()
        if rules == md2gdoc.RULES:
            self.assertEqual(release_a_init(*argv, drive=self.drive), 0)
        else:
            self.assertEqual(self.run_cmd(md, "init", *argv[1:])[0], 0)
        self.assertEqual(self.state(md)["rules"], rules)
        return md, files

    def state(self, md: Path) -> dict:
        return json.loads(md2gdoc.state_path(md).read_text(encoding="utf-8"))

    def doc(self, md: Path) -> str:
        return self.drive.docs[self.state(md)["doc_id"]]

    def changed(self, md: Path, files: list[Path], side: str) -> None:
        doc_id = self.state(md)["doc_id"]
        if side in ("doc", "both"):
            self.drive.edit_in_ui(doc_id, "Beta task two", "Beta task DOC")
        if side in ("file", "both"):
            last = files[-1]
            last.write_text(last.read_text(encoding="utf-8").replace("Some prose", "Some FILE prose").replace(
                "The other file", "The other FILE"), encoding="utf-8")

    def whole(self, md: Path, files: list[Path]) -> str:
        return "".join(path.read_text(encoding="utf-8") for path in files)

    def kind_held(self, md: Path) -> None:
        state = self.state(md)
        self.assertIn(state["rules"], (md2gdoc.RULES, md2gdoc.RULES_B))
        if state["rules"] == md2gdoc.RULES_B:  # each side as read: the Doc's body as its export gives it
            self.assertNotIn("# Tasks", state["snapshot"].split("\n"), "a snapshot of rules 2 holds the export")

    def test_every_command_on_both_kinds_of_state(self):
        bad, ran, kept = [], collections.Counter(), []
        for rules in (md2gdoc.RULES, md2gdoc.RULES_B):
            for group in (False, True):
                for side in ("none", "doc", "file", "both"):
                    for argv in self.RUNS:
                        where = f"rules {rules}, {'group' if group else 'file'}, {side} changed, {' '.join(argv)}"
                        md, files = self.made(rules, group)
                        self.changed(md, files, side)
                        before = (self.whole(md, files), md2gdoc.state_path(md).read_bytes(), self.doc(md))
                        calls = len(self.drive.calls)
                        try:
                            code, out, err = self.run_cmd(md, *argv)
                        except BaseException as e:  # noqa: BLE001 - a crash is a fault, never hidden
                            bad.append(f"{where}: crash {type(e).__name__}: {e}")
                            continue
                        ran[(rules, code)] += 1
                        if "the gdoc's footer is left as it is" in err:  # PD-006: the footer a block of its own,
                            kept.append((where, code))  # whose refusal leaves the gdoc's footer, the rest written
                        wrote = [c for c in self.drive.calls[calls:] if c in WRITES]
                        if "--dry-run" in argv and (self.whole(md, files), md2gdoc.state_path(md).read_bytes(),
                                                    self.doc(md)) != before:
                            bad.append(f"{where}: a dry run changed something")
                        if argv[0] in ("status", "pull") and wrote:
                            bad.append(f"{where}: wrote the Doc: {wrote}")
                        if "--json" in argv:
                            try:
                                json.loads(out)
                            except ValueError:
                                bad.append(f"{where}: --json gave not one object: {out[:200]!r}")
                        self.kind_held(md)
                        # the follow-up: a conflict is not made here, so two syncs settle; an edits-only file's
                        # with --replace, as its refusal and its take-over's line say, and so a state still of rules
                        # 1, whose upgrade is refused unasked (PT-089)
                        for _ in range(2):
                            follow = ("sync", "--replace") if "--edits-only" in argv or \
                                self.state(md)["rules"] == md2gdoc.RULES else ("sync",)
                            code, out, err = self.run_cmd(md, *follow)
                            if code != 0:
                                bad.append(f"{where}: the sync after it: exit {code}: {err[:200]}")
                                break
                        else:
                            text, doc = self.whole(md, files), self.doc(md)
                            lost_file = argv == ("pull", "--force") and rules == md2gdoc.RULES
                            for side_has, word in (("doc", "Beta task DOC"), ("file", "FILE")):
                                if side in (side_has, "both") and not (side_has == "file" and lost_file):
                                    for name, holds in (("file", text), ("Doc", doc)):
                                        if word not in holds:
                                            bad.append(f"{where}: {word!r} lost from the {name}")
                            calls = len(self.drive.calls)
                            code, out, err = self.run_cmd(md, "sync")
                            if (code, "in sync" in out) != (0, True) or \
                                    [c for c in self.drive.calls[calls:] if c in WRITES]:
                                bad.append(f"{where}: the next sync not quiet: exit {code}: {out[:120]} {err[:120]}")
                            if self.state(md)["rules"] != md2gdoc.RULES_B:
                                bad.append(f"{where}: still of rules 1 after syncs that end in sync")
        self.maxDiff = None
        self.assertEqual(bad, [])
        # `--no-footer` on a gdoc with the footer, the file changed: the footer's block, refused until the live run
        # proves its delete, leaves the gdoc's footer as it is; the file's change is written, exit 0, the setting
        # remembered, and the syncs after it settle and are quiet (above), none locked
        self.assertEqual(kept, [(f"rules {md2gdoc.RULES_B}, {kind}, {side} changed, sync --no-footer", 0)
                                for kind in ("file", "group") for side in ("file", "both")])
        self.assertGreater(ran[(md2gdoc.RULES, 3)], 0)
        self.assertGreater(ran[(md2gdoc.RULES_B, 0)], 0)

    def test_init_and_its_options(self):
        """`init` makes rules 2: the Doc created from the file as written, the footer by one more import of the
        seconds-old Doc, or none with --no-footer; a dry run makes nothing; `--doc` attaches a Doc a person made
        and writes it not at all; a file group's files each get their part."""
        md = self.dir / "a.md"
        md.write_text(self.TEXT, encoding="utf-8")
        self.drive = self.C.FakeDrive()
        code, out, err = self.run_cmd(md, "init", "--dry-run")
        self.assertEqual((code, self.drive.calls, md2gdoc.state_path(md).exists()), (0, [], False))
        code, out, err = self.run_cmd(md, "init", "--json", "--name", "A Doc")
        self.assertEqual((code, json.loads(out)["reason"], self.state(md)["rules"]), (0, "created", 2), err)
        # the update sends the old label, one batch makes it the heading (`label_plan`, PT-059)
        self.assertEqual([c for c in self.drive.calls if c in WRITES], ["create", "update", "batch_update"])
        self.assertIsNotNone(md2gdoc.split_footer(md.read_text(encoding="utf-8"), "doc-1")[1])
        self.assertEqual(md2gdoc.split_footer(self.doc(md), "doc-1")[1].level, 2)
        self.assertEqual(self.state(md)["local"], self.TEXT)
        bare = self.dir / "b.md"
        bare.write_text(self.TEXT, encoding="utf-8")
        self.drive = self.C.FakeDrive()
        self.assertEqual(self.run_cmd(bare, "init", "--no-footer")[0], 0)
        self.assertEqual(([c for c in self.drive.calls if c in WRITES], bare.read_text(encoding="utf-8")),
                         (["create"], self.TEXT))
        self.assertFalse(self.state(bare)["footer"])
        hand = self.dir / "c.md"
        doc_id = self.drive.make_by_hand("# Hand\n\nA \\[x\\] person's words.\n")
        calls = len(self.drive.calls)
        code, out, err = self.run_cmd(hand, "init", "--doc", doc_id)
        self.assertEqual((code, self.state(hand)["rules"]), (0, 2), err)
        self.assertEqual([c for c in self.drive.calls[calls:] if c in WRITES], [])
        self.assertTrue(hand.read_text(encoding="utf-8").startswith("# **Hand**\n\nA \\[x\\] person's words.\n"),
                        "the export as Google gives it, nothing normalized")
        self.assertIn("in sync", self.run_cmd(hand, "sync")[1])
        lead, other = self.dir / "d.md", self.dir / "d-more.md"
        lead.write_text(self.TEXT, encoding="utf-8")
        other.write_text(self.MORE, encoding="utf-8")
        self.assertEqual(self.run_cmd(lead, "init", str(other))[0], 0)
        self.assertEqual(self.state(lead)["rules"], 2)
        self.assertIn("md2gdoc file: `d-more.md`", self.doc(lead))
        self.assertTrue(other.read_text(encoding="utf-8").startswith(self.MORE))
        self.assertIn("in sync", self.run_cmd(lead, "sync")[1])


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


class TakeOverDrive(InitDrive):
    """An InitDrive whose whole replace leaves the Doc Google's import of the file made, as the raw layer recorded
    it: what the take-over's `files.update` of the file as written gives."""

    def __init__(self, made: str, imported: str):
        super().__init__(made)
        self.imported = imported

    def update(self, doc_id, markdown):
        super().update(doc_id, markdown)
        self.text = self.imported
        return self.revision


class TakeOverTurnedAround(_Folder):
    """The KNOWN GAP of part 1 (`KnownGapTakeOver`), turned around by R9's take-over (PD-005, "The build order"): a
    Doc release A's init made, code as code runs, taken over by the announced whole replace of the file as written,
    so that the Doc is then the one Google's import makes of the file, on which the carry is proven. Driven through
    the commands with md2gdoc.TAKE_OVER on, as a user with a Doc of release A now runs them: release A's `init`
    (`release_a_init`, the switch off) on the Doc the record's init made, a `sync` that takes the state over, which
    leaves the Doc the raw layer's import of the file; then the same Doc edit as recorded, made on that Doc, which is
    the raw layer's edit, and a `sync`. Held by (0.1.0's exit, the rules number after the first sync, the last
    sync's exit). Part 1 without the whole replace had 1,092 of 2,796 from exit 0 into a conflict and 79 into exit 3.

    What is left is the carry's own measured outcome on the Doc Google's import made, PD-005's table of measured
    properties: an exit 2 is a stretch the carry stopped or could not place (R5: an image, a footnote, front matter,
    an HTML block changed otherwise than in words, a check that failed), the conflict the design takes in place of a
    wrong line; an exit 3 is the one whole stop, a Doc emptied of words (D44 and its kind), nothing written. The
    edits whose raw layer was refused or not applied, or whose case has no raw import, are not run: 2,612 of the
    2,796 are. Of them 2,428 exit 0 as with 0.1.0, and 4 that were a conflict with 0.1.0 exit 0; 105 are a conflict
    where 0.1.0 gave exit 0, the carry's stops (an image or a footnote made in the Doc, front matter, an HTML block, a
    check that failed), and 75 exit 3 where 0.1.0 gave exit 0, a Doc emptied of words, D44 each. Since stage 3c every
    state is taken over by its first sync: 22 whose first sync was not in sync stayed on rules 1 until then, and are
    now synced by release A's paths and taken over in that same run (21 of them then exit 0, 1 exit 3). Since PT-066
    plan step 4.2 (`_by_reading`), 2,447 exit 0 as with 0.1.0 and 86 are a conflict: it moved 19 from a conflict to
    exit 0, a stretch the carry stopped written from the Doc's reading where the file changed nothing and the stretch
    holds nothing only the file holds: CB-016 D91, CB-023 D23, CB-027 D09, CB-031 D23, CB-397 D01 and D03, FN-001
    D07, HD-001 D20 and D31, HD-002 D07, D20 and D31, HD-515 D20, LK-003 D01 and D10, LK-005 D01, LK-006 D01, TB-001
    D38, TB-558 D38 (in the sample LK-006 D01 and TB-558 D38). Over every edit with MD2GDOC_ROUNDTRIP_ALL, else a
    fixed sample of 300."""

    # R9 (PT-088): CB-567's file holds a U+000B of its own, so release A's `init` of it is refused before any call,
    # D01, D03 and D10, each exit 0 with 0.1.0 (`REFUSED`)
    ALL = {(0, 2, 0): 2444, (0, 2, 2): 86, (0, 2, 3): 75, (2, 2, 0): 4, (0, "refused", 3): 3}
    REFUSED = [("CB-567", "D01"), ("CB-567", "D03"), ("CB-567", "D10")]
    SAMPLE = {(0, 2, 0): 282, (0, 2, 2): 9, (0, 2, 3): 9}

    def rows(self):
        for cid, eid, file_text, last, new, was in tool_rows(T.RECORDS):
            raw = (T.RECORDS[cid].get("raw") or {}).get("observed") or {}
            edit = (raw.get("edits") or {}).get(eid) or {}
            if "export" not in (raw.get("import") or {}) or "after" not in edit or "error" in edit:
                continue
            yield cid, eid, file_text, last, text(raw["import"]["export"]), text(edit["after"]["export"]), was

    def test_the_tool_layer_through_init_sync_and_sync_with_the_take_over_on(self):
        rows = list(self.rows())
        pairs: dict = {}
        refused = []
        for cid, eid, file_text, last, imported, edited, was in chosen(rows, 300):
            md2gdoc.state_path(self.md).unlink(missing_ok=True)
            self.md.write_bytes(file_text.encode("utf-8", "surrogatepass"))
            drive = TakeOverDrive(last, imported)
            if md2gdoc.CONTROL.search(file_text):  # R9: refused before any call, no Doc made, no state file
                code = release_a_init(str(self.md), "--no-footer", drive=drive)
                self.assertEqual((code, drive.calls, md2gdoc.state_path(self.md).exists()),
                                 (md2gdoc.EXIT_MOVED, [], False), cid)
                pairs[(was, "refused", code)] = pairs.get((was, "refused", code), 0) + 1
                refused.append((cid, eid))
                continue
            try:
                release_a_init(str(self.md), "--no-footer", drive=drive)
                self.run_cmd(drive, "sync", "--replace")  # the upgrade asked for (PT-089)
                rules = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))["rules"]
                drive.text = edited
                code = self.run_cmd(drive, "sync")[0]
            except BaseException as e:  # noqa: BLE001 - a crash is counted, never hidden
                rules, code = None, type(e).__name__
            pairs[(was, rules, code)] = pairs.get((was, rules, code), 0) + 1
        self.assertEqual(pairs, self.ALL if EVERYTHING else self.SAMPLE)
        self.assertEqual(refused, self.REFUSED if EVERYTHING else [])


class TypingDrive:
    """A mixin for release A's fake Drive (tests/test_cli.py): a person types in the Doc right before the `at`-th export
    of a run, as `PersonDrive` of tests/test_writer.py does on the model."""

    at, count = 0, 0

    def export(self, doc_id):
        self.count += 1
        if self.count == self.at:
            self.edit_in_ui(doc_id, "End.", "End, typed.")
        return super().export(doc_id)


class TakeOverKeepsTheMd(unittest.TestCase):
    """PT-085, PD-005 R9's amendment of 2026-12-23: on a state of rules 1 whose Doc reads as its snapshot, the take-over
    is made at once from the md as written, and release A's paths are not run, so the md is not written again in
    their normalized form: the md of the sync of 2026-12-23 PT-085 names (escapes, a right-aligned column, a soft
    break), with the hard break and the nested list of two spaces the plan review named. One whole replace, the md
    byte for byte,
    the state of rules 2 holding it as `local`, the next sync quiet; with the footer on, only the footer's lines
    change; a file group's files each as written; a dry run says the take-over and writes nothing. Where the Doc
    changed too, release A's paths run first, write the md in their form, and the run prints the diff of that write,
    then takes it over. Every reason the take-over declines sends the run to release A's paths, as before: an
    `edits_only` file without --replace, the Docs API off, a pending suggestion, one more export other than the
    settled read. The upgrade asked for by `avoid_whole_replace` false in the state file (PT-089; `UpgradeAsked`). On
    release A's fake Drive; no call to Google."""

    TEXT = ("# Examples\n\nSome \\*not italic\\* words, a soft\nbreak, and a hard break  \nhere.\n\n"
            "Work of R\\&D.\n\n| Item | Cost |\n|---|--:|\n| tea | 2 |\n\n- one\n  - nested two\n- three\n\nEnd.\n")
    EDITED = TEXT.replace("- three\n", "- three\n- four, \\*added\\*\n")

    def setUp(self):
        import test_cli
        self.C = test_cli
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.md = self.dir / "examples.md"
        env = mock.patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": str(self.dir / "config")})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def made(self, *argv, drive=None) -> None:
        """A state of rules 1, as release A's `init` made it, of TEXT, then the md edited to EDITED. Written LF on every
        system, since the tests compare the md's bytes: Windows' `write_text` writes CRLF. The upgrade asked for:
        `avoid_whole_replace` false in the state file (PT-089)."""
        self.md.write_text(self.TEXT, encoding="utf-8", newline="\n")
        md2gdoc.state_path(self.md).unlink(missing_ok=True)
        self.drive = drive or self.C.FakeDrive()
        self.assertEqual(release_a_init(str(self.md), *argv, drive=self.drive), 0)
        self.assertEqual(self.state()["rules"], md2gdoc.RULES)
        asked(self.md)
        footer = md2gdoc.split_footer(self.md.read_text(encoding="utf-8"), "doc-1")[1]
        self.md.write_text(md2gdoc.with_footer(self.EDITED, footer), encoding="utf-8", newline="\n")
        self.drive.calls.clear()

    def run_cmd(self, *argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = md2gdoc.main([argv[0], str(self.md), *argv[1:]],
                                drive=lambda account, scope, login=True: self.drive)
        return code, out.getvalue(), err.getvalue()

    def state(self) -> dict:
        return json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))

    def writes(self) -> list[str]:
        return [c for c in self.drive.calls if c in WRITES]

    def everything(self) -> tuple:
        return (self.md.read_bytes(), md2gdoc.state_path(self.md).read_bytes(), dict(self.drive.docs), self.writes())

    def quiet(self) -> None:
        self.drive.calls.clear()
        code, out, err = self.run_cmd("sync")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("in sync", out)
        self.assertEqual(self.writes(), [])

    def test_only_the_md_changed_one_whole_replace_and_the_md_as_written(self):
        for argv in (("sync",), ("push",), ("auto", "--run")):
            with self.subTest(argv=argv):
                self.made("--no-footer")
                code, out, err = self.run_cmd(*argv)
                self.assertEqual(code, 0, err)
                self.assertRegex(out, UPGRADED)
                self.assertIn("a whole replace of the Doc: the one-time upgrade", err)
                self.assertNotIn("rewritten as md2gdoc 0.1.0 does", err)
                self.assertEqual(self.writes(), ["update"], "one whole replace, release A's write not made")
                self.assertEqual(self.md.read_bytes(), self.EDITED.encode("utf-8"), "the md byte for byte")
                self.assertEqual(self.drive.sent, self.EDITED, "the md as written is what the take-over sends")
                state = self.state()
                self.assertEqual((state["rules"], state["local"]), (md2gdoc.RULES_B, self.EDITED))
                self.assertNotIn(md2gdoc.TAKING, state)
                self.quiet()
                self.assertEqual(self.md.read_bytes(), self.EDITED.encode("utf-8"))

    def test_the_json_object_of_the_take_over_made_at_once(self):
        self.made("--no-footer")
        code, out, err = self.run_cmd("sync", "--json")
        obj = json.loads(out)
        self.assertEqual((code, obj["reason"], obj["upgraded"], obj["pushed"], obj["written"], obj["suggestions"]),
                         (0, "upgraded", True, True, False, 0), err)
        self.assertEqual((obj["upgrade"]["write"], obj["upgrade"]["why"]), ("replace", md2gdoc.WHOLE["take_over"]))

    def test_with_the_footer_only_its_lines_change(self):
        """As release A's sync writes the footer: a new time where the md changed (`footer_for`, fresh), so the body
        stays byte for byte and the next sync is quiet; `push` writes none of the md, as release A's push."""
        for argv in (("sync",), ("push",)):
            with self.subTest(argv=argv):
                self.made()
                had = self.md.read_text(encoding="utf-8")
                body, footer = md2gdoc.split_footer(had, "doc-1")
                self.assertEqual(body, self.EDITED)
                self.assertIsNotNone(footer)
                code, out, err = self.run_cmd(*argv)
                self.assertEqual(code, 0, err)
                self.assertEqual(self.writes(), ["update"])
                now = self.md.read_text(encoding="utf-8")
                self.assertEqual(md2gdoc.split_footer(now, "doc-1")[0], self.EDITED, "the body byte for byte")
                if argv == ("push",):
                    self.assertEqual(now, had)
                self.assertEqual(self.drive.sent, now)
                self.quiet()

    def test_no_footer_on_the_take_over_made_at_once_is_applied_and_remembered(self):
        self.made()
        code, out, err = self.run_cmd("sync", "--no-footer")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.md.read_text(encoding="utf-8"), self.EDITED)
        self.assertIs(self.state()["footer"], False)
        self.assertNotIn(md2gdoc.FOOTER_LABEL, self.drive.sent)
        self.quiet()

    def test_neither_side_changed(self):
        """In sync on both sides: taken over at once too, the md not written at all."""
        self.made("--no-footer")
        self.md.write_text(self.TEXT, encoding="utf-8", newline="\n")
        code, out, err = self.run_cmd("sync")
        self.assertEqual((code, self.writes()), (0, ["update"]), err)
        self.assertEqual(self.md.read_bytes(), self.TEXT.encode("utf-8"))
        self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)
        self.quiet()

    def test_a_file_group_each_file_as_written(self):
        other = self.dir / "more.md"
        more = "# More\n\nA \\*literal\\* star  \nand a hard break.\n"
        other.write_text(more, encoding="utf-8", newline="\n")
        self.made(str(other), "--no-footer")
        other.write_text(more + "\nOne more line.\n", encoding="utf-8", newline="\n")
        code, out, err = self.run_cmd("sync")
        self.assertEqual((code, self.writes()), (0, ["update"]), err)
        self.assertEqual((self.md.read_bytes(), other.read_bytes()),
                         (self.EDITED.encode("utf-8"), (more + "\nOne more line.\n").encode("utf-8")))
        self.assertIn("md2gdoc file: `more.md`", self.drive.sent)
        self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)
        self.quiet()

    def test_a_dry_run_says_the_take_over_and_writes_nothing(self):
        for argv in (("sync", "--dry-run"), ("push", "--dry-run"), ("auto", "--run", "--dry-run")):
            with self.subTest(argv=argv):
                self.made("--no-footer")
                before = self.everything()
                code, out, err = self.run_cmd(*argv)
                self.assertEqual(code, 0, err)
                self.assertIn(f"would upgrade {self.md} to md2gdoc 0.2.0's way of syncing: it would replace the "
                              f"whole gdoc https://docs.google.com/document/d/doc-1/edit once with {self.md} as it "
                              f"stands, comments put back, and {self.md} would not change", out.splitlines())
                self.assertNotIn("(merged)", out, "release A's diff is not shown")
                self.assertEqual(self.everything(), before)
                code, out, err = self.run_cmd(*argv, "--json")
                obj = json.loads(out)
                self.assertEqual((obj["reason"], obj["dry_run"], obj["write"], obj["pushed"]),
                                 ("upgraded", True, "replace", False))
                self.assertEqual(self.everything(), before)
        self.made()  # the footer on: the dry run shows the md's footer written again, and only it
        body, footer = md2gdoc.split_footer(self.md.read_text(encoding="utf-8"), "doc-1")
        self.md.write_text(md2gdoc.with_footer(body, md2gdoc.Footer(  # a time other than this minute's, its label kept
            [md2gdoc.FOOTER_MARK + "2020-01-01 01:00am UTC", *footer[1:]], footer.level)), encoding="utf-8")
        code, out, err = self.run_cmd("sync", "--dry-run", "--json")
        obj = json.loads(out)
        self.assertIn("would change in its footer alone", obj["message"])
        changed = [line[1:] for line in obj["diff_file"].splitlines()
                   if line[:1] in ("+", "-") and not line.startswith(("+++", "---"))]
        self.assertTrue(changed)
        self.assertTrue(all(line.startswith("* ") for line in changed), obj["diff_file"])

    def test_the_doc_changed_too_release_a_first_and_the_diff_of_its_write(self):
        """The case PT-076 lists: release A's paths merge a Doc changed since the last sync, and write the md in
        their form; the run says so and prints the diff of that write, then takes it over."""
        for edited in (self.EDITED, self.TEXT):
            with self.subTest(md_changed=edited == self.EDITED):
                self.made("--no-footer")
                self.md.write_text(edited, encoding="utf-8")
                self.drive.edit_in_ui("doc-1", "End.", "End, edited in the Doc.")
                code, out, err = self.run_cmd("sync")
                self.assertEqual(code, 0, err)
                self.assertRegex(out, UPGRADED)
                self.assertIn(f"{self.md} was rewritten as md2gdoc 0.1.0 does, since it is not yet upgraded", err)
                for line in ("-Some \\*not italic\\* words, a soft\n", "+Some *not italic* words, a soft\n",
                             "-break, and a hard break  \n", "+break, and a hard break\n", "-|---|--:|\n",
                             "-  - nested two\n", "+    - nested two\n", "+End, edited in the Doc.\n",
                             "-Work of R\\&D.\n", "+Work of R&D.\n"):
                    self.assertIn(line, err)
                self.assertNotIn("the conflict the markers mark", err)
                self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)
                self.assertIn("End, edited in the Doc.", self.md.read_text(encoding="utf-8"))
                self.quiet()

    def test_a_conflict_s_rewrite_says_its_markers(self):
        """The sync that marks a conflict writes the md in release A's form and with the markers; the line above its
        diff says the markers too, so it is true of what the diff holds."""
        self.made("--no-footer")
        self.md.write_text(self.EDITED.replace("End.", "End, in the md."), encoding="utf-8")
        self.drive.edit_in_ui("doc-1", "End.", "End, in the gdoc.")
        code, out, err = self.run_cmd("sync")
        self.assertEqual((code, self.state()["rules"]), (md2gdoc.EXIT_CONFLICT, md2gdoc.RULES), err)
        self.assertIn(f"{self.md} was rewritten as md2gdoc 0.1.0 does, since it is not yet upgraded: as Google exports "
                      f"it, which drops backslash escapes", err)
        self.assertIn("the Doc's changes too where it changed and the conflict the markers mark, which you answer as "
                      "the line above says, so you can put back what you want:\n", err)
        for line in (f"+<<<<<<< {md2gdoc.OURS}\n", "+=======\n", f"+>>>>>>> {md2gdoc.THEIRS}\n",
                     "-Some \\*not italic\\* words, a soft\n"):
            self.assertIn(line, err)
        self.assertLess(err.index("conflict: 1 place"), err.index("was rewritten as md2gdoc 0.1.0 does"))

    def test_a_file_mark_that_comes_back_otherwise_is_said(self):
        """`marks_back` after the take-over made at once, as `_record` says it after release A's write: the gdoc's
        import read a file mark otherwise, here renamed."""
        class Renaming(self.C.FakeDrive):
            def update(self, doc_id, markdown):
                version = super().update(doc_id, markdown)
                self.docs[doc_id] = self.docs[doc_id].replace("md2gdoc file: `more.md`", "md2gdoc file: `else.md`")
                return version
        other = self.dir / "more.md"
        other.write_text("# More\n\nWords.\n", encoding="utf-8")
        self.made(str(other), "--no-footer", drive=Renaming())
        code, out, err = self.run_cmd("sync")
        self.assertEqual((code, self.writes()), (0, ["update"]), err)
        self.assertRegex(out, UPGRADED)
        self.assertIn("the Doc came back with other file marks than the group's (missing `more.md`; unknown "
                      "`else.md`)", err)

    def test_the_real_case_docs_examples_md_at_180fb43(self):
        """The sync PT-085 names, replayed: docs/examples.md and its state file of rules 1 as git holds them at
        180fb43, in a folder of a repository of its own so the footer's path is the md's, and a gdoc that reads as
        the state's snapshot. One whole replace, the md's every line as it was but the footer's time, the next sync
        quiet. Skipped where git does not hold that commit (a copy of the files without the history)."""
        held = {}
        for name in ("docs/examples.md", "docs/examples.md.gdoc.json"):
            try:
                run = subprocess.run(["git", "-C", str(ROOT), "show", f"180fb43:{name}"], capture_output=True)
            except FileNotFoundError:
                self.skipTest("no git to read 180fb43 with")
            if run.returncode != 0:
                self.skipTest(f"git holds no 180fb43:{name}")
            held[name] = run.stdout
        (self.dir / ".git").mkdir()
        (self.dir / "docs").mkdir()
        self.md = self.dir / "docs" / "examples.md"
        self.md.write_bytes(held["docs/examples.md"])
        md2gdoc.state_path(self.md).write_bytes(held["docs/examples.md.gdoc.json"])
        state = self.state()
        self.assertEqual(state["rules"], md2gdoc.RULES)
        self.drive = ExportDrive(state["snapshot"])
        before = self.md.read_text(encoding="utf-8")
        code, out, err = self.run_cmd("sync", "--replace")  # the upgrade asked for (PT-089)
        self.assertEqual(code, 0, err)
        self.assertRegex(out, UPGRADED)
        self.assertNotIn("rewritten as md2gdoc 0.1.0 does", err)
        self.assertEqual(self.writes(), ["update"])
        after = self.md.read_text(encoding="utf-8")
        self.assertEqual([n for n, (a, b) in enumerate(zip(before.split("\n"), after.split("\n"))) if a != b],
                         [len(before.split("\n")) - 4], "the footer's time alone")
        self.assertEqual(len(after.split("\n")), len(before.split("\n")))
        self.assertTrue(after.split("\n")[-4].startswith("* " + md2gdoc.FOOTER_MARK))
        self.assertIn("\\*", after)
        self.assertEqual(self.drive.text, after)
        self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)
        self.quiet()

    def test_each_reason_the_take_over_declines_runs_release_a_as_before(self):
        # edits_only without --replace: release A's sync, here its refusal of the whole replace this md needs, the md
        # written by then and its diff printed; --replace takes it over
        self.made("--no-footer")
        md2gdoc.state_path(self.md).write_text(json.dumps({**self.state(), "edits_only": True}), encoding="utf-8")
        code, out, err = self.run_cmd("sync")
        self.assertEqual((code, self.state()["rules"]), (md2gdoc.EXIT_MOVED, md2gdoc.RULES), (out, err))
        self.assertIn("sync refused: this push needs a whole replace of the Doc (layout)", err)
        self.assertIn(f"{self.md} was rewritten as md2gdoc 0.1.0 does, since it is not yet upgraded", err)
        self.assertNotIn("update", self.writes())
        code, out, err = self.run_cmd("sync", "--replace")
        self.assertEqual((code, self.state()["rules"]), (0, md2gdoc.RULES_B), err)
        # the Docs API off: release A's whole replace (docs_api), and the take-over waits
        self.made("--no-footer")
        self.drive.docs_api_enabled = False
        code, out, err = self.run_cmd("sync")
        self.assertEqual((code, self.state()["rules"]), (0, md2gdoc.RULES), err)
        self.assertIn("by a whole replace (docs_api)", out)
        self.assertIn("not upgraded to md2gdoc 0.2.0's way of syncing: it needs the Docs API, which cannot read this "
                      "Doc", out.splitlines())
        # a pending suggestion: release A's refusal, exit 3, nothing written
        self.made("--no-footer")
        self.drive.suggest_in_ui("doc-1", "End.", "End, suggested.")
        before = self.everything()
        code, out, err = self.run_cmd("sync")
        self.assertEqual(code, md2gdoc.EXIT_MOVED, (out, err))
        self.assertIn("sync refused: the Doc holds 1 pending suggestion", err)
        self.assertEqual(self.everything(), before)
        # one more export other than the settled read, the take-over's guard: a person typing is never overwritten;
        # release A's paths carry the edit, and the take-over follows them in the same run
        typing = type("Typing", (TypingDrive, self.C.FakeDrive), {})()
        self.made("--no-footer", drive=typing)
        typing.at, typing.count = 3, 0
        code, out, err = self.run_cmd("sync")
        self.assertEqual(code, 0, err)
        self.assertRegex(out, UPGRADED)
        self.assertIn("End, typed.", self.md.read_text(encoding="utf-8"))
        self.assertIn("End, typed.", self.drive.sent)
        self.assertIn("- four, ", self.drive.sent)
        self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)


class UpgradeAsked(unittest.TestCase):
    """PT-089 (PLR-20261224-03, PG-04): the upgrade of a state of rules 1 is a whole replace of the gdoc, which md2gdoc
    makes only where asked. Where `avoid_whole_replace` is true, the default, a `sync`, `push` or `auto --run` that
    would upgrade, or would run 0.1.0's way first, is refused before either runs: exit 3, reason `refused_upgrade`,
    nothing written on either side, the state file byte for byte as it was, a dry run the same refusal and `status`
    saying it. A run given --replace, or `avoid_whole_replace` false in the state file or the config file, the state
    file's first, upgrades as before, in one run. An edits-only file is refused the same; a gdoc the Docs API cannot
    read, which no upgrade writes, is synced 0.1.0's way as before, and an md holding conflict markers is refused by
    their own words. On release A's fake Drive; no call to Google."""

    TEXT = TakeOverKeepsTheMd.TEXT
    EDITED = TakeOverKeepsTheMd.EDITED

    def setUp(self):
        import test_cli
        self.C = test_cli
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.md = self.dir / "notes.md"
        self.cfg = self.dir / "config"
        self.cfg.mkdir()
        self.addCleanup(md2gdoc.CONFIG.clear)
        for patch in (mock.patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": str(self.cfg)}),
                      mock.patch.object(md2gdoc, "uses_config", lambda drive: True),  # the config file read
                      mock.patch.object(md2gdoc, "ensure_config", lambda path: None)):  # as written here, no more
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("MD2GDOC_ACCOUNT", None)

    def made(self, doc_edited: bool = False, config: str | None = None, **state) -> None:
        """A state of rules 1, as md2gdoc 0.1.0's `init` made it, the md then edited, the gdoc too where `doc_edited`;
        `state`, keys added to the state file; `config`, the config file's `avoid_whole_replace`, or no config file."""
        self.md.write_text(self.TEXT, encoding="utf-8", newline="\n")
        md2gdoc.state_path(self.md).unlink(missing_ok=True)
        self.drive = self.C.FakeDrive()
        self.assertEqual(release_a_init(str(self.md), "--no-footer", drive=self.drive), 0)
        if state:
            path = md2gdoc.state_path(self.md)
            path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **state}), encoding="utf-8")
        self.md.write_text(self.EDITED, encoding="utf-8", newline="\n")
        if doc_edited:
            self.drive.edit_in_ui("doc-1", "End.", "End, in the gdoc.")
        (self.cfg / md2gdoc.CONFIG_FILE).unlink(missing_ok=True)
        if config is not None:
            (self.cfg / md2gdoc.CONFIG_FILE).write_text(f"# mine\navoid_whole_replace: {config}\n", encoding="utf-8")
        self.drive.calls.clear()

    def run_cmd(self, *argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = md2gdoc.main([argv[0], str(self.md), *argv[1:]],
                                drive=lambda account, scope, login=True: self.drive)
        return code, out.getvalue(), err.getvalue()

    def state(self) -> dict:
        return json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))

    def everything(self) -> tuple:
        return (self.md.read_bytes(), md2gdoc.state_path(self.md).read_bytes(), dict(self.drive.docs),
                [c for c in self.drive.calls if c in WRITES])

    def refusal(self, verb: str, own: bool = False) -> str:
        """`own`: the state file holds the option itself, which comes first, so the message names that file."""
        where = (f'`"avoid_whole_replace": false` in {md2gdoc.state_path(self.md).name}' if own
                 else f"`avoid_whole_replace: false` in {self.cfg / 'config.yaml'}")
        return (f"{verb} refused, nothing written: {self.md} is synced md2gdoc 0.1.0's way, and its upgrade replaces "
                f"the whole gdoc once, which md2gdoc does not do unasked while avoid_whole_replace is true. `md2gdoc "
                f"sync --replace {self.md}` upgrades it, first merging any gdoc change 0.1.0's way, which rewrites the "
                f"md as Google exports it; or set {where}, which also lets later syncs replace the whole gdoc in "
                f"place of a refusal")

    def test_unasked_it_is_refused_and_nothing_is_written(self):
        for doc_edited in (False, True):
            for config, state in ((None, {}), ("true", {}), ("false", {"avoid_whole_replace": True}),
                                  (None, {"edits_only": True})):
                for argv in (("sync",), ("push",), ("auto", "--run"), ("sync", "--dry-run"), ("push", "--dry-run"),
                             ("auto", "--run", "--dry-run"), ("sync", "--no-footer"), ("sync", "--edits-only")):
                    with self.subTest(doc_edited=doc_edited, config=config, state=state, argv=argv):
                        self.made(doc_edited, config, **state)
                        before = self.everything()
                        code, out, err = self.run_cmd(*argv)
                        self.assertEqual((code, out), (md2gdoc.EXIT_MOVED, ""), err)
                        self.assertEqual(err, self.refusal("sync" if argv[0] == "auto" else argv[0],
                                                           "avoid_whole_replace" in state) + "\n")
                        self.assertEqual(self.everything(), before)
                        self.assertNotIn("export", self.drive.calls, "refused before the gdoc is read")
                        code, out, err = self.run_cmd(*argv, "--json")
                        obj = json.loads(out)
                        self.assertEqual((code, obj["reason"], obj["written"], obj["pushed"]),
                                         (md2gdoc.EXIT_MOVED, "refused_upgrade", False, False))
                        self.assertEqual(self.everything(), before)
                        self.assertEqual(self.state()["rules"], md2gdoc.RULES)
        log = (self.cfg / "default" / md2gdoc.AUTO_LOG).read_text(encoding="utf-8").splitlines()
        self.assertEqual({(json.loads(line)["exit"], json.loads(line)["reason"]) for line in log},
                         {(md2gdoc.EXIT_MOVED, "refused_upgrade")})

    def test_status_says_the_next_sync_is_refused(self):
        self.made()
        before = self.everything()
        for argv in (("status",), ("status", "--dry-run")):
            code, out, err = self.run_cmd(*argv)
            self.assertEqual(code, 0, err)
            self.assertIn(f"with the Docs API on, the next sync is refused: "
                          f"{md2gdoc.unasked_upgrade(self.md, self.state())}", out.splitlines())
        self.assertEqual(self.everything(), before)
        self.made(avoid_whole_replace=False)
        self.assertIn("the next sync upgrades", self.run_cmd("status")[1])

    def test_replace_upgrades_in_one_run(self):
        for doc_edited in (False, True):
            for argv in (("sync", "--replace"), ("push", "--replace")):
                with self.subTest(doc_edited=doc_edited, argv=argv):
                    self.made(doc_edited)
                    code, out, err = self.run_cmd(*argv)
                    if doc_edited and argv[0] == "push":  # 0.1.0's push refuses a changed gdoc, as before
                        self.assertEqual((code, self.state()["rules"]), (md2gdoc.EXIT_MOVED, md2gdoc.RULES), err)
                        self.assertIn("push refused: the Doc changed since the last sync", err)
                        continue
                    self.assertEqual(code, 0, err)
                    self.assertRegex(out, UPGRADED)
                    self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)
                    self.assertIn("- four, ", self.drive.docs["doc-1"])
                    if doc_edited:
                        self.assertIn("End, in the gdoc.", self.md.read_text(encoding="utf-8"))
                    self.drive.calls.clear()
                    code, out, err = self.run_cmd("sync")
                    self.assertEqual((code, [c for c in self.drive.calls if c in WRITES]), (0, []), err)
                    self.assertIn("in sync", out)

    def test_the_option_false_upgrades(self):
        """`avoid_whole_replace` false, in the config file or the md's state file, which comes first: the next
        `sync`, `push` or `auto --run` upgrades, as before PT-089; its dry run says the upgrade it would make."""
        for config, state in (("false", {}), (None, {"avoid_whole_replace": False}),
                              ("true", {"avoid_whole_replace": False})):
            for argv in (("sync",), ("push",), ("auto", "--run")):
                with self.subTest(config=config, state=state, argv=argv):
                    self.made(False, config, **state)
                    code, out, err = self.run_cmd(*argv, "--dry-run")
                    self.assertEqual(code, 0, err)
                    self.assertIn(f"would upgrade {self.md} to md2gdoc 0.2.0's way of syncing", out)
                    code, out, err = self.run_cmd(*argv)
                    self.assertEqual(code, 0, err)
                    self.assertRegex(out, UPGRADED)
                    self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)
                    self.assertEqual(self.md.read_text(encoding="utf-8"), self.EDITED)

    def test_a_state_file_0_1_0_wrote_is_left_as_it_was(self):
        """0.1.0 wrote no `rules`: `load_state` normalizes such a state again, and a run not refused saves that; the
        refusal saves nothing, so the state file keeps its bytes, and a run given --replace then upgrades it."""
        self.made()
        path = md2gdoc.state_path(self.md)
        path.write_text(json.dumps({k: v for k, v in self.state().items() if k != "rules"}), encoding="utf-8")
        before = self.everything()
        for argv in (("sync",), ("push",), ("auto", "--run"), ("sync", "--dry-run")):
            code, out, err = self.run_cmd(*argv)
            self.assertEqual(code, md2gdoc.EXIT_MOVED, (argv, err))
            self.assertIn("refused, nothing written: ", err)
            self.assertEqual(self.everything(), before, argv)
        code, out, err = self.run_cmd("sync", "--replace")
        self.assertEqual((code, self.state()["rules"]), (0, md2gdoc.RULES_B), err)

    def test_the_old_label_until_the_upgrade_and_the_heading_after_it(self):
        """PT-059, gate finding 1 of 2026-12-22: a state of rules 1 with its footer keeps the old label on both sides
        by every path it runs with the switch on: `sync`, `push`, `auto --run` and `pull` with the Docs API off, and
        the upgrade, `sync --replace`, whose own run writes the md's footer and the gdoc under the old label
        (`_at_once`). Both sides get the heading at their next write for an edit after it; the sync after it is
        quiet."""
        def labels(text: str) -> tuple[int, int]:
            return text.count(md2gdoc.FOOTER_LABEL_OLD), text.count(md2gdoc.FOOTER_LABEL)
        self.md.write_text(SwitchedOn.TEXT, encoding="utf-8", newline="\n")  # one release A's fake writes by edits
        self.drive = self.C.FakeDrive()
        self.assertEqual(release_a_init(str(self.md), drive=self.drive), 0)
        self.drive.docs_api_enabled = False
        for argv, old, new in ((("sync",), "End.", "End one."), (("push",), "one.", "two."),
                               (("auto", "--run"), "two.", "three.")):
            with self.subTest(argv=argv):
                text = self.md.read_text(encoding="utf-8")
                self.md.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
                code, out, err = self.run_cmd(*argv)
                self.assertEqual((code, self.state()["rules"]), (0, md2gdoc.RULES), err)
                self.assertIn(new, self.drive.docs["doc-1"])
                for side in (self.md.read_text(encoding="utf-8"), self.drive.docs["doc-1"]):
                    self.assertEqual(labels(side), (1, 0))
        self.drive.edit_in_ui("doc-1", "three.", "four.")
        code, out, err = self.run_cmd("pull")
        self.assertEqual(code, 0, err)
        self.assertIn("four.", self.md.read_text(encoding="utf-8"))
        self.assertEqual(labels(self.md.read_text(encoding="utf-8")), (1, 0))
        self.drive.docs_api_enabled = True
        text = self.md.read_text(encoding="utf-8")
        self.md.write_text(text.replace("four.", "five."), encoding="utf-8", newline="\n")
        code, out, err = self.run_cmd("sync", "--replace")
        self.assertEqual((code, self.state()["rules"]), (0, md2gdoc.RULES_B), err)
        self.assertRegex(out, UPGRADED)
        for side in (self.md.read_text(encoding="utf-8"), self.drive.docs["doc-1"]):
            self.assertEqual(labels(side), (1, 0))
        self.assertIn("five.", self.drive.docs["doc-1"])
        self.assertIn("in sync", self.run_cmd("sync")[1])
        text = self.md.read_text(encoding="utf-8")
        self.md.write_text(text.replace("five.", "six."), encoding="utf-8", newline="\n")
        code, out, err = self.run_cmd("sync")
        self.assertEqual(code, 0, err)
        md = self.md.read_text(encoding="utf-8")
        self.assertEqual((labels(md), labels(self.drive.docs["doc-1"])), ((0, 1), (0, 1)))
        self.assertIn("\n## " + md2gdoc.FOOTER_LABEL + "\n", md)
        self.assertIn("six.", self.drive.docs["doc-1"])
        self.assertIn("in sync", self.run_cmd("sync")[1])

    def test_the_docs_api_off_and_markers_go_on_as_before(self):
        """No upgrade can be written with the Docs API off: synced 0.1.0's way, its dry run saying so, not the
        refusal; markers left in the md are refused in their own words, since `sync --replace` would refuse them too."""
        self.made()
        self.drive.docs_api_enabled = False
        code, out, err = self.run_cmd("sync", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("not upgraded to md2gdoc 0.2.0's way of syncing: it needs the Docs API, which cannot read this "
                      "Doc", out.splitlines())
        self.assertNotIn("is refused", out + err)
        code, out, err = self.run_cmd("sync")
        self.assertEqual((code, self.state()["rules"]), (0, md2gdoc.RULES), err)
        self.assertNotIn("does not do unasked", out + err)
        self.assertIn("not upgraded to md2gdoc 0.2.0's way of syncing: it needs the Docs API", out)
        self.made()
        self.md.write_text(self.EDITED + f"\n<<<<<<< {md2gdoc.OURS}\nmine\n=======\ntheirs\n>>>>>>> "
                           f"{md2gdoc.THEIRS}\n", encoding="utf-8", newline="\n")
        before = self.everything()
        code, out, err = self.run_cmd("sync")
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT, err)
        self.assertIn("holds conflict markers from the last sync; resolve them first", err)
        self.assertNotIn("does not do unasked", err)
        self.assertEqual(self.everything(), before)


class CutShort(BaseException):
    """The process stopped, or the network lost past what the tool catches, at one step of a take-over (`Cut`); a
    BaseException, so that no `except Exception` of the tool's takes it for Google's refusal."""


class Cut:
    """A drive, and `md2gdoc.save_state`, that stop the run with CutShort before the `at`-th step of a take-over: its
    steps are every call to the drive and every write of the state file, counted from the write that puts the mark
    `taking_over` into the state; `steps` counts them in a run that is not cut. So step 1 is the mark's own write,
    step 2 the Doc's write by `files.update` (a cut before it), and a cut before step k is a run that stopped right
    after step k - 1 was done, the Doc written but the answer lost among them."""

    def __init__(self, inner, at: int | None = None):
        self.inner, self.at, self.steps, self.counting = inner, at, 0, False

    def tick(self, mark: bool = False) -> None:
        self.counting = self.counting or mark
        if self.counting:
            self.steps += 1
            if self.steps == self.at:
                raise CutShort(f"cut before step {self.at}")

    def __getattr__(self, name):
        got = getattr(self.inner, name)
        if not callable(got):
            return got

        def call(*a, **k):
            self.tick()
            return got(*a, **k)
        return call

    def saving(self):
        save = md2gdoc.save_state

        def cut_save(md, state):
            self.tick(md2gdoc.TAKING in state)
            return save(md, state)
        return mock.patch.object(md2gdoc, "save_state", cut_save)


def commented():
    """Release A's fake Drive whose new Doc holds two comments, one of the token's user, whom Google lets delete it,
    and one of Ann's with Bob's reply, which it does not."""
    import test_cli

    class Drive(test_cli.FakeDrive):
        made = 0

        def comment_in_ui(self, doc_id, anchored, content, author="A Reader", replies=()):
            super().comment_in_ui(doc_id, anchored, content, author, replies)
            self.made += 1  # an id of its own, which the fake's count of the list gives again after a delete
            self.comments[doc_id][-1]["id"] = f"k{self.made}"

        def create(self, name, markdown, folder):
            got = super().create(name, markdown, folder)
            self.comment_in_ui(got["doc_id"], "Alpha task", "why alpha?", author="token user")
            self.comment_in_ui(got["doc_id"], "Beta task", "why beta?", author="Ann", replies=[("Bob", "because")])
            return got
    return Drive


GAP = "the upgrade to md2gdoc 0.2.0's way of syncing was interrupted, and"


class TakeOverCutShort(_Folder):
    """The review of the switch, its first finding: a take-over cut short after its Doc write (the export after
    `files.update` failing) left a state of rules 1, whose next `sync`, by release A's paths, read the Doc's new text
    as a Doc change and pulled it into the file at exit 0, 98 of 200 sampled rows changed (a fence's language, a code
    block's indent, escapes, a link). The take-over now writes the mark `taking_over` into the state before it writes
    the Doc, and a run that finds it reads the Doc first: still the Doc read before the write, it writes it; reading
    as the text sent, or the export kept after the write, it finishes the take-over; any other Doc, a person's edit in
    the gap or an import that reads otherwise than the file, which cannot be told apart, stops it, exit 3, nothing
    written, naming the two ways out, `pull --force` and `sync --replace`. It never pulls by release A's paths.

    Each row is cut before every step of its take-over in turn (`Cut`), then synced: the run ends as the take-over not
    cut ends, the file byte for byte as that run left it, the Doc as it left it, the state as it left it but for the
    Drive version, and the next run is quiet; where it stops, which only a cut between the write and the phase
    `carry` of an import that reads otherwise than the file may, `sync --replace` ends so. Two cases of each family of
    the record, 43 cases, and with MD2GDOC_ROUNDTRIP_ALL every case; then a Doc with comments, cut inside their carry
    too, which carries each once; then a person's edit in the gap, and each way out."""

    def rows(self) -> list:
        first: dict = {}
        for row in TakeOverTurnedAround().rows():
            first.setdefault(row[0], row)
        if EVERYTHING:
            return list(first.values())
        families: dict = {}
        for cid in sorted(first):
            families.setdefault(cid.split("-")[0], []).append(first[cid])
        return [row for rows in families.values() for row in rows[:2]]

    def cut_at(self, file_text: str, make, at: int | None):
        """Release A's `init`, then a `sync` cut before step `at` (None: not cut): (the drive, the steps, the exit
        or "cut")."""
        md2gdoc.state_path(self.md).unlink(missing_ok=True)
        self.md.write_bytes(file_text.encode("utf-8", "surrogatepass"))
        inner = make()
        self.assertEqual(release_a_init(str(self.md), "--no-footer", drive=inner), 0)
        cut = Cut(inner, at)
        try:
            with cut.saving():
                first = self.run_cmd(cut, "sync", "--replace")[0]  # the upgrade asked for (PT-089)
        except CutShort:
            first = "cut"
            state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
            self.assertEqual(state["rules"], md2gdoc.RULES, "a take-over cut short leaves rules 1 and its mark")
            self.assertTrue(at == 1 or md2gdoc.TAKING in state, at)
        return inner, cut.steps, first

    def taken(self, file_text: str, make, at: int | None) -> tuple:
        """`cut_at`, then the syncs after it, and `sync --replace` where the first stops: (the steps, the first exit
        or "cut", whether a run stopped, the exit of the run that ended, the file, the Doc, the state sans version,
        the drive, its output)."""
        inner, steps, first = self.cut_at(file_text, make, at)
        stopped = False
        # cut before the mark's write, the upgrade is not begun: asked for again (PT-089)
        again = ("sync",) if md2gdoc.TAKING in json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8")) \
            else ("sync", "--replace")
        code, out, err = self.run_cmd(inner, *again) if first == "cut" else (first, "", "")
        if code == md2gdoc.EXIT_MOVED and GAP in err:
            before = (self.files(), self.doc_of(inner))
            stopped = True
            code, out, err = self.run_cmd(inner, "sync", "--replace")
            self.assertNotEqual(before, (self.files(), self.doc_of(inner)))
        state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
        state.pop("version")
        return steps, first, stopped, code, self.md.read_bytes(), self.doc_of(inner), state, inner, out + err

    @staticmethod
    def doc_of(drive) -> object:
        if hasattr(drive, "docs"):
            return drive.docs["doc-1"], sorted((c["author"], c["content"], c["anchored"], tuple(c["replies"]))
                                               for c in drive.comments.get("doc-1", []))
        return drive.text

    def every_cut(self, file_text: str, make, written: tuple) -> tuple[int, list]:
        """Each cut of the take-over; `written`, the steps between the Doc's write and the phase `carry`, the only
        ones that may stop. Returns the steps and the steps that stopped."""
        steps, first, _, *clean = self.taken(file_text, make, None)
        self.assertEqual((first, clean[3]["rules"]), (0, md2gdoc.RULES_B), clean[5])
        stops = []
        for at in range(1, steps + 1):
            with self.subTest(step=at):
                got = self.taken(file_text, make, at)
                self.assertEqual(got[1], "cut")
                if got[2]:
                    stops.append(at)
                    self.assertIn(at, written)
                self.assertEqual(got[3:7], tuple(clean[:4]), got[8])
                self.assertNotIn(md2gdoc.TAKING, got[6])
                self.again_quiet(got[7])
        return steps, stops

    # rows with no stop (False) and with one (True); CB-567's, refused at `init` by R9 (PT-088), out of them
    STOPPED, STOPPED_ALL = {False: 43}, {False: 290, True: 32}

    def test_a_take_over_cut_at_each_step_is_finished_by_the_next_sync(self):
        rows = self.rows()
        self.assertGreaterEqual(len(rows), 43 if not EVERYTHING else 300)
        self.assertGreaterEqual(len({row[0].split("-")[0] for row in rows}), 23)
        steps, stopped, refused = collections.Counter(), collections.Counter(), []
        for cid, eid, file_text, last, imported, edited, was in rows:
            with self.subTest(case=cid):
                if md2gdoc.CONTROL.search(file_text):  # R9 (PT-088): no Doc to take over, `init` refused
                    drive = TakeOverDrive(last, imported)
                    self.md.write_bytes(file_text.encode("utf-8", "surrogatepass"))
                    md2gdoc.state_path(self.md).unlink(missing_ok=True)
                    self.assertEqual((release_a_init(str(self.md), "--no-footer", drive=drive), drive.calls),
                                     (md2gdoc.EXIT_MOVED, []))
                    refused.append(cid)
                    continue
                n, stops = self.every_cut(file_text, lambda: TakeOverDrive(last, imported), (3, 4, 5, 6))
                steps[n] += 1
                # a stop only where the import reads otherwise than the file and is not the Doc read before
                self.assertTrue(not stops or (not md2gdoc._reads_as(imported, file_text) and imported != last),
                                (cid, stops))
                stopped[bool(stops)] += 1
        # the mark's write, update, the settled read (export, get_doc, export), the phase `carry`, the version, the
        # state's write; the cuts after the write and before the phase `carry` stop on an import read otherwise
        self.assertEqual(set(steps), {8})
        self.assertEqual(stopped, self.STOPPED_ALL if EVERYTHING else self.STOPPED)
        self.assertEqual(refused, ["CB-567"] if EVERYTHING else [])

    def test_with_comments_each_carried_once(self):
        """Two comments, one of the token's user, deleted when carried, and one of Ann's with a reply, which Google
        does not let the token's user delete: cut before each write of the carry too, each is carried once, its
        reply once, and the orphan of Ann's stays listed as with a take-over not cut."""
        steps, _ = self.every_cut(TL, commented(), (3, 4, 5, 6))
        # the mark, update, the settled read (three), the phase `carry`, the comments read, Alpha's copy and its
        # orphan deleted, Beta's copy, its reply and the delete Google refuses, the version, the state of rules 2
        self.assertEqual(steps, 14)
        _, _, _, _, _, doc, _, drive, _ = self.taken(TL, commented(), None)
        carried = [c for c in doc[1] if c[2] is not None]
        self.assertEqual(carried, [("token user", "why alpha?\n\n(carried over a sync; by token user)", "Alpha task",
                                    ()),
                                   ("token user", "why beta?\n\n(carried over a sync; by Ann)", "Beta task",
                                    (("token user", "because\n\n(carried over a sync; by Bob)"),))])

    def run_login(self, drive, *argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": self.tmp.name + "/config"}):
            code = md2gdoc.main([argv[0], str(self.md), *argv[1:]], drive=lambda account, scope, login=True: drive)
        return code, out.getvalue(), err.getvalue()

    # A file whose Doc release 0.1.0 wrote in its own form (a code run, an escape dropped, a comment kept): a pull of
    # that Doc's export, or of the import, would show in the file (the confirmation of the second pass, `pf.py`)
    FORM = ("---\ntitle: x\n---\n\n# Tasks\n\nSome prose here with a \\* star and <!-- note -->.\n\n"
            "```python\nprint(1)\n```\n\n- [ ] Alpha task one\n- [x] Beta task two\n\nEnd.\n")
    COMMANDS = (("sync",), ("push",), ("pull",), ("pull", "--force"), ("sync", "--replace"), ("auto", "--run"),
                ("status",))

    def test_every_cut_gap_and_command(self):
        """The coarser rule of the second pass. For a cut before each step of the take-over from the mark on, a gap
        with no edit, a Doc edit, a file edit or both, and each command: the file is byte for byte what it was, but
        where the command finished the take-over and then carried the Doc's edit by rules 2, where it is that file
        with the Doc's edit in it; exit 0 only where nothing of either side was lost, or the loss was the announced
        `--replace`; a stop is exit 3 with the one line, whose way out `sync --replace` then ends it; a file edit
        alone, the take-over finished, is PD-006's refusal, exit 3, the md kept, whose way out is the same; and the
        next sync is quiet. While the mark stands `pull` and `pull --force` always refuse, exit 3."""
        import test_cli
        ran = collections.Counter()
        for at in range(2, 9):
            for gap in ("none", "doc", "file", "both"):
                for argv in self.COMMANDS:
                    with self.subTest(at=at, gap=gap, argv=argv):
                        drive, steps, first = self.cut_at(self.FORM, test_cli.FakeDrive, at)
                        self.assertEqual((steps, first), (at, "cut"))
                        if gap in ("doc", "both"):
                            drive.edit_in_ui("doc-1", "Some prose", "Some PERSON prose")
                        if gap in ("file", "both"):
                            self.md.write_text(self.FORM.replace("Beta task two", "Beta FILE two"), encoding="utf-8")
                        file_before, doc_before = self.md.read_bytes(), drive.docs["doc-1"]
                        code, out, err = self.run_login(drive, *argv)
                        state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
                        refused = code == md2gdoc.EXIT_MOVED and md2gdoc.BLOCK_REFUSED in err
                        ran[(argv[0] if argv != ("pull", "--force") else "pull --force",
                             "refused" if refused else code)] += 1
                        carried = file_before.replace(b"Some prose", b"Some PERSON prose")
                        if argv[0] in ("sync", "auto") and state["rules"] == md2gdoc.RULES_B and \
                                "--replace" not in argv:
                            self.assertIn(self.md.read_bytes(), (file_before, carried), err)
                        else:
                            self.assertEqual(self.md.read_bytes(), file_before, err)
                        if argv[0] == "pull":
                            self.assertEqual((code, state["rules"]), (md2gdoc.EXIT_MOVED, md2gdoc.RULES), err)
                            self.assertIn("pull refused: an upgrade to md2gdoc 0.2.0's way of syncing was cut short",
                                          err)
                        if refused:  # PD-006: the take-over finished, then the file's edit refused, the md kept; its
                            # way out, `sync --replace` (FORM's front matter and comment do not pair with the export)
                            self.assertEqual((state["rules"], self.md.read_bytes()), (md2gdoc.RULES_B, file_before))
                            self.assertNotIn(md2gdoc.TAKING, state)
                            code, out, err = self.run_login(drive, "sync", "--replace")
                            self.assertEqual(code, 0, err)
                        elif code == md2gdoc.EXIT_MOVED and argv[0] != "pull":
                            self.assertIn(GAP, err)
                            self.assertIn(f"`md2gdoc sync --replace {self.md}` sends the file to the Doc, overwriting "
                                          f"whatever was changed in the Doc since the interrupted run", err)
                            self.assertEqual(drive.docs["doc-1"], doc_before, "a stop writes no Doc")
                        if code == 0 and "--replace" not in argv and gap in ("doc", "both"):
                            self.assertIn("PERSON", drive.docs["doc-1"], "a Doc edit lost at exit 0")
                        if code == 0 and gap in ("file", "both"):
                            self.assertIn(b"Beta FILE two", self.md.read_bytes())
                        if code == 0 and argv[0] in ("sync", "push", "auto") and gap in ("file", "both"):
                            self.assertIn("Beta FILE two", drive.docs["doc-1"])
                        self.assertNotIn(code, (1, 2), err)
                        if md2gdoc.TAKING in json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8")):
                            kept = self.md.read_bytes()
                            code, out, err = self.run_login(drive, "sync", "--replace")
                            self.assertEqual(code, 0, err)
                            self.assertEqual(self.md.read_bytes(), kept)
                        self.again_quiet(drive)
                        self.assertNotIn(md2gdoc.TAKING,
                                         json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8")))
        # a Doc edit in the gap always stops sync, push and auto --run; the other gaps finish, and the file's edit alone
        # is then refused by PD-006
        self.assertEqual(ran[("pull", 3)] + ran[("pull --force", 3)], 2 * 7 * 4)
        self.assertEqual(ran[("sync", 3)], 7 * 2)
        self.assertEqual((ran[("push", 3)], ran[("auto", 3)]), (7 * 2, 7 * 2))
        self.assertEqual((ran[("sync", "refused")], ran[("push", "refused")], ran[("auto", "refused")]), (7, 7, 7))

    def test_a_person_s_doc_edit_in_the_gap_and_comments(self):
        """A Doc word changed between a cut take-over and the next run, before the Doc's write and after it, in each
        phase: `sync`, `push` and `auto --run` write nothing, exit 3, with the one line; `sync --replace` sends the
        file, the word gone from the Doc as that line says, every comment anchored once; the next sync quiet."""
        Drive = commented()
        for at in (2, 4, 9):
            with self.subTest(at=at):
                drive, _, first = self.cut_at(TL, Drive, at)
                self.assertEqual(first, "cut")
                drive.edit_in_ui("doc-1", "Some prose", "Some PERSON prose")
                before = (self.files(), self.doc_of(drive))
                for argv in (("sync",), ("push",), ("auto", "--run"), ("pull",), ("pull", "--force")):
                    code, out, err = self.run_login(drive, *argv)
                    self.assertEqual(code, md2gdoc.EXIT_MOVED, (argv, out, err))
                    if argv[0] != "pull":
                        self.assertIn(f"{'sync' if argv[0] == 'auto' else argv[0]} refused: {GAP}", err)
                    self.assertEqual((self.files(), self.doc_of(drive)), before, argv)
                code, out, err = self.run_cmd(drive, "sync", "--replace")
                self.assertEqual(code, 0, err)
                state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
                self.assertEqual(state["rules"], md2gdoc.RULES_B)
                self.assertNotIn(md2gdoc.TAKING, state)
                self.assertEqual(self.md.read_text(encoding="utf-8"), TL)
                self.assertNotIn("PERSON", drive.docs["doc-1"])
                anchored = sorted(re.sub(r"\n\n\(carried over a sync; by .*\)\Z", "", c["content"])
                                  for c in drive.comments["doc-1"] if c["anchored"])
                self.assertEqual(anchored, ["why alpha?", "why beta?"])
                self.again_quiet(drive)

    def test_front_matter_cut_at_each_step_never_stops(self):
        """FM-001, Google's recorded import as the Doc: the file with front matter read as itself, so a cut between
        the write and the phase `carry` finishes and never stops (`_reads_as` read the two sides otherwise)."""
        row = next(r for r in TakeOverTurnedAround().rows() if r[0] == "FM-001")
        cid, eid, file_text, last, imported, edited, was = row
        self.assertTrue(md2gdoc._reads_as(imported, file_text))
        steps, stops = self.every_cut(file_text, lambda: TakeOverDrive(last, imported), ())
        self.assertEqual((steps, stops), (8, []))
        self.assertEqual(self.every_cut(self.FORM, __import__("test_cli").FakeDrive, ())[1], [])

    def test_the_mark_stops_a_pull_and_is_named_by_status_and_a_dry_run(self):
        """A run cut short after the mark: `pull` and `pull --force` refuse, exit 3, nothing written, since the Doc
        may hold the file already as Google's import gave it; `status` and a dry run name the take-over to finish,
        a dry run changing nothing; `push` finishes it and then pushes the file's change on rules 2."""
        import test_cli
        drive = test_cli.FakeDrive()
        self.md.write_text(TL, encoding="utf-8")
        self.assertEqual(release_a_init(str(self.md), "--no-footer", drive=drive), 0)
        cut = Cut(drive, 7)  # the Doc written and read, the phase `carry` kept, the version lost
        with self.assertRaises(CutShort), cut.saving():
            self.run_cmd(cut, "sync", "--replace")  # the upgrade asked for (PT-089)
        state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual((state["rules"], state[md2gdoc.TAKING]["phase"]), (md2gdoc.RULES, "carry"))
        self.md.write_text(TL.replace("Alpha", "Omega"), encoding="utf-8")
        before = (self.files(), dict(drive.docs))
        for argv in (("pull",), ("pull", "--force"), ("pull", "--force", "--dry-run"), ("pull", "--dry-run")):
            code, out, err = self.run_cmd(drive, *argv)
            self.assertEqual(code, md2gdoc.EXIT_MOVED, (argv, out, err))
            self.assertIn("pull refused: an upgrade to md2gdoc 0.2.0's way of syncing was cut short", err)
        for argv in (("status",), ("status", "--dry-run"), ("sync", "--dry-run"), ("push", "--dry-run")):
            code, out, err = self.run_cmd(drive, *argv)
            self.assertEqual(code, 0, (argv, err))
            self.assertIn(f"`md2gdoc sync {self.md}` finishes it", out, argv)
        self.assertEqual((self.files(), dict(drive.docs)), before)
        code, out, err = self.run_cmd(drive, "push")
        self.assertEqual(code, 0, err)
        self.assertIn(f"finished the upgrade of {self.md} to md2gdoc 0.2.0's way of syncing, which an earlier run "
                      f"began", out)
        self.assertIn("Omega task one", drive.docs["doc-1"])
        self.assertEqual(json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))["rules"],
                         md2gdoc.RULES_B)
        self.assertNotIn(md2gdoc.TAKING, json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8")))
        self.again_quiet(drive)
        self.assertEqual(self.md.read_text(encoding="utf-8"), TL.replace("Alpha", "Omega"))

    def test_a_mark_that_cannot_be_read_stops_and_sync_replace_ends_it(self):
        """The second pass, `dmg.py`: a mark of an unknown phase, or damaged, made every command raise. Now it is
        the same stop, exit 3 with the one line, `pull` and `pull --force` refuse, and `sync --replace` sends the
        file, leaves rules 2 with the mark gone, carries the comments the mark holds whole and says how many it
        could not; no line advises restoring the state file from git."""
        for name, spoil in (("phase", lambda m: {**m, "phase": "weird"}), ("text", lambda m: {"text": 3}),
                            ("offset", lambda m: {**m, "comments": [{**c, "offset": True} for c in m["comments"]]}),
                            ("comment", lambda m: {**m, "phase": "weird",
                                                   "comments": [m["comments"][0], {"id": 5}]}),
                            ("not a dict", lambda m: "x")):
            with self.subTest(name):
                drive, _, first = self.cut_at(TL, commented(), 4)
                self.assertEqual(first, "cut")
                state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
                md2gdoc.state_path(self.md).write_text(
                    json.dumps({**state, md2gdoc.TAKING: spoil(state[md2gdoc.TAKING])}), encoding="utf-8")
                before = (self.files(), self.doc_of(drive))
                for argv in (("sync",), ("push",), ("pull",), ("pull", "--force"), ("auto", "--run")):
                    code, out, err = self.run_login(drive, *argv)
                    self.assertEqual(code, md2gdoc.EXIT_MOVED, (argv, err))
                    self.assertNotIn("from git", err)
                    if argv[0] != "pull":
                        self.assertIn(f"{GAP} its record in case.md.gdoc.json cannot be read", err)
                    self.assertEqual((self.files(), self.doc_of(drive)), before, argv)
                code, out, err = self.run_login(drive, "status")
                self.assertEqual(code, 0, err)
                code, out, err = self.run_login(drive, "sync", "--replace")
                self.assertEqual(code, 0, err)
                self.assertNotIn("from git", out + err)
                self.assertEqual(self.md.read_text(encoding="utf-8"), TL)
                state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
                self.assertEqual(state["rules"], md2gdoc.RULES_B)
                self.assertNotIn(md2gdoc.TAKING, state)
                if name == "comment":
                    self.assertIn("case.md.gdoc.json's record of the Doc's comments could not be read whole", err)
                self.again_quiet(drive)


    def test_a_key_of_any_value_is_a_mark(self):
        """The third pass: `"taking_over": null` read as no mark, and release A's paths pulled the Doc's new text at
        exit 0. The key's presence is the mark; any value that is not a readable one is the unreadable mark: every
        command writes nothing, `pull` names `sync --replace` with its warning, and `sync --replace` ends it."""
        for value in (None, False, 0, "", [], {}):
            with self.subTest(value=value):
                drive, _, first = self.cut_at(TL, commented(), 4)
                state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
                md2gdoc.state_path(self.md).write_text(json.dumps({**state, md2gdoc.TAKING: value}), encoding="utf-8")
                before = (self.files(), self.doc_of(drive))
                for argv in (("sync",), ("push",), ("pull",), ("pull", "--force"), ("auto", "--run")):
                    code, out, err = self.run_login(drive, *argv)
                    self.assertEqual(code, md2gdoc.EXIT_MOVED, (argv, err))
                    self.assertEqual((self.files(), self.doc_of(drive)), before, argv)
                code, out, err = self.run_login(drive, "pull")
                self.assertIn(f"`md2gdoc sync --replace {self.md}` sends the file to the Doc, overwriting whatever was "
                              f"changed in the Doc since the interrupted run", err)
                self.assertIn("sync --replace", self.run_login(drive, "status")[1])
                code, out, err = self.run_login(drive, "sync", "--replace")
                self.assertEqual(code, 0, err)
                self.assertEqual(self.md.read_text(encoding="utf-8"), TL)
                self.assertIn("record of the Doc's comments could not be read whole", err)
                self.again_quiet(drive)

    def test_a_mark_without_its_comments_says_so(self):
        """The third pass: a mark with no `comments` but with `before`: `sync --replace` left every comment without
        its anchor and said nothing. It says in one line that the Doc's comments could not be carried, and how many
        the Doc held."""
        for at in (2, 4):
            with self.subTest(at=at):
                drive, _, first = self.cut_at(TL, commented(), at)
                state = json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))
                mark = {k: v for k, v in state[md2gdoc.TAKING].items() if k != "comments"}
                md2gdoc.state_path(self.md).write_text(json.dumps({**state, md2gdoc.TAKING: mark}), encoding="utf-8")
                self.assertEqual(self.run_login(drive, "sync")[0], md2gdoc.EXIT_MOVED)
                code, out, err = self.run_login(drive, "sync", "--replace")
                self.assertEqual(code, 0, err)
                said = [line for line in err.splitlines()
                        if "record of the Doc's comments could not be read whole" in line]
                self.assertEqual(len(said), 1, err)
                # before the write each still stood on its words and is carried from there; after it, none was
                self.assertIn(f"of the 2 comments the Doc held, {2 if at == 2 else 0} were put back", said[0])
                anchored = [c for c in drive.comments["doc-1"] if c["anchored"]]
                self.assertEqual(len(anchored), 2 if at == 2 else 0)
                self.again_quiet(drive)

    def test_edits_only_refuses_while_the_mark_stands(self):
        """The third pass: `sync --edits-only` and `push --edits-only` replaced the whole Doc while the mark stood.
        They refuse, exit 3, nothing written, nor `edits_only` remembered; `md2gdoc sync` then finishes it."""
        for argv in (("sync", "--edits-only"), ("push", "--edits-only")):
            with self.subTest(argv=argv):
                drive, _, first = self.cut_at(TL, commented(), 4)
                before = (self.files(), self.doc_of(drive))
                code, out, err = self.run_login(drive, *argv)
                self.assertEqual(code, md2gdoc.EXIT_MOVED, err)
                self.assertIn("an upgrade to md2gdoc 0.2.0's way of syncing is unfinished", err)
                self.assertIn(f"`md2gdoc sync {self.md}`, without --edits-only, finishes it", err)
                self.assertEqual((self.files(), self.doc_of(drive)), before)
                code, out, err = self.run_login(drive, "sync")
                self.assertEqual(code, 0, err)
                self.assertEqual(self.md.read_text(encoding="utf-8"), TL)
                self.again_quiet(drive)


class SwitchReview(unittest.TestCase):
    """The review of the switch, its findings 3 to 5, with release A's fake Drive (tests/test_cli.py): `init` with
    the Docs API off; what a user meets on a state of rules 2 that no test held, the refusal of a pending suggestion,
    an unattended run's conflict and a file group's `files` edited (`split_held`); and the line a dry run and
    `status` add on a state of rules 1, the take-over the next sync makes."""

    TEXT = "# Tasks\n\nSome prose here.\n\n- [ ] Alpha task one\n- [x] Beta task two\n\nEnd.\n"

    def setUp(self):
        import test_cli
        self.C = test_cli
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.md = self.dir / "tasks.md"
        self.md.write_text(self.TEXT, encoding="utf-8")
        self.drive = test_cli.FakeDrive()
        env = mock.patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": str(self.dir / "config")})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cmd(self, *argv, md: Path | None = None) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = md2gdoc.main([argv[0], str(md or self.md), *argv[1:]],
                                drive=lambda account, scope, login=True: self.drive)
        return code, out.getvalue(), err.getvalue()

    def state(self, md: Path | None = None) -> dict:
        return json.loads(md2gdoc.state_path(md or self.md).read_text(encoding="utf-8"))

    def everything(self) -> tuple:
        return (self.md.read_bytes(), md2gdoc.state_path(self.md).read_bytes(), dict(self.drive.docs),
                [c for c in self.drive.calls if c in WRITES + ("insert_comment", "delete_comment", "reply")])

    def test_init_with_the_docs_api_off_makes_rules_1_and_the_first_run_with_it_on_takes_it_over(self):
        """Finding 3: `init` made a state of rules 2 with the Docs API off, and every later `sync` then exit 1. Now
        rules 1, said in one line; the tool works as 0.1.0 did, each push the whole replace, not refused by
        `avoid_whole_replace` (PT-089), since no upgrade can be made; the line that it is not taken over is short and
        leaves the exit as it is; with the API on, the next sync is refused, and a sync given --replace takes it
        over."""
        for footer in ((), ("--no-footer",)):
            with self.subTest(footer=footer):
                md = self.dir / f"api{len(footer)}.md"
                md.write_text(self.TEXT, encoding="utf-8")
                self.drive = self.C.FakeDrive()
                self.drive.docs_api_enabled = False
                code, out, err = self.run_cmd("init", *footer, md=md)
                self.assertEqual((code, self.state(md)["rules"]), (0, md2gdoc.RULES), err)
                said = [line for line in err.splitlines() if "Docs API is not enabled" in line]
                self.assertEqual(said, [md2gdoc.NO_API_RULES.format(md)])
                # a state of rules 1 writes the old label on both sides (`rules_1_label`, PT-059)
                self.assertEqual(md2gdoc.FOOTER_LABEL_OLD in md.read_text(encoding="utf-8"), not footer)
                self.assertEqual(md2gdoc.FOOTER_LABEL_OLD in self.drive.docs["doc-1"], not footer)
                md.write_text(md.read_text(encoding="utf-8").replace("Some prose", "Some FILE prose"),
                              encoding="utf-8")
                code, out, err = self.run_cmd("sync", *footer, md=md)
                self.assertEqual(code, 0, err)
                self.assertIn("by a whole replace (docs_api)", out)
                self.assertIn("not upgraded to md2gdoc 0.2.0's way of syncing: it needs the Docs API, which cannot "
                              "read this Doc", out.splitlines())
                self.assertIn("Some FILE prose", self.drive.docs["doc-1"])
                self.drive.edit_in_ui("doc-1", "Beta task two", "Beta task DOC")
                code, out, err = self.run_cmd("sync", *footer, md=md)
                self.assertEqual((code, self.state(md)["rules"]), (0, md2gdoc.RULES), err)
                self.assertIn("Beta task DOC", md.read_text(encoding="utf-8"))
                code, out, err = self.run_cmd("sync", *footer, md=md)
                self.assertEqual(code, 0, err)
                self.assertIn("in sync", out)
                self.drive.docs_api_enabled = True
                code, out, err = self.run_cmd("sync", *footer, md=md)
                self.assertEqual((code, self.state(md)["rules"]), (md2gdoc.EXIT_MOVED, md2gdoc.RULES), err)
                self.assertIn("does not do unasked while avoid_whole_replace is true", err)
                code, out, err = self.run_cmd("sync", "--replace", *footer, md=md)
                self.assertEqual((code, self.state(md)["rules"]), (0, md2gdoc.RULES_B), err)
                self.assertRegex(out, UPGRADED)
                code, out, err = self.run_cmd("sync", *footer, md=md)
                self.assertEqual((code, err), (0, ""))
                self.assertIn("in sync", out)
                text = md.read_text(encoding="utf-8")
                self.assertIn("Some FILE prose", text)
                self.assertIn("Beta task DOC", text)

    def test_init_doc_with_the_docs_api_off_attaches_on_rules_1(self):
        doc_id = self.drive.make_by_hand("# Hand\n\nA person's words.\n")
        self.drive.docs_api_enabled = False
        hand = self.dir / "hand.md"
        code, out, err = self.run_cmd("init", "--doc", doc_id, md=hand)
        self.assertEqual((code, self.state(hand)["rules"]), (0, md2gdoc.RULES), err)
        self.assertIn(md2gdoc.NO_API_RULES.format(hand), err.splitlines())
        self.assertIn("A person's words.", hand.read_text(encoding="utf-8"))
        code, out, err = self.run_cmd("sync", md=hand)
        self.assertEqual(code, 0, err)
        self.assertIn("in sync", out)

    def test_a_pending_suggestion_refuses_every_command_that_reads_the_doc_on_rules_2(self):
        """Finding 4: `sync`, `push`, `pull`, `pull --force`, `--replace`: exit 3, nothing written, either side."""
        for argv in (("sync",), ("sync", "--replace"), ("push",), ("push", "--replace"), ("pull",),
                     ("pull", "--force"), ("auto", "--run")):
            with self.subTest(argv=argv):
                self.md.write_text(self.TEXT, encoding="utf-8")
                md2gdoc.state_path(self.md).unlink(missing_ok=True)
                self.drive = self.C.FakeDrive()
                self.assertEqual(self.run_cmd("init", "--no-footer")[0], 0)
                self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)
                if argv[0] != "pull":  # a pull refuses a changed file first, as it says
                    self.md.write_text(self.TEXT.replace("Some prose", "Some FILE prose"), encoding="utf-8")
                self.drive.suggest_in_ui("doc-1", "End.", "End, suggested.")
                before = self.everything()
                code, out, err = self.run_cmd(*argv)
                self.assertEqual(code, md2gdoc.EXIT_MOVED, (out, err))
                self.assertIn(f"{argv[0] if argv[0] != 'auto' else 'sync'} refused: the Doc holds 1 pending "
                              f"suggestion", err)
                self.assertEqual(self.everything(), before)

    def test_an_unattended_conflict_on_rules_2_writes_nothing(self):
        """Finding 4: `auto --run` on a conflict of rules 2: exit 2, the file, the state and the Doc as they were, one
        line in the log; a sync by hand then writes the markers."""
        self.assertEqual(self.run_cmd("init", "--no-footer")[0], 0)
        self.md.write_text(self.TEXT.replace("Beta task two", "Beta FILE"), encoding="utf-8")
        self.drive.edit_in_ui("doc-1", "Beta task two", "Beta DOC")
        before = self.everything()
        code, out, err = self.run_cmd("auto", "--run")
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT, err)
        self.assertIn("an unattended run writes neither", err)
        self.assertEqual(self.everything(), before)
        log = (self.dir / "config" / "default" / md2gdoc.AUTO_LOG).read_text(encoding="utf-8").splitlines()
        self.assertEqual([(json.loads(line)["exit"], json.loads(line)["reason"]) for line in log], [(2, "conflict")])
        code, out, err = self.run_cmd("sync")
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT)
        self.assertIn(f"<<<<<<< {md2gdoc.OURS}", self.md.read_text(encoding="utf-8"))

    def test_a_files_edit_the_doc_has_not_seen_refuses_on_rules_2(self):
        """Finding 4, `split_held` on rules 2: `files` edited in the state so that a file of the group is taken out,
        and the Doc changed inside it: `sync`, its dry run and `pull --force` refuse, exit 3, nothing written; the
        edit undone, the sync carries the Doc's change into that file."""
        notes = self.dir / "notes.md"
        notes.write_text("# Notes\n\nN-001 Write the plan.\n", encoding="utf-8")
        third = self.dir / "third.md"
        third.write_text("Third file.\n", encoding="utf-8")
        self.assertEqual(self.run_cmd("init", str(notes), str(third), "--no-footer")[0], 0)
        state = self.state()
        self.assertEqual(state["rules"], md2gdoc.RULES_B)
        md2gdoc.state_path(self.md).write_text(json.dumps({**state, "files": ["third.md"]}), encoding="utf-8")
        self.drive.edit_in_ui("doc-1", "N-001 Write", "N-001 Rewrite")
        before = (self.everything(), notes.read_bytes(), third.read_bytes())
        for argv in (("sync", "--dry-run"), ("sync",), ("pull", "--force")):
            code, out, err = self.run_cmd(*argv, "--json")
            obj = json.loads(out)
            self.assertEqual((code, obj["reason"]), (md2gdoc.EXIT_MOVED, "refused_marks"), argv)
            self.assertEqual((self.everything(), notes.read_bytes(), third.read_bytes()), before, argv)
        md2gdoc.state_path(self.md).write_text(json.dumps(state), encoding="utf-8")
        code, out, err = self.run_cmd("sync")
        self.assertEqual(code, 0, err)
        self.assertIn("N-001 Rewrite", notes.read_text(encoding="utf-8"))
        self.assertIn("in sync", self.run_cmd("sync")[1])

    def test_a_dry_run_and_status_on_rules_1_name_the_take_over(self):
        """Finding 5: `status` on a state of rules 1 says in one line that the next sync takes the Doc over by one
        whole replace, comments carried, or, for an edits-only file, that it waits for --replace; nothing written.
        `sync --dry-run` and `push --dry-run`, the Doc as its snapshot, say the take-over they would make at once
        (PT-085); with the Doc changed, release A's dry run and the line of `status`. On rules 2 no such line. Where
        `avoid_whole_replace` is true, the default, `status` says the next sync is refused and the dry runs are
        that refusal (PT-089); the rest with it false in the state file."""
        self.assertEqual(release_a_init(str(self.md), "--no-footer", drive=self.drive), 0)
        before = self.everything()
        refused = f"with the Docs API on, the next sync is refused: {md2gdoc.unasked_upgrade(self.md, self.state())}"
        for argv in (("status",), ("status", "--dry-run")):
            code, out, err = self.run_cmd(*argv)
            self.assertEqual((code, out.splitlines().count(refused)), (0, 1), (argv, out))
        for argv in (("sync", "--dry-run"), ("push", "--dry-run")):
            code, out, err = self.run_cmd(*argv, "--json")
            self.assertEqual((code, json.loads(out)["reason"]), (md2gdoc.EXIT_MOVED, "refused_upgrade"), argv)
        self.assertEqual(self.everything(), before)
        asked(self.md)
        line = (f"the next sync upgrades {self.md} to md2gdoc 0.2.0's way of syncing: it replaces the whole gdoc once "
                f"with {self.md} as it stands, comments put back; if the gdoc changed since the last sync, it first "
                f"merges that change as md2gdoc 0.1.0 did, which rewrites {self.md} as Google exports it, and prints "
                f"the diff")
        now = (f"would upgrade {self.md} to md2gdoc 0.2.0's way of syncing: it would replace the whole gdoc "
               f"https://docs.google.com/document/d/doc-1/edit once with {self.md} as it stands, comments put back, "
               f"and {self.md} would not change")
        before = self.everything()
        for argv in (("sync", "--dry-run"), ("push", "--dry-run"), ("status",), ("status", "--dry-run")):
            said = line if argv[0] == "status" else now
            code, out, err = self.run_cmd(*argv)
            self.assertEqual(code, 0, err)
            self.assertEqual(out.splitlines().count(said), 1, (argv, out))
            code, out, err = self.run_cmd(*argv, "--json")
            self.assertIn(said, json.loads(out)["message"].splitlines(), argv)
        self.assertEqual(self.everything(), before)
        self.drive.edit_in_ui("doc-1", "End.", "End, in the Doc.")
        before = self.everything()
        code, out, err = self.run_cmd("sync", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines().count(line), 1, out)
        self.assertIn("(merged)", out)
        self.assertEqual(self.everything(), before)
        self.drive.edit_in_ui("doc-1", "End, in the Doc.", "End.")
        state = self.state()
        md2gdoc.state_path(self.md).write_text(json.dumps({**state, "edits_only": True}), encoding="utf-8")
        code, out, err = self.run_cmd("status")
        self.assertIn(f"not upgraded to md2gdoc 0.2.0's way of syncing until `md2gdoc sync {self.md} --replace`", out)
        md2gdoc.state_path(self.md).write_text(json.dumps(state), encoding="utf-8")
        self.assertRegex(self.run_cmd("sync")[1], UPGRADED)
        for argv in (("sync", "--dry-run"), ("status",)):
            self.assertNotIn("upgrade", self.run_cmd(*argv)[1], argv)


# The words a person who never read the docs cannot follow (PT-087), in nothing md2gdoc prints on the upgrade's paths
OLD_WORDS = re.compile(r"(?i:take-over|take over|taken over|rules [12]\b|new rules|older rules)|release A\b|PD-005|"
                       r"hole W\d")


class HookDrive:
    """A mixin for release A's fake Drive: `act(drive, doc_id, n)` at its `n`-th export, whose text, where it
    returns one, is put after the export, so that two exports never agree."""

    at, count, act = 0, 0, None

    def export(self, doc_id):
        self.count += 1
        more = self.act(self, doc_id, self.count) if self.act else None
        return super().export(doc_id) + (more if isinstance(more, str) else "")


class UpgradeSaysUpgrade(unittest.TestCase):
    """PT-087: the upgrade, the one-time step that brings a file last synced by md2gdoc 0.1.0 to 0.2.0's way of
    syncing (the code's take-over), says upgrade in words a person who never read the docs follows. On each of its
    paths, and in `--help` and each command's, nothing printed, stdout or stderr, a `--json` object's `message` and
    `why` among them, holds take-over, take over, taken over, release A, PD-005, rules 1 or rules 2: made at once by
    `sync`, `push` and `auto --run`, and their dry runs; `status` before it; a Doc changed, synced 0.1.0's way first,
    a conflict among them; an edits-only file; the Docs API off; a pending suggestion; a person typing; and an
    upgrade cut short, the Doc changed since and its record unreadable. On release A's fake Drive; no call to Google."""

    TEXT = TakeOverKeepsTheMd.TEXT
    EDITED = TakeOverKeepsTheMd.EDITED
    PLAIN = "# Tasks\n\nSome prose here.\n\nEnd.\n"  # an md whose 0.1.0 sync is edits, so it ends at exit 0

    def setUp(self):
        import test_cli
        self.C = test_cli
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.md = Path(self.tmp.name) / "notes.md"
        env = mock.patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": self.tmp.name + "/config"})
        env.start()
        self.addCleanup(env.stop)

    def said(self, drive, *argv, want: str | None = None) -> tuple[int, str, str]:
        """One command, whose stdout and stderr hold none of OLD_WORDS, and `want` where given; with --json, its
        object's `message` and `why` neither."""
        out, err = io.StringIO(), io.StringIO()
        stopped = ""
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = md2gdoc.main([argv[0], str(self.md), *argv[1:]], drive=lambda account, scope, login=True: drive)
            except SystemExit as e:  # what the command line prints of it, exit 1
                code, stopped = md2gdoc.EXIT_ERROR, f"{e.code}\n"
        out, err = out.getvalue(), err.getvalue() + stopped
        texts = [out, err]
        if "--json" in argv:
            obj = json.loads(out)
            texts += [obj.get("message", ""), str(obj.get("why", "")), str(obj.get("upgrade", ""))]
        for text in texts:
            self.assertIsNone(OLD_WORDS.search(text), (argv, text))
        if want is not None:
            self.assertIn(want, out + err, argv)
        return code, out, err

    def made(self, drive, text: str | None = None, edited: str | None = None) -> None:
        """A state of rules 1, as md2gdoc 0.1.0's `init` made it, then the md edited."""
        self.md.write_text(text or self.TEXT, encoding="utf-8")
        md2gdoc.state_path(self.md).unlink(missing_ok=True)
        self.assertEqual(release_a_init(str(self.md), "--no-footer", drive=drive), 0)
        self.md.write_text(edited or self.EDITED, encoding="utf-8")

    def state(self) -> dict:
        return json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))

    def test_help(self):
        for argv in ((), ("init",), ("pull",), ("push",), ("sync",), ("status",), ("auto",)):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
                md2gdoc.main([*argv, "--help"])
            self.assertIsNone(OLD_WORDS.search(out.getvalue()), argv)
            self.assertIn("upgrade" if not argv or argv[0] in ("push", "sync") else "usage", out.getvalue(), argv)

    def test_made_at_once(self):
        for argv in (("sync",), ("push",), ("auto", "--run")):
            with self.subTest(argv=argv):
                drive = self.C.FakeDrive()
                self.made(drive)
                self.said(drive, "status", want="the next sync is refused: ")  # unasked (PT-089)
                self.said(drive, *argv, "--dry-run", want="does not do unasked")
                code, out, _ = self.said(drive, *argv, "--json")
                self.assertEqual((code, json.loads(out)["reason"]), (md2gdoc.EXIT_MOVED, "refused_upgrade"))
                asked(self.md)
                self.said(drive, "status", want="the next sync upgrades")
                self.said(drive, "status", "--json")
                self.said(drive, *argv, "--dry-run", want="would upgrade")
                code, out, _ = self.said(drive, *argv, "--dry-run", "--json")
                self.assertEqual(json.loads(out)["reason"], "upgraded")
                code, out, _ = self.said(drive, *argv, "--json")
                self.assertEqual((code, json.loads(out)["reason"], json.loads(out)["upgraded"]), (0, "upgraded", True))
                self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)

    def test_the_doc_changed_first(self):
        drive = self.C.FakeDrive()
        self.made(drive)
        asked(self.md)
        drive.edit_in_ui("doc-1", "End.", "End, in the Doc.")
        self.said(drive, "status", want="the next sync upgrades")
        self.said(drive, "sync", "--dry-run", want="the next sync upgrades")
        self.assertEqual(self.said(drive, "push")[0], md2gdoc.EXIT_MOVED)
        code, out, err = self.said(drive, "sync", want="upgraded ")
        self.assertEqual(code, 0, err)
        self.assertIn("was rewritten as md2gdoc 0.1.0 does", err)
        drive = self.C.FakeDrive()  # a conflict: synced 0.1.0's way, its markers written, not upgraded
        self.made(drive, edited=self.EDITED.replace("End.", "End, in the md."))
        drive.edit_in_ui("doc-1", "End.", "End, in the gdoc.")
        self.assertEqual(self.said(drive, "sync", "--replace", want="the markers mark")[0], md2gdoc.EXIT_CONFLICT)
        self.assertEqual(self.state()["rules"], md2gdoc.RULES)

    def test_each_reason_it_is_not_made(self):
        drive = self.C.FakeDrive()  # edits-only, the option false: it waits for --replace
        self.made(drive, self.PLAIN, self.PLAIN.replace("here", "there"))
        md2gdoc.state_path(self.md).write_text(json.dumps({**self.state(), "edits_only": True,
                                                           "avoid_whole_replace": False}), encoding="utf-8")
        self.said(drive, "status", want="not upgraded")
        self.said(drive, "sync", want="not upgraded")
        self.said(drive, "sync", "--replace", "--json", want="upgraded")
        drive = self.C.FakeDrive()  # the Docs API off, at init and after it
        drive.docs_api_enabled = False
        self.md.write_text(self.PLAIN, encoding="utf-8")
        md2gdoc.state_path(self.md).unlink(missing_ok=True)
        self.said(drive, "init", "--no-footer", want="Docs API is not enabled")
        self.md.write_text(self.PLAIN.replace("here", "there"), encoding="utf-8")
        self.said(drive, "sync", want="not upgraded")
        drive = self.C.FakeDrive()  # a pending suggestion: 0.1.0's refusal
        self.made(drive)
        drive.suggest_in_ui("doc-1", "End.", "End, suggested.")
        self.assertEqual(self.said(drive, "sync", "--replace", "--json", want="pending suggestion")[0],
                         md2gdoc.EXIT_MOVED)
        typing = type("Typing", (TypingDrive, self.C.FakeDrive), {})()  # a person typing: 0.1.0's way, then it
        self.made(typing)
        typing.at, typing.count = 3, 0
        self.said(typing, "sync", "--replace", want="upgraded ")

    def hooked(self, act, wants: tuple[str, ...]) -> None:
        """A gdoc changed since the last sync, so the sync runs 0.1.0's way first and then tries the upgrade, with
        `act` done to the drive at its `at`-th export and, where `act` says so, at each one after: run for each `at`
        until every one of `wants` was printed by some run, each run's words held to OLD_WORDS by `said`."""
        seen = ""
        for at in range(1, 25):
            drive = type("Hooked", (HookDrive, self.C.FakeDrive), {})()
            self.made(drive)
            drive.edit_in_ui("doc-1", "End.", "End, in the Doc.")
            drive.at, drive.count, drive.act = at, 0, act
            seen += "".join(self.said(drive, "sync", "--replace")[1:])
            if all(w in seen for w in wants):
                return
        self.fail(f"not printed: {[w for w in wants if w not in seen]}")

    def test_each_reason_this_time(self):
        """The upgrade tried after a sync 0.1.0's way and not made this run: a pending suggestion, the md or the
        gdoc changed, its read stopped; and a read after the upgrade's write that did not settle, which the next
        sync finishes."""
        not_now = "not upgraded to md2gdoc 0.2.0's way of syncing this time: "
        md = self.md
        self.hooked(lambda d, i, n: n == d.at and d.suggest_in_ui(i, "Item", "Item, suggested"),
                    (not_now + "the Doc holds a pending suggestion",))
        self.hooked(lambda d, i, n: n == d.at and md.write_text(md.read_text(encoding="utf-8") + "\nAdded.\n",
                                                                encoding="utf-8"),
                    (not_now + f"{md} changed since the last sync",))
        self.hooked(lambda d, i, n: n == d.at and d.edit_in_ui(i, "Item", "Item typed"),
                    (not_now + "the Doc changed since the last sync", not_now + "the Doc changed while it was read"))
        self.hooked(lambda d, i, n: n >= d.at and f"\n\nNoise {n}.\n",
                    (not_now + "md2gdoc: the Doc's export did not settle", "the next sync finishes the upgrade"))

    def cut(self, drive, at: int) -> None:
        """An upgrade cut short before step `at` of it (`Cut`), the state holding its mark."""
        self.md.write_text(TL, encoding="utf-8")
        md2gdoc.state_path(self.md).unlink(missing_ok=True)
        self.assertEqual(release_a_init(str(self.md), "--no-footer", drive=drive), 0)
        cut = Cut(drive, at)
        with self.assertRaises(CutShort), cut.saving(), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            md2gdoc.main(["sync", str(self.md), "--replace"], drive=lambda account, scope, login=True: cut)
        self.assertIn(md2gdoc.TAKING, self.state())

    def test_cut_short(self):
        drive = commented()()
        self.cut(drive, 4)
        self.said(drive, "status", want="was cut short")
        self.said(drive, "sync", "--dry-run", "--json", want="upgrade_unfinished")
        self.said(drive, "pull", "--json", want="refused_upgrade_unfinished")
        self.said(drive, "sync", "--edits-only", want="is unfinished")
        self.said(drive, "push", "--edits-only", "--json", want="refused_upgrade_unfinished")
        self.said(drive, "sync", want="finished the upgrade")
        drive = commented()()  # the Doc changed since
        self.cut(drive, 4)
        drive.edit_in_ui("doc-1", "Some prose", "Some PERSON prose")
        self.said(drive, "sync", want="was interrupted")
        self.said(drive, "push", "--json", want="refused_upgrade_changed")
        self.said(drive, "auto", "--run", want="was interrupted")
        self.said(drive, "sync", "--replace", want="finished the upgrade")
        drive = commented()()  # its record unreadable
        self.cut(drive, 4)
        md2gdoc.state_path(self.md).write_text(json.dumps({**self.state(), md2gdoc.TAKING: "x"}), encoding="utf-8")
        self.said(drive, "sync", want="cannot be read")
        self.said(drive, "pull", want="cannot be read")
        self.said(drive, "status", want="cannot be read")
        self.said(drive, "sync", "--replace")
        self.assertEqual(self.state()["rules"], md2gdoc.RULES_B)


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
        code, out, err = self.sync_written(drive)
        self.assertEqual((code, announced(err)), (0, ""), out)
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
                    code, out, err = self.sync_written(drive)
                    self.assertEqual((code, announced(err)), (0, ""))
                    self.assertEqual(self.md.read_text(encoding="utf-8"), answered)
                    writes = [c for c in drive.calls[calls:] if c in WRITES]
                    if same:
                        self.assertEqual((drive.text, writes), (before, []), "no change: the Doc as before")
                    else:  # by requests where the model holds the Doc, else refused and then given --replace
                        self.assertEqual(writes, ["update"] if self.replaced else ["batch_update"])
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
        often than the file or the Doc holds it, nothing is put back, and the file's lines go to the Doc. The second
        guard's input, a conflict answered with the file's side while the Doc changes the place again, no longer
        starts from a conflict since the eighth repair: the file's change and the Doc's are of other lines and
        merge, so that guard is reached by no test now."""
        base = "- d a\n- d a\n- a c\n- a d\n- d b\n- a c\n"
        mine = "- d a\n- d a\n- a c\n- a d\n- d b\n- d b\n"
        self.put(mine, state_b(base, base))
        drive = ExportDrive("- d a\n- d b\n- a c\n- a d\n- a c\n")
        self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
        self.md.write_text(mine, encoding="utf-8")
        drive.text = "- d a\n- d b\n- a c\n- b c D0\n- a d\n- a c\n"
        self.assertEqual(self.sync_written(drive)[0], 0)
        self.assertEqual((self.md.read_text(encoding="utf-8"), drive.text.replace("  \n", "\n")),  # by requests since
                         ("- d a\n- d a\n- a c\n- b c D0\n- a d\n- d b\n- d b\n",) * 2)  # the second live run
        base, mine = "- c d\n- a b\n- b a\n- b c\n", "- c d F1\n- a b\n- b a\n- b c\n"
        self.put(mine, state_b(base, base))
        drive = ExportDrive("- c d\n- b a\n- b a\n- b c D1b\n")
        # the eighth repair: the file's change and the Doc's are of other lines, one for one, and merge
        self.assertEqual((self.run_cmd(drive, "sync")[0], self.md.read_text(encoding="utf-8")),
                         (0, "- c d F1\n- b a\n- b a\n- b c D1b\n"))

    def test_a_conflict_inside_a_stop_is_one_conflict(self):
        """Both sides changed a place the carry also stopped: never a conflict inside a conflict, but one, the file's
        side above, the Doc's below; either kept is that side's text and leaves no marker line. The Doc's side holds
        its two items as the Doc does, with no blank line between them (the ninth repair, item 3: `_tightened`). Since
        the nineteenth repair a stop inside a list takes in the whole list, on both sides (S2)."""
        base = "- d d\n- b b\n- b c\n- c b\n"
        self.put(base.replace("- c b", "- c b F1"), state_b(base, base))
        drive = ExportDrive("- d d\n- b b\n- b c\n- a b D1\n- b c\n")
        self.assertEqual(self.run_cmd(drive, "sync")[0], md2gdoc.EXIT_CONFLICT)
        marked = self.md.read_text(encoding="utf-8")
        self.assertEqual(marked.count("<<<<<<<"), 1)
        self.assertEqual(marked, f"<<<<<<< {md2gdoc.OURS}\n- d d\n- b b\n- b c\n- c b F1\n=======\n- d d\n- b b\n"
                                 f"- b c\n- a b D1\n- b c\n>>>>>>> {md2gdoc.THEIRS}: {md2gdoc.REWRITTEN}\n")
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


class LineEndsKept(_Folder):
    """R2, "the file is read and written byte for byte": a command reads the file with universal newlines and writes it
    with each line's own line end (`write_md`), a lone CR and mixed ones too; a known gap until PT-066's plan step 8.
    tests/test_own_bytes.py holds it for every command."""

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

    def test_a_lone_cr_is_kept(self):
        got = self.carried(TL.replace("Some prose here.", "Some prose\rhere.").encode())
        self.assertEqual(got, TL.replace("End.", "The end.").replace("Some prose here.", "Some prose\rhere.").encode())

    def test_mixed_line_ends_are_kept(self):
        mixed = TL.replace("\n", "\r\n", 3)
        self.assertEqual(self.carried(mixed.encode()), mixed.replace("End.", "The end.").encode())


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
                    code, out, err = self.sync_written(drive)
                    self.assertEqual((code, announced(err)), (0, ""))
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
                # A code block holds the blank line as a line, which the writer writes; an HTML block's reading, its
                # text without tags, has none, so the Doc that shows it is not written (PD-005, R6: a push writes the
                # units whose reading the file changed)
                self.assertEqual(bool([c for c in drive.calls[calls:] if c in WRITES]), name == "code")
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
                    code, _, err = self.sync_written(drive)
                    self.assertEqual((code, announced(err)), (0, ""))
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
        """`_with_stops` keeps the blank line the file deleted with the stretch apart from the Doc's side (`_apart`,
        since the nineteenth repair, `_kept_apart` before), so the Doc's side, two units, kept is never joined to the
        paragraph after it."""
        for k in (0, 2):
            with self.subTest(k=k):
                def w(v):
                    return self.text([v if i == k else x for i, x in enumerate(self.P)])
                self.put(w(None), state_b(w(self.DIV), w("quiet html")))
                self.assertEqual(self.run_cmd(ExportDrive(w("quiet\n\nhtml")), "sync")[0], md2gdoc.EXIT_CONFLICT)
                self.assertEqual(self.paras(self.answer("doc")), self.paras(w("quiet\n\nhtml")))


# ---- Both sides changed (PT-066 step 3, release B part 2a, the fourth repair, item 3): a confirmation review found a
# paragraph the file added and one the Doc added at the same place merged into one paragraph of two lines, exit 0

def unit_texts(text: str) -> list[str]:
    """A text's units by their words: the unit a join makes reads as neither of the two it joined."""
    return [" ".join(u["text"].split()) for u in md2gdoc.units(text)[0]]


class BothAdded(_Folder):
    """Units both sides added at one place, through `sync` of rules 2 (`merge_b`): kept as two units apart, each as
    its side alone gives it, or a conflict; never joined into one. The same unit added by both is kept once."""

    BASE = "Alpha para.\n\n* One item\n* Two item\n\n| a | b |\n| :---- | :---- |\n| c | d |\n\nEnd para.\n"

    def sync(self, base: str, mine: str, doc: str, command: str = "sync") -> tuple[int, str]:
        self.put(mine, state_b(base, base))
        drive = ExportDrive(doc)
        code, _, err = self.sync_written(drive) if command == "sync" else self.run_cmd(drive, *command.split())
        got = self.md.read_text(encoding="utf-8")
        if code == 0 and command != "sync":  # a pull writes the file alone: the sync after it sends the file's units
            self.assertEqual(self.sync_written(drive)[0], 0)
        if code == 0:
            self.again_quiet(drive)
        return code, got

    def test_two_units_added_at_one_place(self):
        B = self.BASE
        for what, mine, doc, want in (
                ("two paragraphs", B.replace("Alpha para.\n", "Alpha para.\n\nNew alpha.\n"),
                 B.replace("Alpha para.\n", "Alpha para.\n\nNew beta.\n"), ["New alpha.", "New beta."]),
                ("two list items", B.replace("Two item\n", "Two item\n* New alpha\n"),
                 B.replace("Two item\n", "Two item\n* New beta\n"), ["Two item", "New alpha", "New beta"]),
                ("two table rows", B.replace("| c | d |\n", "| c | d |\n| e | f |\n"),
                 B.replace("| c | d |\n", "| c | d |\n| g | h |\n"), ["c|d|", "e|f|", "g|h|"]),
                ("a heading and a paragraph", B.replace("Alpha para.\n", "Alpha para.\n\n## New head\n"),
                 B.replace("Alpha para.\n", "Alpha para.\n\nNew beta.\n"), ["New head", "New beta."]),
                ("at the very start", "New alpha.\n\n" + B, "New beta.\n\n" + B, ["New alpha.", "New beta."]),
                ("at the very end", B + "\nNew alpha.\n", B + "\nNew beta.\n", ["New alpha.", "New beta."]),
                ("the same paragraph by both", B.replace("Alpha para.\n", "Alpha para.\n\nNew alpha.\n"),
                 B.replace("Alpha para.\n", "Alpha para.\n\nNew alpha.\n"), ["Alpha para.", "New alpha.", "One item"])):
            for command in ("sync", "pull --force"):
                with self.subTest(what=what, command=command):
                    code, got = self.sync(B, mine, doc, command)
                    self.assertIn(code, (0, md2gdoc.EXIT_CONFLICT))
                    if code == 0:
                        texts = unit_texts(got)
                        self.assertIn(want[0], texts, got)
                        k = texts.index(want[0])
                        self.assertEqual(texts[k:k + len(want)], want, got)
                        self.assertTrue(got.endswith("\n"), got)
                    else:
                        self.assertIn(f"<<<<<<< {md2gdoc.OURS}", got)
                        self.assertEqual(what, "two table rows")

    def test_the_doc_s_item_first_where_only_that_order_keeps_both(self):
        """The fifth repair, item 1: the file put a quote after a numbered list's item, the Doc a second item of
        that list. The file's first, the Doc's item would start a list of its own at 2, or be read into the quote:
        the Doc's first keeps both as each side gives them. Two numbered lists added at one place, the file's from 3
        and the Doc's from 5, fit in no order: a conflict holding both, the Doc's never dropped."""
        base = "1. O00 eta\n\n## H1 z\n"
        code, got = self.sync(base, "1. O00 eta\n\n> F quote\n\n## H1 z\n", "1. O00 eta\n2. D item\n\n## H1 z\n")
        self.assertEqual((code, got), (0, "1. O00 eta\n2. D item\n\n> F quote\n\n## H1 z\n"))
        base = "P.\n\nQ.\n"
        code, got = self.sync(base, "P.\n\n3. F item\n\nQ.\n", "P.\n\n5. D item\n\nQ.\n")
        self.assertEqual((code, got), (md2gdoc.EXIT_CONFLICT, f"P.\n\n<<<<<<< {md2gdoc.OURS}\n3. F item\n=======\n"
                                                                 f"5. D item\n>>>>>>> {md2gdoc.THEIRS}\n\nQ.\n"))


class Joins(_Folder):
    """The fifth repair, item 2: after any merge of rules 2, every unit is a unit of the base, the file or the Doc
    at the level of `held`, or the merge of changes inside one unit of the base (`_wrong_units`); else a conflict on
    that stretch, each side whole. Each input here was exit 0 with two units joined, `merge3` giving the same; and item
    3: a list the Doc added, the paragraph and the list above it deleted by the file, kept apart from the heading
    above, and written to the Doc with no false exit 3."""

    TABLE = "|a|b|\n|:--|:--|\n|T00|c0|\n"
    QUOTED = ("* L00 gamma eta\n* L01 eta gamma beta\n\n| a | b |\n| :---- | :---- |\n| T10 alpha | c0 |\n\n"
              "| a | b |\n| :---- | :---- |\n| T20 gamma | c0 |\n| T21 delta | c1 |\n\n* L30 delta zeta\n"
              "* L31 theta eta theta gamma\n\n| a | b |\n| :---- | :---- |\n| T40 theta | c0 |\n\n## H5 eta zeta "
              "gamma\n\n1. O60 beta eps\n2. O61 zeta alpha eta alpha\n3. O62 gamma gamma eps delta\n")

    def sync(self, base: str, mine: str, doc: str) -> tuple[int, str]:
        self.put(mine, state_b(base, base))
        drive = ExportDrive(doc)
        code, _, err = self.sync_written(drive)
        got = self.md.read_text(encoding="utf-8")
        if code == 0:
            self.again_quiet(drive)
        return code, got

    def test_no_join_is_exit_0(self):
        T, Q = self.TABLE, self.QUOTED
        for what, base, mine, doc, sides in (
                ("no line end last in the file", "A one.\n", "A two.", "A one.\n\nNew para.\n",
                 ("A two.", "A one.\n\nNew para.")),
                ("a row the file added, an item the Doc added", T + "\nP1.\n\n> Z2\n", T + "| Fx471 | z |\n\n> Z2\n",
                 T + "\n* Dx622 item\n\nP1.\n\n> Z2\n", (T + "| Fx471 | z |", T + "\n* Dx622 item\n\nP1.")),
                ("a row the Doc added, a quote the file added (the review's fuzz, seed 23, case 967)", Q,
                 Q.replace("\n| a | b |\n| :---- | :---- |\n| T10 alpha | c0 |\n", "\n> Fx889 quote\n", 1).replace(
                     "\n", "\r\n"), Q.replace("| T10 alpha | c0 |\n", "| T10 alpha | c0 |\n| Dx784 | z |\n"),
                 ("> Fx889 quote", "| a | b |\n| :---- | :---- |\n| T10 alpha | c0 |\n| Dx784 | z |"))):
            with self.subTest(what=what):
                code, got = self.sync(base, mine, doc)
                self.assertEqual(code, md2gdoc.EXIT_CONFLICT, got)
                self.assertIn(f"<<<<<<< {md2gdoc.OURS}\n{sides[0]}\n=======\n{sides[1]}\n>>>>>>> {md2gdoc.THEIRS}",
                              got.replace("\r\n", "\n"))
                for side in sides:  # each side kept reads whole: no unit of it torn or joined
                    kept = re.sub(r"<<<<<<< .*?\n(.*?)=======\n(.*?)>>>>>>> [^\n]*\n",
                                  lambda m: m.group(1 if side == sides[0] else 2), got.replace("\r\n", "\n"),
                                  flags=re.S)
                    self.assertIsNone(whole_units(kept, [base, mine.replace("\r\n", "\n"), doc]), kept)

    def test_a_list_the_doc_added_where_the_file_deleted_the_blocks_around(self):
        base = "## H0 a\n\nP1 b.\n\n* L20 c\n* L21 d\n\n## H3 e\n"
        code, got = self.sync(base, "## H0 a\n\n## H3 e\n", base.replace("* L21 d\n", "* L21 d\n\n* Dx982 item\n"))
        self.assertEqual((code, got), (0, "## H0 a\n\n* Dx982 item\n\n## H3 e\n"))
        self.assertEqual(md2gdoc.merge_b(base, "## H0 a\n\n## H3 e\n", base.replace("* L21 d\n", "* L21 d\n* D\n")),
                         ("## H0 a\n\n* D\n\n## H3 e\n", 0))

    def test_a_loose_item_kept_after_the_items_before_it_deleted(self):
        """Item 3's writer: the Doc's item stood after an empty line in its list, the file's lines hold the list
        tight; the file deletes the paragraph and the items before it. The closing check read the item as still
        after its blank line, a false exit 3; it is written by requests. And a loose item deleted whose next item
        the file keeps, which would take its blank line, is not written in place: since PD-006 its list's rewrite,
        refused while it needs a request no recorded or live case proves in that place, a numbered list's,
        nothing written."""
        doc = "## H0 a\n\nP1 b.\n\n* L20 c\n* L21 d\n\n* Dx982 item\n\n## H3 e\n"
        self.put("## H0 a\n\n* Dx982 item\n\n## H3 e\n", state_b(doc.replace("d\n\n*", "d\n*"), doc))
        drive = ExportDrive(doc)
        code, _, err = self.run_cmd(drive, "sync")
        self.assertEqual((code, err, drive.calls.count("batch_update")), (0, "", 1))
        self.again_quiet(drive)
        doc = "1. O20 a\n\n1. O30 b\n2. Dx452 item\n\n## H4 c\n"
        self.put("1. O20 a\n2. Dx452 item\n\n## H4 c\n", state_b(doc, doc))
        drive = ExportDrive(doc)
        code, _, err = self.run_cmd(drive, "sync")
        self.assertEqual((code, [c for c in drive.calls if c in WRITES]), (md2gdoc.EXIT_MOVED, []), err)
        self.assertIn("an item deleted from a list with a blank line before it", err)
        self.assertIn("The block it is in, the list of 3 items from 'O20 a', could not be rewritten", err)


class SixthRepair(_Folder):
    """PT-066 step 3, release B part 2a, the sixth repair, through `sync` of rules 2: each input is the review's or
    the repair's own, and each failed before it."""

    def sync(self, base: str, mine: str, doc: str, state: dict | None = None) -> tuple[int, str, str, ExportDrive]:
        self.put(mine, state or state_b(base, base))
        drive = ExportDrive(doc)
        code, _, err = self.sync_written(drive)
        got = self.md.read_text(encoding="utf-8")
        if code == 0:
            self.again_quiet(drive)
        return code, got, err, drive

    def test_no_blank_line_neither_side_wrote(self):
        """Item 1: two units with no blank line between, each changed by one side, were parted by `_parted`, which
        compared the readings of the pair; it pairs the units now (`_in_order`), so they stay as all three texts
        have them, and the Doc is written by requests. The last, a unit whose words all changed, is paired by its
        place. A heading's words changed are written by requests too, since the second live run."""
        for base, mine, doc, want in (
                ("Top.\n\nIntro words here:\n* a one\n* b two\n\nEnd.\n", ("words", "FX"), ("one", "DX"),
                 "Top.\n\nIntro FX here:\n* a DX\n* b two\n\nEnd.\n"),
                ("Top.\n\n## Head one\nText two three.\n\nEnd.\n", ("Head one", "Head FX"), ("two", "DX"),
                 "Top.\n\n## Head FX\nText DX three.\n\nEnd.\n"),
                ("Top.\n\nIntro:\n* one\n* b two\n\nEnd.\n", ("Intro", "Lead"), ("* one", "* uno"),
                 "Top.\n\nLead:\n* uno\n* b two\n\nEnd.\n")):
            with self.subTest(want=want):
                self.assertEqual(md2gdoc.merge_b(base, base.replace(*mine), base.replace(*doc)), (want, 0))
                code, got, err, drive = self.sync(base, base.replace(*mine), base.replace(*doc))
                self.assertEqual((code, got), (0, want))
                self.assertEqual((err, drive.calls.count("update")), ("", 0))

    def test_both_edit_one_unit_every_line_changed(self):
        """Item 2: both sides edit one unit of two lines, each a line of its own, so no line of the merged unit is
        the base's: `merge3` merges it, and so does `merge_b` now, the unit known by its place."""
        for lines in (("Pa one two", "Pb three four"), ("> Qa one two", "> Qb three four"),
                      ("* Ia one two", "  Ib three four")):
            base = f"Top.\n\n{lines[0]}\n{lines[1]}\n\nEnd.\n"
            mine, doc = base.replace("one", "FX"), base.replace("three", "DX")
            with self.subTest(lines=lines):
                want = base.replace("one", "FX").replace("three", "DX")
                self.assertEqual(md2gdoc.merge_b(base, mine, doc), (want, 0))
                self.assertEqual(self.sync(base, mine, doc)[:2], (0, want))

    def test_no_change_undone_in_silence(self):
        """Item 3: the line merge undid the Doc's delete of P3 where the file changed it, exit 0; and a conflict's
        Doc side was empty where the Doc kept P3. The check of each unit's fate makes both a conflict whose sides
        are each side's own text; and a stop's block put around lines not its stretch's (the fuzz's seed 11) is
        found by the same check."""
        base = "P1 a.\n\nP2 b.\n\nP3 c.\n"
        for doc, sides in (("P1 a.\n\nP2 b.\n", ("P3 CHANGED.", "P2 b.")),
                           ("P1 a.\n\nP3 c.\n", ("P3 CHANGED.", "P3 c."))):
            with self.subTest(doc=doc):
                code, got, _, _ = self.sync(base, "P1 a.\n\nP3 CHANGED.\n", doc)
                self.assertEqual(code, md2gdoc.EXIT_CONFLICT)
                self.assertEqual((answered(got, 1), answered(got, 2)),
                                 (f"P1 a.\n\n{sides[0]}\n", f"P1 a.\n\n{sides[1]}\n"))
                self.assertIsNone(sides_fault(got, base, "P1 a.\n\nP3 CHANGED.\n", doc, name_marks))
        base = "```\nCode0 = 3\nx0 eps\n```\n\n## H1 beta eta eta eps\n"
        mine = "```\nCode0 = 3\nx0 eps\n```\n\n> Fx531 quote\n\n## H1 Gx364 eta eta eps\n"
        doc = "## H1 beta eta eta eps\n"
        code, got, _, _ = self.sync(base, mine, doc)  # the eighth repair: the Doc's delete of the code block, the
        # file's quote after it and its heading's change are apart, and merge (I1)
        self.assertEqual((code, got, sides_fault(got, base, mine, doc, name_marks)),
                         (0, "> Fx531 quote\n\n## H1 Gx364 eta eta eps\n", None))
        base = ("P0 gamma *em0* end.\n\n```\nCode1 = 3\nx1 delta\n```\n\n| a | b |\n| :---- | :---- |\n"
                "| T20 theta | c0 |\n\n## H3 theta alpha\n\n```\nCode4 = 3\nx4 beta\n```\n")
        mine = base.replace("| a | b |\n| :---- | :---- |\n| T20 theta | c0 |\n\n", "").replace(
            "alpha\n", "alpha\n\nGx942 new para.\n")
        doc = base.replace("| :---- | :---- |", "| :---- Dx228 :---- |")
        code, got, _, _ = self.sync(base, mine, doc)
        self.assertEqual((code, sides_fault(got, base, mine, doc, name_marks)), (md2gdoc.EXIT_CONFLICT, None))

    def test_a_unit_both_moved_is_two_narrow_conflicts(self):
        """Item 3's check also makes a conflict of a unit both sides moved, where `merge_b`'s own rule for a line
        put in at two places (the review's plant m2) is gone, but one wider: the rule's two places stand."""
        base = "Alpha.\n\n## W0 head.\n\nW1 para.\n\n## W2 head.\n\nW3 para.\n\nOmega.\n"
        mine = "Alpha.\n\nW3 para.\n\n## W0 head.\n\nW1 para.\n\n## W2 head.\n\nOmega.\n"
        doc = "Alpha.\n\n## W0 head.\n\nW1 para.\n\nW3 para.\n\n## W2 head.\n\nOmega.\n"
        self.assertEqual(md2gdoc.merge_b(base, mine, doc), (  # the file's lines in after the blank line (the eighth
            # repair: a blank line no longer lines the texts up)
            f"Alpha.\n\n<<<<<<< {md2gdoc.OURS}\nW3 para.\n\n=======\n>>>>>>> {md2gdoc.THEIRS}\n## W0 head.\n\n"
            f"W1 para.\n\n<<<<<<< {md2gdoc.OURS}\n=======\nW3 para.\n\n>>>>>>> {md2gdoc.THEIRS}\n## W2 head.\n\n"
            f"Omega.\n", 2))

    def test_a_stop_is_one_well_formed_conflict(self):
        """Item 4: a stop whose Doc side repeats the file side's lines (a paragraph the Doc read into a table, an
        unclosed fence) misled the diff that finds its blocks, and the merge it fell back on wrote one conflict
        inside another, two `=======` lines in one block. Each is the stop's one block now, its cause on its last
        marker line, each side kept marker free."""
        p = "P3a beta alpha\nP3b zeta delta\n"
        t = "| a | b |\n| :-- | :-- |\n| T20 beta | c0 x |\n"
        for base, mine, doc in (
                (f"## H1 a\n\n{t}\n{p}", f"## H1 a\n\n{t}\n\n{p}", f"## H1 a\n\n{t}{p}"),
                (f"{t}1. O10 eps\n\n{p}", f"| a | b |\n{t}1. O10 eps\n\n{p}", f"```\n{t}1. O10 eps\n\n{p}"),
                (f"* L01 eta\n* L02 beta\n1. O10 eta\n\n{p}", f"* L01 eta\n* L02 beta\n* L02 beta\n1. O10 eta\n\n{p}",
                 f"* L01 eta\n```\n* L02 beta\n1. O10 eta\n\n{p}")):
            with self.subTest(doc=doc):
                code, got, _, _ = self.sync(base, mine, doc)
                self.assertEqual(code, md2gdoc.EXIT_CONFLICT)
                self.assertEqual((got.count(f"<<<<<<< {md2gdoc.OURS}"), got.count("\n=======\n")), (1, 1), got)
                self.assertIn(f">>>>>>> {md2gdoc.THEIRS}: units deleted and units added side by side", got)
                for side in (1, 2):
                    self.assertFalse(md2gdoc.marker_lines(answered(got, side)), got)
        # where the file's change crosses the block (the eighth repair: the file's blank line added no longer
        # crosses it, its delete of P3a does): one block, each side whole, on the merge's two views (the nineteenth
        # repair: no merge of the marked text, `_marked_merge`, any more)
        base, local = f"## H1 a\n\n{t}\n{p}", f"## H1 a\n\n{t}\nP3b zeta delta\n"
        stop = md2gdoc.Conflict(md2gdoc.REWRITTEN)
        stop.partial = base
        stop.marked = (f"## H1 a\n\n{t}\n<<<<<<< {md2gdoc.OURS}\n{p}=======\n{p.replace(chr(10), chr(10) * 2, 1)}"
                       f">>>>>>> {md2gdoc.THEIRS}: why\n")
        got, n, doc = md2gdoc._with_stops(base, local, stop, md2gdoc.doc_answered(stop.marked))
        self.assertEqual((n, answered(got, 1), answered(got, 2), doc),
                         (1, local, md2gdoc.doc_answered(stop.marked), md2gdoc.doc_answered(stop.marked)))

    def test_a_loose_item_after_an_item_of_another_level_or_list(self):
        """Item 6, the review's plant x1: the Doc's loose item kept, the item before it deleted by the file, so the
        unit before it is an item of another level or another list; `held` reads it tight after the write, and so
        must the plan's expectation, else a false exit 3."""
        for doc, cut in (("Top.\n\n* a\n  * a1\n* b\n\n* c\n\nEnd.\n", "* b\n"),
                         ("Top.\n\n1. x\n* y\n\n* z\n\nEnd.\n", "* y\n"),
                         ("Top.\n\n* x\n- y\n\n- z\n\nEnd.\n", "- y\n")):
            with self.subTest(doc=doc):
                base = doc.replace(cut + "\n", cut)
                code, _, err, drive = self.sync(base, base.replace(cut, ""), doc, state_b(base, doc))
                self.assertEqual((code, err, drive.calls.count("batch_update")), (0, "", 1))


class SeventhRepair(_Folder):
    """PT-066 step 3, release B part 2a, the seventh repair, through `merge_b` and `sync` of rules 2: each input is
    the review's or the repair's own, and each failed before it."""

    def sync(self, base: str, mine: str, doc: str) -> tuple[int, str]:
        self.put(mine, state_b(base, base))
        drive = ExportDrive(doc)
        code, _, _ = self.sync_written(drive)
        got = self.md.read_text(encoding="utf-8")
        if code == 0:
            self.again_quiet(drive)
        return code, got

    def test_a_delete_inside_a_unit_the_other_side_changed_merges(self):
        """Item 1: one side deletes a line of a unit of many lines, the other changes, deletes or adds another; the
        merge of one unit both changed needed both sides to add a line, so a delete was a conflict on the whole
        unit where `merge3` merges. Each is exit 0 now, holding both changes, as `merge3` gives it."""
        code = "Top.\n\n```\nx = 1\ny = 2\nz = 3\nw = 4\nv = 5\n```\n\nEnd.\n"
        para = "Top.\n\nLine one of it\nline two of it\nline three of it\nline four of it.\n\nEnd.\n"
        for base, mine, doc in (
                (code, ("y = 2\n", ""), ("v = 5\n", "")), (code, ("y = 2\n", ""), ("v = 5", "v = 55")),
                (code, ("y = 2", "y = 22"), ("v = 5\n", "")), (code, ("y = 2\n", "y = 2\nq = 9\n"), ("v = 5\n", "")),
                (code, ("y = 2\n", ""), ("v = 5\n", "v = 5\nu = 6\n")),
                (para, ("line two of it\n", ""), ("four of it.", "four of it. More."))):
            mine, doc = base.replace(*mine), base.replace(*doc)
            with self.subTest(mine=mine, doc=doc):
                want = md2gdoc.merge3(base, mine, doc)
                self.assertEqual((want[1], md2gdoc.merge_b(base, mine, doc)), (0, want))
                self.assertEqual(self.sync(base, mine, doc), (0, want[0]))

    def test_near_equal_paragraphs_keep_each_side_s_own_text(self):
        """Item 2: near-equal paragraphs, the file's P3 changed paired with the base's P2, so the fate check let a
        conflict stand whose Doc side, kept, deleted P3, which neither side deleted; and the near-equal class of
        the mixed fuzz (seed 23, trial 2647), N2 twice on the Doc's side. A near pair goes to the unit nearer
        still (`_in_order`): each side kept is that side's text."""
        p = "the {} paragraph has many {} in it."
        base = "".join(f"P{k} {p.format(w, 'words')}\n\n" for k, w in
                       enumerate(("first", "second", "third", "fourth"), 1)).removesuffix("\n")
        mine = f"P1 {p.format('first', 'words')}\n\nP3 {p.format('third', 'CHANGED')}\n"
        doc = base.replace(f"P2 {p.format('second', 'words')}\n\n", "")
        t = "| a | b |\n| :---- | :---- |\n| T00 zeta | c0 |\n| T01 eps | c1 |\n\n"
        n = "N{} the {} has many words in it.\n"
        for base, mine, doc in ((base, mine, doc),
                                (t + n.format(1, "paragraph") + "\n" + n.format(2, "paragraph"),
                                 t + n.format(2, "Gx505"), t + n.format(1, "paragraph") + "\n" + n.format(2, "Dx653"))):
            with self.subTest(base=base):
                code, got = self.sync(base, mine, doc)
                # the twelfth repair: the file's change of P2 to P4, or of N1 and N2, reads two ways (which was
                # changed and which deleted) and the Doc changes a line of it: one conflict, each side its own text
                # (the eighth repair merged the first, both deleting P2 in one reading, as `merge3` does not)
                self.assertEqual((code, answered(got, 1), answered(got, 2)), (md2gdoc.EXIT_CONFLICT, mine, doc))
                self.assertIsNone(sides_fault(got, base, mine, doc, name_marks))
                self.assertIsNone(conflict_fault(got, base, mine, doc))

    def test_the_near_pairing_of_a_code_block_and_the_whole_text_conflict(self):
        """Item 3, the review's plants i1 and z1, which no input reached. `_in_order`'s last pairing: the file
        changes a code block's line and adds a paragraph after it, the Doc adds a line to it, too far apart for
        `pair` and in runs of other lengths; unpaired, the block was a conflict on the whole text. And the whole
        text one conflict, where a change is still lost after the conflicts by places: a line the file moved out of
        its code block and the Doc changed, which the conflict by places kept twice on the Doc's side. The review's
        plant s1, `_stop_blocks`'s check for a marker line inside a Doc's side, is gone: it changed only a marked
        text whose Doc's side holds a `<<<<<<<` line of the Doc's own, and sent that to the diff, which read it
        worse."""
        base = "Q0 eta **bold0** end.\n\n```\nCode1 = 2\nx1 eta\n```\n"
        mine = base.replace("= 2", "= Gx722") + "\nFx720 new para.\n"
        doc = base.replace("x1 eta\n", "x1 eta\nDx917 = 1\n")
        want = mine.replace("x1 eta\n", "x1 eta\nDx917 = 1\n")
        self.assertEqual(md2gdoc.merge_b(base, mine, doc), (want, 0))
        self.assertEqual(self.sync(base, mine, doc), (0, want))
        base = "```\nCode0 = 2\nx0 delta\n```\n\n1. O10 theta delta\n"
        mine, doc = "```\nx0 delta\n```\nCode0 = 2\n\n1. O10 theta delta\n", base.replace("= 2", "= 2 X6")
        got = md2gdoc.merge_b(base, mine, doc)
        self.assertEqual(got, (f"<<<<<<< {md2gdoc.OURS}\n{mine.split(chr(10) * 2)[0]}\n=======\n"
                               f"{doc.split(chr(10) * 2)[0]}\n>>>>>>> {md2gdoc.THEIRS}\n\n1. O10 theta delta\n", 1))
        self.assertIsNone(sides_fault(got[0], base, mine, doc, name_marks))


def _both_case(r: random.Random) -> tuple[list, list, list, list]:
    """Four to six units, paragraphs, a heading, a list of two or three items and a run of two or three near-equal
    paragraphs, and one edit on each side, drawn
    from: a word changed, a unit added after one, a unit deleted, a paragraph moved, a paragraph moved and a word
    of it changed (the ninth repair); at the same unit half the time; or, one case in ten, two paragraphs whose
    moves cross, the file's down past the Doc's and the Doc's up past the file's, each changed half the time.
    Each edit as (what, the unit's words before, after): the units as (kind, words). Each unit's first word is its
    id (`both_id`), which no edit changes."""
    units = [("para", "Alpha first para.")]
    for n in range(r.randint(2, 4)):
        kind = r.choice(("para", "para", "head", "list", "near"))
        if kind == "list":
            units += [("item", f"Item{n}{k} {w} one")
                      for k, w in enumerate(("alpha", "beta", "gamma")[:r.randint(2, 3)])]
        elif kind == "near":  # near-equal paragraphs, the same words but the first (the seventh repair, item 2)
            units += [("para", f"Near{n}{k} the paragraph has many words in it.") for k in range(r.randint(2, 3))]
        else:
            units.append((kind, f"Words{n} {r.choice(('beta', 'gamma', 'delta'))} {kind}."))
    units.append(("para", "Omega last para."))
    paras = [j for j, u in enumerate(units) if u[0] == "para" and 0 < j < len(units) - 1]
    if len(paras) > 1 and r.random() < 0.1:
        return (units, *_crossed_moves(r, units, *sorted(r.sample(paras, 2))))
    at = r.randrange(len(units))
    sides, edits = [], []
    for side in ("File", "Doc"):
        k = at if r.random() < 0.7 else r.randrange(len(units))
        how = r.choice(("change", "add", "delete", "move", "movechg"))
        us = list(units)
        kind, words = us[k]
        if how == "change":
            us[k] = (kind, words.replace(words.split()[1], f"{side}chg", 1))
            edit = ("change", words, us[k][1])
        elif how == "add":  # or a numbered list, the file's from 3 and the Doc's from 5, which no order keeps both of
            new = ("item", f"{side}new item") if kind == "item" else \
                (r.choice(("para", "head", "num", "num")), f"{side}new unit.")
            us.insert(k + 1, new)
            edit = ("add", None, new[1])
        elif how == "delete" and 0 < k < len(units) - 1:
            del us[k]
            edit = ("delete", words, None)
        elif how in ("move", "movechg") and kind == "para" and 0 < k < len(units) - 1 and \
                [j for j, u in enumerate(us) if u[0] == "para" and j not in (k - 1, k, k + 1)]:
            # not past the next unit alone, which is that unit moved, as the carry reads it
            to = r.choice([j for j, u in enumerate(us) if u[0] == "para" and j not in (k - 1, k, k + 1)])
            us.insert(to + 1, (kind, words))
            del us[k if to > k else k + 1]
            edit = ("move", words, us[us.index((kind, words)) - 1][1])
            if how == "movechg":
                at_now = us.index((kind, words))
                us[at_now] = (kind, words.replace(words.split()[1], f"{side}chg", 1))
                edit = ("movechg", words, us[at_now][1])
        else:
            us[k] = (kind, words.replace(words.split()[1], f"{side}chg", 1))
            edit = ("change", words, us[k][1])
        sides.append(us)
        edits.append(edit)
    return units, sides[0], sides[1], edits


def _crossed_moves(r: random.Random, units: list, i: int, j: int) -> tuple[list, list, list]:
    """The file moves paragraph i to after paragraph j, the Doc moves j to before i: moves that cross. Each changes a
    word of its paragraph half the time."""
    sides, edits = [], []
    for side, k, to in (("File", i, j), ("Doc", j, i)):
        kind, words = units[k]
        us = [u for n, u in enumerate(units) if n != k]
        new = words.replace(words.split()[1], f"{side}chg", 1) if r.random() < 0.5 else words
        place = us.index(units[to]) + (1 if side == "File" else 0)
        us.insert(place, (kind, new))
        sides.append(us)
        edits.append(("movechg", words, new) if new != words else ("move", words, us[place - 1][1]))
    return sides[0], sides[1], edits


def both_id(line: str) -> list[str]:
    """The ids of a line of `_both_case`: each unit's first word, which no edit changes."""
    return re.findall(r"\b(?:Alpha|Omega|Words\d+|Item\d+|Near\d+|Filenew|Docnew)\b", line)


def _both_text(units: list) -> str:
    out = []
    for kind, words in units:
        line = {"para": words, "head": f"## {words}", "item": f"* {words}",
                "num": f"{3 if words.startswith('File') else 5}. {words}"}[kind]
        if out and kind == "item" and out[-1].startswith("* "):
            out[-1] += "\n" + line
        else:
            out.append(line)
    return "\n\n".join(out) + "\n"


def both_fault(code: int, got: str, units: list, edits: list) -> str | None:
    """What is wrong with a sync of both sides' edits: exit 0 only where the file holds both changes, or the two
    were the same; no unit that reads as none of the units the base and the edits hold (a join)."""
    if code not in (0, md2gdoc.EXIT_CONFLICT):
        return Fault(f"exit {code}", "exit")
    if code != 0:
        return None if f"<<<<<<< {md2gdoc.OURS}" in got else Fault("exit 2 and no conflict in the file", "exit")
    texts = unit_texts(got)
    known = {" ".join(w.split()) for _, w in units} | {e[2] for e in edits if e[2]}
    joined = [t for t in texts if t not in known]
    if joined:
        return Fault(f"a unit joined: {joined[0]!r}", "join")
    if edits[0] == edits[1]:
        return None
    placed = None  # a move's place wrong, every unit there once: checked on past it, for a count behind it
    for what, old, new in edits:
        if what in ("change", "add", "movechg") and new not in texts:
            return Fault(f"exit 0 and the {what} of {new!r} lost", "count")
        if what in ("change", "delete", "movechg") and old in texts:
            return Fault(f"exit 0 and the {what} of {old!r} undone", "count")
        # the unit moved, its words changed by the other
        other = [e[2] for e in edits if e[0] in ("change", "movechg") and e[1] == old]
        now = other[0] if other else old
        # the unit it was put after, moved itself by the other side, is no place to hold it to (the tenth repair,
        # P3: a move inside the other's stretch does not cross it)
        held = not any(e[0] in ("move", "movechg") and e[1] == new for e in edits)
        if what == "move" and texts.count(now) != 1:
            return Fault(f"exit 0 and the move of {old!r} lost", "count")
        if what == "move" and held and new in texts and texts.index(new) > texts.index(now):
            placed = placed or Fault(f"exit 0 and the move of {old!r} lost: its place", "order", (old, new))
    return placed


def answered(got: str, side: int) -> str:
    """The merged text with each conflict answered by one side: 1 the file's, 2 the Doc's."""
    return re.sub(r"<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*(\n|$)", lambda m: m.group(side), got,
                  flags=re.S)


def sides_fault(got: str, base: str, file_text: str, doc_text: str, ids) -> str | None:
    """The sixth repair, item 3: every change of each side is in the result or in a conflict whose sides are true.
    Each side's view of the result, every conflict answered by that side, is checked against that side's own text
    by the marks `ids` counts (a unit's words, or the names its lines hold): a mark both sides hold is in it; a mark
    of the base the side deleted is not; a mark the side added is; none is there more often than either side has
    it. So a delete or a change undone in silence fails, and so does a conflict whose side misreports its text."""
    marks = ids(base)
    for side, own, other in ((1, file_text, doc_text), (2, doc_text, file_text)):
        who, kept = ("file", "Doc")[side - 1], answered(got, side)
        if "<<<<<<< " in kept or ">>>>>>> " in kept or "=======" in kept.split("\n"):
            return Fault(f"the {who}'s side kept leaves a marker line", "marker")
        have, mine, theirs = ids(kept), ids(own), ids(other)
        for w in sorted(set(have) | set(mine) | set(theirs) | set(marks)):
            if w in mine and w in theirs and w not in have:
                return Fault(f"{w!r}, which both sides hold, lost from the {who}'s side", "count")
            if w in marks and w not in mine and w in have:
                return Fault(f"the {who}'s delete of {w!r} undone on its side", "count")
            if w not in marks and w in mine and w not in have:
                return Fault(f"the {who}'s {w!r} lost from its side", "count")
            if have[w] > max(mine[w], theirs[w]):
                return Fault(f"{w!r} kept more often than either side holds it, on the {who}'s side", "count")
    return None


def conflict_fault(got: str, base: str, file_text: str, doc_text: str) -> str | None:
    """The seventh repair, item 2: every conflict written is, on each side, that side's own lines of one stretch.
    Blank lines aside, since `sync` lays the blank lines at a side's edges out (`ConflictLayout`), in each side's
    view, every conflict answered by that side, the lines of each conflict's side are a run of that side's own text,
    and next to that run, before and after, its text and the view go on alike: the text's start or end, or one line,
    once each skips what the other side changed there, the base's lines the other deleted in the text and the lines
    the other added in the view. So keeping a side gives that side's text of the stretch, never lines of the
    other's, and a conflict is never cut short of a line its side holds. A side the carry wrote from the Doc's
    units, a table the Doc broke read as its one paragraph, holds the Doc's lines of each block joined: each text
    is so read too where its lines are not found. Not checked: a stop's Doc side, which the carry writes."""
    def blocks(lines: list[str], fold: bool) -> list[str]:  # the non-blank lines, or each block's lines joined
        out, run = [], []
        for x in lines + [""]:
            if x.strip() and not x.startswith(("<<<<<<< ", "=======", ">>>>>>> ")):
                run.append(x)
                continue
            out += [" ".join(run)] if fold and run else run
            run = []
            if x.strip():
                out.append(x)
        return out

    def fault(side: int, own: str, other: str, fold: bool) -> str | None:
        view, spans, now = [], [], 0
        for line in blocks(got.replace("\r\n", "\n").split("\n"), fold):
            if line.startswith("<<<<<<< "):
                now, start = 1, len(view)
            elif now == 1 and line == "=======":
                now = 2
            elif now and line.startswith(">>>>>>> "):
                now = 0
                if not (":" in line and side == 2):
                    spans.append((start, len(view)))
            elif now in (0, side):
                view.append(line)
        was = set(blocks(base.split("\n"), fold))
        mine, theirs = blocks(own.replace("\r\n", "\n").split("\n"), fold), set(blocks(other.split("\n"), fold))
        # the base's lines the other side moved (the ninth repair): each of two whose order it changed
        bpos, opos = ({x: k for k, x in enumerate(blocks(t.split("\n"), fold))} for t in (base, other))
        both = [x for x in bpos if x in opos]
        moved = {x for k, u in enumerate(both) for w in both[k + 1:] if opos[u] > opos[w] for x in (u, w)}

        def goes_on(v: int, q: int, step: int) -> bool:  # the view from v and the text from q, going by step
            vs, qs = [v], [q]
            while 0 <= vs[-1] < len(view) and (view[vs[-1]] not in was and view[vs[-1]] not in mine or
                                                view[vs[-1]] in moved):
                vs.append(vs[-1] + step)
            while 0 <= qs[-1] < len(mine) and (mine[qs[-1]] in was and mine[qs[-1]] not in theirs or
                                                mine[qs[-1]] in moved):
                qs.append(qs[-1] + step)
            return any((0 <= v < len(view), 0 <= q < len(mine)) == (False, False) or
                       0 <= v < len(view) and 0 <= q < len(mine) and view[v] == mine[q] for v in vs for q in qs)
        for lo, hi in spans:
            if not any(mine[p:p + hi - lo] == view[lo:hi] and goes_on(lo - 1, p - 1, -1) and
                       goes_on(hi, p + hi - lo, 1) for p in range(len(mine) - (hi - lo) + 1)):
                return Fault(f"a conflict's {('file', 'Doc')[side - 1]} side is not that side's own lines: "
                             f"{view[max(lo - 1, 0):hi + 1][:4]!r}", "conflict")
        return None
    for side, own, other in ((1, file_text, doc_text), (2, doc_text, file_text)):
        if (wrong := fault(side, own, other, False)) and fault(side, own, other, True):
            return worst(wrong, cut_fault(got, base, file_text, doc_text))
    return cut_fault(got, base, file_text, doc_text)


def _shapes(text: str) -> dict:
    """Each line with words of a text: the kinds of the units it is a line of, an item's with its loose or tight
    (`held`), so a row read as a paragraph or an item parted from its list by a blank line shows."""
    text = text.replace("\r\n", "\n")
    lines, us = text.split("\n"), md2gdoc.units(text)[0]
    out: dict = collections.defaultdict(set)
    for u, h in zip(us, md2gdoc.held(us)):
        for k in range(*u["map"]):
            if lines[k].strip():
                out[lines[k]].add((u["kind"][0], h[0][3] if u["kind"][0] == "item" else None))
    return out


def cut_fault(got: str, base: str, file_text: str, doc_text: str) -> str | None:
    """The tenth repair, item 2: the file's side of a conflict, taken whole, holds the file's units whole. A line
    in the file's view, every conflict answered by the file, that the view and the file hold once is a line of a
    unit of a kind it is in the file, the Doc or the base, which a change merged may have made it: never a row cut
    off its table, which then reads as a paragraph, nor an item cut off its list by a blank line. The Doc's side is
    not held to it: a stop's, the carry's writing of the Doc's units, stands apart from its neighbours."""
    texts = [_shapes(t) for t in (base, file_text, doc_text)]
    for x, shapes in _cut_lines(got, base, file_text, doc_text).items():
        cut = Fault(f"the file's side kept cuts a unit: {x!r} reads as {sorted(shapes, key=str)}, the file's "
                    f"{sorted(texts[1].get(x, ()), key=str)}", "cut")
        cut.line, cut.shape = x, sorted(shapes, key=str)
        return cut
    return None


def _mates(text: str) -> dict:
    """Each line with words a text holds once, with the other lines with words of its unit, a table's delimiter row
    aside (`_delimiter`), so two units joined, or one torn, shows in a line's unit (the eighteenth repair, finding e:
    `_shapes` held the kinds alone, and two paragraphs joined in a conflict's side read as a paragraph each line was
    before)."""
    text = text.replace("\r\n", "\n")
    lines, us = text.split("\n"), md2gdoc.units(text)[0]
    n = collections.Counter(lines)
    out: dict = {}
    for u in us:
        own = {lines[k] for k in range(*u["map"]) if lines[k].strip() and not _delimiter(lines[k])}
        out.update({x: own - {x} for x in own if n[x] == 1})
    return out


def _cut_lines(got: str, base: str, file_text: str, doc_text: str, everywhere: bool = False) -> dict:
    """Every line `cut_fault` reads as cut, in order, with the shapes it reads as: its kinds where no text reads it
    so (`_shapes`), and, a line of a conflict's side, each line it is joined to or torn from (the eighteenth repair,
    finding e, `_mates`), of lines no text holds twice: joined, a line of its unit in the view that every text
    holding the two reads in another unit, and that no third line of the view's unit links to it, a line of its
    unit in one text and of the other's in one (a line a side moved into a paragraph the other added to); torn, a
    line of its unit in a text that the view holds once in another unit, where every text holding either reads the
    two in one unit. `everywhere`, a line outside the markers too: the carry's own text, which `written_fault` reads
    a cut against."""
    texts = [_shapes(t) for t in (base, file_text, doc_text)]
    view = answered(got.replace("\r\n", "\n"), 1)
    v, f = (collections.Counter(t.split("\n")) for t in (view, file_text.replace("\r\n", "\n")))
    once = {x for x in v if v[x] == f[x] == 1}
    mates, seen = [_mates(t) for t in (base, file_text, doc_text)], _mates(view)
    many = {x for t in (base, file_text, doc_text) for x, n in collections.Counter(t.split("\n")).items() if n > 1}
    marked = got.replace("\r\n", "\n").split("\n")
    sides = {x for x, r in zip(marked, _regions(marked)) if r and r[0] == 1}  # the lines of the conflicts' sides
    out = {}
    for x, shapes in _shapes(view).items():
        if x not in once:
            continue
        # a line some text holds twice: no unit known; a line outside the markers: the merge's, which the oracles of
        # the fuzzes read (`both_fault`, `whole_units`, `id_fault`)
        held = [m for m in mates if x in m] if x not in many and (everywhere or x in sides) else []
        def linked(y: str) -> bool:  # x and y in the view's unit by a third line, x's in a text and y's in one
            return any(z in seen[x] and any(y in m.get(z, ()) for m in mates) for m0 in held for z in m0[x])
        joined = {("joined", y) for y in seen.get(x, ()) if y not in many and
                  (both := [m for m in held if y in m]) and not any(y in m[x] for m in both) and not linked(y)}
        torn = {("torn", y) for m in held for y in m[x] if y in m and y not in many and y in seen and
                y not in seen[x] and all(x in m2 and y in m2[x] for m2 in mates if x in m2 or y in m2)}
        if not shapes <= set().union(*(t.get(x, set()) for t in texts)) or joined or torn:
            out[x] = shapes | joined | torn
    return out


# The KNOWN GAP of the carry's writing (the seventeenth repair, item 4), which `written_fault` reads in the file a
# command wrote, each side of every conflict taken whole: the Doc's side of a carry's stop, no table line in it, reads
# as the carry wrote the Doc's units, not as the Doc's text. The carry's own text holds it too (`OneCarry`), so it is
# no fault of the merge or of how `sync` and `pull` write the stop (`KnownGapCarry`). The three gaps of the
# seventeenth and eighteenth repairs tied to a table, a stop's Doc's side reading rows as a paragraph, a stop's
# markers inside a table, and an item left loose after a table, are gone with the nineteenth repair: every text a
# command writes holds whole tables on both sides (S2, `whole_fault`). A cut of the carry's own anywhere else is a
# fault.
STOP_GAPS = ("the Doc's side, no table line, reads as the carry wrote the Doc's units, not as the Doc's text",)


def written_fault(code: int, got: str, base: str, mine: str, doc: str, snapshot: str | None = None,
                  export: str | None = None) -> tuple:
    """The seventeenth repair, item 4: each side of every conflict in the file `sync` or `pull` wrote, taken whole,
    holds that side's units whole (`cut_fault` on each side: no unit joined or torn, by its kinds and its lines, the
    eighteenth repair). A cut is the known gap (`STOP_GAPS`) only on the Doc's side, of a line with no table in it,
    where the carry's own text, as `sync` takes it (`md2gdoc._carry_b`, `md2gdoc._tightened`), answered by that side,
    reads that line so too, or, a line the side added, reads a line so; else it is a fault. As (the fault, the names
    of the gaps)."""
    if code != md2gdoc.EXIT_CONFLICT:
        return None, None
    got, mine = got.replace("\r\n", "\n"), mine.replace("\r\n", "\n")
    cuts = {1: _cut_lines(got, base, mine, doc), 2: _cut_lines(_exchanged(got), base, doc, mine)}
    if not cuts[1] and not cuts[2]:
        return None, None
    snapshot, export = snapshot or base, export or doc
    try:
        carried = md2gdoc._carry_b(base, snapshot, export)
    except md2gdoc.Conflict as c:
        carried = md2gdoc._tightened(c.marked, export)
    own = {1: _cut_lines(carried, base, base, doc, True), 2: _cut_lines(_exchanged(carried), base, doc, base, True)} \
        if carried is not None else {1: {}, 2: {}}
    was, lines, found = set(base.split("\n")), got.split("\n"), False

    def kept(shapes, added: bool = False) -> frozenset:  # a line joined to or torn from one of no base, a line the
        # side added, is as the carry's lines; and a line the side added reads as the carry's lines there, by kinds
        return frozenset(z for z in shapes or () if z[0] not in ("joined", "torn") or z[1] in was and not added)
    regions = _regions(lines)
    for s in (1, 2):
        inside = {x for x, r in zip(lines, regions) if r and r[0] == s}  # the joins `_cut_lines` reads, of sides
        mine_own = {x: kept(shapes, x not in inside) for x, shapes in own[s].items()}
        kinds = {kept(shapes, True) for shapes in own[s].values()}
        for x, shapes in cuts[s].items():  # a line the side added, in the carry's stop, as the carry's lines there
            shapes = kept(shapes, x not in was)
            if mine_own.get(x) != shapes and not (x not in was and shapes in kinds):
                return Fault(f"the {('file', 'Doc')[s - 1]}'s side kept cuts a unit: {x!r} reads as "
                             f"{sorted(shapes, key=str)}, which the carry's own text does not", "cut"), None
            if s == 2 and not x.lstrip().startswith("|"):
                found = True
            else:
                return Fault(f"the {('file', 'Doc')[s - 1]}'s side kept cuts a unit as the carry wrote it, {x!r}, "
                             "where no known gap is tied", "cut"), None
    return None, STOP_GAPS if found else ()


def _runs_of(text: str) -> list[tuple]:
    """A text's runs of lines with words, each a tuple, read by the lines alone: the units a generator writes apart,
    a tight list one run."""
    out, run = [], []
    for x in text.replace("\r\n", "\n").split("\n") + [""]:
        if x.strip():
            run.append(x)
        elif run:
            out.append(tuple(run))
            run = []
    return out


LIST_ITEM = re.compile(r"[ \t]*(?:[-*+]|\d+[.)])[ \t]")
BLOCK_OPEN = re.compile(r"[ \t]*(?:[-*+][ \t]|\d+[.)][ \t]|#{1,6}[ \t]|>|```|~~~)")  # a line a table ends at


def _side_views(got: str) -> dict:
    """Each side's view of a written text, line by line with its place: 0 outside the markers, n+1 in conflict n."""
    lines = got.replace("\r\n", "\n").split("\n")
    views: dict = {1: ([], []), 2: ([], [])}
    for x, r in zip(lines, _regions(lines)):
        if r is None:
            continue
        for s in (1, 2):
            if r == 0 or r[0] == s:
                views[s][0].append(x)
                views[s][1].append(0 if r == 0 else r[1] + 1)
    return views


def whole_fault(code: int, got: str, base: str, mine: str, doc: str) -> Fault | None:
    """THE NINETEENTH REPAIR's oracle, S1 and S2, on a file `sync` or `pull` wrote with conflict markers, from the
    texts and what the generator wrote alone, no function of md2gdoc's. S1: every line of the file's text stands in
    the file's view, every conflict answered by the file, as often as the file holds it, but as many times less as
    the Doc's text holds it less than the base, or not at all where a run of lines with words of the base that
    holds it is no run of the Doc's (`_runs_of`): the Doc's change, merged where no conflict is; and two lines the
    file and the Doc each hold once stand in an order one of them gives. S2: in each side's view no table, a run of
    lines that start with `|`, stands partly in a conflict and partly outside or in another, opens on anything but
    a header and its delimiter row, or stands glued so that it reads otherwise, under a list item or over a line
    that opens no block, where its own text (the file's, or the Doc's) does not hold the two side by side; no table
    of that own text whose lines the view holds once stands so; and no carry's stop, a block whose closing line
    names its cause, begins or ends between two items of a list with no blank line between them."""
    if code != md2gdoc.EXIT_CONFLICT:
        return None
    base, mine, doc = (t.replace("\r\n", "\n") for t in (base, mine, doc))
    views = _side_views(got)
    closers = [x for x in got.replace("\r\n", "\n").split("\n") if x.startswith(">>>>>>> ")]
    stops = {n + 1 for n, x in enumerate(closers) if x.startswith(f">>>>>>> {md2gdoc.THEIRS}: ")}  # named: a stop
    view = views[1][0]
    have, own = collections.Counter(view), collections.Counter(mine.split("\n"))
    was, now = collections.Counter(base.split("\n")), collections.Counter(doc.split("\n"))
    runs = set(_runs_of(doc))
    changed = {x for run in _runs_of(base) if run not in runs for x in run}  # lines of a run the Doc changed
    for x in own:
        if x.strip() and have[x] < own[x] and own[x] - have[x] > was[x] - now[x] and x not in changed:
            return Fault(f"S1: the file's line {x!r} {have[x]} times in the file's view, {own[x]} in the file, and "
                         f"the Doc's change took out {max(was[x] - now[x], 0)}", "count")
    once = [x for x in mine.split("\n") if x.strip() and own[x] == have[x] == now[x] == 1]
    there = {x: k for k, x in enumerate(doc.split("\n")) if x in set(once)}
    seen = {x: k for k, x in enumerate(view) if x in there}
    if any(there[x] < there[y] and seen[x] > seen[y] for n, x in enumerate(once) for y in once[n + 1:]):
        return Fault("S1: two lines of the file stand in the file's view in an order neither side gives", "order")
    for s, text in ((1, mine), (2, doc)):
        lines, place = views[s]
        src, shown = text.split("\n"), bare_text(text).split("\n")
        beside = set(zip(src, src[1:])) | set(zip(shown, shown[1:]))  # a row as a Doc holds it, no cell past the last
        rows = {x for t0, t1 in _table_runs(src) if t1 - t0 > 1 and _delimiter(src[t0 + 1]) for x in src[t0:t1]}
        known = {tuple(t[k0:k1]) for t in (base.split("\n"), mine.split("\n"), src) for k0, k1 in _table_runs(t)}
        for t0, t1 in _table_runs(lines):
            if not rows & set(lines[t0:t1]):  # lines that start with `|` and read as no table of its text's
                continue
            if len(set(place[t0:t1])) > 1:
                return Fault(f"S2: side {s}'s table {lines[t0]!r} stands in two places", "cut")
            if tuple(lines[t0:t1]) in known:  # a text's own lines, as that text reads them
                continue
            if t1 - t0 < 2 or not _delimiter(lines[t0 + 1]):
                return Fault(f"S2: side {s}'s table line {lines[t0]!r} opens no table: rows apart from their header",
                             "cut")
            for k, pair in ((t0 - 1, (lines[t0 - 1], lines[t0]) if t0 else None),
                            (t1, (lines[t1 - 1], lines[t1]) if t1 < len(lines) else None)):
                # glued so that it reads otherwise: the table under an item, which takes it in, or a line under the
                # table that opens no block of its own, which it takes in as a row
                if pair is not None and lines[k].strip() and pair not in beside and \
                        (LIST_ITEM.match(lines[k]) if k < t0 else not BLOCK_OPEN.match(lines[k])):
                    return Fault(f"S2: side {s}'s table glued to {lines[k]!r}", "cut")
        for n in stops:  # a carry's stop inside a tight list takes in the whole list
            ks = [k for k, q in enumerate(place) if q == n]
            for k, j in ((ks[0] - 1, ks[0]), (ks[-1] + 1, ks[-1])) if ks else ():
                if 0 <= k < len(lines) and LIST_ITEM.match(lines[k]) and LIST_ITEM.match(lines[j]):
                    return Fault(f"S2: side {s}'s stop {n} begins or ends inside a list, at {lines[j]!r}", "cut")
        held = collections.Counter(lines)
        at = {x: place[k] for k, x in enumerate(lines) if held[x] == 1}
        mine_n = collections.Counter(src)
        for t0, t1 in _table_runs(src):
            got_at = {at[x] for x in src[t0:t1] if mine_n[x] == 1 and x in at and not _delimiter(x)}
            if len(got_at) > 1:
                return Fault(f"S2: side {s}'s own table {src[t0]!r} stands in two places", "cut")
    return None


def unit_marks(text: str) -> collections.Counter:
    return collections.Counter(unit_texts(text))


def name_marks(text: str) -> collections.Counter:
    """The names a text of `mixed_doc` holds: each unit's (P3, L31, T20, Code5, em2...) and each edit's token; not a
    row's second cell (c0, c1), which every table holds."""
    return collections.Counter(re.findall(r"\b(?!c\d)[A-Za-z]+\d+", text))


def both_run(seed: int, n: int, folder: "_Folder") -> tuple:
    """n trials of `BothSidesFuzz` (`_both_case`) through `sync` in `folder`: the outcomes, the faults, the
    times `_both_added` ended in its conflict, and the known gaps by name (`near_gap`)."""
    r = random.Random(seed)
    got, faults, ends, gaps = {}, [], [], collections.Counter()
    both_added = md2gdoc._both_added

    def counted(*args):
        lines, end = both_added(*args)
        ends.append(end)
        return lines, end
    for k in range(n):
        units, mine, doc, edits = _both_case(r)
        base = _both_text(units)
        folder.put(_both_text(mine), state_b(base, base))
        drive = ExportDrive(_both_text(doc))
        try:
            with mock.patch.object(md2gdoc, "_both_added", counted):
                code, _, err = folder.sync_written(drive)
        except Exception as e:  # noqa: BLE001 - counted, never hidden
            faults.append((k, edits, f"{type(e).__name__}: {e}"))
            continue
        got_text = folder.md.read_text(encoding="utf-8")
        fault = both_fault(code, got_text, units, edits)  # every oracle, on every trial (the twelfth repair)
        fault = worst(fault, merge_fault(base, _both_text(mine), _both_text(doc)), *((
            sides_fault(got_text, base, _both_text(mine), _both_text(doc), unit_marks),
            sides_fault(got_text, base, _both_text(mine), _both_text(doc), name_marks),
            conflict_fault(got_text, base, _both_text(mine), _both_text(doc)),
            id_fault(got_text, code, base, _both_text(mine), _both_text(doc), both_id))
            if code in (0, md2gdoc.EXIT_CONFLICT) else ()))
        if gap := near_gap(fault, code, base, _both_text(mine), _both_text(doc), both_id):
            gaps[gap] += 1
            fault = None
        # each side of every conflict of the file written, taken whole (the seventeenth repair, item 4)
        written, stops = written_fault(code, got_text, base, _both_text(mine), _both_text(doc))
        fault = worst(fault, written, whole_fault(code, got_text, base, _both_text(mine), _both_text(doc)))
        gaps.update(stops or ())
        if fault is None and code == 0:
            files, calls = folder.files(), len(drive.calls)
            again, out, _ = folder.run_cmd(drive, "sync")
            if again != 0 or "in sync" not in out or folder.files() != files or \
                    [c for c in drive.calls[calls:] if c in WRITES]:
                fault = "a second sync was not quiet"
        if fault:
            faults.append((k, edits, fault))
        key = f"{edits[0][0]} + {edits[1][0]}: exit {code}"
        got[key] = got.get(key, 0) + 1
    return got, faults, ends, gaps


class BothSidesFuzz(_Folder):
    """A seeded fuzz of `sync` of rules 2 with both sides changed (`_both_case`). It holds: no exception; exit 0 only
    where the file holds both changes or the two were the same, else a conflict; nothing joined; `sides_fault` by
    the units' words and by their names, and `conflict_fault`; `merge_fault`, the eighth repair's I1 to I5, and
    `id_fault` by each unit's first word (the ninth repair); after exit 0 a second sync quiet. Its counts by
    outcome are held, so that a change of the merge shows, and the times `_both_added` ends in its conflict (the
    fifth repair, item 1)."""

    N = 5000 if EVERYTHING else 1000
    # The ninth repair drew the counts again: unit ids for the oracle (items Item00, Item01...), a paragraph moved
    # and a word of it changed (`movechg`), and moves that cross one case in ten; a move with an edit is a move now.
    # The tenth repair moved them again: a move edited on the way is a delete and an add (P1), a cross only of lines
    # both sides hold as the base does (P3), so more of `movechg` merge
    OUTCOMES = {"add + add: exit 0": 45, "add + add: exit 2": 7, "add + change: exit 0": 92,
                "add + delete: exit 0": 20, "add + move: exit 0": 23, "add + movechg: exit 0": 12,
                "change + add: exit 0": 95, "change + change: exit 0": 99, "change + change: exit 2": 166,
                "change + delete: exit 0": 30, "change + delete: exit 2": 18, "change + move: exit 0": 20,
                "change + move: exit 2": 7, "change + movechg: exit 0": 18, "change + movechg: exit 2": 9,
                "delete + add: exit 0": 22, "delete + change: exit 0": 28, "delete + change: exit 2": 28,
                "delete + delete: exit 0": 22, "delete + delete: exit 2": 2, "delete + move: exit 0": 5,
                "delete + move: exit 2": 8, "delete + movechg: exit 0": 5, "delete + movechg: exit 2": 6,
                "move + add: exit 0": 16,
                "move + change: exit 0": 19, "move + change: exit 2": 6, "move + delete: exit 0": 4,
                "move + delete: exit 2": 10, "move + move: exit 0": 11, "move + move: exit 2": 12,
                "move + movechg: exit 0": 21, "move + movechg: exit 2": 5, "movechg + add: exit 0": 14,
                "movechg + change: exit 0": 13, "movechg + change: exit 2": 7, "movechg + delete: exit 0": 3,
                "movechg + delete: exit 2": 7, "movechg + move: exit 0": 24, "movechg + move: exit 2": 7,
                "movechg + movechg: exit 0": 25, "movechg + movechg: exit 2": 9}
    OUTCOMES_ALL = {"add + add: exit 0": 176, "add + add: exit 2": 26, "add + change: exit 0": 444,
                    "add + delete: exit 0": 105, "add + move: exit 0": 89, "add + movechg: exit 0": 73,
                    "change + add: exit 0": 457, "change + change: exit 0": 536, "change + change: exit 2": 850,
                    "change + delete: exit 0": 139, "change + delete: exit 2": 132, "change + move: exit 0": 81,
                    "change + move: exit 2": 39, "change + movechg: exit 0": 87, "change + movechg: exit 2": 47,
                    "delete + add: exit 0": 109, "delete + change: exit 0": 127, "delete + change: exit 2": 167,
                    "delete + delete: exit 0": 108, "delete + delete: exit 2": 6, "delete + move: exit 0": 20,
                    "delete + move: exit 2": 39, "delete + movechg: exit 0": 24, "delete + movechg: exit 2": 24,
                    "move + add: exit 0": 105,
                    "move + change: exit 0": 96, "move + change: exit 2": 28, "move + delete: exit 0": 18,
                    "move + delete: exit 2": 43, "move + move: exit 0": 79, "move + move: exit 2": 73,
                    "move + movechg: exit 0": 98, "move + movechg: exit 2": 25, "movechg + add: exit 0": 70,
                    "movechg + change: exit 0": 72, "movechg + change: exit 2": 43, "movechg + delete: exit 0": 19,
                    "movechg + delete: exit 2": 47, "movechg + move: exit 0": 102, "movechg + move: exit 2": 42,
                    "movechg + movechg: exit 0": 97, "movechg + movechg: exit 2": 38}
    # The times `_both_added` ends in its conflict: none since the eighth repair, which asks it only where both put
    # lines in at one place of the base; two numbered lists added where the blank lines of the two sides differ are
    # the units' check's conflict now, and `_both_added`'s own is `EighthRepair`'s
    FALLBACK, FALLBACK_ALL = 0, 0
    # The KNOWN GAPS (`near_gap`, `KnownGapNearMoves`), by name, each a flaw of place alone: P4, a paragraph moved
    # and edited, read as a delete and an add, in an order no side made. P1, that against the other side's delete,
    # 13 and 71 till the twelfth repair, is a conflict now. The one pinned here till the seventh repair, two moves
    # that cross (case 249), is a conflict (`_crossed`); a move past one unit read as that unit's move (2708) merges
    # as `merge3` gives it and as `both_fault` reads it
    GAPS = {NEAR_GAPS[0]: 27}
    GAPS_ALL = {NEAR_GAPS[0]: 145, NEAR_GAPS[2]: 2}

    def test_the_fuzz(self):
        got, faults, ends, gaps = both_run(66, self.N, self)
        self.assertEqual(faults[:5], [])
        self.assertEqual(dict(gaps), self.GAPS_ALL if EVERYTHING else self.GAPS)
        self.assertEqual(got, self.OUTCOMES_ALL if EVERYTHING else self.OUTCOMES)
        self.assertEqual(sum(ends), self.FALLBACK_ALL if EVERYTHING else self.FALLBACK)


# ---- A second both-sides fuzz, of another generator (PT-066 step 3, release B part 2a, the fifth repair, item 4):
# the confirmation review's, of units of every kind but HTML, a file with CRLF line ends or none at its end, and a
# second edit on the file's side

MIXED_WORDS = ("alpha", "beta", "gamma", "delta", "eps", "zeta", "eta", "theta")


def _mixed_unit(r: random.Random, kind: str, n: int) -> list[str]:
    def w():
        return " ".join(r.choice(MIXED_WORDS) for _ in range(r.randint(2, 4)))
    if kind == "para":
        return [f"P{n} {w()} *em{n}* end."]
    if kind == "para2":
        return [f"Q{n} {w()} **bold{n}** [link{n}](https://x.org/{n}) end."]
    if kind == "head":
        return [f"## H{n} {w()}"]
    if kind == "near":  # near-equal paragraphs: every one the same words but its name (the seventh repair, item 2)
        return [f"N{n} the paragraph has many words in it."]
    if kind == "list":
        return [f"* L{n}{i} {w()}" for i in range(r.randint(1, 3))]
    if kind == "olist":
        return [f"{i + 1}. O{n}{i} {w()}" for i in range(r.randint(1, 3))]
    if kind == "table":
        return ["| a | b |", "| :---- | :---- |"] + [f"| T{n}{i} {r.choice(MIXED_WORDS)} | c{i} |"
                                                    for i in range(r.randint(1, 2))]
    if kind == "code":
        return ["```", f"Code{n} = {r.randint(0, 9)}", f"x{n} {r.choice(MIXED_WORDS)}", "```"]
    return [f"> Z{n} {w()}"]


def mixed_doc(r: random.Random) -> list[list[str]]:
    kinds = ("para", "head", "list", "olist", "table", "code", "quote", "para2", "near", "near")
    return [_mixed_unit(r, r.choice(kinds), n) for n in range(r.randint(2, 7))]


def mixed_text(us: list, crlf: bool = False, final: bool = True) -> str:
    s = "\n\n".join("\n".join(u) for u in us) + ("\n" if final else "")
    return s.replace("\n", "\r\n") if crlf else s


def mixed_edit(r: random.Random, us: list, side: str, at: int | None = None) -> tuple[list, str, str | None]:
    """One edit of a side, at unit `at` or one drawn: (the units after it, what it was, a token the merge must keep,
    or for a delete one it must not bring back)."""
    us = [list(u) for u in us]
    k = at if at is not None else r.randrange(len(us))
    how = r.choice(["change", "change", "add", "add", "delete", "addline", "move", "movechange"])
    tok = f"{side}x{r.randint(100, 999)}"
    if how in ("move", "movechange") and len(us) > 1:  # a unit moved, a word of it changed on the way or not
        unit = us.pop(k)
        changed = _mixed_changed(r, unit, tok) if how == "movechange" else None
        us.insert(r.choice([m for m in range(len(us) + 1) if m != k]), changed or unit)
        return (us, "movechange", tok) if changed else (us, "move", None)
    if how in ("move", "movechange"):
        how = "change"
    if how == "change":
        j = r.randrange(len(us[k]))
        if us[k][j] in ("```", "| :---- | :---- |", "| a | b |"):
            j = 1 if len(us[k]) > 1 and us[k][1] not in ("```", "| :---- | :---- |") else j
        parts = us[k][j].split(" ")
        if len(parts) > 2:
            parts[2] = tok
            us[k][j] = " ".join(parts)
            return us, "change", tok
        how = "add"
    if how == "addline":
        last = us[k][-1]
        if last.startswith("* "):
            us[k].append(f"* {tok} item")
            return us, "add", tok
        if last[:1].isdigit():
            us[k].append(f"{len(us[k]) + 1}. {tok} item")
            return us, "add", tok
        if last.startswith("|"):
            us[k].append(f"| {tok} | z |")
            return us, "add", tok
        if last == "```":
            us[k].insert(len(us[k]) - 1, f"{tok} = 1")
            return us, "add", tok
        how = "add"
    if how == "add":
        new = r.choice([[f"{tok} new para."], [f"## {tok} head"], [f"* {tok} item"], [f"> {tok} quote"]])
        us.insert(k + 1 if r.random() < 0.7 else 0, new)
        return us, "add", tok
    if how == "delete" and len(us) > 1:
        gone = us.pop(k)
        tok = next(x for x in " ".join(gone).replace("|", " ").split() if x[:1].isupper() and
                   any(c.isdigit() for c in x))
        return us, "delete", tok
    return us, "none", None


def _mixed_changed(r: random.Random, unit: list[str], tok: str) -> list[str] | None:
    """A unit of `mixed_doc` with the third word of one of its lines changed to `tok`, or None where none has one."""
    lines = [j for j, x in enumerate(unit) if len(x.split(" ")) > 2 and x not in ("| a | b |", "| :---- | :---- |")]
    if not lines:
        return None
    j, unit = r.choice(lines), list(unit)
    parts = unit[j].split(" ")
    parts[2] = tok
    unit[j] = " ".join(parts)
    return unit


def mixed_crossed(r: random.Random, us: list) -> tuple[list, list, list]:
    """Moves that cross (the ninth repair): the file moves unit i to after unit j, the Doc moves j to before i,
    each changing a word of its unit half the time. The two sides' units and their edits."""
    i, j = sorted(r.sample(range(len(us)), 2))
    sides, edits = [], []
    for side, k, to in (("F", i, j), ("D", j, i)):
        tok = f"{side}x{r.randint(100, 999)}"
        rest = [list(u) for n, u in enumerate(us) if n != k]
        changed = _mixed_changed(r, us[k], tok) if r.random() < 0.5 else None
        rest.insert(rest.index(us[to]) + (side == "F"), changed or list(us[k]))
        sides.append(rest)
        edits.append(("movechange", tok) if changed else ("move", None))
    return sides[0], sides[1], edits


def mixed_id(line: str) -> list[str]:
    """The ids of a line of `mixed_doc`: the names of its units' lines (P3, L31, T20, Code5, x5...) and the tokens of
    the edits that added or changed it (Fx183); not em3, bold6, link6 or c0, which are words of a unit."""
    return re.findall(r"\b(?:[PQHNLOTZ]\d+|Code\d+|x\d+|[FDG]x\d+)\b", line)


def whole_units(got: str, texts: list[str]) -> str | None:
    """A unit of the merged text that is by its words a unit of none of the three texts (base, file, Doc), nor the
    merge of one block both changed: its lines all in one block of lines (lines with no blank line between) of the
    base, one of the file's and one of the Doc's, the file's and the Doc's each sharing a line with the base's. A
    join or a tear is neither."""
    def blocks(text: str) -> list[set]:
        return [set(b.split("\n")) for b in re.split(r"\n[ \t]*\n", text.strip("\n")) if b.strip()]
    base, mine, theirs = (blocks(t) for t in texts)
    known = {t for x in texts for t in unit_texts(x)}
    for u in md2gdoc.units(got)[0]:
        lines = set(u["src"])
        if " ".join(u["text"].split()) in known or any(
                lines <= x | y | z for x in base for y in mine if y & x for z in theirs if z & x):
            continue
        return Fault(f"a unit of none of the three texts: {u['text'][:80]!r}", "join")
    return None


def mixed_fault(code: int, got: str, base: str, file_text: str, doc_text: str, edits: list) -> str | None:
    """What is wrong with a sync of `MixedBothSidesFuzz`: an exit but 0 and 2; exit 2 with no conflict in the file;
    exit 0 with a change or an addition of either side lost, a delete undone, a unit of the Doc's holding a token of
    the file's (a join), or a unit of none of the three texts; and at exit 0 or 2 `sides_fault` by the names."""
    if code:
        if code == md2gdoc.EXIT_CONFLICT and f"<<<<<<< {md2gdoc.OURS}" in got:
            return sides_fault(got, base, file_text, doc_text, name_marks) or \
                conflict_fault(got, base, file_text, doc_text)
        return Fault("exit 2 and no conflict in the file" if code == md2gdoc.EXIT_CONFLICT else f"exit {code}",
                     "exit")
    if fault := sides_fault(got, base, file_text, doc_text, name_marks):
        return fault
    if len({t for _, t in edits}) == 1 and len({k for k, _ in edits}) == 1:
        return None  # the same edit on both sides
    for (what, tok), side in zip(edits, (file_text, doc_text, file_text)):
        if tok is None or what in ("add", "change", "movechange") and tok not in side or \
                what == "delete" and tok in side:
            continue
        if what in ("change", "add", "movechange") and tok not in got:
            return Fault(f"exit 0 and the {what} of {tok} lost", "count")
        if what == "delete" and tok in got.split() + [w.strip("*") for w in got.split()]:
            return Fault(f"exit 0 and the delete of {tok} undone", "count")
    tokens = [t for k, t in edits if k in ("change", "add", "movechange")]
    for u in unit_texts(got):
        hit = {t[0] for t in tokens if t in u}
        if "D" in hit and hit & {"F", "G"} and "Code" not in u and not u.startswith("|"):
            return Fault(f"a unit joined: {u[:80]!r}", "join")
    return whole_units(got, [base, file_text, doc_text])


def mixed_trial(r: random.Random, n: int, folder: "_Folder") -> tuple[str, str | None, tuple]:
    """One trial: the outcome's key, its fault and the known gaps it is: the tenth repair's (`near_gap`), whose
    fault is then None, and the carry's writing in the file written (`written_fault`, the seventeenth repair)."""
    us = mixed_doc(r)
    crlf, final = r.random() < 0.1, r.random() > 0.1
    same = r.random() < 0.5
    at = r.randrange(len(us))
    if r.random() < 0.1:  # moves that cross (the ninth repair)
        f, d, edits = mixed_crossed(r, us)
        (fk, ft), (dk, dt) = edits
        same = False
    else:
        f, fk, ft = mixed_edit(r, us, "F", at)
        d, dk, dt = mixed_edit(r, us, "D", at if same else None)
        edits = [(fk, ft), (dk, dt)]
    if r.random() < 0.3 and len(f) > 1:  # a second edit on the file's side
        f, gk, gt = mixed_edit(r, f, "G")
        edits.append((gk, gt))
    base, file_text, doc_text = mixed_text(us), mixed_text(f, crlf, final), mixed_text(d)
    folder.put(file_text, state_b(base, base))
    drive = ExportDrive(doc_text)
    key = f"{fk} + {dk}{' (one place)' if same else ''}"
    try:
        code, _, err = folder.sync_written(drive)
    except Exception as e:  # noqa: BLE001 - counted, never hidden
        return key, f"{type(e).__name__}: {e}", None
    got = folder.md.read_text(encoding="utf-8")
    fault = worst(mixed_fault(code, got, base, file_text.replace("\r\n", "\n"), doc_text, edits),
                  merge_fault(base, file_text.replace("\r\n", "\n"), doc_text),  # every oracle (the twelfth repair)
                  id_fault(got, code, base, file_text, doc_text, mixed_id) if code in (0, md2gdoc.EXIT_CONFLICT)
                  else None)
    if gap := near_gap(fault, code, base, file_text.replace("\r\n", "\n"), doc_text, mixed_id):
        fault = None
    written, stops = written_fault(code, got, base, file_text, doc_text)
    fault = worst(fault, written, whole_fault(code, got, base, file_text, doc_text))
    gaps = ((gap,) if gap else ()) + (stops or ())
    if fault and code not in (0, md2gdoc.EXIT_CONFLICT):
        fault += ": " + " ".join(announced(err).split())[:160]
    if fault is None and code == 0:
        files, calls = folder.files(), len(drive.calls)
        again, out, _ = folder.run_cmd(drive, "sync")
        if again != 0 or "in sync" not in out or folder.files() != files or \
                [c for c in drive.calls[calls:] if c in WRITES]:
            fault = "a second sync was not quiet"
    return f"{key}: exit {code}", fault and f"{fault}; base {base!r}, file {file_text!r}, Doc {doc_text!r}", gaps


class MixedBothSidesFuzz(_Folder):
    """A second seeded fuzz of `sync` with both sides changed, of the confirmation review's generator (`mixed_doc`,
    `mixed_edit`): two to seven units of every kind but HTML, near-equal paragraphs among them (the seventh repair),
    a word changed, a unit or a line added, a unit deleted, at one place half the time; every conflict held by
    `sides_fault`, `conflict_fault` and `id_fault` (`mixed_id`); a unit moved, a word of it changed on the way or
    not, and moves that cross one trial in ten (the ninth repair); a second edit on the file's side three times in
    ten; the file with CRLF
    line ends once in ten and with none at its end once in ten. It holds: no exception; no exit but 0 and 2; exit 0
    only where the file holds both changes or the two were the same; every unit of the result a whole unit of one of
    the three texts, or a code block both changed merged (`whole_units`); after exit 0 a second sync quiet. Run as a
    script with seeds after it, it runs 5,000 trials of each and prints the faults by class. The tenth repair's
    known gaps (`near_gap`) are counted by name and held."""

    N = 5000 if EVERYTHING else 1000
    GAPS = {NEAR_GAPS[0]: 25, STOP_GAPS[0]: 2}  # P1, 10 and 63 till the twelfth repair, is a conflict now
    GAPS_ALL = {NEAR_GAPS[0]: 125, STOP_GAPS[0]: 6}  # and 5 of a stop inside a table till the nineteenth

    def test_the_fuzz(self):
        r, faults, gaps = random.Random(66), [], collections.Counter()
        for n in range(self.N):
            _, fault, gap = mixed_trial(r, n, self)
            if fault:
                faults.append((n, fault))
            gaps.update(gap)
        self.assertEqual(faults[:3], [])
        self.assertEqual(dict(gaps), self.GAPS_ALL if EVERYTHING else self.GAPS)


# ---- The eighth repair (PT-066 step 3, release B part 2a): `merge_b` rebuilt as a merge by changes in the base's
# lines, and an oracle of its invariants I1 to I5 that pairs no units (no `pair`, no `_in_order`): it reads lines by
# their text and counts them.

def _lines(text: str) -> list[str]:
    """A text's lines with words, in order: blank lines are layout, which the merge may lay out (`_both_added`)."""
    return [x for x in text.replace("\r\n", "\n").split("\n") if x.strip()]


def _order_fault(view: list[str], texts: tuple, either: bool = False) -> str | None:
    """Two lines of the base, each once in `view` and the base, that stand in an order no text gives them: the
    base's order, or the order a side changed it to; both sides changing it, differently, is a fault too (crossing
    moves). A line a side put in has no order but its side's, which the other side's move may change. `either`, for
    a side's view of a conflict: the order of any of the three texts, for lines both sides hold."""
    def places(lines: list[str]) -> dict:
        n = collections.Counter(lines)
        return {x: k for k, x in enumerate(lines) if n[x] == 1}
    (pa, pb, pc) = [places(t) for t in texts]
    seen = [x for x in places(view) if x in pa]
    for i, u in enumerate(seen):
        for v in seen[i + 1:]:
            was = pa[u] < pa[v]
            sides = [p[u] < p[v] for p in (pb, pc) if u in p and v in p]
            changed = {x for x in sides if was is None or x != was}
            if either:  # a side's view: the order of any text, as its conflicts keep its own; a line a side
                # changed has no order by its text in that side, which `id_fault` reads by ids (the ninth repair)
                if len(sides) == 2 and not any(sides + [was]):
                    return Fault(f"{u!r} before {v!r}, which no text has", "order", (u, v))
                continue
            if len(changed) > 1:
                return Fault(f"{u!r} and {v!r}: both sides changed their order, differently", "order", (u, v))
            if (changed.pop() if changed else was) is False:
                return Fault(f"{u!r} before {v!r}, which no text has", "order", (u, v))
    return None


CONFLICT = r"<<<<<<< [^\n]*\n(.*?)=======\n(.*?)>>>>>>> [^\n]*"


def _exchanged(got: str) -> str:
    """A merge's text with each conflict's two sides exchanged, so that its file's side is the Doc's."""
    return re.sub(CONFLICT, lambda m: f"<<<<<<< {md2gdoc.OURS}\n{m.group(2)}=======\n{m.group(1)}>>>>>>> "
                  f"{md2gdoc.THEIRS}", got, flags=re.S)


def _table_runs(lines: list[str]) -> list[tuple[int, int]]:
    """The runs of lines that start with `|`, a table's lines each, as (first, past the last)."""
    out: list = []
    for i, x in enumerate(lines):
        if x.lstrip().startswith("|") and out and out[-1][1] == i:
            out[-1] = (out[-1][0], i + 1)
        elif x.lstrip().startswith("|"):
            out.append((i, i + 1))
    return out


def _cells(line: str) -> int:
    """A table line's cells as a reader counts them: split at each pipe no backslash escapes, the empty ends left
    out, so a row's empty cells at its end count for nothing, as no Doc shows them."""
    parts = re.split(r"(?<!\\)\|", line.strip())
    if parts and not parts[0].strip():
        parts = parts[1:]
    while parts and not parts[-1].strip():
        parts.pop()
    return len(parts)


def _delimiter(line: str) -> bool:
    """Whether a line is a table's delimiter row, `| --- | :--- |`: the table's form, which a Doc writes its own way."""
    return bool(re.fullmatch(r"\s*\|?[\s:|-]*-[\s:|-]*\|?\s*", line))


def _runs(text: str) -> list[list[str]]:
    """A text's tables by their lines alone: each run of lines that start with `|` (`_table_runs`)."""
    lines = text.replace("\r\n", "\n").split("\n")
    return [lines[s:e] for s, e in _table_runs(lines)]


def hidden_tables(text: str) -> list[list[str]]:
    """O1's tables: each table of a text (`_runs`) a row of whose body holds more cells than its header, a cell past
    its last column that no Doc holds: the tables THE ATOMIC RULE holds (the eighteenth repair). Read by the lines
    alone, no reader of md2gdoc's."""
    return [t for t in _runs(text) if len(t) > 2 and any(_cells(x) > _cells(t[0]) for x in t[2:])]


def doc_changed(base: str, doc: str, shown=None) -> set[str]:
    """THE GENERATOR'S KNOWLEDGE for O2: the header lines of the base's tables the Doc changed. Each table of the
    hidden-cell generators holds a header no other table holds (`_hc_table`), which an edit never changes but by
    deleting the table, splitting it, its header written again, or joining it to another, its header dropped: a
    table is unchanged where the Doc's text holds it whole, as a table of its own, as many times as the base does
    (the nineteenth repair: a split that leaves all its rows under the header written again is a table and a
    paragraph the Doc put above it, a blank line between, which changes no table by that repair's rule for F1).
    For a command, as a Doc shows the two (`shown`: no cell past a last column, Google's separator), since a Doc
    never held the cell an edit of the generator took out, and its delimiter row as any other, which the carry
    writes in the file's way; for `merge_b`, line for line."""
    view = shown or (lambda t: t)

    def whole(t: list[str]) -> tuple:
        return tuple("|-|" if shown and _delimiter(x) else x for x in view("\n".join(t)).split("\n"))
    new, old = (collections.Counter(whole(u) for u in _runs(t)) for t in (doc, base))
    return {t[0] for t in _runs(base) if new[whole(t)] != old[whole(t)]}


def _regions(lines: list[str]) -> list:
    """Each line of a marked text: 0 outside the markers, (1, n) on the file's side of conflict n, (2, n) on its
    Doc's side, None a marker line."""
    out, side, n = [], 0, -1
    for x in lines:
        if x.startswith("<<<<<<< "):
            side, n = 1, n + 1
            out.append(None)
        elif side == 1 and x == "=======":
            side = 2
            out.append(None)
        elif side and x.startswith(">>>>>>> "):
            side = 0
            out.append(None)
        else:
            out.append((side, n) if side else 0)
    return out


def atomic_fault(got: str, base: str, mine: str, doc: str, changed: set, conflicts: int,
                 export: str | None = None, shown=None) -> Fault | None:
    """THE ORACLE of the atomic rule (the eighteenth repair), on a merge's text or the file a command wrote,
    independent of all matching: tables are read by their lines (`hidden_tables`), whether the Doc changed one is
    the generator's (`changed`, `doc_changed`), lines are counted by their text.

    O1: each table of the file's text that holds a cell past its last column stands in `got` as the same run of
    whole lines, byte for byte and contiguous, outside the markers or inside one conflict's file's side. O2: where it
    stands outside the markers, the Doc had not changed it, or the Doc's table is the file's, line for line (as a Doc
    shows the two, `shown`, for a command: R7's same reading keeps the file's lines where both read alike). O3: no
    line with words, a delimiter row aside, stands in the file's view, every conflict answered by the file, or in the
    Doc's view, more often than its side's text holds it with the other side's change of that count made (I2's
    bound), nor in an exit 0's text more often than either side's change of it allows (I1's); the Doc's text of a
    command is its export too (`export`); and a row with a cell past its last column stands only where a text holds
    it."""
    got = got.replace("\r\n", "\n")
    lines = got.split("\n")
    where = _regions(lines)
    view = shown or (lambda t: t)
    doc_tables = _runs(doc)
    for t in hidden_tables(mine):
        at = [where[i] for i in range(len(lines) - len(t) + 1) if lines[i:i + len(t)] == t and
              len({where[i + k] for k in range(len(t))}) == 1 and (where[i] == 0 or where[i][0] == 1)]
        if not at:
            return Fault(f"O1: the file's table {t[0]!r}, which holds a cell past its last column, is not one run of "
                         "its lines outside the markers or on one conflict's file's side", "count")
        same = [view("\n".join(u)) for u in doc_tables if u[0] == t[0]] == [view("\n".join(t))]
        if 0 in at and t[0] in changed and not same:
            return Fault(f"O2: the file's table {t[0]!r} stands outside the markers, and the Doc changed it", "count")

    def count(text: str | None) -> collections.Counter:  # a table's delimiter row is its form, which the carry
        # writes in the file's way for a table the Doc added: not counted
        return collections.Counter(x for x in (text or "").replace("\r\n", "\n").split("\n")
                                   if x.strip() and not _delimiter(x))
    a, b, c = count(base), count(mine), count(doc) | count(export)
    if export is not None:  # a command: a row of the base the export shows as it was may stand with its cell, as
        # the Doc's text in the file's lines, however the generator wrote it (its "Doc's own form" takes the cell out)
        shows = count(export)
        c |= collections.Counter({x: shows[view(x)] for x in a if shows[view(x)]})
    known = set(a) | set(b) | set(c)
    views = ((0, got, None),) if not conflicts else ((1, answered(got, 1), b), (2, answered(got, 2), c))
    for side, text, own in views:
        for x, n in count(text).items():
            if side == 0:
                most = max(b[x], c[x], b[x] + c[x] - a[x])
            else:
                other = c if side == 1 else b
                most = max(own[x], own[x] + other[x] - a[x])
            if x in known and n > most:
                return Fault(f"O3: {x!r} {n} times in {('the result', 'the file view', 'the Doc view')[side]}, the "
                             f"base {a[x]}, the file {b[x]}, the Doc {c[x]}", "count")
        for t in hidden_tables(text):
            for x in t[2:]:
                if _cells(x) > _cells(t[0]) and x not in known:
                    return Fault(f"O3: the row {x!r}, a cell past its table's last column, is no text's", "count")
    return None


def merge_fault(base: str, mine: str, theirs: str) -> str | None:
    """What is wrong with `merge_b(base, mine, theirs)` by the eighth repair's invariants, read from the three texts
    and the result alone, lines with words by their text and count; the units, joined or torn, are the other
    fuzzes' (`both_fault`, `mixed_fault`'s `whole_units`):

    I1, exit 0: each line is there as often as the base holds it with each side's change of that count made (a
    change both made alike once, so where both add or both delete it, as few as the larger change); two lines of
    the base stand in an order a text gives them (`_order_fault`). I2, a conflict: each side's view, every conflict
    answered by that side, holds each line as often as that side's text does, or as that with the other side's
    change of that count made; the base's lines in an order a text gives them. I3: no line more often than the side
    that holds it most, unless both put it in (I1's count, and I2's). I4: a side unchanged gives the other's text
    byte for byte, but for THE ATOMIC RULE (the eighteenth repair): the file unchanged and holding a table with a
    cell past its last column (`hidden_tables`), the Doc's change may be a conflict, held by I2 and I5 as any other,
    whose Doc's view is the Doc's text byte for byte and one of whose file's sides holds such a table whole (the
    others may be what a row moved out of it takes in, `_halved`); the rest of the rule, by what the generator did,
    is `atomic_fault`'s.
    I5: the markers are well formed, one `=======` a conflict, no marker line in a view its text does not hold; a
    merge refused as `Unmarkable` only where a text holds a line that reads as a marker."""
    try:
        got, n = md2gdoc.merge_b(base, mine, theirs)
    except md2gdoc.Unmarkable:
        held = [x for t in (base, mine, theirs) for x in t.split("\n") if md2gdoc._marker_like(x)]
        return None if held else Fault("Unmarkable, and no text holds a line that reads as a marker", "marker")
    tables = hidden_tables(mine) if mine == base != theirs and n > 0 else []  # I4's one exception
    if tables:
        if answered(got, 2) != theirs:
            return Fault("I4: the file unchanged, the Doc's view of the conflicts is not the Doc's text", "count")
        sides = [m.split("\n") for m, _ in re.findall(CONFLICT, got, flags=re.S)]
        if not any(side[k:k + len(t)] == t for side in sides for t in tables for k in range(len(side))):
            return Fault("I4: the file unchanged, no conflict holds a table of the atomic rule whole", "count")
    if base in (mine, theirs) and not tables:
        return None if (got, n) == ((theirs if mine == base else mine), 0) else Fault(
            "I4: a side unchanged, the result is not the other side's text", "count")
    a, b, c = (collections.Counter(_lines(t)) for t in (base, mine, theirs))
    texts = tuple(_lines(t) for t in (base, mine, theirs))
    if not n:
        r = collections.Counter(_lines(got))
        for x in set(a) | set(b) | set(c) | set(r):
            db, dc = b[x] - a[x], c[x] - a[x]  # changes of one sign may be in part the same change, made once
            alike = min(abs(db), abs(dc)) if db * dc > 0 else 0
            if r[x] not in {a[x] + db + dc - (k if db > 0 else -k) for k in range(alike + 1)}:
                return Fault(f"I1: {x!r} {r[x]} times, the base {a[x]}, the file {b[x]}, the Doc {c[x]}", "count")
        return _order_fault(_lines(got), texts)
    opened = [x for x in got.split("\n") if x == f"<<<<<<< {md2gdoc.OURS}"]
    blocks = re.findall(r"<<<<<<< [^\n]*\n(.*?)>>>>>>> [^\n]*", got, flags=re.S)
    if len(opened) != n or len(blocks) != n or any(x.split("\n").count("=======") != 1 for x in blocks):
        return Fault("I5: the markers are not one block a conflict, each split once", "marker")
    placed = None  # an order fault of a view: the other view's counts checked on past it (the twelfth repair)
    for side, own, other in ((1, b, c), (2, c, b)):
        view = answered(got, side)
        held = collections.Counter(x for x in (mine if side == 1 else theirs).split("\n") if md2gdoc._marker_like(x))
        if collections.Counter(x for x in view.split("\n") if md2gdoc._marker_like(x)) - held:
            return Fault(f"I5: side {side}'s view holds a marker line its text does not", "marker")
        v = collections.Counter(_lines(view))
        for x in set(a) | set(own) | set(other) | set(v):
            lo, hi = sorted((own[x], own[x] + other[x] - a[x]))
            if not lo <= v[x] <= hi:
                return Fault(f"I2: side {side}'s view holds {x!r} {v[x]} times, its text {own[x]}, the base {a[x]}",
                             "count")
        if fault := _order_fault(_lines(view), texts, either=True):
            placed = placed or Fault(f"I2: side {side}'s view: {fault}", "order", fault.names)
    return placed


# ---- The ninth repair (PT-066 step 3, release B part 2a): unit identity. Each fuzz's generator gives every unit,
# or every line, an id its text keeps through every edit and move; `id_fault` reads the merge by those ids, so a
# line moved and edited on the way, which `merge_fault` reads as two lines, is still one.

def _ided(text: str, ident) -> list[tuple]:
    """The ids of a text's lines, in order, as (id, its line): `ident` gives each line's ids, as a carry's stop may
    write the Doc's side of a unit as one line."""
    return [(i, x) for x in text.replace("\r\n", "\n").split("\n") for i in ident(x)]


def _id_order(view: list, base: list, mine: list, theirs: list, side: int) -> str | None:
    """Two ids of the base, each once in the view and in the base and at most once in each side, in an order no
    side made. In side 1's view (the file's) or side 2's: that side's order where it moved them (its own move holds
    in its own view), else the base's or the order the other side moved them to. In a merge's result, side 0: the
    base's or the order of the one side that moved them; both changing it, differently, is a fault, and so are three
    ids in an order no text gives them: moves that cross, which no order of the two texts keeps both of."""
    def places(ids: list) -> dict:
        n = collections.Counter(ids)
        return {x: k for k, x in enumerate(ids) if n[x] == 1}
    own, other = (mine, theirs) if side != 2 else (theirs, mine)
    pv, pa, pm, po = places(view), places(base), places(own), places(other)
    twice = {x for t in (own, other) for x, n in collections.Counter(t).items() if n > 1}  # a side's copies
    seen = [x for x in pv if x in pa and x not in twice]
    for k, u in enumerate(seen):
        for w in seen[k + 1:]:
            was = pa[u] < pa[w]
            mine = pm[u] < pm[w] if u in pm and w in pm else None
            theirs = po[u] < po[w] if u in po and w in po else None
            if not side:
                changed = {x for x in (mine, theirs) if x is not None and x != was}
                if len(changed) > 1:
                    return Fault(f"ids {u} and {w}: both sides changed their order, differently", "order", (u, w))
                allowed = changed or {was}
            else:
                if mine is None or mine == was and theirs is None:  # a side lacks one: its order is no side's
                    continue  # to give, as the other side may have moved the one it holds past it
                allowed = {mine} if mine != was else {was, theirs} - {None}
            if True not in allowed:
                return Fault(f"id {u} before {w}, an order no side made", "order", (u, w))
    if not side:  # three ids in an order no text gives them: moves that cross (the file moves a below b, the Doc
        # b above a), which each pair alone may not show; a cross has two of them whose order both sides changed
        # (the tenth repair, P3: a move inside the stretch of the other's, nested, is no cross)
        three = [x for x in seen if x in pm and x in po]

        def both(x: str, y: str) -> bool:
            return (pm[x] < pm[y]) == (po[x] < po[y]) != (pa[x] < pa[y])
        for k, u in enumerate(three):
            for n, v in enumerate(three[k + 1:], k + 1):
                for w in three[n + 1:]:
                    if not any(p[u] < p[v] < p[w] for p in (pa, pm, po)) and \
                            (both(u, v) or both(v, w) or both(u, w)):
                        return Fault(f"ids {u}, {v}, {w} in an order no text gives them: moves that cross, merged",
                                     "order", (u, v, w))
    return None


def id_fault(got: str, conflicts: int, base: str, mine: str, theirs: str, ident) -> str | None:
    """What is wrong with a merge by the units' ids (`ident` gives a line's id, or None): in the result of an exit 0
    and in each side's view of a conflict, every conflict answered by that side, (a) each id as often as `merge_fault`
    counts a line, so at most once unless a side itself put it in twice, and (b) no id one side deleted and the other
    left untouched, its lines as the base holds them; and (c) each id's order to the others one a side made
    (`_id_order`). A move edited on the way, a unit split or joined, is one id throughout."""
    texts = [_ided(t, ident) for t in (base, mine, theirs)]
    ids = [[i for i, _ in t] for t in texts]
    a, b, c = (collections.Counter(t) for t in ids)
    lines = [collections.defaultdict(list) for _ in texts]
    for held, t in zip(lines, texts):
        for i, x in t:
            held[i].append(x)
    views = {0: got} if not conflicts else {1: answered(got, 1), 2: answered(got, 2)}
    placed = []  # order faults: the other view's counts and the cut checked on past them (the twelfth repair)
    for side, view in views.items():
        v = [i for i, _ in _ided(view, ident)]
        r = collections.Counter(v)
        who = ("the result", "the file's view", "the Doc's view")[side]
        for i in sorted(set(a) | set(b) | set(c) | set(r)):
            if side == 0:
                db, dc = b[i] - a[i], c[i] - a[i]
                alike = min(abs(db), abs(dc)) if db * dc > 0 else 0
                ok = {a[i] + db + dc - (k if db > 0 else -k) for k in range(alike + 1)}
            else:
                own, other = (b, c) if side == 1 else (c, b)
                lo, hi = sorted((own[i], own[i] + other[i] - a[i]))
                ok = set(range(lo, hi + 1))
            if r[i] in ok:
                continue
            if r[i] > max(a[i], b[i], c[i]):
                return Fault(f"(a) id {i} {r[i]} times in {who}, more than any text holds it", "count")
            for s, (gone, kept) in enumerate(((b, c), (c, b)), 1):
                if gone[i] < a[i] and lines[3 - s][i] == lines[0][i] and r[i] > gone[i]:
                    return Fault(f"(b) id {i}, which the {('file', 'Doc')[s - 1]} deleted and the other side left "
                                 f"untouched, in {who}", "count")
            return Fault(f"(a) id {i} {r[i]} times in {who}: the base {a[i]}, the file {b[i]}, the Doc {c[i]}",
                         "count")
        if fault := _id_order(v, ids[0], ids[1], ids[2], side):
            placed.append(Fault(f"(c) {who}: {fault}", "order", fault.names))
    return worst(*placed, cut_fault(got, base, mine, theirs) if conflicts else None)


def near_gap(fault: Fault | None, code: int, base: str, mine: str, theirs: str, ident) -> str | None:
    """The known gaps, by name (`NEAR_GAPS`), for a trial whose every fault (`fault.all`, of every oracle: the
    twelfth repair) is one, else None: read by each fault's class (`Fault.kind`) and the lines or ids it names, never
    its text. Each is a flaw of place alone, every line there once, since a fault of any other class, a count, is
    no gap. P4, an order of the result of an exit 0: one of the ids it names is a unit a side moved and edited on
    the way, a delete and an add of `_moves`' near lines (two moves that cross, one edited, among them); P5, an order
    of the result or a conflict's view: one of them is a unit a side moved, which the two sides' diffs read otherwise
    (`KnownGapNearMoves`); and a cut, the carry's (`OneCarry`) list the Doc joined written apart, an exit 0 whose
    list is loose as the carried text's is (`test_a_list_the_doc_joined_written_apart`). `ident` gives a line's
    ids."""
    if not fault:
        return None
    texts = [_ided(t, ident) for t in (base, mine, theirs)]
    ids = [[i for i, _ in t] for t in texts]

    def places(xs: list) -> dict:
        n = collections.Counter(xs)
        return {x: k for k, x in enumerate(xs) if n[x] == 1}
    pb = places(ids[0])

    def moved(i: str, s: int, edited: bool) -> bool:
        ps = places(ids[s])
        if i not in pb or i not in ps or edited and [x for j, x in texts[s] if j == i] == \
                [x for j, x in texts[0] if j == i]:
            return False
        return any((pb[i] < pb[j]) != (ps[i] < ps[j]) for j in ps if j in pb and j != i)

    def gap(f) -> str | None:
        kind = getattr(f, "kind", None)
        if kind == "cut" and not code:  # the carry's own writing (OneCarry)
            try:
                carried = md2gdoc.carry_checked(base, base, theirs)[0]
            except md2gdoc.Conflict:
                return None
            return NEAR_GAPS[2] if f.shape == sorted(_shapes(carried).get(f.line, ()), key=str) else None
        if kind != "order":
            return None
        named = [i for x in f.names for i in (ident(x) or [x]) if i in pb]
        if not code and any(moved(i, s, True) for i in named for s in (1, 2)):
            return NEAR_GAPS[0]
        return NEAR_GAPS[1] if any(moved(i, s, False) for i in named for s in (1, 2)) else None
    gaps = [gap(f) for f in getattr(fault, "all", [fault])]
    return gaps[0] if all(gaps) else None


IN_UNIT_WORDS = "alpha bravo charlie delta echo golf hotel india kilo lima mike oscar papa romeo sierra tango".split()


def in_unit_case(r: random.Random) -> tuple[str, str, str]:
    """The confirmation review's in-unit fuzz (the seventh repair's review, confirm-b2g's unitfuzz.py): one unit of
    three to six lines, a code block, a paragraph, a quote, a list item or a table, each line named L0, L1...; each
    side makes one or two edits of its lines: a line changed, deleted, added after one, two lines swapped, or (the
    ninth repair) a line moved, changed on the way or not; or, one case in seven, two lines whose moves cross, the
    file's down past the Doc's and the Doc's up past the file's, each changed half the time. A line's name is its
    id (`in_unit_id`), which no edit removes."""
    kind, n = r.choice(["code", "para", "quote", "item", "table"]), r.randint(3, 6)
    head, tail, pre = {"code": (["```"], ["```"], ""), "table": (["| H a | H b |", "| --- | --- |"], [], "| "),
                       "quote": ([], [], "> "), "item": ([], [], "  ")}.get(kind, ([], [], ""))

    def line(i: int) -> str:
        w = f"L{i} {r.choice(IN_UNIT_WORDS)}"
        return {"code": f"L{i} = {r.choice(IN_UNIT_WORDS)}", "quote": f"> {w}", "table": f"| {w} | c{i} |",
                "item": f"* {w}" if i == 0 else f"  {w}"}.get(kind, w)
    lines = [line(i) for i in range(n)]

    def changed(i: str, x: str, tag: str, e: int) -> str:
        return x.replace(i, f"{i}{tag}", 1) if kind != "table" else x.replace(" |", f" {tag}{e} |", 1)

    def crossed(tag: str, k: int, to: int) -> list[str]:
        out = [x for n, x in enumerate(lines) if n != k]
        x = changed(f"L{k}", lines[k], tag, 0) if r.random() < 0.5 else lines[k]
        out.insert(out.index(lines[to]) + (tag == "F"), x)
        return out

    def edit(tag: str) -> list[str]:
        out, fated = [(f"L{i}", x) for i, x in enumerate(lines)], set()
        for e in range(r.randint(1, 2)):
            op = r.choice(["chg", "chg", "del", "add", "swap", "mv", "mvchg"])
            free = [k for k, (i, _) in enumerate(out) if i.startswith("L") and i not in fated]
            if not free:
                break
            k = r.choice(free)
            i, x = out[k]
            if kind == "item" and k == 0 and op in ("del", "swap", "mv", "mvchg"):
                op = "chg"
            if op == "chg":
                out[k] = (i, changed(i, x, tag, e))
                fated.add(i)
            elif op in ("mv", "mvchg") and len(out) > 2:
                del out[k]
                to = r.choice([m for m in range(1 if kind == "item" else 0, len(out) + 1) if m != k])
                out.insert(to, (i, changed(i, x, tag, e) if op == "mvchg" else x))
                fated.add(i)
            elif op == "del":
                del out[k]
                fated.add(i)
            elif op == "add":
                new = f"A{tag}{e}"
                out.insert(k + 1, (new, {"code": f"{new} = added", "table": f"| {new} added | x |"}.get(
                    kind, pre + new + " added")))
            elif k + 1 < len(out) and out[k + 1][0].startswith("L") and out[k + 1][0] not in fated:
                out[k], out[k + 1] = out[k + 1], out[k]
                fated |= {i, out[k][0]}
        got = [x for _, x in out]
        if kind == "para":  # the paragraph's last line ends with a full stop
            got = [x.rstrip(".") for x in got]
            got[-1] += "."
        return got
    if kind == "para":
        lines = [x.rstrip(".") for x in lines]
        lines[-1] += "."

    def text(body: list[str]) -> str:
        if kind == "para":  # the paragraph's last line ends with a full stop
            body = [x.rstrip(".") for x in body]
            body[-1] += "."
        return "Top.\n\n" + "\n".join(head + body + tail) + "\n\nEnd.\n"
    if r.random() < 1 / 7:  # moves that cross (the ninth repair)
        i, j = sorted(r.sample(range(1 if kind == "item" else 0, n), 2))
        return text(lines), text(crossed("F", i, j)), text(crossed("D", j, i))
    return text(lines), text(edit("F")), text(edit("D"))


def in_unit_id(line: str) -> list[str]:
    """The id of a line of `in_unit_case`: its name, L0, L1..., or that of the line an edit added, AF0, AD1..."""
    return re.findall(r"\b(L\d|A[FD]\d)", line)[:1]


def in_unit_run(seed: int, n: int) -> tuple[collections.Counter, list]:
    """n trials of `in_unit_case`: the outcomes, the tenth repair's known gaps by name (`near_gap`), and each other
    fault of `merge_fault` and `id_fault`; counted too, the conflicts where `merge3` merges and its merge has no
    fault of `merge_fault` nor of `id_fault` (a false conflict, by every oracle: the tenth repair, item 6)."""
    r, counts, faults = random.Random(seed), collections.Counter(), []
    for k in range(n):
        base, mine, theirs = in_unit_case(r)
        if base in (mine, theirs):
            counts["a side unchanged"] += 1
        got = md2gdoc.merge_b(base, mine, theirs)
        fault = worst(merge_fault(base, mine, theirs), id_fault(*got, base, mine, theirs, in_unit_id))
        counts["exit 2" if got[1] else "exit 0"] += 1
        if got[1] and base not in (mine, theirs):
            m3 = md2gdoc.merge3(base, mine, theirs)
            if not m3[1]:
                counts["exit 2 where merge3 merged"] += 1
                with mock.patch.object(md2gdoc, "merge_b", lambda *x: m3):
                    counts["... and merge3's merge has no fault"] += merge_fault(base, mine, theirs) is None and \
                        id_fault(*m3, base, mine, theirs, in_unit_id) is None
        if gap := near_gap(fault, got[1], base, mine, theirs, in_unit_id):
            counts[gap] += 1
        elif fault:
            faults.append((k, fault, base, mine, theirs))
    return counts, faults


class InUnitFuzz(unittest.TestCase):
    """The third both-sides fuzz (the eighth repair): `in_unit_case`, edits of both sides inside one unit, through
    `merge_b`, held by `merge_fault`, I1 to I5, with no pairing of units, and `id_fault` by the lines' names (the
    ninth repair, which adds lines moved, edited or not, and moves that cross). Its first named fault, a line both sides
    moved alike kept twice where the file changed another line of the block, exit 0 (12 in the review's 9,000), is
    `EighthRepair`'s. Run as `python3 tests/test_release_b.py --in-unit SEED...`, 5,000 trials a seed."""

    N = 5000 if EVERYTHING else 2000
    # conflicts where merge3 merges: all, those where its merge holds by `merge_fault` and by `id_fault` (the tenth
    # repair, item 6: by `merge_fault` alone they were (721, 457) and (295, 193) after the ninth repair, whose moves
    # with an edit made conflicts by rule; the tenth reads a move edited on the way as a delete and an add, P1)
    # The twelfth repair: (373, 14) and (145, 6) before, its conflicts of a near move against a delete (P1) and of
    # a stretch read two ways (`_changes`) where merge3's merge has a fault
    FALSE = (393, 14) if EVERYTHING else (152, 6)
    # the known gaps by name (`near_gap`, `KnownGapNearMoves`); P1, 17 and 38 before the twelfth repair, a conflict
    GAPS = {NEAR_GAPS[0]: 126}
    GAPS_ALL = {NEAR_GAPS[0]: 286}

    def test_the_fuzz(self):
        counts, faults = in_unit_run(66, self.N)
        self.assertEqual(faults[:3], [])
        self.assertEqual((counts["exit 2 where merge3 merged"], counts["... and merge3's merge has no fault"]),
                         self.FALSE)
        self.assertEqual({k: counts[k] for k in NEAR_GAPS if counts[k]}, self.GAPS_ALL if EVERYTHING else self.GAPS)


# ---- The breaker's generator (the ninth repair's review, break-b2h's fz.py), taken in: units of every kind but
# HTML, front matter one time in ten, each content line named n1, n2... (its id), and one to three edits a side drawn
# from a line changed, deleted, added, duplicated, moved anywhere (into a unit of another kind too), two lines
# swapped, a blank line taken out or put in (units joined or split), a unit added, deleted, put first or last

BREAKER_WORDS = IN_UNIT_WORDS
BREAKER_ID = re.compile(r"\b([nFD]\d+[a-z]?)\b")


def _breaker_units(r: random.Random, n: int, ctr: list) -> list:
    us = []

    def nid() -> str:
        ctr[0] += 1
        return f"n{ctr[0]}"
    if r.random() < 0.1:
        us.append(["---", "title: x", "---"])
    for _ in range(n):
        k, m = r.choice(["para", "para", "item", "code", "table", "quote", "head", "olist"]), r.randint(1, 4)
        if k == "para":
            us.append([f"{nid()} {r.choice(BREAKER_WORDS)}" for _ in range(m)])
        elif k == "item":
            us.append([f"* {nid()} {r.choice(BREAKER_WORDS)}" for _ in range(m)])
        elif k == "olist":
            us.append([f"{i + 1}. {nid()} {r.choice(BREAKER_WORDS)}" for i in range(m)])
        elif k == "code":
            us.append(["```"] + [f"{nid()} = {r.choice(BREAKER_WORDS)}" for _ in range(m)] + ["```"])
        elif k == "table":
            us.append(["| H a | H b |", "| --- | --- |"] +
                      [f"| {nid()} | {r.choice(BREAKER_WORDS)} |" for _ in range(m)])
        elif k == "quote":
            us.append([f"> {nid()} {r.choice(BREAKER_WORDS)}" for _ in range(m)])
        else:
            us.append([f"## {nid()} {r.choice(BREAKER_WORDS)}"])
    return us


def breaker_id(line: str) -> list[str]:
    return BREAKER_ID.findall(line)[:1]


def _breaker_edit(r: random.Random, us: list, tag: str, ctr: list) -> list:
    us = [list(u) for u in us]

    def content() -> list:
        return [(i, j) for i, u in enumerate(us) for j, x in enumerate(u) if breaker_id(x)]
    for e in range(r.randint(1, 3)):
        op = r.choice(["chg", "chg", "del", "add", "move", "swap", "dup", "blank", "addunit", "delunit", "start",
                       "end"])
        cp = content()
        if not cp:
            op = "addunit"
        if op in ("chg", "del", "add", "move", "swap", "dup"):
            i, j = r.choice(cp)
            x = us[i][j]
            if op == "chg":
                us[i][j] = x + f" {tag}{e}"
            elif op == "del":
                del us[i][j]
                if not any(breaker_id(y) for y in us[i]):
                    del us[i]
            elif op == "add":
                ctr[0] += 1
                us[i].insert(j + 1, re.sub(r"[nFD]\d+[a-z]?", f"{tag}{ctr[0]}", x, count=1))
            elif op == "dup":
                i2, j2 = r.choice(cp)
                us[i2].insert(j2 + 1, x)
            elif op == "swap":
                if j + 1 < len(us[i]) and breaker_id(us[i][j + 1]):
                    us[i][j], us[i][j + 1] = us[i][j + 1], us[i][j]
            else:
                del us[i][j]
                if not any(breaker_id(y) for y in us[i]):
                    del us[i]
                cp2 = content()
                if cp2:
                    i2, j2 = r.choice(cp2)
                    us[i2].insert(j2 + r.randint(0, 1), x)
                else:
                    us.append([x])
        elif op == "blank":
            if len(us) > 1 and r.random() < .5:
                i = r.randrange(len(us) - 1)
                us[i:i + 2] = [us[i] + us[i + 1]]
            elif us:
                i = r.randrange(len(us))
                if len(us[i]) > 1:
                    cut = r.randrange(1, len(us[i]))
                    us[i:i + 1] = [us[i][:cut], us[i][cut:]]
        elif op in ("addunit", "start", "end"):
            ctr[0] += 1
            new = r.choice([[f"{tag}{ctr[0]} added para"], [f"* {tag}{ctr[0]} added item"],
                            ["```", f"{tag}{ctr[0]} = 1", "```"], [f"## {tag}{ctr[0]} head"]])
            at = 0 if op == "start" else len(us) if op == "end" else r.randint(0, len(us))
            if op == "start" and us and us[0][0] == "---":
                at = 1
            us.insert(at, new)
        elif op == "delunit" and us:
            del us[r.randrange(len(us))]
    return us


def breaker_run(seed: int, n: int) -> tuple[collections.Counter, list]:
    """n trials of the breaker's generator through `merge_b`, held by `merge_fault` and `id_fault`: the outcomes,
    and each fault."""
    r, counts, faults = random.Random(seed), collections.Counter(), []

    def text(us: list, end: str) -> str:
        return "\n\n".join("\n".join(u) for u in us) + end
    for k in range(n):
        ctr = [0]
        us = _breaker_units(r, r.choice([0, 1, 1, 2, 3, 4, 6]), ctr)
        end = r.choice(["\n", "\n", ""])
        base = text(us, end) if us else ""
        mine, theirs = text(_breaker_edit(r, us, "F", ctr), end), text(_breaker_edit(r, us, "D", ctr), end)
        if base == mine == theirs:
            continue
        try:
            fault = merge_fault(base, mine, theirs)
            got = md2gdoc.merge_b(base, mine, theirs)
        except md2gdoc.Unmarkable:
            counts["unmarkable"] += 1
            continue
        except Exception as e:  # noqa: BLE001 - counted, never hidden
            faults.append((k, f"{type(e).__name__}: {e}", base, mine, theirs))
            continue
        counts["exit 2" if got[1] else "exit 0"] += 1
        fault = worst(fault, id_fault(*got, base, mine, theirs, breaker_id))  # every oracle (the twelfth repair)
        if gap := near_gap(fault, got[1], base, mine, theirs, breaker_id):
            counts[gap] += 1
        elif fault:
            faults.append((k, fault, base, mine, theirs))
    return counts, faults


class BreakerFuzz(unittest.TestCase):
    """The fourth both-sides fuzz (the ninth repair): the breaker's generator (`breaker_run`), which adds what the
    other three lack, several edits a side, a line duplicated or moved into a unit of another kind, units joined or
    split, front matter, through `merge_b`, held by `merge_fault` and `id_fault`. Seed 66 holds no fault. Other seeds
    find a few, each where a line the side duplicated, or a near-equal line, reads by its text as another line
    edited in place, so a move is not seen (the ninth repair's hand-back lists them). Run as
    `python3 tests/test_release_b.py --breaker SEED...`, 5,000 trials a seed."""

    N = 5000 if EVERYTHING else 2000
    GAPS: dict = {}  # the known gaps by name (`near_gap`, `KnownGapNearMoves`); P1's one, a conflict now
    GAPS_ALL = {NEAR_GAPS[0]: 1, NEAR_GAPS[1]: 1}

    def test_the_fuzz(self):
        counts, faults = breaker_run(66, self.N)
        self.assertEqual(faults[:3], [])
        self.assertGreater(counts["exit 2"], self.N // 10)
        self.assertEqual({k: counts[k] for k in NEAR_GAPS if counts[k]}, self.GAPS_ALL if EVERYTHING else self.GAPS)


class EighthRepair(_Folder):
    """PT-066 step 3, release B part 2a, the eighth repair: the review's named faults, each through `merge_b`, held
    by `merge_fault`, and through `sync`."""

    def sync(self, base: str, mine: str, doc: str) -> tuple[int, str, str]:
        self.put(mine, state_b(base, base))
        drive = ExportDrive(doc)
        code, _, err = self.sync_written(drive)
        got = self.md.read_text(encoding="utf-8")
        if code == 0:
            self.again_quiet(drive)
        return code, got, err

    def test_a_line_both_moved_alike_is_once(self):
        """Fault a: the file changes x and moves z above y, the Doc moves z alike: exit 0 with z twice, pushed to
        the Doc. The file's diff reads its z as put in with the change of x: it is that change and the Doc's own."""
        base = "Top.\n\n```\nx = 1\ny = 2\nz = 3\n```\n\nEnd.\n"
        mine, doc = base.replace("x = 1\ny = 2\nz = 3", "x = 11\nz = 3\ny = 2"), base.replace("y = 2\nz = 3",
                                                                                             "z = 3\ny = 2")
        self.assertIsNone(merge_fault(base, mine, doc))
        self.assertEqual(self.sync(base, mine, doc)[:2], (0, mine))

    def test_near_equal_paragraphs_take_no_side_twice(self):
        """Fault b: near-equal paragraphs (the review's seed 23): the file changes t001 and t003, the Doc deletes
        t002 and changes t003 and t004; the file's side taken gave t003 twice. Each side taken is its text with the
        other's changes that touch none of its own (I2)."""
        base = "t001 words here.\n\nt002 words here.\n\nt003 words here.\n\nt004 words here.\n\n## t005 head\n\n" \
            "## t006 head\n"
        mine = base.replace("t001", "t001 f1x").replace("t003", "t003 f2x")
        doc = base.replace("t002 words here.\n\n", "").replace("t003", "t003 d1x").replace("t004", "t004 d3x")
        self.assertIsNone(merge_fault(base, mine, doc))
        code, got, _ = self.sync(base, mine, doc)
        # the twelfth repair: the Doc's delete of t002 and change of t003 read two ways, which the file's change
        # of t003 touches, is one change of the Doc's, t004 too, so each side kept is that side's own text
        self.assertEqual((code, answered(got, 1), answered(got, 2)), (md2gdoc.EXIT_CONFLICT, mine, doc))

    def test_a_line_that_reads_as_a_marker_is_refused(self):
        """Fault c, I5's rule: a conflict whose markers would not read back as written, a side's own line read as a
        marker line (a Doc paragraph `>>>>>>> hand-edited`, a Doc code block of conflict markers), is refused, exit
        2, the file and the Doc as they were; a text of such lines with no conflict merges as before."""
        o, t = md2gdoc.OURS, md2gdoc.THEIRS
        base = "Top para.\n\nMiddle para.\n\nEnd para.\n"
        code = f"```\n<<<<<<< {o}\nx\n=======\ny\n>>>>>>> {t}\n```\n"
        mine = base.replace("Middle", "MiddleF")
        for doc in (base.replace("Middle para.", f"MiddleD para.\n\n>>>>>>> {t}"),
                    base.replace("Middle para.", "MiddleD para.").replace("End para.\n", "End para.\n\n" + code),
                    base.replace("Middle para.", "MiddleD para.\n=======")):
            with self.subTest(doc=doc):
                self.assertIsNone(merge_fault(base, mine, doc))
                self.assertRaises(md2gdoc.Unmarkable, md2gdoc.merge_b, base, mine, doc)
                if "\n=======\n" in doc:  # a setext heading of the Doc's: its carry stops, `_conflict_b` refuses
                    continue
                got = self.sync(base, mine, doc)
                self.assertEqual(got[:2], (md2gdoc.EXIT_CONFLICT, mine))
                self.assertIn("cannot be marked", got[2])
        doc = base.replace("End para.\n", "End para.\n\n" + code)
        self.assertEqual(self.sync(base, base.replace("Top", "TopF"), doc)[:2], (0, doc.replace("Top", "TopF")))

    def test_a_stop_side_that_reads_as_a_marker_is_refused(self):
        """I5 for the carry's own block (`_badly_marked` in `_conflict_b`): a marked text whose Doc side holds a
        `=======` line of its own would split its block twice; refused, nothing written."""
        o, t = md2gdoc.OURS, md2gdoc.THEIRS
        self.assertIsNone(md2gdoc._badly_marked(f"a\n<<<<<<< {o}\nb\n=======\nc\n>>>>>>> {t}: why\nd"))
        for bad in (f"<<<<<<< {o}\nb\n=======\n=======\n>>>>>>> {t}", f"<<<<<<< {o}\nb\n>>>>>>> {t}",
                    f"<<<<<<< {o}\n<<<<<<< {o}\n=======\n>>>>>>> {t}", f">>>>>>> {t}", f"<<<<<<< {o}\nb"):
            self.assertIsNotNone(md2gdoc._badly_marked(bad), bad)

    def test_changes_apart_inside_one_unit_merge(self):
        """Item d: changes of both sides that touch no line of the other's inside one unit merge, as `merge3`
        merges them: a line deleted at the unit's end and lines changed above it; a line put in where the other
        moved its neighbour; and two items deleted side by side, one by each, stay a conflict, as with `merge3`."""
        for base, mine, doc in (
                ("Top.\n\n* L0 golf\n  L1 kilo\n  L2 alpha\n  L3 romeo\n\nEnd.\n",
                 "Top.\n\n* L0 golf\n  L1 kilo\n  L2 alpha\n\nEnd.\n",
                 "Top.\n\n* L0D golf\n  L1D kilo\n  L2 alpha\n  L3 romeo\n\nEnd.\n"),
                ("Top.\n\n> L0 hotel\n> L1 kilo\n> L2 charlie\n\nEnd.\n",
                 "Top.\n\n> L0F hotel\n> L1 kilo\n> L2 charlie\n\nEnd.\n",
                 "Top.\n\n> L0 hotel\n> L2 charlie\n> L1 kilo\n\nEnd.\n")):
            with self.subTest(doc=doc):
                self.assertIsNone(merge_fault(base, mine, doc))
                self.assertEqual(md2gdoc.merge_b(base, mine, doc), md2gdoc.merge3(base, mine, doc))
        base = "Top.\n\n* a one\n* b two\n\nEnd.\n"
        self.assertEqual(md2gdoc._both_added(["P.", ""], ["3. F item", ""], ["5. D item", ""], ["Q.", ""], None),
                         ([f"<<<<<<< {md2gdoc.OURS}", "3. F item", "", "=======", "5. D item", "",
                           f">>>>>>> {md2gdoc.THEIRS}"], 1))  # two numbered lists at one place: no order keeps both
        got = md2gdoc.merge_b(base, base.replace("* a one\n", ""), base.replace("* b two\n", ""))
        self.assertEqual((got[1], merge_fault(base, base.replace("* a one\n", ""), base.replace("* b two\n", ""))),
                         (1, None))

    def test_a_move_half_in_a_conflict_is_whole_in_one(self):
        """The both-sides fuzz's seed 11, trial 3703: the Doc moves Near31 up, where its put-in joins the file's
        list and is a conflict; its delete, apart, was made in the file's view, which then held Near31 nowhere.
        A move's other half is a conflict too (`_halved`): each side taken holds the line once."""
        near = "the paragraph has many words in it."
        base = (f"Alpha first para.\n\n* Item0 alpha one\n* Item0 beta one\n\nWords1 beta para.\n\n* Item2 alpha one\n"
                f"* Item2 beta one\n\nNear30 {near}\n\nNear31 {near}\n\nOmega last para.\n")
        mine = base.replace("\n\nWords1 beta para.\n", "")
        doc = base.replace(f"\nNear31 {near}\n", "").replace("para.\n\n* Item2", f"para.\n\nNear31 {near}\n\n* Item2")
        got = md2gdoc.merge_b(base, mine, doc)
        self.assertEqual((got[1], merge_fault(base, mine, doc)), (2, None))
        self.assertEqual((answered(got[0], 1), answered(got[0], 2)), (mine, doc))

    def test_what_the_merge_no_longer_asks_is_held_directly(self):
        """The review's plants that survive the rebuilt merge, each held where it still bears: `_in_order`, which only
        `_white_lost` asks now, moves a near pair to the unit nearer still (plant p3) and pairs the last two units
        left that share a line (p5, i1); `_both_added` puts the Doc's item first where only that order keeps both
        (b1), which the merge reaches only where both put lines in at one base place."""
        p = "the {} paragraph has many {} in it."
        base = "".join(f"P{k} {p.format(w, 'words')}\n\n" for k, w in
                       enumerate(("first", "second", "third", "fourth"), 1)).removesuffix("\n")
        mine = f"P1 {p.format('first', 'words')}\n\nP3 {p.format('third', 'CHANGED')}\n"
        self.assertEqual(md2gdoc._in_order(md2gdoc.units(mine)[0], md2gdoc.units(base)[0]), {0: 0, 2: 1})
        base = "Q0 eta **bold0** end.\n\n```\nCode1 = 2\nx1 eta\n```\n"
        mine = base.replace("= 2", "= Gx722") + "\nFx720 new para.\n"
        self.assertEqual(md2gdoc._in_order(md2gdoc.units(mine)[0], md2gdoc.units(base)[0]), {0: 0, 1: 1})
        self.assertEqual(md2gdoc._both_added(["1. O00 eta"], ["", "> F quote"], ["2. D item"], ["", "## H1 z", ""],
                                             None), (["2. D item", "", "> F quote"], 0))

    def test_moves_that_cross_are_one_conflict(self):
        """The KNOWN GAP the both-sides fuzz pinned, crossing moves (its case 249: the file moves Near00 below
        Words2, the Doc Words2 above Near00), exit 0 with one move's place lost: one conflict now (`_crossed`)."""
        base = "A.\n\nNear00 x.\n\nNear01 x.\n\nWords2 y.\n\nOmega.\n"
        mine = "A.\n\nNear01 x.\n\nWords2 y.\n\nNear00 x.\n\nOmega.\n"
        doc = "A.\n\nWords2 y.\n\nNear00 x.\n\nNear01 x.\n\nOmega.\n"
        got = md2gdoc.merge_b(base, mine, doc)
        self.assertEqual((got[1], merge_fault(base, mine, doc)), (1, None))
        self.assertEqual((answered(got[0], 1), answered(got[0], 2)), (mine, doc))


# The mixed fuzz's moves across a stop (the ninth repair): seed 47, trial 421, the file moves a code block up
# out of a stretch the carry stops, which the Doc's side kept held before the table the Doc moved up (`_moved_out`);
# seed 23, trial 3080, the file moves a quote down past a table the Doc broke, which the Doc's side kept lost
# (`_with_some`, a move one option)
MIXED_421 = (
    "## H0 theta theta beta\n\n## H1 eta eps\n\n1. O20 delta gamma\n2. O21 zeta zeta alpha zeta\n\n"
    "| a | b |\n| :---- | :---- |\n| T30 alpha | c0 |\n\n```\nCode4 = 3\nx4 delta\n```\n\n| a | b |\n"
    "| :---- | :---- |\n| T50 eps | c0 |\n\n* L60 delta eps\n* L61 gamma zeta delta beta\n",
    "## H0 theta theta beta\n\n## H1 eta eps\n\n```\nCode4 = 3\nx4 delta\n```\n\n1. O20 Gx948 gamma\n"
    "2. O21 zeta zeta alpha zeta\n\n| a | b |\n| :---- | :---- |\n| T30 alpha | c0 |\n\n| a | b |\n"
    "| :---- | :---- |\n| T50 eps | c0 |\n\n* L60 delta eps\n* L61 gamma zeta delta beta\n",
    "## H0 theta theta beta\n\n## H1 eta eps\n\n1. O20 delta gamma\n2. O21 zeta zeta alpha zeta\n\n"
    "| a | b |\n| :---- | :---- |\n| T50 eps | c0 |\n\n| a | b |\n| :---- | :---- |\n"
    "| T30 alpha | c0 |\n\n```\nCode4 = 3\nx4 delta\n```\n\n* L60 delta eps\n"
    "* L61 gamma zeta delta beta\n",
)
MIXED_3080 = (
    "> Z0 alpha delta eta\n\n1. O10 theta beta alpha\n2. O11 alpha beta theta\n3. O12 zeta zeta eps\n"
    "\n> Z2 alpha beta zeta beta\n\n| a | b |\n| :---- | :---- |\n| T30 gamma | c0 |\n\n"
    "N4 the paragraph has many words in it.\n\n* L50 gamma eta delta zeta\n",
    "> Z0 alpha delta eta\n\n1. O10 theta beta alpha\n2. O11 alpha beta theta\n3. O12 zeta zeta eps\n"
    "\n| a | b |\n| :---- | :---- |\n| T30 Fx880 | c0 |\n\n> Z2 alpha beta zeta beta\n\n"
    "N4 the paragraph has many words in it.\n\n* L50 gamma eta delta zeta\n",
    "> Z0 alpha delta eta\n\n1. O10 theta beta alpha\n2. O11 alpha beta theta\n3. O12 zeta zeta eps\n"
    "\n> Z2 alpha beta zeta beta\n\n| a | b |\n| :---- Dx571 :---- |\n| T30 gamma | c0 |\n\n"
    "N4 the paragraph has many words in it.\n\n* L50 gamma eta delta zeta\n",
)


class NinthRepair(_Folder):
    """PT-066 step 3, release B part 2a, the ninth repair: a move with an edit is a move (`_moves`, `_near`), which
    since the tenth repair only widens a conflict there already (its item 1b, crossing moves one edited, is
    `KnownGapNearMoves`'s); a move out of a stopped stretch (`_moved_out`, and `_with_some` reads a move as one
    option); the older step's guard of `_steps_b` (`_taken_back`) and a stop's Doc side as the Doc holds it
    (`_tightened`); a refusal that names no made-up line; the count check of `_wrong_units`. Each through
    `merge_b` or `sync`, held by `merge_fault` and `id_fault`."""

    answer = Answers.answer

    def synced_once(self, base: str, mine: str, doc: str) -> tuple[int, str]:
        self.put(mine, state_b(base, base))
        code, _, err = self.sync_written(ExportDrive(doc))
        return code, self.md.read_text(encoding="utf-8")

    def test_a_move_with_an_edit_is_one_move(self):
        """Item 1a: the file moves "two" last and edits it, the Doc edits it in place: exit 2, and the Doc's side
        taken whole held "two" twice, which the next sync pushed. Now both places are in the conflict, each side
        taken whole holds it once; the same for a paragraph."""
        def ident(line: str) -> list[str]:
            return re.findall(r"\b(Intro|One|Two|Three|End|one|two|three)\b", line)[:1]
        for base, mine, doc in (
                ("Intro.\n\n* one item\n* two item\n* three item\n\nEnd.\n",
                 "Intro.\n\n* one item\n* three item\n* two item, file edit\n\nEnd.\n",
                 "Intro.\n\n* one item\n* two item, doc edit\n* three item\n\nEnd.\n"),
                ("Intro para.\n\nOne para here.\n\nTwo para here.\n\nThree para here.\n\nEnd.\n",
                 "Intro para.\n\nOne para here.\n\nThree para here.\n\nTwo para here, file edit.\n\nEnd.\n",
                 "Intro para.\n\nOne para here.\n\nTwo para here, doc edit.\n\nThree para here.\n\nEnd.\n")):
            with self.subTest(base=base):
                got = md2gdoc.merge_b(base, mine, doc)
                self.assertEqual((got[1] > 0, merge_fault(base, mine, doc), id_fault(*got, base, mine, doc, ident)),
                                 (True, None, None))
                code, marked = self.synced_once(base, mine, doc)
                self.assertEqual((code, _lines(answered(marked, 1)), _lines(answered(marked, 2))),
                                 (md2gdoc.EXIT_CONFLICT, _lines(mine), _lines(doc)))  # blank lines: `ConflictLayout`
                self.answer("doc")
                drive = ExportDrive(doc)
                self.assertEqual(self.run_cmd(drive, "sync")[0], 0)
                self.assertEqual(drive.text, doc, "the Doc as it was: nothing pushed twice")

    def test_the_measure_of_near(self):
        """`_near`: `NEAR_LINE` of `difflib`'s ratio, as `_hunks` reads a line changed in place, and a word of two
        characters or more shared, so lines alike by their markup and numbers alone are not one."""
        for x, y, near in (("* two item", "* two item, file edit", True), ("Near00 x.", "Near00 x edited.", True),
                           ("* Buy mlik", "* Buy milk", True), ("| L0 delta | c0 |", "| L1 romeo | c1 |", False),
                           ("> L0 lima", "> L3 alpha", False), ("* two item", "* nine things here now", False)):
            with self.subTest(x=x, y=y):
                self.assertEqual(md2gdoc._near(x, y), near)

    def test_a_move_out_of_a_stopped_stretch(self):
        """The ninth repair's fuzz (mixed, seed 66, trial 817): the file moves a table to the end and edits a row,
        the Doc breaks the table's delimiter row, a stop; the merge with the stretch left as the base made the
        file's move apart from the stop's block, and the Doc's side kept held the table twice: `_sides_kept` counted
        the move's two changes as two options, one made and one not. A move is one option of `_with_some` now, and
        `_moved_out` finds the move across the stop's stretch first: one conflict, the file against the Doc's side."""
        t = "| a | b |\n| :---- | :---- |\n"
        base = t + "| T00 gamma | c0 |\n| T01 beta | c1 |\n\nN1 the paragraph has words.\n\n1. O20 eps gamma\n\n" \
            "```\nCode5 = 2\n```\n"
        mine = "N1 the paragraph has words.\n\n1. O20 eps gamma\n\n```\nCode5 = 2\n```\n\n" + t + \
            "| T00 Fx324 | c0 |\n| T01 beta | c1 |\n"
        doc = base.replace("| :---- | :---- |", "| :---- Dx540 :---- |")
        code, marked = self.synced_once(base, mine, doc)
        self.assertEqual((code, answered(marked, 1)), (md2gdoc.EXIT_CONFLICT, mine))
        self.assertEqual(answered(marked, 2).count("T00"), 1)
        self.assertIsNone(id_fault(marked, code, base, mine, doc, mixed_id))
        for base, mine, doc in (MIXED_421, MIXED_3080):  # the fuzz's two other moves across a stop
            code, marked = self.synced_once(base, mine, doc)
            self.assertEqual((code, answered(marked, 1), id_fault(marked, code, base, mine, doc, mixed_id)),
                             (md2gdoc.EXIT_CONFLICT, mine, None))

    def test_the_older_step_s_guard(self):
        """Item 3: `_steps_b`'s guard of an older step (`_taken_back`) is reached: the Doc changes C, which merges;
        then both change C, a conflict the file answers with its side; the file is then written back as it was:
        the older step must not put back the Doc's first C, which neither side holds now. With the guard a pass-
        through the file sends `C three D1.`."""
        base, mine = "A one.\n\nB two.\n\nC three.\n", "A one F.\n\nB two.\n\nC three.\n"
        self.put(mine, state_b(base, base))
        drive = ExportDrive("A one D.\n\nB two.\n\nC three D1.\n")
        codes = [self.run_cmd(drive, "sync")[0]]
        self.answer("file")
        self.md.write_text(self.md.read_text(encoding="utf-8").replace("C three D1.", "C three F2."), encoding="utf-8")
        drive.text = "A one E.\n\nB two.\n\nC three D2.\n"
        codes.append(self.run_cmd(drive, "sync")[0])
        self.answer("file")
        self.md.write_text(mine, encoding="utf-8")
        drive.text = "A one E.\n\nB two D3.\n\nC three D2.\n"
        codes.append(self.run_cmd(drive, "sync")[0])
        self.assertEqual((codes, self.md.read_text(encoding="utf-8")),
                         ([2, 2, 0], "A one F.\n\nB two D3.\n\nC three.\n"))

    def test_the_breaker_s_four_conflicts(self):
        """Item 3, the breaker's input (exits 2, 2, 2, 2): the file's side of the last conflict lost a line (the old
        guard's diff read `- a b` changed as deleted and `- b c` as two lines), and the Doc's side gained a blank
        line between two items (the carry writes a stopped stretch's units apart: `_tightened`)."""
        base, mine = "- c d\n- a b\n- b a\n- b c\n", "- c d F1\n- a b\n- b a\n- b c\n"
        self.put(mine, state_b(base, base))
        drive = ExportDrive("- c d D\n- b a\n- b a\n- b c D1b\n")
        codes = [self.run_cmd(drive, "sync")[0]]
        for doc in ("- c d E\n- b c D1b\n- b a\n- b c D1b\n", "- c d G\n- b c D1b\n- b a D1\n- b c D1b\n"):
            self.answer("file")
            drive.text = doc
            codes.append(self.run_cmd(drive, "sync")[0])
            self.assertNotIn("- c d E\n\n", self.md.read_text(encoding="utf-8"))
        self.md.write_text(mine, encoding="utf-8")
        drive.text = "- c d H\n- b c D1b\n- b a D1\n- b c D1b D2\n"
        codes.append(self.run_cmd(drive, "sync")[0])
        got = self.md.read_text(encoding="utf-8")
        self.assertEqual((codes, got), ([2, 2, 2, 2], f"<<<<<<< {md2gdoc.OURS}\n- c d F1\n=======\n- c d H\n"
                                                      f">>>>>>> {md2gdoc.THEIRS}\n- b a\n- b a D1\n- b c D1b D2\n"))
        self.assertEqual(md2gdoc._taken_back("x\n- a b\n- b a\n- b c", "x\n- b a\n- b a\n- b c D1b", {"- b a"}),
                         "x\n- a b\n- b a\n- b c D1b")

    def test_a_refusal_names_no_made_up_line(self):
        """Item 4: where no side holds a line that reads as a marker, the I5 refusal names none (it named
        `<<<<<<< api-edited`, a line of neither text)."""
        base = "Top para.\n\nMiddle para.\n\nEnd para.\n"
        self.put(base.replace("Middle", "MiddleF"), state_b(base, base))
        with mock.patch.object(md2gdoc, "merge_b", side_effect=md2gdoc.Unmarkable(None)):
            code, _, err = self.run_cmd(ExportDrive(base.replace("Middle", "MiddleD")), "sync")
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT)
        self.assertIn("cannot be marked", err)
        self.assertNotIn("the line", err)
        self.assertNotIn("<<<<<<<", err.split("cannot be marked")[1])

    def test_a_line_more_often_than_either_side_holds_it(self):
        """Item 4, the plant `_wrong_units` count +1: both sides move L2 above L1, each putting a line of its own in
        beside it; read as two moves to one place the view held L2 twice, which the count check makes a conflict."""
        base = "Top.\n\n* L0 india\n  L1 lima\n  L2 charlie\n\nEnd.\n"
        mine = "Top.\n\n* L0 india\n  AF1 added\n  L2 charlie\n  L1 lima\n\nEnd.\n"
        doc = "Top.\n\n* L0 india\n  L2 charlie\n  AD0 added\n  L1 lima\n\nEnd.\n"
        got = md2gdoc.merge_b(base, mine, doc)
        self.assertEqual(got, (f"Top.\n\n<<<<<<< {md2gdoc.OURS}\n* L0 india\n  AF1 added\n  L2 charlie\n  L1 lima\n"
                               f"=======\n* L0 india\n  L2 charlie\n  AD0 added\n  L1 lima\n>>>>>>> {md2gdoc.THEIRS}"
                               f"\n\nEnd.\n", 1))
        self.assertEqual((merge_fault(base, mine, doc), id_fault(*got, base, mine, doc, in_unit_id)), (None, None))


# ---- The tenth repair (PT-066 step 3, release B part 2a): nearness never makes a conflict (P1), only widens one
# there already (P2); a cross is two lines the base and both sides hold as they are, whose order both sides change
# (P3); a merge whose only flaw is the place of a unit moved and edited is a known gap (P4, `KnownGapNearMoves`)

TODO_NAMES = "Anna Ben Cara Dan Eve Finn Gus Hana Ivo Jill Kai Lena Max Nora Otto Pia".split()
TODO_DO, TODO_ON = ("Call", "Email", "Pay", "Ask"), ("about the invoice", "about the contract", "for the signed form",
                                                     "re the March report")
TODO_NEST = ["- [ ] Call Anna about the invoice", "- [ ] Email Ben about the contract",
             "- [ ] Pay Cara for the signed form", "- [ ] Ask Dan re the March report",
             "- [ ] Remind Eve about the invoice", "- [ ] Call Finn about the contract",
             "- [ ] Email Gus for the signed form", "- [ ] Pay Hana re the March report"]


def todo_case(r: random.Random) -> tuple[str, str, str, list]:
    """A to-do list of ten alike lines, some ticked, and one or two edits a side, at least two lines apart from the
    other side's in the base: a line ticked or unticked, deleted, a line like it added after it, or ticked off
    (deleted) and a line like it added further down. The base, the file, the Doc, and what the merge must hold:
    ("in", line) or ("out", line)."""
    names = r.sample(TODO_NAMES, 14)
    base = [f"- [{'x' if r.random() < 0.3 else ' '}] {r.choice(TODO_DO)} {n} {r.choice(TODO_ON)}" for n in names[:10]]
    spare, taken, sides, wants = names[10:], set(), [], []
    for _ in range(2):
        lines, want = list(base), []
        for _ in range(r.randint(1, 2)):
            free = [k for k in range(len(base)) if all(abs(k - t) >= 2 for t in taken)]
            if not free:
                break
            k = r.choice(free)
            taken.add(k)
            x, op = base[k], r.choice(("tick", "delete", "add", "deladd"))
            at = lines.index(x)
            if op == "tick":
                lines[at] = x.replace("[ ]", "[x]") if "[ ]" in x else x.replace("[x]", "[ ]")
                want += [("in", lines[at]), ("out", x)]
            elif op == "delete":
                del lines[at]
                want.append(("out", x))
            else:
                y = x.replace(x.split()[3], spare.pop(), 1)
                to = [j for j in range(len(base)) if all(abs(j - t) >= 2 for t in taken)]
                if op == "add" or not to:
                    lines.insert(at + 1, y)
                else:  # ticked off, and a line like it added further down
                    del lines[at]
                    j = r.choice(to)
                    taken.add(j)
                    lines.insert(lines.index(base[j]) + 1, y)
                    want.append(("out", x))
                want.append(("in", y))
        sides.append(lines)
        wants += want

    def text(lines: list) -> str:
        return "Todo:\n\n" + "\n".join(lines) + "\n"
    return text(base), text(sides[0]), text(sides[1]), wants


class TenthRepair(_Folder):
    """PT-066 step 3, release B part 2a, the tenth repair: the tool's main use, a to-do list both sides tick, delete
    and add alike lines in, merges; a conflict's file side kept holds the file's units whole (`_apart`,
    `_units_whole`); `_tightened` by place; the two
    plants that survived, each with an input; and the Doc's code block both sides' added code blocks merged."""

    answer = Answers.answer

    def synced_once(self, base: str, mine: str, doc: str) -> tuple[int, str]:
        self.put(mine, state_b(base, base))
        code, _, err = self.sync_written(ExportDrive(doc))
        return code, self.md.read_text(encoding="utf-8")

    def test_a_to_do_list_ticked_off_on_both_sides(self):
        """Item 1, the review's nest.py: the file ticks off (deletes) "Email Ben" and adds "Email Bea" lower down,
        the Doc ticks off "Ask Dan" and adds "Ask Dora" after Eve; the ninth repair read each as a move and made
        one conflict of the list. A delete and an add of a line like it are a delete and an add: exit 0, as `merge3`
        merges it, and through `sync`."""
        f, d = list(TODO_NEST), list(TODO_NEST)
        del f[1]
        f.insert(6, "- [ ] Email Bea about the contract")
        del d[3]
        d.insert(4, "- [ ] Ask Dora re the March report")
        base, mine, doc = ("Todo:\n\n" + "\n".join(x) + "\n" for x in (TODO_NEST, f, d))
        got = md2gdoc.merge_b(base, mine, doc)
        self.assertEqual((got, merge_fault(base, mine, doc)), (md2gdoc.merge3(base, mine, doc), None))
        self.assertEqual(got[1], 0)
        self.assertEqual(self.synced_once(base, mine, doc), (0, got[0]))

    def test_a_to_do_list_fuzz(self):
        """Item 1: a to-do list both sides change at different places (`todo_case`), lines ticked, unticked,
        deleted, added alike, or ticked off and added alike further down: always exit 0, each side's change in the
        merge, which is `merge3`'s (the ninth repair made 166 of 3,000 a conflict)."""
        r = random.Random(66)
        for n in range(3000 if EVERYTHING else 600):
            base, mine, doc, want = todo_case(r)
            got, code = md2gdoc.merge_b(base, mine, doc)
            lines = got.split("\n")
            with self.subTest(n=n):
                self.assertEqual((code, [w for w in want if (w[1] in lines) != (w[0] == "in")]), (0, []))
                self.assertEqual((got, code), md2gdoc.merge3(base, mine, doc))

    def test_a_row_the_file_added_to_a_stopped_table_stays_in_it(self):
        """Item 2, the mixed fuzz's seed 66, trial 24: the file adds a row to a table whose delimiter row the Doc
        broke, a stop; the row stood below the block, so the file's side kept cut it off its table with a blank
        line, a paragraph: `_apart` moved the Doc's side's blank line out of the markers, between the block and the
        row the file's side runs on into; it stays in the Doc's side now. And the block takes in the whole table of
        the merge's text it starts or ends in (`_units_whole`): trial 2077, the Doc swaps two tables, the file moves
        a quote; the file's side kept is the file's text, and the oracle (`cut_fault`, in `conflict_fault` and
        `id_fault`) fails on the old text."""
        t = "| a | b |\n| :---- | :---- |\n| T20 alpha | c0 |\n"
        rest = "\nN3 the paragraph has many words in it.\n\n1. O40 gamma alpha alpha\n2. O41 eps eta\n\n* L50 eps " \
            "gamma gamma beta\n\nN6 the paragraph has many words in it.\n"
        code_unit = "```\nCode1 = 6\nx1 delta\n```\n\n"
        base = "P0 theta zeta *em0* end.\n\n" + code_unit + t + rest
        mine = code_unit + t + "| Fx183 | z |\n" + rest
        doc = base.replace("| :---- | :---- |", "| :---- Dx837 :---- |")
        code, got = self.synced_once(base, mine, doc)
        self.assertEqual((code, answered(got, 1), conflict_fault(got, base, mine, doc)),
                         (md2gdoc.EXIT_CONFLICT, mine, None))
        self.assertIsNone(id_fault(got, code, base, mine, doc, mixed_id))
        cut = got.replace("| Fx183 | z |\n", "", 1).replace("\n\nN3", "\n\n| Fx183 | z |\n\nN3", 1)  # as it was
        self.assertIsNotNone(cut_fault(cut, base, mine, doc), "the oracle reads the old text as wrong")
        self.assertIsNotNone(id_fault(cut, code, base, mine, doc, mixed_id))
        t2, t3 = "| a | b |\n| :---- | :---- |\n| T20 theta | c0 |\n| T21 delta | c1 |\n", \
            "| a | b |\n| :---- | :---- |\n| T30 beta | c0 |\n| T31 theta | c1 |\n"
        z, q = "> Z0 delta beta theta\n\n", "Q1 alpha gamma **bold1** [link1](https://x.org/1) end.\n\n"
        base, mine, doc = z + q + t2 + "\n" + t3, q + z + t2 + "\n" + t3, z + q + t3 + "\n" + t2
        code, got = self.synced_once(base, mine, doc)
        self.assertEqual((code, answered(got, 1), conflict_fault(got, base, mine, doc)),
                         (md2gdoc.EXIT_CONFLICT, mine, None))

    def test_the_doc_s_side_is_tightened_by_place(self):
        """Item 3: `_tightened` took a blank line out of a Doc's side wherever the two lines around it stood side
        by side anywhere in the Doc, which joined two paragraphs of the Doc into one; by place, they stay two."""
        base = "Top.\n\n| a | b |\n| :---- | :---- |\n| T1 | c |\n\nEnd para.\n\nAlpha line\nBeta line\n"
        doc = base.replace("| a | b |\n| :---- | :---- |\n| T1 | c |", "Alpha line\n\nBeta line")
        with self.assertRaises(md2gdoc.Conflict) as caught:
            md2gdoc.carry_checked(base, base, doc)
        marked = md2gdoc._tightened(caught.exception.marked, doc)
        self.assertIn("=======\nAlpha line\n\nBeta line\n>>>>>>>", marked)
        self.assertEqual(md2gdoc._tightened("a\n<<<<<<< api-edited\nx\n=======\n- c d\n\n- b a\n>>>>>>> hand-edited",
                                            "- c d\n- b a\n"),
                         "a\n<<<<<<< api-edited\nx\n=======\n- c d\n- b a\n>>>>>>> hand-edited")

    def test_a_move_out_of_a_stopped_stretch_keeps_each_side_s_order(self):
        """Plant m3 of the review (`_moved_out` never fires), held: the mixed fuzz's seed 5, trial 3966. The Doc moves
        a table up, the file moves a heading up and deletes the other table, a stop on the Doc's tables; without
        `_moved_out` the merge with the carried stretch put the file's heading in an order no side made in a view."""
        z, h = "> Z0 theta eta delta gamma\n\n", "## H2 zeta beta beta eta\n\n"
        t1 = "| a | b |\n| :---- | :---- |\n| T10 gamma | c0 |\n| T11 delta | c1 |\n\n"
        t3 = "| a | b |\n| :---- | :---- |\n| T30 beta | c0 |\n| T31 theta | c1 |\n\n"
        rest = "N4 the paragraph has many words in it.\n\n1. O50 gamma zeta beta\n2. O51 eps eta delta eps"
        base, mine, doc = z + t1 + h + t3 + rest + "\n", z + h + t1 + rest, z + t3 + t1 + h + rest + "\n"
        code, got = self.synced_once(base, mine, doc)
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT)
        self.assertEqual((merge_fault(base, mine, doc), conflict_fault(got, base, mine, doc),
                          id_fault(got, code, base, mine, doc, mixed_id)), (None, None, None))

    def test_the_plants_that_survived(self):
        """Item 4: the review's plants m2 and m4, each held by an input. m2, `_moves` pairing equal lines of two
        changes before those of one: a change that takes a line out and puts it back, a line kept, read as a move to
        the other change that puts the same line in (no text of the fuzzes reaches it, 36,000 merges and 100,000
        small ones: `_hunks` lines equal lines up first, so the changes are given here). m4, `_taken_back` without
        its count guard: the older step put `- c d` back twice."""
        a = ["X keep", "Y gone"]
        hs = [[1, 0, 2, ["X keep", "Z new"], 0, None], [1, 2, 2, ["X keep"], 2, None]]
        self.assertEqual(md2gdoc._moves(a, hs), {1: [], 2: []})
        self.assertEqual(md2gdoc._taken_back("- c d\n- b c", "- b c\n- b c\n- c d", {"- b c"}), "- c d\n- b c")

    def test_content_doubled_or_lost_is_a_conflict(self):
        """The follow-up's fuzz faults that lost or doubled content, made conflicts by `_wrong_units` (one general
        check of counts): the breaker's seed 11 #616, both sides put a copy of n2 in after n4, the file edits
        the first: exit 0 held it once where the Doc's copy makes two; seed 22 #1574 and seed 5 #2314, the Doc's side
        kept held a unit both as the file edited it and as it was. Each a conflict, held by both oracles."""
        for base, mine, doc in (
                ("n1 romeo\nn2 lima\nn3 charlie\nn4 romeo\n\n```\nn5 = hotel\nn6 = lima\n```\n",
                 "n1 romeo\nn2 lima F1\nn3 charlie\nn4 romeo\nn2 lima\n\n```\nn5 = hotel\nn6 = lima\n```\n",
                 "n1 romeo\nn2 lima\nn3 charlie\nn4 romeo\nD7 = hotel\nn2 lima\n\n```\nn5 = hotel\nD7 = hotel\n"
                 "n6 = lima\n```\n"),
                ("* n1 kilo\n* n2 kilo\n* n3 oscar\n", "* n1 kilo\n* n2 kilo F2\n* n1 kilo\n* n3 oscar\n\n"
                 "* F4 added item\n", "* n1 kilo\n* n2 kilo\n* n1 kilo\n* n3 oscar\n"),
                ("* n1 charlie\n* n2 charlie\n* n3 delta\n* n4 golf",
                 "* n1 charlie F1\n* n2 charlie\n* n2 charlie\n* n3 delta\n* n4 golf",
                 "* n2 charlie\n* n3 delta\n* n4 golf D0\n* n1 charlie")):
            with self.subTest(mine=mine[:30]):
                got = md2gdoc.merge_b(base, mine, doc)
                self.assertEqual((got[1] > 0, merge_fault(base, mine, doc),
                                  id_fault(*got, base, mine, doc, breaker_id)), (True, None, None))

    def test_code_blocks_both_added_above_a_paragraph(self):
        """Item 5 (ii), the breaker's fz.py, uniq seed 23: the file and the Doc each put a code block in at the top,
        above a paragraph; merged as the lines of one unit, the Doc's lost its fences and `D10 = 1` joined the
        paragraph, exit 0 (as `merge3`): content, not place. Lines put in at a unit's first line are not inside it
        (`_inside_one`), so the units' check makes it a conflict, each side its own lines."""
        base = "n1 lima\nn2 hotel\nn3 lima\nn4 lima\n\nn5 delta\n\n```\nn6 = sierra\nn7 = alpha\nn8 = echo\n```\n"
        mine = "```\nF9 = 1\n```\n\nn1 lima\nn2 hotel\nn3 lima\nn4 lima\n\nn5 delta\n"
        doc = "```\nD10 = 1\n```\n\n" + base
        got = md2gdoc.merge_b(base, mine, doc)
        self.assertEqual((got[1] > 0, merge_fault(base, mine, doc), id_fault(*got, base, mine, doc, breaker_id)),
                         (True, None, None))
        self.assertEqual((_lines(answered(got[0], 1)), _lines(answered(got[0], 2))), (_lines(mine), _lines(doc)))


class TwelfthRepair(_Folder):
    """PT-066 step 3, release B part 2a, the twelfth repair: the confirmation's named fixes, each with its input."""

    def held_by_both_oracles(self, base: str, mine: str, doc: str, ident) -> tuple:
        got = md2gdoc.merge_b(base, mine, doc)
        return got[1] > 0, merge_fault(base, mine, doc), id_fault(*got, base, mine, doc, ident)

    def test_crossed_wider_has_an_input(self):
        """Item 1, the breaker's seed 5 #1572: the file moves n2 below n3, the Doc moves n2 above n1 and edits n3,
        two moves that cross, not as `_crossed` reads a cross. Without `_crossed_wider` the file's view put n3 before
        n1, an order no side made; with it one conflict, each side its own text."""
        base = "* n1 charlie\n* n2 hotel\n* n3 delta\n"
        mine = "F4 added para\n\n* n1 charlie\n* n3 delta\n* n2 hotel\n"
        doc = "* n2 hotel\n* n1 charlie\n\n* n3 delta D0\n"
        self.assertEqual(self.held_by_both_oracles(base, mine, doc, breaker_id), (True, None, None))
        with mock.patch.object(md2gdoc, "_crossed_wider", lambda *a: None):
            got = md2gdoc.merge_b(base, mine, doc)
            self.assertIsNotNone(id_fault(*got, base, mine, doc, breaker_id))

    def test_a_gap_is_read_by_the_faults_classes(self):
        """Item 2: `near_gap` read a fault's text, so a count whose line holds the word `order` was a place gap; and
        the first oracle's fault stopped the chain, so an order fault hid a count of a later oracle. Each fault has
        its class now, every oracle runs, and a trial is a gap only where all its faults are of place."""
        base = "Top.\n\n```\nL0 = a\nL1 = order\nL2 = b\n```\n\nEnd.\n"
        mine = base.replace("L1 = order\nL2 = b", "L2 = b\nL1 = order")
        count = Fault("I1: 'L1 = order' 2 times, the base 1, the file 1, the Doc 1", "count")
        order = Fault("'L2 = b' before 'L1 = order', which no text has", "order", ("L2 = b", "L1 = order"))
        self.assertEqual(near_gap(order, 0, base, mine, base, in_unit_id), NEAR_GAPS[1])
        self.assertIsNone(near_gap(count, 0, base, mine, base, in_unit_id))
        self.assertIsNone(near_gap(worst(order, count), 0, base, mine, base, in_unit_id))
        self.assertEqual((worst(order, count).kind, [f.kind for f in worst(order, count).all]),
                         ("count", ["count", "order"]))

    def test_a_blank_line_between_a_bullet_and_a_box_of_one_character(self):
        """Item 3: `held` read every box by the export's `-`, so `* a` then `* [ ] b` read alike with a blank line
        between and without; no case of the record shows whether the export keeps that line, so a change of it
        alone is the announced whole replace (`held`'s "apart"), and a Doc never holds it (`_Plan.expected`)."""
        for loose, tight in (("* a\n\n* [ ] b\n", "* a\n* [ ] b\n"), ("+ a\n\n+ [ ] b\n", "+ a\n+ [ ] b\n"),
                             ("1. a\n\n2. [ ] b\n", "1. a\n2. [ ] b\n"), ("* [ ] a\n\n* b\n", "* [ ] a\n* b\n")):
            with self.subTest(loose=loose):
                before, after = f"Alpha para.\n\n{tight}\nDelta para.\n", f"Alpha para.\n\n{loose}\nDelta para.\n"
                self.assertNotEqual(md2gdoc.held(md2gdoc.units(before)[0]), md2gdoc.held(md2gdoc.units(after)[0]))
                for x, y in ((before, after), (after, before)):
                    with self.assertRaises(md2gdoc.Whole) as caught:
                        md2gdoc.plan_b({}, "", x, y, {})
                    self.assertEqual(caught.exception.key, "held")

    def test_a_delete_against_an_edit_read_two_ways_is_a_conflict(self):
        """Item 4: the file deletes t003 and edits t004, which its diff reads two ways, t003 edited and t004 deleted
        or the other; the Doc deletes t004: exit 0 kept the file's edit, the Doc's delete undone, where `merge3`
        conflicts. A stretch read two ways is one change where the other side changes a line of it (`_changes`).
        And the known gap (i) it closes, the mixed fuzz's seed 5 #3464: the Doc's delete of O10 undone, a conflict."""
        for base, mine, doc, ident in (
                ("> t002 quote\n> t003 quote\n> t004 quote", "> t002 quote\n> t004 f3x quote",
                 "> t002 quote\n> t003 quote", lambda x: re.findall(r"\bt00\d\b", x)),
                ("1. O00 gamma delta\n2. O01 eta theta\n3. O02 alpha gamma\n\n1. O10 delta gamma delta\n",
                 "1. O10 Fx422 gamma delta\n", "1. O00 gamma delta\n2. O01 eta theta\n3. O02 alpha gamma\n", mixed_id)):
            with self.subTest(mine=mine):
                self.assertEqual(self.held_by_both_oracles(base, mine, doc, ident), (True, None, None))
                got = md2gdoc.merge_b(base, mine, doc)[0]
                self.assertIsNone(sides_fault(got, base, mine, doc, name_marks))
        base, mine, doc = ("> t002 quote\n> t003 quote\n> t004 quote", "> t002 quote\n> t004 f3x quote",
                           "> t002 quote\n> t003 quote")
        self.assertEqual(md2gdoc.merge3(base, mine, doc)[1], 1)

    def test_each_side_ticks_another_copy_of_one_item(self):
        """Item 5, the review's to-do fuzz: each side ticks another of two equal items: a conflict, by the check that
        read a line both sides put in, at two places, as a move, by its text; counted by base place (`copies`), exit
        0, as `merge3` merges it."""
        b = "- [ ] A x\n- [ ] Email Dora re\n- [ ] B y\n- [ ] C z\n- [ ] D w\n- [ ] Email Dora re\n- [ ] E v\n"
        mine, doc = b.replace("[ ] Email", "[x] Email", 1), "[x] Email".join(b.rsplit("[ ] Email", 1))
        got = md2gdoc.merge_b(b, mine, doc)
        self.assertEqual((got[1], got, merge_fault(b, mine, doc)), (0, md2gdoc.merge3(b, mine, doc), None))

    def test_a_cell_past_the_last_column_is_never_lost_in_silence(self):
        """Item 6 (a), the stop fuzz's seed 22: the file's row holds a cell past its table's last column, which no
        Doc holds; the Doc deletes the row it shows, and exit 0 lost the cell. A Doc's change that takes out words
        the Doc never held is a conflict (`_hidden`), whose file's side keeps the row; through `sync` too, the file
        changed or not. Since the eighteenth repair by THE ATOMIC RULE (`_atomic`): the Doc's delete of B4r1 too,
        a row of the same table with no such cell, is that table's conflict."""
        base = "Top.\n\n| a | b |\n| --- | --- |\n| B4r0 | alpha | F2c0\n| B4r1 | beta |\n\nEnd.\n"
        mine, doc = base.replace("End.", "End F."), base.replace("| B4r0 | alpha | F2c0\n", "")
        got = md2gdoc.merge_b(base, mine, doc)
        self.assertEqual((got[1], answered(got[0], 1), merge_fault(base, mine, doc)), (1, mine, None))
        self.assertEqual(md2gdoc.merge_b(base, mine, base.replace("| B4r1 | beta |\n", ""))[1], 1)
        for file_text in (mine, base):  # the Doc's change alone too
            with self.subTest(file_text=file_text):
                self.put(file_text, state_b(base, base))
                code, _, _ = self.run_cmd(ExportDrive(doc.replace("| --- | --- |", "| :---- | :---- |")), "sync")
                self.assertEqual((code, answered(self.md.read_text(encoding="utf-8"), 1)),
                                 (md2gdoc.EXIT_CONFLICT, file_text))

    def test_a_delete_against_a_move_edited_beside_a_copy(self):
        """Item 7, the breaker's seed 7 #3525: the file deletes n2, the Doc moves it below n3 and edits it, beside a
        copy of n3; exit 0 kept the Doc's n2, the file's delete undone in silence. A line one side moved, edited or
        not, that the other deleted is a conflict."""
        base, mine, doc = ("n1 lima\nn2 echo\nn3 mike\n", "```\nF4 = 1\n```\n\nn1 lima\nn3 mike\n",
                           "n1 lima\nn3 mike\nn2 echo D0\nn3 mike\n")
        self.assertEqual(self.held_by_both_oracles(base, mine, doc, breaker_id), (True, None, None))


class ThirteenthRepair(_Folder):
    """PT-066 step 3, release B part 2a, the thirteenth repair: the confirmation's named fixes, each with its input.
    Item 1, an emptied Doc back to exit 3, is `Commands`' and `PullForce`'s."""

    TABLE = ("Top.\n\n| a | b |\n| --- | --- |\n| B4r0 | alpha | ✓ |\n| B4r1 | beta | done |\n| B4r2 | gamma |\n"
             "\nEnd.\n")

    def test_a_stop_whose_file_side_cuts_a_unit(self):
        """Item 2, the mixed fuzz's seed 7 #2588: the file unchanged, the Doc moves a table above another and edits
        it; the carry stops, and its marked text answered by the file cuts the row T40 off its table, so the stop
        went through `_with_stops`, as every stop does since the nineteenth repair: the file's side of the conflict
        reads as the file. Since PT-066 plan step 4.2 a stretch the carry stops where only the Doc changed is
        written from the Doc's reading where it holds nothing only the file holds (`_by_reading`): the file's
        comment in row T51, which the Doc edits, keeps the stop here; without it the sync writes the Doc's text."""
        plain = ("1. O00 gamma eps eta\n\n* L10 delta zeta\n* L11 alpha alpha\n\nP2 eta eps eps *em2* end.\n\n"
                 "* L30 gamma beta alpha alpha\n\n| a | b |\n| :---- | :---- |\n| T40 zeta | c0 |\n\n| a | b |\n"
                 "| :---- | :---- |\n| T50 theta | c0 |\n| T51 beta | c1 |\n\n* L60 zeta beta gamma\n* L61 zeta alpha\n"
                 "* L62 eta gamma\n")
        doc = plain.replace("| T40 zeta | c0 |\n\n| a | b |\n| :---- | :---- |\n| T50 theta | c0 |\n| T51 beta | c1 |",
                            "| T50 theta | c0 |\n| T51 Dx157 | c1 |\n\n| a | b |\n| :---- | :---- |\n| T40 zeta | c0 |")
        self.put(plain, state_b(plain, plain))
        self.assertEqual(self.run_cmd(ExportDrive(doc), "sync")[0], md2gdoc.EXIT_OK)
        self.assertEqual(self.md.read_text(encoding="utf-8"), doc)
        base = plain.replace("| T51 beta | c1 |", "| T51 beta <!-- a note --> | c1 |")
        self.put(base, state_b(base, plain))
        code, _, _ = self.run_cmd(ExportDrive(doc), "sync")
        got = self.md.read_text(encoding="utf-8")
        self.assertEqual(code, md2gdoc.EXIT_CONFLICT)
        self.assertEqual([md2gdoc.reading(u) for u in md2gdoc.units(md2gdoc.file_answered(got))[0]],
                         [md2gdoc.reading(u) for u in md2gdoc.units(base)[0]])
        self.assertIsNone(worst(cut_fault(got, base, base, doc), sides_fault(got, base, base, doc, name_marks)))

    def test_a_cell_past_the_last_column_is_read_whole_by_its_row(self):
        """Item 3: a cell past the last column was read as its words, anywhere in the Doc's change: (a) a `✓` holds
        none, and the Doc's delete of its row lost it at exit 0; (b) the Doc deletes the row holding `done` and edits
        the next to `gamma done`, which held the word, and exit 0 lost the cell. Compared whole, by its row and
        place (`_hidden_dropped`): a conflict, the file's side kept, through `merge_b`, `sync` and (c) `pull`, which
        gives the conflict `sync` gives. A Doc's edit of a row that keeps its cell was merged, that row followed;
        since the eighteenth repair, THE ATOMIC RULE (`_atomic`), it is the table's conflict too."""
        base = self.TABLE
        shown = base.replace(" ✓ |", "").replace(" done |", "").replace("| --- | --- |", "| :---- | :---- |")
        for doc in (shown.replace("| B4r0 | alpha |\n", ""),
                    shown.replace("| B4r1 | beta |\n| B4r2 | gamma |", "| B4r2 | gamma done |"),
                    "Top.\n\n| a | b |\n| --- | --- |\n| B4r0 | alpha |\n\nEnd.\n"):
            with self.subTest(doc=doc):
                carried = doc.replace("| :---- | :---- |", "| --- | --- |")
                self.assertTrue(md2gdoc._atomic_changed(base, base, carried))
                got = md2gdoc.merge_b(base, base, carried)
                self.assertEqual((got[1] > 0, answered(got[0], 1), merge_fault(base, base, carried)),
                                 (True, base, None))
                for verb in ("sync", "pull"):
                    self.put(base, state_b(base, shown))
                    code, _, _ = self.run_cmd(ExportDrive(doc), verb)
                    self.assertEqual((verb, code, answered(self.md.read_text(encoding="utf-8"), 1)),
                                     (verb, md2gdoc.EXIT_CONFLICT, base))
        edited = base.replace("alpha", "alpha D")
        self.assertTrue(md2gdoc._atomic_changed(base, base, edited))
        self.assertEqual(md2gdoc.merge_b(base, base, edited)[1], 1)

    def test_i4_holds_but_where_a_hidden_cell_would_be_lost(self):
        """Item 4: the oracle's I4, a side unchanged gives the other's text, has one exception, the conflict where the
        file is unchanged and the Doc's change takes out a cell no Doc holds, since the eighteenth repair a change of
        a table of THE ATOMIC RULE, and no wider: a conflict of any other change of one side is still an I4 fault."""
        base = self.TABLE
        doc = base.replace("| B4r0 | alpha | ✓ |\n", "")
        self.assertIsNone(merge_fault(base, base, doc))
        mine = base.replace("Top.", "Top F.")
        for b, c in ((base, base.replace("End.", "End D.")), (mine, base), (base, mine)):
            with self.subTest(mine=b, theirs=c), \
                    mock.patch.object(md2gdoc, "merge_b", lambda *a, **k: (f"<<<<<<< {md2gdoc.OURS}\n=======\n"
                                                                           f">>>>>>> {md2gdoc.THEIRS}\n", 1)):
                self.assertTrue(str(merge_fault(base, b, c)).startswith("I4: "))

    def test_the_hidden_cell_exception_is_no_wider_than_its_table(self):
        """The fourteenth repair, item 1: the file unchanged, the Doc deletes the row r0, whose cell `x` is past the
        last column, and edits `Top.` and `End.`. The conflict is the table alone, the Doc's edits merged: outside it
        the Doc's text byte for byte. The oracle's I4 exception (the eighteenth repair: THE ATOMIC RULE): a conflict
        that holds no table of the rule whole is a fault; how narrow the rule's conflict stands is this test's, as
        `merge_fault` holds no table's width."""
        base = "Top.\n\n| a | b |\n| --- | --- |\n| r0 | v0 | x |\n| r1 | v1 |\n\nEnd.\n"
        doc = "Top D.\n\n| a | b |\n| --- | --- |\n| r1 | v1 |\n\nEnd D.\n"
        table = "| a | b |\n| --- | --- |\n"
        self.assertEqual(md2gdoc.merge_b(base, base, doc),
                         (f"Top D.\n\n<<<<<<< {md2gdoc.OURS}\n{table}| r0 | v0 | x |\n| r1 | v1 |\n=======\n{table}"
                          f"| r1 | v1 |\n>>>>>>> {md2gdoc.THEIRS}\n\nEnd D.\n", 1))
        self.assertIsNone(merge_fault(base, base, doc))
        top = doc.replace("Top D.", f"<<<<<<< {md2gdoc.OURS}\nTop.\n=======\nTop D.\n>>>>>>> {md2gdoc.THEIRS}")
        with mock.patch.object(md2gdoc, "merge_b", lambda *a, **k: (top, 1)):
            self.assertTrue(str(merge_fault(base, base, doc)).startswith("I4: "))

    def test_the_same_new_item_added_by_each_side_at_its_own_place(self):
        """Item 5: each side adds `- [ ] Buy milk` at its own place: a conflict, by the check that reads a line both
        put in at two places as a move. Two additions, neither side's move, a base line with words between (`apart`):
        exit 0 with both, as `merge3` (P1); a line both moved to two places is still a conflict."""
        base = "Todo:\n\n- [ ] Call Anna\n- [ ] Email Ben\n- [ ] Pay Cara\n- [ ] Ask Dan\n- [ ] Call Eve\n\nDone.\n"
        mine = base.replace("- [ ] Email Ben\n", "- [ ] Email Ben\n- [ ] Buy milk\n")
        for doc in (base.replace("- [ ] Call Eve\n", "- [ ] Call Eve\n- [ ] Buy milk\n"),
                    base.replace("Todo:\n\n", "Todo:\n\n- [ ] Buy milk\n")):
            with self.subTest(doc=doc):
                got = md2gdoc.merge_b(base, mine, doc)
                self.assertEqual((got, merge_fault(base, mine, doc)), (md2gdoc.merge3(base, mine, doc), None))
                self.assertEqual((got[1], got[0].count("- [ ] Buy milk")), (0, 2))
                self.put(mine, state_b(base, base))
                code, _, _ = self.run_cmd(ExportDrive(doc), "sync")
                self.assertEqual((code, self.md.read_text(encoding="utf-8")), (0, got[0]))
        moved = base.replace("- [ ] Call Anna\n", "").replace("- [ ] Ask Dan\n", "- [ ] Ask Dan\n- [ ] Call Anna\n")
        moved_too = base.replace("- [ ] Call Anna\n", "").replace("Done.", "- [ ] Call Anna\n\nDone.")
        self.assertGreater(md2gdoc.merge_b(base, moved, moved_too)[1], 0)  # a line both moved, to two places

    def test_a_move_against_the_same_line_added_is_no_two_additions(self):
        """The fourteenth repair, item 2: the file moves `- [ ] a1` to the end, the Doc adds a second `- [ ] a1` after
        a3, a base line with words between. `apart` reads two additions only where neither is a side's move: here a
        conflict, each side's view its own text, never exit 0 with a1 twice; the same with the moved line ticked."""
        base = "".join(f"- [ ] a{i}\n" for i in range(1, 5))
        for line in ("- [ ] a1", "- [x] a1"):
            mine = f"- [ ] a2\n- [ ] a3\n- [ ] a4\n{line}\n"
            doc = f"- [ ] a1\n- [ ] a2\n- [ ] a3\n{line}\n- [ ] a4\n"
            with self.subTest(line=line):
                got = md2gdoc.merge_b(base, mine, doc)
                self.assertEqual((got[1], answered(got[0], 1), answered(got[0], 2), merge_fault(base, mine, doc)),
                                 (3, mine, doc, None))


def _hc_table(r: random.Random, t: int, rows: int) -> list[str]:
    out = [f"| h{t}a | h{t}b |", "| --- | --- |"]
    for i in range(rows):
        x = f"| r{t}{i} | v{t}{i} |"
        if r.random() < .4:
            x += " " + r.choice(["x", "✓", "done", "x | y", "a b"]) + " |"
        out.append(x)
    return out


def _hc_blocks(r: random.Random) -> list[list[str]]:
    bl = []
    for t in range(r.randint(1, 3)):
        bl.append([f"Para {t} text."] if r.random() < .5 else [f"- [ ] item {t}", f"- [ ] item {t}b"])
        bl.append(_hc_table(r, t, r.randint(1, 4)))
    return bl + [["End."]]


def _hc_text(bl: list[list[str]]) -> str:
    return "\n\n".join("\n".join(b) for b in bl) + "\n"


def _hc_edit(r: random.Random, bl: list[list[str]]) -> list[list[str]]:
    bl = [list(b) for b in bl]
    for _ in range(r.randint(1, 4)):
        b = r.choice(bl)
        k, op = r.randrange(len(b)), r.random()
        if b[0].startswith("|") and k >= 2:
            if op < .25:
                del b[k]
            elif op < .45:
                b[k] = b[k].replace("| v", "| w", 1)
            elif op < .6:
                b[k] = "|".join(b[k].split("|")[:3]) + "|"  # the Doc's own form: no cell past the last
            elif op < .75:
                b.insert(k, f"| n{r.randint(0, 99)} | new |")
            elif op < .85 and len(b) > 3:
                b.insert(2, b.pop(k))
            else:
                b[k] = b[k].replace("| r", "| R", 1)
        elif not b[0].startswith("|"):
            if op < .5:
                b[k] = b[k] + " D"
            elif op < .7 and len(b) > 1:
                del b[k]
            else:
                b.insert(k, "Added D.")
    if r.random() < .1 and len(bl) > 2:
        del bl[r.randrange(len(bl) - 1)]
    tables = [i for i, b in enumerate(bl) if b and b[0].startswith("|")]
    op = r.random()
    if op < .06 and (long := [i for i in tables if len(bl[i]) > 3]):  # a table the Doc split in two
        i = r.choice(long)
        k = r.randrange(3, len(bl[i]))
        bl[i:i + 1] = [bl[i][:k], ["Split D."], [bl[i][0], "| :--- | :--- |"] + bl[i][k:]]
    elif op < .12 and (pairs := [i for i in tables if i + 2 in tables]):  # two tables the Doc joined into one
        i = r.choice(pairs)
        bl[i:i + 3] = [bl[i] + bl[i + 2][2:]]
    return [b for b in bl if b]


def _hc_file_edit(r: random.Random, bl: list[list[str]]) -> list[list[str]]:
    """The file's own edits for the both-sides class (the sixteenth repair): a paragraph, an item or a row edited, a
    row or a paragraph added; never a row with a cell past the last column deleted, so every such cell of the file
    is the base's."""
    bl = [list(b) for b in bl]
    for _ in range(r.randint(1, 2)):
        b = r.choice(bl)
        k = r.randrange(len(b))
        if b[0].startswith("|") and k >= 2:
            if r.random() < .6:
                b[k] = b[k].replace("| v", "| f", 1)
            else:
                b.insert(k, f"| m{r.randint(0, 99)} | file |")
        elif not b[0].startswith("|"):
            if r.random() < .6:
                b[k] = b[k] + " F"
            else:
                b.insert(k, "Added F.")
    return bl


def hidden_cell_inputs(seed: int, n: int):
    """The fifteenth repair's one-side-only inputs, the confirmation's generator as it was: one to three tables of
    two columns, some rows with a cell past the last, between paragraphs and lists; the Doc's edits of rows (delete,
    edit, the Doc's own form with no cell past the last, add, move, rename) and of the text around them. Each
    (base, the Doc's text) of `n` trials whose two differ."""
    r = random.Random(seed)
    for _ in range(n):
        bl = _hc_blocks(r)
        base, doc = _hc_text(bl), _hc_text(_hc_edit(r, bl))
        if base != doc:
            yield base, doc


def hidden_cell_both_inputs(seed: int, n: int):
    """The sixteenth repair's both-sides class: `hidden_cell_inputs`' texts with the file's own edits too
    (`_hc_file_edit`), elsewhere or in the same table. Each (base, the file's text, the Doc's text) of `n` trials
    whose three differ."""
    r = random.Random(seed)
    for _ in range(n):
        bl = _hc_blocks(r)
        base, mine, doc = _hc_text(bl), _hc_text(_hc_file_edit(r, bl)), _hc_text(_hc_edit(r, bl))
        if len({base, mine, doc}) == 3:
            yield base, mine, doc


def _hc_mine_edit(r: random.Random, bl: list[list[str]]) -> list[list[str]]:
    """The file's edits of the reviewer's generator of the seventeenth repair: a row edited, its cell kept; a row
    with no cell past the last column deleted; a row with a cell of its own added; a paragraph put right after a
    table; a row added last; a paragraph edited, one added, a block deleted."""
    f = [list(b) for b in bl]
    for _ in range(r.randint(1, 3)):
        i = r.randrange(len(f))
        b, op = f[i], r.random()
        if b and b[0].startswith("|") and len(b) > 2:
            k = r.randrange(2, len(b))
            if op < .25:
                b[k] = b[k].replace("| v", "| f", 1)
            elif op < .45 and b[k].count("|") == 3:
                del b[k]
            elif op < .6:
                b.insert(k, f"| m{r.randint(0, 99)} | file | z{r.randint(0, 9)} |")
            elif op < .75:
                f.insert(i + 1, ["After F."])
            else:
                b.append(f"| m{r.randint(0, 99)} | tail |")
        elif b:
            if op < .4:
                b[0] += " F"
            elif op < .7:
                f.insert(i, ["Added F."])
            elif len(f) > 2:
                del f[i]
    return [b for b in f if b]


def hidden_cell_swap_inputs(seed: int, n: int):
    """The seventeenth repair's class, of the reviewer's generator that found a whole table lost (1 in 7,600): two
    or three tables, some rows with a cell past the last column; the Doc deletes a whole table and swaps two rows
    of another, together most of the time, on top of `_hc_edit`'s edits half the time; the file unchanged a third
    of the time, else edited (`_hc_mine_edit`). Each (base, the file's text, the Doc's text) whose base and Doc's
    text differ."""
    r = random.Random(seed)
    for _ in range(n):
        bl = []
        for t in range(r.randint(2, 3)):
            bl.append([f"Para {t} text."] if r.random() < .5 else [f"- [ ] item {t}", f"- [ ] item {t}b"])
            bl.append(_hc_table(r, t, r.randint(1, 4)))
        bl.append(["End."])
        mine = bl if r.random() < 1 / 3 else _hc_mine_edit(r, bl)
        d = _hc_edit(r, bl) if r.random() < .5 else [list(b) for b in bl]
        if r.random() < .7 and (tables := [i for i, b in enumerate(d) if b[0].startswith("|")]):
            del d[r.choice(tables)]  # a whole table
        if r.random() < .8 and (long := [i for i, b in enumerate(d) if b[0].startswith("|") and len(b) > 3]):
            b = d[r.choice(long)]
            k, j = sorted(r.sample(range(2, len(b)), 2))
            b[k], b[j] = b[j], b[k]  # two rows swapped
        base, doc = _hc_text(bl), _hc_text([b for b in d if b])
        if base != doc:
            yield base, _hc_text(mine), doc


class FifteenthRepair(_Folder):
    """PT-066 step 3, release B part 2a, the fifteenth repair: the conflict for a cell past a table's last column
    (I4's one exception) holds that table's lines alone; every other change of the Doc's merges as it would without
    the cell. Since the eighteenth repair the conflict is THE ATOMIC RULE's (`EighteenthRepair`): raised for any change
    of the Doc's to such a table, no row followed through the Doc's changes; its test of a row the Doc moved with
    its cell, no conflict then, is gone."""

    # the carry's known gaps in the files the one-side fuzz's commands write (`written_fault`, the seventeenth repair)
    # (6 and 60 till PT-066 plan step 4.2, `_by_reading`, which moved 87 trials of the 4,000 from a conflict to exit 0
    # on `sync` and `pull`, each with no fault: 10 of seed 1's first 500, #169, #201, #230, #248, #256, #318, #370,
    # #388, #446 and #477, of which #201 and #388 were a known gap; 8 and 86, and 30 and 268 of a stop inside a table,
    # till the nineteenth repair)
    GAPS = {STOP_GAPS[0]: 2}
    GAPS_ALL = {STOP_GAPS[0]: 12}

    def shown(self, text: str) -> str:
        """`text` as a Doc exports it: no cell past a two-column table's last, the separator Google's."""
        return "\n".join("|".join(x.split("|")[:3]) + "|" if x.startswith("|") else x for x in text.split("\n")) \
            .replace("| --- | --- |", "| :---- | :---- |")

    def test_the_conflict_takes_in_no_change_beside_its_table(self):
        """Finding (a), the confirmation's smallest case: the Doc deletes `Top.` and the row r0, whose cell `x` is
        past the last column. The conflict also held `Top.` and its blank line: `_untorn` widened it to the table,
        and `_closed` joined the delete beside it. Now the table alone, `Top.` deleted as the Doc deleted it."""
        base = "Top.\n\n| a | b |\n| --- | --- |\n| r0 | v0 | x |\n| r1 | v1 |\n\nEnd.\n"
        doc = "| a | b |\n| --- | --- |\n| r1 | v1 |\n\nEnd.\n"
        table = "| a | b |\n| --- | --- |\n"
        self.assertEqual(md2gdoc.merge_b(base, base, doc),
                         (f"<<<<<<< {md2gdoc.OURS}\n{table}| r0 | v0 | x |\n| r1 | v1 |\n=======\n{table}"
                          f"| r1 | v1 |\n>>>>>>> {md2gdoc.THEIRS}\n\nEnd.\n", 1))
        self.assertIsNone(merge_fault(base, base, doc))
        self.assertEqual(md2gdoc.merge_b(base, base, doc, md2gdoc.THEIRS), (doc, 1))

    def test_a_table_with_no_cell_past_its_last_column_is_the_doc_s(self):
        """Finding 2: two tables, the first with a cell past its last column, the second with none. The Doc deletes
        the first's row that holds it, and edits and deletes rows of the second: the first a conflict, the second the
        Doc's, as the paragraph between."""
        base = ("| a | b |\n| --- | --- |\n| r0 | v0 | x |\n| r1 | v1 |\n\nMid.\n\n| c | d |\n| --- | --- |\n"
                "| s0 | u0 |\n| s1 | u1 |\n\nEnd.\n")
        doc = base.replace("| r0 | v0 | x |\n", "").replace("Mid.", "Mid D.").replace("| s0 | u0 |\n", "") \
            .replace("u1", "w1")
        table = "| a | b |\n| --- | --- |\n"
        self.assertEqual(md2gdoc.merge_b(base, base, doc),
                         (f"<<<<<<< {md2gdoc.OURS}\n{table}| r0 | v0 | x |\n| r1 | v1 |\n=======\n{table}"
                          f"| r1 | v1 |\n>>>>>>> {md2gdoc.THEIRS}\n\nMid D.\n\n| c | d |\n| --- | --- |\n"
                          f"| s1 | w1 |\n\nEnd.\n", 1))
        self.assertIsNone(merge_fault(base, base, doc))

    def test_a_seeded_one_side_hidden_cell_fuzz(self):
        """Finding 3: the confirmation's generator (`hidden_cell_inputs`), the file unchanged, 500 trials of seed 1,
        and with MD2GDOC_ROUNDTRIP_ALL its 4,000 trials, seeds 1 and 2: each held by THE ORACLE of the atomic rule
        (`atomic_trial`, the eighteenth repair) through `merge_b`, `sync` and `pull`, the Doc exported as Google
        gives it; the carry's known gaps in the files written (`written_fault`) counted by name and held."""
        inputs = [x for s in ((1, 2) if EVERYTHING else (1,)) for x in hidden_cell_inputs(s, 2000 if EVERYTHING
                                                                                           else 500)]
        self.assertGreater(len(inputs), 3500 if EVERYTHING else 450)
        conflicts, gaps = 0, collections.Counter()
        for k, (base, doc) in enumerate(inputs):
            faults, stops, _, n = atomic_trial(self, base, base, doc, ("sync", "pull"), self.shown)
            conflicts += n > 0
            gaps.update(stops)
            self.assertEqual((k, faults), (k, []))
        self.assertGreater(conflicts, len(inputs) // 20)  # the inputs do change tables of the rule: not idle
        self.assertEqual(dict(gaps), self.GAPS_ALL if EVERYTHING else self.GAPS)


class SixteenthRepair(_Folder):
    """PT-066 step 3, release B part 2a, the sixteenth repair: the conflict for a cell past a table's last column
    holds its side's units whole and apart, both sides changed too, and `pull` on a stop keeps such a cell in the
    file. Since the eighteenth repair the conflict is THE ATOMIC RULE's (`EighteenthRepair`); the mocks that held the
    oracle to the width of the old conflict (`_hidden_fault`) are gone with it."""

    BASE = "Top.\n\n| a | b |\n| --- | --- |\n| r0 | v0 | x |\n| r1 | v1 |\n\nMid.\n\nEnd.\n"
    TABLE = "| a | b |\n| --- | --- |\n| r0 | v0 | x |\n| r1 | v1 |\n"
    # the carry's known gaps in the files the both-sides fuzz's syncs write (`written_fault`, the seventeenth repair)
    GAPS = {STOP_GAPS[0]: 1}  # 2, and 5 of a stop inside a table, till the nineteenth repair
    GAPS_ALL = {STOP_GAPS[0]: 14}  # 19, and 100, till the nineteenth repair
    O, T = f"<<<<<<< {md2gdoc.OURS}\n", f">>>>>>> {md2gdoc.THEIRS}\n"

    def shown(self, text: str) -> str:
        return FifteenthRepair.shown(self, text)

    def test_the_doc_deletes_a_whole_table(self):
        """Item 1, the regression of the fifteenth repair: the Doc deletes the whole table, and the file's side,
        taken, ended without the table's blank line, so `Mid.` read as a row (279 of 845 conflicts at the reviewer's
        seeds 1-4). The file's side holds the blank line; the oracle (`cut_fault`) faults on the old text. Through
        `sync` and `pull`, exit 2 and the file's side kept is the file."""
        base, doc = self.BASE, "Top.\n\nMid.\n\nEnd.\n"
        got = md2gdoc.merge_b(base, base, doc)
        self.assertEqual(got, (f"Top.\n\n{self.O}{self.TABLE}\n=======\n{self.T}Mid.\n\nEnd.\n", 1))
        self.assertEqual((answered(got[0], 1), answered(got[0], 2), merge_fault(base, base, doc)), (base, doc, None))
        old = f"Top.\n\n{self.O}{self.TABLE}=======\n{self.T}Mid.\n\nEnd.\n"
        self.assertEqual(getattr(cut_fault(old, base, base, doc), "kind", None), "cut")
        for verb in ("sync", "pull"):
            self.put(base, state_b(base, self.shown(base)))
            code, _, _ = self.run_cmd(ExportDrive(self.shown(doc)), verb)
            text = self.md.read_text(encoding="utf-8")
            self.assertEqual((verb, code, answered(text, 1)), (verb, md2gdoc.EXIT_CONFLICT, base))
            self.assertTrue(md2gdoc._spaced_alike(answered(text, 2), doc))

    def test_both_sides_changed_the_conflict_is_its_table(self):
        """Item 2: the file changed too. The merge as if no cell were hidden, then the table that loses one a
        conflict of its own beside that merge's conflicts (`_hidden_beside`, gone since the eighteenth repair: the
        atomic rule): the file edits `End.` and the Doc deletes the table; both change `Top.` and the Doc deletes
        r0. Before, the rules on units made the whole text one conflict."""
        base, table = self.BASE, self.TABLE
        mine, doc = base.replace("End.", "End F."), "Top.\n\nMid.\n\nEnd.\n"
        self.assertEqual(md2gdoc.merge_b(base, mine, doc),
                         (f"Top.\n\n{self.O}{table}\n=======\n{self.T}Mid.\n\nEnd F.\n", 1))
        self.assertIsNone(merge_fault(base, mine, doc))
        mine, doc = base.replace("Top.", "Top F."), base.replace("Top.", "Top D.").replace("| r0 | v0 | x |\n", "")
        shown = table.replace("| r0 | v0 | x |\n", "")
        self.assertEqual(md2gdoc.merge_b(base, mine, doc), (
            f"{self.O}Top F.\n=======\nTop D.\n{self.T}\n{self.O}{table}=======\n{shown}{self.T}\nMid.\n\nEnd.\n", 2))
        self.assertIsNone(merge_fault(base, mine, doc))
        self.put(mine, state_b(base, self.shown(base)))
        code, _, _ = self.run_cmd(ExportDrive(self.shown(doc)), "sync")
        text = self.md.read_text(encoding="utf-8")
        self.assertEqual((code, answered(text, 1), atomic_fault(text, base, mine, doc, {"| a | b |"}, code,
                                                                 self.shown(doc), self.shown)),
                         (md2gdoc.EXIT_CONFLICT, mine, None))

    def test_a_row_twice_the_doc_keeps_one_of(self):
        """Item 3: the row `| r | v | x |` twice; the Doc keeps one copy and moves it below `t`. One cell is taken
        out: a conflict, the file's side keeping both, the file unchanged or not (read as the move of each row, exit 0
        lost the other's cell; since the eighteenth repair any change of that table is its conflict)."""
        base = "Top.\n\n| a | b |\n| --- | --- |\n| r | v | x |\n| s | w |\n| r | v | x |\n| t | u |\n\nEnd.\n"
        doc = base.replace("| r | v | x |\n| s | w |\n| r | v | x |\n| t | u |", "| s | w |\n| t | u |\n| r | v | x |")
        for mine in (base, base.replace("End.", "End F.")):
            with self.subTest(mine=mine):
                got, n = md2gdoc.merge_b(base, mine, doc)
                self.assertEqual((n > 0, atomic_fault(got, base, mine, doc, {"| a | b |"}, n),
                                  merge_fault(base, mine, doc)), (True, None, None))

    def test_a_table_the_doc_split_or_joined(self):
        """Item 4: the Doc splits the table with a paragraph, or joins two tables, deleting the paragraph between,
        and takes out the cell `x`. Decided by the rule, exact: the place's tables of each side one conflict, the
        lines between its first table line and its last in it, since only so is each side's tables whole. Before,
        the two did not pair, and the rules on units made a wider conflict."""
        base, table = self.BASE, self.TABLE
        split = "| a | b |\n| --- | --- |\n| r0 | v0 |\n\nSplit.\n\n| a | b |\n| :--- | :--- |\n| r1 | v1 |\n"
        doc = base.replace(table, split)
        self.assertEqual(md2gdoc.merge_b(base, base, doc),
                         (f"Top.\n\n{self.O}{table}=======\n{split}{self.T}\nMid.\n\nEnd.\n", 1))
        two = table + "\nMid.\n\n| c | d |\n| --- | --- |\n| s0 | u0 |\n| s1 | u1 |\n"
        joined = "| a | b |\n| --- | --- |\n| r0 | v0 |\n| r1 | v1 |\n| s0 | u0 |\n| s1 | u1 |\n"
        self.assertEqual(md2gdoc.merge_b(two + "\nEnd.\n", two + "\nEnd.\n", joined + "\nEnd.\n"),
                         (f"{self.O}{two}=======\n{joined}{self.T}\nEnd.\n", 1))
        for b, d in ((base, doc), (two + "\nEnd.\n", joined + "\nEnd.\n")):
            for mine in (b, b.replace("End.", "End F.")):
                with self.subTest(doc=d, mine=mine):
                    self.assertIsNone(merge_fault(b, mine, d))

    def test_pull_on_a_stop_keeps_a_cell_the_carry_takes_out(self):
        """Item 5, the reviewer's seed 1 #1139, the gap the fifteenth repair pinned: the carry stops one stretch and
        carries the delete of r02, whose cell `a b` is past the last column; `pull` wrote the carry's marked text,
        the row gone from the file outside the markers, said nowhere. Now `pull` goes as `sync` does
        (`_with_stops`): exit 2, each table of the rule whole on a file's side (`atomic_fault`)."""
        base = ("Para 0 text.\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n| r01 | v01 |\n| r02 | v02 | a b |\n"
                "| r03 | v03 |\n\nPara 1 text.\n\n| h1a | h1b |\n| --- | --- |\n| r10 | v10 |\n| r11 | v11 | ✓ |\n"
                "| r12 | v12 |\n| r13 | v13 | x |\n\nEnd.\n")
        doc = base.replace("| r02 | v02 | a b |\n", "").replace("v13", "w13").replace("\nEnd.", "Added D. D\nEnd.")
        with self.assertRaises(md2gdoc.Conflict):
            md2gdoc.carry_checked(base, self.shown(base), self.shown(doc))
        for verb in ("sync", "pull"):
            self.put(base, state_b(base, self.shown(base)))
            code, _, _ = self.run_cmd(ExportDrive(self.shown(doc)), verb)
            text = self.md.read_text(encoding="utf-8")
            self.assertEqual((verb, code, atomic_fault(text, base, base, doc, doc_changed(base, doc, self.shown),
                                                       code, self.shown(doc), self.shown)),
                             (verb, md2gdoc.EXIT_CONFLICT, None))

    def test_a_seeded_both_sides_hidden_cell_fuzz(self):
        """Item 2's class of the seeded fuzz (`hidden_cell_both_inputs`): the file edits elsewhere or in the same
        table, the Doc as `hidden_cell_inputs`, splits and joins among it; 400 trials of seed 3, and with
        MD2GDOC_ROUNDTRIP_ALL 4,000 of seeds 3 and 4: each held by THE ORACLE of the atomic rule (`atomic_trial`, the
        eighteenth repair) through `merge_b` and `sync`, the carry's known gaps in the files written (`written_fault`)
        counted by name and held."""
        inputs = [x for s in ((3, 4) if EVERYTHING else (3,)) for x in hidden_cell_both_inputs(s, 2000 if EVERYTHING
                                                                                                 else 400)]
        self.assertGreater(len(inputs), 3000 if EVERYTHING else 300)
        conflicts, gaps = 0, collections.Counter()
        for k, (base, mine, doc) in enumerate(inputs):
            faults, stops, _, n = atomic_trial(self, base, mine, doc, ("sync",), self.shown)
            conflicts += n > 0
            gaps.update(stops)
            self.assertEqual((k, faults), (k, []))
        self.assertGreater(conflicts, len(inputs) // 20)  # the inputs do change tables of the rule: not idle
        self.assertEqual(dict(gaps), self.GAPS_ALL if EVERYTHING else self.GAPS)  # `written_fault`'s, held

class SeventeenthRepair(_Folder):
    """PT-066 step 3, release B part 2a, the seventeenth repair: inputs for the plants that survived it, and its fuzz
    of whole tables deleted and rows swapped. Its tests that held rows followed through the Doc's changes, a row
    followed within its own table, the last check of every cell (`_cells_missing`), the fallback of
    `_hidden_beside` and its read back, a table's place holding its own rows, a table joined whose rows moved, are
    gone with that code: since the eighteenth repair each such table is THE ATOMIC RULE's (`EighteenthRepair`)."""

    H1, H2 = "| h0a | h0b |\n| --- | --- |\n", "| h2a | h2b |\n| --- | --- |\n"
    O, T = f"<<<<<<< {md2gdoc.OURS}\n", f">>>>>>> {md2gdoc.THEIRS}\n"

    def shown(self, text: str) -> str:
        return FifteenthRepair.shown(self, text)

    def test_a_stop_whose_carried_stretch_loses_a_cell(self):
        """Item 3, plant x4: `sync`, the file unchanged, on a carry's stop whose carried stretches take out a cell
        past a last column goes as with the file changed (`_with_stops`); the reviewer's seed 1 #1139, `_cuts` made
        to say no cut. Read as clean, the file lost the row outside the markers. Since the eighteenth repair, whether
        the Doc changed a table of THE ATOMIC RULE (`_atomic_changed`); since the nineteenth every stop goes so, and
        `_cuts` is gone."""
        base = ("Para 0 text.\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n| r01 | v01 |\n| r02 | v02 | a b |\n"
                "| r03 | v03 |\n\nPara 1 text.\n\n| h1a | h1b |\n| --- | --- |\n| r10 | v10 |\n| r11 | v11 | ✓ |\n"
                "| r12 | v12 |\n| r13 | v13 | x |\n\nEnd.\n")
        doc = base.replace("| r02 | v02 | a b |\n", "").replace("v13", "w13").replace("\nEnd.", "Added D. D\nEnd.")
        self.put(base, state_b(base, self.shown(base)))
        code, _, _ = self.run_cmd(ExportDrive(self.shown(doc)), "sync")
        text = self.md.read_text(encoding="utf-8")
        self.assertEqual((code, atomic_fault(text, base, base, doc, doc_changed(base, doc, self.shown), code,
                                             self.shown(doc), self.shown)), (md2gdoc.EXIT_CONFLICT, None))

    def test_a_place_of_two_tables_one_losing(self):
        """Item 3, plant p3n: the Doc deletes r1, whose cell is past the last column, and writes the paragraph and
        the second table's header anew, one change of the Doc's diff from r1 to that header. Since the eighteenth
        repair THE ATOMIC RULE takes that change whole into the first table's conflict, the second table with it,
        each side its own lines there (the rule's construction: the changes that touch a table of the rule are its
        one place)."""
        base = "Top.\n\n| a | b |\n| --- | --- |\n| r0 | v0 |\n| r1 | v1 | x |\n\nMid.\n\n| c | d |\n| --- | --- |\n" \
            "| s0 | u0 |\n\nEnd.\n"
        doc = base.replace("| r1 | v1 | x |\n", "").replace("Mid.", "Other words.\n\nMore words.") \
            .replace("| c | d |", "| Alpha beta gamma | Delta epsilon zeta |")
        self.assertEqual(md2gdoc.merge_b(base, base, doc), (
            f"Top.\n\n{self.O}{base[6:base.index(chr(10) + chr(10) + 'End.')]}\n=======\n"
            f"{doc[6:doc.index(chr(10) + chr(10) + 'End.')]}\n{self.T}\nEnd.\n", 1))
        self.assertIsNone(merge_fault(base, base, doc))

    def test_the_rules_make_no_other_table_a_conflict(self):
        """Item 3, plant p3: the file edits s1, the Doc renames r0 and deletes the second table, whose s0 holds a
        cell past the last column: the second table a conflict, the first the Doc's."""
        base = "Top.\n\n| a | b |\n| --- | --- |\n| r0 | v0 |\n\nMid.\n\n| c | d |\n| --- | --- |\n" \
            "| s0 | u0 | x |\n| s1 | u1 |\n\nEnd.\n"
        mine = base.replace("| s1 | u1 |", "| s1 | f1 |")
        doc = base.replace("| r0 |", "| R0 |").replace("| c | d |\n| --- | --- |\n| s0 | u0 | x |\n| s1 | u1 |\n\n", "")
        self.assertEqual(md2gdoc.merge_b(base, mine, doc), (
            f"Top.\n\n| a | b |\n| --- | --- |\n| R0 | v0 |\n\nMid.\n\n{self.O}| c | d |\n| --- | --- |\n"
            f"| s0 | u0 | x |\n| s1 | f1 |\n\n=======\n{self.T}End.\n", 1))
        self.assertIsNone(merge_fault(base, mine, doc))

    N = 2000 if EVERYTHING else 400
    GAPS = {STOP_GAPS[0]: 2}  # `written_fault`'s; 10, and 28 of a stop inside a table, till the nineteenth repair
    # 13 till PT-066 plan step 4.2 (`_by_reading`), which moved 19 trials of the 4,000 from a conflict to exit 0 on
    # `sync` and `pull`, each with no fault, none of them among the 400; seed 1 #431 and #986 were a known gap
    GAPS_ALL = {STOP_GAPS[0]: 9}  # 60, and 225, till the nineteenth repair

    def test_a_seeded_hidden_cell_fuzz_of_whole_tables_and_swaps(self):
        """Item 1's class in the fuzz (`hidden_cell_swap_inputs`): two or three tables, the Doc deleting a whole
        table and swapping rows of another, the file unchanged or edited; 400 trials of seed 1, and with
        MD2GDOC_ROUNDTRIP_ALL 2,000 each of seeds 1 and 2: each held by THE ORACLE of the atomic rule
        (`atomic_trial`, the eighteenth repair) through `merge_b`, `sync` and `pull`, the carry's known gaps in the
        files written (`written_fault`) counted by name and held."""
        inputs = [x for s in ((1, 2) if EVERYTHING else (1,)) for x in hidden_cell_swap_inputs(s, self.N)]
        self.assertGreater(len(inputs), self.N * 9 // 10 * (2 if EVERYTHING else 1))
        gaps, conflicts = collections.Counter(), 0
        for k, (base, mine, doc) in enumerate(inputs):
            faults, stops, _, n = atomic_trial(self, base, mine, doc, ("sync", "pull"), self.shown)
            conflicts += n > 0
            gaps.update(stops)
            self.assertEqual((k, faults), (k, []))
        self.assertGreater(conflicts, len(inputs) // 10)  # the inputs do change tables of the rule: not idle
        self.assertEqual(dict(gaps), self.GAPS_ALL if EVERYTHING else self.GAPS)

def bare_text(text: str) -> str:
    """A text with each table row's cells past its header's last column taken out (`_cells`), read by the lines
    alone: the same text with no cell the atomic rule holds, for O3's last part."""
    out, head = [], None
    for x in text.split("\n"):
        if not x.lstrip().startswith("|"):
            head = None
        elif head is None:
            head = _cells(x)
        elif _cells(x) > head:
            x = "|".join(re.split(r"(?<!\\)\|", x)[:head + 1]) + "|"
        out.append(x)
    return "\n".join(out)


def atomic_trial(folder: "_Folder", base: str, mine: str, doc: str, verbs: tuple, shown) -> tuple:
    """One trial of a hidden-cell fuzz under THE ORACLE of the atomic rule (the eighteenth repair): `merge_b` held by
    `atomic_fault` and `merge_fault`; each command of `verbs` on the Doc as Google exports it (`shown`), `pull` only
    on a file unchanged, as it refuses a changed one, its file written held by `atomic_fault` and `written_fault`; and
    O3's last part: the file unchanged and the Doc touching no table of the rule (by the generator, `doc_changed`),
    `merge_b` makes no conflict, and a command ends in one only where it does on the same texts with no such cell
    (`bare_text`). Returns (the faults, as (where, fault), the known gaps by name, the exits by command, and the
    conflicts of `merge_b`)."""
    faults, gaps, codes = [], collections.Counter(), {}
    held = {t[0] for t in hidden_tables(mine)}
    got, n = md2gdoc.merge_b(base, mine, doc)
    changed = doc_changed(base, doc)
    faults.append(("merge_b", atomic_fault(got, base, mine, doc, changed, n) or merge_fault(base, mine, doc)))
    if mine == base and n and not changed & held:
        faults.append(("merge_b", "O3: the file unchanged, the Doc touching no table of the rule, a conflict"))
    snapshot, export = shown(base), shown(doc)
    changed = doc_changed(base, doc, shown)
    for verb in verbs:
        if verb == "pull" and mine != base:
            continue
        folder.put(mine, state_b(base, snapshot))
        drive = ExportDrive(export)
        code, _, err = folder.sync_written(drive) if verb == "sync" else folder.run_cmd(drive, verb)
        text = folder.md.read_text(encoding="utf-8")
        codes[verb] = code
        if code not in (md2gdoc.EXIT_OK, md2gdoc.EXIT_CONFLICT):
            faults.append((verb, f"exit {code}: {err}"))
            continue
        written, stops = written_fault(code, text, base, mine, doc, snapshot, export)
        gaps.update(stops or ())
        faults.append((verb, atomic_fault(text, base, mine, doc, changed, code, export, shown) or written or
                       whole_fault(code, text, base, mine, doc)))
        if mine == base and code == md2gdoc.EXIT_CONFLICT and not changed & held:
            folder.put(bare_text(mine), state_b(bare_text(base), snapshot))
            if folder.run_cmd(ExportDrive(export), verb)[0] != code:
                faults.append((verb, "O3: the file unchanged, the Doc touching no table of the rule, a conflict"))
    return [(w, str(f)) for w, f in faults if f], gaps, codes, n


class EighteenthRepair(_Folder):
    """PT-066 step 3, release B part 2a, the eighteenth repair: THE ATOMIC RULE in place of following rows through
    the Doc's changes (passes 12 to 17). A table of the file's that holds a cell past its last column is one place
    (`md2gdoc._atomic`): the Doc left it as the base has it, the file's table stands, byte for byte; the Doc changed it
    in any way, it is one conflict, the file's whole table against what the Doc holds there, the file changed or not,
    never the carry's writing of it (`md2gdoc._carry_b`) and never a merge inside it; `pull --force` takes the Doc's
    side. Findings a to d of the confirmation of pass 17, each with its input, then the rule case by case, each held
    by THE ORACLE O1 to O3 (`atomic_fault`), independent of all matching, through `merge_b`, `sync`, `pull` and
    `pull --force`; finding e, `cut_fault` and `written_fault` reading each unit's lines, with its own inputs."""

    O, T = f"<<<<<<< {md2gdoc.OURS}\n", f">>>>>>> {md2gdoc.THEIRS}\n"

    def shown(self, text: str) -> str:
        return FifteenthRepair.shown(self, text)

    def faults(self, base: str, mine: str, doc: str) -> list:
        """The rule held on one input (`atomic_trial`, by `sync` and `pull`), and `pull --force`: exit 0, each row of
        a table the Doc changed in the file as the Doc shows it, the Doc's side taken. As [(where, fault)], empty when
        all hold."""
        out = atomic_trial(self, base, mine, doc, ("sync", "pull"), self.shown)[0]
        self.put(mine, state_b(base, self.shown(base)))
        code, _, err = self.run_cmd(ExportDrive(self.shown(doc)), "pull", "--force")
        changed = doc_changed(base, doc, self.shown)
        rows = {x for u in _runs(self.shown(doc)) if u[0] in changed for x in u if not _delimiter(x)}
        if code or not rows <= set(self.shown(self.md.read_text(encoding="utf-8")).split("\n")):
            out.append(("pull --force", f"exit {code}, the Doc's rows not all taken: {err}"))
        return out

    SWAP = ("Para 0 text.\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 | x | y |\n| r01 | v01 |\n| r02 | v02 |\n"
            "| r03 | v03 |\n\nEnd.\n")

    def test_finding_a_the_row_that_holds_the_cell_swapped(self):
        """Finding a, the confirmation's swapcell.py, about 1% of swap inputs: the Doc swaps the first and the last
        row of a table whose first row holds the cells `x | y`. `sync` and `pull` wrote the cells onto the other
        row, exit 0, as the carry pairs rows by place. Now the carry reads the table bare (`md2gdoc._bare`) and puts
        back only a table the Doc left (`md2gdoc._cells_back`): the table is a conflict, the file's whole table on its
        file's side, and no row `| r03 | v03 | x | y |` anywhere."""
        base = self.SWAP
        doc = base.replace("| r00 | v00 | x | y |\n| r01 | v01 |\n| r02 | v02 |\n| r03 | v03 |",
                           "| r03 | v03 |\n| r01 | v01 |\n| r02 | v02 |\n| r00 | v00 | x | y |")
        for mine in (base, base.replace("End.", "Added F.\n\nEnd.")):
            with self.subTest(mine=mine):
                self.assertEqual(self.faults(base, mine, doc), [])
                for verb in ("sync", "pull") if mine == base else ("sync",):
                    self.put(mine, state_b(base, self.shown(base)))
                    code, _, _ = self.run_cmd(ExportDrive(self.shown(doc)), verb)
                    text = self.md.read_text(encoding="utf-8")
                    self.assertEqual((verb, code, "| r03 | v03 | x | y |" in text, answered(text, 1)),
                                     (verb, md2gdoc.EXIT_CONFLICT, False, mine))

    def test_finding_b_a_row_in_two_tables(self):
        """Finding b, the confirmation's dup.py: two tables hold the row `| r | v | x |`; the Doc deletes the first
        table and moves the row last in the second. The paragraph `Mid.` between them stood twice on the file's side
        at exit 2. Each table is its own conflict now, `Mid.` once on each side, the file changed or not."""
        def table(t: int, rows: list) -> str:
            return f"| h{t}a | h{t}b |\n| --- | --- |\n" + "".join(r + "\n" for r in rows)
        a, b = ["| r | v | x |", "| s | u |", "| s2 | u2 | k |"], ["| r | v | x |", "| t | w |", "| t2 | w2 | k |"]
        base = f"Top.\n\n{table(0, a)}\nMid.\n\n{table(1, b)}\nEnd.\n"
        doc = f"Top.\n\nMid.\n\n{table(1, b[1:] + b[:1])}\nEnd.\n"
        for mine in (base, base.replace("End.", "End F.")):
            with self.subTest(mine=mine):
                self.assertEqual(self.faults(base, mine, doc), [])
                got, n = md2gdoc.merge_b(base, mine, doc)
                self.assertEqual((n, answered(got, 1).count("Mid."), answered(got, 2).count("Mid.")), (2, 1, 1))
                self.put(mine, state_b(base, self.shown(base)))
                code, _, _ = self.run_cmd(ExportDrive(self.shown(doc)), "sync")
                text = self.md.read_text(encoding="utf-8")
                self.assertEqual((code, answered(text, 1), answered(text, 1).count("Mid.")),
                                 (md2gdoc.EXIT_CONFLICT, mine, 1))

    def test_finding_c_each_table_its_own_conflict(self):
        """Finding c, `hidden_cell_swap_inputs`' seed 103 #978, the file unchanged: the Doc moves R10, its cell kept,
        out of the second table into the first, swaps rows there and deletes the second table with `Para 1 text.`.
        The old merge called it a false conflict and made the two tables and the paragraph one conflict; by the rule
        the Doc changed both tables, so each is a conflict, and the paragraph the Doc deleted with the second goes
        with it. And O3's last part: a change of the Doc's beside a table of the rule, which leaves it as it was, a
        paragraph above it deleted or edited, is no conflict, through `merge_b` and `sync`."""
        base = ("Para 0 text.\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 | a b |\n| r01 | v01 | x |\n\n"
                "Para 1 text.\n\n| h1a | h1b |\n| --- | --- |\n| r10 | v10 | done |\n\nEnd.\n")
        doc = ("Para 0 text.\n\n| h0a | h0b |\n| --- | --- |\n| R10 | v10 | done |\n| r01 | v01 | x |\n"
               "| r00 | v00 | a b |\n\nEnd.\n")
        self.assertEqual(md2gdoc.merge_b(base, base, doc), (
            f"Para 0 text.\n\n{self.O}| h0a | h0b |\n| --- | --- |\n| r00 | v00 | a b |\n| r01 | v01 | x |\n=======\n"
            f"| h0a | h0b |\n| --- | --- |\n| R10 | v10 | done |\n| r01 | v01 | x |\n| r00 | v00 | a b |\n{self.T}\n"
            f"{self.O}Para 1 text.\n\n| h1a | h1b |\n| --- | --- |\n| r10 | v10 | done |\n\n=======\n{self.T}"
            "End.\n", 2))
        self.assertEqual(self.faults(base, base, doc), [])
        for beside in (base.replace("Para 1 text.\n\n", ""), base.replace("Para 1 text.", "Para 1 D.")):
            with self.subTest(beside=beside):
                self.assertEqual(md2gdoc.merge_b(base, base, beside), (beside, 0))
                self.put(base, state_b(base, self.shown(base)))
                self.assertEqual(self.run_cmd(ExportDrive(self.shown(beside)), "sync")[0], md2gdoc.EXIT_OK)
                self.assertEqual(self.md.read_text(encoding="utf-8"), beside)

    def test_finding_d_a_cell_seen_elsewhere_hides_no_loss(self):
        """Finding d: the last check of pass 17 (`_cells_missing`) counted a cell's value on any line, so a third
        table whose visible third column holds `done` and `x` covered the loss of the cells of those values past a
        last column: with the reading of the Doc's changes made to find nothing (`_hidden_dropped`, which a test of
        pass 17 mocked the same way), the Doc's delete of the first table and swap in the second merged at exit 0,
        the first table gone. No such check is left: the rule makes both tables conflicts, the mock of a function
        that is gone changing nothing."""
        three = "| p | q | r |\n| --- | --- | --- |\n| a0 | b0 | done |\n| a1 | b1 | x |\n\n"
        base = (f"| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n| r01 | v01 | done |\n\nPara.\n\n| h2a | h2b |\n"
                f"| --- | --- |\n| r20 | v20 | x |\n| r21 | v21 | done |\n\n{three}End.\n")
        doc = f"Para.\n\n| h2a | h2b |\n| --- | --- |\n| r21 | v21 | done |\n| r20 | v20 | x |\n\n{three}End.\n"
        with mock.patch.object(md2gdoc, "_hidden_dropped", lambda *_: set(), create=True):
            for mine in (base, base.replace("End.", "End F.")):
                with self.subTest(mine=mine):
                    got, n = md2gdoc.merge_b(base, mine, doc)
                    self.assertEqual((n, atomic_fault(got, base, mine, doc, doc_changed(base, doc), n)), (2, None))

    def test_finding_e_units_joined_or_torn(self):
        """Finding e: `cut_fault` and `written_fault` read each line's kinds alone (`_shapes`), so two paragraphs
        joined on a conflict's side, each still a paragraph, passed: the confirmation's plant `sync_join` lived. Each
        line's unit is read too (`_mates`): a line joined to one no text joins it to, or torn from one every text
        holds with it, is a cut. And a cut the carry's own text holds counts as a known gap only where its gap is
        tied: a row read as a paragraph beside a carry's stop inside a table, the plant "written_fault loosened" of
        the confirmation, which took any row cut alike as the carry's, now a fault; since the nineteenth repair no
        gap is tied to a table (`STOP_GAPS`), so that row is a fault wherever it stands."""
        base = "Top.\n\nA one.\nA two.\n\nB two.\n\nEnd.\n"
        mine, doc = base.replace("B two.", "B file."), "Top.\n\nZ doc.\n\nEnd.\n"
        self.put(mine, state_b(base, base))
        code, _, _ = self.run_cmd(ExportDrive(doc), "sync")
        text = self.md.read_text(encoding="utf-8")
        self.assertEqual((code, answered(text, 1), written_fault(code, text, base, mine, doc)),
                         (md2gdoc.EXIT_CONFLICT, mine, (None, None)))
        self.assertIn("A one.\nA two.\n\nB file.\n=======", text)
        joined = text.replace("A two.\n\nB file.", "A two.\nB file.")
        torn = text.replace("A one.\nA two.", "A one.\n\nA two.")
        for planted, how in ((joined, "joined"), (torn, "torn")):
            with self.subTest(how=how):
                self.assertIn(how, str(cut_fault(planted, base, mine, doc)))
                self.assertEqual(getattr(written_fault(code, planted, base, mine, doc)[0], "kind", None), "cut")
        base = "Top.\n\n| a | b |\n| --- | --- |\n| r0 | v0 |\n| r1 | v1 |\n\nEnd.\n"
        stop = md2gdoc.Conflict("a stop")
        stop.marked = f"Top.\n\n| a | b |\n| --- | --- |\n| r1 | v1 |\n\n{self.O}=======\n{self.T}\n| r0 | v0 |\n\n" \
            "End.\n"
        got = f"Top.\n\n| a | b |\n| --- | --- |\n| r0 | v0 |\n\n{self.O}=======\n{self.T}\n| r1 | v1 |\n\nEnd.\n"
        with mock.patch.object(md2gdoc, "_carry_b", side_effect=stop):
            self.assertEqual(getattr(written_fault(md2gdoc.EXIT_CONFLICT, got, base, base, base)[0], "kind", None),
                             "cut")
            # a stop inside a table, its rows apart: no gap is tied to a table since the nineteenth repair
            self.assertEqual(getattr(written_fault(md2gdoc.EXIT_CONFLICT, stop.marked, base, base, base)[0], "kind",
                                     None), "cut")

    def test_a_table_the_doc_left_is_one_place(self):
        """The rule's other half, the confirmation's generator `my_inputs` seed 4 #1348: the file adds a row with a
        cell past the last column to the first table, edits its last row and deletes the list after it, which the
        Doc edits. The Doc left that table, yet its last row's change met the list's conflict and the table was torn,
        its first rows outside the markers and its last inside (`_untorn` stops at a group beside it). The table of
        the rule is one place where the Doc left it too, so it stands whole."""
        base = ("- [ ] item 0\n- [ ] item 0b\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n\n- [ ] item 1\n"
                "- [ ] item 1b\n\n| h1a | h1b |\n| --- | --- |\n| r10 | v10 | x |\n| r11 | v11 |\n\nEnd.\n")
        mine = base.replace("| r00 | v00 |\n\n- [ ] item 1\n- [ ] item 1b\n", "| m14 | file | z4 |\n| r00 | f00 |\n")
        doc = base.replace("- [ ] item 1\n", "- [ ] item 1\nAdded D.\n")
        doc = doc[:doc.index("| h1a")] + "End.\n"
        self.assertEqual(self.faults(base, mine, doc), [])

    def test_pull_reads_a_stop_as_sync_does(self):
        """Found by THE ORACLE's O3 in `hidden_cell_swap_inputs` seed 101 #29, no cell past a last column in it: the
        Doc deletes the first table and swaps two rows of the second; the carry stops, its file's side holding the
        row r13 the carried stretch holds too. `sync` read that marked text against the file (`_cuts`, gone since
        the nineteenth repair) and went by `_with_stops`; `pull` wrote it as it was, r13 twice on the file's side.
        `pull` reads it as `sync` does. Since PT-066 plan step 4.2 a stretch the carry stops where only the Doc
        changed is written from the Doc's reading where it holds nothing only the file holds (`_by_reading`): the
        file's comment in row r13 keeps the stop here; without it the pull writes the Doc's text."""
        plain = ("- [ ] item 0\n- [ ] item 0b\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n\nPara 1 text.\n\n"
                 "| h1a | h1b |\n| --- | --- |\n| r10 | v10 |\n| r11 | v11 |\n| r12 | v12 |\n| r13 | v13 |\n\nEnd.\n")
        doc = plain.replace("| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n\n", "").replace(
            "| r10 | v10 |\n| r11 | v11 |\n| r12 | v12 |\n| r13 | v13 |",
            "| r13 | v13 |\n| r11 | v11 |\n| r12 | v12 |\n| r10 | v10 |").replace("\nEnd.", "\nAdded D.\nEnd.")
        base = plain.replace("| r13 | v13 |", "| r13 <!-- a note --> | v13 |")
        self.assertEqual(self.faults(base, base, doc), [])
        self.put(base, state_b(base, self.shown(base)))
        code, _, _ = self.run_cmd(ExportDrive(self.shown(doc)), "pull")
        self.assertEqual((code, answered(self.md.read_text(encoding="utf-8"), 1)), (md2gdoc.EXIT_CONFLICT, base))
        self.put(plain, state_b(plain, self.shown(plain)))
        code, _, _ = self.run_cmd(ExportDrive(self.shown(doc)), "pull")
        self.assertEqual((code, self.md.read_text(encoding="utf-8")),
                         (md2gdoc.EXIT_OK, doc.replace("Added D.\nEnd.", "Added D. End.")))

    def test_a_table_the_doc_changed_in_a_stop(self):
        """Found by THE ORACLE's O2 in the confirmation's `my_inputs` seed 106 #529: the file adds two rows with cells
        past the last column to the first table and deletes r01; the Doc deletes r01 too, edits `Para 0 text.` and
        writes `Under D.` in place of `Para 1 text.`. The carry stops the stretch from r01 on, so the merge with its
        carried stretches alone (`_with_stops`) saw the table unchanged and left it outside the markers. A table of
        the rule the Doc changed in a stopped stretch makes the whole text one conflict, the file against the Doc's
        side."""
        base = ("Para 0 text.\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n| r01 | v01 |\n\nPara 1 text.\n\n"
                "| h1a | h1b |\n| --- | --- |\n| r10 | v10 |\n| r11 | v11 |\n| r12 | v12 | ✓ |\n\nEnd.\n")
        mine = base.replace("| r00 | v00 |\n| r01 | v01 |", "| m18 | file | z3 |\n| m30 | file | z7 |\n| r00 | v00 |")
        doc = base.replace("Para 0 text.", "Para 0 text. D").replace("| r01 | v01 |\n", "") \
            .replace("Para 1 text.", "Under D.")
        self.assertEqual(self.faults(base, mine, doc), [])
        self.put(mine, state_b(base, self.shown(base)))
        code, _, _ = self.run_cmd(ExportDrive(self.shown(doc)), "sync")
        text = self.md.read_text(encoding="utf-8")
        self.assertEqual((code, answered(text, 1), text.count(self.O)), (md2gdoc.EXIT_CONFLICT, mine, 1))

    def test_a_table_the_carry_reads_unchanged(self):
        """Found by a plant of this repair, `hidden_cell_inputs` seed 102 #849, the file unchanged: the Doc splits the
        first table, a new row above `Split D.` and the old row, its cell kept, below under the header written again,
        and edits the list and `End.`. The carry left the first table's lines as they were, so read by the carry's
        text alone it stood outside the markers; the Doc's own two texts, the snapshot's first table against the
        export's by place, said it changed: its conflict. Since the nineteenth repair the Doc's text is read as F2's
        rule reads it (`md2gdoc._carry_b`): it holds the old table whole, under a table and a paragraph put above it
        with the same header, a blank line between, so the Doc left it and it stands as the file holds it, cell and
        all, beside the Doc's changes, exit 0, as with no cell past the last column (THE ORACLE's O3)."""
        base = ("- [ ] item 0\n- [ ] item 0b\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 | a b |\n\nPara 1 text.\n\n"
                "| h1a | h1b |\n| --- | --- |\n| r10 | v10 |\n\n- [ ] item 2\n- [ ] item 2b\n\n| h2a | h2b |\n"
                "| --- | --- |\n| r20 | v20 |\n\nEnd.\n")
        doc = base.replace("| r00 | v00 | a b |", "| n93 | new |\n\nSplit D.\n\n| h0a | h0b |\n| :--- | :--- |\n"
                                                    "| r00 | v00 | a b |").replace("item 2b", "item 2b D") \
            .replace("\n\n| h2a | h2b |\n| --- | --- |\n| r20 | v20 |\n\nEnd.", "\n\nEnd. D")
        self.assertEqual(self.faults(base, base, doc), [])
        for verb in ("sync", "pull"):
            self.put(base, state_b(base, self.shown(base)))
            code, _, _ = self.run_cmd(ExportDrive(self.shown(doc)), verb)
            text = self.md.read_text(encoding="utf-8")
            self.assertEqual((verb, code, "| h0a | h0b |\n| --- | --- |\n| r00 | v00 | a b |\n" in text),
                             (verb, md2gdoc.EXIT_OK, True))

    @staticmethod
    def case(tables: int, same: bool = False) -> str:
        """A text of the rule's cases: `tables` tables, the row r?1 of each with the cell `x` past its last column,
        and with `same`, the row `| same | row | z |` in the first two."""
        out = ["Top."]
        for t in range(tables):
            rows = [f"| r{t}0 | v{t}0 |", f"| r{t}1 | v{t}1 | x |", f"| r{t}2 | v{t}2 |"]
            out.append("\n".join([f"| h{t}a | h{t}b |", "| --- | --- |"] + rows + (["| same | row | z |"] if same and
                                                                                     t < 2 else [])))
            out.append(f"Mid {t}.")
        return "\n\n".join(out[:-1] + ["End."]) + "\n"

    def test_the_rule_case_by_case(self):
        """The rule's cases on the first table, one to three tables, the second's sharing a row with the first in
        one text: the Doc leaves it (it edits `Top.`), edits a row with no cell past the last column, edits the row
        with it, swaps two rows, deletes the table, adds a row, moves a row to the next table; the file unchanged,
        changed elsewhere, or changed in that table. Left, no conflict for it, the file's table byte for byte;
        changed, its conflict; and THE ORACLE on each through `merge_b`, `sync`, `pull` and `pull --force`."""
        for tables, same in ((1, False), (2, False), (3, False), (2, True)):
            base = self.case(tables, same)
            row0, row1 = "| r00 | v00 |", "| r01 | v01 | x |"
            edits = {"left": base.replace("Top.", "Top D."), "edits a row": base.replace(row0, "| r00 | w00 |"),
                     "edits the row with the cell": base.replace(row1, "| r01 | w01 | x |"),
                     "swaps two rows": base.replace(f"{row0}\n{row1}", f"{row1}\n{row0}"),
                     "deletes the table": base.replace(base[base.index("| h0a"):base.index("Mid 0.")], "")
                     if tables > 1 else base.replace(base[base.index("| h0a"):base.index("End.")], ""),
                     "adds a row": base.replace("| r02 | v02 |", "| r02 | v02 |\n| n0 | new |")}
            if tables > 1:
                edits["moves a row to the next table"] = base.replace(f"{row0}\n", "").replace(
                    "| r12 | v12 |", f"| r12 | v12 |\n{row0}")
            for name, doc in edits.items():
                for mine in (base, base.replace("End.", "End F."), base.replace("| r02 | v02 |", "| r02 | f02 |")):
                    with self.subTest(tables=tables, same=same, doc=name, mine=mine[-10:]):
                        self.assertEqual(self.faults(base, mine, doc), [])
                        got, n = md2gdoc.merge_b(base, mine, doc)
                        table = mine[mine.index("| h0a"):mine.index("\n\n", mine.index("| h0a"))]
                        self.assertEqual((n > 0, table in answered(got, 1), (table + "\n") in got.split(self.O)[0]),
                                         (name != "left", True, name == "left"))


class NineteenthRepair(_Folder):
    """PT-066 step 3, release B part 2a, the nineteenth repair: how a carry's stop is written to the file, made safe
    by construction (`md2gdoc._with_stops`): the stop's blocks are put in on the two views of the merge of the file
    with the carried stretches, so taking the file's side of every block gives that merge's file's view (S1); the
    text is held to S1 and S2 (`md2gdoc._write_fault`) before it is written, and where it fails each block is taken
    to whole units and wider (S3), last one conflict of the whole text. Findings F1 to F5 of the confirmation of the
    eighteenth repair, each with its input and failing on the code before it, held by the test's own oracle of S1 and
    S2 (`whole_fault`), which every command fuzz now also runs."""

    O, T = f"<<<<<<< {md2gdoc.OURS}\n", f">>>>>>> {md2gdoc.THEIRS}"

    def shown(self, text: str) -> str:
        return FifteenthRepair.shown(self, text)

    def written(self, base: str, mine: str, doc: str, verb: str = "sync") -> tuple:
        """`verb` on the Doc as Google exports it: its exit, the file written, the places it names, and the oracles'
        faults (`whole_fault`, `written_fault`, and THE ORACLE of the atomic rule)."""
        self.put(mine, state_b(base, self.shown(base)))
        drive = ExportDrive(self.shown(doc))
        code, _, err = self.sync_written(drive) if verb == "sync" else self.run_cmd(drive, verb)
        text = self.md.read_text(encoding="utf-8")
        places = re.search(r"conflict: (\d+) place", err)
        faults = [f for f in (whole_fault(code, text, base, mine, doc),
                              written_fault(code, text, base, mine, doc, self.shown(base), self.shown(doc))[0],
                              atomic_fault(text, base, mine, doc, doc_changed(base, doc, self.shown), code,
                                           self.shown(doc), self.shown)) if f]
        return code, text, int(places.group(1)) if places else 0, faults

    def test_f3_the_file_s_lines_kept_and_a_row_kept_in_its_table(self):
        """F3, `hidden_cell_swap_inputs(106)` #857, no cell past a last column in it: the file adds `| m65 | tail |`
        to the first table; the Doc deletes that table, puts `Added D.` against `Para 1 text.`, swaps the second
        table's rows and edits `End.`. The carry stops inside the second table; its blocks, placed by a diff of the
        merge's text with its own conflict in it, met, and the merge of the marked text it fell back on
        (`_marked_merge`, which reads no unit) made the file's row against the Doc's delete of its table: the row
        stood outside the markers under `- [ ] item 0b`, read as an item, and the table's header and r00 were in
        neither side. Now the first table is the merge's conflict, whole, the second the stop's, whole on both
        sides, and S1 and S2 hold."""
        base = ("- [ ] item 0\n- [ ] item 0b\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n\nPara 1 text.\n\n"
                "| h1a | h1b |\n| --- | --- |\n| r10 | v10 |\n| r11 | v11 |\n\nEnd.\n")
        mine = base.replace("| r00 | v00 |\n", "| r00 | v00 |\n| m65 | tail |\n")
        doc = ("- [ ] item 0\n- [ ] item 0b\n\nAdded D.\nPara 1 text.\n\n| h1a | h1b |\n| --- | --- |\n| r11 | v11 |\n"
               "| r10 | v10 |\n\nEnd. D D\n")
        code, text, places, faults = self.written(base, mine, doc)
        self.assertEqual((code, places, text.count(self.O), faults), (md2gdoc.EXIT_CONFLICT, 2, 2, []))
        self.assertEqual(text, (
            f"- [ ] item 0\n- [ ] item 0b\n\n{self.O}| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n| m65 | tail |\n"
            f"=======\n{self.T}\n\nAdded D. Para 1 text.\n\n{self.O}| h1a | h1b |\n| --- | --- |\n| r10 | v10 |\n"
            f"| r11 | v11 |\n\nEnd.\n=======\n| h1a | h1b |\n| --- | --- |\n| r11 | v11 |\n| r10 | v10 |\n\n"
            f"End. D D\n{self.T}: {md2gdoc.UNCHECKED_STEP}\n"))

    def test_a_stop_and_a_conflict_of_the_merge_at_one_place(self):
        """`hidden_cell_swap_inputs(101)`: the file deletes r00 and adds rows and `Added F.` further on; the Doc
        swaps r01 and r02 and glues `Added D. D` under the table, a stop (the Doc changed what kind of block the unit
        is), and puts `Added D.` against `Para 0 text.`. The merge of the file with the carried stretches makes the
        table, whose r02 holds a cell past its last column, its conflict, at the stop's place: the two are one block,
        the merge's file's view on its file's side, the Doc's lines of the stretch on its Doc's side (`_placed`,
        which takes a conflict of the merge into a block whose stretch it meets), never the last resort."""
        base = ("Para 0 text.\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n| r01 | v01 |\n| r02 | v02 | x | y |\n"
                "\n- [ ] item 1\n- [ ] item 1b\n\n| h1a | h1b |\n| --- | --- |\n| r10 | v10 | x | y |\n"
                "| r11 | v11 | done |\n| r12 | v12 | done |\n\nEnd.\n")
        mine = base.replace("| r00 | v00 |\n", "").replace("| r12 | v12 | done |\n\nEnd.",
                                                           "| r12 | v12 | done |\n| m88 | tail |\n\nAdded F.\n\nEnd.")
        doc = base.replace("Para 0 text.", "Added D.\nPara 0 text.").replace(
            "| r01 | v01 |\n| r02 | v02 | x | y |\n\n- [ ]",
            "| r02 | v02 | x | y |\n| r01 | v01 |\n\nAdded D. D\n- [ ]")
        code, text, places, faults = self.written(base, mine, doc)
        self.assertEqual((code, places, faults), (md2gdoc.EXIT_CONFLICT, 1, []))
        self.assertEqual(text, (
            f"Added D. Para 0 text.\n\n{self.O}| h0a | h0b |\n| --- | --- |\n| r01 | v01 |\n| r02 | v02 | x | y |\n"
            f"=======\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n| r02 | v02 |\n| r01 | v01 |\n\nAdded D. D\n"
            f"{self.T}: the Doc changed what kind of block the unit is\n\n{mine[mine.index('- [ ] item 1'):]}"))

    def test_f4_a_row_of_the_doc_s_side_in_its_table(self):
        """F4, `my_inputs` seed 1 #1853, about 10 in 19,000 `sync` runs: the file deletes r20, the Doc renames it
        `R20` and puts `Added D.` against `End.`. The carry's block began inside the table, after its header, so the
        Doc's side held `| R20 | v20 |` apart from its table, a paragraph. The block is taken to the whole table on
        both sides (S2)."""
        base = ("Para 0 text.\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n| r01 | v01 |\n\n- [ ] item 1\n"
                "- [ ] item 1b\n\n| h1a | h1b |\n| --- | --- |\n| r10 | v10 |\n| r11 | v11 |\n\nPara 2 text.\n\n"
                "| h2a | h2b |\n| --- | --- |\n| r20 | v20 |\n\nEnd.\n")
        mine = base.replace("| r20 | v20 |\n", "")
        doc = base.replace("| r20 | v20 |", "| R20 | v20 |").replace("\nEnd.", "\nAdded D.\nEnd.")
        code, text, places, faults = self.written(base, mine, doc)
        self.assertEqual((code, places, faults), (md2gdoc.EXIT_CONFLICT, 1, []))
        self.assertIn(f"{self.O}| h2a | h2b |\n| --- | --- |\n\nEnd.\n=======\n| h2a | h2b |\n| --- | --- |\n"
                      f"| R20 | v20 |\n\nAdded D. End.\n{self.T}", text)

    def test_f1_a_change_beside_a_table_of_the_rule(self):
        """F1: the file adds `| r1 | v1 |` to a table whose r0 holds a cell past its last column; the Doc puts
        `New.` above the table, a blank line between. The group of the atomic rule took in every group inside its
        stretch, the Doc's line put in at its edge too, and made it a conflict (F6: that clause took in nothing
        else); a list item glued under the table, which reads apart from it, made one too. A change of the Doc's
        beside the table that leaves it reading as it did, a blank line between or a line read apart from it
        (`_reads_apart`), is no change of it: both changes made. A line the Doc glues to it so that it reads
        otherwise, a paragraph under it read as a row, the table under a list item, is a change: the conflict."""
        base = "Top.\n\n| a | b |\n| --- | --- |\n| r0 | v0 | x |\n"
        mine = base + "| r1 | v1 |\n"
        for before, after in (("Top.\n\nNew.\n\n", ""), ("Top.\n\n- item\n\n", ""), ("Top.\n- item\n\n", ""),
                              ("Top.\n\n", "\nNew.\n"), ("Top.\n\n", "- item\n"), ("Top.\n\nNew.\n", "")):
            doc, want = before + base[6:] + after, before + mine[6:] + after
            with self.subTest(doc=doc):
                self.assertEqual(md2gdoc.merge_b(base, mine, doc), (want, 0))
                self.assertIsNone(merge_fault(base, mine, doc))
                code, text, _, faults = self.written(base, mine, doc)  # the carry writes the Doc's unit its own way
                self.assertEqual((code, faults, mine[6:] in text), (0, [], True))
        for doc in ("Top.\n\n- item\n" + base[6:], base + "New.\n"):
            with self.subTest(doc=doc):
                got, n = md2gdoc.merge_b(base, mine, doc)
                self.assertEqual((n, mine[6:].rstrip("\n") in answered(got, 1)), (1, True))

    def test_f2_a_delete_of_another_table_with_the_same_header(self):
        """F2, the confirmation's price.py seed 603 #3413: the file unchanged; the Doc deletes the second of three
        tables with one header, the third holding a cell past its last column. The diff lines the delete up from
        r10 into the third table, so the atomic rule saw that table changed: a conflict, through `merge_b`, `sync`
        and `pull`, and `sync` said 2 places and wrote one block. The third table stands whole in the Doc's text as
        often as in the base, so the Doc left it, and the delete is put where it gives the same text and changes
        no table of the rule (`_slid_off`): `merge_b` gives the Doc's text, exit 0. `sync` and `pull` meet the
        carry's own stop first, which reads the delete so too (`KnownGapCarry`), and name the one place they
        write."""
        table = "| h | h |\n| --- | --- |\n"
        base = (f"P0 zeta eps.\n\n{table}| r00 | v001 |\n\n{table}| r10 | v101 |\n\n{table}| r20 | v201 |\n"
                "| r21 | v211 |\n| r22 | v221 | ✓ |\n")
        doc = base.replace(f"{table}| r10 | v101 |\n\n", "")
        self.assertEqual(md2gdoc.merge_b(base, base, doc), (doc, 0))
        self.assertIsNone(merge_fault(base, base, doc))
        for verb in ("sync", "pull"):
            code, text, places, faults = self.written(base, base, doc, verb)
            self.assertEqual((verb, code, places, text.count(self.O), faults), (verb, md2gdoc.EXIT_CONFLICT, 1, 1, []))

    def test_the_places_named_are_the_blocks_written(self):
        """F2's count: `sync` named the merge's conflicts and the carry's stopped stretches added, 2 places for one
        block written. The places named are the blocks the file holds, through `sync` and `pull`."""
        base = ("Para 0 text.\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n| r01 | v01 | done |\n\n- [ ] item 1\n"
                "- [ ] item 1b\n\n| h1a | h1b |\n| --- | --- |\n| r10 | v10 |\n| r11 | v11 |\n\nEnd.\n")
        doc = base.replace("| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n| r01 | v01 | done |\n\n", "") \
            .replace("item 1b", "item 1b D").replace("| r10 | v10 |\n| r11 | v11 |", "| r11 | v11 |\n| r10 | v10 |")
        for mine, verbs in ((base, ("sync", "pull")), (base.replace("End.", "End. F"), ("sync",))):
            for verb in verbs:
                with self.subTest(mine=mine[-8:], verb=verb):
                    code, text, places, faults = self.written(base, mine, doc, verb)
                    self.assertEqual((code, places, faults), (md2gdoc.EXIT_CONFLICT, text.count(self.O), []))

    def test_f5_a_paragraph_the_doc_glued_to_a_table(self):
        """F5: the Doc's export holds `End.` glued to a table's last row, which reads it as a row. With a cell past
        the last column `merge_b` makes the table and `End.` one conflict (the atomic rule); `sync` wrote the carry's
        stop of `End.` alone, the table outside the markers, and the Doc's side `End.` a paragraph. The Doc's own
        text reads `End.` in the table, so the block stands inside a table of the Doc's (S2) and is taken to it: the
        table inside the markers on both sides, as `merge_b` has it. With no such cell `merge_b` merges, the Doc's
        `End.` in its table, and the carry stops (the Doc changed what kind of block `End.` is); its block too holds
        the table on both sides."""
        for rows in ("| r0 | v0 |\n| r1 | v1 | x |\n", "| r0 | v0 |\n"):
            base = f"Top.\n\n| a | b |\n| --- | --- |\n{rows}\nEnd.\n"
            mine, doc = base.replace("Top.", "Top F."), f"Top.\n\n| a | b |\n| --- | --- |\n{rows}End.\n"
            with self.subTest(rows=rows):
                got, n = md2gdoc.merge_b(base, mine, doc)
                self.assertEqual((n, "| r0 | v0 |" in got.split(self.O)[0]), (0, True) if rows == "| r0 | v0 |\n"
                                 else (1, False))
                code, text, places, faults = self.written(base, mine, doc)
                self.assertEqual((code, "| r0 | v0 |" in text.split(self.O)[0], "| r0 | v0 |" in answered(text, 2),
                                  faults), (md2gdoc.EXIT_CONFLICT, False, True, []))

    def test_what_was_a_stop_inside_a_table(self):
        """The inputs of `KnownGapStopInATable`, gone: the gaps of a stop's Doc's side reading rows as a paragraph,
        of a stop's markers inside a table, and of an item left loose after a table, no longer occur in any fuzz.
        Each is a conflict whose sides hold whole tables, S1 and S2 hold, and no gap is read: where the carry's own
        writing of the Doc's side breaks S2, the Doc's side is the Doc's text (`_last_resort`)."""
        cases = (
            ("Top.\n\n| a | b |\n| --- | --- |\n| r0 | v0 |\n\n- [ ] item 1\n\n| c | d |\n| --- | --- |\n"
             "| s0 | u0 | x |\n| s1 | u1 |\n\nEnd.\n", None,
             "Top.\n\n| a | b |\n| --- | --- |\n| r0 | v0 |\n| s0 | u0 | x |\n| s1 | u1 |\n\nEnd.\n"),
            ("- [ ] item 0\n\n| a | b |\n| --- | --- |\n| r0 | v0 |\n| r1 | v1 | done |\n| r2 | v2 | x |\n"
             "| r3 | v3 |\n\nMid.\n\n| c | d |\n| --- | --- |\n| s0 | u0 |\n\nEnd.\n", None,
             "- [ ] item 0 D\n\n| a | b |\n| --- | --- |\n| r2 | v2 | x |\n| r0 | v0 |\n| r1 | v1 | done |\n"
             "| r3 | v3 |\n| s0 | u0 |\n\nAdded D.\nEnd.\n"),
            ("Para 0 text.\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n| r01 | v01 | done |\n\n- [ ] item 1\n"
             "- [ ] item 1b\n\n| h1a | h1b |\n| --- | --- |\n| r10 | v10 |\n| r11 | v11 |\n\nEnd.\n",
             "| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n| r01 | v01 | done |\n\n| h1a | h1b |\n| --- | --- |\n"
             "| r10 | v10 |\n| r11 | v11 |\n\nAfter F.\n\nEnd.\n",
             "Para 0 text.\n\n- [ ] item 1\n- [ ] item 1b D\n\n| h1a | h1b |\n| --- | --- |\n| r11 | v11 |\n"
             "| r10 | v10 |\n\nAdded D.\nEnd.\n"),
            ("- [ ] item 0\n- [ ] item 0b\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n\n- [ ] item 1\n"
             "- [ ] item 1b\n\n| h1a | h1b |\n| --- | --- |\n| r10 | v10 |\n| r11 | v11 |\n| r12 | v12 | done |\n\n"
             "End.\n", "- [ ] item 0\n- [ ] item 0b\n\n| h0a | h0b |\n| --- | --- |\n\n- [ ] item 1\n- [ ] item 1b\n\n"
             "| h1a | h1b |\n| --- | --- |\n| r10 | v10 |\n| r11 | v11 |\n| r12 | v12 | done |\n\nEnd. F\n",
             "- [ ] item 0\n- [ ] item 0b\n\n| h0a | h0b |\n| --- | --- |\n| r00 | v00 |\n\n- [ ] item 1b\n\n"
             "| h1a | h1b |\n| --- | --- |\n| r12 | v12 | done |\n| r11 | v11 |\n| r10 | v10 |\n\nAdded D.\nEnd.\n"))
        for base, mine, doc in cases:
            for verb in ("sync", "pull") if mine is None else ("sync",):
                with self.subTest(base=base[:12], verb=verb):
                    code, text, places, faults = self.written(base, mine or base, doc, verb)
                    self.assertEqual((code, places, faults), (md2gdoc.EXIT_CONFLICT, text.count(self.O), []))
                    self.assertFalse(any(written_fault(code, text, base, mine or base, doc, self.shown(base),
                                                       self.shown(doc))))


class TwentiethRepair(_Folder):
    """PT-066 step 3, release B part 2a, the twentieth repair: the last findings of the confirmation of the
    nineteenth: S1 of `_write_fault` pinned alone; `_conflict_b` holds the text it writes to the merge's file's view,
    not to itself; and `_last_resort`'s text against the Doc's own text, where both fail S2, holds S1. A join of the
    Doc's met by a file's line put in between its lines is a known gap (`KnownGapJoinDoubled`)."""

    O, T = NineteenthRepair.O, NineteenthRepair.T

    def shown(self, text: str) -> str:
        return FifteenthRepair.shown(self, text)

    def test_s1_a_line_of_the_file_missing_from_the_file_s_side(self):
        """S1 alone: a written text whose file's side lacks one line of the file is a fault, though S2 holds."""
        base, local, doc = "Top.\n\nMid.\n\nEnd.\n", "Top.\n\nMid F.\n\nEnd.\n", "Top.\n\nMid D.\n\nEnd.\n"
        text = f"Top.\n\n{self.O}=======\nMid D.\n{self.T}\n\nEnd.\n"
        self.assertTrue(md2gdoc._write_fault(text, local, base, local, doc, doc).startswith("S1: "))
        whole = f"Top.\n\n{self.O}Mid F.\n=======\nMid D.\n{self.T}\n\nEnd.\n"
        self.assertIsNone(md2gdoc._write_fault(whole, local, base, local, doc, doc))

    def test_s1_out_of_order_where_s2_holds(self):
        """S2 holds, S1 not: the file's side holds every line of the file, each once, in another order."""
        base, local, doc = "One.\n\nTwo.\n\nEnd.\n", "One F.\n\nTwo.\n\nEnd.\n", "One D.\n\nTwo.\n\nEnd.\n"
        text = f"Two.\n\n{self.O}One F.\n=======\nOne D.\n{self.T}\n\nEnd.\n"
        self.assertTrue(md2gdoc._write_fault(text, local, base, local, doc, doc).startswith("S1: "))
        # against the text in that order, every check of S2 and I2's bound hold
        self.assertIsNone(md2gdoc._write_fault(text, "Two.\n\nOne F.\n\nEnd.\n", base, local, doc, doc))

    def test_conflict_b_holds_the_text_to_the_merge_s_file_s_view(self):
        """`_conflict_b` held the text it writes to S1 against that text's own file's view, which checks nothing. A
        layout that dropped a line of the file (here planted in `_flat`) is now S1's fault, and the last resort is
        written: the file's side the file's text whole."""
        base, mine, doc = "Top.\n\nMid.\n\nEnd.\n", "Top.\n\nMid F.\n\nEnd.\n", "Top.\n\nMid D.\n\nEnd.\n"
        flat = md2gdoc._flat
        with mock.patch.object(md2gdoc, "_flat", lambda t: flat(t).replace("Top.\n\n", "", 1)):
            code, text, places, _ = NineteenthRepair.written(self, base, mine, doc)
        self.assertEqual((code, places, answered(text, 1)), (md2gdoc.EXIT_CONFLICT, 1, mine))

    def test_the_last_resort_against_the_doc_s_own_text(self):
        """`_last_resort` where the conflict against the Doc's text in the file's lines and the one against the Doc's
        own text both fail S2: a code block both changed after a blank line in it, which the whole conflict cuts at
        that blank line. The second is written, unchecked by S2; S1 holds, each side's view that side's text."""
        base = "Top.\n\n```\nx\n\ny\n```\n"
        local, theirs = base.replace("y\n", "y F\n"), base.replace("y\n", "y D\n")
        doc = base.replace("y\n", "y D2\n")
        calls = []
        fault = md2gdoc._write_fault

        def counted(*a):
            calls.append(fault(*a))
            return calls[-1]
        with mock.patch.object(md2gdoc, "_write_fault", counted):
            text, n, other = md2gdoc._last_resort(base, local, doc, theirs)
        self.assertEqual([x[:4] for x in calls], ["S2: ", "S2: "])
        self.assertEqual((n, other, answered(text, 1), answered(text, 2)), (1, theirs, local, theirs))
        self.assertTrue(fault(text, local, base, local, theirs, theirs).startswith("S2: "))


class KnownGapJoinDoubled(unittest.TestCase):
    """KNOWN GAP of `merge_b`, pinned with its input and the text it gives today, so that a change shows (PT-066 step
    3, release B part 2a, the twentieth repair): the Doc joins two sub items into `  - N2s0 sub N2s1 sub`; the file
    puts `  - F2a added` between them and deletes N2i1. The diff reads the join as two changes of the Doc's, s0
    replaced and s1 deleted, and the file's line put in at the edge of each stands apart from both (`_meet`), so
    `_closed`, which joins a group only to the one before it, leaves the joined line outside the conflict of s1
    against N2i1: the file's side holds N2s1 twice, nothing lost and no stop. I2's bound counts whole lines, so the
    line the Doc joined into another slips past it. Met by the confirmation's own fuzz (loss.py, seed 704 #197, class
    DOUBLED1), 1 in 2,400 cases; no fuzz of this suite meets it. Joining with the group before the last too makes it
    one conflict, but moves `InUnitFuzz`'s counts and makes `SixthRepair`'s merge of P3 a conflict, so it waits."""

    def test_a_join_of_the_doc_s_met_by_a_line_the_file_put_in_between(self):
        base = "- N2i0 top\n  - N2s0 sub\n  - N2s1 sub\n- N2i1 top\n"
        mine = "- N2i0 top\n  - N2s0 sub\n  - F2a added\n  - N2s1 sub\n"
        doc = "- N2i0 top\n  - N2s0 sub N2s1 sub\n- N2i1 top\n"
        got = md2gdoc.merge_b(base, mine, doc)
        self.assertEqual(got, (f"- N2i0 top\n  - N2s0 sub N2s1 sub\n  - F2a added\n<<<<<<< {md2gdoc.OURS}\n"
                               f"  - N2s1 sub\n=======\n- N2i1 top\n>>>>>>> {md2gdoc.THEIRS}\n", 1))
        self.assertEqual(answered(got[0], 1).count("N2s1"), 2)  # the gap: N2s1 twice on the file's side


class CarriedByReadingReview(_Folder):
    """The QA gate's review of PT-066 plan step 4.2 (`_carry_read`), each finding with its input, through `sync` or
    `pull`: what the md holds that the gdoc does not keeps the conflict the carry stopped with, and a list the md
    changed too keeps its numbers, as before the step; and the footnote mark the carry escaped is put back."""

    def run_on(self, base: str, mine: str, doc: str, verb: str = "sync", snapshot: str | None = None) -> tuple:
        self.put(mine, state_b(base, snapshot or base))
        code = self.run_cmd(ExportDrive(doc), verb)[0]
        return code, self.md.read_text(encoding="utf-8")

    def test_a_list_both_sides_changed_keeps_the_file_s_numbers(self):
        """Finding 1: the md edits item 3, the gdoc deletes item 1. Numbered as the gdoc numbers it, the line the md
        edited would meet the renumbered one: exit 0 with the md's numbers, as before the step."""
        base = "P.\n\n1. Alpha\n2. Beta\n3. Gamma\n\nQ.\n"
        doc = "P.\n\n1. Beta\n2. Gamma\n\nQ.\n"
        self.assertEqual(self.run_on(base, base.replace("3. Gamma", "3. Gamma edited"), doc),
                         (md2gdoc.EXIT_OK, "P.\n\n2. Beta\n3. Gamma edited\n\nQ.\n"))

    def test_a_table_aligned_column_by_column_keeps_the_conflict(self):
        """Finding 2: the md aligns its columns each its own way, the gdoc inserts a column (TB-001 D38's shape): the
        gdoc's side would write every column left, so the conflict stays, through `sync` and `pull`."""
        table = "P.\n\n| Name | Value |\n| :--- | ---: |\n| alpha cell | one |\n\nQ.\n"
        shown = "P.\n\n| Name | Value |\n| :---- | :---- |\n| alpha cell | one |\n\nQ.\n"
        doc = "P.\n\n| Name |  | Value |\n| :---- | :---- | :---- |\n| alpha cell |  | one |\n\nQ.\n"
        for verb in ("sync", "pull"):
            with self.subTest(verb):
                code, text = self.run_on(table, table, doc, verb, shown)
                self.assertEqual(code, md2gdoc.EXIT_CONFLICT)
                self.assertIn("| :--- | ---: |", text)

    def test_an_entity_or_a_reference_link_keeps_the_conflict(self):
        """Finding 4: `&nbsp;` in a stretch the gdoc joined would come back a space, so the conflict stays; and a link
        to one of the md's reference definitions would come back inline, its definition unused (`_forms_held`)."""
        md = "A&nbsp;b here.\n\n## Alpha heading here\n\nQ.\n"
        code, text = self.run_on(md, md, "A b here.  \nAlpha heading here  \nQ.\n", "sync",
                                 "A b here.\n\n## Alpha heading here\n\nQ.\n")
        self.assertEqual((code, text.count("A&nbsp;b here.")), (md2gdoc.EXIT_CONFLICT, 1))
        text = "A [ref link][r] here.\n\n[r]: https://example.com \"T\"\n"
        self.assertTrue(md2gdoc._forms_held(["A [ref link][r] here."], text))
        self.assertTrue(md2gdoc._forms_held(["A [r] here."], text))  # a shortcut reference
        self.assertFalse(md2gdoc._forms_held(["A [ref link](https://example.com) here."], text))

    def test_a_reference_link_in_a_heading_join_keeps_the_conflict(self):
        """Finding 4 end to end: the gdoc joins the heading into the paragraph before it (HD-001 D20's shape), whose md
        line links to the md's reference definition: written from the gdoc's reading the link would come back inline,
        the definition left unused, so the stop stays a conflict."""
        md = "Para [before][r] the block.\n\n## Alpha heading here\n\nPara after the block.\n\n[r]: https://x.com/\n"
        last = "Para [before](https://x.com/) the block.\n\n## **Alpha heading here**\n\nPara after the block.\n"
        doc = "Para [before](https://x.com/) the block.Alpha heading here  \nPara after the block.\n"
        code, text = self.run_on(md, md, doc, "sync", last)
        self.assertEqual((code, text.count("[before][r]"), text.count("[r]: https://x.com/")),
                         (md2gdoc.EXIT_CONFLICT, 1, 1))

    def test_a_delimiter_row_of_one_alignment_takes_the_file_s_form(self):
        """The review's N3: cells of one alignment, `---` and `----`, are not aligned column by column: the gdoc's new
        column is written, every cell in the md's first cell's form."""
        table = "P.\n\n| Name | Value |\n| --- | ---- |\n| alpha cell | one |\n\nQ.\n"
        shown = "P.\n\n| Name | Value |\n| :---- | :---- |\n| alpha cell | one |\n\nQ.\n"
        doc = "P.\n\n| Name |  | Value |\n| :---- | :---- | :---- |\n| alpha cell |  | one |\n\nQ.\n"
        self.assertEqual(self.run_on(table, table, doc, "sync", shown), (md2gdoc.EXIT_OK, "P.\n\n| Name |  | Value |\n"
                                                                         "| --- | --- | --- |\n| alpha cell |  | one |"
                                                                         "\n\nQ.\n"))

    def test_a_footnote_mark_is_put_back_by_its_place(self):
        """The review's N1, N2 and its final round: each mark is bare or escaped as the gdoc's export has it, its
        unit's marks taken one for one in order, so a literal `\\[^1\\]` the md holds, one in a code span, or one
        typed in the gdoc stays escaped and the real mark beside it is bare; a mark the gdoc moved (F1) and a real
        and a literal mark the gdoc swapped (F1) are where the gdoc has them; a literal backslash before a real mark
        (F3) and an escaped backtick before a mark (F4) are read as such."""
        link = "see [alpha link](https://x.com/)"
        for line, doc_line in (
                (f"Write \\[^1\\] for a note, {link} here.[^1]", None),  # a literal and a real mark on one line
                (f"Write `\\[^1\\]` here, {link}.[^1]", None),  # a literal in a code span
                (f"Then {link} here.[^1]",
                 "Then see CHANGED [link](https://x.com/) here.[^1] Type \\[^1\\] for notes."),
                (f"See {link} here.[^1]", "See CHANGED [link](https://x.com/) here.[^1] Type \\[^1\\] for notes."),
                (f"One {link} x[^1] tail.", "One[^1] see CHANGED [link](https://x.com/) x tail."),  # F1, moved
                (f"A \\[^1\\] b {link} c[^1] d.",  # F1, a real and a literal mark swapped
                 "A [^1] b see CHANGED [link](https://x.com/) c\\[^1\\] d."),
                (f"A {link} path\\\\[^1] b.", None),  # F3: a literal backslash, then a real mark
                (f"A \\` {link} b[^1] c \\` d.", None)):  # F4: an escaped backtick opens no code span
            md = f"P.\n\n{line}\n\nQ.\n\n[^1]: The note.\n"
            want = doc_line or line.replace("[alpha link]", "CHANGED [link]")
            with self.subTest(line):
                self.assertEqual(self.run_on(md, md, md.replace(line, want)), (md2gdoc.EXIT_OK, md.replace(line, want)))

    def test_a_table_with_no_outer_pipes_keeps_its_delimiter_form(self):
        """The review's F5: a table written without outer pipes, or with none at the end: the gdoc's new column is
        written in the md's delimiter form, not the gdoc's `:----`, which would add left alignment."""
        shown = "P.\n\n| Name | Value |\n| :---- | :---- |\n| alpha cell | one |\n\nQ.\n"
        doc = "P.\n\n| Name |  | Value |\n| :---- | :---- | :---- |\n| alpha cell |  | one |\n\nQ.\n"
        for table in ("P.\n\nName | Value\n--- | ---\nalpha cell | one\n\nQ.\n",
                      "P.\n\n| Name | Value\n| --- | ---\n| alpha cell | one\n\nQ.\n"):
            with self.subTest(table):
                code, text = self.run_on(table, table, doc, "sync", shown)
                self.assertEqual((code, text.count(":--")), (md2gdoc.EXIT_OK, 0))
                self.assertIn("| --- | --- | --- |", text)

    def test_a_footnote_mark_beside_a_link_the_gdoc_changed(self):
        """Finding 6, before the step too: the gdoc changes a link's words in a paragraph that holds a footnote mark;
        the carry writes the paragraph from its reading, `\\[^1\\]`, which orphaned the footnote. The mark is put
        back (`_notes_kept`)."""
        md = "P.\n\nA line with [alpha link](https://example.com/a) and a note[^1] here.\n\n[^1]: The note text.\n"
        self.assertEqual(self.run_on(md, md, md.replace("[alpha link]", "CHANGED [link]")),
                         (md2gdoc.EXIT_OK, md.replace("[alpha link]", "CHANGED [link]")))


class KnownGapCarry(_Folder):
    """KNOWN GAPS of the carry itself (`OneCarry`, which the nineteenth repair does not change), each pinned with
    one input and the file written today, so that a change shows: the one gap `written_fault` still reads
    (`STOP_GAPS`), and F2 of the confirmation of the eighteenth repair through `sync` and `pull`, where the carry's
    own stop comes before the merge's reading (`NineteenthRepair`). `KnownGapStopInATable`, the gaps of a stop inside
    a table, is gone: those inputs are `NineteenthRepair`'s now, S1 and S2 holding."""

    O = f"<<<<<<< {md2gdoc.OURS}\n"

    def written(self, base: str, mine: str, doc: str, verbs: tuple, shown: bool = True) -> list:
        snapshot, export = (FifteenthRepair.shown(self, base), FifteenthRepair.shown(self, doc)) if shown else \
            (base, doc)
        out = []
        for verb in verbs:
            self.put(mine, state_b(base, snapshot))
            drive = ExportDrive(export)
            code, _, _ = self.sync_written(drive) if verb == "sync" else self.run_cmd(drive, verb)
            text = self.md.read_text(encoding="utf-8")
            out.append((verb, code, text, written_fault(code, text, base, mine, doc, snapshot, export)))
        return out

    def test_a_side_as_the_carry_wrote_it(self):
        """STOP_GAPS, `MixedBothSidesFuzz`'s seed 66: the file moves the list above the code block, the Doc adds
        an item after a blank line, so its list is loose. The carry writes the item into the list tight, and the
        merge's Doc side is the carry's text: taken, the list reads tight."""
        base = "```\nCode0 = 2\nx0 delta\n```\n\n* L10 zeta eta\n* L11 gamma zeta beta\n* L12 gamma eps\n"
        mine = "* L10 zeta eta\n* L11 gamma zeta beta\n* L12 gamma eps\n\n```\nCode0 = 2\nx0 delta\n```\n"
        doc = base + "\n* Dx843 item\n"
        items = "* L10 zeta eta\n* L11 gamma zeta beta\n* L12 gamma eps\n"
        text = (f"{self.O}{items}=======\n>>>>>>> hand-edited\n\n```\nCode0 = 2\nx0 delta\n```\n{self.O}=======\n\n"
                f"{items}* Dx843 item\n>>>>>>> hand-edited\n")
        self.assertEqual(self.written(base, mine, doc, ("sync",), shown=False), [
            ("sync", md2gdoc.EXIT_CONFLICT, text, (None, STOP_GAPS))])

    def test_a_delete_beside_a_table_with_the_same_header(self):
        """F2 of the confirmation of the eighteenth repair, through `sync` and `pull`, the file unchanged: the Doc
        deletes the second of three tables with one header, the third holding a cell past its last column.
        `merge_b` gives the Doc's text (`NineteenthRepair`), but the carry reads the delete across the third table
        too and stops (`OneCarry`): one conflict, the file's two tables against the Doc's one, its one place named."""
        table = "| h | h |\n| --- | --- |\n"
        base = (f"P0 zeta eps.\n\n{table}| r00 | v001 |\n\n{table}| r10 | v101 |\n\n{table}| r20 | v201 |\n"
                "| r21 | v211 |\n| r22 | v221 | ✓ |\n")
        doc = base.replace(f"{table}| r10 | v101 |\n\n", "")
        why = "the carried file reads as 5 units where the change asks for 7"
        text = (f"P0 zeta eps.\n\n{table}| r00 | v001 |\n\n{self.O}{table}| r10 | v101 |\n\n{table}| r20 | v201 |\n"
                f"| r21 | v211 |\n| r22 | v221 | ✓ |\n=======\n{table}| r20 | v201 |\n| r21 | v211 |\n"
                f"| r22 | v221 | ✓ |\n>>>>>>> {md2gdoc.THEIRS}: {why}\n")
        self.assertEqual(self.written(base, base, doc, ("sync", "pull")), [
            (verb, md2gdoc.EXIT_CONFLICT, text, (None, None)) for verb in ("sync", "pull")])


class KnownGapNearMoves(unittest.TestCase):
    """KNOWN GAPS of the tenth repair, each pinned with its input and the result today, so that a change shows; the
    fuzzes count them by name (`near_gap`, `NEAR_GAPS`). P4: an exit 0 whose only flaw is the place of a unit moved
    and edited, every line there once."""

    def test_moves_that_cross_one_edited(self):
        """P4, the breaker's f1.py case 1b, the ninth repair's item 1b: the file moves Near00 below Words2 and edits
        it, the Doc moves Words2 above Near00. A cross is of lines both sides hold as the base does (P3), so exit 0,
        in an order neither side made, each line once."""
        base = "A.\n\nNear00 x.\n\nNear01 x.\n\nWords2 y.\n\nOmega.\n"
        mine = "A.\n\nNear01 x.\n\nWords2 y.\n\nNear00 x edited.\n\nOmega.\n"
        doc = "A.\n\nWords2 y.\n\nNear00 x.\n\nNear01 x.\n\nOmega.\n"
        got = md2gdoc.merge_b(base, mine, doc)
        self.assertEqual(got, ("A.\n\nWords2 y.\n\nNear01 x.\n\nNear00 x edited.\n\nOmega.\n", 0))
        ids = lambda line: re.findall(r"\b(A|Near0\d|Words2|Omega)\b", line)  # noqa: E731
        fault = id_fault(*got, base, mine, doc, ids)
        self.assertEqual((merge_fault(base, mine, doc), near_gap(fault, got[1], base, mine, doc, ids)),
                         (None, NEAR_GAPS[0]))

    def test_the_place_of_a_unit_moved_read_otherwise_by_each_side(self):
        """P5, the four fuzzes at six seeds by 5,000 (the tenth repair's follow-up): units moved, which the two
        sides' diffs read as moves of different units, merged in an order no side made, every line there once (in
        the result, or a conflict's view). The breaker's seed 66 #2577 and seed 23 #3186, the in-unit seed 11 #2122."""
        for base, mine, doc, ident in (
                ("* n1 mike\n* n2 sierra\n* n3 india\n\n> n4 lima\n> n5 alpha\n",
                 "* n2 sierra\n* n1 mike\n* n3 india F2\n* n2 sierra\n\n> n4 lima\n> n5 alpha\n",
                 "> n5 alpha\n* n2 sierra\n* n1 mike\n\n* n3 india\n\n> n4 lima\n", breaker_id),
                ("n1 golf\nn2 india\n\n| H a | H b |\n| --- | --- |\n| n3 | tango |\n| n4 | bravo |\n\n## n5 echo\n\n"
                 "n6 papa\n\nn7 lima\nn8 bravo\nn9 india\nn10 alpha\n\n```\nn11 = bravo\nn12 = golf\n```\n",
                 "n1 golf\nn2 india\n\n| H a | H b |\n| --- | --- |\n| n3 | tango |\n| n4 | bravo |\n\n## n5 echo\n\n"
                 "n6 papa\n\nn7 lima\nn8 bravo\nn9 india\nn10 alpha\n```\nn11 = bravo\nn12 = golf\n```\n",
                 "n1 golf\nn2 india\n\n| H a | H b |\n| --- | --- |\nn10 alpha\n| n3 | tango |\n| n4 | bravo |\n"
                 "n8 bravo\n\nn12 = golf\n## n5 echo\n\nn6 papa\n\nn7 lima\nn9 india\n\n```\nn11 = bravo\n```\n",
                 breaker_id),
                ("Top.\n\n```\nL0 = india\nL1 = bravo\nL2 = hotel\nL3 = mike\nL4 = bravo\nL5 = oscar\n```\n\nEnd.\n",
                 "Top.\n\n```\nL5 = oscar\nL1 = bravo\nL2 = hotel\nL3 = mike\nL4 = bravo\n```\n\nEnd.\n",
                 "Top.\n\n```\nL1 = bravo\nL0 = india\nL3 = mike\nL2 = hotel\nL4 = bravo\nL5 = oscar\n```\n\nEnd.\n",
                 in_unit_id)):
            with self.subTest(base=base[:20]):
                got = md2gdoc.merge_b(base, mine, doc)
                fault = merge_fault(base, mine, doc) or id_fault(*got, base, mine, doc, ident)
                self.assertIsNotNone(fault)
                self.assertEqual(near_gap(fault, got[1], base, mine, doc, ident), NEAR_GAPS[1])
        self.assertEqual(md2gdoc.merge_b(base, mine, doc), (
            "Top.\n\n```\nL1 = bravo\nL5 = oscar\nL3 = mike\nL2 = hotel\nL4 = bravo\n```\n\nEnd.\n", 0))

    def test_a_list_the_doc_joined_written_apart(self):
        """The both-sides fuzz's seed 66 #3440: the Doc deletes the paragraph between two lists, joining them, and
        moves it last, edited; the file changes the first paragraph. The carry, the simulation's (`OneCarry`),
        writes the Doc's joined list with the blank line between its two parts, so the merge, exit 0, holds a loose
        list where the Doc's is tight: the carry's writing, not the merge's."""
        base = "Alpha first para.\n\n* Item00 alpha one\n* Item01 beta one\n\nWords1 gamma para.\n\n" \
            "* Item20 alpha one\n* Item21 beta one\n\nOmega last para.\n"
        mine = base.replace("Alpha first", "Alpha Filechg")
        doc = base.replace("\n\nWords1 gamma para.\n", "").replace("Omega last para.\n",
                                                                      "Omega last para.\n\nWords1 Docchg para.\n")
        carried = md2gdoc.carry_checked(base, base, doc)[0]
        self.assertIn("* Item01 beta one\n\n* Item20 alpha one", carried)
        got = md2gdoc.merge_b(base, mine, carried)
        self.assertEqual(got, (carried.replace("Alpha first", "Alpha Filechg"), 0))
        fault = conflict_fault(got[0], base, mine, doc)
        self.assertEqual(near_gap(fault, 0, base, mine, doc, both_id), NEAR_GAPS[2])

    def test_a_heading_the_doc_added_after_a_heading_read_as_moved(self):
        """P4, the breaker's fz.py, uniq seed 22: the file puts a code block in at the top, edits heading n1 and
        deletes the code block below it; the Doc adds heading D8 after n1. The file's diff lines its new code
        block's fences up with the old one's, so it reads n1 as moved below them and edited, a delete and an add
        (P1): D8 stands before n1 at exit 0, where `merge3` makes a conflict. Every line is there once; only the
        place of the unit read as moved and edited is wrong, which the ids, which see no move, do not flag."""
        base = "## n1 alpha\n\n```\nn2 = lima\nn3 = tango\nn4 = tango\n```\n\n> n5 alpha"
        mine = "```\nF6 = 1\n```\n\n## n1 alpha F2\n\n> n5 alpha"
        doc = "D7 added para\n\n## n1 alpha\n\n## D8 head\n\n```\nn2 = lima\nn3 = tango\nn4 = tango\n```\n\n> n5 alpha"
        got = md2gdoc.merge_b(base, mine, doc)
        self.assertEqual(got, ("D7 added para\n\n## D8 head\n\n```\nF6 = 1\n```\n\n## n1 alpha F2\n\n> n5 alpha", 0))
        self.assertEqual(md2gdoc.merge3(base, mine, doc)[1], 1)
        self.assertIn([1, 8, 8, ["## n1 alpha F2", ""]], [h[:4] for h in md2gdoc._changes(
            base.split("\n"), mine.split("\n"), doc.split("\n"))])
        self.assertEqual((merge_fault(base, mine, doc), id_fault(*got, base, mine, doc, breaker_id)), (None, None))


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


def mixed_run(seeds: list[int], n: int = 5000) -> None:
    """`MixedBothSidesFuzz` outside the suite: n trials of each seed, its outcomes and its faults by class."""
    folder = _Folder()
    folder.setUp()
    try:
        for seed in seeds:
            r, outcomes, classes, first = random.Random(seed), {}, {}, {}
            for k in range(n):
                key, fault, gaps = mixed_trial(r, k, folder)
                outcomes[key] = outcomes.get(key, 0) + 1
                for gap in gaps:
                    classes[f"KNOWN GAP {gap}"] = classes.get(f"KNOWN GAP {gap}", 0) + 1
                if fault:
                    name = re.sub(r"\b[A-Z]\w*x\d+\b|'[^']*'|\d+", "_", fault.split(";")[0])
                    classes[name] = classes.get(name, 0) + 1
                    first.setdefault(name, (k, fault))
            print(f"seed {seed}: {n} trials; faults {sum(v for k, v in classes.items() if k in first)}")
            for name, count in sorted(classes.items(), key=lambda x: -x[1]):
                print(f"  {count} {name}" + (f"\n    e.g. trial {first[name][0]}: {first[name][1][:600]}"
                                             if name in first else ""))
            print("  outcomes:", json.dumps(dict(sorted(outcomes.items()))))
    finally:
        folder.tearDown()


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        write_reference()
        print(f"wrote {REFERENCE}")
    elif sys.argv[1:2] == ["--mixed"]:
        mixed_run([int(x) for x in sys.argv[2:]] or [66])
    elif sys.argv[1:2] == ["--breaker"]:
        for seed in [int(x) for x in sys.argv[2:]] or [66]:
            counts, faults = breaker_run(seed, 5000)
            print(f"seed {seed}: 5000 trials; faults {len(faults)}; {dict(sorted(counts.items()))}")
            for fault in faults[:5]:
                print("  ", repr(fault)[:600])
    elif sys.argv[1:2] == ["--in-unit"]:
        for seed in [int(x) for x in sys.argv[2:]] or [66]:
            counts, faults = in_unit_run(seed, 5000)
            print(f"seed {seed}: 5000 trials; faults {len(faults)}; {dict(sorted(counts.items()))}")
            for fault in faults[:5]:
                print("  ", repr(fault)[:600])
    else:
        unittest.main()
