"""The cases of the round-trip record, as data (PT-066, plan step 1).

A case is an exact markdown string and the edits to try on it. Nothing here says what Google or md2gdoc should do
with a case: record.py runs each one live and writes what came back under tests/roundtrip/record/.

The inputs are Python strings, never markdown files, so no editor or formatter touches a trailing space, a tab or
an indent on the way in.

An edit is data too. A Doc edit is made in the Doc through the Docs API; a file edit is made in the markdown file
before `sync`. Both find their place by a needle, a text looked for in the Doc's text or the file's:

    id      stable within its side: D01... for a Doc edit, F01... for a file edit
    kind    what the edit does, in words that say how: a line added "by a paragraph break" is not a line added "by
            U+000B", and the record says of each edit where it landed (`landed`)
    target  where it lands: code, prose, document (its start, or the end of its content, before the footer where
            there is one), footer, or mark (the block's mark character U+E907)
    by      for an insert that makes a line: `paragraph break` or `U+000B`; the kind's name says the same
    op      insert, delete, replace or bold for a Doc edit; those and insert_line_after, delete_line, split_line,
            join_lines and join_next for a file edit
    where   the needle, or DOC_START, DOC_END, FILE_START or FILE_END
    at      a text inside the needle that narrows the place to itself (default: the whole needle)
    side    for insert: before or after the place
    text    the text inserted, or put in place of the needle
    nth     which occurrence of the needle (default 1)
    alts    for a Doc edit, other places to try, in order, when the needle is not in the Doc's text: each a dict of
            the fields above that replaces the edit's own, with a `note` saying what the place is. The two layers
            hold a code block as different text (a code block's lines end in a newline, a code run's in U+000B, a
            code block the tool sent in U+0020 U+0020 newline), so one edit kind needs a needle for each. The record
            says which one was used and the Doc indexes it gave (`used`)
    check   what the export must show before it is read as settled: {"present": text} or {"absent": text}; an edit
            with no check is read as settled after three equal reads
    next    for join_lines in the file: the line the needle's line is joined to, which must be the next line
    next_line  for join_lines: `code` when the next line must be a code line, neither blank nor a fence line
    whole   for a Doc edit that deletes a paragraph: true when the needle must open its paragraph in the Doc

DOC_END and FILE_END are the end of the content: before the footer where the Doc or the file holds one. DOC_LAST and
FILE_LAST are the very end, after the footer.
"""

from __future__ import annotations

MARK = "\ue907"  # the character a Doc holds where a code block opens and closes
VT = "\u000b"  # what Shift+Enter puts in a Doc paragraph

BEFORE = "Para before the block.\n\n"
AFTER = "\nPara after the block.\n"
CODE = "alpha = 1\nbeta = 2\ngamma = 3\n"

DEFAULT_ANCHORS = {"code_word": "alpha", "code_line": "alpha = 1", "code_last": "gamma = 3",
                   "prose_word": "before", "prose_line": "Para before the block."}
PARA, SOFT = "paragraph break", "U+000B"


