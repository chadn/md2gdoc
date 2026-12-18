"""tests/roundtrip/replay.py, the real-edit replay (PT-066, "The plan of 2026-12-15", step 2): this repository's md
files from their git history up to a fixed commit, each commit's change as one sync on the model of a gdoc, counted
as md2gdoc is built (`Count`); with MD2GDOC_ROUNDTRIP_ALL every mode and the edits alone too. `TheRule`: PD-006's looser
rule of 2026-12-15, rejected 2026-12-17 (md2gdoc's `proven()` with PROOF_RULE "looser"), read by the replay from
md2gdoc, held to its definition on shapes made by hand.
`Parts`: what the replay prints of a file outside the repository, why the model builds no gdoc of a file, and a commit
not in the clone."""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")) if p not in sys.path]

import md2gdoc  # noqa: E402
import replay as R  # noqa: E402
import test_docmodel as D  # noqa: E402

EVERYTHING = bool(os.environ.get("MD2GDOC_ROUNDTRIP_ALL"))
UPDATE = ("run `python3 tests/roundtrip/replay.py{}`, check that each move is the change's, and set {} in "
          "tests/roundtrip/replay.py to what it prints")


def own() -> list[dict]:
    srcs = [s for s in R.sources() if not s["outside"]]
    for s in srcs:
        if why := R.missing(s):
            raise unittest.SkipTest(f"{s['file']}: {why}")
    return srcs


class Count(unittest.TestCase):
    def test_this_repository_s_files_whole_commits_as_built(self):
        """Each commit of OWN up to PIN as one sync, md2gdoc as it is: about 20 seconds on ten processes."""
        got = R.totals(R.run("built", "whole", own()))
        self.assertEqual(got, R.BUILT, UPDATE.format(" --mode built --unit whole", "BUILT"))

    @unittest.skipUnless(EVERYTHING, "minutes: every mode, whole commits and edits alone; with MD2GDOC_ROUNDTRIP_ALL")
    def test_every_mode(self):
        srcs, seen = own(), R.seen_otherwise()
        got = {f"{mode} {unit}": R.totals(R.run(mode, unit, srcs, seen=seen))
               for mode in R.MODES for unit in ("whole", "edits")}
        self.assertEqual(got, R.ALL, UPDATE.format("", "ALL"))
        self.assertEqual(md2gdoc.proven.__name__, "proven")


