"""The round-trip record, checked with no network. Every file under tests/roundtrip/record/ is whole, is what the
recorder would write, names its route, date, recorder and input, and holds no id, email or name. What can be
computed again from stored data is: an edit's requests from the stored Doc and the needle, a file edit's text, how
a command says it wrote, the routes. And every md2gdoc command the record holds is run again through md2gdoc.main
against ReplayDrive, which answers only for the input that was recorded.

tests/roundtrip/README.md, Not covered, names the fields no offline check can prove: only `record.py drift` can."""

import argparse
import ast
import collections
import contextlib
import copy
import datetime
import hashlib
import io
import json
import os
import pickle
import random
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "tests" / "roundtrip")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import md2gdoc  # noqa: E402
import cases  # noqa: E402
import hand  # noqa: E402
import record as rt  # noqa: E402
import report  # noqa: E402
import store  # noqa: E402
from test_pilot import unix_only  # noqa: E402

md2gdoc.READ_GAP = 0  # no wait between the two exports of a settled read (PD-005, R1)


# Release A's paths, which every state of rules 1 takes until its take-over (PD-005, R9). This module holds them with
# md2gdoc.TAKE_OVER off for its run, so `init` makes a state of rules 1, as every md2gdoc before release B made one,
# and no command takes it over; tests/test_release_b.py `SwitchedOn` holds every command with the switch on.
RELEASE_A = patch.object(md2gdoc, "TAKE_OVER", False)

# record.py, frozen, finds the footer in a recorded text by md2gdoc's FOOTER_LABEL, the old words when the record was
# made: the tests that run its placing of an edit read that label so (PT-059); they run no command of md2gdoc's
AS_RECORDED = patch.object(md2gdoc, "FOOTER_LABEL", md2gdoc.FOOTER_LABEL_OLD)


def setUpModule():
    RELEASE_A.start()


def tearDownModule():
    RELEASE_A.stop()

# Read for reading only: a value a file keeps once is one object wherever the record has it (`store.unpack`), so
# no test changes a record in place.
RECORDS = {case_id: rt.load_record(case_id, share=True) for case_id in rt.recorded_ids()}
STATUS = rt.load_status()
# The cases this recording is of: all of them, or the scope a smoke recording in another folder was begun with.
DUE = [c for c in cases.CASES if c["id"] in (STATUS.get("scope") or cases.BY_ID)]
IN_TREE = rt.RECORD_DIR.resolve() == (ROOT / "tests" / "roundtrip" / "record").resolve()
# The two checks that cost seconds a case, the file's packed form made again and every command run again, are of
# every case when MD2GDOC_ROUNDTRIP_ALL is set. Otherwise the commands are run again of every FULL case and of a
# sample of the others, and the packed form is made again of a sample of the FULL cases and of that sample of the
# others, by a seed the recording fixed: the hash of cases.py in the status file. Every other check here is of
# every case.
SAMPLE_OF_FULL, SAMPLE_OF_THE_OTHERS = 6, 24  # 12 and 40 until the pinned cases took their seconds
# Of the others, the commands are run again of the cases a reader is pointed at, and of a sample of this many of
# the rest that have a tool layer. A tool-layer case in neither is checked only with MD2GDOC_ROUNDTRIP_ALL.
SAMPLE_REPLAYED = 6
WORK_FILE, WORK_SECTION = ROOT / "chadkit" / "work" / "PT-066.md", "### Step 1b"


# record.py was changed after the recording, on 2026-12-22, for the cap on calls (PT-080): every try of every call
# counted before it is sent, in a ledger every recorder command shares. Nothing it records changed. So the record's
# stamp holds for record.py only while the tree's record.py is the file that change left, RECORD_PY_AFTER_THE_CAP,
# and its syntax tree differs from the file that made the record, at RECORDING_COMMIT, in the parts the cap needs
# alone (CAP_PARTS); of those, CAP_NEW are new, in no part of the file before. Any other change to record.py fails
# the stamp's test until the record is made again.
RECORD_PY_OF_THE_RECORDING = "65c1d3163cbb83bd9f19ccdeb7f57727ab3427875ad9ebf75b41dabebdc09d94"
RECORD_PY_AFTER_THE_CAP = "089952cd682d188fad1d03fbfec4c0e1964026fd086df5f692e48a8dc0c766ce"
RECORDING_COMMIT = "7d7c1637070638af19527ad69b1ebb5a0ccbb4c5"
CAP_NEW = {"CALLS,CALLS_LEDGER", "CALLS_ASKED", "_ledger_read", "_ledger_change", "owed", "gate", "use_calls",
           "raise_caps", "cmd_recount", "Live.ledger", "Live.count"}
CAP_PARTS = CAP_NEW | {"main", "Live.__init__", "Live.call"}


def stamp_holds(stamp: dict, now: dict) -> bool:
    """A section's stamp against the tree's hashes: the same, or the same but record.py, which is the file the cap on
    calls left where the stamp's is the recording's."""
    if stamp == now:
        return True
    return (now.get("record_py_sha256") == RECORD_PY_AFTER_THE_CAP
            and stamp.get("record_py_sha256") == RECORD_PY_OF_THE_RECORDING
            and {**now, "record_py_sha256": RECORD_PY_OF_THE_RECORDING} == stamp)


def syntax_parts(source: str) -> list[tuple[str, str]]:
    """Each statement of a module, and of each class in it, as its syntax tree dumps it, in order: a function's,
    a class's or an assignment's by its name (`Class.name` in a class, the class itself with its body left out), any
    other by none. Comments and line numbers are no part of it."""
    def name(node) -> str:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            return node.name
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] \
            if isinstance(node, ast.AnnAssign) else []
        return ",".join(n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name))

    out = []
    for node in ast.parse(source).body:
        if isinstance(node, ast.ClassDef):
            out.append((node.name, ast.dump(ast.ClassDef(node.name, node.bases, node.keywords, [], node.decorator_list,
                                                         []))))
            out += [(f"{node.name}.{name(n)}" if name(n) else node.name, ast.dump(n)) for n in node.body]
        else:
            out.append((name(node), ast.dump(node)))
    return out


def outside_the_cap(before: str, after: str) -> list[str]:
    """Where `after` differs from `before` outside CAP_PARTS: each statement's name, or its place among those of
    none. A name of CAP_PARTS that holds several (`LEDGER, DOCS_LIMIT`) is no exemption."""
    a, b = ([(k, v) for k, v in syntax_parts(x) if k not in CAP_PARTS] for x in (before, after))
    if a == b:
        return []
    names = sorted({k or "a statement of no name" for k, v in set(a) ^ set(b)})
    return names or ["the order of the statements"]


