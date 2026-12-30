"""A model of a Google Doc for the writer's tests (PT-066 step 3, release B part 2; PD-005, R6), with no network.

`Doc` holds a Doc as its body: paragraphs and tables, each paragraph a list of atoms, one per index of the Docs API
(one UTF-16 code unit, or one element that is no text), each with its text style; and a paragraph's own style, its
bullet, its tick. It is made from a `documents.get` (`Doc.of`), applies a `documents.batchUpdate` request list
(`apply`), and gives a `documents.get` again (`get`) and the markdown export (`export`), for exactly the request
kinds the writer of R6 sends, and since PT-066 step 4's plan step 3 the table requests, the numbered presets and
leading tabs, which the block rewrite of PD-006 needs (`TableRequests`, `NumberedPresets`, `LeadingTabs`). Each
rule names its source: a recorded case, or "API reference, not measured"; leading tabs only as the live run's W3
and B5 measured them.

Its truth is the evidence. `Proof` holds it against every recorded Doc of the round-trip record's raw layer and of
the write-side pilot: the export the model gives of each recorded `documents.get` against the export recorded with
it, and for every recorded request list on a Doc whose `documents.get` is recorded before it, the model's Doc after
against the recorded one, its `documents.get` and its export. A Doc holds two things its `documents.get` does not
show: which boxes are ticked, and each code block's info string. Both are read from the export recorded beside the
`documents.get` (`Doc.of(get, export)`); after requests the model keeps them itself, and the proof holds what it
kept against the export recorded after.

`Doc.parse` makes the Doc Google's import makes of a file, for the fuzz's generated files: `Proof` holds it to the
`documents.get` of every recorded import (388 of the 540 with no image the same, 116 it makes no Doc of, 36 named
that differ) and, for each block kind the fuzz generates, to every recorded import of a file in the generator's
forms, none of which differs. The fuzz and the record proof of tests/test_writer.py start from the recorded
`documents.get` wherever the record has one, and from parse only for those kinds.

What the model does not do, and so what no test built on it shows: Google's import in a whole replace, which a test
either ends at or takes as parse's; a footnote's segment; an insert inside a surrogate pair; a delete across part
of a table; a table in a cell or at a segment's end; a numbered glyph's export no record shows; and every request kind
`KINDS` does not name. The counts it is proven for are in `Proof`'s constants, and every recorded case the model does
not give is listed by kind there, so that a change of the model shows. `Proof` also holds md2gdoc.SHAPES, the request
shapes the writer may send, to the record: each with a recorded case the model gives as Google did, none otherwise;
an insert's shape names the classes of character it carries beyond plain words (md2gdoc.INSERT_PUNCTUATION, derived
from the record here again), so its content is proven as well as its context.
No test here compares the model with itself: each holds it to a recorded `documents.get` or export.
"""

from __future__ import annotations

import collections
import copy
import functools
import json
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")) if p not in sys.path]

CODE_MARK = ""
OBJ = "￼"  # an atom that is no text: an image, a rule, a footnote mark, a page break
MONO = "Roboto Mono"
KINDS = ("insertText", "deleteContentRange", "updateTextStyle", "updateParagraphStyle", "createParagraphBullets",
         "deleteParagraphBullets", "insertTable", "insertTableRow", "insertTableColumn", "deleteTableRow",
         "deleteTableColumn", "pinTableHeaderRows")
# The paragraph fields a request may set back to their default by naming them in its mask with no value (PT-066 step
# 4, plan step 4, PD-006's block rewrite): API reference, not measured
RESET_PARAGRAPH = frozenset({"alignment", "direction", "indentEnd", "indentFirstLine", "indentStart", "lineSpacing",
                             "spaceAbove", "spaceBelow", "spacingMode"})
# The numbered presets (PT-066 step 4, plan step 3): API reference, not measured, since no recorded or live batch sends
# one. Each its glyph types at the first three levels, repeated below them, and its glyph format at a level n
NUMBERED_PRESET = {
    "NUMBERED_DECIMAL_ALPHA_ROMAN": (("DECIMAL", "ALPHA", "ROMAN"), lambda n: f"%{n}."),
    # levels 3 to 8 as Google's import of a `1)` list gives them (LI-006 raw import), which the reference does not name
    "NUMBERED_DECIMAL_ALPHA_ROMAN_PARENS": (("DECIMAL", "ALPHA", "ROMAN"),
                                            lambda n: f"%{n})" if n < 3 else f"(%{n})" if n < 6 else f"%{n}."),
    "NUMBERED_DECIMAL_NESTED": (("DECIMAL",) * 3, lambda n: "".join(f"%{j}." for j in range(n + 1))),
    "NUMBERED_UPPERALPHA_ALPHA_ROMAN": (("UPPER_ALPHA", "ALPHA", "ROMAN"), lambda n: f"%{n}."),
    "NUMBERED_UPPERROMAN_UPPERALPHA_DECIMAL": (("UPPER_ROMAN", "UPPER_ALPHA", "DECIMAL"), lambda n: f"%{n}."),
    "NUMBERED_ZERODECIMAL_ALPHA_ROMAN": (("ZERO_DECIMAL", "ALPHA", "ROMAN"), lambda n: f"%{n}."),
}
# The colours Google gives words, every recorded import and request (PT-066 plan step 6's remainder): a code span's
# green (the import alone; a code font put on by a request sets none), and a link's, with an underline, which the
# import gives a link and `updateTextStyle` too when it puts a link on, over whatever colour the words had (D27; a
# code line's grey, CB-001; a code span's green, CS-503), and takes off with the link (the live run's W11)
CODE_GREEN = {"color": {"rgbColor": {"red": 0.09411765, "green": 0.5019608, "blue": 0.21960784}}}
LINK_BLUE = {"color": {"rgbColor": {"red": 0.06666667, "green": 0.33333334, "blue": 0.8}}}
# What a cell of a table `insertTable` makes holds explicitly, every recorded D39 and E2's `table made`
CELL_DEFAULTS = {"alignment": "START", "avoidWidowAndOrphan": False, "direction": "LEFT_TO_RIGHT",
                 "indentEnd": {"unit": "PT"}, "indentFirstLine": {"unit": "PT"}, "indentStart": {"unit": "PT"},
                 "keepLinesTogether": False, "keepWithNext": False, "lineSpacing": 100, "pageBreakBefore": False,
                 "shading": {"backgroundColor": {}}, "spaceAbove": {"unit": "PT"}, "spaceBelow": {"unit": "PT"},
                 "spacingMode": "COLLAPSE_LISTS",
                 **{"border" + side: {"color": {}, "width": {"unit": "PT"}, "padding": {"unit": "PT"},
                                      "dashStyle": "SOLID"} for side in ("Between", "Bottom", "Left", "Right", "Top")}}
# The paragraph fields a request may set to a value, as E2 and the record's D33 sent them
SET_PARAGRAPH = frozenset({"indentEnd", "indentFirstLine", "indentStart", "spaceAbove", "spaceBelow", "spacingMode"})
# The glyph types whose numbers the export writes as the record shows it: as decimal numbers, whatever the type
# (`Proof.test_the_export_of_every_recorded_doc`, Google's imports of `1.` and `1)` lists nested three deep, CB-019,
# LI-006). Another type, or a format of more than one number (NUMBERED_DECIMAL_NESTED), no export shows: `export`
# raises Unknown for it, so no test rests on it
EXPORTED_GLYPH_TYPES = ("DECIMAL", "ALPHA", "ROMAN")
# A preset's glyphs at the first three levels, repeated below them; a box's none. The ones beyond the first two as the
# live run measured them (tests/roundtrip/live, D5 (c): each preset made again over a list's items, both runs)
PRESET_GLYPH = {"BULLET_DISC_CIRCLE_SQUARE": ("●", "○", "■"), "BULLET_CHECKBOX": None,
                "BULLET_ARROW_DIAMOND_DISC": ("➔", "◆", "●"), "BULLET_ARROW3D_CIRCLE_SQUARE": ("➢", "○", "■"),
                "BULLET_DIAMOND_CIRCLE_SQUARE": ("◆", "○", "■"),
                "BULLET_DIAMONDX_ARROW3D_SQUARE": ("❖", "➢", "■"),
                "BULLET_DIAMONDX_HOLLOWDIAMOND_SQUARE": ("❖", "◇", "■"),
                "BULLET_STAR_CIRCLE_SQUARE": ("★", "○", "■"), "BULLET_LEFTTRIANGLE_DIAMOND_DISC": ("◄", "◆", "●")}
# The glyphs Google's export writes `-` for, at a list's first level (D5 (c)); `+` and `-` as the import made them
# write themselves; every other glyph `*`
DASH_GLYPHS = ("-", "➔", "➢", "◄")


def units16(text: str) -> list[str]:
    """A text as its UTF-16 code units, each a one-character string: one Docs API index each."""
    b = text.encode("utf-16-le", "surrogatepass")
    return [chr(int.from_bytes(b[k:k + 2], "little")) for k in range(0, len(b), 2)]


def text16(units: list[str]) -> str:
    return "".join(units).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def style_key(ts: dict) -> str:
    return json.dumps(ts or {}, sort_keys=True)


@functools.lru_cache(maxsize=None)
def _style(key: str) -> dict:
    """A style key read back, once a key: the dict is shared, so a reader never changes it."""
    return json.loads(key)


class Para:
    """One paragraph: `atoms` [(unit, text style as a JSON key, an object or None)], its last atom its newline;
    `style` its paragraphStyle; `bullet` (list id, nesting level) or None; `ticked`."""

    __slots__ = ("atoms", "style", "bullet", "ticked", "info")

    def __init__(self, atoms, style, bullet=None, ticked=False, info=None):
        self.atoms, self.style, self.bullet, self.ticked, self.info = atoms, style, bullet, ticked, info

    def copy(self):
        return Para(list(self.atoms), dict(self.style), self.bullet, self.ticked, self.info)

    @property
    def text(self) -> str:
        return text16([a[0] for a in self.atoms])

    @property
    def named(self) -> str:
        return self.style.get("namedStyleType", "NORMAL_TEXT")

    def __len__(self):
        return len(self.atoms)


class Table:
    __slots__ = ("rows", "props", "pinned")

    def __init__(self, rows, props, pinned=0):
        self.rows, self.props = rows, props  # rows: [[[Para, ...] a cell, ...] a row, ...]
        self.pinned = pinned  # how many rows, from the first, are header rows (`tableRowStyle.tableHeader`)

    def copy(self):
        return Table([[[p.copy() for p in cell] for cell in row] for row in self.rows], self.props, self.pinned)

    def __len__(self):
        return 2 + sum(1 + sum(1 + sum(len(p) for p in cell) for cell in row) for row in self.rows)


class Refused(Exception):
    """What Google answers with HTTP 400: nothing of the batch is in the Doc."""


class Unknown(Exception):
    """A request the model does not know: no test on the model may rest on it."""


