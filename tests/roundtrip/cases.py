"""The cases of the round-trip record, as data (PT-066, plan step 1).

A case is an exact markdown string and the edits to try on it. Nothing here says what Google or md2gdoc should do
with a case: record.py runs each one live and writes what came back under tests/roundtrip/record/.

The inputs are Python strings, never markdown files, so no editor or formatter touches a trailing space, a tab or
an indent on the way in; every character outside ASCII is written as an escape. The code block variations are made
by functions from lists, and the mixed ones by a seeded choice (`SEED`), so two readings of this file give the same
cases.

A case has a tier, which says how much is tried on it (`TIERS`), and layers, which say where: `raw`, Google alone,
on a reused Doc, and `tool`, md2gdoc on a Doc `init` creates. A case of the raw layer alone creates no Doc.

An edit is data too. A Doc edit is made in the Doc through the Docs API; a file edit is made in the markdown file
before `sync`. Both find their place by a needle, a text looked for in the Doc's text or the file's:

    id      stable within its side: D01... for a Doc edit, F01... for a file edit
    kind    what the edit does, in words that say how: a line added "by a paragraph break" is not a line added "by
            U+000B", and the record says of each edit where it landed (`landed`)
    target  where it lands: the case's unit (code, heading, list item ...), prose, document (its start, or the end
            of its content, before the footer where there is one), footer, or mark (the block's mark U+E907)
    by      for an insert that makes a line: `paragraph break` or `U+000B`; the kind's name says the same
    op      insert, delete, replace or bold for a Doc edit, and the requests that are no text: style and
            para_style (`style`, `fields`), bullets (`preset`), no_bullets, at (`request` and `body`, made at the
            place) and table (`request` and `body`, made on the cell that holds the needle); insert, delete,
            replace, insert_line_after, insert_para_after_line, delete_line, split_line, join_lines, join_next,
            delete_block, swap_lines, move_para_to_end, indent_line (`by`), replace_all and both (`edits`, made in
            order) for a file edit
    where   the needle, or DOC_START, DOC_END, DOC_ALL, FILE_START or FILE_END
    scope   for a Doc edit, what of the Doc around the needle the edit is made on, in place of the needle itself:
            `line`, the whole line that holds it and the break that ends it, a line ending at a paragraph break or
            at U+000B; `line_end`, the place right after that line's last character; `break`, the break alone;
            `para`, `para_end` and `para_break`, the same of the whole paragraph, which ends at a paragraph break;
            `block`, the whole code block the needle is in, from its opening mark to the end of the paragraph of
            its closing mark, and where the Doc holds no mark the needle's whole paragraph.
            So one edit finds a code line whether the Doc holds the block as paragraphs (the raw layer) or as one
            paragraph whose lines end in U+000B (a code run, the tool layer); the record says the indexes (`used`)
    at      a text inside the needle that narrows the place to itself (default: the whole needle)
    side    for insert: before or after the place
    text    the text inserted, or put in place of the needle
    nth     which occurrence of the needle (default 1)
    alts    for a Doc edit, other places to try, in order, when the needle is not in the Doc's text: each a dict of
            the fields above that replaces the edit's own, with a `note` saying what the place is
    check   what the export must show before it is read as settled: {"present": text} or {"absent": text}; an edit
            with no check is read as settled after three equal reads
    next    for join_lines in the file: the line the needle's line is joined to, which must be the next line
    next_line  for join_lines: `text` when the next line must hold text and be no fence line
    with_doc   for a file edit: a Doc edit made first, so that one command meets an edit on both sides
    resolve    for such an edit: after the command the conflict markers are taken out of the file, the file's side
               kept, and `sync` is run again
    command    the md2gdoc command run after the edit, where it is not `sync`: `pull` or `push`

DOC_END and FILE_END are the end of the content: before the footer where the Doc or the file holds one. DOC_LAST and
FILE_LAST are the very end, after the footer.
"""

from __future__ import annotations

import random

MARK = "\ue907"  # the character a Doc holds where a code block opens and closes
VT = "\u000b"  # what Shift+Enter puts in a Doc paragraph
OBJ = "\ufffc"  # what the recorder reads where a Doc holds an image, a footnote's number or a rule in a line
SEED = 20261205  # of the mixed code block cases

BEFORE = "Para before the block.\n\n"
AFTER = "\nPara after the block.\n"
CODE = "alpha = 1\nbeta = 2\ngamma = 3\n"
PARA, SOFT = "paragraph break", "U+000B"

# How much is tried on a case, and what that leaves unseen. Chad allowed about 1,000 Docs for step 1b, at no more
# than 3 a case (PLR-20261205-01), and the Docs API takes about 60 writes a minute, so not every case gets every edit.
TIERS = {
    "FULL": "every standard edit on both layers and the further ones that have a place in the case "
            "(`more_doc_edits`, `more_file_edits`); the footer-on part: `init` and `sync` again with the footer, "
            "and for the cases of FOOTER_SAMPLE every edit again. Not shown: the edits made on the prose paragraph "
            "and at the Doc's end where the case is not one of WIDE; an edit on both sides where it is not one of "
            "BOTH_SIDES; `pull` and `push` alone where it is not one of FRESH",
    "CORE": "the import on the raw layer; `init` and `sync` again on the tool layer, and again with the footer on; "
            "four edits on the Doc side (change a word, add a line, delete a line, bold) and two on the file side "
            "(change a word, add a line), and for a task list the edits of a box. Not shown: a split, a join, an "
            "edit at the start or the end, any edit of the prose around the unit, any edit with the footer on",
    "IMPORT": "the import and its export on the raw layer; `init` and `sync` again on the tool layer, and again "
              "with the footer on. Not shown: any edit",
}
# After every edit's command, on every tier, `sync` is run a second time: the record says whether it reported
# `in sync` and what of the file, the state and the export it changed.
CORE_DOC, CORE_FILE = ("D01", "D03", "D05", "D10"), ("F01", "F03")
CORE_DOC_PROSE, CORE_FILE_PROSE = ("D02", "D04", "D18", "D11"), ("F02", "F04")  # where a case has no unit to edit


def doc_edits(a: dict, u: str = "code", once: bool = True) -> list[dict]:
    """The standard Doc edits for a case's anchors; one whose anchor the case lacks is left out. `u` names the
    case's unit, the thing its feature is: a `u` line is a line of the Doc that holds it. With the anchor `nth`
    the edits of the unit are made at that occurrence of their needle; `once` says the unit's line is in the case
    once, so that it is gone from the export once it is deleted."""
    out: list[dict] = []
    word, line, last = a.get("word"), a.get("line"), a.get("last")
    pword, pline = a.get("prose_word"), a.get("prose_line")
    if word:
        out.append({"id": "D01", "kind": "change a word", "target": u, "op": "replace", "where": word,
                    "text": "CHANGED", "check": {"present": "CHANGED"}})
    if pword:
        out.append({"id": "D02", "kind": "change a word", "target": "prose", "op": "replace", "where": pword,
                    "text": "CHANGED", "check": {"present": "CHANGED"}})
    if line:
        out.append({"id": "D03", "kind": f"add a line after a {u} line by a paragraph break", "target": u,
                    "op": "insert", "where": line, "scope": "line_end", "by": PARA,
                    "side": "after", "text": "\nADDEDLINE", "check": {"present": "ADDEDLINE"}})
    if pline:
        out.append({"id": "D04", "kind": "add a paragraph after the paragraph that holds the prose line, by a "
                                         "paragraph break", "target": "prose", "op": "insert", "where": pline,
                    "scope": "para_end", "by": PARA,
                    "side": "after", "text": "\nADDEDLINE paragraph.", "check": {"present": "ADDEDLINE"}})
    if line:
        out.append({"id": "D05", "kind": f"delete a {u} line and the break that ends it", "target": u,
                    "op": "delete", "where": line, "scope": "line", **({"check": {"absent": line}} if once else {})})
    if word:
        out.append({"id": "D06", "kind": f"split a {u} line by a paragraph break", "target": u, "op": "insert",
                    "where": word, "by": PARA, "side": "after", "text": "\n"})
    if line:
        out.append({"id": "D07", "kind": f"join a {u} line to what follows it by deleting the break that ends it",
                    "target": u, "op": "delete", "where": line, "scope": "break"})
    out.append({"id": "D08", "kind": "a paragraph at the start by a paragraph break", "target": "document",
                "op": "insert", "where": "DOC_START", "by": PARA,
                "side": "before", "text": "STARTLINE here.\n", "check": {"present": "STARTLINE"}})
    out.append({"id": "D09", "kind": "a paragraph at the end of the content by a paragraph break",
                "target": "document", "op": "insert", "where": "DOC_END", "by": PARA,
                "side": "after", "text": "\nENDLINE here.", "check": {"present": "ENDLINE"}})
    if word:
        out.append({"id": "D10", "kind": "a formatting change: bold", "target": u, "op": "bold", "where": word})
    if pword:
        out.append({"id": "D11", "kind": "a formatting change: bold", "target": "prose", "op": "bold",
                    "where": pword})
    if word:
        out.append({"id": "D12", "kind": f"split a {u} line by U+000B", "target": u, "op": "insert",
                    "where": word, "by": SOFT, "side": "after", "text": VT})
    if pword:
        out.append({"id": "D13", "kind": "split a prose line by U+000B", "target": "prose", "op": "insert",
                    "where": pword, "by": SOFT, "side": "after", "text": VT})
    if u == "code":
        # D14, D15 and D92 are about the mark itself: a Doc that holds no U+E907 has no place for them
        out.append({"id": "D14", "kind": "text right after the block's opening mark U+E907", "target": "mark",
                    "op": "insert", "where": MARK, "side": "after", "text": "QQAFTER",
                    "check": {"present": "QQAFTER"}})
        out.append({"id": "D15", "kind": "text right before the block's opening mark U+E907", "target": "mark",
                    "op": "insert", "where": MARK, "side": "before", "text": "QQBEFORE",
                    "check": {"present": "QQBEFORE"}})
    if last:
        out.append({"id": "D16", "kind": f"a line after the last {u} line that holds text, by a paragraph break",
                    "target": u, "op": "insert", "where": last, "scope": "line_end", "by": PARA, "side": "after",
                    "text": "\nLASTADDED", "check": {"present": "LASTADDED"}})
    if word:
        out.append({"id": "D17", "kind": f"text in the middle of a {u} line", "target": u, "op": "insert",
                    "where": word, "side": "after", "text": "MIDDLE", "check": {"present": "MIDDLE"}})
    if pline:
        # no check: the line's text may be in another line too, which stays
        out.append({"id": "D18", "kind": "delete the paragraph that holds the prose line, and its paragraph break",
                    "target": "prose", "op": "delete", "where": pline, "scope": "para"})
    if pword:
        out.append({"id": "D19", "kind": "split a prose paragraph by a paragraph break", "target": "prose",
                    "op": "insert", "where": pword, "by": PARA, "side": "after", "text": "\n"})
    if pline:
        out.append({"id": "D20", "kind": "join the paragraph that holds the prose line to whatever follows it by "
                                         "deleting its paragraph break", "target": "prose", "op": "delete",
                    "where": pline, "scope": "para_break"})
    if line and u == "code":
        out.append({"id": "D21", "kind": "add a line after a code line by U+000B, as a code run holds its lines",
                    "target": u, "op": "insert", "where": line, "scope": "line_end", "by": SOFT, "side": "after",
                    "text": VT + "RUNLINE", "check": {"present": "RUNLINE"}})
    if last and u == "code":
        out.append({"id": "D22", "kind": "a line after the last code line that holds text, by U+000B", "target": u,
                    "op": "insert", "where": last, "scope": "line_end", "by": SOFT, "side": "after",
                    "text": VT + "RUNLAST", "check": {"present": "RUNLAST"}})
    return out


def file_edits(a: dict, u: str = "code") -> list[dict]:
    """The standard file edits for a case's anchors, the same kinds made in the markdown file. The file's needle
    for the unit's line is `file_line` where the file writes the line another way than the Doc shows it."""
    out: list[dict] = []
    word = a.get("word")
    line, last = a.get("file_line", a.get("line")), a.get("file_last", a.get("last"))
    pword, pline, pnext = a.get("prose_word"), a.get("prose_line"), a.get("prose_next")
    if word:
        out.append({"id": "F01", "kind": "change a word", "target": u, "op": "replace", "where": word,
                    "text": "CHANGED"})
    if pword:
        out.append({"id": "F02", "kind": "change a word", "target": "prose", "op": "replace", "where": pword,
                    "text": "CHANGED"})
    if line:
        out.append({"id": "F03", "kind": f"add a line after a {u} line", "target": u,
                    "op": "insert_line_after", "where": line, "text": a.get("add", "ADDEDLINE = 9")})
    if pline:
        out.append({"id": "F04", "kind": "add a blank line and a paragraph after the prose line",
                    "target": "prose", "op": "insert_para_after_line", "where": pline,
                    "text": "ADDEDLINE paragraph."})
    if line:
        out.append({"id": "F05", "kind": f"delete a {u} line", "target": u, "op": "delete_line", "where": line})
    if line and word and word in line:
        out.append({"id": "F06", "kind": f"split a {u} line in two", "target": u, "op": "split_line",
                    "where": line, "at": word})
    if line:
        out.append({"id": "F07", "kind": f"join a {u} line to the next line, which holds text and is no fence line",
                    "target": u, "op": "join_lines", "where": line, "next_line": "text"})
    out.append({"id": "F08", "kind": "a paragraph at the start", "target": "document", "op": "insert",
                "where": "FILE_START", "side": "before", "text": "STARTLINE here.\n\n"})
    out.append({"id": "F09", "kind": "a blank line and a line of text at the end of the content",
                "target": "document", "op": "insert", "where": "FILE_END", "side": "after",
                "text": "\nENDLINE here.\n"})
    if pword:
        out.append({"id": "F10", "kind": "a formatting change: bold", "target": "prose", "op": "replace",
                    "where": pword, "text": f"**{pword}**"})
    if last:
        out.append({"id": "F11", "kind": f"a line after the last {u} line that holds text", "target": u,
                    "op": "insert_line_after", "where": last, "text": a.get("last_add", "LASTADDED = 9")})
    if pline:
        out.append({"id": "F12", "kind": "delete a prose line", "target": "prose", "op": "delete_line",
                    "where": pline})
    if pline and pword and pword in pline:
        out.append({"id": "F13", "kind": "split a prose line in two", "target": "prose", "op": "split_line",
                    "where": pline, "at": pword})
    if pline and pnext:  # only where the paragraph has a second line
        out.append({"id": "F14", "kind": "join two prose lines of one paragraph", "target": "prose",
                    "op": "join_lines", "where": pline, "next": pnext})
    if pline:
        out.append({"id": "F15", "kind": "join a prose line to the next line that holds text, whatever it is: a "
                                         "fence opener, a code line, a list item", "target": "prose and what follows",
                    "op": "join_next", "where": pline})
    return out


IMAGE = "https://github.githubassets.com/favicons/favicon.png"  # the address the fixtures' images have
UNIT_NTH = ("D01", "D03", "D05", "D06", "D07", "D10", "D12", "D17", "F01", "F03", "F05", "F06", "F07")
STYLES = (("D25", "italic", {"italic": True}, "italic"),
          ("D26", "strikethrough", {"strikethrough": True}, "strikethrough"),
          ("D27", "a link on a word", {"link": {"url": "https://example.com/linked"}}, "link"),
          ("D28", "the font Roboto Mono on a word", {"weightedFontFamily": {"fontFamily": "Roboto Mono"}},
           "weightedFontFamily"),
          ("D29", "a red text colour", {"foregroundColor": {"color": {"rgbColor": {"red": 1.0}}}},
           "foregroundColor"))
MARKUP_LINE = "ADDEDLINE C:\\dir\\file 2*3*4 snake_case_name [p](https://example.com/a(b)c) &amp; \U0001F600 `` a`b ``"


def more_doc_edits(a: dict, u: str, wide: bool, alone: bool) -> list[dict]:
    """The further Doc edits of a FULL case, each a Docs API request of another kind than text put in or taken
    out. Those made on the unit are on every FULL case that has the unit; those made on the prose paragraph or at
    the Doc's end do the same thing in every case, so they are on the cases of WIDE alone. `alone`: the case is
    one of FRESH_SAMPLE, which get a Doc edit followed by `pull` in place of `sync`."""
    out: list[dict] = []
    word, line, pword, pline = a.get("word"), a.get("line"), a.get("prose_word"), a.get("prose_line")
    x, target = (word, u) if word else (pword, "prose")
    n = {"nth": a["nth"]} if "nth" in a and word else {}
    if u == "code" and line:
        out.append({"id": "D23", "kind": "delete the whole code block, its marks U+E907 included; a code run, its "
                                         "whole paragraph", "target": u, "op": "delete", "where": line,
                    "scope": "block", **n})
    for edit_id, name, style, fields in STYLES if x else ():
        out.append({"id": edit_id, "kind": f"a formatting change: {name}", "target": target, "op": "style",
                    "where": x, "style": style, "fields": fields, **n})
    if u == "heading" and word:
        out.append({"id": "D31", "kind": "the heading's paragraph made NORMAL_TEXT", "target": u, "op": "para_style",
                    "where": word, "style": {"namedStyleType": "NORMAL_TEXT"}, "fields": "namedStyleType"})
    if u in ("list item", "task item") and word:
        out.append({"id": "D35", "kind": f"the bullet taken off a {u}", "target": u, "op": "no_bullets",
                    "where": word, **n})
    if u == "table cell" and word:
        out.append({"id": "D36", "kind": "a table row inserted below the cell's", "target": "structure",
                    "op": "table", "where": word, "request": "insertTableRow", "body": {"insertBelow": True}, **n})
        out.append({"id": "D37", "kind": "the cell's table row deleted", "target": "structure", "op": "table",
                    "where": word, "request": "deleteTableRow", **n})
        out.append({"id": "D38", "kind": "a table column inserted right of the cell's", "target": "structure",
                    "op": "table", "where": word, "request": "insertTableColumn", "body": {"insertRight": True},
                    **n})
    if wide and pline:
        out.append({"id": "D30", "kind": "the prose paragraph made HEADING_2", "target": "prose", "op": "para_style",
                    "where": pline, "style": {"namedStyleType": "HEADING_2"}, "fields": "namedStyleType"})
        out.append({"id": "D32", "kind": "the prose paragraph made TITLE", "target": "prose", "op": "para_style",
                    "where": pline, "style": {"namedStyleType": "TITLE"}, "fields": "namedStyleType"})
        out.append({"id": "D33", "kind": "the prose paragraph indented 36 points", "target": "prose",
                    "op": "para_style", "where": pline,
                    "style": {"indentStart": {"magnitude": 36, "unit": "PT"}}, "fields": "indentStart"})
        out.append({"id": "D34", "kind": "the prose paragraph made a bullet", "target": "prose", "op": "bullets",
                    "where": pline, "preset": "BULLET_DISC_CIRCLE_SQUARE"})
        out.append({"id": "D41", "kind": "a footnote made at the end of the prose paragraph", "target": "structure",
                    "op": "at", "where": pline, "scope": "para_end", "request": "createFootnote"})
    if wide:
        for edit_id, name, request, body in (
                ("D39", "a table of two rows and two columns", "insertTable", {"rows": 2, "columns": 2}),
                ("D40", "an image", "insertInlineImage", {"uri": IMAGE}),
                ("D42", "a page break", "insertPageBreak", {}),
                ("D43", "a section break", "insertSectionBreak", {"sectionType": "NEXT_PAGE"})):
            out.append({"id": edit_id, "kind": f"{name} inserted at the end of the content", "target": "structure",
                        "op": "at", "where": "DOC_END", "request": request, "body": body})
    out.append({"id": "D44", "kind": "delete everything in the body", "target": "document", "op": "delete",
                "where": "DOC_ALL"})
    if alone and x:
        out.append({"id": "D70", "kind": "change a word, then `pull` alone in place of `sync`", "target": target,
                    "op": "replace", "where": x, "text": "CHANGED", "check": {"present": "CHANGED"},
                    "command": "pull", **n})
    return out


def fenced(md: str, needle: str) -> bool:
    """Whether the needle's first line has a fence line above it and one below: the block is a fenced one."""
    lines = md.split("\n")
    at = md.count("\n", 0, md.index(needle))
    is_fence = [ln.lstrip(" \t>").startswith(("```", "~~~")) for ln in lines]
    return not is_fence[at] and any(is_fence[:at]) and any(is_fence[at + 1:])