def recording_s_record_py() -> str | None:
    """record.py as it made the record, from git; None where the commit is absent, a clone of main or a shallow one."""
    try:
        got = subprocess.run(["git", "-C", str(ROOT), "show", f"{RECORDING_COMMIT}:tests/roundtrip/record.py"],
                             capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return got.stdout.decode("utf-8") if got.returncode == 0 else None


def pinned() -> list[str]:
    """The cases whose commands the default run always runs again: every case the task's work file names in its
    section on step 1b, read as the tests run, and every case the README names outside its generated block. With
    no such file or section this fails, and with it every test that runs commands again."""
    work = WORK_FILE.read_text(encoding="utf-8")
    if f"\n{WORK_SECTION}" not in work:
        raise AssertionError(f"{WORK_FILE} has no section {WORK_SECTION!r}: the cases it cites cannot be pinned")
    start = work.index(f"\n{WORK_SECTION}") + 1
    ends = [x for x in (work.find("\n## ", start), work.find("\n### ", start)) if x != -1]
    cited = work[start:min(ends) if ends else len(work)]
    text = (rt.HERE / "README.md").read_text(encoding="utf-8")
    written = text[:text.index(report.START)] + text[text.index(report.END):]
    return sorted(i for i in set(re.findall(r"\b[A-Z]{2}-\d{3}\b", cited + written))
                  if "tool" in RECORDS.get(i, {}))


def costly_cases(every_full: bool = False) -> list[str]:
    if os.environ.get("MD2GDOC_ROUNDTRIP_ALL"):
        return list(RECORDS)
    full = [i for i, r in RECORDS.items() if r.get("tier") == "FULL"]
    rng = random.Random((STATUS.get("recorder") or {}).get("cases_py_sha256", "no status file"))
    if every_full:  # the commands run again: a raw-layer case holds none
        pins = pinned()
        others = sorted(i for i in RECORDS if i not in full and i not in pins and "tool" in RECORDS[i])
        return sorted(set(full) | set(pins) | set(rng.sample(others, min(SAMPLE_REPLAYED, len(others)))))
    others = sorted(i for i in RECORDS if i not in full)
    return sorted(rng.sample(sorted(full), min(SAMPLE_OF_FULL, len(full)))
                  + rng.sample(others, min(SAMPLE_OF_THE_OTHERS, len(others))))


DIGESTED = ("raw", "raw_create", "tool")  # the sections whose scenarios two runs agreed on
MADE_UP = "1AbC_dEfGhIjKlMnOpQrStUvWxYz0123456789-_abcd"  # shaped as a document id; no Doc has it
MARK, NBSP, VT = "\ue907", "\u00a0", "\u000b"

leaks = rt.leaks


def stored_texts(node):
    """Every stored text, a {"text", "odd"} pair."""
    if rt.is_text(node):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from stored_texts(value)
    elif isinstance(node, list):
        for value in node:
            yield from stored_texts(value)


def tool_parts(rec: dict):
    """(label, what was observed) for the tool layer and each run with the footer on."""
    if "tool" in rec:
        yield "tool", rec["tool"]["observed"]
    for n, run in enumerate(rec.get("tool_footer", {}).get("runs", []), 1):
        yield f"tool_footer run {n}", run["observed"]


def tool_entries(seen: dict):
    """(key, entry) for `sync` again and every edit of one observed tool part."""
    if seen.get("sync_again"):
        yield "sync_again", seen["sync_again"]
    for key in ("doc_edits", "file_edits"):
        for edit_id, entry in seen.get(key, {}).items():
            yield f"{key}/{edit_id}", entry


class TestRecordFiles(unittest.TestCase):
    def test_each_record_is_whole(self):
        self.assertTrue(RECORDS, "tests/roundtrip/record/ holds no case")
        for case_id, rec in RECORDS.items():
            with self.subTest(case=case_id):
                case = cases.BY_ID[case_id]
                self.assertEqual(rec["id"], case_id)
                self.assertEqual(rec["format"], rt.FORMAT)
                self.assertEqual(rec["input"], rt.T(case["markdown"]), "the case changed since it was recorded")
                self.assertEqual(rec["account"], rt.ACCOUNT)
                self.assertEqual((rec["covers"], rec["tier"]), (case["covers"], case["tier"]))
                self.assertEqual(rec["hand"]["route"], "hand")
                for section in (s for s in rt.LAYERS if s in rec):
                    body = rec[section]
                    self.assertTrue(body["route"] and isinstance(body["route"], str))
                    self.assertRegex(body["md2gdoc"]["commit"], r"^[0-9a-f]{40}$")
                    self.assertIsInstance(body["md2gdoc"]["md2gdoc_py_differs_from_commit"], bool)
                    self.assertEqual(body["recorder"]["version"], rt.RECORDER)
                    for key in ("record_py_sha256", "cases_py_sha256", "store_py_sha256"):
                        self.assertRegex(body["recorder"][key], r"^[0-9a-f]{64}$")
                    runs = body["runs"] if section != "tool_fresh" else []
                    for run in runs:
                        for key in ("started", "finished"):
                            datetime.datetime.strptime(run[key], "%Y-%m-%dT%H:%M:%SZ")
                    if section in DIGESTED:
                        self.assertGreaterEqual(len(runs), 2)
                        self.assertLessEqual(runs[0]["started"], runs[-1]["finished"])
                        self.assertEqual(rt.digest(body["observed"]), body["digest"],
                                         f"{section}: what is stored is not what two runs agreed on")
                        how = body["agreement"]
                        self.assertEqual(how["agreed_in_two_runs"] + len(how["runs_of_the_others"]), how["scenarios"])
                        for key, n in how["runs_of_the_others"].items():
                            self.assertTrue(2 < n <= 2 + rt.EXTRA_RUNS, key)

    def test_one_state_of_the_recorder_made_every_section(self):
        """record.py, cases.py and store.py as they were at the recording: one value of each over the whole record,
        so no section is the work of a recorder patched between runs."""
        states = {rt.canonical(rec[section]["recorder"]) for rec in RECORDS.values()
                  for section in rt.LAYERS if section in rec}
        self.assertEqual(len(states), 1, "sections by more than one state of the recorder")
        self.assertEqual(len(STATUS["summary"]["recorder_states"]), 1)

    def test_each_section_was_made_from_the_case_as_cases_py_has_it(self):
        """A section recorded from another input, other edits or another sample, fails here until it is recorded
        again."""
        for case_id, rec in RECORDS.items():
            for section in (s for s in rt.LAYERS if s in rec):
                with self.subTest(case=case_id, section=section):
                    made_from = rt.digest(rt.section_input(cases.BY_ID[case_id], section))
                    self.assertEqual(rec[section]["input_sha256"], made_from)

    def test_each_file_is_written_as_the_recorder_writes(self):
        """Every file: ASCII, and its text the one form the recorder writes its values in, so a file a hand or
        another script wrote out is not it."""
        for case_id in RECORDS:
            with self.subTest(case=case_id):
                text = rt.record_path(case_id).read_text(encoding="utf-8")
                self.assertTrue(text.isascii())
                self.assertEqual(text, store.lines(json.loads(text), 0, 4) + "\n")

    def test_each_file_is_its_own_packed_form(self):
        """A file changed by hand, or by a script that is not the recorder, is not its own packed form: the record
        packed again is the file, byte for byte. Of the cases `costly_cases` names."""
        for case_id in costly_cases():
            with self.subTest(case=case_id):
                text = rt.record_path(case_id).read_text(encoding="utf-8")
                rec = rt.load_record(case_id)
                # as `dump_record` writes it; that the packed form comes back as the record is how `rec` was read
                self.assertEqual(text, store.lines(store.pack(rec, rt.shared_store()), 0, 4) + "\n")

    def test_the_shared_file_holds_what_the_case_files_point_at_and_nothing_else(self):
        """Every pointer into the shared file, of a case file or of the shared file itself, is there. That it
        holds nothing else is checked by building it again from every case file, which takes minutes at full
        size and so runs with MD2GDOC_ROUNDTRIP_ALL."""
        path = rt.RECORD_DIR / store.SHARED_FILE
        if not path.exists():
            self.skipTest("no shared file: `record.py repack` has not run")
        text = path.read_text(encoding="utf-8")
        shared = json.loads(text)["store"]
        self.assertEqual(text, store.dump_shared(shared))
        pointer = re.compile('"' + re.escape(store.SHARED) + '([0-9a-f]{6,})"')
        used: collections.Counter = collections.Counter()
        for case_id in RECORDS:
            used.update(set(pointer.findall(rt.record_path(case_id).read_text(encoding="utf-8"))))
        inside = set(pointer.findall(text))
        self.assertEqual(set(used) - set(shared), set(), "a case file points at a value the shared file lacks")
        self.assertEqual(inside - set(shared), set(), "the shared file points at a value it lacks")
        if os.environ.get("MD2GDOC_ROUNDTRIP_ALL"):  # built again from every case file: minutes at full size
            records = [rt.load_record(case_id) for case_id in RECORDS]
            self.assertEqual(text, store.dump_shared(store.build_shared(records)))

    def test_each_stored_text_names_its_odd_characters(self):
        for case_id, rec in RECORDS.items():
            for text in stored_texts(rec):
                self.assertEqual(text["odd"], rt.odd_chars(text["text"]), case_id)

    def test_each_result_names_its_route(self):
        for case_id, rec in RECORDS.items():
            with self.subTest(case=case_id):
                for section in ("raw", "raw_create"):
                    if section in rec:
                        seen = rec[section]["observed"]
                        self.assertEqual(seen["import"]["route"], [rec[section]["route"]])
                        for edit_id, entry in seen.get("edits", {}).items():
                            how = {"applied": [rt.API_EDIT], "refused by Google": [rt.API_REFUSED],
                                   "not applicable": []}[rt.edit_outcome(entry)]
                            self.assertEqual(entry["route"], ["files.update"] + how, edit_id)
                for label, seen in tool_parts(rec):
                    first = "files.create" if label == "tool" else rt.IN_PLACE_OF_CREATE
                    self.assertEqual(seen["init"]["command"]["route"][0], first, label)
                    for key, entry in tool_entries(seen):
                        command = entry.get("command") or entry.get("sync")
                        if command is None:
                            self.assertIn("not_applicable", entry, key)
                            continue
                        self.assertEqual(command["route"], rt.route_of(command["traffic"]), f"{label} {key}")
                        if "route" in entry:
                            made = entry if key.startswith("doc_edits") else entry.get("doc_edit")
                            mine = [] if made is None else [rt.API_REFUSED if "error" in made else rt.API_EDIT]
                            self.assertEqual(entry["route"], seen["init"]["command"]["route"] + mine
                                             + command["route"], f"{label} {key}")

    def test_the_edits_recorded_are_the_case_s_edits(self):
        """Each edit of the case is there, or its scenario is named as one no two runs agreed on."""
        for case_id, rec in RECORDS.items():
            case = cases.BY_ID[case_id]
            parts = [("raw", rec["raw"]["observed"], {"edits": rt.raw_edits(case)},
                      rec["raw"]["agreement"]["unstable"])] if "raw" in rec else []
            if "tool" in rec and not rec["tool"]["observed"]["init_failed"]:
                parts.append(("tool", rec["tool"]["observed"], {k: case[k] for k in ("doc_edits", "file_edits")},
                              rec["tool"]["agreement"]["unstable"]))
            if rec.get("tool_footer", {}).get("sample"):
                for run in rec["tool_footer"]["runs"]:
                    parts.append((f"tool_footer {run['run']}", run["observed"],
                                  {k: rt.edits_of(case, k, True) for k in ("doc_edits", "file_edits")}, []))
            for label, seen, groups, unstable in parts:
                for group, edits in groups.items():
                    with self.subTest(case=case_id, part=label, group=group):
                        got = {k: v["edit"] for k, v in seen[group].items()}
                        want = {e["id"]: e for e in edits if f"{group}/{e['id']}" not in unstable}
                        self.assertEqual(got, want)

    def edit_outcomes(self):
        """(layer, edit id) -> the outcomes over the cases, the footer-on sample a layer of its own."""
        outcomes: dict = {}
        for rec in RECORDS.values():
            parts = [("raw", rec["raw"]["observed"], ("edits",))] if "raw" in rec else []
            parts += [("tool", rec["tool"]["observed"], ("doc_edits", "file_edits"))] if "tool" in rec else []
            parts += [("tool_footer", run["observed"], ("doc_edits", "file_edits"))
                      for run in rec.get("tool_footer", {}).get("runs", []) if rec["tool_footer"]["sample"]]
            for layer, seen, groups in parts:
                for group in groups:
                    for edit_id, entry in seen.get(group, {}).items():
                        outcomes.setdefault((layer, edit_id), set()).add(rt.edit_outcome(entry))
        return outcomes

    def test_no_edit_is_not_applicable_or_refused_in_every_case_of_a_layer(self):
        """An edit that lands nowhere on a layer tests nothing there: its needle is wrong for that layer. An edit
        Google refuses everywhere is named in cases.py as expected, or it is a needle at a wrong place too. The
        footer-on sample is a layer here; D14, D15 and D92 are made at a mark its Docs do not hold."""
        if STATUS.get("scope"):
            self.skipTest("a recording of a few cases: an edit may have no place in any of them")
        no_mark = {("tool_footer", "D14"), ("tool_footer", "D15")}
        for (layer, edit_id), seen in sorted(self.edit_outcomes().items()):
            with self.subTest(layer=layer, edit=edit_id):
                if (layer, edit_id) not in no_mark:
                    self.assertNotEqual(seen, {"not applicable"})
                if edit_id not in cases.EXPECTED_REFUSED:
                    self.assertFalse(seen <= {"refused by Google", "not applicable"} and "refused by Google" in seen,
                                     "refused wherever it was tried, and cases.py does not expect that")
        for edit_id in cases.EXPECTED_REFUSED:
            seen = set().union(*(v for (layer, e), v in self.edit_outcomes().items() if e == edit_id))
            self.assertNotIn("applied", seen, f"{edit_id} is expected refused and was applied somewhere")

    def test_no_id_email_or_name_in_the_tree(self):
        for path in sorted(rt.RECORD_DIR.rglob("*.json")):
            with self.subTest(file=path.name):
                self.assertEqual(leaks(json.loads(path.read_text(encoding="utf-8"))), [])
                text = path.read_text(encoding="utf-8")
                for key in ("displayName", "emailAddress"):
                    self.assertNotRegex(text, rf'"{key}": ?"(?!NAME"|EMAIL")')

    def test_the_leak_check_catches_an_id(self):
        self.assertTrue(leaks({"a": [f"https://docs.google.com/document/d/{MADE_UP}/edit"]}))
        self.assertTrue(leaks({"a": {"b": "someone@mail.test"}}))
        self.assertEqual(leaks({"a": "someone@example.com"}), [], "an address of a case's own, at a reserved name")
        self.assertTrue(leaks({"a": "https://docs.google.com/document/d/short/edit"}))
        self.assertTrue(leaks({"store": {"0a1b2c3d": MADE_UP}}))
        for mask in (rt.doc_token(MADE_UP), rt.doc_token(MADE_UP, shape=True)):
            self.assertEqual(leaks({"link": f"https://docs.google.com/document/d/{mask}/edit"}), [])
            self.assertEqual(leaks({"link": "docs.google.com/document/d/" + mask.replace("_", "\\_") + "/edit"}), [])

    def test_every_case_is_recorded_or_listed_as_not(self):
        self.assertLessEqual(set(RECORDS), {c["id"] for c in DUE}, "a case file of no case of this recording")
        for case in DUE:
            for layer in case["layers"]:
                with self.subTest(case=case["id"], layer=layer):
                    said = STATUS["cases"].get(case["id"], {}).get(layer, {}).get("status")
                    if layer in (RECORDS.get(case["id"]) or {}):
                        self.assertIn(said, (None, "finished", "unstable", "unfinished"))
                    else:
                        self.assertIn(said, ("unstable", "unfinished"),
                                      "neither recorded nor listed as unstable or unfinished")

    def test_the_status_file_counts_what_the_record_holds(self):
        """The counts a reader takes from the status file, of events, of each edit kind's outcomes, of the runs that
        did not agree at once, are counted again from the case files."""
        if "summary" not in STATUS:
            self.skipTest("no status file")
        self.assertEqual(STATUS["summary"], json.loads(json.dumps(rt.summary(STATUS, RECORDS))))
        self.assertLessEqual(STATUS["docs"]["this_recording"]["per_case"], rt.DOCS_PER_CASE,
                             "this recording created more Docs than the maintainer agreed to")

    def test_a_scenario_that_took_more_runs_has_the_event_of_the_run_that_differed(self):
        """`agreement.runs_of_the_others` and the events say the same: a scenario listed there has an event of this
        recording, and a run that differs is of a scenario listed there. The events are held by their digest, so
        neither can be taken out alone."""
        for case_id, rec in RECORDS.items():
            for section in ("raw", "tool"):
                if section not in rec:
                    continue
                listed = set(rec[section]["agreement"]["runs_of_the_others"])
                odd = {e["scenario"] for e in rec["events"] if e["layer"] == section
                       and e["kind"] in ("run_differs", "no_two_runs_agree", "rests_on_unsettled_read")}
                # not an error met: that run is made again at once and is no run of the two
                inits = {s for s in odd if s.endswith("init")}
                self.assertEqual(listed, odd - inits, f"{case_id} {section}")

    def test_a_footer_run_s_id_shape_is_the_shape_of_the_id_in_its_file(self):
        """The first run's, and the second's where it is stored whole; a second run stored as the first with its
        own id shape has nothing else to hold the shape against."""
        for case_id, rec in RECORDS.items():
            for run in rec.get("tool_footer", {}).get("runs", []):
                text = run["observed"]["init"]["file_after"]["text"]
                shape = run["id_shape"]
                self.assertTrue(shape in text or shape.replace("_", "\\_") in text, f"{case_id} {run['run']}")
                own = cases.BY_ID[case_id]["markdown"]  # TH-004 holds a rule of 40 hyphens
                others = [m for m in re.findall(r"[0_-]{40,}", text.replace("\\_", "_"))
                          if m != shape and m not in own]
                self.assertEqual(others, [], f"{case_id} {run['run']}")

    def test_the_events_are_the_ones_the_recording_left(self):
        """The status file holds a digest of each case's events, written by the run that recorded the case and by
        nothing after it: an event deleted, changed or given another cause since fails here."""
        self.assertEqual({case_id: rt.events_digest(rec) for case_id, rec in RECORDS.items()},
                         STATUS["events_sha256"])

    def test_the_readme_s_numbers_are_the_status_file_s(self):
        block = report.generated(STATUS, RECORDS)
        self.assertTrue(block.startswith(report.START) and block.endswith(report.END))
        self.assertEqual([line for line in block.split("\n") if len(line) > 120 and not line.startswith("|")], [])
        if not IN_TREE:
            self.skipTest("the README is of the record in the tree, and this is another folder's")
        text = report.README.read_text(encoding="utf-8")
        self.assertEqual(report.readme_with(text, report.generated(STATUS, RECORDS)), text,
                         "stale: run `python3 tests/roundtrip/report.py readme`")

    def test_no_stored_result_rests_on_an_unsettled_read(self):
        """A run in which the last export md2gdoc read was not the export the Doc settled on is an event, and the
        scenario is run again: no result is one. Computed here with no function of the recorder's or the
        report's, and then held to theirs."""
        found = []
        for case_id, rec in RECORDS.items():
            for part, seen in tool_parts(rec):
                for key, entry in [("init", seen["init"])] + list(tool_entries(seen)):
                    if entry.get(rt.UNSETTLED) is False:
                        found.append(f"{case_id} {part} {key}")
        self.assertEqual(found, [])
        self.assertEqual(report.unsettled_results(RECORDS), [])
        self.assertEqual(STATUS["summary"]["results_that_rest_on_an_unsettled_read"], [])

    def test_a_run_that_rests_on_an_unsettled_read_is_no_result(self):
        good = {"sync": {"exit": 0}, rt.UNSETTLED: True, "x": 1}
        fluke = {"sync": {"exit": 0}, rt.UNSETTLED: False, "x": 2}
        self.assertIsNone(rt.agreed([fluke, copy.deepcopy(fluke)]), "two runs that agree on a fluke are no result")
        self.assertEqual(rt.agreed([fluke, good, copy.deepcopy(fluke), copy.deepcopy(good)]), 1)
        live = type("live", (), {"transients": []})()
        events, more = rt.Events(live, "tool"), [("A, again", copy.deepcopy(good)), ("B, again", copy.deepcopy(good))]
        value, n = rt.settle_runs([("A", fluke), ("B", copy.deepcopy(fluke))], lambda: more.pop(0), events, "k")
        self.assertEqual((value, n), (good, 4))
        self.assertEqual([(e["kind"], e["run"]) for e in events.items],
                         [("rests_on_unsettled_read", "A"), ("rests_on_unsettled_read", "B")])
        self.assertIn(rt.ACTS["unsettled"], events.items[0]["acted"])

    def test_the_three_hashed_files_are_the_ones_that_made_the_record(self):
        """record.py, cases.py and store.py in the tree hash to the stamp every section carries, record.py since
        2026-12-22 to the file the cap on calls left (`stamp_holds`): a change to any of them after the recording
        fails here until the record is made again."""
        here = Path(rt.__file__).resolve().parent
        now = {f"{name}_py_sha256": rt.file_sha256(here / f"{name}.py") for name in ("record", "cases", "store")}
        for case_id, rec in RECORDS.items():
            for section in (s for s in rt.LAYERS if s in rec):
                stamp = {k: v for k, v in rec[section]["recorder"].items() if k != "version"}
                self.assertTrue(stamp_holds(stamp, now), f"{case_id} {section}: {stamp} against {now}")

    def test_record_py_differs_from_the_recording_s_in_the_cap_on_calls_alone(self):
        """The file that made the record, from git, against the tree's: by their syntax trees, only CAP_PARTS
        differ, and CAP_NEW are new. Skipped where that commit is absent, a clone of main or a shallow one."""
        old = recording_s_record_py()
        if old is None:
            self.skipTest(f"no commit {RECORDING_COMMIT[:12]} in this clone: the syntax trees cannot be compared")
        self.assertEqual(hashlib.sha256(old.encode("utf-8")).hexdigest(), RECORD_PY_OF_THE_RECORDING)
        new = Path(rt.__file__).read_text(encoding="utf-8")
        self.assertEqual(rt.file_sha256(Path(rt.__file__)), RECORD_PY_AFTER_THE_CAP)
        self.assertEqual(outside_the_cap(old, new), [])
        self.assertEqual(CAP_NEW & {k for k, _ in syntax_parts(old)}, set(), "a name of the cap's is no new one")
        self.assertTrue(CAP_NEW <= {k for k, _ in syntax_parts(new)})

    def test_a_planted_edit_to_record_py_fails_the_stamp(self):
        """An edit outside the cap's parts is found by the syntax trees, against the file that made the record too
        where git has it, and any edit, inside those parts too, by the hash."""
        new, old = Path(rt.__file__).read_text(encoding="utf-8"), recording_s_record_py()
        stamp = {"version": rt.RECORDER, "record_py_sha256": RECORD_PY_OF_THE_RECORDING, "cases_py_sha256": "c",
                 "store_py_sha256": "s"}
        in_place = '"files.update (for init\'s files.create)", shape=shape'
        edits = [("PACE = 1.1", "PACE = 1.2", ["PACE"]),
                 (in_place, in_place.replace("init's", "the"), ["Proxy.create"]),
                 ("    sys.exit(main())", "    sys.exit(main() or 0)", ["a statement of no name"]),
                 ("gate(self.ledger, name, 2 if", "gate(self.ledger, name, 3 if", [])]  # inside the cap's parts
        for before, after, outside in edits:
            with self.subTest(edit=after):
                self.assertEqual(new.count(before), 1)
                planted = new.replace(before, after)
                self.assertEqual(outside_the_cap(new, planted), outside)
                if old is not None:
                    self.assertEqual(outside_the_cap(old, planted), outside)
                now = {**stamp, "record_py_sha256": hashlib.sha256(planted.encode("utf-8")).hexdigest()}
                self.assertFalse(stamp_holds(stamp, now))
        self.assertTrue(stamp_holds(stamp, {**stamp, "record_py_sha256": RECORD_PY_AFTER_THE_CAP}))
        self.assertFalse(stamp_holds({**stamp, "cases_py_sha256": "other"},
                                     {**stamp, "record_py_sha256": RECORD_PY_AFTER_THE_CAP}))
        self.assertFalse(stamp_holds({**stamp, "record_py_sha256": "another recording's"},
                                     {**stamp, "record_py_sha256": RECORD_PY_AFTER_THE_CAP}))

    def test_every_section_a_case_is_due_is_there(self):
        for case in DUE:
            rec = RECORDS.get(case["id"]) or {}
            due = set(rt.case_sections(case)) | set(STATUS["cases"].get(case["id"], {}))
            self.assertEqual("tool_footer" in due, case["footer"] and "tool" in case["layers"], case["id"])
            due |= {"raw_create"} if case["id"] in cases.CREATE_SAMPLE and "raw" in case["layers"] else set()
            due |= {"tool_fresh"} if case["id"] in {*cases.FRESH_SAMPLE, *cases.FRESH_FOOTER_SAMPLE} else set()
            # a section the recording could not finish is named in the status file with the reason, and the
            # README's block counts and lists those
            left = {name for name, part in STATUS["cases"].get(case["id"], {}).items()
                    if part["status"] != "finished"}
            self.assertTrue(all(STATUS["cases"][case["id"]][name].get("why") for name in left), case["id"])
            self.assertEqual(left & set(rec), set(), case["id"])
            self.assertEqual(due - left - set(rec), set(), case["id"])

    def test_every_edit_that_was_made_holds_what_it_gave(self):
        """An applied edit has the Doc and the export after it and where it landed; a refused one where it would
        have; a file edit that had a place the file before `sync`, where it landed, and the `sync`. A test that
        reads these fields only where they are passes on a record that lost them; this one does not."""
        for case_id, rec in RECORDS.items():
            if "raw" in rec:
                for edit_id, entry in rec["raw"]["observed"]["edits"].items():
                    if rt.edit_outcome(entry) != "not applicable":
                        for key in ("after", "landed", "used", "requests"):
                            self.assertIn(key, entry, f"{case_id} raw {edit_id}")
            for part, seen in tool_parts(rec):
                if seen["init_failed"]:
                    continue
                for key in ("export_after", "documents.get", "file_after", "state"):
                    self.assertIn(key, seen["init"], f"{case_id} {part} init")
                self.assertTrue(seen["sync_again"] or "sync_again" in rec.get("tool", {}).get(
                    "agreement", {}).get("unstable", []), f"{case_id} {part} sync_again")
                for group, wanted in (("doc_edits", ("documents.get_after_edit", "export_after_edit", "landed",
                                                      "used", "requests")),
                                      ("file_edits", ("file_before_sync", "landed"))):
                    for edit_id, entry in seen[group].items():
                        if rt.edit_outcome(entry) == "not applicable":
                            continue
                        for key in wanted + ("sync", "file_after", "state_after", "export_after", "documents.get",
                                             rt.UNSETTLED, "route"):
                            if key == rt.UNSETTLED and not entry.get("sync", {"traffic": [1]})["traffic"]:
                                continue  # a command that made no call read no export: CB-511, refused at once
                            self.assertIn(key, entry, f"{case_id} {part} {group}/{edit_id}")

    def test_a_scenario_left_out_as_unstable_has_the_events_of_its_runs(self):
        for case_id, rec in RECORDS.items():
            for section in ("raw", "tool"):
                for key in rec.get(section, {}).get("agreement", {}).get("unstable", []):
                    runs = [e for e in rec["events"] if e["layer"] == section and e["scenario"] == key
                            and e["kind"] == "no_two_runs_agree"]
                    self.assertGreaterEqual(len(runs), 2 + rt.EXTRA_RUNS, f"{case_id} {section} {key}")

    def test_what_the_agreement_says_of_the_first_scenarios_follows_from_the_rest(self):
        for case_id, rec in RECORDS.items():
            if "tool" not in rec or rec["tool"]["observed"]["init_failed"]:
                continue
            how = rec["tool"]["agreement"]
            first = rt.first_keys(cases.BY_ID[case_id])
            # one scenario in all: both runs make it on the new Doc, and no run from a reset is there to compare
            want = {run: {"scenario": key, "agreed_with_the_reset_run": None if first[0] == first[1] else
                          key not in how["runs_of_the_others"]} for run, key in zip(("A", "B"), first)}
            self.assertEqual(how["first_after_init"], want, case_id)
            self.assertEqual(how["scenarios"], 1 + len(rt.scenario_keys(cases.BY_ID[case_id])), case_id)  # and init

    def test_whether_the_two_footer_runs_differ_is_computed_from_them(self):
        for case_id, rec in RECORDS.items():
            f = rec.get("tool_footer")
            if not f or len(f["runs"]) != 2:
                continue
            a, b = (rt.neutral(r["observed"], r["id_shape"]) for r in f["runs"])
            differs = rt.differences(a, b)
            # the first 60 are stored, in the order the recorder met them, which a file's keys do not keep
            self.assertEqual((f["differ"], len(f["differences"])), (bool(differs), min(60, len(differs))), case_id)
            self.assertEqual(set(f["differences"]) - set(differs), set(), case_id)

    def test_a_fresh_scenario_that_differs_holds_what_it_gave(self):
        """Equal means no difference is listed; not equal means the `init` and the scenario are stored, and the
        differences come out again from them and the record."""
        for case_id, rec in RECORDS.items():
            for key, entry in rec.get("tool_fresh", {}).get("observed", {}).items():
                label = f"{case_id} {key}"
                self.assertTrue(entry["compared"], label)
                self.assertEqual(entry["equals_the_reset_result"], not entry["differences"], label)
                if entry["equals_the_reset_result"]:
                    continue
                self.assertIn("init", entry, label)
                self.assertIn("scenario", entry, label)
                if not key.startswith("footer/"):
                    seen = rec["tool"]["observed"]
                    side, _, edit_id = key.partition("/")
                    again = rt.differences(seen["init"], entry["init"], "/init") + rt.differences(
                        seen[side][edit_id], entry["scenario"], f"/{key}")
                    self.assertEqual(entry["differences"], again[:40], label)

    def test_the_docs_counts_are_the_runs_counts(self):
        """`docs` in the status file, from its runs. The runs' own counts were written by the recorder at the
        run, and nothing offline says what they should be."""
        runs, docs = STATUS["runs"], STATUS["docs"]
        made = lambda keep: sum(r.get("docs_created", 0) for r in runs if keep(r))  # noqa: E731
        fresh, smoke = made(lambda r: r.get("fresh")), made(lambda r: r.get("beside_the_recording"))
        created = made(lambda r: True) - fresh - smoke
        earlier = sum(r["docs_created"] for r in STATUS.get("earlier_recordings", []))
        self.assertEqual(docs["this_recording"], {"created": created, "per_case": round(created / len(DUE), 2),
                                                  "by_the_fresh_samples_beside_it": fresh})
        self.assertLessEqual((docs["ledger_of_step_1b"] or {}).get("created", 0), docs["ledger_limit"])
        self.assertEqual((docs["smoke_runs_before_it"], docs["earlier_recordings"],
                          docs["all_the_status_file_counts"]), (smoke, earlier, created + fresh + smoke + earlier))

    def test_an_event_s_cause_and_what_md2gdoc_did_follow_from_the_run_and_the_result(self):
        """For a run of this recording that differs from a stored result: `cause` and `acted` computed again from
        the event's own run and that result."""
        checked = 0
        for case_id, rec in RECORDS.items():
            for event in rec["events"]:
                result = rt._result_of(rec, event)
                if event["kind"] not in ("run_differs", "rests_on_unsettled_read") or result is None \
                        or event["scenario"].endswith("init"):
                    continue
                label = f"{case_id} event {event['n']}"
                self.assertEqual(event["acted"], rt.acted(event["saw"], result), label)
                self.assertEqual(event["cause"], rt.cause_of(result, event["saw"])
                                 if event["kind"] == "run_differs" else rt.NOT_SETTLED, label)
                if event["kind"] == "rests_on_unsettled_read":
                    self.assertIs(event["saw"][rt.UNSETTLED], False, label)
                checked += 1
        wanted = sum(n for kind, n in STATUS["summary"]["events"].items()
                     if kind in ("run_differs", "rests_on_unsettled_read"))
        self.assertTrue(checked or not wanted, "events of runs that differ, and none could be computed again")

    def test_each_event_says_what_was_sent_seen_and_done(self):
        for case_id, rec in RECORDS.items():
            self.assertEqual([e["n"] for e in rec["events"]], list(range(1, len(rec["events"]) + 1)), case_id)
            for event in rec["events"]:
                with self.subTest(case=case_id, event=event["n"]):
                    for key in ("at", "recorder", "layer", "scenario", "run", "kind", "cause", "sent", "saw", "did",
                                "acted"):
                        self.assertIn(key, event)
                    datetime.datetime.strptime(event["at"], "%Y-%m-%dT%H:%M:%SZ")
                    self.assertEqual(event["recorder"], rt.RECORDER)
                    self.assertRegex(event["cause"], r"^(Google's answer|not known): ")
            earlier = rec["earlier_events"]
            self.assertEqual([e["n"] for e in earlier], list(range(1, len(earlier) + 1)), case_id)
            for event in earlier:
                with self.subTest(case=case_id, earlier=event["n"]):
                    for key in ("at", "recorder", "kind", "cause", "saw", "did", "acted", "recorded_by"):
                        self.assertIn(key, event)
                    self.assertRegex(event["cause"], r"^(Google's answer|the old recorder's stdout pollution|"
                                                     r"the recorder's own fault|the clock|not known)")

    def test_the_combined_run(self):
        """The combined run was made after the recording in a record folder of its own, scoped without the cases
        that have no import, and its file says so. Every part is cut again from the stored export and held
        against the export the case gave alone, here, with no function of the recorder's but the cutting."""
        if not rt.COMBINED_FILE.exists():
            self.skipTest("no combined run recorded")
        combined = json.loads(rt.COMBINED_FILE.read_text(encoding="utf-8"))
        self.assertEqual(combined["route"], "files.update")
        self.assertEqual(combined["recorder"], STATUS["recorder"])
        out_of_scope = combined.get("scope_left_out", {})
        for case_id in out_of_scope:  # a case is out of the scope only where the record holds no import of it
            self.assertNotEqual(STATUS["cases"][case_id]["raw"]["status"], "finished", case_id)
        no_import = {i for i, parts in STATUS["cases"].items() if parts.get("raw", {}).get("status", "") not in
                     ("finished", "")}
        self.assertEqual(set(out_of_scope), no_import if IN_TREE else set(out_of_scope))
        groups, left_out = cases.combined_groups([c for c in DUE if c["id"] not in out_of_scope],
                                                 rt.COMBINED_MOST)
        self.assertEqual(combined["left_out"], left_out)
        self.assertEqual([g["group"] for g in combined["groups"]], [name for name, _ in groups])
        counted: collections.Counter = collections.Counter()
        for group, (name, chosen) in zip(combined["groups"], groups):
            with self.subTest(group=name):
                self.assertEqual(group["input"], rt.T(cases.combined(chosen)))
                self.assertEqual(group["input_sha256"], rt.digest(group["input"]))
                if "unstable" in group:
                    self.assertNotEqual(group["digests"][0], group["digests"][1])
                    continue
                self.assertEqual(group["digests"], [rt.digest(group["export"])] * 2)
                self.assertEqual(list(group["cases"]), [c["id"] for c in chosen])
                parts = rt.split_combined(group["export"]["text"])
                for case_id, entry in group["cases"].items():
                    alone = RECORDS[case_id]["raw"]["observed"]["import"]["export"]["text"]
                    self.assertEqual(entry["alone_recorded"], True, case_id)
                    self.assertEqual(entry["heading_found"], case_id in parts, case_id)
                    if not entry["heading_found"]:
                        self.assertNotIn("part", entry, case_id)
                        self.assertNotIn("equals_alone", entry, case_id)
                        counted["heading not found"] += 1
                        continue
                    self.assertEqual(entry["part"], rt.T(parts[case_id]), case_id)
                    self.assertIn(entry["part"]["text"], group["export"]["text"], case_id)
                    self.assertEqual(entry["equals_alone"],
                                     entry["part"]["text"].strip("\n") == alone.strip("\n"), case_id)
                    counted["equal" if entry["equals_alone"] else "differ"] += 1
        said = re.search(r"equals the export it gave alone: (\d+)\. It differs: (\d+):.*?no part was compared: "
                         r"(\d+):", readme_block().replace("\n  ", " "), re.S)
        self.assertEqual(tuple(int(n) for n in said.groups()),
                         (counted["equal"], counted["differ"], counted["heading not found"]))


class Recomputed(unittest.TestCase):
    """What the record stores and can also be computed from other things it stores: each must come out the same, so
    a changed byte in either is caught even when every digest was updated with it."""

    @AS_RECORDED
    def test_an_edit_s_requests_follow_from_the_doc_before_it_and_the_needle(self):
        def check(doc: dict, entry: dict, label: str):
            reqs, used = rt.plan_doc_edit(doc, entry["edit"])
            if reqs is None:
                self.assertEqual(entry.get("not_applicable"), used, label)
            else:
                self.assertEqual((entry.get("requests"), entry.get("used")), (reqs, used), label)

        for case_id, rec in RECORDS.items():
            if "raw" in rec:
                seen = rec["raw"]["observed"]
                for edit_id, entry in seen["edits"].items():
                    check(entry.get("before", seen["import"])["documents.get"], entry, f"{case_id} raw {edit_id}")
            for label, seen in tool_parts(rec):
                for edit_id, entry in seen.get("doc_edits", {}).items():
                    check(entry.get("before", seen["init"])["documents.get"], entry, f"{case_id} {label} {edit_id}")

    def test_a_scenario_that_did_not_start_from_the_import_holds_what_it_started_from(self):
        for case_id, rec in RECORDS.items():
            if "raw" in rec:
                seen = rec["raw"]["observed"]
                for edit_id, entry in seen["edits"].items():
                    label = f"{case_id} raw {edit_id}"
                    self.assertEqual(entry["before_equals_import"], "before" not in entry, label)
                    if "before" in entry:
                        self.assertNotEqual(rt.digest(entry["before"]), rt.digest(seen["import"]), label)
            for part, seen in tool_parts(rec):
                for key, entry in tool_entries(seen):
                    label = f"{case_id} {part} {key}"
                    self.assertEqual(entry["before_equals_init"], "before" not in entry, label)
                    if "before" in entry:
                        self.assertNotEqual(rt.digest(entry["before"]["documents.get"]),
                                            rt.digest(seen["init"]["documents.get"]), label)

    def test_what_is_read_from_a_command_s_output_and_the_file_s_bytes(self):
        for case_id, rec in RECORDS.items():
            for part, seen in tool_parts(rec):
                init = seen["init"]
                self.assertEqual(init["command"].get("wrote"), rt.wrote_of(init["command"]["stdout"]["text"]))
                for key, entry in tool_entries(seen):
                    label = f"{case_id} {part} {key}"
                    command = entry.get("command") or entry.get("sync")
                    if command is None:
                        continue
                    self.assertEqual(command.get("wrote"), rt.wrote_of(command["stdout"]["text"]), label)
                    if key == "sync_again":
                        self.assertEqual(entry["reports_in_sync"], command["stdout"]["text"].startswith("in sync"),
                                         label)
                        self.assertEqual(entry["file_changed"], entry["file_after"] != init["file_after"], label)
                    # every read of the command, held to the export that had settled before it and to the one
                    # that settled after it; with the syncs that follow it in the scenario, each held the same way
                    before = entry.get("doc_edit", entry).get("export_after_edit", init["export_after"])["text"]
                    after = entry["export_after"]["text"]
                    reads = [rt.reads_settled(command["traffic"], before, after)]
                    for more in ("resolved", "sync_second"):
                        if more in entry:
                            then = entry[more].get("export_after", {"text": after})["text"]
                            reads.append(rt.reads_settled(entry[more]["sync"]["traffic"], after, then))
                            after = then
                    judged = [r for r in reads if r is not None]
                    self.assertEqual(entry.get(rt.UNSETTLED), all(judged) if judged else None, label)

    @AS_RECORDED
    def test_a_file_edit_s_text_follows_from_the_file_after_init_and_the_edit(self):
        for case_id, rec in RECORDS.items():
            for part, seen in tool_parts(rec):
                for edit_id, entry in seen.get("file_edits", {}).items():
                    new, why = rt.apply_file_edit(seen["init"]["file_after"]["text"], entry["edit"])
                    label = f"{case_id} {part} {edit_id}"
                    if new is None:
                        self.assertEqual(entry.get("not_applicable"), why, label)
                    else:
                        self.assertEqual(entry["file_before_sync"], rt.T(new), label)

    def doc_edits(self):
        """(label, case, entry, the `documents.get` before the edit, the one after it, the export after it) for
        every Doc edit that was sent."""
        for case_id, rec in RECORDS.items():
            case = cases.BY_ID[case_id]
            if "raw" in rec:
                seen = rec["raw"]["observed"]
                for edit_id, entry in seen["edits"].items():
                    if "after" in entry:
                        yield (f"{case_id} raw {edit_id}", case, entry,
                               entry.get("before", seen["import"])["documents.get"], entry["after"]["documents.get"],
                               entry["after"]["export"]["text"])
            for part, seen in tool_parts(rec):
                for edit_id, entry in seen.get("doc_edits", {}).items():
                    if "documents.get_after_edit" in entry:
                        yield (f"{case_id} {part} {edit_id}", case, entry,
                               entry.get("before", seen["init"])["documents.get"],
                               entry["documents.get_after_edit"]["documents.get"], entry["export_after_edit"]["text"])

    def test_where_a_doc_edit_landed_follows_from_the_doc_before_it_and_the_doc_after_it(self):
        """`landed` ties what is stored as the Doc after an edit to the Doc before it and to the edit: computed
        again from the two, it is the paragraphs that changed and whether the text is the requests applied and
        nothing more. A Doc after an edit put there from another case or another edit does not give it."""
        for label, case, entry, before, after, export in self.doc_edits():
            with self.subTest(edit=label):
                self.assertEqual(entry["landed"], rt.landed_in_doc(entry, before, after))
                check = {} if "error" in entry else entry["edit"].get("check", {})
                if "present" in check:
                    self.assertIn(check["present"], export)
                    self.assertIn(check["present"], "".join(entry["landed"]["after"]))
                    self.assertNotIn(check["present"], "".join(entry["landed"]["before"]))
                if "absent" in check:
                    self.assertNotIn(check["absent"], export)

    def test_a_doc_edit_landed_where_its_name_says(self):
        """The paragraphs an edit changed are of the kind its name says: in the code or in the prose, above the
        footer or in it, and with one paragraph more for each paragraph break it put in, one U+000B more for each
        of those."""
        for label, case, entry, before, after, export in self.doc_edits():
            if "error" in entry:  # refused: nothing changed; why it was refused is Independent's to class
                self.assertEqual(entry["landed"]["before"], entry["landed"]["after"], label)
                self.assertEqual(own_text(before), own_text(after), label)
                continue
            edit, landed, a = entry["edit"], entry["landed"], case["anchors"]
            was, now = "".join(landed["before"]), "".join(landed["after"])
            if not landed["text_is_the_request_applied"]:
                continue  # Google changed more than it was sent: counted and listed by the status file's summary
            with self.subTest(edit=label):
                put = "".join(r["insertText"]["text"] for r in entry["requests"] if "insertText" in r)
                text, starts, ends = rt.doc_text(before)
                cut = "".join(ch for r in entry["requests"] if "deleteContentRange" in r
                              for ch, at in zip(text, starts)
                              if r["deleteContentRange"]["range"]["startIndex"] <= at
                              < r["deleteContentRange"]["range"]["endIndex"])
                for mark in ("\n", VT):
                    self.assertEqual(now.count(mark) - was.count(mark), put.count(mark) - cut.count(mark))
                if edit["op"] == "insert" and entry["used"]["place"] == 0:  # the edit's own place and text
                    self.assertEqual(edit.get("by"), "paragraph break" if "\n" in put else "U+000B" if VT in put
                                     else None)
                    self.assertEqual(edit.get("by") is not None, edit.get("by", "no such text") in edit["kind"])
                footer = -1 if md2gdoc.FOOTER_LABEL_OLD in case["markdown"] else text.find(md2gdoc.FOOTER_LABEL_OLD)
                above = footer < 0 or sum(len(x) for x in rt.paragraphs(text)[:landed["at"]]) + len(was) <= footer
                if edit["target"] == "footer":
                    self.assertFalse(above, "an edit named for the footer landed above it")
                elif edit["where"] != "DOC_ALL":  # which deletes the footer with everything else
                    self.assertTrue(above, "an edit not named for the footer landed in it or under it")
                if edit["where"] == cases.OBJ:  # the object itself, which holds no word
                    self.assertIn(cases.OBJ, was)
                elif edit["target"] == case["unit"]:  # in CB-023 the tool's Doc holds code and prose in one paragraph
                    self.assertTrue(any(a[k] in was for k in ("word", "line", "last") if k in a))
                elif edit["target"] == "prose":
                    self.assertTrue(a["prose_line"] in was or a.get("prose_word", "\n") in was)
                    if edit.get("scope") == "para":  # the whole paragraph that holds the needle, and nothing else
                        self.assertEqual((len(landed["before"]), landed["after"]), (1, []))
                elif edit["target"] == "mark":  # at the mark; at another place only in a Doc that holds none
                    if entry["used"]["place"] == 0:
                        self.assertIn(MARK, was)
                    else:
                        self.assertNotIn(MARK, text)
                elif edit["target"] == "document":
                    if edit["where"] == "DOC_START":
                        self.assertEqual(landed["at"], 0)
                    else:  # the last paragraph of the content: the footer's label, where there is one, follows
                        rest = "".join(rt.paragraphs(text)[landed["at"] + len(landed["before"]):])
                        self.assertTrue(not rest.strip("\n") or rest.lstrip("\n").startswith(md2gdoc.FOOTER_LABEL_OLD))

    def test_a_file_edit_landed_where_its_name_says(self):
        fence = ("```", "~~~")
        for case_id, rec in RECORDS.items():
            a = cases.BY_ID[case_id]["anchors"]
            for part, seen in tool_parts(rec):
                for edit_id, entry in seen.get("file_edits", {}).items():
                    if "landed" not in entry:
                        continue
                    edit, landed = entry["edit"], entry["landed"]
                    file = seen["init"]["file_after"]["text"]
                    with self.subTest(edit=f"{case_id} {part} {edit_id}"):
                        self.assertEqual(landed, rt.landing(rt.paragraphs(file),
                                                            rt.paragraphs(entry["file_before_sync"]["text"])))
                        was = [line.strip(" \t>\n") for line in landed["before"]]
                        # a case whose own text holds the label (FT-002) has no footer to be above or under
                        footer = -1 if md2gdoc.FOOTER_LABEL_OLD in cases.BY_ID[case_id]["markdown"] else \
                            file.find("\n" + md2gdoc.FOOTER_LABEL_OLD + "\n")
                        at = sum(len(x) for x in rt.paragraphs(file)[:landed["at"]])
                        # lines put in right above the label are above the footer; the label's own line is in it
                        above = footer < 0 or at <= footer or (at == footer + 1 and not landed["before"])
                        self.assertEqual(above, edit["target"] != "footer")
                        if edit["op"] == "join_lines":  # a join of two lines of the kind named, no fence line
                            self.assertEqual(len(was), 2)
                            self.assertFalse(any(line.startswith(fence) or not line for line in was), was)
                        if "\n" not in file.strip("\n"):
                            continue  # a file whose lines end in a lone CR is one line to `landing` (CB-316)
                        if edit["target"] == "code" and landed["before"]:
                            self.assertFalse(any(a.get("prose_line", "no such line") in line for line in was), was)
                        if edit["target"] == "prose" and landed["before"]:  # F15's target says it takes more
                            self.assertTrue(all(line and not line.startswith(fence) for line in was), was)

    def test_the_doc_after_a_sync_holds_the_words_of_the_file_it_left(self):
        """After a `sync` that ended with exit code 0 and wrote, every word of the Doc is in the file the sync
        left, in order: ties the Doc and the export stored after a sync to the file stored with them."""
        for case_id, rec in RECORDS.items():
            for part, seen in tool_parts(rec):
                for key, entry in tool_entries(seen):
                    command = entry.get("sync") or entry.get("command")
                    if entry.get("edit", {}).get("target") == "footer":
                        continue  # what is in or under the footer is each side's own, and not all of it crosses
                    if command and command["exit"] == 0 and "documents.get" in entry and \
                            entry.get(rt.UNSETTLED, True):
                        missing = not_in(rt.words_missing(entry["documents.get"], entry["file_after"]["text"]),
                                         entry["file_after"]["text"])
                        # the footer's time is each side's own: the minute of the last sync that wrote that side
                        # and `nbsp` is md2gdoc's own stand-in for a blank code line, which Google shows as the
                        # text `&nbsp;` where it takes the line for no code (CB-015 F21)
                        self.assertEqual([w for w in missing if not re.fullmatch(r"\d\d[ap]m|nbsp", w)], [],
                                         f"{case_id} {part} {key}")

    def test_what_a_further_sync_says_it_left_follows_from_what_it_holds(self):
        """The `sync` after the markers are resolved and the second `sync`: `reports_in_sync` is the command's
        first words, and each of the file, the state and the export is stored again exactly where
        `after_equals_before` says it changed, and is then another value than the one before it."""
        checked = 0
        for case_id, rec in RECORDS.items():
            for part, seen in tool_parts(rec):
                for key, entry in tool_entries(seen):
                    last = entry
                    for name in ("resolved", "sync_second"):
                        more = entry.get(name)
                        if more is None:
                            continue
                        label = f"{case_id} {part} {key} {name}"
                        checked += 1
                        self.assertEqual(more["reports_in_sync"], more["sync"]["stdout"]["text"].startswith("in sync"),
                                         label)
                        self.assertEqual(set(more["after_equals_before"]), {"file", "state", "export"}, label)
                        given = more.get("file_before_sync", last["file_after"])
                        for what, stored, before in (("file", "file_after", given),
                                                     ("state", "state_after", last["state_after"]),
                                                     ("export", "export_after", last["export_after"])):
                            same = more["after_equals_before"][what]
                            self.assertEqual(same, stored not in more, f"{label} {what}")
                            if not same:
                                self.assertNotEqual(more[stored], before, f"{label} {what}")
                        self.assertEqual("documents.get" in more, "export_after" in more, label)
                        if name == "resolved":
                            self.assertNotIn(f"<<<<<<< {md2gdoc.OURS}", more["file_before_sync"]["text"], label)
                            self.assertIn(f"<<<<<<< {md2gdoc.OURS}", entry["file_after"]["text"], label)
                        last = {"file_after": more.get("file_after", given),
                                "state_after": more.get("state_after", last["state_after"]),
                                "export_after": more.get("export_after", last["export_after"])}
                    if "sync" in entry and "/" in key and not seen["init_failed"]:
                        self.assertIn("sync_second", entry, f"{case_id} {part} {key}: every edit's command is "
                                                            "followed by a second sync")
        if any("tool" in rec for rec in RECORDS.values()):
            self.assertGreater(checked, 0)

    def test_an_export_and_the_doc_read_with_it_agree_on_their_words(self):
        """Every word of the Doc's text is in the export read at the same moment, in the same order; read with no
        function of md2gdoc."""
        def pairs(rec: dict):
            for section in ("raw", "raw_create"):
                if section in rec:
                    seen = rec[section]["observed"]
                    yield f"{section} import", seen["import"]["export"], seen["import"]["documents.get"]
                    for edit_id, entry in seen.get("edits", {}).items():
                        if "after" in entry:
                            yield f"{section} {edit_id}", entry["after"]["export"], entry["after"]["documents.get"]
            for part, seen in tool_parts(rec):
                if "export_after" in seen["init"]:
                    yield f"{part} init", seen["init"]["export_after"], seen["init"]["documents.get"]
                for key, entry in tool_entries(seen):
                    if "export_after_edit" in entry:
                        yield (f"{part} {key} after the edit", entry["export_after_edit"],
                               entry["documents.get_after_edit"]["documents.get"])
                    if "export_after" in entry:
                        yield f"{part} {key} after sync", entry["export_after"], entry["documents.get"]

        for case_id, rec in RECORDS.items():
            for label, export, doc in pairs(rec):
                self.assertEqual(not_in(rt.words_missing(doc, export["text"]), export["text"]), [],
                                 f"{case_id} {label}")


def readme_parts() -> tuple[str, str]:
    """The README's hand-written text and its generated block."""
    text = (rt.HERE / "README.md").read_text(encoding="utf-8")
    a, b = text.index(report.START), text.index(report.END)
    return text[:a] + text[b:], text[a:b]


def readme_block() -> str:
    return readme_parts()[1]


def own_chars(doc: dict) -> tuple[dict, set]:
    """Read here from the stored JSON, with no function of the recorder's: the character at each index of a Doc's
    body, its table cells included, and the index of each segment's last newline. An index counts UTF-16 code
    units."""
    chars: dict = {}
    ends: set = set()

    def walk(content: list) -> None:
        last = None
        for element in content:
            if "paragraph" in element:
                for run in element["paragraph"]["elements"]:
                    at = run["startIndex"]
                    for ch in run.get("textRun", {}).get("content", ""):
                        chars[at] = ch
                        at += len(ch.encode("utf-16-le")) // 2
                last = element["endIndex"] - 1
            elif "table" in element:
                for row in element["table"]["tableRows"]:
                    for cell in row["tableCells"]:
                        walk(cell["content"])
                last = None
        if last is not None:
            ends.add(last)

    walk(doc["body"]["content"])
    return chars, ends


def own_text(doc: dict) -> str:
    chars, _ = own_chars(doc)
    return "".join(chars[k] for k in sorted(chars))


ONE_MARK, BOTH_MARKS, LAST_NEWLINE, NEITHER = "one mark", "both marks", "last newline", "neither"
RANGE_NAMES = {ONE_MARK: "the range holds one of a block's two marks U+E907",
               BOTH_MARKS: "the range holds both marks U+E907 of a block",
               LAST_NEWLINE: "the range holds its segment's last newline", NEITHER: "the range holds neither"}
# What Google answered, in this record, to every deletion it refused whose range holds one mark of a block or a
# segment's last newline. Nothing here says the API refuses every such range: a range with a last newline in it
# is applied in D44, and the test below counts each class as applied and as refused.
RANGE_REFUSALS = ("Invalid requests[0].deleteContentRange: Invalid deletion range. Cannot delete the requested "
                  "range.",
                  "Invalid requests[0].deleteContentRange: The range cannot include the newline character at the "
                  "end of the segment.")


def own_range_class(doc: dict, requests: list) -> str:
    """A native code block opens with one U+E907 and closes with another, so the marks pair up in order. The
    first that holds: one mark of a pair in the range without the other; whole pairs; a segment's last newline;
    neither."""
    chars, ends = own_chars(doc)
    marks = sorted(k for k, ch in chars.items() if ch == MARK)
    order = [ONE_MARK, BOTH_MARKS, LAST_NEWLINE, NEITHER]
    found = NEITHER
    for request in requests:
        rng = request.get("deleteContentRange", {}).get("range")
        if not rng:
            continue
        a, b = rng.get("startIndex", 0), rng["endIndex"]
        inside = [n for n, k in enumerate(marks) if a <= k < b]
        alone = [n for n in inside if (n ^ 1) not in inside]
        kind = ONE_MARK if alone else BOTH_MARKS if inside else LAST_NEWLINE if any(a <= k < b for k in ends) \
            else NEITHER
        found = min(found, kind, key=order.index)
    return found


def every_doc_edit():
    """(case, layer, edit id, the entry that holds the requests, the `documents.get` before it) for every Doc edit
    in the record: raw, tool, each footer-on run, and the Doc edit made before a file edit."""
    for case_id, rec in RECORDS.items():
        parts = [("raw", rec["raw"]["observed"], "import", ("edits",))] if "raw" in rec else []
        parts += [(part.split(" ")[0], seen, "init", ("doc_edits", "file_edits")) for part, seen in tool_parts(rec)]
        for layer, seen, first, groups in parts:
            for group in groups:
                for edit_id, entry in (seen.get(group) or {}).items():
                    made = entry.get("doc_edit", entry) if group == "file_edits" else entry
                    if "requests" in made:
                        yield case_id, layer, edit_id, made, entry.get("before", seen[first])["documents.get"]


WORD3 = re.compile(r"[^\W_]{3,}")
A_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*([^\n]*)$", re.M)
FENCED = re.compile(r"^(`{3,}|~{3,})[^\n]*\n(.*?)^\1[ \t]*$", re.M | re.S)
# Cases whose raw export lacks a word of the file's fenced code, with what is gone.
CODE_WORDS_GONE = {"CB-309": "a form feed inside `form feed` joins the two words",
                   "CB-311": "the block is in an HTML comment, which the import drops",
                   "CB-506": "the code is a line that reads ```python inside a longer fence, rewritten as a fence"}
# Cases whose raw export shares more words with another case's file than with its own, and that other case: the
# import dropped or rewrote most of what is the case's own (HTML, an image's address, entities).
NEARER_TO_ANOTHER = {
    "CB-114": "CB-017", "CB-311": "CB-401", "CB-316": "CB-001", "CB-348": "CB-001", "CB-350": "CB-001",
    "CB-380": "CB-001", "CB-505": "CB-001", "CB-532": "CB-013", "EN-001": "EN-003", "HT-001": "HD-001",
    "HT-003": "CB-016", "HT-007": "CS-001", "HT-008": "CB-016", "HT-009": "CB-016", "HT-010": "LK-001",
    "HT-011": "CB-016", "HT-012": "CB-401", "HT-527": "CB-016", "HT-528": "TH-561", "HT-531": "TH-006",
    "IM-001": "CB-017", "IM-004": "IM-003", "IM-572": "LK-574", "LK-005": "LK-001", "TX-003": "CS-001",
    "TX-008": "CB-401", "TX-534": "CB-029"}
# An event's `cause` is a fixed text for these kinds, whatever the run held.
CAUSE_OF_KIND = {
    "transient_read": "Google's answer: an export read while the Doc settled",
    "rests_on_unsettled_read": "Google's answer: the last export md2gdoc read in the command was not the export "
                               "the Doc settled on, so the run is no result"}


class Independent(unittest.TestCase):
    """What is read here from the stored JSON alone. No function of record.py computes any side of a comparison
    in this class (loading the files and the README's markers aside), so a fault the recorder and its own checks
    share does not pass here."""

    @unittest.skipUnless(IN_TREE, "the README's block is of the repository's record")
    def test_a_refusal_is_classed_by_the_range_that_was_sent(self):
        """Every Doc edit's requests, held against the Doc before it: a deletion that takes in one of a block's
        two marks, both, a segment's last newline, or none of these. The README's block counts each class as
        applied and as refused, and the counts are made again here. A refusal whose range holds one mark or a last
        newline has one of two messages; every other refusal is named in the block with the case, the layer and
        Google's words. In this record no range with one mark of a block in it was applied."""
        hand_written, block = readme_parts()
        flat = block.replace("\n    ", " ")  # a line of the second level, wrapped
        counts: dict = collections.defaultdict(collections.Counter)
        by_class: dict = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
        for case_id, layer, edit_id, entry, before in every_doc_edit():
            kind = own_range_class(before, entry["requests"])
            deletes = any("deleteContentRange" in r for r in entry["requests"])
            label = f"{case_id} {layer} {edit_id}"
            what = "refused" if "error" in entry else "applied"
            counts[(edit_id, kind)][(layer, what)] += 1
            if deletes:
                by_class[kind][what][edit_id] += 1
            if "error" not in entry:
                self.assertNotEqual(kind, ONE_MARK, label)
                continue
            said = re.search(r'returned "(.*?)"\. Details', entry["error"]["message"]).group(1)
            self.assertEqual(entry["error"]["status"], 400, label)
            if kind in (BOTH_MARKS, NEITHER):
                line = re.search(rf"^  - {edit_id} \([^\n]*?\), {layer}, \d+, its range holds [^\n:]*?: "
                                 rf"`HTTP 400: {re.escape(said)}`: ([^\n]*)\.$", flat, re.M)
                self.assertIsNotNone(line, f"{label}: refused, and the README's block does not name it with "
                                           f"Google's words: {said}")
                self.assertIn(case_id, line.group(1).split(", "), label)
                self.assertIn(RANGE_NAMES[kind].replace("the range", "its range"), line.group(0), label)
            else:
                self.assertIn(said, RANGE_REFUSALS, label)
        for said in RANGE_REFUSALS:  # the hand-written part gives both messages
            self.assertIn(said.split(": ", 1)[1], re.sub(r"\s+", " ", hand_written))
        for kind, name in RANGE_NAMES.items():
            line = re.search(rf"^  - Where {re.escape(name)}: applied (\d+)(?: \(([^)]*)\))?; refused (\d+)"
                             rf"(?: \(([^)]*)\))?\.$", flat, re.M)
            self.assertIsNotNone(line, kind)
            for what, total, each in (("applied", line.group(1), line.group(2)),
                                      ("refused", line.group(3), line.group(4))):
                mine = by_class[kind][what]
                self.assertEqual(int(total), sum(mine.values()), f"{kind} {what}")
                self.assertEqual(each or "", ", ".join(f"{e} {n}" for e, n in sorted(mine.items())),
                                 f"{kind} {what}")
        for edit_id in sorted({e for e, _ in counts if e.startswith("D")}):
            classes = [k for k in RANGE_NAMES if (edit_id, k) in counts]
            if len(classes) < 2:
                continue
            for kind in classes:
                row = re.search(rf"^\| {edit_id} [^\n]*\| {re.escape(RANGE_NAMES[kind])} \| (\d+) / (\d+) / \d+ "
                                rf"\| (\d+) / (\d+) / \d+ \|", block, re.M)
                self.assertIsNotNone(row, f"{edit_id} {kind}")
                c = counts[(edit_id, kind)]
                self.assertEqual(tuple(int(n) for n in row.groups()),
                                 (c[("raw", "applied")], c[("raw", "refused")], c[("tool", "applied")],
                                  c[("tool", "refused")]), f"{edit_id} {kind}")

    def info_strings(self) -> dict:
        table: dict = collections.defaultdict(lambda: collections.defaultdict(list))
        for case_id, rec in RECORDS.items():
            if "raw" not in rec:
                continue
            sent = [m.group(2).strip() for m in A_FENCE.finditer(rec["input"]["text"])]
            got = [m.group(2).strip() for m in A_FENCE.finditer(rec["raw"]["observed"]["import"]["export"]["text"])]
            if len(sent) == 2 and len(got) == 2 and sent[0] and not sent[1] and not got[1]:
                table[sent[0]][got[0]].append(case_id)
        return table

    def test_an_info_string_comes_back_one_way(self):
        """Of the cases whose file and whose raw export hold one fenced block with an info string: the same info
        string in the file gives the same one in the export, in every case and in every export of a case that an
        edit of a word left its fence in. An export put under another case, or one whose info string was taken
        out, breaks this. The README's table is this one."""
        table = self.info_strings()
        for sent, got in table.items():
            self.assertEqual(len(got), 1, f"the info string {sent!r} came back as {dict(got)}")
        for sent, got in table.items():
            (back, ids), = got.items()
            for case_id in ids:
                seen = RECORDS[case_id]["raw"]["observed"]
                others = [seen["edits"][k]["after"]["export"]["text"] for k in ("D01", "D10")
                          if "after" in seen["edits"].get(k, {})]
                others += [RECORDS[case_id][s]["observed"]["import"]["export"]["text"] for s in ("raw_create",)
                           if s in RECORDS[case_id]]
                for export in others:
                    first = A_FENCE.search(export)
                    self.assertEqual(first and first.group(2).strip(), back, case_id)
        if IN_TREE:
            rows = re.findall(r"^\| `(.*?)` \| (?:`(.*?)`|none) \| (\d+) \|$", readme_block(), re.M)
            def shown(text: str) -> str:
                text = text.encode("ascii", "backslashreplace").decode()
                return (text if len(text) <= 40 else text[:37] + "...").replace("|", "\\|").replace("`", "'")

            mine = sorted(shown(s) + "\0" + g + "\0" + str(len(i)) for s, t in table.items() for g, i in t.items())
            self.assertEqual(sorted("\0".join(r) for r in rows), mine)

    def test_a_raw_export_holds_its_own_case_s_words(self):
        """Every word of the file's fenced code is in the raw export, but for the cases listed with the reason; and
        the export shares at least as many words with its own case's file as with any other case's, but for the
        cases listed, each with the case it is nearer to. Words are runs of three letters or digits and more, info
        strings left out; a word of the file the export lacks counts against. An export put under another case is
        caught unless the two files hold the same words."""
        def words(text: str) -> collections.Counter:
            return collections.Counter(WORD3.findall(re.sub(r"^([ \t>]*(?:`{3,}|~{3,}))[^\n]*$", r"\1", text,
                                                            flags=re.M)))
        gone = {}
        for case_id, rec in RECORDS.items():
            if "raw" not in rec or rec["feature"] != "code block":
                continue
            export = collections.Counter(re.findall(r"[^\W_]{2,}", rec["raw"]["observed"]["import"]["export"]["text"]))
            code = collections.Counter(w for m in FENCED.finditer(rec["input"]["text"])
                                       for w in re.findall(r"[^\W_]{2,}", m.group(2)))
            if code - export:
                gone[case_id] = sorted(code - export)
        self.assertEqual(set(gone), set(CODE_WORDS_GONE) & set(RECORDS), gone)
        files = {case_id: words(rec["input"]["text"]) for case_id, rec in RECORDS.items()}
        sizes = {case_id: sum(c.values()) for case_id, c in files.items()}
        nearer = {}
        for case_id, rec in RECORDS.items():
            if "raw" not in rec:
                continue
            export = words(rec["raw"]["observed"]["import"]["export"]["text"])

            def score(other: str) -> int:
                shared = sum((export & files[other]).values())
                return shared - (sizes[other] - shared)

            own = score(case_id)
            best = max(files, key=lambda i: (score(i), i == case_id))
            if score(best) > own:
                nearer[case_id] = best
        self.assertEqual({k: nearer.get(k) for k in set(nearer) | (set(NEARER_TO_ANOTHER) & set(RECORDS))},
                         {k: v for k, v in NEARER_TO_ANOTHER.items() if k in RECORDS})

    def test_a_changed_word_changes_one_line_of_the_export(self):
        """D01 changes one word in the Doc. On each layer the export before it and the export after it have as
        many lines and differ in one, which holds the new word only after. This ties the import's export (and the
        export after `init`) to a second stored text made by another read: one of the two changed alone, as a
        footnote put elsewhere would be, fails here."""
        seen_cases = 0
        for case_id, rec in RECORDS.items():
            for layer, group, first in (("raw", "edits", "import"), ("tool", "doc_edits", "init")):
                seen = rec.get(layer, {}).get("observed") or {}
                entry = (seen.get(group) or {}).get("D01")
                if not entry or "error" in entry or "requests" not in entry or first not in seen:
                    continue
                if layer == "raw":
                    before, after = entry.get("before", seen["import"])["export"]["text"], \
                        entry["after"]["export"]["text"]
                else:
                    before, after = seen["init"]["export_after"]["text"], entry["export_after_edit"]["text"]
                a, b = before.split("\n"), after.split("\n")
                label = f"{case_id} {layer}"
                self.assertEqual(len(a), len(b), label)
                differ = [(x, y) for x, y in zip(a, b) if x != y]
                self.assertEqual(len(differ), 1, label)
                self.assertNotIn(entry["edit"]["text"], differ[0][0], label)
                self.assertIn(entry["edit"]["text"], differ[0][1], label)
                seen_cases += 1
        if IN_TREE:
            self.assertEqual(seen_cases, 636)

    def test_the_words_an_edit_put_in_are_in_the_export_after_it(self):
        """Every applied Doc edit that inserted text, on both layers: each word of that text is in the export
        read after the edit. (A U+000B put in is in that export in about half the cases, so nothing is asked of
        it.)"""
        checked = 0
        for case_id, layer, edit_id, entry, _ in every_doc_edit():
            if "error" in entry or layer not in ("raw", "tool"):
                continue
            after = entry["after"]["export"] if layer == "raw" else entry.get("export_after_edit")
            if after is None:
                continue
            for request in entry["requests"]:
                for word in WORD3.findall(request.get("insertText", {}).get("text", "")):
                    self.assertIn(word, after["text"], f"{case_id} {layer} {edit_id}")
                    checked += 1
        self.assertTrue(checked or not IN_TREE)

    def test_the_events_are_as_many_as_the_runs_counted(self):
        """Each run in the status file says how many events it left, written as the run ended. The case files
        hold that many events of this recorder, in `events` or, for a case recorded again since, in
        `earlier_events`. An event taken out of a case file with its digest leaves the run's count behind."""
        if not IN_TREE:
            self.skipTest("a smoke record's runs were begun over")
        said = sum(run.get("events", 0) for run in STATUS["runs"])
        version = STATUS["recorder"]["version"]
        began = min(run["started"] for run in STATUS["runs"])
        held = sum(1 for rec in RECORDS.values() for e in rec["events"])
        held += sum(1 for rec in RECORDS.values() for e in rec["earlier_events"]
                    if e["recorder"] == version and e["at"] >= began)
        self.assertEqual(held, said)

    def test_an_event_s_cause_is_the_text_of_its_kind(self):
        """`cause` is a fixed text for a transient read and for a run that rests on an unsettled read, and for an
        error met in a command it is the kind of the error the event holds in `sent`. Only a run that differs has
        a cause decided by comparing two runs (`cause_of()`), which another test computes again."""
        for case_id, rec in RECORDS.items():
            for n, event in enumerate(rec["events"], 1):
                label = f"{case_id} event {n}"
                if event["kind"] in CAUSE_OF_KIND:
                    self.assertEqual(event["cause"], CAUSE_OF_KIND[event["kind"]], label)
                elif event["kind"] == "error_in_command":
                    self.assertIn(event["cause"], {f"Google's answer: {x['kind']}" for x in event["sent"]}, label)
                else:
                    self.assertIn(event["kind"], ("run_differs", "no_two_runs_agree", "reset_differs"), label)

    @unittest.skipUnless(IN_TREE, "the README's block is of the repository's record")
    def test_the_readme_s_one_off_runs_are_the_events_that_say_md2gdoc_acted(self):
        """The index's count, and how many are of this recording, counted here from `acted` in the two lists of
        events of every case file."""
        now = sum(1 for rec in RECORDS.values() for e in rec["events"] if e.get("acted"))
        earlier = sum(1 for rec in RECORDS.values() for e in rec["earlier_events"] if e.get("acted"))
        said = re.search(rf"^{re.escape(report.INDEX)}: (\d+), (\d+) of this recording and (\d+) of the\s+earlier",
                         readme_block(), re.M)
        self.assertEqual(tuple(int(n) for n in said.groups()), (now + earlier, now, earlier))
        self.assertEqual(len(STATUS["summary"]["md2gdoc_acted_on_a_one_off_answer"]), now + earlier)

    @unittest.skipUnless(IN_TREE, "the README's hand-written part is of the repository's record")
    def test_what_did_not_finish_is_said_by_hand_with_its_reason(self):
        """The status file alone holds why a section did not finish, and the block is written from it. The
        hand-written part names each such case in a paragraph that quotes the reason, so the status file's word
        cannot change alone."""
        paragraphs = [re.sub(r"\s+", " ", x) for x in readme_parts()[0].split("\n\n")]
        left = [(case_id, name, part) for case_id, parts in STATUS["cases"].items() for name, part in parts.items()
                if part["status"] != "finished"]
        for case_id, name, part in left:
            self.assertTrue(any(case_id in x and f"`{part['why']}`" in x for x in paragraphs),
                            f"{case_id} {name}: no paragraph of the README's hand-written part names the case "
                            f"with the reason `{part['why']}`")
        self.assertEqual(len(left), int(re.search(r"Sections not finished, so not in the record: (\d+)",
                                                  readme_block()).group(1)))


class HandSteps(unittest.TestCase):
    """tests/roundtrip/hand.py, the only way a hand edit is run: its table, its guards, and every run of every
    step taken from its first line to the entry with the record's own answers in place of a Doc and a person. What
    a person's edit does in a Doc is not tested here or anywhere: no hand edit is recorded yet."""

    def test_the_table(self):
        self.assertEqual(sorted(hand.STEPS, key=lambda k: int(k[1:])), [f"H{n}" for n in range(1, 31)])
        self.assertEqual(hand.FIRST, hand.FIRST_TEN_MINUTES)
        self.assertEqual(hand.FIRST_TEN_MINUTES, ("H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8", "H18", "H19"))
        for step_id, step in hand.STEPS.items():
            with self.subTest(step=step_id):
                self.assertEqual(step["kind"], cases.HAND_STEPS[step_id]["kind"])  # the same thing is asked
                self.assertEqual(step["api"], cases.HAND_STEPS[step_id]["api"])
                self.assertEqual(step["case"], cases.HAND_STEPS[step_id].get("case", cases.HAND_CASE))
                self.assertIn(step["case"], RECORDS)
                self.assertTrue(step["runs"])
                told = " ".join(x for run in step["runs"] for x in run["do"]
                                + [y for stage in run.get("then", []) for y in stage.get("do", [])])
                # what could not be done as the frozen steps said it
                for gone in ("--footer", "a second time", "in the note", "person chip and", "a web page"):
                    self.assertNotIn(gone, told.replace("no person chip and no file chip", ""))
                for run in step["runs"]:
                    self.assertEqual(bool(run["what"]), len(step["runs"]) > 1)  # runs are told apart
                    if "then" in run or "typing" in run or step.get("footer"):
                        self.assertEqual(step.get("layer"), "tool")
                        self.assertRaises(SystemExit, hand.layer_of, step, "raw")
                    for old, _ in [stage["change"] for stage in run.get("then", []) if "change" in stage] + \
                            ([run["typing"]["change"]] if "typing" in run else []):
                        self.assertIn(old, cases.BY_ID[step["case"]]["markdown"])
        for step_id in ("H7", "H13", "H25", "H26"):  # what the edit leaves outside the body stays in no reused Doc
            self.assertTrue(hand.STEPS[step_id]["own_doc"])
        self.assertTrue(hand.STEPS["H24"]["footer"])
        self.assertEqual(len(hand.STEPS["H24"]["runs"]), 4)
        self.assertEqual(len(hand.STEPS["H18"]["runs"]), 6)  # one key a run
        self.assertEqual(sum(len(hand.STEPS[k]["runs"]) for k in hand.FIRST_TEN_MINUTES), 16)
        need = 1 + sum(hand.docs_needed(s, hand.layer_of(s, None)) * len(s["runs"]) for s in hand.STEPS.values())
        self.assertEqual(need, 13)
        self.assertLessEqual(need, rt.DOCS_LIMIT - 942)  # 942 were counted when the recording ended

    def test_no_person_reaches_an_entry(self):
        doc = {"body": {"content": [{"paragraph": {"elements": [{"person": {"personProperties": {"name": "N"}}}]}}]}}
        self.assertTrue(hand.refused({"after": {"documents.get": doc}}))
        self.assertTrue(hand.refused({"after": {"export": {"text": "write to someone@corp.invalid"}}}))
        self.assertTrue(hand.refused({"x": [{"richLinkProperties": {"title": "Budget", "uri": "https://d.test/1"}}]}))
        self.assertEqual(hand.refused({"x": [{"richLinkProperties": {"uri": "https://example.com/page"}}]}), [])
        step = hand.STEPS["H12"]
        entry = {"kind": step["kind"], "before": {"export": {"text": "Para before the block."}},
                 "after": {"export": {"text": "Para before the block. Zebediah Quux, https://example.com/page"}}}
        self.assertEqual(hand.new_words(entry, step["runs"][0], cases.BY_ID["PA-001"]), ["quux", "zebediah"])
        answers = iter(["no"])
        with patch("builtins.print"):
            self.assertFalse(hand.checked(entry, step["runs"][0], cases.BY_ID["PA-001"], lambda _: next(answers)))
            self.assertTrue(hand.checked(entry, step["runs"][0], cases.BY_ID["PA-001"], lambda _: "yes"))
        self.assertEqual(entry["words_seen_by_the_person"], ["quux", "zebediah"])
        # the note and an answer typed at the terminal are read the same way, and the Doc's JSON keys are not
        entry = {"kind": step["kind"], "note": "Asked Wilhelmina", "before": {"export": {"text": "Para."}},
                 "after": {"export": {"text": "Para."}, "documents.get": {"body": {"paragraphStyle": "x"}}},
                 "stages": [{"stage": "s", "answer": "Bartholomew saw it", "export_after": {"text": "Para."}}]}
        self.assertEqual(hand.new_words(entry, step["runs"][0], cases.BY_ID["PA-001"]),
                         ["asked", "bartholomew", "saw", "wilhelmina"])
        self.assertTrue(hand.refused({"note": "ask someone@corp.invalid"}))

    def test_every_run_of_every_step_makes_an_entry(self):
        """With the record's answers for the Doc and the person: each run gets from its first line to an entry
        that holds its run number, the note, this file's sha256, and on the tool layer the `sync` and each stage
        after it; and a Doc that did not change stores nothing."""
        sha = hand.own_sha256()
        made = 0
        commit = rt.tool_commit()  # a git command each time it is asked
        self.enterContext(patch.object(rt, "tool_commit", lambda: commit))
        for step_id, step in hand.STEPS.items():
            case, layer = cases.BY_ID[step["case"]], hand.layer_of(step, None)
            rec = copy.copy(RECORDS[step["case"]])
            rec["hand"] = {"route": "hand", "edits": []}
            for n, run in enumerate(step["runs"], 1):
                asked: list[str] = []

                def ask(prompt: str) -> str:
                    asked.append(prompt)
                    return "an answer"

                with self.subTest(step=step_id, run=n), patch("builtins.print"):
                    bench = hand.DryBench(case, layer, step, rec)
                    entry = hand.make(step_id, n, layer, bench, rec, "a note", ask, wait=lambda _: None)
                    self.assertEqual((entry["step"], entry["run"], entry["of_runs"], entry["note"], entry["layer"]),
                                     (step_id, n, len(step["runs"]), "a note", layer))
                    self.assertEqual(entry["hand_py_sha256"], sha)
                    self.assertTrue(stamp_holds(STATUS["recorder"], entry["recorder"]))  # PT-080's record.py
                    self.assertEqual(entry["do"], run["do"])
                    self.assertEqual(entry["route"][0], "files.update" if hand.docs_needed(step, layer) == 0
                                     else "files.create")
                    self.assertEqual("sync" in entry or "sync_while_typing" in entry, layer == "tool")
                    self.assertEqual("sync_while_typing" in entry, "typing" in run)
                    self.assertEqual([x["stage"] for x in entry.get("stages", [])],
                                     [x["stage"] for x in run.get("then", [])])
                    for stage, kept in zip(run.get("then", []), entry.get("stages", [])):
                        self.assertIn("sync", kept)
                        self.assertEqual(kept.get("answer"), "an answer" if "ask" in stage else None)
                        self.assertEqual("doc_before_sync" in kept, "do" in stage)
                    self.assertEqual(len(asked), 1 + ("typing" in run) + sum(("do" in x) + ("ask" in x)
                                                                             for x in run.get("then", [])))
                    self.assertEqual(hand.refused(entry), [])
                    rec["hand"]["edits"].append(entry)
                    again = hand.make(step_id, n, layer, hand.DryBench(case, layer, step, rec), rec, "", ask,
                                      wait=lambda _: None)
                    self.assertEqual(again["again"], 2)
                    same = hand.DryBench(case, layer, step, rec)
                    same.after = same.open()
                    self.assertIsNone(hand.make(step_id, n, layer, same, rec, "", ask, wait=lambda _: None))
                    made += 1
        self.assertEqual(made, 46)

    @unittest.skipUnless(os.environ.get("MD2GDOC_ROUNDTRIP_ALL") and IN_TREE, "minutes: a copy of the record, "
                         "packed again, and every test run on it; with MD2GDOC_ROUNDTRIP_ALL")
    def test_the_record_with_two_hand_entries_stored_still_passes(self):
        """What the first real hand edits will do to the record, tried on a copy: two entries stored as `run`
        stores them (one on the raw layer, one on the tool layer with a Doc of its own), the record packed again,
        the README's block made from it, every test of this file with the copy as the record, and then a dry
        run on top of the stored entries."""
        import shutil
        import subprocess
        with tempfile.TemporaryDirectory(prefix="md2gdoc-roundtrip-handsim-") as tmp:
            copy_dir = Path(tmp) / "record"
            shutil.copytree(rt.RECORD_DIR, copy_dir)
            env = {**os.environ, "MD2GDOC_ROUNDTRIP_RECORD": str(copy_dir)}
            env.pop("MD2GDOC_ROUNDTRIP_ALL")
            script = (
                "import sys\n"
                f"sys.path[:0] = [{str(rt.HERE)!r}, {str(ROOT)!r}]\n"
                "import hand, record as rt, cases, report\n"
                f"assert str(rt.RECORD_DIR) == {str(copy_dir)!r} and rt.STATUS_FILE.parent == rt.RECORD_DIR\n"
                "held = rt.load_status()['summary']['hand_edits']  # the hand edits the record holds already\n"
                "made = sum(r.get('docs_created') or 0 for r in rt.load_status()['runs'] if r.get('hand'))\n"
                "for step_id, docs in (('H8', 0), ('H20', 1)):\n"
                "    step = hand.STEPS[step_id]; case = cases.BY_ID[step['case']]; layer = hand.layer_of(step, None)\n"
                "    rec = rt.load_record(case['id'])\n"
                "    entry = hand.make(step_id, 1, layer, hand.DryBench(case, layer, step, rec), rec, 'a note',\n"
                "                      lambda p: '', wait=lambda s: None)\n"
                "    assert hand.checked(entry, step['runs'][0], case, lambda p: 'yes')\n"
                "    hand.store_entry(rec, entry, f'hand.py run {step_id} --run 1 --case {case[\"id\"]} "
                "--layer {layer}', rt.now(), 5, {'calls': {'files.export': 3}, 'tried_again': 0,\n"
                "                     'docs_created': docs}, count=False)\n"
                "rt.cmd_repack(None)\n"
                "status = rt.load_status()\n"
                "block = ' '.join(report.generated(status, report.records()).split())\n"
                "assert f'Hand edits: {held + 2}.' in block, 'the block does not count the two'\n"
                "assert f'the hand edits {made + 1}' in block, 'the hand Doc is not counted apart'\n"
                "assert status['summary']['hand_edits'] == held + 2\n")
            done = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr[-3000:])
            done = subprocess.run([sys.executable, "-m", "unittest", "tests.test_roundtrip"], env=env, cwd=ROOT,
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr[-6000:])
            # last, since a dry run stores a third entry and leaves the copy's counts to a later packing
            done = subprocess.run([sys.executable, str(rt.HERE / "hand.py"), "dry", "--inside", "H8"], env=env,
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr[-3000:])

    def test_a_dry_run_stores_and_leaves_the_record_alone(self):
        """`hand.py dry` in a process of its own: the entry goes through the recorder's own save into a temporary
        folder and is read back. One step here; every step with MD2GDOC_ROUNDTRIP_ALL, which takes two minutes."""
        import subprocess
        steps = [] if os.environ.get("MD2GDOC_ROUNDTRIP_ALL") else ["H8"]
        before = {f.name: (f.stat().st_mtime_ns, f.stat().st_size) for f in rt.RECORD_DIR.iterdir()}
        done = subprocess.run([sys.executable, str(rt.HERE / "hand.py"), "dry", *steps], capture_output=True,
                              text=True)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])
        self.assertIn(f"{46 if not steps else 1} runs of {30 if not steps else 1} steps", done.stdout)
        self.assertEqual({f.name: (f.stat().st_mtime_ns, f.stat().st_size) for f in rt.RECORD_DIR.iterdir()}, before)


