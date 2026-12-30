"""Release A of PD-005 over the whole round-trip record, offline: the settled read (R1), the marker rule (in R7), the
footer's rule (R8) and the cure of cause 2. One class per rule, each over every case of the record the rule can
touch, and `Same`, the negative: every recorded command no rule changes gives the recorded result, byte for byte.
`Same` leaves to test_roundtrip.Replay the cases that test replays, with the same fake and the same assertions, so
the default run of every test file replays every recorded command once; with MD2GDOC_ROUNDTRIP_ALL both replay every
case. So this file run alone, without MD2GDOC_ROUNDTRIP_ALL, does not replay the 9,553 commands of Replay's cases.
The one-off reads of `SettledRead` are injected for one in three of each kind by default, and all of them with
MD2GDOC_ROUNDTRIP_ALL.

Which commands a rule changes is told from the record alone, by `test_roundtrip.changed_on_purpose`. The commands
run against `test_roundtrip.SettledDrive`, whose docstring says all the fake assumes; where a test here gives it
more than a recorded command's own calls, `how` below says what. The inputs under "synthetic" are made up, not
recorded, and say so in their names.

No call to Google is made by anything here.
"""

from __future__ import annotations

import collections
import contextlib
import copy
import io
import json
import os
import re
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")) if p not in sys.path]

import md2gdoc  # noqa: E402
import record as rt  # noqa: E402
import test_roundtrip as T  # noqa: E402

md2gdoc.READ_GAP = 0  # the seconds between the two exports of a read; nothing here waits


# Release A's paths, which every state of rules 1 takes until its take-over (PD-005, R9). This module holds them with
# md2gdoc.TAKE_OVER off for its run, so `init` makes a state of rules 1, as every md2gdoc before release B made one,
# and no command takes it over; tests/test_release_b.py `SwitchedOn` holds every command with the switch on.
RELEASE_A = unittest.mock.patch.object(md2gdoc, "TAKE_OVER", False)


def setUpModule():
    RELEASE_A.start()


def tearDownModule():
    RELEASE_A.stop()

RECORDS = T.RECORDS
CHANGED = {case_id: T.changed_on_purpose(rec) for case_id, rec in RECORDS.items() if "tool" in rec}
AFTER = {case_id: T.held_after(rec) for case_id, rec in RECORDS.items() if "tool" in rec}
MORE = ("sync_second", "resolved")  # the syncs a scenario runs after its first


def commands(rule=None, cases=None):
    """Every recorded command (case, label, command, file before, state before, file after, state after, time) that
    `rule` changes on purpose: None for those no rule changes."""
    for case_id in cases if cases is not None else CHANGED:
        for label, *rest in rt.tool_commands(RECORDS[case_id]):
            if CHANGED[case_id].get(label) == rule:
                yield (case_id, label, *rest)


def text_of(node):
    return node["text"] if isinstance(node, dict) and "text" in node else node


def doc_of(node):
    return node.get("documents.get", node)


def how(case_id: str, label: str) -> dict:
    """What SettledDrive is given for a command beside the command's own recorded calls.

    For every command, `after`: the `documents.get` the recorder read right after it. For a command a rule changes,
    `open_end`: the new command may make a write release 0.1.0 did not, which ends it and is kept for the test to
    look at, so what the command does after that write is not run. For a conflict or a refusal that is gone,
    `no_comments`: the new command may replace the Doc, and reads its comments first. For a command 0.1.0 refused
    before any call, for marker lines, `before`: the reads the record holds of the Doc as it stood then, which are
    the export and the `documents.get` the recorder settled on after `init`, or after the scenario's edit of the
    Doc, and the version as the record masks every version."""
    rule = CHANGED[case_id].get(label)
    given = {"after": AFTER[case_id][label]}
    if rule:
        given["open_end"] = True
    if rule in ("cure", "markers"):
        given["no_comments"] = True
    if rule == "markers" and label.split("/")[-1] not in MORE:
        entry = T.scenario_of(RECORDS[case_id], label)
        init = T.scenario_of(RECORDS[case_id], re.split(r"/(?:sync_again|doc_edits|file_edits)", label)[0] + "/init")
        at = (entry["export_after_edit"], entry["documents.get_after_edit"]) if "export_after_edit" in entry \
            else (init["export_after"], init["documents.get"])
        given["before"] = {"export": at[0], "get_doc": {"documents.get": doc_of(at[1])}, "version": "VERSION"}
    return given


def result(got: dict, fake) -> tuple:
    """All of what a command gave, to hold two runs of it against each other."""
    return (got["exit"], got["stdout"], got["stderr"], got["file"], got["state"], (got["crash"] or {}).get("type"),
            fake.new_write, [c["call"] for c in got["left"] if c["call"] not in T.READS])


def words(text: str) -> set:
    return set(re.findall(r"[A-Za-z0-9]+", text)) - {"nbsp"}


def body_of(text: str, own: str | None = None) -> str:
    return md2gdoc.split_footer(md2gdoc.normalize(text), own)[0]


class Replayed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def run_command(self, case_id, label, command, before, state, when, **more):
        return T.replay_settled(self.folder, command, before, state, when, **{**how(case_id, label), **more})


class Same(Replayed):
    """The negative. PD-005's table says "same" for all that the four rules leave alone."""

    def test_every_command_no_rule_changes_gives_the_recorded_result_byte_for_byte(self):
        """The exit code, both outputs, the file and the state file as recorded, and every recorded write made with
        the recorded input in the recorded order: the fake answers a write for nothing else. The cases
        test_roundtrip.Replay replays in the same run are left to it, which asserts the same of each command."""
        ran = stood_in = 0
        everything = bool(os.environ.get("MD2GDOC_ROUNDTRIP_ALL"))
        replayed = set() if everything else set(T.costly_cases(every_full=True)) & set(CHANGED)
        for case_id, label, command, before, state, file_after, state_after, when in commands(
                None, [case_id for case_id in CHANGED if case_id not in replayed]):
            with self.subTest(case=case_id, command=label):
                got, fake = self.run_command(case_id, label, command, before, state, when)
                self.assertEqual((got["crash"] or {}).get("type"), command.get("crash", {}).get("type"))
                self.assertEqual(got["exit"], command["exit"])
                self.assertEqual(got["stdout"], command["stdout"]["text"])
                self.assertEqual(got["stderr"], command["stderr"]["text"])
                self.assertEqual(got["file"], T.with_own_ends(before, file_after))
                if state_after is not None:
                    self.assertEqual(got["state"], state_after)
                self.assertEqual([c["call"] for c in got["left"] if c["call"] not in T.READS], [])
                ran += 1
                stood_in += fake.stood_in
        changed = collections.Counter(rule for labels in CHANGED.values() for rule in labels.values())
        elsewhere = sum(1 for _ in commands(None, sorted(replayed)))
        self.assertGreater(ran, 1000)
        self.assertEqual((ran + elsewhere, dict(changed)), (
            14132, {"footer": 130, "cure": 82, "markers": 18, "unchanged": 12, "held": 3, "control": 125, "taken": 43,
                    "after taken": 43}))
        # The commands whose last read of `documents.get` the record does not hold, the export having come out as
        # before the command: there the fake gave the one read before the write, and that is the fake's guess.
        # 32 before R9's refusal of control characters took 4 of them before any read (PT-088, `Control`)
        self.assertEqual(stood_in, 28) if everything else self.assertLessEqual(stood_in, 28)

    def test_the_commands_a_rule_changes_are_few_and_named(self):
        cases = collections.defaultdict(set)
        for case_id, labels in CHANGED.items():
            for label, rule in labels.items():
                cases[rule].add(case_id)
        self.assertEqual(sorted(cases["markers"]), ["CB-511", "TX-565"])
        self.assertEqual(sorted(cases["unchanged"]), ["CB-006", "CB-015", "CB-103", "CB-111", "CB-399"])
        self.assertEqual(sorted(cases["footer"]), sorted({*T.R8_FILES, *(
            i for i, rec in RECORDS.items() if any(e in str(list(CHANGED.get(i, {}))) for e in T.R8_EDITS))}))
        edits = collections.Counter(label.split("/")[-1] for labels in CHANGED.values()
                                    for label, rule in labels.items() if rule == "cure")
        self.assertEqual(dict(edits), {"F15": 22, "F22": 24, "F41": 26, "F21": 9, "F03": 1})  # LE-003's two: `Control`

    def test_no_comments_read_of_the_record_holds_a_comment(self):
        """What `no_comments` rests on."""
        reads = 0
        for case_id in CHANGED:
            for _, command, *_ in rt.tool_commands(RECORDS[case_id]):
                for call in command["traffic"]:
                    if call["call"] == "get_doc" and call["args"].get("comments") and "result" in call:
                        reads += 1
                        self.assertFalse(doc_of(call["result"]).get("comments"), case_id)
        self.assertGreater(reads, 1000)


PAIRS = (("export_after", "documents.get"), ("export_after_edit", "documents.get_after_edit"),
         ("export", "documents.get"))


def stored_pairs(node, trail=()):
    """Every export the record stores beside the `documents.get` read with it, as (where, export, Doc)."""
    if isinstance(node, dict):
        for a, b in PAIRS:
            if a in node and isinstance(node.get(b), dict) and "body" in node[b] and isinstance(text_of(node[a]), str):
                yield trail, text_of(node[a]), node[b]
        for key, value in node.items():
            if key not in ("events", "earlier_events", "traffic"):
                yield from stored_pairs(value, trail + (key,))
    elif isinstance(node, list):
        for n, value in enumerate(node):
            yield from stored_pairs(value, trail + (n,))


def one_off_reads():
    """Every read the record keeps that was not the settled one, as (case, layer, scenario, text): the exports the
    recorder saw once while a Doc settled (`transient_read`), and the exports md2gdoc itself read in a run that the
    recorder threw away because it rested on such a read (`rests_on_unsettled_read`): those of them the event's
    `places` name as not the result's."""
    for case_id, rec in RECORDS.items():
        for event in rec.get("events", []) + rec.get("earlier_events", []):
            saw = event.get("saw")
            if event.get("kind") == "transient_read" and isinstance(saw, dict) and "export" in saw:
                yield case_id, event["layer"], event.get("scenario"), text_of(saw["export"]), "transient_read"
            elif event.get("kind") == "rests_on_unsettled_read":
                traffic = (saw.get("sync") or saw.get("command") or {}).get("traffic", [])
                for n in re.findall(r"^/(?:sync|command)/traffic\[(\d+)\]/result/text$",
                                    "\n".join(event["places"]), re.M):
                    yield case_id, event["layer"], event.get("scenario"), text_of(traffic[int(n)]["result"]), "rests"