def more_file_edits(a: dict, u: str, md: str, wide: bool, both: bool, alone: bool) -> list[dict]:
    """The further file edits of a FULL case: whole blocks, a line's kind, moves, whitespace alone, everything
    deleted. On the cases of WIDE, those made on the prose paragraph. With `both` (the cases of BOTH_SIDES), a
    Doc edit and a file edit before one `sync` (`with_doc`); with `alone` (FRESH_SAMPLE), a file edit followed by
    `push` in place of `sync`."""
    out: list[dict] = []
    word, pword, pline = a.get("word"), a.get("prose_word"), a.get("prose_line")
    line, last = a.get("file_line", a.get("line")), a.get("file_last", a.get("last"))
    fences = sum(ln.lstrip(" >").startswith(("```", "~~~")) for ln in md.split("\n"))
    if u == "code" and (fences >= 4 or wide):
        out.append({"id": "F21", "kind": "a new fenced block with a language at the end of the content",
                    "target": "document", "op": "insert", "where": "FILE_END", "side": "after",
                    "text": "\n```ruby\nADDEDBLOCK = 9\n```\n"})
    if u == "code" and line and fenced(md, line):
        out.append({"id": "F22", "kind": "delete a whole fenced block, its fence lines included", "target": u,
                    "op": "delete_block", "where": line})
    if u == "code" and "```python\n" in md:
        out.append({"id": "F27", "kind": "change a fence's language and nothing else", "target": u, "op": "replace",
                    "where": "```python", "text": "```js"})
    escape = next((e for e in ("\\_", "\\*", "\\#") if e in md), None)
    if escape:
        out.append({"id": "F28", "kind": f"remove one backslash escape and nothing else: `{escape}`",
                    "target": "escape", "op": "replace", "where": escape, "text": escape[1]})
    if u == "heading" and line and "## " in md:
        out.append({"id": "F32", "kind": "a heading's level changed: one more number sign", "target": u,
                    "op": "replace", "where": "## ", "text": "### "})
    if u == "list item" and "\n- " in md:
        out.append({"id": "F33", "kind": "a bullet item made an ordered item", "target": u, "op": "replace",
                    "where": "\n- ", "text": "\n1. "})
        out.append({"id": "F34", "kind": "a bullet's marker changed from - to *", "target": u, "op": "replace",
                    "where": "\n- ", "text": "\n* "})
    if u in ("list item", "task item") and last and last != line:
        out.append({"id": "F35", "kind": f"the last {u} indented two spaces more", "target": u, "op": "indent_line",
                    "where": last, "by": 2})
    if a.get("nested"):
        out.append({"id": "F36", "kind": f"a nested {u} moved out by two spaces", "target": u, "op": "indent_line",
                    "where": a["nested"], "by": -2})
    if line:
        out.append({"id": "F37", "kind": f"a {u} line and the line after it change places", "target": u,
                    "op": "swap_lines", "where": line})
    if " holds a " in md:
        out.append({"id": "F39", "kind": "change a word in the line that holds the unit's container",
                    "target": "container", "op": "replace", "where": " holds a ", "text": " HOLDS a "})
    if md:
        out.append({"id": "F41", "kind": "delete everything", "target": "document", "op": "replace_all",
                    "where": "FILE_START", "text": ""})
    if wide and pline:
        out.append({"id": "F29", "kind": "add a paragraph that holds markup: a path with backslashes, asterisks "
                                         "between digits, underscores, a link with parentheses, an entity, an "
                                         "emoji, a code span holding a backtick", "target": "prose",
                    "op": "insert_para_after_line", "where": pline, "text": MARKUP_LINE})
        out.append({"id": "F30", "kind": "the prose paragraph made a heading", "target": "prose", "op": "replace",
                    "where": pline, "text": "## " + pline})
        out.append({"id": "F31", "kind": "the prose paragraph made a list item", "target": "prose", "op": "replace",
                    "where": pline, "text": "- " + pline})
        out.append({"id": "F38", "kind": "the prose paragraph moved to the end of the content",
                    "target": "prose and the document", "op": "move_para_to_end", "where": pline})
        if pword:
            out.append({"id": "F40", "kind": "two edits far apart in one sync: a word of the prose line, and a "
                                             "paragraph at the end of the content", "target": "prose and the document",
                        "op": "both", "where": pword, "edits": [
                            {"op": "replace", "where": pword, "text": "CHANGED"},
                            {"op": "insert", "where": "FILE_END", "side": "after", "text": "\nENDLINE here.\n"}]})
        out.append({"id": "F43", "kind": "two trailing spaces added to the prose line and nothing else",
                    "target": "prose", "op": "replace", "where": pline, "text": pline + "  "})
        out.append({"id": "F44", "kind": "the first blank line doubled and nothing else", "target": "document",
                    "op": "replace", "where": "\n\n", "text": "\n\n\n"})
    x, target = (word, u) if word else (pword, "prose")
    n = {"nth": a["nth"]} if "nth" in a and word else {}
    if both and x:
        change = {"id": "D01", "kind": "change a word", "target": target, "op": "replace", "where": x,
                  "text": "CHANGED", "check": {"present": "CHANGED"}, **n}
        out.append({"id": "F62", "kind": "the same word changed on both sides, each to another text; `sync`, the "
                                         "markers taken out of the file with the file's side kept, `sync` again",
                    "target": target, "op": "replace", "where": x, "text": "OTHER", "with_doc": change,
                    "resolve": True, **n})
        out.append({"id": "F65", "kind": "the same word changed to the same text on both sides, then one `sync`",
                    "target": target, "op": "replace", "where": x, "text": "CHANGED", "with_doc": change, **n})
        if pword and word:
            out.append({"id": "F61", "kind": "a word of the unit changed in the Doc and a word of the prose in the "
                                             "file, then one `sync`", "target": "prose", "op": "replace",
                        "where": pword, "text": "FILESIDE", "with_doc": change})
        if line:
            out.append({"id": "F63", "kind": f"a line added after the same {u} line on both sides, then one `sync`",
                        "target": u, "op": "insert_line_after", "where": line, "text": a.get("add", "ADDEDLINE = 9"),
                        "with_doc": {"id": "D03", "kind": f"add a line after a {u} line by a paragraph break",
                                     "target": u, "op": "insert", "where": a.get("line"), "scope": "line_end",
                                     "by": PARA, "side": "after", "text": "\nDOCLINE",
                                     "check": {"present": "DOCLINE"}, **n}, **n})
            out.append({"id": "F64", "kind": f"a {u} line deleted in the Doc and a word of it changed in the file, "
                                             "then one `sync`", "target": u, "op": "replace", "where": x,
                        "text": "CHANGED",
                        "with_doc": {"id": "D05", "kind": f"delete a {u} line and the break that ends it",
                                     "target": u, "op": "delete", "where": a.get("line"), "scope": "line", **n},
                        **n})
        out.append({"id": "F66", "kind": "a paragraph added at the end of the content on both sides, then one "
                                         "`sync`", "target": "document", "op": "insert", "where": "FILE_END",
                    "side": "after", "text": "\nENDLINE of the file.\n",
                    "with_doc": {"id": "D09", "kind": "a paragraph at the end of the content by a paragraph break",
                                 "target": "document", "op": "insert", "where": "DOC_END", "by": PARA,
                                 "side": "after", "text": "\nENDLINE of the Doc.",
                                 "check": {"present": "ENDLINE of the Doc"}}})
    if alone and x:
        out.append({"id": "F70", "kind": "change a word, then `push` alone in place of `sync`", "target": target,
                    "op": "replace", "where": x, "text": "CHANGED", "command": "push", **n})
    return out


def box_edits(md: str, n: dict) -> list[dict]:
    """The edits of a task box alone, the commonest edit of a task list: each where the file has its needle."""
    kinds = (("F23", "tick an open box", "[ ]", "[x]"), ("F24", "untick a ticked box", "[x]", "[ ]"),
             ("F25", "an open box made a resolved box", "[ ]", "[-]"),
             ("F26", "a resolved box made a ticked box", "[-]", "[x]"))
    return [{"id": edit_id, "kind": kind, "target": "task box", "op": "replace", "where": where, "text": text,
             **(n if where == "[ ]" else {})} for edit_id, kind, where, text in kinds if where in md]


# Edits for the footer-on part alone: the Doc and the file hold a footer only there. In the record they are in the
# sample cases' `tool_footer`.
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
EXPECTED_REFUSED = {"D15": "expected refused: observed in the pilot, in all 32 cases of the raw layer"}

# ---- the features: the id's letters, the spec sections, the fixtures and the rows of docs/features.md each stands
# for. CommonMark is the spec 0.31.2, GFM the spec 0.29-gfm; a row is the Feature cell of the table "Markdown
# through Google's converter", word for word, which a test holds to that file.
FEATURES = {
    "code block": {"id": "CB", "commonmark": ("4.4 Indented code blocks", "4.5 Fenced code blocks", "2.2 Tabs"),
                   "gfm": ("4.4 Indented code blocks", "4.5 Fenced code blocks", "2.2 Tabs"), "fixtures": (),
                   "rows": ("Fenced code blocks (triple backtick)", "Language tag on a fence",
                            "Indentation, tabs, and blank lines inside a fenced block",
                            "Trailing whitespace inside a code line", "Indented code (four spaces)",
                            "Fenced code inside a list item", "Mermaid and other diagram fences")},
    "line endings": {"id": "LE", "commonmark": ("2.1 Characters and lines",), "gfm": ("2.1 Characters and lines",),
                     "fixtures": (), "rows": ()},
    "paragraph": {"id": "PA", "commonmark": ("4.8 Paragraphs", "4.9 Blank lines", "6.7 Hard line breaks",
                                             "6.8 Soft line breaks"),
                  "gfm": ("4.8 Paragraphs", "4.9 Blank lines", "6.12 Hard line breaks", "6.13 Soft line breaks"),
                  "fixtures": (), "rows": ("Soft line breaks inside a paragraph or list item",)},
    "heading": {"id": "HD", "commonmark": ("4.2 ATX headings", "4.3 Setext headings"),
                "gfm": ("4.2 ATX headings", "4.3 Setext headings"), "fixtures": (),
                "rows": ("Headings H1-H6", "Setext headings (underlined with `===` or `---`)")},
    "emphasis": {"id": "EM", "commonmark": ("6.2 Emphasis and strong emphasis",),
                 "gfm": ("6.4 Emphasis and strong emphasis",), "fixtures": (), "rows": ("Bold, italic, links",)},
    "strikethrough": {"id": "ST", "commonmark": (), "gfm": ("6.5 Strikethrough (extension)",), "fixtures": (),
                      "rows": ("Strikethrough `~~text~~`",)},
    "code span": {"id": "CS", "commonmark": ("6.1 Code spans", "3.1 Precedence"),
                  "gfm": ("6.3 Code spans", "3.1 Precedence"), "fixtures": (),
                  "rows": ("Inline code (single backtick)",
                           "Color chips in code spans (`#0969DA`, `rgb()`, `hsl()`)")},
    "link": {"id": "LK", "commonmark": ("6.3 Links", "4.7 Link reference definitions", "6.5 Autolinks"),
             "gfm": ("6.6 Links", "4.7 Link reference definitions", "6.8 Autolinks", "6.9 Autolinks (extension)"),
             "fixtures": (),
             "rows": ("Autolinks `<https://...>`, `<mailto:...>`",
                      "Bare URLs, `www.` names and e-mail addresses (GFM autolink extension)",
                      "Link titles `[text](url \"title\")`",
                      "Reference-style links `[text][ref]`, `[ref][]`, `[ref]` and their definitions")},
    "image": {"id": "IM", "commonmark": ("6.4 Images",), "gfm": ("6.7 Images",), "fixtures": (),
              "rows": ("Images `![alt](url \"title\")`",)},
    "list": {"id": "LI", "commonmark": ("5.2 List items", "5.3 Lists"), "gfm": ("5.2 List items", "5.4 Lists"),
             "fixtures": (),
             "rows": ("Nested bullet and numbered lists; a list starting at 5 keeps its start",
                      "Bullet markers `*`, `+`, `-`; numbering `1.` and `1)`; a start at 3; nested mixed markers",
                      "Two tight lists back to back with a blank line between",
                      "A list item right after a paragraph line, no blank line between",
                      "A loose list (a blank line between items)")},
    "task list": {"id": "TL", "commonmark": (), "gfm": ("5.3 Task list items (extension)",), "fixtures": (),
                  "rows": ("Checkboxes `- [ ]` / `- [x]`, including state ticked in the Docs UI",
                           "A resolved task line `- [-]`", "Nested checkbox under a checkbox at deeper levels")},
    "block quote": {"id": "BQ", "commonmark": ("5.1 Block quotes",), "gfm": ("5.1 Block quotes",), "fixtures": (),
                    "rows": ("Blockquotes, nested quotes, a list inside a quote",)},
    "table": {"id": "TB", "commonmark": (), "gfm": ("4.10 Tables (extension)",), "fixtures": (),
              "rows": ("Tables, including bold cells",)},
    "thematic break": {"id": "TH", "commonmark": ("4.1 Thematic breaks",), "gfm": ("4.1 Thematic breaks",),
                       "fixtures": (), "rows": ("Horizontal rules",)},
    "html": {"id": "HT", "commonmark": ("4.6 HTML blocks", "6.6 Raw HTML"),
             "gfm": ("4.6 HTML blocks", "6.10 Raw HTML", "6.11 Disallowed Raw HTML (extension)"), "fixtures": (),
             "rows": ("Raw HTML inside markdown: inline styles such as colour",
                      "Raw inline HTML tags `<b>`, `<em>`, `<br>`, `<span>`, `<script>`",
                      "HTML comments (`<!-- -->`)", "`<details>`")},
    "entities and escapes": {"id": "EN", "commonmark": ("2.4 Backslash escapes",
                                                        "2.5 Entity and numeric character references"),
                             "gfm": ("6.1 Backslash escapes", "6.2 Entity and numeric character references"),
                             "fixtures": (),
                             "rows": ("Escaped characters (`\\-`, `\\[`, `\\#`, `\\+`, `\\~`, `\\)`, `\\&` ...)",
                                      "Entity and numeric character references (`&amp;`, `&copy;`, `&#x1F600;`, "
                                      "`&nbsp;`)")},
    "footnote": {"id": "FN", "commonmark": (), "gfm": (), "fixtures": ("01",), "rows": ("Footnotes",)},
    "alert": {"id": "AL", "commonmark": (), "gfm": (), "fixtures": ("14",),
              "rows": ("Alerts (`> [!NOTE]`, `[!WARNING]`, `[!TIP]` pinned; `[!IMPORTANT]` and `[!CAUTION]` share "
                       "the syntax)",)},
    "math": {"id": "MA", "commonmark": (), "gfm": (), "fixtures": ("14",),
             "rows": ("Math: inline `$...$`, a `$$` block, a math fence",)},
    "front matter": {"id": "FM", "commonmark": (), "gfm": (), "fixtures": (), "rows": ()},
    "footer": {"id": "FT", "commonmark": (), "gfm": (), "fixtures": (), "rows": ()},
    "file group": {"id": "FG", "commonmark": (), "gfm": (), "fixtures": (), "rows": ()},
    "empty file": {"id": "EF", "commonmark": (), "gfm": (), "fixtures": (), "rows": ()},
    "text": {"id": "TX", "commonmark": ("6.9 Textual content", "2.3 Insecure characters", "2.2 Tabs"),
             "gfm": ("6.14 Textual content", "2.3 Insecure characters", "2.2 Tabs"), "fixtures": (),
             "rows": ("Tabs and Unicode in text: a tab, accented letters, CJK, emoji, curly quotes, an en dash",
                      "Emoji shortcodes (`:tada:`)", "Mentions, issue references and commit SHAs")},
}
FEATURE_OF = {f["id"]: name for name, f in FEATURES.items()}

# Every section of the two specs. One no feature above names is a hole, with the reason.
SPEC = {
    "commonmark": ("1.1 What is Markdown?", "1.2 Why is a spec needed?", "1.3 About this document",
                   "2.1 Characters and lines", "2.2 Tabs", "2.3 Insecure characters", "2.4 Backslash escapes",
                   "2.5 Entity and numeric character references", "3.1 Precedence",
                   "3.2 Container blocks and leaf blocks", "4.1 Thematic breaks", "4.2 ATX headings",
                   "4.3 Setext headings", "4.4 Indented code blocks", "4.5 Fenced code blocks", "4.6 HTML blocks",
                   "4.7 Link reference definitions", "4.8 Paragraphs", "4.9 Blank lines", "5.1 Block quotes",
                   "5.2 List items", "5.3 Lists", "6.1 Code spans", "6.2 Emphasis and strong emphasis", "6.3 Links",
                   "6.4 Images", "6.5 Autolinks", "6.6 Raw HTML", "6.7 Hard line breaks", "6.8 Soft line breaks",
                   "6.9 Textual content", "Appendix: A parsing strategy"),
    "gfm": ("1.1 What is GitHub Flavored Markdown?", "1.2 What is Markdown?", "1.3 Why is a spec needed?",
            "1.4 About this document", "2.1 Characters and lines", "2.2 Tabs", "2.3 Insecure characters",
            "3.1 Precedence", "3.2 Container blocks and leaf blocks", "4.1 Thematic breaks", "4.2 ATX headings",
            "4.3 Setext headings", "4.4 Indented code blocks", "4.5 Fenced code blocks", "4.6 HTML blocks",
            "4.7 Link reference definitions", "4.8 Paragraphs", "4.9 Blank lines", "4.10 Tables (extension)",
            "5.1 Block quotes", "5.2 List items", "5.2.1 Motivation", "5.3 Task list items (extension)", "5.4 Lists",
            "6.1 Backslash escapes", "6.2 Entity and numeric character references", "6.3 Code spans",
            "6.4 Emphasis and strong emphasis", "6.5 Strikethrough (extension)", "6.6 Links", "6.7 Images",
            "6.8 Autolinks", "6.9 Autolinks (extension)", "6.10 Raw HTML", "6.11 Disallowed Raw HTML (extension)",
            "6.12 Hard line breaks", "6.13 Soft line breaks", "6.14 Textual content"),
}
_ABOUT = "prose about the spec: it holds no markdown to send"
SECTION_HOLES = {
    "commonmark 1.1 What is Markdown?": _ABOUT, "commonmark 1.2 Why is a spec needed?": _ABOUT,
    "commonmark 1.3 About this document": _ABOUT,
    "commonmark 3.2 Container blocks and leaf blocks": "a definition of terms; what it defines is in the cases of 5.1 "
                                                       "to 5.3",
    "commonmark Appendix: A parsing strategy": "how a parser may work, not a feature",
    "gfm 1.1 What is GitHub Flavored Markdown?": _ABOUT, "gfm 1.2 What is Markdown?": _ABOUT,
    "gfm 1.3 Why is a spec needed?": _ABOUT, "gfm 1.4 About this document": _ABOUT,
    "gfm 3.2 Container blocks and leaf blocks": "a definition of terms; what it defines is in the cases of 5.1 to 5.4",
    "gfm 5.2.1 Motivation": "the reasons for the list item rule, with no markdown of its own",
}
# The rows of the converter table in docs/features.md that no case stands for, with the reason.
ROW_HOLES = {
    "Text typed in the Docs UI after a bold line": "typed in the Docs editor: a hand edit, and none is recorded yet",
    "Native Docs \"Code block\" building block": "made in the Docs editor only: the hand step H5, not recorded yet",
    "Comments and suggestions in the Doc": "a comment needs the Drive comments API or the editor, and a suggestion "
                                           "the editor: the hand step H7, not recorded yet",
}
# What step 1b's list of features asks and no case holds, with the reason.
HOLES = (
    "a file group: a case is one markdown file, and the recorder writes, resets and compares that one file; FG-001 "
    "holds only the line a file group's mark is written as",
    "every hand edit: the steps are HAND_STEPS, and the maintainer runs them (`record.py hand`)",
    "a comment made in the Doc, and a suggestion made through an API: neither is a request the recorder sends",
    "a Doc edit inside a footnote's text, a header or a footer of the Doc: the recorder reads and edits the body",
    "an edit that ticks a checkbox in the Doc: the Docs API has no request that does it (the hand step H8); the "
    "file side has it (F23 to F26)",
    "an item nested or moved out in the Doc: the Docs API nests by a tab typed before the item, which is no edit "
    "of the kind the editor's Tab key makes (the hand step H9); the file side has it (F35, F36)",
    "addition 70 of the review, an image whose address is a `data:` URI holding a PNG: the record's leak check "
    "reads a long base64 text as an id and the mask would store it as a digest, so the input could not be kept as "
    "it is; what Google answers with for an image is such an address, and IM-001 records it",
    "`--edits-only`; a Doc edit and a file edit in one sync outside the cases of BOTH_SIDES; `pull` and `push` "
    "outside the cases of FRESH; three or more commands in a row beyond edit, command, `sync`",
    "an edit of any kind on the cases of the tier IMPORT, and all but six on the tier CORE (`TIERS`)",
    "an image whose address Google cannot fetch is IM-003 alone; an image by upload, a drawing and a chart are "
    "made in the editor (the hand step H15)",
    "a file near the Docs size limit: TX-581 and TX-592 are the longest, about a megabyte",
    "the branches of push_form, normalize, _fold_code_runs, replay and plan_edits no case reaches: the recorder's "
    "`coverage` writes them to record/_coverage.json after the recording",
)

DEFAULT_PROSE = {"prose_word": "before", "prose_line": "Para before the block."}
DEFAULT_CODE = {"word": "alpha", "line": "alpha = 1", "last": "gamma = 3"}
WHY = {"FULL": "one of the first cases of its feature or structure, so every edit is tried",
       "CORE": "a variation of a feature a FULL case holds: the import and six edits",
       "IMPORT": "a hostile or combined input: what the import and a `sync` with no change make of it"}