def not_in(missing: list[str], text: str) -> list[str]:
    """The words of a Doc that a text lacks even with its emphasis marks and escapes taken out: `2*3*4` is `234`
    in a Doc, the 3 in italics, and the export writes the asterisks back; a form feed inside a word is gone from
    the Doc (CB-309), and so are a tag (`H<sub>2</sub>O`, HT-011) and a character reference (EN-585)."""
    bare = re.sub(r"[*_~`\\\x0c]|<[^>]+>|&#?\w+;", "", text)
    return [w for w in missing if w not in bare]


READS = ("export", "get_doc", "version")  # the calls that read the Doc; every other call writes it


def clone(value):
    """A deep copy of a value of the record, JSON's kinds alone: the same as copy.deepcopy, in about a quarter of its
    time, which the replay of every recorded command spent most of."""
    return pickle.loads(pickle.dumps(value, pickle.HIGHEST_PROTOCOL))


class NewWrite(BaseException):
    """SettledDrive, told that a command may go past what the record holds, met a write the record has no answer
    to. A BaseException, as UnrecordedInput is, so that nothing inside md2gdoc swallows it."""


class SettledDrive(rt.ReplayDrive):
    """ReplayDrive for an md2gdoc that takes settled reads (PD-005, R1): release 0.1.0 read the export once where
    this one reads `documents.get` and the export twice, so the calls are no longer the recorded ones, one for one.
    A write is still answered only in the recorded order and only for the recorded input, byte for byte. A read is
    answered from the record too, by one assumption, and here is all of it:

    Between two writes of a command the Doc is in one state, and the reads the record holds of that state, the
    `stretch`, are reads of it in any order and any number. So a read is answered by the first read of its kind
    and input the stretch still holds; when the stretch holds none, by the last one of its kind and input already
    given from it, again; and nothing else. A recorded read the command no longer makes is passed over at the next
    write, or left at the end, and is listed in `unmade`: it is never a write.

    Two reads the record holds outside the command's own calls are reads of a state of the command as well, and
    are given in:
    - `after`, of the state after the command's last write: 0.1.0 read no `documents.get` there, and the recorder
      read one right after the command (the entry's `documents.get`). Where the recorder stored none, because the
      export came out as before the command, the last `documents.get` the command itself was given stands in, and
      `stood_in` counts it: that one is an assumption about the Doc, not a recorded read.
    - `before`, of the state before the command's first write, for a recorded command that made no call at all.

    `no_comments` answers a read of the Doc's comments that the stretch does not hold with the body of the last
    `documents.get` given and no comment: the recorder put no comment on any Doc, and no comments read of the
    record holds one (tests/test_release_a.py checks that). It is for a command a rule changes on purpose, where
    the new command replaces a Doc release 0.1.0 left alone; `stood_in` counts it too.

    `inject` puts a text in place of the answer to the nth export the command reads, counted from 0: a one-off read.
    With `open_end`, a write the record does not hold ends the command with NewWrite and is kept in `new_write`,
    for a command a rule changes on purpose; without it such a write is UnrecordedInput, as in ReplayDrive."""

    def __init__(self, traffic: list[dict], doc_id: str | None = None, after: dict | None = None,
                 before: dict | None = None, inject: dict | None = None, open_end: bool = False,
                 no_comments: bool = False):
        super().__init__([], doc_id)
        self.left = clone(list(traffic))  # as ReplayDrive keeps it, by a faster copy than its deepcopy
        self.after, self.before, self.inject, self.open_end = after or {}, before or {}, inject or {}, open_end
        self.no_comments = no_comments
        self.given: list[dict] = []  # the reads of this stretch already answered
        self.unmade: list[dict] = []
        self.calls: list[str] = []
        self.wrote = self.exports = self.stood_in = self.repeated = 0
        self.last_doc: dict | None = None
        self.new_write: tuple[str, dict] | None = None

    def _next(self, call: str, args: dict):
        self.calls.append(call)
        if call not in READS:
            return self._write(call, args)
        if call == "export":
            self.exports += 1
            if self.exports - 1 in self.inject:
                return rt.T(self.inject[self.exports - 1])
        args = self.masker.mask(args)
        if self.doc_id is not None and args["doc_id"] != self.doc_id:
            raise rt.UnrecordedInput(f"{call} was called for the Doc {args['doc_id']!a}, not the case's")
        args["doc_id"] = "DOC"
        stretch = next((n for n, c in enumerate(self.left) if c["call"] not in READS), len(self.left))
        same = lambda c: c["call"] == call and rt.canonical(c["args"]) == rt.canonical(args)
        want = next((c for c in self.left[:stretch] if same(c)), None)
        if want is not None:
            self.left.remove(want)
            self.given.append(want)
        else:
            want = next((c for c in reversed(self.given) if same(c)), None)
            self.repeated += want is not None
        if want is None:
            held = self.after if self.wrote and stretch == len(self.left) else self.before if not self.wrote else {}
            if call in held and not args.get("comments"):
                want = {"call": call, "args": args, "result": clone(held[call])}
            elif call == "get_doc" and self.last_doc is not None and (
                    self.no_comments if args["comments"] else self.wrote and stretch == len(self.left)):
                want = {"call": call, "args": args, "result": self.last_doc}
                if args["comments"]:  # the form a comments read comes in, of the same body, no comment in it
                    tab = {"documentTab": {"body": self.last_doc["documents.get"]["body"]}}
                    want["result"] = {"documents.get": {"tabs": [tab]}}
                self.stood_in += 1
            else:
                raise rt.UnrecordedInput(f"{call} was called with {args!a}: the round-trip record holds no read of "
                                         f"this kind of the state the Doc is in at this place of the command")
            self.given.append(want)
        if "error" in want:
            raise rt.ReplayHttpError(want["error"]["status"], want["error"]["message"])
        if call == "get_doc" and not args["comments"]:
            self.last_doc = want["result"]
        return clone(want["result"])

    def _write(self, call: str, args: dict):
        while self.left and self.left[0]["call"] in READS:
            self.unmade.append(self.left.pop(0))
        self.given = []
        try:
            answer = super()._next(call, args)
        except rt.UnrecordedInput:
            if not self.open_end:
                raise
            self.new_write = (call, self.masker.mask(args))
            raise NewWrite(call) from None
        finally:
            self.wrote += 1
        return answer