class SettledRead(Replayed):
    """R1. A read is `documents.get` and two exports that agree and show the code the Doc holds."""

    def test_every_stored_pair_passes_the_counts_and_no_one_off_read_does(self):
        """PD-005's numbers: 12,349 pairs accepted, none rejected; 115 one-off reads, each rejected against every
        Doc its own layer stored for its scenario."""
        kept = dropped = 0
        one = collections.Counter()
        for case_id, rec in RECORDS.items():
            docs = collections.defaultdict(list)
            for layer in ("raw", "tool", "tool_footer"):
                for trail, export, doc in stored_pairs(rec.get(layer, {})):
                    docs[layer].append((trail, doc))
                    kept += md2gdoc.shows_code(export, doc)
                    dropped += not md2gdoc.shows_code(export, doc)
            for _, layer, scenario, export, kind in one_off_reads():
                if _ != case_id or kind != "transient_read":
                    continue
                mine = [d for t, d in docs[layer] if scenario in t] or \
                    [d for t, d in docs[layer] if "init" in t or "import" in t]
                self.assertTrue(mine, (case_id, layer, scenario))
                one[any(md2gdoc.shows_code(export, d) for d in mine)] += 1
        self.assertEqual((kept, dropped, dict(one)), (12349, 0, {False: 115}))

    def test_a_one_off_read_at_any_place_of_its_command_changes_nothing(self):
        """Each recorded one-off read is put in place of each export its scenario's commands read, the first of a
        pair, the second, and both: the command gives what it gives on the settled reads, to the byte, the writes
        included. Both, because two exports that agree are not enough: they must show the code the Doc holds.

        One place is not a read of a pair: the one export right before a whole replace, which must equal the
        settled read (R1). A one-off read there is what a Doc that moved looks like, so the command ends, exit 3,
        the Doc not written and the state file as it was, and the next sync starts over.

        Every one-off read with MD2GDOC_ROUNDTRIP_ALL; else every third, of each kind, in the record's order."""
        ran = collections.Counter()
        by_label = {(case_id, label): rest for case_id in CHANGED
                    for label, *rest in rt.tool_commands(RECORDS[case_id])}
        settled: dict = {}
        everything, of_kind = bool(os.environ.get("MD2GDOC_ROUNDTRIP_ALL")), collections.Counter()
        for case_id, layer, scenario, export, kind in one_off_reads():
            of_kind[kind] += 1
            if not everything and (of_kind[kind] - 1) % 3:
                continue
            if layer == "raw":
                ran["of the raw layer, where md2gdoc does not run"] += 1
                continue
            runs = [f"run {n}/" for n, _ in enumerate(RECORDS[case_id][layer]["runs"], 1)] \
                if layer == "tool_footer" else [""]
            labels = [f"{layer}/{run}{scenario}{more}" for run in runs for more in ("", *(f"/{m}" for m in MORE))]
            labels = [label for label in labels if (case_id, label) in by_label]
            if not labels:  # then into the sync of the Doc as `init` left it, which a scenario starts from
                ran["of a scenario the record did not keep"] += 1
                labels = [f"{layer}/{run}sync_again" for run in runs]
                labels = [label for label in labels if (case_id, label) in by_label]
            for label in labels:
                if CHANGED[case_id].get(label) == "markers" and label.split("/")[-1] in MORE:
                    continue  # no read of the Doc as it stood then is in the record (`how`)
                if CHANGED[case_id].get(label) in ("control", "after taken"):  # refused: no export read, no place
                    ran["of a command refused before any read, for a control character (`Control`)"] += 1
                command, before, state, _, _, when = by_label[case_id, label]
                if (case_id, label) not in settled:
                    got, fake = self.run_command(case_id, label, command, before, state, when)
                    settled[case_id, label] = (result(got, fake), fake.exports)
                want, exports = settled[case_id, label]
                places = [{n: export} for n in range(exports)] + \
                    [{n: export, n + 1: export} for n in range(0, exports, 2)]
                for inject in places:
                    with self.subTest(case=case_id, command=label, at=sorted(inject), kind=kind):
                        got, fake = self.run_command(case_id, label, command, before, state, when, inject=inject)
                        if got["exit"] == md2gdoc.EXIT_MOVED and result(got, fake) != want:
                            self.assertIn("the Doc changed while", got["stderr"])
                            self.assertEqual([c for c in fake.calls if c not in T.READS], [])
                            self.assertEqual(fake.calls[-2:], ["version", "export"])
                            self.assertEqual(got["state"], state)
                            self.assertEqual(body_of(got["file"], state["doc_id"]), body_of(before, state["doc_id"]))
                            ran["refused before a whole replace, nothing written to the Doc"] += 1
                            continue
                        self.assertEqual(result(got, fake), want)
                        ran["injected"] += 1
                ran[kind] += 1
        self.assertEqual(dict(ran), {
            "injected": 927, "refused before a whole replace, nothing written to the Doc": 34,
            "transient_read": 253, "rests": 22,  # counted once for each command of the scenario
            "of a scenario the record did not keep": 30, "of the raw layer, where md2gdoc does not run": 1,
            "of a command refused before any read, for a control character (`Control`)": 4}
            if everything else {
                "injected": 324, "refused before a whole replace, nothing written to the Doc": 18,
                "transient_read": 85, "rests": 8, "of a scenario the record did not keep": 11,
                "of a command refused before any read, for a control character (`Control`)": 2})

    def test_exports_that_never_agree_end_a_recorded_sync_with_nothing_written(self):
        """Synthetic reads in recorded commands: ten exports, no two alike, in place of every read of a sync that
        pulled a Doc edit and of one that pushed a file edit. Exit 1, saying so; the file, the state file and the
        Doc are as they were."""
        for label in ("tool/doc_edits/D01", "tool/file_edits/F01"):
            command, before, state, _, _, when = next(
                rest for found, *rest in rt.tool_commands(RECORDS["CB-001"]) if found == label)
            with self.subTest(command=label):
                self.assertEqual(command["exit"], 0)
                got, fake = self.run_command("CB-001", label, command, before, state, when,
                                             inject={n: f"read {n}\n" for n in range(2 * md2gdoc.READ_TRIES)})
                self.assertEqual((got["exit"], got["stdout"], got["file"], got["state"]), (1, "", before, state))
                self.assertIn("did not settle: 10 reads", got["stderr"])
                self.assertIn("nothing was written; run it again", got["stderr"])
                self.assertEqual(fake.calls, ["export", "get_doc", "export"] * md2gdoc.READ_TRIES)

    def test_ten_reads_alike_that_lack_the_doc_s_code_are_taken_and_the_command_says_so(self):
        """A recorded one-off read of CB-001, the code's backticks gone, in place of all ten exports of the sync
        after `init`: PD-005 takes ten reads that agree as the Doc's text, with a warning. So the file loses its
        fence here, and the warning is what tells the person why."""
        export = next(text for case_id, layer, _, text, kind in one_off_reads()
                      if (case_id, layer, kind) == ("CB-001", "tool", "transient_read") and "`" not in text)
        command, before, state, _, _, when = next(
            rest for found, *rest in rt.tool_commands(RECORDS["CB-001"]) if found == "tool/sync_again")
        got, fake = self.run_command("CB-001", "tool/sync_again", command, before, state, when,
                                     inject={n: export for n in range(2 * md2gdoc.READ_TRIES)})
        self.assertEqual(got["exit"], 0)
        self.assertIn("shows less code than `documents.get` holds, the same in all 10 reads", got["stderr"])
        self.assertNotIn("```", got["file"])

    # Synthetic: made-up Docs and exports, for what the record cannot hold.

    CODE = {"body": {"content": [{"paragraph": {"elements": [{"textRun": {
        "content": "alpha = 1\n", "textStyle": {"weightedFontFamily": {"fontFamily": "Roboto Mono"}}}}]}}]}}
    BLOCKS = {"body": {"content": [{"paragraph": {"elements": [{"textRun": {
        "content": f"{md2gdoc.CODE_MARK}one\n{md2gdoc.CODE_MARK}\n{md2gdoc.CODE_MARK}two\n{md2gdoc.CODE_MARK}\n"}}]}}]}}

    class Drive:
        def __init__(self, doc, exports):
            self.doc, self.exports, self.calls = doc, list(exports), []

        def get_doc(self, doc_id, comments=False):
            self.calls.append("get_doc")
            return self.doc

        def export(self, doc_id):
            self.calls.append("export")
            return self.exports.pop(0) if len(self.exports) > 1 else self.exports[0]

    def test_synthetic_two_exports_that_agree_and_lack_the_doc_s_code_are_read_again(self):
        out: dict = {}
        d = self.Drive(self.CODE, ["alpha \\= 1\n", "alpha \\= 1\n", "`alpha = 1`\n"])
        self.assertEqual(md2gdoc.read_doc(None, out, d, "x", None), (None, "`alpha = 1`\n", self.CODE))
        self.assertEqual(d.calls, ["export", "get_doc", "export"] * 2)
        self.assertEqual(out, {})

    def test_synthetic_a_backtick_that_is_escaped_or_inside_a_fence_shows_no_code_span(self):
        for export in ("alpha \\` 1\n", "```\nalpha = `1`\n```\n", "alpha = 1\n"):
            self.assertFalse(md2gdoc.shows_code(export, self.CODE), export)
        for export in ("`alpha = 1`\n", "\\\\`alpha = 1`\n"):
            self.assertTrue(md2gdoc.shows_code(export, self.CODE), export)

    def test_synthetic_an_export_with_fewer_fences_than_the_doc_has_blocks_is_not_settled(self):
        self.assertFalse(md2gdoc.shows_code("one\n\ntwo\n", self.BLOCKS))
        self.assertFalse(md2gdoc.shows_code("```\none\n\n    ```\n    two\n", self.BLOCKS), "an indented fence line")
        # Fenced blocks against code blocks, not fence lines against pairs of marks, which PD-005 wrote and which
        # let one whole block pass for two: the slack version passed every pair of the record as this one does.
        self.assertFalse(md2gdoc.shows_code("```\none\n```\n\ntwo\n", self.BLOCKS), "one block of two exported")
        self.assertFalse(md2gdoc.shows_code("```\none\n\ntwo\n```\n", self.BLOCKS), "two blocks as one")
        self.assertTrue(md2gdoc.shows_code("```\none\n```\n\n```\ntwo\n```\n", self.BLOCKS))
        self.assertTrue(md2gdoc.shows_code("```python\none\n```\n\n````\ntwo\n````\n", self.BLOCKS))
        cell = {"body": {"content": [{"table": {"tableRows": [{"tableCells": [{"content":
               self.CODE["body"]["content"]}]}]}}]}}
        self.assertFalse(md2gdoc.shows_code("| alpha = 1 |\n", cell), "a run of the code font in a table's cell")

    def test_synthetic_exports_that_never_agree_end_the_command_and_nothing_is_written(self):
        d = self.Drive(self.CODE, [f"`alpha = {n}`\n" for n in range(40)])
        with self.assertRaises(SystemExit) as caught:
            md2gdoc.read_doc(None, {}, d, "x", None)
        self.assertIn("did not settle: 10 reads", str(caught.exception))
        self.assertIn("nothing was written", str(caught.exception))
        self.assertEqual(d.calls, ["export", "get_doc", "export"] * md2gdoc.READ_TRIES)

    def test_synthetic_ten_exports_that_agree_and_lack_code_are_taken_with_a_warning(self):
        out: dict = {}
        d = self.Drive(self.CODE, ["alpha \\= 1\n"])
        self.assertEqual(md2gdoc.read_doc(None, out, d, "x", None)[1], "alpha \\= 1\n")
        self.assertEqual(len(d.calls), 3 * md2gdoc.READ_TRIES)
        self.assertIn("shows less code", out["warnings"][0])

    def test_synthetic_nine_exports_that_agree_and_one_that_does_not_are_not_taken(self):
        d = self.Drive(self.CODE, ["alpha \\= 1\n"] * 9 + ["alpha \\= 2\n"])
        with self.assertRaises(SystemExit):
            md2gdoc.read_doc(None, {}, d, "x", None)

    def test_synthetic_a_doc_that_moved_before_a_whole_replace_is_not_replaced(self):
        class Writes(self.Drive):
            def update(self, doc_id, markdown):
                self.calls.append("update")

        d = Writes({"body": {"content": []}}, ["old\n\n> quote\n", "moved\n"])
        d.exports.pop(0)
        with self.assertRaises(md2gdoc.Moved):
            md2gdoc.write_doc(d, "x", "old\n", "old\n\n> quote\n", doc={"body": {"content": []}}, export="old\n")
        self.assertNotIn("update", d.calls)