class Doc:
    def __init__(self, body, lists, extra):
        self.body, self.lists, self.extra = body, lists, extra  # extra: what `get` gives back as it was
        self.images: dict = {}
        self.revision = 1

    # ---- from a documents.get

    @classmethod
    def of(cls, get: dict, export: str | None = None) -> "Doc":
        def para(el):
            p = el["paragraph"]
            atoms = []
            for e in p["elements"]:
                if "textRun" in e:
                    k = style_key(e["textRun"].get("textStyle"))
                    atoms += [(u, k, None) for u in units16(e["textRun"]["content"])]
                else:
                    name = next(n for n in e if n not in ("startIndex", "endIndex"))
                    body = {n: v for n, v in e[name].items() if n != "textStyle"}
                    atoms.append((OBJ, style_key(e[name].get("textStyle")), (name, json.dumps(body, sort_keys=True))))
            b = p.get("bullet")
            return Para(atoms, dict(p["paragraphStyle"]),
                        (b["listId"], b.get("nestingLevel", 0), style_key(b.get("textStyle"))) if b else None)

        def content(items):
            out = []
            for el in items:
                if "paragraph" in el:
                    out.append(para(el))
                elif "table" in el:
                    t = el["table"]
                    out.append(Table([[content(c["content"]) for c in r["tableCells"]] for r in t["tableRows"]],
                                     {k: v for k, v in t.items() if k != "tableRows"},
                                     sum(bool((r.get("tableRowStyle") or {}).get("tableHeader"))
                                         for r in t["tableRows"])))
                elif "sectionBreak" in el:
                    continue
                else:
                    raise Unknown(f"an element {sorted(el)}")
            return out

        doc = cls(content(get["body"]["content"]), copy.deepcopy(get.get("lists", {})),
                  {k: copy.deepcopy(v) for k, v in get.items() if k not in ("body", "lists")})
        if export is not None:
            doc.read_signs(export)
        return doc

    def read_signs(self, export: str) -> None:
        """What the export shows and the `documents.get` does not: each box's tick, each code block's info."""
        ticks = [m.group(1) == "x" for m in re.finditer(r"(?m)^[ \t]*[-*] \[([ x])\] ", export)]
        boxes = [p for p in self.paras() if self.kind_of(p) == "box"]
        for p, t in zip(boxes, ticks):
            p.ticked = t
        infos = iter([m.group(2) for m in re.finditer(r"(?m)^(`{3,})(.*)$", export)][0::2])
        inside = False
        for p in self.paras():
            for a in p.atoms:
                if a[0] == CODE_MARK:
                    if not inside:
                        p.info = next(infos, "")
                    inside = not inside

    @classmethod
    def parse(cls, text: str, exact: bool = True) -> "Doc | None":
        """The Doc Google's import makes of the file `text`, as `Proof.test_parse_is_google_s_import` holds it to
        the record; None where the text holds what this does not make (HTML, an image, a footnote, a
        quote of a list or a code block, an indented code block) or, with `exact`, where the Doc made does not export
        as `text`, which a fake Drive whose Doc is given as its export needs."""
        import md2gdoc
        us, lines = md2gdoc.units(text, front_matter=False)  # front matter is markdown to Google (FM-001 raw)
        body, lists, prev = [], {}, None
        last_list = None  # the list of the last item of the first level: its id, its family, its last number
        plain = lambda: style_key({})

        def family(u):
            """What keeps items one list: the bullet's character, or a number's delimiter."""
            m = re.match(r"^\s*(?:([-*+])|\d+([.)]))", u["src"][0])
            return (m.group(1) or m.group(2)) if m else None

        def atoms_of(tokens, white, bold=False, spans=iter(())):
            """A unit's tokens as Google's import styles them: a space inside one span of the file's, a style's or a
            link's, takes it (EM-001, ST-001, TX-523 raw), and one between two spans does not (CB-395, CS-008 raw,
            which parse gives as Google's import since PT-066 plan step 6's gate round 1; md2gdoc's `spans`), a
            relative target is given `http://` (LK-009, LK-573 raw), an `#anchor` none (the fourth live run's G5,
            both runs), bold in a
            heading only where the file's heading is bold whole (HD-005, HD-579 raw: the export shows every heading
            bold, so only the file can say), and a table's first row bold (CB-346 raw). `white` gives each space
            token's run as the file has it: one holding a tab or a non-breaking space is kept (TX-002, TX-005, EN-001
            raw), and so is a run of spaces (HT-004 raw: `word <!-- a comment inside --> and` is "word  and"); a soft
            break with the spaces around it is one space (PA-001, PA-004 raw), and so is any other run, which no case
            shows."""
            out = []
            tokens = list(tokens)
            for n, (t, styles, link) in enumerate(tokens):
                if t == " ":
                    run = next(white, " ")
                    span = next(spans, None)
                    t = run if "\n" not in run and ("\t" in run or "\xa0" in run or set(run) == {" "}) else " "
                    before = next((x for x in reversed(tokens[:n]) if x[0] != " "), None)
                    after = next((x for x in tokens[n + 1:] if x[0] != " "), None)
                    if before is not None and after is not None and span is not None:  # inside one span alone
                        styles = frozenset(span[0]) & frozenset(before[1]) & frozenset(after[1])
                        link = span[1] if span[1] is not None and before[2] == after[2] == span[1] else None
                ts = {}
                if "strong" in styles or bold:
                    ts["bold"] = True
                if "em" in styles:
                    ts["italic"] = True
                if "s" in styles:
                    ts["strikethrough"] = True
                if "code" in styles:
                    ts["weightedFontFamily"] = {"fontFamily": MONO, "weight": 400}
                    ts["foregroundColor"] = CODE_GREEN
                if link:
                    ts.update(foregroundColor=LINK_BLUE, underline=True)
                    ts["link"] = {"url": _google_url(link)}
                out += [(u, style_key(ts), None) for u in units16("\x0b" if t == "\n" else t)
                        if u != CODE_MARK]  # Google's import drops the code mark from text (TX-566 raw)
            return out

        k = 0
        while k < len(us):
            u = us[k]
            kind = u["kind"]
            if kind[0] in ("html", "front") or any("image" in t[1] for t in u["tokens"]):
                return None
            # Google's import: one empty paragraph between two blocks, none beside a heading, after a code block's
            # closing mark or between a tight list's items; one first in a Doc that opens with a code block or a
            # table (PD-005, R6, "A new block and the empty paragraph"; held against every recorded import by
            # `Proof.test_parse_is_google_s_import`)
            if prev is None:
                if kind[0] in ("code", "row"):
                    body.append(Para([("\n", plain(), None)], {"namedStyleType": "NORMAL_TEXT"}))
            elif kind[0] == "item" and prev[0] == "item":  # items side by side; a blank line between two of one
                if u["map"][0] > prev[1] and family(u) == prev[2]:  # list is an empty indented paragraph (LI-008)
                    body.append(Para([("\n", plain(), None)], {"namedStyleType": "NORMAL_TEXT", "indentStart": {
                        "magnitude": 36 * prev[3], "unit": "PT"}}))
            elif not (kind[0] == "heading" or prev[0] in ("heading", "code")):
                body.append(Para([("\n", plain(), None)], {"namedStyleType": "NORMAL_TEXT"}))
            if kind[0] == "para":
                if kind[4]:
                    return None
                style = {"namedStyleType": "NORMAL_TEXT"}
                if kind[3] == 1:
                    style["indentEnd"] = {"magnitude": 30, "unit": "PT"}
                elif kind[3]:
                    return None
                body.append(Para(atoms_of(u["tokens"], iter(u["white"]), spans=iter(u.get("spans", ()))) +
                                 [("\n", plain(), None)], style))
            elif kind[0] == "heading":
                level = int(kind[1][1:])
                # the heading's words read as a paragraph's, so that the bold the file gives them is kept
                inner = md2gdoc.units(re.sub(r"^#+[ \t]+|[ \t]+#+[ \t]*$", "", u["src"][0].strip()) + "\n")[0] \
                    if u["src"][0].lstrip().startswith("#") else []
                use = inner[0] if len(inner) == 1 and inner[0]["kind"][0] == "para" and \
                    [t[0] for t in inner[0]["tokens"]] == [t[0] for t in u["tokens"]] else u
                atoms = atoms_of(use["tokens"], iter(use["white"]), spans=iter(use.get("spans", ()))) + \
                    [("\n", plain(), None)]
                style = {"namedStyleType": f"HEADING_{level}", "headingId": "h.model"}
                if prev is not None and prev[0] == "code":  # it shares the closing mark's paragraph (CB-351 raw)
                    body[-1] = Para(body[-1].atoms[:1] + atoms, style)
                else:
                    body.append(Para(atoms, style))
            elif kind[0] == "item":
                if kind[3]:
                    return None
                src = u["src"][0].lstrip()
                marker = (re.match(r"^([-*+]|\d+[.)])", src) or re.match(r"^\S*", src)).group(0)
                opens = prev is None or prev[0] != "item" or kind[4] == 1 and (
                    family(u) != prev[2] or bool(kind[2]) != last_list[1][1])  # LI-011, TL-543 raw
                if opens:
                    # the id of the list before it where that is one of its character (a box's its own), whatever
                    # stands between the two, and of a numbered one only where its number goes on from the last
                    # (every recorded import: LI-009, LI-019, CB-018, TX-580 `-`; CB-020 boxes; LI-514, CB-019
                    # numbers that go on; LI-546, E3, a list of another character between them, an id of its own;
                    # `E1 gdoc 8`, a second list that starts again at 1, its own); the live run's E2 rests on it:
                    # `createParagraphBullets` over one such list changes every one
                    of = (family(u), bool(kind[2]))
                    if not (last_list is not None and last_list[1] == of and (
                            kind[1] != "ordered" or int(marker[:-1] or 1) == last_list[2] + 1)):
                        lid = f"parsed.{len(lists) + 1}"
                        lists[lid] = {"listProperties": {"nestingLevels": []}}
                        last_list = (lid, of, int(marker[:-1] or 1) - 1 if kind[1] == "ordered" else 0)
                if kind[4] == 1:
                    last_list = (lid, last_list[1], last_list[2] + 1)
                levels = lists[lid]["listProperties"]["nestingLevels"]
                while len(levels) < kind[4]:
                    levels.append(None)
                if kind[2]:
                    glyph = {"glyphType": "GLYPH_TYPE_UNSPECIFIED"}
                elif kind[1] == "ordered":
                    glyph = {"glyphType": "DECIMAL", "glyphFormat": "%0" + marker[-1],
                             "startNumber": int(marker[:-1] or 1)}
                else:
                    glyph = {"glyphSymbol": marker if marker in ("-", "+") else "\u25cf"}
                if levels[kind[4] - 1] is None:
                    levels[kind[4] - 1] = glyph
                elif levels[kind[4] - 1] != glyph and not (kind[1] == "ordered"
                                                           and levels[kind[4] - 1].get("glyphType") == "DECIMAL"):
                    return None
                p = Para(atoms_of(u["tokens"], iter(u.get("white", ())), spans=iter(u.get("spans", ()))) +
                         [("\n", plain(), None)],
                         {"namedStyleType": "NORMAL_TEXT", "indentFirstLine": {"magnitude": 18, "unit": "PT"},
                          "indentStart": {"magnitude": 36, "unit": "PT"}}, (lid, kind[4] - 1, plain()),
                         kind[2] == "ticked")
                body.append(p)
            elif kind[0] == "code":
                if kind[3] or kind[4] or not u.get("fenced"):
                    return None
                code_lines = [t[0] for t in u["tokens"]] or [""]
                mono = style_key({"weightedFontFamily": {"fontFamily": MONO, "weight": 400}})
                for n, line in enumerate(code_lines):
                    atoms = ([(CODE_MARK, plain(), None)] if n == 0 else []) + \
                        [(c, mono, None) for c in units16(line)] + [("\n", mono, None)]
                    body.append(Para(atoms, {"namedStyleType": "NORMAL_TEXT"}, info=u.get("info") if n == 0 else None))
                body.append(Para([(CODE_MARK, plain(), None), ("\n", plain(), None)],
                                 {"namedStyleType": "NORMAL_TEXT"}))
            elif kind[0] == "row":
                rows = []
                while k < len(us) and us[k]["kind"][0] == "row" and \
                        (not rows or us[k]["map"][0] == us[k - 1]["map"][1]):
                    cells, cur, white, spans = [], [], iter(us[k]["white"]), iter(us[k].get("spans", ()))
                    for t in us[k]["tokens"]:
                        if t[0] == "|" and "cell" in t[1]:
                            # a first-row cell's newline bold too, where the cell has words (every markdown table of
                            # the record's imports, `Proof.test_a_header_cell_s_newline_as_google_s_import`); an
                            # empty one's plain, as no record shows one
                            words = atoms_of(cur, white, bold=not rows, spans=spans)
                            cells.append([Para(words + [
                                ("\n", style_key({"bold": True}) if not rows and words else plain(), None)],
                                {"namedStyleType": "NORMAL_TEXT"})])
                            cur = []
                        else:
                            cur.append(t)
                    rows.append(cells)
                    k += 1
                if len({len(r) for r in rows}) != 1:
                    return None
                # its first row a header row (`tableRowStyle.tableHeader`), as Google's import gives every markdown
                # table (the fourth live run's G4, both runs)
                body.append(Table(rows, {"rows": len(rows), "columns": len(rows[0])}, pinned=1))
                prev = ("row", us[k - 1]["map"][1], None, 0)
                continue
            elif kind[0] == "rule":
                body.append(Para([(OBJ, plain(), ("horizontalRule", "{}")), ("\n", plain(), None)],
                                 {"namedStyleType": "NORMAL_TEXT"}))
            else:
                return None
            prev = (kind[0], u["map"][1], family(u) if kind[0] == "item" and kind[4] == 1 else
                    prev[2] if prev is not None and kind[0] == "item" else None, kind[4])
            k += 1
        if not body or isinstance(body[-1], Table):  # a Doc ends with a paragraph, after a table too (TB-558 raw)
            body.append(Para([("\n", plain(), None)], {"namedStyleType": "NORMAL_TEXT"}))
        for lid, lst in lists.items():
            lst["listProperties"]["nestingLevels"] = [g or {"glyphSymbol": "\u25cf"} for g in
                                                      lst["listProperties"]["nestingLevels"]] + \
                [{"glyphSymbol": "\u25cf"}] * (9 - len(lst["listProperties"]["nestingLevels"]))
        doc = cls(body, lists, {"documentId": "doc-1"})
        return doc if not exact or doc.export() == text.rstrip("\n") else None

    # ---- walking

    def paras(self, items=None):
        for el in self.body if items is None else items:
            if isinstance(el, Para):
                yield el
            else:
                for row in el.rows:
                    for cell in row:
                        yield from self.paras(cell)

    def kind_of(self, p: Para) -> str:
        if p.bullet is None:
            return "para"
        level = self.lists.get(p.bullet[0], {}).get("listProperties", {}).get("nestingLevels", [{}])
        glyph = level[min(p.bullet[1], len(level) - 1)] if level else {}
        if glyph.get("glyphSymbol"):
            return "bullet"
        return "box" if glyph.get("glyphType", "GLYPH_TYPE_UNSPECIFIED") == "GLYPH_TYPE_UNSPECIFIED" else "ordered"

    def located(self):
        """Every paragraph with its start index and the list that holds it and its place there."""
        out = []

        def walk(items, at):
            for k, el in enumerate(items):
                if isinstance(el, Para):
                    out.append((at, el, items, k))
                    at += len(el)
                else:
                    at += 1
                    for row in el.rows:
                        at += 1
                        for cell in row:
                            at += 1
                            at = walk(cell, at)
                    at += 1
            return at

        end = walk(self.body, 1)
        return out, end

    def tables(self):
        """Every table, those in a cell too, with its start index and the list that holds it and its place there."""
        out = []

        def walk(items, at):
            for k, el in enumerate(items):
                if isinstance(el, Table):
                    out.append((at, el, items, k))
                    inner = at + 1
                    for row in el.rows:
                        inner += 1
                        for cell in row:
                            inner = walk(cell, inner + 1)
                at += len(el)
            return at

        walk(self.body, 1)
        return out

    # ---- documents.get

    def get(self) -> dict:
        def para(p, at):
            elements, k = [], 0
            while k < len(p.atoms):
                u, s, obj = p.atoms[k]
                if obj is not None:
                    name, body = obj
                    elements.append({"startIndex": at + k, "endIndex": at + k + 1,
                                     name: {**json.loads(body), "textStyle": json.loads(s)}})
                    k += 1
                    continue
                j = k
                while j < len(p.atoms) and p.atoms[j][1] == s and p.atoms[j][2] is None:
                    j += 1
                elements.append({"startIndex": at + k, "endIndex": at + j,
                                 "textRun": {"content": text16([a[0] for a in p.atoms[k:j]]),
                                             "textStyle": json.loads(s)}})
                k = j
            el = {"startIndex": at, "endIndex": at + len(p), "paragraph": {
                "elements": elements, "paragraphStyle": dict(p.style)}}
            if p.bullet is not None:
                b = {"listId": p.bullet[0], "textStyle": json.loads(p.bullet[2])}
                if p.bullet[1]:
                    b["nestingLevel"] = p.bullet[1]
                el["paragraph"]["bullet"] = b
            return el

        def content(items, at):
            out = []
            for el in items:
                if isinstance(el, Para):
                    out.append(para(el, at))
                    at += len(el)
                else:
                    start, rows = at, []
                    at += 1
                    for n, row in enumerate(el.rows):
                        rs, cells = at, []
                        at += 1
                        for cell in row:
                            cs = at
                            at += 1
                            inner, at = content(cell, at)
                            cells.append({"startIndex": cs, "endIndex": at, "content": inner})
                        rows.append({"startIndex": rs, "endIndex": at, "tableCells": cells,
                                     **({"tableRowStyle": {"tableHeader": True}} if n < el.pinned else {})})
                    at += 1
                    out.append({"startIndex": start, "endIndex": at, "table": {**el.props, "tableRows": rows}})
            return out, at

        body, _ = content(self.body, 1)
        out = {**copy.deepcopy(self.extra), "body": {"content": [{"endIndex": 1, "sectionBreak": {}}] + body}}
        if self.lists:
            out["lists"] = copy.deepcopy(self.lists)
        out["revisionId"] = f"rev-{self.revision}"
        return out

    # ---- requests

    def apply(self, requests: list) -> None:
        """A batch, all or nothing: a request Google refuses, or one the model does not know, leaves the Doc as it
        was."""
        saved = ([el.copy() for el in self.body], copy.deepcopy(self.lists))
        self._held = None  # the style of the text a delete took out, which an insert at its place takes
        try:
            for r in requests:
                (name, body), = r.items()
                if name not in KINDS:
                    raise Unknown(name)
                getattr(self, "_" + name)(body)
        except BaseException:
            self.body, self.lists = saved
            raise
        self.revision += 1

    def _at(self, index: int):
        """The paragraph that holds an index, and the index's place in it."""
        located, _ = self.located()
        for at, p, items, k in located:
            if at <= index < at + len(p):
                return at, p, items, k
        raise Refused(f"index {index} is in no paragraph")

    def _cut(self, index: int) -> bool:
        """Whether an index falls between the two code units of a surrogate pair."""
        located, _ = self.located()
        for at, p, _, _ in located:
            if at < index < at + len(p):
                return "\ud800" <= p.atoms[index - at - 1][0] <= "\udbff" and \
                    "\udc00" <= p.atoms[index - at][0] <= "\udfff"
        return False

    def _insertText(self, body):
        if "segmentId" in body["location"]:
            raise Unknown("a footnote's segment")  # pilot 4 and 10: what Google does there is not modelled
        index, text = body["location"]["index"], body["text"]
        if self._cut(index):
            raise Unknown("an insert inside a surrogate pair")  # not documented, not recorded
        at, p, items, k = self._at(index)
        off = index - at
        if off == 0 and p.atoms and p.atoms[0][0] == CODE_MARK and not self._held:
            raise Refused("insert before a code block's mark")
        if self._held is not None and self._held[0] == index and not p.named.startswith("HEADING_"):
            held = json.loads(self._held[1])  # the deleted words' style, but a link (EM-001 against LK-001 raw D01)
            if "link" in held:
                held = json.loads(p.atoms[off - 1][1]) if off > 0 else {}
            style = style_key(held)
        elif off > 0 and p.atoms[off - 1][0] == CODE_MARK and off < len(p.atoms):
            style = p.atoms[off][1]  # after a code block's mark: the code's own style (CB-001 raw D14)
        elif off > 0:
            style = p.atoms[off - 1][1]
        else:
            style = p.atoms[0][1] if p.atoms[0][0] != "\n" else p.atoms[-1][1]
            if _style(style).get("link"):  # first in a paragraph, before a link: the link's style but no link (the
                style = _inherited(style, None)  # live run's M3, both runs; before bold words, bold)
        if off > 0 and p.atoms[off - 1][2] is not None:
            style = style_key({})
        style = _inherited(style, p.atoms[off][1] if off < len(p.atoms) and p.atoms[off][0] != "\n" else None)
        if p.named.startswith("HEADING_") and off == 0:  # first in a heading: no style of the words after it
            style = style_key({})  # (HD-005 raw D01, where they were bold; after a bold word it is bold, D03)
        elif p.named.startswith("HEADING_") and self._held is not None and self._held[0] == index:
            # at a delete's place in a heading, no bold, though the words before and the words deleted were bold
            # (the live run's C3 on HD-005, both runs, at the heading's end and inside it)
            style = style_key({k: v for k, v in _style(style).items() if k != "bold"})
        self._held = None
        # the code mark U+E907 sent is dropped, no code block made and no index taken (the live run's B1: CB-001 F15
        # and F21, CB-028 F03, both runs), as Google's import drops it from text (TX-566 raw)
        new = [(u, style, None) for u in units16(text) if u != CODE_MARK]
        atoms = p.atoms[:off] + new + p.atoms[off:]
        # Each newline ends a paragraph; every paragraph it makes takes this one's style and bullet
        parts, cur = [], []
        for a in atoms:
            cur.append(a)
            if a[0] == "\n":
                parts.append(cur)
                cur = []
        paras = [Para(part, dict(p.style), p.bullet, p.ticked, p.info if n == 0 else None)
                 for n, part in enumerate(parts)]
        if len(paras) > 1:  # a tick: at the item's start, on every paragraph but the first (one newline: pilot 12;
            # two: the fourth live run's H1 `new boxes`, both runs, `Inew one` open, `Inew two` and the item ticked);
            # after its start, on every paragraph but the last, the one that holds the item's own newline (one
            # newline: TL-003 D03, TL-513 D16, pilots 12 and 13, the live run's W1 (d); two: the fourth live run's G1
            # gdoc 1 and H1, both runs, `- [x]` on the middle one)
            for n, q in enumerate(paras):
                q.ticked = p.ticked and (n > 0 if off == 0 else n < len(paras) - 1)
                q.info = p.info if n == 0 else None
        items[k:k + 1] = paras

    def _deleteContentRange(self, body):
        a, b = body["range"]["startIndex"], body["range"]["endIndex"]
        if b <= a:
            raise Refused("empty range")
        if self._cut(a) or self._cut(b):  # Google's reference: "Deleting one code unit of a surrogate pair" is a 400
            raise Refused("Invalid deletion range: one code unit of a surrogate pair")
        # A table wholly in the range goes with it, and the rest is a delete of paragraphs (TB-001 and TB-558 raw D44:
        # every index but the last newline, a table among them). A range that takes part of a table and reaches out
        # of it is not modelled; one inside a cell is a delete of that cell's paragraphs, as before
        whole, removed = [], 0
        for s, t, items, k in self.tables():
            e = s + len(t)
            if a <= s and e <= b:
                if not any(s2 <= s and s + len(t) <= s2 + len(t2) for s2, t2, _, _ in whole):
                    whole.append((s, t, items, k))
            elif a < e and s < b and not (s < a and b < e):
                raise Unknown("a delete across a table")
        for s, t, items, k in reversed(whole):
            del items[k]
            removed += len(t)
        b -= removed
        if b <= a:  # the range was tables alone (API reference, not measured)
            return
        located, end = self.located()
        hit = [(at, p, items, k) for at, p, items, k in located if at < b and a < at + len(p)]
        if not hit:
            raise Refused("range in no paragraph")
        if b >= end:
            raise Refused("The range cannot include the newline character at the end of the segment.")
        if len({id(items) for _, _, items, _ in hit}) > 1 or any(isinstance(el, Table) for el in
                                                                    hit[0][2][hit[0][3]:hit[-1][3] + 1]):
            raise Unknown("a delete across a table")
        marks = sum(1 for at, p, _, _ in hit for n, x in enumerate(p.atoms) if x[0] == CODE_MARK and a <= at + n < b)
        if marks % 2:
            raise Refused("Invalid deletion range. Cannot delete the requested range.")
        first_at, first, items, k = hit[0]
        last_at, last, _, k2 = hit[-1]
        self._held = (a, first.atoms[a - first_at][1]) if a - first_at < len(first.atoms) else None
        head = first.atoms[:a - first_at]
        tail = last.atoms[b - last_at:]
        if not tail and k2 + 1 >= len(items):
            raise Refused("The range cannot include the newline character at the end of the segment.")
        if not tail and isinstance(items[k2 + 1], Para) and items[k2 + 1].atoms[0][0] == CODE_MARK:
            # the break right before a code block's mark taken: refused whatever the range holds, a code block (CB-024,
            # CB-391 raw D23, the live run's W2) or a paragraph and an empty one (E1 CB-001 F12, both runs, in place);
            # no recorded batch that took such a break was applied. Words left before it or not: CB-017 raw D07, the
            # break between a code block's last line and its closing mark, refused alone
            raise Refused("Invalid deletion range. Cannot delete the requested range.")
        if not tail and isinstance(items[k2 + 1], Table):  # API reference, not measured: the newline before a table
            raise Refused("the newline before a table deleted without it")  # is deleted only with the table
        if not tail:  # the range took the last paragraph's newline: the next paragraph joins
            if not head:
                items[k:k2 + 1] = []
                return
            if k2 + 1 >= len(items):
                raise Unknown("a delete that joins nothing")
            nxt = items[k2 + 1]
            # the first paragraph's text and style, the next one's text after it (AL-001 raw D05 and its kind)
            joined = Para(head + nxt.atoms, dict(first.style), first.bullet, first.ticked, first.info)
            items[k:k2 + 2] = [joined]
            return
        keep = last if len(hit) > 1 else first
        items[k:k2 + 1] = [Para(head + tail, dict(keep.style), keep.bullet, keep.ticked,
                                first.info if head else last.info)]

    def _range_paras(self, rng):
        a, b = rng["startIndex"], rng["endIndex"]
        located, _ = self.located()
        out = [(at, p) for at, p, _, _ in located if at < max(b, a + 1) and a < at + len(p)]
        if not out:
            raise Refused("range in no paragraph")
        return out

    def _updateTextStyle(self, body):
        a, b = body["range"]["startIndex"], body["range"]["endIndex"]
        fields = [f.strip() for f in body["fields"].split(",")]
        if "*" in fields:
            raise Unknown("fields *")
        if self._cut(a) or self._cut(b):
            raise Unknown("a style on half a surrogate pair")
        new = body.get("textStyle", {})
        for at, p in self._range_paras(body["range"]):
            reach = min(b - at, len(p.atoms))
            # a range that ends at the paragraph's last character reaches its newline too, the link alone aside, and one
            # over all the words of an item its bullet (every recorded step, field by field: the live run's C2 and C8,
            # W5, E1 ST-003 F03, E2 `nested`, whose word last in an item leaves the bullet plain; pilot 2 and 14)
            if reach == len(p.atoms) - 1 and a - at < reach:
                reach += 1
                if a <= at and p.bullet is not None:
                    own = dict(_style(p.bullet[2]))
                    for f in (f for f in fields if f != "link" and f != "underline"):
                        if new.get(f) not in (None, False, {}):
                            own[f] = {"weight": 400, **new[f]} if f == "weightedFontFamily" else new[f]
                        else:
                            own.pop(f, None)
                    p.bullet = (p.bullet[0], p.bullet[1], style_key(own))
            for n in range(max(a - at, 0), reach):
                u, s, obj = p.atoms[n]
                if u == "\n" and fields == ["link"]:
                    continue
                ts = json.loads(s)
                for f in fields:
                    if f in new and new[f] not in (False, None, {}):
                        ts[f] = {"weight": 400, **new[f]} if f == "weightedFontFamily" else new[f]
                        if f == "link" and "url" in new[f]:  # a relative target given `http://`, as at the import
                            ts[f] = {**new[f], "url": _google_url(new[f]["url"])}  # (the fourth live run's G5)
                        if f == "link":  # the link's own colour and underline, over any the words had (`LINK_BLUE`)
                            ts.update(foregroundColor=LINK_BLUE, underline=True)
                    else:
                        if f == "link" and ts.get("link"):
                            ts.pop("foregroundColor", None)
                            ts.pop("underline", None)
                        ts.pop(f, None)
                    if f == "bold" and p.named.startswith("HEADING_") and not json.loads(s).get("bold"):
                        ts.pop("bold", None)  # a heading's named style is bold already (HD-001 raw D10); bold
                        # of the words' own stays (HD-005 raw D10)
                    elif f == "bold" and p.named.startswith("HEADING_") and not new.get(f):
                        ts["bold"] = False  # a heading's own bold taken off is said so (the live run's M3 on
                        # HD-005, both runs), and the export then writes the heading with no bold
                    if f == "weightedFontFamily" and (new.get(f) or not p.named.startswith("HEADING_")) and \
                            (new.get(f) or {}).get("weight", 400) < 700:
                        ts.pop("bold", None)  # a family's weight of 400 is no bold (EM-001 raw D28); a family
                        # taken off outside a heading takes the bold as before: stage 4 matched that request on
                        # paragraphs in 5 measurements, both runs, but each batch had taken the bold off already, so
                        # none shows whether it takes the bold
                        if p.named.startswith("HEADING_"):
                            ts["bold"] = False  # and in a heading, said so (HD-001 raw D28); a family taken off, no
                            # family given, leaves a heading's bold (the live run's B1 HD-001 F32, B2, B3: both runs)
                p.atoms[n] = (u, style_key(ts), obj)
            if p.bullet is not None and "underline" in fields and "underline" not in new and a <= at + len(p) - 1 < b:
                # underline set back to its default over an item's newline: its bullet's own text style says
                # `{"underline": false}` (the live run's B2, RESET_TEXT over a list's whole items, both runs)
                p.bullet = (p.bullet[0], p.bullet[1], style_key({**_style(p.bullet[2]), "underline": False}))

    def _updateParagraphStyle(self, body):
        fields = [f.strip() for f in body["fields"].split(",")]
        if fields != ["namedStyleType"] and set(fields) <= RESET_PARAGRAPH and \
                not set(fields) & set(body.get("paragraphStyle") or {}):
            # a field in the mask with no value is set back to its default, here none of the paragraph's own, but the
            # direction, which every paragraph keeps as it is (the live run's B1, B2, B4, E1 and E2, both runs)
            for _, p in self._range_paras(body["range"]):
                for f in fields:
                    if f != "direction":
                        p.style.pop(f, None)
            return
        if set(fields) <= SET_PARAGRAPH and set(fields) == set(body.get("paragraphStyle") or {}):
            # an indent, a space or a list's spacing set: the value as sent, a magnitude of 0 left out (the record's
            # D33; the live run's E2, a quote's three indents, a loose list's empty paragraph and its items, both runs)
            for _, p in self._range_paras(body["range"]):
                for f in fields:
                    v = body["paragraphStyle"][f]
                    p.style[f] = {k: x for k, x in v.items() if k != "magnitude" or x} if isinstance(v, dict) else v
            return
        if fields != ["namedStyleType"]:
            raise Unknown("updateParagraphStyle " + body["fields"])
        named = body["paragraphStyle"]["namedStyleType"]
        for _, p in self._range_paras(body["range"]):
            # a named style set clears a style the paragraph's words all hold (pilot 3, CB-001, code; release A's
            # probe 4), its links aside, and leaving a heading the words' bold, the heading's own; a style some of the
            # words hold stays (the live run's M3, both runs: bold, italic, code and a link kept by HEADING_2, and all
            # but bold by NORMAL_TEXT after it)
            words = [_style(s) for u, s, o in p.atoms[:-1] if o is None]
            drop = {k for k in (words[0] if words else {}) if k != "link" and all(k in w and w[k] == words[0][k]
                                                                                    for w in words)}
            if p.named.startswith("HEADING_") and not named.startswith("HEADING_"):
                drop.add("bold")
            p.atoms = [(u, style_key({k: v for k, v in _style(s).items() if k not in drop}), o)
                       for u, s, o in p.atoms]
            p.style["namedStyleType"] = named
            if named.startswith("HEADING_"):
                p.style["headingId"] = p.style.get("headingId", "h.model")
            else:
                p.style.pop("headingId", None)

    def _deleteParagraphBullets(self, body):
        for _, p in self._range_paras(body["range"]):
            if p.bullet is not None:
                level = p.bullet[1]
                p.bullet, p.ticked = None, False
                for key in ("indentFirstLine", "indentStart", "spacingMode"):
                    p.style.pop(key, None)
                if level:  # a nested item keeps its level as indent, 36 PT a level, its first line too (the live
                    # run's B2 on LI-003, both runs: level 1 36 PT, level 2 72 PT); one at level 0 none
                    p.style.update(indentFirstLine={"magnitude": 36 * level, "unit": "PT"},
                                   indentStart={"magnitude": 36 * level, "unit": "PT"})

    def _createParagraphBullets(self, body):
        preset = body["bulletPreset"]
        if preset in PRESET_GLYPH:
            glyphs = PRESET_GLYPH[preset]
            levels = [{"glyphType": "GLYPH_TYPE_UNSPECIFIED"} if glyphs is None else {"glyphSymbol": glyphs[n % 3]}
                      for n in range(9)]
        elif preset in NUMBERED_PRESET:  # API reference, not measured: each level's glyph type and format as the
            # reference's BulletGlyphPreset names them, starting at 1
            types, fmt = NUMBERED_PRESET[preset]
            levels = [{"glyphType": types[n % 3], "glyphFormat": fmt(n), "startNumber": 1} for n in range(9)]
        else:
            raise Unknown("bulletPreset " + preset)
        hit = [p for _, p in self._range_paras(body["range"])]
        # Leading tabs, only as the live run's W3 and B5 measured them (both runs each). One paragraph: on an item
        # already of a list one tab stays text of the item and its level stays (W3, an item nested and a new item made
        # by leading tabs: `* \tDelta item four`); on a paragraph with no bullet one tab (W3: an item nested, a new
        # item, an untick) or two (B5) are removed and the item is at level 0 of a new list, two tabs indented as
        # level 2 is (B5, BULLET_DISC_CIRCLE_SQUARE). Several paragraphs, none with a bullet: each at the level of its
        # count of tabs, the tabs removed (B5: 0, 1, 2 and 1 tabs, levels 0, 1, 2 and 1, each indented as its level;
        # E2 `nested`: 0, 1, 2, 2 and 0, and `numbered inside a bullet`: 0, 1, 1 and 0, so two of one level side by
        # side and a drop of two levels), taken only as those measured it: BULLET_DISC_CIRCLE_SQUARE, the first
        # paragraph with no tab, none more than one tab deeper than the one before, none deeper than two. Any other
        # leading tabs are not modelled. A tab inside the words stays a tab of the item's text (live D1 (d), both runs)
        tabs = {}
        for p in hit:
            n = 0
            while n < len(p.atoms) - 1 and p.atoms[n][0] == "\t" and p.atoms[n][2] is None:
                n += 1
            tabs[id(p)] = n
        counts = [tabs[id(p)] for p in hit]
        levels_by_tabs = False
        if any(counts):
            b5 = preset == "BULLET_DISC_CIRCLE_SQUARE" and all(p.bullet is None for p in hit)
            if len(hit) == 1:
                if not (counts == [1] or counts == [2] and b5):
                    raise Unknown("tabs as levels")
            elif not b5 or counts[0] != 0 or max(counts) > 2 or \
                    any(b - a > 1 for a, b in zip(counts, counts[1:])):
                raise Unknown("tabs as levels")
            else:
                levels_by_tabs = True
        old = {p.bullet[0] for p in hit if p.bullet is not None}
        if old:  # a list's preset changed: every item of it (pilot 14)
            lid = sorted(old)[0]
        else:
            lid = f"model.list.{len(self.lists) + 1}"
        self.lists[lid] = {"listProperties": {"nestingLevels": levels}}
        for p in self.paras():
            if p.bullet is not None and p.bullet[0] in old:
                p.bullet, p.ticked = (lid, p.bullet[1], p.bullet[2]), False
        for p in hit:  # an item already of a list keeps its level (the live run's W3, an item brought out to the first
            # level by `createParagraphBullets` alone, no tab sent, both runs: the item still at its level)
            level = p.bullet[1] if p.bullet is not None else 0
            n = tabs[id(p)]
            # the indent: an item's, 36 PT a level beyond the first's 36; a paragraph with no bullet's, 36 PT beyond
            # its own indent and 36 PT a leading tab removed, whatever its level (the live run's W3 and B5, both runs:
            # an item at level 1 kept at 72; the pair's untick of a level-1 item, which deleteParagraphBullets left
            # at 36, made 72 at level 0, and with a tab 108; a new item behind a tab 72 at level 0; B5's one paragraph
            # behind two tabs 108 at level 0, its four at 36, 72, 108 and 72 by their levels), its first line 18 less
            if levels_by_tabs:
                level = n
            own_indent = (p.style.get("indentStart") or {}).get("magnitude", 0) if p.bullet is None else 0
            start = 36 + 36 * level if p.bullet is not None else 36 + own_indent + 36 * n
            if p.bullet is None and n:
                p.atoms = p.atoms[n:]
            # the bullet's own text style: a paragraph with no bullet gets `{"underline": false}`, an item keeps its
            # own (every recorded D34, the live run's C4, C5, D5, M1 (d) and (f), W3, B5, both runs; D5 (c) a preset
            # changed over items that had it, kept)
            own = p.bullet[2] if p.bullet is not None else style_key({"underline": False})
            p.bullet, p.ticked = (lid, level, own), False
            p.style.update(indentFirstLine={"magnitude": start - 18, "unit": "PT"},
                           indentStart={"magnitude": start, "unit": "PT"})
            p.style.setdefault("spacingMode", "COLLAPSE_LISTS")  # every recorded paragraph made an item (D34, the live
            # run's W3, B1, E2); an item already of a list keeps its own

    # ---- tables: insertTable, and the four requests on a table's rows and columns

    def _cell_location(self, body):
        """The table a request's `tableCellLocation` names by its start index, and the row and column of its cell."""
        loc = body["tableCellLocation"]
        if "segmentId" in loc["tableStartLocation"]:
            raise Unknown("a table in a header, footer or footnote")
        start = loc["tableStartLocation"]["index"]
        found = [(t, items, k) for s, t, items, k in self.tables() if s == start]
        if not found:
            raise Refused(f"no table starts at index {start}")
        t, items, k = found[0]
        r, c = loc.get("rowIndex", 0), loc.get("columnIndex", 0)
        if not (0 <= r < len(t.rows) and 0 <= c < len(t.rows[r])):
            raise Refused("the cell is outside the table")
        return t, items, k, r, c

    @staticmethod
    def _empty_like(cell):
        """A new cell: one empty paragraph with the paragraph style of the cell it is made beside, and as its
        newline's text style that cell's first character's, but a link, with the link's colour and underline (the
        fourth live run's G4, both runs: a row put under a row whose cell opens bold, italic, struck or in code font
        and green, its words those; under one that opens with a link, or with plain words before a styled one,
        plain); of a cell with no words, its newline's (W5 and TB-001 raw D38: a new column's cell in the first row
        is bold, as `Name` beside it; TB-558 raw D36 and W5: a new row's cells as the row above, not bold). Of a cell
        of more than one paragraph, its last's style: API reference, not measured."""
        last, first = cell[-1], cell[0].atoms[0]
        style = _inherited(first[1], None) if first[0] != "\n" else last.atoms[-1][1]
        return [Para([("\n", style, None)], {k: v for k, v in last.style.items() if k != "headingId"})]

    def _insertTableRow(self, body):
        # below: TB-558 raw D36, and the live run's W5 (a row added and filled, both runs, two and three columns);
        # above (`insertBelow` false): API reference, not measured
        t, _, _, r, _ = self._cell_location(body)
        alone = body.get("insertBelow") and r == t.pinned - 1 == len(t.rows) - 1
        t.rows.insert(r + 1 if body.get("insertBelow") else r, [self._empty_like(cell) for cell in t.rows[r]])
        t.pinned += not body.get("insertBelow") and r < t.pinned
        t.pinned += bool(alone)  # under the header row alone, a second header row (the fourth live run's H2 `a row
        # under the header alone`, both runs); under a header with rows below it: not measured
        t.props = {**t.props, "rows": len(t.rows)}

    def _insertTableColumn(self, body):
        # right: TB-001 raw D38 (beside the first column), and W5 (right of the last, filled, both runs); left
        # (`insertRight` false): API reference, not measured
        t, _, _, _, c = self._cell_location(body)
        at = c + 1 if body.get("insertRight") else c
        for row in t.rows:
            row.insert(at, self._empty_like(row[c]))
        t.props = self._columns(t.props, len(t.rows[0]), lambda cols: cols.insert(at, copy.deepcopy(cols[c])))

    def _deleteTableRow(self, body):
        # TB-001 and TB-558 raw D37, and W5 (the first body row, both runs); the table deleted with its last row: API
        # reference, not measured
        t, items, k, r, _ = self._cell_location(body)
        del t.rows[r]
        t.pinned -= r < t.pinned
        if not t.rows:
            del items[k]
            return
        t.props = {**t.props, "rows": len(t.rows)}

    def _deleteTableColumn(self, body):
        # W5 (the last column, both runs, two and three columns); the table deleted with its last column: API
        # reference, not measured
        t, items, k, _, c = self._cell_location(body)
        for row in t.rows:
            del row[c]
        if not t.rows[0]:
            del items[k]
            return
        t.props = self._columns(t.props, len(t.rows[0]), lambda cols: cols.pop(c))

    def _pinTableHeaderRows(self, body):
        # the live run's E2 `quotes`, both runs: the first row made a header row of a table `insertTable` made, as
        # Google's import makes it (E3); nothing else of the gdoc or its export changes
        start = body["tableStartLocation"]["index"]
        found = [t for s, t, _, _ in self.tables() if s == start]
        if not found:
            raise Refused(f"no table starts at index {start}")
        if body.get("pinnedHeaderRowsCount", 0) > len(found[0].rows):
            raise Refused("more header rows than rows")
        found[0].pinned = body.get("pinnedHeaderRowsCount", 0)

    @staticmethod
    def _columns(props, count, change):
        """A table's properties with its column count and its columns' properties changed; never in place, since a
        copy of the table made before the batch shares them."""
        out = copy.deepcopy(props)
        cols = (out.get("tableStyle") or {}).get("tableColumnProperties")
        if cols:
            change(cols)
        out["columns"] = count
        return out

    def _insertTable(self, body):
        # At a paragraph's last index, before its newline: a newline put in there, then the table, its cells each one
        # empty paragraph of no style (22 cases' raw D39, a table of two rows and two columns at the body's end). The
        # reference: "A newline character will be inserted before the inserted table", the table starting one index
        # after the location; at any other index of a paragraph, API reference, not measured. At the end of a
        # segment, or in a cell: not modelled
        if "location" not in body:
            raise Unknown("insertTable at endOfSegmentLocation")
        if "segmentId" in body["location"]:
            raise Unknown("a table in a header, footer or footnote")
        index, rows, cols = body["location"]["index"], body.get("rows", 0), body.get("columns", 0)
        if rows < 1 or cols < 1:
            raise Refused("a table of no rows or no columns")
        _, _, items, _ = self._at(index)
        if items is not self.body:
            raise Unknown("a table inside a table")
        self._held = None
        self._insertText({"location": {"index": index}, "text": "\n"})
        at, _, items, k = self._at(index + 1)
        assert at == index + 1 and items is self.body
        plain = style_key({})
        items.insert(k, Table([[[Para([("\n", plain, None)], {"namedStyleType": "NORMAL_TEXT", **copy.deepcopy(
            CELL_DEFAULTS)})] for _ in range(cols)] for _ in range(rows)],
                              {"rows": rows, "columns": cols, "tableStyle": {"tableColumnProperties": [
                                  {"widthType": "EVENLY_DISTRIBUTED"} for _ in range(cols)]}}))

    # ---- the export

    def export(self) -> str:
        return export_of(self)


