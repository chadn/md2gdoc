"""The live measurement of release B, checked with no network (PT-066, plan step 3).

Every file under tests/roundtrip/live/ parses and is whole; the two runs of each measurement agree, or the file says
they do not and where; nothing in the folder reads as an id or an address; the README is written again from the
files. The recorder itself is run against pilot.py's fake of Google, which proves its code paths run, that it trashes
what it creates and that its ledger refuses a Doc past its ceiling or its stage's limit, and nothing about Google."""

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
from test_pilot import ID_SHAPES  # noqa: E402

FOLDER = live.LIVE_DIR  # the tree's folder, or the one MD2GDOC_ROUNDTRIP_LIVE names, for a planted copy
ITEMS = {item: live.load_item(item) for item in live.ITEMS}
PLANNED = {item: live.measurements(item) for item in live.ITEMS}
STORED = {item: rec for item, rec in ITEMS.items() if rec is not None}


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

    def test_a_dry_run_creates_and_trashes(self):
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"):
            got = live.dry(Path(tmp))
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

    def test_two_runs_compare_comments_sorted_from_stage_3(self):
        a = {"run": "A", "steps": [{"comments": [{"content": "one"}, {"content": "two"}]}]}
        b = {"run": "B", "steps": [{"comments": [{"content": "two"}, {"content": "one"}]}]}
        self.assertNotEqual(live._bare(a), live._bare(b))
        self.assertEqual(live._bare(a, True), live._bare(b, True))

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

    def test_every_first_step_plans_on_google_s_recorded_import(self):
        """The plans run on the Doc Google's import made of each case (the record's raw layer), as the live run
        meets it; the fake's Doc is no Google Doc, so there md2gdoc's plan_b finds no place."""
        for item, ms in PLANNED.items():
            for m in ms:
                if not m["case"] or not m["steps"] or m.get("kind") == "product":
                    continue
                with self.subTest(measurement=m["name"]):
                    imp = rt.load_record(m["case"], share=True)["raw"]["observed"]["import"]
                    d = pilot.Doc(imp["documents.get"])
                    live.CURRENT["export"] = imp["export"]["text"]
                    try:
                        self.assertTrue(m["steps"][0]["plan"](d, d))
                    finally:
                        live.CURRENT["export"] = None


class TestTheConfigDirectory(unittest.TestCase):
    """A product run's md2gdoc reads and writes a config directory of the run's own, never the real one: the one
    the recorder's ledger is in, nor md2gdoc's default in the home folder."""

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