class Cure(Replayed):
    """Cause 2's cure: the Doc's text is read with the fences of the file of the last sync, which the state file
    holds, and no longer with those of the file as it is now."""

    def test_no_edit_of_the_file_alone_ends_in_a_conflict(self):
        """The 62 recorded conflicts of the tool layer after F15, F22 and F41 but LE-003's two, of a file that holds a
        vertical tab, which `Control` holds refused first, and the 12 of the footer layer's two runs. Each now leaves
        the file as the person wrote it, with no marker and the state as it was, and replaces the Doc: by text that
        holds every word of the file but its fences' languages, and no word the edit took out of the file. The fake
        ends the command at that write, which the record cannot answer."""
        gone = collections.Counter()
        for case_id, label, command, before, state, file_after, _, when in commands("cure"):
            if command["exit"] != md2gdoc.EXIT_CONFLICT:
                continue
            with self.subTest(case=case_id, command=label):
                self.assertTrue(md2gdoc.marker_lines(file_after), "release 0.1.0 marked the file")
                got, fake = self.run_command(case_id, label, command, before, state, when)
                own = state["doc_id"]
                self.assertEqual((got["crash"] or {}).get("type"), "NewWrite")
                self.assertFalse(md2gdoc.marker_lines(got["file"]))
                self.assertEqual(body_of(got["file"], own), body_of(before, own))
                self.assertEqual(got["state"], state)
                call, sent = fake.new_write
                self.assertEqual(call, "update")
                self.assertEqual([c for c in fake.calls if c not in T.READS], ["update"])
                upload = md2gdoc.split_footer(sent["markdown"]["text"], own)[0]
                fences = "\n".join(x for x in before.split("\n") if re.match(r" {0,3}(```|~~~)", x) or "```" in x
                                   or "~~~" in x)
                init = T.scenario_of(RECORDS[case_id], label.split("/file_edits/")[0] + "/init")
                self.assertLessEqual(words(upload), words(body_of(before, own)))
                self.assertLessEqual(words(body_of(before, own)) - words(upload), words(fences))
                taken_out = words(body_of(init["file_after"]["text"], own)) - words(body_of(before, own))
                self.assertFalse(taken_out & words(upload))
                gone[label.split("/")[0], label.split("/")[-1]] += 1
        self.assertEqual(sum(n for (layer, _), n in gone.items() if layer == "tool"), 60)
        self.assertEqual(dict(gone), {("tool", "F15"): 18, ("tool", "F22"): 20, ("tool", "F41"): 22,
                                      ("tool_footer", "F15"): 4, ("tool_footer", "F22"): 4,
                                      ("tool_footer", "F41"): 4})

    def test_the_two_other_recorded_exits_2_after_a_file_edit_were_the_marker_rule_s(self):
        """PD-005 counts 64 in the tool layer, 62 of them of cause 2. The other two are CB-511's, refused for its
        own marker lines, which `Markers` holds: so no recorded edit of the file alone ends in exit 2 any more. Two of
        the 62, LE-003's, are refused first now, for the vertical tab the file holds (`Control`)."""
        ended = collections.Counter(
            CHANGED[case_id].get(label) for case_id in CHANGED
            for label, command, *_ in rt.tool_commands(RECORDS[case_id])
            if label.startswith("tool/file_edits/") and label.split("/")[-1] not in MORE
            and command["exit"] == md2gdoc.EXIT_CONFLICT and "doc_edit" not in T.scenario_of(RECORDS[case_id], label))
        self.assertEqual(dict(ended), {"cure": 60, "markers": 2, "control": 2})

    def test_a_file_whose_edit_was_pushed_keeps_its_fences_languages(self):
        """Release 0.1.0 pushed these edits and then wrote the file anew, a fence's language lost (F21). Now the
        file is left as written, the Doc is written as recorded, or by the same call with the text of the file,
        and the state file holds the file."""
        seen = collections.Counter()
        for case_id, label, command, before, state, file_after, state_after, when in commands("cure"):
            if command["exit"] == md2gdoc.EXIT_CONFLICT:
                continue
            with self.subTest(case=case_id, command=label):
                got, fake = self.run_command(case_id, label, command, before, state, when)
                own = state["doc_id"]
                if got["file"] == T.with_own_ends(before, file_after):
                    self.assertEqual(result(got, fake)[:3] + (got["state"],), (
                        command["exit"], command["stdout"]["text"], command["stderr"]["text"], state_after))
                    seen["as recorded"] += 1
                    continue
                self.assertEqual(body_of(got["file"], own), body_of(before, own))
                self.assertNotEqual(body_of(file_after, own), body_of(before, own), "0.1.0 changed the file")
                self.assertEqual([c for c in fake.calls if c not in T.READS], ["update"])
                if fake.new_write:
                    seen["the Doc replaced by another text than 0.1.0 sent"] += 1
                    self.assertEqual(words(md2gdoc.split_footer(fake.new_write[1]["markdown"]["text"], own)[0])
                                     | {"ruby", "markdown", "python"}, words(body_of(before, own)))
                else:
                    seen["the Doc replaced as recorded"] += 1
                    self.assertEqual((got["exit"], got["stdout"]), (command["exit"], command["stdout"]["text"]))
                    self.assertEqual(got["state"]["local"]["text"], body_of(before, own))
        self.assertEqual(dict(seen), {"as recorded": 1, "the Doc replaced as recorded": 8,
                                      "the Doc replaced by another text than 0.1.0 sent": 1})

    def test_an_unchanged_doc_read_with_its_snapshot_s_languages_is_in_sync(self):
        """The 12 second syncs after a Doc edit (CB-006, CB-015, CB-103, CB-111, CB-399) whose state 0.1.0's first
        sync left with other fences' languages in `local` than in `snapshot`: 0.1.0 read the unchanged Doc with
        `local`'s, called it changed and wrote the file anew, a fence line rewritten and nothing else. Now the Doc
        reads as its snapshot with the snapshot's own languages (`md2gdoc.doc_form`): in sync, nothing written."""
        ran = collections.Counter()
        for case_id, label, command, before, state, file_after, _, when in commands("unchanged"):
            with self.subTest(case=case_id, command=label):
                lost = [(a, b) for a, b in zip(before.split("\n"), file_after.split("\n")) if a != b]
                self.assertEqual(len(before.split("\n")), len(file_after.split("\n")))
                self.assertTrue(lost and all(re.match(r"(```|~~~)", a) and re.match(r"(```|~~~)", b)
                                             for a, b in lost),
                                "0.1.0 rewrote a fence line of the file, its language or its length, and nothing else")
                got, fake = self.run_command(case_id, label, command, before, state, when)
                self.assertEqual((got["exit"], got["stderr"], got["crash"]), (0, "", None))
                self.assertIn("in sync", got["stdout"])
                self.assertEqual((got["file"], got["state"]), (before, state))
                self.assertEqual([c for c in fake.calls if c not in T.READS], [])
                ran[case_id] += 1
        self.assertEqual(dict(ran), {"CB-006": 7, "CB-015": 2, "CB-103": 1, "CB-111": 1, "CB-399": 1})

    def test_a_fence_s_language_alone_is_no_reason_to_write_the_doc(self):
        """CB-023, CB-024 and CB-031, tool F27: a fence's language changed alone in a file whose block stands right
        under a paragraph. Release 0.1.0 replaced the whole Doc and the Doc read the same after. Now nothing is
        written (`md2gdoc.doc_holds`), the file stays as written and the state takes it."""
        ran = []
        for case_id, label, command, before, state, file_after, state_after, when in commands("held"):
            with self.subTest(case=case_id, command=label):
                self.assertEqual(state_after["snapshot"], state["snapshot"], "0.1.0's replace changed nothing")
                got, fake = self.run_command(case_id, label, command, before, state, when)
                self.assertEqual((got["exit"], got["stderr"], got["crash"]), (0, "", None))
                self.assertIn("pulled, nothing to push", got["stdout"])
                self.assertEqual([c for c in fake.calls if c not in T.READS], [])
                self.assertEqual(got["file"], before)
                self.assertEqual(got["state"]["local"]["text"], body_of(before, state["doc_id"]))
                ran.append(case_id)
        self.assertEqual(ran, ["CB-023", "CB-024", "CB-031"])

    def test_synthetic_the_doc_s_text_is_read_the_same_whatever_the_file_holds_now(self):
        export = "Before.\n\n`alpha = 1`  \n`beta = 2`\n\nAfter."
        local = "Before.\n\n```python\nalpha = 1\nbeta = 2\n```\n\nAfter.\n"
        self.assertEqual(md2gdoc.normalize(export, local), local)
        for now in ("", "Before.\n\nAfter.\n", "Before.```python\nalpha = 1\nbeta = 2\n```\n\nAfter.\n"):
            self.assertNotEqual(md2gdoc.normalize(export, now), local, "what release 0.1.0 read, and called changed")


