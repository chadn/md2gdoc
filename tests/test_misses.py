"""tests/roundtrip/misses.py on hand-made inputs: the verdict of an edit from its facts, the two readings of "reads
as, except where the two already differed", the lines outside the edited block, and the answers the page keeps.
Nothing here runs the whole record; `python3 tests/roundtrip/misses.py` does. `TheFooter` holds the footer it puts under
a gdoc to Google's recorded imports, and runs three edits with it."""

import re
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")) if p not in sys.path]

import misses as M  # noqa: E402

PARAS = "Para before the block.\n\nAlpha line here.\n\nPara after the block.\n"


def gdoc(**f):
    base = {"exit": 0, "export_changed": True, "md_changed": True, "md_reads_as_gdoc": True, "md_same_change": True,
            "md_outside_changed": False}
    return {**base, **f}


def md(**f):
    base = {"exit": 0, "whole_replace": False, "gdoc_changed": True, "md_changed_by_sync": False,
            "gdoc_reads_as_md": True, "gdoc_same_change": True, "gdoc_outside_changed": False}
    return {**base, **f}


class Verdicts(unittest.TestCase):
    def test_a_gdoc_edit(self):
        self.assertEqual(M.judge_gdoc(gdoc()), "as expected")
        self.assertEqual(M.judge_gdoc(gdoc(md_reads_as_gdoc=False)), "as expected")  # either reading will do
        self.assertEqual(M.judge_gdoc(gdoc(md_same_change=False)), "as expected")
        self.assertEqual(M.judge_gdoc(gdoc(exit=2)), "conflict")
        self.assertEqual(M.judge_gdoc(gdoc(exit=3)), "stopped")
        self.assertEqual(M.judge_gdoc(gdoc(export_changed=False, md_changed=False)), "not seen")
        self.assertEqual(M.judge_gdoc(gdoc(export_changed=False, md_changed=False, gdoc_changed_by_edit=False)),
                         "no edit")
        self.assertEqual(M.judge_gdoc(gdoc(export_changed=False)), "md unexpected")
        self.assertEqual(M.judge_gdoc(gdoc(md_reads_as_gdoc=False, md_same_change=False)), "md unexpected")
        self.assertEqual(M.judge_gdoc(gdoc(md_outside_changed=True)), "md unexpected")

    def test_the_export_changed_and_the_md_did_not(self):
        """A page break: Google's export changed, the md did not; whatever the readings say, `md not changed`."""
        self.assertEqual(M.judge_gdoc(gdoc(md_changed=False)), "md not changed")
        self.assertEqual(M.gdoc_edit(PARAS, PARAS + "\n---\n", PARAS, PARAS, 0)["verdict"], "md not changed")

    def test_a_sync_that_leaves_the_next_one_not_quiet_is_a_miss(self):
        self.assertEqual(M.judge_gdoc(gdoc(quiet_after=False)), "md unexpected")
        self.assertEqual(M.judge_md(md(quiet_after=False)), "gdoc unexpected")
        self.assertEqual(M.judge_md(md(quiet_after=False, whole_replace=True)), "whole replace")

    def test_an_md_edit(self):
        self.assertEqual(M.judge_md(md()), "as expected")
        self.assertEqual(M.judge_md(md(whole_replace=True)), "whole replace")
        self.assertEqual(M.judge_md(md(exit=2, whole_replace=True)), "conflict")
        self.assertEqual(M.judge_md(md(exit=1)), "stopped")
        self.assertEqual(M.judge_md(md(md_changed_by_sync=True)), "gdoc unexpected")
        self.assertEqual(M.judge_md(md(gdoc_outside_changed=True)), "gdoc unexpected")
        self.assertEqual(M.judge_md(md(gdoc_reads_as_md=False, gdoc_same_change=False, gdoc_changed=False)),
                         "gdoc not changed")

    def test_a_gdoc_that_did_not_change(self):
        get = {"revisionId": "a", "body": {"content": [1]}}
        self.assertTrue(M.same_gdoc(get, {**get, "revisionId": "b"}))
        self.assertFalse(M.same_gdoc(get, {"revisionId": "a", "body": {"content": [2]}}))