def reads_as(a: str, b: str) -> bool:
    """Two texts with the same units, read as the writer's closing check reads them, and as many code blocks."""
    import md2gdoc
    ua, ub = md2gdoc.units(a)[0], md2gdoc.units(b)[0]
    return [md2gdoc.reading(u) for u in ua] == [md2gdoc.reading(u) for u in ub] and \
        a.count("\n```") + a.startswith("```") == b.count("\n```") + b.startswith("```")


def _google_url(url: str) -> str:
    """A link target as Google stores it, at the import and by a request alike: one with no scheme given `http://`
    (LK-009, LK-573 raw; the fourth live run's G5 `docs/setup.md` and H4 `../x.md`, `./x.md`, `/x`, `x.md#part` and
    `folder/`, both runs), an `#anchor` kept as written (G5)."""
    return url if url.startswith("#") or re.match(r"(?i)^[a-z][a-z0-9+.-]*:", url) else "http://" + url


def _inherited(style: str, after: str | None) -> str:
    """The style an insert takes: the one before it, but a link that ends there (LK-001, FT-563 raw D09)."""
    ts = dict(_style(style))
    if ts.get("link") and (after is None or _style(after).get("link") != ts["link"]):
        for key in ("link", "underline", "foregroundColor"):
            ts.pop(key, None)
    return style_key(ts)


# ---- the export: what files.export gives as text/markdown, as the record shows it

_ESC_ALWAYS = set("\\`*_[]<>~|$#!")


def _number_word(text: str, n: int) -> bool:
    """Whether the export escapes the dot at index n after digits: everywhere as before (EN-005 `1\\.` first in a
    line, PA-526 `year 2019\\.` after a space, and after anything else, no record saying otherwise) but after digits
    that follow an ASCII letter, `one2. Beta`, which Google's export left bare (the live run's B1 and B8 LI-002 F07,
    both runs), or a letter's full stop, `block.1. Alpha` (F1 gdoc 5 LI-002 F15, both runs)."""
    k = n
    while k and text[k - 1].isdigit():
        k -= 1
    if k > 1 and text[k - 1] == "-" and text[k - 2].isascii() and text[k - 2].isalnum():
        return False  # `PT-007.`, `PD-002. Completed`, `PLR-20261028-01.`, `(PT-034) ` bare (the fourth live run's G1
        # and H3, both runs; every export of the record and the live run, 9 dots and 79 parentheses, none escaped)
    k -= k > 1 and text[k - 1] == "."
    return not (k and text[k - 1].isascii() and text[k - 1].isalpha())


def _escape(text: str, line_start: bool, before: str = "", after: str = "") -> str:
    """Text as the export escapes it. An `=` first in a line or after white space, the first of a run of them alone
    (`\\= 5`, TX-583; `\\==marked==`, TX-586; a line of eighteen, the live run's E1 HD-002 F05; every recorded
    export). Since the fourth live run (G1 and H3, both runs; every export of the record and the live run, none
    otherwise): a `)` after digits as a `.` there, `exit 2\\) the` (29 escaped), `(R6) to` and `(PT-034) |` bare; a
    `-` after a space before a space, a `-` or a `>`, `docs \\- how`, `md \\-\\> pandoc` (343 escaped, none bare
    outside a list marker or a table's rule); a `+` after a space before a space or a `+`, `text \\+ cleanup` (13
    escaped, none bare). `before` and `after`: the paragraph's characters right before and after the text, a run of
    their own."""
    out = []
    for n, ch in enumerate(text):
        prev, nxt = text[n - 1] if n else before, text[n + 1] if n + 1 < len(text) else after
        if ch in _ESC_ALWAYS or (ch == "&" and text[n + 1:n + 2].isalpha()) or \
                (ch in ".)" and n and text[n - 1].isdigit() and text[n + 1:n + 2] in ("", " ", "\t") and
                 _number_word(text, n)) or \
                (ch == "-" and prev == " " and nxt in (" ", "-", ">")) or \
                (ch == "+" and prev == " " and nxt in (" ", "+")) or \
                (ch == "=" and (n == 0 or text[n - 1] in " \t")) or \
                (ch == ":" and text[max(n - 5, 0):n].lower() in ("https", " http") and text[n + 1:n + 3] == "//") or \
                (ch == ":" and text[max(n - 4, 0):n].lower() == "http" and text[n + 1:n + 3] == "//"):
            out.append("\\" + ch)
        else:
            out.append(ch)
    s = "".join(out)
    if line_start:
        s = re.sub(r"^\+", r"\\+", s)
        s = re.sub(r"^-(?=[ \t]|$|-)", r"\\-", s)
        s = re.sub(r"^(\d+)\.(?=[ \t]|$)", r"\1\\.", s)
    return s


_ORDER = (("italic", "*"), ("bold", "**"), ("strikethrough", "~~"))


def _styled(chunks, heading: bool, row0: bool, at_start: bool) -> str:
    """Runs of one link, or of none, with their style marks: a mark opens and closes where its style does, spaces
    at a style's edge outside it, the code font's runs side by side one code span."""
    items = []  # (text, styles, code)
    for text, ts in chunks:
        mono = ts.get("weightedFontFamily", {}).get("fontFamily") == MONO
        styles = frozenset(n for n, _ in _ORDER if ts.get(n) and not (n == "bold" and (heading or row0)))
        if mono and items and items[-1][2] and items[-1][1] == styles:
            items[-1] = (items[-1][0] + text, items[-1][1], True)
        else:
            items.append((text, styles, mono))
    pieces = []  # (text, styles or None for spaces, code)
    for text, styles, code in items:
        lead = re.match(r"^[ \t]*", text).group(0)
        if not text.strip():
            pieces.append((text, None, False))
            continue
        trail = re.search(r"[ \t]*$", text).group(0)
        if lead:
            pieces.append((lead, None, False))
        pieces.append((text[len(lead):len(text) - len(trail)], styles, code))
        if trail:
            pieces.append((trail, None, False))
    cores = [k for k, x in enumerate(pieces) if x[1] is not None]
    out, stack, first = [], [], True
    for k, (text, styles, code) in enumerate(pieces):
        if styles is None:
            before = next((pieces[j][1] for j in reversed(cores) if j < k), frozenset())
            after = next((pieces[j][1] for j in cores if j > k), frozenset())
            styles = before & after
        keep = 0
        while keep < len(stack) and stack[keep] in styles:
            keep += 1
        for name in reversed(stack[keep:]):
            out.append(dict(_ORDER)[name])
        stack = stack[:keep]
        for name, mark in _ORDER if pieces[k][1] is not None else ():
            if name in styles and name not in stack:
                stack.append(name)
                out.append(mark)
        if code:
            ticks = "`" * (max((len(m) for m in re.findall(r"`+", text)), default=0) + 1)
            out.append(ticks + text + ticks)  # a code span holding a backtick takes a longer fence (CS-002)
        elif pieces[k][1] is None:
            out.append(text)
        else:
            out.append(_escape(text, at_start and first, pieces[k - 1][0][-1:] if k else "",
                               pieces[k + 1][0][:1] if k + 1 < len(pieces) else ""))
        if pieces[k][1] is not None:
            first = False
    for name in reversed(stack):
        out.append(dict(_ORDER)[name])
    return "".join(out)


def _inline(doc: Doc, p: Para, heading: bool = False, row0: bool = False, pad: str = "") -> str:
    """A paragraph's text with its styles as the export writes them; a line break U+000B as a hard break, the next
    line led by `pad`."""
    groups = []  # [link, [(text, style)]] or an object
    for u, s, obj in p.atoms[:-1]:
        if u == "\x0b":
            groups.append(("break", pad))
            continue
        if obj is not None:
            groups.append(obj)
            continue
        ts = _style(s)
        link = (ts.get("link") or {}).get("url")
        if link is None and (ts.get("link") or {}).get("headingId"):  # a link to a heading by its id: `#slug`
            link = "#" + _heading_slug(doc, ts["link"]["headingId"])
        if groups and isinstance(groups[-1], list) and groups[-1][0] == link:
            runs = groups[-1][1]
            if runs[-1][1] == ts:
                runs[-1] = (runs[-1][0] + [u], ts)
            else:
                runs.append(([u], ts))
        else:
            groups.append([link, [([u], ts)]])
    out = []
    for g in groups:
        if not isinstance(g, list):
            name, body = g
            if name == "break":
                out.append("\x0b" if body is False else "  " if body is None else "  \n" + body)
            elif name == "footnoteReference":
                out.append(f"[^{json.loads(body).get('footnoteNumber', '1')}]")
            elif name == "horizontalRule":
                out.append("---")
            elif name == "inlineObjectElement":
                out.append(_image(doc, json.loads(body)))
            else:
                out.append("")
            continue
        link, runs = g
        chunks = [(text16(t), ts) for t, ts in runs]
        body = _styled(chunks, heading, row0, not out or out[-1].startswith("  \n"))
        if link:
            lead = re.match(r"^[ \t]*", body).group(0)
            trail = re.search(r"[ \t]*$", body).group(0) if body.strip() else ""
            url = re.sub(r"^http://(?=\.\.?/)", "", link)  # `http://../x.md` exported `../x.md`, `./` the same (H4)
            url = url.replace(" ", "%20").replace("(", "\\(").replace(")", "\\)")
            body = lead + "[" + body.strip(" \t") + "](" + url + ")" + trail
        out.append(body)
    return "".join(out)


def _heading_slug(doc: Doc, heading_id: str) -> str:
    """The anchor Google's export gives a heading a link names by its id: its words in lower case, joined by `-`
    (the fourth live run's G5, both runs: `Alpha heading words`, `#alpha-heading-words`; one case, so other
    characters are this model's guess: dropped but letters, digits, `-` and `_`)."""
    words = next(("".join(u for u, _, o in p.atoms[:-1] if o is None) for p in doc.paras()
                  if p.style.get("headingId") == heading_id), "")
    return "-".join(re.sub(r"[^\w\- ]", "", words.lower()).split())


def _image(doc: Doc, body: dict) -> str:
    n = doc.images.setdefault(body.get("inlineObjectId"), len(doc.images) + 1)
    obj = doc.extra.get("inlineObjects", {}).get(body.get("inlineObjectId"), {})
    emb = obj.get("inlineObjectProperties", {}).get("embeddedObject", {})
    return f"![{emb.get('description', '')}][image{n}]"


def _group(doc: Doc, p: Para) -> str:
    """How a paragraph joins its neighbours: `list` and `text` runs, each joined by a hard break; `own` alone."""
    if p.named != "NORMAL_TEXT" or any(a[2] is not None and a[2][0] == "horizontalRule" for a in p.atoms):
        return "own"
    if p.bullet is not None:
        return "list"
    if p.text == "\n":
        return "empty"
    return "text"


def export_of(doc: Doc) -> str:
    """Blocks apart by a blank line: a heading, a rule, a code block, a table, a run of paragraphs side by side
    joined by a hard break, a run of list items so joined; an empty paragraph ends a run, but one indented between
    two items, which is a line of the list."""
    doc.images = {}
    blocks: list[tuple[str, list[str]]] = []
    run: list[str] | None = None
    run_kind = None
    body = doc.body
    counts: dict = {}
    widths: dict = {}

    def close():
        nonlocal run, run_kind
        if run:
            blocks.append((run_kind, run))
        run, run_kind = None, None

    k = 0
    while k < len(body):
        el = body[k]
        if isinstance(el, Table):
            close()
            lines = []
            for n, row in enumerate(el.rows):
                cells = [" ".join(_inline(doc, p, row0=n == 0, pad=False) for p in cell if p.text != "\n")
                         for cell in row]
                lines.append("| " + " | ".join(cells) + " |")
                if n == 0:
                    lines.append("| " + " | ".join(":----" for _ in row) + " |")
            blocks.append(("table", lines))
            k += 1
            continue
        if el.atoms and el.atoms[0][0] == CODE_MARK:
            close()
            lines, j = [], k
            while j < len(body) and isinstance(body[j], Para):
                t = body[j].text
                if j == k:
                    t = t[1:]
                elif t.startswith(CODE_MARK):
                    break
                lines.append(t[:-1] if t.endswith("\n") else t)
                j += 1
            closing = body[j] if j < len(body) and isinstance(body[j], Para) else None
            ticks = max([len(m.group(0)) for x in lines for m in [re.match(r"^`+", x)] if m] + [2]) + 1
            blocks.append(("code", ["`" * ticks + (el.info or "")] + lines + ["`" * ticks]))
            k = j + 1
            if closing is not None and k == len(body) and closing.text == CODE_MARK + "\n":
                blocks.append(("own", [""]))
            if closing is not None and closing.text.strip(CODE_MARK + "\n"):
                rest = closing.copy()
                rest.atoms = rest.atoms[1:]
                body = body[:k] + [rest] + body[k:]
            continue
        p = el
        group = _group(doc, p)
        if group == "empty" and (k == 0 or k == len(body) - 1):
            group = "text"
        if group == "empty":
            if run_kind == "list" and (p.style.get("indentStart") or {}).get("magnitude") and k + 1 < len(body) \
                    and isinstance(body[k + 1], Para) and body[k + 1].bullet is not None:
                run.append("  ")
            else:
                close()
            k += 1
            continue
        if group == "own":
            close()
            if p.named.startswith("HEADING_") or p.named == "TITLE":
                level = int(p.named[-1]) if p.named.startswith("HEADING_") else 1
                inner = _inline(doc, p, heading=True, pad=None)
                lead = re.match(r"^[ \t]*", inner).group(0)
                trail = re.search(r"[ \t]*$", inner).group(0) if inner.strip() else ""
                core = inner.strip(" \t")
                # bold, as the heading's named style is, but where each of its words says no bold (M3 on HD-005)
                unbold = all(_style(s).get("bold") is False for u, s, o in p.atoms[:-1] if o is None and u.strip())
                named = p.style.get("headingId") and any(  # a link of the gdoc's names it by its id: `{#slug}`
                    (_style(ts).get("link") or {}).get("headingId") == p.style["headingId"]
                    for q in doc.paras() for _, ts, o in q.atoms if o is None)
                blocks.append(("own", ["#" * level + " " + lead + (f"**{core}**" if core and not unbold else core)
                                       + trail + (f" {{#{_heading_slug(doc, p.style['headingId'])}}}" if named
                                                  else "")]))
            else:
                blocks.append(("own", [_inline(doc, p)]))
            k += 1
            continue
        if group == "text":
            quote = (p.style.get("indentEnd") or {}).get("magnitude")
            line = ("> " if quote else "") + _inline(doc, p, pad="> " if quote else "")
        else:
            level = p.bullet[1]
            kind = doc.kind_of(p)
            levels = doc.lists.get(p.bullet[0], {}).get("listProperties", {}).get("nestingLevels", [{}])
            glyph = levels[min(level, len(levels) - 1)] if levels else {}
            if kind == "ordered":
                if glyph.get("glyphType") not in EXPORTED_GLYPH_TYPES or \
                        (glyph.get("glyphFormat") or "").count("%") > 1:
                    raise Unknown(f"the export of {glyph.get('glyphType')} {glyph.get('glyphFormat')}")
                key = (p.bullet[0], level)
                counts[key] = counts.get(key, glyph.get("startNumber", 1) - 1) + 1
                for deeper in [x for x in counts if x[0] == p.bullet[0] and x[1] > level]:
                    del counts[deeper]
                mark = f"{counts[key]}{(glyph.get('glyphFormat') or '%0.')[-1]}"
            elif kind == "box":
                mark = "- [x]" if p.ticked else "- [ ]"
            else:
                sym = glyph.get("glyphSymbol")
                mark = sym if sym in ("-", "+") else "-" if sym in DASH_GLYPHS and level == 0 else "*"
            if run_kind != "list":
                widths.clear()
            widths[level] = len(mark.split(" ")[0]) + 1
            indent = "".join(" " * widths.get(n, 2) for n in range(level))
            line = indent + mark + " " + _inline(doc, p, pad=indent + " " * widths[level])
        if run_kind != group:
            close()
            run, run_kind = [], group
        run.append(line)
        k += 1
    close()
    out = []
    for kind, b in blocks:
        out.append("  \n".join(b) if kind in ("text", "list") else "\n".join(b))
    text = "\n\n".join(out)
    notes = doc.extra.get("footnotes", {})
    for p in doc.paras():
        for u, s, obj in p.atoms:
            if obj is not None and obj[0] == "footnoteReference":
                ref = json.loads(obj[1])
                note = notes.get(ref.get("footnoteId"), {})
                words = "".join(e.get("textRun", {}).get("content", "") for el in note.get("content", [])
                                for e in el.get("paragraph", {}).get("elements", [])).rstrip("\n")
                text += f"\n\n[^{ref.get('footnoteNumber', '1')}]: " + _escape(words, False)
    return text