def doc_edits(a: dict) -> list[dict]:
    """The standard Doc edits for a case's anchors; one whose anchor the case lacks is left out."""
    out: list[dict] = []
    word, line, last = a.get("code_word"), a.get("code_line"), a.get("code_last")
    pword, pline = a.get("prose_word"), a.get("prose_line")
    if word:
        out.append({"id": "D01", "kind": "change a word", "target": "code", "op": "replace", "where": word,
                    "text": "CHANGED", "check": {"present": "CHANGED"}})
    if pword:
        out.append({"id": "D02", "kind": "change a word", "target": "prose", "op": "replace", "where": pword,
                    "text": "CHANGED", "check": {"present": "CHANGED"}})
    if line:
        out.append({"id": "D03", "kind": "add a line after a code line by a paragraph break", "target": "code",
                    "op": "insert", "where": line, "by": PARA,
                    "side": "after", "text": "\nADDEDLINE", "check": {"present": "ADDEDLINE"}})
    if pline:
        out.append({"id": "D04", "kind": "add a paragraph after a prose paragraph by a paragraph break",
                    "target": "prose", "op": "insert", "where": pline, "by": PARA,
                    "side": "after", "text": "\nADDEDLINE paragraph.", "check": {"present": "ADDEDLINE"}})
    if line:
        out.append({"id": "D05", "kind": "delete a code line and its line end", "target": "code", "op": "delete",
                    "where": line + "\n",
                    "alts": line_ends(line), "check": {"absent": line}})
    if line and word:
        out.append({"id": "D06", "kind": "split a code line by a paragraph break", "target": "code", "op": "insert",
                    "where": line, "by": PARA, "at": word, "side": "after", "text": "\n"})
    if line:
        out.append({"id": "D07", "kind": "join a code line to the next by deleting its line end", "target": "code",
                    "op": "delete", "where": line + "\n", "at": "\n", "alts": line_ends(line, at=True)})
    out.append({"id": "D08", "kind": "a paragraph at the start by a paragraph break", "target": "document",
                "op": "insert", "where": "DOC_START", "by": PARA,
                "side": "before", "text": "STARTLINE here.\n", "check": {"present": "STARTLINE"}})
    out.append({"id": "D09", "kind": "a paragraph at the end of the content by a paragraph break",
                "target": "document", "op": "insert", "where": "DOC_END", "by": PARA,
                "side": "after", "text": "\nENDLINE here.", "check": {"present": "ENDLINE"}})
    if word:
        out.append({"id": "D10", "kind": "a formatting change: bold", "target": "code", "op": "bold",
                    "where": word})
    if pword:
        out.append({"id": "D11", "kind": "a formatting change: bold", "target": "prose", "op": "bold",
                    "where": pword})
    if line and word:
        out.append({"id": "D12", "kind": "split a code line by U+000B", "target": "code", "op": "insert",
                    "where": line, "by": SOFT, "at": word, "side": "after", "text": VT})
    if pword:
        out.append({"id": "D13", "kind": "split a prose line by U+000B", "target": "prose", "op": "insert",
                    "where": pword, "by": SOFT, "side": "after", "text": VT})
    # D14, D15 and D92 are about the mark itself: a Doc that holds no U+E907 has no place for them
    out.append({"id": "D14", "kind": "text right after the block's opening mark U+E907", "target": "mark",
                "op": "insert", "where": MARK, "side": "after", "text": "QQAFTER",
                "check": {"present": "QQAFTER"}})
    out.append({"id": "D15", "kind": "text right before the block's opening mark U+E907", "target": "mark",
                "op": "insert", "where": MARK, "side": "before", "text": "QQBEFORE",
                "check": {"present": "QQBEFORE"}})
    if last:
        out.append({"id": "D16", "kind": "a line after the block's last line by a paragraph break", "target": "code",
                    "op": "insert", "where": last, "by": PARA, "side": "after", "text": "\nLASTADDED",
                    "check": {"present": "LASTADDED"}})
    if line and word:
        out.append({"id": "D17", "kind": "text in the middle of a code line", "target": "code", "op": "insert",
                    "where": line, "at": word, "side": "after", "text": "MIDDLE", "check": {"present": "MIDDLE"}})
    if pline:
        # no check: the line's text may be in another line too, which stays
        out.append({"id": "D18", "kind": "delete a prose paragraph and its paragraph break", "target": "prose",
                    "op": "delete", "where": pline + "\n", "whole": True})
    if pline and pword:
        out.append({"id": "D19", "kind": "split a prose paragraph by a paragraph break", "target": "prose",
                    "op": "insert", "where": pline, "by": PARA, "at": pword, "side": "after", "text": "\n"})
    if pline:
        out.append({"id": "D20", "kind": "join a prose paragraph to whatever follows it by deleting its paragraph "
                                         "break", "target": "prose", "op": "delete", "where": pline + "\n",
                    "at": "\n"})
    if line:
        out.append({"id": "D21", "kind": "add a line after a code line by U+000B, as a code run holds its lines",
                    "target": "code", "op": "insert", "where": line, "by": SOFT, "side": "after",
                    "text": VT + "RUNLINE", "check": {"present": "RUNLINE"}})
    if last:
        out.append({"id": "D22", "kind": "a line after the block's last line by U+000B", "target": "code",
                    "op": "insert", "where": last, "by": SOFT, "side": "after", "text": VT + "RUNLAST",
                    "check": {"present": "RUNLAST"}})
    return out


def line_ends(line: str, at: bool = False) -> list[dict]:
    """The other texts a code line and its line end are in a Doc, after `line + newline`; with `at`, the line end
    alone is the place."""
    alts = [{"where": line + VT, "note": "a code run: the line ends in U+000B"},
            {"where": line + "  \n", "note": "a code block the tool sent: the line ends in two spaces and a newline"},
            {"where": line + "  " + VT, "note": "a code run of a code block the tool sent: two spaces, then U+000B"}]
    if at:
        alts[0]["at"], alts[1]["at"], alts[2]["at"] = VT, "\n", VT
    return alts