class Readings(unittest.TestCase):
    def test_a_word_carried_is_the_same_change(self):
        after = PARAS.replace("Alpha", "CHANGED")
        self.assertTrue(M.same_change(PARAS, after, PARAS, after))
        self.assertIsNone(M.reads(PARAS, PARAS, after, after))

    def test_the_wrong_word_is_not(self):
        self.assertFalse(M.same_change(PARAS, PARAS.replace("Alpha", "CHANGED"), PARAS,
                                       PARAS.replace("Alpha", "OTHER")))
        self.assertIsNotNone(M.reads(PARAS, PARAS, PARAS.replace("Alpha", "CHANGED"), PARAS.replace("Alpha", "OTHER")))

    def test_what_already_differed_is_read_in_the_target_s_terms(self):
        """EM-521: Google's export escapes characters the md writes bare; a word changed in the gdoc is carried into
        the md's own line."""
        export = "Para.\n\nAn alpha sum 2*3*4 \\= 24, spaced \\*\\* not bold \\*\\* stars.\n"
        mine = "Para.\n\nAn alpha sum 2*3*4 = 24, spaced ** not bold ** stars.\n"
        self.assertTrue(M.same_change(export, export.replace("alpha", "CHANGED"), mine,
                                      mine.replace("alpha", "CHANGED")))

    def test_a_word_of_a_link_whose_address_already_differed(self):
        """LK-573: Google's export holds a link's address as `http://docs/a.md`, the md as `docs/a.md`; the word of
        the link changed in the gdoc is carried with the md's own address."""
        export = "Para.\n\n- [docs/alpha.md](http://docs/alpha.md): the guide\n"
        mine = "Para.\n\n- [docs/alpha.md](docs/alpha.md): the guide\n"
        changed = [t.replace("docs/alpha.md]", "docs/CHANGED.md]") for t in (export, mine)]
        self.assertTrue(M.same_change(export, changed[0], mine, changed[1]))
        self.assertFalse(M.same_change(export, changed[0], mine, changed[0].replace("http://", "https://")))

    def test_a_word_in_struck_text_the_md_writes_otherwise(self):
        """ST-002: the md's `~x~` is no strikethrough to md2gdoc, Google's export shows `~~x~~`."""
        export, mine = "P.\n\nA ~~alpha struck~~ word.\n", "P.\n\nA ~alpha struck~ word.\n"
        self.assertTrue(M.same_change(export, export.replace("alpha", "CHANGED"), mine,
                                      mine.replace("alpha", "CHANGED")))

    def test_a_resolved_box_the_export_shows_open(self):
        """TL-513: two items joined; the md keeps its first item's `[-]`, which Google shows as an open box."""
        export, mine = "P.\n\n- [ ] Alpha\n- [ ] Beta\n", "P.\n\n- [-] Alpha\n- [ ] Beta\n"
        self.assertTrue(M.same_change(export, "P.\n\n- [ ] AlphaBeta\n", mine, "P.\n\n- [-] AlphaBeta\n"))

    def test_a_difference_the_edit_made_is_not_excused(self):
        """LI-002: the first item of a numbered list deleted; the export numbers the rest from 1, the md keeps 2."""
        before = "P.\n\n1. Alpha\n2. Beta\n3. Gamma\n"
        self.assertFalse(M.same_change(before, "P.\n\n1. Beta\n2. Gamma\n", before, "P.\n\n2. Beta\n3. Gamma\n"))
        self.assertTrue(M.same_change(before, "P.\n\n1. Beta\n2. Gamma\n", before, "P.\n\n1. Beta\n2. Gamma\n"))

    def test_a_new_line_the_export_styles_is_not_excused(self):
        """EN-004: Google's export already bolds part of the line; the line it adds is bold there, plain in the md."""
        export, mine = "P.\n\nA a**b end.**\n", "P.\n\nA a<b end.\n"
        self.assertFalse(M.same_change(export, "P.\n\nA a**b end.**  \n**ADDED**\n", mine,
                                       "P.\n\nA a<b end.  \nADDED\n"))