# ---- the proof

def text_of(x):
    return x["text"] if isinstance(x, dict) and "text" in x else x


def get_of(x):
    return x.get("documents.get", x)


_RECORDED: list = []


def recorded():
    """Once a run, `_recorded()`; the lists are shared, never changed."""
    if not _RECORDED:
        _RECORDED.append(_recorded())
    return _RECORDED[0]


def _recorded():
    """The evidence: (Docs, steps, refusals). Docs are (case, where, documents.get, export); steps are (case, edit,
    get before, export before, requests, get after, export after); refusals (case, edit, get before, export before,
    requests). From the raw layer of the round-trip record, every applied or refused edit made on the import, and
    from the write-side pilot every step of every run."""
    import store
    import test_roundtrip as T
    docs, steps, refused = [], [], []
    for cid, r in T.RECORDS.items():
        o = (r.get("raw") or {}).get("observed") or {}
        imp = o.get("import") or {}
        if "export" not in imp or "documents.get" not in imp:
            continue
        docs.append((cid, "import", get_of(imp["documents.get"]), text_of(imp["export"])))
        for eid, e in (o.get("edits") or {}).items():
            if "after" in e and "error" not in e and "documents.get" in e["after"]:
                docs.append((cid, eid, get_of(e["after"]["documents.get"]), text_of(e["after"]["export"])))
            if "requests" not in e or not e.get("before_equals_import"):
                continue
            before = (get_of(imp["documents.get"]), text_of(imp["export"]))
            if "error" in e:
                refused.append((cid, eid, *before, e["requests"]))
            elif "after" in e and "documents.get" in e["after"]:
                steps.append((cid, eid, *before, e["requests"], get_of(e["after"]["documents.get"]),
                              text_of(e["after"]["export"])))
    for path in sorted((ROOT / "tests" / "roundtrip" / "pilot").glob("row-[0-9][0-9].json")):
        rec = store.unpack(json.loads(path.read_text(encoding="utf-8")), share=True)
        for name, m in rec["measurements"].items():
            for run in m["runs"]:
                prev = run["before"]
                for s in run["steps"]:
                    where = f"pilot {rec['row']} {name} {run['run']}"
                    if "after" in s and "documents.get" in s["after"]:
                        docs.append((where, str(s["step"]), get_of(s["after"]["documents.get"]),
                                     text_of(s["after"]["export"])))
                        if "requests" in s and "error" not in s and prev and "documents.get" in prev:
                            steps.append((where, str(s["step"]), get_of(prev["documents.get"]), text_of(prev["export"]),
                                          s["requests"], get_of(s["after"]["documents.get"]),
                                          text_of(s["after"]["export"])))
                    if "requests" in s and "error" in s and "between" not in s and prev and "documents.get" in prev:
                        refused.append((where, str(s["step"]), get_of(prev["documents.get"]), text_of(prev["export"]),
                                        s["requests"]))
                    if "after" in s:
                        prev = s["after"]
                    if "right_after" in s and steps and steps[-1][:2] == (where, str(s["step"])):
                        steps.pop()  # another writer's edit right after the write is in the Doc after (pilot 8)
    return docs, steps, refused


LIVE_DIR = ROOT / "tests" / "roundtrip" / "live"
_LIVE: list = []


def live_items() -> dict:
    """The live measurement of release B (tests/roundtrip/live), each item's file unpacked, by item; once a run."""
    if not _LIVE:
        import store
        _LIVE.append({p.stem[len("item-"):]: store.unpack(json.loads(p.read_text(encoding="utf-8")), share=True)
                      for p in sorted(LIVE_DIR.glob("item-*.json"))})
    return _LIVE[0]


# The live run's stages the proof reads: 1 to 9, the sixth live run's (stage 9, the footer's heading label) since the
# build after it (PT-059, step 6 of its plan of 2026-12-25), the fifth live run's (stage 8) since the build after it
# (PT-066, the plan of 2026-12-15, step 4), the fourth live run's (stage 7) since the build after it (PT-066,
# "The plan of 2026-12-15", step 3); its shapes enter SHAPES by `stage_rule` alone
PROOF_STAGES = 9


def live(last: int = PROOF_STAGES) -> tuple:
    """The live run's evidence, in `recorded()`'s form: (Docs, steps, refusals), of the stages up to `last`. A step
    is a batch the run sent itself, pilot.py's way (stage 1, and a product run's Doc edit), or the one batch a product
    run's `md2gdoc sync` sent, on the settled read before it; a sync that sent anything else (a whole replace) is
    none. Every run of a measurement, A, B and a third where there is one: a shape is proven where each Doc Google
    made agrees with the model."""
    docs, steps, refused = [], [], []
    for name, rec in live_items().items():
        if rec["stage"] > last:
            continue
        for mname, m in rec["measurements"].items():
            for run in m.get("runs", []):
                where = f"live {name} {mname} {run.get('run')}"
                prev = run.get("before")
                if prev and "documents.get" in prev:
                    docs.append((where, "before", get_of(prev["documents.get"]), text_of(prev["export"])))
                for s in run.get("steps", []):
                    reqs = s.get("requests")
                    if reqs is None and s.get("kind") == "sync":
                        sent = (s.get("command") or {}).get("sent") or []
                        calls = [c.get("call") for c in sent]
                        if calls == ["batch_update"] and "error" not in sent[0]:
                            reqs = sent[0]["args"]["requests"]
                        elif calls == ["batch_update"] and prev and "documents.get" in prev and \
                                "revision" not in sent[0]["error"].get("message", ""):
                            # md2gdoc's one batch, refused by Google for what it holds (B1 CB-001 F15's sync and
                            # its second sync, both runs): a refusal, as the recorder's own refused batches are
                            refused.append((where, s["step"], get_of(prev["documents.get"]), text_of(prev["export"]),
                                            sent[0]["args"]["requests"]))
                    after = s.get("after")
                    other = {"between", "right_after"} & set(s)
                    if reqs is not None and prev and "documents.get" in prev and not other:
                        # (another writer's edit, W7's, made between the read and the batch or right after it, is in
                        # the Doc after: no step, as pilot 8's are none)
                        before = (get_of(prev["documents.get"]), text_of(prev["export"]))
                        if "error" in s:
                            refused.append((where, s["step"], *before, reqs))
                        elif after and "documents.get" in after:
                            steps.append((where, s["step"], *before, reqs, get_of(after["documents.get"]),
                                          text_of(after["export"])))
                    if after and "documents.get" in after:
                        docs.append((where, s["step"], get_of(after["documents.get"]), text_of(after["export"])))
                        prev = after
    return docs, steps, refused


def json_of_item(item: str) -> dict:
    """One item's file unpacked, whatever its stage."""
    import store
    return store.unpack(json.loads((LIVE_DIR / f"item-{item}.json").read_text(encoding="utf-8")), share=True)


_LIVE_SHARED: dict = {}


def live_shared(last: int = PROOF_STAGES) -> tuple:
    """`live(last)`, once a run; the lists are shared, never changed."""
    if last not in _LIVE_SHARED:
        _LIVE_SHARED[last] = live(last)
    return _LIVE_SHARED[last]


STYLES = ("bold", "italic", "strikethrough", "link", "weightedFontFamily")


def shape(get: dict) -> list:
    """What the proof holds of a `documents.get`: each paragraph's text, the styles the export shows on each
    character but its newline, its named style, its bullet (lists named by their order) and whether it is quoted."""
    d, ids, out = Doc.of(get), {}, []
    for p in d.paras():
        atoms = []
        for u, s, obj in p.atoms:
            ts = {k: v for k, v in _style(s).items() if k in STYLES}
            if "weightedFontFamily" in ts:
                ts["weightedFontFamily"] = ts["weightedFontFamily"].get("fontFamily")
            atoms.append((u, json.dumps(ts if u != "\n" else {}, sort_keys=True), obj and obj[0]))
        b = p.bullet and (ids.setdefault(p.bullet[0], len(ids)), p.bullet[1], d.kind_of(p))
        out.append((tuple(atoms), p.named, b, bool((p.style.get("indentEnd") or {}).get("magnitude"))))
    return out


_OUTCOMES: dict = {}


def outcome(step) -> str:
    """What the model makes of one recorded step: `same`, else what differs and why; once a run for each step of
    `recorded()`, whose lists are shared and never changed."""
    if id(step) not in _OUTCOMES:
        _OUTCOMES[id(step)] = (step, _outcome(step))
    return _OUTCOMES[id(step)][1]


def _outcome(step) -> str:
    _, _, gb, xb, reqs, ga, xa = step
    kinds = sorted({k for r in reqs for k in r})
    if not set(kinds) <= set(KINDS):
        return "a request kind the model does not take"
    if "inlineObjects" in gb:
        return "an image in the Doc"
    d = Doc.of(gb, xb)
    try:
        d.apply(reqs)
    except Refused:
        return "refused by the model, applied by Google"
    except Unknown as e:
        return f"not modelled: {e}"
    if shape(d.get()) != shape(ga):
        return "documents.get differs: " + "+".join(kinds)
    if d.export() != xa:
        exporter = Doc.of(ga, xa).export() == xa
        return ("export differs: " if exporter else "export differs, as the export of the recorded Doc does: ") + \
            "+".join(kinds)
    return "same"


def _kinds(text: str) -> set:
    import md2gdoc
    out = set()
    for u in md2gdoc.units(text)[0]:
        k = u["kind"]
        out.add(("nested" if k[4] > 1 else "box" if k[2] else "ordered" if k[1] == "ordered" else "bullet")
                if k[0] == "item" else "quote" if k[0] == "para" and k[3] else k[0])
    return out


_INLINE = re.compile(r"\[[A-Za-z0-9 ]+\]\(https://example\.com/[a-z0-9-]+\)|\*\*|~~|`[^` ][^`]*(?<! )`|\*")


def generator_form(text: str) -> bool:
    """Whether a file is written only in the forms tests/test_writer.py's generator writes: ATX headings, `-`, `*`
    and `1.` items and boxes, fenced code, pipe tables, one level of quote, `---`, and inside lines only words,
    punctuation, `**`, `*`, `~~`, a code span with no space at its edges, and a link to an https address; a
    paragraph on one line."""
    lines = text.split("\n")
    for k, line in enumerate(lines):
        if line and k + 1 < len(lines) and lines[k + 1] and not line.startswith(("|", "```", "#", ">")) and \
                not re.match(r"^\s*([-*]|\d+\.) ", lines[k + 1]) and not lines[k + 1].startswith(("```", "|")) \
                and not re.match(r"^\s*([-*]|\d+\.) ", line):
            return False  # a paragraph over two lines: a soft break
        bare = re.sub(r"^(#{1,6} |> |\s*[-*] \[[ x]\] |\s*[-*] |\d+\. )", "", line)
        if re.fullmatch(r"```[a-z]*|---", bare):
            continue
        if bare.startswith("|"):
            bare = re.sub(r"[|:-]", "", bare)
        if not re.fullmatch(r"[A-Za-z0-9 .,;:!?'=-]*", _INLINE.sub("", bare)):
            return False
    return True


def parse_proof(docs) -> tuple:
    """`Doc.parse` of each recorded case's file held to Google's import of it (`Proof.test_parse_is_google_s_import`):
    the counts, the cases that differ, and by kind, among files in the generator's forms, how parse fares."""
    import test_roundtrip as T

    def full(get):
        return [(x[0], x[1], x[2] and (x[2][1], x[2][2]), x[3]) for x in shape(get)]

    counts, differ, kinds = collections.Counter(), [], collections.defaultdict(collections.Counter)
    for cid, where, get, export in docs:
        if where != "import":
            continue
        if "inlineObjects" in get:
            counts["image"] += 1
            continue
        text = text_of(T.RECORDS[cid]["input"])
        doc = Doc.parse(text, exact=False)
        how = "none" if doc is None else "same" if full(doc.get()) == full(get) else "differs"
        counts[how] += 1
        if how == "differs":
            differ.append(cid)
        if generator_form(text):
            for kind in _kinds(text):
                kinds[kind][how] += 1
    return dict(counts), tuple(sorted(differ)), {k: dict(v) for k, v in sorted(kinds.items())}


def code_languages() -> dict:
    """md2gdoc.CODE_LANGUAGE from the record and the live run: for every recorded import whose export holds as many
    code blocks as its file has fenced ones, each block's info string against the one the export shows; the same for
    every import of the live run (D4's forty info strings, each Doc of both runs); an info string of more than 40
    characters left out, as one the record holds with two answers would be."""
    import md2gdoc
    import test_roundtrip as T
    seen = collections.defaultdict(set)
    imports = []
    for cid, c in T.RECORDS.items():
        imp = ((c.get("raw") or {}).get("observed") or {}).get("import") or {}
        if "export" in imp:
            imports.append((text_of(c["input"]), text_of(imp["export"])))
    for rec in live_items().values():
        for m in rec["measurements"].values():
            imports += [(text_of(m["input"]), text_of(run["before"]["export"])) for run in m.get("runs", [])
                        if run.get("route") == "files.create" and "before" in run and "init" not in run]
    for file_text, export in imports:
        a = [u for u in md2gdoc.units(file_text)[0] if u["kind"][0] == "code" and u.get("fenced")]
        b = [u for u in md2gdoc.units(export)[0] if u["kind"][0] == "code"]
        if len(a) == len(b):
            for x, y in zip(a, b):
                seen[x.get("info") or ""].add(y.get("info") or "")
    return {k: v.pop() for k, v in seen.items() if len(v) == 1 and len(k) <= 40}


def insert_punctuation(steps, live_steps=()) -> frozenset:
    """md2gdoc.INSERT_PUNCTUATION from the record: each punctuation or symbol character a recorded insertText holds,
    of the record's raw layer and of the write-side pilot, whatever the step's outcome on the model; and of the live
    run's inserts, those of a step the model gives as Google did (D1 (c) and (d): `, ; : ! ? ' " ( ) /`, `€` and
    `©`; not D2's batch, which Google wrote otherwise). Only of the Basic Multilingual Plane and never U+FFFC: a
    character beyond U+FFFF is a class of its own (`astral`), proven by SHAPES place by place."""
    import unicodedata

    def marks(s):
        return {ch for r in s[4] for ch in r.get("insertText", {}).get("text", "")
                if unicodedata.category(ch)[0] in "PS" and not (ch.isascii() and ch.isalnum()) and
                ord(ch) <= 0xFFFF and ch != OBJ}
    return frozenset(ch for s in steps for ch in marks(s)) | \
        frozenset(ch for s in live_steps if outcome(s) == "same" for ch in marks(s))


# Steps that are no evidence of what md2gdoc's requests do, left out of every count of shapes (`record_shapes`): pilot
# 12's untick of TL-001's ticked item by R6's pair, both runs. Right before it the pilot sent `createParagraphBullets`
# alone over that same item ("createParagraphBullets on it", row-12.json), which md2gdoc never sends (`proven_strictly`
# refuses a `createParagraphBullets` over an item; release A's writer sends one only over paragraphs it put in, their
# bullet taken off first), and Google then kept the item in its list where the model gives it one of its own, a state
# no field of the `documents.get` shows. md2gdoc's untick between two boxes is measured by the live run's C5 (the
# middle item), E1 (TL-001 F24, md2gdoc's own sync), pilot 12's one-word item and the fifth live run's K3 (ticked and
# open neighbours, `[ ]` and `[-]`), every one both runs and as the model gives it (PT-066, step 4 of the plan of
# 2026-12-15, the session's decision of 2026-12-17)
NOT_MD2GDOC_S = frozenset({("pilot 12 TL-001 before a ticked item A", "its bullet taken off and made again"),
                           ("pilot 12 TL-001 before a ticked item B", "its bullet taken off and made again")})


def record_shapes(steps, refused=()) -> tuple:
    """Every recorded request list's requests by their shape (md2gdoc's `request_shapes`, read on the recorded Doc
    before the list): how often the model gives the step as Google did (`same`), how often otherwise (`wrong`: its
    `documents.get`, or its export where its exporter gives the recorded Doc's export right), how often the step says
    nothing of the model (`other`: a request or a Doc it does not model, an exporter short on that Doc), and how often
    Google refused a list of that one request (`refused`). A list holding a kind the writer never sends (a table
    column's, PT-066 step 4's plan step 3) proves no shape: its requests after that one are read on a Doc it changed,
    a word put in a new cell as `outside`; the same, it counts as `other`, as it did before the model took it."""
    import md2gdoc
    same, wrong, other, refusals = (collections.Counter() for _ in range(4))
    for s in steps:
        if (s[0], s[1]) in NOT_MD2GDOC_S:
            continue
        o = outcome(s)
        sendable = {k for r in s[4] for k in r} <= set(md2gdoc.WRITER_KINDS)
        into = same if o == "same" and sendable else wrong if o.startswith((
            "documents.get differs", "export differs: ", "refused by the model")) else other
        into.update(md2gdoc.request_shapes(s[2], s[4]))
    for cid, eid, gb, xb, reqs in refused:
        if len(reqs) == 1:
            refusals.update(md2gdoc.request_shapes(gb, reqs))
    return same, wrong, other, refusals


# Shapes the live run proves and the writer does not send: W3's leading tabs (both runs, the model the same since
# PT-066 step 4's plan step 3), one tab put first in one item or in one paragraph whose bullet the batch took off,
# and the bullets made over that one paragraph. Held out of SHAPES until plan step 4 or 6 decides the writer sends
# them: W3 measured only that one tab, which stays text of an item and is removed, the item at level 0 of a new list,
# where the bullet was taken off; no other number of tabs or paragraphs is measured, and the model does not take one
# And a code block's paragraphs deleted from its mark's edge: one recorded case or four the model gives as Google did,
# but Google refused the very shape alone 144 times and once (CB-001 to CB-284 D05, a range from the newline before a
# code block's mark into its lines; CB-294 D05), which its fields do not tell apart
HELD_SHAPES = frozenset({
    ("deleteContentRange", "", "code", "paras", "edge", "styled", "mark"),
    ("deleteContentRange", "", "code", "paras", "edge", "edge", "mark"),
    ("createParagraphBullets", "BULLET_DISC_CIRCLE_SQUARE", "para", "text", "bullet", "bullet", ""),
    ("createParagraphBullets", "BULLET_DISC_CIRCLE_SQUARE", "para", "text", "bullet", "empty", ""),
    ("insertText", "w tab", "bullet", "start", "edge", "plain", ""),
    ("insertText", "w tab", "para", "start", "edge", "plain", ""),
})


