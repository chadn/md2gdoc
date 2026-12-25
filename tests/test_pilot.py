"""The write-side pilot recording, checked with no network (PT-066, plan step 3, part 1).

Every file under tests/roundtrip/pilot/ parses and is whole; the two runs of each measurement agree, or the file
says they do not and where; nothing in the tree reads as an id or an address; the inputs are the bytes cases.py
holds; and the README is written again from the files, so each of its sentences that names a number or quotes a
string of Google's is computed again here. The recorder itself is run against its fake, which proves that its
code paths run and that it trashes what it creates, and nothing about Google."""

import json
import os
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
import cases  # noqa: E402
import pilot  # noqa: E402
import record as rt  # noqa: E402

FOLDER = pilot.PILOT_DIR  # the tree's folder, or the one MD2GDOC_ROUNDTRIP_PILOT names, for a planted copy
ROWS = {row: pilot.load_row(row) for row in sorted(pilot.ROWS)}
PLANNED = {row: pilot.measurements(row) for row in sorted(pilot.ROWS)}
# what Google's ids look like wherever they stand, beyond the recorder's own leak check
ID_SHAPES = (re.compile(r"\bkix\.[a-z0-9]{6,}"), re.compile(r"\bh\.[a-z0-9]{8,}"),
             re.compile(r"[\w.+-]+@(?!example\.(?:com|org|net)\b)[\w-]+\.[A-Za-z]{2,}"),
             re.compile(r"docs\.google\.com/document/d/(?!0+\b)"), re.compile(r"\b1[A-Za-z0-9_-]{43}\b"),
             re.compile(r"(?i)\bchad\b|norwood"))
# The round-trip recorders run on Unix alone: record.py locks its ledger with fcntl and stops on SIGHUP, neither of
# which Windows has, and record.py does not change but with the record made again (tests/test_roundtrip.py,
# RECORD_PY_AFTER_THE_CAP). A test that runs those parts is skipped where they are missing.
try:
    import fcntl  # noqa: F401
    import signal
    UNIX = hasattr(signal, "SIGHUP")
except ImportError:
    UNIX = False
unix_only = unittest.skipUnless(UNIX, "the round-trip recorder runs on Unix only: record.py locks its ledger with "
                                      "fcntl and stops on SIGHUP, which this system has not (Windows)")