class Markers(Replayed):
    """R7's marker rule: marker lines a file always held are its text."""

    def test_a_file_that_holds_marker_lines_of_its_own_syncs_after_init(self):
        """CB-511 and TX-565, in the tool layer and both runs of the footer layer: release 0.1.0 refused, before
        any call. Now the sync reads the Doc, finds neither side changed and leaves both."""
        ran = []
        for case_id, label, command, before, state, file_after, _, when in commands("markers"):
            if not label.endswith("/sync_again"):
                continue
            with self.subTest(case=case_id, command=label):
                self.assertEqual((command["exit"], command["traffic"]), (md2gdoc.EXIT_CONFLICT, []))
                got, fake = self.run_command(case_id, label, command, before, state, when)
                self.assertEqual((got["exit"], got["stderr"], got["crash"]), (0, "", None))
                self.assertIn("in sync", got["stdout"])
                self.assertEqual((got["file"], got["state"]), (before, state))
                self.assertEqual(fake.calls, ["export", "get_doc", "export", "version"])
                ran.append((case_id, label.split("/")[0]))
        self.assertEqual(collections.Counter(ran), {("CB-511", "tool"): 1, ("CB-511", "tool_footer"): 2,
                                                    ("TX-565", "tool"): 1, ("TX-565", "tool_footer"): 2})

    def test_an_edit_of_such_a_file_or_of_its_doc_is_synced(self):
        """CB-511's six edits: none is refused, none ends in a conflict, and the file gains no marker line.
        An edit of the Doc is pulled into the file; an edit of the file is sent to the Doc, where the fake ends
        the command."""
        ran = collections.Counter()
        for case_id, label, command, before, state, _, _, when in commands("markers"):
            if label.endswith("/sync_again") or label.split("/")[-1] in MORE:
                ran["a sync after the first, from a state the record does not hold"] += label.split("/")[-1] in MORE
                continue
            with self.subTest(case=case_id, command=label):
                entry = T.scenario_of(RECORDS[case_id], label)
                got, fake = self.run_command(case_id, label, command, before, state, when)
                self.assertNotIn("conflict", (got["stderr"] or "") + (got["stdout"] or ""))
                self.assertLessEqual(md2gdoc.marker_lines(got["file"]), md2gdoc.marker_lines(before))
                if "/doc_edits/" in label:
                    self.assertEqual((got["exit"], got["crash"]), (0, None))
                    self.assertIn("pulled, nothing to push", got["stdout"])
                    self.assertNotEqual(got["file"], before)
                    self.assertEqual(got["state"]["local"]["text"], body_of(got["file"], state["doc_id"]))
                    ran["a Doc edit pulled"] += 1
                else:
                    self.assertEqual((got["crash"] or {}).get("type"), "NewWrite")
                    self.assertEqual(body_of(got["file"]), body_of(before))
                    self.assertTrue(words(entry["edit"].get("text", "")) <= words(str(fake.new_write[1])))
                    ran["a file edit sent"] += 1
        self.assertEqual(dict(ran), {"a Doc edit pulled": 4, "a file edit sent": 2,
                                     "a sync after the first, from a state the record does not hold": 6})

    def test_synthetic_marker_lines_nobody_answered_are_still_refused(self):
        marked = "a\n<<<<<<< api-edited\nb\n=======\nc\n>>>>>>> hand-edited\n"
        waits = {"local": "a\nb\n", "snapshot": "a\nc\n", "base": md2gdoc._base_id({"local": "a\n", "snapshot": "a\n"}),
                 "steps": []}
        state = {"local": "a\n", "snapshot": "a\n", "pending": waits}
        self.assertTrue(md2gdoc.pending(state), "the made-up state holds a conflict that waits")
        self.assertTrue(md2gdoc.markers_left(marked, state), "a conflict's own markers, none held before it")
        self.assertFalse(md2gdoc.markers_left("a\nb\n", state), "resolved")
        state["pending"]["markers"] = 2  # the file held two marker lines of its own when the conflict was marked
        self.assertFalse(md2gdoc.markers_left(marked, state), "the file's own two and no more: resolved")
        self.assertTrue(md2gdoc.markers_left(marked + marked, state))
        self.assertTrue(md2gdoc.markers_left(">>>>>>> hand-edited\n" + marked, state), "one more than was held")
        self.assertFalse(md2gdoc.markers_left("=======\n" + marked, state), "a line of equal signs is no marker")

    def test_synthetic_without_a_conflict_that_waits_the_file_of_the_last_sync_is_the_measure(self):
        marked = "a\n<<<<<<< api-edited\nb\n=======\nc\n>>>>>>> hand-edited\n"
        self.assertFalse(md2gdoc.markers_left(marked, {"local": marked, "snapshot": marked}), "its own text")
        self.assertFalse(md2gdoc.markers_left("a\n", {"local": marked, "snapshot": marked}), "fewer than it held")
        # A state file of a release that kept no `pending` (v0.1.0 as tagged), its sync having marked the file:
        self.assertTrue(md2gdoc.markers_left(marked, {"local": "a\nb\n", "snapshot": "a\nc\n"}))
        # Not PD-005's words, which refuse only with `pending`: a marker line typed since the last sync is refused.
        self.assertTrue(md2gdoc.markers_left(marked + "<<<<<<< api-edited\n", {"local": marked, "snapshot": marked}))
        junk = {"local": marked, "snapshot": marked, "pending": {"markers": 9}}
        self.assertFalse(md2gdoc.markers_left(marked, junk), "a `pending` that is not one is none")


# D22, a line put after a code block's last line by U+000B, now carried as a line, as a line break would be: on CB-007
# and CB-008, whose file holds an indented code block, that carry writes the Doc's closing fence after it too, as the
# record shows release A doing for D16 of both, the same line put there by a new paragraph; on CB-027 the file keeps
# the closing fence that 0.1.0's write of the line with its U+000B dropped.
FENCE_LINE = {("CB-007", "tool/doc_edits/D22"), ("CB-008", "tool/doc_edits/D22"), ("CB-027", "tool/doc_edits/D22")}


class Control(Replayed):
    """R9's refusal of control characters (PT-088): each recorded `init`, `sync` or `push` of a file whose case's
    input holds U+0000 or another character below U+0020 but tab, LF and CR, which release 0.1.0 sent to Google, is
    refused now before any call: exit 3, the lines named, the file and the state file as they were."""

    def test_each_is_refused_before_any_call(self):
        ran = collections.Counter()
        for case_id, label, command, before, state, _, _, when in commands("control"):
            with self.subTest(case=case_id, command=label):
                got, fake = self.run_command(case_id, label, command, before, state, when)
                self.assertEqual((got["exit"], got["stdout"], got["crash"]), (md2gdoc.EXIT_MOVED, "", None))
                self.assertRegex(got["stderr"], rf"^{command['argv'][0]} refused: {rt.FILE_NAME} holds a control "
                                                r"character on lines? \d+")
                self.assertEqual((got["file"], got["state"], fake.calls), (before, state, []))
                ran[case_id.split("-")[0], command["argv"][0]] += 1
        self.assertEqual(dict(ran), {("CB", "init"): 12, ("CB", "sync"): 23, ("LE", "init"): 3, ("LE", "sync"): 81,
                                     ("TX", "init"): 3, ("TX", "sync"): 3})

    def test_md2gdoc_writes_none_from_the_doc_s_export(self):
        """`controls_taken`: the 43 recorded commands that wrote a U+000B of the Doc's export into the file (D12, D21
        and D22 of 13 CB cases, a hard break in code; D12 of TB-001 and TB-558, in a cell) give the recorded exit and
        output and make the recorded calls, and the file and the state now hold none: the file is the recorded one
        but for white space, the U+000B a line break in code, a space in a cell, and but for a closing fence on D22
        of three (`FENCE_LINE`). Each sync after one, run from
        what it writes now, not from the file 0.1.0 wrote, is refused by no rule: 30 end in sync as recorded, and 13
        make the whole replace 0.1.0 made there, which sends none either; the fake ends them at that write."""
        after, ran = {}, collections.Counter()
        for case_id, label, command, before, state, file_after, state_after, when in commands("taken"):
            with self.subTest(case=case_id, command=label):
                got, fake = self.run_command(case_id, label, command, before, state, when, no_comments=True)
                self.assertEqual((got["exit"], got["stdout"], got["stderr"], got["crash"], fake.new_write),
                                 (command["exit"], command["stdout"]["text"], command["stderr"]["text"], None, None))
                self.assertEqual([c["call"] for c in got["left"] if c["call"] not in T.READS], [])
                self.assertIsNone(md2gdoc.CONTROL.search(got["file"] + json.dumps(got["state"], ensure_ascii=False)))
                have = re.sub(r"\s+", " ", got["file"])
                if (case_id, label) in FENCE_LINE:
                    have = "".join(have.rsplit(" ```", 1))
                self.assertEqual(have, re.sub(r"\s+", " ", file_after.replace("\x0b", " ")))
                after[case_id, label] = got["file"], got["state"]
                ran["taken", label.split("/")[-1]] += 1
        for case_id, label, command, before, state, _, _, when in commands("after taken"):
            with self.subTest(case=case_id, command=label):
                self.assertTrue(label.endswith("/sync_second"))
                before, state = after[case_id, label.rsplit("/", 1)[0]]
                got, fake = self.run_command(case_id, label, command, before, state, when, no_comments=True)
                recorded = [c["call"] for c in command["traffic"] if c["call"] not in T.READS]
                if fake.new_write is None:
                    self.assertEqual((got["exit"], got["stdout"], got["stderr"], recorded),
                                     (command["exit"], command["stdout"]["text"], command["stderr"]["text"], []))
                    self.assertIn("in sync", got["stdout"])
                    ran["after taken", "in sync as recorded"] += 1
                else:
                    self.assertEqual((fake.new_write[0], recorded), ("update", ["update"]))
                    self.assertIn("whole replace", command["stdout"]["text"])
                    self.assertIsNone(md2gdoc.CONTROL.search(fake.new_write[1]["markdown"]["text"]))
                    ran["after taken", "the recorded whole replace"] += 1
                self.assertIsNone(md2gdoc.CONTROL.search(got["file"]))
        self.assertEqual(dict(ran), {("taken", "D12"): 17, ("taken", "D21"): 13, ("taken", "D22"): 13,
                                     ("after taken", "in sync as recorded"): 30,
                                     ("after taken", "the recorded whole replace"): 13})


OWN = "1AbC_dEfGhIjKlMnOpQrStUvWxYz0123456789-_abcd"  # synthetic: shaped as a Doc's id; no Doc has it
LINK = "https://docs.google.com/document/d/{}/edit?usp=drivesdk"


def a_footer(doc_id: str = OWN, label: str = md2gdoc.FOOTER_LABEL_OLD) -> str:
    return f"{label}\n\n* {md2gdoc.FOOTER_MARK}2026-12-07 10:00am UTC\n* `notes.md`\n* {LINK.format(doc_id)}\n"