class Outside(unittest.TestCase):
    def test_a_change_in_the_edited_unit_alone(self):
        self.assertFalse(M.outside(PARAS, PARAS.replace("Alpha", "CHANGED")))

    def test_bytes_changed_in_a_unit_that_reads_the_same(self):
        self.assertTrue(M.outside(PARAS, PARAS.replace("Para after the block.", "Para  after the block.")))
        self.assertTrue(M.outside(PARAS, PARAS.replace("\n", "\r\n")))  # line ends are bytes of the md

    def test_a_blank_line_added_between_two_units(self):
        self.assertTrue(M.outside(PARAS, PARAS.replace("\n\nAlpha", "\n\n\nAlpha")))

    def test_what_google_s_export_writes_by_its_own_rules(self):
        before = "Para.\n\n1. Alpha\n2. Beta\n"
        after = "Para.\n\n1. Alpha  \n2. ADDED  \n3. Beta\n"
        self.assertFalse(M.outside(before, after, export=True))
        self.assertTrue(M.outside(before, after))

    def test_a_list_numbered_as_the_gdoc_numbers_it(self):
        """G14: an item deleted in the gdoc, the md's list numbered again as Google's export numbers it: the list is
        the edited block. Numbers the export does not give, or a list Google did not number again, are lines outside
        it."""
        before = "Para.\n\n1. Alpha\n2. Beta\n3. Gamma\n"
        exports = ("Para.\n\n1. Alpha  \n2. Beta  \n3. Gamma", "Para.\n\n1. Beta  \n2. Gamma")
        self.assertFalse(M.outside(before, "Para.\n\n1. Beta\n2. Gamma\n", numbers=exports))
        self.assertTrue(M.outside(before, "Para.\n\n1. Beta\n2. Gamma\n"))  # no export, no excuse
        self.assertTrue(M.outside(before, "Para.\n\n1. Beta\n5. Gamma\n", numbers=exports))
        self.assertTrue(M.outside(before, "Para.\n\n1. Beta\n2.  Gamma\n", numbers=exports))  # more than the number

    def test_a_list_the_edit_did_not_touch_is_outside(self):
        """The gdoc edit in one list, the md's other list, `1.` on each item, numbered as the export numbers it: the
        export numbered that list the same before and after, so the md's change is outside the edit."""
        before = "1. Alpha\n1. Beta\n\nPara.\n\n- Gamma\n- Delta\n"
        after = "1. Alpha\n2. Beta\n\nPara.\n\n- Delta\n"
        exports = ("1. Alpha  \n2. Beta\n\nPara.\n\n- Gamma  \n- Delta", "1. Alpha  \n2. Beta\n\nPara.\n\n- Delta")
        self.assertTrue(M.outside(before, after, numbers=exports))

    def test_a_fence_left_open_that_gained_its_closing_line(self):
        """CB-027 D09: a paragraph added after a code block the md leaves open needs the fence closed: a line added,
        none changed. Closed with no unit added after it, it is a line outside the edit."""
        before = "Para.\n\n```python\nalpha = 1\n"
        after = "Para.\n\n```python\nalpha = 1\n```\n\nEND here.\n"
        exports = ("Para.\n\n```py\nalpha = 1\n```", "Para.\n\n```py\nalpha = 1\n```\n\nEND here.")
        self.assertFalse(M.outside(before, after, numbers=exports))
        self.assertTrue(M.outside(before, after))
        self.assertTrue(M.outside(before, after.replace("```python", "```python "), numbers=exports))  # and more
        self.assertTrue(M.outside("Para.\n\n```python\nalpha = 1\n", "Para.\n\n```python\nalpha = 1\n```\n",
                                  numbers=exports[:1] * 2))
        two = "Para.\n\n```python\nalpha = 1\n"
        self.assertTrue(M.outside("Top.\n\n" + two, "Top changed.\n\n" + two.replace("1\n", "1\n```\n"),
                                  numbers=exports))  # the unit added is before the fence, not after it

def row(case, edit, verdict, side="gdoc", kind="change a word", target="code", size=10, printed="", md_before="x\n",
        where="alpha", export_before=""):
    return {"case": case, "family": case[:2], "edit": edit, "kind": kind, "target": target, "side": side,
            "verdict": verdict, "size": size,
            "not_run": {"not run": "not run: a reason", "no edit": M.NO_EDIT}.get(verdict),
            "printed": printed, "md_before": md_before, "where": where, "export_before": export_before}


def whole(printed, case="CB-001", edit="F01"):
    return row(case, edit, "whole replace", side="md", printed="a whole replace of the Doc: " + printed)