def file_edits(a: dict) -> list[dict]:
    """The standard file edits for a case's anchors, the same kinds made in the markdown file."""
    out: list[dict] = []
    word, line, last = a.get("code_word"), a.get("code_line"), a.get("code_last")
    pword, pline, pnext = a.get("prose_word"), a.get("prose_line"), a.get("prose_next")
    if word:
        out.append({"id": "F01", "kind": "change a word", "target": "code", "op": "replace", "where": word,
                    "text": "CHANGED"})
    if pword:
        out.append({"id": "F02", "kind": "change a word", "target": "prose", "op": "replace", "where": pword,
                    "text": "CHANGED"})
    if line:
        out.append({"id": "F03", "kind": "add a code line after a code line", "target": "code",
                    "op": "insert_line_after", "where": line, "text": "ADDEDLINE = 9"})
    if pline:
        out.append({"id": "F04", "kind": "add a paragraph after a prose paragraph, a blank line before it",
                    "target": "prose", "op": "insert", "where": pline,
                    "side": "after", "text": "\n\nADDEDLINE paragraph."})
    if line:
        out.append({"id": "F05", "kind": "delete a code line", "target": "code", "op": "delete_line", "where": line})
    if line and word:
        out.append({"id": "F06", "kind": "split a code line in two", "target": "code", "op": "split_line",
                    "where": line, "at": word})
        out.append({"id": "F07", "kind": "join a code line to the next code line of the block", "target": "code",
                    "op": "join_lines", "where": line, "next_line": "code"})
    out.append({"id": "F08", "kind": "a paragraph at the start", "target": "document", "op": "insert",
                "where": "FILE_START", "side": "before", "text": "STARTLINE here.\n\n"})
    out.append({"id": "F09", "kind": "a paragraph at the end of the content", "target": "document", "op": "insert",
                "where": "FILE_END", "side": "after", "text": "\nENDLINE here.\n"})
    if pword:
        out.append({"id": "F10", "kind": "a formatting change: bold", "target": "prose", "op": "replace",
                    "where": pword, "text": f"**{pword}**"})
    if last:
        out.append({"id": "F11", "kind": "a code line after the block's last line", "target": "code",
                    "op": "insert_line_after", "where": last, "text": "LASTADDED = 9"})
    if pline:
        out.append({"id": "F12", "kind": "delete a prose line", "target": "prose", "op": "delete_line",
                    "where": pline})
    if pline and pword:
        out.append({"id": "F13", "kind": "split a prose line in two", "target": "prose", "op": "split_line",
                    "where": pline, "at": pword})
    if pline and pnext:  # only where the paragraph has a second line
        out.append({"id": "F14", "kind": "join two prose lines of one paragraph", "target": "prose",
                    "op": "join_lines", "where": pline, "next": pnext})
    if pline:
        out.append({"id": "F15", "kind": "join a prose line to the next line that is not blank, whatever it is: a "
                                         "fence opener, a code line, a list item", "target": "prose and what follows",
                    "op": "join_next", "where": pline})
    return out


# Edits for the footer-on part alone: the Doc and the file hold a footer only there. In the record they are in the
# six sample cases' `tool_footer`.
FOOTER_DOC_EDITS = [
    {"id": "D80", "kind": "text inside the footer, after its label", "target": "footer", "op": "insert",
     "where": "Read-only Footer For Sync", "side": "after", "text": " QQFOOT", "check": {"present": "QQFOOT"}},
    {"id": "D81", "kind": "a paragraph after the footer, at the Doc's very end, by a paragraph break",
     "target": "footer", "op": "insert", "where": "DOC_LAST", "by": "paragraph break", "side": "after",
     "text": "\nVERYLAST here.", "check": {"present": "VERYLAST"}},
]
FOOTER_FILE_EDITS = [
    {"id": "F80", "kind": "text inside the footer, after its label", "target": "footer", "op": "insert",
     "where": "Read-only Footer For Sync", "side": "after", "text": " QQFOOT"},
    {"id": "F81", "kind": "a paragraph after the footer, at the file's very end", "target": "footer", "op": "insert",
     "where": "FILE_LAST", "side": "after", "text": "\nVERYLAST here.\n"},
]
# An edit Google refuses wherever it is tried: the test of edit outcomes lets these be refused in every case.
EXPECTED_REFUSED = {"D15": "expected refused: observed in the pilot"}


