"""The round-trip record, checked with no network. Every file under tests/roundtrip/record/ is whole, is what the
recorder would write, names its route, date, recorder and input, and holds no id, email or name. What can be
computed again from stored data is: an edit's requests from the stored Doc and the needle, a file edit's text, how
a command says it wrote, the routes. And every md2gdoc command the record holds is run again through md2gdoc.main
against ReplayDrive, which answers only for the input that was recorded.

tests/roundtrip/README.md, Not covered, names the fields no offline check can prove: only `record.py drift` can."""

import collections
import copy
import datetime
import json
import re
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
import record as rt  # noqa: E402
import report  # noqa: E402
import store  # noqa: E402

RECORDS = {case_id: rt.load_record(case_id) for case_id in rt.recorded_ids()}
STORED = {case_id: store.stored(rec) for case_id, rec in RECORDS.items()}  # made once, for the two tests of the form
STATUS = rt.load_status()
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
                self.assertEqual(rec["covers"], cases.COVERS[case_id])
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
                        self.assertEqual(len(runs), 2)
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

    def test_each_file_is_what_the_recorder_writes(self):
        """A file changed by hand, or by a script that is not the recorder, is not its own packed form."""
        for case_id, rec in RECORDS.items():
            with self.subTest(case=case_id):
                text = rt.record_path(case_id).read_text(encoding="utf-8")
                # as `dump_record` writes it; that the packed form comes back as the record is how `rec` was read
                packed = store.pack(rec, rt.shared_store(), STORED[case_id])
                self.assertEqual(text, store.lines(packed, 0, 4) + "\n")
                self.assertTrue(text.isascii())

    def test_the_shared_file_is_what_the_recorder_writes(self):
        """The values two or more case files hold, built again from the case files."""
        path = rt.RECORD_DIR / store.SHARED_FILE
        if not path.exists():
            self.skipTest("no shared file: `record.py repack` has not run")
        built = store.dump_shared(store.build_shared(list(RECORDS.values()), list(STORED.values())))
        self.assertEqual(path.read_text(encoding="utf-8"), built)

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
                            mine = [] if not key.startswith("doc_edits") else \
                                [rt.API_REFUSED if "error" in entry else rt.API_EDIT]
                            self.assertEqual(entry["route"], seen["init"]["command"]["route"] + mine
                                             + command["route"], f"{label} {key}")

    def test_the_edits_recorded_are_the_case_s_edits(self):
        """Each edit of the case is there, or its scenario is named as one no two runs agreed on."""
        for case_id, rec in RECORDS.items():
            case = cases.BY_ID[case_id]
            parts = [("raw", rec["raw"]["observed"], {"edits": case["doc_edits"]},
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
        self.assertTrue(leaks({"a": {"b": "someone@example.com"}}))
        self.assertTrue(leaks({"a": "https://docs.google.com/document/d/short/edit"}))
        self.assertTrue(leaks({"store": {"0a1b2c3d": MADE_UP}}))
        for mask in (rt.doc_token(MADE_UP), rt.doc_token(MADE_UP, shape=True)):
            self.assertEqual(leaks({"link": f"https://docs.google.com/document/d/{mask}/edit"}), [])
            self.assertEqual(leaks({"link": "docs.google.com/document/d/" + mask.replace("_", "\\_") + "/edit"}), [])

    def test_every_case_is_recorded_or_listed_as_not(self):
        for case in cases.CASES:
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
                       and e["kind"] in ("run_differs", "no_two_runs_agree")}  # not an error met: that run is
                # made again at once and is no run of the two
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
                others = [m for m in re.findall(r"[0_-]{40,}", text.replace("\\_", "_")) if m != shape]
                self.assertEqual(others, [], f"{case_id} {run['run']}")

    def test_the_events_are_the_ones_the_recording_left(self):
        """The status file holds a digest of each case's events, written by the run that recorded the case and by
        nothing after it: an event deleted, changed or given another cause since fails here."""
        self.assertEqual({case_id: rt.events_digest(rec) for case_id, rec in RECORDS.items()},
                         STATUS["events_sha256"])

    def test_the_readme_s_numbers_are_the_status_file_s(self):
        text = report.README.read_text(encoding="utf-8")
        self.assertEqual(report.readme_with(text, report.generated(STATUS, RECORDS)), text,
                         "stale: run `python3 tests/roundtrip/report.py readme`")

    def test_a_result_that_rests_on_an_unsettled_read_is_in_the_readme(self):
        """A stored result in which md2gdoc's last read was not the settled export is named in the README, with
        the words that say it is not the usual behaviour; computed here with no function of the report's."""
        text = " ".join(report.README.read_text(encoding="utf-8").split())
        for case_id, rec in RECORDS.items():
            for part, seen in tool_parts(rec):
                for key, entry in tool_entries(seen):
                    if entry.get("tool_last_read_equals_settled") is False:
                        part_name = part.replace(" run 1", " A").replace(" run 2", " B")
                        self.assertIn(f"- {case_id} {part_name} {key} ", text)
                        line = text[text.index(f"- {case_id} {part_name} {key} "):][:400]
                        self.assertIn(report.NOT_USUAL, line)
        self.assertEqual([(r["case"], r["scenario"]) for r in report.unsettled_results(RECORDS)],
                         [("CB-012", "doc_edits/D06")], "the README's words about this list were written for one")

    def test_the_three_hashed_files_are_the_ones_that_made_the_record(self):
        """record.py, cases.py and store.py in the tree hash to the stamp every section carries: a change to any
        of them after the recording fails here until the record is made again."""
        here = Path(rt.__file__).resolve().parent
        now = {f"{name}_py_sha256": rt.file_sha256(here / f"{name}.py") for name in ("record", "cases", "store")}
        for case_id, rec in RECORDS.items():
            for section in (s for s in rt.LAYERS if s in rec):
                stamp = {k: v for k, v in rec[section]["recorder"].items() if k != "version"}
                self.assertEqual(stamp, now, f"{case_id} {section}")

    def test_every_section_a_case_is_due_is_there(self):
        for case in cases.CASES:
            rec = RECORDS.get(case["id"]) or {}
            due = set(case["layers"]) | set(STATUS["cases"].get(case["id"], {}))
            due |= {"tool_footer"} if "tool" in case["layers"] else set()
            due |= {"raw_create"} if case["id"] in cases.CREATE_SAMPLE and "raw" in case["layers"] else set()
            due |= {"tool_fresh"} if case["id"] in cases.FRESH_SAMPLE else set()
            self.assertEqual(due - set(rec), set(), case["id"])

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
                                             "tool_last_read_equals_settled", "route"):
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
            want = {run: {"scenario": key, "agreed_with_the_reset_run": key not in how["runs_of_the_others"]}
                    for run, key in zip(("A", "B"), rt.first_keys(cases.BY_ID[case_id]))}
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
        self.assertEqual(docs["this_recording"], {"created": created, "per_case": round(created / len(cases.CASES), 2),
                                                  "by_the_fresh_samples_beside_it": fresh})
        self.assertEqual((docs["smoke_runs_before_it"], docs["earlier_recordings"],
                          docs["all_the_status_file_counts"]), (smoke, earlier, created + fresh + smoke + earlier))

    def test_an_event_s_cause_and_what_md2gdoc_did_follow_from_the_run_and_the_result(self):
        """For a run of this recording that differs from a stored result: `cause` and `acted` computed again from
        the event's own run and that result."""
        checked = 0
        for case_id, rec in RECORDS.items():
            for event in rec["events"]:
                result = rt._result_of(rec, event)
                if event["kind"] != "run_differs" or result is None or event["scenario"].endswith("init"):
                    continue
                label = f"{case_id} event {event['n']}"
                self.assertEqual(event["acted"], rt.acted(event["saw"], result), label)
                self.assertEqual(event["cause"], rt.cause_of(result, event["saw"]), label)
                checked += 1
        self.assertGreater(checked, 0)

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
        if not rt.COMBINED_FILE.exists():
            self.skipTest("no combined run recorded")
        combined = json.loads(rt.COMBINED_FILE.read_text(encoding="utf-8"))
        self.assertEqual(combined["route"], "files.update")
        self.assertEqual(combined["input"], rt.T(cases.combined([c for c in cases.CASES if "raw" in c["layers"]])))
        self.assertEqual(combined["input_sha256"], rt.digest(combined["input"]))
        self.assertEqual(combined["digests"][0], combined["digests"][1])
        self.assertEqual(combined["digests"][0], rt.digest(combined["export"]))
        parts = rt.split_combined(combined["export"]["text"])
        for case_id, entry in combined["cases"].items():
            if entry["heading_found"]:
                self.assertEqual(entry["part"], rt.T(parts[case_id]), case_id)
            if "equals_alone" in entry:
                alone = RECORDS[case_id]["raw"]["observed"]["import"]["export"]["text"]
                self.assertEqual(entry["equals_alone"], entry["part"]["text"].strip("\n") == alone.strip("\n"), case_id)