def held_after(rec: dict) -> dict:
    """For each command `rt.tool_commands` gives of a case, by its label: the reads the record holds of the Doc
    after it, which the recorder took right after the command; and the scenario's entry."""
    out: dict = {}

    def reads(node: dict) -> dict:
        doc = node.get("documents.get")
        return {"get_doc": {"documents.get": doc.get("documents.get", doc)}} if doc else {}

    def part(label: str, seen: dict) -> None:
        out[f"{label}/init"] = reads(seen["init"])
        entries = [("sync_again", seen.get("sync_again"))]
        for key in ("doc_edits", "file_edits"):
            entries += [(f"{key}/{edit_id}", entry) for edit_id, entry in seen.get(key, {}).items()]
        for name, entry in entries:
            if entry:
                out[f"{label}/{name}"] = reads(entry)
                for more in ("resolved", "sync_second"):
                    if more in entry:
                        out[f"{label}/{name}/{more}"] = reads(entry[more])

    if "tool" in rec:
        part("tool", rec["tool"]["observed"])
    for n, run in enumerate(rec.get("tool_footer", {}).get("runs", []), 1):
        part(f"tool_footer/run {n}", run["observed"])
    return out


def with_own_ends(before: str | None, after: str | None) -> str | None:
    """The file a recorded command left, as md2gdoc leaves it now: release 0.1.0, which the record ran, wrote a file of
    old-Mac or mixed line ends with one kind throughout; since PT-066's plan step 8 each line keeps its own
    (`own_lines`, held on its own by tests/test_own_bytes.py). Any other file is the record's, byte for byte."""
    ends = set(re.findall(r"\r\n|\r|\n", before or ""))
    if not before or not after or ends <= {"\n"} or ends == {"\r\n"}:
        return after
    return md2gdoc.own_lines(before, after.replace("\r\n", "\n").replace("\r", "\n"))