# The FULL cases that take the edits made on the prose paragraph and at the Doc's end too (`more_doc_edits`): the
# first FULL case of each feature, and the case of three blocks.
WIDE = ("CB-001", "CB-501", "PA-001", "HD-001", "EM-001", "ST-001", "CS-001", "LK-001", "IM-001", "LI-001", "TL-001",
        "BQ-001", "TB-001", "TH-001", "HT-001", "EN-001", "FN-001", "AL-001", "MA-001", "FM-001", "FT-001", "TX-001")
# The FULL cases that take a Doc edit and a file edit before one `sync`.
BOTH_SIDES = ("CB-001", "CB-018", "CB-501", "HD-001", "LI-001", "TB-001", "TL-001", "PA-001", "LK-001", "EN-002")
# The cases whose scenarios are run on a Doc of their own too (see the samples below); they also take `pull` and
# `push` alone.
FRESH = ("CB-001", "CB-018", "CB-501", "HD-001", "LI-001", "TB-001")


def case(id: str, title: str, markdown: str, anchors: dict | None = None, without: tuple = (),
         own_doc: tuple = (), own_file: tuple = (), layers: tuple = ("raw", "tool"), unit: str = "code",
         tier: str = "FULL", why: str = "", covers: str = "", open_ended: bool = False,
         alone: str = "", footer: bool | None = None) -> dict:
    """One case. `anchors` are the needles of its edits, over the defaults (the code's, for the unit `code`, and
    the prose's); `without` names anchors the case lacks; `own_doc` and `own_file` are edits of its own, after
    the standard ones. `open_ended` says the markdown swallows whatever follows it, so the combined run puts it
    last in its text; `alone`, why it is in no combined text at all. `footer`: whether the case gets the
    footer-on part (default: every case of the tool layer)."""
    a = {**DEFAULT_PROSE, **(DEFAULT_CODE if unit == "code" else {}), **(anchors or {})}
    a = {k: v for k, v in a.items() if k not in without and v is not None}
    once = bool(a.get("line")) and markdown.count(a["line"]) == 1
    docs, files = doc_edits(a, unit, once), file_edits(a, unit)
    if tier == "FULL":
        docs += more_doc_edits(a, unit, id in WIDE, id in FRESH)
        files += more_file_edits(a, unit, markdown, id in WIDE, id in BOTH_SIDES, id in FRESH)
    elif tier == "CORE":
        unit_edits = any(e["id"] in CORE_DOC for e in docs)
        docs = [e for e in docs if e["id"] in (CORE_DOC if unit_edits else CORE_DOC_PROSE)]
        files = [e for e in files if e["id"] in (CORE_FILE if unit_edits else CORE_FILE_PROSE)]
    elif tier == "IMPORT":
        docs, files, own_doc, own_file = [], [], (), ()
    if "nth" in a:
        for e in docs + files:
            if e["id"] in UNIT_NTH:
                e["nth"] = a["nth"]
    if unit == "task item" and tier != "IMPORT":
        files += box_edits(markdown, {"nth": a["nth"]} if "nth" in a else {})
    return {"id": id, "feature": FEATURE_OF[id.split("-")[0]], "title": title, "tier": tier,
            "why": why or WHY[tier], "covers": covers or title, "markdown": markdown, "anchors": a, "unit": unit,
            "layers": list(layers), "open_ended": open_ended, "alone": alone,
            "footer": "tool" in layers if footer is None else footer,
            "doc_edits": docs + list(own_doc), "file_edits": files + list(own_file)}


def indented(code: str, prefix: str) -> str:
    return "".join(prefix + line + "\n" for line in code.rstrip("\n").split("\n"))


def fence(code: str = CODE, info: str = "python", ticks: str = "```", close: str | None = None) -> str:
    return f"{ticks}{info}\n{code}{ticks if close is None else close}\n"


def mid(*lines: str) -> str:
    """Code whose first and last lines are the ones the standard edits look for, the given lines between them."""
    return "alpha = 1\n" + "".join(line + "\n" for line in lines) + "gamma = 3\n"


NO_PROSE = ("prose_word", "prose_line")
NO_UNIT = ("word", "line", "last")
AFTER_ANCHORS = {"prose_word": "after", "prose_line": "Para after the block."}
PILOT = "a case of the pilot, step 1a, kept as it was"

# ---- the pilot's cases, step 1a: 32 code block cases and 3 of line endings, each with every edit
CASES: list[dict] = [
    case("CB-001", "a fence at the margin, with a language", BEFORE + fence() + AFTER, why=PILOT),
    case("CB-002", "a fence at the margin, no language", BEFORE + fence(info="") + AFTER, why=PILOT),
    case("CB-003", "a fence indented one space", BEFORE + indented(fence(), " ") + AFTER, why=PILOT),
    case("CB-004", "a fence indented two spaces", BEFORE + indented(fence(), "  ") + AFTER, why=PILOT),
    case("CB-005", "a fence indented three spaces", BEFORE + indented(fence(), "   ") + AFTER, why=PILOT),
    case("CB-006", "a tilde fence", BEFORE + fence(ticks="~~~") + AFTER, why=PILOT),
    case("CB-007", "a four-space indented code block", BEFORE + indented(CODE, "    ") + AFTER, why=PILOT),
    case("CB-008", "a tab-indented code block", BEFORE + indented(CODE, "\t") + AFTER, why=PILOT),
    case("CB-009", "code holding markdown and HTML characters",
         BEFORE + fence("alpha = 1\n# not a heading *star* _under_ [link](url) `tick`\n"
                        "<div class=\"x\">&amp; &lt;b&gt; <!-- c --></div>\ngamma = 3\n") + AFTER, why=PILOT),
    case("CB-010", "code holding backslashes",
         BEFORE + fence("alpha = 1\npath = C:\\dir\\file \\* \\_ \\\\ \\n end\ngamma = 3\n") + AFTER, why=PILOT),
    case("CB-011", "code holding trailing spaces",
         BEFORE + fence("alpha = 1\nbeta = 2  \ngamma = 3 \ndelta = 4\n") + AFTER, {"last": "delta = 4"},
         why=PILOT),
    case("CB-012", "code holding a tab, at a line's start and inside a line",
         BEFORE + fence("alpha = 1\n\tbeta = 2\ngamma\t= 3\ndelta = 4\n") + AFTER, {"last": "delta = 4"},
         why=PILOT),
    case("CB-013", "blank lines at the start, in the middle and at the end of the code",
         BEFORE + fence("\nalpha = 1\n\nbeta = 2\n\n") + AFTER, {"last": "beta = 2"}, why=PILOT,
         own_doc=({"id": "D90", "kind": "text on a blank code line", "target": "code", "op": "insert",
                   "where": "alpha = 1\n", "side": "after", "text": "FILLED", "check": {"present": "FILLED"},
                   "alts": [{"where": "alpha = 1" + VT, "note": "a code run: the blank line follows U+000B"}]},)),
    case("CB-014", "a code line of spaces only", BEFORE + fence("alpha = 1\n    \nbeta = 2\ngamma = 3\n") + AFTER,
         why=PILOT),
    case("CB-015", "a four-backtick fence holding a three-backtick one",
         BEFORE + fence("alpha = 1\n```python\nbeta = 2\n```\ngamma = 3\n", "markdown", "````") + AFTER, why=PILOT),
    case("CB-016", "an empty fence", BEFORE + fence("", "") + AFTER, without=NO_UNIT, why=PILOT,
         own_doc=({"id": "D91", "kind": "a first code line in an empty block: by a paragraph break after the "
                                        "opening mark, or as text in the empty paragraph where the Doc holds no "
                                        "mark", "target": "mark",
                   "op": "insert", "where": MARK, "by": PARA, "side": "after", "text": "\nINSIDE",
                   "check": {"present": "INSIDE"},
                   "alts": [{"where": "Para before the block.\n", "text": "INSIDE",
                             "note": "the Doc holds no block: the empty paragraph where the file has it"}]},)),
    case("CB-017", "a one-line fence", BEFORE + fence("alpha = 1\n") + AFTER, {"last": "alpha = 1"}, why=PILOT),
    case("CB-018", "a fence inside a bullet item",
         BEFORE + "- Item one holds a block:\n\n" + indented(fence(), "  ") + "\n- Item two.\n" + AFTER, why=PILOT),
    case("CB-019", "a fence inside an ordered item",
         BEFORE + "1. Item one holds a block:\n\n" + indented(fence(), "   ") + "\n2. Item two.\n" + AFTER,
         why=PILOT),
    case("CB-020", "a fence inside a task box",
         BEFORE + "- [ ] Task one holds a block:\n\n" + indented(fence(), "  ") + "\n- [ ] Task two.\n" + AFTER,
         why=PILOT),
    case("CB-021", "a fence two list levels deep",
         BEFORE + "- Outer item:\n  - Inner item holds a block:\n\n" + indented(fence(), "    ")
         + "\n- Outer two.\n" + AFTER, why=PILOT),
    case("CB-022", "a fence in a blockquote",
         "> Quote before.\n>\n" + indented(fence(), "> ") + ">\n> Quote after.\n",
         {"prose_line": "Quote before."}, why=PILOT),
    case("CB-023", "a fence with no blank line before or after",
         "Para before the block.\n" + fence() + "Para after the block.\n", why=PILOT),
    case("CB-024", "two fences back to back",
         fence("alpha = 1\nbeta = 2\n") + fence("gamma = 3\ndelta = 4\n", "text"),
         {"last": "beta = 2"}, without=NO_PROSE, why=PILOT,
         own_doc=({"id": "D92", "kind": "text between two blocks back to back: right after the first block's "
                                        "closing mark U+E907, or right after its last line where the Doc holds no "
                                        "mark", "target": "mark",
                   "op": "insert", "where": MARK, "nth": 2, "side": "after", "text": "QQBETWEEN",
                   "check": {"present": "QQBETWEEN"},
                   "alts": [{"where": "beta = 2", "nth": 1,
                             "note": "the Doc holds no mark: right after the first block's last line"}]},)),
    case("CB-025", "an info string with more than a language",
         BEFORE + fence(info="python title=\"example.py\" {1,3}") + AFTER, why=PILOT),
    case("CB-026", "an unknown language", BEFORE + fence(info="nosuchlang") + AFTER, why=PILOT),
    case("CB-027", "a fence never closed", BEFORE + "```python\n" + CODE, open_ended=True, why=PILOT),
    case("CB-028", "an indented code block holding an escaped fence line",
         BEFORE + indented("\\`\\`\\`python\n" + CODE + "\\`\\`\\`\n", "    ") + AFTER, why=PILOT),
    case("CB-029", "a code block as the first thing in the file", fence() + AFTER, AFTER_ANCHORS, why=PILOT),
    case("CB-030", "a code block as the last thing in the file", BEFORE + fence(), why=PILOT),
    case("CB-031", "a code span line right before and right after a fence",
         BEFORE + "`span line one`\n" + fence() + "`span line two`\n" + AFTER, why=PILOT),
    case("CB-032", "a paragraph of two lines before a fence",
         "Para before the block.\nIts second line.\n\n" + fence() + AFTER, {"prose_next": "Its second line."},
         why=PILOT),
    case("LE-001", "a lone CR inside a code line", BEFORE + fence("alpha = 1\rtail\nbeta = 2\ngamma = 3\n") + AFTER,
         {"word": "beta", "line": "beta = 2"}, layers=("tool",), why=PILOT,
         covers="risk table, the tool judges the tool: read_md() folds a lone CR"),
    case("LE-002", "a lone CR inside a paragraph", "Para before\rthe block.\n\n" + fence() + AFTER,
         {"prose_word": "block", "prose_line": "the block."}, layers=("tool",), why=PILOT,
         covers="risk table, the tool judges the tool: read_md() folds a lone CR"),
    case("LE-003", "a vertical tab U+000B inside a paragraph", "Para before" + VT + "the block.\n\n" + fence() + AFTER,
         {"prose_word": "block", "prose_line": "the block."}, layers=("tool",), why=PILOT,
         covers="risk table, the tool judges the tool: diff() splits a line on a vertical tab"),
]


# ---- the code block variations, by function. Each list is in the order of step 1b's list of what to vary; an id
# is its place in its list, so a new variation goes at a list's end and no id moves.

LANGUAGES = ("python", "py", "javascript", "js", "typescript", "ts", "java", "c", "cpp", "c++", "csharp", "cs", "go",
             "rust", "ruby", "rb", "php", "swift", "kotlin", "scala", "bash", "sh", "shell", "zsh", "powershell",
             "sql", "html", "css", "xml", "json", "yaml", "yml", "toml", "markdown", "md", "diff", "text",
             "plaintext", "dockerfile", "makefile")
ODD_INFOS = (("Python", "a capital letter"), ("PYTHON", "all capitals"), ("c#", "a `#`"), ("objective-c", "a hyphen"),
             (" python", "a space before it"), ("python ", "a space after it"),
             ("{.python .numberLines}", "an attribute block"), ("python:app.py", "a colon and a file name"),
             ("python,linenos", "a comma"), ("lang=python", "a key and a value"),
             ("\u043f\u0438\u0442\u043e\u043d", "Cyrillic letters"), ("py\\thon &amp; <b>", "a backslash, an "
                                                                                            "entity and a tag"),
             ("x" * 200, "200 characters"), ("123", "digits only"))
PUNCTUATION = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"  # every ASCII punctuation character, in code order
PUNCT_NAMES = {"`": "a backtick", "\\": "a backslash", "|": "a vertical bar", "<": "a less-than sign",
               "&": "an ampersand", "*": "an asterisk", "_": "an underscore", "#": "a number sign"}


def punct_lines(chars: str) -> str:
    """Each character alone on a line, then at the start, in the middle and at the end of a line."""
    return mid(*(line for ch in chars for line in (ch, f"{ch} lead", f"mid{ch}dle", f"trail {ch}")))


def _in(md: str) -> str:
    """A block between the two paragraphs every standard edit of the prose looks for."""
    return BEFORE + md + AFTER


def fence_cases() -> list[tuple]:
    """Fence character and length, and what closes a fence: (title, markdown, options)."""
    four = "alpha = 1\n```\nbeta = 2\n```\ngamma = 3\n"
    tildes = "alpha = 1\n~~~\nbeta = 2\n~~~\ngamma = 3\n"
    return [
        ("a four-backtick fence", _in(fence(ticks="````")), {}),
        ("a five-backtick fence", _in(fence(ticks="`````")), {}),
        ("a four-tilde fence", _in(fence(ticks="~~~~")), {}),
        ("a tilde fence holding backtick fence lines", _in(fence(four, ticks="~~~")), {}),
        ("a backtick fence holding tilde fence lines", _in(fence(tildes)), {}),
        ("a closing fence longer than the opening one", _in(fence(close="`````")), {}),
        ("a closing fence shorter than the opening one, so never closed", BEFORE + fence(ticks="````", close="```"),
         {"open_ended": True}),
        ("a closing fence followed by spaces", _in(fence(close="```   ")), {}),
        ("a closing fence followed by text, so no closer", BEFORE + fence(close="``` end"), {"open_ended": True}),
        ("a backtick fence whose info string holds a backtick, so no fence", _in(fence(info="py`thon")), {}),
        ("a tilde fence whose info string holds backticks", _in(fence(info="py`th`on", ticks="~~~")), {}),
        ("opened by backticks and closed by tildes, so never closed", BEFORE + fence(close="~~~"),
         {"open_ended": True}),
        ("spaces between the fence and the language", _in(fence(info="   python")), {}),
        ("three backticks, code and three backticks on one line", _in("```alpha = 1```\n"),
         {"anchors": {"last": None}}),
        ("a three-tilde fence with no language", _in(fence(info="", ticks="~~~")), {}),
        ("a ten-backtick fence", _in(fence(ticks="`" * 10)), {}),
    ]


def indent_cases() -> list[tuple]:
    """Indent 0 to 3 of a fence against its closer and its code, and indented code at 4 and more."""
    return [
        ("a fence at the margin whose closer is indented three spaces", _in("```python\n" + CODE + "   ```\n"), {}),
        ("a fence indented three spaces whose closer is at the margin", _in("   ```python\n" + CODE + "```\n"), {}),
        ("a fence indented two spaces, its code at the margin", _in("  ```python\n" + CODE + "  ```\n"), {}),
        ("a fence indented two spaces, its code indented six", _in("  ```python\n" + indented(CODE, "      ")
                                                                 + "  ```\n"), {}),
        ("a fence indented four spaces with its code, so indented code holding fence lines",
         _in(indented(fence(), "    ")), {}),
        ("a closer indented four spaces, so no closer", BEFORE + "```python\n" + CODE + "    ```\n",
         {"open_ended": True}),
        ("a fence indented by a tab, so indented code", _in(indented(fence(), "\t")), {}),
        ("code indented five spaces", _in(indented(CODE, "     ")), {}),
        ("code indented eight spaces", _in(indented(CODE, "        ")), {}),
        ("code indented by a tab and two spaces", _in(indented(CODE, "\t  ")), {}),
        ("code indented by two spaces and a tab", _in(indented(CODE, "  \t")), {}),
        ("indented lines right after a paragraph line, so no code", "Para before the block.\n"
         + indented(CODE, "    ") + AFTER, {}),
        ("indented code in two chunks, a blank line between", _in(indented("alpha = 1\nbeta = 2\n", "    ") + "\n"
                                                                  + indented("gamma = 3\n", "    ")), {}),
        ("indented code whose lines are indented further", _in("    alpha = 1\n        beta = 2\n            deep = 0\n"
                                                               "    gamma = 3\n"), {}),
        ("indented code holding tilde fence lines", _in(indented("~~~\n" + CODE + "~~~\n", "    ")), {}),
        ("indented code right before a fence", _in(indented("alpha = 1\n", "    ") + "\n"
                                                   + fence("beta = 2\ngamma = 3\n")), {}),
        ("indented code that ends in lines of spaces", _in(indented(CODE, "    ") + "    \n      \n"), {}),
        ("a fence right after indented code, no blank line", _in(indented("alpha = 1\n", "    ")
                                                                 + fence("beta = 2\ngamma = 3\n")), {}),
    ]


def info_cases() -> list[tuple]:
    """Info strings: forty common language names on the raw layer, where Google reads them, then the odd ones."""
    raw = {"tier": "IMPORT", "layers": ("raw",),
           "why": "md2gdoc sends no info string, so what Google makes of one is asked of Google alone: no Doc"}
    out = [(f"the language `{name}`", _in(fence(info=name)), dict(raw)) for name in LANGUAGES]
    out += [("the language `js`, on both layers", _in(fence(info="js")), {}),
            ("a mermaid fence", _in(fence("graph TD;\n    alpha-->beta;\n    alpha-->gamma;\n", "mermaid")),
             {"anchors": {"line": "alpha-->beta;", "last": "alpha-->gamma;"}})]
    for n, (info, what) in enumerate(ODD_INFOS):
        both = n in (0, 6, 10)  # one of each kind goes through md2gdoc too
        out.append((f"an info string with {what}", _in(fence(info=info)),
                    {"tier": "IMPORT"} if both else dict(raw)))
    return out