def case(id: str, title: str, markdown: str, anchors: dict | None = None, without: tuple = (),
         own_doc: tuple = (), own_file: tuple = (), layers: tuple = ("raw", "tool"), feature: str = "code block",
         open_ended: bool = False) -> dict:
    """One case. `anchors` replaces the default anchors; `without` names anchors the case lacks; `own_doc` and
    `own_file` are edits of its own, after the standard ones. `open_ended` says the markdown swallows whatever
    follows it, so the combined run puts it last."""
    a = {k: v for k, v in {**DEFAULT_ANCHORS, **(anchors or {})}.items() if k not in without and v is not None}
    return {"id": id, "feature": feature, "title": title, "markdown": markdown, "anchors": a, "layers": list(layers),
            "open_ended": open_ended, "doc_edits": doc_edits(a) + list(own_doc),
            "file_edits": file_edits(a) + list(own_file)}


def indented(code: str, prefix: str) -> str:
    return "".join(prefix + line + "\n" for line in code.rstrip("\n").split("\n"))


def fence(code: str = CODE, info: str = "python", ticks: str = "```") -> str:
    return f"{ticks}{info}\n{code}{ticks}\n"


NO_PROSE = ("prose_word", "prose_line")
AFTER_ANCHORS = {"prose_word": "after", "prose_line": "Para after the block."}