class TestPilotFiles(unittest.TestCase):
    def test_every_row_has_its_file_and_every_measurement_is_in_it(self):
        for row, rec in ROWS.items():
            with self.subTest(row=row):
                self.assertIsNotNone(rec, f"row {row} has no file")
                self.assertEqual((rec["format"], rec["row"]), (pilot.FORMAT, row))
                self.assertEqual(rec["pd005"], {k: pilot.ROWS[row][k] for k in ("sent", "on", "read", "decides")})
                want = [m["name"] for m in PLANNED[row]]
                self.assertEqual(sorted(want), sorted(list(rec["measurements"]) + list(rec["unfinished"])))

    def test_every_run_is_whole(self):
        for row, rec in ROWS.items():
            planned = {m["name"]: m for m in PLANNED[row]}
            for name, m in rec["measurements"].items():
                with self.subTest(row=row, measurement=name):
                    self.assertEqual([r["run"] for r in m["runs"]], list(pilot.RUNS))
                    self.assertEqual(m["planned"], [{"step": s["name"], "what": s["what"], "kind": s["kind"]}
                                                    for s in planned[name]["steps"]])
                    for run in m["runs"]:
                        self.assertEqual(run["route"], "files.create")
                        self.assertTrue(rt.is_text(run["before"]["export"]))
                        self.assertIn("body", run["before"]["documents.get"])
                        self.assertEqual([s["step"] for s in run["steps"]], [s["name"] for s in planned[name]["steps"]])
                        for step in run["steps"]:
                            if "no_place" in step:
                                continue
                            self.assertTrue(rt.is_text(step["after"]["export"]), step["step"])
                            self.assertIn("body", step["after"]["documents.get"])
                            if step["kind"] in ("batch", "stale", "overtaken"):
                                self.assertTrue(step["requests"])
                                self.assertEqual(("reply" in step) + ("error" in step), 1, step["step"])
                            if "error" in step:
                                self.assertIsInstance(step["error"]["status"], int)
                                self.assertTrue(step["error"]["message"])

    def test_the_inputs_are_the_bytes_of_the_cases(self):
        for row, rec in ROWS.items():
            for name, m in rec["measurements"].items():
                with self.subTest(row=row, measurement=name):
                    if m["input_from"].startswith("cases.py"):
                        self.assertEqual(m["input"]["text"], cases.BY_ID[m["case"]]["markdown"])
                        self.assertEqual(m["input_from"], f"cases.py, {m['case']}")
                    else:
                        self.assertIn(m["input"]["text"], (pilot.ONE_WORD, pilot.TWO_WORD))
                        self.assertEqual(m["input_from"], pilot.OWN)

    def test_the_two_runs_agree_or_the_file_says_where_they_do_not(self):
        for row, rec in ROWS.items():
            for name, m in rec["measurements"].items():
                with self.subTest(row=row, measurement=name):
                    a, b = (rt.compared({k: v for k, v in r.items() if k != "run"}) for r in m["runs"])
                    differ = rt.differences(a, b)
                    self.assertEqual(m["agree"], not differ)
                    self.assertEqual(m["agree"], a == b)
                    self.assertEqual(m["differences"], differ[:40])
                    if not m["agree"]:
                        self.assertTrue(m["differences"])

    def test_nothing_reads_as_an_id_or_an_address(self):
        files = sorted(FOLDER.glob("*"))
        self.assertTrue(files)
        for path in files:
            with self.subTest(file=path.name):
                text = path.read_text(encoding="utf-8")
                if path.suffix == ".json":
                    self.assertEqual(rt.leaks(json.loads(text)), [])
                for shape in ID_SHAPES:
                    self.assertIsNone(shape.search(text), f"{path.name}: {shape.pattern}")
                self.assertNotIn("/Users/", text)
        for row, rec in ROWS.items():
            self.assertEqual(rt.leaks(rec), [], f"row {row}, every pointer followed")

    def test_the_count_of_docs_is_under_the_limit_and_none_is_left(self):
        status = json.loads((FOLDER / pilot.STATUS_FILE).read_text(encoding="utf-8"))
        self.assertEqual(status["docs_limit"], pilot.DOCS_LIMIT)
        self.assertLessEqual(status["docs_created"], pilot.DOCS_LIMIT)
        self.assertEqual(sum(status["docs_by_row"].values()), status["docs_created"])
        self.assertEqual(status["docs_left_by_name_at_the_end"], [])
        self.assertEqual(status["docs_not_trashed_by_this_script"], 0)
        stored = sum(len(m["runs"]) for rec in ROWS.values() for m in rec["measurements"].values())
        self.assertLessEqual(stored, status["docs_created"])

    def test_the_readme_is_the_files_read_again(self):
        self.assertEqual((FOLDER / "README.md").read_text(encoding="utf-8"), pilot.readme_text(),
                         "tests/roundtrip/pilot/README.md is stale: python3 tests/roundtrip/pilot.py readme")

    def test_the_readme_keeps_the_rules_of_the_repository(self):
        text = (FOLDER / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("\u2014", text)
        fenced = False
        for n, line in enumerate(text.split("\n"), 1):
            fenced ^= line.lstrip().startswith("```")
            if not fenced and not line.startswith("|"):
                self.assertLessEqual(len(line), 120, f"line {n}")


class TestPilotRecorder(unittest.TestCase):
    """The recorder against its fake: the code paths, the count of Docs and the trash. Nothing here is Google's."""

    @unix_only
    def test_a_dry_run_takes_every_step_and_leaves_no_doc(self):
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"):
            got = pilot.dry(Path(tmp))
        self.assertEqual((got["failed"], got["alive"], got["left"]), (0, {}, []))
        self.assertEqual(got["created"], 2 * sum(len(ms) for ms in PLANNED.values()))
        self.assertEqual(got["status"]["docs_created"], got["created"])
        for row, rec in got["rows"].items():
            self.assertEqual(list(rec["measurements"]), [m["name"] for m in PLANNED[row]])
            self.assertEqual(rt.leaks(rec), [])
            for m in rec["measurements"].values():
                self.assertTrue(m["agree"], m["differences"])

    def test_the_whole_pilot_fits_the_limit(self):
        self.assertLessEqual(2 * sum(len(ms) for ms in PLANNED.values()), pilot.DOCS_LIMIT)

    @unix_only
    def test_at_the_limit_no_doc_is_created_and_what_was_created_is_trashed(self):
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"), patch.object(pilot, "DOCS_LIMIT", 5):
            with patch.dict("os.environ", {"MD2GDOC_CONFIG_DIR": str(Path(tmp) / "config")}), \
                    patch.object(pilot, "PILOT_DIR", Path(tmp) / "pilot"), patch.object(pilot, "LATER", 0), \
                    patch.object(rt, "GAP", 0):
                live = pilot.FakeLive()
                with self.assertRaises(rt.Stop):
                    pilot.record(live, [1], None, False)
                self.assertEqual(pilot.docs_counted()["created"], 4)  # a fifth alone would be half a measurement
                self.assertEqual(pilot.alive(), {})
                self.assertEqual(live.named(), [])
                live.row = 1
                live.create("one more", "Para after the block.\n")
                with self.assertRaises(rt.Stop):
                    live.create("past the limit", "Para after the block.\n")
                self.assertEqual(pilot.docs_counted()["created"], 5)

    @unix_only
    def test_a_run_that_dies_trashes_its_doc(self):
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"):
            with patch.dict("os.environ", {"MD2GDOC_CONFIG_DIR": str(Path(tmp) / "config")}), \
                    patch.object(pilot, "PILOT_DIR", Path(tmp) / "pilot"), patch.object(rt, "GAP", 0):
                live = pilot.FakeLive()
                live.row = 1
                with patch.object(pilot, "run_step", side_effect=rt.Stop("a signal")):
                    with self.assertRaises(rt.Stop):
                        pilot.record(live, [1], None, False)
                self.assertEqual(pilot.docs_counted()["created"], 1)
                self.assertEqual((pilot.alive(), live.named()), ({}, []))

    def test_every_command_that_calls_google_is_given_a_cap_and_the_fake_counts_nothing(self):
        """`run`, `token`, `leftover` and `sweep` take `--calls N` into record.py's ledger of calls (PT-080), and
        refuse to start without it; the fake's calls reach no Google, so no ledger of calls is written."""
        for command in ("run", "token", "leftover", "sweep"):
            with self.subTest(command=command):
                with self.assertRaises(SystemExit), patch("sys.stderr"):
                    pilot.main([command])
                name = "cmd_leftover" if command == "sweep" else f"cmd_{command}"
                with patch.object(rt, "use_calls") as use, patch.object(pilot, name, lambda args: 0):
                    self.assertEqual(pilot.main([command, "--calls", "7"]), 0)
                use.assert_called_once_with(7)
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"):
            with patch.dict("os.environ", {"MD2GDOC_CONFIG_DIR": str(Path(tmp) / "config")}):
                os.environ.pop(rt.CALLS, None)
                live = pilot.FakeLive()
                self.assertEqual(live.call("files.export", lambda: "text"), "text")
                self.assertFalse((rt.pool_dir() / rt.CALLS_LEDGER).exists())


if __name__ == "__main__":
    unittest.main()