def replay_settled(folder: Path, command: dict, file_before: str, state_before: dict | None,
                   when: str | None = None, **how) -> tuple[dict, SettledDrive | None]:
    """`rt.replay_command`, the recorder's own, with SettledDrive standing where its ReplayDrive stands; `how` is
    SettledDrive's. Returns what the command gave and the fake. A command ended by NewWrite gives exit None and the
    crash's type."""
    made: list[SettledDrive] = []

    def fake(traffic, doc_id=None):
        made.append(SettledDrive(traffic, doc_id, **how))
        return made[-1]

    # argparse asks gettext for each help text as md2gdoc builds its parser, and gettext looks on disk for a catalog
    # each time: half of a replay's time. The texts are argparse's own, and no command here prints one.
    with patch.object(rt, "ReplayDrive", fake), patch.object(argparse, "_", lambda message: message):
        try:
            got = rt.replay_command(folder, command, file_before, state_before, when)
        except NewWrite:
            md = folder / rt.FILE_NAME
            masker = rt.Masker()
            got = {"exit": None, "stdout": None, "stderr": None, "crash": {"type": "NewWrite"},
                   "file": masker.text(md.read_bytes().decode("utf-8", errors="surrogateescape")),
                   "state": rt.stored_state(md, masker), "left": made[-1].left}
    return got, made[-1]


def scenario_of(rec: dict, label: str) -> dict:
    """The record's entry of the scenario a command's label names: `init`, `sync_again` or an edit."""
    parts = label.split("/")
    seen = rec["tool"]["observed"] if parts[0] == "tool" else \
        rec["tool_footer"]["runs"][int(parts[1].split()[1]) - 1]["observed"]
    rest = parts[1:] if parts[0] == "tool" else parts[2:]
    return seen[rest[0]] if rest[0] in ("init", "sync_again") else seen[rest[0]][rest[1]]


R8_FILES = ("CB-510", "FT-003", "FT-564")  # the files release 0.1.0 read a footer in and the footer's rule does not
R8_EDITS = ("D80", "F80")  # text typed on the line of the footer's label, in the Doc and in the file


def changed_on_purpose(rec: dict) -> dict:
    """The recorded commands a rule of release A (PD-005) changes on purpose, as {label: the rule}, told from the
    record alone and not from what md2gdoc does now. Every other command must give the recorded result, byte for
    byte; these are asserted one by one in tests/test_release_a.py.

    - "markers" (R7's marker rule): release 0.1.0 refused the command for conflict markers though the state held
      no conflict, so the marker lines are the file's own text.
    - "footer" (R8): any command of the three files of R8_FILES, whose own text 0.1.0 took for a footer at `init`
      and removed, and the edits of R8_EDITS with the syncs after them, where 0.1.0 read a footer that holds this
      Doc's address as body because of a word typed after its label.
    - "cure" (cause 2's cure): the first sync after an edit of the file alone, the Doc as `init` left it, where
      0.1.0 read the Doc's text with the edited file's fences and so not as the last sync had read it, and then
      either called a conflict or wrote the file anew.
    - "unchanged" (the same cure, `md2gdoc.doc_form`): a command whose state holds other fences' languages in
      `local` than in `snapshot`, where the Doc's export reads as the snapshot with the snapshot's own languages
      and not with those of `local`, which 0.1.0 read it with: an unchanged Doc that 0.1.0 read as changed.
    - "held" (a change no Doc holds, `md2gdoc.doc_holds`): an edit of the file alone that changed nothing but a
      closed fence's language or spelling, for which 0.1.0 wrote the Doc.
    - "control" (R9's refusal of control characters, PT-088): an `init`, `sync` or `push` of a file that holds one
      (`md2gdoc.CONTROL`) of the case's own input, which 0.1.0 sent to Google; refused now before any call,
      whatever else a rule says.
    - "taken" (`md2gdoc.controls_taken`, PT-088): a command that wrote into the file a control character of the
      Doc's export, a U+000B Google gives for a hard break in code or a cell, which md2gdoc now writes as a line
      break or a space; and "after taken", the `sync`, `push` or `init` after it, which starts from the file 0.1.0
      wrote, holding that character, so refused, and is run from what md2gdoc writes now instead."""
    out: dict = {}
    for label, command, before, state, file_after, _, _ in rt.tool_commands(rec):
        parts = label.split("/")
        edit = next((p for p in parts if re.fullmatch(r"[DF]\d+", p)), None)
        exports = [c["result"]["text"] for c in command["traffic"] if c["call"] == "export" and "result" in c]
        own = md2gdoc.CONTROL.search(rec["input"]["text"])
        if command["argv"][0] in ("init", "sync", "push") and "--doc" not in command["argv"] \
                and md2gdoc.CONTROL.search(before or ""):
            out[label] = "control" if own else "after taken"
        elif not own and md2gdoc.CONTROL.search(file_after or "") and any(md2gdoc.CONTROL.search(x) for x in exports):
            out[label] = "taken"
        elif rec["id"] in R8_FILES or edit in R8_EDITS:
            out[label] = "footer"
        elif state and "pending" not in state and "holds conflict markers" in command["stderr"]["text"]:
            out[label] = "markers"
        elif state and exports and "file_edits" in parts and parts[-1] == edit:
            entry = scenario_of(rec, label)
            init = scenario_of(rec, label.split("/file_edits/")[0] + "/init")
            body = lambda text: md2gdoc.split_footer(md2gdoc.normalize(text), state["doc_id"])[0]
            if "doc_edit" not in entry and exports[0] == init["export_after"]["text"] \
                    and md2gdoc.normalize(exports[0], before) != md2gdoc.normalize(exports[0], state["local"]["text"]) \
                    and (command["exit"] == 2 or body(file_after) != body(before)):
                out[label] = "cure"
        if label not in out and state and "file_edits" in parts and parts[-1] == edit \
                and "doc_edit" not in scenario_of(rec, label) \
                and any(c["call"] in ("update", "batch_update") for c in command["traffic"]):
            body = md2gdoc.split_footer(md2gdoc.normalize(before), state["doc_id"])[0]
            if body != state["local"]["text"] and md2gdoc.doc_holds(body) == md2gdoc.doc_holds(state["local"]["text"]):
                out[label] = "held"
        if label not in out and state and exports and "pending" not in state:
            snapshot, local = state["snapshot"]["text"], state["local"]["text"]
            read = lambda src: md2gdoc.split_footer(md2gdoc.normalize(exports[0], src), state["doc_id"])[0]
            if read(snapshot) == snapshot != read(local):
                out[label] = "unchanged"
    return out