CASES: list[dict] = [
    case("CB-001", "a fence at the margin, with a language", BEFORE + fence() + AFTER),
    case("CB-002", "a fence at the margin, no language", BEFORE + fence(info="") + AFTER),
    case("CB-003", "a fence indented one space", BEFORE + indented(fence(), " ") + AFTER),
    case("CB-004", "a fence indented two spaces", BEFORE + indented(fence(), "  ") + AFTER),
    case("CB-005", "a fence indented three spaces", BEFORE + indented(fence(), "   ") + AFTER),
    case("CB-006", "a tilde fence", BEFORE + fence(ticks="~~~") + AFTER),
    case("CB-007", "a four-space indented code block", BEFORE + indented(CODE, "    ") + AFTER),
    case("CB-008", "a tab-indented code block", BEFORE + indented(CODE, "\t") + AFTER),
    case("CB-009", "code holding markdown and HTML characters",
         BEFORE + fence("alpha = 1\n# not a heading *star* _under_ [link](url) `tick`\n"
                        "<div class=\"x\">&amp; &lt;b&gt; <!-- c --></div>\ngamma = 3\n") + AFTER),
    case("CB-010", "code holding backslashes",
         BEFORE + fence("alpha = 1\npath = C:\\dir\\file \\* \\_ \\\\ \\n end\ngamma = 3\n") + AFTER),
    case("CB-011", "code holding trailing spaces",
         BEFORE + fence("alpha = 1\nbeta = 2  \ngamma = 3 \ndelta = 4\n") + AFTER, {"code_last": "delta = 4"}),
    case("CB-012", "code holding a tab, at a line's start and inside a line",
         BEFORE + fence("alpha = 1\n\tbeta = 2\ngamma\t= 3\ndelta = 4\n") + AFTER, {"code_last": "delta = 4"}),
    case("CB-013", "blank lines at the start, in the middle and at the end of the code",
         BEFORE + fence("\nalpha = 1\n\nbeta = 2\n\n") + AFTER, {"code_last": "beta = 2"},
         own_doc=({"id": "D90", "kind": "text on a blank code line", "target": "code", "op": "insert",
                   "where": "alpha = 1\n", "side": "after", "text": "FILLED", "check": {"present": "FILLED"},
                   "alts": [{"where": "alpha = 1" + VT, "note": "a code run: the blank line follows U+000B"}]},)),
    case("CB-014", "a code line of spaces only", BEFORE + fence("alpha = 1\n    \nbeta = 2\ngamma = 3\n") + AFTER),
    case("CB-015", "a four-backtick fence holding a three-backtick one",
         BEFORE + fence("alpha = 1\n```python\nbeta = 2\n```\ngamma = 3\n", "markdown", "````") + AFTER),
    case("CB-016", "an empty fence", BEFORE + fence("", "") + AFTER, without=("code_word", "code_line", "code_last"),
         own_doc=({"id": "D91", "kind": "a first code line in an empty block by a paragraph break", "target": "mark",
                   "op": "insert", "where": MARK, "by": PARA, "side": "after", "text": "\nINSIDE",
                   "check": {"present": "INSIDE"},
                   "alts": [{"where": "Para before the block.\n", "text": "INSIDE",
                             "note": "the Doc holds no block: the empty paragraph where the file has it"}]},)),
    case("CB-017", "a one-line fence", BEFORE + fence("alpha = 1\n") + AFTER, {"code_last": "alpha = 1"}),
    case("CB-018", "a fence inside a bullet item",
         BEFORE + "- Item one holds a block:\n\n" + indented(fence(), "  ") + "\n- Item two.\n" + AFTER),
    case("CB-019", "a fence inside an ordered item",
         BEFORE + "1. Item one holds a block:\n\n" + indented(fence(), "   ") + "\n2. Item two.\n" + AFTER),
    case("CB-020", "a fence inside a task box",
         BEFORE + "- [ ] Task one holds a block:\n\n" + indented(fence(), "  ") + "\n- [ ] Task two.\n" + AFTER),
    case("CB-021", "a fence two list levels deep",
         BEFORE + "- Outer item:\n  - Inner item holds a block:\n\n" + indented(fence(), "    ")
         + "\n- Outer two.\n" + AFTER),
    case("CB-022", "a fence in a blockquote",
         "> Quote before.\n>\n" + indented(fence(), "> ") + ">\n> Quote after.\n",
         {"prose_line": "Quote before."}),
    case("CB-023", "a fence with no blank line before or after",
         "Para before the block.\n" + fence() + "Para after the block.\n"),
    case("CB-024", "two fences back to back",
         fence("alpha = 1\nbeta = 2\n") + fence("gamma = 3\ndelta = 4\n", "text"),
         {"code_last": "beta = 2"}, without=NO_PROSE,
         own_doc=({"id": "D92", "kind": "text right after the first block's closing mark U+E907", "target": "mark",
                   "op": "insert", "where": MARK, "nth": 2, "side": "after", "text": "QQBETWEEN",
                   "check": {"present": "QQBETWEEN"},
                   "alts": [{"where": "beta = 2", "nth": 1,
                             "note": "the Doc holds no mark: right after the first block's last line"}]},)),
    case("CB-025", "an info string with more than a language",
         BEFORE + fence(info="python title=\"example.py\" {1,3}") + AFTER),
    case("CB-026", "an unknown language", BEFORE + fence(info="nosuchlang") + AFTER),
    case("CB-027", "a fence never closed", BEFORE + "```python\n" + CODE, open_ended=True),
    case("CB-028", "an indented code block holding an escaped fence line",
         BEFORE + indented("\\`\\`\\`python\n" + CODE + "\\`\\`\\`\n", "    ") + AFTER),
    case("CB-029", "a code block as the first thing in the file", fence() + AFTER, AFTER_ANCHORS),
    case("CB-030", "a code block as the last thing in the file", BEFORE + fence()),
    case("CB-031", "a code span line right before and right after a fence",
         BEFORE + "`span line one`\n" + fence() + "`span line two`\n" + AFTER),
    case("CB-032", "a paragraph of two lines before a fence",
         "Para before the block.\nIts second line.\n\n" + fence() + AFTER, {"prose_next": "Its second line."}),
    case("LE-001", "a lone CR inside a code line", BEFORE + fence("alpha = 1\rtail\nbeta = 2\ngamma = 3\n") + AFTER,
         {"code_word": "beta", "code_line": "beta = 2"}, layers=("tool",), feature="line endings"),
    case("LE-002", "a lone CR inside a paragraph", "Para before\rthe block.\n\n" + fence() + AFTER,
         {"prose_word": "block", "prose_line": "the block."}, layers=("tool",), feature="line endings"),
    case("LE-003", "a vertical tab U+000B inside a paragraph", "Para before" + VT + "the block.\n\n" + fence() + AFTER,
         {"prose_word": "block", "prose_line": "the block."}, layers=("tool",), feature="line endings"),
]

# The samples. Each is a fixed list, so two recordings are of the same cases.
# The tool layer with the footer on, as md2gdoc has it by default: every case gets `init` and `sync` again, these
# six get every standard edit too. One for each shape of block the brief of step 1a asks the sample to cover.
FOOTER_SAMPLE = {"CB-001": "a fence at the margin", "CB-002": "no language", "CB-004": "an indented fence",
                 "CB-007": "indented code", "CB-018": "a list item", "CB-029": "first in the file"}