class Footer(Replayed):
    """R8. The footer is the label and three bullet items under it, and the tool's in two cases only: its address
    is this Doc's own, wherever it stands; or it is a paragraph and a list at the margin, outside code, with
    nothing after it but list items put right under its list."""

    def test_a_file_s_own_text_is_no_footer(self):
        """Over every case's file: the rule reads a footer in FT-562 alone, which ends in one. Release 0.1.0 read
        one in CB-510, FT-003 and FT-564 too, and removed it at `init` (the next test)."""
        found = [case_id for case_id, rec in RECORDS.items()
                 if isinstance(rec["input"]["text"], str) and md2gdoc.split_footer(rec["input"]["text"])[1]]
        self.assertEqual(found, ["FT-562"])
        body, footer = md2gdoc.split_footer(RECORDS["FT-562"]["input"]["text"])
        self.assertIn("- [ ] Beta task appended after the footer", body)
        self.assertNotIn(md2gdoc.FOOTER_LABEL_OLD, body)

    def test_init_sends_the_three_files_whole_and_leaves_them_whole(self):
        """CB-510, FT-003 and FT-564, in each layer: release 0.1.0 created the Doc without the lines it took for a
        footer and took them out of the file. Now the Doc is created from the whole file, where the fake ends the
        command, and the file is as it was."""
        ran = collections.Counter()
        for case_id, label, command, before, state, file_after, _, when in commands("footer", T.R8_FILES):
            if not label.endswith("/init"):
                ran["a later command, from the file and state 0.1.0's init left: not run"] += 1
                continue
            with self.subTest(case=case_id, command=label):
                recorded = next(c for c in command["traffic"] if c["call"] == "create")["args"]["markdown"]["text"]
                self.assertTrue(words(before) - words(recorded) - {"text"}, "0.1.0's Doc lacked words of the file")
                got, fake = self.run_command(case_id, label, command, before, state, when)
                self.assertEqual((got["crash"] or {}).get("type"), "NewWrite")
                self.assertEqual(fake.new_write[0], "create")
                self.assertEqual(got["file"], before)
                sent = fake.new_write[1]["markdown"]["text"]
                self.assertLessEqual(words(before), words(sent) | {"text"})
                ran[case_id] += 1
        self.assertEqual(dict(ran), {"CB-510": 3, "FT-003": 3, "FT-564": 3,
                                     "a later command, from the file and state 0.1.0's init left: not run": 73})

    def test_the_footer_is_found_in_every_export_of_a_doc_that_has_one(self):
        """PD-005's numbers: 2,534 exports, the footer found in each, in 102 with body under it. The record masks
        every Doc id, so the Doc's own is read off the footer, as the design's simulation reads it."""
        seen = collections.Counter()
        under = set()
        for case_id, rec in RECORDS.items():
            for trail, export, _ in stored_pairs(rec.get("tool_footer", {})):
                if md2gdoc.FOOTER_LABEL_OLD not in export:
                    continue
                ids = re.findall(r"https://docs\.google\.com/document/d/([\w-]+)", export.replace("\\", ""))
                lines = export.split("\n")
                at = md2gdoc._footer_at(lines, ids[-1] if ids else None)
                seen["exports"] += 1
                seen["found"] += at is not None
                if at and any(x.strip() for x in lines[at[1]:]):
                    seen["with body under it"] += 1
                    under.add(f"{case_id} {[t for t in trail if isinstance(t, str)][-1]}")
        self.assertEqual(dict(seen), {"exports": 2534, "found": 2534, "with body under it": 102})
        self.assertEqual(sorted(under)[:8], ["CB-001 D40", "CB-001 D41", "CB-001 D81", "CB-015 init",
                                             "CB-015 sync_again", "CB-018 D81", "CB-018 F63", "CB-275 init"])

    def test_text_under_the_footer_stays_body_as_recorded(self):
        """FT-562 and CB-001's D81 in the footer layer, which R8 names: no command of theirs is changed, so `Same`
        holds each to the record; here, what the record says of them."""
        self.assertFalse(CHANGED["FT-562"])
        d81 = [label for label in AFTER["CB-001"] if "/D81" in label]
        self.assertEqual(len(d81), 4)
        self.assertFalse([label for label in d81 if label in CHANGED["CB-001"]])
        for run in RECORDS["CB-001"]["tool_footer"]["runs"]:
            after = run["observed"]["doc_edits"]["D81"]["file_after"]["text"]
            body, footer = md2gdoc.split_footer(after, run["observed"]["init"]["state"]["doc_id"])
            self.assertIn("VERYLAST here.", body)
            self.assertTrue(after.rstrip("\n").endswith(footer[-1]), "and the footer is back at the end")
        for part in ("tool", "tool_footer"):
            seen = RECORDS["FT-562"][part]["observed"] if part == "tool" else \
                RECORDS["FT-562"][part]["runs"][0]["observed"]
            self.assertIn("Beta task appended after the footer", seen["init"]["file_after"]["text"])
            self.assertEqual(seen["init"]["file_after"]["text"].count(md2gdoc.FOOTER_LABEL_OLD), 1)

    def test_a_word_typed_on_the_label_s_line_leaves_the_footer_the_tool_s(self):
        """D80 and F80, " QQFOOT" typed after the label, in the Doc and in the file. The footer holds this Doc's
        own address, so it is the footer still: nothing of the body changed, and the sync says so and writes
        nothing. Release 0.1.0 read it as body, and left the file with two footers. In the record's replay the
        own address is the masked one, which every masked address of the same shape equals."""
        ran = collections.Counter()
        for case_id, label, command, before, state, file_after, _, when in commands("footer"):
            edit = next((p for p in label.split("/") if p in T.R8_EDITS), None)
            if case_id in T.R8_FILES or not edit:
                continue
            if label.split("/")[-1] in MORE:
                ran["a sync after the first, from the file 0.1.0 left: not run"] += 1
                continue
            with self.subTest(case=case_id, command=label):
                self.assertEqual(file_after.count(md2gdoc.FOOTER_LABEL_OLD), 2, "0.1.0 left two footers in the file")
                got, fake = self.run_command(case_id, label, command, before, state, when)
                self.assertEqual((got["exit"], got["stderr"], got["crash"]), (0, "", None))
                self.assertIn("in sync", got["stdout"])
                self.assertEqual((got["file"], got["state"]), (before, state))
                self.assertEqual([c for c in fake.calls if c not in T.READS], [])
                ran[edit] += 1
        self.assertEqual(dict(ran), {"D80": 12, "F80": 12,
                                     "a sync after the first, from the file 0.1.0 left: not run": 24})

    def test_a_word_typed_on_the_heading_label_s_line_leaves_the_footer_the_tool_s(self):
        """PT-059, D80 and F80 on the heading label: a word typed after `## Read-only Footer - DO NOT EDIT BELOW`, in
        the md's form or the export's, bold and its hyphen escaped, with this Doc's own address under it, is the
        footer still, at the line's level, as the old words are where they open their line; one footer, the body as it
        was. Without the Doc's address it is body, as a typed old label is; and a word typed before the label's words
        makes the line body, the footer then not read (the footer's rule, round 3)."""
        before = "QQFOOT " + md2gdoc.FOOTER_LABEL
        self.assertIsNone(md2gdoc.split_footer("Body.\n\n" + a_footer().replace(md2gdoc.FOOTER_LABEL_OLD, before),
                                               OWN)[1])
        for line, level in (("## " + md2gdoc.FOOTER_LABEL + " QQFOOT", 2),
                            ("### **Read-only Footer \\- DO NOT EDIT BELOW** QQFOOT", 3),
                            (md2gdoc.FOOTER_LABEL + " QQFOOT", md2gdoc.LABEL_PLAIN)):
            text = a_footer().replace(md2gdoc.FOOTER_LABEL_OLD, line)
            with self.subTest(line=line):
                body, footer = md2gdoc.split_footer(f"Body.\n\n{text}", OWN)
                self.assertEqual((body, footer is not None and footer.level), ("Body.\n", level))
                self.assertIsNone(md2gdoc.split_footer(f"Body.\n\n{text}")[1])
                again = md2gdoc.with_footer(body, footer)
                self.assertEqual((again.count(md2gdoc.FOOTER_MARK), md2gdoc.split_footer(again, OWN)[0]), (1, body))

    # Synthetic: made-up files and exports.

    def test_synthetic_a_footer_of_this_doc_is_the_footer_wherever_it_stands(self):
        for text in (f"Body.\n\n{a_footer()}\nA paragraph under it.\n",
                     f"Body.\n\n```\n{a_footer()}```\n",
                     f"Body.\n\n{a_footer(label=md2gdoc.FOOTER_LABEL_OLD + ' typed')}",
                     f"Body.\n\n{a_footer().replace('https://', 'https\\://')}"):
            body, footer = md2gdoc.split_footer(text, OWN)
            self.assertTrue(footer, text)
            self.assertNotIn(md2gdoc.FOOTER_MARK, body)
            self.assertIn("Body.", body)

    def test_synthetic_a_doc_id_that_only_starts_as_this_doc_s_is_another_doc_s(self):
        text = f"Body.\n\n{a_footer(OWN + 'x')}\nA paragraph under it.\n"
        self.assertEqual(md2gdoc.split_footer(text, OWN), (text, None))
        self.assertEqual(md2gdoc.split_footer(text, OWN[:-1]), (text, None))

    def test_synthetic_a_footer_of_no_known_doc_is_the_footer_only_at_the_margin_and_the_end(self):
        other = a_footer("another")
        for name, text in {
                "at the end": f"Body.\n\n{other}",
                "a task line right under its list": f"Body.\n\n{other}- [ ] appended\n",
                "an image's data under it": f"Body.\n\n{other}\n[image1]: <data:image/png;base64,AAAA>\n"}.items():
            self.assertTrue(md2gdoc.split_footer(text)[1], name)
        for name, text in {
                "a paragraph under it": f"Body.\n\n{other}\nMore.\n",
                "a list under it after a blank line": f"Body.\n\n{other}\n- more\n",
                "a footnote's text under it": f"Body.[^1]\n\n{other}\n[^1]: The note.\n",
                "inside a fence": f"Body.\n\n```\n{other}```\n",
                "inside a fence of tildes never closed": f"Body.\n\n~~~\n{other}",
                "inside a fence in a list item": f"- Item:\n\n  ```\n{other}  ```\n",
                "inside an HTML comment": f"Body.\n\n<!--\n{other}-->\n",
                "indented as code": "Body.\n\n" + "".join(f"    {x}\n" for x in other.split("\n") if x),
                "in a list item": "- Body.\n\n" + "".join(f"  {x}\n" if x else "\n" for x in other.split("\n")),
                "in a quote": "".join(f"> {x}\n" for x in other.split("\n")),
                "the label as a heading": f"Body.\n\n## {other}",
                "the label with a word after it": f"Body.\n\n{a_footer('another', md2gdoc.FOOTER_LABEL_OLD + ' x')}",
                "the label right under a paragraph": f"Body.\n{other}",
                "two items": f"Body.\n\n{other.rsplit('* ', 1)[0]}",
                "no address in the third item": f"Body.\n\n{other.replace('https://', 'see ')}",
                "three bare lines, as before the label": "Body.\n\n" + "".join(
                    x[2:] + "\n" for x in other.split("\n") if x.startswith("* "))}.items():
            self.assertEqual(md2gdoc.split_footer(text), (text, None), name)

    def test_synthetic_the_last_of_two_footers_is_the_footer(self):
        text = f"Body.\n\n{a_footer()}\nBetween.\n\n{a_footer()}"
        body, footer = md2gdoc.split_footer(text, OWN)
        self.assertEqual(body.count(md2gdoc.FOOTER_LABEL_OLD), 1)
        self.assertIn("Between.", body)

    def test_synthetic_a_line_of_one_code_span_opens_no_fence(self):
        """As the export writes a line of backticks of a code block: ```` ``` ````."""
        text = f"Body.\n\n```` ```python ````  \n`alpha = 1`\n\n{a_footer('another')}"
        self.assertTrue(md2gdoc.split_footer(text)[1])

    # A breaker's shapes of code, quotes and comments above or around a footer of another Doc at the end of a file
    # (`_code_lines`): True, the footer is the tool's; False, it is the file's text. Synthetic.
    SHAPES = (
        ("plain", "text\n\n{F}", True),
        ("in a backtick fence", "```\n{F}```\n", False),
        ("in a tilde fence holding a ``` line", "~~~\n```\n\n{F}~~~\n", False),
        ("after a closed tilde fence holding ```", "~~~\n```\n~~~\n\n{F}", True),
        ("after a fence of four backticks closed by four", "````\n```\n````\n\n{F}", True),
        ("a fence of three with text after it closes nothing", "```\ncode\n``` x\n\n{F}", False),
        ("an unclosed fence in a quote, the quote ended", "> ```\n> code\n\n{F}", True),
        ("an unclosed fence in a list item, the item ended", "- item\n\n  ```\n  code\n\n{F}", True),
        ("``` in indented code is no fence", "para\n\n    ```\n\n{F}", True),
        ("a list item's fence closed at the margin opens a new one", "- ```\n  code\n```\n\n{F}", False),
        ("an unclosed HTML comment", "<!--\nnote\n\n{F}", False),
        ("a closed HTML comment", "<!-- note -->\n\n{F}", True),
        ("a comment opened mid-line is text", "text <!-- x\n\n{F}", True),
        ("a tab-indented fence line is indented code", "para\n\n\t```\n\n{F}", True),
        ("an info string holding a backtick is no fence", "```a`b\n\n{F}", True),
        ("an unclosed fence in item 10., the item ended", "10. ```\n    code\n\n{F}", True),
        ("a lazy line keeps the item", "- item\nlazy\n  ```\n  code\n  ```\n\n{F}", True),
        ("a task line under it", "text\n\n{F}- [ ] added\n", True),
        ("a blank line, then a task line under it", "text\n\n{F}\n- [ ] added\n", False),
        ("a paragraph under it", "text\n\n{F}\nmore\n", False),
        ("a rule line under it", "text\n\n{F}---\n", False),
        ("the label in bold", "text\n\n**{L}**\n\n{I}", True),
        ("items marked -", "text\n\n{D}", True),
        ("items one space in", "text\n\n{S}", True),
        ("the label underlined as a heading", "text\n\n{L}\n---\n\n{I}", False))

    def test_synthetic_a_footer_in_code_or_a_comment_is_text_and_one_after_it_is_the_footer(self):
        """Each shape as written, as normalized, and, where it ends with the footer, without its last line end. What
        it protects: the footer's rule reads code and comments as a reader of markdown does."""
        footer = (f"{md2gdoc.FOOTER_LABEL_OLD}\n\n* {md2gdoc.FOOTER_MARK}2026-01-01 1:00am PST\n* `f.md`\n"
                  f"* https://docs.google.com/document/d/OTHER/edit\n")
        items = footer.split("\n", 2)[2]
        for name, shape, want in self.SHAPES:
            text = shape.format(F=footer, L=md2gdoc.FOOTER_LABEL_OLD, I=items, D=footer.replace("\n* ", "\n- "),
                                S=footer.replace("\n* ", "\n * "))
            forms = {"as written": text, "normalized": md2gdoc.normalize(text)}
            if text.endswith(footer):
                forms["no last line end"] = md2gdoc.normalize(text.rstrip("\n"))
            for form, t in forms.items():
                with self.subTest(shape=name, form=form):
                    self.assertEqual(md2gdoc.split_footer(t)[1] is not None, want)