class Replay(unittest.TestCase):
    """Each recorded md2gdoc command run again offline. The fake stands where the real Drive stood."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def tool_records(self):
        found = [(i, r) for i, r in RECORDS.items() if "tool" in r and not r["tool"]["observed"]["init_failed"]]
        self.assertTrue(found, "no case with a recorded tool layer")
        return found

    def test_each_recorded_command_gives_the_recorded_output_file_and_state(self):
        """The same exit code, output, file and state file, and every recorded write made: so the answers of Google
        the record holds for a command are the ones that lead md2gdoc to what the record says it did. The commands
        a rule of release A changes on purpose are left to tests/test_release_a.py, which names each."""
        ran, chosen = 0, costly_cases(every_full=True)
        for case_id in chosen:
            after = held_after(RECORDS[case_id])
            changed = changed_on_purpose(RECORDS[case_id])
            for label, command, before, state, file_after, state_after, when in rt.tool_commands(RECORDS[case_id]):
                if label in changed:
                    continue
                with self.subTest(case=case_id, command=label):
                    got, fake = replay_settled(self.folder, command, before, state, when, after=after[label])
                    self.assertEqual((got["crash"] or {}).get("type"), command.get("crash", {}).get("type"))
                    self.assertEqual(got["exit"], command["exit"])
                    self.assertEqual(got["stdout"], command["stdout"]["text"])
                    self.assertEqual(got["stderr"], command["stderr"]["text"])
                    self.assertEqual(got["file"], with_own_ends(before, file_after))
                    if state_after is not None:
                        self.assertEqual(got["state"], state_after)
                    self.assertEqual([c["call"] for c in got["left"] if c["call"] not in READS], [],
                                     "recorded writes the command did not make")
                    ran += 1
        self.assertGreater(ran, len([i for i in chosen if "tool" in RECORDS[i]]))

    def test_input_that_was_not_recorded_is_refused_by_name(self):
        case_id, rec = self.tool_records()[0]
        init = rec["tool"]["observed"]["init"]["command"]
        with self.assertRaises(rt.UnrecordedInput) as caught:
            rt.replay_command(self.folder, init, rec["input"]["text"] + "\nA line nobody recorded.\n", None)
        self.assertIn("create was called with input the round-trip record does not hold", str(caught.exception))
        self.assertIn("A line nobody recorded.", str(caught.exception))

    def test_a_call_past_the_recorded_ones_is_refused(self):
        with self.assertRaises(rt.UnrecordedInput):
            rt.ReplayDrive([]).export("0" * 44)

    def test_a_call_for_another_doc_is_refused(self):
        traffic = [{"call": "export", "args": {"doc_id": "DOC"}, "result": rt.T("x\n")}]
        self.assertEqual(rt.ReplayDrive(traffic, "0" * 44).export("0" * 44), "x\n")
        with self.assertRaises(rt.UnrecordedInput):
            rt.ReplayDrive(traffic, "0" * 44).export("0" * 43 + "1")


def paragraph(start: int, text: str) -> dict:
    return {"startIndex": start, "endIndex": start + len(text), "paragraph": {"elements": [
        {"startIndex": start, "endIndex": start + len(text), "textRun": {"content": text}}]}}


class Edits(unittest.TestCase):
    DOC = {"body": {"content": [{"endIndex": 1, "sectionBreak": {}}, paragraph(1, "Para one.\n"),
                                paragraph(11, MARK + "alpha = 1\n"), paragraph(22, "beta = 2\n"),
                                paragraph(31, MARK + "\n")]}}
    RUN = {"body": {"content": [{"endIndex": 1, "sectionBreak": {}}, paragraph(1, "Para one.\n"),
                                paragraph(11, f"alpha = 1{VT}beta = 2\n")]}}

    def plan(self, **edit):
        return rt.plan_doc_edit(self.DOC, edit)[0]

    def test_a_doc_edit_finds_its_place_by_the_needle(self):
        self.assertEqual(self.plan(op="replace", where="alpha", text="X"), [
            {"deleteContentRange": {"range": {"startIndex": 12, "endIndex": 17}}},
            {"insertText": {"location": {"index": 12}, "text": "X"}}])
        self.assertEqual(self.plan(op="insert", where=MARK, side="after", text="X"),
                         [{"insertText": {"location": {"index": 12}, "text": "X"}}])
        self.assertEqual(self.plan(op="insert", where=MARK, nth=2, side="before", text="X"),
                         [{"insertText": {"location": {"index": 31}, "text": "X"}}])
        self.assertEqual(self.plan(op="delete", where="alpha = 1\n", at="\n"),
                         [{"deleteContentRange": {"range": {"startIndex": 21, "endIndex": 22}}}])
        self.assertEqual(self.plan(op="insert", where="DOC_START", side="before", text="X"),
                         [{"insertText": {"location": {"index": 1}, "text": "X"}}])
        self.assertEqual(self.plan(op="insert", where="DOC_END", side="after", text="X"),
                         [{"insertText": {"location": {"index": 32}, "text": "X"}}])
        self.assertEqual(self.plan(op="bold", where="beta"), [{"updateTextStyle": {
            "range": {"startIndex": 22, "endIndex": 26}, "textStyle": {"bold": True}, "fields": "bold"}}])

    def test_a_doc_edit_says_which_needle_it_used_and_the_indexes_it_gave(self):
        join = {"op": "delete", "where": "alpha = 1", "scope": "break"}
        self.assertEqual(rt.plan_doc_edit(self.DOC, join), (
            [{"deleteContentRange": {"range": {"startIndex": 21, "endIndex": 22}}}],
            {"place": 0, "needle": "alpha = 1", "start": 21, "end": 22, "scope": "break"}))
        reqs, used = rt.plan_doc_edit(self.RUN, join)
        self.assertEqual(reqs, [{"deleteContentRange": {"range": {"startIndex": 20, "endIndex": 21}}}])
        self.assertEqual(used, {"place": 0, "needle": "alpha = 1", "start": 20, "end": 21, "scope": "break"})
        other = {"op": "insert", "where": MARK, "side": "after", "text": "\nIN",
                 "alts": [{"where": "Para one.\n", "text": "IN", "note": "no block"}]}
        self.assertEqual(rt.plan_doc_edit(self.RUN, other), (
            [{"insertText": {"location": {"index": 11}, "text": "IN"}}],
            {"place": 1, "needle": "Para one.\n", "start": 1, "end": 11, "note": "no block", "index": 11}))

    def test_a_scope_is_the_line_or_the_paragraph_around_the_needle(self):
        """A line ends at a paragraph break or at U+000B, a paragraph at a paragraph break alone: so one edit
        finds a code line in a Doc that holds the block as paragraphs and in one that holds it as a code run."""
        def span(doc: dict, scope: str, where: str = "beta") -> tuple:
            used = rt.plan_doc_edit(doc, {"op": "delete", "where": where, "scope": scope})[1]
            return used["start"], used["end"]

        self.assertEqual([span(self.DOC, k) for k in ("line", "line_end", "break", "para", "para_end", "para_break")],
                         [(22, 31), (30, 30), (30, 31), (22, 31), (30, 30), (30, 31)])
        self.assertEqual([span(self.RUN, k) for k in ("line", "line_end", "break", "para", "para_end", "para_break")],
                         [(21, 30), (29, 29), (29, 30), (11, 30), (29, 29), (29, 30)])
        self.assertEqual([span(self.RUN, k, "alpha") for k in ("line", "line_end", "break", "para", "para_end")],
                         [(11, 21), (20, 20), (20, 21), (11, 30), (29, 29)])
        with self.assertRaises(ValueError):
            rt.plan_doc_edit(self.DOC, {"op": "delete", "where": "beta", "scope": "no such scope"})

    def test_a_needle_the_doc_lacks_is_no_edit(self):
        self.assertEqual(rt.plan_doc_edit(self.DOC, {"op": "delete", "where": "gamma"}),
                         (None, "the needle is not in the Doc's text"))
        self.assertEqual(rt.plan_doc_edit(self.RUN, {"op": "insert", "where": MARK, "text": "x"}),
                         (None, "the Doc's text holds no U+E907, the mark this edit is made at"))

    def test_every_standard_edit_of_a_code_line_has_a_needle_for_each_layer(self):
        """The raw layer's Doc holds a code line and a newline, the tool layer's a code run, its lines ended by
        U+000B: the edits that take the line's end with them find both."""
        edits = {e["id"]: e for e in cases.BY_ID["CB-001"]["doc_edits"]}
        for edit_id in ("D03", "D05", "D07", "D21"):
            for doc in (self.DOC, self.RUN):
                self.assertIsNotNone(rt.plan_doc_edit(doc, edits[edit_id])[0], edit_id)

    def test_file_edits(self):
        text = "P\n\n> ```\n> alpha = 1\n> beta = 2\n> ```\n\n* x\n"
        edit = lambda **e: rt.apply_file_edit(text, e)[0]  # noqa: E731
        self.assertIn("> alpha = 1\n> NEW\n> beta", edit(op="insert_line_after", where="alpha = 1", text="NEW"))
        self.assertIn("> ```\n> beta = 2\n", edit(op="delete_line", where="alpha = 1"))
        self.assertIn("> alpha\n>  = 1\n", edit(op="split_line", where="alpha = 1", at="alpha"))
        self.assertIn("> alpha = 1beta = 2\n", edit(op="join_lines", where="alpha = 1"))
        self.assertTrue(edit(op="join_next", where="P").startswith("P> ```\n"))
        self.assertEqual(rt.apply_file_edit(text, {"op": "join_next", "where": "* x"}),
                         (None, "no text follows the needle's line"))
        self.assertTrue(edit(op="insert", where="FILE_END", text="END\n").endswith("* x\nEND\n"))
        self.assertTrue(edit(op="insert", where="FILE_START", text="S\n").startswith("S\nP\n"))
        self.assertIsNone(edit(op="replace", where="gamma", text="x"))

    def test_a_new_line_takes_the_indent_of_the_needle_s_line_and_none_of_its_text(self):
        """F13 once took all that stood before the needle as the indent, and wrote it twice (LE-002, LE-003)."""
        for case_id in ("LE-002", "LE-003", "CB-018"):
            case = cases.BY_ID[case_id]
            f13 = next(e for e in case["file_edits"] if e["id"] == "F13")
            new, _ = rt.apply_file_edit(case["markdown"], f13)
            self.assertEqual(len(new), len(case["markdown"]) + 1, case_id)
            self.assertEqual(new.replace("\n", ""), case["markdown"].replace("\n", ""), case_id)

    @AS_RECORDED
    def test_the_end_of_the_content_is_above_the_footer(self):
        label = md2gdoc.FOOTER_LABEL_OLD
        text = f"A\n\nB\n\n{label}\n\n* x\n"
        end = rt.apply_file_edit(text, {"op": "insert", "where": "FILE_END", "text": "\nE\n"})[0]
        self.assertEqual(end, f"A\n\nB\n\nE\n\n{label}\n\n* x\n")
        last = rt.apply_file_edit(text, {"op": "insert", "where": "FILE_LAST", "text": "\nE\n"})[0]
        self.assertEqual(last, text + "\nE\n")
        doc = {"body": {"content": [{"endIndex": 1, "sectionBreak": {}}, paragraph(1, "Para one.\n"),
                                    paragraph(11, label + "\n"), paragraph(11 + len(label) + 1, "x\n")]}}
        at = lambda where: rt.plan_doc_edit(doc, {"op": "insert", "where": where, "side": "after",  # noqa: E731
                                                  "text": "X"})[0][0]["insertText"]["location"]["index"]
        self.assertEqual(at("DOC_END"), 10)  # before the line end of the last paragraph above the label
        self.assertEqual(at("DOC_LAST"), 11 + len(label) + 2)

    def test_a_join_of_two_lines_is_no_edit_where_the_next_line_is_not_the_one_named(self):
        text = "One.\nTwo.\n\n```\nx\n```\n"
        self.assertEqual(rt.apply_file_edit(text, {"op": "join_lines", "where": "One.", "next": "Two."})[0],
                         "One.Two.\n\n```\nx\n```\n")
        self.assertEqual(rt.apply_file_edit(text, {"op": "join_lines", "where": "Two.", "next": "x"}),
                         (None, "the line the edit names is not the next line"))

    def test_where_an_edit_landed_is_the_paragraphs_that_changed(self):
        before = rt.paragraphs("A\nB\nC\n")
        self.assertEqual(rt.landing(before, rt.paragraphs("A\nB2\nC\n")),
                         {"at": 1, "before": ["B\n"], "after": ["B2\n"]})
        self.assertEqual(rt.landing(before, rt.paragraphs("A\nB\nNEW\nC\n"))["after"], ["NEW\n"])
        self.assertEqual(rt.landing(before, rt.paragraphs("A\nC\n")), {"at": 1, "before": ["B\n"], "after": []})

    def test_where_a_doc_edit_landed_names_what_else_changed_in_the_doc(self):
        reqs, used = rt.plan_doc_edit(self.DOC, {"op": "replace", "where": "alpha", "text": "X"})
        after = {"body": {"content": [{"endIndex": 1, "sectionBreak": {}}, paragraph(1, "Para one.\n"),
                                      paragraph(11, MARK + "X = 1\n"), paragraph(18, "beta = 2\n"),
                                      paragraph(27, MARK + "\n")]}}
        entry = {"used": used, "requests": reqs}
        self.assertEqual(rt.landed_in_doc(entry, self.DOC, after), {
            "at": 1, "before": [MARK + "alpha = 1\n"], "after": [MARK + "X = 1\n"],
            "text_is_the_request_applied": True, "rest_equals_before": True})
        after["body"]["content"][3]["paragraph"]["elements"][0]["textRun"]["textStyle"] = {"bold": True}
        got = rt.landed_in_doc(entry, self.DOC, after)
        self.assertEqual((got["rest_equals_before"], got["changed_outside_those_paragraphs"]), (False, ["beta = 2\n"]))
        after["body"]["content"][1] = paragraph(1, "Para two.\n")
        self.assertFalse(rt.landed_in_doc(entry, self.DOC, after)["text_is_the_request_applied"])

    def test_what_md2gdoc_did_on_an_export_without_the_code_s_backticks_is_read_from_the_run(self):
        bare, spans = "alpha \\= 1\n", "`alpha = 1`\n"
        run = {"sync": {"argv": ["sync"], "exit": 3, "stdout": rt.T(""), "stderr": rt.T(""),
                        "traffic": [{"call": "export", "args": {}, "result": rt.T(bare)}]},
               "export_after": rt.T(spans), "file_after": rt.T(bare), "state_after": {"snapshot": rt.T(bare)}}
        self.assertEqual(rt.acted(run), [rt.SPANLESS, rt.ACTS["refused"], rt.ACTS["file"], rt.ACTS["snapshot"]])
        run["sync"]["traffic"][0]["result"] = rt.T(spans)
        run["sync"]["exit"] = 0
        run["file_after"] = run["state_after"]["snapshot"] = rt.T(spans)
        self.assertEqual(rt.acted(run), [])

    def test_the_two_edits_that_add_a_paragraph_are_named_apart(self):
        """D04 puts one paragraph break in the Doc; F04 puts a blank line and a line in the file."""
        case = cases.BY_ID["CB-001"]
        d04 = next(e for e in case["doc_edits"] if e["id"] == "D04")
        f04 = next(e for e in case["file_edits"] if e["id"] == "F04")
        self.assertEqual((d04["text"].count("\n"), d04["scope"]), (1, "para_end"))
        new = rt.apply_file_edit("One.\nTwo.\n\nThree.\n", {**f04, "where": "One."})[0]
        self.assertEqual(new, "One.\n\nADDEDLINE paragraph.\nTwo.\n\nThree.\n")
        self.assertNotEqual(d04["kind"], f04["kind"])

    def test_odd_characters_are_named(self):
        self.assertEqual(rt.odd_chars(f"a\tb  \nx{MARK}{VT}\r{NBSP} "), [
            "tab: 1 on line 1", "U+E907: 1 on line 2", "U+000B vertical tab: 1 on line 2", "CR: 1 on line 2",
            "U+00A0 no-break space: 1 on line 2", "trailing spaces on lines (count): 1 (2), 2 (1)",
            "no newline at the end"])
        self.assertEqual(rt.odd_chars("plain\n"), [])

    def test_the_combined_export_splits_at_the_case_headings(self):
        export = "## **CB-001**\n\none\n\n## CB-002\n\ntwo\n"
        self.assertEqual(rt.split_combined(export), {"CB-001": "\n\none\n\n", "CB-002": "\n\ntwo\n"})

    def test_every_case_has_a_place_in_a_combined_text_or_a_reason_for_none(self):
        raw = [c for c in cases.CASES if "raw" in c["layers"]]
        groups, left_out = cases.combined_groups(cases.CASES, rt.COMBINED_MOST)
        placed = [c["id"] for _, chosen in groups for c in chosen]
        self.assertEqual(sorted(placed + list(left_out)), sorted(c["id"] for c in raw))
        self.assertEqual(len(placed), len(set(placed)))
        self.assertTrue(all(left_out.values()))
        for name, chosen in groups:
            self.assertLessEqual(len(chosen), rt.COMBINED_MOST, name)
            self.assertEqual(len({c["feature"] for c in chosen}), 1, name)
            self.assertFalse(any(c["open_ended"] or c["alone"] for c in chosen[:-1]), name)
            text = cases.combined(chosen)
            for c in chosen:
                self.assertIn(f"## {c['id']}\n\n{c['markdown']}", text)

    def test_the_samples_name_cases_that_exist(self):
        by_id = cases.BY_ID
        for sample in (cases.FOOTER_SAMPLE, cases.CREATE_SAMPLE, cases.FRESH_SAMPLE, cases.FRESH_FOOTER_SAMPLE):
            self.assertLessEqual(set(sample), set(by_id))
        self.assertEqual(len(cases.CREATE_SAMPLE), 6)
        self.assertEqual((len(cases.FRESH_SAMPLE), len(cases.FRESH_FOOTER_SAMPLE)), (6, 6))
        self.assertTrue(all(by_id[i]["tier"] == "FULL" and by_id[i]["layers"] == ["raw", "tool"]
                            for i in {*cases.FOOTER_SAMPLE, *cases.FRESH_SAMPLE, *cases.FRESH_FOOTER_SAMPLE}))
        self.assertLessEqual(set(cases.FRESH_FOOTER_SAMPLE), set(cases.FOOTER_SAMPLE))
        self.assertTrue(all("raw" in by_id[i]["layers"] for i in cases.CREATE_SAMPLE))
        for case_id, keys in cases.FRESH_SAMPLE.items():
            self.assertLessEqual(set(keys), set(rt.scenario_keys(by_id[case_id])), case_id)
        for case_id, keys in cases.FRESH_FOOTER_SAMPLE.items():
            self.assertLessEqual(set(keys), set(rt.scenario_keys(by_id[case_id], footer=True)), case_id)
        self.assertIn(cases.HAND_CASE, by_id)

    def test_each_run_s_first_scenario_is_another_one(self):
        """The scenario a run makes on the Doc `init` has just created, with no reset, differs between a case's two
        runs wherever the case has more than one, so each is compared with a run from a reset Doc; over the cases
        every kind of scenario takes a turn."""
        tool = [c for c in cases.CASES if "tool" in c["layers"]]
        firsts = [(rt.first_keys(c), len(rt.scenario_keys(c))) for c in tool]
        self.assertTrue(all((a != b) == (n > 1) for (a, b), n in firsts))
        kinds = {key.split("/")[0] for pair, _ in firsts for key in pair}
        self.assertEqual(kinds, {"sync_again", "doc_edits", "file_edits"})


class Cases(unittest.TestCase):
    """cases.py as data: the tiers, the table of features, the holes it names."""

    def test_each_case_says_its_tier_and_why(self):
        for case in cases.CASES:
            with self.subTest(case=case["id"]):
                self.assertIn(case["tier"], cases.TIERS)
                self.assertTrue(case["why"] and case["title"] and case["covers"])
                self.assertEqual(case["feature"], cases.FEATURE_OF[case["id"].split("-")[0]])
                self.assertTrue(set(case["layers"]) <= {"raw", "tool"} and case["layers"])
                doc_ids = [e["id"] for e in case["doc_edits"]]
                file_ids = [e["id"] for e in case["file_edits"]]
                self.assertEqual(len(set(doc_ids + file_ids)), len(doc_ids + file_ids))
                if case["tier"] == "IMPORT":
                    self.assertEqual(doc_ids + file_ids, [])
                elif case["tier"] == "CORE":
                    self.assertTrue(set(doc_ids) <= set(cases.CORE_DOC) or set(doc_ids) <= set(cases.CORE_DOC_PROSE))
                    boxes = {"F23", "F24", "F25", "F26"} if case["unit"] == "task item" else set()
                    self.assertTrue(set(file_ids) - boxes <= set(cases.CORE_FILE)
                                    or set(file_ids) - boxes <= set(cases.CORE_FILE_PROSE))
                    self.assertTrue(doc_ids and file_ids, "a CORE case with no edit is an IMPORT case")
                if "tool" not in case["layers"]:
                    self.assertEqual(case["layers"], ["raw"])
                    self.assertFalse(case["footer"])
                    if case["tier"] != "IMPORT":  # asked of Google alone, its Doc edits too
                        self.assertIn(case["id"], ("AL-003", "AL-004", "AL-005"))

    def test_the_counts_are_what_step_1b_asks(self):
        tiers = collections.Counter(c["tier"] for c in cases.CASES)
        blocks = [c for c in cases.CASES if c["feature"] == "code block"]
        self.assertTrue(60 <= tiers["FULL"] <= 80, tiers)
        self.assertGreaterEqual(len(blocks), 300)
        self.assertGreaterEqual(len(cases.LANGUAGES), 40)
        self.assertEqual(len(cases.PUNCTUATION), 32)
        tool = sum("tool" in c["layers"] for c in cases.CASES)
        # two Docs a case of the tool layer, two a case of the create sample (its two runs), two a case of the
        # fresh samples (one scenario plain, one with the footer on); the smoke runs before the recording made 41
        planned = 2 * tool + 2 * len(cases.CREATE_SAMPLE) + 2 * len(cases.FRESH_SAMPLE)
        self.assertLessEqual(planned + 41, rt.DOCS_LIMIT - 60,
                             "the Docs the recording needs, with 60 spare for a third `init`, drift and a case "
                             "run again")

    def test_every_feature_has_a_full_case_or_says_why_not(self):
        full = {c["feature"] for c in cases.CASES if c["tier"] == "FULL"}
        have = {c["feature"] for c in cases.CASES}
        self.assertEqual(set(cases.FEATURES), have)
        self.assertEqual(set(cases.FEATURES) - full, {"file group"}, "a feature with no FULL case")
        self.assertTrue(any("file group" in hole for hole in cases.HOLES))

    def test_every_section_of_the_two_specs_has_a_feature_or_is_a_hole(self):
        for spec, sections in cases.SPEC.items():
            named = {s for f in cases.FEATURES.values() for s in f[spec]}
            self.assertEqual(named - set(sections), set(), f"{spec}: a feature names a section the spec lacks")
            for section in sections:
                hole = f"{spec} {section}" in cases.SECTION_HOLES
                self.assertNotEqual(section in named, hole, f"{spec} {section}: one of a feature or a hole")
        self.assertEqual({k.split(" ")[0] for k in cases.SECTION_HOLES}, set(cases.SPEC))
        self.assertTrue(all(cases.SECTION_HOLES.values()) and all(cases.ROW_HOLES.values()))

    def test_every_row_of_the_converter_table_has_a_feature_or_is_a_hole(self):
        """The Feature cells of the table "Markdown through Google's converter" in docs/features.md, word for
        word: a row added there fails here until a case stands for it or cases.py names it a hole."""
        text = (ROOT / "docs" / "features.md").read_text(encoding="utf-8")
        table = text[text.index("## Markdown through Google's converter"):]
        table = table[:table.index("\n## ", 5)] if "\n## " in table[5:] else table
        rows = [line.split(" | ")[0][2:].strip() for line in table.split("\n")
                if line.startswith("| ") and not line.startswith(("| Feature", "| ---"))]
        self.assertGreater(len(rows), 40)
        named = [row for f in cases.FEATURES.values() for row in f["rows"]]
        self.assertEqual(sorted(named + list(cases.ROW_HOLES)), sorted(rows))
        for name, feature in cases.FEATURES.items():
            self.assertTrue(set(feature["fixtures"]) <= {"01", "14"}, name)
        self.assertEqual({n for n, f in cases.FEATURES.items() if f["fixtures"]}, {"footnote", "alert", "math"})

    def test_the_generated_cases_are_the_same_at_every_reading(self):
        self.assertEqual(cases.mixed_cases(), cases.mixed_cases())
        self.assertEqual(len({c["markdown"] for c in cases.CASES if c["id"].startswith("CB-4")}),
                         len([c for c in cases.CASES if c["id"].startswith("CB-4")]), "two mixed cases are one text")
        for ch in cases.PUNCTUATION:
            self.assertEqual(sum(f"U+{ord(ch):04X} " in c["title"] for c in cases.CASES), 1, ch)
        for name in cases.LANGUAGES:
            dropped = sum(n in cases.DROPPED for n in ("CB-161", "CB-164")) if name in ("python", "js") else 0
            self.assertEqual(sum(c["title"] == f"the language `{name}`" for c in cases.CASES), 1 - min(dropped, 1),
                             name)

    def test_no_case_holds_what_the_leak_check_would_take_for_an_id_or_an_address(self):
        for case in cases.CASES:
            self.assertEqual(leaks({"input": case["markdown"], "title": case["title"],
                                    "edits": [case["doc_edits"], case["file_edits"]]}), [], case["id"])

    def test_each_file_edit_of_a_case_has_a_place_in_its_file_or_says_why_not(self):
        for case in cases.CASES:
            for edit in case["file_edits"]:
                new, why = rt.apply_file_edit(case["markdown"], edit)
                if new is None:
                    self.assertIn(edit["id"], ("F07", "F15", "F37"), f"{case['id']} {edit['id']}: {why}")
        for case_id in cases.DROPPED:
            self.assertNotIn(case_id, cases.BY_ID)

    def test_the_hand_steps_are_the_seven_the_brief_names(self):
        self.assertEqual(cases.HAND_FIRST, ("H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8", "H18", "H19"))
        self.assertEqual(sorted(cases.HAND_STEPS, key=lambda k: int(k[1:])), [f"H{n}" for n in range(1, 31)])
        for step in cases.HAND_STEPS.values():
            self.assertIn(step.get("case", cases.HAND_CASE), cases.BY_ID)
        self.assertEqual([step["kind"] for step in cases.HAND_STEPS.values()][:7], [
            "autocorrect", "Shift+Enter", "a paste of several lines", "toolbar bold",
            "the Code block building block", "Enter at the end of a block's last line", "a suggestion"])
        ids = {e["id"] for e in cases.BY_ID[cases.HAND_CASE]["doc_edits"]}
        for step in cases.HAND_STEPS.values():
            self.assertTrue(step["do"] and all(isinstance(line, str) for line in step["do"]))
            self.assertTrue(step["api"] is None or step["api"] in ids)


class Masks(unittest.TestCase):
    def test_masks_keep_length_and_number_ids_in_order(self):
        m = rt.Masker(("/tmp/x", "TMP"))
        doc = {"documentId": MADE_UP, "revisionId": "ALm37BVxyz_long_revision", "lists": {"kix.abc123": {}},
               "body": [{"listId": "kix.abc123", "headingId": "h.q1w2e3r4", "text": f"see d/{MADE_UP}/edit in /tmp/x"},
                        {"text": md2gdoc.FOOTER_MARK + "2026-12-04 03:14pm PST"}]}
        got = m.mask(doc)
        self.assertEqual(got["documentId"], "0" * len(MADE_UP))
        self.assertEqual(got["revisionId"], "REVISION_ID")
        self.assertEqual(list(got["lists"]), ["LIST_1"])
        self.assertEqual(got["body"][0], {"listId": "LIST_1", "headingId": "HEADING_1",
                                          "text": f"see d/{'0' * len(MADE_UP)}/edit in TMP"})
        self.assertEqual(got["body"][1]["text"], md2gdoc.FOOTER_MARK + "0000-00-00 00:00am ZZZ")
        self.assertEqual(rt.footer_time(got["body"][1]["text"]), "0000-00-00 00:00am ZZZ")
        for when in rt.CLOCK.values():  # the times the footer-on part runs by are kept as they are
            self.assertEqual(m.text(md2gdoc.FOOTER_MARK + when), md2gdoc.FOOTER_MARK + when)
            self.assertEqual(len(when), len("2026-12-04 03:14pm PST"))
        self.assertNotEqual(rt.CLOCK["init"], rt.CLOCK["later"])
        self.assertEqual(leaks(got), [])
        self.assertEqual(doc["documentId"], MADE_UP, "the Doc as Google gave it is not changed")

    def test_a_mask_with_the_id_s_shape_keeps_each_underscore_and_hyphen(self):
        shape = rt.id_shape(MADE_UP)
        self.assertEqual((len(shape), set(shape)), (len(MADE_UP), set("0_-")))
        self.assertEqual([i for i, c in enumerate(shape) if c in "_-"], [i for i, c in enumerate(MADE_UP) if c in "_-"])
        m = rt.Masker(shape=True)
        m.learn_doc(MADE_UP)
        exported = m.text("[d/" + MADE_UP.replace("_", "\\_") + "/edit](d/" + MADE_UP + "/edit)")
        self.assertEqual(exported, "[d/" + shape.replace("_", "\\_") + "/edit](d/" + shape + "/edit)",
                         "the export escapes an id's underscores in a link's text, and the mask has as many")
        self.assertEqual(leaks(exported), [])
        self.assertEqual(rt.neutral({"a": [exported]}, shape), {"a": ["[d/DOC/edit](d/DOC/edit)"]})

    def test_the_footer_s_link_is_written_by_edits_or_not_by_the_id_s_shape(self):
        """Why two runs with the footer on need not agree: the footer's third line is the Doc's link, and md2gdoc's
        edit path does not write a line with a `_` that is not inside a word. An id with a `_` next to a `-`, or at
        its end, makes that line one it takes the whole replace for. The ids here are made up."""
        def link(doc_id: str) -> md2gdoc.Line:
            return md2gdoc.Line(f"* https://docs.google.com/document/d/{doc_id}/edit?usp=drivesdk")

        inside = "1AbC_dEfGhIjKlMnOpQrStUvWxYz0123456789-ab_cd"
        self.assertEqual(link(inside).rendered()[0], f"https://docs.google.com/document/d/{inside}/edit?usp=drivesdk")
        ends, beside = "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789-abcd_", "1AbC-_dEfGhIjKlMnOpQrStUvWxYz0123456789abcd"
        for doc_id in (MADE_UP, ends, beside):
            with self.assertRaises(md2gdoc.Fallback) as caught:
                link(doc_id).rendered()
            self.assertEqual(caught.exception.args, ("inline",))
            with self.assertRaises(md2gdoc.Fallback):  # and the mask that keeps the shape takes the same path
                link(rt.id_shape(doc_id)).rendered()
        self.assertEqual(link(rt.id_shape(inside)).rendered()[1], [])