class Groups(unittest.TestCase):
    """Each group's rule on a hand-made missed edit, and the loud failure of one that falls in none or in two."""

    CASES = {
        "M1": whole("a request no recorded case proves on the model of a Doc"),
        "M2": whole("hole W3: a table"),
        "M3": whole("hole W9: the Doc's last paragraph deleted, a range to the body's end"),
        "M4a": whole("no request writes a list's bullet or number"),
        "M4b": whole("no request writes a code block's language"),
        "M5": whole("the Doc's paragraphs do not read as its export's units"),
        "M6": whole("a rule: no literal form of it is measured there"),
        "M7": whole("a footnote (a footnote's text changed): no request of the writer writes one"),
        "G1": row("CB-001", "D28", "not seen"),
        "G2": row("TH-001", "D44", "stopped", target="document"),
        "G3": row("PA-001", "D29", "not seen", target="paragraph"),
        "G4": row("CB-016", "D20", "not seen", target="prose"),
        "G5": row("HD-001", "D10", "not seen", target="heading"),
        "G12": row("TH-001", "D42", "md not changed", target="structure"),
        "G13": row("AL-001", "D20", "md not changed", target="prose"),
        "G14": row("LI-002", "D05", "md unexpected", target="list item"),
        "G6": row("TH-001", "D41", "conflict", target="structure"),
        "G7": row("HT-001", "D03", "conflict", target="HTML block"),
        "G8": row("HD-001", "D31", "conflict", target="heading"),
        "G9": row("CB-505", "D01", "conflict"),
        "G10": row("LE-536", "D01", "md unexpected", md_before="a\r\nb\nc\n"),
        "G11": row("ST-002", "D01", "md unexpected", md_before="a\r\nb\r\n"),
    }

    def test_each_rule(self):
        self.assertEqual(set(self.CASES), set(M.GROUP_IDS))
        for gid, r in self.CASES.items():
            with self.subTest(gid):
                self.assertEqual(M.group_of_miss(r), gid)
        self.assertEqual(M.group_of_miss(whole("the writer is not proven for a table")), "M1")
        self.assertEqual(M.group_of_miss(row("CB-316", "D03", "md unexpected", md_before="a\rb\r")), "G10")
        self.assertEqual(M.group_of_miss(row("LI-002", "D05", "md unexpected", target="list item",
                                             md_before="a\r\nb\n")), "G10")
        # MA-003: math the export shows as a code block takes G1, whatever its target says
        math = "P.\n\n```\nalpha + 1\n```\n"
        self.assertEqual(M.group_of_miss(row("MA-003", "D10", "not seen", target="math", export_before=math)), "G1")
        self.assertEqual(M.group_of_miss(row("MA-001", "D29", "not seen", target="math", export_before=math)), "G1")
        self.assertEqual(M.group_of_miss(row("MA-001", "D29", "not seen", target="math", export_before="alpha")),
                         "G3")

    def test_a_miss_in_no_group_or_in_two_stops_the_script(self):
        with self.assertRaisesRegex(SystemExit, "falls in no group"):
            M.group_of_miss(whole("a reason no rule names"))
        with self.assertRaisesRegex(SystemExit, "falls in the groups M1, M6"):
            M.group_of_miss(whole("no recorded case proves it, and no literal form of it is measured there"))
        with self.assertRaisesRegex(SystemExit, "falls in no group"):
            M.group_of_miss(row("PA-001", "D02", "not seen", target="prose"))