def content_cases() -> list[tuple]:
    """What the code holds: punctuation, markdown, HTML, whitespace, blank lines, long lines, Unicode, line ends."""
    out: list[tuple] = []
    for n, chars in enumerate((PUNCTUATION[:11], PUNCTUATION[11:21], PUNCTUATION[21:]), 1):
        out.append((f"code holding ASCII punctuation, part {n} of 3: {chars}", _in(fence(punct_lines(chars))), {}))
    raw = {"tier": "IMPORT", "layers": ("raw",), "why": "one character alone, for what Google does with it: no Doc; "
                                                        "the three cases before these send them through md2gdoc"}
    out += [(f"code holding U+{ord(ch):04X} `{ch}` alone on a line and in three places of a line",
             _in(fence(punct_lines(ch))), dict(raw)) for ch in PUNCTUATION]
    out += [(f"code holding {name} alone on a line and in three places of a line, on both layers",
             _in(fence(punct_lines(ch))), {}) for ch, name in PUNCT_NAMES.items()]
    out += [
        ("code holding a backtick pair, a doubled pair and a tripled run inside a line",
         _in(fence(mid("one `tick` here", "two ``ticks`` here", "three ```run``` here"))), {}),
        ("a tilde fence holding lines of backticks only", _in(fence(mid("`", "``", "```", "````"), ticks="~~~")), {}),
        ("code lines that open and close with a backtick", _in(fence(mid("`whole line`", "`open only", "close only`"))),
         {}),
        ("code holding a backtick next to spaces and at a line's two ends",
         _in(fence(mid("` lead", "trail `", " ` ", "a ` b"))), {}),
        ("code lines that end in a backslash", _in(fence(mid("ends in one \\", "ends in two \\\\", "\\", "\\`"))), {}),
        ("code holding heading lines", _in(fence(mid("# one", "## two", "Title", "=====", "Sub", "-----"))), {}),
        ("code holding list and task lines", _in(fence(mid("- item", "* item", "+ item", "1. one", "2) two",
                                                           "- [ ] box", "- [x] done"))), {}),
        ("code holding quote and alert lines", _in(fence(mid("> quoted", "> > nested", "> [!NOTE]", "> note"))), {}),
        ("code holding table lines", _in(fence(mid("| a | b |", "| --- | --- |", "| 1 | 2 |"))), {}),
        ("code holding rule and front matter lines", _in(fence(mid("---", "***", "___", "+++", "title: x", "---"))),
         {}),
        ("code holding link, image, footnote and definition lines",
         _in(fence(mid("[text](https://example.com/x)", "![alt](https://example.com/x.png)", "note[^1]",
                       "[^1]: the note", "[ref]: https://example.com/ref", "<https://example.com/auto>"))), {}),
        ("code holding emphasis and strikethrough marks", _in(fence(mid("**bold** *italic* ~~struck~~",
                                                                        "__bold__ _italic_ ***both***"))), {}),
        ("code holding HTML comment and tag lines", _in(fence(mid("<!-- a comment -->", "<br>", "</div>",
                                                                  "<details><summary>s</summary>", "</details>"))),
         {}),
        ("code holding entities", _in(fence(mid("&amp; &lt; &gt; &quot; &nbsp; &copy;", "&#169; &#x1F600; &#0;",
                                                "&nosuch; &amp;amp;"))), {}),
        ("code holding a script tag", _in(fence(mid("<script>alert(1)</script>", "<style>p{}</style>"))), {}),
        ("code holding tabs at a line's end, doubled and alone", _in(fence(mid("ends in a tab\t", "two\t\ttabs",
                                                                               "\t", "\t\tdeep"))), {}),
        ("code lines with one, two, three and eight trailing spaces",
         _in(fence(mid("one ", "two  ", "three   ", "eight        "))), {}),
        ("code lines indented one to eight spaces", _in(fence(mid(" one", "  two", "   three", "    four",
                                                                  "        eight"))), {}),
        ("code whose first line is blank", _in(fence("\n" + CODE)), {}),
        ("code whose last line is blank", _in(fence(CODE + "\n")), {}),
        ("code with two blank lines in the middle", _in(fence("alpha = 1\n\n\ngamma = 3\n")), {}),
        ("code that ends in three blank lines", _in(fence(CODE + "\n\n\n")), {}),
        ("a fence holding blank lines only", _in(fence("\n\n\n")), {"tier": "IMPORT"}),
        ("a fence holding lines of spaces and a tab only", _in(fence("   \n\t\n  \n")), {"tier": "IMPORT"}),
        ("a code line of 200 characters", _in(fence(mid(" ".join(["word"] * 40)))), {}),
        ("a code line of 1,000 characters", _in(fence(mid(" ".join(["word"] * 200)))), {}),
        ("a code line of 5,000 characters", _in(fence(mid(" ".join(["word"] * 1000)))), {"tier": "IMPORT"}),
        ("a block of 120 code lines", _in(fence(mid(*(f"line{n} = {n}" for n in range(118))))), {}),
        ("code holding combining marks", _in(fence(mid("cafe\u0301 = 1", "n\u0303 a\u0308\u0304 = 2"))), {}),
        ("code holding emoji: one unit, two units, a joined family, a flag, a skin tone",
         _in(fence(mid("sun \u2600 = 1", "grin \U0001F600 = 2",
                       "family \U0001F468\u200D\U0001F469\u200D\U0001F467 = 3", "flag \U0001F1E8\U0001F1E6 = 4",
                       "wave \U0001F44B\U0001F3FD = 5"))), {}),
        ("code holding right-to-left text and direction marks",
         _in(fence(mid("\u05e9\u05dc\u05d5\u05dd = 1", "\u0645\u0631\u062d\u0628\u0627 = 2",
                       "a\u200eb\u200fc = 3", "over\u202eride\u202c = 4"))), {}),
        ("code holding no-break spaces", _in(fence(mid("nb\u00a0sp = 1", "narrow\u202fnb = 2", "fig\u2007ure = 3",
                                                       "\u00a0lead and trail\u00a0"))), {}),
        ("code holding zero-width characters", _in(fence(mid("zw\u200bsp = 1", "zw\u200cnj = 2", "zw\u200dj = 3",
                                                             "word\u2060joiner = 4", "bom\ufeffmid = 5"))), {}),
        ("code holding CJK and full-width characters", _in(fence(mid("\u4e2d\u6587 = 1", "\u65e5\u672c\u8a9e = 2",
                                                                     "\uff21\uff22\uff23 = 3"))), {"tier": "IMPORT"}),
        ("code holding U+2028 and U+2029 inside a line", _in(fence(mid("line\u2028sep = 1", "para\u2029sep = 2"))),
         {"tier": "IMPORT"}),
        ("code holding U+0085 and a form feed inside a line", _in(fence(mid("next\u0085line = 1",
                                                                            "form\u000cfeed = 2"))),
         {"tier": "IMPORT"}),
        ("code holding control characters U+0001, U+0008, U+001B and U+007F",
         _in(fence(mid("soh\u0001 = 1", "bs\u0008 = 2", "esc\u001b[0m = 3", "del\u007f = 4"))), {"tier": "IMPORT"}),
        ("code holding U+0000", _in(fence(mid("nul\u0000here = 1"))), {"tier": "IMPORT"}),
        ("a vertical tab inside a code line, on the raw layer", _in(fence(mid("left" + VT + "right = 1"))),
         {"tier": "IMPORT", "layers": ("raw",), "why": "the pilot's hole: LE-003 is of the tool layer alone"}),
        ("a lone CR inside a code line, on the raw layer", _in(fence(mid("left\rright = 1"))),
         {"tier": "IMPORT", "layers": ("raw",), "why": "the pilot's hole: LE-001 is of the tool layer alone"}),
        ("a whole file with CRLF line ends", _in(fence()).replace("\n", "\r\n"), {}),
        ("CRLF line ends inside the block only", BEFORE + fence().replace("\n", "\r\n") + AFTER, {"tier": "IMPORT"}),
        ("a whole file with lone CR line ends", _in(fence()).replace("\n", "\r"), {"tier": "IMPORT"}),
        ("a file that does not end in a newline, the closing fence last", BEFORE + fence().rstrip("\n"),
         {"tier": "IMPORT"}),
    ]
    return out


HEAD, BULLETS, NUMBERS = "## A heading\n", "- Item one.\n- Item two.\n", "1. Item one.\n2. Item two.\n"
TASKS, QUOTE, RULE = "- [ ] Task one.\n- [x] Task two.\n", "> A quoted line.\n", "---\n"
TABLE = "| Name | Value |\n| --- | --- |\n| one | two |\n"
HTML = "<div class=\"box\">\nAn HTML block.\n</div>\n"


def position_cases() -> list[tuple]:
    """Where the block is: first, last, after and before each other kind of block, inside lists and quotes."""
    out: list[tuple] = []
    kinds = (("a heading", HEAD), ("a bullet list", BULLETS), ("an ordered list", NUMBERS), ("a task list", TASKS),
             ("a quote", QUOTE), ("a table", TABLE), ("a rule", RULE), ("an HTML block", HTML),
             ("a paragraph that ends in a hard break", "A line that ends in two spaces  \nand its second line.\n"),
             ("an image on a line of its own", "![alt](https://github.githubassets.com/favicons/favicon.png)\n"))
    out += [(f"a fence after {name}, a blank line between", BEFORE + md + "\n" + fence() + AFTER, {})
            for name, md in kinds]
    out += [(f"a fence before {name}, a blank line between", BEFORE + fence() + "\n" + md + AFTER, {})
            for name, md in kinds[:1] + kinds[1:2] + kinds[4:7]]
    out += [
        ("a fence right after a heading, no blank line", BEFORE + HEAD + fence() + AFTER, {}),
        ("a fence at the margin right after a list item, no blank line", BEFORE + BULLETS + fence() + AFTER, {}),
        ("a heading right after a fence, no blank line", BEFORE + fence() + HEAD + AFTER, {}),
        ("a fence right after a table, no blank line", BEFORE + TABLE + fence() + AFTER, {}),
        ("a table right after a fence, no blank line", BEFORE + fence() + TABLE + AFTER, {}),
        ("a fence at the margin right after a quote line, no blank line", BEFORE + QUOTE + fence() + AFTER, {}),
        ("a file that is one fence and nothing else", fence(), {"without": NO_PROSE}),
        ("a file that is one fence, with no newline after the closer", fence().rstrip("\n"),
         {"tier": "IMPORT", "without": NO_PROSE}),
        ("a fence three bullet levels deep", BEFORE + "- Outer item:\n  - Middle item:\n    - Inner item:\n\n"
         + indented(fence(), "      ") + "\n- Outer two.\n" + AFTER, {}),
        ("a fence two ordered levels deep", BEFORE + "1. Outer item:\n   1. Inner item:\n\n"
         + indented(fence(), "      ") + "\n2. Outer two.\n" + AFTER, {}),
        ("a fence three ordered levels deep", BEFORE + "1. Outer item:\n   1. Middle item:\n      1. Inner item:\n\n"
         + indented(fence(), "         ") + "\n2. Outer two.\n" + AFTER, {}),
        ("a fence under a task box two levels deep", BEFORE + "- [ ] Outer task:\n  - [ ] Inner task:\n\n"
         + indented(fence(), "    ") + "\n- [ ] Outer two.\n" + AFTER, {}),
        ("a fence inside a bullet item, no blank line before it", BEFORE + "- Item one holds a block:\n"
         + indented(fence(), "  ") + "- Item two.\n" + AFTER, {}),
        ("a fence that opens on the bullet's own line", BEFORE + "- ```python\n" + indented(CODE + "```\n", "  ")
         + "- Item two.\n" + AFTER, {}),
        ("a fence under an ordered item, indented two spaces where the item's text starts at three",
         BEFORE + "1. Item one holds a block:\n\n" + indented(fence(), "  ") + "\n2. Item two.\n" + AFTER, {}),
        ("indented code inside a bullet item", BEFORE + "- Item one holds code:\n\n" + indented(CODE, "      ")
         + "\n- Item two.\n" + AFTER, {}),
        ("a fence in a quote two levels deep", "> Quote before.\n>\n> > Inner quote.\n> >\n"
         + indented(fence(), "> > ") + ">\n> Quote after.\n", {"anchors": {"prose_line": "Quote before."}}),
        ("a fence in a quote inside a bullet item", BEFORE + "- Item one holds a quote:\n\n"
         + indented(fence(), "  > ") + "\n- Item two.\n" + AFTER, {}),
        ("a fence in a bullet item inside a quote", "> Quote before.\n>\n> - Item one holds a block:\n>\n"
         + indented(fence(), ">   ") + ">\n> Quote after.\n", {"anchors": {"prose_line": "Quote before."}}),
        ("a fence in a nested quote inside a bullet item", BEFORE + "- Item one holds a quote:\n\n"
         + "  > Outer quote.\n  >\n" + indented(fence(), "  > > ") + "\n- Item two.\n" + AFTER, {}),
        ("a fence in a quote whose mark has no space after it", "> Quote before.\n>\n" + indented(fence(), ">")
         + ">\n> Quote after.\n", {"anchors": {"prose_line": "Quote before."}}),
        ("a fence opened in a quote, its later lines without the quote mark", BEFORE + "> ```python\n" + CODE
         + "```\n" + AFTER, {"tier": "IMPORT"}),
        ("fence lines inside a table cell", BEFORE + "| Name | Value |\n| --- | --- |\n| ```python | alpha = 1 |\n"
         "| ``` | two |\n" + AFTER, {"tier": "IMPORT"}),
        ("a fence inside a footnote's text", BEFORE + "A line with a note[^1].\n\n[^1]: The note holds a block:\n\n"
         + indented(fence(), "    ") + AFTER, {"tier": "IMPORT"}),
        ("a fence inside a details block", BEFORE + "<details>\n<summary>More</summary>\n\n" + fence()
         + "\n</details>\n" + AFTER, {}),
        ("a fence inside an alert", "> [!NOTE]\n> Quote before.\n>\n" + indented(fence(), "> ")
         + "\nPara after the block.\n", {"anchors": {"prose_line": "Quote before."}}),
    ]
    return out


def adjacency_cases() -> list[tuple]:
    """Blocks next to blocks, and fences that are unclosed, mismatched or nested."""
    two = fence("alpha = 1\nbeta = 2\n")
    return [
        ("two fences, a blank line between", _in(two + "\n" + fence("gamma = 3\ndelta = 4\n", "text")),
         {"anchors": {"last": "beta = 2"}}),
        ("a backtick fence then a tilde fence, back to back", _in(two + fence("gamma = 3\ndelta = 4\n", "", "~~~")),
         {"anchors": {"last": "beta = 2"}}),
        ("three fences back to back", _in(fence("alpha = 1\n") + fence("beta = 2\n", "") + fence("gamma = 3\n",
                                                                                                 "text")),
         {"anchors": {"last": "alpha = 1"}}),
        ("a code span line, a blank line, a fence, a blank line, a code span line",
         _in("`span line one`\n\n" + fence() + "\n`span line two`\n"), {}),
        ("two code span lines in a row, then a fence", _in("`span line one`\n`span line two`\n\n" + fence()), {}),
        ("two indented blocks, a paragraph between", _in(indented("alpha = 1\n", "    ") + "\nA paragraph between.\n\n"
                                                         + indented("gamma = 3\n", "    ")), {}),
        ("a fence never closed, inside a bullet item", BEFORE + "- Item one holds a block:\n\n  ```python\n"
         + indented(CODE, "  ") + "\n- Item two.\n" + AFTER, {}),
        ("a fence never closed, inside a quote", "> Quote before.\n>\n> ```python\n" + indented(CODE, "> ")
         + "\nPara after the block.\n", {"anchors": {"prose_line": "Quote before."}}),
        ("fences nested three deep: five, four and three backticks",
         _in(fence("alpha = 1\n````text\n```python\nbeta = 2\n```\n````\ngamma = 3\n", "markdown", "`````")), {}),
        ("an empty fence with a language", _in(fence("", "python")), {"without": NO_UNIT}),
        ("a file that ends right after an opening fence", BEFORE + "```python\n",
         {"tier": "IMPORT", "open_ended": True}),
        ("two opening fences and no closer", BEFORE + "```python\nalpha = 1\n```python\ngamma = 3\n",
         {"open_ended": True}),
    ]


def mixed_cases(count: int = 50) -> list[tuple]:
    """Combinations nobody chose, by SEED: a fence, an indent, an info string, a content, a container and what
    stands before it, each drawn from a short list. The first 12 go through md2gdoc too."""
    rng = random.Random(SEED)
    contents = (("plain code", CODE), ("a blank line inside", "alpha = 1\n\ngamma = 3\n"),
                ("markdown marks", mid("# h *s* _u_ `t` [l](u)")), ("a backslash and a bar", mid("a \\ b | c")),
                ("trailing spaces and a tab", mid("two  ", "\ttab")), ("an entity and a tag", mid("&amp; <b>x</b>")),
                ("one line", "alpha = 1\n"), ("a line of spaces", mid("    ")),
                ("emoji and an accent", mid("caf\u00e9 \U0001F600 = 2")), ("a fence line of the other kind", None))
    containers = (("", ""), ("a bullet item", "- Item:\n\n", "  "), ("an ordered item", "1. Item:\n\n", "   "),
                  ("a quote", "", "> "), ("a nested bullet item", "- Outer:\n  - Inner:\n\n", "    "))
    before = (("a paragraph", "Para before the block.\n"), ("a heading", "## A heading\n"),
              ("a bullet list", "- Item one.\n- Item two.\n"), ("a table", TABLE), ("nothing", ""))
    out: list[tuple] = []
    for n in range(count):
        ticks = rng.choice(("```", "````", "~~~", "~~~~"))
        indent = " " * rng.choice((0, 0, 1, 2, 3))
        info = rng.choice(("", "python", "js", "text", "c++"))
        what, code = rng.choice(contents)
        if code is None:
            other = "~~~" if ticks.startswith("`") else "```"
            code = mid(other, "inner = 2", other)
        box = rng.choice(containers)
        lead_name, lead = rng.choice(before)
        gap_before, gap_after = rng.choice(("\n", "")), rng.choice(("\n", ""))
        block = indented(fence(code, info, ticks), indent)
        if box[0]:
            block = box[1] + indented(block, box[2])
        md = lead + (gap_before if lead else "") + block + gap_after + "Para after the block.\n"
        title = (f"mixed {n + 1}: a {len(ticks)}-{'backtick' if ticks[0] == '`' else 'tilde'} fence"
                 f"{', indented ' + str(len(indent)) if indent else ''}, "
                 f"{'the language ' + info if info else 'no language'}, {what}"
                 f"{', in ' + box[0] if box[0] else ''}, after {lead_name}"
                 f"{' and a blank line' if lead and gap_before else ''}, "
                 f"{'a blank line' if gap_after else 'no blank line'} after it")
        opts: dict = {"tier": "IMPORT"}
        if n >= 12:
            opts.update(layers=("raw",), why="a combination by the seed, asked of Google alone: no Doc")
        out.append((title, md, opts))
    return out


# What the review of the case list changed in the generated cases, by id, so that no id moved: cases left out,
# with the reason; another tier; a title that said something the case does not do.
DROPPED = {
    **{f"CB-{n}": "on the tool layer the three cases of all punctuation hold this character, and on the raw layer "
                  "it has a case alone" for n in range(268, 274)},
    "CB-161": "the input of CB-001, whose raw layer holds it", "CB-164": "the input of CB-201, on both layers there",
}
RETIER = {"CB-102": "IMPORT", "CB-116": "IMPORT", "CB-315": "CORE", "CB-316": "CORE", "CB-317": "CORE",
          "CB-391": "FULL"}
RETITLE = {
    "CB-110": "a backtick fence whose info string holds a backtick: no fence to CommonMark, a fence to md2gdoc",
    "CB-114": "three backticks, code and three backticks on one line, no fence after it (CB-506 has one)",
}


def generated(first: int, items: list[tuple], covers: str) -> list[dict]:
    """The cases of one list, numbered from `first`; CORE unless the item says another tier."""
    out = []
    for n, (title, markdown, opts) in enumerate(items):
        case_id = f"CB-{first + n}"
        if case_id in DROPPED:
            continue
        opts = dict(opts)
        anchors = opts.pop("anchors", None)
        opts["tier"] = RETIER.get(case_id, opts.get("tier", "CORE"))
        out.append(case(case_id, RETITLE.get(case_id, title), markdown, anchors, covers=covers, **opts))
    return out


CASES += generated(101, fence_cases(), "fence character and length; unclosed and mismatched fences")
CASES += generated(131, indent_cases(), "indent 0 to 3 and 4 or more; fence-like lines inside indented code")
CASES += generated(161, info_cases(), "info strings: the languages Google rewrites, and odd ones")
CASES += generated(231, content_cases(), "content: punctuation, markdown, HTML, whitespace, blank lines, long "
                                         "lines, Unicode, CRLF and lone CR")
CASES += generated(341, position_cases(), "position: after and before each other block, in lists and quotes, a "
                                          "file that is one block")
CASES += generated(391, adjacency_cases(), "adjacency; unclosed, mismatched and nested fences")
CASES += generated(411, mixed_cases(), "combinations drawn by a fixed seed")


# ---- every other feature. A FULL case has its unit between the two paragraphs the prose edits look for; `word`
# is in the unit's first line and `last` in its last, as the Doc shows them.

def feat(id: str, title: str, body: str, unit: str, word: str | None = None, last: str | None = None,
         tier: str = "CORE", wrap: bool = True, **more) -> dict:
    """A case of a feature: `body` between the two paragraphs, or alone with `wrap` false. `more` holds further
    anchors (`line`, `file_line`, `file_last`, `add`, `last_add`, the prose's) and the options of `case`."""
    options = {k: more.pop(k) for k in ("without", "own_doc", "own_file", "layers", "why", "covers", "open_ended",
                                        "alone") if k in more}
    anchors = {"word": word, "line": more.pop("line", word), "last": last or more.get("line") or word, **more}
    if not wrap:
        options["without"] = tuple(options.get("without", ())) + tuple(
            k for k in NO_PROSE if k not in more and DEFAULT_PROSE[k] not in body)
    return case(id, title, (BEFORE + body + AFTER) if wrap else body, anchors, unit=unit, tier=tier, **options)


def imp(id: str, title: str, body: str, wrap: bool = True, **options) -> dict:
    """A case of the tier IMPORT: no edit, so no anchor."""
    return case(id, title, (BEFORE + body + AFTER) if wrap else body, unit="none", tier="IMPORT", **options)


LONG_PARA = " ".join(f"Sentence {n} of a long paragraph ends here." for n in range(1, 41))

