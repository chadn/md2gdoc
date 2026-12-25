#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "google-api-python-client",
#   "google-auth-oauthlib",
#   "google-auth-httplib2",
# ]
# ///
"""The write-side pilot recording (PT-066, plan step 3, part 1); tests/roundtrip/pilot/README.md has what it showed.

PD-005's table "the pilot" lists what must be measured before any writer of R6 is built: fixed Docs API requests,
the reads taken after them, and what each answer decides. This script sends them and writes down what Google
answered, never what it should answer. A *measurement* is one new Doc made by `files.create` from a case's exact
markdown, `documents.get` and the export before, then a chain of *steps*, each a write and the settled read after
it. Every measurement is made twice, on two Docs, and the two runs are compared byte for byte; both are stored,
with whether they agree.

It takes the recorder's proven parts from record.py and changes nothing of it: the calls with their retries
(`Live.call`), the settling of the export (`Live.settle`), the masks (`Masker`, `slim_doc`), the leak check
(`leaks`), the lock (`one_recorder`) and the store's packed form. Its own: a ledger of the Docs it creates with a
limit of its own, a file of the Docs not yet trashed, and a fake of Google for a dry run of every code path.

  uv run --script tests/roundtrip/pilot.py token --calls CAP
  python3 tests/roundtrip/pilot.py dry
  uv run --script tests/roundtrip/pilot.py run [--row N ...] [--only NAME ...] [--again] --calls CAP
  uv run --script tests/roundtrip/pilot.py leftover | sweep --calls CAP
  python3 tests/roundtrip/pilot.py status | readme [--check]
  uv run --no-project --with markdown-it-py==4.3.0 --with mistune==3.4.0 python tests/roundtrip/pilot.py carry
"""

from __future__ import annotations