class TheRule(unittest.TestCase):
    """`ProposedRule`, which reads md2gdoc's rule, on shapes made by hand next to those of SHAPES; with no shape seen
    otherwise but where a test gives one."""

    rule = R.ProposedRule(frozenset())

    def sent(self, shape: tuple, rule=None) -> bool:
        self.assertFalse(md2gdoc.proven_strictly(shape), shape)  # each shape here is one SHAPES does not hold
        return (rule or self.rule)(shape)

    def test_it_is_md2gdoc_s_own(self):
        """With PROOF_RULE "looser" (PD-006's rule, rejected 2026-12-17), the writer's `proven()` is that rule, with
        md2gdoc's SEEN_OTHERWISE, and the replay's mode `rule` reads it; with "strict", in force, it is
        `proven_strictly`, and the looser rule's first shape here is not sent."""
        rule = R.ProposedRule()
        first = ("insertText", "\nw", "para", "inside", "styled", "link", "")
        self.assertEqual(md2gdoc.PROOF_RULE, "strict")
        self.assertFalse(md2gdoc.proven(first))
        with mock.patch.object(md2gdoc, "PROOF_RULE", "looser"):
            for shape in (first, ("deleteTableRow", "", "body row", "", "", "edge", ""),
                          *sorted(md2gdoc.SEEN_OTHERWISE)[:20], *sorted(md2gdoc.SHAPES)[:20]):
                self.assertEqual(md2gdoc.proven(shape), rule(shape), shape)
                self.assertEqual(md2gdoc.proven(shape), not md2gdoc.refused_by_rule(shape), shape)
            for shape in md2gdoc.SEEN_OTHERWISE - md2gdoc.SHAPES:  # what Google did otherwise is sent in no place,
                self.assertFalse(md2gdoc.proven(shape), shape)  # but where SHAPES proves it, as before the rule
        for shape in sorted(md2gdoc.SHAPES)[:40]:
            self.assertEqual(md2gdoc.proven(shape), md2gdoc.proven_strictly(shape), shape)

    def test_a_shape_proven_today_is_sent(self):
        for shape in sorted(md2gdoc.SHAPES):
            if shape[0] != "createParagraphBullets" or shape[2] not in R.ITEMS:
                self.assertTrue(self.rule(shape), shape)

    def test_an_insert_in_another_place(self):
        """Its newlines and words, its kind of paragraph, and each class by INSERT_CLASSES: wherever it is."""
        self.assertIn(("insertText", "\nw", "para", "end", "plain", "edge", ""), md2gdoc.SHAPES)
        self.assertTrue(self.sent(("insertText", "\nw", "para", "inside", "styled", "link", "")))
        self.assertIn(("para", "letter"), md2gdoc.INSERT_CLASSES)
        self.assertTrue(self.sent(("insertText", "\nw letter", "para", "inside", "styled", "link", "")))
        self.assertNotIn(("para", "symbol"), md2gdoc.INSERT_CLASSES)
        self.assertFalse(self.sent(("insertText", "\nw symbol", "para", "inside", "styled", "link", "")))
        self.assertFalse(self.sent(("insertText", "w\nw", "para", "inside", "link", "mark", "")))

    def test_a_range_beside_other_characters_but_of_its_own_extent(self):
        self.assertIn(("deleteContentRange", "", "para", "part", "edge", "plain", "plain"), md2gdoc.SHAPES)
        self.assertTrue(self.sent(("deleteContentRange", "", "para", "part", "styled", "link", "plain")))
        self.assertFalse(self.sent(("deleteContentRange", "", "cell", "text", "edge", "edge", "symbol")))  # field 7
        self.assertTrue(self.sent(("updateTextStyle", "link on", "cell", "part", "edge", "edge", "plain")))
        whole = ("updateTextStyle", "link on", "heading", "text", "edge", "edge", "plain")  # all of a heading's
        self.assertEqual(self.rule.why(whole), "proven with another extent alone")
        self.assertFalse(self.sent(whole))

    def test_bullets_beside_an_item_or_over_one(self):
        """A `createParagraphBullets` beside a list item only in a proven shape, place and all; over one never, the
        shape proven or not."""
        self.assertIn(("createParagraphBullets", "BULLET_ARROW_DIAMOND_DISC", "para", "text", "edge", "empty", ""),
                      md2gdoc.SHAPES)
        self.assertTrue(self.sent(("createParagraphBullets", "BULLET_ARROW_DIAMOND_DISC", "para", "text", "heading",
                                   "para", "")))
        for kind in R.ITEMS:
            self.assertFalse(self.sent(("createParagraphBullets", "BULLET_ARROW_DIAMOND_DISC", "para", "text", kind,
                                        "empty", "")))
            self.assertFalse(self.sent(("createParagraphBullets", "BULLET_ARROW_DIAMOND_DISC", "para", "text", "edge",
                                        kind, "")))
        over = ("createParagraphBullets", "BULLET_CHECKBOX", "bullet", "text", "bullet", "bullet", "")
        self.assertIn(over, md2gdoc.SHAPES)
        self.assertFalse(self.sent(over))

    def test_a_tab_a_line_break_or_a_control_character_only_where_proven(self):
        self.assertIn(("insertText", "w tab", "para", "inside", "plain", "plain", ""), md2gdoc.SHAPES)
        self.assertTrue(self.rule(("insertText", "w tab", "para", "inside", "plain", "plain", "")))
        for cls in sorted(md2gdoc.PLACED_CLASSES):
            self.assertFalse(self.sent(("insertText", f"w {cls}", "para", "start", "edge", "plain", "")))
        self.assertTrue(self.sent(("insertText", "w", "para", "start", "edge", "mark", "")))

    def test_a_table_s_row_only_where_proven(self):
        """The session's reading: a row's fields name the rows around it, so it keeps them."""
        self.assertIn(("deleteTableRow", "", "body row", "", "", "body row", ""), md2gdoc.SHAPES)
        self.assertFalse(self.sent(("deleteTableRow", "", "body row", "", "", "header row", "")))

    def test_what_google_did_otherwise_stays_refused(self):
        """A shape seen refused or done otherwise, and any that matches it in fields 1 to 3 and 7."""
        moved = ("deleteContentRange", "", "para", "part", "styled", "link", "plain")
        seen = R.ProposedRule({("deleteContentRange", "", "para", "part", "plain", "plain", "plain")})
        self.assertFalse(self.sent(moved, seen))
        self.assertTrue(self.sent(("insertText", "\nw", "para", "inside", "styled", "link", ""), seen))

    def test_the_rule_is_put_in_for_the_run_alone(self):
        kept = md2gdoc.proven
        with R.mode_on("rule"):
            self.assertIsInstance(md2gdoc.proven.base, R.ProposedRule)
            self.assertTrue(md2gdoc.proven(("insertText", "\nw", "para", "inside", "styled", "link", "")))
        self.assertIs(md2gdoc.proven, kept)
        with R.mode_on("off"):
            self.assertTrue(md2gdoc.proven(("anything",)))
        self.assertIs(md2gdoc.proven, kept)
        self.assertFalse(md2gdoc.proven(("insertText", "\nw symbol", "para", "inside", "styled", "link", "")))

    @unittest.skipUnless(EVERYTHING, "seconds: the record read; with MD2GDOC_ROUNDTRIP_ALL")
    def test_the_shapes_seen_otherwise(self):
        """LK-001 raw D27's link put on beside a link, which Google gave the other words too, is among them."""
        seen = R.seen_otherwise()
        self.assertIn(("updateTextStyle", "link on", "para", "part", "plain", "link", "link"), seen)
        self.assertFalse(R.ProposedRule(seen)(("updateTextStyle", "link on", "para", "part", "edge", "plain", "link")))