CASES += [
    # paragraphs and line breaks
    feat("PA-001", "a paragraph of two lines, a soft break between", "Alpha line one\nbeta line two\n", "paragraph",
         "Alpha", "beta", tier="FULL", add="ADDEDLINE here", last_add="LASTADDED here"),
    feat("PA-002", "a hard break by two spaces", "Alpha line one  \nbeta line two\n", "paragraph", "Alpha", "beta",
         tier="FULL", add="ADDEDLINE here", last_add="LASTADDED here"),
    feat("PA-003", "a hard break by a backslash", "Alpha line one\\\nbeta line two\n", "paragraph", "Alpha", "beta",
         add="ADDEDLINE here"),
    feat("PA-004", "a paragraph whose lines are indented one to three spaces",
         " Alpha line one\n  beta line two\n   gamma line three\n", "paragraph", "Alpha", "gamma",
         add="ADDEDLINE here"),
    feat("PA-005", "three blank lines between two paragraphs", "Alpha paragraph one.\n\n\n\nGamma paragraph two.\n",
         "paragraph", "Alpha", "Gamma", add="ADDEDLINE here"),
    feat("PA-006", "a paragraph of three lines, soft breaks between", "Alpha line one\nbeta line two\ngamma line "
         "three\n", "paragraph", "Alpha", "gamma", add="ADDEDLINE here"),
    feat("PA-007", "a paragraph of forty sentences on one line", "Alpha opens it. " + LONG_PARA + "\n", "paragraph",
         "Alpha", add="ADDEDLINE here"),
    imp("PA-008", "a file that is one paragraph with no newline at its end", "One paragraph and nothing after it.",
        wrap=False),
    imp("PA-009", "trailing spaces at a paragraph's end, lines of spaces between paragraphs, a hard break at a "
        "paragraph's end", "A paragraph that ends in three spaces.   \n   \n\t\nA paragraph that ends in a hard "
        "break.  \n\nA paragraph that ends in a backslash.\\\n"),
    imp("PA-010", "a file that opens with three blank lines and ends with three", "\n\n\nPara before the block.\n\n"
        "Para after the block.\n\n\n\n", wrap=False),
    # headings
    feat("HD-001", "an ATX heading of level 2", "## Alpha heading here\n", "heading", "Alpha", tier="FULL",
         add="## ADDEDLINE heading", last_add="LASTADDED text"),
    feat("HD-002", "a setext heading of level 1", "Alpha heading here\n==================\n", "heading", "Alpha",
         tier="FULL", add="ADDEDLINE more", last_add="LASTADDED more"),
    feat("HD-003", "ATX headings of levels 1 to 6", "# One heading\n\n## Two heading\n\n### Alpha heading\n\n"
         "#### Four heading\n\n##### Five heading\n\n###### Six heading\n", "heading", "Alpha", "Six",
         add="### ADDEDLINE heading"),
    feat("HD-004", "a setext heading of level 2", "Alpha heading here\n------------------\n", "heading", "Alpha",
         add="ADDEDLINE more"),
    feat("HD-005", "a heading that is bold from end to end", "## **Alpha heading here**\n", "heading", "Alpha",
         add="## ADDEDLINE heading"),
    feat("HD-006", "a heading holding bold, a code span and a link",
         "## Alpha **bold** `code` [link](https://example.com/page) heading\n", "heading", "Alpha",
         add="## ADDEDLINE heading"),
    feat("HD-007", "a heading right before a paragraph line, no blank line", "## Alpha heading here\nA line right "
         "under it.\n", "heading", "Alpha", "under", add="## ADDEDLINE heading"),
    imp("HD-008", "closing hashes, hashes with no space, seven hashes, an escaped hash, an empty heading",
        "## Closed heading ##\n\n### Closed with more #####\n\n#No space heading\n\n####### Seven hashes\n\n"
        "\\## Escaped hash\n\n#\n\n## Trailing spaces   \n"),
    imp("HD-009", "headings indented one to four spaces", " # One space\n\n  ## Two spaces\n\n   ### Three spaces\n\n"
        "    #### Four spaces\n"),
    imp("HD-010", "a setext heading of two lines, one under a short underline, one with a trailing space",
        "A heading of\ntwo lines\n=========\n\nShort underline\n=\n\nUnderline with a space\n--- \n"),
    feat("HD-011", "the same heading text twice, and a heading with punctuation; the edits on the second",
         "## Same heading\n\nText.\n\n## Same heading\n\n## What's new: v1.2 (beta) & more!\n", "heading", "Same",
         nth=2, add="## ADDEDLINE heading"),
    # emphasis
    feat("EM-001", "bold and italic by asterisks", "A line with **alpha bold** and *beta italic* words.\n",
         "emphasis", "alpha", tier="FULL", file_line="**alpha bold**", add="ADDEDLINE *more*"),
    feat("EM-002", "bold and italic by underscores", "A line with __alpha bold__ and _beta italic_ words.\n",
         "emphasis", "alpha", tier="FULL", file_line="__alpha bold__", add="ADDEDLINE _more_"),
    feat("EM-003", "bold and italic together, and one inside the other",
         "A line with ***alpha both*** and **bold *nested italic* bold** words.\n", "emphasis", "alpha",
         add="ADDEDLINE *more*"),
    feat("EM-004", "emphasis marks inside words", "A line with al*ph*a mid, snake_case_alpha_name and __init__ "
         "words.\n", "emphasis", "snake", add="ADDEDLINE *more*"),
    imp("EM-005", "marks that open and never close, a lone asterisk, marks next to spaces",
        "An **open bold and *open italic here.\n\nA lone * star and a lone _ underscore.\n\nSpaced ** not bold ** "
        "and * not italic * here.\n"),
    imp("EM-006", "emphasis across a line break, around a code span and a link, and runs back to back",
        "Bold **opens here\nand closes** there.\n\nBold **with `code` and [a link](https://example.com/page)** "
        "inside.\n\nRuns **a**b**c** and *x**y**z* and a__b__c.\n"),
    imp("EM-007", "emphasis next to punctuation and quotes", "A **\"quoted bold\"**: then *(italic)*, then "
        "**bold**. And 2*3*4 = 24, and * a list-like star.\n"),
    # strikethrough
    feat("ST-001", "strikethrough by two tildes", "A line with ~~alpha struck~~ words.\n", "strikethrough", "alpha",
         tier="FULL", file_line="~~alpha struck~~", add="ADDEDLINE ~~more~~"),
    feat("ST-002", "strikethrough by one tilde", "A line with ~alpha struck~ words.\n", "strikethrough", "alpha",
         add="ADDEDLINE ~more~"),
    feat("ST-003", "strikethrough holding bold, and bold holding strikethrough",
         "A line with ~~alpha **bold** struck~~ and **bold ~~struck~~ bold** words.\n", "strikethrough", "alpha",
         add="ADDEDLINE ~~more~~"),
    imp("ST-004", "tildes that strike nothing", "About ~5 and ~10 items, a path ~/notes, three ~~~tildes~~~ and "
        "an open ~~strike here.\n"),
    # code spans
    feat("CS-001", "a code span in a sentence", "A line with `alpha code` in it.\n", "code span", "alpha",
         tier="FULL", file_line="`alpha code`", add="ADDEDLINE `more`"),
    feat("CS-002", "code spans holding backticks", "A line with `` alpha`tick `` and ``` two``ticks ``` in it.\n",
         "code span", "alpha", add="ADDEDLINE `more`"),
    feat("CS-003", "code spans with spaces at their edges", "A line with ` alpha ` and `  two  ` and ` ` in it.\n",
         "code span", "alpha", add="ADDEDLINE `more`"),
    feat("CS-004", "a line that is one code span", "`alpha = 1`\n", "code span", "alpha", add="`ADDEDLINE = 9`"),
    feat("CS-005", "a code span holding markdown, HTML and a backslash",
         "A line with `alpha *s* _u_ [l](u) <b> &amp; \\n \\\\` in it.\n", "code span", "alpha",
         add="ADDEDLINE `more`"),
    feat("CS-006", "code spans holding colors", "Colors `#0969DA`, `rgb(9, 105, 218)` and `hsl(212, 92%, 45%)` "
         "after alpha.\n", "code span", "alpha", add="ADDEDLINE `more`"),
    imp("CS-007", "a backtick never closed, a span across a line break, an empty pair, a span that ends in a "
        "backslash", "An `open span here.\n\nA `span across\na line break` here.\n\nAn empty `` pair and a "
        "`trailing\\` backslash.\n"),
    feat("CS-008", "two code span lines in a row, and one inside a list item",
         "`first span line`\n`second span line`\n\n- An item:\n  `span line in an item`\n", "code span", "first",
         add="`ADDEDLINE = 9`"),
    imp("CS-009", "a code span that would span two list items, and one that would hold a link's end",
        "- `one\n- two`\n\nA [link `with](https://example.com/page) code` here.\n",
        covers="CommonMark 3.1 Precedence: block structure before inline structure"),
    # links
    feat("LK-001", "an inline link", "A line with [alpha link](https://example.com/page-one) in it.\n", "link",
         "alpha", tier="FULL", file_line="[alpha link]", add="ADDEDLINE [more](https://example.com/more)"),
    feat("LK-002", "a reference link and its definition", "A line with [alpha ref][r1] in it.\n\n"
         "[r1]: https://example.com/page-ref\n", "link", "alpha", tier="FULL", file_line="[alpha ref][r1]",
         file_last="[r1]: https", add="ADDEDLINE [more][r1]", last_add="[r2]: https://example.com/page-two"),
    feat("LK-003", "an autolink in angle brackets", "A line with <https://example.com/alpha-page> in it.\n", "link",
         "alpha", add="ADDEDLINE <https://example.com/more>"),
    feat("LK-004", "a bare URL, a www name and an address", "A line with https://example.com/alpha-page and "
         "www.example.com and someone@example.com in it.\n", "link", "alpha", add="ADDEDLINE https://example.com/m"),
    feat("LK-005", "a link with a title", "A line with [alpha link](https://example.com/page-one \"The title\") in "
         "it.\n", "link", "alpha", file_line="[alpha link]", add="ADDEDLINE [more](https://example.com/more)"),
    feat("LK-006", "a link whose address is in angle brackets and holds a space",
         "A line with [alpha link](<https://example.com/page one>) in it.\n", "link", "alpha",
         file_line="[alpha link]", add="ADDEDLINE [more](https://example.com/more)"),
    feat("LK-007", "collapsed and shortcut reference links", "An alpha line with [first ref][] and [beta ref] in "
         "it.\n\n[first ref]: https://example.com/page-a\n[beta ref]: https://example.com/page-b \"Beta title\"\n",
         "link", "alpha", file_line="[first ref][]", add="ADDEDLINE [beta ref]"),
    imp("LK-008", "links holding formatting, brackets and an image",
        "A [**bold** and `code` link](https://example.com/page) and a [link [with] brackets](https://example.com/b) "
        "and a [![alt](" + IMAGE + ")](https://example.com/img) here.\n"),
    imp("LK-009", "addresses holding parentheses, underscores, an ampersand, a fragment and a relative path",
        "A [paren](https://example.com/a_(b)_c) and [query](https://example.com/q?a=1&b=2_3#frag-ment) and "
        "[relative](./other_file.md#a-heading) and [fragment](#a-heading) and [empty]() here.\n"),
    imp("LK-010", "a mail autolink, a reference with no definition, a definition nothing uses, labels that differ "
        "in case", "Mail <mailto:someone@example.com> and [no such][nope] and [Case Ref][CASE] here.\n\n"
        "[case]: https://example.com/case 'Single quoted'\n[unused]: <https://example.com/unused> (In parens)\n"),
    # images
    feat("IM-001", "an image on a line of its own", "![alpha image](" + IMAGE + ")\n", "image", tier="FULL",
         without=NO_UNIT,
         own_doc=({"id": "D93", "kind": "delete the image", "target": "image", "op": "delete", "where": OBJ},),
         own_file=({"id": "F93", "kind": "change the image's alternative text", "target": "image", "op": "replace",
                    "where": "alpha image", "text": "CHANGED image"},)),
    feat("IM-002", "an image inside a line, with a title", "A line with ![alpha image](" + IMAGE + " \"The title\") "
         "after alpha word.\n", "image", "word", add="ADDEDLINE here"),
    imp("IM-003", "an image whose address gives no image", "![no such image](https://example.com/no-such-image.png)\n"),
    imp("IM-004", "a reference image, and an image inside a link", "![ref image][pic]\n\n[![linked image](" + IMAGE
        + ")](https://example.com/page)\n\n[pic]: " + IMAGE + " \"Ref title\"\n"),
    # lists
    feat("LI-001", "a bullet list by hyphens", "- Alpha item one\n- Beta item two\n- Gamma item three\n",
         "list item", "Alpha", "Gamma", tier="FULL", add="- ADDEDLINE item", last_add="- LASTADDED item"),
    feat("LI-002", "an ordered list", "1. Alpha item one\n2. Beta item two\n3. Gamma item three\n", "list item",
         "Alpha", "Gamma", tier="FULL", add="2. ADDEDLINE item", last_add="4. LASTADDED item"),
    feat("LI-003", "a bullet list three levels deep", "- Alpha item one\n  - Beta item two\n    - Gamma item three\n"
         "- Delta item four\n", "list item", "Alpha", "Delta", tier="FULL", add="  - ADDEDLINE item",
         last_add="- LASTADDED item"),
    feat("LI-004", "a bullet list by asterisks", "* Alpha item one\n* Beta item two\n", "list item", "Alpha",
         add="* ADDEDLINE item"),
    feat("LI-005", "a bullet list by plus signs", "+ Alpha item one\n+ Beta item two\n", "list item", "Alpha",
         add="+ ADDEDLINE item"),
    feat("LI-006", "an ordered list by parentheses", "1) Alpha item one\n2) Beta item two\n", "list item", "Alpha",
         add="2) ADDEDLINE item"),
    feat("LI-007", "an ordered list that starts at 5", "5. Alpha item one\n6. Beta item two\n", "list item", "Alpha",
         add="6. ADDEDLINE item"),
    feat("LI-008", "a loose list", "- Alpha item one\n\n- Beta item two\n\n- Gamma item three\n", "list item",
         "Alpha", add="- ADDEDLINE item"),
    feat("LI-009", "an item with a second paragraph", "- Alpha item one\n\n  Its second paragraph.\n- Beta item "
         "two\n", "list item", "Alpha", add="  ADDEDLINE here"),
    feat("LI-010", "an item holding a quote", "- Alpha item one\n\n  > A quote in the item.\n- Beta item two\n",
         "list item", "Alpha", add="  ADDEDLINE here"),
    feat("LI-011", "two tight lists back to back, a blank line between", "- Alpha item one\n- Beta item two\n\n"
         "* Gamma item three\n* Delta item four\n", "list item", "Alpha", add="- ADDEDLINE item"),
    feat("LI-012", "a list right after a paragraph line, no blank line", "A line right before the list.\n"
         "- Alpha item one\n- Beta item two\n", "list item", "Alpha", add="- ADDEDLINE item"),
    feat("LI-013", "an ordered list inside a bullet list and a bullet list inside an ordered one",
         "- Alpha item one\n  1. Beta item two\n  2. Gamma item three\n\n1. Delta item four\n   - Epsilon item "
         "five\n", "list item", "Alpha", add="  1. ADDEDLINE item"),
    feat("LI-014", "an ordered list three levels deep", "1. Alpha item one\n   1. Beta item two\n      1. Gamma item "
         "three\n2. Delta item four\n", "list item", "Alpha", add="   1. ADDEDLINE item"),
    feat("LI-015", "an item of two lines, the second a lazy continuation", "- Alpha item one\ncontinues with no "
         "indent\n- Beta item two\n", "list item", "Alpha", add="- ADDEDLINE item"),
    feat("LI-020", "every item numbered 1, and a list that starts at 0", "1. Alpha ones\n1. Beta ones\n1. Gamma "
         "ones\n\nBetween.\n\n0. Delta zero\n1. Next\n", "list item", "Alpha", add="1. ADDEDLINE item"),
    imp("LI-016", "start numbers 0, 007 and one of ten digits; every item numbered 1", "0. Starts at zero\n1. Next\n\n"
        "Between.\n\n007. Starts at seven\n008. Next\n\nBetween.\n\n1234567890. Ten digits\n\nBetween.\n\n1. All "
        "ones\n1. All ones\n1. All ones\n"),
    imp("LI-017", "empty items, a tab after the marker, children indented four spaces",
        "- \n- After an empty item\n-\n\nBetween.\n\n-\tTab after the marker\n\nBetween.\n\n- Parent\n    - Child "
        "at four\n        - Grandchild at eight\n"),
    imp("LI-018", "a list nine levels deep", "".join("  " * n + f"- Level {n + 1}\n" for n in range(9))),
    imp("LI-019", "a list cut by a rule and a heading, and text that reads as a marker",
        "- Item one\n---\n- Item two\n## A heading\n- Item three\n\n1986\\. A great year.\n\n\\- Not an item.\n\n"
        "-Not an item either.\n"),
    # task lists
    feat("TL-001", "a task list, one box ticked", "- [ ] Alpha task one\n- [x] Beta task two\n- [ ] Gamma task "
         "three\n", "task item", "Alpha", "Gamma", tier="FULL", add="- [ ] ADDEDLINE task",
         last_add="- [ ] LASTADDED task"),
    feat("TL-002", "task boxes under task boxes", "- [ ] Alpha task one\n  - [x] Beta task two\n    - [ ] Gamma "
         "task three\n", "task item", "Alpha", add="  - [ ] ADDEDLINE task"),
    feat("TL-003", "a capital X and a resolved box", "- [X] Alpha task one\n- [-] Beta task two\n", "task item",
         "Alpha", add="- [ ] ADDEDLINE task"),
    feat("TL-004", "task boxes under ordered items, and an ordered item with a box",
         "1. Alpha item one\n   - [ ] Beta task two\n2. [ ] Gamma task three\n", "task item", "Alpha",
         add="   - [ ] ADDEDLINE task"),
    imp("TL-005", "boxes with other markers, a box with no text, brackets that are no box",
        "* [ ] Asterisk box\n+ [x] Plus box\n\nBetween.\n\n- [ ]\n- [x]\n\nBetween.\n\n- [] No space\n- [  ] Two "
        "spaces\n- [ ]No space after\n- [y] Another letter\n"),
    imp("TL-006", "a task item with a second paragraph, and a plain bullet under a box",
        "- [ ] A task\n\n  Its second paragraph.\n- [x] Another task\n  - A plain bullet under it\n"),
    # block quotes
    feat("BQ-001", "a quote of two lines", "> Alpha quote one\n> beta quote two\n", "quote", "Alpha", "beta",
         tier="FULL", add="ADDEDLINE quote", last_add="LASTADDED quote"),
    feat("BQ-002", "a quote inside a quote", "> Alpha quote one\n>\n> > Beta inner quote\n", "quote", "Alpha",
         add="ADDEDLINE quote"),
    feat("BQ-003", "a quote whose second line has no mark", "> Alpha quote one\nlazy line two\n", "quote", "Alpha",
         add="ADDEDLINE quote"),
    feat("BQ-004", "a list inside a quote", "> Alpha quote one\n>\n> - Beta item two\n> - Gamma item three\n",
         "quote", "Alpha", add="ADDEDLINE quote"),
    feat("BQ-005", "a quote of two paragraphs", "> Alpha quote one\n>\n> Beta paragraph two\n", "quote", "Alpha",
         add="ADDEDLINE quote"),
    feat("BQ-006", "a quote inside a list item", "- An item holding a quote:\n\n  > Alpha quote one\n  > beta quote "
         "two\n", "quote", "Alpha", add="ADDEDLINE quote"),
    imp("BQ-007", "a mark with no space, a quote three levels deep, an empty quote, two quotes a blank line apart",
        ">No space after the mark\n\n> > > Three levels deep\n\n>\n\n> First quote\n\n> Second quote\n"),
    imp("BQ-008", "a heading, a rule and a table inside a quote", "> ## A heading in a quote\n>\n> ---\n>\n"
        "> | Name | Value |\n> | --- | --- |\n> | one | two |\n"),
    # tables
    feat("TB-001", "a table of two columns and two rows", "| Name | Value |\n| --- | --- |\n| alpha cell | one |\n"
         "| gamma cell | three |\n", "table cell", "alpha", "gamma", tier="FULL", file_line="| alpha cell | one |",
         file_last="| gamma cell | three |", add="| ADDEDLINE | nine |", last_add="| LASTADDED | nine |"),
    feat("TB-002", "a table with alignment colons", "| Left | Center | Right |\n| :--- | :---: | ---: |\n"
         "| alpha cell | one | two |\n", "table cell", "alpha", file_line="| alpha cell | one | two |",
         add="| ADDEDLINE | nine | ten |"),
    feat("TB-003", "a table whose cells hold formatting", "| Name | Value |\n| --- | --- |\n| alpha **bold** cell | "
         "`code` and [link](https://example.com/page) |\n", "table cell", "alpha", file_line="| alpha **bold**",
         add="| ADDEDLINE | nine |"),
    feat("TB-004", "a table whose cells hold escaped bars", "| Name | Value |\n| --- | --- |\n| alpha \\| bar | "
         "`code \\| bar` |\n", "table cell", "alpha", file_line="| alpha \\| bar", add="| ADDEDLINE | nine |"),
    feat("TB-005", "a table with empty cells", "| Name | Value |\n| --- | --- |\n| alpha cell |  |\n|  | three |\n"
         "|  |  |\n", "table cell", "alpha", file_line="| alpha cell |  |", add="| ADDEDLINE | nine |"),
    imp("TB-006", "a table with no outer bars, one of one column, one with a short delimiter row",
        "Name | Value\n--- | ---\none | two\n\nBetween.\n\n| Only |\n| --- |\n| one |\n\nBetween.\n\n|a|b|\n|-|-|\n"
        "|1|2|\n"),
    imp("TB-007", "rows with too few and too many cells, a header with no rows, a table right after a paragraph "
        "line", "| Name | Value |\n| --- | --- |\n| short |\n| one | two | extra |\n\nBetween.\n\n| Head | Only |\n"
        "| --- | --- |\n\nA line right before a table.\n| Name | Value |\n| --- | --- |\n| one | two |\n"),
    imp("TB-008", "a table of twelve columns, and cells holding a break tag and entities",
        "|" + "".join(f" C{n} |" for n in range(1, 13)) + "\n|" + " --- |" * 12 + "\n|"
        + "".join(f" v{n} |" for n in range(1, 13)) + "\n\nBetween.\n\n| Name | Value |\n| --- | --- |\n"
        "| line one<br>line two | &amp; &lt;b&gt; &#124; |\n"),
    imp("TB-009", "a table inside a list item and one inside a quote", "- An item holding a table:\n\n"
        "  | Name | Value |\n  | --- | --- |\n  | one | two |\n\n> | Name | Value |\n> | --- | --- |\n"
        "> | one | two |\n"),
    # thematic breaks
    feat("TH-001", "a rule by three hyphens", "---\n", "rule", tier="FULL", without=NO_UNIT),
    feat("TH-002", "a rule by three asterisks", "***\n", "rule", without=NO_UNIT),
    imp("TH-003", "a rule by three underscores", "___\n"),
    imp("TH-004", "spaced marks, a long rule, three rules in a row, a rule indented three spaces",
        "- - -\n\n* * *\n\n_ _ _\n\n" + "-" * 40 + "\n\n---\n***\n___\n\n   ---\n"),
    imp("TH-005", "three hyphens right under a paragraph line, so a heading; a rule inside a list item",
        "A line right before three hyphens\n---\n\n- An item\n\n  ---\n- Another item\n"),
    feat("TH-006", "three underscores right under a paragraph line", "Alpha line right before\n___\n", "paragraph",
         "Alpha", add="ADDEDLINE here"),
    # HTML
    feat("HT-001", "an HTML block", "<div class=\"box\">\nAlpha html here\n</div>\n", "HTML block", "Alpha",
         tier="FULL", add="ADDEDLINE html"),
    feat("HT-002", "inline HTML tags", "A line with <b>alpha bold</b> and <em>beta em</em> tags.\n", "inline HTML",
         "alpha", tier="FULL", file_line="<b>alpha bold</b>", add="ADDEDLINE <i>more</i>"),
    feat("HT-003", "an HTML comment on a line of its own", "<!-- alpha comment here -->\n", "HTML comment", "alpha",
         tier="FULL", add="<!-- ADDEDLINE comment -->"),
    feat("HT-004", "an HTML comment inside a line", "A line with an alpha word <!-- a comment inside --> and more.\n",
         "HTML comment", "alpha", add="ADDEDLINE <!-- more -->"),
    feat("HT-005", "a break tag inside a paragraph", "Alpha line one<br>beta line two<br/>gamma line three\n",
         "inline HTML", "Alpha", add="ADDEDLINE<br>more"),
    feat("HT-006", "a details block", "<details>\n<summary>Alpha summary</summary>\n\nHidden paragraph with "
         "**bold** inside.\n\n</details>\n", "HTML block", "Alpha", add="ADDEDLINE html"),
    feat("HT-007", "a span with a color", "A line with <span style=\"color:red\">alpha red</span> text.\n",
         "inline HTML", "alpha", file_line="alpha red</span>", add="ADDEDLINE <span>more</span>"),
    feat("HT-008", "an HTML comment of three lines", "<!--\nalpha comment line\nits last line\n-->\n",
         "HTML comment", "alpha", add="ADDEDLINE comment"),
    imp("HT-009", "the tags GFM disallows: script, style, title, textarea, xmp, iframe, noembed, noframes, plaintext",
        "<script>alert(1)</script>\n\n<style>p { color: red }</style>\n\nInline <title>t</title> <textarea>ta"
        "</textarea> <xmp>x</xmp> <iframe src=\"https://example.com/\"></iframe> <noembed>ne</noembed> "
        "<noframes>nf</noframes> here.\n\n<plaintext>\n", open_ended=True),
    imp("HT-010", "an HTML image, an HTML link, an HTML table and a pre block",
        "<img src=\"" + IMAGE + "\" alt=\"html image\" width=\"32\">\n\n<a href=\"https://example.com/page\">html "
        "link</a>\n\n<table>\n<tr><th>Name</th><th>Value</th></tr>\n<tr><td>one</td><td>two</td></tr>\n</table>\n\n"
        "<pre>\npre line one\n  pre line two\n</pre>\n"),
    imp("HT-011", "inline tags kbd, sub, sup, u, mark, ins, del, and a heading and a centered paragraph as HTML",
        "Press <kbd>Ctrl</kbd>, H<sub>2</sub>O, x<sup>2</sup>, <u>under</u>, <mark>marked</mark>, <ins>in</ins>, "
        "<del>out</del>.\n\n<h2>An HTML heading</h2>\n\n<p align=\"center\">A centered paragraph.</p>\n"),
    imp("HT-012", "a tag never closed, a comment never closed", "<div>\nA div that never closes.\n\nA paragraph "
        "after it.\n\n<!-- a comment that never closes\n", open_ended=True),
    imp("HT-013", "a CDATA section, a processing instruction, a declaration, and text that only looks like a tag",
        "<![CDATA[ some <data> ]]>\n\n<?php echo 1; ?>\n\n<!DOCTYPE html>\n\nText with a < b and c > d and <notatag "
        "and 1 <2> 3 and <3 hearts.\n"),
    # entities and escapes
    feat("EN-001", "named and numeric entities", "A line with alpha &amp; &copy; &lt;b&gt; &#169; &#x1F600; &nbsp; "
         "end.\n", "entity", "alpha", tier="FULL", add="ADDEDLINE &amp; more"),
    feat("EN-002", "backslash escapes", "A line with alpha \\*star\\* \\_under\\_ \\# \\[x\\] \\\\ \\` end.\n",
         "escape", "alpha", tier="FULL", add="ADDEDLINE \\*more\\*"),
    feat("EN-003", "every ASCII punctuation character escaped",
         "A line with alpha " + "".join("\\" + ch for ch in PUNCTUATION) + " end.\n", "escape", "alpha",
         add="ADDEDLINE \\*more\\*"),
    feat("EN-004", "every ASCII punctuation character as it is, between words",
         "A line with alpha " + " ".join(f"a{ch}b" for ch in PUNCTUATION) + " end.\n", "escape", "alpha",
         add="ADDEDLINE more"),
    feat("EN-005", "escapes and marks at a line's start", "\\- Not an item\n\n\\+ Not an item\n\n\\# Not a heading\n\n"
        "\\> Not a quote\n\n1\\. Not an item\n\n\\--- not a rule\n\n\\~~~ not a fence\n\n\\``` not a fence\n\n+1 for "
        "this\n\n~ about\n\n#tag\n", "escape", "heading", add="\\# ADDEDLINE"),
    imp("EN-006", "entities that are none, entities in a link and in a code span, a doubled entity",
        "None: &nosuch; &#99999999; &#0; &amp &; &#; here.\n\nIn a [link &amp; text](https://example.com/a?x=1&amp;"
        "y=2 \"A &quot;title&quot;\") and in `code &amp; span` and doubled &amp;amp; &amp;lt; here.\n"),
    feat("EN-007", "a backslash before a letter, at a line's end and doubled; ampersands as fixture 18 has them",
         "A back\\slash before a letter, two \\\\ of them, \\\\*not escaped star\\\\*, and one at the end\\\n"
         "next line.\n\nR&D, AT&T, a & b, 1&2, &&, R\\&D, \\&copy; and \\&#169; here.\n", "escape", "letter",
         add="ADDEDLINE \\\\ more"),
    # footnotes
    feat("FN-001", "a footnote", "A line with an alpha note[^1] in it.\n\n[^1]: The beta footnote text.\n",
         "footnote", "alpha", tier="FULL", file_last="[^1]: The beta", add="ADDEDLINE here",
         last_add="    LASTADDED in the note",
         own_doc=({"id": "D93", "kind": "delete the footnote's number in the text", "target": "footnote",
                   "op": "delete", "where": OBJ},),
         own_file=({"id": "F93", "kind": "change a word of the footnote's text", "target": "footnote",
                    "op": "replace", "where": "beta footnote", "text": "CHANGED footnote"},)),
    feat("FN-002", "two footnotes, one with a name for a label", "A line with an alpha note[^1] and another[^named] "
         "in it.\n\n[^1]: The first footnote.\n[^named]: The named footnote.\n", "footnote", "alpha",
         add="ADDEDLINE here"),
    feat("FN-003", "a footnote of two paragraphs", "A line with an alpha note[^1] in it.\n\n[^1]: The first "
         "paragraph.\n\n    The second paragraph of the note.\n", "footnote", "alpha", add="ADDEDLINE here"),
    imp("FN-004", "a footnote with no text, a text no footnote uses, one footnote used twice, an inline footnote",
        "A note with no text[^none], one used twice[^two] and again[^two], and an inline one^[written here].\n\n"
        "[^two]: Used twice.\n[^unused]: Nothing points here.\n"),
    imp("FN-005", "a footnote inside a list item and one inside a table", "- An item with a note[^a]\n\n"
        "| Name | Value |\n| --- | --- |\n| one[^b] | two |\n\n[^a]: The item's note.\n[^b]: The cell's note.\n"),
    # alerts
    feat("AL-001", "a note alert", "> [!NOTE]\n> Alpha note here.\n", "alert", "Alpha", tier="FULL",
         add="ADDEDLINE alert"),
    feat("AL-002", "a tip alert", "> [!TIP]\n> Alpha tip here.\n", "alert", "Alpha", add="ADDEDLINE alert"),
    feat("AL-003", "an important alert", "> [!IMPORTANT]\n> Alpha matter here.\n", "alert", "Alpha",
         add="ADDEDLINE alert", layers=("raw",),
         why="it differs from AL-002 in one word md2gdoc never reads: asked of Google alone"),
    feat("AL-004", "a warning alert", "> [!WARNING]\n> Alpha warning here.\n", "alert", "Alpha",
         add="ADDEDLINE alert", layers=("raw",),
         why="it differs from AL-002 in one word md2gdoc never reads: asked of Google alone"),
    feat("AL-005", "a caution alert", "> [!CAUTION]\n> Alpha caution here.\n", "alert", "Alpha",
         add="ADDEDLINE alert", layers=("raw",),
         why="it differs from AL-002 in one word md2gdoc never reads: asked of Google alone"),
    imp("AL-006", "two alerts back to back, an alert no one defined, one in small letters, one with text on the "
        "mark's line", "> [!NOTE]\n> First alert.\n\n> [!WARNING]\n> Second alert, right after.\n\nBetween.\n\n"
        "> [!FOO]\n> No such alert.\n\n> [!note]\n> Small letters.\n\n> [!TIP] Text on the mark's line.\n"),
    imp("AL-007", "an alert holding a list and a second paragraph", "> [!NOTE]\n> An alert with a list:\n>\n"
        "> - Item one\n> - Item two\n>\n> And a second paragraph.\n"),
    # math
    feat("MA-001", "math inside a line", "A line with $\\sqrt{3x-1}+(1+x)^2$ alpha math in it.\n", "math", "alpha",
         tier="FULL", add="ADDEDLINE $x^2$"),
    feat("MA-002", "a math block by two dollar signs", "$$\n\\left( \\sum_{k=1}^n alpha_k b_k \\right)^2 \\leq c\n"
         "$$\n", "math", "alpha", add="ADDEDLINE = 9"),
    feat("MA-003", "a math fence", "```math\n\\frac{alpha}{b} = c\n```\n", "math", "alpha", add="ADDEDLINE = 9"),
    imp("MA-004", "dollar signs that are no math, math holding underscores and asterisks, the bracket forms",
        "It costs $5 and then $10 more.\n\nMath $a_1 * b_2 * c_3$ and $x_{i}^{2}$ here.\n\nBracket forms \\(a+b\\) "
        "and \\[c+d\\] here.\n"),
    # front matter
    feat("FM-001", "YAML front matter: to md2gdoc a rule, then lines the closing hyphens make a heading",
         "---\ntitle: Alpha title\ntags: beta\n---\n\nPara before the block.\n\n"
         "Para after the block.\n", "front matter", "Alpha", "beta", tier="FULL", wrap=False, add="extra: ADDEDLINE",
         last_add="more: LASTADDED", alone="front matter is front matter only at a file's very start"),
    imp("FM-002", "TOML front matter", "+++\ntitle = \"Alpha title\"\n+++\n\nPara after the block.\n", wrap=False,
        alone="front matter is front matter only at a file's very start"),
    imp("FM-003", "front matter never closed", "---\ntitle: Alpha title\n\nPara after the block.\n", wrap=False,
        alone="front matter is front matter only at a file's very start"),
    imp("FM-004", "front matter holding a list, a colon in a value and a line of dots to close it",
        "---\ntitle: \"A: title\"\ntags:\n  - one\n  - two\n...\n\nPara after the block.\n", wrap=False,
        alone="front matter is front matter only at a file's very start"),
    # the tool's own footer
    feat("FT-001", "a file that ends in a bullet list, where the footer's list follows", "- Alpha item one\n"
         "- Gamma item three\n", "list item", "Alpha", "Gamma", tier="FULL", add="- ADDEDLINE item",
         last_add="- LASTADDED item"),
    feat("FT-002", "the footer's label as a paragraph of the file's own, a list after it",
         "Read-only Footer For Sync\n\n* An item under the label\n", "list item", "item", add="* ADDEDLINE item"),
    feat("FT-003", "text shaped as a whole footer, in the middle of the file", "Read-only Footer For Sync\n\n"
         "* md2gdoc sync last change: 0000-00-00 00:00am ZZZ\n* `notes/file.md`\n"
         "* https://docs.google.com/document/d/" + "0" * 44 + "/edit?usp=drivesdk\n", "paragraph", tier="FULL",
         without=NO_UNIT),
    # a file group's mark
    imp("FG-001", "a line written as a file group's mark, which in one file alone is an ordinary paragraph",
         "md2gdoc file: `other.md`\n\nA paragraph under the "
        "mark.\n"),
    # text
    feat("TX-001", "accents, CJK, an emoji, curly quotes and an en dash in a sentence",
         "A line with caf\u00e9 alpha \u4e2d\u6587 \U0001F600 \u201cquoted\u201d \u2013 end.\n", "text", "alpha",
         tier="FULL", add="ADDEDLINE \u00e9"),
    feat("TX-002", "a tab inside a line and at a line's start", "A line with alpha\tand a tab.\n\n\tA line that "
         "starts with a tab.\n", "text", "alpha", add="ADDEDLINE\there"),
    feat("TX-003", "emoji shortcodes", "A line with alpha :+1: :tada: :heavy_check_mark: :no_such_code: here.\n",
         "text", "alpha", add="ADDEDLINE :tada:"),
    feat("TX-004", "a mention, an issue reference and a commit SHA", "A line with alpha @octocat, #1, GH-2 and "
         "16c999e8c71134401a78d4d46435517b2271d6ac here.\n", "text", "alpha", add="ADDEDLINE #3"),
    feat("TX-005", "a no-break space, zero-width characters and right-to-left words in a sentence",
         "A line with alpha nb\u00a0sp, zw\u200bsp, zw\u200dj, bom\ufeffmid, \u05e9\u05dc\u05d5\u05dd and "
         "\u0645\u0631\u062d\u0628\u0627 here.\n", "text", "alpha", add="ADDEDLINE here"),
    imp("TX-006", "combining marks, a joined emoji, a flag, a skin tone and direction marks in a sentence",
        "Combining cafe\u0301 and n\u0303, family \U0001F468\u200D\U0001F469\u200D\U0001F467, flag "
        "\U0001F1E8\U0001F1E6, wave \U0001F44B\U0001F3FD, a\u200eb\u200fc and over\u202eride\u202c here.\n"),
    feat("TX-007", "control characters, U+2028, U+2029 and U+0085 in a sentence",
         "Controls soh\u0001, bs\u0008, ff\u000c, esc\u001b, del\u007f, ls\u2028, ps\u2029 and nel\u0085 here.\n",
         "text",
         "Controls", add="ADDEDLINE here"),
    imp("TX-008", "U+0000 in a sentence", "A line with nul\u0000here in it.\n",
        covers="CommonMark 2.3 Insecure characters"),
    imp("TX-009", "a byte order mark before a plain paragraph (TX-533 to TX-535 put one before a heading and a fence)",
         "\ufeffPara before the block.\n\nPara after the block.\n",
        wrap=False, alone="the mark is a byte order mark only at a file's very start"),
    imp("TX-010", "a paragraph of 10,000 characters on one line", " ".join(["word"] * 2000) + "\n"),
    imp("TX-011", "what an editor's autocorrect would change: three dots, two hyphens, straight quotes, (c), 1/2",
        "Wait... a range 1--2 and a dash --- here, \"double\" and 'single' quotes, (c) (r) (tm), 1/2 and 3/4, "
        "and -> and <- and => arrows.\n"),
]


