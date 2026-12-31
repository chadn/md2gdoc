#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "google-api-python-client",
#   "google-auth-oauthlib",
#   "google-auth-httplib2",
# ]
# ///
"""The live measurement of release B (PT-066, plan step 3); tests/roundtrip/live/README.md has what it showed.

The list of what a live run must measure next names items W1 to W11, M1 to M8, C1 to C6 and D1 to D8, each the
requests, imports or syncs that decide one rule of PD-005's writer. This script sends them and writes down what
Google answered, never what it should answer. It is pilot.py's recorder for those items: a *measurement* is one new
Doc made by `files.create` of a file, its settled read, then a chain of *steps*, each a write and the settled read
after it; every measurement is made on two Docs, runs A and B, compared byte for byte once the ids are masked, and a
third run C is made only where the two differ. One file an item, `item-D4.json`, in the packed form of store.py.

It takes pilot.py's parts by import and changes nothing of them: the reads (`read_state`), a step (`run_step`), the
Doc as a step's plan reads it (`Doc`), the requests' shapes, the fake of Google, the refusal as stored; and
record.py's calls, masks, leak check and lock. Its own: a ledger with a hard ceiling for every stage together and a
limit given on the command line for the stage run, a list of the Docs not yet trashed, the Docs' name, and the
items. Stage 1 holds the items that are requests or imports alone; no `md2gdoc sync` is run in it.

Stage 2 adds a second kind of measurement, *the product's own run* (`P`): the Doc made by `files.create` of the file,
the file put in a temporary folder outside the repository with a state file of rules 2 for that Doc, then md2gdoc's
own commands run in this process with `TAKE_OVER` on for the run only, each step's command, what it sent and Google's
answer, the way it took, the file and the settled read after it kept. The product's config directory is a temporary
one holding a copy of the profile's token; the real one is read for the token alone (`product_env`, `guard`), and
the recorder itself connects through such a copy too, so a refreshed token is never written back.

Stage 6 syncs md2gdoc's own newly written edits, and edits of a gdoc a person formatted by hand, reading each gdoc by
the reads md2gdoc makes itself (`own_reads_step`).

Every stage runs under caps of gdocs and calls, in a ledger the command line names (`Capped`), stages 1 to 3 and the
commands `token`, `leftover` and `sweep` too since PT-080, stages 4 to 6 before it: stage 4 measures the block
rewrite, stage 5 the batches of the md edits still refused, as md2gdoc plans them, recipes written by hand and the
literal form. tests/test_docmodel.py holds the three in its proof, a shape of theirs admitted by `stage_rule`.

Stage 7, the fourth live run, sends md2gdoc's own batches, its guard of `proven` off for the shapes a measurement's
`allow` names alone (on for every other, and for all of a measurement that names none, the J items), and of
`sendable_target` for the link targets its `targets` names alone (L1); it holds each step to the model's answer, the
measurement run on the model of a gdoc right before its runs (`model_answer`, `verdicts`); tests/test_docmodel.py's
`stage_rule(7)` reads it.

Stage 8, the fifth live run (PT-066, step 4 of the plan of 2026-12-15), does as stage 7 with PT-066 step 4's writes
of a task list, then held shut by a guard of their own, lifted for the run alone (the measurements' `lift`): items K1
to K4.

Stage 9, the sixth live run (PT-059, its plan of 2026-12-25), does as stage 7 with the footer's heading label in the
gdoc, md2gdoc's `GDOC_LEVEL` 2 for the run alone (`gdoc_level`), the guard of `proven` off for the shapes
tests/test_writer.py's HEADING_LABEL_SHAPES names alone: items N1a, N1b, N1c, md2gdoc's own `init` the setup, which
sends the old label and makes it the heading; and N2, a gdoc as release 0.2.0's `init` leaves it, the old label
imported, `GDOC_LEVEL` 0 for the setup alone.

  uv run --script tests/roundtrip/live.py token --ledger PATH
  python3 tests/roundtrip/live.py dry [--item ID ...]
  uv run --script tests/roundtrip/live.py run --stage 1..9 --limit N [--item ID ...] [--again] --ledger PATH
      [--calls CALLS] [--gdocs GDOCS]
  uv run --script tests/roundtrip/live.py verify --stage 1..9 --ledger PATH
  uv run --script tests/roundtrip/live.py leftover | sweep --ledger PATH
  python3 tests/roundtrip/live.py status | readme [--check]
"""

from __future__ import annotations

import argparse
import atexit
import contextlib
import copy
import difflib
import io
import json
import os
import random
import re
import shutil
import signal
import sys
import tempfile
import textwrap
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
for _p in (str(ROOT), str(HERE), str(ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import cases as cases_mod  # noqa: E402
import md2gdoc  # noqa: E402
import pilot  # noqa: E402
import record as rt  # noqa: E402
import store  # noqa: E402
# the ledger of calls is record.py's since PT-080, one ledger for every recorder; one made here holds CAPS
from record import _ledger_change, _ledger_read, gate, owed  # noqa: E402

LIVE_DIR = Path(os.environ.get("MD2GDOC_ROUNDTRIP_LIVE") or HERE / "live")
STATUS_FILE = "_status.json"
FORMAT = 1
NAME = "md2gdoc roundtrip live"
DOC_NAME = NAME + " {}"
# Every Doc this script creates is counted here before `files.create` is sent, outside the repository, beside the
# pilot's own ledger: at CEILING, for every stage together, or at the limit the command line gives for the stage run,
# no further Doc is created. The ids of the Docs not yet trashed are kept beside it.
LEDGER, ALIVE = "docs-step-3-live.json", "live-docs-alive.json"
CEILING = 700
STAGE_MOST = {1: 80, 2: 130, 3: 240, 4: 150, 5: 150, 6: 150, 7: 150, 8: 30, 9: 24}  # the most a stage's `--limit`
# may be
# Stage 4 (PT-066 plan step 5) runs under the session's terms of PLR-20261212-01 besides: at most CAPS gdocs and calls
# to Google, every call counted (each try of it) in a ledger the command line names, outside the repository, which
# lists every gdoc made, when, and when it was trashed; the run stops before a call that would pass a cap, keeping a
# call for each gdoc still to trash and to check in the trash (`Capped`, `verify`); every stage since PT-080, CAPS
# where `run --calls`, `--gdocs` give none at the ledger's first use. A cap counts tries, not HTTP requests: the client
# libraries may send again below a try
CAPS = {"gdocs": 150, "calls": 1000}
SORTED_FROM = 3  # from this stage two runs are compared with each list of comments sorted (`compare_form`)
RUNS, THIRD = ("A", "B"), "C"
SEEN = pilot.SEEN
BEFORE, AFTER = cases_mod.BEFORE, cases_mod.AFTER
S, NoPlace, ins, cut, styled, bullets, no_bullets = (pilot.S, pilot.NoPlace, pilot.ins, pilot.cut, pilot.styled,
                                                     pilot.bullets, pilot.no_bullets)
# The export of the state a step is planned on, for `writer`; the plan of stage 4's `block_writer`, for its closing
# check; the recorded edits stage 5's gdoc holds so far (`joined`)
CURRENT: dict = {"export": None, "plan": None, "done": []}
TICK = {"tick": "literal"}  # the writer's options as md2gdoc's defaults give them
OWN = "live.py"
CONNECT = md2gdoc.connect  # md2gdoc's own, as imported: a product run calls it, with no browser, on its own folder


def M(name: str, markdown: str, source: str, steps: list[dict], seen: str = SEEN, case: str | None = None) -> dict:
    """One measurement: the file the Doc is created from, where it comes from, the text the read after
    `files.create` waits for, and the steps."""
    return {"name": name, "case": case, "markdown": markdown, "source": source, "seen": seen, "steps": steps}


def case_m(name: str, case: str, steps: list[dict]) -> dict:
    return M(name, cases_mod.BY_ID[case]["markdown"], f"cases.py, {case}", steps, case=case)


def later() -> dict:
    return pilot.later()


# ---- the plans

def para_exact(d: pilot.Doc, text: str) -> tuple[int, int, int]:
    """The paragraph of the body whose text is exactly `text`: its first index, its newline's, the index after."""
    for el in d.doc["body"]["content"]:
        if "paragraph" not in el:
            continue
        content = "".join(e.get("textRun", {}).get("content", "") for e in el["paragraph"]["elements"])
        if content == text + "\n":
            return el["startIndex"], el["endIndex"] - 1, el["endIndex"]
    raise NoPlace(f"no paragraph of the body is {text!r}")


def writer(before: str, after: str):
    """The requests md2gdoc's writer plans for the file's change from `before` to `after`, on the Doc and export of
    the state the step starts from (`plan_b`, with no `unproven` guard: the shape's guard lifted); a whole replace
    it names is stored as the step having no place, with its reason."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        try:
            p = md2gdoc.plan_b(d.doc, CURRENT["export"], before, after, dict(TICK))
        except md2gdoc.Whole as w:
            raise NoPlace(f"md2gdoc's plan_b writes it by the whole replace: {w}") from None
        if p is None:
            raise NoPlace("md2gdoc's plan_b finds no change to write")
        return p.requests()
    return plan


def last_word(d: pilot.Doc, needle: str) -> tuple[int, int]:
    """The last word of the paragraph that holds the needle, its punctuation with it: from the character after the
    paragraph's last space to its newline."""
    a, b, _ = d.para(needle)
    text = d.para_text(needle)
    return a + len(text[:text.rfind(" ") + 1].encode("utf-16-le")) // 2, b


def only_if_refused(words: str, plan):
    """A step sent only where the batch before it was refused: the Doc holds none of `words` yet."""
    def guarded(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        if words in d.text:
            raise NoPlace("the batch before it was applied")
        return plan(d, f)
    return guarded


# ---- stage 1: the items that are requests or imports alone

def item_d4() -> list[dict]:
    blocks = "".join(f"```{info}\nline {n} = {n}\n```\n\n" for n, info in enumerate(INFOS, 1))
    return [M("D4 forty languages", BEFORE + blocks + AFTER.lstrip("\n"), OWN + ": " + ITEMS["D4"]["own"], [])]


INFOS = ("perl", "r", "lua", "haskell", "elixir", "clojure", "dart", "julia", "matlab", "ocaml", "erlang", "fsharp",
         "groovy", "objc", "vb", "scheme", "lisp", "fortran", "cobol", "pascal", "delphi", "asm", "verilog", "vhdl",
         "latex", "tex", "graphql", "protobuf", "ini", "nginx", "vim", "jsx", "tsx", "scss", "sass", "less",
         "coffeescript", "nim", "zig", "terraform")
# D2: characters no case shows Google keeping, each between `a` and `b` in a paragraph of its own
D2_CHARS = (("U+00AD soft hyphen", "­"),
            ("a flag of tag characters", "\U0001F3F4\U000E0067\U000E0062\U000E0065\U000E006E\U000E0067\U000E007F"),
            ("U+2061", "⁡"), ("U+2062", "⁢"), ("U+2063", "⁣"), ("U+2064", "⁤"),
            ("U+202A", "‪"), ("U+202B", "‫"), ("U+202D", "‭"), ("U+E000 private use", ""),
            ("U+FFFC", "￼"), ("U+0001", "\x01"), ("U+0008", "\x08"), ("U+001B", "\x1b"))


def d2_line(n: int) -> str:
    return f"Q{n:02d} a{D2_CHARS[n - 1][1]}b"


def item_d2() -> list[dict]:
    lines = "\n\n".join(d2_line(n) for n in range(1, len(D2_CHARS) + 1))
    insert = "".join("\n\n" + d2_line(n) for n in range(1, len(D2_CHARS) + 1))
    steps = [S("all in one batch", f"`insertText` of {len(D2_CHARS)} new paragraphs, `Q01 a?b` to "
               f"`Q{len(D2_CHARS):02d} a?b`, each with one of the characters in place of `?`, at the end of "
               f"`{SEEN}`, two newlines before each, as R6's new paragraph after a paragraph",
               lambda d, f: [ins(d.para(SEEN)[1], insert)])]
    for n in range(1, len(D2_CHARS) + 1):
        steps.append(S(f"{D2_CHARS[n - 1][0]} alone", f"only where the batch of all was refused: `insertText` of "
                       f"`\\n\\n{d2_line(n)[:5]}a?b` with {D2_CHARS[n - 1][0]} alone",
                       only_if_refused("Q01 a", lambda d, f, n=n: [ins(d.para(SEEN)[1], "\n\n" + d2_line(n))])))
    return [M("D2 imported", BEFORE + lines + "\n" + AFTER, OWN + ": " + ITEMS["D2"]["own"], []),
            case_m("D2 by insertText", "PA-001", steps)]


D5_WORDS = {"a": ("Delta words",), "b2": ("Delta one", "Delta two"), "b3": ("Delta one", "Delta two", "Delta three")}
PRESETS = ("BULLET_DIAMONDX_ARROW3D_SQUARE", "BULLET_ARROW_DIAMOND_DISC", "BULLET_STAR_CIRCLE_SQUARE",
           "BULLET_ARROW3D_CIRCLE_SQUARE", "BULLET_LEFTTRIANGLE_DIAMOND_DISC", "BULLET_DIAMONDX_HOLLOWDIAMOND_SQUARE",
           "BULLET_DIAMOND_CIRCLE_SQUARE")


def _new_list(words: tuple[str, ...], past_newline: bool):
    """`insertText` of the items after two newlines at the end of `Para after the block.`, then
    `createParagraphBullets` with BULLET_DISC_CIRCLE_SQUARE from the first item's start to the last one's newline, or
    to the index after it, the body's end, as md2gdoc's plan_b sends its range."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        at = d.para(SEEN)[1]
        text = "\n".join(words)
        start = at + 2
        end = start + len(text.encode("utf-16-le")) // 2 + (1 if past_newline else 0)
        return [ins(at, "\n\n" + text), bullets(start, end, "BULLET_DISC_CIRCLE_SQUARE")]
    return plan


def _preset(words: tuple[str, ...], preset: str):
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        a, b = para_exact(d, words[0])[0], para_exact(d, words[-1])[1]
        return [no_bullets(a, b), bullets(a, b, preset)]
    return plan


def d5_steps(key: str, presets: bool) -> list[dict]:
    words = D5_WORDS[key]
    shown = "\\n".join(words)
    steps = [S("the new list", f"`insertText` of `\\n\\n{shown}` at the end of `{SEEN}`, then "
               "`createParagraphBullets` with `BULLET_DISC_CIRCLE_SQUARE` from the first item's start to the index "
               "after the last item's newline, which is the body's end, as md2gdoc's plan_b gives its range, one "
               "batch", _new_list(words, True)),
             S("the range to the newline", "only where the batch before was refused: the same with the range "
               "ending at the last item's newline, as pilot 14 sent it",
               only_if_refused(words[0], _new_list(words, False)))]
    if presets:
        for preset in PRESETS:
            steps.append(S(preset, f"`deleteParagraphBullets`, then `createParagraphBullets` with `{preset}`, over "
                           "the items, from the first one's start to the last one's newline, one batch",
                           _preset(words, preset), sure=False))
    return steps


def item_d5() -> list[dict]:
    return [case_m("D5 (a) one item", "PA-001", d5_steps("a", False)),
            case_m("D5 (b) two items", "PA-001", d5_steps("b2", False)),
            case_m("D5 (b) three items", "PA-001", d5_steps("b3", False)),
            case_m("D5 (c) two items and the presets", "PA-001", d5_steps("b2", True)),
            case_m("D5 (c) three items and the presets", "PA-001", d5_steps("b3", True))]


D7_A = "## H\n\nP.\n\n* a\n* b\n\n* c\n\n## E\n"
D7_B = "1. a\n\n1. b\n2. c\n"


def _cut_paras(*texts: str):
    """Each paragraph deleted with its break, as md2gdoc's writer deletes a unit, one batch, the last place first."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        spans = sorted((para_exact(d, t) for t in texts), reverse=True)
        return [cut(a, c) for a, _, c in spans]
    return plan


def item_d7() -> list[dict]:
    return [M("D7 (a) P., a and b deleted", D7_A, OWN + ": the file b2-live's D7 (a) names", [
        S("delete", "`deleteContentRange` of the paragraphs `P.`, `a` and `b`, each with its break, one batch, the "
          "last first", _cut_paras("P.", "a", "b"))], seen="c"),
            M("D7 (b) b deleted", D7_B, OWN + ": the file b2-live's D7 (b) names", [
                S("delete", "`deleteContentRange` of the paragraph `b` with its break", _cut_paras("b"))], seen="c")]


D8_FILES = ("* a\n\n* [ ] b", "* a\n* [ ] b", "+ a\n\n+ [ ] b", "1. a\n\n2. [ ] b", "* [ ] a\n\n* b")


def item_d8() -> list[dict]:
    return [M(f"D8 (a) {n}", BEFORE + text + "\n" + AFTER, OWN + ": the file b2-live's D8 names, between the two "
              "paragraphs every case has", []) for n, text in enumerate(D8_FILES, 1)]


def item_c1() -> list[dict]:
    cb, cb13 = (cases_mod.BY_ID[c]["markdown"] for c in ("CB-001", "CB-013"))
    edits = (("CB-001", "first line deleted", cb, "alpha = 1\n", ""),
             ("CB-001", "second line's words all changed", cb, "beta = 2", "delta = 4"),
             ("CB-001", "last line deleted", cb, "gamma = 3\n", ""),
             ("CB-013", "second line's words all changed", cb13, "alpha = 1", "delta = 4"))
    out = []
    for case, what, text, old, new in edits:
        out.append(case_m(f"C1 {case} {what}", case, [
            S("write", f"the file's code block with its {what} (`{old.strip()}`"
              + (f" made `{new}`" if new else " deleted") + "): the requests md2gdoc's plan_b plans for it on the "
              "Doc as read, one batch", writer(text, text.replace(old, new, 1)))]))
    return out


def item_c2() -> list[dict]:
    mono = {"weightedFontFamily": {"fontFamily": "Roboto Mono"}}
    out = []
    for case, needle in (("CS-001", "in it."), ("EM-001", "words.")):
        out.append(case_m(f"C2 {case}", case, [
            S("code", f"`updateTextStyle` with md2gdoc's code style (`weightedFontFamily` Roboto Mono) over the "
              f"paragraph's last word `{needle.split()[-1]}`, the range ending at the paragraph's newline",
              lambda d, f, needle=needle: [styled(*last_word(d, needle), mono)], sure=False),
            S("em", "`updateTextStyle` with `italic` over the last word `block.` of `Para before the block.`, the "
              "range ending at its newline: an em on a paragraph's last word, put on another paragraph than the "
              "code, since one style on top of the other is no shape of the writer (`unproven`)",
              lambda d, f: [styled(*last_word(d, "Para before the block."), {"italic": True})], sure=False)]))
    return out


C3 = (("LI-001", "an item's last word", (("Gamma item three", "Gamma item zeta"),)),
      ("TL-001", "the ticked box's last word", (("Beta task two", "Beta task zeta"),)),
      ("HD-005", "the heading's last word, then a middle word, inside its bold",
       (("Alpha heading here", "Alpha heading zeta"), ("Alpha heading zeta", "Alpha delta zeta"))),
      ("BQ-001", "the quote's last word", (("beta quote two", "beta quote zeta"),)),
      ("TB-001", "the last cell's word, then the first word inside a cell",
       (("| three |", "| zeta |"), ("| alpha cell |", "| delta cell |"))))


def item_c3() -> list[dict]:
    out = []
    for case, what, changes in C3:
        text, steps = cases_mod.BY_ID[case]["markdown"], []
        for old, new in changes:
            after = text.replace(old, new, 1)
            steps.append(S(f"`{old.strip('| ')}` made `{new.strip('| ')}`", f"{what}: the requests md2gdoc's plan_b "
                           "plans for the file's change on the Doc as read, one batch", writer(text, after)))
            text = after
        out.append(case_m(f"C3 {case}", case, steps))
    return out


TL = cases_mod.BY_ID["TL-001"]["markdown"]
C5 = (("first", TL.replace("- [x] Beta", "- [ ] Beta").replace("- [ ] Alpha", "- [x] Alpha"), "Alpha task one"),
      ("middle", TL, "Beta task two"),
      ("last", TL.replace("- [x] Beta", "- [ ] Beta").replace("- [ ] Gamma", "- [x] Gamma"), "Gamma task three"),
      ("alone", BEFORE + "- [x] Alpha task one\n" + AFTER, "Alpha task one"))


def item_c5() -> list[dict]:
    out = []
    for where, text, item in C5:
        pair = S("untick", f"R6's pair over the ticked item `{item}`'s text, its newline left out: "
                 "`deleteParagraphBullets`, then `createParagraphBullets` with `BULLET_CHECKBOX`, one batch",
                 lambda d, f, item=item: [no_bullets(*d.para(item)[:2]), bullets(*d.para(item)[:2],
                                                                                   "BULLET_CHECKBOX")], sure=False)
        if text == TL:
            out.append(case_m(f"C5 the {where} item ticked", "TL-001", [pair, later()]))
        else:
            out.append(M(f"C5 the {where} item ticked" if where != "alone" else "C5 a list of one ticked item",
                         text, OWN + ": TL-001 with another item ticked, or a list of its one item", [pair, later()]))
    return out


def item_c6() -> list[dict]:
    two = "https://example.com/page-two"
    return [case_m("C6 a link one space from a link", "LK-001", [
        S("link", f"`updateTextStyle` with the link `{two}` over `in`, one space after the link `alpha link`",
          lambda d, f: [styled(d.start("in it."), d.start("in it.") + 2, {"link": {"url": two}})], sure=False)]),
        case_m("C6 a link's address changed in place", "LK-001", [
            S("address", f"`updateTextStyle` with the link `{two}` over the whole of the link's words `alpha link`",
              lambda d, f: [styled(d.start("alpha link"), d.end("alpha link"), {"link": {"url": two}})],
              sure=False)])]


# Each item as the list of what to measure words it (`asked`), what stage 1 sends of it, and its Docs.
ITEMS: dict[str, dict] = {
    "D4": {"stage": 1, "title": "a code block's language Google names", "make": item_d4, "docs": 2,
           "own": "a file of one fenced block for each of 40 info strings the record does not hold",
           "asked": "A file of one fenced block for each of 40 info strings the record does not hold, imported. Read "
                    "back: the export's info string of each."},
    "D2": {"stage": 1, "title": "characters no case shows Google keeping", "make": item_d2, "docs": 4,
           "own": "a paragraph for each character, `Q01 a?b` and on, between the two paragraphs every case has",
           "asked": "A soft hyphen U+00AD; a flag of tag characters; U+2061 to U+2064; U+202A, U+202B, U+202D; a "
                    "private-use character; U+FFFC; U+0001, U+0008, U+001B. Each imported, and each sent by "
                    "`insertText` on PA-001, all in one batch. Read back: documents.get's text, the export."},
    "D5": {"stage": 1, "title": "new bullet lists", "make": item_d5, "docs": 10,
           "asked": "On PA-001, after `Para after the block.`: (a) one `*` item, `insertText` \"\\n\\nWORDS\" then "
                    "`createParagraphBullets` BULLET_DISC_CIRCLE_SQUARE over it, with the empty paragraph before "
                    "it; (b) two and three `*` items, `insertText` \"\\n\\nONE\\nTWO[\\nTHREE]\" then "
                    "`createParagraphBullets` over the items; (c) a `-` list, the same as (b), then whether any "
                    "preset or glyph gives `-` in the export. Read back: documents.get (listId, glyphSymbol of each "
                    "item) and the export."},
    "D7": {"stage": 1, "title": "a loose list's empty line when items around it are deleted", "make": item_d7,
           "docs": 4,
           "asked": "(a) `## H\\n\\nP.\\n\\n* a\\n* b\\n\\n* c\\n\\n## E` imported; `P.`, `a` and `b` deleted by their "
                    "ranges as the writer does (deleteContentRange of each paragraph with its break). (b) "
                    "`1. a\\n\\n1. b\\n2. c`, `b` deleted. Read back: documents.get (the empty paragraph's indent, "
                    "the list ids) and the export."},
    "D8": {"stage": 1, "title": "a blank line between a bullet item and a box item", "make": item_d8, "docs": 10,
           "asked": "Part (a) alone: `* a\\n\\n* [ ] b`, `* a\\n* [ ] b`, `+ a\\n\\n+ [ ] b`, `1. a\\n\\n2. [ ] b` and "
                    "`* [ ] a\\n\\n* b`, each between two paragraphs, imported: does the export keep the blank line, "
                    "and which characters does it write?"},
    "C1": {"stage": 1, "title": "a code block written line by line", "make": item_c1, "docs": 8,
           "asked": "CB-001: the first line deleted; the second line's words all changed; the last line deleted. "
                    "CB-013: the second edit. Each by the requests the writer sends with the shape's guard lifted."},
    "C2": {"stage": 1, "title": "a style on a paragraph's last word", "make": item_c2, "docs": 4,
           "asked": "CS-001, EM-001: the last word made `code`, then *em*: `updateTextStyle` with the range ending "
                    "at the paragraph's newline."},
    "C3": {"stage": 1, "title": "words changed at the end of an item, a box, a heading, a quote and a cell",
           "make": item_c3, "docs": 10,
           "asked": "LI-001, TL-001, HD-005, BQ-001, TB-001: the last word of the unit changed; for TB-001 and "
                    "HD-005 also a middle word (deleteContentRange and insertText at those places)."},
    "C5": {"stage": 1, "title": "the untick of a real tick by R6's pair", "make": item_c5, "docs": 8,
           "asked": "deleteParagraphBullets then createParagraphBullets BULLET_CHECKBOX, on TL-001 with the first, "
                    "the middle and the last item ticked, and on a list of one ticked item. Read back: each item's "
                    "listId and the export."},
    "C6": {"stage": 1, "title": "a link beside a link, and a link's address changed", "make": item_c6, "docs": 4,
           "asked": "LK-001: a link put on words one space from another link, and a link's address changed in place. "
                    "Read back: documents.get's link per run."},
}


# ---- stage 2: the product's own run

EDITED = "Edited"
CLOCK = "0000-00-00 00:{:02d}am ZZZ"  # the footer's time in a product run's step n, a mask already (rt.mask_time)
WORD = re.compile(r"(?<![A-Za-z])[A-Za-z]{4,}(?![A-Za-z])")
# a literal tick: `[x] ` or `[-] ` put in at a paragraph's start, alone (as tests/test_writer.py `way` reads one) or
# with the words after it, as the writer sends an item whose words changed too
LITERAL = re.compile(r"(?:^|\n)\[[x-]\] ")


def P(name: str, markdown: str, source: str, steps: list[dict], *, case: str | None = None, seen: str | None = SEEN,
      setup: str = "put", runs: tuple = RUNS, offline: str | None = None, expect: str | None = None,
      config: bool = False, meddle: tuple | None = None) -> dict:
    """One measurement of the product's own run. `setup`: `put`, the Doc made by `files.create` of the file and a
    state of rules 2 made from its settled read as tests/test_writer.py `Folder.put` makes one; `init`, md2gdoc's own
    `init`, a state of rules 1; `init_taken`, that state made one of rules 2 by md2gdoc's `take_over` on the settled
    read. `offline`: `case`, the model of the Doc of the case's recorded import, as `Record` syncs it; `parse`, the
    model's import of the file, as the fuzz syncs a generated file. `expect`: what PD-005's R6 says the run does.
    `meddle`: (`before` or `after`, plan), the recorder's own API edit standing for a person, sent once between
    md2gdoc's settled read and its first batch, or right after that batch (`ProductDrive.batch_update`)."""
    return {"kind": "product", "name": name, "case": case, "markdown": markdown, "source": source, "seen": seen,
            "steps": steps, "setup": setup, "runs": runs, "offline": offline, "expect": expect, "config": config,
            "meddle": meddle}


def sync_step(name: str, what: str, edit=None, argv: tuple = ("sync",), expect: str | None = None,
              carried: str = EDITED) -> dict:
    """md2gdoc's command run on the file, after `edit(text)` made in it where one is given. `expect`: `quiet`, a
    second sync that must say in sync and send nothing; `carried`, one that must carry the Doc's edit, `carried`."""
    return {"name": name, "what": what, "kind": "sync", "edit": edit, "argv": list(argv), "expect": expect,
            "carried": carried}


def doc_step(name: str, what: str, plan, restate=None) -> dict:
    """A Doc edit by the API, the recorder's own batch. `restate(file)`: the file written so and the state made again
    from the settled read after it, as a sync that carried the edit would leave them."""
    return {"name": name, "what": what, "kind": "doc edit", "plan": plan, "restate": restate}


def config_step(name: str, what: str, change) -> dict:
    """The run's `config.yaml` written as `change(text)` gives it, `text` None where there is none."""
    return {"name": name, "what": what, "kind": "config", "change": change}


def comments_step(name: str, what: str, places: list[tuple[str, str]]) -> dict:
    """A comment put on the Doc by the API on each needle, the recorder's own `insertComment`."""
    return {"name": name, "what": what, "kind": "comments", "places": places}


def _flags(doc: dict) -> list[bool]:
    """For each character of the Doc's text as pilot.Doc reads it: whether it is linked, in code or no text."""
    flags: list[bool] = []

    def walk(content: list) -> None:
        for el in content:
            if "paragraph" in el:
                for e in el["paragraph"]["elements"]:
                    run = e.get("textRun")
                    text = run["content"] if run else "\ufffc" * (e["endIndex"] - e["startIndex"])
                    style = (run or {}).get("textStyle", {})
                    font = (style.get("weightedFontFamily") or {}).get("fontFamily", "")
                    flags.extend([run is None or bool(style.get("link")) or "Mono" in font] * len(text))
            elif "table" in el:
                for row in el["table"].get("tableRows", []):
                    for cell in row.get("tableCells", []):
                        walk(cell.get("content", []))
            elif "tableOfContents" in el:
                walk(el["tableOfContents"].get("content", []))

    walk(doc["body"]["content"])
    return flags


def word_edit(needle: str | None, word: str | None, new: str = EDITED):
    """A word changed in the Doc as a person would: deleted, and `new` put in its place, one batch. The word `word`
    of the paragraph holding `needle`; where that is not in the Doc, or none is given, the first word of four
    letters or more, unlinked and not code, of the Doc's last paragraph that holds one and is not the footer."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        i = -1
        if needle is not None and needle in d.text:
            at = d.find(needle)
            i = d.text.find(word, at, at + len(needle))
            span = len(word)
        if i < 0:
            flags, offset, found = _flags(d.doc), 0, None
            for line in d.text.split("\n"):
                if line.strip() and "md2gdoc" not in line and "Read-only Footer" not in line:
                    for m in WORD.finditer(line):
                        if not any(flags[offset + m.start():offset + m.end()]):
                            found = (offset + m.start(), len(m.group()))
                            break
                offset += len(line) + 1
                if found:
                    i, span = found
                    found = None
            if i < 0:
                raise NoPlace("no word of four letters, unlinked and not code, in the Doc")
        a, b = d.starts[i], d.ends[i + span - 1]
        return [cut(a, b), ins(a, new)]
    return plan


def tail(needle: str | None = SEEN, word: str | None = "block", new: str = EDITED) -> list[dict]:
    """What every product run reads back after its write: a second sync, then a Doc edit and the sync carrying it."""
    where = f"`{word}` of `{needle}`" if needle else "a word of the Doc's last paragraph"
    return [sync_step("second sync", "`md2gdoc sync` again at once: it must say in sync and send nothing",
                      expect="quiet"),
            doc_step("Doc edit", f"a word changed in the Doc by the API, {where} made `{new}`, one batch "
                     "(deleteContentRange, insertText)", word_edit(needle, word, new)),
            sync_step("carry", f"`md2gdoc sync`: it must carry the Doc's edit, `{new}`, into the file",
                      expect="carried", carried=new)]


def _case(cid: str) -> str:
    return cases_mod.BY_ID[cid]["markdown"]


def _swap(old: str, new: str):
    def edit(text: str) -> str:
        if old not in text:
            raise ValueError(f"the file holds no {old!r}")
        return text.replace(old, new, 1)
    return edit


def _fixed(edited: str):
    return lambda text: edited


def item_m7() -> list[dict]:
    pa, tl = _case("PA-001"), _case("TL-001")
    tick = re.compile(r"(?m)^tick: literal$")
    return [P("M7 (a) written, read back, a key lacking", pa, "cases.py, PA-001", [
        sync_step("write", "a word put in the file, `Para before the block.` made `Para before the first block.`, then "
                  "`md2gdoc sync`, the first real command in a config directory that holds no `config.yaml`",
                  _swap("Para before the block.", "Para before the first block.")),
        config_step("a key lacking", "the `read_gap` line taken out of the `config.yaml` the sync wrote",
                    lambda text: re.sub(r"(?m)^read_gap:.*\n", "", text or "")),
        sync_step("read back", "`md2gdoc sync` with nothing changed: the config file read with a key lacking, which "
                  "the command appends", expect="quiet"),
        *tail()[1:]], case="PA-001", offline="case", config=True,
        expect="`config.yaml` written with every option and its default; the key lacking appended, no other line "
               "touched; the edit by requests"),
        P("M7 (b) tick: replace, and a tick synced", tl, "cases.py, TL-001", [
            config_step("tick: replace", "`config.yaml` written as md2gdoc writes it, `tick: literal` made "
                        "`tick: replace`", lambda text: tick.sub("tick: replace", text or md2gdoc.config_text())),
            sync_step("tick", "`- [ ] Alpha task one` ticked in the file, `- [x]`, then `md2gdoc sync`",
                      _swap("- [ ] Alpha task one", "- [x] Alpha task one")),
            *tail()], case="TL-001", offline=None, config=True,
            expect="the announced whole replace, WHOLE[\"tick\"]")]


def item_m8() -> list[dict]:
    pa = _case("PA-001")
    return [P("M8 (a) a word changed, the footer's time with it", pa, "cases.py, PA-001", [
        sync_step("write", "`Alpha line one` made `Alpha line uno` in the file, then `md2gdoc sync`: the footer's "
                  "time is written with it", _swap("Alpha line one", "Alpha line uno")),
        *tail()], case="PA-001", setup="init_taken",
        expect="requests, the footer's time line among them, its link the Doc's own (R8)"),
        P("M8 (b) the paragraph before the footer changed", pa, "cases.py, PA-001", [
            sync_step("write", "`Para after the block.`, the last paragraph before the footer, made `Para after the "
                      "last block.` in the file, then `md2gdoc sync`",
                      _swap("Para after the block.", "Para after the last block.")),
            *tail("Para before the block.", "block")], case="PA-001", setup="init_taken",
            expect="requests, the footer's time line among them, its link the Doc's own (R8)")]


def item_m6() -> list[dict]:
    out = []
    for cid in ("PA-001", "CB-001", "TL-001", "TB-001"):
        out.append(P(f"M6 {cid}", _case(cid), f"cases.py, {cid}", [
            comments_step("two comments", "two comments put on the Doc by the API (`insertComment`), on `Para "
                          "before` and on `after the block`", [("Para before", "md2gdoc live: on the first words"),
                                                              ("after the block", "md2gdoc live: on the last words")]),
            sync_step("take-over", "`md2gdoc sync` with `TAKE_OVER` on, on the state of rules 1 `init` wrote: both "
                      "sides in sync, so R9's take-over"),
            *tail()], case=cid, setup="init",
            expect="R9: the announced whole replace, the two comments carried, the state of rules 2"))
    return out


D3_EDITS = ("F01", "F03", "F05", "F07", "F11", "F37")


def _record_edit(cid: str, eid: str) -> tuple[str, str] | None:
    """A recorded file edit of the tool layer: the file the edit left and the edit's kind."""
    rec = rt.load_record(cid, share=True) or {}
    e = (((rec.get("tool") or {}).get("observed") or {}).get("file_edits") or {}).get(eid)
    if not e or "file_before_sync" not in e or (e.get("edit") or {}).get("with_doc"):
        return None
    text = e["file_before_sync"]
    return (text["text"] if rt.is_text(text) else text), (e.get("edit") or {}).get("kind", "")


def item_d3() -> list[dict]:
    out = []
    for eid in D3_EDITS:
        edited, kind = _record_edit("FM-001", eid)
        out.append(P(f"D3 FM-001 {eid}", _case("FM-001"), "cases.py, FM-001; the edit the record's", [
            sync_step("write", f"FM-001's file edit {eid} of its front matter ({kind}), then `md2gdoc sync`",
                      _fixed(edited)), *tail()], case="FM-001", offline="case",
            expect="the announced whole replace (D3); the second sync quiet; the Doc's edit carried, no conflict"))
    return out


def _third(text: str) -> str:
    """Each conflict answered with a third text, `- [x] Alpha third one`."""
    return re.sub(r"(?ms)^<<<<<<< " + re.escape(md2gdoc.OURS) + r"\n.*?^>>>>>>> " + re.escape(md2gdoc.THEIRS)
                  + r"[^\n]*\n", "- [x] Alpha third one\n", text)


W10_ANSWERS = (("the file's side", md2gdoc.file_answered), ("the Doc's side", md2gdoc.doc_answered),
               ("a third text", _third))


def item_w10() -> list[dict]:
    out = []
    for what, answer in W10_ANSWERS:
        out.append(P(f"W10 {what}", _case("TL-001"), "cases.py, TL-001", [
            doc_step("Doc edit", "`task` of `Alpha task one` made `Edited` in the Doc by the API, one batch",
                     word_edit("Alpha task one", "task")),
            sync_step("tick", "`- [ ] Alpha task one` ticked in the file, `- [x]`, then `md2gdoc sync`: both sides "
                      "changed the one item (F62 on a task line)",
                      _swap("- [ ] Alpha task one", "- [x] Alpha task one")),
            sync_step("answer", f"each conflict answered in the file with {what}, the markers gone, then "
                      "`md2gdoc sync`", answer),
            *tail(new="Altered")], case="TL-001",
            expect="a conflict, exit 2, the file marked; the answer then synced"))
    return out


def _toggled(text: str) -> str:
    return text.replace("\n\n", "\n", 1) if "\n\n" in text else text.replace("\n", "\n\n", 1)


def item_d8b() -> list[dict]:
    out = []
    for n, text in enumerate(D8_FILES, 1):
        for start, end in ((text, _toggled(text)), (_toggled(text), text)):
            how = "taken out" if "\n\n" in start else "added"
            whole = lambda t: BEFORE + t + "\n" + AFTER
            out.append(P(f"D8 (b) {n} the blank line {how}", whole(start), OWN + ": the file b2-live's D8 names, "
                         "between the two paragraphs every case has" + (", its blank line toggled" if start != text
                                                                        else ""), [
                sync_step("write", f"the blank line between the two items {how} in the file, then `md2gdoc sync`",
                          _fixed(whole(end))), *tail()], offline="parse",
                expect="the announced whole replace, a blank line between two items (`held`'s \"apart\")"))
    return out


D1_SPACES = [0x2003] + [c for c in range(0x2000, 0x200B) if c != 0x2003]
D1_LINES = (("a form feed", "Q01 a\x0cb"), ("U+0085", "Q02 a\x85b"), ("U+2028", "Q03 a\u2028b"),
            ("U+2029", "Q04 a\u2029b"), ("U+2003, then U+2000 to U+200A", "Q05 " + " ".join(f"a{chr(c)}b"
                                                                                           for c in D1_SPACES)),
            ("U+202F", "Q06 a\u202fb"), ("U+205F", "Q07 a\u205fb"), ("U+3000", "Q08 a\u3000b"),
            ("U+1680", "Q09 a\u1680b"), ("a tab beside a line break", "Q10 a\t\\\nb"),
            ("two spaces in a code span", "Q11 `a  b`"), ("a code span over two lines", "Q12 `a\nb`"))
D1_FILE = BEFORE + "\n\n".join(line for _, line in D1_LINES) + "\n" + AFTER
WHITE_WORDS = " one\ttwo three\u00a0four five  six"
CLASSES = (("punctuation", "a, b; c: d! e? f' g\" (h) / i"), ("letters beyond ASCII", "caf\u00e9 na\u00efve"),
           ("a combining mark", "e\u0301"), ("U+1F600", "\U0001F600"),
           ("a joiner sequence", "\U0001F468\u200d\U0001F469"), ("FR's two indicators", "\U0001F1EB\U0001F1F7"),
           ("a format character", "zw\u200bsp"), ("symbols", "\u20ac \u00a9"), ("a tab", "a\tb"),
           ("a non-breaking space", "a\u00a0b"), ("two spaces", "a  b"), ("U+2003", "a\u2003b"))
CLASSES_FILE = (BEFORE + "# Heading of the classes\n\n" + "\n\n".join(f"P{n:02d} alpha beta." for n in range(1, 13))
                + "\n\n" + "\n".join(f"* I{n:02d} alpha beta" for n in range(1, 13)) + "\n" + AFTER)


def _u16(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _classes_in(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    """Each class inside paragraph Pn after `alpha`, at Pn's end and at item In's end, one batch, the last place
    first."""
    at = []
    for n, (_, chars) in enumerate(CLASSES, 1):
        at += [(d.end(f"P{n:02d} alpha"), " " + chars), (d.para(f"P{n:02d} alpha beta.")[1], " " + chars),
               (d.para(f"I{n:02d} alpha beta")[1], " " + chars)]
    return [ins(i, text) for i, text in sorted(at, key=lambda x: -x[0])]


def _classes_new(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    """Each class as a new paragraph after Pn (`\\n\\nw`) and as a new item after In (`\\nw` and
    createParagraphBullets over it), one batch, the last place first."""
    at = []
    for n, (_, chars) in enumerate(CLASSES, 1):
        end = d.para(f"I{n:02d} alpha beta")[1]
        at.append((end, [ins(end, "\n" + chars), bullets(end + 1, end + 1 + _u16(chars), "BULLET_DISC_CIRCLE_SQUARE")]))
        at.append((d.para(f"P{n:02d} alpha beta.")[1], [ins(d.para(f"P{n:02d} alpha beta.")[1], "\n\n" + chars)]))
    return [r for _, reqs in sorted(at, key=lambda x: -x[0]) for r in reqs]


def item_d1() -> list[dict]:
    pa = _case("PA-001")
    shown = WHITE_WORDS.replace("\t", "\\t").replace("\u00a0", "\\u00a0")
    names = ", ".join(name for name, _ in CLASSES)
    return [
        M("D1 (a) imported", D1_FILE, OWN + ": a paragraph for each white space the reading folds, `Q01` to `Q12`, "
          "between the two paragraphs every case has", []),
        P("D1 (a) U+2003 made a plain space", D1_FILE, OWN + ": the file of D1 (a)", [
            sync_step("write", "the U+2003 of `Q05` made a plain space in the file, then `md2gdoc sync`",
                      _swap("a\u2003b", "a b")), *tail()], offline="parse",
            expect="nothing written where Google folds U+2003 to a space; else the announced whole replace"),
        P("D1 (b) a tab, a non-breaking space and two spaces by insertText, then a word beside each", pa,
          "cases.py, PA-001", [
              doc_step("insert", f"`insertText` of `{shown}` at the end of `Para before the block.`, one batch; the "
                       "file then holds the same words, and the state is made again from the settled read",
                       lambda d, f: [ins(d.para("Para before the block.")[1], WHITE_WORDS)],
                       restate=_swap("Para before the block.", "Para before the block." + WHITE_WORDS)),
              sync_step("write", "a word beside each changed in the file, `two` made `deux`, `four` made `quatre`, "
                        "`six` made `sept`, then `md2gdoc sync`",
                        _swap(WHITE_WORDS, WHITE_WORDS.replace("two", "deux").replace("four", "quatre")
                              .replace("six", "sept"))), *tail()], case="PA-001",
            expect="requests that keep each white space (WRITTEN_WHITE), or the announced whole replace by "
                   "`_insert_classes`; the closing check passes"),
        M("D1 (c) the classes inside a paragraph and at the ends", CLASSES_FILE, OWN + ": a heading, twelve "
          "paragraphs `P01 alpha beta.` and a list of twelve items `I01 alpha beta`", [
              S("inserts", f"one batch of `insertText`: each class ({names}), after a space, inside paragraph Pn after "
                "`alpha`, at Pn's end and at item In's end, the last place first", _classes_in)]),
        M("D1 (d) the classes as a new paragraph and a new item", CLASSES_FILE, OWN + ": the file of D1 (c)", [
            S("new units", "one batch: each class as a new paragraph after Pn, `insertText` of `\\n\\n` and the class "
              "at Pn's end, and as a new item after In, `insertText` of `\\n` and the class at In's end then "
              "`createParagraphBullets` BULLET_DISC_CIRCLE_SQUARE over it, the last place first", _classes_new)])]


D6_FILE = (BEFORE + "Alpha para words.\n\n## Beta heading words\n\n* Gamma item words\n* Delta item words\n\n"
           "| Head one | Head two |\n| --- | --- |\n| Cell one | Cell two |\n\n> Quote words here.\n" + AFTER)
D6_PLACES = (("Alpha para words.", "\u00a0", "\t"), ("Beta heading words", "\t", "  "),
             ("Gamma item words", "  ", "\u00a0"), ("Cell one", "\u00a0", "\t"), ("Quote words here.", "\t", "  "))
D6_IMPORTED = (BEFORE + "\u00a0Alpha para words.\t\n\n## \tBeta heading words  \n\n*   Gamma item words\u00a0\n"
               "* Delta item words\n\n| Head one | Head two |\n| --- | --- |\n| \u00a0Cell one\t | Cell two |\n\n"
               "> \tQuote words here.  \n" + AFTER)
D6_WORDS = (("Alpha para words.", "Alef para wordz."), ("Beta heading words", "Bet heading wordz"),
            ("Gamma item words", "Gimel item wordz"), ("Cell one", "Celz onz"),
            ("Quote words here.", "Quotz words herz."))
WS_NAME = {"\u00a0": "a non-breaking space", "\t": "a tab", "  ": "two spaces"}


def _typed(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    at = []
    for needle, first, last in D6_PLACES:
        a, b, _ = d.para(needle)
        at += [(b, last), (a, first)]
    return [ins(i, text) for i, text in sorted(at, key=lambda x: -x[0])]


def _d6_words(text: str) -> str:
    for old, new in D6_WORDS:
        text = _swap(old, new)(text)
    return text


def item_d6() -> list[dict]:
    typed = "; ".join(f"`{n}` {WS_NAME[a]} first and {WS_NAME[b]} last" for n, a, b in D6_PLACES)
    what = f"`insertText` of white space first and last in a paragraph, a heading, an item, a cell and a quote: {typed}"
    return [M("D6 (a) typed by the API", D6_FILE, OWN + ": a paragraph, a heading, an item, a table and a quote, "
              "between the two paragraphs every case has", [S("typed", what + ", one batch, the last place first",
                                                              _typed)]),
            P("D6 (a) typed, then a word beside each changed in the file", D6_FILE, OWN + ": the file of D6 (a)", [
                doc_step("typed", what + ", one batch; the file unchanged, the state made again from the settled "
                         "read, as a sync that carried the edit leaves it, since the reading drops white space at a "
                         "unit's edge", _typed, restate=lambda text: text),
                sync_step("write", "the word beside each white space changed in the file: "
                          + ", ".join(f"`{a}` made `{b}`" for a, b in D6_WORDS) + ", then `md2gdoc sync`",
                          _d6_words), *tail()],
              expect="requests that keep the Doc's white space at each edge (`_doc_edges`); the second sync quiet"),
            M("D6 (b) imported", D6_IMPORTED, OWN + ": the file of D6 (a) with the same white space in it", [])]


M4_LEFT_OUT = "a new footnote or image"


def _writer_tests():
    """tests/test_writer.py and tests/test_docmodel.py, imported when first asked for; the read gap they set is put
    back."""
    keep = md2gdoc.READ_GAP
    import test_docmodel
    import test_writer
    md2gdoc.READ_GAP = keep
    return test_writer, test_docmodel


def m4_files() -> list[tuple[str, int, str, str]]:
    """One file of the fuzz's generator for each row of R6 but one, with the row's edit: (row, seed, the file,
    the file edited), each drawn from its own seed so a run and the tests draw the same."""
    W = _writer_tests()[0]
    out = []
    for row in W.ROWS:
        if row == M4_LEFT_OUT:
            continue
        got, seed = 0, 0
        while got < 1 and seed < 400:
            r = random.Random(f"M4 {row} {seed}")
            made = W.a_file(r)
            edited = W.edited_by(r, made[0], (row,)) if made else None
            if edited is not None:
                out.append((row, seed, made[0], edited))
                got += 1
            seed += 1
    return out


def item_m4() -> list[dict]:
    out, n = [], {}
    for row, seed, text, edited in m4_files():
        n[row] = n.get(row, 0) + 1
        out.append(P(f"M4 {row}, file {n[row]}", text,
                     f"tests/test_writer.py `a_file` and ROWS, seed `M4 {row} {seed}`",
                     [sync_step("write", f"the fuzz's edit of the row \"{row}\" made in the file, then `md2gdoc sync`",
                                _fixed(edited)), *tail(None, None)], seen=None, offline="parse",
                     expect="the way the fuzz's model gives (`offline`)"))
    return out


M5_CASES = ("PA-001", "HD-001", "LI-001", "LI-002", "TL-001", "CB-001", "TB-001", "BQ-001", "EM-001", "LK-001",
            "FN-001", "IM-001")
M5_EDITS = ("F01", "F03")


def item_m5() -> list[dict]:
    out = []
    for cid in M5_CASES:
        for eid in M5_EDITS:
            got = _record_edit(cid, eid)
            if got is None:
                continue
            edited, kind = got
            out.append(P(f"M5 {cid} {eid}", _case(cid), f"cases.py, {cid}; the edit the record's", [
                sync_step("write", f"the record's file edit {eid} of {cid} ({kind}), then `md2gdoc sync`",
                          _fixed(edited)), *tail()], case=cid, runs=("A",), offline="case",
                expect="the way and the Doc tests/test_writer.py `Record` gives offline (`offline`)"))
    return out


STAGE_2 = {
    "M7": {"stage": 2, "title": "the config file", "make": item_m7, "docs": 4,
           "asked": "The config file: written by the first real command, read back, read lacking a key, a value "
                    "changed (tick: replace) and a tick synced."},
    "M8": {"stage": 2, "title": "the footer by the writer's requests on a live id", "make": item_m8, "docs": 4,
           "asked": "R8's first clause on a live Doc id (the record masks ids): the footer written by the writer's "
                    "requests, its link the Doc's own, on an id with `_` beside `-`."},
    "M6": {"stage": 2, "title": "the take-over of a Doc release 0.1.0's rules made", "make": item_m6, "docs": 8,
           "asked": "The take-over (R9) live: a Doc release 0.1.0's rules made, with two comments on it, synced with "
                    "TAKE_OVER on: the whole replace announced, the comments carried, the state of rules 2, then a "
                    "Doc edit carried. PA-001, CB-001, TL-001, TB-001."},
    "D3": {"stage": 2, "title": "front matter", "make": item_d3, "docs": 12,
           "asked": "Front matter: each of FM-001's file edits of its front matter (F01, F03, F05, F07, F11, F37) "
                    "synced with md2gdoc's writer: the announced whole replace; read back the export, the second "
                    "sync quiet, then a word of `Para after the block.` changed in the Doc and synced."},
    "W10": {"stage": 2, "title": "a tick in the file against a word in the Doc", "make": item_w10, "docs": 6,
            "asked": "TL-001: a box ticked in the file and a word changed in the same item in the Doc, one sync (F62 "
                     "on a task line). Read back: the conflict md2gdoc writes, then each of the three answers "
                     "synced."},
    "D8b": {"stage": 2, "title": "a blank line between a bullet item and a box item, added and taken out",
            "make": item_d8b, "docs": 20,
            "asked": "D8 part (b): the blank line added and taken out in the file and synced (today the announced "
                     "whole replace, \"a blank line between two items\"): read back the export. Files: `* a\\n\\n* [ ] "
                     "b`, `* a\\n* [ ] b`, `+ a\\n\\n+ [ ] b`, `1. a\\n\\n2. [ ] b` and `* [ ] a\\n\\n* b`."},
    "D1": {"stage": 2, "title": "white space the reading folds, and the classes of an insert", "make": item_d1,
           "docs": 10,
           "asked": "A file of a paragraph for each white space the reading folds, imported, then one changed to a "
                    "plain space; insertText of `a\\tb`, `a\\u00a0b` and `a  b` in a paragraph's words, then a word "
                    "beside each changed in the file and synced; one insert of each class of character inside a "
                    "paragraph and at a paragraph's and an item's end, and as a new paragraph and a new item."},
    "D6": {"stage": 2, "title": "white space first or last in a unit", "make": item_d6, "docs": 6,
           "asked": "A paragraph, a heading, an item, a table cell and a quote. (a) Typed by the API in each, first "
                    "and last: a non-breaking space, a tab, two spaces; then a word changed beside each in the file "
                    "and synced, the second sync quiet. (b) The same white space in a file imported."},
    "M4": {"stage": 2, "title": "the fuzz's rows on Docs Google imported", "make": item_m4, "docs": 34,
           "asked": "The fuzz's rows on Docs Google imported of generated files: tests/test_writer.py ROWS, one file "
                    "per row of the generator (`a_file`) sent by files.create, one edit each, then the second sync "
                    "and a Doc edit. A sample: 17 rows x 1 file."},
    "M5": {"stage": 2, "title": "the record's tool layer through the writer, a first slice", "make": item_m5,
           "docs": 22, "runs": 1,
           "asked": "A sample of the CORE edits, F01 and F03, on PA-001, HD-001, LI-001, LI-002, TL-001, CB-001, "
                    "TB-001, "
                    "BQ-001, EM-001, LK-001, FN-001 and IM-001, one run each, each compared with the way and the "
                    "result tests/test_writer.py `Record` gives offline for that case and edit."},
}
ITEMS.update(STAGE_2)


# ---- stage 3: the request shapes not yet measured

def swap(old: str, new: str):
    """A change of the file as `edit(text, doc)`: `old` made `new` once."""
    def edit(text: str, d: pilot.Doc) -> str:
        if old not in text:
            raise NoPlace(f"the export holds no {old!r}")
        return text.replace(old, new, 1)
    return edit


def from_export(edit):
    """The requests md2gdoc's writer plans (`writer`) for a change of the file, where the file is the Doc's export as
    read before the step and `edit(export, doc)` the file after it."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        before = CURRENT["export"]
        return writer(before, edit(before, d))(d, f)
    return plan


def unless_in(words: str, plan):
    """A step sent only where the Doc does not hold `words` yet: where the writer's step before planned none."""
    def guarded(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        if words in d.text:
            raise NoPlace("the step before wrote it")
        return plan(d, f)
    return guarded


def cleared(start: int, end: int, field: str) -> dict:
    """`updateTextStyle` with the field named and an empty text style: the style taken off."""
    return {"updateTextStyle": {"range": {"startIndex": start, "endIndex": end}, "textStyle": {}, "fields": field}}


def named(start: int, end: int, style: str) -> dict:
    return {"updateParagraphStyle": {"range": {"startIndex": start, "endIndex": end},
                                     "paragraphStyle": {"namedStyleType": style}, "fields": "namedStyleType"}}


def table_of(d: pilot.Doc) -> dict:
    for el in d.doc["body"]["content"]:
        if "table" in el:
            return el
    raise NoPlace("the Doc holds no table")


def cell_at(table: dict, row: int, col: int) -> dict:
    return {"tableStartLocation": {"index": table["startIndex"]}, "rowIndex": row, "columnIndex": col}


PRESET = "BULLET_DISC_CIRCLE_SQUARE"
BOX = "BULLET_CHECKBOX"


def written(case: str, old: str, new: str, label: str) -> dict:
    """A measurement of one file edit of a case, the step the requests md2gdoc's writer plans for it."""
    text = _case(case)
    if old not in text:
        raise ValueError(f"{case} holds no {old!r}")
    after = text.replace(old, new, 1)
    return {**case_m(f"{label} {case}", case, [
        S("write", f"the file's `{old.strip()[:60]}` made `{new.strip()[:80]}`: the requests md2gdoc's plan_b plans "
          "for it on the Doc as read, one batch", writer(text, after))]), "target": after}


def item_m1() -> list[dict]:
    out = [
        written("PA-001", "Para before the block.\n", "Para before the block.\n\nDelta **bold** words.\n",
                "M1 (a) a new paragraph with a bold word,"),
        written("EM-001", "Para before the block.\n", "Para before the block.\n\nDelta **bold** words.\n",
                "M1 (a) a new paragraph with a bold word,"),
        written("PA-001", "Para before the block.\n", "Para before the block.\n\n## Delta *em* heading\n",
                "M1 (b) a new heading with an em word,"),
        written("EM-001", "Para before the block.\n", "Para before the block.\n\n## Delta *em* heading\n",
                "M1 (b) a new heading with an em word,"),
        written("LI-001", "- Gamma item three\n", "- Gamma item three\n\nDelta para words.\n",
                "M1 (c) a new paragraph after the last item,"),
        written("TL-001", "- [ ] Gamma task three\n", "- [ ] Gamma task three\n\nDelta para words.\n",
                "M1 (c) a new paragraph after the last item,"),
        written("PA-001", "Para before the block.\n", "Para before the block.\n\n* Delta item\n",
                "M1 (d) a new bullet list, no list beside,"),
        written("PA-001", "Para before the block.\n", "Para before the block.\n\n- [ ] Delta box\n",
                "M1 (d) a new box list, no list beside,"),
    ]
    for where, item in (("Gamma", "Gamma task three"), ("Beta", "Beta task two")):
        out.append(case_m(f"M1 (e) TL-001, the tool's `[x] ` on {where}", "TL-001", [
            S("literal", f"the tool's literal tick: `insertText` of `[x] ` at the start of `{item}`, as the writer "
              "writes a tick", lambda d, f, item=item: [ins(d.para(item)[0], "[x] ")]),
            S("untick both", f"one batch: the `[x] ` before `{item}` deleted, then R6's untick pair over `Beta task "
              "two`, `deleteParagraphBullets` then `createParagraphBullets` BULLET_CHECKBOX, its newline left out",
              lambda d, f, item=item: _untick_both(d, item))]))
    out += [
        written("PA-001", "Alpha line one\nbeta line two", "* Alpha line uno beta line two",
                "M1 (f) a word changed and the paragraph made an item,"),
        written("PA-001", "Para before the block.", "* Para before the blok.",
                "M1 (f) the first paragraph's word changed and made an item,"),
        written("PA-001", "Alpha line one\nbeta line two", "## Alpha line uno beta line two",
                "M1 (g) a word changed and the paragraph made a heading,"),
        written("PA-001", "Para before the block.", "## Para before the blok.",
                "M1 (g) the first paragraph's word changed and made a heading,"),
        written("CB-001", "beta = 2\ngamma = 3\n", "", "M1 (h) two code lines deleted with the break before,"),
        written("CB-001", "alpha = 1\nbeta = 2\ngamma = 3\n", "alpha = 9\nbeta = 2\ngamma = 3\ndelta = 4\n",
                "M1 (h) a code line added after the last and an earlier one changed,"),
        written("LI-001", "- Alpha item one\n- Beta item two\n- Gamma item three\n",
                "- Beta item two\n- Gamma item three\n- Alpha item one\n", "M1 (i) an item moved to the end,"),
        written("TL-001", "- [x] Beta task two\n- [ ] Gamma task three\n",
                "- [ ] Gamma task three\n- [x] Beta task two\n",
                "M1 (i) the ticked item moved to the end, which plan_b writes as the open item after it moved up,"),
        written("TB-001", "| alpha cell | one |", "| delta cell | uno |", "M1 (j) two cells of a row changed,"),
        written("TB-001", "| gamma cell | three |", "| gamma cellz | threez |",
                "M1 (j) two cells of the last row changed,"),
    ]
    return out


def _untick_both(d: pilot.Doc, item: str) -> list[dict]:
    """The `[x] ` at the start of `item`'s paragraph deleted, then the pair over `Beta task two` at its indexes
    after that delete."""
    if not d.para_text(item).startswith("[x] "):
        raise NoPlace(f"`{item}` shows no `[x] `")
    a = d.para(item)[0]
    b0, b1 = d.para("Beta task two")[:2]
    b1 -= 4 if b0 == a else 0
    return [cut(a, a + 4), no_bullets(b0, b1), bullets(b0, b1, BOX)]


M3_LEAD = BEFORE + "**Alpha bold** words one.\n\n[Alpha link](https://example.com/page-one) words two.\n" + AFTER
M3_STYLED = BEFORE + ("A line with **alpha bold**, *beta italic*, `gamma code` and [delta link](https://example.com/"
                      "page-one) words.\n") + AFTER


def item_m3() -> list[dict]:
    return [
        case_m("M3 a heading's bold taken off and put back, HD-005", "HD-005", [
            S("bold off", "`updateTextStyle` `bold` false over the heading's words `Alpha heading here`",
              lambda d, f: [styled(d.start("Alpha heading here"), d.end("Alpha heading here"), {"bold": False})],
              sure=False),
            S("bold on", "`updateTextStyle` `bold` true over the same words",
              lambda d, f: [styled(d.start("Alpha heading here"), d.end("Alpha heading here"), {"bold": True})],
              sure=False)]),
        case_m("M3 a style one space after a link, LK-001", "LK-001", [
            S("bold", "`updateTextStyle` `bold` over `in`, one space after the link `alpha link`",
              lambda d, f: [styled(d.start(" in it.") + 1, d.start(" in it.") + 3, {"bold": True})], sure=False)]),
        M("M3 an insert at a paragraph's start before bold words and before a link", M3_LEAD,
          OWN + ": a paragraph opening with bold words and one opening with a link", [
              S("insert", "`insertText` of `Delta ` at the very start of `Alpha bold words one.` and of `Alpha link "
                "words two.`, one batch, the last place first",
                lambda d, f: [ins(d.para("Alpha link")[0], "Delta "), ins(d.para("Alpha bold")[0], "Delta ")])]),
        case_m("M3 an insert right after a link, LK-001", "LK-001", [
            S("insert", "`insertText` of `s delta` at the index right after the link's last character, inside its "
              "paragraph", lambda d, f: [ins(d.end("alpha link"), "s delta")])]),
        M("M3 the named style set over styled words", M3_STYLED,
          OWN + ": a paragraph holding bold, italic, a code span and a link", [
              S("heading", "`updateParagraphStyle` HEADING_2 over the paragraph `A line with ...`",
                lambda d, f: [named(*d.para("A line with")[:2], "HEADING_2")], sure=False),
              S("normal", "`updateParagraphStyle` NORMAL_TEXT over it again",
                lambda d, f: [named(*d.para("A line with")[:2], "NORMAL_TEXT")], sure=False)])]


def item_c4() -> list[dict]:
    out = []
    for case, label in (("HD-001", "after a heading, at the body's end"), ("CB-001", "after a code block")):
        text = _case(case)
        one = text.replace("Para after the block.", "## Para after the block.")
        two = one.replace("## Para after the block.", "### Para after the block.")
        out.append({**case_m(f"C4 `Para after the block.` made `##`, then `###`, {case}", case, [
            S("##", f"`Para after the block.`, {label}, made `## ` in the file: the requests md2gdoc's plan_b plans",
              writer(text, one), sure=False),
            S("###", "`##` made `###` in the file: the requests md2gdoc's plan_b plans on the Doc as read",
              from_export(_deeper("Para after the block.")), sure=False)]),
            "target": two})
    for case, label in (("PA-001", "an empty paragraph after it"), ("CB-001", "an empty paragraph and a code block "
                                                                              "after it")):
        out.append(written(case, "Para before the block.\n", "Para before the block.\n\n- [ ] Delta box\n",
                           f"C4 a new box list after a paragraph with {label},"))
    out.append(written("PA-001", "Para before the block.\n", "Para before the block.\n\nDelta one.\n\nDelta two.\n",
                       "C4 two new paragraphs in one insert,"))
    return out


def _deeper(needle: str):
    """The export's heading line holding `needle` one level deeper: Google exports a heading's words bold, so the
    line is matched by its words, not by the file's form."""
    def edit(text: str, d: pilot.Doc) -> str:
        lines = text.split("\n")
        k = next((i for i, line in enumerate(lines) if needle in line and line.startswith("#")), None)
        if k is None:
            raise NoPlace(f"the export holds no heading of {needle!r}")
        lines[k] = "#" + lines[k]
        return "\n".join(lines)
    return edit


M2_EDITS = (("BQ-002", "Beta inner quote", "inner", "inside"), ("BQ-004", "Beta item two", "two", "deux"),
            ("BQ-005", "Beta paragraph two", "two", "deux"), ("CB-372", "beta = 2", "2", "5"),
            ("CB-351", "A heading", "heading", "headline"))


def item_m2() -> list[dict]:
    out = []
    for case, needle, word, new in M2_EDITS:
        m = case_m(f"M2 {case} a word changed", case, [
            S("word", f"`{word}` of `{needle}` made `{new}` by the requests the writer sends for a word "
              "(`deleteContentRange`, `insertText`), one batch", word_edit(needle, word, new))])
        if case == "CB-372":
            m["seen"] = "Quote after."
        out.append({**m, "target": _case(case).replace(needle, needle.replace(word, new), 1)})
    out.append(case_m("M2 LI-003 the bullet taken off the first item, then a word changed in the next", "LI-003", [
        S("no bullet", "`deleteParagraphBullets` over `Alpha item one`, as the record's LI-003 D35",
          lambda d, f: [no_bullets(*d.para("Alpha item one")[:2])]),
        S("word", "`two` of `Beta item two` made `deux` (`deleteContentRange`, `insertText`), one batch",
          word_edit("Beta item two", "two", "deux"))]))
    return out


W11 = (("EM-001", "alpha bold", "bold", {"bold": False}, "delta"),
       ("EM-001", "beta italic", "italic", {"italic": False}, "zeta"),
       ("ST-001", "alpha struck", "strikethrough", {"strikethrough": False}, "delta"),
       ("CS-001", "alpha code", "weightedFontFamily", None, "delta"),
       ("LK-001", "alpha link", "link", None, "delta"))


def _style_off(start: int, end: int, field: str, value) -> dict:
    return styled(start, end, value) if value else cleared(start, end, field)


def item_w11() -> list[dict]:
    out = []
    for case, words, field, value, new in W11:
        how = f"`{field}` false" if value else f"`fields` `{field}` with an empty text style"
        first = words.split()[0]
        out.append(case_m(f"W11 {field} taken off words not just inserted, {case}", case, [
            S("off", f"`updateTextStyle` {how} over `{words}`",
              lambda d, f, w=words, fl=field, v=value: [_style_off(d.start(w), d.end(w), fl, v)], sure=False)]))
        out.append(case_m(f"W11 {field} taken off words inserted in the run, {case}", case, [
            S("off", f"one batch: `{first}` of `{words}` deleted, `{new}` put in at its index, then "
              f"`updateTextStyle` {how} over `{new}` (EM-001 raw D01's shape)",
              lambda d, f, w=words, fl=field, v=value, n=new, k=len(first): [
                  cut(d.start(w), d.start(w) + k), ins(d.start(w), n),
                  _style_off(d.start(w), d.start(w) + _u16(n), fl, v)])]))
    return out


W3_TASKS = BEFORE + "- [ ] Alpha task one\n  - [x] Beta task two\n- [ ] Gamma task three\n" + AFTER


def _w3(kind: str, cand: str):
    """The requests of W3's two candidates: `pair`, deleteParagraphBullets first; `tabs`, the depth by leading tabs
    and createParagraphBullets alone (release A's probe 2)."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        if kind == "nest":
            a, b = d.para("Delta item four")[:2]
            tail_ = [ins(a, "\t"), bullets(a, b + 1, PRESET)]
            return ([no_bullets(a, b)] if cand == "pair" else []) + tail_
        if kind == "out":
            a, b = d.para("Beta item two")[:2]
            return ([no_bullets(a, b)] if cand == "pair" else []) + [bullets(a, b, PRESET)]
        if kind == "new":
            b = d.para("Beta item two")[1]
            n = _u16("Delta item new")
            if cand == "pair":
                return [ins(b, "\nDelta item new"), no_bullets(b + 1, b + 1 + n), ins(b + 1, "\t"),
                        bullets(b + 1, b + 2 + n, PRESET)]
            return [ins(b, "\n\tDelta item new"), bullets(b + 1, b + 2 + n, PRESET)]
        if kind == "untick":
            a, b = d.para("Beta task two")[:2]
            if cand == "pair":
                return [no_bullets(a, b), bullets(a, b, BOX)]
            return [no_bullets(a, b), ins(a, "\t"), bullets(a, b + 1, BOX)]
        a, b = d.para("Beta item two")[:2]  # "box"
        return ([no_bullets(a, b)] if cand == "pair" else []) + [bullets(a, b, BOX)]
    return plan


W3_WORDS = {
    "pair": {"nest": "`deleteParagraphBullets` over the item, a tab put at its start, then `createParagraphBullets` "
                     f"{PRESET} over it and the tab",
             "out": f"`deleteParagraphBullets`, then `createParagraphBullets` {PRESET}, over the item",
             "new": f"`insertText` of `\\nDelta item new` at `Beta item two`'s end, `deleteParagraphBullets` over the "
                    f"new item, a tab put at its start, then `createParagraphBullets` {PRESET} over it",
             "untick": "R6's pair over the nested ticked item: `deleteParagraphBullets`, then "
                       "`createParagraphBullets` BULLET_CHECKBOX",
             "box": "`deleteParagraphBullets`, then `createParagraphBullets` BULLET_CHECKBOX, over the item"},
    "tabs": {"nest": f"a tab put at the item's start, then `createParagraphBullets` {PRESET} over it and the tab, no "
                     "`deleteParagraphBullets`",
             "out": f"`createParagraphBullets` {PRESET} over the item alone, no `deleteParagraphBullets`",
             "new": f"`insertText` of `\\n\\tDelta item new` at `Beta item two`'s end, then `createParagraphBullets` "
                    f"{PRESET} over the new item and its tab",
             "untick": "`deleteParagraphBullets`, a tab put at the item's start for its depth, then "
                       "`createParagraphBullets` BULLET_CHECKBOX over it and the tab",
             "box": "`createParagraphBullets` BULLET_CHECKBOX over the item alone, no `deleteParagraphBullets`"}}


def item_w3() -> list[dict]:
    edits = (("nest", "LI-003", "`Delta item four` nested by one level"),
             ("out", "LI-003", "`Beta item two` brought out to the first level"),
             ("new", "LI-001", "a new item one level deeper than the item before it"),
             ("untick", None, "a nested ticked item unticked"),
             ("box", "LI-001", "`Beta item two` of a bullet list made a box"))
    out = []
    for kind, case, what in edits:
        for cand in ("pair", "tabs"):
            name = f"W3 {what}, {'the pair' if cand == 'pair' else 'leading tabs'}"
            step = S(kind, W3_WORDS[cand][kind] + ", one batch", _w3(kind, cand), sure=False)
            out.append(case_m(name, case, [step]) if case else
                       M(name, W3_TASKS, OWN + ": a task list whose ticked item is nested", [step]))
    return out


W4_LISTS = (("LI-002", "Alpha item one", "Gamma item three"), ("LI-007", "Alpha item one", "Beta item two"),
            ("LI-006", "Alpha item one", "Beta item two"))


def item_w4() -> list[dict]:
    out = []
    for case, first, last in W4_LISTS:
        out += [
            case_m(f"W4 {case} a new item after the first", case, [
                S("new", f"`insertText` of `\\nDelta item new` at the end of `{first}`",
                  lambda d, f, x=first: [ins(d.para(x)[1], "\nDelta item new")])]),
            case_m(f"W4 {case} a new item before the last", case, [
                S("new", f"`insertText` of `Delta item new\\n` at the start of `{last}`",
                  lambda d, f, x=last: [ins(d.para(x)[0], "Delta item new\n")])]),
            case_m(f"W4 {case} a new item at the end", case, [
                S("new", f"`insertText` of `\\nDelta item new` at the end of `{last}`",
                  lambda d, f, x=last: [ins(d.para(x)[1], "\nDelta item new")])]),
            {**case_m(f"W4 {case} an item's words changed", case, [
                S("write", "`Beta item two` made `Beta item deux` in the file: the requests md2gdoc's plan_b plans",
                  writer(_case(case), _case(case).replace("Beta item two", "Beta item deux")))]),
             "target": _case(case).replace("Beta item two", "Beta item deux")}]
    return out


TB3 = (BEFORE + "| Name | Value | Note |\n| --- | --- | --- |\n| alpha cell | one | first |\n"
       "| gamma cell | three | third |\n" + AFTER)


def _row_added(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    t = table_of(d)
    rows = t["table"]["tableRows"]
    end, n = rows[-1]["endIndex"], len(rows[-1]["tableCells"])
    words = ("delta cell", "four", "fourth")[:n]
    return [{"insertTableRow": {"tableCellLocation": cell_at(t, len(rows) - 1, 0), "insertBelow": True}}] + \
        [ins(end + 2 + 2 * k, words[k]) for k in reversed(range(n))]


def _column_added(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    t = table_of(d)
    rows = t["table"]["tableRows"]
    n = len(rows[0]["tableCells"])
    words = ["Extra"] + [f"extra {r}" for r in range(1, len(rows))]
    return [{"insertTableColumn": {"tableCellLocation": cell_at(t, 0, n - 1), "insertRight": True}}] + \
        [ins(rows[r]["endIndex"] + 2 * r + 1, words[r]) for r in reversed(range(len(rows)))]


def item_w5() -> list[dict]:
    edits = (("a row added and filled", "`insertTableRow` below the last row, then `insertText` of each new cell's "
              "words, the last cell first, at the indexes an empty row's cells take", _row_added),
             ("a column added and filled", "`insertTableColumn` right of the last column, then `insertText` of each "
              "new cell's words, the last row first", _column_added),
             ("the last column deleted", "`deleteTableColumn` of the last column",
              lambda d, f: [{"deleteTableColumn": {"tableCellLocation": cell_at(
                  table_of(d), 0, len(table_of(d)["table"]["tableRows"][0]["tableCells"]) - 1)}}]),
             ("the first body row deleted", "`deleteTableRow` of row 1, the first under the header",
              lambda d, f: [{"deleteTableRow": {"tableCellLocation": cell_at(table_of(d), 1, 0)}}]),
             ("a cell's words made bold", "`updateTextStyle` `bold` over `alpha cell`",
              lambda d, f: [styled(d.start("alpha cell"), d.end("alpha cell"), {"bold": True})]))
    out = []
    for what, words, plan in edits:
        sure = "bold" not in what
        out.append(case_m(f"W5 TB-001 {what}", "TB-001", [S("table", words + ", one batch", plan, sure=sure)]))
        out.append(M(f"W5 three columns {what}", TB3, OWN + ": a table of three columns", [
            S("table", words + ", one batch", plan, sure=sure)]))
    return out


NEW_PARA = "Delta para words."


def _new_after(case: str, what: str) -> dict:
    return {**case_m(f"W2 a new paragraph after {what}, {case}", case, [
        S("new", f"`insertText` of `{NEW_PARA}\\n\\n` at the start of `{SEEN}`: the new paragraph and the empty "
          "paragraph after it, as the import puts them, one batch", lambda d, f: [ins(d.para(SEEN)[0],
                                                                                       NEW_PARA + "\n\n")])]),
            "target": _case(case).replace(SEEN, NEW_PARA + "\n\n" + SEEN, 1)}


def _footer_lines(d: pilot.Doc) -> list[str]:
    return [md2gdoc.FOOTER_MARK + CLOCK.format(0), "`case.md`",
            f"https://docs.google.com/document/d/{d.doc['documentId']}/edit"]


def _footer_on(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    pa = _case("PA-001")
    return writer(pa, md2gdoc.with_footer(pa, md2gdoc.Footer(_footer_lines(d), 0)))(d, f)  # the label recorded


def _footer_off_raw(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    if "Read-only Footer" not in d.text:  # either label, the heading or the old paragraph
        raise NoPlace("the Doc holds no footer")
    if md2gdoc.split_footer(CURRENT["export"], d.doc["documentId"])[1] is None:
        raise NoPlace("md2gdoc reads no footer in the export")
    return [cut(d.para(SEEN)[1], d.last())]


def item_w2() -> list[dict]:
    pa = _case("PA-001")
    out = [_new_after("HD-001", "a heading"), _new_after("CB-001", "a code block"), _new_after("TB-001", "a table"),
           _new_after("BQ-001", "a quote"), _new_after("TH-001", "a rule"), _new_after("IM-001", "an image"),
           {**case_m("W2 a paragraph first in the Doc, PA-001", "PA-001", [
               S("new", "`insertText` of `Delta first words.\\n\\n` at index 1, with the empty paragraph after it",
                 lambda d, f: [ins(1, "Delta first words.\n\n")])]),
            "target": "Delta first words.\n\n" + pa},
           {**case_m("W2 a heading made a paragraph, HD-001", "HD-001", [
               S("paragraph", "one batch: `updateParagraphStyle` NORMAL_TEXT over `Alpha heading here`, then "
                 "`insertText` of `\\n` at its newline, the empty paragraph a paragraph has after it",
                 lambda d, f: [named(*d.para("Alpha heading here")[:2], "NORMAL_TEXT"),
                               ins(d.para("Alpha heading here")[1], "\n")])]),
            "target": _case("HD-001").replace("## Alpha heading here", "Alpha heading here")},
           {**case_m("W2 a code block deleted whose closing mark a heading shares, CB-351", "CB-351", [
               S("delete", "`deleteContentRange` from the empty paragraph after `Para before the block.` to the "
                 "first character of `A heading`, the code block's closing mark with it",
                 lambda d, f: [cut(d.para("Para before the block.")[2], d.start("A heading"))])]),
            "target": _case("CB-351").replace("```python\nalpha = 1\nbeta = 2\ngamma = 3\n```\n\n", "")},
           {**M("W2 a code block deleted that a code block follows, CB-024", _case("CB-024"), "cases.py, CB-024", [
               S("delete", "`deleteContentRange` from the start of `alpha = 1`'s paragraph to the start of "
                 "`gamma = 3`'s, the first block's closing mark with it",
                 lambda d, f: [cut(d.para("alpha = 1")[0], d.para("gamma = 3")[0])])], seen="delta = 4",
                case="CB-024"), "target": "```text\ngamma = 3\ndelta = 4\n```\n"},
           {**case_m("W2 the Doc's last paragraph deleted, PA-001", "PA-001", [
               S("delete", f"`deleteContentRange` from `beta line two`'s newline to the body's last newline, which "
                 f"stays: the empty paragraph and `{SEEN}` gone", lambda d, f: [cut(d.para("beta line two")[1],
                                                                                    d.last())])]),
            "target": pa.replace("\n\nPara after the block.\n", "\n")},
           case_m("W2 the footer created on a Doc with none, then removed, PA-001", "PA-001", [
               S("footer on", "the footer md2gdoc writes (its label, then the time, the file's path and the Doc's "
                 "link as three items) put after the file's text: the requests md2gdoc's plan_b plans", _footer_on),
               S("footer off", "the footer taken out of the file again: the requests md2gdoc's plan_b plans on the "
                 "Doc as read", from_export(lambda text, d: md2gdoc.split_footer(text, d.doc["documentId"])[0])),
               S("footer off by a range", "only where the writer planned none: `deleteContentRange` from "
                 f"`{SEEN}`'s newline to the body's last newline", _footer_off_raw)])]
    return out


W6 = (("a code block", "\n```python\nqq = 1\n```", ("qq", "rr")),  # the export escapes the `=`: `qq \= 1`
      ("a rule", "\n---", ("Para before the block.", "Para before the blok.")),
      ("a quote", "\n> Delta quote words", ("Delta quote words", "Delta quote wordz")))


def item_w6() -> list[dict]:
    out = []
    for lead, how in (("", "one newline"), ("\n", "two newlines")):
        for what, text, (old, new) in W6:
            out.append(case_m(f"W6 {what} by the literal form after {how}, PA-001", "PA-001", [
                S("literal", f"`insertText` of `{(lead + text).encode('unicode_escape').decode()}` at the end of "
                  "`Para before the block.`", lambda d, f, t=lead + text: [ins(d.para("Para before the block.")[1],
                                                                             t)]),
                S("word", f"`{old}` made `{new}` in the export taken as the file: the requests md2gdoc's plan_b "
                  "plans on the Doc as read", from_export(swap(old, new)))]))
    block = "\n```\nalpha = 1\n\n beta = 2\n\tgamma = 3\n```"
    out.append(case_m("W6 a literal code block holding a blank line and lines opening with a space and a tab, PA-001",
                      "PA-001", [
                          S("literal", f"`insertText` of `{block.encode('unicode_escape').decode()}` at the end of "
                            "`Para before the block.`", lambda d, f: [ins(d.para("Para before the block.")[1],
                                                                          block)]),
                          S("word", "`alpha = 1` made `delta = 1` in the export taken as the file: the requests "
                            "md2gdoc's plan_b plans", from_export(swap("alpha", "delta")))]))
    out.append(case_m("W6 a code block by the literal form after one newline behind the paragraph after a code block, "
                      "CB-001", "CB-001", [
                          S("literal", f"`insertText` of `{W6[0][1].encode('unicode_escape').decode()}` at the end "
                            f"of `{SEEN}`", lambda d, f: [ins(d.para(SEEN)[1], W6[0][1])]),
                          S("word", "`qq` made `rr` in the export taken as the file: the requests md2gdoc's "
                            "plan_b plans", from_export(swap("qq", "rr")))]))
    return out


def _note(d: pilot.Doc) -> tuple[str, dict]:
    notes = d.doc.get("footnotes", {})
    if len(notes) != 1:
        raise NoPlace(f"{len(notes)} footnotes in the Doc, not one")
    return next(iter(notes.items()))


def _note_word(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    fid, note = _note(d)
    for el in note["content"]:
        for e in el.get("paragraph", {}).get("elements", []):
            text = e.get("textRun", {}).get("content", "")
            if "beta" in text:
                a = e.get("startIndex", 0) + _u16(text[:text.find("beta")])  # a 0 is left out of Google's answer
                return [{"deleteContentRange": {"range": {"segmentId": fid, "startIndex": a, "endIndex": a + 4}}},
                        ins(a, "delta", fid)]
    raise NoPlace("no `beta` in the footnote")


def _note_ref(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    for el in d.doc["body"]["content"]:
        for e in el.get("paragraph", {}).get("elements", []):
            if "footnoteReference" in e:
                return [cut(e["startIndex"], e["endIndex"])]
    raise NoPlace("no footnote reference in the body")


def _note_text(offset: int):
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        fid, at = d.new_footnote(f)
        return [ins(at + offset, "Delta note words.", fid)]
    return plan


def item_w8() -> list[dict]:
    new_note = S("footnote", "`createFootnote` at the index after `Alpha line one`'s `one`",
                 lambda d, f: [{"createFootnote": {"location": {"index": d.end("Alpha line one")}}}])
    return [
        case_m("W8 a footnote's words changed, FN-001", "FN-001", [
            S("word", "`beta` of the footnote's text made `delta`: `deleteContentRange` and `insertText` in the "
              "footnote's segment", _note_word)]),
        case_m("W8 a footnote deleted without its paragraph, FN-001", "FN-001", [
            S("delete", "`deleteContentRange` of the footnote reference alone", _note_ref)]),
        case_m("W8 a new footnote and its text by a second batch, PA-001", "PA-001", [
            new_note, S("text", "a second batch: `insertText` of `Delta note words.` in the new footnote's segment, "
                        "before its last newline", _note_text(0))]),
        case_m("W8 a new footnote whose second batch is refused, PA-001", "PA-001", [
            new_note, S("text", "a second batch Google must refuse: `insertText` in the new footnote's segment at an "
                        "index 50 past its end", _note_text(50))]),
        case_m("W8 the literal form of an image line, PA-001", "PA-001", [
            S("literal", "`insertText` of `\\n![delta image](https://example.com/delta.png)` at the end of `Para "
              "before the block.`: text, which Google fetches nothing for",
              lambda d, f: [ins(d.para("Para before the block.")[1],
                                "\n![delta image](https://example.com/delta.png)")])]),
        case_m("W8 a hard break in an item, LI-001", "LI-001", [
            S("break", "`insertText` of `\\u000bsecond line` at the end of `Alpha item one`'s words",
              lambda d, f: [ins(d.para("Alpha item one")[1], "\u000bsecond line")])]),
        case_m("W8 a hard break in a cell, TB-001", "TB-001", [
            S("break", "`insertText` of `\\u000bsecond line` at the end of `alpha cell`'s words",
              lambda d, f: [ins(d.para("alpha cell")[1], "\u000bsecond line")])])]


def _line_after(needle: str, words: str):
    """The file's line holding `needle` followed by a new line of the same list mark and `words`."""
    def edit(text: str, d: pilot.Doc) -> str:
        lines = text.split("\n")
        k = next((i for i, line in enumerate(lines) if needle in line), None)
        if k is None:
            raise NoPlace(f"the export holds no {needle!r}")
        mark = re.match(r"\s*(?:[-*+]|\d+[.)])\s+(?:\\?\[[ xX]\\?\]\s+)?", lines[k])
        lead = re.sub(r"\[[xX]\]", "[ ]", mark.group() if mark else "")
        lead = re.sub(r"\d+", lambda m: str(int(m.group()) + 1), lead)
        return "\n".join(lines[:k + 1] + [lead + words] + lines[k + 1:])
    return edit


def _tick(needle: str):
    def edit(text: str, d: pilot.Doc) -> str:
        lines = text.split("\n")
        k = next((i for i, line in enumerate(lines) if needle in line), None)
        if k is None or "[ ]" not in lines[k]:
            raise NoPlace(f"no open box on the line of {needle!r}")
        lines[k] = lines[k].replace("[ ]", "[x]", 1)
        return "\n".join(lines)
    return edit


W9_ORDERED = BEFORE + "1. [ ] Alpha task one\n2. [x] Beta task two\n3. [ ] Gamma task three\n" + AFTER


def w9_steps() -> list[dict]:
    return [S("untick", "R6's pair over `Beta task two`: `deleteParagraphBullets`, then `createParagraphBullets` "
              "BULLET_CHECKBOX, its newline left out", lambda d, f: [no_bullets(*d.para("Beta task two")[:2]),
                                                                    bullets(*d.para("Beta task two")[:2], BOX)],
              sure=False),
            S("word", "`two` made `deux` in the export taken as the file: the requests md2gdoc's plan_b plans",
              from_export(swap("Beta task two", "Beta task deux"))),
            S("new item", "a new open item `Delta task new` after it in the export taken as the file: the requests "
              "md2gdoc's plan_b plans", from_export(_line_after("Beta task deux", "Delta task new"))),
            S("tick", "`Beta task deux` ticked in the export taken as the file: the requests md2gdoc's plan_b plans "
              "(the literal form under `tick: literal`)", from_export(_tick("Beta task deux")))]


def item_w9() -> list[dict]:
    return [case_m("W9 TL-001: untick, a word, a new item, the tick again", "TL-001", w9_steps()),
            M("W9 an ordered task list: untick, a word, a new item, the tick again", W9_ORDERED,
              OWN + ": an ordered task list, its middle item ticked", w9_steps())]


W7_HAND = ("Para before the block.", "before", "Handed")


def _target(kind: str, name: str, what: str, plan, theirs) -> dict:
    return {**S(name, what, plan, sure=False), "kind": kind, "theirs": theirs}


def item_w7() -> list[dict]:
    pa = _case("PA-001")
    hand = word_edit(*W7_HAND)
    ours = word_edit("Alpha line one", "one", "uno")
    file_edit = _swap("Alpha line one", "Alpha line uno")
    return [
        P("W7 a hand edit between md2gdoc's read and its batch", pa, "cases.py, PA-001", [
            sync_step("write", "`Alpha line one` made `Alpha line uno` in the file, then `md2gdoc sync`; between its "
                      "settled read and its batch the recorder's own API edit stands for a person: `before` of `Para "
                      "before the block.` made `Handed`", file_edit), *tail()], case="PA-001",
          meddle=("before", hand), expect="R1's retry rule: the batch refused, the sync begun again, both changes "
                                         "in the file and the Doc"),
        P("W7 a hand edit right after md2gdoc's batch", pa, "cases.py, PA-001", [
            sync_step("write", "`Alpha line one` made `Alpha line uno` in the file, then `md2gdoc sync`; right after "
                      "its batch the recorder's own API edit stands for a person: `before` of `Para before the "
                      "block.` made `Handed`", file_edit), *tail()], case="PA-001",
          meddle=("after", hand), expect="the state kept as written; the next sync merges the hand edit by R7"),
        case_m("W7 targetRevisionId, the other edit sent between the read and the batch", "PA-001", [
            _target("target stale", "stale", "`one` of `Alpha line one` made `uno` (`deleteContentRange`, "
                    "`insertText`) with `targetRevisionId` the revision read before; between the read and it, the "
                    "other edit with no write control: `before` of `Para before the block.` made `Handed`",
                    ours, hand)]),
        case_m("W7 targetRevisionId, the other edit sent right after the batch", "PA-001", [
            _target("target overtaken", "overtaken", "`one` of `Alpha line one` made `uno` with `targetRevisionId` "
                    "the revision read before; right after it, the other edit with no write control: `before` of "
                    "`Para before the block.` made `Handed`", ours, hand)])]


def item_w1() -> list[dict]:
    return [
        case_m("W1 (d) a ticked item split in its middle", "TL-001", [
            S("split", "`insertText` of `\\n` after `Beta task`, in the ticked item's middle",
              lambda d, f: [ins(d.end("Beta task"), "\n")])]),
        case_m("W1 (e) replaceNamedRangeContent over a ticked item's words", "TL-001", [
            S("named range", "one batch: `createNamedRange` `w1e` over `Beta task two`, then "
              "`replaceNamedRangeContent` of it with `Beta task zeta`",
              lambda d, f: [{"createNamedRange": {"name": "w1e", "range": {
                  "startIndex": d.start("Beta task two"), "endIndex": d.end("Beta task two")}}},
                  {"replaceNamedRangeContent": {"namedRangeName": "w1e", "text": "Beta task zeta"}}],
              sure=False)])]


def _s3(title: str, make, docs: int, asked: str) -> dict:
    return {"stage": 3, "title": title, "make": make, "docs": docs, "asked": asked}


STAGE_3 = {  # in the order of worth the brief gives: a stage run stops at an item's end where its limit nears
    "M1": _s3("the writer's request combinations never sent in one batch", item_m1, 40,
              "The writer's request combinations the record and pilot never sent in one batch, (a) to (j), each on "
              "two cases, by the requests md2gdoc's plan_b plans with the guard of SHAPES lifted; (e) by R6's pair "
              "and the delete of the tool's `[x] `, which plan_b does not plan."),
    "M3": _s3("the model's text style rules", item_m3, 10,
              "A style set in a heading (bold dropped, set again), a style beside a link, an insert at a paragraph's "
              "very start before styled words, an insert right after a link, the named style set over styled "
              "words."),
    "C4": _s3("a heading made, a new box list and two new paragraphs beside a block or the body's end", item_c4, 10,
              "A paragraph made a heading and a heading's level beside a code block or the body's end (HD-001, "
              "CB-001); a new box list after a paragraph with an empty paragraph or a code block after it (PA-001, "
              "CB-001); two new paragraphs in one insert (PA-001)."),
    "M2": _s3("a word changed where the model's export differs from Google's", item_m2, 12,
              "A word changed in BQ-002, BQ-004, BQ-005, CB-372, CB-351 and in LI-003 after its D35 (the bullet "
              "taken off the first item), by the requests the writer sends for a word."),
    "W11": _s3("styles taken off", item_w11, 20,
               "updateTextStyle with bold, italic and strikethrough false, the font cleared, the link cleared; each "
               "on words not just inserted and on words inserted in the run (EM-001 raw D01's shape)."),
    "W3": _s3("nesting, a new item at another depth, a nested untick, a bullet made a box", item_w3, 20,
              "An item nested by one level; brought out; a new item at another depth than the item before; an "
              "untick of a nested ticked item; one item of a bullet list made a box. Each by two candidates: the "
              "pair (deleteParagraphBullets then createParagraphBullets), and leading tabs with "
              "createParagraphBullets."),
    "W4": _s3("numbered lists", item_w4, 24,
              "LI-002, LI-007 (starts at 5), LI-006 (`1)`): a new numbered item after the first, before the last, at "
              "the end; a numbered item's words changed. Read back: the export's numbers."),
    "W5": _s3("tables", item_w5, 20,
              "TB-001 and a table of three columns: a row added and filled in one batch; a column added and filled; "
              "a column deleted; a row deleted; a cell's words styled."),
    "W2": _s3("new units beside blocks, a unit first, a block deleted, the last paragraph, the footer", item_w2, 24,
              "A new paragraph after a heading, a code block, a table, a quote, a rule, an image, each with the empty "
              "paragraph the import puts there; a paragraph first in the Doc; a heading made a paragraph; a code "
              "block that a heading or a code block follows deleted (CB-351, CB-024); the Doc's last paragraph "
              "deleted; the footer created on a Doc with none and removed."),
    "W9": _s3("an unticked item's later life", item_w9, 4,
              "After an untick by the pair, a word changed in the item, a new item after it, the item ticked again; "
              "on TL-001 and on an ordered task list. Read back: the item's listId against its neighbours'."),
    "W6": _s3("the literal form of a code block, rule and quote", item_w6, 16,
              "A new code block, rule and quote by the literal form after one newline behind a plain paragraph, and "
              "after two; a literal block holding a blank line and lines opening with a space or a tab; on PA-001 "
              "and CB-001; then a word changed inside each, by the requests md2gdoc's plan_b plans."),
    "W8": _s3("footnotes, an image line, hard breaks", item_w8, 14,
              "A footnote's words changed; a footnote deleted without its paragraph; a new footnote by createFootnote "
              "then insertText in its segment by a second batch, and that second batch refused; the literal form of "
              "an image line; a hard break (U+000B) in an item and in a cell."),
    "W7": _s3("a hand edit beside md2gdoc's batch", item_w7, 8,
              "A hand edit, the recorder's own API edit standing for the person, between md2gdoc's settled read and "
              "its batch and right after it, md2gdoc's own sync run (requiredRevisionId); the same two with "
              "targetRevisionId, by the recorder's own batches."),
    "W1": _s3("a ticked item split, and a named range over one", item_w1, 4,
              "W1 (d) a ticked item split in its middle by insertText \"\\n\"; (e) replaceNamedRangeContent over a "
              "ticked item's text. Read back: the export and documents.get."),
}
ITEMS.update(STAGE_3)


# ---- stage 4: the block rewrite's recipes (PT-066, step 4, plan step 5)

@contextlib.contextmanager
def unguarded():
    """md2gdoc's block rewrite with its guard of `proven` off (`md2gdoc.BLOCK_GUARD`), in this process for the call
    alone, so the batch PD-006's rewrite plans is sent as it is; put back after."""
    keep = md2gdoc.BLOCK_GUARD
    md2gdoc.BLOCK_GUARD = False
    try:
        yield
    finally:
        md2gdoc.BLOCK_GUARD = keep


def block_writer(before: str, after: str, force: bool = False):
    """The batch md2gdoc's push plans for the file's change from `before` to `after` on the gdoc and export of the
    state the step starts from, as `_planned` makes it with no footer: `plan_b` and `unproven`, and where either
    raises, the block rewrite (`plan_blocks`), its guard off; with `force`, the block rewrite even where the change
    goes in place, each change by its block. The plan is kept for the closing check (`closing_of`)."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        export, cfg = CURRENT["export"], dict(TICK)
        with unguarded():
            why = md2gdoc.Whole("model", "a block rewrite the measurement asks for")
            try:
                p = md2gdoc.plan_b(d.doc, export, before, after, cfg)
                if p is None:
                    raise NoPlace("md2gdoc's plan_b finds no change to write")
                md2gdoc.unproven(d.doc, p.requests())
                if not force:
                    raise NoPlace("md2gdoc writes it in place, by proven requests, with no block rewrite")
            except md2gdoc.Whole as w:
                why = w
            try:
                p = md2gdoc.plan_blocks(d.doc, export, before, after, cfg, why, (False, False))
            except md2gdoc.Refusal as r:
                raise NoPlace(f"md2gdoc refuses the block rewrite: {r}") from None
        CURRENT["plan"] = p
        return p.requests()
    return plan


def closing_of(plan, export: str, after: str | None = None) -> str:
    """md2gdoc's closing check (`push_b`) on the export read after the batch: every unit's reading and what the gdoc
    holds beyond it, against what the plan expects; with the file `after`, a block in its literal form read as the
    file's, as `push_b` reads it since plan step 7."""
    read = md2gdoc.units(export)[0]
    if after is not None:
        read = md2gdoc.read_literals(md2gdoc.units(after)[0], read)
    got, want = list(zip([md2gdoc.reading(u) for u in read], md2gdoc.held(read))), plan.expected()
    if got == want:
        return "passed"
    k = next((k for k, (g, w) in enumerate(zip(got, want)) if g != w), min(len(got), len(want)))
    unit = (got[k] if k < len(got) else want[k])[0]
    return f"failed: unit {k + 1}, {unit[0][0]} {''.join(t[0] for t in unit[1])[:60]!r}"


def _seen_of(text: str) -> str:
    """The text a read after `files.create` waits for: `Para after the block.` where the file holds it, else its
    last line's words; none for an empty file (stage 9's N1c)."""
    if SEEN in text:
        return SEEN
    return next((line for line in reversed(text.split("\n")) if line.strip()), "").strip("`# ")


def recorded(cid: str, eid: str) -> str:
    got = _record_edit(cid, eid)
    if got is None:
        raise ValueError(f"the record holds no file edit {eid} of {cid}")
    return got[0]


def _kind_of(cid: str, eid: str) -> str:
    return _record_edit(cid, eid)[1]


# B1's edits of the record, chosen so the fewest measurements hold the request shapes of the most refused md edits
# (with the guard off, offline, 278 of the 518 refused edits are block rewrites whose check passes; these 14 hold
# every shape of 204 of them), and to give each block kind the list names; four by md2gdoc's own sync, which costs
# about twice the calls of the recorder's batch, under the cap of calls
B1_PRODUCT = (("CB-023", "F22", "a run of paragraphs: a code block with no blank lines around it deleted"),
              ("AL-001", "F31", "a paragraph made a `-` item, a flat list"),
              ("CB-001", "F41", "everything deleted, the emptied unit made a plain paragraph"),
              ("CB-001", "F15", "a paragraph joined to the fence after it, the code block rewritten, U+E907 put in"))
B1_BATCH = (("CB-024", "F22", "a code block deleted before a code block"),
            ("LI-002", "F07", "a numbered list rebuilt, two items joined"),
            ("EM-521", "F01", "a word changed in a paragraph of styled words"),
            ("AL-001", "F29", "a new paragraph of marks, links and an emoji"),
            ("LK-001", "F03", "a line added after a link line, a link in the new words"),
            ("CB-001", "F21", "a new code block at the end, U+E907 put in"),
            ("HD-001", "F32", "a heading's level changed"),
            ("HD-005", "F03", "a heading added after a bold heading"),
            ("LI-001", "F37", "two items of a `-` list swapped, the list rebuilt"),
            ("CB-028", "F03", "a line added inside an indented code block"))
BREAK = "\u000bsecond line"


def quiet_step() -> dict:
    return {**sync_step("second sync", "`md2gdoc sync` again at once: it must say in sync and send nothing",
                        expect="quiet"), "skip_quiet_read": True}


def item_b1() -> list[dict]:
    out = []
    for cid, eid, what in B1_PRODUCT:
        md, edited = _case(cid), recorded(cid, eid)
        out.append({**P(f"B1 {cid} {eid}, {what}", md, f"cases.py, {cid}; the edit the record's", [
            sync_step("write", f"the record's file edit {eid} of {cid} ({_kind_of(cid, eid)}), then `md2gdoc sync` "
                      "with the block rewrite's guard off", _fixed(edited)), quiet_step()],
            case=cid, seen=_seen_of(md), offline="case",
            expect="PD-006's block rewrite, one batch; the closing check passes; the second sync quiet"),
            "unguarded": True, "target": edited})
    for cid, eid, what in B1_BATCH:
        md, edited = _case(cid), recorded(cid, eid)
        m = case_m(f"B1 {cid} {eid}, {what}", cid, [
            S("rewrite", f"the record's file edit {eid} of {cid} ({_kind_of(cid, eid)}): the batch md2gdoc's push "
              "plans for it on the gdoc as read, the block rewrite's guard off, one batch", block_writer(md, edited))])
        out.append({**m, "seen": _seen_of(md), "target": edited})
    out.append(case_m("B1 PA-001, a hard break in a paragraph", "PA-001", [
        S("break", "`insertText` of `\\u000bsecond line` at the end of `Para before the block.`'s words, the recipe "
          "a hard break in a paragraph would need, which the block rewrite refuses today",
          lambda d, f: [ins(d.para("Para before the block.")[1], BREAK)])]))
    out[-1]["target"] = _case("PA-001").replace("Para before the block.", "Para before the block.\\\nsecond line", 1)
    return out


RESET_FILE = (BEFORE + "## Alpha heading words\n\n* Beta item one\n* Beta item two\n\n**Gamma bold** and *delta em* "
              "words.\n" + AFTER)
OFF_STYLES = [("bold", {"bold": False}), ("italic", {"italic": False}), ("strikethrough", {"strikethrough": False}),
              ("weightedFontFamily", {}), ("link", {})]


def _reset_paragraphs(a: int, b: int) -> dict:
    return {"updateParagraphStyle": {"range": {"startIndex": a, "endIndex": b}, "paragraphStyle": {},
                                     "fields": ",".join(md2gdoc.RESET_PARAGRAPH)}}


def _reset_text(a: int, b: int) -> dict:
    return {"updateTextStyle": {"range": {"startIndex": a, "endIndex": b}, "textStyle": {},
                                "fields": ",".join(md2gdoc.RESET_TEXT)}}


def _off(a: int, b: int, heading: bool = False) -> list[dict]:
    return [{"updateTextStyle": {"range": {"startIndex": a, "endIndex": b}, "textStyle": dict(style),
                                 "fields": field}} for field, style in OFF_STYLES if not (heading and field == "bold")]


def _off_plain(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    """The block rewrite's "off" styles over words that hold none of them: the paragraph `Para before the block.`,
    the heading (its bold left, as the rewrite leaves it) and the two items."""
    out = []
    for needle, heading in (("Para before the block.", False), ("Alpha heading words", True),
                            ("Beta item one", False), ("Beta item two", False)):
        a, b, _ = d.para(needle)
        out += _off(a, b, heading)
    return out


def _items_span(d: pilot.Doc, first: str, last: str) -> tuple[int, int]:
    return d.para(first)[0], d.para(last)[1]


def item_b2() -> list[dict]:
    reset_p = ", ".join(md2gdoc.RESET_PARAGRAPH)
    reset_t = ", ".join(md2gdoc.RESET_TEXT)
    return [
        M("B2 the resets and the off styles on a heading, a list and styled words", RESET_FILE,
          OWN + ": a heading, a `*` list of two items and a paragraph of bold and italic words between the two "
          "paragraphs every case has", [
              S("paragraph reset", f"`updateParagraphStyle` with an empty paragraph style and the fields {reset_p}, "
                "the block rewrite's RESET_PARAGRAPH, from index 1 to the body's last newline",
                lambda d, f: [_reset_paragraphs(1, d.last())], sure=False),
              S("text reset", f"`updateTextStyle` with an empty text style and the fields {reset_t}, the block "
                "rewrite's RESET_TEXT, from index 1 to the body's last newline",
                lambda d, f: [_reset_text(1, d.last())], sure=False),
              S("off styles", "the block rewrite's \"off\" styles, `bold`, `italic` and `strikethrough` false, "
                "`weightedFontFamily` and `link` cleared, each one `updateTextStyle`, over `Para before the block.`, "
                "the heading (all but bold, as the rewrite sends them) and each item, words that hold none of them",
                _off_plain, sure=False)]),
        case_m("B2 deleteParagraphBullets, then the paragraph reset, on a nested list, LI-003", "LI-003", [
            S("no bullets", "`deleteParagraphBullets` over the four items, from `Alpha item one`'s start to `Delta "
              "item four`'s newline", lambda d, f: [no_bullets(*_items_span(d, "Alpha item one", "Delta item four"))]),
            S("paragraph reset", "the block rewrite's RESET_PARAGRAPH over the same four paragraphs",
              lambda d, f: [_reset_paragraphs(*_items_span(d, "Alpha item one", "Delta item four"))], sure=False)])]


B3_BOLD = BEFORE + "**Alpha bold** words one.\n" + AFTER


def item_b3() -> list[dict]:
    head = B3_BOLD.replace("**Alpha bold** words one.", "## Alpha heading words.")
    return [
        case_m("B3 a heading's bold cleared, HD-001", "HD-001", [
            S("bold cleared", "`updateTextStyle` with an empty text style and the field `bold` over the heading's "
              "words `Alpha heading here`", lambda d, f: [cleared(d.start("Alpha heading here"),
                                                                  d.end("Alpha heading here"), "bold")],
              sure=False)]),
        {**M("B3 a paragraph opening with bold words made a heading by the block rewrite", B3_BOLD,
             OWN + ": a paragraph opening with bold words between the two paragraphs every case has", [
                 S("rewrite", "`**Alpha bold** words one.` made `## Alpha heading words.` in the file: the batch "
                   "md2gdoc's block rewrite plans for it, made to rewrite the block, its guard off",
                   block_writer(B3_BOLD, head, force=True))]), "target": head}]


def item_b4() -> list[dict]:
    pa = _case("PA-001")
    items = pa.replace("Para after the block.", "* Para after the block.")
    return [{**case_m("B4 the last paragraph made a `*` item by the block rewrite, PA-001", "PA-001", [
        S("rewrite", "`Para after the block.`, last in the gdoc, which has no footer, made `* Para after the block.` "
          "in the file: the batch md2gdoc's block rewrite plans, made to rewrite the block, its ranges ending at the "
          "body's last index", block_writer(pa, items, force=True))]), "target": items}]


NEST = ("Delta one", "\tDelta two", "\t\tDelta three", "\tDelta four")


def _nested(lines: tuple[str, ...]):
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        at = d.para(SEEN)[1]
        text = "\n".join(lines)
        return [ins(at, "\n\n" + text), bullets(at + 2, at + 2 + _u16(text) + 1, PRESET)]
    return plan


def item_b5() -> list[dict]:
    shown = "\\n".join(x.replace("\t", "\\t") for x in NEST)
    return [case_m("B5 four new items at depths 0, 1, 2 and 1 by leading tabs, PA-001", "PA-001", [
        S("nest", f"one batch: `insertText` of `\\n\\n{shown}` at the end of `{SEEN}`, then `createParagraphBullets` "
          f"{PRESET} from `Delta one`'s start to the body's end", _nested(NEST))]),
        case_m("B5 one new item behind two tabs, PA-001", "PA-001", [
            S("two tabs", f"one batch: `insertText` of `\\n\\n\\t\\tDelta deep` at the end of `{SEEN}`, then "
              f"`createParagraphBullets` {PRESET} over it to the body's end", _nested(("\t\tDelta deep",)))])]


FOOTER_CODE = md2gdoc.with_footer("Para before the block.\n\n```python\nalpha = 1\nbeta = 2\n```\n", md2gdoc.Footer([
    md2gdoc.FOOTER_MARK + CLOCK.format(0), "`notes/file.md`", "https://docs.google.com/document/d/0000/edit"], 0))


def item_b7() -> list[dict]:
    return [M("B7 a footer after a code block, imported", FOOTER_CODE, OWN + ": a paragraph, a code block last, then "
              "the footer as md2gdoc's `with_footer` writes it, its link FT-562's", [], seen="file.md")]


def item_b8() -> list[dict]:
    out = []
    for m in item_b1():
        if m.get("target") is None or m["name"].startswith("B1 PA-001") or \
                any(x["input"] == m["target"] for x in out):
            continue
        out.append({**M(f"B8 {m['name'][3:].split(',')[0]}, imported", m["target"], "the file B1's measurement "
                        f"`{m['name']}` edits to, imported", [], seen=_seen_of(m["target"]) if m["target"].strip()
                        else None), "runs": ("A",), "rewrite": m["name"], "input": m["target"]})
    return out


def _s4(title: str, make, docs: int, asked: str, **more) -> dict:
    return {"stage": 4, "title": title, "make": make, "docs": docs, "asked": asked, **more}


STAGE_4 = {  # in the order of worth the brief gives
    "B1": _s4("the block rewrite as md2gdoc plans it", item_b1, 30,
              "The block rewrite as md2gdoc plans it, for the record's md edits whose refusal names its shapes: a "
              "run of paragraphs and headings, an emptied unit made normal, a flat list and a numbered list rebuilt, "
              "a code block rewritten (U+E907 put in), a code block deleted before a code block, a hard break in a "
              "paragraph. Four by md2gdoc's own sync with the guard of the block rewrite off for the run alone, with "
              "the closing check's verdict and a second sync that must be quiet; the rest by the batch md2gdoc's "
              "push plans, sent by the recorder, the closing check computed on the read after it."),
    "B2": _s4("the resets and the off styles", item_b2, 4,
              "Whether RESET_PARAGRAPH and RESET_TEXT, fields with no value, and the \"off\" text styles change "
              "anything on words that hold none of them; the paragraph reset after deleteParagraphBullets: does that "
              "request leave indent?"),
    "B3": _s4("a heading's bold", item_b3, 4,
              "A heading's bold: updateTextStyle with fields bold and an empty text style on a heading; text made a "
              "heading where a bold run was."),
    "B4": _s4("ranges ending at the body's last index", item_b4, 2,
              "Style and bullet ranges ending at the body's last index: a block last in a gdoc with no footer."),
    "B5": _s4("nesting by leading tabs", item_b5, 4,
              "Several leading tabs, and paragraphs at different depths in one createParagraphBullets (W3 measured "
              "one tab on one paragraph)."),
    "B7": _s4("a footer after a code block, imported", item_b7, 2,
              "One import of an md with a footer after a code block, for the 27 md edits that miss the goal only "
              "with a footer."),
    "B8": _s4("each rewritten block's md imported by Google", item_b8, 14,
              "Each md B1 edits to, imported by Google, to compare with the block rewrite's gdoc (PD-006's option 4).",
              runs=1),
}
ITEMS.update(STAGE_4)


# ---- stage 5: what the refused md edits still need (PT-066, step 4, plan step 6's remainder)

def place_writer(before: str, after: str):
    """The batch in place `plan_b` plans for the file's change, whether or not md2gdoc holds its shapes proven
    (`writer`'s), its plan kept for the closing check as `block_writer` keeps the block rewrite's."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        try:
            p = md2gdoc.plan_b(d.doc, CURRENT["export"], before, after, dict(TICK))
        except md2gdoc.Whole as w:
            raise NoPlace(f"md2gdoc's plan_b does not write it in place: {w}") from None
        if p is None:
            raise NoPlace("md2gdoc's plan_b finds no change to write")
        CURRENT["plan"] = p
        return p.requests()
    return plan


def _lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def edited(cid: str, eids: tuple) -> str:
    """A case's file with several of the record's file edits made in it, each the lines its recorded edit changes;
    ValueError where two of them change the same lines or lines side by side."""
    base = _lf(_case(cid)).split("\n")
    hunks = []
    for eid in eids:
        after = _lf(recorded(cid, eid)).split("\n")
        if len(eids) == 1:
            return "\n".join(after)
        hunks += [(i1, i2, after[j1:j2]) for tag, i1, i2, j1, j2 in
                  difflib.SequenceMatcher(None, base, after, autojunk=False).get_opcodes() if tag != "equal"]
    hunks.sort(key=lambda h: h[:2])
    if any(a[1] >= b[0] for a, b in zip(hunks, hunks[1:])):
        raise ValueError(f"{cid}: two of {', '.join(eids)} change the same lines")
    for i1, i2, lines in reversed(hunks):
        base[i1:i2] = lines
    return "\n".join(base)


def joined(files: tuple, edits: list) -> str:
    """The file of a gdoc that holds several cases: each case's, its edits made, joined by one blank line."""
    return "\n\n".join(edited(cid, eids).strip("\n") if (eids := tuple(e for c, e in edits if c == cid)) else
                       _lf(_case(cid)).strip("\n") for cid in files) + "\n" if len(files) > 1 else \
        edited(files[0], tuple(e for _, e in edits)) if edits else _lf(_case(files[0]))


# (cases, steps): the first eight as chadkit/work/PT-066/live6_select.py printed them before the run, the ninth as its
# `--after 94` picked it from what the eight left (its first gdoc): Google had refused the first paragraph before a code
# block deleted with its break (CB-001 F12 in place), so the block rewrite's batch for it is sent; the tenth as `--after
# 38` picked it last, for the calls left
E1_GDOCS = (
    (('CB-001', 'LK-559', 'CS-503', 'CB-013', 'FT-001', 'CB-012', 'HD-001', 'HD-002'), (('LK-559', 'F01', 'block'),
     ('CS-503', 'F01', 'block'), ('CB-001', 'F12', 'place'), ('CB-013', 'F03', 'place'), ('FT-001', 'F37', 'block'),
     ('CB-012', 'F05', 'place'), ('HD-001', 'F03', 'block'), ('HD-002', 'F05', 'block'))),
    (('CB-025',), (('CB-025', 'F15', 'block'),)),
    (('CB-507',), (('CB-507', 'F03', 'place'),)),
    (('FT-001', 'CB-288', 'CB-011', 'ST-003', 'TL-001', 'HD-515', 'CB-231', 'CB-024'), (('CB-288', 'F03', 'place'),
     ('CB-011', 'F05', 'place'), ('ST-003', 'F03', 'block'), ('FT-001', 'F15', 'block'), ('CB-024', 'F09', 'block'),
     ('TL-001', 'F24', 'place'), ('HD-515', 'F15', 'block'), ('CB-231', 'F03', 'place'))),
    (('CB-007',), (('CB-007', 'F15', 'block'),)),
    (('CB-018',), (('CB-018', 'F15', 'block'),)),
    (('CB-024',), (('CB-024', 'F41', 'block'),)),
    (('TB-001', 'HD-001', 'HD-003', 'MA-001', 'CB-304', 'TL-001', 'LI-002', 'HD-539'), (('TB-001', 'F12', 'block'),
     ('HD-001', 'F32', 'block'), ('HD-003', 'F03', 'block'), ('MA-001', 'F03', 'block'), ('CB-304', 'F03', 'place'),
     ('TL-001', 'F07', 'block'), ('LI-002', 'F07', 'block'), ('HD-539', 'F03', 'block'))),
    (('CB-001', 'HD-001', 'CB-305', 'CB-391', 'CB-030'), (('CB-001', 'F12', 'block'), ('HD-001', 'F06', 'block'),
     ('CB-030', 'F22', 'block'), ('CB-305', 'F03', 'place'), ('CB-391', 'F22', 'block'))),
    (('CB-031', 'HD-560'), (('CB-031', 'F12', 'place'), ('HD-560', 'F03', 'block'))),
)


def recorded_step(files: tuple, cid: str, eid: str, mode: str) -> dict:
    """One of the record's md edits made in a gdoc that holds its case's file, alone or beside others, after the
    steps before it that Google applied (`CURRENT["done"]`): md2gdoc's own batch for it, in place or the block
    rewrite's, its guard off."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        done = CURRENT["done"]
        before, after = joined(files, done), joined(files, [*done, (cid, eid)])
        return (place_writer if mode == "place" else block_writer)(before, after)(d, f)
    how = ("the batch in place md2gdoc's plan_b plans for it, its shapes proven or not" if mode == "place" else
           "the batch md2gdoc's push plans for it, the block rewrite's guard off")
    return {**S(f"{cid} {eid}, {'in place' if mode == 'place' else 'block rewrite'}",
                f"the record's file edit {eid} of {cid} ({_kind_of(cid, eid)}): {how}, on the gdoc as read, one batch",
                plan), "edit": (cid, eid)}


def item_e1() -> list[dict]:
    out = []
    for n, (files, steps) in enumerate(E1_GDOCS, 1):
        made = [recorded_step(files, *s) for s in steps]
        edits = [s[:2] for s in steps]
        name = f"E1 gdoc {n}, " + ", ".join(files)
        m = case_m(name, files[0], made) if len(files) == 1 else \
            M(name, joined(files, []), "cases.py, " + ", ".join(files) + ", joined by a blank line each", made)
        out.append({**m, "seen": _seen_of(m["markdown"]) or None, "target": joined(files, edits)})
    return out


# E2: recipes by hand. Each step's file is the one its requests stand for; after the last step the gdoc is compared
# with Google's import of the last file (E3)
LISTS = """Para before the block.

- Alpha item one
  - Beta item two
    - Gamma item three
- Delta item four

Para two here.

- Kappa item one
- Lambda item two
- Mu item three

Para three here.

- Nu item one
- Xi item two
- Omicron item three

Para four here.

- Rho item one
- Sigma item two
- Tau item three

Para after the block.
"""
NESTED = "* Alpha item one\n  * Beta item **new**\n    * Gamma item three\n    * Zeta item deep\n* Delta item four"
LOOSE = "* Rho item one\n\n* Sigma item new\n\n* Tau item three"
BESIDE = """Para before the block.

- Alpha item one
- Beta item two
- Gamma item three

Para two here.

- Kappa item one
- Lambda item two
- Mu item three

Para three here.

- Nu item one
- Xi item two
- Omicron item three
- Pi item four

Para four here.

- Rho item one
- Sigma item two
- Tau item three
- Phi item four

Para five here.

- Chi item one
- Psi item two
- Omega item three
- Digamma item four

Para after the block.
"""
TABLES = """Para before the block.

Para two here.

| Name | Value |
| --- | --- |
| alpha cell | one |
| gamma cell | three |

Para three here.

> Alpha quote one.

Para four here.

Para after the block.
"""
CELLS = (("Kind", "Amount"), ("delta cell", "two"), ("zeta cell", "four"))
NUMBERED = "NUMBERED_DECIMAL_ALPHA_ROMAN"
QUOTE = {side: {"magnitude": 30, "unit": "PT"} for side in ("indentStart", "indentFirstLine", "indentEnd")}


def paragraph_style(start: int, end: int, style: dict) -> dict:
    return {"updateParagraphStyle": {"range": {"startIndex": start, "endIndex": end}, "paragraphStyle": style,
                                     "fields": ",".join(sorted(style))}}


def _rewritten(a: int, b: int, text: str, then) -> list[dict]:
    """The block rewrite's order by hand: the text from `a` to the newline at `b` deleted, `text` inserted, NORMAL_TEXT,
    the bullets off, RESET_PARAGRAPH; then `then(end)`'s requests, `end` the index after the new text's newline."""
    end = a + _u16(text) + 1
    return [cut(a, b), ins(a, text), named(a, end, "NORMAL_TEXT"), no_bullets(a, end), _reset_paragraphs(a, end),
            *then(end)]


def _plain_text(a: int, b: int) -> list[dict]:
    return [*_off(a, b), _reset_text(a, b)]


def _nested_rebuilt(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    a, b = _items_span(d, "Alpha item one", "Delta item four")
    text = "Alpha item one\n\tBeta item new\n\t\tGamma item three\n\t\tZeta item deep\nDelta item four"
    new = a + _u16("Alpha item one\nBeta item ")  # the tabs gone once the bullets are made
    return _rewritten(a, b, text, lambda end: [bullets(a, end, PRESET), *_plain_text(a, end - 6),
                                               styled(new, new + 3, {"bold": True})])


def _loose_rebuilt(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    a, b = _items_span(d, "Rho item one", "Tau item three")
    items = ("Rho item one", "Sigma item new", "Tau item three")
    starts = [a, a + _u16(items[0]) + 2, a + _u16(items[0]) + _u16(items[1]) + 4]
    gaps = [starts[1] - 1, starts[2] - 1]
    none = {"magnitude": 0, "unit": "PT"}
    deep = {"magnitude": 36, "unit": "PT"}
    return _rewritten(a, b, "\n\n".join(items), lambda end: [
        bullets(a, end, PRESET), *[no_bullets(g, g + 1) for g in gaps],
        *[paragraph_style(g, g + 1, {"indentFirstLine": deep, "indentStart": deep, "spaceAbove": none,
                                     "spaceBelow": none}) for g in gaps],
        *[paragraph_style(s, s + _u16(t) + 1, {"spacingMode": "NEVER_COLLAPSE"}) for s, t in zip(starts, items)],
        *_plain_text(a, end - 1)])


def _over(preset: str, *spans: tuple[str, str]):
    """`createParagraphBullets` alone over each run of items, the words of its first and last given."""
    return lambda d, f: [bullets(d.para(a)[0], d.para(b)[2], preset) for a, b in spans]


def _first_item(needle: str, preset: str):
    """One item made an item of another list: its bullet taken off, RESET_PARAGRAPH, its bullet made by the preset."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        a, _, end = d.para(needle)
        return [no_bullets(a, end), _reset_paragraphs(a, end), bullets(a, end, preset)]
    return plan


def _two_lists(items: tuple[str, ...], apart: bool):
    """Four items of one list rewritten as two lists of two with one preset, made apart: with `apart`, a paragraph
    stands between them while their bullets are made, deleted last."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        a, b = _items_span(d, items[0], items[3])
        lists = ["\n".join(items[:2]), "\n".join(items[2:])]
        second = a + _u16(lists[0]) + 1 + (4 if apart else 0)

        def then(end: int) -> list[dict]:
            made = [bullets(second, end, PRESET), bullets(a, a + _u16(lists[0]) + 1, PRESET), *_plain_text(a, end - 1)]
            return made + ([cut(second - 4, second)] if apart else [])
        return _rewritten(a, b, ("\nsep\n" if apart else "\n").join(lists), then)
    return plan


def _mixed_rebuilt(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    a, b = _items_span(d, "Chi item one", "Digamma item four")
    text = "Chi item one\n\tPsi item two\n\tOmega item three\nDigamma item four"
    sub = a + _u16("Chi item one\n")
    return _rewritten(a, b, text, lambda end: [
        bullets(a, end, PRESET), bullets(sub, sub + _u16("Psi item two\nOmega item three\n"), NUMBERED),
        *_plain_text(a, end - 3)])


def _table_made(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    """The table put at the empty paragraph after `Para before the block.`, its cells filled last to first, then the
    first row's words bold."""
    gap = d.para("Para before the block.")[2]
    cell = lambda r, c: gap + 4 + 5 * r + 2 * c  # noqa: E731 - the index of an empty cell's newline, as TB-001's
    head = [gap + 4, gap + 6 + _u16(CELLS[0][0])]
    return [{"insertTable": {"rows": 3, "columns": 2, "location": {"index": gap}}},
            *[ins(cell(r, c), CELLS[r][c]) for r in (2, 1, 0) for c in (1, 0)],
            *[styled(at, at + _u16(t), {"bold": True}) for at, t in zip(head, CELLS[0])]]


def _table_deleted(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    """The table that holds `gamma cell` deleted with the empty paragraph after it, the one before it left."""
    for el in d.doc["body"]["content"]:
        if "table" in el and el["startIndex"] <= d.start("gamma cell") < el["endIndex"]:
            return [cut(el["startIndex"], el["endIndex"] + 1)]
    raise NoPlace("no table holds `gamma cell`")


def _break_rebuilt(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    a, b, _ = d.para("Para two here.")
    return _rewritten(a, b, "Para two\u000bhere.", lambda end: _plain_text(a, end - 1))


def _quotes(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    """The last place first: a new quote after `Para four here.`, the quote above it rewritten, and the first row of
    the first table, above both, made a header row."""
    at = d.para("Para four here.")[1]
    a, b, _ = d.para("Alpha quote one.")
    new, old = "Delta quote new.", "Alpha quote changed."
    start = at + 2
    table = table_of(d)["startIndex"]
    return [ins(at, "\n\n" + new), paragraph_style(start, start + _u16(new) + 1, QUOTE),
            *_rewritten(a, b, old, lambda end: [paragraph_style(a, end, QUOTE), *_plain_text(a, end - 1)]),
            {"pinTableHeaderRows": {"tableStartLocation": {"index": table}, "pinnedHeaderRowsCount": 1}}]


BULLETS_ALONE = ("`createParagraphBullets`", "`deleteParagraphBullets`", "the same over the second list")


def recipes(name: str, what: str, text: str, steps: tuple) -> dict:
    """A measurement whose steps are hand-written requests, (name, what, requests, the lines of the file changed)."""
    made, now = [], text
    for step, said, plan, *changes in steps:
        for old, new in changes:
            if old not in now:
                raise ValueError(f"{name}, {step}: the file holds no {old!r}")
            now = now.replace(old, new, 1)
        # a step that only makes bullets is read until three exports agree, not until the export differs
        made.append({**S(step, said, plan, sure=not said.startswith(BULLETS_ALONE)), "file": now})
    return {**M(name, text, OWN + ": " + what, made, seen=_seen_of(text)), "target": now}


REWRITTEN = ("the block rewrite's order by hand: the text deleted and inserted, NORMAL_TEXT, `deleteParagraphBullets`, "
             "RESET_PARAGRAPH, ")


def item_e2() -> list[dict]:
    back = "- Nu item one\n- Xi item two\n- Omicron item three"
    return [
        recipes("E2 lists", "four `-` lists between paragraphs, the first nested", LISTS, (
            ("nested", REWRITTEN + "one `createParagraphBullets` over the items, each behind a tab for each level, two "
             "side by side at the second level, then the off styles and RESET_TEXT, and `bold` on a nested item's word "
             "at its place once the tabs are gone", _nested_rebuilt,
             (LISTS.split("\n\n")[1], NESTED)),
            ("numbered", f"`createParagraphBullets` {NUMBERED} alone over the second list and over the third",
             _over(NUMBERED, ("Nu item one", "Omicron item three"), ("Kappa item one", "Mu item three")),
             ("- Kappa item one\n- Lambda item two\n- Mu item three",
              "1. Kappa item one\n2. Lambda item two\n3. Mu item three"),
             (back, "1. Nu item one\n2. Xi item two\n3. Omicron item three")),
            ("bullets again", f"`createParagraphBullets` {PRESET} alone over the third list",
             _over(PRESET, ("Nu item one", "Omicron item three")),
             ("1. Nu item one\n2. Xi item two\n3. Omicron item three", back.replace("- ", "* "))),
            ("loose", REWRITTEN + "one `createParagraphBullets` over the items and the empty paragraphs between them, "
             "the bullet taken off each empty paragraph, its indent 36 PT and its space 0, `spacingMode` "
             "NEVER_COLLAPSE on each item", _loose_rebuilt,
             ("- Rho item one\n- Sigma item two\n- Tau item three", LOOSE)))),
        recipes("E2 tables, quotes and a hard break", "a table and a quote between paragraphs", TABLES, (
            ("table deleted", "`deleteContentRange` from the table's start to the end of the empty paragraph after it",
             _table_deleted, ("| Name | Value |\n| --- | --- |\n| alpha cell | one |\n| gamma cell | three |\n\n",
                              "")),
            ("table made", "one batch: `insertTable` of 3 rows and 2 columns at the empty paragraph after `Para before "
             "the block.`, `insertText` in each cell, the last first, `bold` on the first row's words", _table_made,
             ("Para two here.", "| Kind | Amount |\n| --- | --- |\n| delta cell | two |\n| zeta cell | four |\n\n"
              "Para two here.")),
            ("hard break", REWRITTEN + "the off styles and RESET_TEXT, a U+000B in the new text", _break_rebuilt,
             ("Para two here.", "Para two\\\nhere.")),
            ("quotes", "one batch: a new quote, `insertText` after two newlines and `updateParagraphStyle` with "
             "indentStart, indentFirstLine and indentEnd 30 PT; the quote above it by " + REWRITTEN + "the same three "
             "indents; and `pinTableHeaderRows` of one row on the new table", _quotes,
             ("Para four here.", "Para four here.\n\n> Delta quote new."),
             ("> Alpha quote one.", "> Alpha quote changed.")))),
        recipes("E2 two lists side by side", "five `-` lists between paragraphs", BESIDE, (
            ("first item numbered", "`deleteParagraphBullets`, RESET_PARAGRAPH and `createParagraphBullets` "
             f"{NUMBERED} over the first item alone", _first_item("Alpha item one", NUMBERED),
             ("- Alpha item one", "1. Alpha item one")),
            ("first item another bullet", f"the same over the second list's first item with {PRESET}",
             _first_item("Kappa item one", PRESET), ("- Kappa item one", "* Kappa item one")),
            ("two lists, one preset", REWRITTEN + f"`createParagraphBullets` {PRESET} over the last two items, then "
             "over the first two", _two_lists(("Nu item one", "Xi item two", "Omicron item three", "Pi item four"),
                                              False),
             ("- Nu item one\n- Xi item two", "* Nu item one\n* Xi item two")),
            ("two lists, made apart", "the same, a paragraph `sep` between the two lists while their bullets are made, "
             "deleted last in the batch", _two_lists(("Rho item one", "Sigma item two", "Tau item three",
                                                      "Phi item four"), True),
             ("- Rho item one\n- Sigma item two", "* Rho item one\n* Sigma item two")),
            ("numbered inside a bullet", REWRITTEN + f"`createParagraphBullets` {PRESET} over the four items, two "
             f"behind a tab, then {NUMBERED} over those two", _mixed_rebuilt,
             ("- Chi item one\n- Psi item two\n- Omega item three\n- Digamma item four",
              "* Chi item one\n  1. Psi item two\n  2. Omega item three\n* Digamma item four"))))]


def item_e3() -> list[dict]:
    return [{**M(f"E3 {m['name'][3:]}, imported", m["target"], f"the file `{m['name']}` ends at, imported", [],
                 seen=_seen_of(m["target"])), "runs": ("A",), "rewrite": m["name"], "input": m["target"]}
            for m in item_e2()]


# E4: the literal form (hole W6), by requests; a step that stands for a person's edit says so
LIT = "Para before the block.\n\nPara two here.\n\nPara after the block.\n"
LIT_CODE = "```python\nqq = 1\n```"
MARKS = "Para one here.\n\nPara two here.\n\nPara three here.\n\nPara four here.\n\nPara after the block.\n"
MARKS_CODE = "```js\nf(a, b); x: y! z? ~ / \"q\" 'r'\n```"
MARKS_QUOTE = "> Delta quote one\n> epsilon quote two"
FOOTED = md2gdoc.with_footer("Para before the block.\n\nPara two here.\n", md2gdoc.Footer([
    md2gdoc.FOOTER_MARK + CLOCK.format(0), "`notes/file.md`", "https://docs.google.com/document/d/0000/edit"], 0))


def put(*places: tuple[str, str]):
    """`insertText` at the end of the paragraph that holds each needle, the last place first."""
    return lambda d, f: sorted((ins(d.para(n)[1], t) for n, t in places),
                               key=lambda r: -r["insertText"]["location"]["index"])


def words(*changes: tuple[str, str]):
    """Each word made another as the writer's pair does it, `deleteContentRange` and `insertText`, the last place
    first; the needle's last word is the one changed."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        out = []
        for needle, new in changes:
            a, b = d.start(needle), d.end(needle)
            out.append((a + _u16(needle[:needle.rfind(" ") + 1]), b, new))
        return [r for a, b, new in sorted(out, reverse=True) for r in (cut(a, b), ins(a, new))]
    return plan


def _unit_put_in(needle: str, text: str):
    return lambda d, f: [ins(d.para(needle)[0], text + "\n\n")]


def _both(one, two):
    """Two plans in one batch, the first's places after the second's."""
    return lambda d, f: one(d, f) + two(d, f)


def _unit_deleted(needle: str):
    """A paragraph deleted with its break and the empty paragraph after it."""
    return lambda d, f: [cut(d.para(needle)[0], d.para(needle)[2] + 1)]


def _lines_deleted(*first: str):
    """A one-line literal deleted with the newline that joins it to its paragraph."""
    return lambda d, f: [cut(para_exact(d, x)[0] - 1, para_exact(d, x)[1]) for x in first]


def _closing_fence_deleted(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    a, b, _ = para_exact(d, "```")
    return [cut(a - 1, b)]


def item_e4() -> list[dict]:
    person = "standing for a person's edit, by a Docs API request: "
    beside = recipes("E4 beside a literal", "three paragraphs", LIT, (
        ("literal", f"`insertText` of `\\n{LIT_CODE.encode('unicode_escape').decode()}` at the end of `Para two "
         "here.`, as md2gdoc's writer puts a new code block in", put(("Para two", "\n" + LIT_CODE)),
         ("Para two here.", "Para two here.\n\n" + LIT_CODE)),
        ("word in its line", "`1` made `2` in the literal's line, `deleteContentRange` and `insertText`",
         words(("qq = 1", "2")), ("qq = 1", "qq = 2")),
        ("word in its paragraph", "`here.` made `there.` in the paragraph the literal is joined to, the same two",
         words(("Para two here.", "there.")), ("Para two here.", "Para two there.")),
        ("units beside it", "one batch: a paragraph and an empty one put in at the start of the paragraph after the "
         "literal, and at the start of the paragraph it is joined to",
         _both(_unit_put_in("Para after", "Zeta new words."), _unit_put_in("Para two", "Delta new words.")),
         ("Para two there.", "Delta new words.\n\nPara two there."),
         ("Para after the block.", "Zeta new words.\n\nPara after the block.")),
        ("units beside it deleted", "one batch: both deleted again, each with its break and the empty paragraph after "
         "it", _both(_unit_deleted("Zeta new"), _unit_deleted("Delta new")),
         ("Delta new words.\n\n", ""), ("Zeta new words.\n\n", "")),
        ("line added, fence word changed", person + "one batch: `insertText` of `\\nrr = 3` at the end of the "
         "literal's line, and `python` made `js` on the opening fence, `deleteContentRange` and `insertText`",
         _both(put(("qq = 2", "\nrr = 3")), lambda d, f: [cut(d.start("python"), d.end("python")),
                                                          ins(d.start("python"), "js")]),
         ("python", "js"), ("qq = 2", "qq = 2\nrr = 3")),
        ("blank line, closing fence deleted", person + "one batch: the closing fence's paragraph deleted with the "
         "newline before it, and `insertText` of a newline at the end of the first code line",
         _both(_closing_fence_deleted, put(("qq = 2", "\n"))), ("\n```\n", "\n"), ("qq = 2\n", "qq = 2\n\n"))))
    marks = recipes("E4 other marks, rules and a quote of two lines", "five paragraphs", MARKS, (
        ("literals", "one batch, the last first: at the ends of the first four paragraphs, after one newline, a code "
         "block with the fence word `js` and the marks `( ) , : ; ! ? ~ / \" '` in its line, `***`, `___`, and a quote "
         "of two lines", put(("Para one", "\n" + MARKS_CODE), ("Para two", "\n***"), ("Para three", "\n___"),
                             ("Para four", "\n" + MARKS_QUOTE)),
         ("Para one here.", "Para one here.\n\n" + MARKS_CODE), ("Para two here.", "Para two here.\n\n***"),
         ("Para three here.", "Para three here.\n\n___"), ("Para four here.", "Para four here.\n\n" + MARKS_QUOTE)),
        ("words", "one batch, `deleteContentRange` and `insertText` each: a word of the code line, of the paragraph "
         "before the second rule, and of each line of the quote; the first rule's line deleted with the newline that "
         "joins it to its paragraph",
         _both(_both(words(("Delta quote one", "uno"), ("epsilon quote two", "due")),
                     words(("Para three here.", "there."))),
               _both(_lines_deleted("***"), words(("f(a, b); x: y! z?", "w?")))),
         ("z?", "w?"), ("Para three here.", "Para three there."), ("quote one", "quote uno"),
         ("quote two", "quote due"), ("\n\n***", ""))))
    after = FOOTED.replace("Para two here.", "Para two here.\n\n" + LIT_CODE, 1)
    footed = recipes("E4 a literal before the footer", "two paragraphs and the footer as md2gdoc's `with_footer` "
                     "writes it, its link FT-562's", FOOTED, (
                         ("literal", "a code block added at the end of the file's text: the batch md2gdoc's plan_b "
                          "plans for it", place_writer(FOOTED, after),
                          ("Para two here.", "Para two here.\n\n" + LIT_CODE)),
                         ("word in its line", "`1` made `2` in the literal's line, `deleteContentRange` and "
                          "`insertText`", words(("qq = 1", "2")), ("qq = 1", "qq = 2"))))
    return [beside, marks, {**footed, "seen": "file.md"}]


def _s5(title: str, make, docs: int, asked: str, **more) -> dict:
    return {"stage": 5, "title": title, "make": make, "docs": docs, "asked": asked, **more}


STAGE_5 = {  # in the order of worth the brief gives
    "E1": _s5("the refused md edits' batches, as md2gdoc plans them", item_e1, 2 * len(E1_GDOCS),
              "The request shapes md2gdoc has not seen Google apply, for the recorded md edits it refuses for them "
              "alone: the fewest of those edits that hold the shapes of the most, chosen by "
              "chadkit/work/PT-066/live6_select.py, each sent as the batch md2gdoc plans for it, the guard of the "
              "block rewrite off, several one after another in one gdoc, whose file is one case or several joined."),
    "E2": _s5("recipes no batch exists for, by hand", item_e2, 6,
              "By requests written by hand: a nested list rebuilt; a bullet list made numbered and back; a loose "
              "list; a table made by insertTable with its cells filled in the same batch, and a table deleted; a hard "
              "break by U+000B in a rebuilt paragraph; a quote by indent; two lists side by side, and a numbered list "
              "inside a bullet."),
    "E3": _s5("each recipe's md imported by Google", item_e3, 3,
              "The file each gdoc of E2 ends at, imported by Google, to compare with what its requests left.", runs=1),
    "E4": _s5("the literal form: beside it, in it, other marks, before the footer", item_e4, 6,
              "By requests (hole W6): a word changed in a literal's line and in the paragraph before it, a unit put in "
              "or deleted beside it; a person's edits inside it, imitated by requests; the marks, rules, two-line "
              "quote and fence word not measured so far; a literal between a paragraph and the footer."),
}
ITEMS.update(STAGE_5)


# ---- stage 6: whether the gdoc md2gdoc leaves at exit 0 is the model's (PT-066, step 4, the third live run)

def own_syncs(*syncs: tuple) -> list[dict]:
    """The steps of syncs with every guard on, each (name, what, edit, the record's edits it makes, written or not):
    the edit made in the md and `md2gdoc sync`, then a second sync, which must be quiet. After a sync that wrote
    nothing the md is put back first, so the second also shows the gdoc as it was."""
    out = []
    for name, what, edit, edits, writes in syncs:
        out += [{**sync_step(name, f"{what}; then `md2gdoc sync`" + ("" if writes else ", which should refuse"), edit),
                 "edits": edits, "writes": writes},
                {**sync_step(f"{name}, again", "`md2gdoc sync` again at once" + (
                    "" if writes else ", the md put back") + ": it must say in sync and send nothing",
                    expect="quiet"), "edits": (), "writes": False}]
    return out


def OWN_P(name: str, markdown: str, source: str, steps: list[dict], **more) -> dict:
    """A product run whose gdoc is read by md2gdoc's own settled reads alone (`own_reads_step`)."""
    return {**P(name, markdown, source, steps, seen=_seen_of(markdown) or None), "own_reads": True, **more}


def _swaps(*pairs: tuple[str, str]):
    """Each first place of `old` in the md made `new`, one after another."""
    def edit(text: str) -> str:
        for old, new in pairs:
            text = _swap(old, new)(text)
        return text
    return edit


def _records(files: tuple, edits: tuple):
    """The md of these cases with the record's `edits` made besides those synced so far (`CURRENT["done"]`)."""
    return lambda text: joined(files, [*CURRENT["done"], *edits])


# (cases, syncs), each sync the record's md edits made together, as chadkit/work/PT-066/live7_select.py printed them:
# the gdocs of several cases, 81 of the 99 distinct batches; the other 18, each in a gdoc of its one case, are
# past the cap
F1_GDOCS = (
    (('CB-288', 'CB-011', 'CB-231', 'CB-232', 'CB-284', 'CS-503', 'CB-286', 'CB-291', 'CB-306', 'CB-290', 'CB-304',
     'CB-305', 'CB-114', 'CB-289', 'CS-504', 'CB-282', 'CB-009', 'CB-012', 'CB-014', 'CB-002'), ((('CB-231', 'F03'),
     ('CB-232', 'F03'), ('CB-284', 'F03'), ('CS-503', 'F11'), ('CB-286', 'F03'), ('CB-291', 'F03'), ('CB-306', 'F03'),
     ('CB-290', 'F03'), ('CB-304', 'F03'), ('CB-305', 'F03'), ('CB-114', 'F03'), ('CB-289', 'F03'), ('CS-504', 'F03'),
     ('CB-282', 'F03'), ('CB-009', 'F06'), ('CB-012', 'F06')), (('CB-014', 'F06'), ('CB-002', 'F15'), ('CB-011', 'F05'),
     ('CB-288', 'F03')))),
    (('FT-001', 'CB-009', 'CB-012', 'CB-014', 'CB-011', 'CB-293', 'CS-002', 'ST-003', 'CB-013', 'CB-134', 'HD-001',
     'HD-002', 'LI-002', 'TL-001', 'CS-001', 'EM-001', 'LK-559', 'CB-202', 'EM-556', 'EN-007'), ((('CB-009', 'F03'),
     ('CB-012', 'F03'), ('CB-014', 'F03'), ('CB-011', 'F07'), ('CB-293', 'F03'), ('CS-002', 'F01'), ('ST-003', 'F01'),
     ('CB-013', 'F06'), ('CB-134', 'F03'), ('FT-001', 'F15'), ('HD-001', 'F06'), ('HD-002', 'F05'), ('LI-002', 'F07'),
     ('TL-001', 'F07'), ('CS-001', 'F01'), ('EM-001', 'F01')), (('LK-559', 'F01'), ('CB-202', 'F03'), ('EM-556', 'F01'),
     ('EN-007', 'F01'), ('CB-013', 'F11')))),
    (('CB-031', 'CB-024', 'CS-001', 'CB-009', 'CB-012', 'CB-014', 'CB-011', 'CB-013', 'FT-001', 'LI-001', 'HD-539',
     'LK-001', 'ST-001', 'CB-001', 'CB-023'), ((('CB-009', 'F05'), ('CB-012', 'F05'), ('CB-014', 'F05'), ('CB-011',
     'F37'), ('CB-013', 'F03'), ('CS-001', 'F15'), ('FT-001', 'F33'), ('LI-001', 'F34'), ('HD-539', 'F03'), ('LK-001',
     'F01'), ('ST-001', 'F01'), ('CB-023', 'F22'), ('CB-024', 'F22'), ('CB-031', 'F12')), (('CB-001', 'F38'),))),
    (('EM-001', 'CB-009', 'CB-012', 'FT-001', 'LI-001', 'HD-001', 'HD-003', 'HD-005', 'HD-560'), ((('CB-009', 'F07'),
     ('CB-012', 'F37'), ('EM-001', 'F15'), ('FT-001', 'F07'), ('HD-001', 'F03'), ('HD-003', 'F03'), ('HD-005', 'F03'),
     ('HD-560', 'F03')), (('LI-001', 'F37'),))),
    (('LI-002', 'EN-002', 'HD-001', 'HD-578', 'LI-015', 'PA-002', 'ST-001', 'CB-001', 'CB-029', 'HD-515', 'MA-001'),
     ((('LI-002', 'F15'), ('EN-002', 'F15'), ('HD-578', 'F03'), ('LI-015', 'F03'), ('PA-002', 'F01'), ('ST-001', 'F03'),
     ('CB-001', 'F12'), ('CB-029', 'F12'), ('HD-515', 'F32'), ('MA-001', 'F03')), (('HD-001', 'F05'),))),
    (('LK-001', 'PA-002', 'HD-515'), ((('LK-001', 'F15'), ('PA-002', 'F07'), ('HD-515', 'F41')),)),
    (('ST-001', 'PA-002'), ((('ST-001', 'F15'), ('PA-002', 'F15')),)),
)


def _from_record(title: str, gdocs: tuple, **more) -> list[dict]:
    out = []
    for n, (files, syncs) in enumerate(gdocs, 1):
        out.append(OWN_P(
            f"{title} {n}, {files[0]}" + (f" and {len(files) - 1} more" if len(files) > 1 else ""), joined(files, []),
            "cases.py, " + ", ".join(files) + (", joined by a blank line each" if len(files) > 1 else ""), own_syncs(*(
                (" ".join(f"{c} {e}" for c, e in edits), "the record's md edits made together: " + "; ".join(
                    f"{e} of {c} ({_kind_of(c, e)})" for c, e in edits), _records(files, edits), edits, True)
                for edits in syncs)), case=files[0] if len(files) == 1 else None, **more))
    return out


F1_TABLE = "| Name | Two words |\n| --- | --- |\n| c d | **e f** |\n\n"
F1_OWN = """Para before the block.

Alpha para words.

Beta para words.

Mid para words.

- Gamma item one
- Delta item two
- Eta item three

Theta para words.

Iota para words.

Mu para words.

The `kappa` line
and `lambda` too.

Last of the prose.

1. Rho item one
2. Sigma item two

Tau para words.

Upsilon para words.

- Phi item one
- Chi item two

Para after the block.
"""
F1_FIRST = "Alpha para words.\n\n" + F1_TABLE + "Beta para words.\n\nGamma para words.\n\nPara after the block.\n"


def item_f1() -> list[dict]:
    own = OWN_P("F1 kinds no recorded edit holds", F1_OWN, OWN, own_syncs(
        ("table, break, first item, literal", "a table put in between two paragraphs, a hard break in one, a word "
         "changed in a paragraph of two code spans, a list's first item made `*`, and a code block put in after a "
         "paragraph", _swaps(
             ("Beta para words.", F1_TABLE + "Beta para words."), ("Iota para words.", "Iota para\\\nwords."),
             ("The `kappa` line", "One `kappa` line"), ("- Gamma", "* Gamma"),
             ("Tau para words.", "Tau para words.\n\n```python\nqq = 1\n```")), (), True),
        ("beside the literal, table deleted", "a word of the literal's line and of its paragraph changed, a list's "
         "first item made `1.`, and the table deleted", _swaps(
             ("qq = 1", "qq = 2"), ("Tau para words.", "Tau para there."), ("- Phi", "1. Phi"), (F1_TABLE, "")), (),
         True)))
    first = OWN_P("F1 a delete before a table", F1_FIRST, OWN, own_syncs(
        ("before and after", "the gdoc's first paragraph, before a table, and the one after the table deleted", _swaps(
            ("Alpha para words.\n\n", ""), ("Beta para words.\n\n", "")), (), True)))
    return [*_from_record("F1 gdoc", F1_GDOCS), own, first]


YELLOW, RED = ({"color": {"rgbColor": c}} for c in ({"red": 1, "green": 1}, {"red": 1}))
GEORGIA = {"weightedFontFamily": {"fontFamily": "Georgia", "weight": 400}}
SIZED = {"fontSize": {"magnitude": 18, "unit": "PT"}}


def dressed(*words_: tuple[str, dict], paras: tuple = (), whole: dict | None = None, every: dict | None = None):
    """One batch that formats a gdoc as a person would by hand: `whole` over all its text and `every` over all its
    paragraphs, then each of `words_` (its text, its style) and of `paras` (a needle, its paragraph's style)."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        end = d.doc["body"]["content"][-1]["endIndex"]
        return ([styled(1, end, whole)] if whole else []) + ([paragraph_style(1, end, every)] if every else []) + \
            [styled(d.start(n), d.end(n), style) for n, style in words_] + \
            [paragraph_style(d.para(n)[0], d.para(n)[2], style) for n, style in paras]
    return plan


F2_WORDS = """Para before the block.

Alpha beta gamma delta words.

Epsilon zeta eta theta words.

Centred line of words here.

Iota kappa lambda words  
second line of it.

Spaced paragraph of plain text.

Sized words stand in this one.

- Item one here
- Item two here
- Item three here
- Item four here

Between them all.

Rho sigma tau words  
last line of it.

Para after the block.
"""
F2_WHOLE = """Para before the block.

## Scope of the work

Lead words of it.

We ship on Friday morning.

- one thing
- two things
- three things

Iota kappa words  
second line of it.

Draft only words.

Para after the block.
"""
F2_PLACES = """Para before the block.

## Alpha heading words

Sep one here.

Beta first line  
second beta line.

Sep two here.

| Name | Value |
| --- | --- |
| cell one | two |

Sep three here.

```
x = alpha
y = beta
```

Sep four here.

- Item one here
- Item two here

Sep five here.

Epsilon starts this one.

Sep six here.

This one ends in zeta

Para after the block.
"""
WHOLE_IN = (
    ("new texts", "a paragraph put in, an item put in and a word put in the heading", _swaps(
        ("Friday morning.", "Friday morning.\n\nNew words stand here."), ("- two", "- new thing\n- two"),
        ("of the work", "of all the work")), (), True),
    ("heading and last", "a heading put in, an item put last, a word put in a paragraph, and a paragraph put in at the "
     "gdoc's end", _swaps(
         ("stand here.", "stand here.\n\n## Added heading"), ("- three things", "- three things\n- last thing"),
         ("We ship", "We all ship"), ("Para after the block.", "Para after the block.\n\nLast words here.")), (),
     True))
WHOLE_REFUSED = (
    ("heading's first word", "a heading's first word changed", _swap("Scope", "Range"), (), False),
    ("line after a break", "a word changed in the second line of a paragraph of two", _swap(
        "second line of it", "second line of this"), (), False))


def item_f2() -> list[dict]:
    by_hand_ = "standing for a person's formatting in the editor, by Docs API requests, one batch: "
    words_ = OWN_P("F2 words and paragraphs formatted by hand", F2_WORDS, OWN, [
        doc_step("formatting", by_hand_ + "`beta` highlighted, `zeta eta` in Georgia, `theta` and `sigma` red, `Sized "
                 "words` 18 PT, `Item two` highlighted, a paragraph centred and one at line spacing 200", dressed(
                     ("beta", {"backgroundColor": YELLOW}), ("zeta eta", GEORGIA), ("theta", {"foregroundColor": RED}),
                     ("sigma", {"foregroundColor": RED}), ("Sized words", SIZED), (
                         "Item two", {"backgroundColor": YELLOW}), paras=(
                             ("Centred line", {"alignment": "CENTER"}), ("Spaced paragraph", {"lineSpacing": 200})))),
        *own_syncs(
            ("beside it, over a colour", "a word changed after the highlighted one, a word put in right after the "
             "phrase in another font, the red word replaced, and a word put in the centred and in the spaced paragraph",
             _swaps(("gamma", "gamut"), ("zeta eta", "zeta eta new"), ("theta", "omega"), ("line of words", (
                 "line of some words")), ("of plain", "of some plain")), (), True),
            ("blocks beside it", "the second line of the paragraph after the centred one changed, two items after "
             "the highlighted one exchanged, and a red word replaced with the line after it", _swaps(
                 ("second line of it", "second line of this"), (
                     "- Item three here\n- Item four here", "- Item four here\n- Item three here"), (
                         "sigma tau words  \nlast", "sagma tau words  \nfinal")), (), True),
            ("new after centred", "the highlighted word corrected, and a paragraph put in after the centred one",
             _swaps(("beta", "betta"), ("some words here.", "some words here.\n\nNew one after it.")), (), True),
            ("break in sized", "a hard break put in the paragraph of the larger words", _swap(
                "stand in", "stand  \nin"), (), False),
            ("break in highlighted", "a hard break put in the paragraph of the highlighted word", _swap(
                "gamut delta", "gamut  \ndelta"), (), False),
            ("centred moved", "the centred paragraph moved to the md's end", _swaps(
                ("Centred line of some words here.\n\n", ""), ("Para after the block.", (
                    "Para after the block.\n\nCentred line of some words here."))), (), False),
            ("formatted one deleted", "the paragraph of the highlighted word deleted, and a word put in after the "
             "larger ones", _swaps(("Alpha betta gamut delta words.\n\n", ""), ("words stand", "words all stand")), (),
             True))])
    out = [words_]
    for name, what, whole, every, refused in (
            ("one font", "all its text in Georgia", GEORGIA, None, WHOLE_REFUSED),
            ("a font, a size, a colour, a line spacing, centred", "all its text in Georgia, 18 PT and red, every "
             "paragraph centred at line spacing 150", {**GEORGIA, **SIZED, "foregroundColor": RED},
             {"lineSpacing": 150, "alignment": "CENTER"}, WHOLE_REFUSED[:1])):
        out.append(OWN_P(f"F2 a gdoc of {name}", F2_WHOLE, OWN, [
            doc_step("formatting", by_hand_ + what, dressed(whole=whole, every=every)),
            *own_syncs(*WHOLE_IN, *refused)]))
    out.append(OWN_P("F2 words formatted in a heading, a table, code and items", F2_PLACES, OWN, [
        doc_step("formatting", by_hand_ + "`heading`, `second beta` and `Item one here` red; `cell one`, `alpha` in "
                 "the code block, a paragraph's first word and another's last highlighted", dressed(*(
                     (text, {"foregroundColor": RED}) for text in ("heading", "second beta", "Item one here")), *(
                         (text, {"backgroundColor": YELLOW}) for text in ("cell one", "alpha", "Epsilon", "zeta")))),
        *own_syncs(("beside each", "one edit beside each: a word put in after the heading's red one, a word changed in "
                    "the line above the red words, a word put in the cell, the code block's other line changed, a "
                    "word changed in the item after the red one and an item put in last, a word put in before the "
                    "paragraph's first word and one after the other's last", _swaps(
                        ("heading words", "heading new words"), ("Beta first", "Beta prime"),
                        ("cell one", "cell one more"), ("y = beta", "y = gamma"),
                        ("Item two here", "Item deux here\n- Item last"), ("Epsilon starts", "New Epsilon starts"),
                        ("in zeta", "in zeta end")), (), True))]))
    return out


F3_GDOCS = (
    (("CS-003", "CS-004", "CS-503", "CB-031"), (
        (("CS-003", "F03"), ("CS-004", "F03"), ("CS-503", "F01"), ("CB-031", "F15")),)),
)


def item_f3() -> list[dict]:
    return _from_record("F3 gdoc", F3_GDOCS, unguarded=True)


def _s6(title: str, make, docs: int, asked: str, **more) -> dict:
    return {"stage": 6, "title": title, "make": make, "docs": docs, "asked": asked, **more}


STAGE_6 = {  # in the order of worth the brief gives
    "F1": _s6("the md edits newly written, by md2gdoc's own sync", item_f1, 2 * (len(F1_GDOCS) + 2),
              "Whether md2gdoc's own `sync`, every guard on, leaves the gdoc and the export the model says, for the "
              "recorded md edits it writes since the second live run's shapes were admitted: one edit for each "
              "distinct sequence of request shapes the cap leaves room for, chosen by "
              "chadkit/work/PT-066/live7_select.py, several in one sync; and the kinds of batch no recorded edit "
              "holds."),
    "F2": _s6("an edit of a gdoc a person formatted by hand", item_f2, 8,
              "Whether an md edit synced to a gdoc whose words and paragraphs a person formatted leaves every "
              "formatting field the model says: beside the formatting, over a coloured word, a new paragraph and item "
              "in a gdoc of one formatting, a block rewritten beside a formatted paragraph; and whether a refusal "
              "leaves the gdoc, the md and the state file as they were."),
    "F3": _s6("the green of a code span at a paragraph's end", item_f3, 2 * len(F3_GDOCS),
              "The one request shape nine refused md edits wait for, `foregroundColor` on over a code span last in its "
              "paragraph, sent by md2gdoc's own `sync` with the guard of the block rewrite off for the run alone."),
}
ITEMS.update(STAGE_6)


# ---- stage 7: the fourth live run (PT-066, "The plan of 2026-12-15", step 3)

# The step 3 list (PT-066, "The step 3 list"): the shapes the replay's peels free commits by, under the rule proposed in
# PD-006 (`rule`, 54) and under the proof rule as it stands (`proof`, the 51 of its 101 not among the 54), each in the
# order of its peel's steps, as `replay.py` wrote them to `step2_all.json` (`peel` and `peel-proof`, this repository's
# files); then the shapes the proposed rule sends that nothing proves (`hold`, the 33 of the 74 of `hold_sent.json` in
# neither list), most commits first
STEP_3_LIST = (
    ('rule', ('insertText', '\nw+', 'box', 'end', 'plain', 'edge', '')),
    ('rule', ('deleteContentRange', '', 'cell', 'text', 'edge', 'edge', 'link')),
    ('rule', ('deleteContentRange', '', 'cell', 'text', 'edge', 'edge', 'styled')),
    ('rule', ('deleteContentRange', '', 'box', 'text', 'edge', 'edge', 'styled')),
    ('rule', ('insertTableRow', 'below', 'body row', '', '', 'body row', 'foregroundColor,styled,weightedFontFamily')),
    ('rule', ('updateTextStyle', 'foregroundColor on', 'cell', 'text', 'edge', 'edge', 'plain')),
    ('rule', ('updateTextStyle', 'weightedFontFamily on', 'cell', 'text', 'edge', 'edge', 'plain')),
    ('rule', ('deleteContentRange', '', 'bullet', 'part', 'plain', 'plain', 'styled')),
    ('rule', ('deleteContentRange', '', 'cell', 'part', 'plain', 'plain', 'link')),
    ('rule', ('insertTableRow', 'above', 'body row', '', '', 'body row', '')),
    ('rule', ('insertTableRow', 'below', 'body row', '', '', 'body row', 'foregroundColor,link,underline')),
    ('rule', ('insertTableRow', 'below', 'body row', '', '', 'body row', 'foregroundColor,link,styled,underline,'
        'weightedFontFamily')),
    ('rule', ('updateTextStyle', 'link on', 'cell', 'text', 'edge', 'edge', 'plain')),
    ('rule', ('deleteContentRange', '', 'box', 'paras', 'edge', 'edge', 'styled')),
    ('rule', ('deleteContentRange', '', 'box', 'part', 'plain', 'plain', 'styled')),
    ('rule', ('deleteContentRange', '', 'cell', 'part', 'plain', 'edge', 'link')),
    ('rule', ('insertTableRow', 'below', 'body row', '', '', 'edge', 'foregroundColor,styled,weightedFontFamily')),
    ('rule', ('insertText', 'w spaces', 'cell', 'start', 'edge', 'edge', '')),
    ('rule', ('deleteContentRange', '', 'bullet', 'paras', 'edge', 'edge', 'styled')),
    ('rule', ('deleteContentRange', '', 'cell', 'part', 'plain', 'plain', 'styled')),
    ('rule', ('deleteContentRange', '', 'para', 'paras', 'edge', 'plain', 'link')),
    ('rule', ('insertTableRow', 'below', 'body row', '', '', 'body row', 'foregroundColor,italic,styled,'
        'weightedFontFamily')),
    ('rule', ('insertTableRow', 'below', 'body row', '', '', 'edge', 'foregroundColor,link,styled,underline,'
        'weightedFontFamily')),
    ('rule', ('insertText', '\nw+\n\nw+\n\nw', 'para', 'end', 'plain', 'edge', '')),
    ('rule', ('insertText', 'w astral', 'cell', 'start', 'edge', 'edge', '')),
    ('rule', ('insertText', 'w\nw', 'heading', 'start', 'edge', 'edge', '')),
    ('rule', ('insertText', 'w\nw\n\nw', 'para', 'start', 'edge', 'edge', '')),
    ('rule', ('updateTextStyle', 'weightedFontFamily off', 'bullet', 'part', 'styled', 'plain', 'styled')),
    ('rule', ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'styled', 'plain', 'styled')),
    ('rule', ('updateTextStyle', 'weightedFontFamily off', 'cell', 'text', 'edge', 'edge', 'plain')),
    ('rule', ('deleteContentRange', '', 'cell', 'part', 'edge', 'styled', 'styled')),
    ('rule', ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'edge', 'styled', 'styled')),
    ('rule', ('insertTableRow', 'below', 'body row', '', '', 'edge', 'foregroundColor,link,underline')),
    ('rule', ('updateTextStyle', 'link on', 'cell', 'part', 'link', 'link', 'link')),
    ('rule', ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'link', 'link', 'link')),
    ('rule', ('updateTextStyle', 'link on', 'cell', 'part', 'link', 'edge', 'link')),
    ('rule', ('insertText', '\n\nw punctuation', 'para', 'end', 'plain', 'edge', '')),
    ('rule', ('insertText', '\nw+ spaces', 'code', 'end', 'styled', 'edge', '')),
    ('rule', ('insertText', '\nw+', 'bullet', 'end', 'plain', 'edge', '')),
    ('rule', ('updateParagraphStyle', 'heading', 'bullet', 'text', 'bullet', 'bullet', '')),
    ('rule', ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'edge', 'plain', 'styled')),
    ('rule', ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'plain', 'edge', 'styled')),
    ('rule', ('deleteContentRange', '', 'cell', 'part', 'edge', 'plain', 'link')),
    ('rule', ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'styled', 'styled', 'styled')),
    ('rule', ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'plain', 'plain', 'styled')),
    ('rule', ('insertText', '\n\nw+', 'box', 'end', 'plain', 'edge', '')),
    ('rule', ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,'
        'spaceAbove,spaceBelow,spacingMode', 'para', 'paras', 'box', 'empty', '')),
    ('rule', ('updateTextStyle', 'foregroundColor on', 'para', 'text', 'edge', 'edge', 'plain')),
    ('rule', ('updateTextStyle', 'bold off', 'cell', 'part', 'edge', 'plain', 'styled')),
    ('rule', ('updateTextStyle', 'bold off', 'cell', 'part', 'styled', 'edge', 'styled')),
    ('rule', ('updateTextStyle', 'bold off', 'cell', 'text', 'edge', 'edge', 'styled')),
    ('rule', ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'edge', 'plain', 'plain')),
    ('rule', ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'plain', 'edge', 'plain')),
    ('rule', ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('updateTextStyle', 'weightedFontFamily on', 'box', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('updateTextStyle', 'foregroundColor on', 'cell', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('updateTextStyle', 'link on', 'cell', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('updateTextStyle', 'foregroundColor on', 'cell', 'part', 'plain', 'edge', 'plain')),
    ('proof', ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'plain', 'edge', 'plain')),
    ('proof', ('updateTextStyle', 'link on', 'cell', 'part', 'plain', 'edge', 'plain')),
    ('proof', ('updateTextStyle', 'weightedFontFamily on', 'bullet', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('updateTextStyle', 'italic on', 'cell', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('updateTextStyle', 'link on', 'bullet', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('deleteContentRange', '', 'cell', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('insertText', 'w', 'cell', 'inside', 'plain', 'styled', '')),
    ('proof', ('deleteContentRange', '', 'cell', 'part', 'plain', 'edge', 'plain')),
    ('proof', ('deleteContentRange', '', 'ordered', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('insertText', 'w punctuation', 'para', 'start', 'edge', 'edge', '')),
    ('proof', ('insertText', 'w\n\nw+', 'para', 'start', 'edge', 'edge', '')),
    ('proof', ('updateParagraphStyle', 'heading', 'para', 'text', 'para', 'para', '')),
    ('proof', ('createParagraphBullets', 'NUMBERED_DECIMAL_ALPHA_ROMAN', 'para', 'paras', 'heading', 'empty', '')),
    ('proof', ('updateParagraphStyle', 'normal', 'heading', 'text', 'para', 'cell', '')),
    ('proof', ('updateTextStyle', 'italic on', 'cell', 'part', 'plain', 'edge', 'plain')),
    ('proof', ('deleteContentRange', '', 'bullet', 'part', 'plain', 'plain', 'link')),
    ('proof', ('updateTextStyle', 'italic on', 'bullet', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('createParagraphBullets', 'BULLET_ARROW_DIAMOND_DISC', 'para', 'paras', 'heading', 'heading', '')),
    ('proof', ('deleteContentRange', '', 'bullet', 'paras', 'edge', 'edge', 'link')),
    ('proof', ('deleteParagraphBullets', '', 'bullet', 'paras', 'heading', 'heading', '')),
    ('proof', ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,'
        'spaceAbove,spaceBelow,spacingMode', 'para', 'paras', 'heading', 'heading', '')),
    ('proof', ('updateTextStyle', 'foregroundColor on', 'bullet', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('insertText', 'w', 'cell', 'start', 'edge', 'styled', '')),
    ('proof', ('deleteContentRange', '', 'bullet', 'part', 'plain', 'link', 'plain')),
    ('proof', ('insertText', 'w', 'bullet', 'inside', 'plain', 'link', '')),
    ('proof', ('deleteParagraphBullets', '', 'bullet', 'paras', 'bullet', 'heading', '')),
    ('proof', ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,'
        'spaceAbove,spaceBelow,spacingMode', 'para', 'paras', 'bullet', 'heading', '')),
    ('proof', ('updateParagraphStyle', 'heading', 'para', 'text', 'empty', 'para', '')),
    ('proof', ('updateTextStyle', 'link on', 'ordered', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('updateTextStyle', 'weightedFontFamily on', 'ordered', 'part', 'plain', 'plain', 'plain')),
    ('proof', ('deleteContentRange', '', 'bullet', 'part', 'styled', 'plain', 'plain')),
    ('proof', ('insertText', 'w', 'bullet', 'inside', 'styled', 'plain', '')),
    ('proof', ('deleteContentRange', '', 'cell', 'part', 'styled', 'edge', 'styled')),
    ('proof', ('insertText', 'w', 'cell', 'end', 'styled', 'edge', '')),
    ('proof', ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'styled', 'edge', 'styled')),
    ('proof', ('deleteContentRange', '', 'heading', 'paras', 'edge', 'edge', 'styled')),
    ('proof', ('deleteParagraphBullets', '', 'heading', 'paras', 'para', 'empty', '')),
    ('proof', ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,'
        'spaceAbove,spaceBelow,spacingMode', 'heading', 'paras', 'para', 'empty', '')),
    ('proof', ('deleteContentRange', '', 'cell', 'part', 'link', 'plain', 'plain')),
    ('proof', ('insertText', 'w', 'cell', 'inside', 'link', 'plain', '')),
    ('proof', ('insertText', 'w', 'cell', 'end', 'link', 'edge', '')),
    ('proof', ('deleteContentRange', '', 'cell', 'part', 'link', 'edge', 'plain')),
    ('proof', ('insertText', 'w', 'cell', 'inside', 'styled', 'plain', '')),
    ('proof', ('deleteParagraphBullets', '', 'box', 'paras', 'box', 'empty', '')),
    ('proof', ('deleteParagraphBullets', '', 'heading', 'paras', 'bullet', 'empty', '')),
    ('proof', ('updateParagraphStyle', 'fields alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,'
        'spaceAbove,spaceBelow,spacingMode', 'heading', 'paras', 'bullet', 'empty', '')),
    ('hold', ('updateTextStyle', 'foregroundColor on', 'box', 'part', 'plain', 'plain', 'plain')),
    ('hold', ('deleteContentRange', '', 'cell', 'part', 'plain', 'edge', 'styled')),
    ('hold', ('deleteContentRange', '', 'para', 'part', 'plain', 'plain', 'link')),
    ('hold', ('deleteContentRange', '', 'cell', 'part', 'edge', 'plain', 'styled')),
    ('hold', ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'styled', 'edge', 'styled')),
    ('hold', ('updateTextStyle', 'foregroundColor on', 'ordered', 'part', 'plain', 'plain', 'plain')),
    ('hold', ('insertText', 'w', 'para', 'inside', 'styled', 'plain', '')),
    ('hold', ('updateTextStyle', 'weightedFontFamily off', 'para', 'part', 'styled', 'plain', 'styled')),
    ('hold', ('updateTextStyle', 'weightedFontFamily off', 'para', 'part', 'styled', 'styled', 'styled')),
    ('hold', ('updateTextStyle', 'weightedFontFamily on', 'para', 'part', 'plain', 'plain', 'styled')),
    ('hold', ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'plain', 'plain', 'styled')),
    ('hold', ('deleteContentRange', '', 'cell', 'part', 'styled', 'plain', 'plain')),
    ('hold', ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'plain', 'edge', 'styled')),
    ('hold', ('deleteParagraphBullets', '', 'bullet', 'text', 'bullet', 'heading', '')),
    ('hold', ('updateParagraphStyle', 'normal', 'bullet', 'text', 'bullet', 'heading', '')),
    ('hold', ('deleteContentRange', '', 'para', 'part', 'plain', 'edge', 'styled')),
    ('hold', ('deleteContentRange', '', 'para', 'part', 'styled', 'plain', 'plain')),
    ('hold', ('updateTextStyle', 'foregroundColor on', 'para', 'part', 'plain', 'plain', 'styled')),
    ('hold', ('deleteContentRange', '', 'cell', 'part', 'styled', 'plain', 'link')),
    ('hold', ('updateTextStyle', 'weightedFontFamily off', 'bullet', 'part', 'plain', 'plain', 'styled')),
    ('hold', ('deleteContentRange', '', 'bullet', 'part', 'plain', 'styled', 'link')),
    ('hold', ('insertText', 'w', 'bullet', 'inside', 'plain', 'styled', '')),
    ('hold', ('updateTextStyle', 'foregroundColor on', 'bullet', 'part', 'plain', 'styled', 'plain')),
    ('hold', ('updateTextStyle', 'weightedFontFamily on', 'bullet', 'part', 'plain', 'styled', 'plain')),
    ('hold', ('deleteContentRange', '', 'cell', 'part', 'plain', 'link', 'link')),
    ('hold', ('insertText', 'w', 'cell', 'inside', 'plain', 'link', '')),
    ('hold', ('updateTextStyle', 'link on', 'cell', 'part', 'plain', 'link', 'link')),
    ('hold', ('deleteContentRange', '', 'heading', 'part', 'plain', 'edge', 'plain')),
    ('hold', ('updateTextStyle', 'weightedFontFamily off', 'para', 'part', 'plain', 'plain', 'plain')),
    ('hold', ('deleteContentRange', '', 'para', 'part', 'edge', 'plain', 'link')),
    ('hold', ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'styled', 'plain', 'styled')),
    ('hold', ('deleteContentRange', '', 'cell', 'part', 'link', 'plain', 'styled')),
    ('hold', ('insertText', 'w spaces', 'cell', 'inside', 'link', 'plain', '')),
)
STEP_3_SHAPES = frozenset(s for _, s in STEP_3_LIST)
PLACE = (("Para before the block.\n\n", "\n\nPara after the block.\n"))  # what each excerpt stood between when picked


_PAIRS: dict = {}


class NoHistory(LookupError):
    """An item made from this repository's git history up to `replay.PIN`, in a clone that does not hold it: a shallow
    clone, as GitHub's checkout makes, or a branch of squashed releases such as `main` (`replay.missing`)."""


def _neutral(text: str) -> str:
    """A link target the item file's leak check reads as an id (a decision's file name, a gdoc's address) made a short
    one of its own, the same for the same target in every version, so no file holds it; the link stays a link, and a
    relative one relative (`lNNN.md`)."""
    import zlib  # noqa: PLC0415

    def own(m: re.Match) -> str:
        target = m.group(1)
        if not rt.leaks(target):
            return m.group(0)
        n = zlib.crc32(target.encode()) % 1000
        return f"](https://x.com/l{n:03d})" if re.match(r"https?://", target) else f"](l{n:03d}.md)"
    return re.sub(r"\]\(([^)\s]+)\)", own, text)


def commit_pair(file: str, commit: str, https: bool = True) -> tuple[str, str]:
    """This repository's file before and after the commit, as the real-edit replay reads them (`replay.versions`, up to
    its pin, the footer cut and a last paragraph in its place), with a link target that reads as an id made neutral
    (`_neutral`); with `https`, every relative link target made absolute, as stage 7's first part had them, else each
    as the commit wrote it (J1 to J3)."""
    import replay  # noqa: PLC0415 - read where stage 7 needs it
    src = {"repo": str(ROOT), "file": file, "last": replay.PIN, "outside": False}
    if (file, https) not in _PAIRS and (why := replay.missing(src)):
        raise NoHistory(f"made from {file}'s git history up to {replay.PIN[:10]}, and {why}")
    if (file, https) not in _PAIRS:
        pairs, prev = {}, None
        for h, t in replay.versions(src, https):
            t = _neutral(t) if t is not None else None
            if prev is not None and t is not None and prev != t:
                pairs[h] = (prev, t)
            prev = t
        _PAIRS[file, https] = pairs
    hits = [v for h, v in _PAIRS[file, https].items() if h.startswith(commit)]
    if len(hits) != 1:
        raise ValueError(f"{file}: {len(hits)} commits of the replay start with {commit}")
    return hits[0]


def _blocks(us: list[dict]) -> list[list[dict]]:
    """A text's units by block: a table's rows, a list's items (one blank line between two at most), else one unit."""
    out: list[list[dict]] = []
    for u in us:
        k = u["kind"][0]
        if out and k in ("row", "item") and out[-1][-1]["kind"][0] == k and \
                u["map"][0] - out[-1][-1]["map"][1] <= (0 if k == "row" else 1):
            out[-1].append(u)
        else:
            out.append([u])
    return out


def excerpts(before: str, after: str) -> list[tuple[str, str]]:
    """A commit's change cut to excerpts, each as it stood and as the commit left it: for each changed run of lines
    the blocks it touches and one block on each side, a table or a list of more than six cut to its header and the
    rows or items within two of those it touches (a block beside it to the two next to it); then, where there are
    several, all of them in one excerpt. Picked by chadkit/work/PT-066/live8_select.py."""
    a, b = before.split("\n"), after.split("\n")
    bl = _blocks(md2gdoc.units(before, front_matter=False)[0])
    flat = [(n, k, u) for n, g in enumerate(bl) for k, u in enumerate(g)]
    hunks = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal" or not any(x.strip() for x in a[i1:i2] + b[j1:j2]) or not flat:
            continue
        pad = 1 if i1 == i2 else 0
        hit = [(n, k) for n, k, u in flat if u["map"][0] < max(i2, i1 + 1) + pad and u["map"][1] > i1 - pad]
        hit = hit or [(n, k) for n, k, u in flat if u["map"][0] >= i1][:1] or [flat[-1][:2]]
        n0, n1 = hit[0][0], hit[-1][0]
        lines = set(range(i1, i2))
        for n in range(max(n0 - 1, 0), min(n1 + 1, len(bl) - 1) + 1):
            g, ks = bl[n], [k for m, k in hit if m == n]
            if ks and len(g) > 6:
                keep = set(range(max(min(ks) - 2, 0), min(max(ks) + 3, len(g))))
            elif not ks and len(g) > 3:
                keep = set(range(len(g) - 2, len(g))) if n < n0 else {0, 1}
            else:
                keep = set(range(len(g)))
            if g[0]["kind"][0] == "row":
                keep.add(0)
            for k in keep:
                lines |= set(range(*g[k]["map"]))
        if lines:
            hunks.append((i1, i2, j1, j2, lines))
    out = []
    for group in [[h] for h in hunks] + ([hunks] if len(hunks) > 1 else []):
        lines = set().union(*(h[4] for h in group))
        keep = [x for x in range(min(lines), max(lines) + 1) if x in lines or not (
            a[x].lstrip().startswith(("|", "-", "*", "+")) or re.match(r"\s*\d+[.)] ", a[x]))]
        cut, at = [], 0
        for i1, i2, j1, j2, _ in group:
            cut += [a[x] for x in keep if at <= x < i1] + b[j1:j2]
            at = i2
        cut += [a[x] for x in keep if x >= at]
        pair = ("\n".join(a[x] for x in keep).strip("\n"), "\n".join(cut).strip("\n"))
        if pair[0] != pair[1]:
            out.append(pair)
    return out


def excerpt(file: str, commit: str, k: int) -> tuple[str, str]:
    return excerpts(*commit_pair(file, commit))[k]


def sep(n: int) -> str:
    return f"Sep {n:02d} para words."


def packed(parts: list[str]) -> str:
    """Excerpts in one file, a plain paragraph between each two and at each end, as each stood when picked."""
    body = "\n\n".join(f"{p}\n\n{sep(n)}" for n, p in enumerate(parts[:-1], 1)) + ("\n\n" if len(parts) > 1 else "")
    return PLACE[0] + body + parts[-1] + PLACE[1]


def pack_text(picks: list[tuple], done: set) -> str:
    """The file of a gdoc of picks, each pick (file, commit, k) as the commit left it where it is in `done`."""
    return packed([excerpt(*p)[1 if tuple(p) in done else 0] for p in picks])


def _picks_edit(picks: list[tuple], these: tuple):
    """The md of these picks with this sync's made besides those synced so far (`CURRENT["done"]`)."""
    return lambda text: pack_text(picks, {*map(tuple, CURRENT["done"]), *map(tuple, these)})


def quiet_last() -> dict:
    return {**sync_step("quiet", "`md2gdoc sync` again at once: it must say in sync and send nothing", expect="quiet"),
            "edits": (), "writes": False}


def named_by_model(before: str, after: str, may) -> list[tuple]:
    """The shapes md2gdoc's push sends for the change on the model's import of `before`, with `may` letting through
    what `proven` does not, that `proven` does not hold: the shapes a measurement names (`allowed`)."""
    W, D = _writer_tests()
    doc = D.Doc.parse(before, exact=False)
    get, export = doc.get(), doc.export()
    keep = md2gdoc.proven
    md2gdoc.proven = lambda shape: keep(shape) or may(shape)
    try:
        plan = W.planned(md2gdoc, before, get, export, after)
    finally:
        md2gdoc.proven = keep
    if plan is None or isinstance(plan, md2gdoc.Refusal):
        raise ValueError(f"md2gdoc writes no batch for it on the model: {plan}")
    return sorted({s for s in md2gdoc.request_shapes(get, plan.requests()) if not md2gdoc.proven(s)})


def G(name: str, markdown: str, source: str, steps: list[dict], allow, **more) -> dict:
    """A product run of stage 7: md2gdoc's own `sync`, its guard of `proven` off for the shapes `allow` names alone,
    the gdoc read by md2gdoc's own settled reads. `allow` given as a call (`named_by_model`) that md2gdoc can no
    longer plan, a change it refuses since the run showed it wrong (H2's row under the header alone), is the list the
    run named, from its stored measurement."""
    if callable(allow):
        try:
            allow = allow()
        except ValueError:
            item = name.split(" ")[0]
            allow = [tuple(x) for x in (((load_item(item) or {}).get("measurements") or {}).get(name) or {}).get(
                "allowed", [])]
    return {**OWN_P(name, markdown, source, steps, **more), "allow": sorted({tuple(s) for s in allow})}


# G1 and G2: the step 3 list and the shapes the rule sends that nothing proves, each in an excerpt of a commit of this
# repository whose batch sends it, as live8_select.py packed them: per gdoc its syncs, each a list of picks (file,
# commit, the excerpt's number), and the shapes it names (numbers of STEP_3_LIST)
G1_GDOCS = (
    (
        (
            (
                ('chadkit/tasks.md', 'ad84b5db25', 0),
                ('docs/features.md', '9e5da418ee', 6),
                ('chadkit/language.md', 'a78f1df79c', 0),
                ('chadkit/language.md', '484fbffa09', 0),
                ('docs/features.md', 'a9e1b7f5f1', 4),
                ('chadkit/language.md', '03aba7b2ee', 0),
                ('chadkit/tasks.md', '03aba7b2ee', 0),
                ('docs/design.md', 'b294d9bc2f', 2),
            ),
            (
                ('docs/agents.md', 'aaa6cadc36', 2),
                ('docs/features.md', '9686977e02', 0),
                ('chadkit/tasks.md', '8dc777b2fc', 0),
                ('docs/features.md', 'fc8aaab600', 1),
                ('docs/agents.md', '386eef9809', 2),
                ('README.md', 'b294d9bc2f', 0),
                ('docs/agents.md', '8527450621', 1),
                ('docs/setup.md', 'cc832a5d1b', 0),
            ),
            (
                ('docs/features.md', 'b22462dbfa', 1),
                ('chadkit/goals.md', '17f41a5b8a', 5),
                ('docs/agents.md', '60dae461bd', 5),
                ('docs/similar.md', '8dc777b2fc', 1),
                ('docs/features.md', '5d6c869c80', 3),
                ('docs/features.md', '9f1ce0722a', 3),
                ('README.md', '60dae461bd', 2),
                ('README.md', 'b881fbdaaf', 2),
            ),
        ),
        (
            0,
            1,
            2,
            3,
            5,
            6,
            7,
            8,
            9,
            11,
            12,
            13,
            14,
            15,
            17,
            18,
            19,
            20,
            21,
            22,
            23,
            24,
            25,
            26,
            27,
            28,
            29,
            30,
            31,
            36,
            37,
            38,
            43,
            44,
            54,
            55,
            56,
            57,
            58,
            59,
            60,
            61,
            62,
            63,
            64,
            65,
            66,
            70,
            73,
            75,
            80,
            81,
            86,
            89,
            90,
            92,
            94,
            95,
            96,
            101,
            105,
            106,
            116,
            117,
            123,
        ),
    ),
    (
        (
            (
                ('chadkit/language.md', 'ad84b5db25', 0),
                ('docs/features.md', '9d54d79199', 0),
                ('README.md', '736e7bce66', 2),
                ('docs/features.md', '59bc5d9cc0', 4),
                ('docs/features.md', 'bd4f535943', 0),
                ('docs/features.md', 'ade70cb74f', 6),
                ('docs/similar.md', '62d28d1c4c', 1),
                ('docs/design.md', '24ed496862', 3),
            ),
            (
                ('README.md', '68174526c9', 0),
                ('docs/design.md', 'fe9186844d', 0),
                ('README.md', '30ea0409c7', 0),
                ('chadkit/goals.md', 'e3d6fc56e7', 0),
                ('docs/features.md', '8527450621', 0),
                ('README.md', '3d83e6fca0', 0),
                ('docs/design.md', '24ed496862', 0),
                ('docs/setup.md', '62d28d1c4c', 2),
            ),
            (
                ('docs/features.md', '62d28d1c4c', 1),
                ('README.md', 'efec9be700', 1),
                ('chadkit/goals.md', '87b558e078', 0),
                ('README.md', '8527450621', 5),
            ),
        ),
        (
            2,
            4,
            5,
            6,
            32,
            33,
            34,
            38,
            39,
            40,
            41,
            43,
            44,
            48,
            49,
            50,
            51,
            52,
            53,
            56,
            57,
            60,
            61,
            63,
            64,
            67,
            68,
            70,
            71,
            72,
            74,
            77,
            80,
            84,
            85,
            87,
            88,
            92,
            99,
            100,
            103,
            104,
            107,
            108,
            109,
            110,
            115,
            120,
            124,
            132,
            134,
        ),
    ),
    (
        (
            (
                ('chadkit/language.md', 'c057a2df65', 2),
                ('docs/agents.md', 'a9e1b7f5f1', 0),
                ('docs/features.md', 'a9e1b7f5f1', 1),
                ('docs/features.md', 'ad84b5db25', 0),
                ('docs/similar.md', 'ade70cb74f', 0),
                ('README.md', '30ea0409c7', 0),
                ('README.md', '3d83e6fca0', 0),
            ),
        ),
        (
            2,
            4,
            5,
            6,
            10,
            12,
            16,
            33,
            34,
            35,
            42,
            55,
            56,
            57,
            58,
            59,
            60,
            91,
            92,
            93,
            99,
            111,
            112,
            113,
            114,
            118,
            119,
            121,
            122,
            129,
            130,
            131,
        ),
    ),
)


def item_g1() -> list[dict]:
    out = []
    for n, (syncs, names) in enumerate(G1_GDOCS, 1):
        picks = [p for sync in syncs for p in sync]
        steps = [{**sync_step(f"sync {k}", f"{len(sync)} excerpts made as their commits left them: " + "; ".join(
            f"{f} {c} part {x}" for f, c, x in sync) + "; then `md2gdoc sync`", _picks_edit(picks, sync)),
            "edits": tuple(map(tuple, sync)), "writes": True} for k, sync in enumerate(syncs, 1)]
        out.append(G(f"G1 gdoc {n}, {len(picks)} excerpts", pack_text(picks, set()), "this repository's md files, "
                     "excerpts of their commits (live8_select.py), a plain paragraph between each two",
                     [*steps, quiet_last()], [STEP_3_LIST[x][1] for x in names], picks=picks))
    return out


# G3: proven shapes in places never tried, for the request kinds most used, as live8_select.py `places` picked them:
# (the request it is for, the place, the kind of paragraph, the words as they stood, the words edited)
G3_EDITS = (
    (
        'bold',
        'beside a link',
        'bullet',
        'Alpha [beta](https://example.com/b)gamma delta',
        'Alpha [beta](https://example.com/b)**gamma** delta',
    ),
    (
        'bold',
        'beside a link',
        'cell',
        'Alpha [beta](https://example.com/b)gamma delta',
        'Alpha [beta](https://example.com/b)**gamma** delta',
    ),
    (
        'bold',
        'beside a link',
        'para',
        'Alpha [beta](https://example.com/b)gamma delta',
        'Alpha [beta](https://example.com/b)**gamma** delta',
    ),
    ('bold', 'beside a styled word', 'bullet', 'Alpha `beta`gamma delta', 'Alpha `beta`**gamma** delta'),
    ('bold', 'beside a styled word', 'cell', 'Alpha `beta`gamma delta', 'Alpha `beta`**gamma** delta'),
    ('bold', 'beside a styled word', 'para', 'Alpha `beta`gamma delta', 'Alpha `beta`**gamma** delta'),
    ('bold', 'end', 'bullet', 'Alpha beta gamma delta', 'Alpha beta gamma **delta**'),
    ('bold', 'end', 'cell', 'Alpha beta gamma delta', 'Alpha beta gamma **delta**'),
    ('bold', 'inside', 'cell', 'Alpha beta gamma delta', 'Alpha **beta** gamma delta'),
    (
        'code',
        'beside a link',
        'bullet',
        'Alpha [beta](https://example.com/b)gamma delta',
        'Alpha [beta](https://example.com/b)`gamma` delta',
    ),
    (
        'code',
        'beside a link',
        'cell',
        'Alpha [beta](https://example.com/b)gamma delta',
        'Alpha [beta](https://example.com/b)`gamma` delta',
    ),
    (
        'code',
        'beside a link',
        'para',
        'Alpha [beta](https://example.com/b)gamma delta',
        'Alpha [beta](https://example.com/b)`gamma` delta',
    ),
    ('code', 'beside a styled word', 'bullet', 'Alpha **beta**gamma delta', 'Alpha **beta**`gamma` delta'),
    ('code', 'beside a styled word', 'cell', 'Alpha **beta**gamma delta', 'Alpha **beta**`gamma` delta'),
    ('code', 'beside a styled word', 'para', 'Alpha **beta**gamma delta', 'Alpha **beta**`gamma` delta'),
    ('code', 'end', 'bullet', 'Alpha beta gamma delta', 'Alpha beta gamma `delta`'),
    ('code', 'end', 'cell', 'Alpha beta gamma delta', 'Alpha beta gamma `delta`'),
    ('code', 'inside', 'bullet', 'Alpha beta gamma delta', 'Alpha `beta` gamma delta'),
    ('code', 'inside', 'cell', 'Alpha beta gamma delta', 'Alpha `beta` gamma delta'),
    (
        'delete',
        'beside a link',
        'bullet',
        'Alpha beta gamma [delta](https://example.com/d)',
        'Alpha beta [delta](https://example.com/d)',
    ),
    (
        'delete',
        'beside a link',
        'cell',
        'Alpha beta gamma [delta](https://example.com/d)',
        'Alpha beta [delta](https://example.com/d)',
    ),
    (
        'delete',
        'beside a link',
        'para',
        'Alpha beta gamma [delta](https://example.com/d)',
        'Alpha beta [delta](https://example.com/d)',
    ),
    ('delete', 'beside a styled word', 'bullet', 'Alpha beta gamma `delta`', 'Alpha beta `delta`'),
    ('delete', 'beside a styled word', 'cell', 'Alpha beta gamma `delta`', 'Alpha beta `delta`'),
    ('delete', 'beside a styled word', 'para', 'Alpha beta gamma `delta`', 'Alpha beta `delta`'),
    ('delete', 'end', 'bullet', 'Alpha beta gamma [delta](https://example.com/d)', 'Alpha beta gamma'),
    ('delete', 'end', 'cell', 'Alpha beta gamma delta', 'Alpha beta gamma'),
    ('delete', 'end', 'para', 'Alpha beta gamma `delta`', 'Alpha beta gamma'),
    ('delete', 'inside', 'bullet', 'Alpha [beta](https://example.com/b) gamma delta', 'Alpha gamma delta'),
    ('delete', 'inside', 'cell', 'Alpha beta gamma delta', 'Alpha gamma delta'),
    ('delete', 'inside', 'para', 'Alpha [beta](https://example.com/b) gamma delta', 'Alpha gamma delta'),
    (
        'delete',
        'start',
        'bullet',
        'Alpha [beta](https://example.com/b) gamma delta',
        '[beta](https://example.com/b) gamma delta',
    ),
    (
        'delete',
        'start',
        'cell',
        'Alpha [beta](https://example.com/b) gamma delta',
        '[beta](https://example.com/b) gamma delta',
    ),
    (
        'delete',
        'start',
        'para',
        'Alpha [beta](https://example.com/b) gamma delta',
        '[beta](https://example.com/b) gamma delta',
    ),
    (
        'insert',
        'beside a link',
        'bullet',
        'Alpha [beta](https://example.com/b) gamma delta',
        'Alpha new [beta](https://example.com/b) gamma delta',
    ),
    (
        'insert',
        'beside a link',
        'cell',
        'Alpha [beta](https://example.com/b) gamma delta',
        'Alpha new [beta](https://example.com/b) gamma delta',
    ),
    ('insert', 'beside a styled word', 'bullet', 'Alpha `beta` gamma delta', 'Alpha new `beta` gamma delta'),
    ('insert', 'beside a styled word', 'cell', 'Alpha `beta` gamma delta', 'Alpha new `beta` gamma delta'),
    (
        'insert',
        'end',
        'bullet',
        'Alpha beta gamma [delta](https://example.com/d)',
        'Alpha beta gamma [delta](https://example.com/d) new',
    ),
    (
        'insert',
        'end',
        'cell',
        'Alpha beta gamma [delta](https://example.com/d)',
        'Alpha beta gamma [delta](https://example.com/d) new',
    ),
    (
        'insert',
        'end',
        'para',
        'Alpha beta gamma [delta](https://example.com/d)',
        'Alpha beta gamma [delta](https://example.com/d) new',
    ),
    (
        'insert',
        'start',
        'bullet',
        '[Alpha](https://example.com/a) beta gamma delta',
        'new [Alpha](https://example.com/a) beta gamma delta',
    ),
    (
        'insert',
        'start',
        'cell',
        '[Alpha](https://example.com/a) beta gamma delta',
        'new [Alpha](https://example.com/a) beta gamma delta',
    ),
    (
        'link',
        'beside a styled word',
        'bullet',
        'Alpha `beta`gamma delta',
        'Alpha `beta`[gamma](https://example.com/n) delta',
    ),
    (
        'link',
        'beside a styled word',
        'cell',
        'Alpha `beta`gamma delta',
        'Alpha `beta`[gamma](https://example.com/n) delta',
    ),
    (
        'link',
        'beside a styled word',
        'para',
        'Alpha `beta`gamma delta',
        'Alpha `beta`[gamma](https://example.com/n) delta',
    ),
    ('link', 'end', 'bullet', 'Alpha beta gamma delta', 'Alpha beta gamma [delta](https://example.com/n)'),
    ('link', 'end', 'cell', 'Alpha beta gamma delta', 'Alpha beta gamma [delta](https://example.com/n)'),
    ('link', 'inside', 'bullet', 'Alpha beta gamma delta', 'Alpha [beta](https://example.com/n) gamma delta'),
    ('link', 'inside', 'cell', 'Alpha beta gamma delta', 'Alpha [beta](https://example.com/n) gamma delta'),
)
G3_SYNCS = (("delete", "insert"), ("code", "green"), ("link", "bold"))


def one_place(kind: str, words: str) -> str:
    return {"para": words, "bullet": f"- {words}", "cell": f"| Name | Value |\n| --- | --- |\n| {words} | two |"}[kind]


def places_text(edits: tuple, done: set) -> str:
    return packed([one_place(k, new if n in done else old) for n, (_, _, k, old, new) in enumerate(edits)])


def _places_edit(edits: tuple, these: tuple):
    return lambda text: places_text(edits, {*CURRENT["done"], *these})


def item_g3() -> list[dict]:
    edits, steps = G3_EDITS, []
    if not edits:
        return []
    for kinds in G3_SYNCS:
        these = tuple(n for n, e in enumerate(edits) if e[0] in kinds)
        said = "; ".join(f"{edits[n][0]} {edits[n][1]} in a {edits[n][2]}" for n in these)
        steps.append({**sync_step(" and ".join(kinds), f"{len(these)} edits, each in a paragraph of its own: {said}; "
                                  "then `md2gdoc sync`", _places_edit(edits, these)), "edits": these, "writes": True})
    first, last = places_text(edits, set()), places_text(edits, set(range(len(edits))))
    return [G("G3 places never tried", first, OWN + ": words made up, a paragraph, an item or a cell each",
              [*steps, quiet_last()], named_by_model(first, last, lambda s: True))]


# G4: a table's rows, the batches of PT-066 "Step 1 of the plan of 2026-12-15 built" (`live_batches.json`)
ROW = ("| alpha cell | one |", "| beta cell | two |", "| gamma cell | three |", "| xi cell | four |")
ROW_HEAD = "| Name | Value |\n| --- | --- |"
_ROW_STYLES = (("bold", "**alpha** cell"), ("bold whole", "**alpha**"), ("italic", "*alpha* cell"),
               ("code", "`alpha` cell"), ("link", "[alpha](https://example.com/x) cell"), ("struck", "~~alpha~~ cell"),
               ("bold, code, link (TB-003)", "alpha **bold** cell | `code` and [link](https://example.com/page)"),
               ("code, link (TB-575)", "alpha cell | A `code` and [link](https://example.com/page)"))
_CELLS = (("italic whole", "*xi*"), ("struck whole", "~~xi~~"), ("code whole", "`xi`"),
          ("link whole", "[xi](https://example.com/x)"),
          *((f"{k} {w}", f"{pre}{t}{post}") for k, t in (("bold", "**xi**"), ("italic", "*xi*"), ("struck", "~~xi~~"),
                                                         ("code", "`xi`"), ("link", "[xi](https://example.com/x)"))
            for w, pre, post in (("at the end", "a ", ""), ("in the middle", "a ", " b"))),
          ("letters beyond ASCII", "café"), ("an emoji", "\U0001F600 xi"), ("a symbol", "5 ± 1"),
          ("a dash and curly quotes", "“xi” – a"))


def row_tables() -> tuple:
    """(what, the table as it stands, as edited), by the sync that sends it: rows put in or deleted; a row of a style
    above a row put last; a row put in with a cell of a style, of a class of character or with the header changed.
    The table under a column centred is left out: the model's import centres no column, so its batch is not the one
    `live_batches.json` holds."""
    a, b, c, x = ROW
    t = lambda *rows, head=ROW_HEAD: "\n".join((head, *rows))  # noqa: E731
    rows = [("first row", t(a, b), t(x, a, b)), ("first rows, two", t(a, b), t(x, c, a, b)),
            ("a row in the middle", t(a, b, c), t(a, x, b, c)), ("row in a table of none", t(), t(x)),
            ("last row deleted", t(a, b), t(a)), ("last two rows deleted", t(a, b, c), t(a)),
            ("only row deleted", t(a), t())]
    styles = []
    for what, cell in _ROW_STYLES:
        row = f"| {cell} |" if "|" in cell else f"| {cell} | one |"
        styles.append((f"row last, under a row of {what}", t(row), t(row, x)))
    cells = [(f"row with a cell of {what}", t(a, b), t(a, f"| {cell} | four |", b)) for what, cell in _CELLS]
    cells.append(("header words changed", t(a), t(a, head=ROW_HEAD.replace("Name", "New name"))))
    return (tuple(rows), tuple(styles), tuple(cells))


def _tables_edit(groups: tuple, these: int):
    def edit(text: str) -> str:
        done = {*CURRENT["done"], *(n for n in range(len(groups)) if n == these)}
        return packed([e[2] if n in done else e[1] for n, g in enumerate(groups) for e in g])
    return edit


MADE = "Alpha para words.\n\n{}Beta para words."


def item_g4() -> list[dict]:
    groups = row_tables()
    first = packed([e[1] for g in groups for e in g])
    last = packed([e[2] for g in groups for e in g])
    steps = [{**sync_step(name, f"{len(g)} tables edited: " + "; ".join(e[0] for e in g) + "; then `md2gdoc sync`",
                          _tables_edit(groups, n)), "edits": (n,), "writes": True}
             for n, (name, g) in enumerate(zip(("rows put in or deleted", "a row under a row of a style",
                                                "a row with a cell of a style"), groups))]
    a, b, c, x = ROW
    made = [MADE.format(""), MADE.format(f"{ROW_HEAD}\n{a}\n\n"), MADE.format(f"{ROW_HEAD}\n{a}\n{b}\n\n"),
            MADE.format(f"{ROW_HEAD}\n{a}\n{x}\n{b}\n\n")]
    made = [PLACE[0] + t + PLACE[1] for t in made]
    made_steps = [{**sync_step(name, what + "; then `md2gdoc sync`", (lambda t: lambda _: t)(made[k])),
                   "edits": (), "writes": True} for k, (name, what) in enumerate((
                       ("table made", "a table of a header and one row put in between two paragraphs"),
                       ("row put last", "a row put last in the table md2gdoc made"),
                       ("row put in the middle", "a row put in between the two rows of that table")), 1)]
    return [G("G4 rows put in, deleted and filled", first, OWN + ": the tables of `live_batches.json`, a row in the "
              "middle besides", [*steps, quiet_last()], lambda: named_by_model(first, last, lambda s: True)),
            G("G4 rows of a table md2gdoc made", made[0], OWN, [*made_steps, quiet_last()],
              lambda: sorted({s for k in range(3) for s in named_by_model(made[k], made[k + 1], lambda s: True)}))]


# G5: a relative link and an `#anchor` link, by the recorder's own requests, since md2gdoc refuses an edit of either
LINKS = """Para before the block.

## Alpha heading words

See [the setup](docs/setup.md) for more words.

Jump to [the heading](#alpha-heading-words) from here.

Plain line of words here.

Last line of words here.

Para after the block.
"""


def _link_on(needle: str, link_of):
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        return [styled(d.start(needle), d.end(needle), {"link": link_of(d)})]
    return plan


def heading_id(d: pilot.Doc, words: str) -> str:
    for el in d.doc["body"]["content"]:
        p = el.get("paragraph", {})
        if "".join(e.get("textRun", {}).get("content", "") for e in p.get("elements", [])).startswith(words):
            return p.get("paragraphStyle", {}).get("headingId", "")
    raise NoPlace(f"no heading of {words!r}")


def item_g5() -> list[dict]:
    return [M("G5 a relative link and an anchor link", LINKS, OWN + ": a heading, a paragraph with a relative link and "
              "one with a link to the heading's anchor", [
                  S("words beside them", "`insertText` of `new ` right after each link's space, `for more` and `from "
                    "here` becoming `new for more` and `new from here`, one batch, the later first",
                    lambda d, f: [ins(d.start("from here"), "new "), ins(d.start("for more"), "new ")]),
                  S("a new relative link", "`updateTextStyle` link `docs/setup.md` over `Plain`, as the build would "
                    "send the file's target", _link_on("Plain", lambda d: {"url": "docs/setup.md"})),
                  S("a new anchor link", "`updateTextStyle` link `#alpha-heading-words` over `line of`",
                    _link_on("line of", lambda d: {"url": "#alpha-heading-words"})),
                  S("a link to the heading by its id", "`updateTextStyle` link with the heading's `headingId`, as "
                    "the read gave it, over `Last line`",
                    _link_on("Last line", lambda d: {"headingId": heading_id(d, "Alpha heading words")}),
                    sure=False)])]


# G6: plan step 8, first part: everything above the footer deleted, its first paragraph of each kind; imports of an md
# closed, a footer under each
EMPTIED = (("a paragraph", "Alpha para words.\n\nBeta para words.\n"),
           ("a paragraph, a table in it", f"Alpha para words.\n\n{ROW_HEAD}\n{ROW[0]}\n\nBeta para words.\n"),
           ("a heading", "## Alpha heading words\n\nBeta para words.\n"),
           ("an item", "- Alpha item one\n- Beta item two\n\nGamma para words.\n"),
           ("a code block", "```\nalpha = 1\n```\n\nBeta para words.\n"))
OPEN_ENDS = (("~~~", "Para one.\n\n~~~\nalpha = 1\n"), ("four backticks", "Para one.\n\n````\nalpha = 1\n"),
             ("-->", "Para one.\n\n<!-- alpha\nbeta\n"), ("</pre>", "Para one.\n\n<pre>\nalpha\n"))
OPEN_ENDS_LATER = (("</script>", "<script>\nalpha\n"), ("</style>", "<style>\nalpha\n"),
                   ("</textarea>", "<textarea>\nalpha\n"), ("?>", "<?alpha\n"), ("]]>", "<![CDATA[alpha\n"),
                   (">", "<!ALPHA\n"))  # untested on Google too; the second run's (`NOT_MEASURED`)
FOOTER_LINES = [md2gdoc.FOOTER_MARK + CLOCK.format(0), "`notes/file.md`",
                "https://docs.google.com/document/d/0000/edit"]


def _to_the_footer(shape: tuple) -> bool:
    return shape[0] == "deleteContentRange" and shape[1].startswith("to the footer")


def _emptied_named(body: str) -> list[tuple]:
    """The shapes of the delete to the footer, as md2gdoc plans it on the model's import of the file with a footer."""
    W, D = _writer_tests()
    text = md2gdoc.with_footer(body, md2gdoc.Footer(FOOTER_LINES, 0))  # the label the gdoc holds (GDOC_LEVEL)
    doc = D.Doc.parse(text, exact=False)
    get, export = doc.get(), doc.export()
    keep = md2gdoc.proven
    md2gdoc.proven = lambda shape: keep(shape) or _to_the_footer(shape)
    try:
        plan = md2gdoc._emptied(get, export, md2gdoc._Apart(body, FOOTER_LINES), md2gdoc._Apart("", FOOTER_LINES), {})
    finally:
        md2gdoc.proven = keep
    if plan is None:
        raise ValueError("md2gdoc plans no delete to the footer on the model")
    return [s for s in md2gdoc.request_shapes(get, plan.requests()) if _to_the_footer(s)]


def item_g6() -> list[dict]:
    out = []
    for what, body in EMPTIED:
        out.append({**G(f"G6 everything above the footer deleted, first {what}", body, OWN + ": `md2gdoc init`, its "
                        "state taken over, then the md emptied", [
                            {**sync_step("emptied", "every line of the md above the footer deleted; then `md2gdoc "
                                         "sync`", lambda t: t[re.search(r"(?m)^(?:#+ )?Read-only Footer", t).start():]),
                             "edits": (), "writes": True}, quiet_last()], _emptied_named(body), setup="init_taken")})
    for what, body in OPEN_ENDS:
        sent = md2gdoc.to_send(body, FOOTER_LINES)
        out.append(M(f"G6 an md that ends in an open block, closed with {what}, a footer under it", sent,
                     OWN + ": the text md2gdoc sends to Google for it (`to_send`), its footer FT-562's", [],
                     seen="file.md"))
    return out


# G7: the code span's green. md2gdoc takes a span's green off with its code font only by the reset of the paragraph's
# whole text, where that takes nothing else off (`_span_colors`): beside a link, whose colour and underline the reset
# would take, the words stay green, and the request a build would send for them is sent by hand
GREEN = """Para before the block.

alpha

Alpha `beta` gamma [words](https://example.com/w).

- delta

Epsilon `zeta` eta words.

Para after the block.
"""
GREEN_EDITED = GREEN.replace("\nalpha\n", "\n`alpha`\n").replace("Alpha `beta` gamma", "Alpha beta gamma").replace(
    "- delta", "- `delta`").replace("Epsilon `zeta` eta", "Epsilon zeta eta")


def _green_off(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    return [{"updateTextStyle": {"range": {"startIndex": d.start("beta gamma"), "endIndex": d.start("beta gamma") + 4},
                                 "textStyle": {}, "fields": "foregroundColor"}}]


def item_g7() -> list[dict]:
    return [G("G7 the green of a code span", GREEN, OWN, [
        {**sync_step("green", "a paragraph's and an item's whole words made a code span, and two code spans between "
                     "plain words made plain, one beside a link; then `md2gdoc sync`", lambda t: GREEN_EDITED),
         "edits": (), "writes": True},
        doc_step("green off", "the recorder's own `updateTextStyle` of `foregroundColor` with no value over `beta`, "
                 "between plain words, the green md2gdoc left there", _green_off), quiet_last()],
        named_by_model(GREEN, GREEN_EDITED, lambda s: True))]


# J1 to J3 and J5: the fourth live run's last part (PT-066, the plan of 2026-12-15, step 3): runs of consecutive
# whole commits of this repository's md files, links as each commit wrote them (`commit_pair(..., https=False)`), each
# written by md2gdoc's own `sync` as it is built, its guard of `proven` on (no shape named), a quiet sync at the end of
# the gdoc. J1 is the chain G8 held, chadkit/tasks.md's ten commits, which G8 was to run with its guard off for three
# shapes of the step 3 list: all three are proven since, so G8 is J1 and is gone. J2, J3 and J5 were chosen on the
# model, each commit synced after the one before, for the shapes only the looser rule sends: the code span's green
# taken off words in a cell (`_greens_mended`), a bullet's words deleted and styled beside a link, links of every form
J_CHAINS = (
    ("J1", "chadkit/tasks.md", ("cc832a5d1b", "74746143bc", "9686977e02", "59bc5d9cc0", "9aec44aaae", "8cbbbb61e7",
                                "19f811ebe9", "9be55906ec", "24ed496862", "3d83e6fca0")),
    ("J2", "docs/agents.md", ("bc6df1e047", "8527450621", "ade70cb74f")),
    ("J3", "docs/design.md", ("473908b4cf",)),
    ("J5", "docs/similar.md", ("d6b6933a86", "11235e68f3")),  # after J4's small cases: more of the cell's green
)
# (README.md's c057a2df65 and 5aff49e4db, which take the green off words beside a link in a paragraph, are not a
# chain: README.md's line `md2gdoc sync last change: <date time>` is masked as a footer's time in the record, of
# another length, so the model's batch lands elsewhere on the stored gdoc and every verdict after it differs; J4 holds
# those shapes in a paragraph of its own)


def chain_of(item: str) -> list[dict]:
    """One J chain: the md as each commit left it, synced one after another, then a quiet sync."""
    name, file, commits = next(x for x in J_CHAINS if x[0] == item)
    pairs = [commit_pair(file, c, https=False) for c in commits]
    for (_, after), (before, _) in zip(pairs, pairs[1:]):
        if after != before:
            raise ValueError(f"{item}: {file}'s commits are not consecutive")
    steps = [{**sync_step(f"commit {c}", f"the md made as commit {c} left it; then `md2gdoc sync`",
                          (lambda t: lambda _: t)(after)), "edits": (), "writes": True}
             for c, (_, after) in zip(commits, pairs)]
    return [G(f"{name} {file}, {len(commits)} commit{'s' if len(commits) > 1 else ''}", pairs[0][0],
              f"this repository's {file} before commit {commits[0]}, its links as written", [*steps, quiet_last()],
              ())]


# J4: the small cases the chains do not reach: code spans made plain beside a link and bold words (the green taken
# off the words alone); links of each form written; a word the gdoc puts beside a relative link
# pulled, the md's spelling of every link kept; a link to the heading by its id put in by hand, which the export
# writes `#slug` with `{#slug}` on the heading (`anchors_dropped`), then its paragraph edited in the md (refused,
# `_inner_link_lost`); a code span edged by a backtick put in (refused, `_edge_backtick`); a cell's paragraph spaced by
# hand, its words then moved to another cell (refused, `_cell_aside`). Each refusal writes nothing on either side
J4_MD = """Para before the block.

## Alpha heading words

See [the setup](docs/setup.md) for more words.

Up [the parent](../x.md) and [the part](x.md#part) words.

Jump to [the heading](#alpha-heading-words) from here.

Plain line of words here.

Last line of words here.

Mixed [the setup](docs/setup.md)`span one` plain words and **bold**`span two` here.

| Name | Value |
| --- | --- |
| spaced word | one |
| plain cell | two |

Para after the block.
"""
J4_LINKS = (("for more words", "for more new words"), ("Plain line", "[Plain](folder/) line"),
            ("Up [the parent](../x.md) and", "Up [the parent](../x.md) and [new](./x.md) and"))


def _spaced(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    return [{"updateParagraphStyle": {"range": {"startIndex": d.start("spaced word"), "endIndex": d.end("spaced word")},
                                      "paragraphStyle": {"spaceAbove": {"magnitude": 12, "unit": "PT"}},
                                      "fields": "spaceAbove"}}]


def item_j4() -> list[dict]:
    return [G("J4 links, spans, a heading's id, a backtick, a spaced cell", J4_MD, OWN + ": a heading, relative and "
              "anchor "
              "links, plain lines and a table of two rows", [
                  {**sync_step("links written", "words put in beside `docs/setup.md`, `[Plain](folder/)` made and "
                               "`[new](./x.md)` put in; then `md2gdoc sync`", _swaps(*J4_LINKS)),
                   "edits": (), "writes": True},
                  {**sync_step("spans made plain", "`span one`, right after a link, and `span two`, right after bold "
                               "words, made plain; then `md2gdoc sync`",
                               _swaps(("`span one`", "span one"), ("`span two`", "span two"))),
                   "edits": (), "writes": True},
                  doc_step("a word beside a relative link", "the recorder's own `insertText` of `Edited ` before "
                           "`more new words`", lambda d, f: [ins(d.start("more new words"), "Edited ")]),
                  {**sync_step("pull", "`md2gdoc pull`: the gdoc's word carried, every link as the md spells it",
                               argv=("pull",), expect="carried",
                               carried="See [the setup](docs/setup.md) for Edited more new words."),
                   "edits": (), "writes": False},
                  doc_step("a link to the heading by its id", "`updateTextStyle` link with the heading's `headingId` "
                           "over `Last`", _link_on("Last", lambda d: {"headingId": heading_id(
                               d, "Alpha heading words")})),
                  {**sync_step("the heading's id carried", "`md2gdoc sync`: the link carried as "
                               "`#alpha-heading-words`, "
                               "the heading as the md has it, without the `{#slug}` the export adds",
                               expect="carried", carried="[Last](#alpha-heading-words) line of words here."),
                   "edits": (), "writes": False},
                  {**quiet_last(), "name": "quiet, the heading's id"},
                  {**sync_step("the id's paragraph edited", "`of words here` made `of more words here` in that "
                               "paragraph: refused, the link by id kept", _swaps(("words) line of words here",
                                                                                  "words) line of more words here"))),
                   "edits": (), "writes": False},
                  {**sync_step("a backtick-edged span", "`` `` ` = _ `` `` put in the plain line: refused, nothing "
                               "written", _swaps(("line of words here.", "line `` ` = _ `` of words here."))),
                   "edits": (), "writes": False},
                  doc_step("a cell spaced by hand", "`updateParagraphStyle` `spaceAbove` 12 PT on the cell `spaced "
                           "word`", _spaced),
                  {**quiet_last(), "name": "quiet, the spaced cell"},
                  {**sync_step("the spaced cell's words moved", "the two body rows' first cells exchanged: refused, "
                               "the spacing a person set kept",
                               _swaps(("| spaced word | one |", "| plain cell | one |"),
                                      ("| plain cell | two |", "| spaced word | two |"))),
                   "edits": (), "writes": False},
                  quiet_last()], ())]


# L1: link targets md2gdoc's own requests have not written, which `md2gdoc.sendable_target` refuses until a run
# measures them: mailto (plain and with a subject; new in a paragraph, an item and a cell; in a paragraph split in two
# and in one made a heading, as a5918f3 wrote them), real http and https hosts with a path, a query and a fragment
# (and an escape in the https one), an http host with a path alone, and six targets with no scheme whose `http://`
# forms no request of md2gdoc's sent (`/x`, `x.md#part`, `x.md?q=1`, `a%20b.md`, `%C3%BCber.md`, and a folder and a
# name, `guide/setup.md`, which G5 put on by hand alone). Reserved example domains and made-up names alone. Each new
# link put in by one sync, the export read; the split and the heading; quiet; a word changed beside each; quiet
L1_MD = """Para before the block.

Mail line of words here.

Subject line of words here.

Http line of words here.

Hpath line of words here.

Https line of words here.

Root line of words here.

Part line of words here.

Query line of words here.

Space line of words here.

Accent line of words here.

Dir line of words here.

- Item mail words here.
- Item other words here.

| Name | Value |
| --- | --- |
| cell mail | one |
| plain cell | two |

Write [the desk](mailto:desk@example.com) now. Second sentence here.

Reach [the team](mailto:team@example.org) today.

Para after the block.
"""
L1_LINKS = (("Mail line", "[Mail](mailto:alice@example.com) line"),
            ("Subject line", "[Subject](mailto:bob@example.org?subject=Hello%20there) line"),
            ("Http line", "[Http](http://www.example.com/docs/page.html?id=7&v=2#top) line"),
            ("Hpath line", "[Hpath](http://example.net/one/two) line"),
            ("Https line", "[Https](https://www.example.org/a%20b/c?x=1&y=two#sec) line"),
            ("Root line", "[Root](/x) line"), ("Part line", "[Part](x.md#part) line"),
            ("Query line", "[Query](x.md?q=1) line"), ("Space line", "[Space](a%20b.md) line"),
            ("Accent line", "[Accent](%C3%BCber.md) line"), ("Dir line", "[Dir](guide/setup.md) line"),
            ("Item mail words", "Item [mail](mailto:carol@example.net) words"),
            ("| cell mail |", "| cell [mail](mailto:dave@example.com) |"))
L1_SPLIT = (("now. Second sentence", "now.\n\nSecond sentence"),
            ("Reach [the team](mailto:team@example.org) today.", "## Reach [the team](mailto:team@example.org) today."))
L1_BESIDE = (*((f"{new.split(' line')[0]} line of words here.", f"{new.split(' line')[0]} line of new words here.")
               for _, new in L1_LINKS[:11]),
             ("[mail](mailto:carol@example.net) words here.", "[mail](mailto:carol@example.net) new words here."),
             ("[mail](mailto:dave@example.com) |", "[mail](mailto:dave@example.com) more |"),
             ("Second sentence here.", "Second new sentence here."),
             ("team@example.org) today.", "team@example.org) today too."))


def _l1_targets() -> tuple:
    """The targets as the gdoc holds them (`md2gdoc.doc_target`) that `md2gdoc.sendable_target` refuses: L1's to
    send."""
    found = re.findall(r"\]\(([^)]*)\)", "".join(new for _, new in L1_LINKS) + L1_MD)
    return tuple(sorted({md2gdoc.doc_target(t) for t in found} - {
        u for u in map(md2gdoc.doc_target, found) if md2gdoc.sendable_target(u)}))


@contextlib.contextmanager
def targets_sent(targets):
    """`md2gdoc.sendable_target` letting these link targets through as well, for a measurement that sends them."""
    keep, named = md2gdoc.sendable_target, frozenset(targets or ())
    if named:
        md2gdoc.sendable_target = lambda url: keep(url) or url in named
    try:
        yield
    finally:
        md2gdoc.sendable_target = keep


def item_l1() -> list[dict]:
    mds = [L1_MD]
    for edit in (_swaps(*L1_LINKS), _swaps(*L1_SPLIT), _swaps(*L1_BESIDE)):
        mds.append(edit(mds[-1]))
    targets = _l1_targets()

    def allow():
        with targets_sent(targets):
            return sorted({s for a, b in zip(mds, mds[1:]) for s in named_by_model(a, b, lambda s: True)})
    return [G("L1 link targets no request has written", L1_MD, OWN + ": plain paragraphs, a list, a table, a "
              "paragraph and a heading-to-be that hold a mailto link", [
                  {**sync_step("links put in", "a new link on a word of each plain paragraph, the item and the cell: "
                               "mailto plain and with a subject, http and https hosts with a path, a query and a "
                               "fragment, an http host with a path, `/x`, `x.md#part`, `x.md?q=1`, `a%20b.md`, "
                               "`%C3%BCber.md` and `guide/setup.md`; then `md2gdoc sync`", _swaps(*L1_LINKS)),
                   "edits": (), "writes": True},
                  {**sync_step("split and heading", "the paragraph holding `mailto:desk@example.com` split in two, the "
                               "one holding `mailto:team@example.org` made a heading; then `md2gdoc sync`",
                               _swaps(*L1_SPLIT)), "edits": (), "writes": True},
                  {**quiet_last(), "name": "quiet, the links"},
                  {**sync_step("words beside each", "a word put in or changed beside each link; then `md2gdoc sync`",
                               _swaps(*L1_BESIDE)), "edits": (), "writes": True},
                  quiet_last()], allow, targets=targets)]


# L2: what is left of a URL after L1, each character RFC 3986 allows packed into a few targets, in the part where it is
# allowed: a host with a port, a user part, a path, a query and a fragment (`: @ ! $ & ' ( ) * + , ; = ~ / ?` and an
# escape); an IPv4 host, `localhost` with a port, a host in capitals, a Google Docs heading link of a made-up id, an
# unescaped non-ASCII letter in a path (md2gdoc's reader escapes it, `%C3%BC`), an `#anchor` with `.`, `_`, `:` and a
# non-ASCII letter, a relative target with `,` `+` `@` `=`, and mailto with two addresses, a cc and a body. Every one
# reads the same with and without `<...>`, so the md writes it bare; the export escapes a parenthesis, `\(`, which
# md2gdoc reads through. Reserved domains and made-up names alone. The likely ones put in by the first sync, the rest by
# a second, so that a refusal by Google of the second costs nothing of the first; a quiet sync; a word changed beside
# each; a quiet sync
L2_FIRST = (("Caps", "https://Example.COM/Docs/Page"), ("Port", "https://example.com:8080/a/b?x=1"),
            ("Local", "http://localhost:8000/"), ("Ip", "https://127.0.0.1/x"),
            ("Heading", "https://docs.google.com/document/d/000000000000000000000000000000/edit#heading=h.abc123"),
            ("Subdelims", "https://example.org/a,b;c=d/e+f?q=1,2&r=a+b#frag"),
            ("Accent", "https://example.net/\u00fcber/stra\u00dfe"), ("Anchor", "#my.anchor_x:\u00fc"),
            ("Relative", "docs/a,b+c@d=e.md"), ("Two", "mailto:alice@example.com,bob@example.org"))
L2_SECOND = (("User", "https://user:pass@example.com/x"),
             ("Path", "https://example.com/a:b@c!d$e&f'g(h)i*j~k%2F"),
             ("Query", "https://example.com/x?a=b!c$d&e='f'(g)*h;i/j?k:l@m"),
             ("Fragment", "https://example.com/x#a!b$c&d'e(f)g*h+i,j;k=l:m@n/o?p"),
             ("Mailcc", "mailto:carol@example.net?cc=dave@example.com&body=Hello%20there"))
L2_MD = "Para before the block.\n\n" + "".join(f"{w} line of words here.\n\n" for w, _ in L2_FIRST + L2_SECOND) + \
    "Para after the block.\n"


def _l2_links(pairs) -> tuple:
    return tuple((f"{w} line", f"[{w}]({t}) line") for w, t in pairs)


def _l2_targets() -> tuple:
    """The targets as md2gdoc reads them and the gdoc holds them (`_chars_of`, `doc_target`) that
    `md2gdoc.sendable_target` refuses: L2's to send."""
    out = set()
    for _, new in _l2_links(L2_FIRST + L2_SECOND):
        u = [x for x in md2gdoc.units(new + " of words here.\n")[0]]
        out |= {md2gdoc.doc_target(link) for x in u for _, _, link in x["tokens"] if link}
    return tuple(sorted(t for t in out if not md2gdoc.sendable_target(t)))


def item_l2() -> list[dict]:
    first, second = _l2_links(L2_FIRST), _l2_links(L2_SECOND)
    beside = tuple((f"{new} of words here.", f"{new} of new words here.") for _, new in first + second)
    mds = [L2_MD]
    for edit in (_swaps(*first), _swaps(*second), _swaps(*beside)):
        mds.append(edit(mds[-1]))
    targets = _l2_targets()

    def allow():
        with targets_sent(targets):
            return sorted({s for a, b in zip(mds, mds[1:]) for s in named_by_model(a, b, lambda s: True)})
    return [G("L2 the rest of a URL's characters", L2_MD, OWN + ": plain paragraphs, one for each target", [
        {**sync_step("likely targets put in", "a new link on the first word of each of ten paragraphs: a host in "
                     "capitals, a port, `localhost`, an IPv4 host, a Google Docs heading link, `, ; = +` in a path and "
                     "a query, an unescaped non-ASCII path, an anchor with `.` `_` `:` and `ü`, a relative target with "
                     "`, + @ =`, mailto with two addresses; then `md2gdoc sync`", _swaps(*first)),
         "edits": (), "writes": True},
        {**sync_step("the other targets put in", "the same on five more: a user part, every sub-delimiter and `: @` in "
                     "a path, in a query and in a fragment, mailto with a cc and a body; then `md2gdoc sync`",
                     _swaps(*second)), "edits": (), "writes": True},
        {**quiet_last(), "name": "quiet, the links"},
        {**sync_step("words beside each", "a word put in beside each link; then `md2gdoc sync`", _swaps(*beside)),
         "edits": (), "writes": True},
        quiet_last()], allow, targets=targets)]


# L3: one shape, the block rewrite of an open task list of three items or more, which puts the list back into its
# emptied first box by one insert of three items or more (`insertText 'w\nw+'` at a box's start, between edges), proven
# for two items alone; md2gdoc's own sync, its guard off for that shape alone. Three lists, none ticked: 3 items; 5
# with `[-]` tasks among the open ones; 8 whose last three, which no move rewrites, hold bold words, a code span and a
# link. (A styled or linked word in the items a move rewrites needs other shapes no case proves: the delete over
# styled or linked words, a style or the link put on in a box; so none stands there.) Two syncs of moves, each
# followed by a quiet one: T2 down three places (the 8), T5 up two (the 5), the last to the top (the 3); then T3 and T4
# to the top (the 8), T3 to the bottom (the 5), the last to the top again (the 3)
L3_THREE = ("- [ ] Ka first task.", "- [ ] Kb second task.", "- [ ] Kc third task.")
L3_FIVE = ("- [ ] Ma first task.", "- [-] Mb second task.", "- [ ] Mc third task.", "- [-] Md fourth task.",
           "- [ ] Me fifth task.")
L3_EIGHT = ("- [ ] Na first task.", "- [ ] Nb second task.", "- [ ] Nc third task.", "- [ ] Nd fourth task.",
            "- [ ] Ne fifth task.", "- [ ] Nf **sixth** task.", "- [ ] Ng seventh `task`.",
            "- [ ] Nh eighth [task](https://example.com/h).")
L3_SHAPE = ("insertText", "w\nw+", "box", "start", "edge", "edge", "")


def _l3_md(three, five, eight) -> str:
    return "Para before the lists.\n\n" + "\n".join(three) + "\n\nPara between.\n\n" + "\n".join(five) + \
        "\n\nPara between again.\n\n" + "\n".join(eight) + "\n\nPara after the lists.\n"


def _l3_moves() -> list[tuple]:
    t, f, e = L3_THREE, L3_FIVE, L3_EIGHT
    first = (t[-1:] + t[:-1], f[:2] + f[4:5] + f[2:4], e[:1] + e[2:5] + e[1:2] + e[5:])
    t, f, e = first  # (the tasks by name: T3 and T4 of the 8, T3 of the 5, wherever the first moves left them)
    t3, t4 = L3_EIGHT[2:4]
    second = (t[-1:] + t[:-1], tuple(x for x in f if x != L3_FIVE[2]) + L3_FIVE[2:3],
              (t3, t4) + tuple(x for x in e if x not in (t3, t4)))
    return [(L3_THREE, L3_FIVE, L3_EIGHT), first, second]


def item_l3() -> list[dict]:
    lists = _l3_moves()
    mds = [_l3_md(*x) for x in lists]
    return [G("L3 task lists of three items or more rewritten", mds[0], OWN + ": three open task lists of 3, 5 and 8 "
              "items, plain paragraphs between", [
                  {**sync_step("moves 1", "T2 of the 8 moved down three places, T5 of the 5 up two, the last of the 3 "
                               "to the top; then `md2gdoc sync`", (lambda t: lambda _: t)(mds[1])),
                   "edits": (), "writes": True},
                  {**quiet_last(), "name": "quiet, moves 1"},
                  {**sync_step("moves 2", "T3 and T4 of the 8 moved to the top, T3 of the 5 to the bottom, the last of "
                               "the 3 to the top; then `md2gdoc sync`", (lambda t: lambda _: t)(mds[2])),
                   "edits": (), "writes": True},
                  quiet_last()], (L3_SHAPE,))]


def _s7(title: str, make, docs: int, asked: str, **more) -> dict:
    return {"stage": 7, "title": title, "make": make, "docs": docs, "asked": asked, **more}


STAGE_7 = {  # in the order of worth the brief gives
    "G1": _s7("the step 3 list and the rule's sends, in md2gdoc's own batches", item_g1, 2 * len(G1_GDOCS),
              "Whether Google applies each shape of the step 3 list as the model says, so that it can be admitted "
              "under the proof rule as it stands, and the shapes the proposed rule sends that nothing proves: each in "
              "the batch md2gdoc's own `sync` plans for an excerpt of one of this repository's commits that needs it, "
              "the guard of `proven` off for the shapes the gdoc names alone, chosen and packed by "
              "chadkit/work/PT-066/live8_select.py."),
    "G3": _s7("proven shapes in places never tried", item_g3, 2,
              "Whether a proven shape sent in a place no case or live run tried comes out as the model says, for the "
              "request kinds most used (delete, insert, code font, green, link, bold), at a paragraph's start, inside, "
              "at its end, beside a link, a code span and a styled word, in a paragraph, an item and a cell: the "
              "looser rule is rejected by one clear case of otherwise by position."),
    "G4": _s7("a table's rows", item_g4, 4,
              "The table-row batches of `live_batches.json`, a row put in and filled with rows under it, and a row put "
              "in a table md2gdoc made: what line spacing the new row gets."),
    "G5": _s7("a relative link and an anchor link", item_g5, 2,
              "What Google stores and exports for a relative link and an `#anchor` link: imported, a paragraph that "
              "holds one edited beside it, a new one put in; and whether a link to a heading leads anywhere in the "
              "gdoc as far as the API shows."),
    "G6": _s7("the delete to the footer, and an open block closed above it", item_g6,
              2 * (len(EMPTIED) + len(OPEN_ENDS)),
              "Plan step 8's list: everything above the footer deleted in one request, the gdoc's first paragraph of "
              "each kind, a table in it or not; Google's import of an md whose last block md2gdoc closes, a footer "
              "under it."),
    "G7": _s7("the green of a code span", item_g7, 2,
              "A code span that is its paragraph's whole text given its green; `foregroundColor` off over part of a "
              "paragraph between plain words."),
}
ITEMS.update(STAGE_7)


# The fourth live run's second part (PT-066, "The plan of 2026-12-15", step 3): what the first found, measured again
# after md2gdoc and the model were mended, under the same ledger and caps; the first part's items stay as they were

# H1: a new box after a box, as one insert at the box's end (`_new_units`): ticked by its literal or open; after a
# ticked item, after an open one before a ticked one, after a last ticked one; two items in one insert; and the
# first part's G1 pair, the box after it deleted in the same batch. Each list a case of its own, its words its name
TICKS = """Para before the block.

- [x] Aone ticked
- [ ] Atwo open

Sep 01 para words.

- [x] Bone ticked
- [ ] Btwo open

Sep 02 para words.

- [ ] Cone open
- [x] Ctwo ticked

Sep 03 para words.

- [ ] Done open
- [x] Dtwo ticked

Sep 04 para words.

- [ ] Eone open
- [x] Etwo ticked

Sep 05 para words.

- [ ] Fone open
- [x] Ftwo ticked

Sep 06 para words.

- [x] Gone ticked
- [ ] Gtwo open

Sep 07 para words.

- [ ] Hone open
- [x] Htwo ticked

Sep 08 para words.

- [x] Ione ticked
- [ ] Itwo open

Sep 09 para words.

- [x] Kone ticked
- [ ] Ktwo open

Sep 10 para words.

- [x] Mone ticked
- [ ] Mtwo open

Para after the block.
"""
# (the item whose end, or start, the insert goes at, the text, what it is): one batch, the later places first
NEW_BOXES = (("Aone ticked", "\nAnew open", "an open item after a ticked one"),
             ("Bone ticked", "\n[x] Bnew ticked", "a ticked item, by its literal, after a ticked one"),
             ("Cone open", "\nCnew open", "an open item after an open one, before a ticked one"),
             ("Done open", "\n[x] Dnew ticked", "a ticked item after an open one, before a ticked one"),
             ("Etwo ticked", "\nEnew open", "an open item after a last ticked one"),
             ("Ftwo ticked", "\n[x] Fnew ticked", "a ticked item after a last ticked one"),
             ("Gone ticked", "\nGnew one\nGnew two", "two open items after a ticked one, one insert"),
             ("Htwo ticked", "\nHnew one\nHnew two", "two open items after a last ticked one, one insert"),
             ("Ione ticked", "Inew one\nInew two\n", "two open items before a ticked one, at its start"))


def _boxes_put(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
    places = [(d.para(n)[0] if text.endswith("\n") else d.para(n)[1], text) for n, text, _ in NEW_BOXES]
    return [ins(at, text) for at, text in sorted(places, reverse=True)]


def _pair(keep: str, gone: str, text: str):
    """The first part's G1 pair: the box `gone` deleted, its newline and all, and `text` put at the end of `keep`."""
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        a, _, b = d.para(gone)
        return [cut(a, b), ins(d.para(keep)[1], text)]
    return plan


def item_h1() -> list[dict]:
    said = "; ".join("`" + t.replace("\n", "\\n") + "` at the " + ("start" if t.endswith("\n") else "end") +
                     f" of `{n}`, {w}" for n, t, w in NEW_BOXES)
    return [M("H1 a new box after a box", TICKS, OWN + ": lists of two boxes each, a plain paragraph between", [
        S("new boxes", f"one batch of `insertText`, the later places first: {said}", _boxes_put),
        S("the pair, one newline", "the first part's G1 pair with one new item: `Ktwo open` deleted with its newline, "
          "then `\\n[x] Ktwo ticked` at the end of `Kone ticked`, one batch",
          _pair("Kone ticked", "Ktwo open", "\n[x] Ktwo ticked")),
        S("the pair, two newlines", "the same with two new items, as G1 gdoc 1 sent it: `Mtwo open` deleted, then "
          "`\\n[x] Mtwo ticked\\nMthree open` at the end of `Mone ticked`",
          _pair("Mone ticked", "Mtwo open", "\n[x] Mtwo ticked\nMthree open"))])]


# H2: a table's rows again, md2gdoc's new row now taking off what it takes from the row beside it (`_row_takes`):
# under rows of a style, of code, of a link and plain, last and with a row under them; the first part's G4 syncs that
# did not run; and a row under the header row last, alone, which nothing measured
ROWS_BESIDE = (("plain", "alpha cell"), ("bold, under a row", "**alpha** cell"), ("code, under a row", "`alpha` cell"),
               ("link, under a row", "[alpha](https://example.com/x) cell"))


def item_h2() -> list[dict]:
    rows, styles, cells = row_tables()
    a, b, c, x = ROW
    t = lambda *rs: "\n".join((ROW_HEAD, *rs))  # noqa: E731
    beside = tuple((f"a row in the middle, under a row of {w}", t(f"| {cell} | one |", b),
                    t(f"| {cell} | one |", x, b)) for w, cell in ROWS_BESIDE)
    beside += (("row last, under a row of plain", t(a), t(a, x)),)
    groups = (styles + beside + cells, tuple(e for e in rows if e[0] != "row in a table of none"),
              tuple(e for e in rows if e[0] == "row in a table of none"))
    first = packed([e[1] for g in groups for e in g])
    last = packed([e[2] for g in groups for e in g])
    steps = [{**sync_step(name, f"{len(g)} tables edited: " + "; ".join(e[0] for e in g) + "; then `md2gdoc sync`",
                          _tables_edit(groups, n)), "edits": (n,), "writes": True}
             for n, (name, g) in enumerate(zip(("rows beside a row of a style", "rows put in or deleted",
                                                "a row under the header alone"), groups))]
    return [G("H2 rows beside rows of a style, put in, deleted", first, OWN + ": the tables of G4 and of rows beside "
              "rows of code, bold, a link and plain", [*steps, quiet_last()],
              lambda: named_by_model(first, last, lambda s: True))]


def row_reset(s: tuple) -> bool:
    """A style taken off a new row's cell words, which they took from the row beside it (`md2gdoc._row_takes`)."""
    return s[0] == "updateTextStyle" and s[2] == "cell" and s[1] in (
        "bold off", "italic off", "strikethrough off", "weightedFontFamily off", "foregroundColor off")


# H3: the first part's G1 excerpts whose syncs did not run (its gdocs' syncs 2 and 3), and those of its syncs 1 that
# put a row in, as live8_select.py `--remainder` packed them
H3_GDOCS = (
    (
        (
            (
                ('docs/agents.md', 'aaa6cadc36', 2),
                ('docs/features.md', '9686977e02', 0),
                ('chadkit/tasks.md', '8dc777b2fc', 0),
                ('docs/features.md', 'fc8aaab600', 1),
                ('docs/agents.md', '386eef9809', 2),
                ('README.md', 'b294d9bc2f', 0),
                ('docs/agents.md', '8527450621', 1),
                ('docs/setup.md', 'cc832a5d1b', 0),
                ('docs/features.md', 'b22462dbfa', 1),
                ('chadkit/goals.md', '17f41a5b8a', 5),
            ),
            (
                ('docs/agents.md', '60dae461bd', 5),
                ('docs/similar.md', '8dc777b2fc', 1),
                ('docs/features.md', '5d6c869c80', 3),
                ('docs/features.md', '9f1ce0722a', 3),
                ('README.md', '60dae461bd', 2),
                ('README.md', 'b881fbdaaf', 2),
                ('README.md', '68174526c9', 0),
                ('docs/design.md', 'fe9186844d', 0),
                ('chadkit/goals.md', 'e3d6fc56e7', 0),
                ('docs/features.md', '8527450621', 0),
            ),
            (
                ('docs/design.md', '24ed496862', 0),
                ('docs/setup.md', '62d28d1c4c', 2),
                ('docs/features.md', '62d28d1c4c', 1),
                ('README.md', 'efec9be700', 1),
                ('chadkit/goals.md', '87b558e078', 0),
                ('README.md', '8527450621', 5),
                ('docs/features.md', '9e5da418ee', 6),
                ('docs/features.md', 'a9e1b7f5f1', 4),
                ('chadkit/language.md', '03aba7b2ee', 0),
                ('chadkit/language.md', 'ad84b5db25', 0),
            ),
            (
                ('docs/features.md', '9d54d79199', 0),
                ('chadkit/language.md', 'c057a2df65', 2),
                ('docs/agents.md', 'a9e1b7f5f1', 0),
                ('docs/features.md', 'a9e1b7f5f1', 1),
                ('docs/features.md', 'ad84b5db25', 0),
            ),
        ),
        (
            ('createParagraphBullets', 'NUMBERED_DECIMAL_ALPHA_ROMAN', 'para', 'paras', 'heading', 'empty', ''),
            ('deleteContentRange', '', 'box', 'part', 'plain', 'plain', 'styled'),
            ('deleteContentRange', '', 'bullet', 'paras', 'edge', 'edge', 'link'),
            ('deleteContentRange', '', 'bullet', 'paras', 'edge', 'edge', 'styled'),
            ('deleteContentRange', '', 'bullet', 'part', 'styled', 'plain', 'plain'),
            ('deleteContentRange', '', 'cell', 'part', 'edge', 'plain', 'link'),
            ('deleteContentRange', '', 'cell', 'part', 'edge', 'plain', 'styled'),
            ('deleteContentRange', '', 'cell', 'part', 'plain', 'edge', 'link'),
            ('deleteContentRange', '', 'cell', 'part', 'plain', 'edge', 'plain'),
            ('deleteContentRange', '', 'cell', 'part', 'plain', 'edge', 'styled'),
            ('deleteContentRange', '', 'cell', 'part', 'plain', 'plain', 'link'),
            ('deleteContentRange', '', 'cell', 'part', 'plain', 'plain', 'plain'),
            ('deleteContentRange', '', 'cell', 'part', 'plain', 'plain', 'styled'),
            ('deleteContentRange', '', 'cell', 'part', 'styled', 'plain', 'link'),
            ('deleteContentRange', '', 'cell', 'part', 'styled', 'plain', 'plain'),
            ('deleteContentRange', '', 'cell', 'text', 'edge', 'edge', 'link'),
            ('deleteContentRange', '', 'heading', 'paras', 'edge', 'edge', 'styled'),
            ('deleteContentRange', '', 'heading', 'part', 'plain', 'edge', 'plain'),
            ('deleteContentRange', '', 'ordered', 'part', 'plain', 'plain', 'plain'),
            ('deleteContentRange', '', 'para', 'paras', 'edge', 'plain', 'link'),
            ('deleteContentRange', '', 'para', 'part', 'edge', 'plain', 'link'),
            ('deleteContentRange', '', 'para', 'part', 'plain', 'edge', 'styled'),
            ('deleteContentRange', '', 'para', 'part', 'plain', 'plain', 'link'),
            ('deleteParagraphBullets', '', 'heading', 'paras', 'para', 'empty', ''),
            ('insertTableRow', 'above', 'body row', '', '', 'body row', ''),
            (
                'insertTableRow',
                'below',
                'body row',
                '',
                '',
                'body row',
                'foregroundColor,link,styled,underline,weightedFontFamily',
            ),
            ('insertTableRow', 'below', 'body row', '', '', 'body row', 'foregroundColor,link,underline'),
            ('insertTableRow', 'below', 'body row', '', '', 'body row', 'foregroundColor,styled,weightedFontFamily'),
            (
                'insertTableRow',
                'below',
                'body row',
                '',
                '',
                'edge',
                'foregroundColor,link,styled,underline,weightedFontFamily',
            ),
            ('insertTableRow', 'below', 'body row', '', '', 'edge', 'foregroundColor,styled,weightedFontFamily'),
            ('insertText', '\n\nw punctuation', 'para', 'end', 'plain', 'edge', ''),
            ('insertText', '\nw+', 'bullet', 'end', 'plain', 'edge', ''),
            ('insertText', '\nw+\n\nw+\n\nw', 'para', 'end', 'plain', 'edge', ''),
            ('insertText', '\nw+ spaces', 'code', 'end', 'styled', 'edge', ''),
            ('insertText', 'w', 'bullet', 'inside', 'styled', 'plain', ''),
            ('insertText', 'w', 'cell', 'end', 'styled', 'edge', ''),
            ('insertText', 'w', 'cell', 'inside', 'plain', 'styled', ''),
            ('insertText', 'w', 'cell', 'inside', 'styled', 'plain', ''),
            ('insertText', 'w\nw', 'heading', 'start', 'edge', 'edge', ''),
            ('insertText', 'w\nw\n\nw', 'para', 'start', 'edge', 'edge', ''),
            ('insertText', 'w astral', 'cell', 'start', 'edge', 'edge', ''),
            (
                'updateParagraphStyle',
                'fields '
                'alignment,direction,indentEnd,indentFirstLine,indentStart,lineSpacing,'
                'spaceAbove,spaceBelow,spacingMode',
                'heading',
                'paras',
                'para',
                'empty',
                '',
            ),
            ('updateParagraphStyle', 'heading', 'para', 'text', 'empty', 'para', ''),
            ('updateParagraphStyle', 'heading', 'para', 'text', 'para', 'para', ''),
            ('updateParagraphStyle', 'normal', 'heading', 'text', 'para', 'cell', ''),
            ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'edge', 'plain', 'plain'),
            ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'plain', 'edge', 'plain'),
            ('updateTextStyle', 'foregroundColor off', 'cell', 'part', 'plain', 'plain', 'plain'),
            ('updateTextStyle', 'foregroundColor off', 'cell', 'text', 'edge', 'edge', 'plain'),
            ('updateTextStyle', 'foregroundColor on', 'box', 'part', 'plain', 'plain', 'plain'),
            ('updateTextStyle', 'foregroundColor on', 'bullet', 'part', 'plain', 'plain', 'plain'),
            ('updateTextStyle', 'foregroundColor on', 'cell', 'part', 'plain', 'edge', 'plain'),
            ('updateTextStyle', 'foregroundColor on', 'cell', 'part', 'plain', 'plain', 'plain'),
            ('updateTextStyle', 'foregroundColor on', 'cell', 'text', 'edge', 'edge', 'plain'),
            ('updateTextStyle', 'foregroundColor on', 'ordered', 'part', 'plain', 'plain', 'plain'),
            ('updateTextStyle', 'link on', 'bullet', 'part', 'plain', 'plain', 'plain'),
            ('updateTextStyle', 'link on', 'cell', 'part', 'plain', 'edge', 'plain'),
            ('updateTextStyle', 'link on', 'cell', 'part', 'plain', 'plain', 'plain'),
            ('updateTextStyle', 'link on', 'cell', 'text', 'edge', 'edge', 'plain'),
            ('updateTextStyle', 'link on', 'ordered', 'part', 'plain', 'plain', 'plain'),
            ('updateTextStyle', 'weightedFontFamily off', 'bullet', 'part', 'styled', 'plain', 'styled'),
            ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'edge', 'plain', 'plain'),
            ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'plain', 'edge', 'plain'),
            ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'plain', 'plain', 'plain'),
            ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'styled', 'plain', 'styled'),
            ('updateTextStyle', 'weightedFontFamily off', 'cell', 'part', 'styled', 'styled', 'styled'),
            ('updateTextStyle', 'weightedFontFamily off', 'cell', 'text', 'edge', 'edge', 'plain'),
            ('updateTextStyle', 'weightedFontFamily on', 'box', 'part', 'plain', 'plain', 'plain'),
            ('updateTextStyle', 'weightedFontFamily on', 'bullet', 'part', 'plain', 'plain', 'plain'),
            ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'plain', 'edge', 'plain'),
            ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'plain', 'edge', 'styled'),
            ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'plain', 'plain', 'plain'),
            ('updateTextStyle', 'weightedFontFamily on', 'cell', 'part', 'plain', 'plain', 'styled'),
            ('updateTextStyle', 'weightedFontFamily on', 'cell', 'text', 'edge', 'edge', 'plain'),
            ('updateTextStyle', 'weightedFontFamily on', 'ordered', 'part', 'plain', 'plain', 'plain'),
        ),
    ),
)


def item_h3() -> list[dict]:
    out = []
    for n, (syncs, names) in enumerate(H3_GDOCS, 1):
        picks = [p for sync in syncs for p in sync]
        steps = [{**sync_step(f"sync {k}", f"{len(sync)} excerpts made as their commits left them: " + "; ".join(
            f"{f} {c} part {x}" for f, c, x in sync) + "; then `md2gdoc sync`", _picks_edit(picks, sync)),
            "edits": tuple(map(tuple, sync)), "writes": True} for k, sync in enumerate(syncs, 1)]
        out.append(G(f"H3 gdoc {n}, {len(picks)} excerpts", pack_text(picks, set()), "this repository's md files, "
                     "excerpts of their commits (live8_select.py --remainder), a plain paragraph between each two",
                     [*steps, quiet_last()], names, picks=picks))
    return out


# H4: other relative link targets, imported and by request; each batch alone, as Google may refuse one
RELATIVE = (("../x.md", "Up"), ("./x.md", "Dot"), ("/x", "Root"), ("x.md#part", "Part"), ("folder/", "Folder"))
RELATIVE_FILE = "Para before the block.\n\n" + "".join(f"{w} [link]({u}) words here.\n\n" for u, w in RELATIVE) + \
    "Plain words six seven eight nine ten.\n\nPara after the block.\n"


def _links_on(*pairs: tuple[str, str]):
    def plan(d: pilot.Doc, f: pilot.Doc) -> list[dict]:
        return [styled(d.start(w), d.end(w), {"link": {"url": u}}) for w, u in pairs]
    return plan


def item_h4() -> list[dict]:
    return [M("H4 other relative link targets", RELATIVE_FILE, OWN + ": a paragraph with a link of each form", [
        S("up and dot", "`updateTextStyle` link `../x.md` over `six` and `./x.md` over `seven`, one batch",
          _links_on(("six", "../x.md"), ("seven", "./x.md"))),
        S("part and folder", "`updateTextStyle` link `x.md#part` over `nine` and `folder/` over `ten`, one batch",
          _links_on(("nine", "x.md#part"), ("ten", "folder/"))),
        S("root", "`updateTextStyle` link `/x` over `eight`", _links_on(("eight", "/x")))])]


STAGE_7.update({  # the second part, in the order of worth the brief gives
    "H1": _s7("a new box after a box", item_h1, 2,
              "Which new box Google ticks: an open or a ticked item put in after a ticked item, after an open one "
              "before a ticked one, after a last ticked one; two items in one insert; the first part's G1 pair (the "
              "box after it deleted, then the new item put in), with one new item and with two."),
    "H2": _s7("a table's rows again", item_h2, 2,
              "The first part's G4 again, md2gdoc's new row taking off the styles it takes from the row beside it: "
              "under rows of a style, of code, a link and plain, last and in the middle; the syncs that did not run; "
              "a row under the header row alone, last."),
    "H3": _s7("the first part's G1 excerpts not run", item_h3, 2 * len(H3_GDOCS),
              "The step 3 list's excerpts whose syncs the first part did not reach, and those of its first syncs that "
              "put a row in, md2gdoc's guard of `proven` off for the shapes the gdoc names alone."),
    "H4": _s7("other relative link targets", item_h4, 2,
              "What Google stores and exports for `../x.md`, `./x.md`, `/x`, `x.md#part` and `folder/`, imported and "
              "by request."),
})
ITEMS.update({k: STAGE_7[k] for k in ("H1", "H2", "H3", "H4")})
_CHAIN_ASKED = ("Whether md2gdoc as built, its guard of `proven` on, writes whole commits of this repository's {} one "
                "after another as the model says, links as written, the shapes only the looser rule sends among them, "
                "and a sync after them is quiet.")
STAGE_7.update({  # the third part (J1 replaces G8, its chain)
    **{name: _s7(f"{file}, {len(commits)} whole commits, the guard on", (lambda n: lambda: chain_of(n))(name), 2,
                 _CHAIN_ASKED.format(file)) for name, file, commits in J_CHAINS},
    "J4": _s7("small cases the chains do not reach", item_j4, 2,
              "On Google, with the guard on: relative and anchor links written and pulled, the md's spelling kept; a "
              "link by a heading's id, its `{#slug}` read off; the refusals of `_inner_link_lost`, `_edge_backtick` "
              "and `_cell_aside`, each writing nothing."),
})
ITEMS.update({k: STAGE_7[k] for k in ("J1", "J2", "J3", "J4", "J5")})
STAGE_7["L1"] = _s7("link targets no request has written", item_l1, 2,
                    "What Google stores and exports for link targets md2gdoc's own requests have not written, each "
                    "put on by md2gdoc's `sync`: mailto, plain and with a subject, in a paragraph, an item and a cell, "
                    "in a paragraph split in two and one made a heading; real http and https hosts with a path, a "
                    "query, a fragment and an escape; `/x`, `x.md#part`, `x.md?q=1`, `a%20b.md`, `%C3%BCber.md` and "
                    "`guide/setup.md`; then a word changed beside each, and quiet syncs.")
ITEMS["L1"] = STAGE_7["L1"]
STAGE_7["L2"] = _s7("the rest of a URL's characters", item_l2, 2,
                    "What Google stores and exports for the characters a URL may hold that L1 did not send, each "
                    "target put on by md2gdoc's `sync`: a port, a user part, every sub-delimiter, `:` and `@` in a "
                    "path, a query and a fragment, an IPv4 host, `localhost`, a host in capitals, a Google Docs "
                    "heading link, a non-ASCII path, an anchor with `.` `_` `:` and `ü`, a relative target with "
                    "`, + @ =`, and "
                    "mailto with two addresses, a cc and a body; then a word changed beside each, and quiet syncs.")
ITEMS["L2"] = STAGE_7["L2"]
STAGE_7["L3"] = _s7("task lists of three items or more rewritten", item_l3, 2,
                    "Whether Google writes an open task list of three items or more as the model says when md2gdoc "
                    "rewrites it by its block, the list put back into its emptied first box by one insert: lists of "
                    "3, 5 and 8 items, one with `[-]` tasks, one with bold words, a code span and a link in items no "
                    "move rewrites, each task moved one place or more; a quiet sync after each.")
ITEMS["L3"] = STAGE_7["L3"]


# ---- stage 8: the fifth live run, task lists with a ticked box (PT-066, the plan of 2026-12-15, step 4)

# md2gdoc's own `sync`, built with PT-066 step 4's writes of a task list, then held shut by md2gdoc's guard
# UNPROVEN_TICKS, which the run lifted for its own process (`lift`, as stored) and which the build after it took out,
# and the guard of `proven` off for the shapes each measurement names alone, those its syncs sent on the model that
# SHAPES did not then hold (`allowed`, as stored); every sync then held to the model's answer, a quiet sync after each,
# as stage 7 holds its own. Lists of no person or client: made-up chores, and this repository's own chadkit/tasks.md
LIFT = ("one at a time", "inside a list")
K1_MD = """Para before the block.

## Release checklist

- [x] Draft the release notes
- [ ] Tag the build
- [x] Update the changelog
- [x] Run the smoke tests
- [ ] Publish the package

Sep 01 para words.

## Kitchen tasks

- [ ] Order new shelves
- [x] Clean the oven
- [x] Replace the filter

Sep 02 para words.

- [x] Book the venue
- [ ] Send invitations
- [ ] Confirm catering
- [x] Print the badges

Sep 03 para words.

- [ ] Renew the domain
- [x] Rotate the backup disks
- [ ] Review access logs
- [x] Patch the web server

Para after the block.
"""
EIGHT = "".join(f"- [ ] Pack box {n} of the archive\n" for n in range(1, 9))
K1_SYNCS = (
    ("two after the first, three between two ticked",
     "two tasks put in after the first ticked task of the release list, and three between its two ticked ones "
     "`Update the changelog` and `Run the smoke tests`",
     (("- [x] Draft the release notes\n", "- [x] Draft the release notes\n- [ ] Freeze the branch\n"
       "- [ ] Bump the version number\n"),
      ("- [x] Update the changelog\n", "- [x] Update the changelog\n- [ ] Check the licence headers\n"
       "- [ ] Rebuild the docs site\n- [ ] Sign the artefacts\n"))),
    ("eight at once, two at a list's end",
     "eight tasks put in at once after `Clean the oven`, ticked above and below; two after `Replace the filter`, the "
     "list's last, ticked",
     (("- [x] Clean the oven\n", "- [x] Clean the oven\n" + EIGHT),
      ("- [x] Replace the filter\n", "- [x] Replace the filter\n- [ ] Fix the cupboard door\n"
       "- [ ] Sharpen the knives\n"))),
    ("ticked, styled, beside a delete and another edit",
     "after `Book the venue` three tasks, the first and last ticked in the md, then after `Print the badges` three "
     "with code, a link and bold words; `Confirm catering` deleted, between two of the new ones' places, in the same "
     "batch; after `Rotate the backup disks` two tasks; and a word of `Sep 03` changed",
     (("- [x] Book the venue\n", "- [x] Book the venue\n- [x] Pay the deposit\n- [ ] Choose the menu\n"
       "- [x] Hire a photographer\n"),
      ("- [ ] Confirm catering\n", ""),
      ("- [x] Print the badges\n", "- [x] Print the badges\n- [ ] Run `make check` on the kiosk\n"
       "- [ ] Post the [venue map](https://example.com/map) online\n- [ ] Ask for **dietary** needs\n"),
      ("- [x] Rotate the backup disks\n", "- [x] Rotate the backup disks\n- [ ] Test a restore\n"
       "- [ ] Label the old disks\n"),
      ("Sep 01 para words.", "Sep 01 para words again."))),
)
K2_MD = """Para before the block.

- [x] Water the plants
- [ ] Feed the cat
- [x] Empty the bins
- [x] Sweep the porch
- [ ] Wash the car
- [x] Mow the lawn

Sep 01 para words.

- [ ] Call the plumber
- [x] Pay the `gas` bill
- [ ] Fix the **gate** latch
- [x] Paint the fence
- [ ] Clear the gutters

Sep 02 para words.

- Buy milk
- Buy bread
- Buy eggs
- Buy apples

Sep 03 para words.

- [ ] Plan the trip
- [x] Book the flights
- [ ] Find a hotel
- [ ] Rent a car
- [x] Get travel insurance

Para after the block.
"""
K2_SYNCS = (
    ("one between ticked ones, one ticked above and open below",
     "`Feed the cat` deleted, ticked above and below; `Paint the fence` deleted, open above and below; `Buy bread` "
     "deleted from a list with no box, which was the block rewrite before",
     (("- [ ] Feed the cat\n", ""), ("- [x] Paint the fence\n", ""), ("- Buy bread\n", ""))),
    ("two and three side by side, a styled one",
     "`Sweep the porch` and `Wash the car` deleted, ticked above and below; `Pay the gas bill` and `Fix the gate "
     "latch`, code and bold, deleted; `Buy eggs` deleted",
     (("- [x] Sweep the porch\n- [ ] Wash the car\n", ""),
      ("- [x] Pay the `gas` bill\n- [ ] Fix the **gate** latch\n", ""), ("- Buy eggs\n", ""))),
    ("moves inside a list",
     "`Find a hotel` moved down past `Rent a car`, between two open tasks under a ticked one; and two tasks put in "
     "after `Empty the bins`, ticked, where two tasks were deleted after it in the sync before",
     (("- [ ] Find a hotel\n- [ ] Rent a car\n", "- [ ] Rent a car\n- [ ] Find a hotel\n"),
      ("- [x] Empty the bins\n", "- [x] Empty the bins\n- [ ] Oil the hinges\n- [ ] Check the smoke alarm\n"))),
)
K3_MD = """Para before the block.

- [x] Sort the mail
- [x] File the receipts
- [x] Shred old papers

Sep 01 para words.

- [ ] Clean the windows
- [x] Dust the shelves
- [ ] Vacuum the stairs

Sep 02 para words.

- [x] Defrost the freezer
- [x] Wipe the `fridge` seals
- [ ] Restock the pantry

Para after the block.
"""
K3_SYNCS = (
    ("unticks between two boxes",
     "`File the receipts` made `[ ]`, ticked above and below; `Dust the shelves` made `[ ]`, open above and below; "
     "`Wipe the fridge seals`, code words, made `[-]`, ticked above, open below",
     (("- [x] File the receipts\n", "- [ ] File the receipts\n"), ("- [x] Dust the shelves\n", "- [ ] Dust the "
                                                                    "shelves\n"),
      ("- [x] Wipe the `fridge` seals\n", "- [-] Wipe the `fridge` seals\n"))),
    ("beside an unticked item",
     "after the unticks: `File the receipts` reworded, a task put in after `Dust the shelves`, and `Restock the "
     "pantry` reworded",
     (("- [ ] File the receipts\n", "- [ ] File the tax receipts\n"),
      ("- [ ] Dust the shelves\n", "- [ ] Dust the shelves\n- [ ] Polish the mirrors\n"),
      ("- [ ] Restock the pantry\n", "- [ ] Restock the pantry shelves\n"))),
)
# K4: this repository's chadkit/tasks.md, an excerpt of each commit of the real-edit replay that step 4 frees, as
# live.py `excerpts` cuts them (the excerpt that holds the list's change), its links as written, synced in commit
# order, three or four a sync
K4_PICKS = (("b294d9bc2f", 0), ("fb69a78835", 1), ("e7d14daf9b", 0), ("f97177bc3e", 0), ("0dad51354b", 0),
            ("ac8bd03771", 0), ("d3eef247ea", 1), ("fc8aaab600", 2), ("11235e68f3", 2), ("bd4f535943", 3))
K4_SYNCS = (K4_PICKS[:3], K4_PICKS[3:6], K4_PICKS[6:])


def _done(syncs: tuple, n: int) -> str:
    """A K item's md after its first `n` syncs (`_swaps`, each sync's in turn)."""
    def edit(text: str) -> str:
        for _, _, pairs in syncs[:n]:
            text = _swaps(*pairs)(text)
        return text
    return edit


def k_allow(md: str, texts: list[str]) -> list[tuple]:
    """The shapes a K measurement names: those its syncs send on the model, one after another, that `proven` does not
    take (`named_by_model`); since the build after the run, none, and the run's own list stands (`G`)."""
    named: set = set()
    for before, after in zip([md, *texts], texts):
        named |= set(named_by_model(before, after, lambda s: True))
    if not named:
        raise ValueError("every shape proven since the run")
    return sorted(named)


def K(name: str, md: str, source: str, syncs: tuple, edits: list, texts: list[str], **more) -> dict:
    """A product run of stage 8: each sync's md edit made on the md as the syncs before left it, and `md2gdoc
    sync`, then a quiet sync; `allow`'s shapes let through (`product_env`), and `lift`, the guards the run lifted,
    kept as the run stored it. `texts`: the md after each sync."""
    steps = []
    for (title, what, _), edit in zip(syncs, edits):
        steps += [{**sync_step(title, f"{what}; then `md2gdoc sync`", edit), "edits": (), "writes": True},
                  {**quiet_last(), "name": f"quiet, {title}"}]
    return {**G(name, md, source, steps, lambda: k_allow(md, texts), **more), "lift": list(LIFT)}


def _k(name: str, md: str, syncs: tuple) -> dict:
    return K(name, md, OWN + ": made-up task lists, a plain paragraph between each two", syncs,
             [_swaps(*pairs) for _, _, pairs in syncs], [_done(syncs, n)(md) for n in range(1, len(syncs) + 1)])


def item_k1() -> list[dict]:
    return [_k("K1 new tasks after a ticked one", K1_MD, K1_SYNCS)]


def item_k2() -> list[dict]:
    return [_k("K2 tasks deleted and moved inside a list", K2_MD, K2_SYNCS)]


def item_k3() -> list[dict]:
    return [_k("K3 a ticked box made open between two boxes", K3_MD, K3_SYNCS)]


def _bare_link(text: str) -> str:
    """The gdoc's address the old footer of chadkit/tasks.md held as a bare line, which the item file's leak check
    reads as an id, made a short one of its own, as `_neutral` makes a link's; and the names in those lines, a
    person's and other repositories', made plain words as long, which a live run never sends."""
    text = re.sub(r"https://docs\.google\.com/\S+", "https://x.com/gdoc", text)
    for name, plain in (("Chad", "Name"), ("smb-reports", "other-repos"), ("user-ck", "a-repos")):
        text = re.sub(rf"\b{name}\b", plain, text)
    return text


def item_k4() -> list[dict]:
    picks = [("chadkit/tasks.md", c, k) for c, k in K4_PICKS]
    syncs = [[("chadkit/tasks.md", c, k) for c, k in group] for group in K4_SYNCS]
    texts = [_bare_link(pack_text(picks, {p for g in syncs[:n + 1] for p in g})) for n in range(len(syncs))]
    named = tuple((f"sync {n}", f"{len(g)} excerpts made as their commits left them: " + "; ".join(
        f"{f} {c} part {x}" for f, c, x in g), ()) for n, g in enumerate(syncs, 1))
    return [K(f"K4 {len(picks)} excerpts of chadkit/tasks.md", _bare_link(pack_text(picks, set())),
              "this repository's chadkit/tasks.md, an excerpt of each commit step 4 frees, a plain paragraph between "
              "each two", named, [(lambda t: lambda _: t)(t) for t in texts], texts, picks=picks)]


def _s8(title: str, make, docs: int, asked: str, **more) -> dict:
    return {"stage": 8, "title": title, "make": make, "docs": docs, "asked": asked, **more}


STAGE_8 = {  # in the order of worth the brief gives
    "K1": _s8("new tasks after a ticked one, one insert each", item_k1, 2,
              "Whether two or more tasks put in right after a ticked one, each by an insert of its own, one newline "
              "and its words at the ticked box's end, the last first, come out open as the one task such an insert "
              "makes does (H1), the ticks around them kept: 2, 3 and 8 at once, between two ticked ones, at a list's "
              "end, ticked ones by the literal, code, a link and bold in their words, beside a delete and another "
              "edit in the same batch; and a sync after each quiet."),
    "K2": _s8("tasks deleted and moved inside a list", item_k2, 2,
              "Whether one or more tasks deleted between two others of one list, ticked above, below or both, leave "
              "each other task's tick as it was, as the model says; a list with no box, written in place where it "
              "was the block rewrite; styled words deleted; a task moved inside a list, a delete and an insert."),
    "K3": _s8("a ticked box made open between two boxes", item_k3, 2,
              "Whether R6's untick, the bullet taken off and made again over the item's text, of a ticked box between "
              "two others, ticked or open, made `[ ]` or `[-]`, leaves it a box in its place and its neighbours' "
              "ticks as they were, as the model says, its list id a new one; then edits beside it, and a quiet sync."),
    "K4": _s8("real edits of chadkit/tasks.md that step 4 frees", item_k4, 2,
              "Whether the excerpts of this repository's commits that step 4 frees on the model, ten, synced in "
              "commit order, come out as the model says, and a sync after each is quiet."),
}
ITEMS.update(STAGE_8)


# ---- stage 9, the sixth live run (PT-059): the footer's label the heading `## Read-only Footer - DO NOT EDIT BELOW`
# in the gdoc as in the md, `GDOC_LEVEL` 2 for the run alone (`product_env`); md2gdoc's own `init` and syncs, the guard
# of `proven` off for HEADING_LABEL_SHAPES alone, the shapes tests/test_writer.py `FooterHeading` names on the model
# that SHAPES does not hold; each step held to the model's answer, as stage 7 holds its own. Every write at the body's
# end that release 0.2.0 makes before the old label, made before the heading, and the old label made the heading
# after each kind of last block; each sync moves the time line on the item right under the heading. An unfinished
# measurement, cut short by a cap or by a call that failed past its retries, proves nothing: it is kept under
# `unfinished`, never among `measurements`, which alone `stage_rule(9)` may read (the plan's rule)
TYPED_TASK = "- [ ] T-003 typed under the footer\n"  # a task line a tool appended, as chadkit/tasks.md holds


def heading_shapes() -> list[tuple]:
    """The shapes stage 9 lets through, tests/test_writer.py's HEADING_LABEL_SHAPES."""
    return sorted(_writer_tests()[0].HEADING_LABEL_SHAPES)


def above_footer(block: str):
    """The md with `block` put at its body's end, right above its footer, the footer as it stands."""
    def edit(text: str) -> str:
        body, footer = md2gdoc.split_footer(text)
        if footer is None:
            raise NoPlace("the md holds no footer")
        return md2gdoc.with_footer(body + block, footer)
    return edit


# What the read after `init` waits for (`seen`): the label's first words, which only `init`'s whole replace puts in,
# and which Google exports as written under either label: `## **Read-only Footer For Sync**` (FT-564's raw import)
# and the paragraph `Read-only Footer For Sync` (the live run's B7 and E4, both runs); bold and an escaped hyphen
# stand after them. Never the md's last line, which Google exports otherwise for an image (IM-001: `![alpha
# image][image1]` and its definition) and for a code block's fence, which `_seen_of` reads as nothing.
N_SEEN = "Read-only Footer"


def N(name: str, markdown: str, source: str, syncs: list[tuple], init_level: int = 2, allow=None) -> dict:
    """A product run of stage 9: `init` with the gdoc's label at `init_level`, then each sync's md edit, `md2gdoc
    sync`, and a quiet sync last, `GDOC_LEVEL` 2 for every sync; the guard of `proven` lifted for `allow`,
    HEADING_LABEL_SHAPES unless given."""
    steps = [{**sync_step(title, f"{what}; then `md2gdoc sync`", edit), "edits": (), "writes": True}
             for title, what, edit in syncs] + [quiet_last()]
    return {**G(name, markdown, source, steps, heading_shapes() if allow is None else allow), "seen": N_SEEN,
            "setup": "init_b", "gdoc_level": 2, "init_level": init_level}


def _n(title: str, block: str, what: str) -> tuple:
    return title, what, above_footer(block)


TABLE_9 = "| a | b |\n| --- | --- |\n| c | d |\n"


def item_n1a() -> list[dict]:
    return [N("N1a a heading, a paragraph, a table and a paragraph above the heading label",
              "Alpha para.\n\n## Alpha heading\n", OWN + ": a paragraph and a heading", [
                  _n("a heading under it", "## Beta heading\n", "a heading put right under the md's last heading"),
                  _n("a paragraph under that", "\nPara after heading.\n", "a paragraph put under it"),
                  _n("a table", "\n" + TABLE_9, "a table of two rows put under that paragraph"),
                  _n("a paragraph under the table", "\nPara after table.\n", "a paragraph put under the table")])]


def item_n1b() -> list[dict]:
    return [N("N1b lists and paragraphs above the heading label", "Alpha para.\n", OWN + ": one paragraph", [
        _n("a list item", "\n- Item one\n", "a `-` list of one item put at the end"),
        _n("a list item under it", "- Item two\n", "a second item put right under it"),
        _n("a paragraph under the list", "\nPara after list.\n", "a paragraph put under the list"),
        _n("a box", "\n- [ ] Box one\n", "a task list of one open box put under it"),
        _n("a box under it", "- [ ] Box two\n", "a second open box put right under it"),
        _n("a paragraph under the boxes", "\nPara after box.\n", "a paragraph put under the boxes")])]


def item_n1c() -> list[dict]:
    return [N("N1c a paragraph first, a quote and a code block above the heading label", "", OWN + ": an empty md, "
              "its footer alone", [
        _n("a paragraph", "Para one.\n", "a paragraph put in the md of its footer alone, first in the gdoc"),
        _n("a quote", "\n> A quote.\n", "a quote put under it, written in its literal form"),
        _n("a paragraph under the quote", "\nPara after quote.\n", "a paragraph put under the quote"),
        _n("a code block", "\n```\nx = 1\n```\n", "a code block put under it, written in its literal form")])]


N2_LAST = (("a table", TABLE_9), ("a quote", "> A quote.\n"), ("a code block", "```\nx = 1\n```\n"),
           ("a rule", "---\n"), ("an image", f"![an image]({cases_mod.IMAGE})\n"))


def item_n2() -> list[dict]:
    word = ("a word changed", "`Alpha` made `Alef` in the md's first paragraph, which makes the label the heading in "
            "the same batch", lambda t: t.replace("Alpha para.", "Alef para.", 1))
    again = ("a word changed again", "`Alef` made `Alpha` again, the label no longer right under the code block",
             lambda t: t.replace("Alef para.", "Alpha para.", 1))
    # an image's gdoc has no model answer (the model makes no gdoc of the md), so nothing beyond SHAPES is let
    # through there: what it proves, stage 9's other measurements prove, and step 6's rule takes no shape from it
    out = [N(f"N2 the old label after {what}", "Alpha para.\n\n" + last, OWN + f": a paragraph and {what} last", [
        word, _n("a paragraph at the end", "\nPara at the end.\n", f"a paragraph put under {what}"),
        *([again] if what == "a code block" else [])], 0, [] if what == "an image" else None)
        for what, last in N2_LAST]
    out.append(N("N2 the old label after a numbered item", "Alpha para.\n\n1. First item\n",
                 OWN + ": a paragraph and a numbered list of one item last", [
                     word, _n("a numbered item under it", "2. Second item\n", "a numbered item put right under it")],
                 0))
    out.append(N("N2 the old label after ticked boxes", "Alpha para.\n\n- [x] Done one\n- [x] Done two\n",
                 OWN + ": a paragraph and two ticked boxes last, as chadkit/tasks.md ends", [
                     word, _n("a box under the ticked ones", "- [ ] Box new\n", "an open box put right under them"),
                     ("a task line under the footer", "a task line typed under the md's footer, as a tool appends "
                      "one", lambda t: t + TYPED_TASK),
                     _n("a paragraph at the end", "\nPara at the end.\n", "a paragraph put under the boxes")], 0))
    return out


def _s9(title: str, make, docs: int, asked: str, **more) -> dict:
    return {"stage": 9, "title": title, "make": make, "docs": docs, "asked": asked, **more}


STAGE_9 = {
    "N1a": _s9("a heading, a paragraph, a table and a paragraph right above the heading label", item_n1a, 2,
               "Whether `init` makes the old label the heading as the model does, and a heading right under the md's "
               "last heading, a paragraph under it (at the label's start, made NORMAL_TEXT), a table under that (at "
               "the empty paragraph above the label) and a paragraph under the table (at that empty paragraph, a "
               "newline first), each right above the heading label, come out as the model says; a sync after them "
               "quiet."),
    "N1b": _s9("lists and paragraphs right above the heading label", item_n1b, 2,
               "Whether a list item, an item right under it, a paragraph, a box, a box under it and a paragraph, each "
               "put right above the heading label, come out as the model says, the time line on the item under the "
               "heading moved by each sync; a sync after them quiet."),
    "N1c": _s9("a paragraph first, a quote and a code block right above the heading label", item_n1c, 2,
               "Whether `init` of an md of its footer alone makes the old label the heading, and a paragraph put in "
               "first in the gdoc (at the label's start, made NORMAL_TEXT), a quote in its literal form, a paragraph "
               "under the quote and a code block in its literal form, each right above the heading label, come out "
               "as the model says; a sync after them quiet."),
    "N2": _s9("the old label made the heading after each kind of last block", item_n2, 14,
              "Whether a gdoc as release 0.2.0 leaves it, its body ending in a table, a quote, a rule, an image, a "
              "numbered item or ticked boxes, gets the heading label in the batch of a word changed, as the model "
              "says, and then the write 0.2.0 makes after that block, right above the heading: a paragraph, a "
              "numbered item, or a box, a task line typed under the footer and a paragraph; after a code block, the "
              "old label kept by those two writes and made the heading by a word changed again; a sync after them "
              "quiet."),
}
ITEMS.update(STAGE_9)


def _files_linked(text: str) -> str:
    """A step's words with each of this repository's md files it names (stage 7's excerpts, `chadkit/tasks.md
    ad84b5db25 part 0`, and G5's target `docs/setup.md`) a link from the README's folder, as the gate's
    linked-references check asks."""
    path = r"((?:chadkit|docs)/[\w.-]+\.md|README\.md)"
    text = re.sub(r"`" + path + r"`", lambda m: f"[`{m.group(1)}`](../../../{m.group(1)})", text)
    return re.sub(r"(?<![`\w/.\[(])" + path + r"(?![`\w\]])", lambda m: f"[{m.group(1)}](../../../{m.group(1)})",
                  text)


def _linked_outside_code(lines: list[str]) -> list[str]:
    """The lines with each md file of this repository they name a link (`_files_linked`), but in a fenced block and
    where it is a link already."""
    out, fenced = [], False
    for line in "\n".join(lines).split("\n"):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        out.append(line if fenced or line.lstrip().startswith("```") else re.sub(
            r"(?<![`\w/.\[(])((?:chadkit|docs)/[\w.-]+\.md|README\.md)(?![`\w\]])",
            lambda m: f"[{m.group(1)}](../../../{m.group(1)})", line))
    return out


def _shapes_of(step: dict, before: dict) -> list:
    reqs = batch_of(step)
    return md2gdoc.request_shapes(before["documents.get"], reqs) if reqs else []


def verdict(step: dict, before: dict, want: dict | None, want_before: dict | None) -> str:
    """A step of run A against the model's answer, found by the machine: `refused` (Google refused the batch),
    `differs` and in what (md2gdoc did otherwise, planned other requests on Google's gdoc, or the gdoc after it is not
    the model's applied to the gdoc Google gave before it), or `as the model`."""
    if "no_place" in step:
        return f"not run: {step['no_place']}"
    if want is None:
        return "no answer of the model"
    if step.get("kind") == "sync":
        sent = [s for s in step["command"]["sent"] if s["call"] == "batch_update"]
        if any("error" in s for s in sent):
            return "refused: Google refused the batch, " + next(s["error"]["text"] for s in sent if "error" in s)[:200]
        said = []
        if step["command"]["exit"] != want["command"]["exit"]:
            said.append(f"md2gdoc's exit {step['command']['exit']} where the model's is {want['command']['exit']}")
        if "quiet" in step and step["quiet"] != want.get("quiet"):
            said.append(f"quiet {step['quiet']} where the model's is {want.get('quiet')}")
        if bool(sent) != bool(batch_of(want)):
            said.append("a batch sent" if sent else "no batch sent, where the model's sync sends one")
        elif sent and _shapes_of(step, before) != _shapes_of(want, want_before):
            said.append("md2gdoc planned other requests on Google's gdoc than on the model's")
    else:
        if "error" in step:
            return "refused: Google refused the batch, " + step["error"]["text"][:200]
        said = ["the model refuses the batch, Google applied it"] if "error" in want else []
    fields = model_fields(before, step) if batch_of(step) else []
    escapes = bool(fields) and fields[-1].startswith("the export: ") and _escapes_only(step, before)
    if escapes:
        fields = fields[:-1]
    if fields is None:
        said.append("the model does not take the batch")
    elif fields:
        said.append("the gdoc after it, against the model's batch applied to Google's gdoc before it: " +
                    "; ".join(fields))
    if said:
        return "differs: " + "; ".join(said) + ("; the export's escapes" if escapes else "")
    return "as the model" + (", but the export's escapes" if escapes else "")


def _escapes_only(step: dict, before: dict) -> bool:
    """Whether the export after a step and the model's after the same batch differ only in backslashes: the model's
    spelling of an export's escapes (`\\-`, `\\.`, `\\)`, `\\+`), which md2gdoc reads through, not the gdoc."""
    tdm = _model()
    try:
        d = tdm.Doc.of(before["documents.get"], before["export"]["text"])
        d.apply(batch_of(step))
    except Exception:  # noqa: BLE001 - a batch the model does not take is said by `model_fields`
        return False
    return _unescaped(d.export()) == _unescaped(step["after"]["export"]["text"])


def _unescaped(text: str) -> str:
    """An export with each escape's backslash taken off, the character it escapes kept: a real backslash, written
    `\\\\`, stays one, so one lost or doubled still shows."""
    return re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", text)


def verdicts(m: dict) -> list[str]:
    """Each step by `verdict`, and the import first, Google's against the model's: of every run, a line the runs differ
    in said for each and marked so, never ending `as the model`."""
    every = [_run_verdicts(run, m.get("model") or {}) for run in m["runs"]]
    if all(v == every[0] for v in every):
        return every[0]
    names = [run.get("run", str(n)) for n, run in enumerate(m["runs"])]
    out = []
    for k in range(max(map(len, every))):
        said = [v[k] if k < len(v) else "none" for v in every]
        out.append(said[0] if len(set(said)) == 1 else
                   "; ".join(f"run {r}: {x}" for r, x in zip(names, said)) + " (the runs differ)")
    return out


def _run_verdicts(run: dict, model: dict) -> list[str]:
    if "before" not in run:
        return [f"not run: {run.get('error') or run.get('init_failed')}"]
    if "error_of_the_model" in model or "before" not in model:
        out = [f"not modelled: {model.get('error_of_the_model')}"]
        wanted = []
    else:
        tdm = _model()
        same = (tdm.shape(run["before"]["documents.get"]) == tdm.shape(model["before"]["documents.get"]),
                run["before"]["export"]["text"] == model["before"]["export"]["text"])
        out = ["the import: " + ("as the model" if all(same) else "differs: " + " and ".join(
            f"another {w}" for s, w in zip(same, ("gdoc", "export")) if not s))]
        wanted = pilot.states(model)
    for k, (step, before, _) in enumerate(pilot.states(run)):
        want = wanted[k] if k < len(wanted) else (None, None, None)
        out.append(f"`{step['step']}`: {verdict(step, before, want[0], want[1])}")
    return out


def observed_7(item: str, ms: dict) -> list[str]:
    """Stage 7: each step's verdict against the model's answer computed before the run, of every run."""
    return [f"{_files_linked(name)}: " + ". ".join(verdicts(m)) + "." for name, m in ms.items()]


def measurements(item: str) -> list[dict]:
    return ITEMS[item]["make"]()


def item_path(item: str) -> Path:
    return LIVE_DIR / f"item-{item}.json"


# ---- the ledger and the Docs alive, outside the repository

def _json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def docs_counted() -> dict:
    return _json(rt.pool_dir() / LEDGER, {"created": 0, "ceiling": CEILING, "by_stage": {}, "by_item": {}})


def count_doc(stage: int, item: str, limit: int) -> None:
    """Count one Doc about to be created; at the ceiling or the stage's limit none is created and the run stops.
    Counted before the call, so a Doc whose answer was lost is counted too."""
    with rt._locked(rt.pool_dir() / "ledger.lock"):
        ledger = docs_counted()
        if ledger["created"] >= CEILING:
            raise rt.Stop(f"{ledger['created']} Docs created for the live measurement, its ceiling for every stage "
                          f"is {CEILING} ({LEDGER}): no further Doc is created")
        if ledger["by_stage"].get(str(stage), 0) >= limit:
            raise rt.Stop(f"{ledger['by_stage'].get(str(stage), 0)} Docs created for stage {stage}, the limit given "
                          f"is {limit}: no further Doc is created")
        ledger["created"] += 1
        ledger["by_stage"][str(stage)] = ledger["by_stage"].get(str(stage), 0) + 1
        ledger["by_item"][item] = ledger["by_item"].get(item, 0) + 1
        rt.write_atomic(rt.pool_dir() / LEDGER, json.dumps(ledger, indent=1) + "\n")


def left_to_create(stage: int, limit: int) -> int:
    ledger = docs_counted()
    return min(CEILING - ledger["created"], limit - ledger["by_stage"].get(str(stage), 0))


def alive(change=None) -> dict:
    """The Docs this script created and has not trashed, id to name; `change` edits the list under the lock."""
    with rt._locked(rt.pool_dir() / "ledger.lock"):
        docs = _json(rt.pool_dir() / ALIVE, {})
        if change is not None:
            change(docs)
            rt.write_atomic(rt.pool_dir() / ALIVE, json.dumps(docs, indent=1) + "\n")
        return docs


class Recorder(pilot.PilotLive):
    """pilot.py's calls, with this script's own count of Docs, list of the Docs alive and name."""

    item, stage, limit = "", 1, 0

    def __init__(self):
        """record.py's, connected through a copy of the profile's token in a folder of this process's own: a token
        Google refreshes in this run is written there, never back into the real config directory, which is read for
        the token alone (and holds the ledger)."""
        self.token = md2gdoc.profile_dir(None) / md2gdoc.TOKEN_FILE
        own = Path(tempfile.mkdtemp(prefix="md2gdoc-live-token-"))
        atexit.register(shutil.rmtree, own, True)
        _copy_token(self.token, own)
        keep = os.environ.get("MD2GDOC_CONFIG_DIR")
        os.environ["MD2GDOC_CONFIG_DIR"] = str(own)
        try:
            super().__init__()
        finally:
            _put_env("MD2GDOC_CONFIG_DIR", keep)

    def token_source(self) -> Path | None:
        return self.token

    def product_drive(self, account, scope):
        """The Drive md2gdoc's own `connect` makes in a product run, from the run's config directory, no browser."""
        return CONNECT(account, scope, login=False)

    def batch_target(self, doc_id: str, requests: list[dict], revision: str) -> dict:
        """One batchUpdate with `targetRevisionId`, which md2gdoc's Drive never sends: the Docs API's own call."""
        body = {"requests": requests, "writeControl": {"targetRevisionId": revision}}
        return self.call("documents.batchUpdate (targetRevisionId)",
                         lambda: self.d.docs.documents().batchUpdate(documentId=doc_id, body=body).execute(), True)

    def create(self, name: str, markdown: str) -> dict:
        count_doc(self.stage, self.item, self.limit)
        made = self.call("files.create", lambda: self.d.create(name, markdown, None))
        self.created += 1
        self.made.append(made["doc_id"])
        alive(lambda docs: docs.__setitem__(made["doc_id"], name))
        return made

    def trash(self, doc_id: str) -> None:
        rt.Live.trash(self, doc_id)
        alive(lambda docs: docs.pop(doc_id, None))

    def listed(self) -> list[dict]:
        """The Docs Drive lists under this script's name that are not in the trash."""
        got = self.call("files.list", lambda: self.d.api.files().list(
            q=f"name contains '{NAME}' and trashed = false", fields="files(id,name)", pageSize=200,
            supportsAllDrives=True).execute())
        return got.get("files", [])

    def named(self) -> list[str]:
        return sorted(f["name"] for f in self.listed())

    def sweep_all(self) -> int:
        """Trash what the list of Docs alive holds, then what Drive lists under this script's name."""
        n = self.sweep(list(alive()))
        return n + self.sweep([f["id"] for f in self.listed()])


def _copy_token(token: Path | None, folder: Path) -> None:
    """The profile's token copied into a config directory of its own, under the profile's name; the real one is only
    read."""
    if token is not None and token.exists():
        (folder / token.parent.name).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(token, folder / token.parent.name / token.name)


def _put_env(key: str, value: str | None) -> None:
    if value is None:
        os.environ.pop(key, None)
    else:
        os.environ[key] = value


class Capped(Recorder):
    """The recorder of every stage and of every command that calls Google (PT-080; of stages 4 to 6 until then):
    every try of every call counted in its ledger before it is sent, every gdoc listed there with when it was made
    and trashed."""

    ledger: Path | None = None

    def __init__(self):
        if self.ledger is None:  # its own ledger, never one the environment names
            raise rt.Stop("live.py: no ledger is named: a command that calls Google is given --ledger PATH")
        super().__init__()

    def count(self, name: str, answered: bool = False, refused: bool = False) -> None:
        """Nothing: `call` counts each try in this recorder's own ledger, so record.py's `Live.call` does not."""

    def call(self, name: str, fn, write: bool = False, again: bool = True):
        def counted():
            try:
                gate(self.ledger, name)
            except Exception as e:  # the ledger's own fault: never "no answer" from Google for md2gdoc to meet
                raise rt.RecorderFault(f"the ledger of calls: {type(e).__name__}: {e}") from e
            return fn()
        return super().call(name, counted, write, again)

    def create(self, name: str, markdown: str) -> dict:
        made = super().create(name, markdown)
        _ledger_change(self.ledger, lambda led: led["gdocs"].__setitem__(made["doc_id"], {
            "name": name, "item": self.item, "made": rt.now(), "trashed": None}))
        return made

    def trash(self, doc_id: str) -> None:
        super().trash(doc_id)

        def change(led: dict) -> None:
            g = led["gdocs"].setdefault(doc_id, {"name": "found by name", "item": None, "made": None})
            g["trashed"] = rt.now()
        _ledger_change(self.ledger, change)

    def sweep_all(self) -> int:
        """Trash the gdocs this recorder made and has not trashed, by their ids alone: one found by the script's name
        is another run's, so it is named at the end and left. Stages 1 to 3, capped since PT-080, sweep by name too,
        as they did before (Recorder's)."""
        return Recorder.sweep_all(self) if self.stage <= 3 else self.sweep(list(alive()))

    def in_trash(self, doc_id: str) -> bool:
        got = self.call("files.get (trashed)", lambda: self.d.api.files().get(
            fileId=doc_id, fields="trashed", supportsAllDrives=True).execute())
        return bool(got.get("trashed"))


def estimate(m: dict) -> int:
    """The calls a measurement may take, from this script's own counts against the fake, with room for a read that
    takes a round more: a product run's two commands, else a read of four calls and a write for each step."""
    per = 7 + (10 if m.get("setup", "put") != "put" else 0) + sum(
        1 if s["kind"] == "doc edit" else 4 if s["expect"] == "quiet" else 10 for s in m["steps"]) if \
        m.get("own_reads") else 32 if m.get("kind") == "product" else 7 + 7 * len(m["steps"])
    return per * len(runs_of(m))


class FakeProductDrive(pilot.FakeDrive):
    """pilot.py's fake with the calls md2gdoc makes beyond the pilot's: the version, the comments, the lookup."""

    def version(self, doc_id: str) -> int:
        return self.files[doc_id]["rev"]

    def insert_comment(self, doc_id: str, start: int, end: int, content: str) -> str:
        f = self.files[doc_id]
        f["comments"] = f.get("comments", 0) + 1
        return f"kix.fakecomment{f['comments']:04d}"

    def reply(self, doc_id: str, comment_id: str, content: str) -> None:
        pass

    def delete_comment(self, doc_id: str, comment_id: str) -> None:
        pass

    def lookup(self, doc_id: str) -> dict:
        return {"doc_id": doc_id, "link": f"https://docs.google.com/document/d/{doc_id}/edit",
                "version": self.files[doc_id]["rev"]}

    def batch_update(self, doc_id: str, requests: list[dict], revision_id: str | None = None) -> dict:
        """pilot.py's fake, which takes a request of no range it does not know (a table's, a named range's) as
        answered and changes nothing for it, and refuses a text put in a footnote it does not hold."""
        f = self.files[doc_id]
        known = []
        for req in requests:
            (kind, body), = req.items()
            segment = (body.get("location") or body.get("range") or {}).get("segmentId")
            if segment and segment not in f["notes"]:
                raise pilot._Fake.HttpError(400, "the fake's refusal: no such segment")
            if segment and kind == "deleteContentRange":
                continue
            if kind == "updateParagraphStyle" and "namedStyleType" not in body.get("paragraphStyle", {}):
                continue  # a reset of fields with no value (stage 4's), which the fake holds none of
            if kind in ("insertText", "deleteContentRange", "createFootnote", "insertInlineImage") or \
                    "range" in body:
                known.append(req)
        got = super().batch_update(doc_id, known, revision_id)
        if len(known) != len(requests):
            got["replies"] = [{}] * len(requests)
        return got


class FakeRecorder(Recorder, pilot.FakeLive):
    """The recorder against pilot.py's fake of Google, for the dry run: it shows the code runs, nothing of Google."""

    def __init__(self):
        pilot.FakeLive.__init__(self)
        self.d = FakeProductDrive()
        self.d.api = pilot._FakeFiles(self.d)

    def token_source(self) -> Path | None:
        return None

    def product_drive(self, account, scope):
        return self.d

    def batch_target(self, doc_id: str, requests: list[dict], revision: str) -> dict:
        return self.call("documents.batchUpdate (targetRevisionId)",
                         lambda: self.d.batch_update(doc_id, requests, None), True)


class ModelDrives(FakeProductDrive):
    """Google as the model of a gdoc (tests/test_docmodel.py) has it, for stage 6's dry run: each gdoc made of a case's
    file is Google's recorded import of it, any other the model's import."""

    def __init__(self):
        super().__init__()
        self.docs: dict = {}
        self.imports = False  # stage 9: `files.update` the model's import of the markdown sent, as `create` makes one

    def update(self, doc_id: str, markdown: str) -> int:
        """`files.update`; for stage 9 (`imports`, `run_product`), the gdoc the model's import makes of the markdown,
        as tests/test_writer.py `ImportingDrive` makes it, so that `init`'s footer, sent by a whole replace, is in the
        model's gdoc; before it, the pilot's fake alone, which every stage before keeps."""
        rev = super().update(doc_id, markdown)
        if self.imports and doc_id in self.docs:
            W, D = _writer_tests()
            doc = D.Doc.parse(markdown, exact=False)
            if doc is not None:
                doc.revision = self.docs[doc_id].doc.revision + 1
                self.docs[doc_id] = W.ModelDrive(doc)
                return doc.revision
        return rev

    def create(self, name: str, markdown: str, folder) -> dict:
        W, D = _writer_tests()
        made = super().create(name, markdown, folder)
        cid = next((c for c, case in cases_mod.BY_ID.items() if _lf(case["markdown"]) == markdown), None)
        imp = ((rt.load_record(cid, share=True) or {}).get("raw", {}) if cid else {}).get("observed", {}).get("import")
        doc = D.Doc.of(D.get_of(imp["documents.get"]), D.text_of(imp["export"])) if imp else \
            D.Doc.parse(markdown, exact=False)
        if doc is not None:  # a file the model makes no gdoc of (HTML) is the pilot's fake's
            self.docs[made["doc_id"]] = W.ModelDrive(doc)
        return made

    def export(self, doc_id: str) -> str:
        return self.docs[doc_id].export(doc_id) if doc_id in self.docs else super().export(doc_id)

    def get_doc(self, doc_id: str, comments: bool = False) -> dict:
        return self.docs[doc_id].get_doc(doc_id, comments) if doc_id in self.docs else \
            super().get_doc(doc_id, comments)

    def version(self, doc_id: str) -> int:
        return self.docs[doc_id].version(doc_id) if doc_id in self.docs else super().version(doc_id)

    def batch_update(self, doc_id: str, requests: list[dict], revision_id: str | None = None) -> dict:
        if doc_id not in self.docs:
            return super().batch_update(doc_id, requests, revision_id)
        drive = self.docs[doc_id]
        own = [r["updateParagraphStyle"] for r in requests if set(r.get("updateParagraphStyle", {}).get(
            "paragraphStyle", {})) & {"alignment", "lineSpacing"}]
        for body in own:  # formatting by hand that the model's `apply` does not take, and md2gdoc never sends
            for _, para in drive.doc._range_paras(body["range"]):
                para.style.update(body["paragraphStyle"])
        return drive.batch_update(doc_id, [r for r in requests if r.get("updateParagraphStyle") not in own],
                                  revision_id)


class ModelRecorder(FakeRecorder):
    """The recorder against the model of a gdoc."""

    def __init__(self):
        super().__init__()
        self.d = ModelDrives()
        self.d.api = pilot._FakeFiles(self.d)


class ModelExpect(ModelRecorder):
    """The recorder against the model of a gdoc, for a stage 7 measurement's expected answer: computed before its runs,
    counting no gdoc in any ledger and listing none as alive."""

    def create(self, name: str, markdown: str) -> dict:
        made = self.call("files.create", lambda: self.d.create(name, markdown, None))
        self.made.append(made["doc_id"])
        return made

    def trash(self, doc_id: str) -> None:
        rt.Live.trash(self, doc_id)


def model_answer(item: str, m: dict) -> dict:
    """The measurement run on the model of a gdoc (tests/test_docmodel.py), md2gdoc's own commands and the recorder's
    batches alike, the gdoc made of the file being the model's import: the answer each step is held to, computed
    before the runs and never observed. Where the model does not take a step, its words."""
    if _writer_tests()[1].Doc.parse(m["markdown"], exact=False) is None:
        return {"run": "model", "error_of_the_model": "the model's import makes no gdoc of the file"}
    keep = (pilot.LATER, rt.GAP, time.sleep, CURRENT["export"], CURRENT["plan"], list(CURRENT["done"]))
    pilot.LATER, rt.GAP, time.sleep = 0, 0, lambda seconds: None
    try:
        expect = ModelExpect()
        expect.limit, expect.stage, expect.item = 1, ITEMS[item]["stage"], item
        return mask_named((run_product if m.get("kind") == "product" else run_once)(expect, item, m, "model"))
    except (Exception, rt.Fatal) as e:  # noqa: BLE001 - a model that cannot run the measurement is said, not hidden
        return {"run": "model", "error_of_the_model": f"{type(e).__name__}: {str(e)[:300]}"}
    finally:
        pilot.LATER, rt.GAP, time.sleep = keep[:3]
        CURRENT["export"], CURRENT["plan"], CURRENT["done"] = keep[3], keep[4], keep[5]


# ---- the product's own run: its folder, its config directory, its Drive, its commands

class ConfigGuard(rt.Stop):
    """A product run whose config directory would be the real one: nothing of it is run."""


def guard(cfg: Path, outside: Path) -> None:
    """The product's config directory is the run's own, never the one the recorder's ledger is in, nor md2gdoc's
    default one in the home folder; else the run stops before md2gdoc is called."""
    real = {p.resolve() for p in (outside, Path.home() / ".config" / "md2gdoc",
                                  Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "md2gdoc")}
    if cfg.resolve() in real:
        raise ConfigGuard(f"a product run's config directory would be {cfg}, a real one: nothing run")


class Run:
    """One run of a product measurement: a folder outside the repository with the file and its state file, a config
    directory of its own holding a copy of the token, a masker, and the Docs it made."""

    def __init__(self, live: Recorder, item: str, m: dict, run: str):
        self.live, self.item, self.m, self.run = live, item, m, run
        made = tempfile.mkdtemp(prefix="md2gdoc-live-")
        self.tmp = Path(made).resolve()
        self.md, self.cfg = self.tmp / "case.md", self.tmp / "config"
        self.masker = rt.Masker((str(self.tmp), "TMP"), (made, "TMP"), (str(ROOT), "REPO"),
                                (str(Path.home()), "HOME"))
        self.made: list[str] = []
        self.doc_id: str | None = None
        self.sent: list = []
        self.reads: list = []
        self.raw: list = []  # what md2gdoc read and wrote in the command, in order, unmasked (`own_reads_step`)
        self.passing: list = []
        self.clock = CLOCK.format(0)
        self.first: pilot.Doc | None = None
        self.meddled = False
        _copy_token(live.token_source(), self.cfg)

    def adopt(self, made: dict) -> None:
        self.made.append(made["doc_id"])
        self.doc_id = self.doc_id or made["doc_id"]
        self.masker.learn_doc(made["doc_id"])

    def text(self) -> str:
        return self.md.read_bytes().decode("utf-8", "surrogateescape")

    def close(self) -> None:
        try:
            for doc_id in self.made:
                self.live.trash(doc_id)
        finally:
            shutil.rmtree(self.tmp, ignore_errors=True)


class ProductDrive:
    """Stands where md2gdoc's Drive stands in a product run and passes each call to the Drive md2gdoc's `connect`
    made (or the fake's). Each write is kept as sent, its ids masked, with Google's answer or refusal; each read is
    named. No call is tried again: an answer that may not come again ends the measurement unfinished."""

    def __init__(self, ctx: Run, d):
        self.ctx, self.d = ctx, d

    def _shown(self, args: dict) -> dict:
        return self.ctx.masker.mask(copy.deepcopy(args))

    def _do(self, call: str, args: dict, fn, write: bool = False, shape=lambda r: r):
        ctx = self.ctx
        try:
            r = ctx.live.call(f"{call} (md2gdoc)", fn, write, again=False)
        except Exception as e:
            kind = rt.passing(e)
            if kind:
                ctx.passing.append(f"{call}: {kind}")
            if pilot._is_http(e):
                ctx.sent.append({"call": call, "args": self._shown(args), "error": pilot.refusal(e, ctx.masker)})
            raise
        if write:
            ctx.sent.append({"call": call, "args": self._shown(args), "reply": ctx.masker.mask(shape(r))})
        else:
            ctx.reads.append(call)
        return r

    def create(self, name, markdown, folder):
        made = self.ctx.live.create(DOC_NAME.format(self.ctx.item), markdown)  # counted, named as every Doc here
        self.ctx.adopt(made)
        self.ctx.sent.append({"call": "create", "args": {"markdown": rt.T(self.ctx.masker.text(markdown))},
                              "reply": self.ctx.masker.mask({**made, "version": "VERSION"}),
                              "_name": "named as the recorder names its Docs, not as md2gdoc asked"})
        return made

    def export(self, doc_id):
        got = self._do("export", {}, lambda: self.d.export(doc_id))
        self.ctx.raw.append(("export", got))
        return got

    def update(self, doc_id, markdown):
        return self._do("update", {"markdown": rt.T(markdown)}, lambda: self.d.update(doc_id, markdown), True,
                        lambda r: "VERSION")

    def version(self, doc_id):
        return self._do("version", {}, lambda: self.d.version(doc_id))

    def get_doc(self, doc_id, comments=False):
        got = self._do("get_doc" + (" (comments)" if comments else ""), {}, lambda: self.d.get_doc(doc_id, comments))
        learn_people(self.ctx.masker, got)
        if not comments:
            self.ctx.raw.append(("get", got))
        return got

    def batch_update(self, doc_id, requests, revision_id=None):
        meddle = self.ctx.m.get("meddle")
        if meddle and meddle[0] == "before" and not self.ctx.meddled:
            self._meddle(doc_id, meddle, "between md2gdoc's settled read and its batch")
        got = self._do("batch_update", {"requests": requests, "requiredRevisionId": revision_id},
                       lambda: self.d.batch_update(doc_id, requests, revision_id), True)
        self.ctx.raw.append(("batch", None))
        if meddle and meddle[0] == "after" and not self.ctx.meddled:
            self._meddle(doc_id, meddle, "right after md2gdoc's batch")
        return got

    def _meddle(self, doc_id, meddle, when: str) -> None:
        """The recorder's own API edit standing for a person, planned on a `documents.get` of its own, sent with no
        write control, once in the run; kept among what the command sent, under its own name."""
        ctx = self.ctx
        ctx.meddled = True
        live = ctx.live
        reqs = meddle[1](pilot.Doc(live.get_doc(doc_id)), None)
        entry: dict = {"call": f"the recorder's own edit, {when}", "args": {"requests": ctx.masker.mask(reqs)}}
        try:
            entry["reply"] = ctx.masker.mask(live.batch_update(doc_id, reqs, None))
        except Exception as e:
            if not pilot._is_http(e):
                raise
            entry["error"] = pilot.refusal(e, ctx.masker)
        ctx.sent.append(entry)

    def insert_comment(self, doc_id, start, end, content):
        return self._do("insert_comment", {"start": start, "end": end, "content": content},
                        lambda: self.d.insert_comment(doc_id, start, end, content), True, lambda r: {"commentId": r})

    def reply(self, doc_id, comment_id, content):
        return self._do("reply", {"commentId": comment_id, "content": content},
                        lambda: self.d.reply(doc_id, comment_id, content), True)

    def delete_comment(self, doc_id, comment_id):
        return self._do("delete_comment", {"commentId": comment_id},
                        lambda: self.d.delete_comment(doc_id, comment_id), True)

    def lookup(self, doc_id):
        return self._do("lookup", {}, lambda: self.d.lookup(doc_id))


@contextlib.contextmanager
def product_env(ctx: Run, argv: list[str], take_over: bool = True):
    """What md2gdoc runs in for one command of a product run: the run's config directory (guarded), `TAKE_OVER` on
    (off for the `init` of a setup that wants a state of rules 1, `run_product`), the read gap a fresh process has,
    the footer's time the step's, the run's folder; everything put back after."""
    guard(ctx.cfg, md2gdoc.config_dir())
    keep = (os.environ.get("MD2GDOC_CONFIG_DIR"), md2gdoc.TAKE_OVER, md2gdoc.READ_GAP, md2gdoc.connect,
            md2gdoc.footer_now, os.getcwd(), sys.argv, rt.pool_dir, md2gdoc.BLOCK_GUARD, md2gdoc.proven,
            md2gdoc.sendable_target, md2gdoc.GDOC_LEVEL)
    pool = rt.pool_dir()  # the recorder's ledger, pacing and list of Docs alive stay where they are
    real_footer = md2gdoc.footer_now

    def factory(account, scope=None):
        if md2gdoc.config_dir().resolve() != ctx.cfg.resolve():
            raise ConfigGuard(f"md2gdoc's config directory in a product run is not the run's own: "
                              f"{ctx.masker.text(str(md2gdoc.config_dir()))}")
        return ProductDrive(ctx, ctx.live.product_drive(account, scope))

    rt.pool_dir = lambda: pool
    os.environ["MD2GDOC_CONFIG_DIR"] = str(ctx.cfg)
    md2gdoc.TAKE_OVER, md2gdoc.READ_GAP = take_over, float(md2gdoc.OPTIONS["read_gap"][1])
    md2gdoc.connect = factory  # `uses_config` reads the config file where the Drive is md2gdoc's `connect`
    md2gdoc.footer_now = lambda md, link: [md2gdoc.FOOTER_MARK + ctx.clock, *real_footer(md, link)[1:]]
    try:
        if getattr(ctx, "gdoc_level", None) is not None:  # stage 9: the gdoc's label level for this run alone
            md2gdoc.GDOC_LEVEL = ctx.gdoc_level
        md2gdoc.BLOCK_GUARD = not ctx.m.get("unguarded")  # off for a measurement of stage 4's block rewrite alone
        if ctx.m.get("allow"):  # stage 7: the guard of `proven` off for the shapes the measurement names alone
            named, kept = frozenset(map(tuple, ctx.m["allow"])), keep[9]
            md2gdoc.proven = lambda shape: kept(shape) or tuple(shape) in named
        if ctx.m.get("targets"):  # and `sendable_target` off for the link targets it names alone (L1)
            sent, held = frozenset(ctx.m["targets"]), keep[10]
            md2gdoc.sendable_target = lambda url: held(url) or url in sent
        os.chdir(ctx.tmp)
        sys.argv = ["md2gdoc.py", *argv]
        yield factory
    finally:
        _put_env("MD2GDOC_CONFIG_DIR", keep[0])
        md2gdoc.TAKE_OVER, md2gdoc.READ_GAP, md2gdoc.connect, md2gdoc.footer_now = keep[1:5]
        os.chdir(keep[5])
        sys.argv, rt.pool_dir, md2gdoc.BLOCK_GUARD, md2gdoc.proven, md2gdoc.sendable_target = keep[6:11]
        md2gdoc.GDOC_LEVEL = keep[11]
        md2gdoc.CONFIG.clear()


REFUSED_TOKEN = ("the token did not refresh", "no usable token")


def product(ctx: Run, argv: list[str], take_over: bool = True) -> dict:
    """One md2gdoc command as its command line runs it: exit code, what it printed, what it sent. A message raised
    as SystemExit and a Google error are exit 1 with the line on stderr, as `cli` makes them; any other exception is
    the product crashing, kept as `crash`. A token Google refuses stops the whole run."""
    ctx.sent, ctx.reads, ctx.passing, ctx.raw = [], [], [], []
    out, err = io.StringIO(), io.StringIO()
    crash, code = None, None
    with product_env(ctx, argv, take_over) as factory:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = md2gdoc.main(argv, drive=factory)
            except SystemExit as e:
                if isinstance(e.code, str):
                    print(e.code, file=sys.stderr)
                    code = 1
                else:
                    code = e.code or 0
            except Exception as e:
                if pilot._is_http(e):
                    print(f"md2gdoc: Google error: {e}", file=sys.stderr)
                    code = 1
                else:
                    frames = traceback.extract_tb(e.__traceback__)
                    crash = {"type": type(e).__name__, "message": str(e)[:500],
                             "in": [f"{Path(f.filename).name}:{f.name}" for f in frames
                                    if Path(f.filename).name == "md2gdoc.py"]}
    said = err.getvalue()
    if any(x in said for x in REFUSED_TOKEN):
        raise rt.Stop(f"Google refused the token in md2gdoc's own connect: {said.strip()}")
    if ctx.passing:
        raise rt.Unfinished(f"md2gdoc's `{argv[0]}` met an answer that may not come again: {ctx.passing[0]}")
    m = ctx.masker
    cmd = {"argv": argv, "exit": code, "stdout": rt.T(m.text(out.getvalue())), "stderr": rt.T(m.text(said)),
           "sent": ctx.sent, "_reads": ctx.reads}
    if crash:
        cmd["crash"] = m.mask(crash)
    return cmd


def way_of(cmd: dict) -> tuple[str, str]:
    """The way a command wrote the Doc, from what it sent and its exit: requests, the literal form, the whole replace
    and its reason, nothing written, a conflict, exit 3, another exit, a crash."""
    code, said = cmd["exit"], cmd["stderr"]["text"]
    applied = [s for s in cmd["sent"] if "reply" in s]
    if "crash" in cmd:
        return "crash", f"{cmd['crash']['type']}: {cmd['crash']['message'][:200]}"
    if code == 2:
        return "conflict", said.strip().split("\n")[-1][:300]
    if code == 3:
        return "exit 3", said.strip()[:300]
    if code != 0:
        return f"exit {code}", said.strip()[:300]
    calls = [s["call"] for s in applied]
    if "update" in calls:
        found = re.search(r"a whole replace of the Doc: ([^\n]*)", said) or \
            re.search(r"by a whole replace \(([^\n]*)\)", cmd["stdout"]["text"])
        return "whole replace", found.group(1) if found else ""
    if "batch_update" in calls:
        last = [s for s in applied if s["call"] == "batch_update"][-1]["args"]["requests"]
        literal = any(LITERAL.search(r.get("insertText", {}).get("text", "")) for r in last)
        return ("literal" if literal else "requests"), ""
    return "nothing written", ""


def closing_check(cmd: dict) -> str:
    """The verdict of md2gdoc's closing check after a write by requests, as the command's exit and words give it."""
    batches = [s for s in cmd["sent"] if s["call"] == "batch_update"]
    if not batches:
        return "not run: no requests sent"
    if any("error" in s for s in batches):
        return "not run: Google refused the batch"
    said = cmd["stderr"]["text"]
    if cmd["exit"] == 3 and "does not read as the file" in said:
        return "failed: " + next(line for line in said.split("\n") if "does not read as the file" in line)[:300]
    return "passed" if cmd["exit"] == 0 else f"not reached: exit {cmd['exit']}"


def reads_as(export: str, text: str, doc_id: str):
    """Whether the Doc's export reads as the file, unit for unit, by md2gdoc's own reading, the footer cut off each."""
    try:
        a, b = ([md2gdoc.reading(u) for u in md2gdoc.units(md2gdoc.split_footer(t, doc_id)[0])[0]]
                for t in (export, text))
        return a == b
    except Exception as e:  # noqa: BLE001 - a reading that fails is said, not hidden
        return f"not computed ({type(e).__name__})"


TIMES = ("createTime", "updateTime", "modifiedTime")
PEOPLE = {"displayName": "NAME", "emailAddress": "EMAIL", "email": "EMAIL"}


def learn_people(masker: rt.Masker, node) -> None:
    """Every name and address a Google answer shows, masked wherever it stands after: in a comment md2gdoc carries
    over a whole replace, the author's name is part of the text it writes."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in PEOPLE and isinstance(value, str) and len(value) >= 2 and \
                    all(value != raw for raw, _ in masker.paths):
                masker.paths = sorted([*masker.paths, (value, PEOPLE[key])], key=lambda p: -len(p[0]))
            learn_people(masker, value)
    elif isinstance(node, list):
        for value in node:
            learn_people(masker, value)


def untimed(node):
    """A comment's times masked, which differ from run to run as an id does."""
    if isinstance(node, dict):
        return {k: ("TIME" if k in TIMES and isinstance(v, str) else untimed(v)) for k, v in node.items()}
    if isinstance(node, list):
        return [untimed(v) for v in node]
    return node


def _state(ctx: Run) -> dict:
    return json.loads(md2gdoc.state_path(ctx.md).read_text(encoding="utf-8"))


def settled_reads(raw: list) -> tuple[list[dict], list[dict]]:
    """md2gdoc's settled reads in one command, those before its batch and those after it: each a `documents.get`
    between two equal exports, as `read_doc` takes them."""
    out: tuple = ([], [])
    for k in range(len(raw) - 2):
        (a, first), (b, doc), (c, second) = raw[k:k + 3]
        if (a, b, c) == ("export", "get", "export") and first == second:
            out[any(x == "batch" for x, _ in raw[:k])].append({"doc": doc, "export": first})
    return out


def own_reads_step(ctx: Run, step: dict, state: dict) -> tuple[dict, dict]:
    """One step of stage 6: a sync, the gdoc before and after it as md2gdoc's own settled reads of that command gave it,
    which spares the recorder's under the cap of calls; or a batch of formatting, whose read after is the next sync's
    first. A sync that wrote the gdoc and did not end at exit 0 ends the run's steps: the md and the gdoc then differ in
    a way no edit asked for."""
    masker, doc_id = ctx.masker, ctx.doc_id
    entry: dict = {"step": step["name"], "what": step["what"], "kind": step["kind"]}
    if state.get("broken"):
        entry["no_place"] = "not run: " + state["broken"]
        return entry, state

    def stored(read: dict) -> dict:
        return {"export": rt.T(masker.text(read["export"])), "documents.get": rt.slim_doc(read["doc"], masker),
                "_settle": "md2gdoc's own settled read"}

    if step["kind"] == "doc edit":
        reqs = step["plan"](pilot.Doc(state["doc"]), ctx.first)
        revision = pilot.send(ctx.live, doc_id, reqs, state["doc"].get("revisionId"), entry, masker)
        entry = masker.mask(entry)
        return entry, {**state, "unread": entry, "revision": revision}
    state_file = md2gdoc.state_path(ctx.md)
    synced = ctx.text()
    try:
        if step["edit"] is None and state.get("no_edit"):
            raise ValueError("the sync before it was not run")
        edited = step["edit"](synced) if step["edit"] is not None else synced
    except ValueError as e:  # an edit of what an edit before it, refused or failed, was to write
        entry["no_place"] = f"not run: {e}"
        return entry, {**state, "no_edit": True}
    ctx.md.write_bytes(edited.encode("utf-8", "surrogateescape"))
    before = (ctx.md.read_bytes(), state_file.read_bytes())
    entry["file_before"] = rt.T(masker.text(edited))
    cmd = product(ctx, [*step["argv"][:1], ctx.md.name])
    reads = settled_reads(ctx.raw)
    if not reads[0]:
        raise rt.Unfinished(f"md2gdoc's `sync` of the step {step['name']!r} took no settled read")
    first = reads[0][-1]
    if "unread" in state:
        state["unread"]["after"] = stored(first)
    else:  # nobody wrote since the read before, so the gdoc must be that one to its revision
        entry["gdoc_as_last_read"] = first["doc"].get("revisionId") == state["doc"].get("revisionId") and \
            first["export"] == state["export"]
    wrote = any(x == "batch" for x, _ in ctx.raw)
    if wrote and not reads[1]:
        raise rt.Unfinished(f"md2gdoc's `sync` of the step {step['name']!r} took no settled read after its batch")
    new = reads[1][-1] if wrote else first
    entry["command"] = cmd
    entry["way"], why = way_of(cmd)
    if why:
        entry["why"] = why
    entry["closing_check"] = closing_check(cmd)
    entry["after"] = stored(new)
    text = ctx.text()
    entry["file_after"] = rt.T(masker.text(text))
    entry["state_after"] = rt.stored_state(ctx.md, masker)
    entry["reads_as_file"] = reads_as(new["export"], text, doc_id)
    same = (ctx.md.read_bytes(), state_file.read_bytes()) == before
    if step["expect"] == "quiet":
        entry["quiet"] = cmd["exit"] == 0 and "in sync" in cmd["stdout"]["text"] and not cmd["sent"] and same
    elif step["expect"] == "carried" and not wrote:  # a pull or a sync that carries the gdoc's edit into the md,
        # which stays as md2gdoc wrote it (J4)
        entry["carried"] = cmd["exit"] == 0 and step["carried"] in text
    elif not wrote:
        entry["nothing_changed"] = same
        ctx.md.write_bytes(synced.encode("utf-8", "surrogateescape"))
    elif cmd["exit"] == 0:
        CURRENT["done"] = [*CURRENT["done"], *step["edits"]]
    if wrote and cmd["exit"] != 0:
        return entry, {**new, "broken": f"`{step['name']}` wrote the gdoc and ended with exit {cmd['exit']}"}
    return entry, new


def product_step(ctx: Run, step: dict, state: dict) -> tuple[dict, dict]:
    """One step of a product run, and the settled read after it where it touched Google."""
    if ctx.m.get("own_reads"):
        return own_reads_step(ctx, step, state)
    live, masker, doc_id = ctx.live, ctx.masker, ctx.doc_id
    entry: dict = {"step": step["name"], "what": step["what"], "kind": step["kind"]}
    kind = step["kind"]
    if kind == "config":
        path = ctx.cfg / md2gdoc.CONFIG_FILE
        text = step["change"](path.read_text(encoding="utf-8") if path.exists() else None)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        entry["config"] = rt.T(masker.text(text))
        return entry, state
    if kind == "doc edit":
        try:
            reqs = step["plan"](pilot.Doc(state["doc"]), ctx.first)
        except NoPlace as e:
            entry["no_place"] = str(e)
            return entry, state
        pilot.send(live, doc_id, reqs, state["doc"].get("revisionId"), entry, masker)
        check = {"differs_from": state["export"]} if "reply" in entry else {}
        new, stored = pilot.read_state(live, doc_id, masker, f"the step {step['name']!r}", **check)
        entry = masker.mask(entry)
        entry["after"] = stored
        if step["restate"] is not None and "reply" in entry:
            text = step["restate"](ctx.text())
            ctx.md.write_bytes(text.encode("utf-8", "surrogateescape"))
            st = _state(ctx)
            st.update(local=md2gdoc.split_footer(text, doc_id)[0],
                      snapshot=md2gdoc.split_footer(new["export"], doc_id)[0])
            md2gdoc.save_state(ctx.md, st)
            entry["restated"] = {"file": rt.T(masker.text(text)), "state": rt.stored_state(ctx.md, masker)}
        return entry, new
    if kind == "comments":
        entry["comments"] = []
        d = pilot.Doc(state["doc"])
        for needle, content in step["places"]:
            put: dict = {"on": needle, "content": content}
            try:
                a, b = d.start(needle), d.end(needle)
                got = live.call("documents.batchUpdate (insertComment)",
                                lambda: live.d.insert_comment(doc_id, a, b, content), True)
                put["reply"] = masker.mask({"commentId": got})
            except NoPlace as e:
                put["no_place"] = str(e)
            except Exception as e:
                if not pilot._is_http(e):
                    raise
                put["error"] = pilot.refusal(e, masker)
            entry["comments"].append(put)
        try:
            tabs = live.tabs(doc_id)
            learn_people(masker, tabs)
            entry["documents.get, the tabs form"] = untimed(rt.slim_doc(tabs, masker))
        except Exception as e:
            if not pilot._is_http(e):
                raise
            entry["documents.get, the tabs form"] = {"error": pilot.refusal(e, masker)}
        new, stored = pilot.read_state(live, doc_id, masker, f"the step {step['name']!r}")
        entry["after"] = stored
        return entry, new
    before = (ctx.md.read_bytes(), md2gdoc.state_path(ctx.md).read_bytes())
    if step["edit"] is not None:
        text = step["edit"](ctx.text())
        ctx.md.write_bytes(text.encode("utf-8", "surrogateescape"))
        entry["file_before"] = rt.T(masker.text(text))
        before = (ctx.md.read_bytes(), before[1])
    cmd = product(ctx, [step["argv"][0], ctx.md.name, *step["argv"][1:]])
    entry["command"] = cmd
    entry["way"], why = way_of(cmd)
    if why:
        entry["why"] = why
    entry["closing_check"] = closing_check(cmd)
    if step.get("skip_quiet_read") and cmd["exit"] == 0 and not cmd["sent"]:
        new = state  # nothing was sent, so the read before it stands; one read fewer against the cap of calls
        entry["after_skipped"] = "nothing sent: the gdoc is as the read before the command"
    else:
        new, stored = pilot.read_state(live, doc_id, masker, f"the step {step['name']!r}")
        entry["after"] = stored
    text = ctx.text()
    entry["file_after"] = rt.T(masker.text(text))
    entry["state_after"] = rt.stored_state(ctx.md, masker)
    path = ctx.cfg / md2gdoc.CONFIG_FILE
    if ctx.m["config"] and path.exists():
        written = path.read_text(encoding="utf-8")
        entry["config_after"] = rt.T(masker.text(written))
        entry["config_is_md2gdoc_s_own_text"] = written == md2gdoc.config_text()
    entry["reads_as_file"] = reads_as(new["export"], text, doc_id)
    if step["expect"] == "quiet":
        entry["quiet"] = cmd["exit"] == 0 and "in sync" in cmd["stdout"]["text"] and not cmd["sent"] and \
            (ctx.md.read_bytes(), md2gdoc.state_path(ctx.md).read_bytes()) == before
    elif step["expect"] == "carried":
        entry["carried"] = cmd["exit"] == 0 and step["carried"] in text
    return entry, new


def run_product(live: Recorder, item: str, m: dict, run: str) -> dict:
    """One run of a product measurement on a Doc of its own, which is trashed whatever happens, its folder gone."""
    ctx = Run(live, item, m, run)
    out: dict = {"run": run, "_at": rt.now(), "route": "files.create" if m["setup"] == "put" else "init"}
    if isinstance(getattr(live, "d", None), ModelDrives):
        live.d.imports = m.get("gdoc_level") is not None  # stage 9 on the model: `init`'s whole replace imported
    try:
        ctx.md.write_bytes(m["markdown"].encode("utf-8"))
        if m["setup"] == "put":
            try:
                made = live.create(DOC_NAME.format(item), m["markdown"])
            except Exception as e:
                if not pilot._is_http(e):
                    raise
                out["error"] = pilot.refusal(e, ctx.masker)
                return out
            ctx.adopt(made)
            state, stored = pilot.read_state(live, ctx.doc_id, ctx.masker, "files.create", present=m["seen"])
            md2gdoc.save_state(ctx.md, {
                "doc_id": ctx.doc_id, "link": made["link"], "version": made["version"],
                "snapshot": md2gdoc.split_footer(state["export"], ctx.doc_id)[0],
                "local": md2gdoc.split_footer(m["markdown"], ctx.doc_id)[0], "rules": md2gdoc.RULES_B,
                "footer": False})
        else:
            # with `TAKE_OVER` off, as release A's `init` wrote every state of rules 1 a user has (M6 measures
            # the take-over of one); on, since stage 3c, `init` makes rules 2 itself, as `init_b` runs it (stage 9),
            # its gdoc's label at the level the measurement gives the setup (`init_level`)
            ctx.gdoc_level = m.get("init_level", m.get("gdoc_level"))
            out["init"] = cmd = product(ctx, ["init", ctx.md.name], take_over=m["setup"] == "init_b")
            ctx.gdoc_level = m.get("gdoc_level")
            if not ctx.made or cmd["exit"] != 0:
                out["init_failed"] = True
                return out
            state, stored = pilot.read_state(live, ctx.doc_id, ctx.masker, "init", present=m["seen"])
            if m["setup"] == "init_taken":
                st = _state(ctx)
                md2gdoc.take_over(st, ctx.text(), state["export"])
                md2gdoc.save_state(ctx.md, st)
        out["before"] = stored
        out["_id_shape"] = {"underscore_beside_dash": "_-" in ctx.doc_id or "-_" in ctx.doc_id,
                            "underscores": ctx.doc_id.count("_"), "dashes": ctx.doc_id.count("-")}
        out["file_before"] = rt.T(ctx.masker.text(ctx.text()))
        out["state_before"] = rt.stored_state(ctx.md, ctx.masker)
        out["steps"] = []
        ctx.first, CURRENT["done"] = pilot.Doc(state["doc"]), []
        for n, step in enumerate(m["steps"], 1):
            ctx.clock = CLOCK.format(n)
            entry, state = product_step(ctx, step, state)
            out["steps"].append(entry)
        return out
    finally:
        ctx.close()


def offline(m: dict) -> dict | None:
    """What the model of a Doc (tests/test_docmodel.py) gives for the measurement's first file edit synced offline,
    as tests/test_writer.py syncs one: `Record`'s way on the Doc of the case's recorded import, the fuzz's on the
    model's import of a generated file. Computed from the repository, never observed."""
    step = next((s for s in m["steps"] if s["kind"] == "sync" and s["edit"] is not None), None)
    if not m["offline"] or step is None:
        return None
    W, D = _writer_tests()
    edited = step["edit"](m["markdown"])
    if m["offline"] == "case":
        imp = rt.load_record(m["case"], share=True)["raw"]["observed"]["import"]
        get, export = D.get_of(imp["documents.get"]), D.text_of(imp["export"])
        if "inlineObjects" in get:
            return {"way": "not modelled: an image in the Doc"}
        doc = D.Doc.of(get, export)
        if doc.export() != export:
            return {"way": "not modelled: the model's export is not the recorded one"}
    else:
        doc = D.Doc.parse(m["markdown"])
        if doc is None:
            return {"way": "not modelled: the model's import makes no Doc of the file"}
        export = doc.export()
    keep = md2gdoc.READ_GAP, md2gdoc.BLOCK_GUARD
    drive, folder = W.ModelDrive(doc), W.Folder()
    try:
        md2gdoc.READ_GAP, md2gdoc.BLOCK_GUARD = 0, not m.get("unguarded")
        folder.put(edited, m["markdown"], export, footer=False)
        try:
            code, _, err = folder.run(drive, "sync")
        except Exception as e:  # noqa: BLE001 - the model's crash is said, not hidden
            return {"way": f"crash {type(e).__name__}"}
        how = W.way(drive, 0, code)
        if how == "requests" and any(LITERAL.search(r.get("insertText", {}).get("text", ""))
                                     for r in drive.batches[-1]):
            how = "literal"  # read as a live run's way is read (`way_of`)
        got = {"way": {"exit 2": "conflict"}.get(how, how), "exit": code}
        found = re.search(r"a whole replace of the Doc: ([^\n]*)", err)
        if found:
            got["why"] = found.group(1)
        if drive.known:
            got["export_after"] = rt.T(drive.doc.export())
        got["file_after"] = rt.T(folder.md.read_text(encoding="utf-8"))
        return got
    finally:
        folder.close()
        md2gdoc.READ_GAP, md2gdoc.BLOCK_GUARD = keep


def live_against_offline(m: dict) -> list[str]:
    """Where run A's first write differs from the offline model's: the way, the file after, the export after."""
    off = m.get("offline")
    run = m["runs"][0]
    first = next((s for s in run.get("steps", []) if s.get("kind") == "sync" and "file_before" in s), None)
    if not off or first is None or off["way"].startswith("not modelled"):
        return []
    out = []
    if first["way"] != off["way"]:
        out.append(f"the way: live {first['way']}, offline {off['way']}")
    if first["file_after"]["text"] != off["file_after"]["text"]:
        out.append("the file after")
    if "export_after" in off and first["after"]["export"]["text"] != off["export_after"]["text"]:
        out.append("the export after")
    return out


# ---- one measurement

def run_once(live: Recorder, item: str, m: dict, run: str) -> dict:
    """One run of a measurement on a Doc of its own, which is trashed whatever happens."""
    masker = rt.Masker()
    try:
        made = live.create(DOC_NAME.format(item), m["markdown"])
    except Exception as e:
        if not pilot._is_http(e):
            raise
        return {"run": run, "_at": rt.now(), "route": "files.create", "error": pilot.refusal(e, masker)}
    doc_id = made["doc_id"]
    masker.learn_doc(doc_id)
    try:
        state, stored = pilot.read_state(live, doc_id, masker, "files.create", present=m["seen"])
        out = {"run": run, "_at": rt.now(), "route": "files.create", "before": stored, "steps": []}
        first = pilot.Doc(state["doc"])
        CURRENT["done"] = []
        for step in m["steps"]:
            CURRENT["export"], CURRENT["plan"] = state["export"], None
            entry, state = run_step(live, doc_id, masker, step, state, first)
            if "reply" in entry and "edit" in step:  # the next step's file is planned from what Google applied
                CURRENT["done"] = [*CURRENT["done"], step["edit"]]
            if "file" in step:  # the file a hand-written step stands for
                entry["file_after"] = rt.T(step["file"])
            if CURRENT["plan"] is not None and "reply" in entry:  # a block_writer's batch: md2gdoc's closing check
                entry["closing_check"] = closing_of(CURRENT["plan"], state["export"], step.get("file"))
            out["steps"].append(entry)
        return out
    finally:
        CURRENT["export"], CURRENT["plan"], CURRENT["done"] = None, None, []
        live.trash(doc_id)


TARGET = ("target stale", "target overtaken")


def send_target(live: Recorder, doc_id: str, requests: list[dict], revision: str, entry: dict,
                masker: rt.Masker) -> None:
    """pilot.py's `send` with `targetRevisionId` in place of `requiredRevisionId`."""
    entry["requests"] = requests
    entry["write_control"] = "the targetRevisionId of the documents.get before"
    try:
        entry["reply"] = live.batch_target(doc_id, requests, revision)
    except Exception as e:
        if not pilot._is_http(e):
            raise
        entry["error"] = pilot.refusal(e, masker)
    entry["_tries"] = dict(live.last_tries)
    if live.last_tries["failed"] and "reply" in entry:
        raise rt.Unfinished("a batchUpdate with targetRevisionId was tried again, so it may be in the Doc twice")


def run_step(live: Recorder, doc_id: str, masker: rt.Masker, step: dict, state: dict,
             first: pilot.Doc) -> tuple[dict, dict]:
    """pilot.py's step, and the two of `targetRevisionId`: the other edit (`theirs`, no write control) sent between
    the read and the step's own batch, or right after it."""
    if step["kind"] not in TARGET:
        return pilot.run_step(live, doc_id, masker, step, state, first)
    entry: dict = {"step": step["name"], "what": step["what"], "kind": step["kind"]}
    d, revision = pilot.Doc(state["doc"]), state["doc"].get("revisionId")
    try:
        ours, theirs = step["plan"](d, first), step["theirs"](d, first)
    except NoPlace as e:
        entry["no_place"] = str(e)
        return masker.mask(entry), state
    if step["kind"] == "target stale":
        entry["between"] = {}
        pilot.send(live, doc_id, theirs, None, entry["between"], masker)
        send_target(live, doc_id, ours, revision, entry, masker)
    else:
        send_target(live, doc_id, ours, revision, entry, masker)
        entry["right_after"] = {}
        pilot.send(live, doc_id, theirs, None, entry["right_after"], masker)
    new, stored = pilot.read_state(live, doc_id, masker, f"the step {step['name']!r}",
                                   differs_from=state["export"])
    entry = masker.mask(entry)
    entry["after"] = stored
    return entry, new


def compare_form(node, sort: bool = False):
    """A run as two runs are compared; with `sort`, each list of comments in the order of its words, since Google
    returns them in no fixed order (M6 of stage 2a)."""
    if isinstance(node, dict):
        return {k: (sorted((compare_form(x, sort) for x in v), key=lambda x: json.dumps(x, sort_keys=True))
                    if sort and k == "comments" and isinstance(v, list) else compare_form(v, sort))
                for k, v in node.items()}
    if isinstance(node, list):
        return [compare_form(x, sort) for x in node]
    return node


def mask_named(node):
    """A named range's id masked, which differs from run to run as a document id does."""
    if isinstance(node, dict):
        return {k: ("NAMED_RANGE" if k == "namedRangeId" and isinstance(v, str) else mask_named(v))
                for k, v in node.items()}
    if isinstance(node, list):
        return [mask_named(v) for v in node]
    return node


def _bare(run: dict, sort: bool = False) -> dict:
    return compare_form(rt.compared({k: v for k, v in run.items() if k != "run"}), sort)


def runs_of(m: dict) -> tuple:
    return m.get("runs", RUNS)


def batch_of(step: dict) -> list[dict] | None:
    """The requests a step sent in its one batch: the recorder's own, or those of a command's `batch_update`."""
    if "requests" in step:
        return step["requests"]
    sent = [s for s in (step.get("command") or {}).get("sent", []) if s["call"] == "batch_update"]
    return [r for s in sent for r in s["args"]["requests"]] if sent else None


def shapes_sent(run: dict) -> list:
    """For each step of the run that sent a batch, the request shapes of it (`md2gdoc.request_shapes`, on the Doc
    read before it) that md2gdoc did not hold proven (`proven`) when the run was made: the record of what a step 6
    may move into SHAPES, kept as it was then."""
    if "before" not in run:  # a run that failed at its start (`run_product`): its own error said, not a KeyError
        said = run.get("error") or {k: v for k, v in run.get("init", {}).items() if k in ("exit", "crash", "stderr")}
        raise RuntimeError(f"run {run.get('run')} failed before its first read, so it has no steps: {said}"[:1500])
    out = []
    for step, before, _ in pilot.states(run):
        reqs = batch_of(step)
        if reqs:
            shapes = md2gdoc.request_shapes(before["documents.get"], reqs)
            out.append([step["step"], [list(x) for x in dict.fromkeys(shapes) if not md2gdoc.proven(x)]])
    return out


def measure(live: Recorder, item: str, m: dict) -> dict:
    """Each run of a measurement; with two, whether they agree, and a third where they do not. A product run's
    measurement holds the offline model's answer too, computed before the runs."""
    product_run = m.get("kind") == "product"
    one = run_product if product_run else run_once
    model = offline(m) if product_run else None
    answer = model_answer(item, m) if ITEMS[item]["stage"] >= 7 else None  # the model's, before the runs
    sort = live.stage >= SORTED_FROM
    runs = [mask_named(one(live, item, m, run)) for run in runs_of(m)]
    differ = rt.differences(_bare(runs[0], sort), _bare(runs[1], sort)) if len(runs) > 1 else []
    out = {"case": m["case"], "input": rt.T(m["markdown"]), "input_from": m["source"],
           "planned": [{"step": s["name"], "what": s["what"], "kind": s["kind"]} for s in m["steps"]],
           "runs": runs, "agree": not differ if len(runs) > 1 else None, "differences": differ[:40]}
    if m.get("target") is not None:
        out["file_after"] = rt.T(m["target"])
    if product_run:
        out.update(kind="product", setup=m["setup"], expect=m["expect"], offline=model)
    if ITEMS[item]["stage"] >= 4:
        out["shapes_not_proven_when_sent"] = shapes_sent(runs[0])
    if answer is not None:
        out["allowed"] = [list(x) for x in m.get("allow", [])]
        if m.get("lift"):
            out["lifted"] = list(m["lift"])
        out["model"] = answer
    if isinstance(live, Capped):
        led = _ledger_read(live.ledger)
        room = led["calls"] + owed(led) + 2 + estimate({**m, "runs": ("C",)}) <= led["caps"]["calls"]
    else:
        room = True
    if differ and room and left_to_create(live.stage, live.limit) >= 1:
        third = mask_named(one(live, item, m, THIRD))
        runs.append(third)
        out["third"] = {"equals_A": not rt.differences(_bare(runs[0], sort), _bare(third, sort)),
                        "equals_B": not rt.differences(_bare(runs[1], sort), _bare(third, sort))}
    return out


# ---- the files

def load_item(item: str) -> dict | None:
    path = item_path(item)
    return store.unpack(json.loads(path.read_text(encoding="utf-8")), share=True) if path.exists() else None


def new_item(item: str) -> dict:
    spec = ITEMS[item]
    return {"format": FORMAT, "item": item, "stage": spec["stage"], "title": spec["title"], "asked": spec["asked"],
            "account": rt.ACCOUNT, "measurements": {}, "unfinished": {}}


def save_item(rec: dict) -> None:
    found = rt.leaks(rec)
    if found:
        raise rt.Unfinished(f"a mask missed an id, so nothing is written: {'; '.join(found[:5])}")
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    rt.write_atomic(item_path(rec["item"]), store.dump_record(rec))


def save_status(left: list[str] | None = None, limit: dict | None = None) -> None:
    ledger = docs_counted()
    status = _json(LIVE_DIR / STATUS_FILE, {})
    status.update({"format": FORMAT, "docs_created": ledger["created"], "docs_ceiling": CEILING,
                   "docs_by_stage": dict(sorted(ledger["by_stage"].items())),
                   "docs_by_item": dict(sorted(ledger["by_item"].items())),
                   "docs_not_trashed_by_this_script": len(alive())})
    if limit:
        status.setdefault("stage_limits_given", {}).update({str(k): v for k, v in limit.items()})
    if left is not None:
        status["docs_left_by_name_at_the_end"] = left
        status["ended"] = rt.now()
    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    rt.write_atomic(LIVE_DIR / STATUS_FILE, json.dumps(status, indent=1) + "\n")


def record(live: Recorder, items: list[str], again: bool) -> int:
    """Each measurement of the items that is not stored yet; the item's file is written after each."""
    failed = 0
    for item in items:
        live.item, live.stage = item, ITEMS[item]["stage"]
        rec = copy.deepcopy(load_item(item)) or new_item(item)
        for m in measurements(item):
            if m["name"] in rec["measurements"] and not again:
                continue
            if isinstance(live, Capped):
                led = _ledger_read(live.ledger)
                if led["calls"] + owed(led) + 2 * len(runs_of(m)) + estimate(m) > led["caps"]["calls"]:
                    raise rt.Stop(f"{led['calls']} calls made of the cap of {led['caps']['calls']}: too few left to "
                                  f"make `{m['name']}` whole, so no measurement is begun")
            if left_to_create(live.stage, live.limit) < len(runs_of(m)):
                raise rt.Stop(f"fewer than {len(runs_of(m))} Docs are left under the limit {live.limit} of stage "
                              f"{live.stage} or the ceiling {CEILING}: no measurement is begun")
            t0 = time.time()
            try:
                try:
                    got = measure(live, item, m)
                except rt.Unfinished as e:
                    if live.stage < SORTED_FROM or not AGAIN.search(str(e)) or \
                            left_to_create(live.stage, live.limit) < len(runs_of(m)):
                        raise
                    print(f"{item}: {m['name']}: {e}; made again once on new Docs", flush=True)
                    got = measure(live, item, m)
                    got["_made_again_after"] = str(e)
                rec["measurements"][m["name"]] = got
                rec["unfinished"].pop(m["name"], None)
                third = got.get("third")
                said = {True: "the two runs agree", False: "THE TWO RUNS DIFFER", None: "one run"}[got["agree"]]
                print(f"{item}: {m['name']}: {said}"
                      + (f" (run C: {third})" if third else "")
                      + f", {time.time() - t0:.0f}s, {docs_counted()['created']} Docs so far", flush=True)
            except rt.Unfinished as e:
                failed += 1
                rec["unfinished"][m["name"]] = str(e)
                print(f"{item}: {m['name']}: unfinished: {e}", flush=True)
            save_item(rec)
            save_status()
    return failed


# an answer that may not come again, after which a measurement of stage 3 is made once more on new Docs
AGAIN = re.compile(r"HTTP 5\d\d|no answer|[Tt]imeout")


def _stop(signum, frame):
    raise rt.Stop(f"signal {signum}")


def _items(args) -> list[str]:
    chosen = args.item or [k for k, v in ITEMS.items() if v["stage"] == args.stage]
    wrong = [k for k in chosen if ITEMS[k]["stage"] != args.stage]
    if wrong:
        raise SystemExit(f"live.py: {', '.join(wrong)} not of stage {args.stage}")
    return chosen


def capped_pool(ledger: Path, own_pool: bool = True) -> Path:
    """A capped stage's ledger, and the recorder's own ledger, pacing and list of gdocs alive beside it, outside the
    repository and outside md2gdoc's config directory, which is read for the token alone: the count of every stage
    before is copied from the real one, read, the first time. Without `own_pool` (stages 1 to 3, and `token`,
    `leftover`, `sweep`) the lock, pacing, count of gdocs and list of gdocs alive stay the config directory's, shared
    with record.py and pilot.py as before PT-080; only the ledger of calls is the one named."""
    ledger = ledger.resolve()
    real = md2gdoc.config_dir().resolve()
    for no in (ROOT.resolve(), real):
        if ledger == no or no in ledger.parents:
            raise SystemExit(f"live.py: the ledger must be outside {no}")
    if not own_pool:
        return ledger
    pool = ledger.parent / (ledger.stem + "-pool")
    pool.mkdir(parents=True, exist_ok=True)
    if not (pool / LEDGER).exists() and (real / "roundtrip" / LEDGER).exists():
        shutil.copyfile(real / "roundtrip" / LEDGER, pool / LEDGER)
    status = _json(LIVE_DIR / STATUS_FILE, {})  # a capped stage before this one counted in a ledger of its own
    if status.get("docs_created", 0) > _json(pool / LEDGER, {"created": 0})["created"]:
        rt.write_atomic(pool / LEDGER, json.dumps({
            "created": status["docs_created"], "ceiling": CEILING, "by_stage": status["docs_by_stage"],
            "by_item": status["docs_by_item"]}, indent=1) + "\n")
    rt.pool_dir = lambda: pool
    return ledger


def cmd_run(args) -> int:
    most = STAGE_MOST.get(args.stage)
    if most is None or not 1 <= args.limit <= most:
        raise SystemExit(f"live.py: --limit for stage {args.stage} is 1 to {most}")
    items = _items(args)
    if not args.ledger:
        raise SystemExit("live.py: every stage runs with --ledger PATH, outside the repository")
    ledger = capped_pool(Path(args.ledger), own_pool=args.stage >= 4)
    rt.one_recorder()
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, _stop)
    Capped.ledger = ledger
    asked = {k: v for k, v in (("gdocs", args.gdocs), ("calls", args.calls)) if v is not None}
    rt.raise_caps(ledger, asked, CAPS)  # CAPS for what a ledger's first use is not given
    _ledger_change(ledger, lambda led: led.setdefault("runs", []).append(rt.now()))
    live = Capped()
    live.limit, live.stage = args.limit, args.stage  # the stage given, which `sweep_all` reads, before any item
    code = 0
    try:
        code = 1 if record(live, items, args.again) else 0
    except rt.Stop as e:
        print(f"stopped: {e}", flush=True)
        code = rt.STOPPED
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        live.sweep_all()
        left = live.named()
        save_status(left, {args.stage: args.limit})
        print(f"{docs_counted()['created']} Docs created of the ceiling {CEILING}; left and not in the trash: "
              f"{', '.join(left) if left else 'none'}", flush=True)
    return code


def cmd_verify(args) -> int:
    """Each gdoc of a capped stage's ledger read by a Drive get: whether it is in the trash, written in the ledger."""
    Capped.ledger = capped_pool(Path(args.ledger), own_pool=args.stage >= 4)
    live = Capped()
    gdocs = _ledger_read(Capped.ledger)["gdocs"]
    other = sorted({g["item"] for g in gdocs.values() if ITEMS.get(g["item"], {}).get("stage") != args.stage})
    if other:
        raise SystemExit(f"the ledger holds gdocs of {', '.join(other)}, not of stage {args.stage}: nothing written")
    out = {}
    for doc_id in gdocs:
        out[doc_id] = live.in_trash(doc_id)
        _ledger_change(Capped.ledger, lambda led, d=doc_id: led["gdocs"][d].__setitem__("in_trash", out[d]))
    led = _ledger_read(Capped.ledger)
    status = _json(LIVE_DIR / STATUS_FILE, {})
    status[f"stage_{args.stage}_ledger"] = {  # the ledger's own count, kept outside the repository, of the run
        "caps": led["caps"], "calls": led["calls"], "calls_by_name": dict(sorted(led["by_call"].items())),
        "gdocs_made": len(led["gdocs"]), "gdocs_trashed": sum(1 for g in led["gdocs"].values() if g.get("trashed")),
        "gdocs_in_the_trash_by_a_drive_get": sum(out.values())}
    rt.write_atomic(LIVE_DIR / STATUS_FILE, json.dumps(status, indent=1) + "\n")
    print(f"{len(out)} gdocs in the ledger, {sum(out.values())} in the trash by a Drive get, "
          f"{len(out) - sum(out.values())} not; {led['calls']} calls of the cap of {led['caps']['calls']}")
    return 0 if all(out.values()) else 1


def capped(args) -> Capped:
    """The recorder of a command that calls Google outside a run, under the caps of the ledger it names (PT-080)."""
    Capped.ledger = capped_pool(Path(args.ledger), own_pool=False)
    _ledger_change(Capped.ledger, lambda led: None, CAPS)
    return Capped()


def cmd_token(args) -> int:
    live = capped(args)
    print(f"the token is good; Docs under this script's name that are not in the trash: {len(live.named())}")
    return 0


def cmd_leftover(args) -> int:
    live = capped(args)
    if args.command == "sweep":  # the gdocs found by name too, as a sweep of Recorder's
        print(f"trashed {Recorder.sweep_all(live)} Docs: this script's list of Docs not trashed, then Drive's by "
              "name")
        save_status(live.named())
    left = live.named()
    print(f"{docs_counted()['created']} Docs created of {CEILING}; this script's list of Docs not trashed: "
          f"{len(alive())}; by name and not in the trash: {', '.join(left) if left else 'none'}")
    return 0


def cmd_status(args) -> int:
    for item in ITEMS:
        rec = load_item(item)
        want = [m["name"] for m in measurements(item)]
        have = rec["measurements"] if rec else {}
        differ = [n for n in have if have[n]["agree"] is False]
        print(f"{item} {ITEMS[item]['title']}: {len([n for n in want if n in have])} of {len(want)} measured"
              + (f"; the two runs differ in: {', '.join(differ)}" if differ else "")
              + (f"; unfinished: {rec['unfinished']}" if rec and rec["unfinished"] else ""))
    return 0


def dry(folder: Path, items: list[str] | None = None) -> dict:
    """Every code path against the fake, in a folder of its own with a config directory of its own: the items'
    files, as the live run writes them. Nothing here says anything of Google."""
    global LIVE_DIR
    keep = (LIVE_DIR, pilot.LATER, rt.GAP, os.environ.get("MD2GDOC_CONFIG_DIR"))
    LIVE_DIR, pilot.LATER, rt.GAP = folder / "live", 0, 0
    os.environ["MD2GDOC_CONFIG_DIR"] = str(folder / "config")
    items = items or list(ITEMS)
    live, model = FakeRecorder(), ModelRecorder()
    live.limit = model.limit = max(STAGE_MOST.values())
    sleep = time.sleep
    time.sleep = lambda seconds: None  # md2gdoc's own read gap, which a product run's config file sets
    try:
        failed = record(live, [item for item in items if ITEMS[item]["stage"] < 6], False) + \
            record(model, [item for item in items if ITEMS[item]["stage"] >= 6], False)
        live.sweep_all()
        save_status(live.named() + model.named(), {ITEMS[item]["stage"]: live.limit for item in items})
        return {"failed": failed, "items": {item: load_item(item) for item in items},
                "status": _json(LIVE_DIR / STATUS_FILE, {}), "alive": alive(), "left": live.named() + model.named(),
                "calls": sum(model.calls.values()), "created": docs_counted()["created"]}
    finally:
        time.sleep = sleep
        LIVE_DIR, pilot.LATER, rt.GAP = keep[:3]
        if keep[3] is None:
            os.environ.pop("MD2GDOC_CONFIG_DIR", None)
        else:
            os.environ["MD2GDOC_CONFIG_DIR"] = keep[3]


def cmd_dry(args) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        got = dry(Path(tmp), args.item)
    for item, rec in got["items"].items():
        for name, m in rec["measurements"].items():
            steps = m["runs"][0].get("steps", [])
            odd = [s["step"] for s in steps if "no_place" in s or "error" in s]
            print(f"{item}: {name}: {len(steps)} steps, agree {m['agree']}" + (f", no place or refused: {odd}"
                                                                                if odd else ""))
        if rec["unfinished"]:
            print(f"{item}: unfinished: {rec['unfinished']}")
    print(f"dry run: {got['created']} Docs created by the fake, {got['calls']} calls to the model's fake (stages 6 "
          f"on), {len(got['alive'])} not trashed, "
          f"{len(got['left'])} listed by name, {got['failed']} measurements unfinished")
    return 1 if got["failed"] or got["alive"] or got["left"] else 0


# ---- reading the files: no call to Google below

def _model():
    import test_docmodel
    return test_docmodel


def model_of_step(before: dict, step: dict) -> str:
    """What the model of a Doc (tests/test_docmodel.py) makes of a step's batch on the Doc read before it, against
    what Google gave: computed here, observed nowhere."""
    tdm = _model()
    if "requests" not in step:
        return ""
    try:
        d = tdm.Doc.of(before["documents.get"], before["export"]["text"])
        d.apply(step["requests"])
    except tdm.Refused:
        return "the model refuses the batch" + (", as Google did" if "error" in step else "; Google applied it")
    except tdm.Unknown as e:
        return f"the model does not take {e}"
    except Exception as e:  # a Doc or a request the model was not built for
        return f"the model fails on it ({type(e).__name__})"
    if "error" in step:
        return "the model applies the batch; Google refused it"
    get, export = step["after"]["documents.get"], step["after"]["export"]["text"]
    same = (tdm.shape(d.get()) == tdm.shape(get), d.export() == export)
    if all(same):
        return "the model gives the same Doc and the same export"
    return "the model gives " + " and ".join(
        f"{'the same' if s else 'another'} {w}" for s, w in zip(same, ("Doc (its paragraphs, styles and lists)",
                                                                       "export")))


def model_of_import(m: dict) -> str:
    tdm = _model()
    try:
        d = tdm.Doc.parse(m["input"]["text"], exact=False)
    except Exception as e:  # a file the model's parse does not take
        return f"the model's import fails on the file ({type(e).__name__})"
    if d is None:
        return "the model's import makes no Doc of the file"
    run = m["runs"][0]
    if "before" not in run:
        return ""
    same = (tdm.shape(d.get()) == tdm.shape(run["before"]["documents.get"]),
            d.export() == run["before"]["export"]["text"])
    if all(same):
        return "the model's import gives the same Doc and the same export"
    return "the model's import gives " + " and ".join(
        f"{'the same' if s else 'another'} {w}" for s, w in zip(same, ("Doc", "export")))


def fence_infos(export: str) -> list[str]:
    """The info string of each fenced block of an export, in order."""
    return [m.group(2) for m in re.finditer(r"(?m)^(`{3,})(.*)$", export)][0::2]


def chars_between(doc: dict, label: str) -> str | None:
    """What the Doc holds between `a` and `b` of the paragraph that opens with the label, as code points."""
    for line in pilot.view(doc):
        found = re.search(r'"' + re.escape(label) + r' a(.*?)b\\n"', line)
        if found:
            inner = json.loads('"' + found.group(1) + '"')
            return " ".join(f"U+{ord(c):04X}" for c in inner) or "nothing"
    return None


def links(doc: dict) -> list[str]:
    out = []
    for el in doc["body"]["content"]:
        for e in el.get("paragraph", {}).get("elements", []):
            url = (e.get("textRun", {}).get("textStyle", {}).get("link") or {}).get("url")
            if url:
                out.append(f"`{e['textRun']['content']}` to `{url}`")
    return out


def list_ids(doc: dict) -> list[str]:
    out = []
    for el in doc["body"]["content"]:
        p = el.get("paragraph", {})
        if "bullet" in p:
            text = "".join(e.get("textRun", {}).get("content", "") for e in p["elements"]).rstrip("\n")
            out.append(f"`{text}` {p['bullet']['listId']}")
    return out


def fence(lines: list[str], indent: str = "  ") -> str:
    """pilot.py's block of text, its fence longer than any run of backticks inside, so an export's fences stay
    inside it."""
    ticks = "`" * max([3] + [len(r) + 1 for line in lines for r in re.findall(r"`{3,}", line)])
    return "\n".join([indent + ticks + "text"] + [(indent + line).rstrip("\n") for line in lines] + [indent + ticks])


def observed(item: str, rec: dict) -> list[str]:
    """The item's answers gathered, each computed from its file."""
    out: list[str] = []
    ms = rec["measurements"]
    if item == "D4":
        for m in ms.values():
            for run in m["runs"]:
                got = fence_infos(run["before"]["export"]["text"])
                named = [f"`{a}` gave `{b}`" for a, b in zip(INFOS, got) if b]
                bare = [f"`{a}`" for a, b in zip(INFOS, got) if not b]
                out.append(f"Run {run['run']}: {len(got)} fenced blocks in the export for {len(INFOS)} in the file. "
                           f"An info string on the opening fence for {len(named)}: {', '.join(named) or 'none'}. "
                           f"None for the other {len(bare)}: {', '.join(bare)}.")
    elif item == "D2":
        for name, m in ms.items():
            for run in m["runs"][:1]:
                state = ([run["before"]] + [s["after"] for s in run["steps"] if "after" in s])[-1]
                held = [f"{label}: {chars_between(state['documents.get'], f'Q{n:02d}') or 'no such paragraph'}"
                        for n, (label, _) in enumerate(D2_CHARS, 1)]
                out.append(f"{name}, run {run['run']}, what documents.get holds between `a` and `b`: "
                           + "; ".join(held) + ".")
    elif item == "C5":
        for name, m in ms.items():
            run = m["runs"][0]
            before = list_ids(run["before"]["documents.get"])
            after = list_ids(run["steps"][0]["after"]["documents.get"]) if "after" in run["steps"][0] else []
            out.append(f"{name}, run A, each item's list before: {', '.join(before)}; after the untick: "
                       f"{', '.join(after)}.")
    elif item == "C6":
        for name, m in ms.items():
            run = m["runs"][0]
            step = run["steps"][0]
            if "after" in step:
                out.append(f"{name}, run A, the links before: {', '.join(links(run['before']['documents.get']))}; "
                           f"after: {', '.join(links(step['after']['documents.get']))}.")
    if ITEMS[item]["stage"] >= 3:
        out += observed_3(item, ms)
    if ITEMS[item]["stage"] == 4:
        out += observed_4(item, ms)
    if ITEMS[item]["stage"] == 5:
        out += observed_5(item, ms)
    if ITEMS[item]["stage"] == 6:
        out += observed_6(item, ms)
    if ITEMS[item]["stage"] >= 7:
        out += observed_7(item, ms)
    return out


def last_state(run: dict) -> dict:
    return ([run["before"]] + [s["after"] for s in run.get("steps", []) if "after" in s])[-1]


def items_of(doc: dict) -> list[str]:
    """Each item of the Doc: its words, its list and its level."""
    out = []

    def walk(content: list) -> None:
        for el in content:
            p = el.get("paragraph", {})
            if "bullet" in p:
                text = "".join(e.get("textRun", {}).get("content", "") for e in p["elements"]).rstrip("\n")
                out.append(f"`{text}` {p['bullet']['listId']} level {p['bullet'].get('nestingLevel', 0)}")
            for row in el.get("table", {}).get("tableRows", []):
                for cell in row.get("tableCells", []):
                    walk(cell.get("content", []))

    walk(doc["body"]["content"])
    return out


def writer_verdict(m: dict) -> str:
    """What md2gdoc's plan_b plans for the measurement's file edit on the Doc read before its first step: computed
    from the files, never sent."""
    run = m["runs"][0]
    try:
        p = md2gdoc.plan_b(run["before"]["documents.get"], run["before"]["export"]["text"], m["input"]["text"],
                           m["file_after"]["text"], dict(TICK))
    except md2gdoc.Whole as w:
        return f"the whole replace, {w}"
    except Exception as e:  # noqa: BLE001 - a plan that fails is said, not hidden
        return f"no plan ({type(e).__name__})"
    return "no change" if p is None else f"{len(p.requests())} requests"


def observed_3(item: str, ms: dict) -> list[str]:
    """For stage 3: whether md2gdoc reads the Doc after the last step as the file the step stands for, the items'
    lists and levels where lists are asked, and for M2 what the writer plans."""
    out = []
    for name, m in ms.items():
        run = m["runs"][0]
        if "before" not in run or m.get("kind") == "product":
            continue
        said = []
        if "file_after" in m and ITEMS[item]["stage"] != 5:  # stage 5's is said a step, a literal read as its block
            reads = reads_as(last_state(run)["export"]["text"], m["file_after"]["text"], "DOC")
            said.append("md2gdoc reads the export after the last step as the file the edit gives: "
                        + ("yes" if reads is True else str(reads or "no")))
        if item == "M2" and "file_after" in m:
            said.append(f"md2gdoc's plan_b on the Doc read before plans {writer_verdict(m)}")
        if item in ("W3", "W9", "M1") and ("bullet" in json.dumps(run["before"]["documents.get"])):
            lists = []
            for step in run["steps"]:
                if "after" in step:
                    lists.append(f"after `{step['step']}`: " + (", ".join(items_of(step["after"]["documents.get"]))
                                                                 or "none"))
            said.append("the items before: " + (", ".join(items_of(run["before"]["documents.get"])) or "none")
                        + ("; " + "; ".join(lists) if lists else ""))
        if said:
            out.append(f"{name}, run A: " + "; ".join(said) + ".")
    return out


def _amount(v) -> str:
    """A style's value as the README shows it: a dimension as its magnitude and unit, else compact JSON."""
    if isinstance(v, dict) and v and set(v) <= {"magnitude", "unit"}:
        return f"{v.get('magnitude', 0)} {v.get('unit', '')}".strip()
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _paras(get: dict) -> list[dict]:
    return [el["paragraph"] for el in get["body"]["content"] if "paragraph" in el]


def _ptext(p: dict) -> str:
    return "".join(e.get("textRun", {}).get("content", "") for e in p["elements"]).rstrip("\n")


def style_changes(before: dict, after: dict) -> list[str]:
    """What a step changed of the paragraphs' styles, bullets and text styles, paragraph by paragraph (the two
    `documents.get` with the same paragraphs): each field as it was and as it is."""
    a, b = _paras(before), _paras(after)
    if [_ptext(p) for p in a] != [_ptext(p) for p in b]:
        return ["the paragraphs' text changed: " + ", ".join(f"`{_ptext(p)}`" for p in b)]
    out = []
    for p, q in zip(a, b):
        ps, qs = ({k: v for k, v in x.get("paragraphStyle", {}).items() if k != "headingId"} for x in (p, q))
        said = [f"{k} {_amount(ps.get(k)) if k in ps else 'none'} to {_amount(qs.get(k)) if k in qs else 'none'}"
                for k in sorted(set(ps) | set(qs)) if ps.get(k) != qs.get(k)]
        pb, qb = p.get("bullet") or {}, q.get("bullet") or {}
        if pb.get("textStyle") != qb.get("textStyle") and pb and qb:
            said.append(f"the bullet's text style {_amount(pb.get('textStyle'))} to {_amount(qb.get('textStyle'))}")
        if (p.get("bullet") is None) != (q.get("bullet") is None) or \
                (p.get("bullet") or {}).get("nestingLevel") != (q.get("bullet") or {}).get("nestingLevel"):
            said.append(f"bullet {'level ' + str(p['bullet'].get('nestingLevel', 0)) if p.get('bullet') else 'none'}"
                        f" to {'level ' + str(q['bullet'].get('nestingLevel', 0)) if q.get('bullet') else 'none'}")
        ts = [(e.get("textRun", {}).get("content"), e.get("textRun", {}).get("textStyle", {})) for e in p["elements"]]
        tq = [(e.get("textRun", {}).get("content"), e.get("textRun", {}).get("textStyle", {})) for e in q["elements"]]
        if ts != tq:
            said.append("text styles " + "; ".join(f"`{c!r}` {_amount(st)}" for c, st in ts) + " to "
                        + "; ".join(f"`{c!r}` {_amount(st)}" for c, st in tq))
        if said:
            out.append(f"`{_ptext(q)}`: " + ", ".join(said))
    return out or ["no paragraph style, bullet or text style of any paragraph changed"]


def _step_model(before: dict, step: dict) -> str:
    """The model's answer to the batch a step sent, a command's among them."""
    reqs = batch_of(step)
    if not reqs or "after" not in step:
        return ""
    return model_of_step(before, {"requests": reqs, "after": step["after"], **({"error": 1} if any(
        "error" in s for s in (step.get("command") or {}).get("sent", [])) or "error" in step else {})})


SAME = "the model gives the same Doc and the same export"  # `model_of_step`'s words, shared with stages 1 to 3


def _matched(m: dict) -> dict:
    """For each step of a measurement that sent a batch: whether both runs agree byte for byte and the model of a
    gdoc gives run A's gdoc and export after it."""
    run, out = m["runs"][0], {}
    for step, before, _ in pilot.states(run):
        if batch_of(step):
            out[step["step"]] = bool(m["agree"]) and _step_model(before, step) == SAME
    return out


def _broken(m: dict) -> bool:
    """Whether a batch of the measurement's run A was refused by Google or failed md2gdoc's closing check."""
    for step in m["runs"][0].get("steps", []):
        sent = (step.get("command") or {}).get("sent", [])
        if "error" in step or any("error" in x for x in sent) or \
                str(step.get("closing_check", "")).startswith("failed"):
            return True
    return False


SHAPE_GROUPS = ("matched in every measurement that sent it", "matched in some measurements, not in others",
                "matched in none")


def shape_groups(ms: dict) -> dict:
    """Each request shape md2gdoc did not hold proven when sent, by measurement: those that sent it, and those of
    them in which every step that sent it has both runs agreeing and the model giving run A's gdoc and export; then
    each shape in its group of SHAPE_GROUPS."""
    seen: dict = {}
    for name, m in ms.items():
        matched = _matched(m)
        for step, shapes in m.get("shapes_not_proven_when_sent", []):
            for sh in shapes:
                ok = seen.setdefault(tuple(sh), {}).get(name, True)
                seen[tuple(sh)][name] = ok and matched.get(step, False)
    out: dict = {g: {} for g in SHAPE_GROUPS}
    for sh, where in seen.items():
        good = sum(where.values())
        out[SHAPE_GROUPS[0 if good == len(where) else 1 if good else 2]][sh] = where
    return out


def by_hand(name: str) -> bool:
    """A measurement whose batch is not one md2gdoc plans for its edit: B2, B3 and B5's requests by hand, B3's and
    B4's rewrites forced where md2gdoc writes the edit in place, B1's hard break by hand; E2's recipes and E4's
    literals (but the one before the footer, whose first batch is md2gdoc's own, of shapes already proven); G5's, H1's
    and H4's batches by hand, the fourth live run's."""
    return name.split()[0] in ("B2", "B3", "B4", "B5", "E2", "E4", "G5", "H1", "H4") or name.startswith("B1 PA-001")


# The shapes `request_shapes` read otherwise when E2's tables were sent, as it names them now: a table's delete named no
# place, and a word put in a new table's cell was read on the gdoc before the table stood in it
NAMED_SINCE = {
    ("deleteContentRange", "", "outside", "", "", "", ""): ("deleteContentRange", "whole table", "outside", "", "", "",
                                                             ""),
    ("insertText", "w", "empty", "start", "edge", "edge", ""): ("insertText", "w", "cell", "start", "edge", "edge", "")}
KEPT_OUT = {
    "refused": "Google refused a batch that sent it",
    "model": "the model gave the gdoc of no step that sent it before it was changed for the answers",
    "differs": "the model gives a step that sent it, or an earlier recorded one, otherwise than Google",
    "wrong": "every step that sent it left its file wrong",
    "hand": "sent by hand alone, and no recipe of md2gdoc's sends it"}


def _admitted(sh: tuple, stage: int = 4) -> str:
    """Whether md2gdoc's SHAPES holds a stage's shape, and why not where it does not (tests/test_docmodel.py
    `stage_rule`)."""
    import test_docmodel as DM  # the proof's own lists
    if sh in md2gdoc.SHAPES:
        return "in `SHAPES`"
    if sh in DM.STAGE_4_PROVEN:
        return "in `SHAPES` naming fewer classes, its characters now in `INSERT_PUNCTUATION`"
    if md2gdoc.proven(sh):
        return "proven by its place and its classes apart"
    if sh in DM.stage_rule():
        return "not in `SHAPES`: " + KEPT_OUT[DM.stage_rule()[sh]]
    if NAMED_SINCE.get(sh) in md2gdoc.SHAPES:
        return "in `SHAPES` as `" + " ".join(x for x in NAMED_SINCE[sh] if x) + "`, as `request_shapes` names it since"
    today = [k for k in DM.stage_rule() if k[0] == sh[0] == "insertText" and k[2:] == sh[2:] and
             md2gdoc._insert_parts(k[1])[0] == md2gdoc._insert_parts(sh[1])[0] and
             md2gdoc._insert_parts(sh[1])[1] - md2gdoc._insert_parts(k[1])[1] <= {"punctuation", "symbol"} and
             md2gdoc._insert_parts(k[1])[1] <= md2gdoc._insert_parts(sh[1])[1]]
    if any(DM.stage_rule()[k] != "admitted" for k in today):
        return "not in `SHAPES`: " + KEPT_OUT[next(DM.stage_rule()[k] for k in today
                                                   if DM.stage_rule()[k] != "admitted")]
    text, classes = md2gdoc._insert_parts(sh[1])
    fewer = ",".join(sorted(classes - {"punctuation", "symbol"}))
    if sh[0] == "insertText" and md2gdoc.proven((sh[0], text + (" " + fewer if fewer else ""), *sh[2:])):
        return "in `SHAPES` naming fewer classes, its characters now in `INSERT_PUNCTUATION`"
    return "not in `SHAPES`"


SHAPES_SAID = {
    4: ("Each request shape a batch of stage 4 held that md2gdoc's `SHAPES` did not hold when it was sent, counted by "
        "measurement. A measurement matches a shape where, in every step of it that sent the shape, the two runs agree "
        "byte for byte and the model of a gdoc gives run A's gdoc and export after the step. A measurement marked "
        "*broken* had a batch Google refused or one md2gdoc's closing check failed. A shape sent only by hand or in a "
        "forced rewrite (B2 to B5, B1's hard break) is said so.",
        "Each is grouped by the model of a gdoc as it is now, which PT-066's plan step 6 fixed to Google's answers in "
        "these same measurements (a heading's bold, leading tabs, U+E907 dropped). Plan step 6 admitted to `SHAPES` "
        "only the 29 shapes plan step 5's report (32fc1ed) found matched in every measurement, before the model was "
        "fitted to them ([tests/test_docmodel.py](../../test_docmodel.py) `STAGE_4_PROVEN`); the other 69 stay out "
        "(`STAGE_4_UNSETTLED`), whatever group they stand in below, but those the rule of stage 5 admits since. Each "
        "shape says which."),
    5: ("Each request shape a batch of stage 5 held that md2gdoc did not hold proven when it was sent, counted as "
        "stage 4's are, by the model of a gdoc as it is now, fixed to these answers; by the model as it was when the "
        "run was made 138 matched in every measurement, 13 in some and 34 in none.",
        "A match admits no shape by itself. A shape of stage 4 or 5 is in `SHAPES` by the rule of "
        "[tests/test_docmodel.py](../../test_docmodel.py) `stage_rule` alone: Google applied every batch that sent it, "
        "stage 4's too; the model gave the gdoc of a step that sent it before it was changed for that stage's answers; "
        "it gives every one now, gdoc and export; a step that sent it left what its file asks for; and one sent by "
        "hand alone has a recipe of md2gdoc's, with its guard. Each shape says which clause keeps it out."),
}


def shapes_section(recs: dict, stage: int = 4) -> list[str]:
    """A stage's request shapes over every item of it, in the three groups of `shape_groups`."""
    ms = {name: m for item, rec in recs.items() if rec and ITEMS[item]["stage"] == stage
          for name, m in rec["measurements"].items()}
    groups = shape_groups(ms)
    if not any(groups.values()):
        return []
    out = ["", f"## Stage {stage}: the request shapes it sent"]
    for said in SHAPES_SAID[stage]:
        out += ["", pilot.fill(said)]
    for group, shapes in groups.items():
        out += ["", pilot.fill(f"**{group[0].upper() + group[1:]}**: {len(shapes)} shapes."), ""]
        for sh, where in sorted(shapes.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            name, what, kind, at, before, after, over = sh
            shown = (f"{name} {what} on a {kind} paragraph, {at}, between {before} and {after}" + (
                f", over {over}" if over else "")).replace("  ", " ").replace("\n", "\\n")
            good = sum(where.values())
            said = f"`{shown}`: sent in {len(where)} measurement{'s' if len(where) != 1 else ''}, matched in {good}"
            missed = [n + (" (broken)" if _broken(ms[n]) else "") for n, ok in where.items() if not ok]
            if missed:
                said += "; not matched in: " + "; ".join(missed)
            if all(by_hand(n) for n in where):
                said += "; sent only in batches md2gdoc does not plan for the edit (by hand or forced): " + "; ".join(
                    where)
            said += "; " + _admitted(sh, stage)
            out.append(pilot.fill(said + ".", "- ", "  "))
    return out


def observed_4(item: str, ms: dict) -> list[str]:
    """Stage 4: the block rewrite's closing check and quiet second sync, the model against each batch, the style
    fields a step changed, the items' levels, Google's import against the rewrite, and the shapes not proven."""
    out = []
    for name, m in ms.items():
        run = m["runs"][0]
        if "before" not in run:
            continue
        said = []
        for step, before, after in pilot.states(run):
            if "closing_check" in step and not step["closing_check"].startswith("not run: no requests"):
                said.append(f"`{step['step']}`: md2gdoc's closing check {step['closing_check']}")
            if "quiet" in step:
                said.append(f"`{step['step']}`: quiet {'yes' if step['quiet'] else 'NO'}")
            if m.get("kind") == "product" and batch_of(step):
                said.append(f"`{step['step']}`: {_step_model(before, step)}")
            if item in ("B2", "B3") and "after" in step and "requests" in step:
                said.append(f"`{step['step']}` changed: " + "; ".join(style_changes(before["documents.get"],
                                                                                     step["after"]["documents.get"])))
            if item == "B5" and "after" in step:
                said.append(f"`{step['step']}`, the items after: " + ", ".join(
                    x.replace("\t", "\\t") for x in items_of(step["after"]["documents.get"])))
        if item == "B7":
            paras = [_ptext(p) for p in _paras(run["before"]["documents.get"])]
            label = next((t for t in paras if "Read-only Footer" in t), None)
            said.append("the footer's label " + ("is in no paragraph" if label is None else
                                                 "shares a paragraph with the code block's closing mark U+E907"
                                                 if md2gdoc.CODE_MARK in label else "is a paragraph of its own"))
        if item == "B8":
            said.append(_against_rewrite(m))
        if said:
            out.append(f"{name}, run A: " + "; ".join(said) + ".")
    return out


def _against_rewrite(m: dict) -> str:
    """Google's import of the file against the gdoc B1's block rewrite left of the same file, run A of each."""
    b1 = load_item("B1")
    if b1 is None:
        return "B1 is not measured"
    src = next((x for x in b1["measurements"].values() if x.get("file_after", {}).get("text") == m["input"]["text"]),
               None)
    if src is None:
        return "no measurement of B1 edits to this file"
    if "error" in m["runs"][0]:
        return "the import was refused"
    if any("error" in x for s in src["runs"][0].get("steps", []) for x in
           [s, *(s.get("command") or {}).get("sent", [])]):
        return "Google refused the block rewrite's batch, so there is no rewrite to compare"
    state = last_state(src["runs"][0])
    imp = m["runs"][0]["before"]
    tdm = _model()
    same_doc = tdm.shape(state["documents.get"]) == tdm.shape(imp["documents.get"])
    same_export = state["export"]["text"] == imp["export"]["text"]
    if same_doc and same_export:
        return "Google's import gives the gdoc and the export the block rewrite gave"
    a, b = tdm.shape(state["documents.get"]), tdm.shape(imp["documents.get"])
    k = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return ("Google's import gives " + ("the same gdoc" if same_doc else f"another gdoc than the block rewrite, from "
                                        f"paragraph {k + 1} ({len(b)} paragraphs, the rewrite's {len(a)})")
            + " and " + ("the same export" if same_export else "another export"))


def step_wrong(export: str, text: str) -> list[tuple]:
    """Where the gdoc's export does not hold the file, unit for unit, by md2gdoc's reading and by what it holds beyond
    it, a list's character, its start and a loose list among them (`md2gdoc.held`), as push's closing check compares
    them, a literal read as its block (`md2gdoc.read_literals`): each unit's words with what it has and should have."""
    export, text = (md2gdoc.split_footer(t, "DOC")[0] for t in (export, text))
    want = md2gdoc.units(text)[0]
    got = md2gdoc.read_literals(want, md2gdoc.units(export)[0])
    pairs = [[(md2gdoc.reading(u), h) for u, h in zip(us, md2gdoc.held(us))] for us in (got, want)]
    out = []
    for n in range(max(map(len, pairs))):
        x, y = (p[n] if n < len(p) else None for p in pairs)
        if x != y:
            out.append((" ".join("".join(t[0] for t in (x or y)[0][1] if isinstance(t[0], str)).split())[:40], x, y))
    return out


def step_said(export: str, text: str, earlier: list[tuple]) -> tuple[str, list[tuple]]:
    """Whether a step left what its file asks for, and the units wrong after it: a unit wrong in the same way before
    the step is not the step's doing and is said apart."""
    wrong = step_wrong(export, text)
    own = [w for w in wrong if w not in earlier]
    said = "yes" if not own else "no, wrong at " + ", ".join(f"`{w[0]}`" for w in own[:4]) + (
        f" and {len(own) - 4} more" if len(own) > 4 else "")
    return said + (f" ({len(wrong) - len(own)} units wrong before it)" if len(wrong) > len(own) else ""), wrong


def every_paragraph(get: dict) -> list[dict]:
    """Every paragraph of the body, a table's cells' among them, in order, each with `cell`, its row and column."""
    out = []

    def walk(content: list, cell) -> None:
        for el in content:
            if "paragraph" in el:
                out.append({**el["paragraph"], "cell": cell})
            for r, row in enumerate(el.get("table", {}).get("tableRows", [])):
                for c, x in enumerate(row["tableCells"]):
                    walk(x["content"], (r, c))
    walk(get["body"]["content"], None)
    return out


def gdoc_differences(ours: dict, google: dict) -> list[str]:
    """Where two gdocs of the same paragraphs differ in any paragraph style, bullet, text style, list or table field
    `documents.get` shows, the ids and indexes aside: each difference once, with the paragraphs that show it."""
    a, b = every_paragraph(ours), every_paragraph(google)
    if [_ptext(p) for p in a] != [_ptext(p) for p in b]:
        return ["the paragraphs: " + ", ".join(f"`{_ptext(p)}`" for p in a) + " against "
                + ", ".join(f"`{_ptext(p)}`" for p in b)]
    found: dict = {}

    def say(what: str, x, y, p: dict) -> None:
        if x != y:
            found.setdefault(f"{what}: {_amount(x) if x is not None else 'none'} against "
                             f"{_amount(y) if y is not None else 'none'}", []).append(f"`{_ptext(p)}`")
    order: tuple = ({}, {})
    for p, q in zip(a, b):
        ps, qs = p.get("paragraphStyle", {}), q.get("paragraphStyle", {})
        for k in sorted((set(ps) | set(qs)) - {"headingId"}):
            say(k, ps.get(k), qs.get(k), p)
        pb, qb = p.get("bullet"), q.get("bullet")
        lists = [x and seen.setdefault(x["listId"], len(seen) + 1) for x, seen in zip((pb, qb), order)]
        say("list", *lists, p)
        if pb and qb:
            say("level", pb.get("nestingLevel", 0), qb.get("nestingLevel", 0), p)
            say("the bullet's text style", pb.get("textStyle", {}), qb.get("textStyle", {}), p)
            glyph = [{k: v for k, v in get["lists"][x["listId"]]["listProperties"]["nestingLevels"][
                x.get("nestingLevel", 0)].items() if k in ("glyphSymbol", "glyphType", "glyphFormat", "startNumber")}
                for get, x in ((ours, pb), (google, qb))]
            say("glyph", *glyph, p)
        runs = [[(e.get("textRun", {}).get("content"), e.get("textRun", {}).get("textStyle", {}))
                 for e in x["elements"]] for x in (p, q)]
        if runs[0] != runs[1]:
            say("text", *[[[c, st] for c, st in r if st or len(r) > 1] for r in runs], p)
    tables = [[el["table"] for el in g["body"]["content"] if "table" in el] for g in (ours, google)]
    out = [f"{k} (on {', '.join(v[:6])}{f' and {len(v) - 6} more' if len(v) > 6 else ''})" for k, v in found.items()]
    for n, (t, u) in enumerate(zip(*tables), 1):
        for k in ("tableStyle",):
            if t.get(k) != u.get(k):
                out.append(f"table {n} {k}: {_amount(t.get(k))} against {_amount(u.get(k))}")
        for r, (x, y) in enumerate(zip(t["tableRows"], u["tableRows"])):
            if x.get("tableRowStyle") != y.get("tableRowStyle"):
                out.append(f"table {n} row {r + 1} tableRowStyle: {_amount(x.get('tableRowStyle'))} against "
                           f"{_amount(y.get('tableRowStyle'))}")
            for c, (v, w) in enumerate(zip(x["tableCells"], y["tableCells"])):
                if r + c == 0 and v.get("tableCellStyle") != w.get("tableCellStyle"):
                    out.append(f"table {n} first cell's tableCellStyle: {_amount(v.get('tableCellStyle'))} against "
                               f"{_amount(w.get('tableCellStyle'))}")
    return out


def joined_runs(get: dict) -> dict:
    """The gdoc with each two runs side by side of one text style made one: Google splits a run in places the model
    does not, which shows nothing."""
    get = copy.deepcopy(get)
    for p in every_paragraph(get):
        out: list = []
        for e in p["elements"]:
            run, last = e.get("textRun"), out[-1].get("textRun") if out else None
            if run and last and run.get("textStyle", {}) == last.get("textStyle", {}):
                last["content"] += run["content"]
            else:
                out.append(e)
        p["elements"][:] = out
    return get


def _tables(get: dict) -> list[dict]:
    return [el["table"] for el in get["body"]["content"] if "table" in el]


def _unmodelled(before: dict, ours: dict, google: dict) -> list[str]:
    """Takes out of two gdocs the fields the model of one holds no rule for, a row's style but whether it is a header
    row, a cell's own style and the number format of a list the batch made, and gives what the batch changed of the
    first two in a table it left: the gdoc before against the one after, both Google's."""
    def cells(table: dict) -> list:
        return [(row.get("tableRowStyle"), [c.get("tableCellStyle") for c in row["tableCells"]])
                for row in table["tableRows"]]

    def words_(table: dict) -> str:
        return "|".join(_ptext(p) for p in every_paragraph({"body": {"content": [{"table": table}]}}))

    was = {words_(t): cells(t) for t in _tables(before)}
    out = [f"the styles of the rows and cells of a table the batch left: `{words_(t)[:40]}`" for t in _tables(google)
           if words_(t) in was and was[words_(t)] != cells(t)]
    for get in (ours, google):
        for table in _tables(get):
            for row in table["tableRows"]:
                header = (row.pop("tableRowStyle", None) or {}).get("tableHeader")
                if header:  # a header row the model holds (`pinned`), the rest of a row's style not
                    row["tableRowStyle"] = {"tableHeader": header}
                for c in row["tableCells"]:
                    c.pop("tableCellStyle", None)
    made = set(google.get("lists", {})) - set(before.get("lists", {}))  # the lists the batch made, Google's ids
    levels = [[(p["bullet"]["listId"], get["lists"][p["bullet"]["listId"]]["listProperties"]["nestingLevels"][
        p["bullet"].get("nestingLevel", 0)]) if p.get("bullet") else (None, {}) for p in every_paragraph(get)]
              for get in (ours, google)]
    for (_, mine), (list_id, theirs) in zip(*levels):
        for k in {"glyphFormat", "startNumber"} - set(mine) if list_id in made else ():
            theirs.pop(k, None)
    return out


def model_fields(before: dict, step: dict) -> list[str] | None:
    """Every field in which the gdoc and the export after a step's batch are not the model's, the model's value first,
    the batch applied to the gdoc read before it; empty where all agree, None where the step sent none or the model
    does not take it."""
    tdm = _model()
    reqs = batch_of(step)
    if not reqs or "after" not in step:
        return None
    try:
        d = tdm.Doc.of(before["documents.get"], before["export"]["text"])
        d.apply(reqs)
    except (tdm.Refused, tdm.Unknown):
        return None
    export = step["after"]["export"]["text"]
    said = [] if d.export() == export else ["the export: " + " ".join(pilot.changed(d.export().split("\n"),
                                                                                    export.split("\n")))]
    ours, google = joined_runs(d.get()), joined_runs(step["after"]["documents.get"])
    return _unmodelled(before["documents.get"], ours, google) + gdoc_differences(ours, google) + said


def _against_recipe(m: dict) -> str:
    """Google's import of the file against the gdoc E2's requests left of the same file, run A of each: the
    paragraphs, styles and lists and the export (the model's `shape`), then every field that differs."""
    e2 = load_item("E2")
    src = next((x for x in (e2 or {"measurements": {}})["measurements"].values()
                if x.get("file_after", {}).get("text") == m["input"]["text"]), None)
    if src is None:
        return "E2 holds no measurement that ends at this file"
    refused = [s["step"] for s in src["runs"][0]["steps"] if "reply" not in s]
    state, imp = last_state(src["runs"][0]), m["runs"][0]["before"]
    tdm = _model()
    a, b = tdm.shape(state["documents.get"]), tdm.shape(imp["documents.get"])
    said = []
    if refused:
        said.append("not every step was applied: " + ", ".join(f"`{x}`" for x in refused))
    said.append("the requests' gdoc has " + ("the same paragraphs, styles and lists" if a == b else
                                             "other paragraphs, styles or lists") + " as Google's import and "
                + ("the same export" if state["export"]["text"] == imp["export"]["text"] else "another export"))
    every = gdoc_differences(state["documents.get"], imp["documents.get"])
    said.append("every field that differs, the requests' against the import's: " + ("; ".join(every) or "none"))
    return "; ".join(said)


def observed_5(item: str, ms: dict) -> list[str]:
    """Stage 5: each step's closing check and whether md2gdoc reads the export as the file the step stands for; the
    recipes against Google's import."""
    out = []
    for name, m in ms.items():
        run = m["runs"][0]
        if "before" not in run:
            continue
        if item == "E3":
            out.append(f"{name}: {_against_recipe(m)}.")
            continue
        said = []
        wrong = step_wrong(run["before"]["export"]["text"], m["input"]["text"])
        for step, before, _ in pilot.states(run):
            answer = [x for x in (_step_model(before, step), f"md2gdoc's closing check {step['closing_check']}"
                                  if "closing_check" in step else "") if x]
            if "file_after" in step and "after" in step:
                ok, wrong = step_said(step["after"]["export"]["text"], step["file_after"]["text"], wrong)
                answer.append("the step left what its file asks for: " + ok)
            said.append(f"`{step['step']}`: " + ("no batch: " + step["no_place"] if "no_place" in step else
                                                 "; ".join(answer)))
        out.append(re.sub(r"\bDoc\b", "gdoc", f"{name}, run A: " + ". ".join(said) + "."))
    return out


def observed_6(item: str, ms: dict) -> list[str]:
    """Stage 6: of each sync its exit, the gdoc after it against the model's field by field, whether the gdoc holds the
    md, what the write changed that the edit did not reach (tests/test_writer.py `fields_lost`), the second sync; and
    of a refusal whether anything changed."""
    W, _ = _writer_tests()
    out = []
    for name, m in ms.items():
        run, said = m["runs"][0], []
        for step, before, after in pilot.states(run):
            if "no_place" in step:
                said.append(f"`{step['step']}`: {step['no_place']}")
            elif step["kind"] == "doc edit":
                said.append(f"`{step['step']}`: " + ("refused by Google" if "error" in step else "applied"))
            elif "quiet" in step:
                said.append(f"`{step['step']}`: quiet {'yes' if step['quiet'] else 'NO'}, the gdoc as last read "
                            f"{'yes' if step.get('gdoc_as_last_read') else 'NO'}")
            elif not batch_of(step):
                said.append(f"`{step['step']}`: exit {step['command']['exit']}, nothing sent, the md and the state "
                            f"file {'as they were' if step['nothing_changed'] else 'CHANGED'}")
            else:
                fields = model_fields(before, step)
                wrong = step_wrong(after["export"]["text"], step["file_before"]["text"])
                gone = W.fields_lost(before["documents.get"], after["documents.get"])
                lost = sorted({f"{x[0]} {x[1]} {x[2]} to {x[3]}" for x in gone if x[:2] != ("code", "foregroundColor")})
                if len(gone) > len(lost):
                    lost.append("the syntax colour of words of a code block the edit left")
                said.append(
                    f"`{step['step']}`: exit {step['command']['exit']}, {len(batch_of(step))} requests, closing check "
                    f"{step['closing_check']}; against the model " + (
                        "not computed, the model does not take the batch" if fields is None else
                        "every field the same" if not fields else "DIFFERS, the model's value first: " + "; ".join(
                            fields)) + "; the gdoc holds the md: " + (
                                "yes" if not wrong else "NO, wrong at " + ", ".join(f"`{w[0]}`" for w in wrong[:4])) +
                    ("; changed where the edit did not reach: " + "; ".join(lost) if lost else ""))
        out.append(f"{name}, run A: " + ". ".join(said) + ".")
    return out


INTRO = """
# The live measurement of release B

What Google Docs answered to the items of the list of what a live run must measure next (PT-066, step 3 of the plan in
[chadkit/work/PT-066.md](../../../chadkit/work/PT-066.md)), sent by [live.py](../live.py). It holds what was observed,
never what should happen, and decides no rule: what the answers mean for
[PD-005](../../../chadkit/decisions/PD-005-one-reader-paired-texts.md) and for md2gdoc's `SHAPES`, `CODE_LANGUAGE`
and `KEPT_CHARACTERS` is the next stage's to say.

## How it was made

- **A measurement** is one new Doc made by `files.create` of a file, its settled read, then a chain of steps, each a
  `batchUpdate` and the settled read after it, as in [the write-side pilot](../pilot/README.md), whose reads, steps
  and masks [live.py](../live.py) takes by import. A file is a case of [cases.py](../cases.py) or the item's own.
- **The product's own run**, from stage 2: the Doc made by `files.create` of the file (or by md2gdoc's own `init`),
  the file put in a temporary folder outside the repository with a state file of rules 2 made from the settled read,
  then md2gdoc's own commands run in the recorder's process with `TAKE_OVER` on for the run only: the edit made in the
  file and `sync`; a second `sync`, which must say in sync and send nothing; a word changed in the Doc by the API and
  `sync`, which must carry it. Each step keeps the command's exit and printed lines, every write it sent with
  Google's answer, the way it took, the file, the state file and the settled read after it, and the closing check's
  verdict. Its config directory is a temporary one holding a copy of the profile's token: md2gdoc never wrote the
  real one. Where the model of a Doc can sync the same first edit offline, as tests/test_writer.py's `Record` and
  fuzz do, its way and its result are beside the run's. In W7 the recorder's own API edit stands for a person typing,
  sent once between md2gdoc's settled read and its batch, or right after it, and kept among what the command sent.
- **Twice.** Each measurement is made on two Docs, runs A and B, compared byte for byte once the ids are masked; a
  third run C only where the two differ. M5's first slice is one run each, as the list asks. From stage 3 a list of
  comments is compared in the order of its words, since Google returns it in no fixed order, and a measurement that
  met an HTTP 5xx or no answer was made once more on new Docs.
- **Stage 3** sends the request shapes the writer had not sent before: M1 to M3, C4, W2 to W9 and W11, and W1 (d)
  and (e), by the recorder's own batches, with W7's first two by md2gdoc's own sync. Under a measurement whose edit
  stands for a file, whether md2gdoc reads the export after it as that file.
- **Stage 4**, PT-066's plan step 5, measures PD-006's block rewrite: B1 to B5, B7 and B8. Its batches are the ones
  md2gdoc plans with the guard of the block rewrite (`md2gdoc.BLOCK_GUARD`) switched off in the recorder's process
  for the run alone: in four of B1's measurements by md2gdoc's own `sync`, the closing check's verdict and a second
  sync that must be quiet beside it, the read after that sync left out where it sent nothing; in the rest by the
  recorder's own batch (`block_writer`), whose closing check is md2gdoc's computed on the read after it. B3's and
  B4's rewrites are made to rewrite a block (`force`) where md2gdoc writes the edit in place: batches no user's run
  sends for those edits. Each measurement keeps the request shapes its batches held that md2gdoc's `SHAPES` did not
  prove when they were sent; the last section counts them over the stage.
  It ran under caps of {gdocs} gdocs and {calls:,} calls to Google, every try of every call counted in a ledger kept
  outside the repository, which lists each gdoc made, when, when it was trashed, and a Drive get of it afterwards
  that found it in the trash; the recorder's ledger and pacing were kept beside it, md2gdoc's config directory read
  for the token alone.
- **Stage 5**, PT-066's plan step 6's remainder, under the same caps and a ledger of its own: E1 to E4. E1 sends
  md2gdoc's own batches for the recorded md edits it refuses for their request shapes alone, picked by
  [live6_select.py](../../../chadkit/work/PT-066/live6_select.py) so the fewest steps hold the shapes of the most of
  those edits. A gdoc of E1 is made from one case's file, or from several joined by a blank line, and its steps are the
  picked edits one after another, each planned on the gdoc as read and on the file as the steps Google applied left it.
  *In place* is `plan_b`'s batch, sent whether or not its shapes are proven; *block rewrite* is the rewrite's with its
  guard off; either may be what md2gdoc sends once its shapes are admitted, the batch in place first. E2 and E4 are
  requests written by hand; E3 is Google's import of the file each gdoc of E2 ends at, against what the requests left.
  In E4 a step that stands for a person's edit is a Docs API request all the same. One stored verdict is not the
  run's own: the closing check of `E4 a literal before the footer`, `literal`, was made again from the stored export
  after this script was mended to read a literal as its block, as md2gdoc's push does; the run had written failed, it
  is now passed. The model has since been fixed to these answers (PT-066 plan step 6's remainder): when the run was
  made it raised on `nested`, `loose`, `quotes` and `numbered inside a bullet` of E2, applied the batch Google refused
  (`CB-001 F12, in place`) and wrote each `=` of HD-002 F05's line escaped; every other step it gave as Google did.
- **Stage 6**, the third live run, under the same caps and a ledger of its own: F1 to F3, md2gdoc's own `sync` in
  every measurement, each batch as a whole against the model of a gdoc. F1's edits were picked by
  [live7_select.py](../../../chadkit/work/PT-066/live7_select.py): of the recorded md edits md2gdoc refused before the
  second live run's shapes were admitted and writes since, one for each distinct sequence of request shapes, and one
  `sync` sends up to sixteen of them, each in another case's part of the file. In F2 a person's formatting is a batch
  of Docs API requests, made before the first edit. In F3 alone the guard of the block rewrite is off. The gdoc
  before and after each `sync` is what md2gdoc's own settled reads of that command gave, `documents.get` between two
  equal exports, so no read of the recorder's stands beside it; the second `sync` reads it once more, and *the gdoc as
  last read* says it had the same revision and export. After a refusal the md is put back as it was before the second
  `sync`. *Every field the same* compares each paragraph style, bullet, list, table and text style field and the
  export; a row's and a cell's own style and the number format of a list the batch made, for which the model holds no
  rule, are left out, but a table the batch left has its rows' and cells' styles compared with those before.
- **The requests** are those the list words; where it leaves a choice, the requests md2gdoc's writer plans
  (`plan_b`, on the Doc as read, with no guard of `SHAPES`), and the step's own words say so. A step that names
  only where the batch before it was refused is not sent where that batch was applied.
- **The files.** One file an item, `item-ID.json`, in the packed form of [store.py](../store.py), masked as the
  pilot's: no document id, revision id, name or address. [\\_status.json](_status.json) holds the count of Docs; the
  ledger that stops a run at the ceiling of {ceiling} Docs for every stage, or at the stage's limit, was kept outside
  the repository with the ids of the Docs not yet trashed.
- **The model.** Under each step, what the model of a Doc of
  [tests/test_docmodel.py](../../test_docmodel.py) makes of the same batch on the Doc read before it, and under each
  import what its import makes of the file: computed from the files, not observed.
- **The checks.** [tests/test_live.py](../../test_live.py) holds, with no network: every file parses and is whole;
  `agree` computed again; no id or address in the folder; this file written again from the item files by the
  `readme` command; the recorder run against the pilot's fake of Google; and a product run refused before it starts
  where its config directory would be the real one.

Under each step: Google's answer, then the lines the step changed, `-` before a line as it was and `+` as it is, of
the export and of the Doc's paragraphs as the pilot's README shows them. Run A is shown.
"""

NOT_MEASURED = (
    "A changed code language (PT-066 plan step 6's remainder): nothing was sent, since no request of the Docs API "
    "could set it. The API's own description of itself (https://docs.googleapis.com/$discovery/rest?version=v1, "
    "revision 20261209, read 2026-12-14) lists 53 requests of `documents.batchUpdate`, as its reference does "
    "(https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/request), and no request, style or "
    "element in it has a field for a code block or a programming language.",
    "Not measured in stage 6, for the cap of calls: 18 of the 99 distinct batches of the newly written edits, each of "
    "which needs a gdoc of its one case, since another case beside it changes its batch (`live7_select.py` prints "
    "them: CB-507 F03, F05, F06, F07 and F15, LI-512 F05 and F36, and one edit each of CB-007, CB-016, CB-024, CB-032, "
    "CB-144, CB-508, CB-509, CS-003, EN-001, ST-002 and TB-001); the picks stage 5 left; formatting typed or set in a "
    "browser.",
    "Not measured in stage 5: 33 of the picks that would each unblock one refused edit, or two, left for the cap of "
    "calls (`live6_select.py --after 2000` prints those left); one gdoc of eight picks was measured on both its Docs "
    "and lost, the run being stopped between its end and the writing of its file, and three of its picks were not "
    "made again (BQ-001 F37, CB-303 F03, FT-001 F07); three of the six shapes `SHAPES` holds from batches by hand or "
    "forced alone, since no recorded md edit's batch sends them (U+000B put in at a paragraph's end, `bold` off over "
    "a heading's words, RESET_TEXT over styled paragraphs), while LK-559 F01's batch sends the other three; a list "
    "made numbered with its bullets taken off first, over a whole list and by hand (LI-002 F07's rewrite does so); a "
    "ticked box, an HTML block, a rule and front matter, which no request makes; a person's edits typed in a browser.",
    "Not measured in stage 4, which is partial: a table made and deleted, a loose list and a quote by indent "
    "(B6), since the block rewrite refuses each, so there is no batch to send; a nested list rebuilt by the block "
    "rewrite, which it refuses too (B5 sent the nesting requests by hand); a hard break as md2gdoc would plan it, "
    "since the block rewrite refuses one (B1's PA-001 is a recipe by hand, with no closing check); a code block with "
    "a language, which it refuses; the about 50 request shapes of M1 one by one, of which only those B1's batches "
    "hold were sent; and of the record's refused md edits those whose shapes B1's 14 edits do not hold, a choice "
    "made before the run, which used 60 of its 150 gdocs and 803 of its 1,000 calls.",
    "Not in any stage so far: W1 (a) to (c), each a step by a person's hand; the rest of M4 and M5, since the sample "
    "of stage 2a agreed with the offline model in all 33 it measured; and of M5 every case and edit but that first "
    "slice.",
    "Left out of stage 3's items: W8's `insertInlineImage` of an address Google cannot download, since Google would "
    "fetch an outside address, and W8's image alt text changed, since no request of the Docs API sets an image's "
    "description; M1 (i) on PA-001, a paragraph moved to the Doc's end or start, which md2gdoc's plan_b writes by "
    "the whole replace (W2: the Doc's last paragraph deleted, or a unit first in the Doc), so it holds no request "
    "combination to send: TL-001 stands in its place.",
    "M4 and M5 are samples by the maintainer's word for stage 2a: M4 one generated file for each row of the fuzz "
    "but `a new footnote or image`, whose edit puts in the file an image of an outside address, which Google's import "
    "would fetch; M5 the edits F01 and F03 alone, and of IM-001 none, since the record holds no file edit F01 or F03 "
    "of it.",
    "With a hand step by a person, in any stage: W1 (a) to (c), a box ticked or unticked by hand; in W7 the "
    "recorder's own API edit stood for the person typing.",
)


def gdoc_words(lines: list[str]) -> list[str]:
    """A stage 4 section in language.md's words: `Doc` and `Docs` outside a fenced block made `gdoc` and `gdocs`; the
    words shared with stages 1 to 3 (`model_of_step`, pilot.py's answers) keep theirs there."""
    out, fence = [], None
    for line in "\n".join(lines).split("\n"):  # a fenced block is one element of the section's list
        m = _FENCE.match(line)
        if m and fence is None:
            fence = m.group(1)
        elif m and fence is not None and line.strip() == fence:
            fence = None
        elif fence is None:
            line = re.sub(r"\bDoc(s?)\b", r"gdoc\1", line)
        out.append(line)
    return out


def item_section(item: str, rec: dict) -> list[str]:
    spec = ITEMS[item]
    ms = rec["measurements"]
    differ = [name for name, m in ms.items() if m["agree"] is False]
    once = spec.get("runs") == 1
    # the item file keeps the words asked; this page links the script they name
    asked = re.sub(r"chadkit/(\S+/)(\w+\.py)", r"[\2](../../../chadkit/\1\2)", spec["asked"])
    out = ["", f"## {item}: {_files_linked(spec['title'])}", "", pilot.fill(f"Asked: {_files_linked(asked)}"), "",
           pilot.fill(f"Measured: {len(ms)} measurement{'s' if len(ms) != 1 else ''}, "
                      + ("each on one Doc, as the list asks." if once else "each on two Docs; "
                         + (f"the two runs agree in all {len(ms)}." if not differ else
                            f"the two runs differ in {len(differ)}: {', '.join(differ)}."))
                      + f" The file is [item-{item}.json](item-{item}.json).")]
    seen = observed(item, rec)
    if seen:
        out += ["", "Gathered from the file:", ""] + [pilot.fill(s, "- ", "  ") for s in seen]
    for name, m in ms.items():
        third = m.get("third")
        agree = "one run" if m["agree"] is None else "the two runs agree byte for byte" if m["agree"] else \
            f"THE TWO RUNS DIFFER, in {len(m['differences'])} places, the first `{m['differences'][0][:90]}`" + \
            (f"; run C equals run A: {third['equals_A']}, run B: {third['equals_B']}" if third else "")
        named, source = _files_linked(name), _files_linked(m["input_from"])
        out += ["", pilot.fill(f"**{named}** (input from {source}; {agree}):"), ""]
        run = m["runs"][0]
        if m.get("kind") == "product" and "error" not in run:
            out += product_lines(m)
            continue
        if "error" in run:
            out.append(pilot.fill(f"`files.create` refused: HTTP {run['error']['status']}, "
                                  f"`{run['error']['message']}`.", "- ", "  "))
            continue
        imported = model_of_import(m)
        if not m["planned"]:
            out += [pilot.fill(f"The import: {imported}.", "- ", "  "), "", "  The export:", "",
                    fence(run["before"]["export"]["text"].split("\n")), "", "  The Doc's paragraphs:", "",
                    fence(pilot.view(run["before"]["documents.get"])), ""]
            continue
        shown = copy.deepcopy(m)
        for step in shown["runs"][0]["steps"]:  # the words of a step stored before they were made one
            if step.get("no_place", "").startswith("not sent: "):
                step["no_place"] = step["no_place"][len("not sent: "):]
            step["what"] = _files_linked(step["what"])
        lines = pilot.step_lines(shown, True)
        models = iter([model_of_step(before, step) for step, before, _ in pilot.states(run)])
        for line in lines:
            out.append(line)
            said = next(models, "") if line.startswith("- **") else ""
            if said:
                out.append(pilot.fill(said[0].upper() + said[1:] + ".", "  ", "  "))
    for name, why in rec["unfinished"].items():
        if name not in ms:
            out += ["", pilot.fill(f"**{name}**: not measured: {why}.")]
    return gdoc_words(out) if ITEMS[item]["stage"] >= 4 else out


def _printed(cmd: dict) -> list[str]:
    return [line for line in (cmd["stderr"]["text"] + cmd["stdout"]["text"]).split("\n") if line.strip()]


def product_answer(step: dict) -> str:
    """A product run's step in words, from its file: what md2gdoc did, or what the recorder sent."""
    if step["kind"] == "config":
        return "The config file is then as below."
    if step["kind"] == "comments":
        return " ".join(f"On `{c['on']}`: " + (f"refused, HTTP {c['error']['status']}, `{c['error']['text'][:160]}`."
                                               if "error" in c else "no place." if "no_place" in c else "put.")
                        for c in step["comments"])
    if step["kind"] == "doc edit":
        return pilot.answer({**step, "kind": "batch"}) + (" The state was made again from the read after it."
                                                           if "restated" in step else "")
    if "command" not in step:  # a step after a sync that wrote and did not end at exit 0 (`own_reads_step`)
        return f"Not run: {step.get('no_place', 'no command')}."
    cmd = step["command"]
    sent = [s for s in cmd["sent"] if s["call"] == "batch_update"]
    n = sum(len(s["args"]["requests"]) for s in sent)
    said = f"Exit {cmd['exit']}; the way: {step['way']}" + (f" ({step['why']})" if step.get("why") else "")
    if sent:
        said += f"; {n} request{'s' if n != 1 else ''} in {len(sent)} batch{'es' if len(sent) != 1 else ''}"
    said += f"; the closing check: {step['closing_check']}"
    reads = step["reads_as_file"]
    said += f"; the Doc reads as the file after: {'yes' if reads is True else reads or 'no'}"
    if "quiet" in step:
        said += f"; quiet: {'yes' if step['quiet'] else 'NO'}"
    if "carried" in step:
        said += f"; the Doc's edit carried: {'yes' if step['carried'] else 'NO'}"
    return said + "."


def product_lines(m: dict) -> list[str]:
    """A product run's measurement as the README shows it: what R6 says, the offline model's answer, then run A's
    steps, each with what md2gdoc printed and the lines of the file and of the export it changed."""
    out = []
    if m.get("expect"):
        out.append(pilot.fill(f"What PD-005 says the run does: {m['expect']}.", "- ", "  "))
    off = m.get("offline")
    if off:
        odd = live_against_offline(m)
        out.append(pilot.fill(f"Offline, the model of a Doc syncs the first file edit by: {off['way']}"
                              + (f" ({off['why']})" if off.get("why") else "") + "; run A "
                              + ("matches it in the way, the file and the export" if not odd else
                                 "DIFFERS from it in " + "; ".join(odd)) + ".", "- ", "  "))
    run = m["runs"][0]
    if "init" in run:
        out.append(pilot.fill(f"**init**: md2gdoc's own `init`, exit {run['init']['exit']}"
                              + ("; it failed, so no step was run" if run.get("init_failed") else "") + ".", "- ",
                              "  "))
        if run.get("init_failed"):
            return out
    last_file = run["file_before"]["text"].split("\n")
    last_export = run["before"]["export"]["text"].split("\n")
    for step in run["steps"]:
        out.append(pilot.fill(f"**{step['step']}**: {_files_linked(step['what'])}. {product_answer(step)}", "- ",
                              "  "))
        if step["kind"] == "config":
            out += ["", fence(step["config"]["text"].rstrip("\n").split("\n")), ""]
        if "command" in step:
            printed = _printed(step["command"])
            if printed:
                out += ["", "  What md2gdoc printed:", "", fence(printed[:30] + (["..."] if len(printed) > 30 else [])),
                        ""]
            if "file_before" in step:
                edited = step["file_before"]["text"].split("\n")
                out += ["", "  The edit made in the file:", "", fence(pilot.changed(last_file, edited) or ["none"]), ""]
                last_file = edited
            now = step["file_after"]["text"].split("\n")
            changed = pilot.changed(last_file, now)
            if changed:
                out += ["", "  What md2gdoc wrote to the file:", "", fence(changed), ""]
            last_file = now
            if "config_after" in step and step["config_after"]["text"] != config_then():
                shown = step["config_after"]["text"].rstrip("\n").split("\n")
                out += ["", "  The config file after:", "", fence(shown), ""]
        if "after" in step:
            now = step["after"]["export"]["text"].split("\n")
            changed = pilot.changed(last_export, now)
            if changed:
                out += ["", "  The export:", "", fence(changed), ""]
            last_export = now
    return [line for k, line in enumerate(out) if line or k == 0 or out[k - 1]]  # one blank line between blocks


_FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")
_WRITER = re.compile(r"(?<![\[/\w])tests/test_writer\.py")


def finish(text: str) -> str:
    """The README as the gate's checks read it: a line past 120 characters wrapped (the continuation of a line in a
    fenced block indented four spaces more; a line with a URL or a table row left as it is), and a mention of
    tests/test_writer.py outside a fenced block or a code span a link."""
    out: list[str] = []
    opener = None
    for line in text.split("\n"):
        m = _FENCE.match(line)
        fenced = opener is not None
        if m:
            if opener is None:
                opener = m.group(1)
            elif m.group(1)[0] == opener[0] and len(m.group(1)) >= len(opener) and line.strip() == m.group(1):
                opener = None
        if not fenced:
            parts = line.split("`")
            line = "`".join(_WRITER.sub("[tests/test_writer.py](../../test_writer.py)", part) if k % 2 == 0 else part
                            for k, part in enumerate(parts))
        if len(line) > 120 and "://" not in line and not line.startswith("|"):
            indent = line[:len(line) - len(line.lstrip())]
            line = textwrap.fill(line, 120, subsequent_indent=indent + ("    " if fenced else ""),
                                 break_long_words=True, break_on_hyphens=False, drop_whitespace=False,
                                 replace_whitespace=False)
        out.append(line)
    return "\n".join(out)


LATER_OPTIONS = ("avoid_whole_replace",)  # options added after the live runs (PT-063): no recorded config holds them


def config_then() -> str:
    """md2gdoc's own config file as the live runs wrote it: today's `config_text()` without the options added since,
    so that a recorded config file is shown only where it differs from what md2gdoc wrote then."""
    text = md2gdoc.config_text()
    for name in LATER_OPTIONS:
        values, default, what = md2gdoc.OPTIONS[name]
        text = text.replace(f"# {what}\n{name}: {default}\n" + "".join(f"# {name}: {v}\n" for v in values or ()
                                                                       if v != default), "")
    return text


def readme_text() -> str:
    recs = {item: load_item(item) for item in ITEMS}
    status = _json(LIVE_DIR / STATUS_FILE, {})
    out = [INTRO.strip("\n").format(ceiling=CEILING, **CAPS)]
    total = sum(len(rec["measurements"]) for rec in recs.values() if rec)
    twice = [m for rec in recs.values() if rec for m in rec["measurements"].values() if m["agree"] is not None]
    agree = sum(m["agree"] for m in twice)
    left = status.get("docs_left_by_name_at_the_end")
    out += ["", "## What was measured", "",
            pilot.fill(f"{total} measurements over {sum(1 for r in recs.values() if r)} items, {len(twice)} of them "
                       f"each on two Docs and {total - len(twice)} on one. The two runs agree byte for byte in {agree} "
                       f"of the {len(twice)}. {status.get('docs_created')} Docs "
                       f"were created, of the ceiling of {CEILING}, and every one was trashed as its run ended; at "
                       f"the end Drive listed {'none' if left == [] else left} under this script's name outside the "
                       "trash."), "",
            "| Item | What | Measurements | Runs agree | Docs |", "| --- | --- | --- | --- | --- |"]
    for item, rec in recs.items():
        if rec is not None:
            ms = rec["measurements"]
            agreed = "one run each" if ITEMS[item].get("runs") == 1 else sum(m["agree"] for m in ms.values())
            out.append(f"| {item} | {_files_linked(ITEMS[item]['title'])} | {len(ms)} | {agreed} | "
                       f"{status.get('docs_by_item', {}).get(item)} |")
    out += ["", "Not measured, and why:", ""] + [pilot.fill(t, "- ", "  ") for t in NOT_MEASURED]
    for item, rec in recs.items():
        if rec is not None:  # a J item names this repository's md files it runs: each a link, outside its excerpts
            out += item_section(item, rec) if item[0] != "J" else _linked_outside_code(item_section(item, rec))
    out += shapes_section(recs) + shapes_section(recs, 5)
    return finish("\n".join(out).rstrip("\n")) + "\n"


def cmd_readme(args) -> int:
    text = readme_text()
    path = LIVE_DIR / "README.md"
    if args.check:
        same = path.exists() and path.read_text(encoding="utf-8") == text
        print("the README is what the files give" if same else "the README is stale")
        return 0 if same else 1
    rt.write_atomic(path, text)
    print(f"{path}: {len(text.splitlines())} lines")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("run", "dry"):
        p = sub.add_parser(name)
        p.add_argument("--item", action="append", choices=list(ITEMS))
        if name == "run":
            p.add_argument("--stage", type=int, required=True)
            p.add_argument("--limit", type=int, required=True)
            p.add_argument("--again", action="store_true")
            p.add_argument("--ledger", help="the ledger of the run's caps, outside the repository: every stage")
            for cap in ("calls", "gdocs"):
                p.add_argument(f"--{cap}", type=int, metavar=cap.upper(),
                               help=f"the cap of {cap} of the ledger: at its first use, else CAPS; only raised after")
    p = sub.add_parser("verify")
    p.add_argument("--ledger", required=True)
    p.add_argument("--stage", type=int, required=True, choices=list(STAGE_MOST))
    for name in ("token", "leftover", "sweep"):
        sub.add_parser(name).add_argument("--ledger", required=True,
                                          help="the ledger of the command's caps, outside the repository")
    sub.add_parser("status")
    p = sub.add_parser("readme")
    p.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    commands = {"run": cmd_run, "dry": cmd_dry, "token": cmd_token, "leftover": cmd_leftover, "sweep": cmd_leftover,
                "status": cmd_status, "readme": cmd_readme, "verify": cmd_verify}
    return commands[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