class Peel(unittest.TestCase):
    """The peel on one edit with nothing proven, and the step 3 list on sets made by hand."""

    BEFORE = "Para one.\n\nAlpha beta gamma.\n\nPara end.\n"
    JOB = (0, "c" * 40, BEFORE, BEFORE.replace("beta", "delta"))

    def test_an_edit_peeled_to_the_shapes_it_needs(self):
        def never(shape):
            return False
        got, _, facts = R.peel_one(self.JOB, never)
        self.assertIn(got, R.WRITTEN)
        needs = [tuple(x) for x in facts["needs"]]
        self.assertTrue(needs)
        self.assertTrue(all(md2gdoc.proven(x) for x in needs))  # each one the writer sends today
        kept = md2gdoc.proven
        md2gdoc.proven = R.Gate(never, needs)
        try:
            self.assertIn(R.outcome(*self.JOB[2:])[0], R.WRITTEN)
            md2gdoc.proven = R.Gate(never)
            refused, why, first = R.outcome(*self.JOB[2:])
        finally:
            md2gdoc.proven = kept
        self.assertEqual(refused, "refused")
        self.assertIn("in place: not proven", why)
        self.assertEqual(first["in place"][1], "not proven")
        self.assertEqual(R.peel_one(self.JOB, kept)[2]["needs"], [])  # written at once as md2gdoc is
        stopped = R.peel_one(self.JOB, never, {needs[0]})  # a shape Google was seen to do otherwise is not peeled
        self.assertEqual((stopped[0], stopped[2]["needs"]), ("refused", []))

    def test_the_step_3_list(self):
        def row(needs, end="in place", why=""):
            return (0, "c", end, why, {"needs": [[x] for x in needs]})
        rows = [row("a"), row("ab"), row("cd"), row("cd"), row(""), row("e", "refused", "a ticked box"),
                row("f", "format lost", "other")]
        got = R.step3(rows)
        self.assertEqual([(st["shapes"], st["frees"], st["freed"]) for st in got["steps"]],
                         [([["a"]], 1, 1), ([["b"]], 1, 2), ([["c"], ["d"]], 2, 4)])
        self.assertEqual(got["ends"], {"freed": 4, "written at once": 1, "refused after shapes": 1,
                                       "format lost after shapes": 1})
        self.assertEqual(got["refused"], {"a ticked box, after shapes: 1": 1})


class Parts(unittest.TestCase):
    def test_a_file_outside_the_repository_is_told_by_totals_alone(self):
        srcs = [{"file": "README.md", "outside": False}, {"file": "secret/name.md", "outside": True}]
        rows = [(0, "a" * 40, "in place", ""), (1, "b" * 40, "refused", "a nested list"),
                (1, "c" * 40, "not modelled", "an image")]
        said = "\n".join(R.report("built", "whole", srcs, rows))
        self.assertIn("files outside the repository, whole: 2", said)
        for word in ("secret", "name.md", "bbbb", "cccc"):
            self.assertNotIn(word, said)

    def test_what_the_model_does_not_build(self):
        for text, why in (("<!-- a note -->\n\nA line.\n", "an HTML comment"),
                          ("<div>\nA div.\n</div>\n\nA line.\n", "HTML"),
                          ("- an item line\n\n  <div>x</div>\n", "HTML inside a list item"),
                          ("A ![pic](https://x.com/a.png) line.\n", "an image"),
                          ("- an item\n\n  its second paragraph\n", "a paragraph inside a list item")):
            self.assertIsNone(D.Doc.parse(text, exact=False), text)
            self.assertEqual(R.unbuilt(text), why, text)
            self.assertEqual(R.outcome(text, text.replace("line", "row")), ("not modelled", why, {}))

    def test_a_commit_not_in_the_clone(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "files.json"
            path.write_text(json.dumps([{"repo": str(ROOT), "file": "README.md", "last": "0" * 40}]))
            old = os.environ.get(R.ENV)
            os.environ[R.ENV] = str(path)
            try:
                outside = [s for s in R.sources() if s["outside"]]
            finally:
                os.environ.pop(R.ENV) if old is None else os.environ.__setitem__(R.ENV, old)
        self.assertEqual(R.missing(outside[0]), "its last commit is not in the clone: a pin holds only while its "
                                                "commit is reachable")
        self.assertEqual(R.missing({**outside[0], "repo": tmp}), "its checkout is not here")


if __name__ == "__main__":
    unittest.main()