# ---- the additions of the review of the case list: 92 inputs, each kept as it was written, its number in the id
# (CB-501 is the first, TX-592 the last). One is left out (HOLES): number 70, an image as a `data:` address.

def long_file(sections: int = 250) -> str:
    """A file of 250 sections, each a heading, a paragraph, a list and a fenced block."""
    return "".join(f"## Section {n}\n\nParagraph {n} of the long file, alpha here.\n\n- Item {n} one\n"
                   f"- Item {n} two\n\n```python\nvalue = {n}\nagain = {n}\n```\n\n"
                   for n in range(1, sections + 1)) + "Para after the block.\n"


def many_paragraphs(count: int, pad: str = "") -> str:
    return "".join(f"Paragraph {n} of a very long file{pad}.\n\n" for n in range(1, count + 1))


PAD = ", padded to a hundred characters or so with plain words"


def add(n: int, feature: str, tier: str, unit: str, title: str, markdown: str, anchors: dict,
        layers: tuple = ("raw", "tool")) -> dict:
    return case(f"{FEATURES[feature]['id']}-{500 + n}", title, markdown, anchors, unit=unit, tier=tier, layers=layers,
                why=f"number {n} of the additions the review of the case list made; " + WHY[tier])


CASES += [
    add(1, 'code block', 'FULL', 'code',
        'three margin fences, three languages, paragraphs between',
        'Para before the block.\n\n```python\nalpha = 1\nbeta = 2\n```\n\nMiddle para one.\n\n```js\ngamma = 3\ndel'
        'ta = 4\n```\n\nMiddle para two.\n\n```text\nepsilon = 5\nzeta = 6\n```\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha', 'last': 'beta = 2'}),
    add(2, 'code block', 'FULL', 'code',
        'a margin fence, a fence inside a bullet item, a margin fence, each with its language',
        'Para before the block.\n\n```python\nalpha = 1\nbeta = 2\n```\n\n- Item one holds a block:\n\n  ```js\n  g'
        'amma = 3\n  delta = 4\n  ```\n\n- Item two.\n\n```text\nepsilon = 5\nzeta = 6\n```\n\nPara after the block'
        '.\n',
        {'word': 'alpha', 'line': 'alpha', 'last': 'beta = 2'}),
    add(3, 'code span', 'FULL', 'code span',
        "lines of code spans with hard breaks, typed in the file (the tool's own code run form)",
        'Para before the block.\n\n`alpha = 1`  \n`beta = 2`  \n`gamma = 3`\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha = 1', 'last': 'gamma = 3', 'file_line': '`alpha = 1`'}),
    add(4, 'code span', 'CORE', 'code span',
        'a code span line with a hard break, a line of one space, then a paragraph',
        'Para before the block.\n\n`alpha = 1`  \n \nNext para right under.\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(5, 'code block', 'CORE', 'code',
        'the code run form with its blank and indent marks, typed in the file',
        'Para before the block.\n\n`alpha = 1`  \n&nbsp;  \n&nbsp;&nbsp;&nbsp;&nbsp;`beta = 2`  \n&#9;`gamma = 3`\n'
        '\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha', 'last': None}),
    add(6, 'code block', 'CORE', 'code',
        'three backticks, code and three backticks on one line, and a real fence later',
        'Para before the block.\n\n```alpha = 1```\n\nA paragraph between.\n\n```python\nbeta = 2\ngamma = 3\n```\n'
        '\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha', 'last': None}),
    add(7, 'code block', 'FULL', 'code',
        'a fence in a bullet item whose code holds escapes, list-like lines, a delimiter row, a self-link and trail'
        'ing spaces',
        'Para before the block.\n\n- Item one holds a block:\n\n  ```python\n  alpha = a\\_b \\* c \\# d\n  - not a'
        'n item\n      - deeper line\n  | --- | :-: |\n  [https://example.com/x](https://example.com/x)\n  gamma = '
        '3  \n  ```\n\n- Item two.\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha', 'last': 'gamma = 3'}),
    add(8, 'code block', 'CORE', 'code',
        'a fence in a quote whose code holds escapes, a delimiter row and trailing spaces',
        '> Quote before.\n>\n> ```python\n> alpha = a\\_b \\* c\n> | --- | :-: |\n> gamma = 3  \n> ```\n>\n> Quote '
        'after.\n',
        {'word': 'alpha', 'line': 'alpha', 'prose_line': 'Quote before.', 'last': None}),
    add(9, 'code block', 'CORE', 'code',
        'a fence in a bullet item holding an HTML comment line',
        'Para before the block.\n\n- Item one holds a block:\n\n  ```html\n  <!-- alpha comment -->\n  <p>beta</p>'
        '\n  ```\n\n- Item two.\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha', 'last': None}),
    add(10, 'code block', 'CORE', 'code',
        'a fence holding the three bare footer lines',
        'Para before the block.\n\n```text\nmd2gdoc sync last change: 0000-00-00 00:00am ZZZ\ndocs/notes.md\nhttps:'
        '//docs.google.com/document/d/0000/edit\n```\n\nPara after the block.\n',
        {'word': 'notes', 'line': 'notes', 'last': None}),
    add(11, 'code block', 'CORE', 'code',
        "a fence holding the tool's conflict marker lines",
        'Para before the block.\n\n```text\n<<<<<<< api-edited\nalpha = 1\n=======\nalpha = 2\n>>>>>>> hand-edited'
        '\n```\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha', 'last': None}),
    add(12, 'list', 'FULL', 'list item',
        'list items wrapped over two lines, the continuation indented, one nested',
        'Para before the block.\n\n- Alpha item one opens here\n  and continues on a second line\n- Beta item two\n'
        '  - Gamma nested item opens here\n    and continues too\n- Delta item four\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha', 'last': 'Delta', 'nested': 'Gamma nested'}),
    add(13, 'task list', 'FULL', 'task item',
        'a resolved box, an open box and a ticked box',
        'Para before the block.\n\n- [-] Alpha task one\n- [ ] Beta task two\n- [x] Gamma task three\n\nPara after '
        'the block.\n',
        {'word': 'Alpha', 'line': 'Alpha', 'last': 'Gamma'}),
    add(14, 'list', 'FULL', 'list item',
        'numbered steps with a margin fence between them',
        'Para before the block.\n\n1. Alpha step one:\n\n```sh\nalpha = 1\nbeta = 2\n```\n\n2. Gamma step two:\n\n`'
        '``sh\ngamma = 3\n```\n\n3. Delta step three.\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha', 'last': 'Delta'}),
    add(15, 'heading', 'FULL', 'heading',
        'a file that opens with a level 1 heading, then sections',
        '# Alpha title here\n\nPara before the block.\n\n## Beta section\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha', 'last': 'Beta section'}),
    add(16, 'empty file', 'FULL', 'none',
        'an empty file',
        '',
        {'prose_word': None, 'prose_line': None}),
    add(17, 'task list', 'CORE', 'task item',
        'a file that ends in a task list of long lines with bold ids, code spans and a link',
        'Para before the block.\n\n- [ ] **PT-901** Alpha task: the `sync` of a file whose `local` form differs, se'
        'e [the work file](chadkit/work/PT-901.md#plan); it stays open until the record shows every case, and this '
        'line runs long as the real ones do. it stays open until the record shows every case, and this line runs lo'
        'ng as the real ones do. it stays open until the record shows every case, and this line runs long as the re'
        'al ones do. \n- [x] **PT-902** Beta task: done, `push_form()` kept.\n- [-] **PT-903** Gamma task: resolved'
        ' as not relevant.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(18, 'entities and escapes', 'CORE', 'escape',
        'list items and a quote whose text opens with an escaped marker',
        'Para before the block.\n\n- \\- alpha dash item\n- 1\\. beta number item\n- \\# gamma hash item\n\n> \\- a'
        ' quoted dash line\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(19, 'entities and escapes', 'CORE', 'escape',
        'an escaped backtick, then escaped marks, then a real code span',
        'Para before the block.\n\nAn alpha \\` tick, snake\\_case and a `code\\_x` span, then \\*star\\* here.\n\n'
        'Para after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(20, 'entities and escapes', 'CORE', 'escape',
        'literal backslashes in prose: a Windows path and a regex',
        'Para before the block.\n\nThe alpha path C:\\dir\\file and the pattern \\d+\\s*\\w end.\n\nPara after the '
        'block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(21, 'emphasis', 'CORE', 'emphasis',
        'asterisks and tildes that are text: 2*3*4, spaced stars, three tildes',
        'Para before the block.\n\nAn alpha sum 2*3*4 = 24, spaced ** not bold ** stars and three ~~~tildes~~~ here'
        '.\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(22, 'link', 'CORE', 'link',
        'a link whose address holds parentheses',
        'Para before the block.\n\nA line with [alpha paren](https://example.com/a(b)c) in it.\n\nPara after the bl'
        'ock.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(23, 'text', 'CORE', 'text',
        'emoji of two units and a joined family before the edited word, bold and code after',
        'Para before the block.\n\nA line with \U0001f600 and \U0001f468\u200d\U0001f469\u200d\U0001f467 before alp'
        'ha **bold beta** and `code` end.\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(24, 'paragraph', 'CORE', 'paragraph',
        'a paragraph that opens with bold-italic by three asterisks',
        'Para before the block.\n\n***Alpha both*** opens the line.\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(25, 'html', 'CORE', 'paragraph',
        'paragraphs that open with an inline tag and with an autolink',
        'Para before the block.\n\n<kbd>Alpha</kbd> opens the line.\n\n<https://example.com/beta> opens this one.\n'
        '\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(26, 'paragraph', 'CORE', 'paragraph',
        'soft-wrapped lines whose second line opens with a number and a period, and with three asterisks',
        'Para before the block.\n\nIt happened in the alpha year\n2019. A good year\n***Important*** third line\nfo'
        'urth line.\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(27, 'html', 'FULL', 'HTML',
        "an HTML comment as the file's first line",
        '<!-- alpha comment here -->\n\nPara before the block.\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(28, 'html', 'CORE', 'paragraph',
        "an HTML comment as the file's last line",
        'Para before the block.\n\nAlpha paragraph here.\n\n<!-- a closing comment -->\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(29, 'html', 'CORE', 'list item',
        'an HTML comment between two lists, the idiom that splits them',
        'Para before the block.\n\n- Alpha item one\n- Beta item two\n\n<!-- -->\n\n- Gamma item three\n- Delta ite'
        'm four\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(30, 'html', 'CORE', 'paragraph',
        'an HTML comment line with text after its close',
        'Para before the block.\n\n<!-- a comment --> alpha text after it\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(31, 'html', 'IMPORT', 'HTML',
        'a comment right under a paragraph line, two comments in a row, one indented four spaces under a nested ite'
        'm, one in a quote',
        'Para before the block.\n\nA line right before a comment.\n<!-- under a line -->\n\n<!-- first -->\n<!-- se'
        'cond -->\n\n- Outer\n  - Inner\n    <!-- in a nested item -->\n\n> <!-- in a quote -->\n> Quoted text.\n\n'
        'Para after the block.\n',
        {}),
    add(32, 'code block', 'IMPORT', 'code',
        'a fence holding an opener-like line, then an HTML comment',
        'Para before the block.\n\n```text\nalpha = 1\n```python\nbeta = 2\n```\n\n<!-- a comment after -->\n\nPara'
        ' after the block.\n',
        {}),
    add(33, 'text', 'CORE', 'heading',
        'a byte order mark, then a heading as the first line',
        '\ufeff# Alpha heading here\n\nPara before the block.\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(34, 'text', 'CORE', 'code',
        'a byte order mark, then a fence as the first line',
        '\ufeff```python\nalpha = 1\nbeta = 2\ngamma = 3\n```\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha',
         'last': None, 'prose_word': 'after', 'prose_line': 'Para after the block.'}),
    add(35, 'text', 'CORE', 'heading',
        'a Windows file: byte order mark, CRLF, a heading, a list and a fence',
        '\ufeff# Alpha title\r\n\r\nPara before the block.\r\n\r\n- Item one\r\n- Item two\r\n\r\n```python\r\nalph'
        'a = 1\r\n```\r\n\r\nPara after the block.\r\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(36, 'line endings', 'CORE', 'text',
        'LF and CRLF line ends mixed in one file',
        'Para before the block.\n\nAlpha line with CRLF.\r\nBeta line with LF.\n\r\n- Item with CRLF\r\n- Item with'
        ' LF\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(37, 'text', 'CORE', 'heading',
        'two trailing spaces on every line: heading, items, table rows, fence lines',
        '## Alpha heading  \n\nPara before the block.  \n\n- Item one  \n- Item two  \n\n| Name | Value |  \n| --- '
        '| --- |  \n| one | two |  \n\n```python  \nalpha = 1  \n```  \n\nPara after the block.  \n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(38, 'list', 'CORE', 'list item',
        'a list nested by tabs, with a fence under the nested item',
        'Para before the block.\n\n- Alpha item one\n\t- Beta nested by a tab\n\t\t- Gamma nested by two\n\n\t\t```'
        'python\n\t\talpha = 1\n\t\t```\n- Delta item four\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(39, 'heading', 'CORE', 'heading',
        'a heading with a tab after its hashes, and an ordered item with a tab after its number',
        'Para before the block.\n\n#\tAlpha tab heading\n\n1.\tBeta tab item\n2.\tGamma tab item\n\nPara after the '
        'block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(40, 'list', 'CORE', 'list item',
        'nested items at uneven indents: two then three spaces, four then two',
        'Para before the block.\n\n- Alpha item one\n  - Beta at two\n   - Gamma at three\n- Delta item four\n    -'
        ' Epsilon at four\n  - Zeta at two\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(41, 'list', 'CORE', 'list item',
        'a nested list inside a quote',
        'Para before the block.\n\n> - Alpha item one\n>   - Beta nested item\n>     - Gamma deeper item\n> - Delta'
        ' item four\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(42, 'list', 'CORE', 'list item',
        'items 9, 10 and 11, with a bullet and a fence under item 10',
        'Para before the block.\n\n9. Alpha item nine\n10. Beta item ten\n    - Gamma nested bullet\n\n    ```pytho'
        'n\n    alpha = 1\n    ```\n11. Delta item eleven\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(43, 'task list', 'CORE', 'task item',
        'task boxes and plain bullets as siblings in one list',
        'Para before the block.\n\n- [ ] Alpha task one\n- Beta plain item\n- [x] Gamma task three\n- Delta plain i'
        'tem\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(44, 'list', 'CORE', 'list item',
        "an item holding a fence and then more of the item's text, and a second fence",
        'Para before the block.\n\n- Alpha item one opens:\n\n  ```python\n  alpha = 1\n  ```\n\n  and goes on afte'
        'r the block:\n\n  ```text\n  gamma = 3\n  ```\n\n- Beta item two.\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(45, 'list', 'CORE', 'list item',
        'hard breaks inside a list item and inside a quote',
        'Para before the block.\n\n- Alpha item one  \n  second line by two spaces\\\n  third line by a backslash\n'
        '\n> Beta quote one  \n> second quoted line\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(46, 'list', 'IMPORT', 'list item',
        'a bullet list right before an ordered one, a marker change from - to +, and a line of one space between it'
        'ems',
        'Para before the block.\n\n- Alpha item one\n- Beta item two\n1. Gamma item three\n2. Delta item four\n\nBe'
        'tween.\n\n- Epsilon\n- Zeta\n+ Eta\n+ Theta\n\nBetween.\n\n- Iota\n \n- Kappa\n\nPara after the block.\n',
        {}),
    add(47, 'paragraph', 'CORE', 'paragraph',
        'ten identical paragraphs; the edits are made on the fifth (nth=5)',
        (BEFORE + 'Same alpha line here.\n\n' * 10 + 'Para after the block.\n'),
        {'word': 'alpha', 'line': 'alpha', 'nth': 5}),
    add(48, 'code block', 'CORE', 'code',
        'a block of twelve identical code lines between two different ones; edits on the sixth (nth=6)',
        (BEFORE + '```python\nfirst = 0\n' + 'alpha = 1\n' * 12 + 'last = 9\n```\n' + AFTER),
        {'word': 'alpha', 'line': 'alpha', 'nth': 6, 'last': None}),
    add(49, 'code block', 'CORE', 'code',
        'three identical fences, a paragraph between each; edits on the second (nth=2)',
        'Para before the block.\n\n```python\nalpha = 1\nbeta = 2\n```\n\nBetween the blocks.\n\n```python\nalpha ='
        ' 1\nbeta = 2\n```\n\nBetween the blocks.\n\n```python\nalpha = 1\nbeta = 2\n```\n\nBetween the blocks.\n\n'
        'Para after the block.\n',
        {'word': 'alpha', 'line': 'alpha', 'nth': 2, 'last': None}),
    add(50, 'task list', 'CORE', 'task item',
        'eight identical open task lines; the fourth is ticked in the file (nth=4)',
        'Para before the block.\n\n- [ ] Alpha todo\n- [ ] Alpha todo\n- [ ] Alpha todo\n- [ ] Alpha todo\n- [ ] Al'
        'pha todo\n- [ ] Alpha todo\n- [ ] Alpha todo\n- [ ] Alpha todo\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha', 'nth': 4}),
    add(51, 'heading', 'CORE', 'paragraph',
        'three sections with the same heading, the same paragraph and the same fence; edits in the second (nth=2)',
        'Para before the block.\n\n### Example\n\nRun the alpha command:\n\n```sh\nalpha --run\n```\n\n### Example'
        '\n\nRun the alpha command:\n\n```sh\nalpha --run\n```\n\n### Example\n\nRun the alpha command:\n\n```sh\na'
        'lpha --run\n```\n\nPara after the block.\n',
        {'word': 'Run', 'line': 'Run', 'nth': 2}),
    add(52, 'table', 'CORE', 'table cell',
        'a table of six identical rows; edits on the third (nth=3)',
        'Para before the block.\n\n| Name | Value |\n| --- | --- |\n| alpha cell | one |\n| alpha cell | one |\n| a'
        'lpha cell | one |\n| alpha cell | one |\n| alpha cell | one |\n| alpha cell | one |\n\nPara after the bloc'
        'k.\n',
        {'word': 'alpha', 'line': 'alpha', 'nth': 3}),
    add(53, 'code block', 'CORE', 'code',
        'a code line equal to the paragraph before the block and to the one after',
        'Para before the block.\n\n```text\nPara before the block.\nalpha = 1\nPara after the block.\n```\n\nPara a'
        'fter the block.\n',
        {'word': 'alpha', 'line': 'alpha', 'last': None}),
    add(54, 'link', 'CORE', 'link',
        'a link whose text wraps over a soft break',
        'Para before the block.\n\nA line with [alpha link\ntext wrapped](https://example.com/page-one) in it.\n\nP'
        'ara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(55, 'code span', 'CORE', 'code span',
        'a code span that wraps over a soft break',
        'Para before the block.\n\nA line with `alpha code\nwrapped here` in it.\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(56, 'emphasis', 'CORE', 'emphasis',
        'bold that wraps over a soft break',
        'Para before the block.\n\nA line with **alpha bold\nwrapped here** in it.\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(57, 'html', 'CORE', 'HTML',
        "a break tag at a line's end, then a soft break",
        'Para before the block.\n\nAlpha line one<br>\nbeta line two\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(58, 'table', 'FULL', 'table cell',
        'a file that ends in a table',
        'Para before the block.\n\n| Name | Value |\n| --- | --- |\n| alpha cell | one |\n| gamma cell | three |\n',
        {'word': 'alpha', 'line': 'alpha',
         'last': 'gamma', 'file_line': '| alpha cell | one |', 'file_last': '| gamma cell | three |'}),
    add(59, 'link', 'CORE', 'link',
        'a file that ends in link reference definitions',
        'Para before the block.\n\nA line with [alpha ref][r1] and [beta ref][r2] in it.\n\n[r1]: https://example.c'
        'om/page-one\n[r2]: https://example.com/page-two\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(60, 'heading', 'CORE', 'heading',
        'a file that ends in a heading',
        'Para before the block.\n\n## Alpha heading last\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(61, 'thematic break', 'CORE', 'paragraph',
        'a file that ends in a rule',
        'Para before the block.\n\nAlpha paragraph here.\n\n---\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(62, 'footer', 'FULL', 'task item',
        'a file that already ends in a footer, with a task line appended after it',
        'Para before the block.\n\n- [ ] Alpha task one\n\nRead-only Footer For Sync\n\n* md2gdoc sync last change:'
        ' 0000-00-00 00:00am ZZZ\n* `notes/file.md`\n* https://docs.google.com/document/d/0000/edit\n- [ ] Beta tas'
        'k appended after the footer\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(63, 'footer', 'FULL', 'paragraph',
        "a file that ends in the footer's three bullets with no label over them",
        'Para before the block.\n\nAlpha paragraph here.\n\n* md2gdoc sync last change: 0000-00-00 00:00am ZZZ\n* `'
        'notes/file.md`\n* https://docs.google.com/document/d/0000/edit\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(64, 'footer', 'CORE', 'paragraph',
        "a heading for the footer's label, the list under it",
        'Para before the block.\n\n## Read-only Footer For Sync\n\n* md2gdoc sync last change: 0000-00-00 00:00am Z'
        'ZZ\n* `notes/file.md`\n* https://docs.google.com/document/d/0000/edit\n\nPara after the block.\n',
        {}),
    add(65, 'text', 'IMPORT', 'text',
        "the tool's marker lines and a line of seven equal signs as prose, and a heading underlined by seven",
        'Para before the block.\n\n<<<<<<< api-edited\n\nBetween.\n\n>>>>>>> hand-edited\n\nBetween.\n\nAlpha headi'
        'ng here\n=======\n\nPara after the block.\n',
        {}),
    add(66, 'text', 'CORE', 'text',
        'U+E907 and U+FFFC in a paragraph and in a code line',
        'Para before the block.\n\nA line with alpha \ue907 mark and \ufffc object in it.\n\n```python\nalpha = 1\n'
        'mark \ue907 and \ufffc here\ngamma = 3\n```\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(67, 'code block', 'CORE', 'code',
        'a vertical tab inside a code line, on both layers',
        'Para before the block.\n\n```python\nalpha = 1\nleft\x0bright = 2\ngamma = 3\n```\n\nPara after the block.'
        '\n',
        {'word': 'alpha', 'line': 'alpha', 'last': None}),
    add(68, 'code block', 'CORE', 'code',
        "code holding the run's own blank and indent marks as text",
        'Para before the block.\n\n```html\nalpha = 1\n&nbsp;\n&#9;beta\n&nbsp;&nbsp;gamma\n```\n\nPara after the b'
        'lock.\n',
        {'word': 'alpha', 'line': 'alpha', 'last': None}),
    add(69, 'paragraph', 'CORE', 'paragraph',
        'a paragraph that is one &nbsp;, used as a spacer',
        'Para before the block.\n\nAlpha paragraph here.\n\n&nbsp;\n\nGamma paragraph here.\n\nPara after the block'
        '.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(71, 'image', 'CORE', 'image',
        'an image by a path in the repository, inside a line',
        'Para before the block.\n\nA line with alpha ![diagram](docs/img/diagram.png) in it.\n\nPara after the bloc'
        'k.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(72, 'image', 'CORE', 'image',
        'a line of three badges, each an image inside a link',
        'Para before the block.\n\n[![alpha](https://github.githubassets.com/favicons/favicon.png)](https://example'
        '.com/a) [![beta](https://github.githubassets.com/favicons/favicon.png)](https://example.com/b) [![gamma](h'
        'ttps://github.githubassets.com/favicons/favicon.png)](https://example.com/c)\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(73, 'link', 'CORE', 'link',
        'list items that open with a link, with a code span inside a link, and with a bold label',
        'Para before the block.\n\n- [docs/alpha.md](docs/alpha.md): the alpha guide\n- [`beta()`](docs/beta.md#the'
        '-function) in code\n- **Gamma:** a label, then **`code in bold`**\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(74, 'link', 'CORE', 'link',
        'bare addresses holding underscores, a tilde, an ampersand query, a trailing period and parentheses',
        'Para before the block.\n\nSee alpha https://example.com/a_b_c/~user?x=1&y=2 and (https://example.com/wiki/'
        'A_(b)) and https://example.com/end.\n\nPara after the block.\n',
        {'word': 'alpha', 'line': 'alpha'}),
    add(75, 'table', 'CORE', 'table cell',
        'a table cell of 1,200 characters holding code spans and links',
        (BEFORE
        + '| Name | Value |\n| --- | --- |\n| alpha cell | '
        + 'A long cell with `code` and [a link](https://example.com/page) in it. ' * 17
        + '|\n'
        + AFTER),
        {'word': 'alpha', 'line': 'alpha'}),
    add(76, 'table', 'CORE', 'table cell',
        'a table of 120 rows',
        (BEFORE
        + '| Name | Value |\n| --- | --- |\n| alpha cell | one |\n'
        + ''.join(f'| row {n} | value {n} |\n' for n in range(2, 121))
        + AFTER),
        {'word': 'alpha', 'line': 'alpha'}),
    add(77, 'table', 'IMPORT', 'table cell',
        'alignment colons in a table inside a list item and inside a quote; a table with no outer bars of two rows;'
        ' a cell holding a box and one holding a bar in a code span',
        'Para before the block.\n\n- An item holding a table:\n\n  | Left | Right |\n  | :--- | ---: |\n  | one | t'
        'wo |\n\n> | Left | Right |\n> | :--- | ---: |\n> | one | two |\n\nName | Value\n:--- | ---:\none | two\nth'
        'ree | four\n\n| Done | Code |\n| --- | --- |\n| [x] | `a|b` |\n\nPara after the block.\n',
        {}),
    add(78, 'heading', 'CORE', 'heading',
        'three headings with no blank lines between, and a heading right under a paragraph line',
        'Para before the block.\n\n# Alpha one\n## Beta two\n### Gamma three\nA line right under.\n## Delta right a'
        'fter the line\n\nPara after the block.\n',
        {'word': 'Alpha', 'line': 'Alpha'}),
    add(79, 'heading', 'IMPORT', 'heading',
        'bold headings: bold-italic, two bold parts, underscores, closing hashes; setext under one and two hyphens',
        'Para before the block.\n\n## ***Alpha both***\n\n## **Beta** mid **gamma**\n\n## __Delta under__\n\n## **E'
        'psilon closed** ##\n\nZeta setext\n-\n\nEta setext\n--\n\nPara after the block.\n',
        {}),
    add(80, 'text', 'CORE', 'text',
        'a file of 3,000 lines: 250 sections, each a heading, a paragraph, a list and a fence; the edits in section'
        ' 125',
        (long_file()),
        {'word': 'alpha', 'line': 'alpha',
         'nth': 125, 'prose_word': 'after', 'prose_line': 'Para after the block.'}),
    add(81, 'text', 'IMPORT', 'text',
        'a file of 20,000 short paragraphs',
        (many_paragraphs(20000)),
        {}, layers=("raw",)),  # the review asked for the tool layer too: `files.update`
    # of this text got no answer from Google in seven tries of a minute each, and an `init` that is not answered
    # may leave a Doc no id names, which could not be trashed
    add(82, 'block quote', 'IMPORT', 'block quote',
        'a nested quote continued by a line with one mark fewer',
        'Para before the block.\n\n> > Alpha inner one\n> beta continues the inner paragraph\n\nPara after the bloc'
        'k.\n',
        {}),
    add(83, 'text', 'IMPORT', 'text',
        'lines that open with =, ---, a footnote mark, an image and a bar, each a paragraph',
        'Para before the block.\n\n= 5 is the alpha answer\n\n--- a dash-led line\n\n[^1] opens this line.\n\n![alt'
        '](https://github.githubassets.com/favicons/favicon.png) opens this one.\n\n| a bar opens this one\n\n[^1]:'
        ' The note.\n\nPara after the block.\n',
        {}),
    add(84, 'link', 'IMPORT', 'link',
        'definitions: a title on the next line, an address in angle brackets, one right under a paragraph line, a l'
        'abel defined twice',
        'Para before the block.\n\nAn [alpha ref][a], a [beta ref][b] and a [gamma ref][c].\n\n[a]: https://example'
        '.com/a\n  "Title on the next line"\n[b]: <https://example.com/b b>\n[c]: https://example.com/first\n[c]: h'
        'ttps://example.com/second\nA line right under a definition.\n\nPara after the block.\n',
        {}),
    add(85, 'entities and escapes', 'IMPORT', 'escape',
        'references at the edges of _REF, and references that would be markup',
        'Para before the block.\n\nEdges \\&copy; \\&copyx; \\&#1234567; \\&#12345678; \\&#xABCDEF; \\&#xABCDEF0; '
        '\\&frac12; &copy &amp here.\n\n&#42;not emphasis&#42; and &#35; not a heading and a&#10;newline and a&#9;t'
        'ab.\n\nPara after the block.\n',
        {}),
    add(86, 'text', 'IMPORT', 'text',
        'syntax GitHub does not have: a definition list, ==mark==, ^sup^, a wiki link, a heading id, [TOC], an abbr'
        'eviation',
        'Para before the block.\n\nAlpha term\n: Its definition\n\n==marked== and x^2^ and H~2~O and [[Wiki Page]] '
        'here.\n\n## Beta heading {#beta-id}\n\n[TOC]\n\n*[HTML]: Hyper Text\n\nPara after the block.\n',
        {}),
    add(87, 'html', 'IMPORT', 'HTML',
        "a README's head: a centered block holding a heading, an image and links",
        '<div align="center">\n\n# Alpha project\n\n<img src="https://github.githubassets.com/favicons/favicon.png"'
        ' width="64" alt="logo">\n\n[Docs](https://example.com/docs) | [Issues](https://example.com/issues)\n\n</di'
        'v>\n\nPara after the block.\n',
        {}),
    add(88, 'emphasis', 'IMPORT', 'emphasis',
        "the spec's hard emphasis cases",
        'Para before the block.\n\n*foo**bar**baz* and **foo*bar*baz** and *foo**bar* and **foo*bar** and __foo_bar'
        '__ and *(*foo*)* and ***foo** bar* and foo***bar***baz.\n\nPara after the block.\n',
        {}, layers=("raw",)),
    add(89, 'line endings', 'IMPORT', 'text',
        'a lone CR and a vertical tab inside a paragraph, on the raw layer',
        'Para before\rthe block.\n\nAlpha\x0bbeta here.\n\nPara after the block.\n',
        {}, layers=("raw",)),
    add(90, 'empty file', 'IMPORT', 'none',
        'blank lines only',
        '\n\n\n',
        {}, layers=("raw",)),
    add(91, 'empty file', 'IMPORT', 'none',
        'spaces and a tab only',
        '   \n\t\n',
        {}, layers=("raw",)),
    add(92, 'text', 'IMPORT', 'text',
        'a file of one megabyte of paragraphs',
        (many_paragraphs(10000, PAD)),
        {}, layers=("raw",)),
]