class Store(unittest.TestCase):
    DOC = {"documentId": "0" * 44, "revisionId": "REVISION_ID", "suggestionsViewMode": "SUGGESTIONS_INLINE",
           "body": {"content": [{"endIndex": 1, "sectionBreak": {"sectionStyle": {"sectionType": "CONTINUOUS"}}},
                                paragraph(1, "Para before the block, long enough to be stored once.\n"),
                                paragraph(55, "A second paragraph, which an edit before it only moves.\n")]}}

    def test_a_record_comes_back_from_its_packed_form(self):
        moved = copy.deepcopy(self.DOC)
        moved["body"]["content"][1:] = [paragraph(1, "NEW\n")] + store._shift(self.DOC["body"]["content"][1:], 4)
        rec = {"format": rt.FORMAT, "id": "CB-000", "a": {"documents.get": self.DOC}, "b": {"documents.get": moved},
               "c": rt.T("a text that is in the record twice, and is long enough to be stored once\n"),
               "d": rt.T("a text that is in the record twice, and is long enough to be stored once\n")}
        packed = store.pack(rec)
        self.assertEqual(store.unpack(packed), rec)
        self.assertEqual(packed["c"], packed["d"])
        self.assertRegex(packed["c"], r"^\$[0-9a-f]{6}$")
        text = store.dump_record(rec)
        self.assertEqual(text.count("A second paragraph"), 1, "a paragraph an edit only moved is kept once")
        self.assertEqual(store.unpack(json.loads(text)), rec)

    def test_a_value_two_case_files_hold_is_kept_once_for_both(self):
        one = {"format": rt.FORMAT, "id": "CB-000", "a": {"documents.get": self.DOC}}
        two = {"format": rt.FORMAT, "id": "CB-999", "b": {"documents.get": self.DOC}, "c": rt.T("only in this one\n")}
        shared = store.build_shared([one, two])
        self.assertEqual(json.dumps(shared).count("A second paragraph"), 1)
        for rec in (one, two):
            text = store.dump_record(rec, shared)
            self.assertNotIn("A second paragraph", text)
            self.assertEqual(store.unpack(json.loads(text), shared), rec)
        self.assertEqual(store.build_shared([one]), {}, "one file alone shares nothing")

    def test_traffic_is_kept_as_rows_and_comes_back(self):
        calls = [{"call": "export", "args": {"doc_id": "DOC"}, "result": rt.T("x\n"), "_tries": 1},
                 {"call": "create", "args": {"name": "n"}, "result": {"doc_id": "0" * 44}, "_tries": 1,
                  "_answered_by": rt.IN_PLACE_OF_CREATE},
                 {"call": "update", "args": {"doc_id": "DOC"}, "error": {"status": 503, "message": "m"}, "_tries": 1}]
        packed = store.pack({"sync": {"traffic": calls}})
        self.assertEqual(packed["sync"][store.CALLS][0], ["export", {"doc_id": "DOC"}, "result", rt.T("x\n"), 1, ""])
        self.assertEqual(store.unpack(packed), {"sync": {"traffic": calls}})
        other = {"sync": {"traffic": [{"call": "export", "more": 1}]}}
        self.assertEqual(store.pack(other)["sync"], other["sync"], "traffic in another shape is left as it is")

    def test_the_second_footer_run_is_kept_as_the_first_with_its_own_id_shape_when_it_is_that(self):
        a, b = rt.id_shape(MADE_UP), "0" * len(MADE_UP)
        seen = {"init": {"file_after": rt.T(f"x\n* [d/{a}/edit](d/" + a.replace("_", "\\_") + "/edit)\n")}}
        rec = {"tool_footer": {"runs": [{"id_shape": a, "observed": seen},
                                        {"id_shape": b, "observed": store.reshaped(seen, a, b)}]}}
        packed = store.pack(rec)
        self.assertEqual(packed["tool_footer"]["runs"][1]["observed"], store.SAME)
        self.assertEqual(store.unpack(packed), rec)
        rec["tool_footer"]["runs"][1]["observed"]["init"]["file_after"] = rt.T("another text\n")
        rec["tool_footer"]["runs"][1]["observed"]["init"]["_settle"] = {"reads": 4}
        rec["tool_footer"]["runs"][0]["observed"]["sync_again"] = {"file_after": rt.T(f"d/{a}/edit\n"), "n": [1, 2]}
        rec["tool_footer"]["runs"][1]["observed"]["sync_again"] = {"file_after": rt.T(f"d/{b}/edit\n"), "n": [1, 3]}
        kept = store._second_run_by_shape(rec)["tool_footer"]["runs"][1]["observed"]
        self.assertEqual(kept["init"], {"file_after": rt.T("another text\n"), "_settle": {"reads": 4}})
        self.assertEqual(kept["sync_again"], {"file_after": store.SAME, "n": [1, 3]}, "each equal part, once")
        self.assertEqual(store.unpack(store.pack(rec)), rec)
        with self.assertRaises(ValueError):
            store.pack({"x": store.SAME, **rec})

    def test_a_body_with_a_gap_is_kept_as_it_is(self):
        doc = copy.deepcopy(self.DOC)
        doc["body"]["content"][2] = paragraph(60, "after a gap\n")
        self.assertEqual(store._to_stored(doc)["body"], doc["body"])
        self.assertEqual(store.unpack(store.pack({"x": doc})), {"x": doc})

    def test_a_text_that_reads_as_a_pointer_is_refused(self):
        for value in ({"x": "$0a1b2c"}, {"x": {"$content": []}}):
            with self.assertRaises(ValueError):
                store.pack(value)


class Runs(unittest.TestCase):
    """How the recorder goes from runs to a result, with no call to Google."""

    def events(self):
        live = type("live", (), {"transients": []})()
        return rt.Events(live, "tool")

    def test_two_runs_that_differ_are_told_apart(self):
        a = {"export": rt.T("alpha\nbeta\n"), "_settle": {"reads": 2}}
        b = copy.deepcopy(a)
        b["_settle"]["reads"] = 5
        self.assertEqual(rt.digest(a), rt.digest(b), "how long the export took to settle is not compared")
        b["export"] = rt.T("alpha\nbeta \n")
        self.assertNotEqual(rt.digest(a), rt.digest(b))
        self.assertEqual(len(rt.differences(a, b)), 2)
        self.assertIn("/export/text: differs from character 10", rt.differences(a, b)[0])

    def test_a_run_that_gave_another_result_is_an_event_and_the_scenario_runs_again(self):
        good = {"sync": {"argv": ["sync"], "exit": 0, "stdout": rt.T("ok\n"), "stderr": rt.T(""),
                         "traffic": [{"call": "export", "args": {}, "result": rt.T("`a` span\n")}]}}
        odd = copy.deepcopy(good)
        odd["sync"].update(exit=2, traffic=[{"call": "export", "args": {}, "result": rt.T("no spans\n")}])
        events, more = self.events(), []

        def again():
            more.append(1)
            return "B, again", copy.deepcopy(good)

        value, n = rt.settle_runs([("A", good), ("B", odd)], again, events, "file_edits/F03")
        self.assertEqual((value, n, len(more)), (good, 3, 1))
        self.assertEqual(len(events.items), 1)
        event = events.items[0]
        self.assertEqual((event["kind"], event["run"], event["scenario"]), ("run_differs", "B", "file_edits/F03"))
        self.assertEqual(event["did"]["exit"], 2)
        self.assertEqual(event["saw"], odd)
        self.assertIn("/sync/exit", event["places"])
        self.assertTrue(event["cause"].startswith("Google's answer: call 0 of the command"))
        self.assertIsInstance(event["acted"], list)

    def test_a_cause_is_google_s_answer_only_where_the_two_runs_show_it(self):
        def run(traffic, **more):
            return {"sync": {"argv": ["sync"], "exit": 0, "stdout": rt.T(""), "stderr": rt.T(""), "traffic": traffic,
                             **more}}

        call = {"call": "export", "args": {}, "result": rt.T("one\n")}
        other = {"call": "export", "args": {}, "result": rt.T("two\n")}
        sent = {"call": "update", "args": {"markdown": rt.T("x")}, "result": {}}
        self.assertRegex(rt.cause_of(run([call]), run([other])), "^Google's answer: call 0")
        self.assertRegex(rt.cause_of(run([call]), run([sent])), "^not known: call 0 of the command is another call")
        self.assertRegex(rt.cause_of(run([call]), run([call, sent])), "^not known: the command made another number")
        crashed = run([call], crash={"type": "ValueError", "message": "x"})
        for pair in ((run([other]), crashed), (crashed, run([other]))):
            self.assertRegex(rt.cause_of(*pair), "^not known: a run compared here did not end as a command ends")
        a, b = run([call]), run([call])
        b["before"] = {"export": rt.T("moved\n")}
        self.assertRegex(rt.cause_of(a, b), "^Google's answer: `before`")

    def test_two_runs_that_agree_are_not_run_again(self):
        events = self.events()
        value, n = rt.settle_runs([("A", {"x": 1}), ("B", {"x": 1})], lambda: self.fail("run again"), events, "k")
        self.assertEqual((value, n, events.items), ({"x": 1}, 2, []))

    def test_a_scenario_no_two_runs_agree_on_is_not_a_result(self):
        events, n = self.events(), iter(range(10, 20))
        value, runs = rt.settle_runs([("A", {"x": 1}), ("B", {"x": 2})], lambda: ("B, again", {"x": next(n)}), events,
                                     "k")
        self.assertIsNone(value)
        self.assertEqual(runs, 2 + rt.EXTRA_RUNS)
        self.assertEqual({e["kind"] for e in events.items}, {"no_two_runs_agree"})
        self.assertEqual(len(events.items), runs)

    def test_a_read_that_was_not_the_settled_one_is_an_event(self):
        events = self.events()
        events.live.transients += [
            {"after": "sync", "read": 1, "of": 3, "seconds_after_first_read": 0.0, "text": "alpha \\= 1\n",
             "is_export_before": False},
            {"after": "the reset", "read": 1, "of": 3, "seconds_after_first_read": 0.0, "text": "x",
             "is_export_before": True}]
        events.reads("doc_edits/D11", "A", rt.Masker())
        self.assertEqual([e["kind"] for e in events.items], ["transient_read"] * 2)
        self.assertEqual(events.items[0]["saw"], {"export": rt.T("alpha \\= 1\n")})
        self.assertEqual(events.items[1]["saw"], {"equals": "the export read before the write"})
        self.assertEqual(events.live.transients, [])

    def live(self, ledger: Path | None = None):
        live = rt.Live.__new__(rt.Live)
        live.calls, live.retries, live.created = collections.Counter(), 0, 0
        live.last_export, live.transients = {}, []
        if ledger is None:  # no Google behind it, so nothing is counted in a ledger of calls (PT-080)
            live.count = lambda name, answered=False, refused=False: None
        else:
            live.ledger = ledger
        return live

    def error(self, status: int) -> Exception:
        e = type("HttpError", (Exception,), {})(f"<HttpError {status}>")
        e.resp = type("resp", (), {"status": status})()
        return e

    def test_a_call_md2gdoc_makes_is_never_tried_again(self):
        """Inside an md2gdoc command the error is md2gdoc's to meet, as its own Drive would give it."""
        live, made = self.live(), []

        def fails():
            made.append(1)
            raise self.error(503)

        with self.assertRaises(Exception) as caught:
            live.call("x", fails, again=False)
        self.assertEqual((type(caught.exception).__name__, len(made)), ("HttpError", 1))
        self.assertEqual(live.last_tries, {"n": 1, "failed": ["HTTP 503"]})
        proxy = rt.Proxy(live, rt.Masker())
        live.d = type("d", (), {"export": lambda self, doc_id: fails()})()
        with self.assertRaises(Exception):
            proxy.export("0" * 44)
        self.assertEqual(proxy.traffic, [{"call": "export", "args": {"doc_id": "DOC"}, "_tries": 1,
                                          "error": {"status": 503, "message": "<HttpError 503>"}}])
        self.assertEqual(proxy.passing[0]["kind"], "HTTP 503")

    def test_a_call_of_the_recorder_s_own_is_tried_again_and_says_so(self):
        live, answers = self.live(), [self.error(500), self.error(429), "done"]

        def fn():
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        with patch.object(rt.time, "sleep"), patch.object(rt.sys, "__stderr__", None):
            self.assertEqual(live.call("x", fn), "done")
        self.assertEqual(live.last_tries, {"n": 3, "failed": ["HTTP 500", "HTTP 429"]})
        with self.assertRaises(Exception) as caught:  # Google's answer to the request itself is not tried again
            live.call("x", lambda: (_ for _ in ()).throw(self.error(400)))
        self.assertEqual(type(caught.exception).__name__, "HttpError")

    def test_settling_keeps_every_read_that_was_not_the_settled_one(self):
        live, reads = self.live(), ["old\n", "half\n", "new\n", "new\n"]
        live.last_export["d"] = "old\n"
        live.export = lambda doc_id: reads.pop(0)
        with patch.object(rt.time, "sleep"):
            text, how = live.settle("d", "the Doc edit", present="new")
        self.assertEqual((text, how["reads"], how["differing"]), ("new\n", 4, 2))
        self.assertEqual([(t["read"], t["text"], t["is_export_before"]) for t in live.transients],
                         [(1, "old\n", True), (2, "half\n", False)])

    def test_what_is_masked_twice_stays_as_it_is(self):
        doc = {"body": {"content": [{"paragraph": {"paragraphStyle": {
            "headingId": "h.abcdef123", "namedStyleType": "HEADING_1"}, "bullet": {"listId": "kix.list1234"}}}]},
            "revisionId": "ALm37BXabcdefgh", "documentId": "1" * 44}
        masker = rt.Masker()
        once = masker.mask(doc)
        self.assertEqual(once["body"]["content"][0]["paragraph"]["paragraphStyle"],
                         {"headingId": "HEADING_1", "namedStyleType": "HEADING_1"})
        self.assertEqual(masker.mask(once), once)
        self.assertEqual(masker.mask({"again": masker.mask(doc)}), {"again": once})

    def test_a_reset_doc_that_differs_in_the_numbering_of_its_ids_alone_is_the_same_doc(self):
        def doc(first: str, second: str) -> dict:
            return {"body": {"content": [{"bullet": {"listId": first}}, {"bullet": {"listId": second}}]},
                    "lists": {first: {"n": 1}, second: {"n": 2}}}

        after_init, after_reset = doc("LIST_4", "LIST_5"), doc("LIST_1", "LIST_2")
        self.assertEqual(rt.renumbered(after_init), rt.renumbered(after_reset))
        self.assertNotEqual(rt.renumbered(after_init), rt.renumbered(doc("LIST_1", "LIST_1")))
        # a heading's masked id and the name of its style read alike, and only the id is numbered again

        def heading(masked_id: str, level: int) -> dict:
            return {"body": {"content": [{"paragraph": {"paragraphStyle": {
                "headingId": masked_id, "namedStyleType": f"HEADING_{level}"}}}]}}

        self.assertEqual(rt.renumbered(heading("HEADING_2", 2)), rt.renumbered(heading("HEADING_1", 2)))
        self.assertEqual(rt.renumbered(heading("HEADING_2", 2)), heading("HEADING_1", 2))
        self.assertNotEqual(rt.renumbered(heading("HEADING_1", 2)), rt.renumbered(heading("HEADING_1", 1)))