class ThePage(unittest.TestCase):
    ROWS = [row("CB-001", "D10", "not seen", kind="a formatting change: bold"),
            row("CB-002", "D10", "not seen", kind="a formatting change: bold", size=5),
            row("CB-001", "D01", "as expected"), row("CB-003", "D01", "not run"),
            row("EM-001", "D10", "no edit", kind="a formatting change: bold", target="emphasis"),
            whole("hole W5 of PD-005: a table row deleted"),
            whole("hole W2 of PD-005: the Doc's last paragraph deleted, a range to the body's end", edit="F41")]

    def test_the_group_rows_on_top_and_the_detail_below(self):
        text = M.page(self.ROWS)
        top, detail = text.split("\n## Detail\n")
        self.assertIn("| G1 | a style applied inside a code block: bold, italic, strikethrough, link, font, colour | "
                      "`not seen` | 2 | 2 | CB-002-D10 | low |", top)
        self.assertRegex(top, r"(?m)^\| M2 \| a hole the design names .* \| 1 \| 1 \| a word changed \| CB-001-F01 "
                              r"\| fix \|$")
        self.assertRegex(top, r"(?m)^\| M3 \| .* \|  \|$")  # no answer seeded
        self.assertNotIn("| G5 |", top)  # a group no miss falls in is not shown
        self.assertRegex(detail, r"(?m)^\| G1 \| g-[0-9a-f]{6} \| bold applied inside a code block "
                                 r"\(code block cases\) \| `not seen` \| 2 \| 2 \| CB-002-D10 \|$")
        self.assertIn("| gdoc edits | 3 | 1 | 2 | 2 | 2 |", text)  # run, meet, miss, `not seen`, not run
        self.assertIn("the edit changed nothing in the gdoc (1)", text)
        self.assertIn("> A content edit is just the change", text)  # the goal quoted as PT-062.md has it
        self.assertIn("- `not seen`: Google's export", text)
        self.assertNotIn("- `stopped`", text)  # the legend holds only the words the tables show
        self.assertTrue(text.endswith(
            "This page was generated by [tests/roundtrip/misses.py](roundtrip/misses.py), see that for more.\n"))
        self.assertNotIn("\n- ```", text)  # no code block inside a list
        self.assertFalse([line for line in text.split("\n") if len(line) > 120 and not line.startswith("|")])

    def test_the_edits_with_a_footer(self):
        """Counted beside those without, and an edit that misses only with a footer named with its reason."""
        meets = {**row("HD-001", "F41", "as expected", side="md", kind="delete everything", target="document"),
                 "md_edited": ""}
        refused = {**meets, "verdict": "refused", "printed": "hole W2 of PD-005",
                   "refusal": "the run of 3 units: an empty paragraph would be left"}
        joined = {**row("CB-002", "F15", "as expected", side="md"), "empties": 2}
        rows = self.ROWS[:-1] + [{**self.ROWS[-1], "footer": {**self.ROWS[-1], "verdict": "as expected"}},
                                 {**meets, "footer": refused},
                                 {**joined, "footer": {**joined, "verdict": "refused", "printed": "hole W2"}}]
        text = M.page(rows)
        self.assertIn("| md edits | 4 | 2 | 2 | 0 | 0 |", text)
        self.assertIn("| md edits, with a footer | 4 | 1 | 3 | 0 | 0 |", text)
        self.assertRegex(text, r"(?m)^\| M2 \| a hole the design names .* \| 1 \| 3 \| .* \| fix \|$")
        self.assertRegex(text, r"(?m)^\| M3 \| .* \| 1 \| 0 \| .* \|$")
        only = text.split("### md edits that miss the goal only with a footer\n")[1].split("\n### ")[0]
        self.assertIn("| M2 | everything in the md deleted | an empty paragraph would be left | 1 | HD-001-F41 |", only)
        self.assertIn("| as its row says | 1 | CB-002-F15 |", only)
        self.assertEqual(only.count("\n| M"), 2)
        self.assertNotIn("### gdoc edits that miss the goal only with a footer", text)
        self.assertNotIn("empty paragraphs", text)
        left = {**meets, "footer": {**meets, "empties": 3}}
        self.assertIn("1 md edits counted as meeting the goal leave 3 above the footer",
                      " ".join(M.page(rows + [left]).split()))

    def test_an_answer_stays_with_its_row_id(self):
        text = M.page(self.ROWS)
        answered = re.sub(r"(?m)^(\| G1 \|.*\|) low \|$", r"\1 accept |", text)
        answered = re.sub(r"(?m)^(\| M3 \|.*\|)  \|$", r"\1 fix |", answered)
        answered = re.sub(r"(?m)^(\| M2 \|.*\|) fix \|$", r"\1  |", answered)  # an answer taken out stays out
        more = self.ROWS + [row("TH-001", "D44", "stopped", kind="delete everything in the body", target="document")]
        again = M.page(more, answered)
        self.assertRegex(again, r"(?m)^\| G1 \|.*\| accept \|$")
        self.assertRegex(again, r"(?m)^\| M3 \|.*\| fix \|$")
        self.assertRegex(again, r"(?m)^\| M2 \|.*\|  \|$")
        self.assertRegex(again, r"(?m)^\| G2 \| everything in the gdoc deleted \| `stopped` \| 1 \|.*\| accept \|$")
        self.assertEqual(M.page(more, again), again)  # a page written again is the same page