# ---- the samples. Each is fixed here, so two recordings are of the same cases.
# The tool layer with the footer on, as md2gdoc has it by default: every FULL case gets `init` and `sync` again,
# these get every standard edit too and the footer's own four.
FOOTER_SAMPLE = {"CB-001": "a fence at the margin", "CB-018": "a list item", "CB-501": "three blocks",
                 "HD-001": "a heading", "LI-001": "a list", "TB-001": "a table"}
# The raw layer through files.create: the import alone, on a Doc made for it and trashed.
CREATE_SAMPLE = ("CB-001", "CB-018", "HD-001", "LI-003", "TB-001", "IM-001")
# The tool layer with a scenario on a Doc of its own, newly created, to compare with the reset Docs. Each scenario
# costs one Doc, so each case has one here and one with the footer on, where `init` creates the Doc itself, which
# in the footer-on part it does not.
FRESH_SAMPLE = {"CB-001": ("doc_edits/D01",), "CB-501": ("file_edits/F01",), "CB-018": ("doc_edits/D03",),
                "HD-001": ("file_edits/F03",), "LI-001": ("doc_edits/D05",), "TB-001": ("file_edits/F01",)}
FRESH_FOOTER_SAMPLE = {"CB-001": ("file_edits/F04",), "CB-501": ("doc_edits/D01",), "CB-018": ("file_edits/F03",),
                       "HD-001": ("doc_edits/D01",), "LI-001": ("file_edits/F01",), "TB-001": ("doc_edits/D03",)}