class Faults(unittest.TestCase):
    """What the review of the recorder found before the recording, each held here."""

    def test_an_answer_cut_short_is_tried_again(self):
        import http.client
        import ssl
        for e in (http.client.IncompleteRead(b""), http.client.BadStatusLine("x"), http.client.ResponseNotReady(),
                  http.client.CannotSendRequest(), ConnectionResetError(), TimeoutError(), ssl.SSLError("x"),
                  BrokenPipeError()):
            self.assertRegex(rt.passing(e) or "", r"^no answer \(", type(e).__name__)
        self.assertIsNone(rt.passing(ValueError("x")))

    def test_an_export_that_is_not_utf_8_leaves_the_case_unfinished_and_the_run_going(self):
        live = Runs.live(self)

        def fails():
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")

        with self.assertRaises(rt.Unfinished) as caught:
            live.call("files.export", fails)
        self.assertIn("not UTF-8", str(caught.exception))

    def test_a_token_that_does_not_refresh_stops_every_process_and_is_no_fault(self):
        live = Runs.live(self)
        refused = type("RefreshError", (Exception,), {})("invalid_grant")
        with self.assertRaises(rt.Stop) as caught:
            live.call("files.export", lambda: (_ for _ in ()).throw(refused))
        self.assertIn("kept", str(caught.exception))
        self.assertTrue(issubclass(rt.Stop, rt.Fatal))
        self.assertNotEqual(rt.STOPPED, rt.RECORDER_FAULT)

    def test_a_process_whose_parent_is_gone_makes_no_further_call_but_trashes_its_doc(self):
        live, made = Runs.live(self), []
        with patch.dict(rt.os.environ, {rt.PARENT: "1"}), patch.object(rt.os, "getppid", lambda: 2):
            with self.assertRaises(rt.Stop):
                live.call("files.export", lambda: made.append("export"))
            live.call("files.update (trash)", lambda: made.append("trash"))
        self.assertEqual(made, ["trash"])
        with patch.dict(rt.os.environ, {rt.PARENT: "2"}), patch.object(rt.os, "getppid", lambda: 2):
            live.call("files.export", lambda: made.append("export"))
        self.assertEqual(made, ["trash", "export"])

    def calls_ledger(self, tmp: str, cap: int) -> Path:
        """The ledger of calls `use_calls` names, in a config directory of the test's own, made with the cap `cap`
        as a command's first call makes it; the environment put back after."""
        self.enterContext(patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": tmp}))
        path = rt.use_calls(cap)
        with patch.object(sys, "__stderr__", io.StringIO()):
            rt.raise_caps(path, {"calls": cap})
        del os.environ[rt.CALLS_ASKED]  # made: no Live of the test's sets it again
        return path

    @unix_only
    def test_the_call_past_the_cap_is_not_sent_and_the_ledger_is_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.calls_ledger(tmp, 10)
            live, sent = Runs.live(self, path), []
            room = 10 - rt.owed(rt._ledger_read(path))  # three kept back for a listing at the end
            for _ in range(room):
                live.call("files.export", lambda: sent.append(1))
            before = path.read_bytes()
            with self.assertRaises(rt.Stop) as caught:
                live.call("files.export", lambda: sent.append(1))
            self.assertIn("is not sent", str(caught.exception))
            self.assertEqual((len(sent), path.read_bytes()), (room, before))
            self.assertEqual(rt._ledger_read(path)["by_call"], {"files.export": room})

    @unix_only
    def test_a_trash_and_its_check_are_sent_at_the_cap_and_not_past_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.calls_ledger(tmp, 10)
            rt._ledger_change(path, lambda led: led.update(calls=7, alive=2))
            live, sent = Runs.live(self, path), []
            with self.assertRaises(rt.Stop):
                live.call("files.export", lambda: sent.append("export"))
            live.call("files.update (trash)", lambda: sent.append("trash"))
            live.call("files.get (trashed)", lambda: sent.append("check"))
            live.call("files.update (trash)", lambda: sent.append("trash"))
            with self.assertRaises(rt.Stop):
                live.call("files.update (trash)", lambda: sent.append("trash"))
            self.assertEqual(sent, ["trash", "check", "trash"])
            self.assertEqual((rt._ledger_read(path)["calls"], rt._ledger_read(path)["alive"]), (10, 0))

    @unix_only
    def test_a_call_is_kept_back_for_each_gdoc_alive(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.calls_ledger(tmp, 10)
            rt._ledger_change(path, lambda led: led.update(calls=5, alive=2))
            self.assertEqual(rt.owed(rt._ledger_read(path)), 3 + 2)
            with self.assertRaises(rt.Stop):  # 5 made, 5 kept back: no room for one more
                rt.gate(path, "files.export")
            rt._ledger_change(path, lambda led: led.update(alive=1))
            rt.gate(path, "files.export")
            # Live.call: a create counted is a gdoc alive, one refused by Google none, one with no answer one still
            # (it may have made one); a trash answered, or answered 404, is one fewer
            rt._ledger_change(path, lambda led: led.update(calls=0, alive=0, caps={"calls": 100}))
            live = Runs.live(self, path)
            live.call("files.create", lambda: {"doc_id": "x"})
            live.call("files.create", lambda: {"doc_id": "y"})
            with self.assertRaises(Exception):
                live.call("files.create", lambda: (_ for _ in ()).throw(Runs.error(self, 400)))
            self.assertEqual(rt._ledger_read(path)["alive"], 2)
            with self.assertRaises(OSError):
                live.call("files.create", lambda: (_ for _ in ()).throw(ConnectionResetError()), again=False)
            self.assertEqual(rt._ledger_read(path)["alive"], 3)
            with self.assertRaises(Exception):  # a 5xx may have made one, so it stays counted
                live.call("files.create", lambda: (_ for _ in ()).throw(Runs.error(self, 503)), again=False)
            self.assertEqual(rt._ledger_read(path)["alive"], 4)
            rt._ledger_change(path, lambda led: led.update(alive=3))
            live.call("files.update (trash)", lambda: None)
            with self.assertRaises(Exception):
                live.call("files.update (trash)", lambda: (_ for _ in ()).throw(Runs.error(self, 404)))
            self.assertEqual(rt._ledger_read(path)["alive"], 1)
            self.assertEqual(rt._ledger_read(path)["calls"], 7, "every try counted, the refused ones too")

    @unix_only
    def test_a_create_counted_keeps_its_calls_back_at_once(self):
        """The reservation of a create is in the ledger from its count, in the same change, so a process of
        `--jobs` cannot spend it while the create is on its way."""
        with tempfile.TemporaryDirectory() as tmp:
            path = self.calls_ledger(tmp, 12)
            rt.gate(path, "files.create", pending=True)  # 1 + 3 kept back + 2 for the new gdoc: sent
            led = rt._ledger_read(path)
            self.assertEqual((led["calls"], led["alive"], rt.owed(led)), (1, 1, 4))
            for _ in range(12 - 1 - 4):
                rt.gate(path, "files.export")  # another process's calls: what is kept back is not theirs
            with self.assertRaises(rt.Stop):
                rt.gate(path, "files.export")
            rt.gate(path, "files.update (trash)")  # the gdoc's trash, from what was kept back for it
            self.assertEqual(rt._ledger_read(path)["calls"], 9)

    @unix_only
    def test_recount_counts_the_gdocs_alive_again_from_the_pool_s_lists(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as said:
            path = self.calls_ledger(tmp, 10)
            rt._ledger_change(path, lambda led: led.update(alive=5))
            (rt.pool_dir() / "pilot-docs-alive.json").write_text(json.dumps({"a": "one", "b": "two"}))
            (rt.pool_dir() / "live-docs-alive.json").write_text("{}")
            (rt.pool_dir() / "pool.json").write_text(json.dumps({"reused": "c"}))
            self.assertEqual(rt.main(["recount"]), 0)
            rt._ONE.pop().close()  # the recorder's lock it took, held until the process ends otherwise
            self.assertEqual(rt._ledger_read(path)["alive"], 2)
            self.assertIn("5 before, 2 now", said.getvalue())

    @unix_only
    def test_recount_refuses_while_a_recorder_runs(self):
        import fcntl
        with tempfile.TemporaryDirectory() as tmp:
            path = self.calls_ledger(tmp, 10)
            rt._ledger_change(path, lambda led: led.update(alive=5))
            with open(rt.pool_dir() / "recorder.lock", "a+") as held:  # a recorder command running
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                with self.assertRaises(SystemExit) as caught:
                    rt.main(["recount"])
            self.assertIn("another recorder command is running", str(caught.exception))
            self.assertEqual(rt._ledger_read(path)["alive"], 5)

    @unix_only
    def test_a_cap_set_inside_a_command_of_md2gdoc_s_stays_out_of_its_kept_stderr(self):
        """`run_tool` keeps md2gdoc's stderr for the record; the cap's line goes to the real stderr, outside it."""
        with tempfile.TemporaryDirectory() as tmp, patch.object(sys, "__stderr__", io.StringIO()) as real:
            path = self.calls_ledger(tmp, 10)
            rt.use_calls(20)
            live, kept = Runs.live(self, path), io.StringIO()
            with contextlib.redirect_stderr(kept), contextlib.redirect_stdout(kept):
                live.call("files.export", lambda: "text", again=False)
            self.assertEqual(kept.getvalue(), "")
            self.assertIn("raised from 10 to 20", real.getvalue())

    @unix_only
    def test_init_s_create_answered_in_place_counts_two(self):
        """`Proxy.create` on a reused Doc sends an update and a lookup in one try of the recorder's."""
        with tempfile.TemporaryDirectory() as tmp:
            path = self.calls_ledger(tmp, 100)
            live, doc_id, sent = Runs.live(self, path), "1" * 44, []
            live.d = type("d", (), {
                "update": lambda self, d, markdown: sent.append("update"),
                "lookup": lambda self, d: sent.append("lookup") or {"doc_id": d, "link": "L", "version": 2}})()
            rt.Proxy(live, rt.Masker(), on=doc_id).create("name", "Para.\n", None)
            led = rt._ledger_read(path)
            self.assertEqual(sent, ["update", "lookup"])
            self.assertEqual((led["calls"], led["by_call"]), (2, {"files.update (for init's files.create)": 2}))
            self.assertEqual(led.get("alive", 0), 0, "no gdoc was made")

    def test_a_fault_of_the_ledger_is_the_recorder_s_and_no_answer_of_google_s(self):
        """A ledger that cannot be written ends the process as the recorder's fault: md2gdoc never meets it as an
        answer of Google's that may not come again, which the record would keep."""
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a file").write_text("x")
            live, sent = Runs.live(self, Path(tmp) / "a file" / "calls.json"), []
            proxy = rt.Proxy(live, rt.Masker())
            live.d = type("d", (), {"export": lambda self, doc_id: sent.append(doc_id)})()
            with self.assertRaises(rt.RecorderFault):
                proxy.export("0" * 44)
            self.assertEqual((sent, proxy.passing, proxy.traffic), ([], [], []))

    @unix_only
    def test_a_live_with_no_ledger_named_stops_before_any_call(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(rt.md2gdoc, "connect") as connect:
            env = {k: v for k, v in os.environ.items() if k != rt.CALLS}
            with patch.dict(os.environ, env, clear=True):
                with self.assertRaises(rt.Stop) as caught:
                    rt.Live()
                self.assertIn("--calls CAP", str(caught.exception))
                connect.assert_not_called()
                path = self.calls_ledger(tmp, 5)
                self.assertEqual(rt.Live().ledger, path)
                connect.assert_called_once()

    @unix_only
    def test_two_processes_share_one_ledger_and_its_cap(self):
        code = ("import sys\nsys.path[:0] = [sys.argv[1]]\nfrom pathlib import Path\nimport record as rt\n"
                "try:\n    for _ in range(40):\n        rt.gate(Path(sys.argv[2]), 'files.export')\n"
                "except rt.Stop:\n    sys.exit(rt.STOPPED)\n")
        with tempfile.TemporaryDirectory() as tmp:
            path = self.calls_ledger(tmp, 53)  # 50 calls, 3 kept back
            procs = [subprocess.Popen([sys.executable, "-c", code, str(rt.HERE), str(path)]) for _ in range(2)]
            codes = {p.wait(timeout=120) for p in procs}
            led = rt._ledger_read(path)
            self.assertEqual((led["calls"], led["by_call"]), (50, {"files.export": 50}))
            self.assertIn(rt.STOPPED, codes, "80 tried, 50 sent: one process at least was stopped")
            self.assertLessEqual(codes, {0, rt.STOPPED})

    @unix_only
    def test_a_run_stopped_and_run_again_keeps_its_count_and_its_cap(self):
        """The cap only raised; each change said, old and new, and a cap asked below the stored one said to hold; once
        for one command's mark, its processes of `--jobs` saying nothing more."""
        with tempfile.TemporaryDirectory() as tmp, patch.object(sys, "__stderr__", io.StringIO()) as said:
            path = self.calls_ledger(tmp, 10)
            for _ in range(4):
                rt.gate(path, "files.export")
            for again, cap in ((10, 10), (5, 10), (20, 20)):
                rt.raise_caps(path, {"calls": again}, mark=f"run {again}")
                rt.raise_caps(path, {"calls": again}, mark=f"run {again}")  # a second process of the same run
                led = rt._ledger_read(path)
                self.assertEqual((led["calls"], led["caps"]["calls"]), (4, cap), f"--calls {again}")
            lines = [line for line in said.getvalue().splitlines() if "cap of calls" in line]
            self.assertEqual(len(lines), 2, lines)  # 10 again changes nothing and is said by no line
            self.assertIn("asked, 5, is below the one stored, 10, which holds", lines[0])
            self.assertIn("raised from 10 to 20", lines[1])
            fresh = Path(tmp) / "fresh.json"
            rt.raise_caps(fresh, {"calls": 3}, {"calls": 1000, "gdocs": 150})  # at its first use, as asked
            self.assertEqual(rt._ledger_read(fresh)["caps"], {"calls": 3, "gdocs": 150})
            self.assertIn("the cap of calls set to 3", said.getvalue())
            with self.assertRaises(SystemExit):
                rt.use_calls(0)
            self.assertEqual(os.environ[rt.CALLS], str(path))

    @unix_only
    def test_a_command_its_own_checks_refuse_leaves_the_cap_as_it_was(self):
        """`run --calls` refused by `check_state`, the recording begun by another record.py: the cap stays, and is
        raised by the first call of a command that passes them."""
        with tempfile.TemporaryDirectory() as tmp, patch.object(rt.signal, "signal"), \
                patch.object(rt, "one_recorder"), patch.object(sys, "__stderr__", io.StringIO()) as said, \
                patch.object(rt, "load_status", lambda: {"recorder": {"another": "state"}, "runs": [], "cases": {}}):
            path = self.calls_ledger(tmp, 10)
            before = path.read_bytes()
            with self.assertRaises(SystemExit) as caught:
                rt.main(["run", "--calls", "20"])
            self.assertIn("begin", str(caught.exception))
            self.assertEqual(path.read_bytes(), before)
            self.assertNotIn("cap of calls", said.getvalue())
            live = Runs.live(self, path)  # the first call of a command that passed its checks
            live.call("files.export", lambda: "text")
            self.assertEqual(rt._ledger_read(path)["caps"]["calls"], 20)
            self.assertIn("raised from 10 to 20", said.getvalue())

    @unix_only
    def test_the_processes_of_jobs_inherit_the_ledger_and_the_cap_asked(self):
        envs = []

        class Proc:
            def __init__(self, cmd, env=None):
                envs.append(env)

            def poll(self):
                return 0

        args = type("args", (), {"jobs": 2, "layer": "both", "route": "update", "fresh": False})()
        with tempfile.TemporaryDirectory() as tmp, patch.object(rt.subprocess, "Popen", Proc), \
                patch.object(rt.time, "sleep"):
            path = self.calls_ledger(tmp, 10)
            rt.use_calls(30)
            rt.spread(["CB-001", "CB-002"], args, False, Path(tmp))
        self.assertEqual(len(envs), 2)
        for env in envs:
            self.assertEqual(env[rt.CALLS], str(path))
            self.assertEqual(env[rt.CALLS_ASKED].split(" ")[0], "30")
            self.assertEqual(env[rt.PARENT], str(os.getpid()))

    @unix_only
    def test_a_process_of_jobs_needs_no_calls_and_every_other_live_command_does(self):
        worked = []
        with tempfile.TemporaryDirectory() as tmp, patch.object(rt.signal, "signal"), \
                patch.object(rt, "one_recorder", side_effect=AssertionError("no lock before --calls")), \
                patch.object(rt, "work", lambda *args: worked.append(args)):
            for argv in (["run"], ["drift"], ["combined"], ["hand", "CB-001", "H1"]):
                with self.subTest(argv=argv), self.assertRaises(SystemExit) as caught:
                    rt.main(argv)
                self.assertIn("--calls CAP", str(caught.exception))
            for command in ("run", "drift"):
                self.assertEqual(rt.main([command, "--only", "CB-001", "--slot", "0", "--report",
                                          str(Path(tmp) / "r.json")]), 0)
        self.assertEqual(len(worked), 2)
        for argv in (["run", "H1"], ["run", "H1", "--calls", "x"]):
            with self.subTest(argv=argv), self.assertRaises(SystemExit), \
                    contextlib.redirect_stderr(io.StringIO()):
                hand.main(argv)

    def test_a_file_is_written_whole_or_not_at_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.json"
            path.write_text("old")
            with patch.object(rt.os, "replace", side_effect=OSError("killed here")):
                with self.assertRaises(OSError):
                    rt.write_atomic(path, "new")
            self.assertEqual(path.read_text(), "old")
            rt.write_atomic(path, "new")
            self.assertEqual(path.read_text(), "new")
        source = Path(rt.__file__).read_text(encoding="utf-8")
        for name in ("record_path(rec[\"id\"])", "STATUS_FILE", "COMBINED_FILE", "store.SHARED_FILE"):
            self.assertIn(f"write_atomic({name}", source.replace("RECORD_DIR / ", ""), name)

    def test_every_read_of_a_command_is_held_to_the_settled_export_of_its_moment(self):
        read = lambda text: {"call": "export", "args": {}, "result": rt.T(text)}  # noqa: E731
        write = {"call": "batch_update", "args": {}, "result": {}}
        self.assertIsNone(rt.reads_settled([write], "a", "b"))
        self.assertTrue(rt.reads_settled([read("a"), write, read("b")], "a", "b"))
        self.assertFalse(rt.reads_settled([read("half"), write, read("b")], "a", "b"), "a first read, not the last")
        self.assertFalse(rt.reads_settled([read("a"), write, read("half")], "a", "b"))
        self.assertTrue(rt.reads_settled([read("a"), write, read("anything"), write, read("b")], "a", "b"),
                        "a read between two writes has no settled export to be held to")
        self.assertTrue(rt.reads_settled([read("a"), read("a")], "a", "a"))
        self.assertFalse(rt.reads_settled([read("a"), read("odd")], "a", "a"))
        refused = {"call": "batch_update", "args": {}, "error": {"status": 400}}
        self.assertFalse(rt.reads_settled([read("a"), refused, read("b")], "a", "a"), "a refused write wrote nothing")

    def test_a_run_that_sent_other_content_in_as_many_requests_is_a_row_of_the_index(self):
        def run(text: str) -> dict:
            return {"sync": {"argv": ["sync"], "exit": 0, "stdout": rt.T("pushed by 1 edits\n"), "stderr": rt.T(""),
                             "wrote": {"how": "edits", "requests": 1},
                             "traffic": [{"call": "batch_update", "args": {"requests": [{"insertText": text}]},
                                          "result": {}}]}}

        self.assertEqual(rt.acted(run("a"), run("a")), [])
        self.assertEqual(rt.acted(run("b"), run("a")),
                         ["sent the Doc other content: write 1 of 1, `batch_update`, is not the result's, "
                          "which made 1"])

    def test_a_doc_that_cannot_be_trashed_does_not_cost_the_section(self):
        class Run:
            def __init__(self, fails):
                self.fails, self.closed = fails, False

            def close(self):
                if self.fails:
                    raise OSError("no answer")
                self.closed = True

        runs = [Run(True), Run(False)]
        with patch.object(rt.sys, "__stderr__", None):
            rt.close_runs(None, runs)
        self.assertTrue(runs[1].closed)

    def test_a_finished_case_is_kept_by_a_run_started_again_and_an_unfinished_one_is_not(self):
        status = {"cases": {"CB-001": {"raw": {"status": "finished"}, "tool": {"status": "unfinished"}},
                            "CB-002": {"raw": {"status": "finished"}}}}
        with patch.object(rt, "load_record", lambda case_id: {"raw": {}}):
            self.assertTrue(rt._recorded("CB-002", ["raw"], status))
            self.assertFalse(rt._recorded("CB-001", ["raw", "tool"], status))
            self.assertFalse(rt._recorded("CB-003", ["raw"], status))
        with patch.object(rt, "load_record", lambda case_id: None):
            self.assertFalse(rt._recorded("CB-002", ["raw"], status), "the status file says so, the file is gone")

    def test_processes_are_handed_one_case_each_and_a_fault_stops_them_all(self):
        """`spread` with made-up processes: one that ends early has its case handed out once more, then is left
        unfinished and named; a process that ends on a fault of the recorder's stops the rest, at once."""
        script = {"CB-001": [0], "CB-002": [1, 1], "CB-003": [1, 0], "CB-004": [0]}
        started, stopped = [], []

        class Proc:
            def __init__(self, cmd, env=None):
                self.case = cmd[cmd.index("--only") + 1]
                started.append(self.case)
                self.code = script[self.case].pop(0)

            def poll(self):
                return self.code

            def terminate(self):
                stopped.append(self.case)
                self.code = -15

            def wait(self, timeout=None):
                return self.code

        args = type("args", (), {"jobs": 2, "layer": "both", "route": "update", "fresh": False})()
        done = []
        with tempfile.TemporaryDirectory() as tmp, patch.object(rt.subprocess, "Popen", Proc), \
                patch.object(rt.time, "sleep"), patch.object(rt.sys, "stderr", None):
            report = rt.spread(list(script), args, False, Path(tmp), on_case=done.append)
            self.assertEqual(sorted(started), ["CB-001", "CB-002", "CB-002", "CB-003", "CB-003", "CB-004"])
            self.assertEqual(list(report["faulted"]), ["CB-002"])
            self.assertEqual(sorted(done), ["CB-001", "CB-002", "CB-003", "CB-004"])
            self.assertFalse(report["fault"] or report["stopped"])
            script.update({"CB-001": [rt.RECORDER_FAULT], "CB-002": [None], "CB-003": [0], "CB-004": [0]})
            started.clear()
            report = rt.spread(list(script), args, False, Path(tmp))
            self.assertTrue(report["fault"])
            self.assertEqual((started, stopped[:1]), (["CB-001", "CB-002"], ["CB-002"]), "no further case is started")
            self.assertEqual(report["not_started"], ["CB-002", "CB-003", "CB-004"])

    def test_the_markers_are_resolved_with_the_file_s_side_kept(self):
        text = "A\n<<<<<<< api-edited\nfile side\n=======\nDoc side\n>>>>>>> hand-edited\nB\n=======\n"
        self.assertEqual(rt.lower_side_dropped(text), "A\nfile side\nB\n=======\n")

    def test_the_file_edits_of_whole_blocks_lines_and_everything(self):
        text = "P\n\n```python\nalpha = 1\nbeta = 2\n```\n\n- one\n  - two\n"
        edit = lambda **e: rt.apply_file_edit(text, e)  # noqa: E731
        self.assertEqual(edit(op="delete_block", where="alpha")[0], "P\n\n\n- one\n  - two\n")
        self.assertEqual(edit(op="delete_block", where="one")[0], None)
        self.assertEqual(edit(op="swap_lines", where="alpha")[0],
                         text.replace("alpha = 1\nbeta = 2", "beta = 2\nalpha = 1"))
        self.assertEqual(edit(op="swap_lines", where="beta"), (None, "the next line is blank or a fence line"))
        self.assertEqual(edit(op="indent_line", where="one", by=2)[0], text.replace("- one", "  - one"))
        self.assertEqual(edit(op="indent_line", where="two", by=-2)[0], text.replace("  - two", "- two"))
        self.assertIsNone(edit(op="indent_line", where="one", by=-2)[0])
        self.assertEqual(edit(op="move_para_to_end", where="P")[0], text[3:] + "\nP\n")
        self.assertEqual(edit(op="replace_all", where="FILE_START", text="")[0], "")
        self.assertEqual(rt.apply_file_edit("", {"op": "replace_all", "where": "FILE_START", "text": ""})[0], None)
        both = edit(op="both", where="P", edits=[{"op": "replace", "where": "alpha", "text": "X"},
                                                  {"op": "insert", "where": "FILE_END", "text": "E\n"}])[0]
        self.assertEqual(both, text.replace("alpha", "X") + "E\n")
        self.assertEqual(edit(op="replace", where="- ", text="* ", nth=2)[0], text.replace("  - two", "  * two"))

    def test_the_doc_edits_of_whole_blocks_styles_and_tables(self):
        doc, run = Edits.DOC, Edits.RUN
        plan = lambda d, **e: rt.plan_doc_edit(d, e)[0]  # noqa: E731
        self.assertEqual(plan(doc, op="delete", where="alpha", scope="block"),
                         [{"deleteContentRange": {"range": {"startIndex": 11, "endIndex": 32}}}])
        self.assertEqual(plan(run, op="delete", where="alpha", scope="block"),
                         [{"deleteContentRange": {"range": {"startIndex": 11, "endIndex": 29}}}],
                         "a code run is its whole paragraph, and the body's last newline stays")
        self.assertEqual(plan(doc, op="delete", where="DOC_ALL"),
                         [{"deleteContentRange": {"range": {"startIndex": 1, "endIndex": 32}}}])
        self.assertEqual(plan(doc, op="style", where="beta", style={"italic": True}, fields="italic"), [
            {"updateTextStyle": {"range": {"startIndex": 22, "endIndex": 26}, "textStyle": {"italic": True},
                                 "fields": "italic"}}])
        self.assertEqual(plan(doc, op="at", where="DOC_END", request="insertPageBreak"),
                         [{"insertPageBreak": {"location": {"index": 32}}}])
        self.assertEqual(rt.plan_doc_edit(doc, {"op": "table", "where": "beta", "request": "deleteTableRow"}),
                         (None, "the needle is in no table of the Doc"))
        cell = {"startIndex": 3, "endIndex": 9, "content": [paragraph(4, "beta\n")]}
        table = {"body": {"content": [{"endIndex": 1, "sectionBreak": {}}, {"startIndex": 2, "endIndex": 10, "table": {
            "tableRows": [{"tableCells": [cell]}]}}, paragraph(10, "\n")]}}
        self.assertEqual(plan(table, op="table", where="beta", request="insertTableRow", body={"insertBelow": True}), [
            {"insertTableRow": {"insertBelow": True, "tableCellLocation": {
                "tableStartLocation": {"index": 2}, "rowIndex": 0, "columnIndex": 0}}}])
        landed = rt.doc_landing(doc, doc, {"start": 30, "end": 30}, [{"insertPageBreak": {"location": {"index": 32}}}])
        self.assertIsNone(landed["text_is_the_request_applied"], "a request that makes structure says no text")


class Sources(unittest.TestCase):
    def test_an_odd_character_is_written_as_an_escape(self):
        """A tab, U+00A0 or U+E907 typed into these files is one an editor may change and no reader sees."""
        here = ROOT / "tests" / "roundtrip"
        for path in (here / "README.md", here / "cases.py", here / "record.py", here / "store.py", Path(__file__)):
            with self.subTest(file=path.name):
                self.assertTrue(path.read_text(encoding="utf-8").isascii())


if __name__ == "__main__":
    unittest.main()