class StaticDrive:
    """A Doc that holds one recorded export and one recorded `documents.get`, for the inputs a breaker wrote on them;
    writes are kept and change nothing. `exports` are given first, in order."""

    def __init__(self, export, doc, version=1, exports=()):
        self.export_text, self.doc, self.v = export, doc, version
        self.calls, self.writes, self.script = [], [], list(exports)

    def export(self, doc_id):
        self.calls.append("export")
        return self.script.pop(0) if self.script else self.export_text

    def get_doc(self, doc_id, comments=False):
        self.calls.append("get_doc")
        if comments:
            return {"tabs": [{"documentTab": {"body": self.doc["body"]}}], "comments": []}
        return copy.deepcopy(self.doc)

    def version(self, doc_id):
        return self.v

    def batch_update(self, doc_id, requests, revision_id=None):
        self.calls.append("batch_update")
        self.writes.append(("edits", len(requests)))
        return {}

    def update(self, doc_id, markdown):
        self.calls.append("update")
        self.writes.append(("replace", markdown))
        return self.v + 1


class OnCB001(unittest.TestCase):
    """Commands on the Doc CB-001's `init` recorded in the tool layer, a paragraph, a fenced block in Python and a
    paragraph, with the file and the state file that `init` left; the inputs are a breaker's (synthetic edits on
    recorded reads)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        init = RECORDS["CB-001"]["tool"]["observed"]["init"]
        self.file, self.state = text_of(init["file_after"]), rt.plain_state(init["state"])
        self.export, self.doc = text_of(init["export_after"]), doc_of(init["documents.get"])

    def tearDown(self):
        self.tmp.cleanup()

    def run_md2gdoc(self, *argv, edit=lambda t: t, state_edit=None, export=None, exports=(), again=False):
        """The command, on the file and state of `init` edited, or with `again` on those the last command left."""
        md = self.folder / "f.md"
        if not again:
            md.write_text(edit(self.file))
            state = copy.deepcopy(self.state)
            if state_edit:
                state_edit(state)
            md2gdoc.state_path(md).write_text(json.dumps(state))
            self.drive = StaticDrive(export or self.export, self.doc, state["version"], exports)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.chdir(self.folder), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                footer = ["--no-footer"] if argv[0] in ("init", "pull", "push", "sync") else []
                code = md2gdoc.main([argv[0], "f.md", *footer, *argv[1:]], drive=lambda a, s: self.drive)
            except SystemExit as e:
                code = e.code
        self.out, self.err = out.getvalue(), err.getvalue()
        self.got = json.loads(self.out) if "--json" in argv else {}
        return code, md.read_text(), json.loads(md2gdoc.state_path(md).read_text())

    @staticmethod
    def lang(text):
        return text.replace("```python", "```py")

    @staticmethod
    def word(text):
        return text.replace("Para after", "Paragraph after")

    def writes(self):
        return [(kind, what if kind == "edits" else "") for kind, what in self.drive.writes]

    def test_the_breaker_s_cure_cases_against_release_0_1_0(self):
        """Every case of the breaker's b_cure.py: (name, command, edit of the file, the Doc's export, an edit of the
        state) and what must come of it (exit, reason, writes, the file, whether the state takes the file)."""
        lang, word = self.lang, self.word
        tilde = lambda t: t.replace("```python", "~~~python").replace("gamma = 3\n```", "gamma = 3\n~~~")
        four = lambda t: t.replace("```python", "````python").replace("gamma = 3\n```", "gamma = 3\n````")
        fence = lambda t: t.replace("```python\n", "").replace("```\n", "")
        stale = lambda s: s.update(local=s["local"].replace("```python", "```"))
        no_fence = lambda s: s.update(local=s["local"].replace("```python\n", "").replace("```\n", ""))
        doc = lambda old, new: self.export.replace(old, new)
        same = None
        cases = (
            ("C1 a fence's language, sync", ("sync",), lang, None, None, (0, "synced", [], same, True)),
            ("C2 a fence's language and a word, sync", ("sync",), lambda t: word(lang(t)), None, None,
             (0, "synced", [("edits", 2)], same, True)),
            ("C3 the same, sync --edits-only", ("sync", "--edits-only"), lambda t: word(lang(t)), None, None,
             (0, "synced", [("edits", 2)], same, True)),
            ("C4 a fence's language, push", ("push",), lang, None, None, (0, "nothing_to_push", [], same, True)),
            ("C4b a fence's language and a word, push", ("push",), lambda t: word(lang(t)), None, None,
             (0, "pushed", [("edits", 2)], same, True)),
            ("C4c the same, push --edits-only", ("push", "--edits-only"), lambda t: word(lang(t)), None, None,
             (0, "pushed", [("edits", 2)], same, True)),
            ("C5 a new fenced block", ("sync",), lambda t: t + "\n```sh\nls\n```\n", None, None,
             (0, "synced", [("replace", "")], same, True)),
            ("C6 the fence lines deleted", ("sync",), fence, None, None, (0, "synced", [("replace", "")], same, True)),
            ("C7 the closing fence deleted", ("sync",), lambda t: t.replace("gamma = 3\n```\n", "gamma = 3\n"), None,
             None, (0, "synced", [("replace", "")], same, True)),
            ("C7p the same, push", ("push",), lambda t: t.replace("gamma = 3\n```\n", "gamma = 3\n"), None, None,
             (0, "pushed", [("replace", "")], same, True)),
            ("C8 a fence's language in the file, its code in the Doc", ("sync",), lang,
             doc("`beta = 2`", "`beta = 22`"), None,
             (0, "synced", [], lambda t: lang(t).replace("beta = 2", "beta = 22"), True)),
            ("C8b the language and a code line in the file, another in the Doc", ("sync",),
             lambda t: lang(t).replace("alpha = 1", "alpha = 11"), doc("`gamma = 3`", "`gamma = 33`"), None,
             (0, "synced", [("replace", "")],
              lambda t: lang(t).replace("alpha = 1", "alpha = 11").replace("gamma = 3", "gamma = 33"), True)),
            ("C9 a word in the file, one in the Doc", ("sync",), word, doc("Para before", "Paragraph before"), None,
             (0, "synced", [("replace", "")], lambda t: word(t).replace("Para before", "Paragraph before"), True)),
            ("C10 a fence of tildes, its spelling alone", ("sync",), tilde, None, None, (0, "synced", [], same, True)),
            ("C10b the same, push", ("push",), tilde, None, None, (0, "nothing_to_push", [], same, True)),
            ("C10c a fence of four backticks, push --edits-only", ("push", "--edits-only"), four, None, None,
             (0, "nothing_to_push", [], same, True)),
            ("C11 the language taken out", ("sync",), lambda t: t.replace("```python", "```"), None, None,
             (0, "synced", [], same, True)),
            ("C12 a fence's language, pull", ("pull",), lang, None, None, (3, "refused_file_changed", [], same, False)),
            ("C12b the same, pull --force", ("pull", "--force"), lang, None, None, (0, "pulled", [], same, True)),
            ("C13 a fence's language and a word, status", ("status",), lambda t: word(lang(t)), None, None,
             (0, "status", [], same, False)),
            ("C14 a state whose `local` lacks the language", ("sync",), lambda t: t, None, stale,
             (0, "synced", [], same, True)),
            ("C15 a state whose `local` lacks the fence", ("sync",), lambda t: t, None, no_fence,
             (0, "synced", [("replace", "")], same, True)))
        for name, argv, edit, export, state_edit, want in cases:
            with self.subTest(name):
                code, file, state = self.run_md2gdoc(*argv, "--json", edit=edit, export=export, state_edit=state_edit)
                body = md2gdoc.split_footer(md2gdoc.normalize(file))[0]
                self.assertEqual((code, self.got["reason"], self.writes(), file, state["local"] == body),
                                 (want[0], want[1], want[2], (want[3] or edit)(self.file), want[4]))
                self.assertNotIn("<<<<<<<", file)
                if code == 0 and not self.writes() and argv[0] != "status":
                    # the snapshot is the Doc read with the file's fences, as the next command reads it
                    self.assertEqual(state["snapshot"], md2gdoc.split_footer(md2gdoc.normalize(export or self.export,
                                                                                               file))[0])
                    # and the next sync has nothing to do
                    self.assertEqual(self.run_md2gdoc("sync", "--json", again=True)[:2], (0, file))
                    self.assertEqual(self.got["reason"], "in_sync")

    def test_known_gap_a_fence_s_spelling_with_a_word_replaces_the_whole_doc(self):
        """The second breaker's n04 on CB-001's recorded Doc, pinned so that a fix finds this test: the fence in tildes
        or four backticks and a word changed. The write is planned on the file's fence lines against the Doc's
        reading in three backticks, they differ, and the Doc is replaced whole, or refused under --edits-only; the
        word alone is 2 edits. Release 0.1.0 the same. A fix that plans on the text as the Doc would read it changed
        100 recorded writes, so it waits for R6."""
        tilde = lambda t: t.replace("```python", "~~~python").replace("gamma = 3\n```", "gamma = 3\n~~~")
        four = lambda t: t.replace("```python", "````python").replace("gamma = 3\n```", "gamma = 3\n````")
        for name, edit in (("tildes", tilde), ("four backticks", four)):
            with self.subTest(name):
                both = lambda t: self.word(edit(t))
                self.assertEqual(self.run_md2gdoc("sync", "--json", edit=both)[0], 0)
                self.assertEqual(self.writes(), [("replace", "")])
                self.assertEqual(self.run_md2gdoc("push", "--edits-only", "--json", edit=both)[0], 3)
                self.assertEqual((self.got["reason"], self.writes()), ("refused_replace", []))
                self.run_md2gdoc("sync", "--json", edit=self.word)
                self.assertEqual(self.writes(), [("edits", 2)])

    def test_pull_dry_run_reads_no_change_of_the_doc_from_a_fence_the_file_changed(self):
        """The Doc unchanged, the file's fence given another language: pull carries the Doc's changes onto the file
        of the last sync, and the Doc has none, so the dry run shows the file's own line going back. Read with the
        file as it is now, the unchanged Doc would read as changed in that line, a change of the Doc invented from
        the file's (PD-005, cause 2), and the line would not show."""
        code, file, _ = self.run_md2gdoc("pull", "--dry-run", "--json", edit=self.lang)
        self.assertEqual((code, self.got["reason"], self.writes(), file), (0, "pulled", [], self.lang(self.file)))
        self.assertIn("-```py\n", self.got["diff"])
        self.assertIn("+```python\n", self.got["diff"])

    def test_pd005_r1_rule_ten_exports_alike_that_lack_the_doc_s_code_are_taken_with_a_warning(self):
        """PD-005's rule as it stands, pinned so that a change of the rule finds this test: ten exports alike, the
        code's backticks gone, are taken as the Doc's text. So `sync` and `pull` write the file without its fence,
        exit 0, and the warning is all that says why (the breaker's b_read.py R1 and R12)."""
        bare = self.export.replace("`", "")
        for argv in (("sync",), ("pull",)):
            with self.subTest(argv[0]):
                code, file, state = self.run_md2gdoc(*argv, exports=[bare] * 30)
                self.assertEqual((code, self.writes()), (0, []))
                self.assertIn("shows less code than `documents.get` holds, the same in all 10 reads of it; taken as "
                              "the Doc's text", self.err)
                self.assertEqual(file, "Para before the block.\n\nalpha = 1\nbeta = 2\ngamma = 3\n\nPara after the "
                                       "block.\n")
                self.assertEqual(state["local"], file)
                self.assertEqual(self.drive.calls, ["export", "get_doc", "export"] * md2gdoc.READ_TRIES)