assert set(FRESH_SAMPLE) == set(FRESH) == set(FRESH_FOOTER_SAMPLE)

# ---- the edits a person makes in the Docs editor (`record.py hand CASE STEP`). Written for CB-001; `api` names
# the Docs API edit of the same case the result is compared with, where one does the same thing.
HAND_STEPS = {
    "H1": {"kind": "autocorrect", "api": None, "do": [
        "Click at the very end of the line `Para after the block.` and press Enter.",
        "Type exactly, with the straight quotes of the keyboard, then one space: "
        "Wait... 1/2 (c) \"quoted\" 'single' a -- b",
        "Change nothing else, and do not undo what the editor changes by itself."]},
    "H2": {"kind": "Shift+Enter", "api": "D12", "do": [
        "In the code, click right after the word `alpha`, before the space.",
        "Hold Shift and press Enter once."]},
    "H3": {"kind": "a paste of several lines", "api": None, "do": [
        "In a plain text editor, type three lines: `PASTE one`, `PASTE two`, `PASTE three`. Select the three and "
        "copy them.",
        "In the Doc, click at the very end of the code line `gamma = 3` and press Enter.",
        "Paste with Cmd+V (Ctrl+V), not with `Paste without formatting`."]},
    "H4": {"kind": "toolbar bold", "api": "D10", "do": [
        "In the code, double-click the word `alpha` so that it alone is selected.",
        "Click the B button in the toolbar once."]},
    "H5": {"kind": "the Code block building block", "api": None, "do": [
        "Click at the very end of the line `Para after the block.` and press Enter.",
        "Open the menu Insert, then Building blocks, then Code block, and pick Python. If the menu has no Code "
        "block, this account's edition lacks it: press Ctrl-C in the terminal, and write that down in the README.",
        "Inside the new block type: hand = 1"]},
    "H6": {"kind": "Enter at the end of a block's last line", "api": "D16", "do": [
        "Click at the very end of the code line `gamma = 3`.",
        "Press Enter once and type: LASTADDED"]},
    "H7": {"kind": "a suggestion", "api": None, "do": [
        "At the top right, switch the mode from Editing to Suggesting.",
        "In the first paragraph, double-click the word `before` and type: SUGGESTED",
        "Leave the suggestion as it is, neither accepted nor rejected."]},
    # The steps the review of the case list added. `case` is the case a step is written for (the seven above are
    # written for HAND_CASE, and H2, H3, H4 and H6 are worth a second run on LI-001 or TL-001); `set`, whether it
    # is one of the first ten minutes (the seven above are) or of the rest.
    "H8": {"kind": 'tick and untick a checkbox', "api": None, "case": "TL-001", "set": "first", "do": [
        'Click the checkbox of the first open item, so that it is ticked.',
        'Click the checkbox of a ticked item, so that it is open. Where the case has none, tick a second open one'
        ' and click it again.']},
    "H9": {"kind": 'keys in a list', "api": None, "case": "LI-001", "set": "rest", "do": [
        "Click at the start of the second item's text and press Tab; click at the start of the third and press "
        'Tab twice, then Shift+Tab once.',
        "Click in the middle of the first item's text and press Enter; click at its end, press Enter and type: "
        'HANDITEM',
        'Click at the end of the last item, press Enter twice and type: AFTERLIST',
        "Click at the start of an item's text and press Backspace once."]},
    "H10": {"kind": 'markdown typed with `Automatically detect Markdown` on, then off',
            "api": None, "case": "PA-001", "set": "rest", "do": [
        'In Tools, Preferences, switch `Automatically detect Markdown` on.',
        'At the end of the Doc press Enter and type each of these, Enter after each: **bold** then a space; # '
        'Heading; - item; 1. item; [] box; three backticks; ---',
        'Run the step a second time on a new Doc with the setting off, and say which in the note.']},
    "H11": {"kind": 'a paste of rich text', "api": None, "case": "PA-001", "set": "rest", "do": [
        'Copy a few lines from a web page that hold a link, a list and coloured text; at the end of the Doc press'
        ' Enter and paste with Cmd+V.',
        'Copy three coloured lines from a code editor; press Enter and paste with Cmd+V.',
        'Paste the same two once more with `Paste without formatting`.']},
    "H12": {"kind": 'chips', "api": None, "case": "PA-001", "set": "rest", "do": [
        'At the end of the Doc press Enter, paste the address https://example.com/page and press Tab to accept '
        'the chip the editor offers.',
        'Press Enter and with @ insert a date chip, a person chip and a file chip; with Insert, Dropdown, a '
        'dropdown.']},
    "H13": {"kind": 'the Insert menu: line, page break, table of contents, equation, footnote, header',
            "api": None, "case": "HD-001", "set": "rest", "do": [
        'At the end of the Doc press Enter, then Insert, Horizontal line; Insert, Break, Page break.',
        'Insert, Table of contents; Insert, Equation, and type x=1 in it.',
        'Click after a word of the first paragraph, Insert, Footnote, and type: HANDNOTE',
        'Insert, Headers and footers, Header, and type: HANDHEADER. Insert, Page numbers.']},
    "H14": {"kind": 'a table by the menu and the keys', "api": None, "case": "TB-001", "set": "rest", "do": [
        'At the end of the Doc press Enter, then Insert, Table, two by two; type a, b, c, d in its cells.',
        "With the caret in its last cell press Tab (a new row); in a cell of the case's own table press Enter.",
        "Select two cells of one row of the new table and merge them; delete a row of the case's table from the "
        'menu.',
        "Run the step a second time on a new Doc and delete the case's whole table."]},
    "H15": {"kind": 'images and drawings', "api": None, "case": "IM-001", "set": "rest", "do": [
        'At the end of the Doc press Enter; insert a small image by upload, one by drag from the desktop, one by '
        'paste.',
        'Insert, Drawing, New, draw a line and save; Insert, Chart, Bar.',
        'Click the image the case came with and drag a corner so that it is half as wide.']},
    "H16": {"kind": 'the style menu, alignment, indent and spacing',
            "api": None, "case": "PA-001", "set": "rest", "do": [
        'Click in the first paragraph and pick Heading 2 in the style menu; in the last, Title; in a new one, '
        'Subtitle.',
        'Click in a paragraph and centre it; in another, click Increase indent; in another, set line spacing to '
        'Double.']},
    "H17": {"kind": 'the toolbar and keys beyond bold', "api": None, "case": "CB-001", "set": "rest", "do": [
        'On one word of prose each: italic, underline, strikethrough, a text colour, a highlight, the font '
        'Courier New, superscript.',
        'The same on words of the code. Then select one line of the code and pick Format, Clear formatting.',
        'Run the step a second time on a new Doc: select the whole code and pick Clear formatting.']},
    "H18": {"kind": 'keys in a code run', "api": None, "case": "CB-001", "set": "first", "do": [
        'In the code, click in the middle of the line `alpha = 1` and press Enter.',
        'Click at the start of the line `beta = 2` and press Backspace once; click at the start of `gamma = 3` '
        'and press Tab.',
        "Click right before the code's first character and type: FIRST. Click right after its last and type: LAST",
        'Run the step a second time on a new Doc: select the whole code and press Delete. A third time: select '
        'from the middle of the first code line to the middle of the last and press Delete.']},
    "H19": {"kind": "the native code block's own menu", "api": None, "case": "CB-018", "set": "first", "do": [
        "The fence in the list item came in as a code block of the editor's own. In the block's menu at its top, "
        'pick another language.',
        'Click at the end of its first line and type: HANDTYPED',
        'Run the step a second time on a new Doc: delete the block by its handle.']},
    "H20": {"kind": 'move a block; undo after a sync', "api": None, "case": "CB-501", "set": "rest", "do": [
        'Select the second code block whole, cut it, click right before the first block and paste.',
        'Click in the paragraph `Para after the block.` and press Alt+Shift+Up twice.',
        "After the command's sync has run, come back, press Cmd+Z once, and run `sync` on the file once more by "
        'hand; write in the note what it said.']},
    "H21": {"kind": 'Find and replace, Replace all', "api": None, "case": "CB-501", "set": "rest", "do": [
        'Open Edit, Find and replace; find alpha, replace with ALPHA, match case on; click Replace all.']},
    "H22": {"kind": 'comments and suggestions of each kind', "api": None, "case": "CB-001", "set": "rest", "do": [
        'Select a word of prose and add the comment: on prose. Select a word of the code and add the comment: on '
        'code.',
        'In Suggesting mode: change one word and accept it; change another and reject it; delete the whole last '
        'paragraph and leave it pending; type SUGGESTED inside the code and leave it pending.',
        "After the command's sync, change a line of the file so that the whole Doc is replaced, sync by hand, and"
        ' write in the note which comments are still on their words.']},
    "H23": {"kind": 'autocorrect at more places', "api": None, "case": "CB-001", "set": "rest", "do": [
        'At the end of the Doc press Enter and type, each on a line of its own: a sentence that starts in lower '
        'case; the address example.com/page and a space; 1/2 (c) -- "q" \'q\'',
        'Click at the end of a line of the code, press Enter and type the same three there.']},
    "H24": {"kind": 'the footer by hand', "api": None, "case": "CB-001", "set": "rest", "do": [
        'Use `--layer tool`; before this step run `sync --footer` on the file by hand so that the Doc has a '
        'footer.',
        "Click at the end of the footer's last bullet, press Enter and type: FOURTH",
        "Run the step again on new Docs for each of: delete the footer's label; delete the whole footer; change a"
        ' digit of its time.']},
    "H25": {"kind": 'a second document tab', "api": None, "case": "PA-001", "set": "rest", "do": [
        'Add a tab to the document (the plus in the left panel) and type in it: SECONDTAB text.']},
    "H26": {"kind": 'select all and delete; undo; restore a version',
            "api": None, "case": "CB-001", "set": "rest", "do": [
        'Press Cmd+A and Delete. Then press Cmd+Z once.',
        'Run the step a second time on a new Doc: change a word, then File, Version history, See version history,'
        ' and restore the oldest version.']},
    "H27": {"kind": 'a list changed by the menu', "api": None, "case": "LI-001", "set": "rest", "do": [
        'Select the list and pick the checklist button; on a new Doc, the numbered list button.',
        'On a numbered list: right-click, Restart numbering, and give 5 as the start number; pick another glyph '
        'in Format, Bullets and numbering.']},
    "H28": {"kind": 'links by Cmd+K', "api": None, "case": "LK-001", "set": "rest", "do": [
        'Select a word of prose, press Cmd+K and give https://example.com/hand',
        "Click the case's own link and change its address to https://example.com/changed; on another link, remove"
        ' it.',
        'Select a word, press Cmd+K and pick a heading of this Doc, where it has one.']},
    "H29": {"kind": "another person's edit while `sync` runs", "api": None, "case": "CB-001", "set": "rest", "do": [
        'This step is not for `record.py hand`, which runs the sync after Enter. In a folder of your own, `init` '
        "the case's file, change a line of the file, and start `sync`; while it runs, type in the Doc.",
        'Write down what `sync` said and what the Doc and the file hold; a second `sync` after it, too.']},
    "H30": {"kind": 'characters by the keyboard and the picker', "api": None, "case": "PA-001", "set": "rest", "do": [
        'At the end of the first paragraph press Opt+Space (a no-break space) and type: NBSP',
        'Insert an emoji from the picker (@ or Insert, Emoji), and a character from Insert, Special characters.']},
}
HAND_CASE = "CB-001"
HAND_FIRST = tuple(k for k, v in HAND_STEPS.items() if v.get("set", "first") == "first")
HAND_REST = tuple(k for k in HAND_STEPS if k not in HAND_FIRST)

BY_ID = {c["id"]: c for c in CASES}
assert len(BY_ID) == len(CASES), "a case id is used twice"


def combined(cases: list[dict]) -> str:
    """Every case under its own heading in one text, the open-ended ones last, for the combined run."""
    order = [c for c in cases if not c["open_ended"]] + [c for c in cases if c["open_ended"]]
    parts = []
    for c in order:
        md = c["markdown"]
        parts.append(f"## {c['id']}\n\n{md}{'' if md.endswith(chr(10)) else chr(10)}")
    return "\n".join(parts)


def combined_groups(cases: list[dict], most: int) -> tuple[list[tuple[str, list[dict]]], dict[str, str]]:
    """The texts of the combined run: the raw-layer cases of each feature in groups of up to `most`, each group
    with at most one open-ended case, which is its last; and the cases left out, each with the reason. A case
    that is itself only at a file's start (`alone`) is left out; so is an open-ended case when every group of
    its feature already ends in one."""
    groups: list[tuple[str, list[dict]]] = []
    left_out: dict[str, str] = {}
    by_feature: dict[str, list[dict]] = {}
    for c in cases:
        if "raw" not in c["layers"]:
            continue
        if c["alone"]:
            left_out[c["id"]] = c["alone"]
        else:
            by_feature.setdefault(c["feature"], []).append(c)
    for feature, members in by_feature.items():
        closed = [c for c in members if not c["open_ended"]]
        open_ended = [c for c in members if c["open_ended"]]
        chunks = [closed[n:n + most - 1] for n in range(0, len(closed), most - 1)] or [[]]
        for n, chunk in enumerate(chunks, 1):
            if open_ended:
                chunk = chunk + [open_ended.pop(0)]
            if chunk:
                groups.append((f"{feature} {n}", chunk))
        for c in open_ended:
            left_out[c["id"]] = "it swallows what follows it, and every text of its feature already ends in such a case"
    return groups, left_out
