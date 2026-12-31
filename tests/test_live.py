"""The live measurement of release B, checked with no network (PT-066, plan step 3).

Every file under tests/roundtrip/live/ parses and is whole; the two runs of each measurement agree, or the file says
they do not and where; nothing in the folder reads as an id or an address; the README is written again from the
files. The recorder itself is run against pilot.py's fake of Google, which proves its code paths run, that it trashes
what it creates and that its ledger refuses a Doc past its ceiling or its stage's limit, and nothing about Google."""

import collections
import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import cases  # noqa: E402
import live  # noqa: E402
import md2gdoc  # noqa: E402
import pilot  # noqa: E402
import record as rt  # noqa: E402
from test_pilot import ID_SHAPES, unix_only  # noqa: E402


class Planned(dict):
    """Each item's measurements as `live.measurements` plans them; an item made from git history the clone does not
    hold (`live.NoHistory`) is in `absent` instead, with why, and a test that reads it there is skipped, saying so."""

    def __init__(self):
        super().__init__()
        self.absent = {}
        for item in live.ITEMS:
            try:
                self[item] = live.measurements(item)
            except live.NoHistory as e:
                self.absent[item] = f"{item} is {e}"

    def __missing__(self, item):
        if item in self.absent:
            raise unittest.SkipTest(self.absent[item])
        raise KeyError(item)

    def skipped(self, test: unittest.TestCase, item: str) -> bool:
        """Whether the item is absent; if so, a subtest of it is reported skipped, and the test goes on."""
        if item not in self.absent:
            return False
        with test.subTest(item=item):
            test.skipTest(self.absent[item])
        return True


FOLDER = live.LIVE_DIR  # the tree's folder, or the one MD2GDOC_ROUNDTRIP_LIVE names, for a planted copy
ITEMS = {item: live.load_item(item) for item in live.ITEMS}
PLANNED = Planned()
STORED = {item: rec for item, rec in ITEMS.items() if rec is not None}


def _insert_today(kept: tuple, shapes: list) -> tuple:
    """A shape kept when sent, as `request_shapes` reads it today: an insert of the batch's whose shape differs only
    in naming fewer of the classes `punctuation` and `symbol` (INSERT_PUNCTUATION grew since, PT-066 plan step 6 and
    its remainder); a shape of E2's tables by the name it has since (`live.NAMED_SINCE`); any other as it was, and one
    the batch still holds as it was kept."""
    if kept in live.NAMED_SINCE and kept not in shapes:
        return live.NAMED_SINCE[kept]
    if kept[0] != "insertText" or kept in shapes:
        return kept
    text, classes = md2gdoc._insert_parts(kept[1])
    for x in shapes:
        t2, c2 = md2gdoc._insert_parts(x[1])
        if x[0] == "insertText" and x[2:] == kept[2:] and t2 == text and c2 <= classes and \
                classes - c2 <= {"punctuation", "symbol"}:
            return x
    return kept