class Losses(unittest.TestCase):
    """`losses` (PT-064) on made-up facts, against the list `missed()` gave of the same facts: a silent miss not
    listed under its line, an edit newly not run, `footer wrong` and an edit that could not be judged are losses; a
    loud stop, or a miss fixed, is not."""

    ROWS = ThePage.ROWS
    BOLD = "a formatting change: bold"

    def lost(self, rows: list, was: list | None = None) -> list:
        return M.losses(rows, M.missed(self.ROWS if was is None else was))

    def test_the_facts_of_the_list_lose_nothing(self):
        self.assertEqual(self.lost(self.ROWS), [])
        fixed = [row("CB-001", "D10", "as expected", kind=self.BOLD)] + self.ROWS[1:]
        self.assertEqual(self.lost(fixed), [])  # a miss fixed: the page is out of date, nothing lost

    def test_an_edit_no_longer_run(self):
        self.assertEqual(self.lost(self.ROWS[1:]),
                         [f"1 of the {len(self.ROWS)} edits of missed.json are no longer run"])

    def test_a_silent_miss_added_to_a_line(self):
        more = row("CB-004", "D10", "not seen", kind=self.BOLD)
        key = next(iter(M.missed([more])["misses"]))
        self.assertEqual(self.lost(self.ROWS + [more]),
                         [f"CB-004-D10 `not seen`: a silent miss not listed under {key} in missed.json",
                          f"CB-004-D10 with a footer `not seen`: a silent miss not listed under {key} in missed.json"])
        foot = {**row("CB-004", "D10", "as expected", kind=self.BOLD), "footer": more}
        self.assertEqual(len(self.lost(self.ROWS + [foot])), 1)  # missed with a footer only

    def test_a_swap_under_one_line(self):
        """Two edits trade verdicts under one Detail line: the page is the same page, the list is not."""
        a = [row("CB-001", "D10", "not seen", kind=self.BOLD), row("CB-004", "D10", "as expected", kind=self.BOLD)]
        b = [row("CB-001", "D10", "as expected", kind=self.BOLD), row("CB-004", "D10", "not seen", kind=self.BOLD)]
        rest = self.ROWS[1:]
        self.assertEqual(M.page(rest + b), M.page(rest + a))
        lost = self.lost(rest + b, rest + a)
        self.assertEqual(len(lost), 2)
        self.assertTrue(all(x.startswith("CB-004-D10") for x in lost))

    def test_an_edit_now_not_run(self):
        """An edit that met the goal and now changes nothing in the gdoc, or is not modelled: a loss."""
        for verdict, how in (("no edit", M.NO_EDIT), ("not run", "not modelled: an image in the Doc")):
            with self.subTest(how):
                gone = {**self.ROWS[2], "verdict": verdict, "not_run": how}
                lost = self.lost(self.ROWS[:2] + [gone] + self.ROWS[3:])
                self.assertEqual(lost, [f"CB-001-D01 is now not run ({how}), which the page does not count"])
        self.assertEqual(self.lost(self.ROWS + [row("CB-003", "D01", "not run")]), [])  # listed already

    def test_footer_wrong(self):
        r = {**row("CB-004", "D01", "as expected"),
             "footer": {**row("CB-004", "D01", "footer wrong"), "footer_wrong": "the gdoc holds 2 footers"}}
        self.assertEqual(self.lost(self.ROWS + [r]),
                         ["CB-004-D01 with a footer `footer wrong`: the gdoc holds 2 footers"])

    def test_a_loud_stop_added_is_no_loss(self):
        stops = [row("TH-001", "D44", "stopped", kind="delete everything in the body", target="document"),
                 row("TH-001", "D41", "conflict", target="structure"),
                 {**whole("hole W5 of PD-005: a table row deleted", case="TB-001"), "verdict": "refused"}]
        self.assertEqual(self.lost(self.ROWS + stops), [])
        self.assertEqual(M.new_stops(self.ROWS + stops), [])

    def test_a_loud_stop_in_no_group(self):
        """A new kind of stop is a page out of date, not a loss."""
        r = row("PA-001", "D01", "stopped", target="prose")
        self.assertEqual(self.lost(self.ROWS + [r]), [])
        self.assertEqual(M.new_stops(self.ROWS + [r]), ["PA-001-D01 `stopped` (in no group)"])

    def test_a_silent_miss_in_no_group_hides_no_other_loss(self):
        lost = self.lost(self.ROWS + [row("PA-001", "D02", "not seen", target="prose"),
                                      row("CB-004", "D10", "not seen", kind=self.BOLD)])
        self.assertIn("PA-001-D02 `not seen`: a silent miss no row of the page holds", lost)
        self.assertTrue([x for x in lost if x.startswith("CB-004-D10 `not seen`")])
        self.assertFalse([x for x in lost if "GROUPS" in x])

    def test_an_edit_that_could_not_be_judged(self):
        for how in ("crash KeyError", "init: exit 1", "the first sync not quiet: exit 0"):
            with self.subTest(how):
                r = {**row("CB-004", "D01", "not run"), "not_run": how}
                self.assertEqual(self.lost(self.ROWS + [r]), [f"CB-004-D01 could not be judged: {how}"])
        r = {**row("CB-004", "D01", "as expected"), "footer": {**row("CB-004", "D01", "not run"),
                                                                "not_run": "crash AssertionError"}}
        self.assertEqual(self.lost(self.ROWS + [r]),
                         ["CB-004-D01 with a footer could not be judged: crash AssertionError"])

    def test_the_list_holds_the_page_s_counts(self):
        """The committed list sums to the Miss column of the committed page's summary table, each side, without a
        footer and with one."""
        import json
        here = Path(__file__).resolve().parent
        text = (here / "test-misses.md").read_text(encoding="utf-8")
        held = json.loads((here / "roundtrip" / "missed.json").read_text(encoding="utf-8"))
        for side, mark in (("gdoc", "g-"), ("md", "m-")):
            for col, label in (("edits", f"{side} edits"), ("footer", f"{side} edits, with a footer")):
                miss = int(re.search(rf"(?m)^\| {re.escape(label)} \| \d+ \| \d+ \| (\d+) \|", text).group(1))
                listed = sum(len(at[col]) for key, at in held["misses"].items() if key.startswith(mark))
                self.assertEqual(listed, miss, label)