# The raw layer through files.create: the import alone, on a Doc made for it and trashed.
CREATE_SAMPLE = ("CB-001", "CB-007", "CB-016", "CB-018", "CB-027", "CB-029")
# The tool layer with every scenario on a Doc of its own, newly created, to compare with the reset Docs. Each
# scenario costs one Doc, so the sample is these cases and these scenarios.
FRESH_SAMPLE = ("CB-001", "CB-007", "CB-018")
FRESH_SCENARIOS = ("doc_edits/D01", "doc_edits/D03", "file_edits/F01", "file_edits/F04")
# The same with the footer on: `init` creates the Doc itself there, which in the footer-on part it does not.
FRESH_FOOTER_SAMPLE = ("CB-001", "CB-018")
FRESH_FOOTER_SCENARIOS = ("doc_edits/D01", "file_edits/F04")

# What each case is for: the item of step 1a's list of pilot cases it stands for, or the row of the risk table in
# chadkit/work/PT-066.md. A hole is named in HOLES, not filled.
COVERS = {
    "CB-001": "a fence at the margin, with a language", "CB-002": "a fence at the margin, without a language",
    "CB-003": "fences indented 1, 2, 3 spaces", "CB-004": "fences indented 1, 2, 3 spaces",
    "CB-005": "fences indented 1, 2, 3 spaces", "CB-006": "a tilde fence",
    "CB-007": "a four-space indented code block", "CB-008": "a tab-indented code block",
    "CB-009": "code holding markdown and HTML characters", "CB-010": "code holding backslashes",
    "CB-011": "code holding trailing spaces", "CB-012": "code holding a tab",
    "CB-013": "code holding blank lines at the start, middle and end", "CB-014": "code holding a line of spaces only",
    "CB-015": "a four-backtick fence holding a three-backtick one", "CB-016": "an empty fence",
    "CB-017": "a one-line fence", "CB-018": "a fence inside a bullet item", "CB-019": "a fence inside an ordered item",
    "CB-020": "a fence inside a task box", "CB-021": "a fence two levels deep", "CB-022": "a fence in a blockquote",
    "CB-023": "a fence with no blank line before or after", "CB-024": "two fences back to back",
    "CB-025": "an info string with more than a language", "CB-026": "an unknown language",
    "CB-027": "a fence never closed", "CB-028": "an indented code block holding an escaped fence line",
    "CB-029": "a code block as the first thing in the file", "CB-030": "a code block as the last thing in the file",
    "CB-031": "a code span line next to a fence",
    "CB-032": "not in the pilot's list: a paragraph of two lines, so that two prose lines can be joined",
    "LE-001": "risk table, the tool judges the tool: read_md() folds a lone CR",
    "LE-002": "risk table, the tool judges the tool: read_md() folds a lone CR",
    "LE-003": "risk table, the tool judges the tool: diff() splits a line on a vertical tab",
}
HOLES = (
    "every feature but code blocks, and the code block cases beyond these 31 (plan step 1 asks a few hundred)",
    "the cases mapped to CommonMark 0.31.2, GFM 0.29 and fixtures 01 and 14: no case names a section yet",
    "a hostile case written by a second agent",
    "a file edit that adds a line to a paragraph with no blank line before it (F04 adds a paragraph)",
    "a Doc edit that joins two prose lines of one paragraph: the Doc holds CB-032's two lines as one line",
    "a vertical tab or a lone CR inside a code line on the raw layer (LE-001 to LE-003 are tool layer only)",
    "the branches of push_form, normalize, _fold_code_runs, replay and plan_edits no case reaches: the recorder's "
    "`coverage` writes them to record/_coverage.json",
)

BY_ID = {c["id"]: c for c in CASES}
assert len(BY_ID) == len(CASES), "a case id is used twice"
assert set(COVERS) == set(BY_ID), "COVERS names every case once"


def combined(cases: list[dict]) -> str:
    """Every case under its own heading in one text, the open-ended ones last, for the combined run."""
    order = [c for c in cases if not c["open_ended"]] + [c for c in cases if c["open_ended"]]
    parts = []
    for c in order:
        md = c["markdown"]
        parts.append(f"## {c['id']}\n\n{md}{'' if md.endswith(chr(10)) else chr(10)}")
    return "\n".join(parts)