class TestLiveFiles(unittest.TestCase):
    def test_every_item_file_is_whole(self):
        for item, rec in STORED.items():
            with self.subTest(item=item):
                self.assertEqual((rec["format"], rec["item"], rec["stage"]), (live.FORMAT, item,
                                                                                live.ITEMS[item]["stage"]))
                self.assertEqual(rec["asked"], live.ITEMS[item]["asked"])
                want = [m["name"] for m in PLANNED[item]]
                self.assertEqual(sorted(want), sorted(list(rec["measurements"]) + list(rec["unfinished"])))

    def test_every_run_is_whole(self):
        for item, rec in STORED.items():
            if PLANNED.skipped(self, item):
                continue
            planned = {m["name"]: m for m in PLANNED[item]}
            for name, m in rec["measurements"].items():
                with self.subTest(item=item, measurement=name):
                    want = list(live.runs_of(planned[name])) + ([live.THIRD] if "third" in m else [])
                    self.assertEqual([r["run"] for r in m["runs"]], want)
                    if planned[name].get("kind") == "product":
                        self.assertEqual(m["kind"], "product")
                        self.whole_product_run(m, planned[name])
                        continue
                    self.assertEqual(m["input"]["text"], planned[name]["markdown"])
                    if planned[name]["case"]:
                        self.assertEqual(m["input"]["text"], cases.BY_ID[planned[name]["case"]]["markdown"])
                    self.assertEqual(m["planned"], [{"step": s["name"], "what": s["what"], "kind": s["kind"]}
                                                    for s in planned[name]["steps"]])
                    for run in m["runs"]:
                        self.assertEqual(run["route"], "files.create")
                        if "error" in run:
                            continue
                        self.assertTrue(rt.is_text(run["before"]["export"]))
                        self.assertIn("body", run["before"]["documents.get"])
                        self.assertEqual([s["step"] for s in run["steps"]], [s["name"] for s in planned[name]["steps"]])
                        for step in run["steps"]:
                            if "no_place" in step:
                                continue
                            self.assertTrue(rt.is_text(step["after"]["export"]), step["step"])
                            if step["kind"] == "batch":
                                self.assertTrue(step["requests"])
                                self.assertEqual(("reply" in step) + ("error" in step), 1, step["step"])

    def whole_product_run(self, m: dict, planned: dict) -> None:
        """A product run: each step stored as its kind keeps it, a command with its exit, its printed lines and
        what it sent, and the read after every step that touched Google."""
        for run in m["runs"]:
            self.assertEqual(run["route"], "files.create" if planned["setup"] == "put" else "init")
            if "error" in run or run.get("init_failed"):
                continue
            self.assertIn("body", run["before"]["documents.get"])
            self.assertEqual([s["step"] for s in run["steps"]], [s["name"] for s in planned["steps"]])
            for step in run["steps"]:
                if step["kind"] == "config":
                    self.assertTrue(rt.is_text(step["config"]))
                    continue
                if "no_place" in step:
                    continue
                if "after_skipped" in step:  # stage 4: a quiet sync that sent nothing, the read before it standing
                    self.assertTrue(planned["steps"][run["steps"].index(step)].get("skip_quiet_read"))
                    self.assertEqual((step["command"]["exit"], step["command"]["sent"]), (0, []))
                    continue
                self.assertTrue(rt.is_text(step["after"]["export"]), step["step"])
                if step["kind"] == "sync":
                    self.assertIn("exit", step["command"])
                    self.assertTrue(rt.is_text(step["command"]["stdout"]) and rt.is_text(step["file_after"]))
                    self.assertIn(step["way"], ("requests", "literal", "whole replace", "nothing written", "conflict",
                                                "exit 3", "crash", "exit 1"))

    def test_agree_is_computed_again(self):
        for item, rec in STORED.items():
            for name, m in rec["measurements"].items():
                with self.subTest(item=item, measurement=name):
                    if len(m["runs"]) == 1:
                        self.assertIsNone(m["agree"])
                        continue
                    sort = rec["stage"] >= live.SORTED_FROM
                    a, b = (live._bare(r, sort) for r in m["runs"][:2])
                    differ = rt.differences(a, b)
                    self.assertEqual(m["agree"], not differ)
                    self.assertEqual(m["agree"], a == b)
                    self.assertEqual(m["differences"], differ[:40])
                    if "third" in m:
                        c = live._bare(m["runs"][2], sort)
                        self.assertEqual(m["third"], {"equals_A": a == c, "equals_B": b == c})

    def test_nothing_reads_as_an_id_or_an_address(self):
        for path in sorted(FOLDER.glob("*")):
            with self.subTest(file=path.name):
                text = path.read_text(encoding="utf-8")
                if path.suffix == ".json":
                    self.assertEqual(rt.leaks(json.loads(text)), [])
                for shape in ID_SHAPES:
                    self.assertIsNone(shape.search(text), f"{path.name}: {shape.pattern}")
                self.assertNotIn("/Users/", text)
        for item, rec in STORED.items():
            self.assertEqual(rt.leaks(rec), [], f"{item}, every pointer followed")

    def test_the_count_of_docs_is_under_the_ceiling_and_none_is_left(self):
        if not STORED:
            self.skipTest("no item measured yet")
        status = json.loads((FOLDER / live.STATUS_FILE).read_text(encoding="utf-8"))
        self.assertEqual(status["docs_ceiling"], live.CEILING)
        self.assertLessEqual(status["docs_created"], live.CEILING)
        self.assertEqual(sum(status["docs_by_item"].values()), status["docs_created"])
        self.assertEqual(sum(status["docs_by_stage"].values()), status["docs_created"])
        for stage, n in status["docs_by_stage"].items():
            self.assertLessEqual(n, status["stage_limits_given"][stage])
            self.assertLessEqual(status["stage_limits_given"][stage], live.STAGE_MOST[int(stage)])
        self.assertEqual(status["docs_left_by_name_at_the_end"], [])
        self.assertEqual(status["docs_not_trashed_by_this_script"], 0)
        stored = sum(len(m["runs"]) for rec in STORED.values() for m in rec["measurements"].values())
        self.assertLessEqual(stored, status["docs_created"])

    def test_the_readme_is_the_files_read_again(self):
        if not STORED:
            self.skipTest("no item measured yet")
        self.assertEqual((FOLDER / "README.md").read_text(encoding="utf-8"), live.readme_text(),
                         "tests/roundtrip/live/README.md is stale: python3 tests/roundtrip/live.py readme")

    def test_the_readme_keeps_the_rules_of_the_repository(self):
        if not (FOLDER / "README.md").exists():
            self.skipTest("no README yet")
        text = (FOLDER / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("\u2014", text)
        fence = ""  # the open fence's backticks: a shorter run inside it, an export's own fence, does not close it
        for n, line in enumerate(text.split("\n"), 1):
            ticks = re.match(r"`*", line.lstrip()).group()
            if len(ticks) >= 3 and (not fence or ticks == fence and line.strip() == ticks):
                fence = "" if fence else ticks
            elif not fence and not line.startswith("|"):
                self.assertLessEqual(len(line), 120, f"line {n}")


def _isolated(tmp: str):
    """A config directory and a folder of the recorder's own, no waits: nothing of the real ones is touched."""
    return (patch.dict("os.environ", {"MD2GDOC_CONFIG_DIR": str(Path(tmp) / "config")}),
            patch.object(live, "LIVE_DIR", Path(tmp) / "live"), patch.object(pilot, "LATER", 0),
            patch.object(rt, "GAP", 0), patch("builtins.print"))


class TestLiveRecorder(unittest.TestCase):
    """The recorder against pilot.py's fake: the code paths, the ledger and the trash. Nothing here is Google's."""

    @unix_only
    def test_a_dry_run_creates_and_trashes(self):
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"):
            got = live.dry(Path(tmp), list(PLANNED))  # every item, but one made from git history the clone lacks
        self.assertEqual((got["failed"], got["alive"], got["left"]), (0, {}, []))
        self.assertEqual(got["created"], sum(len(live.runs_of(m)) for ms in PLANNED.values() for m in ms))
        self.assertEqual(got["status"]["docs_created"], got["created"])
        self.assertEqual(got["status"]["docs_not_trashed_by_this_script"], 0)
        for item, rec in got["items"].items():
            self.assertEqual(list(rec["measurements"]), [m["name"] for m in PLANNED[item]])
            self.assertEqual(rt.leaks(rec), [])

    def test_stage_1_fits_its_limit(self):
        stage1 = [item for item, spec in live.ITEMS.items() if spec["stage"] == 1]
        self.assertEqual(2 * sum(len(PLANNED[item]) for item in stage1), 64)
        self.assertEqual(sum(live.ITEMS[item]["docs"] for item in stage1), 64)
        self.assertLessEqual(64, live.STAGE_MOST[1])
        for item in stage1:
            self.assertEqual(2 * len(PLANNED[item]), live.ITEMS[item]["docs"], item)

    def test_stage_2a_fits_its_limit(self):
        stage2 = [item for item, spec in live.ITEMS.items() if spec["stage"] == 2]
        for item in stage2:
            self.assertEqual(sum(len(live.runs_of(m)) for m in PLANNED[item]), live.ITEMS[item]["docs"], item)
        self.assertLessEqual(sum(live.ITEMS[item]["docs"] for item in stage2), live.STAGE_MOST[2])
        self.assertLessEqual(64 + live.STAGE_MOST[2], live.CEILING)

    def test_stage_3_fits_its_limit(self):
        stage3 = [item for item, spec in live.ITEMS.items() if spec["stage"] == 3]
        for item in stage3:
            self.assertEqual(sum(len(live.runs_of(m)) for m in PLANNED[item]), live.ITEMS[item]["docs"], item)
        asked = sum(live.ITEMS[item]["docs"] for item in stage3)
        self.assertLessEqual(asked, live.STAGE_MOST[3])
        self.assertLessEqual(64 + live.STAGE_MOST[2] + live.STAGE_MOST[3], live.CEILING)
        self.assertEqual(stage3[:13], ["M1", "M3", "C4", "M2", "W11", "W3", "W4", "W5", "W2", "W9", "W6", "W8",
                                       "W7"])  # the order of worth: a run stops at an item's end

    def test_stage_4_fits_its_limit_and_its_caps(self):
        stage4 = [item for item, spec in live.ITEMS.items() if spec["stage"] == 4]
        self.assertEqual(stage4, ["B1", "B2", "B3", "B4", "B5", "B7", "B8"])
        for item in stage4:
            self.assertEqual(sum(len(live.runs_of(m)) for m in PLANNED[item]), live.ITEMS[item]["docs"], item)
        self.assertLessEqual(sum(live.ITEMS[item]["docs"] for item in stage4), live.STAGE_MOST[4])
        self.assertLessEqual(live.STAGE_MOST[4], live.CAPS["gdocs"])
        self.assertLessEqual(64 + live.STAGE_MOST[2] + live.STAGE_MOST[3] + live.STAGE_MOST[4], live.CEILING)
        self.assertEqual(live.CAPS, {"gdocs": 150, "calls": 1000})

    def test_stage_4_ran_under_its_caps_and_left_no_gdoc_out_of_the_trash(self):
        if "B1" not in STORED:
            self.skipTest("stage 4 not measured yet")
        led = json.loads((FOLDER / live.STATUS_FILE).read_text(encoding="utf-8"))["stage_4_ledger"]
        self.assertEqual(led["caps"], live.CAPS)
        self.assertLessEqual(led["calls"], led["caps"]["calls"])
        self.assertEqual(sum(led["calls_by_name"].values()), led["calls"])
        self.assertLessEqual(led["gdocs_made"], led["caps"]["gdocs"])
        self.assertEqual(led["gdocs_trashed"], led["gdocs_made"])
        self.assertEqual(led["gdocs_in_the_trash_by_a_drive_get"], led["gdocs_made"])
        self.assertEqual(led["calls_by_name"]["files.get (trashed)"], led["gdocs_made"])

    def test_stage_5_fits_its_limit_and_its_caps(self):
        stage5 = [item for item, spec in live.ITEMS.items() if spec["stage"] == 5]
        self.assertEqual(stage5, ["E1", "E2", "E3", "E4"])
        for item in stage5:
            self.assertEqual(sum(len(live.runs_of(m)) for m in PLANNED[item]), live.ITEMS[item]["docs"], item)
        self.assertLessEqual(sum(live.ITEMS[item]["docs"] for item in stage5), live.STAGE_MOST[5])
        self.assertLessEqual(live.STAGE_MOST[5], live.CAPS["gdocs"])

    def test_stage_5_ran_under_its_caps_and_left_no_gdoc_out_of_the_trash(self):
        status = json.loads((FOLDER / live.STATUS_FILE).read_text(encoding="utf-8"))
        led = status["stage_5_ledger"]
        self.assertEqual(led["caps"], live.CAPS)
        self.assertLessEqual(led["calls"], led["caps"]["calls"])
        self.assertEqual(sum(led["calls_by_name"].values()), led["calls"])
        self.assertLessEqual(led["gdocs_made"], led["caps"]["gdocs"])
        self.assertEqual(led["gdocs_made"], status["docs_by_stage"]["5"])
        self.assertEqual(led["gdocs_trashed"], led["gdocs_made"])
        self.assertEqual(led["gdocs_in_the_trash_by_a_drive_get"], led["gdocs_made"])

    def test_stage_5_s_files_are_the_records_edits_and_google_s_imports_of_the_recipes(self):
        """E1's gdocs hold the record's own edits: a file of one case with one edit is the record's, byte for byte,
        and each measurement's last file has every step's edit in it; E3 imports the file each gdoc of E2 ends at."""
        for (files, steps), m in zip(live.E1_GDOCS, PLANNED["E1"]):
            edits = [s[:2] for s in steps]
            self.assertEqual(m["markdown"], live.joined(files, []))
            self.assertEqual(m["target"], live.joined(files, edits))
            self.assertEqual([s["edit"] for s in m["steps"]], edits)
            self.assertEqual(len(set(edits)), len(edits))
            if len(files) == len(steps) == 1:
                self.assertEqual(m["target"], live.recorded(*edits[0]))
        self.assertEqual([m["markdown"] for m in PLANNED["E3"]], [m["target"] for m in PLANNED["E2"]])

    def test_stage_6_fits_its_limit_and_its_caps(self):
        stage6 = [item for item, spec in live.ITEMS.items() if spec["stage"] == 6]
        self.assertEqual(stage6, ["F1", "F2", "F3"])
        for item in stage6:
            self.assertEqual(sum(len(live.runs_of(m)) for m in PLANNED[item]), live.ITEMS[item]["docs"], item)
            for m in PLANNED[item]:  # the guard of the block rewrite off for the code span's green alone
                self.assertEqual(bool(m.get("unguarded")), item == "F3", m["name"])
        self.assertLessEqual(sum(live.ITEMS[item]["docs"] for item in stage6), live.STAGE_MOST[6])
        self.assertLessEqual(live.STAGE_MOST[6], live.CAPS["gdocs"])

    @unix_only
    def test_stage_6_on_the_model_writes_and_refuses_as_planned(self):
        """Each sync of stage 6 run by md2gdoc on the model of a gdoc: one planned to write is exit 0 with one batch,
        the gdoc every field the model's and holding the md, the sync after it quiet; one planned to refuse is exit 3
        with nothing sent, the md and the state file as they were."""
        # not `print` patched, as elsewhere: what md2gdoc prints says whether the sync was quiet
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            got = live.dry(Path(tmp), ["F1", "F2", "F3"])
        self.assertEqual((got["failed"], got["alive"], got["left"]), (0, {}, []))
        self.assertLessEqual(got["calls"] + 3, live.CAPS["calls"])
        for item, rec in got["items"].items():
            for m in PLANNED[item]:
                run = rec["measurements"][m["name"]]["runs"][0]
                for planned, (step, before, after) in zip(m["steps"], pilot.states(run), strict=True):
                    with self.subTest(measurement=m["name"], step=step["step"]):
                        self.assertNotIn("no_place", step)
                        if planned["kind"] == "doc edit":
                            self.assertIn("reply", step)
                        elif planned["writes"]:
                            self.assertEqual(step["command"]["exit"], 0)
                            self.assertEqual(live.model_fields(before, step), [])
                            self.assertEqual(live.step_wrong(after["export"]["text"], step["file_before"]["text"]), [])
                        elif planned["expect"] == "quiet":
                            self.assertTrue(step["quiet"] and step["gdoc_as_last_read"])
                        else:
                            self.assertEqual((step["command"]["exit"], step["command"]["sent"]), (3, []))
                            self.assertTrue(step["nothing_changed"])

    def test_stage_6_ran_under_its_caps_and_left_no_gdoc_out_of_the_trash(self):
        if "F1" not in STORED:
            self.skipTest("stage 6 not measured yet")
        status = json.loads((FOLDER / live.STATUS_FILE).read_text(encoding="utf-8"))
        led = status["stage_6_ledger"]
        self.assertEqual(led["caps"], live.CAPS)
        self.assertLessEqual(led["calls"], led["caps"]["calls"])
        self.assertEqual(sum(led["calls_by_name"].values()), led["calls"])
        self.assertEqual(led["gdocs_made"], status["docs_by_stage"]["6"])
        self.assertEqual(led["gdocs_trashed"], led["gdocs_made"])
        self.assertEqual(led["gdocs_in_the_trash_by_a_drive_get"], led["gdocs_made"])

    def test_stage_7_fits_its_limit_and_its_caps(self):
        """The fourth live run: its items in the order of worth, a run stopping at an item's end; its gdocs under the
        stage's limit; each of md2gdoc's syncs with the guard of `proven` off for the shapes its measurement names
        alone, G1's of the step 3 list, which holds the 54, 51 and 33 shapes of its three groups once each; the last
        part's, J1 to J5, with the guard on, no shape named (J1 the chain G8 held, gone since); L1, the link targets
        `sendable_target` refused when it ran, those alone let through (`targets`), each sent since; L2, the rest of a
        URL's characters, the same way; L3, the guard off for one shape alone, a task list's block rewrite."""
        import test_docmodel as D  # noqa: PLC0415
        stage7 = [item for item, spec in live.ITEMS.items() if spec["stage"] == 7]
        self.assertEqual(stage7, ["G1", "G3", "G4", "G5", "G6", "G7", "H1", "H2", "H3", "H4", "J1", "J2", "J3", "J4",
                                  "J5", "L1", "L2", "L3"])
        found = re.findall(r"\]\(([^)]*)\)", "".join(new for _, new in live.L1_LINKS) + live.L1_MD)
        self.assertEqual([t for t in found if not md2gdoc.sendable_target(md2gdoc.doc_target(t))], [])  # L1 measured
        self.assertEqual(live._l2_targets(), ())  # L2's targets, each sent since it ran
        self.assertLess(live.estimate(PLANNED["L2"][0]), 99)
        self.assertEqual(PLANNED["L3"][0]["allow"], [live.L3_SHAPE])  # L3: the one shape, alone
        self.assertLess(live.estimate(PLANNED["L3"][0]), 99)
        # each shape named was not proven when the run was made: since the build after it, proven by the stage's own
        # steps alone (`stage_rule(7)`), or by the fifth live run's (`stage_rule(8)`: `insertText '\nw+'` at a box's
        # end, G1's and H1's by hand, K4's), or not at all
        six, eight = D.stage_rule(6), D.stage_rule(8)
        by_7 = {k for k, clause in eight.items() if clause == "admitted" and six.get(k) != "admitted"}
        for item in stage7:
            if PLANNED.skipped(self, item):
                continue
            self.assertEqual(sum(len(live.runs_of(m)) for m in PLANNED[item]), live.ITEMS[item]["docs"], item)
            for m in PLANNED[item]:
                ran = (STORED.get(item) or {}).get("measurements", {}).get(m["name"])  # as the run named them, where
                allow = [tuple(s) for s in ran["allowed"]] if ran else m["allow"]  # it ran, before the build after it
                if m.get("kind") == "product":  # none named where all is proven: a table md2gdoc made, J's and L2's
                    self.assertEqual(not allow, m["name"] == "G4 rows of a table md2gdoc made" or item[0] == "J" or
                                     item == "L2", m["name"])
                    self.assertFalse([s for s in allow if md2gdoc.proven_strictly(s) and s not in by_7], m["name"])
                if item in ("G1", "H3"):  # H3's besides: what a new row's cells take off (`row_reset`)
                    self.assertEqual({s for s in allow if s not in live.STEP_3_SHAPES and not (
                        item == "H3" and live.row_reset(s))}, set(), m["name"])
        self.assertLessEqual(sum(live.ITEMS[item]["docs"] for item in stage7), live.STAGE_MOST[7])
        self.assertLessEqual(live.STAGE_MOST[7], live.CAPS["gdocs"])
        groups = [g for g, _ in live.STEP_3_LIST]
        self.assertEqual((groups.count("rule"), groups.count("proof"), groups.count("hold")), (54, 51, 33))
        self.assertEqual(len(live.STEP_3_SHAPES), len(live.STEP_3_LIST))

    def test_stage_7_on_the_model_is_the_model_s_answer(self):
        """Each measurement of stage 7 not run yet, run on the model of a gdoc: every sync planned to write is exit 0
        with one batch, every quiet one quiet, and every step's verdict against the answer the model gave before the run
        is `as the model`, which shows the machine finds no difference where there is none."""
        # the items still to run: one already run is evidence of its own, planned by the md2gdoc of its day
        stage7 = [item for item, spec in live.ITEMS.items() if spec["stage"] == 7 and item not in STORED]
        if not stage7:  # all run, the confirming run's J items the last: `dry` given none runs every item, so the
            # answer stands on that run, every sync of it as the model; the import aside, which Google makes as it
            # will (J3's loose list: an empty paragraph between items, which the model's import does not put in)
            for item in (item for item, spec in live.ITEMS.items() if spec["stage"] == 7 and item.startswith("J")):
                for name, stored in STORED[item]["measurements"].items():
                    with self.subTest(measurement=name):
                        said = [line for line in live.verdicts(stored) if not line.startswith("the import:")]
                        self.assertTrue(said and all(line.endswith("as the model") for line in said), said)
            return
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            got = live.dry(Path(tmp), stage7)
        self.assertEqual((got["failed"], got["alive"], got["left"]), (0, {}, []))
        for item, rec in got["items"].items():
            for m in PLANNED[item]:
                stored = rec["measurements"][m["name"]]
                with self.subTest(measurement=m["name"]):
                    said = live.verdicts(stored)  # an HTML block the model's import makes no gdoc of, alone
                    self.assertTrue(all(line.endswith("as the model") for line in said) or said == [
                        "not modelled: the model's import makes no gdoc of the file"], said)
                    if m.get("kind") != "product":
                        continue
                    for planned, step in zip(m["steps"], stored["runs"][0]["steps"], strict=True):
                        if planned.get("expect") == "quiet":
                            self.assertTrue(step["quiet"], step["step"])
                        elif planned.get("writes"):
                            self.assertEqual((step["command"]["exit"], len([
                                s for s in step["command"]["sent"] if s["call"] == "batch_update"])), (0, 1))

    def test_stage_8_fits_its_limit_and_its_caps(self):
        """The fifth live run (PT-066, step 4 of the plan of 2026-12-15): its items in the order of worth; under 25
        gdocs and, by `estimate`, under 400 calls with a trash and its check for each gdoc; every measurement md2gdoc's
        own syncs, step 4's guards lifted (`lift`, stored as `lifted`) and the shapes it named not in SHAPES when it
        ran (`allowed`), each proven since by the stage's own steps (`stage_rule(8)`)."""
        import test_docmodel as D  # noqa: PLC0415
        stage8 = [item for item, spec in live.ITEMS.items() if spec["stage"] == 8]
        self.assertEqual(stage8, ["K1", "K2", "K3", "K4"])
        seven, eight = D.stage_rule(7), D.stage_rule(8)
        by_8 = {k for k, clause in eight.items() if clause == "admitted" and seven.get(k) != "admitted"}
        docs = calls = 0
        for item in stage8:
            if PLANNED.skipped(self, item):
                continue
            self.assertEqual(sum(len(live.runs_of(m)) for m in PLANNED[item]), live.ITEMS[item]["docs"], item)
            for m in PLANNED[item]:
                ran = STORED[item]["measurements"][m["name"]]
                self.assertEqual(ran["lifted"], ["one at a time", "inside a list"])
                allowed = {tuple(x) for x in ran["allowed"]}
                self.assertTrue(allowed, m["name"])
                self.assertEqual({k for k in allowed if k not in by_8 and k not in md2gdoc.SHAPES}, set(), m["name"])
                docs += len(live.runs_of(m))
                calls += live.estimate(m) + 2 * len(live.runs_of(m))
        self.assertLessEqual(docs, min(24, live.STAGE_MOST[8]))
        self.assertLessEqual(calls, 400)
        self.assertFalse(hasattr(md2gdoc, "UNPROVEN_TICKS"))

    def test_stage_8_is_the_model_s_answer(self):
        """The fifth live run, run against Google: both runs agree, every step's verdict `as the model` but K4's export
        escapes and its import, a bare address Google makes a link that the model's import does not; every sync
        planned to write exit 0 with one batch, every quiet one quiet."""
        for item in ("K1", "K2", "K3", "K4"):
            if PLANNED.skipped(self, item):
                continue
            for m in PLANNED[item]:
                stored = STORED[item]["measurements"][m["name"]]
                with self.subTest(measurement=m["name"]):
                    self.assertTrue(stored["agree"])
                    said = live.verdicts(stored)
                    self.assertTrue(all(line.endswith(("as the model", "as the model, but the export's escapes")) or
                                        item == "K4" and line == "the import: differs: another gdoc and another export"
                                        for line in said), said)
                    for run in stored["runs"]:
                        for planned, step in zip(m["steps"], run["steps"], strict=True):
                            if planned.get("expect") == "quiet":
                                self.assertTrue(step["quiet"], step["step"])
                            else:
                                self.assertEqual((step["command"]["exit"], len([
                                    s for s in step["command"]["sent"] if s["call"] == "batch_update"])), (0, 1))

    def test_every_stage_is_in_the_proof(self):
        """Each item's file of the folder, the third live run's (stage 6) too, is in tests/test_docmodel.py's
        evidence."""
        import test_docmodel
        self.assertEqual(set(test_docmodel.live_items()), set(STORED))

    def test_two_edits_of_the_same_lines_are_refused(self):
        self.assertEqual(live.edited("PA-001", ()), cases.BY_ID["PA-001"]["markdown"])
        self.assertEqual(live.edited("PA-001", ("F01",)), live.recorded("PA-001", "F01"))
        with self.assertRaises(ValueError):
            live.edited("PA-001", ("F01", "F05"))

    def test_stage_4_keeps_the_shapes_it_sent_and_b8_its_b1(self):
        for item, rec in STORED.items():
            if live.ITEMS[item]["stage"] < 4:
                continue
            for name, m in rec["measurements"].items():
                with self.subTest(item=item, measurement=name):
                    states = [(s, b) for s, b, _ in pilot.states(m["runs"][0]) if live.batch_of(s)]
                    stored = dict((step, [tuple(x) for x in xs]) for step, xs in m["shapes_not_proven_when_sent"])
                    self.assertEqual(list(stored), [s["step"] for s, _ in states])
                    for s, before in states:
                        # every shape kept is one the step's batch holds, once; every one it holds and did not keep
                        # is proven today, as it was when sent, since SHAPES only grows. An insert's shape is read
                        # with the classes INSERT_PUNCTUATION then named: plan step 6 added `&`, `\` and `~` to it,
                        # so an insert that holds one names fewer classes today (`_insert_today`)
                        shapes = md2gdoc.request_shapes(before["documents.get"], live.batch_of(s))
                        kept = stored[s["step"]]
                        self.assertEqual(len(kept), len(set(kept)))
                        self.assertLessEqual({_insert_today(x, shapes) for x in kept}, set(shapes))
                        # (E2's numbers made over items that keep their bullet are never the writer's, `proven`);
                        # but a code block's lines deleted from its mark, held since the gate's review of step 3
                        # (tests/test_docmodel.py HELD_SHAPES: Google refused the very shape alone 145 times)
                        self.assertTrue(all(md2gdoc.proven(x) for x in set(shapes) - {_insert_today(x, shapes)
                                                                                   for x in kept}
                                            - live._model().HELD_SHAPES), s["step"])
        if "B8" in STORED and "B1" in STORED:
            targets = {m["file_after"]["text"] for m in STORED["B1"]["measurements"].values() if "file_after" in m}
            for name, m in STORED["B8"]["measurements"].items():
                self.assertIn(m["input"]["text"], targets, name)

    def test_two_runs_compare_comments_sorted_from_stage_3(self):
        a = {"run": "A", "steps": [{"comments": [{"content": "one"}, {"content": "two"}]}]}
        b = {"run": "B", "steps": [{"comments": [{"content": "two"}, {"content": "one"}]}]}
        self.assertNotEqual(live._bare(a), live._bare(b))
        self.assertEqual(live._bare(a, True), live._bare(b, True))

    @unix_only
    def test_the_ceiling_refuses_doc_701(self):
        with tempfile.TemporaryDirectory() as tmp:
            env, folder, wait, gap, quiet = _isolated(tmp)
            with env, folder, wait, gap, quiet:
                rt.pool_dir().mkdir(parents=True)
                (rt.pool_dir() / live.LEDGER).write_text(json.dumps(
                    {"created": 699, "ceiling": 700, "by_stage": {"2": 699}, "by_item": {"M5": 699}}))
                rec = live.FakeRecorder()
                rec.item, rec.stage, rec.limit = "D4", 1, 80
                made = rec.create("one more", "Para after the block.\n")
                self.assertEqual(live.docs_counted()["created"], 700)
                with self.assertRaises(rt.Stop):
                    rec.create("Doc 701", "Para after the block.\n")
                self.assertEqual(live.docs_counted()["created"], 700)
                rec.trash(made["doc_id"])
                self.assertEqual((live.alive(), rec.named()), ({}, []))

    @unix_only
    def test_the_stage_limit_refuses_one_past_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            env, folder, wait, gap, quiet = _isolated(tmp)
            with env, folder, wait, gap, quiet:
                rec = live.FakeRecorder()
                rec.item, rec.stage, rec.limit = "D8", 1, 3
                with self.assertRaises(rt.Stop):
                    live.record(rec, ["D8"], False)
                self.assertEqual(live.docs_counted()["by_stage"], {"1": 2})  # a third alone is half a measurement
                rec.create("the third", "Para after the block.\n")
                with self.assertRaises(rt.Stop):
                    rec.create("one past the limit", "Para after the block.\n")
                self.assertEqual(live.docs_counted()["by_stage"], {"1": 3})
                rec.sweep_all()
                self.assertEqual((live.alive(), rec.named()), ({}, []))

    def test_the_command_line_limit_is_bounded(self):
        for stage in live.STAGE_MOST:
            for limit in (0, live.STAGE_MOST[stage] + 1):
                with self.assertRaises(SystemExit):
                    live.main(["run", "--stage", str(stage), "--limit", str(limit)])
        with self.assertRaises(SystemExit):
            live.main(["run", "--stage", str(max(live.STAGE_MOST) + 1), "--limit", "1"])

    @unix_only
    def test_a_run_that_dies_trashes_its_doc(self):
        with tempfile.TemporaryDirectory() as tmp:
            env, folder, wait, gap, quiet = _isolated(tmp)
            with env, folder, wait, gap, quiet:
                rec = live.FakeRecorder()
                rec.limit = 80
                with patch.object(pilot, "run_step", side_effect=KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        live.record(rec, ["C5"], False)
                self.assertEqual(live.docs_counted()["created"], 1)
                self.assertEqual((live.alive(), rec.named()), ({}, []))

    # B1's measurements whose edit md2gdoc writes otherwise since PT-066 plan step 6, which made them: in place, by
    # proven requests (EM-521's `~~~` read as text; AL-001's `&` and `\` in INSERT_PUNCTUATION; LK-001 F03; CB-028's
    # lines written between the marks the code block keeps); CB-001 F21, a new code block, refused by plan step 6, in
    # place since plan step 7, in its literal form (`_new_literal`)
    WRITTEN_OTHERWISE = {"B1 EM-521 F01": "in place", "B1 AL-001 F29": "in place", "B1 LK-001 F03": "in place",
                         "B1 CB-028 F03": "in place", "B1 CB-001 F21": "in place",
                         # in place since the second live run's shapes were admitted
                         "B1 HD-001 F32": "in place", "B1 HD-005 F03": "in place"}

    def test_every_first_step_plans_on_google_s_recorded_import(self):
        """The plans run on the Doc Google's import made of each case (the record's raw layer), as the live run
        meets it; the fake's Doc is no Google Doc, so there md2gdoc's plan_b finds no place. Those of
        WRITTEN_OTHERWISE find none there either, and say why."""
        for item, ms in PLANNED.items():
            for m in ms:
                if not m["case"] or not m["steps"] or m.get("kind") == "product":
                    continue
                with self.subTest(measurement=m["name"]):
                    imp = rt.load_record(m["case"], share=True)["raw"]["observed"]["import"]
                    d = pilot.Doc(imp["documents.get"])
                    live.CURRENT["export"] = imp["export"]["text"]
                    try:
                        otherwise = self.WRITTEN_OTHERWISE.get(m["name"].split(",")[0])
                        if otherwise:
                            with self.assertRaises(live.NoPlace) as said:
                                m["steps"][0]["plan"](d, d)
                            self.assertIn(otherwise, str(said.exception))
                        else:
                            self.assertTrue(m["steps"][0]["plan"](d, d))
                    finally:
                        live.CURRENT["export"] = None


class _FakeCapped(live.Capped, live.FakeRecorder):
    """The capped recorder of stage 4 against pilot.py's fake."""


class TestStage4Caps(unittest.TestCase):
    """Stage 4's caps and ledger against the fake: a call past the cap is never sent, the trash of every gdoc made
    always is, and the ledger is never in the repository or in md2gdoc's config directory."""

    @unix_only
    def test_the_cap_of_calls_stops_the_run_and_every_gdoc_is_trashed(self):
        with tempfile.TemporaryDirectory() as tmp:
            env, folder, wait, gap, quiet = _isolated(tmp)
            with env, folder, wait, gap, quiet:
                led = Path(tmp) / "led.json"
                live._ledger_change(led, lambda x: x["caps"].update(calls=120))
                with patch.object(_FakeCapped, "ledger", led):
                    rec = _FakeCapped()
                    rec.limit = 150
                    with self.assertRaises(rt.Stop):
                        live.record(rec, ["B1"], False)
                    rec.sweep_all()
                got = live._ledger_read(led)
                self.assertLessEqual(got["calls"], 120)
                self.assertEqual(sum(got["by_call"].values()), got["calls"])
                self.assertTrue(got["gdocs"])
                self.assertTrue(all(g["trashed"] for g in got["gdocs"].values()))
                self.assertEqual(got["creates_sent"], len(got["gdocs"]))

    @unix_only
    def test_the_gate_keeps_back_a_call_for_each_trash_and_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            led = Path(tmp) / "led.json"
            live._ledger_change(led, lambda x: (x["caps"].update(calls=10, gdocs=2), x.update(calls=4),
                                                x["gdocs"].update({"a": {"trashed": None}, "b": {"trashed": None}})))
            # kept back: two to trash, two to check, three to list by name: 4 + 7 = 11 > 10
            with self.assertRaises(rt.Stop):
                live.gate(led, "files.export")
            live.gate(led, "files.update (trash)")
            live.gate(led, "files.get (trashed)")
            self.assertEqual(live._ledger_read(led)["calls"], 6)
            live._ledger_change(led, lambda x: x["caps"].update(calls=100))
            live.gate(led, "files.create")
            live.gate(led, "files.create")
            with self.assertRaises(rt.Stop):
                live.gate(led, "files.create")
            self.assertEqual(live._ledger_read(led)["creates_sent"], 2)

    def test_the_ledger_is_outside_the_repository_and_the_config_directory(self):
        keep = rt.pool_dir
        try:
            for bad in (live.ROOT / "x" / "led.json", md2gdoc.config_dir() / "led.json"):
                with self.assertRaises(SystemExit):
                    live.capped_pool(bad)
            for stage in live.STAGE_MOST:  # every stage since PT-080, stages 1 to 3 too
                with self.assertRaises(SystemExit):
                    live.main(["run", "--stage", str(stage), "--limit", "10"])
            for command in ("token", "leftover", "sweep"):
                with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                    live.main([command])
        finally:
            rt.pool_dir = keep

    @unix_only
    def test_capped_counts_each_try_once(self):
        """`Capped` counts each try in its own ledger and record.py's `Live.count` counts nothing for it, where the
        environment names that ledger too; with record.py's count it would be twice. And with no ledger named it
        stops before any call."""
        with tempfile.TemporaryDirectory() as tmp:
            led = Path(tmp) / "led.json"
            live._ledger_change(led, lambda x: None, live.CAPS)
            rec = live.Capped.__new__(live.Capped)
            rec.calls, rec.retries = collections.Counter(), 0
            with patch.object(live.Capped, "ledger", led), patch.dict("os.environ", {rt.CALLS: str(led)}):
                self.assertEqual(rec.call("files.export", lambda: "text"), "text")
                self.assertEqual(live._ledger_read(led)["by_call"], {"files.export": 1})
                with patch.object(live.Capped, "count", rt.Live.count):  # the double count the override keeps out
                    rec.call("files.export", lambda: "text")
                self.assertEqual(live._ledger_read(led)["by_call"], {"files.export": 3})
            with patch.object(live.Capped, "ledger", None), self.assertRaises(rt.Stop):
                live.Capped()

    def test_a_fault_of_capped_s_ledger_is_the_recorder_s_and_no_answer_of_google_s(self):
        """A ledger that cannot be written ends the run as the recorder's fault, the call not sent: never "no
        answer", which md2gdoc's own calls in a product run would meet as Google's."""
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a file").write_text("x")
            rec, sent = live.Capped.__new__(live.Capped), []
            rec.calls, rec.retries = collections.Counter(), 0
            with patch.object(live.Capped, "ledger", Path(tmp) / "a file" / "led.json"):
                with self.assertRaises(rt.RecorderFault):
                    rec.call("files.export (md2gdoc)", lambda: sent.append(1), again=False)
            self.assertEqual(sent, [])

    @unix_only
    def test_token_leftover_and_sweep_count_their_calls(self):
        """Each under the caps of the ledger it names, the lock, the count of gdocs and the list of gdocs alive the
        config directory's, shared with record.py and pilot.py; `sweep` by name too."""
        for command in ("token", "leftover", "sweep"):
            with self.subTest(command=command), tempfile.TemporaryDirectory() as tmp:
                env, folder, wait, gap, quiet = _isolated(tmp)

                class Fresh(_FakeCapped):
                    """Its own class, so the ledger set on it is no other test's."""

                led, keep = Path(tmp) / "led.json", rt.pool_dir
                try:
                    with env, folder, wait, gap, quiet, patch.object(live, "Capped", Fresh):
                        self.assertEqual(live.main([command, "--ledger", str(led)]), 0)
                        self.assertEqual(rt.pool_dir(), md2gdoc.config_dir() / "roundtrip")
                finally:
                    rt.pool_dir = keep
                got = live._ledger_read(led)
                self.assertEqual(got["caps"], live.CAPS)
                self.assertGreaterEqual(got["by_call"].get("files.list", 0), 1)
                self.assertEqual(sum(got["by_call"].values()), got["calls"])

    def test_verify_takes_every_stage(self):
        with patch.object(live, "cmd_verify", lambda args: args.stage):
            for stage in live.STAGE_MOST:
                self.assertEqual(live.main(["verify", "--stage", str(stage), "--ledger", "x"]), stage)

    @unix_only
    def test_a_run_s_sweep_is_of_the_stage_it_was_given_before_any_item(self):
        """A run stopped before its first item sweeps as its stage does: by name too for stages 1 to 3, by id alone
        for stage 4 on, never by the recorder's default stage."""
        for stage, listings in ((4, 1), (1, 2)):
            item = next(k for k, v in live.ITEMS.items() if v["stage"] == stage)
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as tmp:
                env, folder, wait, gap, quiet = _isolated(tmp)

                class Fresh(_FakeCapped):
                    """Its own class, so the ledger `cmd_run` sets on it is no other test's."""

                led, keep = Path(tmp) / "led.json", rt.pool_dir
                try:
                    with env, folder, wait, gap, quiet, patch.object(live, "Capped", Fresh), \
                            patch.object(rt, "one_recorder"), patch.object(live.signal, "signal"), \
                            patch.object(live, "record", side_effect=rt.Stop("a signal")):
                        code = live.main(["run", "--stage", str(stage), "--limit", "10", "--item", item,
                                          "--ledger", str(led)])
                finally:
                    rt.pool_dir = keep
                self.assertEqual(code, rt.STOPPED)
                self.assertEqual(live._ledger_read(led)["by_call"], {"files.list": listings})

    @unix_only
    def test_stages_1_to_3_stop_at_the_cap(self):
        """`run` of stages 1 to 3 under a cap of calls (PT-080), `--calls` setting it at the ledger's first use and CAPS
        the cap of gdocs: a measurement begun, the call past the cap refused, every gdoc made trashed, the listings by
        name at the end sent, the run stopped; the lock and the count of gdocs the config directory's, as before."""
        for stage in (1, 2, 3):
            item = next(k for k, v in live.ITEMS.items() if v["stage"] == stage)
            with self.subTest(stage=stage, item=item), tempfile.TemporaryDirectory() as tmp:
                env, folder, wait, gap, quiet = _isolated(tmp)

                class Fresh(_FakeCapped):
                    """Its own class, so the ledger `cmd_run` sets on it is no other test's."""

                led, keep, cap = Path(tmp) / "led.json", rt.pool_dir, 10
                try:
                    with env, folder, wait, gap, quiet, patch.object(live, "Capped", Fresh), \
                            patch.object(rt, "one_recorder"), patch.object(live.signal, "signal"), \
                            patch.object(live, "estimate", lambda m: 0):  # begun, so the gate refuses mid-way
                        code = live.main(["run", "--stage", str(stage), "--limit", "10", "--item", item,
                                          "--ledger", str(led), "--calls", str(cap)])
                        self.assertEqual(rt.pool_dir(), md2gdoc.config_dir() / "roundtrip")
                        self.assertTrue((rt.pool_dir() / live.LEDGER).exists())
                finally:
                    rt.pool_dir = keep
                got = live._ledger_read(led)
                self.assertEqual(code, rt.STOPPED)
                self.assertEqual(got["caps"], {"gdocs": live.CAPS["gdocs"], "calls": cap})
                self.assertTrue(0 < got["calls"] <= cap, got["calls"])
                self.assertEqual(sum(got["by_call"].values()), got["calls"])
                self.assertIn("files.list", got["by_call"])
                self.assertTrue(got["gdocs"] and all(g["trashed"] for g in got["gdocs"].values()))


class TestTheBlockGuard(unittest.TestCase):
    """The block rewrite's guard of `proven` is on in every user's run: nothing in md2gdoc turns it off, and only
    live.py's stage 4 does, in its own process, for its measurement alone."""

    def test_it_is_on_and_md2gdoc_sets_it_nowhere(self):
        self.assertIs(md2gdoc.BLOCK_GUARD, True)
        source = re.sub(r"#.*", "", (live.ROOT / "md2gdoc.py").read_text(encoding="utf-8"))  # the code alone
        self.assertEqual(len(re.findall(r"\bBLOCK_GUARD\s*=(?!=)", source)), 1)
        self.assertEqual(len(re.findall(r"BLOCK_GUARD", source)), 2)  # its definition and the one place it is read

    def test_off_it_lets_the_rewrite_be_planned_and_is_put_back(self):
        imp = rt.load_record("HD-001", share=True)["raw"]["observed"]["import"]  # an edit refused for a shape under
        before, after = live._case("HD-001"), live.recorded("HD-001", "F31")  # the proof rule as it stood until the
        why = md2gdoc.Whole("model", "test")  # fourth live run, SHAPES alone (written since, the strict rule)
        with patch.object(md2gdoc, "proven", md2gdoc.proven_strictly):
            with self.assertRaises(md2gdoc.Refusal):
                md2gdoc.plan_blocks(imp["documents.get"], imp["export"]["text"], before, after, {}, why,
                                    (False, False))
            with live.unguarded():
                plan = md2gdoc.plan_blocks(imp["documents.get"], imp["export"]["text"], before, after, {}, why,
                                           (False, False))
        self.assertTrue(plan.blocks)
        self.assertIs(md2gdoc.BLOCK_GUARD, True)


class TestStage4ShapesSaid(unittest.TestCase):
    def test_each_shape_says_whether_shapes_holds_it(self):
        """The judge of plan step 6, finding 4: the README's stage 4 section, grouped by the model as fixed, says of
        each of its 98 shapes whether `SHAPES` holds it: the 29 of plan step 5's first group (27 as sent, 2 naming
        fewer classes), and of the other 69 (`STAGE_4_UNSETTLED`) the 34 the rule of stage 5 admits, each other with
        the clause that keeps it out."""
        import collections
        said = collections.Counter(live._admitted(sh) for group in live.shape_groups(
            {n: m for item, rec in STORED.items() if live.ITEMS[item]["stage"] == 4
             for n, m in rec["measurements"].items()}).values() for sh in group)
        self.assertEqual(said["in `SHAPES`"], 27 + 34)
        self.assertEqual(sum(v for k, v in said.items() if k.startswith("not in `SHAPES`: ")), 35)
        self.assertEqual(sum(said.values()), 98)

    def test_each_shape_of_stage_5_says_so_too(self):
        import collections
        said = collections.Counter(live._admitted(sh, 5).split(":")[0] for group in live.shape_groups(
            {n: m for item, rec in STORED.items() if live.ITEMS[item]["stage"] == 5
             for n, m in rec["measurements"].items()}).values() for sh in group)
        self.assertEqual(sum(said.values()), 185)
        self.assertEqual(said["not in `SHAPES`"], 43)  # 45 until the untick between two boxes (PT-066 step 4)


class TestNoWordOfARunToCome(unittest.TestCase):
    def test_plan_step_5_s_run_is_said_as_done(self):
        """The judge of PT-066 plan step 6, finding 6: no comment or docstring of md2gdoc or its tests waits for plan
        step 5's live run, which is done (its answers in tests/roundtrip/live)."""
        stale = re.compile(r"until (plan step 5's live run|the live run (proves|checks|of PT-066's plan step 5))")
        for path in [live.ROOT / "md2gdoc.py", *sorted((live.ROOT / "tests").rglob("*.py"))]:
            with self.subTest(path=path.name):
                self.assertEqual(stale.findall(path.read_text(encoding="utf-8")), [])


class TestTheRewriteAsGoogleImportsIt(unittest.TestCase):
    """PT-066 plan step 6: B8 imported each of B1's edited files by Google; md2gdoc's batch for the same edit, planned
    on B1's gdoc as read (run A) with the block rewrite forced where the edit goes in place and the guard off, applied
    by the model of a gdoc, which gives B1's batches as Google did (tests/test_docmodel.py, `StageFour`), gives
    Google's import's gdoc and export. Fixed by plan step 6, each from its recorded case: EM-521 F01's `~~~tildes~~~`,
    which the rewrite struck through, kept as text (the reader, `_mdi_strikethrough`); LK-001 F03's space inside
    `[alpha link](...)`, which the rewrite left unlinked, linked (`_import_spaces`); CB-024 F22's code block deleted
    first in the gdoc, which left an extra empty paragraph (`_rewrite_block`). AL-001 F31's export is the model's
    exporter's gap beside a quote (`KnownGapQuoteBesideList`): the gdoc the same. CB-001 F15 and F21 are refused by
    the block rewrite; CB-001 F21 goes in place, in its literal form, since PT-066 plan step 7 (`LITERAL`)."""

    REFUSED = {"CB-001 F15": md2gdoc.NEW_CODE_BLOCK,  # the md's code block holds `Para after the block.`, with no
               "CB-001 F21": md2gdoc.NEW_CODE_BLOCK}  # language: a block of its own (gate round 1, finding 9)
    # Written in place by the literal form, not Google's import of the md: one insert, the export pilot 9 and the live
    # run's W6 measured, which md2gdoc reads as the md (`as_blocks`)
    LITERAL = {"CB-001 F21": "Para after the block.  \n\\`\\`\\`ruby  \nADDEDBLOCK \\= 9  \n\\`\\`\\`"}

    def test_each_rewrite_against_google_s_import(self):
        import test_docmodel as D
        b1 = {n.split(",")[0][3:]: m for n, m in ITEMS["B1"]["measurements"].items()}
        seen = set()
        for name, m8 in ITEMS["B8"]["measurements"].items():
            key = name.split(",")[0][3:]
            m = b1[key]
            run = m["runs"][0]
            get, export = D.get_of(run["before"]["documents.get"]), D.text_of(run["before"]["export"])
            before, after = D.text_of(m["input"]), D.text_of(m["file_after"])
            imp = m8["runs"][0]["before"]
            for force in (False, True):
                with self.subTest(key, force=force), live.unguarded():
                    try:
                        plan = md2gdoc.plan_b(get, export, before, after, {})
                        md2gdoc.unproven(get, plan.requests())
                        if force:
                            raise md2gdoc.Whole("model", "the block rewrite forced")
                    except md2gdoc.Whole as w:
                        if key in self.REFUSED:
                            with self.assertRaises(md2gdoc.Refusal) as said:
                                md2gdoc.plan_blocks(get, export, before, after, {}, w, (False, False))
                            self.assertEqual(said.exception.reason, self.REFUSED[key])
                            seen.add(key)
                            continue
                        plan = md2gdoc.plan_blocks(get, export, before, after, {}, w, (False, False))
                    doc = D.Doc.of(get, export)
                    doc.apply(plan.requests())
                    if key in self.LITERAL and not force:
                        self.assertEqual([next(iter(r)) for r in plan.requests()], ["insertText"])
                        self.assertTrue(doc.export().endswith(self.LITERAL[key]), doc.export())
                        self.assertEqual([md2gdoc.reading(u) for u in md2gdoc.units(md2gdoc.as_blocks(
                            doc.export(), after))[0]], [md2gdoc.reading(u) for u in md2gdoc.units(after)[0]])
                        continue
                    self.assertEqual(D.shape(doc.get()), D.shape(D.get_of(imp["documents.get"])))
                    if key != "AL-001 F31":
                        self.assertEqual(doc.export(), D.text_of(imp["export"]))
                    seen.add(key)
        self.assertEqual(len(seen), 14)
        self.assertIn("EM-521 F01", seen)


class TestTheConfigDirectory(unittest.TestCase):
    """A product run's md2gdoc reads and writes a config directory of the run's own, never the real one: the one
    the recorder's ledger is in, nor md2gdoc's default in the home folder."""

    @unix_only
    def test_every_product_command_ran_on_a_config_directory_of_its_own(self):
        seen = []
        real = md2gdoc.configure

        def configure(args):
            seen.append(md2gdoc.config_dir().resolve())
            real(args)

        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"), \
                patch.object(md2gdoc, "configure", configure):
            got = live.dry(Path(tmp), ["M7", "M6"])
            outside = (Path(tmp) / "config").resolve()
        self.assertEqual((got["failed"], got["alive"], got["left"]), (0, {}, []))
        self.assertGreater(len(seen), 10)
        for path in seen:
            self.assertNotEqual(path, outside)
            self.assertNotEqual(path, (Path.home() / ".config" / "md2gdoc").resolve())
            self.assertTrue(path.name == "config" and path.parent.name.startswith("md2gdoc-live-"), path)
        for name, m in got["items"]["M7"]["measurements"].items():
            for step in m["runs"][0]["steps"]:
                if "config_after" in step:
                    self.assertIn("tick:", step["config_after"]["text"], name)

    @unix_only
    def test_a_run_whose_config_directory_is_the_real_one_is_refused(self):
        for real in (lambda tmp: Path.home() / ".config" / "md2gdoc", lambda tmp: Path(tmp) / "config"):
            with tempfile.TemporaryDirectory() as tmp:
                env, folder, wait, gap, quiet = _isolated(tmp)
                with env, folder, wait, gap, quiet:
                    rec = live.FakeRecorder()
                    rec.item, rec.stage, rec.limit = "M7", 2, 10
                    made = live.Run.__init__

                    def at_real(self, *args):
                        made(self, *args)
                        self.cfg = real(tmp)

                    with patch.object(live.Run, "__init__", at_real), \
                            patch.object(md2gdoc, "main", side_effect=AssertionError("md2gdoc was run")):
                        with self.assertRaises(live.ConfigGuard):
                            live.record(rec, ["M7"], False)
                    self.assertEqual((live.alive(), rec.named()), ({}, []))


if __name__ == "__main__":
    unittest.main()


class TheVerdictsReadings(unittest.TestCase):
    """The gate's review of step 3: the export's escapes read through, a real backslash never; every run's verdict,
    not run A's alone; a header row and the number format of a list the batch did not make kept in the comparison."""

    def setUp(self):
        self.tdm = live._model()

    def _state(self, md: str) -> dict:
        d = self.tdm.Doc.parse(md, exact=False)
        return {"documents.get": d.get(), "export": {"text": d.export()}}

    def test_a_real_backslash_lost_is_no_escape(self):
        before = self._state("P.\n\nAlpha \\\\ beta.\n")  # the words `Alpha \ beta.`, the export `\\`
        start = next(el["startIndex"] for el in before["documents.get"]["body"]["content"][1:] if "paragraph" in el
                     and "Alpha" in json.dumps(el))
        reqs = [{"insertText": {"location": {"index": start}, "text": "New "}}]
        d = self.tdm.Doc.of(before["documents.get"], before["export"]["text"])
        d.apply(reqs)
        model = d.export()
        step = {"requests": reqs, "after": {"export": {"text": model.replace("\\\\", "")}}}  # the backslash lost
        self.assertIn("\\\\", model)
        self.assertFalse(live._escapes_only(step, before))
        step["after"]["export"]["text"] = model.replace("Alpha", "Alpha\\.", 1).replace("Alpha\\.", "Alpha", 1) \
            .replace("P.", "P\\.", 1)  # only an escape the export adds
        self.assertTrue(live._escapes_only(step, before))
        self.assertEqual(live._unescaped("a\\-b \\\\ c"), "a-b \\ c")

    def test_every_run_is_read(self):
        m = {"runs": [{"run": "A"}, {"run": "B"}], "model": {}}
        said = {"A": ["`x`: as the model"], "B": ["`x`: differs: the export"]}
        with patch.object(live, "_run_verdicts", lambda run, model: said[run["run"]]):
            got = live.verdicts(m)
        self.assertEqual(len(got), 1)
        self.assertIn("run B: `x`: differs", got[0])
        self.assertFalse(got[0].endswith("as the model"))
        with patch.object(live, "_run_verdicts", lambda run, model: said["A"]):
            self.assertEqual(live.verdicts(m), said["A"])

    def test_a_header_row_and_a_list_the_batch_did_not_make_are_compared(self):
        before = self._state("P.\n\n| a | b |\n| --- | --- |\n| c | d |\n\n1. one\n2. two\n")["documents.get"]
        ours, google = json.loads(json.dumps(before)), json.loads(json.dumps(before))
        row = live._tables(google)[0]["tableRows"][1]
        row["tableRowStyle"] = {"tableHeader": True}  # Google's second header row, which the model does not give
        live._unmodelled(before, ours, google)
        self.assertEqual(live._tables(google)[0]["tableRows"][1]["tableRowStyle"], {"tableHeader": True})
        self.assertNotEqual(live.gdoc_differences(ours, google), [])
        ours, google = json.loads(json.dumps(before)), json.loads(json.dumps(before))
        list_id = next(iter(google["lists"]))  # a list the batch did not make: its number format compared
        level = google["lists"][list_id]["listProperties"]["nestingLevels"][0]
        level["glyphFormat"] = "%0)"
        for lv in ours["lists"][list_id]["listProperties"]["nestingLevels"]:
            lv.pop("glyphFormat", None)
        live._unmodelled(before, ours, google)
        self.assertEqual(google["lists"][list_id]["listProperties"]["nestingLevels"][0].get("glyphFormat"), "%0)")


class TestStage9(unittest.TestCase):
    """PT-059's live run, stage 9, before it is sent: its items within the plan's caps, and every step on the model as
    planned, every shape it sends that SHAPES does not hold one of tests/test_writer.py's HEADING_LABEL_SHAPES."""

    CAPS = {"gdocs": 24, "calls": 1500}  # the plan's caps, given to `run --gdocs --calls`

    def test_its_items_fit_the_caps(self):
        """N1a, N1b, N1c and N2, each measurement on two gdocs; under 24 gdocs with one measurement made again and the
        third runs where two differ, and under the cap of calls by `estimate`, a trash and its check for each gdoc,
        with room for N1b made again. Each `GDOC_LEVEL` 2 for its syncs, `init` its setup, N2's at level 0, the read
        after it waiting for the label's first words; the guard of `proven` lifted for HEADING_LABEL_SHAPES alone, but
        for N2's image, which has no model answer."""
        import test_writer as W  # noqa: PLC0415
        stage9 = [item for item, spec in live.ITEMS.items() if spec["stage"] == 9]
        self.assertEqual(stage9, ["N1a", "N1b", "N1c", "N2"])
        docs = calls = most = 0
        for item in stage9:
            self.assertEqual(sum(len(live.runs_of(m)) for m in PLANNED[item]), live.ITEMS[item]["docs"], item)
            for m in PLANNED[item]:
                with self.subTest(measurement=m["name"]):
                    self.assertEqual((m["setup"], m["gdoc_level"], m["init_level"]),
                                     ("init_b", 2, 0 if item == "N2" else 2))
                    # the image's gdoc has no model answer: nothing beyond SHAPES let through there
                    self.assertEqual({tuple(x) for x in m["allow"]},
                                     set() if "image" in m["name"] else set(W.HEADING_LABEL_SHAPES))
                    self.assertEqual(m["seen"], live.N_SEEN)  # what Google exports of either label, not the md's end
                    self.assertEqual(m["steps"][-1]["expect"], "quiet")
                docs += len(live.runs_of(m))
                cost = live.estimate(m) + 2 * len(live.runs_of(m))
                calls, most = calls + cost, max(most, cost)
        self.assertEqual(docs, 20)
        self.assertLessEqual(docs + 2 + 2, min(self.CAPS["gdocs"], live.STAGE_MOST[9]))  # one made again, a third
        self.assertLessEqual(calls + most + 3 * self.CAPS["gdocs"], self.CAPS["calls"])

    def test_google_gave_the_model_s_answer(self):
        """The sixth live run, run against Google (2026-12-28, at 015aaf6): both runs agree; every step's verdict `as
        the model` but the import, which differs from the model's only by the footer's address, a bare line Google
        makes a link (as K4's); every sync planned to write exit 0 with one batch, every quiet one quiet; the five
        shapes of HEADING_LABEL_SHAPES each sent and applied in both runs. N2's image, which has no model answer and
        no shape beyond SHAPES let through, refused at both its syncs as release 0.2.0 refuses an edit of a gdoc whose
        image is its last block right above the footer (its units not read as the export's), nothing written, the quiet
        sync quiet."""
        import test_writer as W  # noqa: PLC0415
        sent = collections.Counter()
        for item in ("N1a", "N1b", "N1c", "N2"):
            for m in PLANNED[item]:
                stored = STORED[item]["measurements"][m["name"]]
                with self.subTest(measurement=m["name"]):
                    self.assertTrue(stored["agree"])
                    self.assertEqual(STORED[item]["unfinished"], {})
                    said = live.verdicts(stored)
                    image = "image" in m["name"]
                    if not image:
                        self.assertEqual(said[0], "the import: differs: another gdoc and another export")
                        self.assertTrue(all(line.endswith("as the model") for line in said[1:]), said)
                    for run in stored["runs"]:
                        before = run["before"]
                        for planned, step in zip(m["steps"], run["steps"], strict=True):
                            cmd = step["command"]
                            if planned.get("expect") == "quiet":
                                self.assertTrue(step["quiet"], step["step"])
                                continue
                            batches = [s for s in cmd["sent"] if s["call"] == "batch_update"]
                            if image:
                                self.assertEqual((cmd["exit"], batches), (3, []), step["step"])
                                self.assertIn("do not read as its export's units", cmd["stderr"]["text"])
                                continue
                            self.assertEqual((cmd["exit"], len(batches), "reply" in batches[0]), (0, 1, True))
                            for x in set(md2gdoc.request_shapes(before["documents.get"],
                                                                batches[0]["args"]["requests"])):
                                if x in W.HEADING_LABEL_SHAPES:
                                    sent[x, run["run"]] += 1
                            before = step["after"]
        self.assertEqual({k for k, _ in sent}, set(W.HEADING_LABEL_SHAPES))
        self.assertEqual({r for _, r in sent}, {"A", "B"})
        self.assertTrue(all(sent[k, "A"] == sent[k, "B"] for k in W.HEADING_LABEL_SHAPES))

    @unix_only
    def test_on_the_model_every_step_is_as_planned(self):
        """The dry run of stage 9 on the model of a gdoc (`live.dry`): every sync exit 0 by requests, the gdoc's label
        the heading after it (after a code block, the old label until a write with the label no longer under it), the
        last sync quiet, the runs agree; each shape a step sends in SHAPES, HEADING_LABEL_SHAPES among them since the
        run, and each of those sent by some step; N2's image, which the model makes no gdoc of, is said so and
        measured on Google alone."""
        import test_writer as W  # noqa: PLC0415
        with tempfile.TemporaryDirectory() as tmp:
            got = live.dry(Path(tmp), ["N1a", "N1b", "N1c", "N2"])
        self.assertEqual((got["failed"], len(got["alive"]), got["left"]), (0, 0, []))
        sent = set()
        for item, rec in got["items"].items():
            for name, m in rec["measurements"].items():
                with self.subTest(measurement=name):
                    self.assertTrue(m["agree"])
                    if "image" in name:
                        self.assertEqual(live.verdicts(m)[0], "not modelled: the model's import makes no gdoc of the "
                                                              "file")
                        continue
                    run = m["runs"][0]
                    self.assertEqual(run["init"]["exit"], 0)
                    before = run["before"]
                    for planned, step in zip(PLANNED[item][[x["name"] for x in PLANNED[item]].index(name)]["steps"],
                                             run["steps"], strict=True):
                        cmd = step["command"]
                        if planned.get("expect") == "quiet":
                            self.assertTrue(step["quiet"], step["step"])
                            continue
                        self.assertEqual((cmd["exit"], live.way_of(cmd)[0]), (0, "requests"), step["step"])
                        for b in (s for s in cmd["sent"] if s["call"] == "batch_update" and "reply" in s):
                            shapes = set(md2gdoc.request_shapes(before["documents.get"], b["args"]["requests"]))
                            self.assertTrue(all(md2gdoc.proven(x) for x in shapes), step["step"])
                            sent |= shapes & set(W.HEADING_LABEL_SHAPES)
                        before = step["after"]
                        footer = md2gdoc.split_footer(before["export"]["text"])[1]
                        old = name.endswith("after a code block") and step["step"] != "a word changed again"
                        self.assertEqual(getattr(footer, "level", None), 0 if old else 2, step["step"])
                    self.assertTrue(all(line.endswith("as the model") for line in live.verdicts(m)), live.verdicts(m))
        self.assertEqual(sent, set(W.HEADING_LABEL_SHAPES))