def paragraphs(get: dict) -> list:
    """Every top paragraph of a `documents.get`, each field of it but the ids Google makes up, its bullet with the
    first level of its list; a table as None."""
    out = []
    for el in get["body"]["content"]:
        if "paragraph" in el:
            p = el["paragraph"]
            b = p.get("bullet")
            runs = [next((k, v) for k, v in e.items() if not k.endswith("Index")) for e in p["elements"]]
            out.append(({k: v for k, v in p["paragraphStyle"].items() if k != "headingId"}, runs,
                        b and (b.get("nestingLevel", 0), b.get("textStyle"),
                               get["lists"][b["listId"]]["listProperties"]["nestingLevels"][0])))
        elif "sectionBreak" not in el:
            out.append(None)
    return out


class TheFooter(unittest.TestCase):
    """`Footing`: the footer put under a gdoc as Google's import of the md with its footer gives it."""

    def edit(self, case: str, eid: str) -> tuple:
        W = M._writer()
        folder = M.Watched(footer=True)
        self.addCleanup(folder.close)
        return M.facts(next(r for r in W.user_rows() if r[:2] == (case, eid)), folder), folder

    def test_as_google_s_import_gives_it(self):
        """The live run's B7, after a code block, and E4, after a paragraph, both runs: the footer cut off the gdoc
        and put back is Google's, field for field."""
        D = M._writer().D
        seen = 0
        for item in ("B7", "E4"):
            for m in D.json_of_item(item)["measurements"].values():
                for run in m["runs"]:
                    get = D.get_of(run["before"]["documents.get"])
                    if M.md2gdoc.FOOTER_LABEL_OLD not in str(get["body"]):
                        continue
                    footer = M.md2gdoc.split_footer(D.text_of(run["before"]["export"]))[1]
                    doc = D.Doc.of(get, D.text_of(run["before"]["export"]))
                    doc.body = doc.body[:-5]  # the label, an empty paragraph, three items
                    while doc.body[-1].text == "\n":
                        doc.body.pop()
                    drive = types.SimpleNamespace(doc=doc, calls=[])
                    footing = M.Footing(drive)
                    link = footer[2].split("](")[1].rstrip(")")
                    drive.update("doc-1", M.md2gdoc.with_footer("Para.\n", M.md2gdoc.Footer([*footer[:2], link], 0)))
                    self.assertIsNotNone(footing.empty)
                    self.assertEqual(paragraphs(doc.get()), paragraphs(get), item)
                    seen += 1
        self.assertEqual(seen, 4)

    def test_the_empty_paragraph_before_a_paragraph(self):
        """In every recorded import, what stands between a paragraph and the block before it is what `Footing` puts
        before the label: nothing after a heading or a code block, else one empty paragraph. Six differ: HTML, and
        a loose list's empty paragraph, which is indented."""
        D = M._writer().D
        differ, seen = set(), 0
        for case, where, get, _ in D.recorded()[0]:
            if where != "import":
                continue
            marks, before, last = 0, [], None  # `last`: the block before is a heading or a code block
            for p in paragraphs(get):
                text = "" if p is None else "".join(x.get("content", "\ufffc") for _, x in p[1])
                plain = p is not None and p[2] is None and p[0]["namedStyleType"] == "NORMAL_TEXT" and \
                    "indentEnd" not in p[0] and marks % 2 == 0 and "\ufffc" not in text
                if plain and text == "\n":
                    before.append(p[0])
                    continue
                marks += text.count(M.md2gdoc.CODE_MARK)
                if plain and text.strip() and M.md2gdoc.CODE_MARK not in text and last is not None:
                    seen += 1
                    if before != ([] if last else [M.FOOTER_EMPTY]):
                        differ.add(case)
                last = p is not None and (M.md2gdoc.CODE_MARK in text or p[0]["namedStyleType"].startswith("HEADING"))
                before = []
        self.assertGreater(seen, 1000)
        self.assertEqual(differ, {"HT-005", "HT-009", "HT-010", "HT-011", "LI-009", "TL-006"})

    def test_an_edit_run_with_it(self):
        f, folder = self.edit("PA-001", "F01")
        self.assertEqual((f["verdict"], f["footer_wrong"]), ("as expected", None))
        init, quiet, synced, again = folder.steps
        self.assertEqual(init["md_after"], f["md_before"] + "\n" + M.parts(init["md_after"])[1])
        self.assertEqual(quiet["writes"] + again["writes"], [])
        times = [M.parts(x["md_after"])[1].splitlines()[2] for x in folder.steps]
        self.assertEqual([times[0] == times[1], times[1] == times[2], times[2] == times[3]], [True, False, True])
        for text in (synced["md_after"], synced["gdoc_after"]):
            self.assertIn(times[2], text)
        f, folder = self.edit("PA-001", "D01")  # the edit made in the gdoc: nothing written there, the md's time set
        self.assertEqual((f["verdict"], f["footer_wrong"], folder.steps[2]["writes"]), ("as expected", None, []))

    def test_an_md_that_ends_in_an_open_code_block(self):
        f, folder = self.edit("CB-027", "F01")
        self.assertEqual((f["verdict"], f["footer_wrong"], f["empties"]), ("as expected", None, 0))
        self.assertRegex(folder.steps[2]["gdoc_after"], r"\n```\n\n" + M.md2gdoc.FOOTER_LABEL_OLD)  # kept (PT-059)

    def test_the_empty_paragraphs_left_above_it(self):
        """Everything in the md deleted (PA-001 F41): until a live run proved one delete to the footer's label, the
        gdoc kept empty paragraphs the page names; since the fourth live run's G6 proved it, none."""
        f, _ = self.edit("PA-001", "F41")
        self.assertEqual((f["verdict"], f["empties"]), ("as expected", 0))

    def test_a_footer_s_words_in_the_md_s_own_text(self):
        """FT-003 F41: the md holds a copy of a footer, and everything above its own is deleted at a later time. The
        footer that stays is never matched with the copy: so matched, the refusal was that the delete reaches the
        footer, and once a live run proves that delete the footer would keep its old time. The fourth live run's G6
        proved it (both runs): written, the footer's time moved on, no empty paragraph left."""
        f, _ = self.edit("FT-003", "F41")
        self.assertEqual((f["verdict"], f["footer_wrong"], f["empties"]), ("as expected", None, 0))

    def test_a_wrong_footer_is_seen(self):
        """What `wrong` is for: each harm to a footer named, none passed."""
        D = M._writer().D
        _, folder = self.edit("PA-001", "F01")
        footing, good = folder.footing, folder.steps[2]
        drive = footing.drive
        was, time = footing.tail(drive), footing.tail(drive)[2][0]
        self.assertIsNone(footing.wrong(good, drive, was, time))

        def said(step=good, time=time):
            return footing.wrong(step, drive, was, time) or ""

        self.assertIn("gdoc's footer has the wrong time", said(time="another"))
        body, foot = M.parts(good["md_after"])
        for text, what in ((body, "0 footers"), (good["md_after"] + foot, "2 footers"),
                           (good["md_after"] + "More.\n", "stands after it"),
                           (good["md_after"].replace("notes/case.md", "case.md"), "md's footer changed")):
            self.assertIn(what, said({**good, "md_after": text}), what)
        for harm in (lambda b: b.append(b[0].copy()),  # a paragraph after the footer
                     lambda b: b[-2].atoms.insert(0, ("x", D.style_key({}), None)),  # a word in an item
                     lambda b: b[-3].atoms.insert(0, ("x", D.style_key({"bold": True}), None)),
                     lambda b: b[-1].style.update(alignment="CENTER"),
                     lambda b: b.pop(-4)):  # its empty paragraph
            saved = [el.copy() for el in drive.doc.body]
            harm(drive.doc.body)
            self.assertIn("gdoc's footer changed", said())
            drive.doc.body = saved
        self.assertEqual(said(), "")


class TheWordsAreTrue(unittest.TestCase):
    def test_the_page_says_what_is_now_true(self):
        """The judge of PT-066 plan step 6, finding 5: the page, as the generator wrote it, names no live run as still
        to come, and a row that says what happens "most often" names its largest detail row."""
        text = (Path(__file__).resolve().parent / "test-misses.md").read_text(encoding="utf-8")
        self.assertNotIn("until the live run", text)
        self.assertIn("no recorded or live case proves yet", text)
        for line in text.split("\n"):
            m = re.match(r"^\| (M\d+\w?|G\d+) \| [^|]*most often ([^,;|]+?) ?[,;|]", line)
            if not m:
                continue
            details = [re.split(r" \| ", d) for d in text.split("\n")
                       if d.startswith(f"| {m.group(1)} | ") and re.match(r"^\| \S+ \| [mg]-[0-9a-f]{6} \|", d)]
            largest = max(details, key=lambda d: int(d[4]))
            self.assertTrue(largest[2].startswith(m.group(2).split(" to ")[0]), (m.group(1), largest[2]))


if __name__ == "__main__":
    unittest.main()