class Gap(unittest.TestCase):
    """R1's gap between the two exports of a try: asked of the clock every try, READ_GAP seconds."""

    def test_the_two_exports_of_a_try_are_read_gap_seconds_apart(self):
        calls: list = []

        class Drive:
            def get_doc(self, doc_id, comments=False):
                calls.append("get_doc")
                return {"body": {"content": []}}

            def export(self, doc_id):
                calls.append("export")
                return "text\n" if calls.count("export") > 2 else f"moving {len(calls)}\n"

        with unittest.mock.patch.object(md2gdoc, "READ_GAP", 2.0), \
                unittest.mock.patch.object(md2gdoc.time, "sleep", lambda s: calls.append(("sleep", s))):
            self.assertEqual(md2gdoc.read_doc(None, {}, Drive(), "x", None)[1], "text\n")
        self.assertEqual(calls, ["export", "get_doc", ("sleep", 2.0), "export"] * 2)


class OnFakeDrive(unittest.TestCase):
    """The second breaker's scenarios on test_cli's FakeDrive, whose Doc holds what a push sent: code as code-font
    runs and no fence's language, as Google's export of CB-001 does. Synthetic."""

    def setUp(self):
        import test_cli
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.md = self.folder / "f.md"
        self.drive = test_cli.FakeDrive()

    def tearDown(self):
        self.tmp.cleanup()

    def run_md2gdoc(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.chdir(self.folder), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = md2gdoc.main([argv[0], "f.md", *argv[1:], "--json"], drive=lambda a, s, login=True: self.drive)
        self.got = json.loads(out.getvalue())
        return code

    def init(self, text, *more):
        self.md.write_text(text)
        self.assertEqual(self.run_md2gdoc("init", *more), 0)

    def edit(self, old, new):
        text = self.md.read_text()
        self.assertIn(old, text)
        self.md.write_text(text.replace(old, new, 1))

    def writes(self, n):
        return [c for c in self.drive.calls[n:] if c in ("update", "batch_update", "create")]

    def test_a_state_of_rules_1_keeps_the_old_label_and_its_edits(self):
        """PT-059, gate finding 1 of 2026-12-22: a state of rules 1 writes the paragraph label `Read-only Footer For
        Sync` to the md and to the gdoc by each of release A's paths, as release A did (`rules_1_label`): `init`, a
        body change pushed, synced, pushed with --edits-only, synced by `auto --run`, and the gdoc's change pulled,
        each written by the same edits as before PT-059 (`plan_edits`), never the whole replace; the heading's words
        are on neither side. An md of rules 1 holding the heading is written back with the paragraph; `init --doc`
        writes the old label too."""
        cfg = tempfile.TemporaryDirectory()  # `auto --run` logs its run in the profile's folder: a folder of its own
        self.addCleanup(cfg.cleanup)
        env = unittest.mock.patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": cfg.name})
        env.start()
        self.addCleanup(env.stop)
        self.init("# T\n\nAlpha para.\n\n- [ ] T-001 one\n")

        def sides():
            return self.md.read_text(), self.drive.docs["doc-1"]
        for side in sides():
            self.assertEqual((side.count(md2gdoc.FOOTER_LABEL_OLD), side.count(md2gdoc.FOOTER_LABEL)), (1, 0))
        for argv, old, new in ((("push",), "Alpha para.", "Alpha para one."), (("sync",), "one.", "two."),
                               (("push", "--edits-only"), "two.", "three."), (("auto", "--run"), "three.", "four.")):
            with self.subTest(argv=argv):
                n = len(self.drive.calls)
                self.edit(old, new)
                self.assertEqual(self.run_md2gdoc(*argv), 0, self.got)
                self.assertEqual(self.writes(n), ["batch_update"], self.got)
                self.assertIn(new, self.drive.docs["doc-1"])
                for side in sides():
                    self.assertEqual((side.count(md2gdoc.FOOTER_LABEL_OLD), side.count(md2gdoc.FOOTER_LABEL)), (1, 0))
        self.drive.edit_in_ui("doc-1", "four.", "five.")
        n = len(self.drive.calls)
        self.assertEqual(self.run_md2gdoc("pull"), 0, self.got)
        self.assertEqual(self.writes(n), [])
        self.assertIn("five.", self.md.read_text())
        for side in sides():
            self.assertEqual((side.count(md2gdoc.FOOTER_LABEL_OLD), side.count(md2gdoc.FOOTER_LABEL)), (1, 0))
        self.md.write_text(self.md.read_text().replace(md2gdoc.FOOTER_LABEL_OLD, "## " + md2gdoc.FOOTER_LABEL))
        self.edit("five.", "six.")
        self.assertEqual(self.run_md2gdoc("sync"), 0, self.got)
        for side in sides():
            self.assertEqual((side.count(md2gdoc.FOOTER_LABEL_OLD), side.count(md2gdoc.FOOTER_LABEL)), (1, 0))
        doc_id = self.drive.make_by_hand("# By hand\n\nSome words.\n")
        self.md = self.folder / "g.md"
        out, err = io.StringIO(), io.StringIO()
        with contextlib.chdir(self.folder), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(md2gdoc.main(["init", "g.md", "--doc", doc_id], drive=lambda a, s: self.drive), 0, err)
        self.assertEqual((self.md.read_text().count(md2gdoc.FOOTER_LABEL_OLD),
                          self.md.read_text().count(md2gdoc.FOOTER_LABEL)), (1, 0))

    def test_a_fence_s_language_alone_writes_nothing_beside_a_one_line_code_block(self):
        """n19: a one-line code block makes the export's code runs fewer than the file's fences, so the Doc read
        with the file gives no fence its language. The change is still one no Doc holds: nothing is written."""
        self.init("A.\n\n```python\nx = 1\ny = 2\n```\n\nB.\n\n```\nplain\n```\n\nC.\n", "--no-footer")
        for argv, old, new, reason in ((("sync",), "```python", "```py", "synced"),
                                       (("push",), "```py", "```rust", "nothing_to_push")):
            with self.subTest(argv[0]):
                self.edit(old, new)
                text, n = self.md.read_text(), len(self.drive.calls)
                self.assertEqual((self.run_md2gdoc(*argv), self.got["reason"]), (0, reason))
                self.assertEqual((self.writes(n), self.md.read_text()), ([], text))
                self.assertEqual((self.run_md2gdoc("sync"), self.got["reason"]), (0, "in_sync"))

    def test_a_fence_s_spelling_alone_writes_nothing(self):
        """n22: backticks to tildes, then three to four, a closed fence at the margin: nothing is written, edits-only
        or not. In a list item the fence is the Doc's text, and its language is written (as release 0.1.0 did)."""
        self.init("Intro.\n\n```python\nx = 1\ny = 2\n```\n\nEnd.\n", "--no-footer")
        for argv, old, new, reason in (
                (("push",), "```python\nx = 1\ny = 2\n```", "~~~python\nx = 1\ny = 2\n~~~", "nothing_to_push"),
                (("sync", "--edits-only"), "~~~python\nx = 1\ny = 2\n~~~", "````python\nx = 1\ny = 2\n````",
                 "synced")):
            with self.subTest(argv[0]):
                self.edit(old, new)
                n = len(self.drive.calls)
                self.assertEqual((self.run_md2gdoc(*argv), self.got["reason"], self.writes(n)), (0, reason, []))
                self.assertEqual((self.run_md2gdoc("sync"), self.got["reason"]), (0, "in_sync"))
        self.tearDown()
        self.setUp()
        self.init("Intro.\n\n- step one\n\n    ```python\n    x = 1\n    y = 2\n    ```\n\n- step two\n\nEnd.\n",
                  "--no-footer")
        self.edit("```python", "```py")
        n = len(self.drive.calls)
        self.assertEqual((self.run_md2gdoc("push"), self.writes(n)), (0, ["update"]))
        self.assertIn("```py", self.drive.docs[self.got["doc_id"]])

    def test_with_the_footer_on_a_state_whose_snapshot_lacks_the_language_is_in_sync(self):
        """n20: as 0.1.0's sync after a Doc edit leaves a state (CB-006 D25), `local` giving a fence its language
        and `snapshot` none, the footer on. The Doc's reading is held against the snapshot without its footer."""
        self.init("Intro.\n\n```python\nx = 1\ny = 2\n```\n\nEnd.\n")
        state = json.loads(md2gdoc.state_path(self.md).read_text())
        state["snapshot"] = state["snapshot"].replace("```python", "```")
        md2gdoc.state_path(self.md).write_text(json.dumps(state))
        text, n = self.md.read_text(), len(self.drive.calls)
        self.assertEqual((self.run_md2gdoc("sync"), self.got["reason"], self.writes(n)), (0, "in_sync", []))
        self.assertEqual(self.md.read_text(), text)

    def test_status_right_after_init_says_neither_side_changed(self):
        """n21: a fence with a language. `status` reads the Doc as sync does (`doc_form`); release 0.1.0 read it
        with no fences at all and said the Doc changed."""
        self.init("Intro.\n\n```python\nx = 1\ny = 2\n```\n\nEnd.\n")
        self.assertEqual(self.run_md2gdoc("status"), 0)
        self.assertEqual((self.got["local_changed"], self.got["doc_changed"]), (False, False))


# A file's change of its fences that gives another Doc, which the fence lines rewritten to bare ``` once read as no
# change (the confirmation review of PT-066 step 3): (name, file, edit's old, edit's new, the Doc changes). Synthetic.
FENCE_EDITS = (
    # from the review's probes (mine.py, mine2.py)
    ("unclosed_fence_language", "A.\n\n```py\nx = 1\n", "```py", "```rs", True),
    ("fence_in_quote_language", "A.\n\n> ```py\n> x = 1\n> ```\n\nB.\n", "```py", "```rs", True),
    ("nested_inner_fence_language", "A.\n\n````md\n```py\nx = 1\n```\n````\n\nB.\n", "```py", "```rs", True),
    ("tilde_holding_ticks_to_ticks", "A.\n\n~~~\n```\n~~~\n\nB.\n", "~~~\n```\n~~~", "```\n```\n```", True),
    ("four_holding_three_to_three", "A.\n\n````\n```\n````\n\nB.\n", "````\n```\n````", "```\n```\n```", True),
    ("three_to_four", "A.\n\n```\n```\n```\n\nB.\n", "```\n```\n```", "````\n```\n````", True),
    ("language_and_code", "A.\n\n```py\nx = 1\n```\n\nB.\n", "```py\nx = 1", "```rs\nx = 2", True),
    ("attribute_info_string", "A.\n\n```{.python .numberLines startFrom=3}\nx = 1\n```\n\nB.\n",
     "```{.python .numberLines startFrom=3}", "```python", False),
    ("crlf_language_and_code", "A.\r\n\r\n```py\r\nx = 1\r\n```\r\n\r\nB.\r\n", "```py\r\nx = 1", "```rs\r\nx = 9",
     True),
    ("indented_fence_language", "A.\n\n  ```py\n  x = 1\n  ```\n\nB.\n", "```py", "```rs", True),
    ("closer_takes_a_space", "A.\n\n```py\nx = 1\n```\n\nB.\n", "x = 1\n```", "x = 1\n``` ", False),
    ("tilde_closer_for_a_tick_opener", "A.\n\n```py\nx = 1\n```\n\nB.\n\n~~~\ny\n~~~\n",
     "x = 1\n```\n\nB.\n\n~~~\ny\n~~~", "x = 1\n~~~\n\nB.\n\n~~~\ny\n```", True),
    ("markdown_example_to_three_ticks", "How to fence:\n\n````\n```\ncode\n```\n````\n\nEnd.\n",
     "````\n```\ncode\n```\n````", "```\n```\ncode\n```\n```", True),
    # six more that try for the same collision; the first and the last found it in the fence lines rewritten
    ("nested_five_holding_two_threes", "A.\n\n`````\n```\n```\n`````\n\nB.\n", "`````\n```\n```\n`````",
     "```\n```\n```\n```", True),
    ("tilde_inside_ticks_to_tildes", "A.\n\n````\n~~~\n````\n\nB.\n", "````\n~~~\n````", "~~~\n~~~\n~~~", True),
    ("unclosed_outer_fence_to_three", "A.\n\n````\n```\nx\n```\n", "````\n```\nx", "```\n```\nx", True),
    ("fence_in_list_item_to_three", "- item\n\n    ````\n    ```\n    ````\n\nB.\n", "    ````\n    ```\n    ````",
     "    ```\n    ```\n    ```", True),
    ("fence_in_quote_to_three", "A.\n\n> ````\n> ```\n> ````\n\nB.\n", "> ````\n> ```\n> ````", "> ```\n> ```\n> ```",
     True),
    ("two_empty_blocks_for_one_of_two_lines", "A.\n\n~~~\n```\n```\n~~~\n\nB.\n", "~~~\n```\n```\n~~~",
     "```\n```\n```\n```", True),
)
# Where the command still leaves the old Doc, release 0.1.0's as this one's: the Doc's code runs that hold a ``` line
# read back as a ``` fence (`_fold_code_runs`), which reads as the edited file, so no write is planned.
FENCE_GAP = {("sync", "markdown_example_to_three_ticks"), ("push", "nested_five_holding_two_threes"),
             ("sync", "nested_five_holding_two_threes"), ("push", "two_empty_blocks_for_one_of_two_lines"),
             ("sync", "two_empty_blocks_for_one_of_two_lines")}


class FencesThatCollide(unittest.TestCase):
    """`doc_holds` over FENCE_EDITS: a change that gives another Doc writes it, and afterwards the Doc is what `init`
    of the edited file gives; a change that gives the same Doc writes nothing. On test_cli's FakeDrive. Synthetic."""

    def setUp(self):
        import test_cli
        self.FakeDrive = test_cli.FakeDrive
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def run_md2gdoc(self, folder, drive, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.chdir(folder), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = md2gdoc.main([argv[0], "f.md", *argv[1:], "--no-footer", "--json"], drive=lambda a, s: drive)
        return code, json.loads(out.getvalue())

    def init(self, text: str, where: str):
        folder = Path(self.tmp.name) / where
        folder.mkdir()
        (folder / "f.md").write_bytes(text.encode())
        drive = self.FakeDrive()
        code, got = self.run_md2gdoc(folder, drive, "init")
        self.assertEqual(code, 0)
        return folder, drive, got["doc_id"]

    def fresh(self, text: str, where: str) -> str:
        _, drive, doc_id = self.init(text, where)
        return drive.docs[doc_id]

    def check(self, verb, name, text, old, new, changes):
        folder, drive, doc_id = self.init(text, f"{verb}-{name}")
        self.assertIn(old, text)
        edited = text.replace(old, new, 1)
        (folder / "f.md").write_bytes(edited.encode())
        n = len(drive.calls)
        code, got = self.run_md2gdoc(folder, drive, verb)
        wrote = [c for c in drive.calls[n:] if c in ("update", "batch_update")]
        self.assertEqual((code, bool(wrote)), (0, changes), got)
        self.assertEqual(drive.docs[doc_id], self.fresh(edited, f"{verb}-{name}-fresh"))
        self.assertEqual((folder / "f.md").read_bytes().decode(), edited)

    def test_doc_holds_tells_two_files_apart_exactly_when_init_gives_two_docs(self):
        for name, text, old, new, changes in FENCE_EDITS:
            with self.subTest(name):
                edited = text.replace(old, new, 1)
                docs = self.fresh(text, f"a-{name}"), self.fresh(edited, f"b-{name}")
                held = [md2gdoc.doc_holds(md2gdoc.doc_view(md2gdoc.split_footer(md2gdoc.normalize(t), None)[0]))
                        for t in (text, edited)]
                self.assertEqual((docs[0] != docs[1], held[0] != held[1]), (changes, changes))

    def test_push_and_sync_write_a_change_of_fences_the_doc_shows_and_no_other(self):
        for verb in ("push", "sync"):
            for name, text, old, new, changes in FENCE_EDITS:
                if (verb, name) in FENCE_GAP:
                    continue
                with self.subTest(f"{verb} {name}"):
                    self.check(verb, name, text, old, new, changes)

    def test_known_gap_a_code_run_holding_a_fence_line_reads_as_the_file_rewritten_in_three_backticks(self):
        """FENCE_GAP, pinned: nothing is written and the Doc stays other than `init` of the file gives. When this
        fails, the gap is closed: take the case out of FENCE_GAP."""
        for verb, name in sorted(FENCE_GAP):
            _, text, old, new, _ = next(e for e in FENCE_EDITS if e[0] == name)
            with self.subTest(f"{verb} {name}"):
                folder, drive, doc_id = self.init(text, f"gap-{verb}-{name}")
                edited = text.replace(old, new, 1)
                (folder / "f.md").write_bytes(edited.encode())
                before = drive.docs[doc_id]
                self.assertEqual(self.run_md2gdoc(folder, drive, verb)[0], 0)
                self.assertEqual(drive.docs[doc_id], before)
                self.assertNotEqual(drive.docs[doc_id], self.fresh(edited, f"gap-{verb}-{name}-fresh"))


if __name__ == "__main__":
    unittest.main()
