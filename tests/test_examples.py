"""The example page of PT-066 step 4 (tests/roundtrip/examples.py), offline.

The page is the generator's output, its intro, marks and a footer a sync appended kept as the page holds them; every
case it shows, and every edit it names, is in the round-trip record; the verdict is one of five words; a mark under
a case's old id is carried to its new one; `--check` catches a page that differs.
"""

import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for _p in (str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import examples  # noqa: E402
import record as rt  # noqa: E402

RUNS = [examples.Run(cid, eid) for cid, eid, _ in examples.CASES]
HEADING = re.compile(r"^## (CB-\d{3})-(D\d{2}) ", re.M)
VERDICT = re.compile(r"^Verdict: `([^`]*)`$", re.M)
FOOTER = ("\nRead-only Footer For Sync\n\n* md2gdoc sync last change: 2026-12-09 10:00am PST\n"
          "* `tests/test-codeblock.md`\n* https://docs.google.com/document/d/made-up/edit\n")


class Examples(unittest.TestCase):
    def test_the_page_is_the_generator_s_output(self):
        self.assertTrue(examples.PAGE.exists(), f"{examples.PAGE.name} is missing: run {examples.COMMAND}")
        self.assertEqual(examples.PAGE.read_text(encoding="utf-8"), examples.page(RUNS),
                         f"{examples.PAGE.name} is not the generator's output: run {examples.COMMAND}")

    def test_every_case_shown_is_in_the_record(self):
        text = examples.PAGE.read_text(encoding="utf-8")
        shown = HEADING.findall(text)
        self.assertEqual(shown, [(cid, eid) for cid, eid, _ in examples.CASES])
        for cid, eid in shown:
            edit = rt.load_record(cid)["raw"]["observed"]["edits"].get(eid)
            self.assertIsInstance(edit, dict, f"{cid} {eid}")
            self.assertNotIn("error", edit, f"{cid} {eid}: Google refused it")

    def test_each_case_is_the_record_s_and_the_tool_s(self):
        for run in RUNS:
            with self.subTest(run.cid + run.eid):
                rec = rt.load_record(run.cid)
                export = rec["raw"]["observed"]["edits"][run.eid]["after"]["export"]
                self.assertEqual(run.file, rec["input"]["text"])
                self.assertEqual(run.edited, export["text"] if isinstance(export, dict) else export)
                self.assertEqual([s[0] for s in run.steps], [f"md2gdoc sync {examples.FILE}"])

    def test_the_verdict_is_one_of_five_words(self):
        text = examples.PAGE.read_text(encoding="utf-8")
        words = {"as expected", "md not changed", "md unexpected", "conflict", "stopped"}
        self.assertEqual(len(VERDICT.findall(text)), len(examples.CASES))
        self.assertLessEqual(set(VERDICT.findall(text)), words)
        for (cid, eid, _), run in zip(examples.CASES, RUNS):
            verdict = examples.summary(run)
            block = text.split(f"## {cid}-{eid} ")[1].split("\n## ")[0]
            shows = "What `md2gdoc sync` printed (long lines wrapped):" in block
            self.assertEqual(shows, verdict in ("conflict", "stopped"), cid + eid)
        run = RUNS[0]  # a word changed and carried: `as expected`
        self.assertEqual(examples.summary(run), "as expected")
        for code, after, word in ((2, run.file, "conflict"), (1, run.file, "stopped"), (0, run.after, "as expected"),
                                  (0, run.file, "md not changed"), (0, run.after + "x\n", "md unexpected")):
            fake = SimpleNamespace(code=code, after=after, file=run.file, imported=run.imported, edited=run.edited,
                                   gdoc_changed=True)
            self.assertEqual(examples.summary(fake), word)
        # an edit Google's export does not show is `md not changed` here, whether or not it changed the gdoc
        for changed in (True, False):
            fake = SimpleNamespace(code=0, after=run.file, file=run.file, imported=run.imported, edited=run.imported,
                                   gdoc_changed=changed)
            self.assertEqual(examples.summary(fake), "md not changed")

    def test_the_verdict_is_the_misses_page_s(self):
        """examples.py and tests/roundtrip/misses.py judge a gdoc edit by one rule (`misses.gdoc_edit`)."""
        import misses
        for run in RUNS:
            with self.subTest(run.cid + run.eid):
                verdict = misses.gdoc_edit(run.imported, run.edited, run.file, run.after, run.code,
                                           gdoc_changed=run.gdoc_changed)["verdict"]
                self.assertEqual(examples.summary(run), verdict)

    def test_a_long_printed_line_is_wrapped_and_its_rest_indented(self):
        long = "conflict: " + "word " * 40 + "end"
        run = SimpleNamespace(steps=[("md2gdoc sync notes.md", 2, long + "\n")])
        lines = examples.printed(run).split("\n")
        self.assertTrue(all(len(line) <= 120 for line in lines))
        body = lines[2:lines.index("(exit code 2)")]
        self.assertGreater(len(body), 1)
        self.assertTrue(all(line.startswith("    ") and not line.startswith("     ") for line in body[1:]))
        self.assertEqual(" ".join(x.strip() for x in body), long)

    def test_the_page_uses_its_words(self):
        text = examples.PAGE.read_text(encoding="utf-8")
        cases = text[text.index("\n## "):]
        self.assertNotIn("Para ", cases)
        prose = [line for line in cases.split("\n") if line.startswith(("## ", "In the gdoc", "**Part", "Verdict"))]
        for word in (r"\bDoc\b", r"\bdoc\b", r"\bfile\b", r"\bmarkdown\b", "Question:", "round-trip record"):
            self.assertFalse([line for line in prose if re.search(word, line)], word)

    def test_part_3_shows_the_language_as_the_md_writes_it(self):
        self.assertEqual(examples.as_written("```py\nx\n```", "```python\nx\n```"), "```python\nx\n```")
        self.assertEqual(examples.as_written("  ```py\nx\n  ```", "```python\nx\n```"), "  ```python\nx\n  ```")
        # no partner: the counts differ, so the export stays as Google gave it
        self.assertEqual(examples.as_written("```py\nx\n```\n```\ny\n```", "```python\nx\n```"),
                         "```py\nx\n```\n```\ny\n```")
        # a language Google does not give as the md's is left
        self.assertEqual(examples.as_written("```go\nx\n```", "```python\nx\n```"), "```go\nx\n```")
        # a fence of three inside a fence of four is not a block of its own
        self.assertEqual(examples.as_written("````\n```python\nx\n```\n````", "````markdown\n```python\nx\n```\n````"),
                         "````markdown\n```python\nx\n```\n````")

    def test_intro_marks_and_a_footer_are_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.md"
            first = examples.page(RUNS, path)
            self.assertTrue(first.startswith(examples.INTRO + "## "))
            intro = "# Mine\n\nWritten by hand, kept.\n\n"
            pid = examples.page_id(*examples.CASES[0][:2])
            marked = intro + first[len(examples.INTRO):].replace(f"Mark {pid}:\n", f"Mark {pid}: change:  a long "
                                                                 "note, " + "word " * 40 + "kept whole\n")
            path.write_text(marked + FOOTER, encoding="utf-8")
            again = examples.page(RUNS, path)
            self.assertEqual(again, marked.rstrip("\n") + "\n" + FOOTER)

    def test_a_mark_over_several_lines_is_kept_whole(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.md"
            first = examples.page(RUNS, path)
            pid = examples.page_id(*examples.CASES[1][:2])
            mark = f"Mark {pid}: change: the first line\n  and a second\n  and a third"
            marked = first.replace(f"Mark {pid}:\n", mark + "\n").replace(f"Mark {pid}: ok\n", mark + "\n")
            self.assertIn(mark, marked)
            path.write_text(marked, encoding="utf-8")
            self.assertEqual(examples.page(RUNS, path), marked)

    def test_a_mark_under_the_old_id_goes_to_the_new_one_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.md"
            first = examples.page(RUNS, path)
            old = first.replace("## CB-007-D01 ", "## CB-007 ").replace("Mark CB-007-D01:\n", "Mark CB-007: ok\n")
            old = old.replace("Mark CB-001-D01:\n", "Mark CB-001: change: x\n")
            path.write_text(old, encoding="utf-8")
            again = examples.page(RUNS, path)
            self.assertIn("Mark CB-007-D01: ok\n", again)
            self.assertIn("Mark CB-001-D01: change: x\n", again)
            self.assertIn("Mark CB-001-D03:\n", again)  # the first case of CB-001 takes it, the second does not
            self.assertNotIn("Mark CB-007:", again)
            self.assertEqual(again.count(" ok\n"), 1)
            path.write_text(again, encoding="utf-8")
            self.assertEqual(examples.page(RUNS, path), again)

    def test_check_finds_a_page_that_differs(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.md"
            with mock.patch.object(examples, "PAGE", path), mock.patch.object(examples, "page", lambda: "x\n"):
                path.write_text("x\n", encoding="utf-8")
                with mock.patch("sys.stdout"):
                    self.assertEqual(examples.main(["--check"]), 0)
                path.write_text("y\n", encoding="utf-8")
                with mock.patch("sys.stdout"):
                    self.assertEqual(examples.main(["--check"]), 1)
                self.assertEqual(path.read_text(encoding="utf-8"), "y\n")  # --check writes nothing


if __name__ == "__main__":
    unittest.main()