# Stage 4 (the live run's B1 to B5, PT-066's plan step 5) sent 98 request shapes SHAPES did not hold, which the step's
# report put in three groups (tests/roundtrip/live/README.md as plan step 5 wrote it at 32fc1ed, "Stage 4: the request
# shapes it sent"; the README, written again with the model plan step 6 fixed, now groups them 67, 5 and 26). Plan
# step 6 takes into SHAPES only the first: each matched in every measurement that sent it, both runs agreeing and the
# model giving run A's gdoc and export (`STAGE_4_PROVEN`, 29 shapes). The second (23, matched in some measurements and
# not in others) and the third (46, matched in none) stayed out then (`STAGE_4_UNSETTLED`), since a model fitted to the
# answers it is then held to proves no shape afresh; since stage 5 each enters only by the rule of `stage_rule`: 34 do
_RESET_P = "fields " + ",".join(sorted(RESET_PARAGRAPH))
_RESET_T = "backgroundColor,baselineOffset,fontSize,foregroundColor,smallCaps,underline off"
STAGE_4_PROVEN = frozenset({
    ('createParagraphBullets', 'BULLET_ARROW_DIAMOND_DISC', 'para', 'paras', 'empty', 'empty', ''),
    ('createParagraphBullets', 'BULLET_ARROW_DIAMOND_DISC', 'para', 'text', 'edge', 'empty', ''),
    ('deleteContentRange', '', 'para', 'text', 'edge', 'edge', 'link'),
    ('deleteParagraphBullets', '', 'bullet', 'paras', 'empty', 'empty', ''),
    ('deleteParagraphBullets', '', 'code', 'text', 'empty', 'code', ''),
    ('deleteParagraphBullets', '', 'empty', 'paras', 'para', 'empty', ''),
    ('deleteParagraphBullets', '', 'para', 'text', 'edge', 'edge', ''),
    ('deleteParagraphBullets', '', 'para', 'text', 'edge', 'empty', ''),
    ('deleteParagraphBullets', '', 'para', 'text', 'empty', 'edge', ''),
    ('deleteParagraphBullets', '', 'para', 'text', 'empty', 'empty', ''),
    ('insertText', '\n\nw astral,punctuation', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w\nw+', 'bullet', 'start', 'edge', 'edge', ''),
    ('insertText', 'w line break', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w symbol', 'para', 'start', 'edge', 'edge', ''),
    ('updateParagraphStyle', _RESET_P, 'code', 'text', 'empty', 'code', ''),
    ('updateParagraphStyle', _RESET_P, 'empty', 'paras', 'para', 'empty', ''),
    ('updateParagraphStyle', _RESET_P, 'para', 'text', 'edge', 'edge', ''),
    ('updateParagraphStyle', _RESET_P, 'para', 'text', 'edge', 'empty', ''),
    ('updateParagraphStyle', _RESET_P, 'para', 'text', 'empty', 'edge', ''),
    ('updateParagraphStyle', _RESET_P, 'para', 'text', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'normal', 'bullet', 'text', 'bullet', 'bullet', ''),
    ('updateParagraphStyle', 'normal', 'bullet', 'text', 'empty', 'bullet', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'edge', 'edge', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'empty', 'edge', ''),
    ('updateTextStyle', _RESET_T, 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', _RESET_T, 'para', 'paras', 'edge', 'edge', 'styled'),
    ('updateTextStyle', _RESET_T, 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link on', 'para', 'part', 'plain', 'edge', 'plain'),
})
STAGE_4_UNSETTLED = frozenset({
    # matched in some measurements, not in others
    ('deleteContentRange', '', 'para', 'text', 'edge', 'edge', 'styled'),
    ('updateParagraphStyle', _RESET_P, 'para', 'paras', 'edge', 'edge', ''),
    ('updateParagraphStyle', _RESET_P, 'para', 'paras', 'empty', 'empty', ''),
    ('updateParagraphStyle', 'normal', 'code', 'text', 'empty', 'code', ''),
    ('updateParagraphStyle', 'normal', 'empty', 'text', 'para', 'para', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'edge', 'empty', ''),
    ('updateTextStyle', _RESET_T, 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', _RESET_T, 'empty', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'para', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'bullet', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'bullet', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'para', 'text', 'edge', 'edge', 'plain'),
    # matched in none
    ('createParagraphBullets', 'NUMBERED_DECIMAL_ALPHA_ROMAN', 'para', 'paras', 'empty', 'empty', ''),
    ('deleteParagraphBullets', '', 'code', 'paras', 'empty', 'para', ''),
    ('deleteParagraphBullets', '', 'empty', 'paras', 'para', 'edge', ''),
    ('deleteParagraphBullets', '', 'heading', 'text', 'empty', 'empty', ''),
    ('deleteParagraphBullets', '', 'heading', 'text', 'heading', 'para', ''),
    ('deleteParagraphBullets', '', 'heading', 'text', 'para', 'para', ''),
    ('deleteParagraphBullets', '', 'ordered', 'paras', 'empty', 'empty', ''),
    ('deleteParagraphBullets', '', 'para', 'paras', 'edge', 'edge', ''),
    ('insertText', '\n\nw+ control', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', '\n\nw+ tab', 'para', 'end', 'plain', 'edge', ''),
    ('insertText', 'w\n\nw+ control', 'para', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw', 'ordered', 'start', 'edge', 'edge', ''),
    ('insertText', 'w\nw+ control,punctuation', 'code', 'start', 'edge', 'edge', ''),
    ('updateParagraphStyle', _RESET_P, 'code', 'paras', 'empty', 'para', ''),
    ('updateParagraphStyle', _RESET_P, 'empty', 'paras', 'para', 'edge', ''),
    ('updateParagraphStyle', _RESET_P, 'heading', 'text', 'empty', 'empty', ''),
    ('updateParagraphStyle', _RESET_P, 'heading', 'text', 'heading', 'para', ''),
    ('updateParagraphStyle', _RESET_P, 'heading', 'text', 'para', 'para', ''),
    ('updateParagraphStyle', 'heading', 'heading', 'text', 'heading', 'para', ''),
    ('updateParagraphStyle', 'heading', 'heading', 'text', 'para', 'para', ''),
    ('updateParagraphStyle', 'normal', 'code', 'text', 'code', 'para', ''),
    ('updateParagraphStyle', 'normal', 'ordered', 'text', 'empty', 'ordered', ''),
    ('updateParagraphStyle', 'normal', 'ordered', 'text', 'ordered', 'empty', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'empty', 'para', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'para', 'edge', ''),
    ('updateParagraphStyle', 'normal', 'para', 'text', 'para', 'para', ''),
    ('updateTextStyle', _RESET_T, 'code', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', _RESET_T, 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', _RESET_T, 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'code', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'bold off', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'code', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'italic off', 'heading', 'text', 'edge', 'edge', 'styled'),
    ('updateTextStyle', 'italic off', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'code', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'link off', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'code', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'strikethrough off', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'code', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'heading', 'text', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily off', 'para', 'paras', 'edge', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'code', 'part', 'plain', 'edge', 'plain'),
    ('updateTextStyle', 'weightedFontFamily on', 'code', 'text', 'edge', 'edge', 'plain'),
})


# The rule a shape of stages 4 to 6 is admitted by (PT-066 plan step 6's remainder, "Decided"; PD-006), where neither
# the record and stages 1 to 3 nor `STAGE_4_PROVEN` holds it: Google applied every batch that sent it; the model gave
# the gdoc of at least one step that sent it before the model was changed for the answers of that step's stage; the
# model as it is now gives every step that sent it as Google did, gdoc and export; a step that sent it left what its
# file asks for; and a shape sent only by hand has a recipe of md2gdoc's that sends it, with the guard the rule names.
# Steps are named by their measurement's first words and their own name; both runs of each agree byte for byte.
# The steps whose gdoc the model did not give then: stage 4's by tests/test_docmodel.py of 32fc1ed (a heading's bold,
# tabs as levels, the marks Google dropped), stage 5's by that of bd1500c (tabs side by side or two levels back, an
# indent set)
# G1's first syncs: each ended exit 3, its closing check failed, three gdocs in both runs
G1_FIRST_SYNCS = frozenset({("G1 gdoc 1, 24 excerpts", "sync 1"), ("G1 gdoc 2, 20 excerpts", "sync 1"),
                            ("G1 gdoc 3, 7 excerpts", "sync 1")})
GDOC_NOT_THE_MODEL_S = frozenset({
    ("B1 HD-001 F32", "rewrite"), ("B1 HD-005 F03", "rewrite"), ("B1 CB-028 F03", "rewrite"),
    ("B2 the resets and the off styles", "off styles"), ("B3 a paragraph opening with bold words", "rewrite"),
    ("B5 four new items", "nest"), ("B5 one new item", "two tabs"), ("E2 lists", "nested"), ("E2 lists", "loose"),
    ("E2 tables, quotes and a hard break", "quotes"), ("E2 two lists side by side", "numbered inside a bullet"),
    # the fourth live run's (stage 7), against the model of its day, the answer each measurement held before it ran:
    # a new row under a styled one (G4, `_row_takes`), a relative target (G5, H4, `_google_url`), the ticks of a box
    # split in three (H1, `Doc._insertText`); and G1's first syncs, which ended exit 3 with the file wrong, three gdocs
    # in both runs: what they sent is no evidence, whatever the model now gives of them
    *G1_FIRST_SYNCS, ("G4 rows put in, deleted and filled", "a row under a row of a style"),
    ("G5 a relative link and an anchor link", "a new relative link"), ("H1 a new box after a box", "new boxes"),
    ("H4 other relative link targets", "up and dot"), ("H4 other relative link targets", "part and folder"),
    ("H4 other relative link targets", "root")})
# The steps that did not leave what their file asks for: E2's and E4's by `step_wrong` of tests/roundtrip/live.py, B1
# CB-028 F03's, G1's first syncs and G4's by md2gdoc's closing check (every such step is here,
# `Proof.test_every_step_left_wrong_is_named`), and H2's row under the header alone, which Google made a second header
# row, as no file asks
LEFT_WRONG = frozenset({
    ("B1 CB-028 F03", "rewrite"), ("E2 lists", "numbered"), ("E2 lists", "bullets again"),
    ("E2 two lists side by side", "two lists, one preset"), ("E2 two lists side by side", "two lists, made apart"),
    ("E2 two lists side by side", "numbered inside a bullet"),
    ("E4 beside a literal", "blank line, closing fence deleted"),
    ("E4 other marks, rules and a quote of two lines", "literals"),
    ("E4 other marks, rules and a quote of two lines", "words"),
    *G1_FIRST_SYNCS, ("G4 rows put in, deleted and filled", "a row under a row of a style"),
    ("H2 rows beside rows of a style", "a row under the header alone")})
# The steps whose gdoc after them the model gives field for field, and whose export it gives otherwise only as it gives
# the export of the gdoc before them otherwise, a line the batch did not touch: the fifth live run's K4 (stage 8), whose
# excerpt of chadkit/tasks.md holds "`drive`\-scope", a `-` right after a code span that Google's export escapes and the
# model's exporter does not (both runs, every step: `outcome` says "export differs, as the export of the recorded Doc
# does"). The rule reads them as the model's
EXPORTER_ONLY_S = frozenset({("K4 ", "sync 1"), ("K4 ", "sync 2"), ("K4 ", "sync 3")})
# The measurements whose batches are by hand or forced, so none md2gdoc plans for the edit (live.py `by_hand`)
BY_HAND = ("B1 PA-001", "B2 ", "B3 ", "B4 ", "B5 ", "E2 ", "E4 ", "G5 ", "H1 ", "H4 ")
# and the steps by hand of measurements whose others are md2gdoc's syncs: a person's formatting, put on before them
STEPS_BY_HAND = frozenset({("F2 ", "formatting"), ("G7 ", "green off"), ("J4 ", "a word beside a relative link"),
                           ("J4 ", "a link to the heading by its id"), ("J4 ", "a cell spaced by hand")})
# The shapes sent only by hand that a recipe of md2gdoc's sends now, each with its guard: a list's first item made
# another list (`_first_item_apart`: its bullet taken off first, so no item of the list's id changes with it), a table
# deleted (`_delete_whole`: the one shape that names no place, a whole table and the empty paragraph after it), a table
# made (`_new_table`: at the one empty paragraph between two plain ones); the code span's green taken off words that
# are not code (`_greens_mended`: only over characters the batch put in, took the code font off or made green, that hold
# exactly `CODE_COLOR`; the fourth live run's G7 `green off`, both runs, as the model gives it)
RECIPE_SHAPES = frozenset({
    ("updateTextStyle", "foregroundColor off", "para", "part", "plain", "plain", "plain"),
    ("deleteParagraphBullets", "", "bullet", "text", "empty", "bullet", ""),
    ("updateParagraphStyle", _RESET_P, "para", "text", "empty", "bullet", ""),
    ("createParagraphBullets", "BULLET_DISC_CIRCLE_SQUARE", "para", "text", "empty", "bullet", ""),
    ("createParagraphBullets", "NUMBERED_DECIMAL_ALPHA_ROMAN", "para", "text", "empty", "bullet", ""),
    ("deleteContentRange", "whole table", "outside", "", "", "", ""),
    ("insertTable", "", "empty", "text", "para", "para", "")})


def _named_step(where: str, step: str, names) -> bool:
    """Whether a live step is one of `names`, (the first words of its measurement's name, its own name)."""
    m = where.split(" ", 2)[2]
    return any(m.startswith(a) and step == b for a, b in names)


_RULE: dict = {}
# The stages the rule reads: 4 to 9, the fourth live run's since step 3 of the plan of 2026-12-15 (PT-066), the sixth's
# since PT-059's step 6
RULE_STAGES = (4, 5, 6, 7, 8, 9)


def stage_rule(last: int = RULE_STAGES[-1]) -> dict:
    """Each shape the rule above decides, by the clause that keeps it out: `refused` (Google refused a batch that sent
    it), `model` (no step that sent it had its gdoc from the model then), `differs` (the model gives a step that sent
    it, or an earlier recorded one, otherwise than Google), `wrong` (every step that sent it left its file wrong),
    `hand` (sent by hand alone, no
    recipe); or `admitted`. Shapes as md2gdoc's `request_shapes` names them today, read off the batches of stages 4 to
    `last`."""
    if last in _RULE:
        return _RULE[last]
    import md2gdoc
    stage = {name: rec["stage"] for name, rec in live_items().items()}
    _, steps, refused = live_shared(max(last, PROOF_STAGES))
    early = [s for s in steps if stage[s[0].split(" ")[1]] < 4]
    late = [s for s in steps if 4 <= stage[s[0].split(" ")[1]] <= last]
    late_refused = [r for r in refused if 4 <= stage[r[0].split(" ")[1]] <= last]
    same, wrong, _, _ = record_shapes(recorded()[1] + early)
    base = {k for k in same if k not in wrong}
    split = [(k[0], *md2gdoc._insert_parts(k[1]), *k[2:]) for k in base if k[0] == "insertText"]
    split = [k for k in split if not k[2] & md2gdoc.PLACED_CLASSES]
    places, classes = {(k[1],) + k[3:] for k in split}, {(k[3], c) for k in split for c in k[2]}

    def held(k) -> bool:
        """Proven without the rule: by the record and stages 1 to 3, an insert by its place and its classes apart."""
        if k in base or k in STAGE_4_PROVEN:
            return True
        if k[0] != "insertText":
            return False
        text, named = md2gdoc._insert_parts(k[1])
        return not named & md2gdoc.PLACED_CLASSES and (text,) + k[2:] in places and \
            all((k[2], c) in classes for c in named)

    sent = collections.defaultdict(list)
    for s in late:
        for k in set(md2gdoc.request_shapes(s[2], s[4])):
            sent[k].append(s)
    out = {k: "refused" for r in late_refused for k in md2gdoc.request_shapes(r[2], r[4]) if not held(k)}
    for k, ss in sent.items():
        if held(k) or k in out:
            continue
        def by_hand(s) -> bool:
            return s[0].split(" ", 2)[2].startswith(BY_HAND) or _named_step(s[0], s[1], STEPS_BY_HAND)
        # a shape needs one step that left its file right and is md2gdoc's: not by hand, or by hand where a recipe of
        # md2gdoc's sends that very request (RECIPE_SHAPES); a step that left its file wrong proves nothing, so a mix
        # of those and hand steps is not enough (the gate's third review)
        right = [s for s in ss if not _named_step(s[0], s[1], LEFT_WRONG) and (k in RECIPE_SHAPES or not by_hand(s))]
        out[k] = "model" if all(_named_step(s[0], s[1], GDOC_NOT_THE_MODEL_S) for s in ss) else \
            "differs" if k in wrong or any(outcome(s) != "same" and not _named_step(s[0], s[1], EXPORTER_ONLY_S)
                                           for s in ss) else \
            "wrong" if all(_named_step(s[0], s[1], LEFT_WRONG) for s in ss) else \
            "hand" if not right else \
            "admitted"
    _RULE[last] = out
    return out


def seen_otherwise() -> frozenset:
    """md2gdoc.SEEN_OTHERWISE from the evidence: the shapes Google was seen to refuse or to write otherwise than the
    model. Of the record and the live run (`record_shapes`), those Google refused alone and those the model gives
    otherwise; and of the live run's stages 4 on, those `stage_rule` keeps out as refused, differs, wrong or model
    (Google did otherwise than the model of the day). Some seconds: the record is read."""
    import md2gdoc
    _, steps, refused = recorded()
    _, late, late_refused = live_shared()
    same, wrong, _, refusals = record_shapes(steps + late, refused + late_refused)
    stage = {name: rec["stage"] for name, rec in live_items().items()}
    sent = collections.defaultdict(list)
    for st in late:
        if stage[st[0].split(" ")[1]] >= 4:
            for k in set(md2gdoc.request_shapes(st[2], st[4])):
                sent[k].append(st)
    # a shape sent only by G1's first syncs, which left their files wrong for what other requests did, is no
    # evidence of what Google does: it refuses its likes only where no shape a clean step proves (SHAPES) has its key,
    # so it never blocks one (`Proof.test_seen_otherwise_blocks_no_clean_step`)
    clean = {md2gdoc.rule_key(k) for k in proven_shapes(same, wrong)}
    staged = {k for k, clause in stage_rule().items() if clause in ("refused", "differs", "wrong", "model") and not (
        md2gdoc.rule_key(k) in clean and sent[k] and all(_named_step(st[0], st[1], G1_FIRST_SYNCS) for st in sent[k]))}
    return frozenset({k for k, n in wrong.items() if n} | set(refusals) | staged)


def proven_shapes(same, wrong) -> set:
    """The shapes the writer may send (PD-005, R6, and the general rule of the writer's breaker review): of a kind the
    writer sends, with at least one recorded case the model gives as Google did and none it gives otherwise; but
    those held (`HELD_SHAPES`) and stages 4's to 6's that their rule does not admit (`stage_rule`)."""
    import md2gdoc
    kept = {k for k, clause in stage_rule().items() if clause != "admitted"}
    return {k for k in same if k not in wrong and k[0] in md2gdoc.WRITER_KINDS} - HELD_SHAPES - kept


def shapes_literal(shapes) -> str:
    """md2gdoc.SHAPES as written in the script, for a change of the evidence: `python3 tests/test_docmodel.py
    shapes`."""
    def row(k) -> str:  # a row past 120 characters, a field mask's, its longest string cut after a comma
        line = "    " + repr(tuple(k)) + ","
        if len(line) <= 120:
            return line
        parts = [repr(x) for x in k]
        n = max(range(len(parts)), key=lambda j: len(parts[j]))
        room = 120 - len("    (" + ", ".join(parts[:n] + [""]) + "'")
        cut = k[n].rindex(",", 0, room) + 1
        parts[n] = repr(k[n][:cut]) + "\n     " + repr(k[n][cut:])
        return "    (" + ", ".join(parts) + "),"
    rows = [row(k) for k in sorted(shapes, key=lambda k: repr(tuple(k)))]
    return "SHAPES = frozenset({\n" + "\n".join(rows) + "\n})"


class Proof(unittest.TestCase):
    """The model held against the evidence. The tables are what it gives today; a change of the model that makes
    any row other fails here, so a rule the writer rests on cannot move unseen."""

    EXPORT = {"same": 3546, "other": 162, "image": 68}  # TX-586, `\\==marked==`, since the rule of a run of `=`;
    # three more since the fourth live run's rules of the export's escapes (`_escape`: `\\-`, `\\+`, `\\)`)
    # Of 3,171 recorded request lists, 2,909 the same; the rest by why. "As the export of the recorded Doc does":
    # the model's export of the recorded Doc after is not the recorded export either, so the exporter is short
    # there (quotes inside quotes or lists, BQ-002, BQ-004, BQ-005, CB-372; a list item's empty line, LI-003 D35):
    # the requests' effect is proven by the `documents.get`, the Doc's export is not, and `recorded_cases` of
    # tests/test_writer.py leaves such Docs out. "documents.get differs": a link put on words beside a link, whose
    # address Google gave the link beside (LK-001, LK-002 D27), and a box's bullet taken off and made again, kept in
    # its list by Google (pilot 12 TL-001) where the model and Google in pilot 12's two other cases give it a list
    # of its own: neither is a shape of SHAPES, so the writer sends neither. Four steps of pilot 8 are left out, an
    # edit of another writer's being in the Doc after them (`right_after`). Since PT-066 step 4's plan step 3, the
    # table requests are the model's: 20 of the 22 `insertTable` (D39) the same, IM-001's on a Doc with an image
    # and FN-001's whose export the exporter gives short, an empty paragraph before the footnotes, as it does the
    # recorded Doc's; `insertTableRow`, `insertTableColumn` and `deleteTableRow` (D36 to D38, TB-001 and TB-558) and
    # the delete of a whole body that holds a table (D44, the same two) the same. Since the second live run was taken,
    # an indent set (D33, 21 cases) too.
    STEPS = {
        "same": 2909,
        "a request kind the model does not take": 98,
        "export differs, as the export of the recorded Doc does: updateTextStyle": 41,
        "an image in the Doc": 32,
        "export differs, as the export of the recorded Doc does: insertText": 30,
        "export differs, as the export of the recorded Doc does: deleteContentRange+insertText": 25,
        "export differs, as the export of the recorded Doc does: deleteContentRange": 22,
        "not modelled: a footnote's segment": 6,
        "documents.get differs: updateTextStyle": 2,
        "export differs, as the export of the recorded Doc does: createParagraphBullets": 2,
        "documents.get differs: createParagraphBullets+deleteParagraphBullets": 2,
        "export differs, as the export of the recorded Doc does: insertTable": 1,
        "export differs, as the export of the recorded Doc does: deleteParagraphBullets": 1,
    }
    # Every request list Google refused with HTTP 400 on the Doc it was planned on, CB-017 D07 among them since the
    # second live run gave its rule (the break right before a code block's mark is never deleted); the pilot's
    # refusals of a stale revision are the fake Drive's, not the model's (tests/test_writer.py).
    REFUSED = {"refused": 206}
    # `Doc.parse` of a case's file against the `documents.get` of Google's import of it, every raw import: the
    # same (paragraphs, text, styles, kinds, lists), none where parse makes no Doc (an indented code block, code or a
    # quote inside a list, HTML, a footnote...), or other; and the cases that differ, by name.
    # Since a box list and a bullet list side by side are two lists, TL-004 and TL-543 the same
    PARSE = {"same": 389, "none": 116, "differs": 35, "image": 11}  # since PT-066 plan step 6, EM-521 and ST-004 the
    # same: three tildes or more are text to the reader, as to Google's import (`_mdi_strikethrough`); and since its
    # gate round 1, CB-395 and CS-008: a space between two spans takes neither's style (`atoms_of`); since the
    # fourth live run, LK-009: an `#anchor` target kept as written (`_google_url`)
    PARSE_DIFFERS = (  # a quote of a heading, control characters, a soft break or spaces in a code span, entities,
        # footnotes, footers, HTML, a bare address Google links, a link's address with spaces or parentheses, a
        # reference link, a nested box in a numbered list, emoji shortcodes, a vertical tab, a single tilde
        "BQ-008", "CB-309", "CB-310", "CB-311", "CB-312", "CB-505", "CB-567", "CS-003",
        "EN-004", "EN-006", "EN-585", "FN-001", "FN-002", "FN-004", "FN-005", "FT-003", "FT-562", "FT-563",
        "FT-564", "HT-005", "HT-557", "LE-589", "LI-017", "LK-004", "LK-006", "LK-574", "LK-584",
        "PA-569", "ST-002", "TB-008", "TL-005", "TX-003", "TX-008", "TX-566", "TX-586")
    # Of the imports whose file is written only in the generator's forms (`generator_form`), by each block kind the
    # generator writes: how many parse makes as Google did, and how many it makes no Doc of; none differs.
    PARSE_KINDS = {"box": {"same": 4, "none": 1}, "bullet": {"same": 14, "none": 2}, "code": {"same": 11, "none": 3},
                   "heading": {"same": 8, "none": 2}, "nested": {"same": 7, "none": 2}, "ordered": {"same": 6},
                   "para": {"same": 70, "none": 6}, "quote": {"same": 2}, "row": {"same": 7}, "rule": {"same": 3}}

    # The live run's steps (tests/roundtrip/live, `live()`), every run, by what the model makes of each. Not the same:
    # D2's batch of characters no case showed kept, four of which Google dropped and the model keeps (the writer sends
    # none of them, `unwritable`); on Docs whose export the model's exporter gives otherwise than Google's already (an
    # empty paragraph indented between two numbered items, D7 (b); a quote beside a list, whose empty paragraph Google
    # indents and exports as `> `, M4, `KnownGapQuoteBesideList`; a quote holding a list, code or a quote, and a list
    # item's empty line, M2, D8 (b); an item brought out by the pair, W3): the `documents.get` the same; and what the
    # model does not take: a named range (W1 (e)), a footnote and its segment (W8), an image (W2). W7's steps with
    # another writer's edit in the Doc after are none. Since PT-066 step 4's plan step 3, W5's table rows and columns
    # (16 steps) and W3's leading tabs (10 steps) the same. Since plan step 6, stage 4 (B1 to B5, 46 steps, both runs)
    # is in the proof: 44 the same, B1 CB-028 F03's rewrite, whose two marks U+E907 Google dropped, "export differs"
    # as the exporter gives the recorded Doc's code spans of backticks (2). Since the second live run was taken, stage 5
    # (E1, E2 and E4, 118 steps, both runs) is too, every one the same. Stage 6 (F1 to F3, 58 steps, both runs), the
    # third live run: 54 the same, the syncs all of them; two batches of a person's formatting by hand, both runs, set
    # an alignment or a line spacing, which no write sends and the model does not take
    # The fourth live run (stage 7, G1 to J5 and L1 to L3, 126 steps, both runs): every one the same, G5's link put on
    # by a heading's id too, whose export the model writes `#slug` with `{#slug}` on the heading (`_heading_slug`)
    # The fifth live run (stage 8, K1 to K4, 22 steps, both runs): 16 the same; K4's 6 export differs as the export of
    # the gdoc before them does, "`drive`\-scope", a `-` after a code span the model's exporter does not escape
    # (`EXPORTER_ONLY_S`)
    LIVE_STEPS = {
        "same": 868,  # the sixth live run's 58 steps (stage 9, PT-059) among them
        "export differs, as the export of the recorded Doc does: deleteContentRange+deleteParagraphBullets+insertText+"
        "updateParagraphStyle+updateTextStyle": 4,
        "export differs, as the export of the recorded Doc does: insertText+updateTextStyle": 2,
        "documents.get differs: insertText": 2,
        "export differs, as the export of the recorded Doc does: deleteContentRange": 2,
        "export differs, as the export of the recorded Doc does: deleteContentRange+insertText": 20,
        "export differs, as the export of the recorded Doc does: deleteParagraphBullets": 2,
        "export differs, as the export of the recorded Doc does: createParagraphBullets+deleteParagraphBullets": 2,
        "a request kind the model does not take": 7,
        "an image in the Doc": 2,
        "not modelled: a footnote's segment": 4,
        "not modelled: updateParagraphStyle alignment": 2,
        "not modelled: updateParagraphStyle alignment,lineSpacing": 2,
    }
    # The live run's refusals: CB-024's code block deleted with the break before the next one (W2), which the model
    # refuses too, and a footnote's text in its segment (W8), which it does not model; since plan step 6, B1's batches
    # that put U+E907 in, refused by Google once the two marks were dropped (CB-001 F21, the recorder's, and F15,
    # md2gdoc's sync and its second sync; both runs), which the model, dropping them too, refuses
    # Since the second live run, E1 CB-001 F12 in place, a paragraph deleted up to a code block's mark (2)
    LIVE_REFUSED = {"refused": 10, "not modelled": 2}

    # The classes of character an insert of SHAPES names (`_insert_classes`): a line break from the record; the rest
    # from the live run's D1 and D6, in the places those measured them alone
    NAMED = {"astral", "format", "letter", "line break", "mark", "nbsp", "space", "spaces", "tab"}

    @classmethod
    def setUpClass(cls):
        cls.docs, cls.steps, cls.refused = recorded()
        cls.live_docs, cls.live_steps, cls.live_refused = live_shared()

    def test_every_live_step(self):
        """The model against every step of the live run, as `test_every_recorded_request_list` holds it to the
        record's. Changed to Google's answer by this evidence, each one rule: words put in at a delete's place in a
        heading take no bold (C3 on HD-005), and a tab inside an item's words is no level of `createParagraphBullets`
        (D1 (d)); the presets D5 (c) made are the model's too (stage 3a). Stage 3b: an insert first in a paragraph
        takes the style of the words after it but not their link (M3); a heading's own bold taken off is said so,
        and the heading then exports with no bold (M3 on HD-005); a named style set clears a style all the
        paragraph's words hold and, leaving a heading, their bold, but keeps a style some hold (M3); an item made a
        list again keeps its level (W3). PT-066 step 4's plan step 3: a table's rows and columns added, filled and
        deleted (W5), and leading tabs kept as an item's text or removed from a paragraph with no bullet (W3). Plan
        step 6, stage 4 in the proof: a family taken off a heading leaves its bold (B1, B2, B3); leading tabs as levels
        (B5); U+E907 put in by insertText dropped (B1); digits ending a word export their dot unescaped (LI-002).
        Stage 6 in the proof: so do those after a letter's full stop (F1 gdoc 5 LI-002 F15)."""
        got = collections.Counter(outcome(s) for s in self.live_steps)
        self.assertEqual(dict(got), self.LIVE_STEPS)
        how = collections.Counter()
        for where, step, gb, xb, reqs in self.live_refused:
            try:
                Doc.of(gb, xb).apply(reqs)
                how["applied"] += 1
            except Refused:
                how["refused"] += 1
            except Unknown:
                how["not modelled"] += 1
        self.assertEqual(dict(how), self.LIVE_REFUSED)

    def test_parse_is_google_s_import(self):
        """`Doc.parse`, which the fuzz of tests/test_writer.py makes a Doc of a generated file with, held to Google's
        import of every recorded case's file; and, for each block kind the fuzz generates, to every recorded import of
        a file written only in the generator's forms: so the fuzz uses parse only for kinds it is proven on."""
        counts, differ, kinds = parse_proof(self.docs)
        self.assertEqual(counts, self.PARSE)
        self.assertEqual(differ, self.PARSE_DIFFERS)
        self.assertEqual(kinds, self.PARSE_KINDS)
        for kind, row in kinds.items():
            self.assertNotIn("differs", row, kind)
            self.assertGreater(row.get("same", 0), 0, kind)

    def test_white_space_and_front_matter_as_google_s_import_keeps_them(self):
        """A tab inside a line is kept (TX-002 raw, whose file parse makes no Doc of, for its indented code), a
        non-breaking space too (TX-005, EN-001 raw), and front matter is the markdown it reads as (FM-001, FM-004 raw:
        a rule, then a heading or paragraphs): each paragraph as Google's import gave it."""
        import test_roundtrip as T
        imp = T.RECORDS["TX-002"]["raw"]["observed"]["import"]
        got = [p.text for p in Doc.parse("A line with alpha\tand a tab.\n").paras()]
        self.assertIn(got[0], [p.text for p in Doc.of(get_of(imp["documents.get"])).paras()])
        self.assertEqual(got, ["A line with alpha\tand a tab.\n"])
        counts, differ, _ = parse_proof([d for d in self.docs if d[0] in ("TX-005", "EN-001", "FM-001", "FM-004")])
        self.assertEqual(counts, {"same": 4})

    def test_a_header_cell_s_newline_as_google_s_import(self):
        """`Doc.parse` gives a table's first-row cell a bold newline, as Google's import does in every markdown table
        of the record (88 cells, the 80 of the files parse makes a Doc of compared; HT-010's HTML table, whose two
        are plain, and CB-416, CB-432, CB-440 and CB-456 parse makes none of), and a cell of a later row a plain one.
        `shape` holds no newline's style, so this is held here: a new cell made beside one takes its newline's style
        (`_empty_like`). An empty first-row cell is in no record: parse gives it a plain newline, not measured."""
        import test_roundtrip as T
        got = collections.Counter()
        for cid, where, get, _ in self.docs:
            google = [el for el in Doc.of(get).body if isinstance(el, Table)] if where == "import" else []
            if not google:
                continue
            doc = Doc.parse(text_of(T.RECORDS[cid]["input"]), exact=False)
            ours = [el for el in doc.body if isinstance(el, Table)] if doc is not None else []
            if len(ours) != len(google):
                got["no parse", cid] += 1
                continue
            for a, b in zip(google, ours):
                for n, (ra, rb) in enumerate(zip(a.rows, b.rows)):
                    for ca, cb in zip(ra, rb):
                        got["header" if n == 0 else "body", ca[-1].atoms[-1][1] == cb[-1].atoms[-1][1],
                            ca[-1].atoms[-1][1]] += 1
        self.assertEqual({k: v for k, v in got.items() if k[0] == "header"}, {("header", True, '{"bold": true}'): 80})
        self.assertFalse([k for k in got if k[0] == "body" and not k[1]])
        self.assertEqual({k[1] for k in got if k[0] == "no parse"}, {"CB-416", "CB-432", "CB-440", "CB-456", "HT-010"})
        doc = Doc.parse("| a |  |\n| --- | --- |\n| c | d |\n", exact=False)
        self.assertEqual([cell[-1].atoms[-1][1] for cell in doc.body[1].rows[0]], ['{"bold": true}', "{}"])

    def test_a_code_block_s_language_as_google_names_it(self):
        """md2gdoc.CODE_LANGUAGE, by which a code block's language changed in the file is written or is no change
        (`held`), is the record's and the live run's: `python` and `py` both "```py", `c++` and `cpp` both "```c",
        `text`, `ruby` and a language no one has none; of the live run's forty (D4, both runs), `dart` "```dart",
        `protobuf` "```proto" and the other 38 none."""
        import md2gdoc
        self.assertEqual(md2gdoc.CODE_LANGUAGE, code_languages())
        d4 = live_items()["D4"]["measurements"]
        self.assertEqual(len(d4), 1)
        infos = [u.get("info") for u in md2gdoc.units(text_of(next(iter(d4.values()))["input"]))[0]
                 if u["kind"][0] == "code"]
        self.assertEqual(len(infos), 40)
        self.assertEqual({i: md2gdoc.CODE_LANGUAGE[i] for i in infos if md2gdoc.CODE_LANGUAGE[i]},
                         {"dart": "dart", "protobuf": "proto"})

    def test_the_characters_google_keeps(self):
        """md2gdoc.KEPT_CHARACTERS, the control, format and private characters a request may write, against the
        live run's D2: each of its fourteen kept by Google's import and by insertText, in both runs, is kept; each
        dropped by either is not (U+E000, U+0001, U+0008, U+001B). U+FFFC is kept by Google, but `unwritable`
        refuses it all the same, since the reading takes it for an image."""
        import md2gdoc
        kept, dropped = set(), set()
        for m in live_items()["D2"]["measurements"].values():
            for run in m["runs"]:
                last = ([run["before"]] + [s["after"] for s in run["steps"] if "after" in s])[-1]
                text = "".join(e.get("textRun", {}).get("content", "") for el in
                               last["documents.get"]["body"]["content"] for e in
                               el.get("paragraph", {}).get("elements", []))
                for n in range(1, 15):
                    found = re.search(rf"Q{n:02d} a(.*?)b\n", text)
                    self.assertIsNotNone(found, n)
                    (kept if found.group(1) else dropped).add((n, found.group(1)))
        chars = {n: c for n, c in kept}
        self.assertEqual(sorted(n for n, _ in dropped), [10, 12, 13, 14])
        self.assertFalse({n for n, _ in kept} & {n for n, _ in dropped})
        import unicodedata
        for n, c in chars.items():
            for ch in c:
                if unicodedata.category(ch) in ("Cc", "Cf", "Co", "Cn") or ch == OBJ:
                    self.assertIn(ch, md2gdoc.KEPT_CHARACTERS, f"Q{n:02d} U+{ord(ch):04X}")
        self.assertEqual(len(chars), 10)
        for ch in "\x01\x08\x1b":
            self.assertNotIn(ch, md2gdoc.KEPT_CHARACTERS)
        with self.assertRaises(md2gdoc.Whole):
            md2gdoc.unwritable("a￼b")
        md2gdoc.unwritable("a­b⁡‪")

    def test_the_writer_s_shapes_are_those_the_record_proves(self):
        """The general rule of the writer (PD-005, R6, and its breaker's review): every request shape the writer may
        send (md2gdoc.SHAPES, which `unproven` holds every batch to) has at least one recorded case the model gives
        as Google did and none it gives otherwise; the live run's steps (`live()`) count as recorded ones, each of
        its runs (PT-066 step 3, stage 3a). With MD2GDOC_WRITER_TABLE set, the table of shapes."""
        import md2gdoc
        same, wrong, other, refused = record_shapes(self.steps + self.live_steps, self.refused + self.live_refused)
        self.assertEqual(md2gdoc.SHAPES, proven_shapes(same, wrong), "python3 tests/test_docmodel.py shapes")
        # and what PD-006's looser rule (rejected 2026-12-17, PROOF_RULE) refuses in every place, the shapes seen
        # refused or done otherwise (`md2gdoc.refused_by_rule`)
        self.assertEqual(md2gdoc.SEEN_OTHERWISE, seen_otherwise(), "python3 tests/test_docmodel.py seen")
        self.assertEqual(md2gdoc.SEEN_OTHERWISE & md2gdoc.SHAPES, {  # deletes Google refused alone, each only where
            # the range ran to the body's end (HT-528, LK-559, CB-029, HD-560 D05), which md2gdoc never sends (hole W2,
            # `_delete`), and proven elsewhere, in the record 122, 82, 15 and 1 times and in the live run's F1:
            # SHAPES sends them, as before the rule; the two of a code block, refused alone 145 times in its lines,
            # are held (HELD_SHAPES)
            ("deleteContentRange", "", "para", "paras", "edge", "edge", "plain"),
            ("deleteContentRange", "", "para", "paras", "plain", "edge", "edge"),
            ("deleteContentRange", "", "para", "paras", "edge", "edge", "link"),
            ("deleteContentRange", "", "heading", "paras", "edge", "edge", "plain")})
        for shape in md2gdoc.SHAPES:
            self.assertGreater(same[shape], 0)
            self.assertEqual(wrong[shape], 0)
        for shape in HELD_SHAPES:  # proven, and not sent: a change of the evidence for them shows here
            self.assertGreater(same[shape], 0, shape)
            self.assertEqual(wrong[shape], 0, shape)
            self.assertNotIn(shape, md2gdoc.SHAPES)
        self.assertEqual(sorted(wrong), [  # pilot 12's untick of TL-001 since step 4 none (`NOT_MD2GDOC_S`)
            ("insertText", "\n\nw+ astral,control,format,symbol", "para", "end", "plain", "edge", ""),  # live D2
            ("updateTextStyle", "link on", "para", "part", "plain", "link", "link")])
        if os.environ.get("MD2GDOC_WRITER_TABLE"):
            print("\nshape | same | wrong | not modelled | refused alone by Google")
            for shape in sorted(set(same) | set(wrong), key=repr):
                print(f"{shape} | {same[shape]} | {wrong[shape]} | {other[shape]} | {refused[shape]}")

    def test_stage_4_s_shapes(self):
        """PT-066 plan step 6: of the 98 shapes stage 4 sent that SHAPES did not hold then, the 29 of the step's report
        matched in every measurement that sent them entered (`STAGE_4_PROVEN`), 27 as they were sent and 2 inserts
        whose characters INSERT_PUNCTUATION now holds, so their shape names fewer classes, one SHAPES held already;
        of the other 69 (`STAGE_4_UNSETTLED`) those the rule admits (`stage_rule`), 34, and no other."""
        import md2gdoc
        sent = {tuple(sh) for rec in live_items().values() if rec["stage"] == 4 for m in rec["measurements"].values()
                for _, shapes in m.get("shapes_not_proven_when_sent", []) for sh in shapes}
        self.assertEqual(sent, STAGE_4_PROVEN | STAGE_4_UNSETTLED)
        self.assertEqual((len(STAGE_4_PROVEN), len(STAGE_4_UNSETTLED)), (29, 69))
        self.assertFalse(STAGE_4_PROVEN & STAGE_4_UNSETTLED)
        admitted = {k for k in STAGE_4_UNSETTLED if stage_rule().get(k) == "admitted"}
        self.assertEqual(len(admitted), 34)
        for shape_ in STAGE_4_UNSETTLED:
            self.assertEqual(md2gdoc.proven(shape_), shape_ in admitted, shape_)
        self.assertEqual(sorted(STAGE_4_PROVEN - md2gdoc.SHAPES), [
            ("insertText", "\n\nw astral,punctuation", "para", "end", "plain", "edge", ""),  # AL-001 F29's `&` `\\`
            ("insertText", "w symbol", "para", "start", "edge", "edge", "")])  # EM-521 F01's `~`
        for k in (("insertText", "\n\nw astral", "para", "end", "plain", "edge", ""),
                  ("insertText", "w", "para", "start", "edge", "edge", "")):
            self.assertIn(k, md2gdoc.SHAPES)

    def test_the_rule_of_stages_4_to_6(self):
        """The rule a shape of stages 4 to 6 is admitted by (`stage_rule`), each clause by its count and a shape it
        keeps out: the delete Google refused (E1 CB-001 F12 in place) and shapes of batches refused for another
        request's range (B1 CB-001 F15 and F21, where Google dropped U+E907); those of the recipes the model did not
        take then (a nested list, a loose list, a quote by indent); those the model still gives otherwise in one
        measurement (B1 CB-028 F03; pilot 12's untick between two boxes until step 4 of the plan of 2026-12-15, which
        left that step out, `NOT_MD2GDOC_S`, the untick then proven by the record and stage 1); those of steps that
        left the file wrong alone (a list made numbered over items that share an id); and one by hand with no recipe.
        Every shape admitted is the writer's to send, no other is;
        every name of the rule's lists is a step the live run holds. Since the fourth live run (stage 7) the rule reads
        it too: the counts here stay those of stages 4 to 6 (`stage_rule(6)`), and SHAPES is held to the rule over all
        (`test_the_rule_of_stage_7`)."""
        import md2gdoc
        rule = stage_rule(6)
        self.assertEqual(dict(collections.Counter(rule.values())),
                         {"admitted": 136, "refused": 19, "model": 44, "differs": 8, "wrong": 5, "hand": 7})
        for shape_, clause in (
                (("deleteContentRange", "", "para", "paras", "edge", "mark", "plain"), "refused"),
                (("updateParagraphStyle", "normal", "para", "text", "edge", "empty", ""), "refused"),
                (("createParagraphBullets", "BULLET_DISC_CIRCLE_SQUARE", "para", "paras", "empty", "empty", ""),
                 "model"),
                (("updateParagraphStyle", "fields indentEnd,indentFirstLine,indentStart", "quote", "text", "empty",
                  "empty", ""), "model"),
                (("updateParagraphStyle", "normal", "code", "text", "empty", "code", ""), "differs"),
                (("createParagraphBullets", "NUMBERED_DECIMAL_ALPHA_ROMAN", "bullet", "paras", "empty", "empty", ""),
                 "wrong"),
                (("updateParagraphStyle", "normal", "bullet", "paras", "empty", "empty", ""), "hand"),
                # stage 6: the green at a paragraph's end, sent by md2gdoc (F3); a person's highlight, by hand (F2),
                # and a size beside an alignment the model does not take
                (("updateTextStyle", "foregroundColor on", "para", "part", "plain", "edge", "plain"), "admitted"),
                (("updateTextStyle", "backgroundColor on", "para", "part", "plain", "edge", "plain"), "hand"),
                (("updateTextStyle", "fontSize on", "para", "part", "edge", "plain", "plain"), "differs"),
                (("deleteContentRange", "whole table", "outside", "", "", "", ""), "admitted")):
            self.assertEqual(rule[shape_], clause, shape_)
        rule = stage_rule()
        for shape_, clause in rule.items():
            self.assertEqual(shape_ in md2gdoc.SHAPES, clause == "admitted", shape_)
            self.assertEqual(md2gdoc.proven_strictly(shape_), clause == "admitted", shape_)
            if clause != "admitted" and not md2gdoc.refused_by_rule(shape_):  # nor does the looser rule send one of
                # them in another place; but one G1's first syncs alone sent, whose key a shape of SHAPES holds, which
                # that rule then sends on that shape's evidence (`seen_otherwise`)
                self.assertNotIn(shape_, md2gdoc.SEEN_OTHERWISE)
                self.assertIn(md2gdoc.rule_key(shape_), {md2gdoc.rule_key(k) for k in md2gdoc.SHAPES}, shape_)
        self.assertEqual({k for k in RECIPE_SHAPES if rule.get(k) != "admitted"}, set())
        steps = [(s[0], s[1]) for s in self.live_steps]
        for names in (GDOC_NOT_THE_MODEL_S, LEFT_WRONG):
            for name in names:
                self.assertEqual(sum(_named_step(*s, {name}) for s in steps), 2, name)  # both runs
        self.assertTrue(all(any(_named_step(*s, {name}) for s in steps) for name in STEPS_BY_HAND))
        for shape_ in md2gdoc.SHAPES:  # a place named for each but the delete of a whole table
            if "outside" in shape_:
                self.assertEqual(shape_[:2], ("deleteContentRange", "whole table"))

    def test_the_rule_of_stage_7(self):
        """The fourth live run (stage 7, PT-066's plan of 2026-12-15, step 3), read by the rule since the build after
        it: of its 203 shapes no earlier stage decided, 170 admitted, G7's green taken off among them, sent by hand
        alone but a recipe's since (`_greens_mended`, RECIPE_SHAPES), J1 to J5's among them, md2gdoc as built with its
        guard on, L1's two, a paragraph a split makes and one made a heading, L3's task list of three items or more
        put back into its emptied box, and one more an earlier stage kept out as
        sent by hand alone, which md2gdoc's syncs now sent (H3);
        29 sent only by G1's first syncs, which left their files wrong (`model`, the gate's review of step 3), and H1's
        three boxes put in at a ticked box's start, by hand, the model of its day gave otherwise (`model`); H2's row
        under the header alone, a second header row (`wrong`); J4's spacing put on a cell by hand, and H1's `insertText
        '\\nw+'` at a box's end, sent by hand alone where G1's syncs left their files wrong, admitted by stage 8's K4
        (`hand`). Without the stage, none of them is in SHAPES."""
        import md2gdoc
        six, seven = stage_rule(6), stage_rule(7)
        new = {k: clause for k, clause in seven.items() if k not in six}
        self.assertEqual(dict(collections.Counter(new.values())), {"admitted": 170, "model": 30, "wrong": 1, "hand": 2})
        self.assertEqual({k for k, clause in seven.items() if k in six and six[k] != clause},
                         {("updateTextStyle", "foregroundColor on", "bullet", "text", "edge", "edge", "plain")})
        self.assertIn(("insertText", "w\nw\n", "box", "start", "edge", "plain", ""),
                      [k for k, c in new.items() if c == "model"])
        self.assertEqual([k for k, c in new.items() if c == "wrong"],
                         [("insertTableRow", "below", "header row", "", "", "edge", "bold,styled,tableHeader")])
        green_off = ("updateTextStyle", "foregroundColor off", "para", "part", "plain", "plain", "plain")
        self.assertIn(green_off, RECIPE_SHAPES)
        self.assertEqual(new[green_off], "admitted")
        later = {k for k, clause in seven.items() if clause == "admitted" and six.get(k) != "admitted"}
        self.assertEqual(len(later), 171)
        self.assertLessEqual(later, md2gdoc.SHAPES)
        _, steps6, _ = live_shared(6)
        same6, wrong6, _, _ = record_shapes(recorded()[1] + steps6)
        # not in SHAPES without the stage (the one F2 sent by hand comes in by the stage's rule alone)
        self.assertEqual({k for k, c in new.items() if c == "admitted"} & proven_shapes(same6, wrong6), set())

    def test_a_shape_needs_a_step_that_left_its_file_right(self):
        """`stage_rule` admits a shape only on a step that left its file right and is md2gdoc's, or by hand where a
        recipe sends that request: `insertText '\\nw+'` at a box's end, which G1's first syncs (left wrong) and H1 by
        hand sent, is kept out as sent by hand through stage 7, and admitted by the fifth live run's K4 sync 2,
        md2gdoc's own sync, both runs (PT-066 step 4)."""
        k = ("insertText", "\nw+", "box", "end", "plain", "edge", "")
        self.assertEqual(stage_rule(7)[k], "hand")
        self.assertEqual(stage_rule(8)[k], "admitted")

    def test_every_step_left_wrong_is_named(self):
        """Every step of stages 4 on whose closing check failed, or that ended nonzero after Google applied its batch,
        is in LEFT_WRONG, so no shape rests on it: G1's first syncs, three gdocs in both runs, were not until the gate's
        review of step 3 (29 shapes admitted on them alone)."""
        missed = []
        for name, rec in live_items().items():
            if rec["stage"] < 4:
                continue
            for mname, m in rec["measurements"].items():
                for run in m.get("runs", []):
                    for st in run.get("steps", []):
                        cmd = st.get("command") or {}
                        wrote = any(c.get("call") == "batch_update" and "error" not in c for c in cmd.get("sent") or [])
                        failed = str(st.get("closing_check") or "").startswith("failed")
                        if (failed or wrote and cmd.get("exit") not in (0, None)) and not _named_step(
                                f"live {name} {mname}", st["step"], LEFT_WRONG):
                            missed.append((mname[:40], st["step"]))
        self.assertEqual(missed, [])

    def test_seen_otherwise_blocks_no_clean_step(self):
        """The shapes kept out because every step that sent them left its file wrong, or had a gdoc the model did not
        give (`stage_rule`'s `wrong` and `model`, G1's first syncs among them), block no shape a clean step sent: one
        of the record or of stages 4 on, neither left wrong nor otherwise than the model, as Google gave it. Such a
        shape is in SHAPES, or not sent for a reason of its own (HELD_SHAPES), never by its likeness to those."""
        import md2gdoc
        kept = {k for k, c in stage_rule().items() if c in ("wrong", "model")} & md2gdoc.SEEN_OTHERWISE
        keys = {md2gdoc.rule_key(k) for k in kept}
        blocked = set()
        for st in self.steps + [x for x in self.live_steps if not _named_step(x[0], x[1], LEFT_WRONG |
                                                                                   GDOC_NOT_THE_MODEL_S)]:
            if outcome(st) != "same":
                continue
            for k in set(md2gdoc.request_shapes(st[2], st[4])) - HELD_SHAPES:
                if not md2gdoc.proven(k) and (k in kept or k not in md2gdoc.SEEN_OTHERWISE and
                                              md2gdoc.rule_key(k) in keys):  # (one seen otherwise itself aside)
                    blocked.add(k)
        self.assertEqual(blocked, set())

    def test_every_field_of_every_step(self):
        """What `shape` leaves out, field by field: every recorded and live step whose `documents.get` the model gives
        as Google did by `shape`, its paragraphs' every style field, each character's every text style field, its
        newline's and its bullet's. The same in 3,704 of 3,725, a colour, an underline, a font's weight, an indent, a
        list's spacing and a new table cell's defaults among them, which the block rewrite's test of the fields of
        untouched units rests on (tests/test_writer.py `Fields`). The 21: an insert's newline (its style, a code
        span's or a link's, CB-114, LK-001, EN-004 D03 and their kind, 11), a code block's paragraph made NORMAL_TEXT,
        whose explicit zero spaces Google drops (pilot 3, 4), a heading's newline when its bold is taken off (M3, 2)
        the strikethrough of an item whole (pilot 14, 2), and the bullets of items given a font by hand (F2, 2)."""
        def rows(get):
            doc, ids = Doc.of(get), {}
            return [([(u, _style(ts)) for u, ts, _ in p.atoms], {k: v for k, v in p.style.items() if k != "headingId"},
                     p.bullet and (ids.setdefault(p.bullet[0], len(ids)), *p.bullet[1:])) for p in doc.paras()]
        got = collections.Counter()
        for st in self.steps + self.live_steps:
            o = outcome(st)
            if o != "same" and not o.startswith("export differs"):
                continue
            d = Doc.of(st[2], st[3])
            d.apply(st[4])
            got[rows(d.get()) == rows(st[5])] += 1
        self.assertEqual(dict(got), {True: 3910, False: 21})  # the fourth live run's 126 steps among them since, the
        # fifth's 22, and the sixth's 58

    def test_the_content_of_an_insert_is_proven_by_class(self):
        """An insert's shape names each class of character it holds beyond ASCII letters and digits, single spaces,
        newlines and the punctuation the record's inserts hold (md2gdoc.INSERT_PUNCTUATION, derived here again), so
        SHAPES proves its content as well as its context. Of the classes, the record's inserts hold a line break
        (U+000B) alone: a tab, a non-breaking space, two spaces, a letter or digit beyond ASCII, a combining mark, a
        format or control character, a character beyond U+FFFF, and any other punctuation or symbol (a comma, an
        apostrophe) are in no recorded insert, so no shape of SHAPES holds them and the writer sends none
        (b2-live.txt, D1). The live run's D1 (c) and (d) put each class in a paragraph, at a paragraph's and an item's
        end, as a new paragraph and as a new item, and its D1 (b) a tab, a non-breaking space and two spaces at a
        paragraph's end, and the model gave each as Google did: SHAPES now holds those classes in those places, and
        INSERT_PUNCTUATION the marks they held. A control character is in none."""
        import md2gdoc
        self.assertEqual(md2gdoc.INSERT_PUNCTUATION, insert_punctuation(self.steps, self.live_steps))
        self.assertEqual(insert_punctuation(self.steps), frozenset("#*+-.=>[]_`"))
        named = {c for k in md2gdoc.SHAPES if k[0] == "insertText" and " " in k[1] for c in k[1].split(" ", 1)[1]
                 .split(",")}
        self.assertEqual(named, self.NAMED)
        self.assertEqual([md2gdoc._insert_text(t) for t in ("Alpha beta.", "a\tb", "a\u00a0b", "a  b", "caf\u00e9",
                                                            "e\u0301", "\U0001F600", "a\u200db", "x\x01", "a, b",
                                                            "a \u00b0 b", "\n\na\u2003b")],
                         ["w", "w tab", "w nbsp", "w spaces", "w letter", "w mark", "w astral", "w format",
                          "w control", "w", "w symbol", "\n\nw space"])

    def test_a_surrogate_pair_is_never_cut(self):
        """Google's reference of DeleteContentRangeRequest: "Deleting one code unit of a surrogate pair" is a 400.
        An insert inside a pair is in neither the reference nor the record: not modelled."""
        doc = Doc.parse("Smile \U0001F600 alpha.\n")
        at = 1 + len("Smile ")
        with self.assertRaises(Refused):
            doc.apply([{"deleteContentRange": {"range": {"startIndex": at + 1, "endIndex": at + 2}}}])
        with self.assertRaises(Refused):
            doc.apply([{"deleteContentRange": {"range": {"startIndex": at, "endIndex": at + 1}}}])
        with self.assertRaises(Unknown):
            doc.apply([{"insertText": {"location": {"index": at + 1}, "text": "x"}}])
        doc.apply([{"deleteContentRange": {"range": {"startIndex": at, "endIndex": at + 2}}},
                   {"insertText": {"location": {"index": at}, "text": "\U0001F601"}}])
        self.assertEqual(doc.export(), "Smile \U0001F601 alpha.")

    def test_the_export_of_every_recorded_doc(self):
        got = collections.Counter()
        for cid, where, get, export in self.docs:
            if "inlineObjects" in get:
                got["image"] += 1
            else:
                got["same" if Doc.of(get, export).export() == export else "other"] += 1
        self.assertEqual(dict(got), self.EXPORT)

    def test_every_recorded_request_list(self):
        got = collections.Counter(outcome(s) for s in self.steps)
        self.assertEqual(dict(got), self.STEPS)

    def test_every_recorded_refusal(self):
        got = collections.Counter()
        for cid, eid, gb, xb, reqs in self.refused:
            if not {k for r in reqs for k in r} <= set(KINDS):
                got["a request kind the model does not take"] += 1
                continue
            try:
                Doc.of(gb, xb).apply(reqs)
                got["applied"] += 1
            except Refused:
                got["refused"] += 1
            except Unknown:
                got["not modelled"] += 1
        self.assertEqual(dict(got), self.REFUSED)

    def test_the_writer_s_kinds_are_proven(self):
        """Every request kind the writer sends has steps the model gives the same as Google, and no request list of
        those kinds alone on a Doc with no image differs in its `documents.get` beyond the cases named here."""
        import md2gdoc
        same = collections.Counter()
        for s in self.steps:
            if outcome(s) == "same":
                same.update({k for r in s[4] for k in r})
        for kind in md2gdoc.WRITER_KINDS:
            self.assertIn(kind, KINDS)
            self.assertGreater(same[kind], 0, kind)


class KnownGapQuoteBesideList(unittest.TestCase):
    """Google's import of a quote beside a list gives the empty paragraph between them the quote's indent, and its
    export writes that paragraph as a quote's line, `> ` after the quote (its last line hard-broken) or `>   ` before
    it: the live run's M4, three of the fuzz's generated files, both runs. The model's import gives the same
    paragraphs, styles and lists (`shape`, which holds no indent but a quote's), and its export no such line, so the
    fuzz's Docs of such files export otherwise than Google's; live, the writer's closing check passed on each, the
    reading the same. Not one rule of the export the record shows, so the model stays as it is; pinned so that a
    change shows."""

    def test_a_quote_beside_a_list(self):
        differ = []
        for name, m in live_items()["M4"]["measurements"].items():
            for run in m["runs"]:
                google = text_of(run["before"]["export"])
                d = Doc.parse(text_of(m["input"]), exact=False)
                self.assertEqual(shape(d.get()), shape(run["before"]["documents.get"]), name)
                if d.export() != google:
                    differ.append(name)
                    self.assertRegex(google, r"(?m)^>\s*$")
                    self.assertTrue(reads_as(d.export(), google), name)
                    self.assertTrue(all(s.get("closing_check") in ("passed", "not run: no requests sent")
                                        for s in run["steps"] if s["kind"] == "sync"), name)
        self.assertEqual(sorted(set(differ)), ["M4 a unit deleted, file 1", "M4 an item nested, file 1",
                                               "M4 words in a paragraph, heading, item or cell, file 1"])
        self.assertEqual(len(differ), 6)


def _three_paragraphs(texts=("Alpha one", "Beta two", "Gamma three")) -> Doc:
    """A Doc of `Before.` and three paragraphs after it, side by side, made by requests the record proves."""
    doc = Doc.parse("Before.\n")
    doc.apply([{"insertText": {"location": {"index": 8}, "text": "\n" + "\n".join(texts)}}])
    return doc


def _bullets(doc: Doc, preset: str) -> None:
    """`createParagraphBullets` over every paragraph after the first."""
    doc.apply([{"createParagraphBullets": {"range": {"startIndex": 9, "endIndex": doc.located()[1] - 1},
                                           "bulletPreset": preset}}])


def _table(doc: Doc, n: int = 0) -> tuple:
    """The `n`th table of a Doc's `documents.get`: its start index and each cell's first index, row by row."""
    el = [x for x in doc.get()["body"]["content"] if "table" in x][n]
    return el["startIndex"], [[c["content"][0]["startIndex"] for c in r["tableCells"]]
                              for r in el["table"]["tableRows"]]


class TableRequests(unittest.TestCase):
    """PT-066 step 4's plan step 3: the table requests. Each recorded one the model gives as Google did, and each the
    record does not hold, on a made-up case, marked "API reference, not measured"."""

    TABLE_KINDS = {"insertTable", "insertTableRow", "insertTableColumn", "deleteTableRow", "deleteTableColumn"}

    @classmethod
    def setUpClass(cls):
        _, cls.steps, _ = recorded()
        _, cls.live_steps, _ = live_shared()

    def test_every_recorded_table_request(self):
        """The record's raw layer: D36 a row below (TB-558), D37 a row deleted (TB-001, TB-558), D38 a column right
        (TB-001, TB-558), D39 a table of two rows and two columns put at the body's end (22 cases); and the live run's
        W5, both runs, a row added and filled, a column added and filled, the last column deleted, the first body row
        deleted, on TB-001 and on a table of three columns; and E2's table made and filled, both runs: each
        the same `documents.get` and export but two, a Doc
        with an image (IM-001) and one the exporter gives short as it gives the recorded Doc after (FN-001)."""
        got, other = collections.Counter(), {}
        for where, s in [("record", s) for s in self.steps] + [("live", s) for s in self.live_steps]:
            kinds = {k for r in s[4] for k in r} & self.TABLE_KINDS
            if not kinds:
                continue
            o = outcome(s)
            if o == "same":
                got.update((where, k) for k in kinds)
            else:
                other[(s[0], s[1])] = o
        self.assertEqual(dict(got), {("record", "insertTable"): 20, ("record", "insertTableRow"): 2,
                                     ("record", "deleteTableRow"): 2, ("record", "insertTableColumn"): 2,
                                     ("live", "insertTable"): 8,  # the fourth live run's G4, H2 and H3: a table
                                     # made, rows put in under the header, last and beside styled rows, rows deleted;
                                     # the sixth's N1a, a table right above the footer's heading label
                                     ("live", "insertTableRow"): 30, ("live", "insertTableColumn"): 4,  # and J2
                                     ("live", "deleteTableColumn"): 4, ("live", "deleteTableRow"): 6})
        self.assertEqual(other, {
            ("IM-001", "D39"): "an image in the Doc",
            ("FN-001", "D39"): "export differs, as the export of the recorded Doc does: insertTable"})

    def test_a_delete_that_takes_a_whole_table(self):
        """TB-001 and TB-558 raw D44: every index of the body but its last newline deleted, a table among them; the
        Doc after is one empty paragraph, as Google gave it."""
        hits = [s for s in self.steps if s[1] == "D44" and s[0] in ("TB-001", "TB-558")]
        self.assertEqual(len(hits), 2)
        for s in hits:
            self.assertEqual(outcome(s), "same", s[0])

    def test_a_delete_across_part_of_a_table_is_not_modelled(self):
        """A range from a paragraph into a table, or from a cell out of it: not in the record, not modelled. Such a
        range from the body's start reads as the same request shape as D44's whole-table delete, so its `Unknown`
        is what keeps it out of SHAPES' proof (a step the model does not take is `other`)."""
        doc = Doc.parse("Para one.\n\n| a | b |\n| --- | --- |\n| c | d |\n\nPara two.\n", exact=False)
        start, cells = _table(doc)
        with self.assertRaises(Unknown):
            doc.apply([{"deleteContentRange": {"range": {"startIndex": 2, "endIndex": cells[0][0] + 1}}}])
        for end in (start + 1, cells[1][1] + 1, start + len(doc.body[2]) - 1):
            with self.assertRaises(Unknown, msg=end):
                doc.apply([{"deleteContentRange": {"range": {"startIndex": 1, "endIndex": end}}}])
        with self.assertRaises(Unknown):
            doc.apply([{"deleteContentRange": {"range": {"startIndex": cells[1][1],
                                                         "endIndex": doc.located()[1] - 2}}}])
        doc.apply([{"deleteContentRange": {"range": {"startIndex": cells[1][0], "endIndex": cells[1][0] + 1}}}])
        self.assertEqual(doc.export(), "Para one.\n\n| a | b |\n| :---- | :---- |\n|  | d |\n\nPara two.")

    def test_a_new_table_filled(self):
        """API reference, not measured: a table put at a paragraph's end and its cells filled in one batch, the last
        cell first, as W5 fills a new row; each word in a new cell of no style."""
        doc = Doc.parse("Para one.\n")
        doc.apply([{"insertTable": {"rows": 2, "columns": 2, "location": {"index": 10}}}])
        start, cells = _table(doc)
        self.assertEqual(start, 11)  # one index after the location: the newline put in before it (the reference)
        words = ["Name", "Value", "alpha", "one"]
        doc.apply([{"insertText": {"location": {"index": i}, "text": w}}
                   for i, w in reversed(list(zip([i for row in cells for i in row], words)))])
        self.assertEqual(doc.export(), "Para one.\n\n| Name | Value |\n| :---- | :---- |\n| alpha | one |\n\n")

    def test_a_new_table_inside_a_paragraph(self):
        """API reference, not measured: a table put inside a paragraph's words splits the paragraph there."""
        doc = Doc.parse("Alpha beta.\n")
        doc.apply([{"insertTable": {"rows": 1, "columns": 1, "location": {"index": 7}}}])
        self.assertEqual([getattr(el, "text", "table") for el in doc.body], ["Alpha \n", "table", "beta.\n"])
        for body in ({"rows": 1, "columns": 1, "endOfSegmentLocation": {}},):
            with self.assertRaises(Unknown):
                doc.apply([{"insertTable": body}])
        with self.assertRaises(Refused):
            doc.apply([{"insertTable": {"rows": 0, "columns": 1, "location": {"index": 1}}}])

    def test_a_row_above_and_a_column_left(self):
        """API reference, not measured: `insertBelow` and `insertRight` false put the new row above and the new
        column left of the cell named; a new column's cell in the first row takes that row's bold, as W5's did."""
        doc = Doc.parse("Para one.\n\n| Name | Value |\n| --- | --- |\n| alpha | one |\n\nPara two.\n",
                        exact=False)
        start, _ = _table(doc)
        doc.apply([{"insertTableRow": {"tableCellLocation": {"tableStartLocation": {"index": start}, "rowIndex": 1,
                                                             "columnIndex": 0}, "insertBelow": False}}])
        doc.apply([{"insertTableColumn": {"tableCellLocation": {"tableStartLocation": {"index": start}, "rowIndex": 0,
                                                                "columnIndex": 0}, "insertRight": False}}])
        _, cells = _table(doc)
        self.assertEqual(len(cells), 3)
        doc.apply([{"insertText": {"location": {"index": cells[0][0]}, "text": "Key"}}])
        self.assertEqual(json.loads(doc.body[2].rows[0][0][0].atoms[0][1]), {"bold": True})
        self.assertEqual(doc.export(), "Para one.\n\n| Key | Name | Value |\n| :---- | :---- | :---- |\n|  |  |  |\n"
                                       "|  | alpha | one |\n\nPara two.")
        self.assertEqual(doc.get()["body"]["content"][3]["table"]["columns"], 3)

    def test_the_last_row_or_column_deleted_takes_the_table(self):
        """API reference, not measured: "If no rows remain, the whole table is deleted"; the same of columns."""
        for kind in ("deleteTableRow", "deleteTableColumn"):
            doc = Doc.parse("Para one.\n\n| Name |\n| --- |\n\nPara two.\n", exact=False)
            start, _ = _table(doc)
            doc.apply([{kind: {"tableCellLocation": {"tableStartLocation": {"index": start}, "rowIndex": 0,
                                                     "columnIndex": 0}}}])
            self.assertFalse([el for el in doc.body if isinstance(el, Table)], kind)
            self.assertEqual(doc.export(), "Para one.\n\nPara two.", kind)

    def test_a_cell_named_wrong_is_refused_and_the_batch_undone(self):
        """No table at the index, or a cell outside it: refused, and the batch's requests before it undone, the
        table's own properties too."""
        doc = Doc.parse("Para one.\n\n| a | b |\n| --- | --- |\n| c | d |\n\nPara two.\n", exact=False)
        start, _ = _table(doc)
        before = doc.get()
        for loc in ({"index": start + 1}, {"index": start, "rowIndex": 2}, {"index": start, "columnIndex": 5}):
            cell = {"tableStartLocation": {"index": loc["index"]}, "rowIndex": loc.get("rowIndex", 0),
                    "columnIndex": loc.get("columnIndex", 0)}
            with self.assertRaises(Refused):
                doc.apply([{"insertTableColumn": {"tableCellLocation": {"tableStartLocation": {"index": start},
                                                                        "rowIndex": 0, "columnIndex": 1},
                                                  "insertRight": True}},
                           {"deleteTableRow": {"tableCellLocation": cell}}])
            self.assertEqual(doc.get(), {**before, "revisionId": doc.get()["revisionId"]})


class NumberedPresets(unittest.TestCase):
    """PT-066 step 4's plan step 3: the numbered presets of `createParagraphBullets`. API reference, not measured: no
    recorded or live batch sends one. Their lists held to Google's import of a numbered list, which the record has."""

    def test_the_preset_s_levels_are_google_s_import_s(self):
        """NUMBERED_DECIMAL_ALPHA_ROMAN gives the levels Google's import gives a `1.` list (CB-019 raw import), and
        NUMBERED_DECIMAL_ALPHA_ROMAN_PARENS those it gives a `1)` list (LI-006 raw import), all nine levels: levels
        3 to 5 `(%3)` and 6 to 8 `%6.` are the import's, which the reference does not name for the preset."""
        import test_roundtrip as T
        for case, preset, depth in (("CB-019", "NUMBERED_DECIMAL_ALPHA_ROMAN", 9),
                                    ("LI-006", "NUMBERED_DECIMAL_ALPHA_ROMAN_PARENS", 9)):
            get = get_of(T.RECORDS[case]["raw"]["observed"]["import"]["documents.get"])
            google = next(lst for lst in get["lists"].values()
                          if lst["listProperties"]["nestingLevels"][0].get("glyphType") == "DECIMAL")
            doc = _three_paragraphs()
            _bullets(doc, preset)
            ours = next(iter(doc.lists.values()))
            keys = ("glyphType", "glyphFormat", "startNumber")
            self.assertEqual([{k: lv.get(k) for k in keys} for lv in ours["listProperties"]["nestingLevels"][:depth]],
                             [{k: lv.get(k) for k in keys} for lv in google["listProperties"]["nestingLevels"][:depth]],
                             case)

    def test_a_numbered_list_made_and_exported(self):
        """The export of the two presets whose glyph types the record's exports show: numbers, by `.` or `)`."""
        for preset, mark in (("NUMBERED_DECIMAL_ALPHA_ROMAN", "."), ("NUMBERED_DECIMAL_ALPHA_ROMAN_PARENS", ")")):
            doc = _three_paragraphs()
            _bullets(doc, preset)
            self.assertEqual([doc.kind_of(p) for p in doc.paras()], ["para", "ordered", "ordered", "ordered"])
            self.assertEqual(doc.export(), f"Before.\n\n1{mark} Alpha one  \n2{mark} Beta two  \n3{mark} Gamma three")

    def test_a_glyph_no_export_shows_is_not_modelled(self):
        """Each other preset is made as the reference names its levels; its export, which no record shows, raises
        Unknown, so that no test rests on it: NUMBERED_DECIMAL_NESTED's at a nested level, `%0.%1.`, the others' at
        any. The second item is put at level 1 in the model's own state, since no request the model takes nests it."""
        for preset, first in (("NUMBERED_DECIMAL_NESTED", ("DECIMAL", "%0.")),
                              ("NUMBERED_UPPERALPHA_ALPHA_ROMAN", ("UPPER_ALPHA", "%0.")),
                              ("NUMBERED_UPPERROMAN_UPPERALPHA_DECIMAL", ("UPPER_ROMAN", "%0.")),
                              ("NUMBERED_ZERODECIMAL_ALPHA_ROMAN", ("ZERO_DECIMAL", "%0."))):
            doc = _three_paragraphs()
            _bullets(doc, preset)
            second = list(doc.paras())[2]
            second.bullet = (second.bullet[0], 1, second.bullet[2])
            levels = next(iter(doc.lists.values()))["listProperties"]["nestingLevels"]
            self.assertEqual((levels[0]["glyphType"], levels[0]["glyphFormat"]), first, preset)
            if preset == "NUMBERED_DECIMAL_NESTED":
                self.assertEqual(levels[2]["glyphFormat"], "%0.%1.%2.")
            with self.assertRaises(Unknown):
                doc.export()
        with self.assertRaises(Unknown):
            _bullets(_three_paragraphs(), "NUMBERED_NO_SUCH_PRESET")


class LeadingTabs(unittest.TestCase):
    """PT-066 step 4's plan step 3: leading tabs in `createParagraphBullets`, only as the live run's W3 measured them,
    one paragraph in the range with one tab: on an item already of a list it stays text and the level stays; on a
    paragraph with no bullet it is removed and the item is at level 0 of a new list. Plan step 6, as B5 measured them:
    one paragraph with no bullet behind two tabs, level 0; several paragraphs with no bullet, each at its count of tabs
    as its level. Any other leading tabs are not modelled (`Unknown`), so no test or proof rests on a level the
    reference names and no run measured."""

    def test_w3_s_ten_steps(self):
        """W3's five measurements with a tab, both runs: the same `documents.get` and export."""
        _, live_steps, _ = live_shared()
        tabbed = [s for s in live_steps if s[0].startswith("live W3 ") and
                  any("\t" in r.get("insertText", {}).get("text", "") for r in s[4])]
        self.assertEqual(len(tabbed), 10)
        for s in tabbed:
            self.assertEqual(outcome(s), "same", s[0])

    def test_a_tab_on_an_item_stays_text(self):
        """W3 (leading tabs, an item nested and a new item): the bullets made over the one item with a tab, the tab is
        the item's text and its level is kept; the preset is every item's of its list (pilot 14)."""
        doc = _three_paragraphs()
        _bullets(doc, "BULLET_DISC_CIRCLE_SQUARE")
        doc.apply([{"insertText": {"location": {"index": 19}, "text": "\t"}},
                   {"createParagraphBullets": {"range": {"startIndex": 19, "endIndex": 29},
                                               "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE"}}])
        self.assertEqual([(p.text, p.bullet and p.bullet[1]) for p in doc.paras()][1:],
                         [("Alpha one\n", 0), ("\tBeta two\n", 0), ("Gamma three\n", 0)])

    def test_one_tab_on_a_paragraph_with_no_bullet_is_removed(self):
        """W3 (the pair: an item nested, a new item, an untick): one tab on a paragraph with no bullet is removed and
        the item is at level 0 of a new list, as on Google, not at level 1."""
        doc = _three_paragraphs(("Alpha one", "\tBeta two", "Gamma three"))
        doc.apply([{"createParagraphBullets": {"range": {"startIndex": 19, "endIndex": 28},
                                               "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE"}}])
        self.assertEqual([(p.text, p.bullet and p.bullet[1]) for p in doc.paras()][1:],
                         [("Alpha one\n", None), ("Beta two\n", 0), ("Gamma three\n", None)])
        self.assertEqual(doc.export(), "Before.  \nAlpha one\n\n* Beta two\n\nGamma three")

    def test_b5_s_four_steps(self):
        """B5's two measurements, both runs: the same `documents.get` and export."""
        _, live_steps, _ = live_shared()
        b5 = [s for s in live_steps if s[0].startswith("live B5 ")]
        self.assertEqual(len(b5), 4)
        for s in b5:
            self.assertEqual(outcome(s), "same", s[0])

    def test_tabs_as_levels_over_several_paragraphs(self):
        """B5 (requests by hand, both runs): four new paragraphs behind 0, 1, 2 and 1 tabs, made items by one
        `createParagraphBullets`, are one list at levels 0, 1, 2 and 1, the tabs gone, each indented as its level."""
        doc = Doc.parse("Before.\n")
        doc.apply([{"insertText": {"location": {"index": 8}, "text": "\n\nDelta one\n\tDelta two\n\t\tDelta three\n"
                                                                     "\tDelta four"}},
                   {"createParagraphBullets": {"range": {"startIndex": 10, "endIndex": 56},
                                               "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE"}}])
        got = [(p.text, p.bullet and p.bullet[1], p.style.get("indentStart", {}).get("magnitude"))
               for p in doc.paras()][2:]
        self.assertEqual(got, [("Delta one\n", 0, 36), ("Delta two\n", 1, 72), ("Delta three\n", 2, 108),
                               ("Delta four\n", 1, 72)])
        self.assertEqual(len({p.bullet[0] for p in doc.paras() if p.bullet}), 1)
        self.assertEqual(doc.export(), "Before.\n\n* Delta one  \n  * Delta two  \n    * Delta three  \n  * Delta four")

    def test_two_tabs_on_one_paragraph_with_no_bullet(self):
        """B5 (both runs): one new paragraph behind two tabs alone is at level 0, the tabs gone, indented as level 2
        is."""
        doc = Doc.parse("Before.\n")
        doc.apply([{"insertText": {"location": {"index": 8}, "text": "\n\n\t\tDelta deep"}},
                   {"createParagraphBullets": {"range": {"startIndex": 10, "endIndex": 23},
                                               "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE"}}])
        p = list(doc.paras())[-1]
        self.assertEqual((p.text, p.bullet[1], p.style["indentStart"]["magnitude"]), ("Delta deep\n", 0, 108))
        self.assertEqual(doc.export(), "Before.\n\n* Delta deep")

    def test_other_leading_tabs_are_not_modelled(self):
        """Not measured, so `Unknown`, the batch undone: two tabs on a paragraph beside others, or on an item; a
        paragraph with a tab first beside others; an item with a tab beside a paragraph with no bullet; paragraphs
        with no bullet each with one tab; the numbered presets, the box's and another bullet preset than B5's; three
        tabs on a paragraph alone or beside others."""
        for texts, preset, item_tabs in ((("Alpha one", "\t\tBeta two", "Gamma three"), "BULLET_DISC_CIRCLE_SQUARE",
                                          ""),
                                         (("Alpha one", "\tBeta two", "\t\t\tGamma three"),
                                          "BULLET_DISC_CIRCLE_SQUARE", ""),
                                         (("Alpha one", "\tBeta two", "\t\tGamma three"), "BULLET_ARROW_DIAMOND_DISC",
                                          ""),
                                         (("Alpha one", "\tBeta two", "\t\tGamma three"),
                                          "NUMBERED_DECIMAL_ALPHA_ROMAN", ""),
                                         (("\tAlpha one", "\tBeta two", "Gamma three"), "BULLET_CHECKBOX", ""),
                                         (("\tAlpha one", "\tBeta two", "\tGamma three"),
                                          "BULLET_DISC_CIRCLE_SQUARE", ""),
                                         (("Alpha one", "Beta two", "Gamma three"), "BULLET_DISC_CIRCLE_SQUARE",
                                          "\t\t"),
                                         (("Alpha one", "\tBeta two", "Gamma three"), "BULLET_DISC_CIRCLE_SQUARE",
                                          "\t")):
            doc = _three_paragraphs(texts)
            if item_tabs:  # the first paragraph made an item by the preset alone, then its tabs put first in it
                doc.apply([{"createParagraphBullets": {"range": {"startIndex": 9, "endIndex": 10},
                                                       "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE"}},
                           {"insertText": {"location": {"index": 9}, "text": item_tabs}}])
            before = doc.get()
            with self.assertRaises(Unknown, msg=texts):
                _bullets(doc, preset)
            self.assertEqual(doc.get(), {**before, "revisionId": doc.get()["revisionId"]})
        doc = _three_paragraphs(("Alpha one", "\t\t\tBeta two", "Gamma three"))
        with self.assertRaises(Unknown):
            doc.apply([{"createParagraphBullets": {"range": {"startIndex": 19, "endIndex": 30},
                                                   "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE"}}])


class StageFive(unittest.TestCase):
    """PT-066 plan step 6's remainder: the model's errors the second live run found, each fixed to Google's answer by a
    rule every recorded case gives, held on the recorded steps by `Proof` and here on a made-up case of the same
    rule."""

    def test_a_run_of_equals_signs(self):
        """E1 HD-002 F05, TX-583, TX-586 and every other recorded export: the first `=` of a run at a line's start or
        after white space escaped, no other."""
        for text, want in (("====", "\\===="), ("a == b", "a \\== b"), ("==m== x", "\\==m== x"), ("a=b", "a=b")):
            self.assertEqual(_escape(text, True), want)

    def test_the_break_before_a_code_block_or_a_table(self):
        """E1 CB-001 F12 in place: a delete that takes the break right before a code block's mark is refused; before a
        table by the reference, not measured; a table and the empty paragraph after it go (E2 `table deleted`)."""
        doc = Doc.parse("Para one.\n\n```\nx = 1\n```\n\nPara two.\n", exact=False)
        with self.assertRaises(Refused):
            doc.apply([{"deleteContentRange": {"range": {"startIndex": 1, "endIndex": 12}}}])
        doc = Doc.parse("Para one.\n\n| a |\n| --- |\n\nPara two.\n", exact=False)
        start = _table(doc)[0]
        with self.assertRaises(Refused):
            doc.apply([{"deleteContentRange": {"range": {"startIndex": 1, "endIndex": start}}}])
        doc.apply([{"deleteContentRange": {"range": {"startIndex": start, "endIndex": start + len(doc.body[2]) + 1}}}])
        self.assertEqual(doc.export(), "Para one.\n\nPara two.")

    def test_the_lists_an_import_gives_one_id(self):
        """A list has the id of the list before it where its character is the same, whatever stands between them; one
        of another character, or a numbered one that starts again, its own (every recorded import): so bullets made
        over one `-` list change every one (E2 `numbered`)."""
        def ids(text):
            seen: dict = {}
            return [seen.setdefault(p.bullet[0], len(seen)) for p in Doc.parse(text, exact=False).paras() if p.bullet]
        self.assertEqual(ids("- a\n\nP.\n\n- b\n\n# H\n\n- c\n"), [0, 0, 0])
        self.assertEqual(ids("- a\n\nP.\n\n* b\n\nQ.\n\n- c\n"), [0, 1, 2])
        self.assertEqual(ids("1. a\n\nP.\n\n2. b\n\nQ.\n\n1. c\n"), [0, 0, 1])
        self.assertEqual(ids("- a\n- [ ] b\n\nP.\n\n- [ ] c\n"), [0, 1, 1])
        doc = Doc.parse("- a\n\nP.\n\n- b\n", exact=False)
        doc.apply([{"createParagraphBullets": {"range": {"startIndex": 1, "endIndex": 3},
                                               "bulletPreset": "NUMBERED_DECIMAL_ALPHA_ROMAN"}}])
        self.assertEqual(doc.export(), "1. a\n\nP.\n\n2. b")

    def test_tabs_side_by_side_and_two_levels_back(self):
        """E2 `nested`: 0, 1, 2, 2 and 0 tabs are those levels."""
        doc = _three_paragraphs(("Alpha", "\tBeta", "\t\tGamma", "\t\tZeta", "Delta"))
        _bullets(doc, "BULLET_DISC_CIRCLE_SQUARE")
        self.assertEqual([p.bullet[1] for p in doc.paras() if p.bullet], [0, 1, 2, 2, 0])

    def test_an_indent_and_a_header_row_set(self):
        """E2 `quotes`: three indents of 30 PT make a paragraph a quote; a header row pinned changes no export."""
        doc = Doc.parse("Para one.\n\n| a |\n| --- |\n\nPara two.\n", exact=False)
        before, start = doc.export(), _table(doc)[0]
        doc.apply([{"pinTableHeaderRows": {"tableStartLocation": {"index": start}, "pinnedHeaderRowsCount": 1}}])
        self.assertEqual(doc.export(), before)
        self.assertEqual(doc.get()["body"]["content"][3]["table"]["tableRows"][0]["tableRowStyle"],
                         {"tableHeader": True})
        pt = {"magnitude": 30, "unit": "PT"}
        doc.apply([{"updateParagraphStyle": {"range": {"startIndex": 1, "endIndex": 11}, "paragraphStyle": {
            "indentStart": pt, "indentFirstLine": pt, "indentEnd": pt},
            "fields": "indentEnd,indentFirstLine,indentStart"}}])
        self.assertTrue(doc.export().startswith("> Para one."))

    def test_a_link_s_colour_and_underline(self):
        """A link put on takes Google's blue and an underline, over a colour the words had; taken off, both go (D27,
        W11); an import's code span is green."""
        doc = Doc.parse("A `code` word.\n")
        self.assertEqual(_style(doc.body[0].atoms[2][1])["foregroundColor"], CODE_GREEN)
        link = {"range": {"startIndex": 3, "endIndex": 7}, "fields": "link"}
        doc.apply([{"updateTextStyle": {**link, "textStyle": {"link": {"url": "https://example.com/"}}}}])
        ts = _style(doc.body[0].atoms[2][1])
        self.assertEqual((ts["foregroundColor"], ts["underline"]), (LINK_BLUE, True))
        doc.apply([{"updateTextStyle": {**link, "textStyle": {}}}])
        self.assertEqual(sorted(_style(doc.body[0].atoms[2][1])), ["weightedFontFamily"])


class StageSeven(unittest.TestCase):
    """PT-066, the plan of 2026-12-15, step 3: the model's errors the fourth live run found (stage 7), each fixed to
    Google's answer by the rule every export of the record and the live run gives, held on the run's steps here."""

    @classmethod
    def setUpClass(cls):
        import live  # noqa: PLC0415 - tests/roundtrip on the path
        cls.live = live
        cls.items = {k: live.load_item(k) for k in ("G1", "G5", "H1", "H3", "H4")}

    def steps(self, item: str, name: str | None = None):
        import pilot  # noqa: PLC0415
        for mname, m in self.items[item]["measurements"].items():
            if name is None or mname.startswith(name):
                for run in m["runs"]:
                    for step, before, _ in pilot.states(run):
                        if self.live.batch_of(step):
                            yield mname, step, before

    def test_the_export_s_escapes(self):
        """G1's and H3's syncs, both runs: Google's export escapes a `-` after a space before a space, a `-` or a `>`
        (`docs \\- how`, `md \\-\\> pandoc`), a `+` after a space before a space or a `+`, and a `)` after digits
        that stand as a word (`exit 2\\)`), and leaves bare the digits after an ASCII letter or digit and a `-`
        (`PT-007.`, `(PT-034)`); a span's edge counts, `[a](u) \\- b`. Each of these steps' exports is the model's
        whole; before the fix, 174 places in them differed by a backslash alone."""
        for text, want in (("a - b", "a \\- b"), ("md -> pandoc", "md \\-\\> pandoc"), ("a --- b", "a \\--- b"),
                           ("a -b", "a -b"), ("a + b", "a \\+ b"), ("a ++ b", "a \\++ b"), ("a+b", "a+b"),
                           ("exit 2) the", "exit 2\\) the"), ("(PT-034) x", "(PT-034) x"), ("(R6) to", "(R6) to"),
                           ("is PT-007.", "is PT-007."), ("PD-002. Next", "PD-002. Next"), ("x-01.", "x-01."),
                           ("year 2019. A", "year 2019\\. A"), ("rules 1) x", "rules 1\\) x")):
            self.assertEqual(_escape(text, False), want, text)
        self.assertEqual(_escape("- b", False, " "), "\\- b")  # a run after a space of its own
        self.assertEqual(_escape("+", False, " ", " "), "\\+")
        for item in ("G1", "H3"):
            for name, step, before in self.steps(item):
                d = Doc.of(before["documents.get"], before["export"]["text"])
                d.apply(self.live.batch_of(step))
                self.assertEqual(d.export(), step["after"]["export"]["text"], f"{name} {step['step']}")

    def test_g1_s_first_syncs_field_for_field(self):
        """G1's syncs 1, both runs, whose gdocs the model of the run's day gave otherwise (a new row's look, the
        ticks of a box split in three): the model now gives Google's gdoc field for field and its export, the
        condition on which their shapes are admitted (PT-066's brief for step 3; not listed in
        GDOC_NOT_THE_MODEL_S)."""
        seen = 0
        for name, step, before in self.steps("G1"):
            self.assertEqual(self.live.model_fields(before, step), [], f"{name} {step['step']}")
            seen += 1
        self.assertEqual(seen, 6)

    def test_a_box_split_at_its_start(self):
        """H1 `new boxes`, both runs: `Inew one\\nInew two\\n` put in at a ticked box's start leaves `Inew one`
        open and `Inew two` and the box ticked: at the start every piece but the first keeps the tick (one newline,
        pilot 12, the same); after the start every piece but the last (G1, H1 `Gnew`, `Hnew`)."""
        for name, step, before in self.steps("H1", "H1 a new box"):
            if step["step"] == "new boxes":
                self.assertEqual(self.live.model_fields(before, step), [], name)
        doc = Doc.parse("Para.\n\n- [x] one\n- [ ] two\n\nEnd.\n", exact=False)
        start = next(el["startIndex"] for el in doc.get()["body"]["content"] if "paragraph" in el and
                     el["paragraph"]["elements"][0]["textRun"]["content"] == "one\n")
        doc.apply([{"insertText": {"location": {"index": start}, "text": "a\nb\n"}}])
        self.assertIn("- [ ] a  \n- [x] b  \n- [x] one", doc.export())

    def test_relative_targets(self):
        """G5 and H4, both runs, imported and by `updateTextStyle` alike: a target with no scheme is held with
        `http://` before it, an `#anchor` as written; the export leaves `http://` out before `../` and `./` alone."""
        for name, step, before in self.steps("H4"):
            self.assertEqual(self.live.model_fields(before, step), [], name)
        for name, step, before in self.steps("G5"):
            self.assertEqual(self.live.model_fields(before, step), [], name)  # the link by a heading's id too
        for target, held in (("docs/setup.md", "http://docs/setup.md"), ("../x.md", "http://../x.md"),
                             ("/x", "http:///x"), ("#part", "#part"), ("mailto:a@example.com", "mailto:a@example.com")):
            self.assertEqual(_google_url(target), held)


class StageFour(unittest.TestCase):
    """PT-066 plan step 6: the model's errors the live run's stage 4 found, each fixed to Google's answer there, held
    on the recorded step and on a made-up case of the same rule."""

    @classmethod
    def setUpClass(cls):
        _, steps, cls.refused = live_shared()
        cls.steps = {(s[0], s[1]): s for s in steps}

    def step(self, where: str, name: str):
        found = [s for k, s in self.steps.items() if k[0].startswith("live " + where) and k[1] == name]
        self.assertEqual(len(found), 2, where)  # runs A and B
        return found

    def test_a_heading_keeps_its_bold_when_a_family_is_taken_off(self):
        """B1 HD-001 F32 and HD-005 F03, B2's off styles, B3's rewrite (both runs): `weightedFontFamily` taken off a
        heading's words, no family given, leaves the heading's bold, so the export writes `### **...**` as Google's
        import of a heading does; a family of weight 400 put on still takes it (HD-001 raw D28)."""
        for where, name in (("B1 B1 HD-001 F32", "rewrite"), ("B1 B1 HD-005 F03", "rewrite"),
                            ("B2 B2 the resets and the off styles", "off styles"),
                            ("B3 B3 a paragraph opening with bold words", "rewrite")):
            for s in self.step(where, name):
                self.assertEqual(outcome(s), "same", s[0])
        doc = Doc.parse("Para.\n\n### Alpha heading\n", exact=False)
        before = doc.export()
        doc.apply([{"updateTextStyle": {"range": {"startIndex": 7, "endIndex": 20}, "textStyle": {},
                                        "fields": "weightedFontFamily"}}])
        self.assertEqual(doc.export(), before)
        self.assertNotIn("bold", _style(list(doc.paras())[-1].atoms[0][1]))
        doc.apply([{"updateTextStyle": {"range": {"startIndex": 7, "endIndex": 20}, "textStyle": {
            "weightedFontFamily": {"fontFamily": MONO, "weight": 400}}, "fields": "weightedFontFamily"}}])
        self.assertIs(_style(list(doc.paras())[-1].atoms[0][1]).get("bold"), False)
        para = Doc.parse("Alpha **bold** word.\n")  # outside a heading, a family taken off takes the bold, as before
        para.apply([{"updateTextStyle": {"range": {"startIndex": 1, "endIndex": 18}, "textStyle": {},
                                         "fields": "weightedFontFamily"}}])
        self.assertEqual(para.export(), "Alpha bold word.")

    def test_a_new_bullet_s_own_text_style(self):
        """A paragraph made an item gets the bullet's text style `{"underline": false}`, an item keeps its own (every
        recorded D34, the live run's C4, C5, D5, M1, W3, B1, B4, B5, both runs); RESET_TEXT over an item's newline
        gives its bullet the same (B2's text reset, both runs)."""
        def bullets(doc):
            return [json.loads(p.bullet[2]) for p in doc.paras() if p.bullet]
        doc = _three_paragraphs()
        doc.apply([{"createParagraphBullets": {"range": {"startIndex": 9, "endIndex": 10},
                                               "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE"}}])
        self.assertEqual(bullets(doc), [{"underline": False}])
        doc = _three_paragraphs()
        doc.body[1].bullet = ("kept", 0, style_key({}))  # an item already, its bullet's style plain
        doc.lists["kept"] = {"listProperties": {"nestingLevels": [{"glyphSymbol": "●"}] * 9}}
        _bullets(doc, "BULLET_DISC_CIRCLE_SQUARE")
        self.assertEqual(bullets(doc), [{}, {"underline": False}, {"underline": False}])
        doc.apply([{"updateTextStyle": {"range": {"startIndex": 9, "endIndex": 19}, "textStyle": {},
                                        "fields": "backgroundColor,underline"}}])  # the first item's newline, 18
        self.assertEqual(bullets(doc), [{"underline": False}] * 3)
        for where, name in (("B2 B2 the resets and the off styles", "text reset"),):
            for s in self.step(where, name):
                d = Doc.of(s[2], s[3])
                d.apply(s[4])
                self.assertEqual([p["paragraph"]["bullet"].get("textStyle") for p in d.get()["body"]["content"]
                                  if "bullet" in p.get("paragraph", {})],
                                 [p["paragraph"]["bullet"].get("textStyle") for p in s[5]["body"]["content"]
                                  if "bullet" in p.get("paragraph", {})])

    def test_list_indents_and_the_bullet_s_style_as_google_s(self):
        """What `shape` does not hold, held here on every recorded and live step that makes or takes off bullets and
        whose `documents.get` the model gives as Google did (gate round 1 of plan step 6, finding 5; its judge,
        finding 7): each paragraph's indent and nesting level as Google gave them (the W3 and B5 rules in
        `_createParagraphBullets`, B2's in `_deleteParagraphBullets`), and each bullet's own text style. Of the 253
        such steps, 250: 241 the same (74 of them stage 5's), and 9 whose export differs only as the exporter writes
        the recorded Doc's
        (LI-003 D35 and the live run's M2 on it, an item's empty line; pilot 12's createParagraphBullets on a ticked
        item; B1 CB-028 F03's code spans of backticks; W3's item brought out by the pair). Left
        out, the model's `documents.get` not Google's: pilot 12 TL-001's untick by the pair, which Google kept in its
        list (both runs), and IM-001 D34, a Doc with an image."""
        def indents(get):
            return [((p["paragraphStyle"].get("indentStart") or {}).get("magnitude"),
                     (p["paragraphStyle"].get("indentFirstLine") or {}).get("magnitude"),
                     p.get("bullet") and p["bullet"].get("nestingLevel", 0),
                     json.dumps(p.get("bullet") and p["bullet"].get("textStyle"), sort_keys=True))
                    for el in get["body"]["content"] for p in [el.get("paragraph")] if p]
        _, steps, _ = recorded()
        held, left = collections.Counter(), []
        for st in steps + list(live_shared()[1]):
            if not any({"createParagraphBullets", "deleteParagraphBullets"} & set(r) for r in st[4]):
                continue
            o = outcome(st)
            if o != "same" and not o.startswith("export differs"):
                left.append(f"{st[0]} {st[1]}")
                continue
            d = Doc.of(st[2], st[3])
            d.apply(st[4])
            self.assertEqual(indents(d.get()), indents(st[5]), st[0])
            held[o == "same"] += 1
        self.assertEqual(dict(held), {True: 271, False: 11})  # 8 of the fourth live run's steps since, and 4 of the
        # fifth's: K3's unticks, and K4's last sync, whose export differs as the gdoc's before it does; 10 of the
        # sixth's, its lists right above the footer's heading label
        self.assertEqual(sorted(left), ["IM-001 D34", "pilot 12 TL-001 before a ticked item A its bullet taken off "
                                        "and made again", "pilot 12 TL-001 before a ticked item B its bullet taken "
                                        "off and made again"])

    def test_a_number_s_dot_inside_a_word_is_not_escaped(self):
        """B1 and B8 LI-002 F07 (both runs): `one2. Beta`, digits ending a word, exported with no escape; digits that
        stand as a word keep it, first in a line (EN-005 `1\\.`) or after a space (PA-526 `year 2019\\.`)."""
        for s in self.step("B1 B1 LI-002 F07", "rewrite"):
            self.assertEqual(outcome(s), "same", s[0])
        self.assertEqual(Doc.parse("Alpha one2. Beta.\n", exact=False).export(), "Alpha one2. Beta.")
        self.assertEqual(Doc.parse("The year 2019\\. A good one.\n", exact=False).export(),
                         "The year 2019\\. A good one.")
        both = [s for k, s in self.steps.items() if k[0].startswith("live F1 F1 gdoc 5")]  # `block.1. Alpha item one
        self.assertEqual({outcome(s) for s in both if "block.1. Alpha item one 2\\. Beta" in s[6]}, {"same"})  # 2\\.`
        self.assertEqual(_escape("the block.1. Alpha 2. Beta", False), "the block.1. Alpha 2\\. Beta")
        # as before: no record shows these bare (gate round 1)
        for kept in ("(2. x", "a\x0b2. x", "a\xa02. x", "1.2. x", ".2. x", "a .2. x"):
            self.assertIn("2\\.", _escape(kept, False), repr(kept))

    def test_the_code_mark_put_in_by_insert_text_is_dropped(self):
        """B1 (both runs): U+E907 sent by `insertText` is dropped and takes no index, so the batches whose later ranges
        counted it are refused where a range then reached the body's end (CB-001 F15 and F21), and the one that ran
        (CB-028 F03) gives Google's gdoc: no code block made."""
        refused = [r for r in self.refused if r[0].startswith("live B1 ")]
        self.assertEqual(len(refused), 6)  # F21 by the recorder, F15 by md2gdoc's sync and its second sync; two runs
        for where, step, gb, xb, reqs in refused:
            with self.assertRaises(Refused, msg=where):
                Doc.of(gb, xb).apply(reqs)
        for s in self.step("B1 B1 CB-028 F03", "rewrite"):
            d = Doc.of(s[2], s[3])
            d.apply(s[4])
            self.assertEqual(shape(d.get()), shape(s[5]))
        doc = Doc.parse("Mid word.\n")
        doc.apply([{"insertText": {"location": {"index": 5}, "text": "a\ue907b"}}])
        self.assertEqual(list(doc.paras())[0].text, "Mid abword.\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["shapes"]:  # from the record and the live run (tests/roundtrip/live) together
        _, _steps, _refused = recorded()
        _, _live, _live_refused = live_shared()
        print(shapes_literal(proven_shapes(*record_shapes(_steps + _live, _refused + _live_refused)[:2])))
    elif sys.argv[1:] == ["seen"]:  # md2gdoc.SEEN_OTHERWISE, the same way
        print(shapes_literal(seen_otherwise()).replace("SHAPES = ", "SEEN_OTHERWISE = ", 1))
    else:
        unittest.main()