class Recomputed(unittest.TestCase):
    """What the record stores and can also be computed from other things it stores: each must come out the same, so
    a changed byte in either is caught even when every digest was updated with it."""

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
                    if "tool_last_read_equals_settled" in entry:
                        self.assertEqual(entry["tool_last_read_equals_settled"],
                                         rt.last_export(command["traffic"]) == entry["export_after"]["text"], label)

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
            if "error" in entry:
                continue
            edit, landed, a = entry["edit"], entry["landed"], case["anchors"]
            was, now = "".join(landed["before"]), "".join(landed["after"])
            with self.subTest(edit=label):
                self.assertTrue(landed["text_is_the_request_applied"], "Google changed more text than it was sent")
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
                footer = text.find(md2gdoc.FOOTER_LABEL)
                above = footer < 0 or sum(len(x) for x in rt.paragraphs(text)[:landed["at"]]) + len(was) <= footer
                if edit["target"] == "footer":
                    self.assertFalse(above, "an edit named for the footer landed above it")
                else:
                    self.assertTrue(above, "an edit not named for the footer landed in it or under it")
                if edit["target"] == "code":  # in CB-023 the tool's Doc holds code and prose in one paragraph
                    self.assertTrue(any(a[k] in was for k in ("code_line", "code_last") if k in a))
                elif edit["target"] == "prose":
                    self.assertIn(a["prose_line"], was)
                    if edit.get("whole"):
                        self.assertEqual((landed["before"], landed["after"]), ([entry["used"]["needle"]], []))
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
                        self.assertTrue(not rest.strip("\n") or rest.lstrip("\n").startswith(md2gdoc.FOOTER_LABEL))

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
                        footer = file.find("\n" + md2gdoc.FOOTER_LABEL + "\n")
                        at = sum(len(x) for x in rt.paragraphs(file)[:landed["at"]])
                        # lines put in right above the label are above the footer; the label's own line is in it
                        above = footer < 0 or at <= footer or (at == footer + 1 and not landed["before"])
                        self.assertEqual(above, edit["target"] != "footer")
                        if edit["op"] == "join_lines":  # a join of two lines of the kind named, no fence line
                            self.assertEqual(len(was), 2)
                            self.assertFalse(any(line.startswith(fence) or not line for line in was), was)
                        if edit["target"] == "code" and landed["before"]:
                            self.assertFalse(any(a.get("prose_line", "no such line") in line for line in was), was)
                        if edit["target"] == "prose" and landed["before"]:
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
                            entry.get("tool_last_read_equals_settled", True):
                        missing = rt.words_missing(entry["documents.get"], entry["file_after"]["text"])
                        # the footer's time is each side's own: the minute of the last sync that wrote that side
                        self.assertEqual([w for w in missing if not re.fullmatch(r"\d\d[ap]m", w)], [],
                                         f"{case_id} {part} {key}")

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
                self.assertEqual(rt.words_missing(doc, export["text"]), [], f"{case_id} {label}")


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
        """The same exit code, output, file and state file, and every recorded call made: so the answers of Google
        the record holds for a command are the ones that lead md2gdoc to what the record says it did."""
        ran = 0
        for case_id, rec in RECORDS.items():
            for label, command, before, state, after, state_after, when in rt.tool_commands(rec):
                with self.subTest(case=case_id, command=label):
                    got = rt.replay_command(self.folder, command, before, state, when)
                    self.assertIsNone(got["crash"])
                    self.assertEqual(got["exit"], command["exit"])
                    self.assertEqual(got["stdout"], command["stdout"]["text"])
                    self.assertEqual(got["stderr"], command["stderr"]["text"])
                    self.assertEqual(got["file"], after)
                    if state_after is not None:
                        self.assertEqual(got["state"], state_after)
                    self.assertEqual(got["left"], [], "recorded calls the command did not make")
                    ran += 1
        self.assertGreater(ran, len(RECORDS))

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
        join = {"op": "delete", "where": "alpha = 1\n", "at": "\n", "alts": cases.line_ends("alpha = 1", at=True)}
        self.assertEqual(rt.plan_doc_edit(self.DOC, join), (
            [{"deleteContentRange": {"range": {"startIndex": 21, "endIndex": 22}}}],
            {"place": 0, "needle": "alpha = 1\n", "start": 21, "end": 22, "at": "\n"}))
        reqs, used = rt.plan_doc_edit(self.RUN, join)
        self.assertEqual(reqs, [{"deleteContentRange": {"range": {"startIndex": 20, "endIndex": 21}}}])
        self.assertEqual(used, {"place": 1, "needle": "alpha = 1" + VT, "start": 20, "end": 21, "at": VT,
                                "note": "a code run: the line ends in U+000B"})
        gone = {"op": "delete", "where": "alpha = 1\n", "alts": cases.line_ends("alpha = 1")}
        self.assertEqual(rt.plan_doc_edit(self.RUN, gone)[0],
                         [{"deleteContentRange": {"range": {"startIndex": 11, "endIndex": 21}}}])
        other = {"op": "insert", "where": MARK, "side": "after", "text": "\nIN",
                 "alts": [{"where": "Para one.\n", "text": "IN", "note": "no block"}]}
        self.assertEqual(rt.plan_doc_edit(self.RUN, other), (
            [{"insertText": {"location": {"index": 11}, "text": "IN"}}],
            {"place": 1, "needle": "Para one.\n", "start": 1, "end": 11, "note": "no block", "index": 11}))

    def test_a_needle_the_doc_lacks_is_no_edit(self):
        self.assertEqual(rt.plan_doc_edit(self.DOC, {"op": "delete", "where": "gamma"}),
                         (None, "the needle is not in the Doc's text"))
        self.assertEqual(rt.plan_doc_edit(self.RUN, {"op": "insert", "where": MARK, "text": "x"}),
                         (None, "the Doc's text holds no U+E907, the mark this edit is made at"))

    def test_every_standard_edit_of_a_code_line_has_a_needle_for_each_layer(self):
        """The raw layer's Doc holds a code line and a newline, the tool layer's a code run, its lines ended by
        U+000B: the edits that take the line's end with them find both."""
        edits = {e["id"]: e for e in cases.BY_ID["CB-001"]["doc_edits"]}
        for edit_id in ("D05", "D07"):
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

    def test_the_end_of_the_content_is_above_the_footer(self):
        label = md2gdoc.FOOTER_LABEL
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
        self.assertEqual((d04["text"].count("\n"), f04["text"].count("\n")), (1, 2))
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

    def test_every_case_has_a_place_in_the_combined_text(self):
        text = cases.combined(cases.CASES)
        for case in cases.CASES:
            self.assertIn(f"## {case['id']}\n\n{case['markdown']}", text)
        last = [c for c in cases.CASES if c["open_ended"]]
        self.assertTrue(all(text.index(f"## {c['id']}\n") > text.index("## CB-031\n") for c in last))

    def test_the_samples_name_cases_that_exist(self):
        for sample in (cases.FOOTER_SAMPLE, cases.CREATE_SAMPLE, cases.FRESH_SAMPLE):
            self.assertLessEqual(set(sample), set(cases.BY_ID))
        self.assertEqual(len(cases.FOOTER_SAMPLE), 6)
        for case_id in cases.FRESH_SAMPLE:
            self.assertLessEqual(set(cases.FRESH_SCENARIOS), set(rt.scenario_keys(cases.BY_ID[case_id])))

    def test_each_run_s_first_scenario_is_another_one(self):
        """The scenario a run makes on the Doc `init` has just created, with no reset, differs between a case's two
        runs, so each is compared with a run from a reset Doc; over the cases every kind of scenario takes a turn."""
        firsts = [rt.first_keys(case) for case in cases.CASES]
        self.assertTrue(all(a != b for a, b in firsts))
        kinds = {key.split("/")[0] for pair in firsts for key in pair}
        self.assertEqual(kinds, {"sync_again", "doc_edits", "file_edits"})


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

    def live(self):
        live = rt.Live.__new__(rt.Live)
        live.calls, live.retries, live.created = collections.Counter(), 0, 0
        live.last_export, live.transients = {}, []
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

    def test_a_reset_doc_that_differs_in_the_numbering_of_its_ids_alone_is_the_same_doc(self):
        def doc(first: str, second: str) -> dict:
            return {"body": {"content": [{"bullet": {"listId": first}}, {"bullet": {"listId": second}}]},
                    "lists": {first: {"n": 1}, second: {"n": 2}}}

        after_init, after_reset = doc("LIST_4", "LIST_5"), doc("LIST_1", "LIST_2")
        self.assertEqual(rt.renumbered(after_init), rt.renumbered(after_reset))
        self.assertNotEqual(rt.renumbered(after_init), rt.renumbered(doc("LIST_1", "LIST_1")))


class Sources(unittest.TestCase):
    def test_an_odd_character_is_written_as_an_escape(self):
        """A tab, U+00A0 or U+E907 typed into these files is one an editor may change and no reader sees."""
        here = ROOT / "tests" / "roundtrip"
        for path in (here / "README.md", here / "cases.py", here / "record.py", here / "store.py", Path(__file__)):
            with self.subTest(file=path.name):
                self.assertTrue(path.read_text(encoding="utf-8").isascii())


if __name__ == "__main__":
    unittest.main()