import argparse
import collections
import copy
import difflib
import json
import os
import re
import signal
import sys
import tempfile
import textwrap
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
for _p in (str(ROOT), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import cases as cases_mod  # noqa: E402
import record as rt  # noqa: E402
import store  # noqa: E402

PILOT_DIR = Path(os.environ.get("MD2GDOC_ROUNDTRIP_PILOT") or HERE / "pilot")
STATUS_FILE = "_status.json"
FORMAT = 1
DOC_NAME = "md2gdoc roundtrip pilot {}"
# Every Doc this script creates is counted here before `files.create` is sent, outside the repository; at the
# limit no further Doc is created. The ids of the Docs not yet trashed are kept beside it.
LEDGER, DOCS_LIMIT, ALIVE = "docs-step-3-pilot.json", 120, "pilot-docs-alive.json"
LATER = 15  # seconds waited before the read that stands for a second sync's read
ROUNDS = 3  # tries of one state's read: the settled export, `documents.get`, and one more export that must equal
RUNS = ("A", "B")
SEEN = "Para after the block."  # every input ends with it: the read after `files.create` waits for it
BEFORE, AFTER, IMAGE, MARK = cases_mod.BEFORE, cases_mod.AFTER, cases_mod.IMAGE, cases_mod.MARK


class NoPlace(Exception):
    """A step's needle is not in the Doc: the step is stored as having no place, and the chain goes on."""


# ---- the Doc as a step's plan reads it

class Doc:
    """One `documents.get`, unmasked, with its text and each character's index."""

    def __init__(self, doc: dict):
        self.doc = doc
        self.text, self.starts, self.ends = rt.doc_text(doc)

    def find(self, needle: str) -> int:
        i = self.text.find(needle)
        if i < 0:
            raise NoPlace(f"the needle {needle!r} is not in the Doc's text")
        return i

    def start(self, needle: str) -> int:
        """The Doc index of the needle's first character."""
        return self.starts[self.find(needle)]

    def end(self, needle: str) -> int:
        """The Doc index right after the needle's last character."""
        return self.ends[self.find(needle) + len(needle) - 1]

    def para(self, needle: str) -> tuple[int, int, int]:
        """The paragraph that holds the needle: the index of its first character, of the newline that ends it,
        and the index after that newline."""
        i = self.find(needle)
        a = self.text.rfind("\n", 0, i) + 1
        b = self.text.find("\n", i)
        return self.starts[a], self.starts[b], self.ends[b]

    def para_text(self, needle: str) -> str:
        i = self.find(needle)
        return self.text[self.text.rfind("\n", 0, i) + 1:self.text.find("\n", i)]

    def last(self) -> int:
        """The index of the newline that ends the body, which nothing may follow."""
        return self.ends[-1] - 1

    def element(self, index: int) -> dict:
        for el in self.doc["body"]["content"]:
            if "paragraph" in el and el["startIndex"] <= index < el["endIndex"]:
                return el
        raise NoPlace(f"no paragraph of the body holds index {index}")

    def new_footnote(self, first: "Doc") -> tuple[str, int]:
        """The footnote the Doc holds and `first` did not: its id and the index its text goes at."""
        fresh = [k for k in self.doc.get("footnotes", {}) if k not in first.doc.get("footnotes", {})]
        if len(fresh) != 1:
            raise NoPlace(f"{len(fresh)} footnotes are new in the Doc, not one")
        content = self.doc["footnotes"][fresh[0]]["content"]
        return fresh[0], content[-1]["endIndex"] - 1


def ins(index: int, text: str, segment: str | None = None) -> dict:
    location = {"index": index} if segment is None else {"segmentId": segment, "index": index}
    return {"insertText": {"location": location, "text": text}}


def cut(start: int, end: int) -> dict:
    return {"deleteContentRange": {"range": {"startIndex": start, "endIndex": end}}}


def styled(start: int, end: int, style: dict) -> dict:
    return {"updateTextStyle": {"range": {"startIndex": start, "endIndex": end}, "textStyle": style,
                                "fields": ",".join(style)}}


def bullets(start: int, end: int, preset: str) -> dict:
    return {"createParagraphBullets": {"range": {"startIndex": start, "endIndex": end}, "bulletPreset": preset}}


def no_bullets(start: int, end: int) -> dict:
    return {"deleteParagraphBullets": {"range": {"startIndex": start, "endIndex": end}}}


# ---- the steps and the measurements, as data

def S(name: str, what: str, plan=None, *, kind: str = "batch", revision: bool = True, sure: bool = True,
      theirs=None, markdown: str | None = None) -> dict:
    """One step of a chain. `kind`: `batch`, one batchUpdate; `update`, `files.update` with `markdown`; `later`,
    no write, a wait and a read; `tabs`, no write, `documents.get` in its tabs form; `stale`, another batchUpdate
    (`theirs`) put between the `documents.get` and the step's own; `overtaken`, another put right after it. `sure`: the
    export is sure to change, so the read waits until it has; otherwise three equal reads. `plan(doc, first)`
    gives the requests from the Doc as last read and as first read."""
    return {"name": name, "what": what, "plan": plan, "kind": kind, "revision": revision, "sure": sure,
            "theirs": theirs, "markdown": markdown}


def M(name: str, case: str | None, steps: list[dict], markdown: str | None = None, source: str | None = None) -> dict:
    """One measurement: the case whose markdown the Doc is created from, or markdown of the pilot's own."""
    if markdown is None:
        markdown, source = cases_mod.BY_ID[case]["markdown"], f"cases.py, {case}"
    return {"name": name, "case": case or name.split(" ")[0], "markdown": markdown, "source": source, "steps": steps}


def later(name: str = "later") -> dict:
    return S(name, f"nothing written: a wait of {LATER} seconds, then the reads again, as a second sync would read",
             kind="later", sure=False)


# Task lists. TL-001 and TL-003 are the record's; the two others are the pilot's own, since PD-005's rows 1 and 2
# ask for a list of one-word items and one of two-word items and cases.py holds neither.
ONE_WORD = BEFORE + "- [ ] Alpha\n- [x] Beta\n- [ ] Gamma\n" + AFTER
TWO_WORD = BEFORE + "- [ ] Alpha task\n- [x] Beta task\n- [ ] Gamma task\n" + AFTER
OWN = "pilot.py: no case of cases.py holds such a list"
# for each list: the text of an open item, of the ticked item, and of the list's last item
LISTS = {
    "TL-001": {"open": "Alpha task one", "ticked": "Beta task two", "last": "Gamma task three", "markdown": None},
    "TL-003": {"open": "Beta task two", "ticked": "Alpha task one", "last": "Beta task two", "markdown": None},
    "one-word": {"open": "Alpha", "ticked": "Beta", "last": "Gamma", "markdown": ONE_WORD},
    "two-word": {"open": "Alpha task", "ticked": "Beta task", "last": "Gamma task", "markdown": TWO_WORD},
}


def list_m(name: str, key: str, steps: list[dict]) -> dict:
    spec = LISTS[key]
    if spec["markdown"] is None:
        return M(f"{key} {name}", key, steps)
    return M(f"{key} {name}", None, steps, spec["markdown"], OWN)


def row_1() -> list[dict]:
    out = []
    for key, spec in LISTS.items():
        item = spec["open"]
        out.append(list_m("literal tick", key, [
            S("tick", f"`[x] ` put in as text at the start of the open box's item `{item}`",
              lambda d, f, item=item: [ins(d.para(item)[0], "[x] ")]),
            later(),
            S("untick", "the four characters `[x] ` taken out again",
              lambda d, f, item=item: [cut(d.start("[x] " + item), d.start("[x] " + item) + 4)]),
        ]))
    return out


def row_2() -> list[dict]:
    out = []
    for key, spec in LISTS.items():
        item, ticked = spec["open"], spec["ticked"]
        out.append(list_m("strikethrough", key, [
            S("strike the text", f"strikethrough over the text of the open box's item `{item}`, its newline left out",
              lambda d, f, item=item: [styled(d.para(item)[0], d.para(item)[1], {"strikethrough": True})],
              sure=False),
            S("strike the newline too", "strikethrough over the same item with the newline that ends it, which "
              "is where the Doc keeps the style of the item's bullet",
              lambda d, f, item=item: [styled(d.para(item)[0], d.para(item)[2], {"strikethrough": True})],
              sure=False),
            S("strike the ticked item", f"strikethrough over the text of the ticked box's item `{ticked}`",
              lambda d, f, ticked=ticked: [styled(d.para(ticked)[0], d.para(ticked)[1], {"strikethrough": True})],
              sure=False),
        ]))
    return out


ROW_3 = {"PA-001": "beta line two", "LI-001": "Gamma item three", "CB-001": "gamma = 3",
         "HD-001": "Alpha heading here"}


def _plain(d: Doc, f: Doc) -> list[dict]:
    a, b, _ = d.para("QQNEW")
    reqs = [{"updateParagraphStyle": {"range": {"startIndex": a, "endIndex": b},
                                      "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                                      "fields": "namedStyleType"}}]
    if "bullet" in d.element(a)["paragraph"]:
        reqs.append(no_bullets(a, b))
    return reqs


def row_3() -> list[dict]:
    out = []
    for case, needle in ROW_3.items():
        for n, breaks in (("one newline", "\n"), ("two newlines", "\n\n")):
            out.append(M(f"{case} {n}", case, [
                S("insert", f"`QQNEW para.` put in by `insertText` after {n}, at the end of the paragraph that "
                  f"holds `{needle}`",
                  lambda d, f, needle=needle, breaks=breaks: [ins(d.para(needle)[1], breaks + "QQNEW para.")]),
                S("make it a plain paragraph", "the new paragraph given the style NORMAL_TEXT, and its bullet "
                  "taken off where it has one", _plain, sure=False),
            ]))
    return out


def _footnote_text(text: str):
    def plan(d: Doc, f: Doc) -> list[dict]:
        note, at = d.new_footnote(f)
        return [ins(at, text, note)]
    return plan


def row_4() -> list[dict]:
    out = []
    for case, needle in (("PA-001", "beta line two"), ("FN-001", "Para after the block")):
        out.append(M(f"{case} footnote", case, [
            S("createFootnote", f"`createFootnote` right after `{needle}`, and nothing else: the first batch alone",
              lambda d, f, needle=needle: [{"createFootnote": {"location": {"index": d.end(needle)}}}]),
            S("its text", "`QQNOTE footnote text.` put into the new footnote by `insertText`, in a second batch",
              _footnote_text("QQNOTE footnote text.")),
        ]))
    return out


def row_5() -> list[dict]:
    return [M(f"{case} image", case, [
        S("insertInlineImage", f"`insertInlineImage` of `{IMAGE}` at the end of `Para after the block.`",
          lambda d, f: [{"insertInlineImage": {"uri": IMAGE, "location": {"index": d.para(SEEN)[1]}}}]),
    ]) for case in ("PA-001", "IM-001")]


def _move(item: str, after: str, literal: str = ""):
    """The item deleted with its newline and its text written again as a new paragraph after the item `after`,
    which stands later in the Doc, so the insertion is sent first and the deletion's indexes stay true."""
    def plan(d: Doc, f: Doc) -> list[dict]:
        a, _, c = d.para(item)
        return [ins(d.para(after)[1], "\n" + literal + d.para_text(item)), cut(a, c)]
    return plan


def row_6() -> list[dict]:
    out = []
    files = {
        "TL-001": [("tick", "`- [ ] Alpha task one` made `- [x] Alpha task one`", "- [ ] Alpha", "- [x] Alpha", True),
                   ("resolve", "`- [ ] Gamma task three` made `- [-] Gamma task three`", "- [ ] Gamma", "- [-] Gamma",
                    False),
                   ("move", "the ticked line `- [x] Beta task two` moved to the end of the list",
                    "- [x] Beta task two\n- [-] Gamma task three\n", "- [-] Gamma task three\n- [x] Beta task two\n",
                    True),
                   ("untick", "the really ticked `- [x] Beta task two` made `- [ ] Beta task two`", "- [x] Beta",
                    "- [ ] Beta", True)],
        "TL-003": [("tick", "`- [-] Beta task two` made `- [x] Beta task two`", "- [-] Beta", "- [x] Beta", True),
                   ("resolve", "the ticked `- [X] Alpha task one` made `- [-] Alpha task one`", "- [X] Alpha",
                    "- [-] Alpha", False),
                   ("move", "the ticked line `- [x] Beta task two` moved to the start of the list",
                    "- [-] Alpha task one\n- [x] Beta task two\n", "- [x] Beta task two\n- [-] Alpha task one\n",
                    True),
                   ("untick", "the really ticked `- [x] Beta task two` made `- [ ] Beta task two`", "- [x] Beta",
                    "- [ ] Beta", True)],
    }
    for case in ("TL-001", "TL-003"):
        spec = LISTS[case]
        item, ticked, last = spec["open"], spec["ticked"], spec["last"]
        resolved = "Gamma task three" if case == "TL-001" else item
        out.append(M(f"{case} literal form", case, [
            S("resolve", f"`[-] ` put in as text at the start of the item `{resolved}`, whose box the Doc shows open",
              lambda d, f, resolved=resolved: [ins(d.para(resolved)[0], "[-] ")]),
            later(),
            S("move a ticked line", f"the ticked item `{ticked}` deleted and written again after the list's last "
              "item, with `[x] ` as text before it, in one batch", _move(ticked, last, "[x] ")),
            later("later again"),
        ]))
        text = cases_mod.BY_ID[case]["markdown"]
        steps = [S("a literal tick first", f"`[x] ` put in as text at the start of the open box's item `{item}`, so "
                   "that the Doc holds a literal tick", lambda d, f, item=item: [ins(d.para(item)[0], "[x] ")]),
                 S("untick the literal", "`files.update` with the case's markdown as it is, in which that box is "
                   "open: the untick of a literal tick by a whole replace", kind="update", markdown=text)]
        for name, what, old, new, sure in files[case]:
            if old not in text:
                raise AssertionError(f"{case} {name}: {old!r} is not in the file")
            text = text.replace(old, new)
            steps.append(S(name, f"`files.update` with the file changed: {what}", kind="update", markdown=text,
                           sure=sure))
        out.append(M(f"{case} whole replace", case, steps + [later()]))
    return out


CHAIN = ("D17", "D03", "D06", "D01")  # text in the middle; a line added after; a split; the word changed


def row_7() -> list[dict]:
    out = []
    for case in cases_mod.BOTH_SIDES:
        edits = {e["id"]: e for e in cases_mod.BY_ID[case]["doc_edits"]}
        steps = []
        for edit_id in CHAIN:
            edit = edits[edit_id]

            def plan(d: Doc, f: Doc, edit=edit) -> list[dict]:
                reqs, used = rt.plan_doc_edit(d.doc, edit)
                if reqs is None:
                    raise NoPlace(str(used))
                return reqs
            steps.append(S(edit_id, f"the record's edit {edit_id} of {case}: {edit['kind']}", plan))
        out.append(M(f"{case} chain", case, steps))
    return out


def row_8() -> list[dict]:
    out = []
    for case, unit in (("PA-001", "Alpha line one"), ("TL-001", "Alpha task one")):
        out.append(M(f"{case} another edit", case, [
            S("an edit before the pilot's", f"after the `documents.get`, another batchUpdate puts `QQTHEIRS ` before "
              f"`{SEEN}`; then the pilot's puts `QQOURS ` before `{unit}` with the `requiredRevisionId` of that "
              "`documents.get`", lambda d, f, unit=unit: [ins(d.start(unit), "QQOURS ")], kind="stale",
              theirs=lambda d, f: [ins(d.start(SEEN), "QQTHEIRS ")]),
            S("read and planned again", f"`QQOURS ` before `{unit}` planned again from a new `documents.get`, "
              "with its `requiredRevisionId`", lambda d, f, unit=unit: [ins(d.start(unit), "QQOURS ")]),
            S("an edit after the pilot's", f"the pilot's batchUpdate puts `QQSECOND ` before `{unit}` with the "
              "`requiredRevisionId`; right "
              "after its answer and before any read, another batchUpdate puts `QQLATE ` at the start of the Doc",
              lambda d, f, unit=unit: [ins(d.start(unit), "QQSECOND ")], kind="overtaken",
              theirs=lambda d, f: [ins(d.start("Para before"), "QQLATE ")]),
        ]))
    return out


def row_9() -> list[dict]:
    return [M(f"{case} literal blocks", case, [
        S("a code block", "the four lines of a fenced code block put in as four paragraphs of text after "
          "`Para before the block.`: ` ```python `, `qq = 1`, `qq_two = 2`, ` ``` `",
          lambda d, f: [ins(d.para("Para before the block.")[1], "\n```python\nqq = 1\nqq_two = 2\n```")]),
        S("a rule", f"`---` put in as a paragraph of text after `{SEEN}`",
          lambda d, f: [ins(d.para(SEEN)[1], "\n---")]),
        S("a quote", "`> QQ quoted line` put in as a paragraph of text at the end of the Doc",
          lambda d, f: [ins(d.last(), "\n> QQ quoted line")]),
    ]) for case in ("PA-001", "CB-001")]


def _move_footnote(d: Doc, f: Doc) -> list[dict]:
    a, _, c = d.para("alpha note")
    end, text = d.last(), "A line with an alpha note in it."
    mark = end + 1 + len("A line with an alpha note")
    return [ins(end, "\n" + text), {"createFootnote": {"location": {"index": mark}}}, cut(a, c)]


def row_10() -> list[dict]:
    return [
        M("PA-001 paragraph moved", "PA-001", [
            S("move", f"the paragraph that holds `Alpha line one` deleted and written again after `{SEEN}`, in one "
              "batch", _move("Alpha line one", SEEN))]),
        M("LI-001 item moved", "LI-001", [
            S("move", "the item `Alpha item one` deleted and written again after `Gamma item three`, in one batch",
              _move("Alpha item one", "Gamma item three"))]),
        M("TL-001 ticked item moved", "TL-001", [
            S("move", "the ticked item `Beta task two` deleted and written again after `Gamma task three`, in one "
              "batch, with no `[x]` as text", _move("Beta task two", "Gamma task three"))]),
        M("FN-001 paragraph moved", "FN-001", [
            S("move", f"the paragraph that holds the footnote's mark deleted, its text written again after `{SEEN}` "
              "and `createFootnote` sent for the place the mark had in it, in one batch", _move_footnote),
            S("its text", "`The beta footnote text.` put into the new footnote by `insertText`, in a second batch",
              _footnote_text("The beta footnote text.")),
        ]),
    ]


def row_11() -> list[dict]:
    return [M(f"{case} text that needs an escape", case, [
        S("inside a line", "` QQ *a* _b_ [x] `c` QQ` put in as text right after " + f"`{needle}`",
          lambda d, f, needle=needle: [ins(d.end(needle), " QQ *a* _b_ [x] `c` QQ")]),
        S("at the start of a line", "five paragraphs of text put in at the end of the Doc: `[x] QQbox`, `# QQhash`, "
          "`- QQdash`, `1. QQone`, `+ QQplus`",
          lambda d, f: [ins(d.last(), "\n[x] QQbox\n# QQhash\n- QQdash\n1. QQone\n+ QQplus")]),
    ]) for case, needle in (("PA-001", "beta line two"), ("EN-002", "end."))]


def _replace(old: str, new: str):
    def plan(d: Doc, f: Doc) -> list[dict]:
        return [cut(d.start(old), d.end(old)), ins(d.start(old), new)]
    return plan


def _clone(after: bool):
    """The open item `Alpha task one` written again right after, or right before, the ticked item `Beta task two`
    by a newline put into the ticked item's paragraph, and the open item itself deleted."""
    def plan(d: Doc, f: Doc) -> list[dict]:
        a, _, c = d.para("Alpha task one")
        ta, tb, _ = d.para("Beta task two")
        new = ins(tb, "\nAlpha task one") if after else ins(ta, "Alpha task one\n")
        return [new, cut(a, c)]
    return plan


def row_12() -> list[dict]:
    return [
        M("TL-001 after a ticked item", "TL-001", [
            S("the tabs form", "nothing written: `documents.get` asked for with `includeTabsContent`, to see "
              "whether that form holds a box's state", kind="tabs", sure=False),
            S("a new item after it", "`QQAFTER` put in after a newline at the end of the ticked item `Beta task two`",
              lambda d, f: [ins(d.para("Beta task two")[1], "\nQQAFTER")]),
            S("a word changed in it", "`Beta` in the ticked item deleted and `QQBETA` put in",
              _replace("Beta", "QQBETA")),
            S("all its text changed", "the whole text of the ticked item, its newline left, deleted and `QQWHOLE new "
              "text` put in",
              lambda d, f: [cut(d.para("QQBETA")[0], d.para("QQBETA")[1]),
                            ins(d.para("QQBETA")[0], "QQWHOLE new text")]),
        ]),
        M("TL-001 before a ticked item", "TL-001", [
            S("a new item before it", "`QQBEFORE` and a newline put in at the start of the ticked item `Beta task two`",
              lambda d, f: [ins(d.para("Beta task two")[0], "QQBEFORE\n")]),
            S("createParagraphBullets on it", "`createParagraphBullets` with `BULLET_CHECKBOX` over the item `Beta "
              "task two`", lambda d, f: [bullets(d.para("Beta task two")[0], d.para("Beta task two")[1],
                                                 "BULLET_CHECKBOX")], sure=False),
            S("its bullet taken off and made again", "`deleteParagraphBullets`, then `createParagraphBullets` with "
              "`BULLET_CHECKBOX`, over the item `Beta task two`, in one batch",
              lambda d, f: [no_bullets(d.para("Beta task two")[0], d.para("Beta task two")[1]),
                            bullets(d.para("Beta task two")[0], d.para("Beta task two")[1], "BULLET_CHECKBOX")],
              sure=False),
        ]),
    ] + [list_m("untick by requests", key, [
        S("its bullet taken off and made again", "`deleteParagraphBullets`, then `createParagraphBullets` with "
          f"`BULLET_CHECKBOX`, over the ticked item `{LISTS[key]['ticked']}`, in one batch",
          lambda d, f, t=LISTS[key]["ticked"]: [no_bullets(d.para(t)[0], d.para(t)[1]),
                                                 bullets(d.para(t)[0], d.para(t)[1], "BULLET_CHECKBOX")],
          sure=False),
        later(),
    ]) for key in ("TL-003", "one-word")]


def row_13() -> list[dict]:
    return [
        M("TL-001 written after the ticked item", "TL-001", [
            S("tick by requests", "`Alpha task one` written after a newline at the end of the ticked item `Beta task "
              "two`, and the open item `Alpha task one` deleted, in one batch", _clone(True))]),
        M("TL-001 written before the ticked item", "TL-001", [
            S("tick by requests", "`Alpha task one` and a newline written at the start of the ticked item `Beta task "
              "two`, and the open item `Alpha task one` deleted, in one batch", _clone(False), sure=False)]),
    ]


def row_14() -> list[dict]:
    return [M("LI-001 a box by createParagraphBullets", "LI-001", [
        S("on a bullet item", "`createParagraphBullets` with `BULLET_CHECKBOX` over the bullet item `Alpha item one`",
          lambda d, f: [bullets(d.para("Alpha item one")[0], d.para("Alpha item one")[1], "BULLET_CHECKBOX")],
          sure=False),
        S("on a paragraph", f"`createParagraphBullets` with `BULLET_CHECKBOX` over the paragraph `{SEEN}`",
          lambda d, f: [bullets(d.para(SEEN)[0], d.para(SEEN)[1], "BULLET_CHECKBOX")], sure=False),
    ]), M("LI-001 strikethrough in a list made by createParagraphBullets", "LI-001", [
        S("boxes on the three items", "`createParagraphBullets` with `BULLET_CHECKBOX` over the three items of the "
          "list", lambda d, f: [bullets(d.para("Alpha item one")[0], d.para("Gamma item three")[1],
                                        "BULLET_CHECKBOX")], sure=False),
        S("strike an item", "strikethrough over the item `Alpha item one` with the newline that ends it",
          lambda d, f: [styled(d.para("Alpha item one")[0], d.para("Alpha item one")[2], {"strikethrough": True})],
          sure=False),
    ])]


ADDED = "added by the pilot: "
# The rows of PD-005's table as that record words them (`sent`, `on`, `read`, `decides`), and three the pilot adds.
ROWS: dict[int, dict] = {
    1: {"title": "a literal tick", "make": row_1,
        "sent": "`[x] ` as text at the start of an open box's item",
        "on": "TL-001, TL-003, a list of one-word items, one of two-word items", "read": "Export, `documents.get`",
        "decides": "What a literal tick exports as, and so whether R5 can read it back"},
    2: {"title": "strikethrough on a box's item", "make": row_2, "sent": "Strikethrough over a box's item",
        "on": "The same four", "read": "Export",
        "decides": "Whether a struck item exports as `- [x]` or can be read as one: a third value for `tick`"},
    3: {"title": "a new block by insertText", "make": row_3,
        "sent": "A new block by `insertText`, with one newline and with two", "on": "PA-001, LI-001, CB-001, HD-001",
        "read": "Export", "decides": "Which gives a block of its own"},
    4: {"title": "a footnote by requests", "make": row_4,
        "sent": "`createFootnote`, then its text; and the first batch alone", "on": "PA-001, FN-001", "read": "Export",
        "decides": "The footnote default, and what half of it leaves"},
    5: {"title": "an image by a request", "make": row_5, "sent": "`insertInlineImage`", "on": "PA-001, IM-001",
        "read": "Export", "decides": "The image default"},
    6: {"title": "ticks by the literal form and by a whole replace", "make": row_6,
        "sent": "By the literal form: a tick (`[x] ` put in), an untick of a literal tick (it is taken out), `[ ]` "
                "made `[-]` (`[-] ` put in), a ticked line moved (deleted and written again). By a whole replace: "
                "the same four, and an untick of a real tick, which has no literal form",
        "on": "TL-001, TL-003", "read": "Export, then a second sync's reads",
        "decides": "Whether the second sync is quiet and whether R2 can account for the read"},
    7: {"title": "a chain of edits on one unit", "make": row_7,
        "sent": "Edit A, a read, edit B on the same unit, a read", "on": "10 cases, 3 pairs of ordinary edits",
        "read": "Exports", "decides": "The carry on a real chain, run through the simulation"},
    8: {"title": "another edit before and after the pilot's own", "make": row_8,
        "sent": "An edit put between `documents.get` and the `batchUpdate`; and one put between the `batchUpdate` "
                "and the read after it",
        "on": "PA-001, TL-001", "read": "The status and the error; the read",
        "decides": "Whether a refused revision is read again and planned again, or exit 3; and R2's \"the state "
                   "stays\""},
    9: {"title": "the literal form of a code block, a rule and a quote", "make": row_9,
        "sent": "The literal form of a new code block, of a rule and of a quote", "on": "PA-001, CB-001",
        "read": "Export", "decides": "What each exports as and whether R5 reads it back as the file's unit"},
    10: {"title": "a unit moved", "make": row_10,
         "sent": "A unit moved in the Doc: deleted and put in again elsewhere, a paragraph and a list item",
         "on": "PA-001, LI-001, TL-001, FN-001", "read": "Export", "decides": "The move, which no recorded edit shows"},
    11: {"title": "text that needs an escape", "make": row_11,
         "sent": "Text put in the Doc that needs an escape in the file: `*a*`, `_b_`, `[x]`, a backtick",
         "on": "PA-001, EN-002", "read": "Export",
         "decides": "How the export escapes it, and that the carry writes it escaped"},
    12: {"title": "what a ticked item keeps and passes on", "make": row_12,
         "added": ADDED + "rows 1, 2 and 6 cannot say whether a request leaves a real tick as it is, and R6 writes "
                          "text inside ticked items and new items beside them",
         "sent": "The tabs form of `documents.get`; a newline at the end and at the start of a ticked item; its text "
                 "changed; `createParagraphBullets` on it",
         "on": "TL-001", "read": "Export, `documents.get`",
         "decides": "Whether any field shows a box's state, and what each request does to a real tick"},
    13: {"title": "a tick by requests, from a ticked item", "make": row_13,
         "added": ADDED + "the one way the request reference leaves open for a real tick with no whole replace: a "
                          "paragraph made out of a ticked one",
         "sent": "The open item's text written by a newline put into the ticked item, and the open item deleted",
         "on": "TL-001", "read": "Export", "decides": "Whether a real tick can be written by requests"},
    14: {"title": "a new box by createParagraphBullets", "make": row_14,
         "added": ADDED + "a new task item in the file needs a box in the Doc, and the table has no row for it",
         "sent": "`createParagraphBullets` with `BULLET_CHECKBOX`", "on": "LI-001", "read": "Export, `documents.get`",
         "decides": "Whether a new open box can be written by a request"},
}


def measurements(row: int) -> list[dict]:
    return ROWS[row]["make"]()


def row_path(row: int) -> Path:
    return PILOT_DIR / f"row-{row:02d}.json"


# ---- the ledger and the Docs alive, outside the repository

def _json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def docs_counted() -> dict:
    return _json(rt.pool_dir() / LEDGER, {"created": 0, "limit": DOCS_LIMIT, "by_row": {}})


def count_doc(row: int) -> None:
    """Count one Doc about to be created; at the limit none is created and the run stops. Counted before the call,
    so a Doc whose answer was lost is counted too."""
    with rt._locked(rt.pool_dir() / "ledger.lock"):
        ledger = docs_counted()
        if ledger["created"] >= DOCS_LIMIT:
            raise rt.Stop(f"{ledger['created']} Docs created for the pilot, the limit is {DOCS_LIMIT} "
                          f"({rt.pool_dir() / LEDGER}): no further Doc is created")
        ledger["created"] += 1
        ledger["by_row"][str(row)] = ledger["by_row"].get(str(row), 0) + 1
        rt.write_atomic(rt.pool_dir() / LEDGER, json.dumps(ledger, indent=1) + "\n")


def alive(change=None) -> dict:
    """The Docs this script created and has not trashed, id to name; `change` edits the list under the lock."""
    with rt._locked(rt.pool_dir() / "ledger.lock"):
        docs = _json(rt.pool_dir() / ALIVE, {})
        if change is not None:
            change(docs)
            rt.write_atomic(rt.pool_dir() / ALIVE, json.dumps(docs, indent=1) + "\n")
        return docs


class PilotLive(rt.Live):
    """The recorder's calls, with the pilot's own count of Docs and its own list of the Docs alive."""

    row = 0

    def create(self, name: str, markdown: str) -> dict:
        count_doc(self.row)
        made = self.call("files.create", lambda: self.d.create(name, markdown, None))
        self.created += 1
        self.made.append(made["doc_id"])
        alive(lambda docs: docs.__setitem__(made["doc_id"], name))
        return made

    def trash(self, doc_id: str) -> None:
        super().trash(doc_id)
        alive(lambda docs: docs.pop(doc_id, None))

    def tabs(self, doc_id: str) -> dict:
        return self.call("documents.get, the tabs form", lambda: self.d.get_doc(doc_id, comments=True))

    def named(self) -> list[str]:
        """The names of the Docs Drive lists under the pilot's name that are not in the trash."""
        q = "name contains 'md2gdoc roundtrip pilot' and trashed = false"
        got = self.call("files.list", lambda: self.d.api.files().list(
            q=q, fields="files(id,name)", pageSize=200, supportsAllDrives=True).execute())
        return sorted(f["name"] for f in got.get("files", []))


# ---- the fake of Google, for the dry run: it stands for no behaviour of Google's, only for the calls' shapes

class _Fake:
    class HttpError(Exception):
        def __init__(self, status: int, reason: str):
            super().__init__(f"<HttpError {status} \"{reason}\">")
            self.resp, self.reason = types.SimpleNamespace(status=status), reason


class FakeDrive:
    """Docs as lists of paragraphs. A request changes the text where it is one of text; every other request is
    taken and answered. A stale `requiredRevisionId` is refused, as is a text put in at an index outside the body."""

    def __init__(self):
        self.files: dict[str, dict] = {}

    @staticmethod
    def _import(markdown: str) -> list[dict]:
        paras = []
        for line in markdown.split("\n"):
            if not line.strip() or line.strip().startswith(("```", "| ---", "[^")):
                continue
            item = re.match(r"\s*(?:[-*+]|\d+[.)])\s+(?:\[([ xX-])\]\s+)?(.*)", line)
            if item:
                paras.append({"text": item.group(2), "bullet": True, "tick": (item.group(1) or "") in "xX"
                              and item.group(1) is not None, "style": "NORMAL_TEXT"})
            elif line.startswith("#"):
                paras.append({"text": line.lstrip("# "), "bullet": False, "tick": False, "style": "HEADING_2"})
            else:
                text = re.sub(r"\[\^\d+\]|\\(?=[\\*_#\[\]`])", "", line.strip())
                paras.append({"text": text, "bullet": False, "tick": False, "style": "NORMAL_TEXT"})
        return paras

    def _new(self, f: dict) -> None:
        f["rev"] += 1

    @staticmethod
    def _rev(f: dict) -> str:
        return f"FAKErevisionAAbb{f['rev']:012d}xyzXYZ0189"

    def create(self, name: str, markdown: str, folder) -> dict:
        doc_id = f"1FAKEdocAbCd{len(self.files):03d}" + "xYz9" * 7 + "Q"
        self.files[doc_id] = {"name": name, "paras": self._import(markdown), "rev": 1, "notes": {}, "extra": [],
                              "trashed": False}
        return {"doc_id": doc_id, "link": f"https://docs.google.com/document/d/{doc_id}/edit", "version": 1}

    def update(self, doc_id: str, markdown: str) -> int:
        f = self.files[doc_id]
        f["paras"], f["extra"] = self._import(markdown), []
        self._new(f)
        return f["rev"]

    def export(self, doc_id: str) -> str:
        f = self.files[doc_id]
        lines = []
        for p in f["paras"]:
            lead = ("- [x] " if p["tick"] else "- " if p.get("plain") else "- [ ] ") if p["bullet"] else \
                "## " if p["style"] != "NORMAL_TEXT" else ""
            lines.append(lead + ("~~" + p["text"] + "~~" if p.get("strike") else p["text"]))
        return "\n\n".join(lines + f["extra"] + [f"[^{n}]: {t}" for n, t in enumerate(f["notes"].values(), 1)])

    def _body(self, f: dict) -> dict:
        content, at = [{"endIndex": 1, "sectionBreak": {"sectionStyle": {}}}], 1
        for p in f["paras"]:
            end = at + len(p["text"]) + 1
            para = {"elements": [{"startIndex": at, "endIndex": end,
                                  "textRun": {"content": p["text"] + "\n", "textStyle": {}}}],
                    "paragraphStyle": {"namedStyleType": p["style"]}}
            if p["bullet"]:
                para["bullet"] = {"listId": "kix.fakelist0001", "textStyle": {}}
            content.append({"startIndex": at, "endIndex": end, "paragraph": para})
            at = end
        return {"content": content}

    def get_doc(self, doc_id: str, comments: bool = False) -> dict:
        f = self.files[doc_id]
        notes = {k: {"footnoteId": k, "content": [{"startIndex": 0, "endIndex": len(t) + 2, "paragraph": {
            "elements": [{"startIndex": 0, "endIndex": len(t) + 2, "textRun": {"content": " " + t + "\n"}}]}}]}
                 for k, t in f["notes"].items()}
        top = {"documentId": doc_id, "revisionId": self._rev(f), "title": f["name"]}
        if comments:
            return {**top, "tabs": [{"tabProperties": {"tabId": "t.0"}, "documentTab": {
                "body": self._body(f), "footnotes": notes}}]}
        return {**top, "body": self._body(f), "footnotes": notes, "lists": {"kix.fakelist0001": {}}}

    def batch_update(self, doc_id: str, requests: list[dict], revision_id: str | None = None) -> dict:
        f = self.files[doc_id]
        if revision_id and revision_id != self._rev(f):
            raise _Fake.HttpError(400, "the fake's refusal: the revision is not the Doc's")
        replies = []
        for req in requests:
            (kind, body), = req.items()
            reply: dict = {}
            flat = "".join(p["text"] + "\n" for p in f["paras"])
            if kind == "insertText" and "segmentId" in body["location"]:
                f["notes"][body["location"]["segmentId"]] += body["text"]
            elif kind == "insertText":
                at = body["location"]["index"] - 1
                if not 0 <= at < len(flat):
                    raise _Fake.HttpError(400, "the fake's refusal: the index is outside the body")
                self._retext(f, flat[:at] + body["text"] + flat[at:], at)
            elif kind == "deleteContentRange":
                a, b = body["range"]["startIndex"] - 1, body["range"]["endIndex"] - 1
                if b >= len(flat):
                    raise _Fake.HttpError(400, "the fake's refusal: the range holds the body's last newline")
                self._retext(f, flat[:a] + flat[b:], a)
            elif kind == "createFootnote":
                note = f"kix.fakenote{len(f['notes']):04d}"
                f["notes"][note] = ""
                reply = {"createFootnote": {"footnoteId": note}}
            elif kind == "insertInlineImage":
                f["extra"].append("![][image1]")
                reply = {"insertInlineImage": {"objectId": f"kix.fakeimage{len(f['extra']):04d}"}}
            else:
                at, n = body["range"]["startIndex"], 1
                for p in f["paras"]:
                    if n <= at < n + len(p["text"]) + 1:
                        if kind == "updateTextStyle":
                            p["strike"] = True
                        elif kind == "createParagraphBullets":
                            p["bullet"] = True
                        elif kind == "deleteParagraphBullets":
                            p["bullet"] = False
                        elif kind == "updateParagraphStyle":
                            p["style"] = body["paragraphStyle"]["namedStyleType"]
                    n += len(p["text"]) + 1
            replies.append(reply)
        self._new(f)
        return {"documentId": doc_id, "replies": replies, "writeControl": {"requiredRevisionId": self._rev(f)}}

    @staticmethod
    def _retext(f: dict, flat: str, at: int) -> None:
        """The paragraphs again from the text: one whose text stands keeps what it was, any other is as the
        paragraph the change was made in."""
        old = {p["text"]: p for p in f["paras"]}
        n, home = 0, f["paras"][-1]
        for p in f["paras"]:
            if n <= at < n + len(p["text"]) + 1:
                home = p
            n += len(p["text"]) + 1
        f["paras"] = [{**old.get(text, home), "text": text} for text in flat.split("\n")[:-1]]


class _FakeFiles:
    """Drive's own `files()`, as far as the pilot calls it: the trash, and the list by name."""

    def __init__(self, drive: FakeDrive):
        self.drive = drive

    def files(self):
        return self

    def update(self, fileId, body, **_):
        self.drive.files[fileId]["trashed"] = bool(body.get("trashed"))
        return types.SimpleNamespace(execute=lambda: {"id": fileId})

    def list(self, **_):
        left = [{"id": k, "name": f["name"]} for k, f in self.drive.files.items() if not f["trashed"]]
        return types.SimpleNamespace(execute=lambda: {"files": left})


class FakeLive(PilotLive):
    def __init__(self):
        self.d = FakeDrive()
        self.d.api = _FakeFiles(self.d)
        self.calls = collections.Counter()
        self.retries = self.created = 0
        self.last_export, self.last_tries, self.transients, self.made = {}, {"n": 1, "failed": []}, [], []
        self.on_create = lambda: None

    def _pace(self) -> None:
        pass

    def count(self, name: str, answered: bool = False, refused: bool = False) -> None:
        """Nothing: the fake's calls reach no Google, so none is counted in a ledger of calls."""


# ---- one measurement

def _is_http(e: Exception) -> bool:
    return type(e).__name__ == "HttpError"


def refusal(e: Exception, masker: rt.Masker) -> dict:
    """Google's refusal as received: the status, its message, and the error's whole text with the id masked."""
    reason = getattr(e, "reason", None)
    return {"status": getattr(getattr(e, "resp", None), "status", None),
            "message": masker.text(reason) if isinstance(reason, str) else None, "text": masker.text(str(e))}


def read_state(live: PilotLive, doc_id: str, masker: rt.Masker, what: str, **check) -> tuple[dict, dict]:
    """One state of the Doc: the export once it has settled, then `documents.get`, then one more export that must be
    the settled one, so the `documents.get` stands between two equal exports. Gives the unmasked read for the next
    step's plan, and the state as it is stored."""
    for n in range(1, ROUNDS + 1):
        export, how = live.settle(doc_id, what, **check)
        doc = live.get_doc(doc_id)
        if live.export(doc_id) == export:
            break
    else:
        raise rt.Unfinished(f"after {what} the export read after `documents.get` was never the settled one")
    moved = len(live.transients)
    live.transients.clear()
    stored = {"export": rt.T(masker.text(export)), "documents.get": rt.slim_doc(doc, masker),
              "_settle": how, "_reads_that_were_not_the_settled_one": moved, "_rounds": n}
    return {"doc": doc, "export": export}, stored


def send(live: PilotLive, doc_id: str, requests: list[dict], revision: str | None, entry: dict,
         masker: rt.Masker) -> str | None:
    """One batchUpdate as sent, with Google's reply or refusal as received; the revision id of the reply."""
    entry["requests"] = requests
    entry["write_control"] = "the requiredRevisionId of the documents.get before" if revision else "none"
    try:
        reply = live.batch_update(doc_id, requests, revision)
    except Exception as e:
        if not _is_http(e):
            raise
        entry["error"] = refusal(e, masker)
        entry["_tries"] = dict(live.last_tries)
        return None
    entry["_tries"] = dict(live.last_tries)
    if revision is None and live.last_tries["failed"]:
        raise rt.Unfinished("a batchUpdate with no revision guard was tried again, so it may be in the Doc twice")
    entry["reply"] = reply
    return reply.get("writeControl", {}).get("requiredRevisionId")


def run_step(live: PilotLive, doc_id: str, masker: rt.Masker, step: dict, state: dict, first: Doc) -> tuple[dict, dict]:
    entry: dict = {"step": step["name"], "what": step["what"], "kind": step["kind"]}
    kind, d = step["kind"], Doc(state["doc"])
    revision = state["doc"].get("revisionId")
    reply_revision, wrote = None, False
    try:
        if kind == "batch":
            reply_revision = send(live, doc_id, step["plan"](d, first), revision if step["revision"] else None,
                                  entry, masker)
            wrote = "reply" in entry
        elif kind == "stale":
            ours, theirs = step["plan"](d, first), step["theirs"](d, first)
            entry["between"] = {}
            send(live, doc_id, theirs, None, entry["between"], masker)
            reply_revision = send(live, doc_id, ours, revision, entry, masker)
            wrote = "reply" in entry["between"]
        elif kind == "overtaken":
            ours, theirs = step["plan"](d, first), step["theirs"](d, first)
            reply_revision = send(live, doc_id, ours, revision, entry, masker)
            entry["right_after"] = {}
            send(live, doc_id, theirs, None, entry["right_after"], masker)
            wrote = "reply" in entry
        elif kind == "update":
            entry["sent"] = {"files.update": rt.T(step["markdown"])}
            try:
                live.update(doc_id, step["markdown"])
                wrote = True
            except Exception as e:
                if not _is_http(e):
                    raise
                entry["error"] = refusal(e, masker)
        elif kind == "later":
            time.sleep(LATER)
            entry["waited_seconds"] = LATER
        elif kind == "tabs":
            entry["documents.get, the tabs form"] = rt.slim_doc(live.tabs(doc_id), masker)
        else:
            raise ValueError(f"no step kind {kind!r}")
    except NoPlace as e:
        entry["no_place"] = str(e)
        return masker.mask(entry), state
    check = {"differs_from": state["export"]} if wrote and step["sure"] else {}
    new, stored = read_state(live, doc_id, masker, f"the step {step['name']!r}", **check)
    after = new["doc"].get("revisionId")
    stored["revision_id"] = {"is_the_one_read_before_the_step": after == revision,
                             "is_the_one_in_the_reply": None if reply_revision is None else after == reply_revision}
    entry = masker.mask(entry)
    entry["after"] = stored
    return entry, new


def run_once(live: PilotLive, row: int, m: dict, run: str) -> dict:
    """One run of a measurement on a Doc of its own, which is trashed whatever happens."""
    masker = rt.Masker()
    made = live.create(DOC_NAME.format(row), m["markdown"])
    doc_id = made["doc_id"]
    masker.learn_doc(doc_id)
    try:
        state, stored = read_state(live, doc_id, masker, "files.create", present=SEEN)
        out = {"run": run, "_at": rt.now(), "route": "files.create", "before": stored, "steps": []}
        first = Doc(state["doc"])
        for step in m["steps"]:
            entry, state = run_step(live, doc_id, masker, step, state, first)
            out["steps"].append(entry)
        return out
    finally:
        live.trash(doc_id)


def measure(live: PilotLive, row: int, m: dict) -> dict:
    runs = [run_once(live, row, m, run) for run in RUNS]
    a, b = (rt.compared({k: v for k, v in r.items() if k != "run"}) for r in runs)
    differ = rt.differences(a, b)
    return {"case": m["case"], "input": rt.T(m["markdown"]), "input_from": m["source"],
            "planned": [{"step": s["name"], "what": s["what"], "kind": s["kind"]} for s in m["steps"]],
            "runs": runs, "agree": not differ, "differences": differ[:40]}


# ---- the files

def load_row(row: int) -> dict | None:
    path = row_path(row)
    return store.unpack(json.loads(path.read_text(encoding="utf-8")), share=True) if path.exists() else None


def new_row(row: int) -> dict:
    spec = ROWS[row]
    return {"format": FORMAT, "row": row, "title": spec["title"],
            "pd005": {k: spec[k] for k in ("sent", "on", "read", "decides")}, "added": spec.get("added"),
            "account": rt.ACCOUNT, "measurements": {}, "unfinished": {}}


def save_row(rec: dict) -> None:
    found = rt.leaks(rec)
    if found:
        raise rt.Unfinished(f"a mask missed an id, so nothing is written: {'; '.join(found[:5])}")
    PILOT_DIR.mkdir(parents=True, exist_ok=True)
    rt.write_atomic(row_path(rec["row"]), store.dump_record(rec))


def save_status(live: PilotLive | None, left: list[str] | None = None) -> None:
    ledger = docs_counted()
    status = _json(PILOT_DIR / STATUS_FILE, {})
    status.update({"format": FORMAT, "docs_created": ledger["created"], "docs_limit": DOCS_LIMIT,
                   "docs_by_row": dict(sorted(ledger["by_row"].items(), key=lambda kv: int(kv[0]))),
                   "docs_not_trashed_by_this_script": len(alive())})
    if left is not None:
        status["docs_left_by_name_at_the_end"] = left
        status["ended"] = rt.now()
    PILOT_DIR.mkdir(parents=True, exist_ok=True)
    rt.write_atomic(PILOT_DIR / STATUS_FILE, json.dumps(status, indent=1) + "\n")


def record(live: PilotLive, rows: list[int], only: list[str] | None, again: bool) -> int:
    """Each measurement of the rows that is not stored yet; the row's file is written after each."""
    failed = 0
    for row in rows:
        live.row = row
        rec = copy.deepcopy(load_row(row)) or new_row(row)
        for m in measurements(row):
            if only and not any(o in m["name"] for o in only):
                continue
            if m["name"] in rec["measurements"] and not again:
                continue
            if DOCS_LIMIT - docs_counted()["created"] < len(RUNS):
                raise rt.Stop(f"fewer than {len(RUNS)} Docs are left of the {DOCS_LIMIT}: no measurement is begun")
            t0 = time.time()
            try:
                rec["measurements"][m["name"]] = measure(live, row, m)
                rec["unfinished"].pop(m["name"], None)
                got = rec["measurements"][m["name"]]
                print(f"row {row}: {m['name']}: {'the two runs agree' if got['agree'] else 'THE TWO RUNS DIFFER'}, "
                      f"{time.time() - t0:.0f}s, {docs_counted()['created']} Docs so far", flush=True)
            except rt.Unfinished as e:
                failed += 1
                rec["unfinished"][m["name"]] = str(e)
                print(f"row {row}: {m['name']}: unfinished: {e}", flush=True)
            save_row(rec)
            save_status(live)
    return failed


def _stop(signum, frame):
    raise rt.Stop(f"signal {signum}")


def cmd_run(args) -> int:
    rt.one_recorder()
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, _stop)
    live = PilotLive()
    code = 0
    try:
        code = 1 if record(live, args.row or sorted(ROWS), args.only, args.again) else 0
    except rt.Stop as e:
        print(f"stopped: {e}", flush=True)
        code = rt.STOPPED
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        live.sweep(list(alive()))
        left = live.named()
        save_status(live, left)
        print(f"{docs_counted()['created']} Docs created of {DOCS_LIMIT}; left and not in the trash: "
              f"{', '.join(left) if left else 'none'}", flush=True)
    return code


def cmd_token(args) -> int:
    live = PilotLive()
    left = live.named()
    print(f"the token is good; Docs under the pilot's name that are not in the trash: {len(left)}")
    return 0


def cmd_leftover(args) -> int:
    live = PilotLive()
    if args.command == "sweep":
        print(f"trashed {live.sweep(list(alive()))} of the Docs this script created and had not trashed")
    left = live.named()
    print(f"{docs_counted()['created']} Docs created of {DOCS_LIMIT}; this script's list of Docs not trashed: "
          f"{len(alive())}; by name and not in the trash: {', '.join(left) if left else 'none'}")
    return 0


def cmd_status(args) -> int:
    for row in sorted(ROWS):
        rec = load_row(row)
        want = [m["name"] for m in measurements(row)]
        have = rec["measurements"] if rec else {}
        differ = [n for n in have if not have[n]["agree"]]
        print(f"row {row:2d} {ROWS[row]['title']}: {len([n for n in want if n in have])} of {len(want)} measured"
              + (f"; the two runs differ in: {', '.join(differ)}" if differ else "")
              + (f"; unfinished: {rec['unfinished']}" if rec and rec["unfinished"] else ""))
    return 0


def dry(folder: Path, rows: list[int] | None = None) -> dict:
    """Every code path against the fake, in a folder of its own with a config directory of its own: the rows'
    files, as the live run writes them. Nothing here says anything of Google."""
    global PILOT_DIR, LATER
    keep = (PILOT_DIR, LATER, rt.GAP, os.environ.get("MD2GDOC_CONFIG_DIR"))
    PILOT_DIR, LATER, rt.GAP = folder / "pilot", 0, 0
    os.environ["MD2GDOC_CONFIG_DIR"] = str(folder / "config")
    live = FakeLive()
    try:
        failed = record(live, rows or sorted(ROWS), None, False)
        live.sweep(list(alive()))
        save_status(live, live.named())
        return {"failed": failed, "rows": {row: load_row(row) for row in rows or sorted(ROWS)},
                "status": _json(PILOT_DIR / STATUS_FILE, {}), "alive": alive(), "left": live.named(),
                "created": docs_counted()["created"]}
    finally:
        PILOT_DIR, LATER, rt.GAP = keep[:3]
        if keep[3] is None:
            os.environ.pop("MD2GDOC_CONFIG_DIR", None)
        else:
            os.environ["MD2GDOC_CONFIG_DIR"] = keep[3]


def cmd_dry(args) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        got = dry(Path(tmp), args.row)
    for row, rec in got["rows"].items():
        for name, m in rec["measurements"].items():
            steps = m["runs"][0]["steps"]
            odd = [s["step"] for s in steps if "no_place" in s or "error" in s]
            print(f"row {row}: {name}: {len(steps)} steps, agree {m['agree']}" + (f", no place or refused: {odd}"
                                                                                   if odd else ""))
        if rec["unfinished"]:
            print(f"row {row}: unfinished: {rec['unfinished']}")
    print(f"dry run: {got['created']} Docs created by the fake, {len(got['alive'])} not trashed, "
          f"{got['failed']} measurements unfinished")
    return 1 if got["failed"] or got["alive"] or got["left"] else 0


# ---- reading the files: no call to Google below

def view(doc: dict) -> list[str]:
    """A stored `documents.get` as one line a paragraph: its named style where that is not NORMAL_TEXT, its bullet
    with the glyph the list gives its level and the bullet's own text style, and each run of text as a JSON string
    with the names of its styles before it. A table is one line a cell, a thing that is no text is named."""
    lists = doc.get("lists", {})
    out: list[str] = []

    def paragraph(p: dict, lead: str) -> None:
        style = p.get("paragraphStyle", {}).get("namedStyleType", "")
        line = lead + ("" if style == "NORMAL_TEXT" else style + " ")
        bullet = p.get("bullet")
        if bullet is not None:
            levels = lists.get(bullet.get("listId"), {}).get("listProperties", {}).get("nestingLevels", [])
            level = bullet.get("nestingLevel", 0)
            glyph = levels[level] if level < len(levels) else {}
            line += f"bullet({glyph.get('glyphSymbol') or glyph.get('glyphType')}"
            line += f", {json.dumps(bullet['textStyle'], sort_keys=True)}) " if bullet.get("textStyle") else ") "
        for e in p.get("elements", []):
            if "textRun" in e:
                run = e["textRun"]
                names = []
                for key, value in sorted((run.get("textStyle") or {}).items()):
                    if value is True:
                        names.append(key)
                    elif key == "weightedFontFamily":
                        names.append(value.get("fontFamily", key))
                    elif key == "link":
                        names.append("link")
                    elif value not in (False, {}, None):
                        names.append(key)
                line += ("{" + ",".join(names) + "}" if names else "") + json.dumps(run.get("content", ""))
            else:
                line += "<" + ",".join(k for k in e if k not in ("startIndex", "endIndex")) + ">"
        out.append(line)

    def walk(content: list, lead: str = "") -> None:
        for el in content:
            if "paragraph" in el:
                paragraph(el["paragraph"], lead)
            elif "table" in el:
                for r, row in enumerate(el["table"].get("tableRows", [])):
                    for c, cell in enumerate(row.get("tableCells", [])):
                        walk(cell.get("content", []), f"cell {r},{c}: ")

    walk(doc.get("body", {}).get("content", []))
    return out


def changed(before: list[str], after: list[str]) -> list[str]:
    """The lines that differ between two lists, each with `-` or `+` before it, in the order they stand."""
    out: list[str] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if tag != "equal":
            out += ["- " + line for line in before[i1:i2]] + ["+ " + line for line in after[j1:j2]]
    return out


def states(run: dict) -> list[tuple[dict | None, dict, dict]]:
    """Each step of a run that read the Doc, with the state before it and the state after it."""
    out, last = [], run["before"]
    for step in run["steps"]:
        if "after" in step:
            out.append((step, last, step["after"]))
            last = step["after"]
        else:
            out.append((step, last, last))
    return out


def export_of(rec: dict, name: str, step: str | None = None, run: int = 0) -> str:
    """The export a measurement's run holds after a step, or before the first one."""
    r = rec["measurements"][name]["runs"][run]
    if step is None:
        return r["before"]["export"]["text"]
    return next(s for s in r["steps"] if s["step"] == step)["after"]["export"]["text"]


def step_of(rec: dict, name: str, step: str, run: int = 0) -> dict:
    return next(s for s in rec["measurements"][name]["runs"][run]["steps"] if s["step"] == step)


def answer(step: dict) -> str:
    """What Google answered to a step's own write, in the README's words."""
    if "no_place" in step:
        return f"Not sent: {step['no_place']}."
    if step["kind"] in ("later", "tabs"):
        return ""
    if "error" in step:
        e = step["error"]
        return f"Refused: HTTP {e['status']}, `{e['message']}`"
    if step["kind"] == "update":
        return "Taken: `files.update` answered with no error."
    got = [json.dumps(r, sort_keys=True) for r in step.get("reply", {}).get("replies", []) if r]
    return "Applied" + (f", with the reply `{'; '.join(got)}`." if got else ".")


_SPAN = re.compile(r"``.+?``|`[^`]+`")


def fill(text: str, first: str = "", rest: str = "") -> str:
    """Prose wrapped at 120 characters, never inside a code span, whose spaces are kept as they are."""
    held = _SPAN.sub(lambda m: m.group().replace(" ", "\x00"), text)
    return textwrap.fill(" ".join(held.split()), 120, initial_indent=first, subsequent_indent=rest,
                         break_long_words=False, break_on_hyphens=False).replace("\x00", " ")


def block(lines: list[str], indent: str = "  ") -> str:
    return "\n".join([indent + "```text"] + [(indent + line).rstrip("\n") for line in lines] + [indent + "```"])


def step_lines(m: dict, with_doc: bool = True) -> list[str]:
    """One measurement as the README lists it: each step of the first run, what Google answered, and the lines of
    the export and of the Doc's paragraphs (`view`) that the step changed; then the second run where it differs."""
    out: list[str] = []
    for step, before, after in states(m["runs"][0]):
        said = answer(step)
        for key, label in (("between", "The other edit, sent first"), ("right_after", "The other edit, sent after")):
            if key in step:
                said += f" {label}: {answer({'kind': 'batch', **step[key]}).lower()}"
        out.append(fill(f"**{step['step']}**: {step['what']}. {said}", "- ", "  "))
        if "after" not in step:
            continue
        rev = after.get("revision_id", {})
        export = changed(before["export"]["text"].split("\n"), after["export"]["text"].split("\n"))
        doc = changed(view(before["documents.get"]), view(after["documents.get"]))
        notes = []
        if step["kind"] == "later":
            notes.append("the revision id is " + ("the one read before the wait" if rev.get(
                "is_the_one_read_before_the_step") else "another than before the wait"))
        elif rev.get("is_the_one_in_the_reply") is False:  # that it is the reply's is counted once, in row 8
            notes.append("the revision id read after it is not the one in the reply")
        if not export and not doc:
            notes.insert(0, "the export and the Doc's paragraphs are as before")
        elif not export:
            notes.insert(0, "the export is as before, byte for byte")
        if notes:
            text = "; ".join(notes) + "."
            out.append(fill(text[0].upper() + text[1:], "  ", "  "))
        if export:
            out += ["", "  The export:", "", block(export), ""]
        if doc and (with_doc or not export):
            out += ["" if not export else None, "  The Doc's paragraphs:", "", block(doc), ""]
    return [line for line in out if line is not None]


NOT_MEASURED = (
    "A tick, an untick or a keystroke made by a person in the editor: no hand step was asked for. So what a box "
    "made by `createParagraphBullets` exports as once a person ticks it is not known.",
    "Whether the carry of R5 reads the literal forms of rows 1, 6 and 9 back as the file's units: the pilot holds "
    "their exports, and only row 7 was run through the simulation.",
    "A second sync by md2gdoc itself: no writer exists yet. What stands for it is a read after a wait.",
    "Row 8 with a person as the other writer, and with `targetRevisionId` in place of `requiredRevisionId`.",
    "A newline put in after a code block's closing mark; a new item in a numbered list; a table (`insertTable`, "
    "`insertTableRow`), which PD-005's table of the pilot has no row for.",
    "A Workspace account, and another day: every measurement is of one personal account on 2026-12-07.",
)
DOC_ROWS = (2, 3, 4, 5, 12, 13, 14)  # the rows whose answer is in the Doc's styles, bullets and objects too


def detail(rec: dict) -> list[str]:
    out: list[str] = []
    with_doc = rec["row"] in DOC_ROWS
    for name, m in rec["measurements"].items():
        agree = "the two runs agree byte for byte" if m["agree"] else \
            f"THE TWO RUNS DIFFER, in {len(m['differences'])} places, the first `{m['differences'][0][:90]}`"
        source = m["input_from"].replace("cases.py", "[cases.py](../cases.py)").replace(
            "pilot.py", "[pilot.py](../pilot.py)")
        out += ["", fill(f"**{name}** (input from {source}"
                         f"; {agree}):"), ""]
        out += step_lines(m, with_doc)
    for name, why in rec["unfinished"].items():
        if name not in rec["measurements"]:
            out += ["", fill(f"**{name}**: not measured: {why}.")]
    return out


INTRO = """
# The write-side pilot recording

What Google Docs answered to the requests that the table "the pilot" of
[PD-005](../../../chadkit/decisions/PD-005-one-reader-paired-texts.md) lists, sent live by [pilot.py](../pilot.py)
for PT-066, step 3 of the plan in [chadkit/work/PT-066.md](../../../chadkit/work/PT-066.md). It holds what was
observed, never what should happen. A sentence that opens "the measurement shows" is a reading of the files in this
folder and decides nothing: the rules of PD-005 it touches are the maintainer's to write again.

## How it was made

- **A measurement** is one new Doc made by `files.create` from the exact markdown of a case of
  [cases.py](../cases.py), `documents.get` and the export before, then a chain of steps. A step is one write (a
  `batchUpdate`, or `files.update` for a whole replace) and the read after it. Two task lists are the pilot's own,
  because rows 1 and 2 ask for a list of one-word items and one of two-word items and [cases.py](../cases.py) holds
  neither: `- [ ] Alpha`, `- [x] Beta`, `- [ ] Gamma`, and the same with ` task` after each word, between the two
  paragraphs every case has.
- **Twice.** Each measurement is made on two Docs, runs A and B, and the two are compared byte for byte once the ids
  are masked. Both are stored with `agree` and, where they differ, `differences`.
- **The read after a write** is the export read every two seconds until two reads agree and differ from the export
  before the write, where the write is text that must change it; otherwise until three reads agree, which proves
  nothing about the write being in them. Then `documents.get`, then one more export, which must be the settled one.
  A step named `later` writes nothing, waits {later} seconds and reads again, as a second sync would.
- **Every `batchUpdate`** carries the `requiredRevisionId` of the `documents.get` before it, but the edits of row 8
  that stand for another writer.
- **The files.** One file a row, `row-NN.json`, in the packed form of [store.py](../store.py), a value held more
  than once kept once under `store`: the row as PD-005 words it, each measurement's input, and for each run the
  requests as sent, Google's reply or refusal as received (`error`: `status`, `message`, `text`), the export and
  the `documents.get` after each step. Masked as the round-trip record is: no document id, revision id, name or
  address; the `documents.get` without its title, document style and named styles.
  [\\_status.json](_status.json) holds the count of Docs. The ids of the Docs were kept outside the repository, in
  md2gdoc's config directory, with the count that stops the run at {limit}.
- **The account** is a personal Google account, the only kind tried, on one day, 2026-12-07.
- **The checks.** [tests/test_pilot.py](../../test_pilot.py) holds, with no network: every file parses and is whole;
  `agree` and `differences` computed again; no id or address in the folder; the inputs are the bytes of
  [cases.py](../cases.py); and this file written again from the row files by the `readme` command of
  [pilot.py](../pilot.py), so every number and every quoted string below is computed, and a sentence the files do
  not bear fails the run. It also runs the recorder against a fake of Google, which shows that the code runs and
  trashes what it creates and shows nothing of Google.

## How to read a row

Under each row: what PD-005 asks, what the measurement shows, then every step of run A with Google's answer and the
lines the step changed, `-` before a line as it was and `+` before it as it is. "The export" is the
`text/markdown` export, its trailing spaces kept. "The Doc's paragraphs" is the `documents.get` as one line a
paragraph: the named style where it is not `NORMAL_TEXT`, `bullet(...)` with the glyph the list gives that level
and the bullet's own text style, then each run of text as a JSON string with the names of its styles in braces
before it. It is shown where the export is unchanged and in the rows whose answer lies in styles, bullets or
objects. Run B is shown only where it differs.
"""


# ---- what the measurements show: each sentence is computed from the row's file, and one the file does not bear
# raises, so the README cannot say what was not measured

def bear(holds, sentence: str) -> None:
    if not holds:
        raise AssertionError(f"the pilot's files do not bear the sentence: {sentence}")


def delta(rec: dict, name: str, step: str, run: int = 0) -> tuple[list[str], list[str]]:
    """The lines of the export and of the Doc's paragraphs that a step changed."""
    for s, before, after in states(rec["measurements"][name]["runs"][run]):
        if s["step"] == step:
            return (changed(before["export"]["text"].split("\n"), after["export"]["text"].split("\n")),
                    changed(view(before["documents.get"]), view(after["documents.get"])))
    raise KeyError(step)


def agreed(rec: dict, *names: str) -> None:
    for name in names or rec["measurements"]:
        bear(rec["measurements"][name]["agree"], f"the two runs of {name} agree")


def applied(rec: dict, name: str, *steps: str) -> None:
    for run in (0, 1):
        for step in steps or [s["step"] for s in rec["measurements"][name]["runs"][run]["steps"]]:
            s = step_of(rec, name, step, run)
            bear("error" not in s and "no_place" not in s, f"{name}, {step}: applied")


def code(line: str) -> str:
    """A line of an export as a code span, its trailing spaces left out and counted in words."""
    bare = line.rstrip(" ")
    ticks = "``" if "`" in bare else "`"
    pad = " " if bare.startswith("`") or bare.endswith("`") else ""
    return f"{ticks}{pad}{bare}{pad}{ticks}"


def box_line(export: str, text: str) -> str:
    """The one line of an export that ends with the text, trailing spaces aside."""
    found = [line for line in export.split("\n") if line.rstrip(" ").endswith(text)]
    bear(len(found) == 1, f"one line of the export ends with {text!r}")
    return found[0]


def f_1(rec: dict) -> list[str]:
    agreed(rec)
    lines = []
    for key, spec in LISTS.items():
        name = f"{key} literal tick"
        applied(rec, name)
        old = box_line(export_of(rec, name), spec["open"])
        new = old.replace("- [ ] ", "- [ ] \\[x\\] ", 1)
        bear(old.startswith("- [ ] ") and delta(rec, name, "tick")[0] == ["- " + old, "+ " + new], f"{name}: the line")
        later_ = step_of(rec, name, "later")["after"]
        bear(later_["export"]["text"] == export_of(rec, name, "tick")
             and later_["revision_id"]["is_the_one_read_before_the_step"], f"{name}: the later read")
        run = rec["measurements"][name]["runs"][0]
        bear(export_of(rec, name, "untick") == export_of(rec, name) and not rt.differences(
            run["before"]["documents.get"], step_of(rec, name, "untick")["after"]["documents.get"]), f"{name}: untick")
        lines.append(f"{code(new)} ({key})")
    return [
        f"In each of the {len(LISTS)} lists, in both runs, the request was applied and the export gives the item as "
        f"an open box followed by the text with its two brackets escaped: {', '.join(lines)}. The export never says "
        "`- [x]` for it, and the Doc holds the four characters as text of the item behind a box that is open.",
        f"The read {LATER} seconds later is the same export byte for byte, with the revision id unchanged. With "
        "the four characters taken out again, the export and the masked `documents.get` are those of before the "
        "tick, byte for byte.",
        "For R5 and the task-list outcome: this is the form PD-005 names as the bad case under \"The task list "
        "under the default\" (`- [ ] \\[x\\] text`). The export of a literal tick is an open box and three more "
        "characters of text, escaped, and nothing in it tells a literal tick from a person who typed `[x] ` into "
        "the item.",
    ]


def f_2(rec: dict) -> list[str]:
    agreed(rec)
    opens, ticked = [], []
    for key, spec in LISTS.items():
        name = f"{key} strikethrough"
        applied(rec, name)
        old = box_line(export_of(rec, name), spec["open"])
        new = old.replace(spec["open"], f"~~{spec['open']}~~")
        export, doc = delta(rec, name, "strike the text")
        bear(export == ["- " + old, "+ " + new] and len(doc) == 2 and '{"strikethrough": true}' in doc[1]
             and "{strikethrough}" in doc[1] and doc[1].endswith('\\n"'), f"{name}: the struck open item")
        bear(delta(rec, name, "strike the newline too") == ([], []), f"{name}: the newline")
        was = box_line(export_of(rec, name, "strike the newline too"), spec["ticked"])
        now = was.replace(spec["ticked"], f"~~{spec['ticked']}~~")
        bear(was.startswith(("- [x] ", "- [X] ")) and delta(rec, name, "strike the ticked item")[0]
             == ["- " + was, "+ " + now], f"{name}: the struck ticked item")
        opens.append(f"{code(new)} ({key})")
        ticked.append(f"{code(now)} ({key})")
    return [
        f"In each of the {len(LISTS)} lists, in both runs, a struck open item does not export as `- [x]`. It "
        f"exports as an open box with `~~` around its text: {', '.join(opens)}. A struck ticked item keeps its "
        f"tick: {', '.join(ticked)}.",
        "Sent over the item's text with the newline left out, the strikethrough is in the Doc on the whole run of "
        "text, its newline included, and on the bullet's own text style (`{\"strikethrough\": true}`); sending it "
        "again with the newline changed nothing, in the export or in `documents.get`.",
        "For the third value of `tick`: a struck open item can be told from an open one and from a ticked one in "
        "the export, with the item's words unchanged. Row 12 shows what stands against reading it as a tick: a "
        "really ticked item can export as `- [x] ~~text~~` while `documents.get` holds no strikethrough on it.",
    ]


def _bullet_paragraphs(doc: dict) -> list[dict]:
    body = doc["tabs"][0]["documentTab"]["body"] if "tabs" in doc else doc["body"]
    return [el["paragraph"] for el in body["content"] if "paragraph" in el and "bullet" in el["paragraph"]]


def _but_text(p: dict) -> str:
    """A paragraph with its text and its indexes taken out."""
    def strip(node):
        if isinstance(node, dict):
            return {k: strip(v) for k, v in node.items() if k not in ("startIndex", "endIndex", "content")}
        return [strip(v) for v in node] if isinstance(node, list) else node
    return json.dumps(strip(p), sort_keys=True)


def f_12(rec: dict) -> list[str]:
    agreed(rec)
    a, b = "TL-001 after a ticked item", "TL-001 before a ticked item"
    applied(rec, a)
    applied(rec, b)
    run = rec["measurements"][a]["runs"][0]
    forms = (run["before"]["documents.get"], step_of(rec, a, "the tabs form")["documents.get, the tabs form"])
    for doc in forms:
        items = _bullet_paragraphs(doc)
        bear(len(items) == 3 and len({_but_text(p) for p in items}) == 1, "the three items differ in text alone")
    bullet = json.dumps(_bullet_paragraphs(forms[0])[1]["bullet"])
    after, before = delta(rec, a, "a new item after it")[0], delta(rec, b, "a new item before it")[0]
    bear(after == ["+ - [ ] QQAFTER  "] and before == ["+ - [ ] QQBEFORE  "], "the new items are open")
    word, whole = delta(rec, a, "a word changed in it")[0], delta(rec, a, "all its text changed")[0]
    bear(word[1] == "+ - [x] QQBETA task two  " and whole[1] == "+ - [x] QQWHOLE new text  ", "the tick stays")
    made = delta(rec, b, "createParagraphBullets on it")
    states_ = states(rec["measurements"][b]["runs"][0])
    same_doc = not rt.differences(states_[1][1]["documents.get"], states_[1][2]["documents.get"])
    bear(made == (["- - [x] Beta task two  ", "+ - [x] ~~Beta task two~~  "], []) and same_doc,
         "createParagraphBullets on a ticked item")
    again = delta(rec, b, "its bullet taken off and made again")
    bear(again[0] == ["- - [x] ~~Beta task two~~  ", "+ - [ ] Beta task two  "] and len(again[1]) == 2
         and '{"underline": false}' in again[1][1], "the bullet taken off and made again")
    bear(len({p["bullet"]["listId"] for p in _bullet_paragraphs(states_[2][2]["documents.get"])}) == 1,
         "the item is in the list it was in")
    unticks = []
    for key in ("TL-003", "one-word"):
        name = f"{key} untick by requests"
        applied(rec, name)
        got = delta(rec, name, "its bullet taken off and made again")[0]
        text = LISTS[key]["ticked"]
        bear(len(got) == 2 and got[0].rstrip() in (f"- - [x] {text}", f"- - [X] {text}")
             and got[1].rstrip() == f"+ - [ ] {text}", f"{name}: the box is open")
        bear(delta(rec, name, "later") == ([], []), f"{name}: the later read")
        doc = step_of(rec, name, "its bullet taken off and made again")["after"]["documents.get"]
        ids = [p["bullet"]["listId"] for p in _bullet_paragraphs(doc)]
        mine = next(p["bullet"]["listId"] for p in _bullet_paragraphs(doc)
                    if p["elements"][0]["textRun"]["content"] == text + "\n")
        bear(len(set(ids)) == 2 and ids.count(mine) == 1, f"{name}: the item is alone in a second list")
        lines = [line.rstrip(" ") for line in export_of(rec, name, "later").split("\n") if line.startswith("- ")]
        bear(len(lines) == len(ids) and "\n\n- " not in export_of(rec, name, "later").split("\n\n", 1)[1],
             f"{name}: the export gives one list")
        unticks.append(f"{code(got[0][2:])} became {code(got[1][2:])} ({key})")
    return [
        "No field shows a box's state. In `documents.get` as md2gdoc asks for it and in its tabs form "
        "(`includeTabsContent`), the ticked item and the two open ones of TL-001 are the same in every field but "
        f"their text and their indexes: each has the bullet `{bullet}`, and the list's glyph type is "
        "`GLYPH_TYPE_UNSPECIFIED`. The tabs form holds `body` and `lists` and nothing more for the tab.",
        "A real tick stays through a text change: a word changed in the ticked item exports as `- [x] QQBETA task "
        "two`, and its whole text deleted and written again as `- [x] QQWHOLE new text`. A new item made by a "
        "newline is an open box whichever side of the ticked item it is put: `- [ ] QQAFTER` after it, "
        "`- [ ] QQBEFORE` before it, and the ticked item stays ticked.",
        "`createParagraphBullets` with `BULLET_CHECKBOX` over a ticked item leaves it ticked and leaves "
        "`documents.get` the same in every field, and the export then gives the item struck: `- [x] ~~Beta task "
        "two~~`, where it was `- [x] Beta task two`. So the export can show a strikethrough that `documents.get` "
        "does not hold.",
        "**An untick can be written by requests.** `deleteParagraphBullets` and then `createParagraphBullets` with "
        "`BULLET_CHECKBOX` over a ticked item, in one batch, leave it an open box at its place: `- [ ] Beta "
        f"task two` (TL-001, after the step above), {', '.join(unticks)}. The bullet's own text style gains "
        f"`{{\"underline\": false}}`; the read {LATER} seconds later is the same.",
        "What it does to the list: the export gives the items as one list, as before. In `documents.get` the "
        "unticked item is alone in a list of its own, a second list id, where the pair was sent on a Doc as "
        "imported (TL-003, the one-word list); it stayed in the list it was in where `createParagraphBullets` "
        "alone had been sent over it first (TL-001).",
    ]


def f_13(rec: dict) -> list[str]:
    agreed(rec)
    a, b = "TL-001 written after the ticked item", "TL-001 written before the ticked item"
    applied(rec, a)
    applied(rec, b)
    lines = export_of(rec, a, "tick by requests").split("\n")
    bear(lines[2:5] == ["- [x] Beta task two  ", "- [ ] Alpha task one  ", "- [ ] Gamma task three"], "written after")
    bear(delta(rec, b, "tick by requests") == ([], []), "written before")
    return [
        "No request of the pilot made a tick. The open item's text written into the ticked item's paragraph by a "
        "newline is an open box on either side of it: written after it the list exports as `- [x] Beta task two`, "
        "`- [ ] Alpha task one`, `- [ ] Gamma task three`; written before it, the export and the Doc's paragraphs "
        "are those of before the step, so the tick stayed with `Beta task two`.",
        "With rows 12 and 14 this is every candidate the request reference offers (read 2026-12-07; it has "
        "`createParagraphBullets` with the preset `BULLET_CHECKBOX` and no word of a checked state): text, a text "
        "style, a paragraph out of a ticked one, a bullet made or made again. A box can be opened by requests "
        "and not ticked; a tick in the Doc comes from `files.create`, `files.update` or a person.",
    ]


def f_14(rec: dict) -> list[str]:
    agreed(rec)
    a, b = "LI-001 a box by createParagraphBullets", "LI-001 strikethrough in a list made by createParagraphBullets"
    applied(rec, a)
    applied(rec, b)
    item = delta(rec, a, "on a bullet item")[0]
    bear(item == ["- - Alpha item one  ", "- - Beta item two  ", "- - Gamma item three", "+ - [ ] Alpha item one  ",
                  "+ - [ ] Beta item two  ", "+ - [ ] Gamma item three"], "the three items became boxes")
    para = delta(rec, a, "on a paragraph")
    bear(para[0] == ["- Para after the block.", "+ - [ ] Para after the block."], "the paragraph became a box")
    struck = delta(rec, b, "strike an item")[0]
    bear(len(struck) == 2, "the struck item of the made list")
    return [
        "A new open box can be written by a request: `createParagraphBullets` with `BULLET_CHECKBOX` over a "
        "paragraph exports it as `- [ ] Para after the block.`. Sent over one item of a bullet list it made boxes "
        "of all three items of that list, not of the one in its range: `- [ ] Alpha item one`, `- [ ] Beta item "
        "two`, `- [ ] Gamma item three`.",
        f"An item struck in a list made that way exports as {code(struck[1][2:])}: an open box, as in row 2.",
    ]


def has(rec: dict, name: str, step: str | None, *fragments: str) -> None:
    """Each fragment is in the export after the step, in both runs."""
    for run in (0, 1):
        for fragment in fragments:
            bear(fragment in export_of(rec, name, step, run), f"{name}, {step}: the export holds {fragment!r}")


def f_3(rec: dict) -> list[str]:
    agreed(rec)
    for name in rec["measurements"]:
        applied(rec, name)
    plain = "make it a plain paragraph"
    has(rec, "PA-001 one newline", "insert", "\n\nAlpha line one beta line two  \nQQNEW para.\n\nPara after")
    has(rec, "PA-001 two newlines", "insert", "\n\nAlpha line one beta line two\n\nQQNEW para.\n\nPara after")
    has(rec, "LI-001 one newline", "insert", "- Gamma item three  \n- QQNEW para.\n\nPara after")
    has(rec, "LI-001 two newlines", "insert", "- Gamma item three  \n-   \n- QQNEW para.\n\nPara after")
    has(rec, "CB-001 one newline", "insert", "gamma = 3\nQQNEW para.\n```\n")
    has(rec, "CB-001 two newlines", "insert", "gamma = 3\n\nQQNEW para.\n```\n")
    has(rec, "HD-001 one newline", "insert", "## **Alpha heading here**\n\n## **QQNEW para.**\n\nPara after")
    has(rec, "HD-001 two newlines", "insert", "## **Alpha heading here**\n\n## \n\n## **QQNEW para.**\n\nPara after")
    has(rec, "LI-001 one newline", plain, "- Gamma item three\n\nQQNEW para.\n\nPara after")
    has(rec, "LI-001 two newlines", plain, "- Gamma item three  \n- \n\nQQNEW para.\n\nPara after")
    has(rec, "HD-001 one newline", plain, "## **Alpha heading here**\n\nQQNEW para.  \nPara after the block.")
    has(rec, "HD-001 two newlines", plain, "## \n\nQQNEW para.  \nPara after the block.")
    for name in ("PA-001 one newline", "PA-001 two newlines", "CB-001 one newline", "CB-001 two newlines"):
        bear(delta(rec, name, plain)[0] == [], f"{name}: made plain, the export is as before")
    for name in ("CB-001 one newline", "CB-001 two newlines"):
        doc = delta(rec, name, plain)[1]
        bear(doc == ['- {fontSize,foregroundColor,Roboto Mono}"QQNEW para.\\n"', '+ "QQNEW para.\\n"'],
             f"{name}: the Doc")
        lines = view(step_of(rec, name, plain)["after"]["documents.get"])
        at = lines.index('"QQNEW para.\\n"')
        bear(MARK in json.loads('"' + lines[at + 1].split('"')[1] + '"'), f"{name}: the closing mark follows the line")
    return [
        "A newline put in by `insertText` at the end of a paragraph makes a paragraph of the kind it is put into, in "
        "every case: after a paragraph a paragraph, in a list an item (`- QQNEW para.`), after a heading a heading "
        "(`## **QQNEW para.**`), and at the end of a code block's last line a code line inside the fence, since the "
        "block's closing mark U+E907 stands in a paragraph of its own after that line.",
        "**After a paragraph, one newline does not give a block of its own.** The export gives the new paragraph "
        "as a second line of the block before it, behind a hard break of two spaces: `Alpha line one beta line "
        "two  ` and under it `QQNEW para.`, with no empty line between. Two newlines give a block of its own, an "
        "empty paragraph standing between the two in the Doc, as Google's own import puts one between any two "
        "blocks. The hard break is how the export writes any two plain paragraphs that stand side by side: it also "
        "joined `QQNEW para.  ` to `Para after the block.` once the new heading was made plain (HD-001).",
        "Two newlines leave the empty paragraph behind as a thing of its kind: in a list an empty item (`-   `, and "
        "`- ` once the new item was made plain), after a heading an empty heading (`## `), in a code block an "
        "empty code line.",
        "Made plain by `updateParagraphStyle` with `NORMAL_TEXT`, and by `deleteParagraphBullets` in the list, the "
        "new item and the new heading become paragraphs. The line put into the code block does not leave it: the "
        "Doc then shows `QQNEW para.` without the code's font and the export is unchanged, the line still inside "
        "the fence. Not measured: a newline put in after a block's closing mark.",
    ]


def f_4(rec: dict) -> list[str]:
    agreed(rec)
    a, b = "PA-001 footnote", "FN-001 footnote"
    applied(rec, a)
    applied(rec, b)
    reply = step_of(rec, a, "createFootnote")["reply"]["replies"]
    bear(list(reply[0]) == ["createFootnote"] and list(reply[0]["createFootnote"]) == ["footnoteId"], "the reply")
    bear(export_of(rec, a, "createFootnote").endswith("Alpha line one beta line two[^1]\n\nPara after the block."
                                                       "\n\n[^1]:  "), f"{a}: the first batch alone")
    bear(export_of(rec, a, "its text").endswith("\n\n[^1]:  QQNOTE footnote text."), f"{a}: with its text")
    bear(export_of(rec, b, "createFootnote").endswith("Para after the block[^2].\n\n[^1]: The beta footnote text."
                                                       "\n\n[^2]:  "), f"{b}: the first batch alone")
    bear(export_of(rec, b, "its text").endswith("\n\n[^2]:  QQNOTE footnote text."), f"{b}: with its text")
    return [
        "`createFootnote` was applied in both cases and its reply holds the new footnote's id "
        "(`{\"createFootnote\": {\"footnoteId\": ...}}`), which the second batch needs: the text goes in by "
        "`insertText` with that id as `segmentId`.",
        "The first batch alone leaves a mark and an empty footnote: the export holds `[^1]` at the place and ends "
        "with the line `[^1]:` followed by two spaces (PA-001). With the text put in the line is `[^1]:  QQNOTE "
        "footnote text.`, two spaces after the colon, where a footnote that came in by `files.create` exports "
        "with one (`[^1]: The beta footnote text.`): the footnote Google makes opens with a space of its own.",
        "In a Doc that has a footnote, the new one is numbered by its place (`[^2]` in FN-001) and the first one's "
        "line is unchanged.",
    ]


def f_5(rec: dict) -> list[str]:
    agreed(rec)
    a, b = "PA-001 image", "IM-001 image"
    applied(rec, a)
    applied(rec, b)
    reply = step_of(rec, a, "insertInlineImage")["reply"]["replies"]
    bear(list(reply[0]["insertInlineImage"]) == ["objectId"], "the reply")
    one = export_of(rec, a, "insertInlineImage").split("\n")
    bear(one[-3] == "Para after the block.![][image1]" and one[-1].startswith("[image1]: <data:image/png;base64,"),
         f"{a}: the export")
    two = export_of(rec, b, "insertInlineImage").split("\n")
    bear("![alpha image][image1]" in two and "Para after the block.![][image2]" in two
         and two[-1].replace("image2", "image1") == two[-3], f"{b}: the export")
    return [
        f"`insertInlineImage` with the public address `{IMAGE}` was applied in both cases; the reply holds the "
        "new object's id.",
        "The export gives the image with no alt text, as a reference whose address is the image's bytes: "
        "`Para after the block.![][image1]` and at the end a line that opens `[image1]: <data:image/png;base64,`. "
        "In IM-001, whose own image came in by `files.create` and exports as `![alpha image][image1]`, the new one "
        "is `![][image2]`, and the two address lines hold the same bytes. So an image written by the request "
        "comes back as an image and its address does not: the file's address is a file-only part, as PD-005 has "
        "it for an imported image. The request has no field for the alt text.",
    ]


def f_6(rec: dict) -> list[str]:
    agreed(rec)
    out_literal, out_moved, spaces = [], [], []
    for case in ("TL-001", "TL-003"):
        name = f"{case} literal form"
        applied(rec, name)
        got = delta(rec, name, "resolve")[0]
        bear(len(got) == 2 and got[1] == got[0].replace("- - [ ] ", "+ - [ ] \\[-\\] ", 1), f"{name}: resolve")
        out_literal.append(f"{code(got[1][2:])} ({case})")
        moved = delta(rec, name, "move a ticked line")[0]
        ticked = LISTS[case]["ticked"]
        bear(len(moved) == 4 and moved[0].rstrip() == f"- - [x] {ticked}" and moved[3] == f"+ - [ ] \\[x\\] {ticked}"
             and moved[2] == "+" + moved[1][1:] + "  ", f"{name}: the moved line")
        out_moved.append(f"{code(moved[3][2:])} ({case})")
        spaces.append(code(moved[1][2:]))
        for step in ("later", "later again"):
            bear(delta(rec, name, step) == ([], []) and step_of(rec, name, step)["after"]["revision_id"][
                "is_the_one_read_before_the_step"], f"{name}: {step}")
    replaced = []
    for case in ("TL-001", "TL-003"):
        name = f"{case} whole replace"
        applied(rec, name)
        run = rec["measurements"][name]["runs"][0]
        bear(export_of(rec, name, "untick the literal") == export_of(rec, name), f"{name}: the literal is gone")
        differ = rt.differences(run["before"]["documents.get"],
                                step_of(rec, name, "untick the literal")["after"]["documents.get"])
        bear(differ and all("listId" in d or d.startswith("/lists/LIST_") for d in differ), f"{name}: the list's id")
        bear(delta(rec, name, "later") == ([], []), f"{name}: later")
        for step in ("tick", "resolve", "move", "untick"):
            sent = step_of(rec, name, step)["sent"]["files.update"]["text"]
            want = [re.sub(r"^- \[[-]\]", "- [ ]", line).replace("[X]", "[x]") for line in sent.split("\n")
                    if line.startswith("- ")]
            got = [line.rstrip(" ") for line in export_of(rec, name, step).split("\n") if line.startswith("- ")]
            bear(got == want, f"{name}, {step}: the export's items are the file's, `[-]` as `[ ]`")
        replaced.append(case)
    tick = delta(rec, "TL-001 whole replace", "tick")[0]
    untick = delta(rec, "TL-001 whole replace", "untick")[0]
    bear(tick == ["- - [ ] Alpha task one  ", "+ - [x] Alpha task one  "]
         and untick == ["- - [x] Beta task two", "+ - [ ] Beta task two"]
         and delta(rec, "TL-001 whole replace", "resolve") == ([], []), "TL-001: the whole replace")
    return [
        f"**By the literal form.** `[-] ` put in as text exports like a literal tick, an open box and escaped text: "
        f"{', '.join(out_literal)}. A ticked line moved, deleted and written again with `[x] ` as text, is at its "
        f"new place an open box with the escaped text, {', '.join(out_moved)}: the real tick it had is gone from "
        "the Doc. The tick and the untick of a literal tick are row 1.",
        "The read after such a write differs from the read before in more than the written item where an item "
        f"becomes or stops being the list's last: {' and '.join(spaces)} each gained two spaces at the end when "
        "another item was written after it, since in these exports every item but a list's last ends with two "
        "spaces. The item's reading is the same; its bytes are not.",
        f"Each read {LATER} seconds after a literal write is the same export byte for byte with the same revision "
        "id: as far as the Doc goes, a second sync reads what the first left.",
        f"**By a whole replace** (`files.update` with the changed file; {' and '.join(replaced)}). Every one was "
        "taken, and after each the export's items are the file's lines, with `[-]` and `[ ]` both as `[ ]`: a "
        "tick gives `- [x] Alpha task one`, the untick of a real tick `- [ ] Beta task two`, a moved ticked line "
        "keeps its tick at the new place, and `[ ]` made `[-]` leaves the export and the Doc's paragraphs as they "
        "were. A literal tick in the Doc is gone after a whole replace from the file in which that box is open: "
        "the export is the first import's byte for byte, and the masked `documents.get` differs from it only in "
        f"the list having a new id. The read {LATER} seconds after the last replace is unchanged.",
        "For R2: after a whole replace the export's items were the file's in every step, and for the unchanged "
        "file the whole export was the first import's; after a literal write the read differs from the one before "
        "in the written item, and in the two spaces above.",
    ]


def f_8(rec: dict, recs: dict) -> list[str]:
    agreed(rec)
    for case, unit in (("PA-001", "Alpha line one"), ("TL-001", "Alpha task one")):
        name = f"{case} another edit"
        stale = step_of(rec, name, "an edit before the pilot's")
        bear("reply" in stale["between"] and stale["error"]["status"] == 400 and stale["error"]["message"]
             == "The required revision ID 'REVISION_ID' does not match the latest revision.", f"{name}: refused")
        export = export_of(rec, name, "an edit before the pilot's")
        bear("QQTHEIRS Para after the block." in export and "QQOURS" not in export, f"{name}: theirs alone")
        again = step_of(rec, name, "read and planned again")
        bear("reply" in again and f"QQOURS {unit}" in export_of(rec, name, "read and planned again"), f"{name}: again")
        over = step_of(rec, name, "an edit after the pilot's")
        export = export_of(rec, name, "an edit after the pilot's")
        bear("reply" in over and "reply" in over["right_after"] and "QQLATE Para before the block." in export
             and f"QQSECOND {unit}" in export, f"{name}: both are in the read")
        bear(over["after"]["revision_id"]["is_the_one_in_the_reply"] is False, f"{name}: the revision id moved on")
    same = other = idle = moved = 0
    for r in recs.values():
        for m in (r or {"measurements": {}})["measurements"].values():
            for run in m["runs"]:
                for step in run["steps"]:
                    rev = step.get("after", {}).get("revision_id", {})
                    if step["kind"] == "later":
                        idle += rev["is_the_one_read_before_the_step"]
                        moved += not rev["is_the_one_read_before_the_step"]
                    elif step["kind"] == "batch" and "reply" in step:
                        same += rev["is_the_one_in_the_reply"]
                        other += not rev["is_the_one_in_the_reply"]
    bear(other == 0 and moved == 0, "every plain batchUpdate's reply holds the next read's revision id")
    return [
        "An edit put between the `documents.get` and the pilot's `batchUpdate`: the pilot's, sent with the "
        "`requiredRevisionId` "
        "of that `documents.get`, was refused with HTTP 400 and the message `The required revision ID "
        "'REVISION_ID' does not match the latest revision.` (the id masked), in both cases and both runs. Nothing "
        "of it is in the Doc after it; the other edit is. Read again and planned again from the new "
        "`documents.get`, the same change was applied.",
        "An edit put right after the pilot's, before any read: both are in the read after, so that read differs "
        "from the read before in a unit the pilot did not write (`QQLATE Para before the block.`). The revision id "
        "of that read is not the one in the reply to the pilot's batch.",
        f"In every other applied `batchUpdate` of the pilot, {same} steps over all rows and both runs, the "
        "`documents.get` read after it holds the revision id the reply gave "
        f"(`writeControl.requiredRevisionId`); and in all {idle} reads made after a wait with nothing written, the "
        "revision id is the one read before the wait. So the reply's revision id against the next "
        "`documents.get` says whether anyone wrote between the write and the read, which is what R2's \"the state "
        "stays\" needs to know. The other writer here was the same account through the API, not a person in the "
        "editor.",
    ]


def f_10(rec: dict) -> list[str]:
    agreed(rec)
    for name in rec["measurements"]:
        applied(rec, name)
    has(rec, "PA-001 paragraph moved", "move", "Para before the block.\n\nPara after the block.  \nAlpha line one "
        "beta line two")
    has(rec, "LI-001 item moved", "move", "- Beta item two  \n- Gamma item three  \n- Alpha item one\n\nPara after")
    has(rec, "TL-001 ticked item moved", "move", "- [ ] Alpha task one  \n- [ ] Gamma task three  \n- [ ] Beta task "
        "two\n\nPara after")
    name = "FN-001 paragraph moved"
    bear(export_of(rec, name, "move").endswith("Para after the block.  \nA line with an alpha note[^1] in it."
                                               "\n\n[^1]:  "), f"{name}: the first batch")
    bear(export_of(rec, name, "its text").endswith("\n\n[^1]:  The beta footnote text."), f"{name}: its text")
    notes = step_of(rec, name, "its text")["after"]["documents.get"].get("footnotes", {})
    bear(len(notes) == 1, f"{name}: one footnote is left")
    after = view(step_of(rec, "PA-001 paragraph moved", "move")["after"]["documents.get"])
    bear(after[:4] == ['"Para before the block.\\n"', '"\\n"', '"\\n"', '"Para after the block.\\n"'],
         "the two empty paragraphs are left")
    return [
        "A unit deleted and written again elsewhere was applied as one batch in all four cases. The paragraph and "
        "the list item come back at the new place with their words: the list exports as `- Beta item two`, `- "
        "Gamma item three`, `- Alpha item one`.",
        "The moved paragraph, written after one newline at the end of `Para after the block.`, is no block of its "
        "own in the export: `Para after the block.  ` and under it `Alpha line one beta line two`, joined by a "
        "hard break, as in row 3. Where it stood, the two empty paragraphs that were around it are left.",
        "**A ticked item moved this way loses its tick**: `- [ ] Beta task two` at the new place, since the item "
        "written again is a new paragraph (row 12).",
        "A paragraph with a footnote: deleting the paragraph deletes its footnote, and `createFootnote` in the "
        "same batch makes a new, empty one in the text written again (`[^1]:` and two spaces). After the second "
        "batch the export ends `[^1]:  The beta footnote text.`, with two spaces where the first import had one, "
        "and the Doc holds one footnote.",
    ]


def f_9(rec: dict) -> list[str]:
    agreed(rec)
    block = "Para before the block.  \n\\`\\`\\`python  \nqq \\= 1  \nqq\\_two \\= 2  \n\\`\\`\\`\n\n"
    for case in ("PA-001", "CB-001"):
        name = f"{case} literal blocks"
        applied(rec, name)
        has(rec, name, "a code block", block)
        has(rec, name, "a rule", "\n\nPara after the block.  \n\\---")
        has(rec, name, "a quote", block, "\n\nPara after the block.  \n\\---  \n\\> QQ quoted line")
        bear(export_of(rec, name, "a quote").endswith("\\> QQ quoted line"), f"{name}: the export's end")
    has(rec, "CB-001 literal blocks", "a quote", "\n\n```py\nalpha = 1\nbeta = 2\ngamma = 3\n```\n\n")
    lines = block.rstrip("\n").split("\n")[1:]
    return [
        "The literal form comes back as escaped text and never as the block. The four lines of a fenced code block "
        f"put in as text export as {', '.join(code(line) for line in lines)}: each backtick, the `=` and the `_` "
        "behind a backslash. A rule exports as `\\---` and a quote as `\\> QQ quoted line`.",
        "Each line was put in after one newline, so the export joins it to the paragraph before by a hard break "
        "(row 3): `Para before the block.` and the four lines of the code block are one block of five lines in "
        "the export, and `Para after the block.`, the rule and the quote one block of three. The same in both "
        "cases; the real code block of CB-001 exports beside it unchanged, as a fence.",
        "For R5: read as markdown, the export of a literal code block is a paragraph of text with hard breaks, "
        "not a code block; its words are the file's block's words and its fence marks. Whether the carry pairs "
        "that with the file's fenced unit is not measured here: it is a question for the simulation.",
    ]


def f_11(rec: dict) -> list[str]:
    agreed(rec)
    inside = " QQ \\*a\\* \\_b\\_ \\[x\\] \\`c\\` QQ\n\nPara after"
    start = "Para after the block.  \n\\[x\\] QQbox  \n\\# QQhash  \n\\- QQdash  \n1\\. QQone  \n\\+ QQplus"
    for case in ("PA-001", "EN-002"):
        name = f"{case} text that needs an escape"
        applied(rec, name)
        has(rec, name, "inside a line", inside)
        bear(export_of(rec, name, "at the start of a line").endswith(start), f"{name}: at the start of a line")
    own = "A line with alpha \\*star\\* \\_under\\_ \\# \\[x\\] \\\\ \\` end."
    has(rec, "EN-002 text that needs an escape", None, "\n\n" + own + "\n\n")
    has(rec, "EN-002 text that needs an escape", "inside a line", own + inside)
    bear(own + "\n" in rec["measurements"]["EN-002 text that needs an escape"]["input"]["text"], "EN-002's own line")
    return [
        "Text put into a line that would be markup comes back with a backslash before each such character: "
        f"{code('QQ *a* _b_ [x] `c` QQ')} exports as {code(inside.strip().split(chr(10))[0])}, in both cases.",
        "At the start of a paragraph the export escapes what would open a block: `\\[x\\] QQbox`, `\\# QQhash`, "
        "`\\- QQdash`, `1\\. QQone`, `\\+ QQplus`. The five paragraphs, each put in after one newline, are joined "
        "to `Para after the block.` by hard breaks (row 3).",
        "The escapes EN-002's file holds come back as the file has them: the export's line is the file's line, "
        f"{code(own)}, before and after the text was put in behind it.",
    ]


def load_carry() -> dict | None:
    path = PILOT_DIR / CARRY_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def f_7(rec: dict) -> list[str]:
    agreed(rec)
    steps = pairs = 0
    lacking, refused = [], []
    for name, m in rec["measurements"].items():
        run = m["runs"][0]
        done = [s for s in run["steps"] if "reply" in s]
        steps += len(done)
        pairs += max(len(done) - 1, 0)
        lacking += [f"{s['step']} of {m['case']}" for s in run["steps"] if "no_place" in s]
        refused += [f"{s['step']} of {m['case']}" for s in run["steps"] if "error" in s]
        for s, before, after in states(run):
            bear("reply" not in s or before["export"]["text"] != after["export"]["text"], f"{name}: the export moved")
    bear(not refused, "no edit of a chain was refused")
    out = [
        f"{len(rec['measurements'])} chains, each one Doc with the record's own edits made one after the other on "
        "the case's unit and a settled read after each: D17 (`MIDDLE` put in right after the case's word), D03 (a "
        "line added after that line), D06 (the unit split right after the word) and D01 (the word changed). "
        f"{steps} edits were applied, which is {pairs} pairs of an edit and the next on the same unit, and the "
        "export moved after every one. "
        + (f"Not sent, since the chain's own first edit had taken its needle out of the Doc: {', '.join(lacking)}; "
           "those chains hold three edits. " if lacking else "")
        + "This is where the pilot departs from the table's count of Docs: one Doc a chain, not one a pair.",
        "After D17 the word is `AlphaMIDDLE`, so D06 splits the unit in the middle of a word. In the round-trip "
        "record the same D06 of these cases is made on the import, where it falls at the word's end.",
    ]
    carry = load_carry()
    if carry is None:
        return out + ["The chains have not been run through the simulation."]
    counts: dict = {"stepwise": collections.Counter(), "at_once": collections.Counter()}
    wrong, conflict = [], []
    for name, chain in carry["chains"].items():
        run = rec["measurements"][name]["runs"][0]
        exports = [run["before"]["export"]["text"]] + [s["after"]["export"]["text"] for s in run["steps"]
                                                       if "after" in s]
        bear(len(chain) == len(exports) - 1, f"{name}: the carry file has the chain's steps")
        for k, entry in enumerate(chain, 1):
            bear(entry["export_before_sha256"] == export_sha(exports[k - 1])
                 and entry["export_after_sha256"] == export_sha(exports[k]), f"{name}: the carry is of these exports")
            for way in counts:
                counts[way][entry[way]["class"]] += 1
            if entry["stepwise"]["class"] == "WRONG":
                wrong.append((name.split(" ")[0], entry))
            if entry["at_once"]["class"] == "conflict":
                conflict.append(f"{name.split(' ')[0]} {entry['step']}")
    ran = sum(v for k, v in counts["stepwise"].items() if k in sim_classes())
    out.append(
        "**Computed, not observed**: the chains run through the design's simulation "
        "([design/sim.py](../design/sim.py)) by the `carry` command of [pilot.py](../pilot.py), stored in "
        f"[{CARRY_FILE}]({CARRY_FILE}). As one sync after each edit, the file and the last export being what the "
        f"sync before left: {ran} carries, {counts['stepwise']['clean']} clean, {counts['stepwise']['WRONG']} judged "
        f"wrong, {counts['stepwise']['conflict'] + counts['stepwise']['by design']} stopped; a chain ends at its "
        "first carry that is not clean, which left "
        f"{counts['stepwise']['not run: the chain ended at a step before']} steps not run. As one sync that meets "
        f"the first two, three or four edits together: {sum(counts['at_once'].values())} carries, "
        f"{counts['at_once']['clean']} clean, {counts['at_once']['WRONG']} judged wrong, "
        f"{counts['at_once']['conflict']} a conflict ({', '.join(conflict) if conflict else 'none'}).")
    if wrong:
        entry = wrong[0][1]["stepwise"]
        before = next(line for line in entry["file_before"]["text"].split("\n") if "AlphaMIDDLE" in line)
        after = [line for line in entry["file_after"]["text"].split("\n")
                 if line and line not in entry["file_before"]["text"].split("\n")]
        bear(all(e["step"] == "D06" and e["stepwise"]["cause"] == wrong[0][1]["stepwise"]["cause"] for _, e in wrong),
             "every wrong carry is the split, with one cause")
        out.append(
            f"**The {len(wrong)} wrong carries are all D06, the split inside a word, where the Doc's two halves are "
            f"two units** ({', '.join(case for case, _ in wrong)}: a heading, a list item, a task item). The judge's "
            f"cause is `{entry['cause']}`. In {wrong[0][0]} the Doc split `AlphaMIDDLE` into `Alpha` and `MIDDLE`, "
            f"and the carry wrote the file's line {code(before)} as {' and '.join(code(line) for line in after)}: "
            "split at the word's end, not where the Doc was split, and the carry's own check passed it. Where the "
            "same split stays one unit in the export, a hard break in a paragraph or a space in a table cell, the "
            "carry is clean (PA-001, LK-001, EN-002, TB-001), as it is in a code block.")
    out.append(
        f"[{CARRY_FILE}]({CARRY_FILE}) and its {len(wrong)} wrong chains of {len(carry['chains'])} were computed "
        "with the design's carry as of commit c54459d; the carry as since fixed carries 38 of 38 clean, one sync "
        "after each edit ([design/results.txt](../design/results.txt), part 6).")
    return out


def sim_classes() -> tuple[str, ...]:
    return ("clean", "unchanged", "conflict", "by design", "WRONG")


FINDINGS = {1: f_1, 2: f_2, 3: f_3, 4: f_4, 5: f_5, 6: f_6, 7: f_7, 8: f_8, 9: f_9, 10: f_10, 11: f_11, 12: f_12,
            13: f_13, 14: f_14}

def summary(recs: dict, status: dict) -> list[str]:
    """The two sections that gather the rows' answers. Each row's own sentences are computed first, so a row the
    files do not bear raises before this is written; the counts here are computed, and every line of an export
    quoted here must be a line of an export in the files."""
    unticked = sum("untick by requests" in name for name in recs[12]["measurements"]) + 1
    carry = load_carry() or {"chains": {}}
    wrong = sum(any(e["stepwise"]["class"] == "WRONG" for e in chain) for chain in carry["chains"].values())
    text = (TICKS.strip("\n") + "\n\n" + PD005.strip("\n")).format(
        lists=len(LISTS), unticked=unticked, wrong=wrong, chains=len(carry["chains"]),
        docs=status.get("docs_created"))
    lines = {line.rstrip(" ") for rec in recs.values() for m in rec["measurements"].values() for run in m["runs"]
             for state in [run["before"]] + [s["after"] for s in run["steps"] if "after" in s]
             for line in state["export"]["text"].split("\n")}
    for span in re.findall(r"`(- \[[^`]*)`", " ".join(text.split())):
        bear(span in lines or span == "- [ ] \\[x\\] text" or span == "- [ ] ~~text~~" or span == "- [x]",
             f"the summary quotes a line of an export: {span}")
    return text.split("\n")


TICKS = """
## The answers on ticks

Each line here is borne by the row named, where the exact strings and the steps are.

- **A literal tick** (`[x] ` as text in an open box's item) exports as an open box and escaped text:
  `- [ ] \\[x\\] Alpha task one`. It is stable at a second read and gone, byte for byte, when the text is taken out
  (row 1). `[-] ` exports the same way, `- [ ] \\[-\\] Gamma task three` (row 6).
- **Strikethrough** on an open box's item exports as `- [ ] ~~Alpha task one~~`, not as a tick; on a ticked item as
  `- [x] ~~Beta task two~~` (row 2).
- **No field of `documents.get` shows a box's state**, in its usual form or its tabs form: a ticked item and an open
  one differ in their text alone. Only the export tells them apart (row 12).
- **No request ticks a box.** The request reference has no checked state; text, a text style, a paragraph made out
  of a ticked one and a bullet made again were tried, and none gave `- [x]` (rows 1, 2, 12, 13).
- **A request can untick one.** `deleteParagraphBullets` then `createParagraphBullets` with `BULLET_CHECKBOX` over a
  ticked item leaves an open box at its place, in {unticked} of {unticked} cases; in two of them the Doc then holds
  the item in a list of its own, which the export does not show (row 12).
- **A request can make a new open box**: `createParagraphBullets` with `BULLET_CHECKBOX` over a paragraph exports as
  `- [ ] Para after the block.`; over one item of a bullet list it turned the whole list into boxes (row 14).
- **A real tick stays** when the item's text is changed or wholly rewritten in place, and when an item is put in
  before or after it; the new item is always open (row 12). **It is lost** when the item is deleted and written
  again elsewhere, which is how a moved line is written (rows 6 and 10).
- **`createParagraphBullets` over a ticked item** keeps the tick and makes the export strike it, `- [x] ~~Beta task
  two~~`, with no strikethrough anywhere in `documents.get` (row 12).
- **A whole replace** gives real ticks for the file's `[x]`, open boxes for `[ ]` and `[-]`, and takes a literal
  tick out of the Doc (row 6).
"""

PD005 = """
## Where the measurements meet PD-005

The sentences of [PD-005](../../../chadkit/decisions/PD-005-one-reader-paired-texts.md) as it stood at commit c54459d
that these rows bear on; the record has since been written again from them.

- R6, the table's row "A box ticked or unticked", and "it has no request for a box's state": the measurement shows
  no request for a tick, and a pair of requests that unticks (row 12). Row 6 of the pilot's table calls "an untick
  of a real tick" a thing "which has no literal form" and sends it by a whole replace; it can be written with no
  whole replace.
- "What a literal tick exports as is unknown; if it is `- [ ] \\[x\\] text`, made-up runs give a conflict": it is
  that form, in {lists} lists of {lists} (row 1).
- "If a struck item exports as a tick or can be read as one, strikethrough is a third way": it does not export as
  a tick; it exports as `- [ ] ~~text~~`, which a reader can tell from both. Against reading `~~` as the tick: the
  export also strikes a really ticked item, with nothing struck in the Doc, once `createParagraphBullets` has been
  sent over it (rows 2 and 12).
- "A ticked line moved in the file becomes one too, since the moved item is written again": borne out, and a moved
  ticked item loses its real tick with or without the literal text (rows 6 and 10).
- R6, "A new paragraph, heading or item: `insertText` and the paragraph's style; how many newlines is pilot row
  3": after a paragraph one newline gives a second line of the same block in the export, two give a block of its
  own; the new paragraph takes the kind of the one it is put into, and at the end of a code block's last line it
  is a code line that no paragraph style takes out of the block (row 3).
- R6, "An image with any other address; a new code block, rule or quote: the literal form": the literal form
  exports as escaped text joined to the paragraph before it by hard breaks (row 9).
- R6, "A footnote: `createFootnote`, then its text in a second batch": works as said; the footnote exports with
  two spaces after `[^1]:` where the file's own exports with one, and the first batch alone leaves `[^1]:` empty,
  as R5 already has it for a footnote made in the Doc (rows 4 and 10).
- R6, "An image with a public address: `insertInlineImage`": works; the image comes back with no alt text and a
  `data:` address (row 5).
- R2, "the settled read after it is stored only when it differs from the read before in the units the command wrote
  and in no other unit's reading": a written list item can change another item's bytes, two spaces at its end, with
  its reading unchanged (row 6); and the revision id in a `batchUpdate`'s reply against the next `documents.get`
  tells whether another write came between (row 8).
- R1, "A push by edits carries the `requiredRevisionId` of that `documents.get`": a stale one is refused with HTTP
  400 and nothing of the batch is applied (row 8).
- "The measured properties", "Wrong is 0", and "As two syncs ... 5,842 of 5,842 second syncs clean": on the real
  chains of row 7 the simulation's third sync was judged wrong in {wrong} chains of {chains}, each the split of a unit
  inside a word, which these cases' recorded edits do not make. This is computed by the simulation from the pilot's
  exports, not observed at Google; it is so by the design's carry as of commit c54459d; the carry as since fixed gives
  38 of 38 clean ([design/results.txt](../design/results.txt), part 6).
- "The pilot takes 84 Docs, a new Doc for each case of each row and each way sent": this pilot made every
  measurement twice and took {docs}, with row 7 as one Doc a chain.
"""


def row_section(row: int, rec: dict, recs: dict) -> list[str]:
    spec = ROWS[row]
    out = ["", f"## Row {row}: {spec['title']}", ""]
    if spec.get("added"):
        out.append(fill(f"Not a row of PD-005's table; {spec['added']}. Sent: {spec['sent']}. On: {spec['on']}. "
                        f"Read: {spec['read']}. It answers: {spec['decides']}."))
    else:
        out.append(fill(f"PD-005 asks. Sent: {spec['sent']}. On: {spec['on']}. Read: {spec['read']}. Decides: "
                        f"{spec['decides']}."))
    n = len(rec["measurements"])
    differ = [name for name, m in rec["measurements"].items() if not m["agree"]]
    out += ["", fill(f"Measured: {n} measurements, each on two Docs; "
                     + (f"the two runs agree in all {n}." if not differ else
                        f"the two runs differ in {len(differ)}: {', '.join(differ)}.")
                     + f" The file is [row-{row:02d}.json](row-{row:02d}.json)."), "", "The measurement shows:", ""]
    for sentence in (FINDINGS[row](rec, recs) if row == 8 else FINDINGS[row](rec)):
        out.append(fill(sentence, "- ", "  "))
    out += ["", "### The steps of row " + str(row)]
    return out + detail(rec)


def readme_text() -> str:
    recs = {row: load_row(row) for row in sorted(ROWS)}
    status = _json(PILOT_DIR / STATUS_FILE, {})
    out = [INTRO.strip("\n").format(later=LATER, limit=DOCS_LIMIT)]
    sections = {row: row_section(row, rec, recs) for row, rec in recs.items() if rec is not None}
    total = sum(len(rec["measurements"]) for rec in recs.values() if rec)
    agree = sum(m["agree"] for rec in recs.values() if rec for m in rec["measurements"].values())
    unfinished = sum(len(rec["unfinished"]) for rec in recs.values() if rec)
    left = status.get("docs_left_by_name_at_the_end")
    out += ["", "## What was measured", "",
            fill(f"{total} measurements over {len(sections)} rows, each on two Docs. The two runs agree byte for "
                 f"byte in {agree} of the {total}; {unfinished} measurements did not finish. "
                 f"{status.get('docs_created')} Docs were created, of the {status.get('docs_limit')} allowed for "
                 "this pilot, and every one was trashed as its run ended; at the end Drive listed "
                 f"{'none' if left == [] else left} under the pilot's name outside the trash. Rows 12 to 14 are "
                 "the pilot's own, and each says why it was added."), "",
            "| Row | What | Measurements | Runs agree | Docs |", "| --- | --- | --- | --- | --- |"]
    for row, rec in recs.items():
        if rec is not None:
            n = len(rec["measurements"])
            out.append(f"| {row} | {ROWS[row]['title']} | {n} | {sum(m['agree'] for m in rec['measurements'].values())}"
                       f" | {status.get('docs_by_row', {}).get(str(row))} |")
    out += ["", "Not measured, and why:", ""]
    out += [fill(text, "- ", "  ") for text in NOT_MEASURED]
    out += ["", *summary(recs, status)]
    for section in sections.values():
        out += section
    return "\n".join(out).rstrip("\n") + "\n"


CARRY_FILE = "row-07-carry.json"
CARRY_NOTE = ("Computed, not observed: the exports of row 7's chains run through the design's simulation "
              "(tests/roundtrip/design/sim.py, its function `one`: carry.py's carry and check, then judge.py). "
              "`stepwise` is one sync after each edit, the file and the last export being what the sync before "
              "left; it ends at the first step that is not carried. `at_once` is one sync that meets the first k "
              "edits together.")


def export_sha(text: str) -> str:
    import hashlib
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def cmd_carry(args) -> int:
    """Row 7's chains through the simulation of PD-005. Needs the simulation's two libraries:
    uv run --no-project --with markdown-it-py==4.3.0 --with mistune==3.4.0 python tests/roundtrip/pilot.py carry
    (`--no-project`, or uv writes a lock file into the repository and syncs its environment)."""
    sys.path[:0] = [str(HERE / "design")]
    import sim  # the design's simulation, read and not changed

    rec = load_row(7)
    out = {"format": FORMAT, "row": 7, "note": CARRY_NOTE, "chains": {}}
    for name, m in rec["measurements"].items():
        run = m["runs"][0]
        exports = [run["before"]["export"]["text"]] + [s["after"]["export"]["text"] for s in run["steps"]
                                                       if "after" in s]
        steps = [s["step"] for s in run["steps"] if "after" in s]
        file_text, live_chain, chain = m["input"]["text"], True, []
        for k, step in enumerate(steps, 1):
            entry: dict = {"step": step, "export_before_sha256": export_sha(exports[k - 1]),
                           "export_after_sha256": export_sha(exports[k])}
            if exports[k] == exports[k - 1]:
                entry["stepwise"] = {"class": "the export did not change"}
            elif not live_chain:
                entry["stepwise"] = {"class": "not run: the chain ended at a step before"}
            else:
                cls, cause, carried, way, _ = sim.one(file_text, exports[k - 1], exports[k])
                entry["stepwise"] = {"class": cls, "cause": cause, "way": way,
                                     "file_before": rt.T(file_text), "file_after": rt.T(carried) if carried else None}
                if cls in ("clean", "unchanged"):
                    file_text = carried
                else:
                    live_chain = False
            if exports[k] == exports[0]:
                entry["at_once"] = {"class": "the export did not change"}
            else:
                cls, cause, carried, way, _ = sim.one(m["input"]["text"], exports[0], exports[k])
                entry["at_once"] = {"class": cls, "cause": cause, "way": way,
                                    "file_after": rt.T(carried) if carried else None}
            chain.append(entry)
        out["chains"][name] = chain
        print(f"{name}: stepwise {[e['stepwise']['class'] for e in chain]}, at once "
              f"{[e['at_once']['class'] for e in chain]}")
    found = rt.leaks(out)
    if found:
        raise SystemExit(f"a leak: {found[:3]}")
    rt.write_atomic(PILOT_DIR / CARRY_FILE, json.dumps(out, indent=1, ensure_ascii=True) + "\n")
    return 0


def cmd_readme(args) -> int:
    text = readme_text()
    path = PILOT_DIR / "README.md"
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
    calls = ("the cap on the running total of calls to Google that record.py, hand.py and pilot.py share and keep "
             "across runs (`rt.use_calls`, PT-080)")
    for name in ("run", "dry"):
        p = sub.add_parser(name)
        p.add_argument("--row", type=int, action="append", choices=sorted(ROWS))
        if name == "run":
            p.add_argument("--only", action="append")
            p.add_argument("--again", action="store_true")
            p.add_argument("--calls", type=int, required=True, metavar="CAP", help=calls)
    for name in ("token", "leftover", "sweep"):
        sub.add_parser(name).add_argument("--calls", type=int, required=True, metavar="CAP", help=calls)
    for name in ("status", "carry"):
        sub.add_parser(name)
    p = sub.add_parser("readme")
    p.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if getattr(args, "calls", None) is not None:  # every command that calls Google, under the cap
        rt.use_calls(args.calls)
    commands = {"run": cmd_run, "dry": cmd_dry, "token": cmd_token, "leftover": cmd_leftover, "sweep": cmd_leftover,
                "status": cmd_status, "readme": cmd_readme, "carry": cmd_carry}
    return commands[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
