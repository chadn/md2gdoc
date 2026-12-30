#!/usr/bin/env python3
"""Where a sync misses the 0.2.0 goal: every recorded edit run as a user runs it, judged by one rule, and the page
tests/test-misses.md, one table a side of what misses the goal.

    python3 tests/roundtrip/misses.py --rows PATH          # runs every edit, writes the facts, rewrites the page
    python3 tests/roundtrip/misses.py --check --rows PATH  # writes nothing; exit 1 on a loss, or when the page differs
    python3 tests/roundtrip/misses.py --no-run --rows PATH # rewrites the page from the facts in PATH

The page is written with tests/roundtrip/missed.json beside it, each miss and each edit not run by its edit id;
`--check` and tests/test_content.py fail on a loss against it (`losses`), or when either is not what the facts give.

Each edit is a row of tests/test_writer.py `user_rows()`, run by `user_outcome()` itself: `init --no-footer` on the
Doc Google's import made of the case's file, a quiet `sync`, the edit (in the gdoc or in the md), a `sync`, and a
`sync` that must be quiet, on the model of a Doc (tests/test_docmodel.py). `Watched`, a `Folder` that keeps what
each command left, is the only thing added to that run; nothing calls Google and md2gdoc runs on a temporary config
directory.

Each edit is then run again as most users run it, `init` with its footer (`Footing`), the edit made above the footer,
and judged by the same rule on the text above it; the footer itself must be there once, last, in both, with nothing
but its time changed (`Footing.wrong`), else the edit is `footer wrong`. Its facts stand under `footer` in the edit's
own. The rule does not see an empty paragraph, so those an edit leaves right above the footer, where Google's import of
the md holds none, are counted apart (`empties`) and named on the page.

The goal is the Updated Goal by Chad in chadkit/work/PT-062.md. An edit meets it, `as expected`, by one rule a side
(`judge_gdoc`, `judge_md`); examples.py `summary()` takes its verdict from `gdoc_edit` too, so the two pages agree:

- A gdoc edit: the edit reaches the md: the md after the sync reads as Google's export of the gdoc after the edit,
  except where the two already differed before it, and no md line outside the edited block changed. Where the
  export changed and the md did not, `md not changed`; where the export did not change, `not seen` if the gdoc's
  `documents.get` changed (the revision aside), else `no edit`, counted with the edits not run.
- An md edit: the gdoc after the sync reads as the md after the edit, except where the two already differed before
  it; the sync wrote no whole replace, left the md as the edit left it, and changed nothing in the gdoc outside the
  edited block. A sync that refused the edit, PD-006's refusal (exit 3, nothing written: the edit written neither in
  place nor by rewriting its block), is `refused` (`refusal`, from all the sync printed), a miss.
- On either side a sync after which the next sync is not quiet is a miss.

"Reads as, except where the two already differed" holds when either of two readings of it holds, each kept as a fact:
tests/test_writer.py `left()` (`reads`), the check the writer's own tests hold a write to, unit for unit at the level
of md2gdoc's `held`; or `same_change`, the target side changed, unit for unit and token for token of what a reader
reads, as the edited side changed. In `same_change` what already differed before the edit (a link's address, a
style, an escape, a resolved box) is read in the target's terms where it stands, and so is a token that replaced one
of those or a unit split from one; a difference the edit made (a list's new first number) is never excused. Both
rest on md2gdoc's own reading of markdown (`units`, `reading`, `held`), so the tool partly judges itself.

"No line outside the edited block changed" is `outside`: units are paired by their reading, and each pair that reads
the same keeps its lines byte for byte, as do the lines between two such pairs. On the gdoc edit side two lines are
the edit's, since PT-066 plan step 4.2: a numbered item's number changed to the one Google's export after the edit
gives it where it differs from the one the export before gave it, as Google numbers a list again (`_numbered_as`),
and the closing fence of a code block the md left open, which a block added right after it needs (`_fence_closed`).
On the md edit side the lines are Google's export, without what the export writes by its own rules
(`GOOGLE_RENDERING`), and the gdoc after the sync is the model's: what the model cannot hold or the export does not
show (a colour, a font, a comment, a request that deletes text and puts the same text back) is not seen here, but
tests/test_writer.py `Fields` holds every field of what each md edit did not reach; an item whose character alone the
edit changed, `- a` to `* a`, is the edit's own line (`_remarked`); the characters the write's requests deleted and
inserted are kept as facts.

Everything else on the page is read from the facts. On top, the rows Chad answers: `GROUPS`, each a rule on a missed
edit's facts, with a fixed row id; every miss falls in exactly one, or the script stops. An answer in the Answer
column is kept by its row id (`SEED` holds Chad's of 2026-12-11 for a row the page does not hold yet); above the
rows, which of a row's edits wait for PT-076, by their case family (`MOVED`). Below, under
`## Detail`, the misses grouped by the side, the edit's `kind` and `target`, the verdict and the group, named by
`EDIT_WORDS` and `TARGET_WORDS`, each with its group's row id.
"""

from __future__ import annotations

import argparse
import collections
import datetime
import difflib
import hashlib
import json
import multiprocessing
import os
import re
import sys
import tempfile
import textwrap
import time
import types
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tests"), str(HERE)) if p not in sys.path]

import md2gdoc  # noqa: E402

PAGE = ROOT / "tests" / "test-misses.md"
COMMAND = "tests/roundtrip/misses.py"


# ---- the run


def _writer():
    import test_writer as W  # noqa: PLC0415 - loads the record's test module only where a run needs it
    return W


def gdoc_text(drive) -> str:
    """The gdoc as Google would export it now: the model's, or after a whole replace the markdown sent."""
    return drive.doc.export() if drive.known else drive.sent


class Watched:
    """tests/test_writer.py `Folder`, keeping for each command run the md and the gdoc before and after it. With
    `footer`, `init` is run without `--no-footer` and each command a day and more after the one before it, so that the
    footer's time differs wherever md2gdoc writes it; `user_outcome`'s edit, made on the md or the gdoc with no
    footer, gets the footer as `init` left it under it (`Footing`), the md or the gdoc a person edits above it."""

    def __new__(cls, footer: bool = False):
        W = _writer()

        class _Watched(W.Folder):
            def __init__(self):
                super().__init__()
                self.steps: list[dict] = []
                self.footing = None

            def read(self) -> str | None:
                return self.md.read_bytes().decode("utf-8", "surrogatepass") if self.md.exists() else None

            def run(self, drive, *argv):
                if footer:
                    argv = tuple(a for a in argv if a != "--no-footer")
                    if argv[0] == "init":
                        self.footing = Footing(drive)
                    else:
                        self.footing.put_back(self, drive)
                md0 = self.read()
                g0, calls, batches = gdoc_text(drive), len(drive.calls), len(drive.batches)
                if footer:
                    tail = self.footing.tail(drive)
                    with mock.patch.object(md2gdoc, "datetime", _clock(len(self.steps))), \
                            mock.patch.object(md2gdoc, "repo_path", lambda md: FOOTER_PATH):
                        time_now = md2gdoc.footer_now(self.md, "")[0]
                        code, out, err = super().run(drive, *argv)
                else:
                    code, out, err = super().run(drive, *argv)
                self.steps.append({"argv": argv, "code": code, "out": out + err, "md_before": md0,
                                   "md_after": self.read(), "gdoc_before": g0, "gdoc_after": gdoc_text(drive),
                                   "writes": [c for c in drive.calls[calls:] if c in W.WRITES],
                                   "batches": drive.batches[batches:]})
                if footer:
                    self.steps[-1]["footer_wrong"] = self.footing.wrong(self.steps[-1], drive, tail, time_now)
                    self.footing.left = self.read(), drive.doc
                return code, out, err

        return _Watched()


# ---- the footer. `init` writes it into the new gdoc by a whole replace, which the model of a gdoc does not read, so
# `Footing` gives the model what Google's import makes of that markdown: the gdoc the record holds of the md with no
# footer, and the footer's paragraphs as Google's imports of one hold them, field for field (FT-562's raw layer, the
# live run's B7, a footer after a code block, and E4). Both are held to the record by tests/test_misses.py. The
# import is of the old paragraph label, which every whole replace sends (PT-059, `sent_label`).

FOOTER_PATH = "notes/case.md"  # in place of the test's own folder, whose name changes by run
FOOTER_EMPTY = {"namedStyleType": "NORMAL_TEXT", "direction": "LEFT_TO_RIGHT", "spaceAbove": {"unit": "PT"},
                "spaceBelow": {"unit": "PT"}, "indentFirstLine": {"unit": "PT"}, "indentStart": {"unit": "PT"}}
FOOTER_ITEM = {"namedStyleType": "NORMAL_TEXT", "direction": "LEFT_TO_RIGHT", "spacingMode": "COLLAPSE_LISTS",
               "indentFirstLine": {"magnitude": 18, "unit": "PT"}, "indentStart": {"magnitude": 36, "unit": "PT"}}
FOOTER_BULLET = {"backgroundColor": {}, "baselineOffset": "NONE", "bold": False,
                 "fontSize": {"magnitude": 11, "unit": "PT"}, "foregroundColor": {"color": {"rgbColor": {}}},
                 "italic": False, "smallCaps": False, "strikethrough": False, "underline": False,
                 "weightedFontFamily": {"fontFamily": "Arial", "weight": 400}}


def _clock(n: int):
    """The `datetime` module as md2gdoc sees it at the n-th command run on one md."""
    class Moment(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            at = datetime.datetime(2026, 1, 2, 9, 58) + n * datetime.timedelta(days=9, hours=13, minutes=7)
            return cls(*at.timetuple()[:5], tzinfo=datetime.timezone.utc)

        def astimezone(self, tz=None):
            return self

    return types.SimpleNamespace(datetime=Moment, time=datetime.time, timedelta=datetime.timedelta)


_LABEL_LINE = re.compile(r"(?<![^\r\n])(?:#{1,5}[ \t]+" + re.escape(md2gdoc.FOOTER_LABEL) + "|" +
                         re.escape(md2gdoc.FOOTER_LABEL_OLD) + ")")


def parts(text: str) -> tuple[str, str]:
    """A text cut at its footer, byte for byte: what stands above its last label line, the heading or the old
    paragraph, and from there to the end."""
    at = [m.start() for m in _LABEL_LINE.finditer(text)]
    return (text[:at[-1]], text[at[-1]:]) if at else (text, "")


def is_label(el) -> bool:
    """Whether a paragraph of the model of a gdoc is the footer's label, the heading or the old paragraph."""
    return getattr(el, "text", "").startswith((md2gdoc.FOOTER_LABEL, md2gdoc.FOOTER_LABEL_OLD))


def above(text: str) -> str:
    """The gdoc's export without its footer, as md2gdoc reads it."""
    return md2gdoc.split_footer(text, "doc-1")[0]


def md_above(text: str) -> str:
    """The md's own bytes above its footer, the footer's one blank line left out."""
    return re.sub(r"(\r\n|\r|\n)(\r\n|\r|\n)\Z", r"\1", parts(text)[0])


class Footing:
    """The footer of one model of a gdoc and its md, from `init` on."""

    def __init__(self, drive):
        self.drive, self.left, self.empty = drive, None, None
        drive.update = self.update

    def update(self, doc_id, markdown):
        """`files.update` as `init` calls it: the gdoc Google's import makes of the md with its footer."""
        footer = md2gdoc.split_footer(markdown, "doc-1")[1]
        if footer is None or not md2gdoc._ends_in_footer(md2gdoc.units(markdown)[0]):
            raise AssertionError("`init` sent a footer that reads as no footer")  # the edit is then not run, a crash
        self.footer = footer
        doc = self.drive.doc
        self.drive.calls.append("update")
        self.empty = self.want(doc.body)
        self.add(doc)
        doc.revision += 1
        return doc.revision

    @staticmethod
    def _is_empty(el) -> bool:
        return getattr(el, "text", None) == "\n" and el.bullet is None

    def want(self, body: list) -> int:
        """The empty paragraphs Google's import puts between a gdoc's last block and the footer's label: one, but after
        a heading or a code block's closing mark, or in an empty gdoc, none (every recorded import,
        tests/test_misses.py)."""
        last = next((el for el in reversed(body) if not self._is_empty(el)), None)
        mark = getattr(last, "text", "")
        return int(last is not None and not (
            mark and (last.named.startswith("HEADING_") or mark.startswith(md2gdoc.CODE_MARK))))

    def empties(self) -> int:
        """The empty paragraphs right above the footer's label beyond those Google's import would hold there."""
        body = self.drive.doc.body
        at = max((k for k, el in enumerate(body) if is_label(el)), default=0)
        n = 0
        while n < at and self._is_empty(body[at - 1 - n]):
            n += 1
        return n - self.want(body[:at])

    def add(self, doc) -> None:
        """The footer put under a gdoc's last block."""
        D = _writer().D
        if self._is_empty(doc.body[-1]) and (len(doc.body) == 1 or not hasattr(doc.body[-2], "atoms")):
            doc.body.pop()  # the one paragraph of an empty gdoc, or the last one Google puts after a table
        plain, mono = {}, {"weightedFontFamily": {"fontFamily": D.MONO, "weight": 400},
                           "foregroundColor": D.CODE_GREEN}
        link = {"foregroundColor": D.LINK_BLUE, "underline": True, "link": {"url": self.footer[2]}}
        words = [(self.footer[0], plain), (self.footer[1].strip("`"), mono), (self.footer[2], link)]

        def para(text, style, held, bullet=None):
            return D.Para([(u, D.style_key(style), None) for u in D.units16(text)] + [("\n", D.style_key({}), None)],
                          dict(held), bullet)

        # an import gives a `*` list the id of the `*` list before it, whatever stands between (`Doc.parse`; FT-563)
        lists = [p.bullet[0] for p in doc.paras() if p.bullet is not None and p.bullet[1] == 0]
        level = doc.lists[lists[-1]]["listProperties"]["nestingLevels"][0] if lists else {}
        lid = lists[-1] if level.get("glyphSymbol") == "\u25cf" else "footer.1"
        if lid == "footer.1":
            doc.lists[lid] = {"listProperties": {"nestingLevels": [
                {"bulletAlignment": "START", "glyphFormat": f"%{n}", "glyphSymbol": "\u25cf\u25cb\u25a0"[n % 3],
                 "indentFirstLine": {"magnitude": 18 + 36 * n, "unit": "PT"},
                 "indentStart": {"magnitude": 36 + 36 * n, "unit": "PT"}, "startNumber": 1,
                 "textStyle": FOOTER_BULLET} for n in range(9)]}}
        doc.body += [para("", plain, FOOTER_EMPTY)] * self.empty + [
            para(md2gdoc.FOOTER_LABEL_OLD, plain, {k: FOOTER_EMPTY[k] for k in ("namedStyleType", "direction")}),
            para("", plain, FOOTER_EMPTY)] + [
            para(text, style, FOOTER_ITEM, (lid, 0, D.style_key({}))) for text, style in words]

    def put_back(self, folder, drive) -> None:
        """The footer put back under the md or the gdoc `user_outcome` edited."""
        md, doc = self.left
        now = folder.read()
        if now != md:
            foot = parts(md)[1]
            end = re.search(r"\r\n|\r|\n", foot).group()
            if now.strip():  # a blank line above it, as `with_footer` writes it
                foot = ("" if now.endswith(("\n", "\r")) else end) + end + foot
            else:
                now = ""
            folder.md.write_bytes((now + foot).encode("utf-8", "surrogatepass"))
        if drive.doc is not doc:
            self.add(drive.doc)
            heading = next((el.named for el in reversed(doc.body) if is_label(el)), "")
            if heading.startswith("HEADING_"):  # as md2gdoc left it: its label made the heading by its requests
                new = drive.doc
                plan = md2gdoc.label_plan("doc-1", new.export(), new.get(), int(heading[-1]))
                if plan is not None:
                    new.apply(plan.requests())

    @staticmethod
    def tail(drive) -> list:
        """The gdoc from the footer's label on: each paragraph's text, text styles, own style, bullet and the first
        level of its list."""
        doc = drive.doc
        at = [k for k, el in enumerate(doc.body) if is_label(el)]
        return [(p.text.rstrip("\n"), {a[1] for a in p.atoms}, p.style, p.bullet,
                 p.bullet and doc.lists[p.bullet[0]]["listProperties"]["nestingLevels"][0])
                for p in (doc.paras(doc.body[at[-1]:]) if at else ())]

    def wrong(self, step: dict, drive, was: list, time_now: str) -> str | None:
        """What is wrong with the two footers after a command: the md's and the gdoc's each there once, last, and as
        before it but for the time, which is this command's where it wrote that side, and the gdoc's label, which a
        write may make the heading (PT-059, `GDOC_LEVEL`): the old paragraph before, the heading after."""
        init = step["argv"][0] == "init"
        for side, text in (("gdoc", step["gdoc_after"]), ("md", step["md_after"])):
            held = sum(self.footer[2].split(":")[1] in line for line in text.splitlines())
            if held != 1:  # counted by its link, this gdoc's own: an md can hold the label in its own words (CB-510)
                return f"the {side} holds {held} footers"
        now = self.tail(drive)
        if now and was and now[0][0] == md2gdoc.FOOTER_LABEL and now[0][2].get("namedStyleType", "").startswith(
                "HEADING_") and was[0][0] == md2gdoc.FOOTER_LABEL_OLD and (init or step["writes"]):
            was = [now[0], *was[1:]]  # the old label made the heading by this write
        timed = [k for k, p in enumerate(now) if p[0].startswith(md2gdoc.FOOTER_MARK)]
        if timed != [2] or not init and [p[k:] for k, p in zip((0, 0, 1, 0, 0), now)] != \
                [p[k:] for k, p in zip((0, 0, 1, 0, 0), was)] or len(now) != 5:
            return "the gdoc's footer changed otherwise than its time, or something stands after it"
        lines = re.split(r"\r\n|\r|\n", parts(step["md_after"])[1])
        if len(lines) != 6 or [lines[1], *lines[3:]] != ["", *("* " + x for x in self.footer[1:]), ""]:
            return "the md's footer changed otherwise than its time, or something stands after it"
        wrote = init or bool(step["writes"])
        if now[2][0] != (time_now if wrote else was[2][0]):
            return "the gdoc's footer has the wrong time"
        wrote = init or step["md_after"] != step["md_before"]
        if lines[2] != ("* " + time_now if wrote else parts(step["md_before"])[1].splitlines()[2]):
            return "the md's footer has the wrong time"
        return None


def lines_changed(a: str, b: str) -> int:
    """How many lines of `a` and of `b` differ, counted on the larger side of each change."""
    sm = difflib.SequenceMatcher(None, a.split("\n"), b.split("\n"), autojunk=False)
    return sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal")


def _lines(text: str) -> list[str]:
    """A text's lines with their line ends, one for each line `md2gdoc.units` counts (a BOM is not text)."""
    text = text.removeprefix("\ufeff")
    return re.findall(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+$", text) + ([""] if not text or text[-1] in "\r\n" else [])


GOOGLE_RENDERING = (  # what Google's export writes of a gdoc by its own rules, not by what the gdoc holds
    (re.compile(r"\s+$"), ""),  # white space and the end at a line's end: a hard break after each tight item
    (re.compile(r"^(\s*)\d+([.)])"), r"\g<1>1\2"),  # an ordered item's number, which the export counts itself
)


def rendered(line: str) -> str:
    for pattern, by in GOOGLE_RENDERING:
        line = pattern.sub(by, line)
    return line


_ITEM_NUMBER = re.compile(r"^([ \t>]*)(\d{1,9})(?=[.)])")


def _numbered_as(u, was: list[str], now: list[str], number: int | None, before: int | None) -> bool:
    """Whether a numbered item changed only its number, from `before`, the one Google's export of the gdoc before the
    edit gave it, to `number`, the one its export after the edit gives it, the two differing: Google numbered the list
    again as an item was added, deleted or taken out, so the list is the edited block, and its numbers the gdoc's
    (G14). The reader reads none but a list's first number."""
    if u["kind"][:2] != ("item", "ordered") or None in (number, before) or number == before or \
            len(was) != len(now) or was[1:] != now[1:]:
        return False
    a, b = _ITEM_NUMBER.match(was[0]), _ITEM_NUMBER.match(now[0])
    return bool(a and b) and int(a.group(2)) == before and int(b.group(2)) == number and \
        _ITEM_NUMBER.sub(r"\g<1>0", was[0]) == _ITEM_NUMBER.sub(r"\g<1>0", now[0])


def _fence_closed(ub_i, ua_j, was: list[str], now: list[str], added_after: bool) -> bool:
    """Whether a fenced code block left open only gained its closing fence, which a block the edit put right after it
    needs (CB-027): a line added, none changed, and the unit after it in the md one the edit added."""
    return added_after and ub_i["kind"][0] == "code" and bool(ub_i.get("fenced")) and \
        not md2gdoc.code_parts(ub_i)[2] and bool(md2gdoc.code_parts(ua_j)[2]) and now[:-1] == was


def _numbers(after: list, text: str | None) -> dict:
    """For each unit of `after`, an md, the number Google's export `text` gives the unit it reads as, paired by
    their readings in order; empty where there is no export."""
    if text is None:
        return {}
    us = md2gdoc.units(text)[0]
    ra, re_ = [md2gdoc.reading(u) for u in after], [md2gdoc.reading(u) for u in us]
    out = {}
    for tag, i1, i2, j1, _ in md2gdoc.matcher(ra, re_).get_opcodes():
        for k in range(i2 - i1) if tag == "equal" else ():
            m = _ITEM_NUMBER.match(us[j1 + k]["src"][0]) if us[j1 + k]["kind"][:2] == ("item", "ordered") else None
            if m:
                out[i1 + k] = int(m.group(2))
    return out


_MARK = re.compile(r"^([ \t>]*)([-*+])(?=[ \t]|$)")


def _remarked(was: str, now: str) -> collections.Counter:
    """The items of an md whose character alone an edit changed, `- a` to `* a`, which the reading does not hold: each
    by its reading and its new character."""
    ub, ua = md2gdoc.units(was)[0], md2gdoc.units(now)[0]
    out: collections.Counter = collections.Counter()
    ops = md2gdoc.matcher([md2gdoc.reading(u) for u in ub], [md2gdoc.reading(u) for u in ua]).get_opcodes()
    for tag, i1, i2, j1, _ in ops:
        for k in range(i2 - i1) if tag == "equal" else ():
            x, y = (_MARK.match(u["src"][0]) if u["kind"][0] == "item" and u.get("src") else None
                    for u in (ub[i1 + k], ua[j1 + k]))
            if x and y and x.group(2) != y.group(2):
                out[(md2gdoc.reading(ua[j1 + k]), y.group(2))] += 1
    return out


def outside(before: str, after: str, export: bool = False, numbers: tuple[str, str] | None = None,
            edit: tuple[str, str] | None = None) -> bool:
    """Whether a line changed outside the edited block. Units are paired by their reading; each pair that reads the
    same, and each run of lines between two such pairs (blank lines, and the start and end of the text), must keep
    its lines byte for byte, line ends included. With `export`, the texts are Google's exports of a gdoc and what
    the export writes by its own rules is left out (`GOOGLE_RENDERING`). With `numbers`, Google's exports of the gdoc
    before and after a gdoc edit, a numbered item of the md that changed only its number, the export's before to the
    export's after, is the edited list's (`_numbered_as`); and a fence left open that only gained its closing line,
    a unit the edit added right after it, is no line changed (`_fence_closed`). With `edit`, the md before and after
    an md edit, an item whose character alone the edit changed is the edit's own line (`_remarked`)."""
    ub, ua = md2gdoc.units(before)[0], md2gdoc.units(after)[0]
    lb, la = _lines(before), _lines(after)
    if export:
        lb, la = [rendered(x) for x in lb], [rendered(x) for x in la]
    rb, ra = [md2gdoc.reading(u) for u in ub], [md2gdoc.reading(u) for u in ua]
    pairs = [(i1 + k, j1 + k) for tag, i1, i2, j1, _ in md2gdoc.matcher(rb, ra).get_opcodes() if tag == "equal"
             for k in range(i2 - i1)]
    marked = _remarked(*edit) if edit is not None else collections.Counter()
    was_numbered, numbered = (_numbers(ub, numbers[0]), _numbers(ua, numbers[1])) if numbers else ({}, {})
    kept = {j for _, j in pairs}
    span = lambda u: u.get("map") or [0, 0]  # noqa: E731
    for i, j in pairs:
        (b0, b1), (a0, a1) = span(ub[i]), span(ua[j])
        mark = _MARK.match(la[a0]) if marked and a0 < a1 and ua[j]["kind"][0] == "item" else None
        if mark and marked[(ra[j], mark.group(2))] and \
                [_MARK.sub(r"\1" + mark.group(2), lb[b0], count=1), *lb[b0 + 1:b1]] == la[a0:a1]:
            marked[(ra[j], mark.group(2))] -= 1
            continue
        if lb[b0:b1] != la[a0:a1] and not (numbers is not None and (
                _numbered_as(ua[j], lb[b0:b1], la[a0:a1], numbered.get(j), was_numbered.get(i)) or
                _fence_closed(ub[i], ua[j], lb[b0:b1], la[a0:a1], j + 1 < len(ua) and j + 1 not in kept))):
            return True
    ends = [(-1, -1)] + pairs + [(len(ub), len(ua))]
    for (i, j), (i2, j2) in zip(ends, ends[1:]):
        if i2 != i + 1 or j2 != j + 1:
            continue  # a stretch the edit changed lies between them
        gb = (span(ub[i])[1] if i >= 0 else 0, span(ub[i2])[0] if i2 < len(ub) else len(lb))
        ga = (span(ua[j])[1] if j >= 0 else 0, span(ua[j2])[0] if j2 < len(ua) else len(la))
        if lb[gb[0]:gb[1]] != la[ga[0]:ga[1]]:
            return True
    return False


def read_units(text: str) -> list[tuple]:
    """What a reader reads in a text, unit by unit, as md2gdoc's closing check reads it (`units`, `reading`): each
    unit's kind (a code block's with its language, a list's first item with the number it starts at), then its
    words, spaces and marks with their styles and link."""
    us = md2gdoc.units(text)[0]
    out = []
    for u, h in zip(us, md2gdoc.held(us)):
        kind, tokens = md2gdoc.reading(u)
        extra = (u.get("info") or "",) if kind[0] == "code" else (h[0][2],) if h and h[0][:1] == ("item",) else ()
        out.append((("unit", kind, *extra), tuple(tokens)))
    return out


def _flat(us: list[tuple]) -> list:
    return [x for head, tokens in us for x in (head, *tokens)]


def _trimmed(a: list, b: list):
    """The opcodes of a against b, the common start and end cut first, so a long text with a short change is fast."""
    k = 0
    while k < min(len(a), len(b)) and a[k] == b[k]:
        k += 1
    e = 0
    while e < min(len(a), len(b)) - k and a[len(a) - 1 - e] == b[len(b) - 1 - e]:
        e += 1
    ops = [("equal", 0, k, 0, k)] if k else []
    for tag, i1, i2, j1, j2 in md2gdoc.matcher(a[k:len(a) - e], b[k:len(b) - e]).get_opcodes():
        ops.append((tag, i1 + k, i2 + k, j1 + k, j2 + k))
    if e:
        ops.append(("equal", len(a) - e, len(a), len(b) - e, len(b)))
    return ops


def _near(x: tuple, y: tuple) -> bool:
    """Two units one of which the other was made from: half their words or more the same."""
    xs, ys = [_text(t) for t in x[1]], [_text(t) for t in y[1]]
    return x[0] == y[0] and not xs and not ys or bool(xs and ys) and md2gdoc.matcher(xs, ys).ratio() >= 0.5


def _change(a: list[tuple], b: list[tuple]) -> tuple[list, list]:
    """What b deleted of a and what it inserted, each in order. Where units differ, each unit of a is paired in order
    with the next unit of b it is near (`_near`): in a pair its kind, if it changed, and the tokens that changed;
    a unit with no pair whole."""
    gone, new = [], []
    for tag, i1, i2, j1, j2 in _trimmed(a, b):
        if tag == "equal":
            continue
        j = j1
        for x in a[i1:i2]:
            k = next((k for k in range(j, j2) if _near(x, b[k])), None)
            if k is None:
                gone += _flat([x])
                continue
            new += _flat(b[j:k])
            y, j = b[k], k + 1
            if x[0] != y[0]:
                gone.append(x[0])
                new.append(y[0])
            for t, k1, k2, l1, l2 in _trimmed(list(x[1]), list(y[1])):
                if t != "equal":
                    gone += x[1][k1:k2]
                    new += y[1][l1:l2]
        new += _flat(b[j:j2])
    return gone, new


def _text(t) -> str:
    return t[0] if isinstance(t, tuple) else str(t)


def _pair_tokens(ta: tuple, tb: tuple) -> dict:
    """In two units paired, each token of `ta` and the token of `tb` with the same words where they stand."""
    out = {}
    for tag, i1, i2, j1, j2 in md2gdoc.matcher([_text(t) for t in ta], [_text(t) for t in tb]).get_opcodes():
        if tag == "equal" or tag == "replace" and i2 - i1 == j2 - j1:
            out.update(zip(range(i1, i2), range(j1, j2)))
    return out


def _in_terms(a: list[tuple], b: list[tuple]) -> list[tuple]:
    """`a` read unit for unit in `b`'s terms where the two already differ: units paired one for one in a stretch of
    as many units, and in a pair the kind and each token paired by its words. Positional: an item stands for the
    item it pairs with, never for another item that looks the same."""
    out = list(a)
    for tag, i1, i2, j1, j2 in md2gdoc.matcher(a, b).get_opcodes():
        if tag != "replace" or i2 - i1 != j2 - j1:
            continue
        for i, ((ha, ta), (hb, tb)) in enumerate(zip(a[i1:i2], b[j1:j2]), i1):
            pairs = _pair_tokens(ta, tb)
            out[i] = (hb, tuple(tb[pairs[k]] if k in pairs else t for k, t in enumerate(ta)))
    return out


def _carried(old: list, new: list, items: list) -> list:
    """New tokens that replaced old ones, with what the old ones already differed in (a style, a link's address)
    differing the same way: an edit made where the two sides differed keeps the target's form."""
    drop, add, links = set(), set(), {}
    for x, y in zip(old, new):
        if x != y and len(x) == 3 and len(y) == 3:
            drop |= set(x[1]) - set(y[1])
            add |= set(y[1]) - set(x[1])
            if x[2] != y[2]:
                links[x[2]] = y[2]
    if not (drop or add or links):
        return list(items)
    return [(t[0], frozenset((set(t[1]) - drop) | add), links.get(t[2], t[2])) if len(t) == 3 else t for t in items]


def _edited_in_terms(a0: list[tuple], t0: list[tuple], a1: list[tuple]) -> list[tuple]:
    """The edited side after the edit in the target's terms: what it kept of before as `t0` has it, a token that
    replaced one as `_carried` gives it, a unit split or joined from units with their kind as `t0` has it (each item
    that is one of before's, as `t0` has that one), and anything new as it is."""
    out: list[tuple] = []
    for tag, i1, i2, j1, j2 in _trimmed(a0, a1):
        if tag == "equal":
            out += t0[i1:i2]
        elif tag == "replace" and i2 - i1 == j2 - j1:
            for (ha, ta), (hn, tn), (ht, tt) in zip(a0[i1:i2], a1[j1:j2], t0[i1:i2]):
                tokens: list = []
                for t, k1, k2, l1, l2 in _trimmed(list(ta), list(tn)):
                    tokens += tt[k1:k2] if t == "equal" else _carried(ta[k1:k2], tt[k1:k2], tn[l1:l2]) \
                        if t == "replace" else tn[l1:l2]
                out.append((ht if hn == ha else hn, tuple(tokens)))
        else:
            same = {}
            for (ha, ta), (ht, tt) in zip(a0[i1:i2], t0[i1:i2]):
                same.setdefault(ha, ht)
                for x, y in zip(ta, tt):
                    same.setdefault(x, y)
            out += [(same.get(h, h), tuple(same.get(x, x) for x in ts)) for h, ts in a1[j1:j2]]
    return out


def same_change(edited_before: str, edited_after: str, target_before: str, target_after: str) -> bool:
    """Whether the target side changed, as a reader reads it, as the edited side changed: the same units and tokens
    deleted and inserted, in the same order. What already differed between the two sides before the edit is read
    in the target's terms where it stands (`_in_terms`), and so is what the edit made of it (`_edited_in_terms`); a
    difference the edit made is never excused."""
    a0, a1, b0, b1 = (read_units(t) for t in (edited_before, edited_after, target_before, target_after))
    t0 = _in_terms(a0, b0)
    return _change(t0, _edited_in_terms(a0, t0, a1)) == _change(b0, b1)


def reads(target_before: str, edited_before: str, edited_after: str, target_after: str) -> str | None:
    """`left()` of tests/test_writer.py with the target side as its Doc: None when the target after the sync reads
    as the edited side after the edit, except where the two already differed; else what is wrong."""
    try:
        return _writer().left(target_before, edited_before, edited_after, target_after)
    except Exception as e:  # noqa: BLE001 - a fact, never hidden
        return f"the comparison failed: {type(e).__name__}"


NO_EDIT = "the edit changed nothing in the gdoc"


def judge_gdoc(f: dict) -> str:
    """The verdict of a gdoc edit, from its facts. `no edit` is not a miss: it is counted with the edits not run."""
    if f["exit"] == 2:
        return "conflict"
    if f["exit"] != 0:
        return "stopped"
    if not f.get("quiet_after", True):
        return "md unexpected"
    if not f["export_changed"]:
        return "md unexpected" if f["md_changed"] else "not seen" if f.get("gdoc_changed_by_edit", True) else \
            "no edit"
    if not f["md_changed"]:
        return "md not changed"
    if (f["md_reads_as_gdoc"] or f["md_same_change"]) and not f["md_outside_changed"]:
        return "as expected"
    return "md unexpected"


def gdoc_edit(export: str, after: str, md0: str, md1: str, code: int, quiet: bool = True,
              gdoc_changed: bool = True) -> dict:
    """The facts and the verdict of a gdoc edit, from Google's export before and after the edit, the md before and
    after the sync, the sync's exit code, whether the sync after it was quiet, and whether the edit changed the
    gdoc at all (its `documents.get`, the revision aside). examples.py `summary()` gives its verdict by this too."""
    f = {"exit": code, "quiet_after": quiet, "gdoc_changed_by_edit": gdoc_changed, "export_changed": export != after,
         "md_changed": md1 != md0}
    msg = reads(md0, export, after, md1)
    f["md_reads_as_gdoc"], f["reads_wrong"] = msg is None, msg
    f["md_same_change"] = same_change(export, after, md0, md1)
    f["md_lines_changed"], f["export_lines_changed"] = lines_changed(md0, md1), lines_changed(export, after)
    f["md_outside_changed"] = outside(md0, md1, numbers=(export, after))
    f["verdict"] = judge_gdoc(f)
    return f


def same_gdoc(get: dict, after_get: dict) -> bool:
    """Two `documents.get` of a gdoc that hold the same, the revision aside."""
    def held(g):
        return json.dumps({k: v for k, v in g.items() if k != "revisionId"}, sort_keys=True)
    return held(get) == held(after_get)


def refusal(printed: str) -> str | None:
    """PD-006's refusal as the sync printed it, the block and why it is not rewritten, else None."""
    m = re.search(rf"{re.escape(md2gdoc.BLOCK_REFUSED)}\. The block it is in, (.*?), could not be rewritten either: "
                  rf"(.*?)\. Nothing was written", printed, re.S)
    return f"{m.group(1)}: {m.group(2)}" if m else None


def judge_md(f: dict) -> str:
    """The verdict of an md edit, from its facts."""
    if f["exit"] == 2:
        return "conflict"
    if f["exit"] != 0:
        return "refused" if f.get("refusal") else "stopped"
    if f["whole_replace"]:
        return "whole replace"
    if not f.get("quiet_after", True):
        return "gdoc unexpected"
    if (f["gdoc_reads_as_md"] or f["gdoc_same_change"]) and not f["gdoc_outside_changed"] and \
            not f["md_changed_by_sync"]:
        return "as expected"
    if not f["gdoc_changed"]:
        return "gdoc not changed"
    return "gdoc unexpected"


def request_chars(batches: list) -> tuple[int, int]:
    """The characters the write's requests deleted and inserted, as UTF-16 units of the Doc."""
    deleted = inserted = 0
    for batch in batches:
        for r in batch:
            if "deleteContentRange" in r:
                rng = r["deleteContentRange"]["range"]
                deleted += rng["endIndex"] - rng["startIndex"]
            if "insertText" in r:
                inserted += len(r["insertText"]["text"].encode("utf-16-le")) // 2
    return deleted, inserted


def edit_of(row) -> dict:
    import test_roundtrip as T  # noqa: PLC0415
    c = T.RECORDS[row[0]]
    if row[2] == "doc":
        return c["raw"]["observed"]["edits"][row[1]]["edit"]
    return c["tool"]["observed"]["file_edits"][row[1]]["edit"]


def facts(row, folder) -> dict:
    """The facts of one edit: run by `user_outcome`, read from what `Watched` kept. With a footer, the goal is judged
    on what stands above it, and the footer by `Footing.wrong`."""
    W = _writer()
    cid, eid, side, file_text, _, export, _, after = row
    e = edit_of(row)
    f = {"case": cid, "family": cid[:2], "edit": eid, "kind": e["kind"], "target": e["target"],
         "side": "gdoc" if side == "doc" else "md", "size": len(file_text)}
    folder.steps, folder.footing = [], None
    how = W.user_outcome(row, folder)
    f["way"] = how
    if how.startswith(("not run", "not modelled", "init", "the first sync", "crash")):
        f.update(verdict="not run", not_run=how)
        return f
    s = folder.steps[2]
    footer = folder.footing is not None
    cut, cut_md = (above, md_above) if footer else (lambda text: text,) * 2
    f["exit"] = s["code"]
    f["quiet_after"] = "not quiet" not in how
    f["printed"] = s["out"][-400:]
    f["refusal"] = refusal(s["out"])
    f["footer_wrong"] = next((x["footer_wrong"] for x in folder.steps if x.get("footer_wrong")), None)
    if side == "doc":
        md0, md1 = cut_md(s["md_before"]), cut_md(s["md_after"])
        if footer:
            export, after = cut(folder.steps[0]["gdoc_after"]), cut(s["gdoc_before"])
        f["where"] = e.get("where")
        f.update(gdoc_edit(export, after, md0, md1, s["code"], f["quiet_after"], not same_gdoc(row[4], row[6])))
        f["gdoc_written"] = bool(s["writes"])
        f["md_before"], f["export_before"], f["export_after"], f["md_after"] = md0, export, after, md1
        if f["verdict"] == "no edit":
            f["not_run"] = NO_EDIT
    else:
        g0, g1, md_edited = cut(s["gdoc_before"]), cut(s["gdoc_after"]), cut_md(s["md_before"])
        if footer:
            file_text = cut_md(folder.steps[0]["md_after"])
            f["empties"] = folder.footing.empties() if s["writes"] else 0
        f["whole_replace"] = "update" in s["writes"]
        f["gdoc_changed"] = g1 != g0
        # the blank lines right above the footer are the footer's: md2gdoc leaves one, whatever an edit left there
        f["md_changed_by_sync"] = parts(s["md_after"])[0].rstrip("\r\n") != parts(s["md_before"])[0].rstrip("\r\n") \
            if footer else s["md_after"] != md_edited
        # after a whole replace the gdoc is the markdown sent, which the model never read: no comparison
        msg = reads(g0, file_text, md_edited, g1) if not f["whole_replace"] else None
        f["gdoc_reads_as_md"] = None if f["whole_replace"] else msg is None
        f["reads_wrong"] = msg
        f["gdoc_same_change"] = None if f["whole_replace"] else same_change(file_text, md_edited, g0, g1)
        f["gdoc_lines_changed"], f["md_edit_lines_changed"] = lines_changed(g0, g1), lines_changed(file_text,
                                                                                                    md_edited)
        f["gdoc_outside_changed"] = outside(g0, g1, export=True, edit=(file_text, md_edited)) \
            if not f["whole_replace"] else None
        f["requests_deleted"], f["requests_inserted"] = request_chars(s["batches"])
        f["verdict"] = judge_md(f)
        f["md_before"], f["md_edited"], f["export_before"], f["export_after"], f["md_after"] = \
            file_text, md_edited, g0, g1, cut_md(s["md_after"])
    if f["footer_wrong"] and f["verdict"] not in OUT:
        f["verdict"] = "footer wrong"
    return f


_FOLDERS: list = []
_ROWS: list = []


def _init():
    _FOLDERS[:] = [Watched(), Watched(footer=True)]


def _one(k: int) -> dict:
    """The facts of one edit on a gdoc with no footer, and under `footer` those on a gdoc with one."""
    f = facts(_ROWS[k], _FOLDERS[0])
    if f["verdict"] != "not run":
        f["footer"] = facts(_ROWS[k], _FOLDERS[1])
    return f


def run_all(only=None, jobs: int | None = None) -> list[dict]:
    """Every row of `user_rows()`, or those whose case and edit are in `only`, in parallel processes."""
    global _ROWS
    W = _writer()
    _ROWS = [r for r in W.user_rows() if only is None or (r[0], r[1]) in only or r[0] in only]
    try:
        ctx = multiprocessing.get_context("fork")  # the workers inherit the record, loaded once
    except ValueError:  # no fork, as on Windows: every row in this process, one after another
        _init()
        return [_one(k) for k in range(len(_ROWS))]
    with ctx.Pool(jobs or os.cpu_count(), initializer=_init) as pool:
        return pool.map(_one, range(len(_ROWS)), chunksize=8)


# ---- the words of the page

# What an edit does, by its record `kind` where one id has several kinds, else by its id. One in neither keeps its
# `kind`.
EDIT_WORDS = {
    "D01": "a word changed", "D02": "a word changed", "D03": "a line added by Enter after a line",
    "D04": "a paragraph added by Enter after a paragraph", "D05": "a line deleted",
    "D06": "a line split in two by Enter", "D07": "a line joined to the next",
    "D08": "a paragraph added at the start of the gdoc", "D09": "a paragraph added at the end of the gdoc",
    "D10": "bold applied", "D11": "bold applied", "D12": "a line split in two by Shift+Enter",
    "D13": "a line split in two by Shift+Enter", "D14": "text typed right after the code block's opening mark",
    "D15": "text typed right before the code block's opening mark", "D16": "a line added by Enter after the last line",
    "D17": "text typed in the middle of a line", "D18": "a paragraph deleted",
    "D19": "a paragraph split in two by Enter", "D20": "a paragraph joined to the next",
    "D21": "a line added by Shift+Enter after a line", "D22": "a line added by Shift+Enter after the last line",
    "D23": "the whole code block deleted", "D25": "italic applied", "D26": "strikethrough applied",
    "D27": "a link put on a word", "D28": "the font Roboto Mono put on a word", "D29": "red text colour applied",
    "D30": "a paragraph made Heading 2", "D31": "a heading made normal text", "D32": "a paragraph made Title",
    "D33": "a paragraph indented", "D34": "a paragraph made a bullet", "D35": "the bullet taken off an item",
    "D36": "a table row inserted", "D37": "a table row deleted", "D38": "a table column inserted",
    "D39": "a table inserted at the end", "D40": "an image inserted at the end",
    "D41": "a footnote made at the end of a paragraph", "D42": "a page break inserted at the end",
    "D43": "a section break inserted at the end", "D44": "everything in the gdoc deleted",
    "D70": "a word changed, then `pull` (run here as `sync`)", "D90": "text typed on a blank line",
    "D91": "a first line typed in an empty code block", "D92": "text typed between two code blocks back to back",
    "delete the footnote's number in the text": "the footnote's number deleted",
    "delete the image": "the image deleted",
    "F01": "a word changed", "F02": "a word changed", "F03": "a line added after a line",
    "F04": "a paragraph added after a paragraph", "F05": "a line deleted", "F06": "a line split in two",
    "F07": "a line joined to the next", "F08": "a paragraph added at the start of the md",
    "F09": "a paragraph added at the end of the md", "F10": "bold applied", "F11": "a line added after the last line",
    "F12": "a line deleted", "F13": "a line split in two", "F14": "two lines of a paragraph joined",
    "F15": "a line joined to whatever follows it", "F21": "a new code block added at the end",
    "F22": "a whole fenced code block deleted", "F23": "an open box ticked", "F24": "a ticked box unticked",
    "F25": "an open box made resolved", "F26": "a resolved box ticked", "F27": "a code block's language changed",
    "F28": "one backslash escape removed", "F29": "a paragraph of markup characters added",
    "F30": "a paragraph made a heading", "F31": "a paragraph made a list item", "F32": "a heading made one level lower",
    "F33": "a bullet item made a numbered item", "F34": "a bullet's marker changed from - to *",
    "F35": "the last item indented one level", "F36": "a nested item moved out one level",
    "F37": "a line swapped with the next", "F38": "a paragraph moved to the end",
    "F39": "a word changed in the line that holds the unit", "F40": "a word changed and a paragraph added far apart",
    "F41": "everything in the md deleted", "F43": "two trailing spaces added to a line",
    "F44": "the first blank line doubled", "F70": "a word changed, then `push` (run here as `sync`)",
    "change a word of the footnote's text": "a word of the footnote's text changed",
    "change the image's alternative text": "the image's alternative text changed",
}

# Where an edit is made, by its record `target`: the thing named, and the words before it.
TARGET_WORDS = {
    "code": "inside a code block", "prose": "in a plain paragraph", "heading": "in a heading",
    "list item": "in a list item", "task item": "in a task item", "task box": "in a task item's box",
    "table cell": "in a table cell", "quote": "in a block quote", "paragraph": "in a paragraph",
    "text": "in a paragraph of mixed characters", "emphasis": "in italic or bold text",
    "strikethrough": "in struck-through text", "code span": "in inline code", "link": "in a link",
    "image": "in an image", "footnote": "in a footnote", "alert": "in an alert", "math": "in math", "HTML": "in HTML",
    "HTML block": "in an HTML block", "HTML comment": "in an HTML comment", "inline HTML": "in inline HTML",
    "entity": "in an entity", "escape": "in a backslash escape", "front matter": "in front matter",
    "mark": "at a code block's edge", "document": "", "structure": "", "container": "",
    "prose and what follows": "in a plain paragraph", "prose and the document": "",
}
# A family's name on the page, where its name in cases.py is not the page's word.
FAMILY_WORDS = {"html": "HTML", "empty file": "empty md", "file group": "md group"}


def family_words() -> dict:
    import cases  # noqa: PLC0415
    return {f["id"]: FAMILY_WORDS.get(name, name) for name, f in cases.FEATURES.items()}


def named(eid: str, kind: str, target: str) -> tuple[str, str]:
    """The edit in plain words, and where it is made, unless the edit's words already name the thing it is made in
    (an item, a paragraph, a code block); the cases it was seen in tell the rest."""
    what = EDIT_WORDS.get(kind) or EDIT_WORDS.get(eid) or kind
    where = TARGET_WORDS.get(target, f"in {target}")
    thing = re.sub(r"^(inside|in|at) (a |an )?", "", where).split(" ")[-1]
    return what, ("" if thing and re.search(rf"\b{re.escape(thing)}\b", what) else where)


# The order of the four groups: text typed, added or deleted; split or join; styles; inserted objects.
STYLE_OPS = ("bold", "style", "para_style", "bullets", "no_bullets")
STYLE_FILE = ("F10", "F27", "F30", "F31", "F32", "F33", "F34", "F35", "F36", "F23", "F24", "F25", "F26")


def group_of(r: dict) -> int:
    eid, kind = r["edit"], r["kind"]
    if r["target"] == "structure":
        return 3
    if eid in STYLE_FILE or kind.startswith(("a formatting change", "the prose paragraph made", "the heading's",
                                             "the bullet taken", "the prose paragraph indented")):
        return 2
    if re.search(r"\b(split|join)", kind):
        return 1
    return 0


def key_of(side: str, kind: str, target: str, verdict: str, group: str = "") -> str:
    return ("g-" if side == "gdoc" else "m-") + hashlib.sha1(
        "\x1f".join((side, kind, target, verdict, group)).encode()).hexdigest()[:6]


# ---- the groups: the rows Chad answers, each a rule on one missed edit's facts. Grouped by the session with Chad on
# 2026-12-11; every miss falls in exactly one (`group_of_miss` fails loudly otherwise). An md edit's rule reads the
# reason the sync printed for its whole replace (`printed`), since PD-006 the reason its refusal gives the edit is not
# written in place, the same words, last in what it prints.

HOLE_END = "the Doc's last paragraph deleted, a range to the body's end"
HOLE_SAID = md2gdoc.HOLE.split("{}")[1]  # a hole's words since PT-087; "hole W" in the records before it
NO_REQUEST = "no request writes"
LIST_SHAPES = ("a list's bullet or number", "a blank line between two items")
STYLES_DOC = ("D10", "D25", "D26", "D27", "D28", "D29")
_FENCE = re.compile(r"^ *(`{3,}|~{3,})")


def _crlf_mixed(md: str) -> bool:
    """The md holds a CR, and not every line end of it is a CRLF: old-Mac line ends, or mixed ones."""
    crlf = md.count("\r\n")
    return "\r" in md and (md.count("\r") != crlf or md.count("\n") != crlf)


def in_code(r: dict) -> bool:
    """The edit's word is in a code block: its target is one, or the word stands on a line inside a fenced block of
    Google's export before the edit (math the export shows as a code block)."""
    if r["target"] == "code":
        return True
    word, close = r.get("where") or "", None
    for line in r.get("export_before", "").split("\n"):
        m = _FENCE.match(line)
        if close:
            if m and m.group(1)[0] == close[0] and len(m.group(1)) >= len(close) and not line.strip(" `~"):
                close = None
            elif word and word in line:
                return True
        elif m:
            close = m.group(1)
    return False


GROUPS = (  # (row id, side, what causes it or the edit and where, the rule)
    # M1: the sync printed that no recorded case proves a request (since gate round 1 of plan step 4, in plain words:
    # md2gdoc has not yet seen Google apply it), or that the writer is not proven
    ("M1", "md", "md2gdoc will not send a request no recorded case has proven, and refuses the edit",
     lambda r: any(x in r["printed"] for x in ("no recorded case proves", "the writer is not proven for",
                                               "has not yet seen Google apply the request it would need there"))),
    # M2: the sync printed a hole of the design (HOLE_SAID, before PT-087 "hole W"), but not M3's
    ("M2", "md", "a hole the design names (PD-005, holes W2, W3, W5, W8): the first block of the gdoc, a block "
                 "deleted between two it kept apart, a hard line break, a table added or deleted, a table's header "
                 "row deleted or a row of a table of merged cells, a nested or moved list item",
     lambda r: ("hole W" in r["printed"] or HOLE_SAID in r["printed"]) and HOLE_END not in r["printed"]),
    # M3: the sync printed the hole of the gdoc's last paragraph deleted by a range to the body's end
    ("M3", "md", "the md edit takes away the last paragraph of the gdoc; most often a line joined to the last "
                 "line after it, then everything in the md deleted",
     lambda r: HOLE_END in r["printed"]),
    # M4a: the sync printed that no request writes a list's bullet or number, or a blank line between two items
    ("M4a", "md", "a list change md2gdoc has no measured request for: a bullet made a number, a marker changed, a "
                  "blank line between two items",
     lambda r: NO_REQUEST in r["printed"] and any(x in r["printed"] for x in LIST_SHAPES)),
    # M4b: the sync printed that no request writes something other than M4a's
    ("M4b", "md", "a change md2gdoc has no request for: a code block's language, white space, front matter",
     lambda r: NO_REQUEST in r["printed"] and not any(x in r["printed"] for x in LIST_SHAPES)),
    # M5: the sync printed that the gdoc's paragraphs do not read as its export's units
    ("M5", "md", "the gdoc's paragraphs do not pair with its export",
     lambda r: "do not read as its export's units" in r["printed"]),
    # M6: the sync printed that no literal form is measured for the new block there (PT-066 plan step 7 built the
    # literal form where pilot 9 and the live run's W6 measured it; until then "the literal form is not built")
    ("M6", "md", "a new or moved code block, rule or quote where no literal form of it is measured",
     lambda r: "no literal form of it is measured there" in r["printed"]),
    # M7: the sync printed that no request writes a footnote (M5's until the Doc's footnote texts paired, PT-066)
    ("M7", "md", "a footnote's mark or text changed, deleted or written beside: no request writes a footnote",
     lambda r: "no request of the writer writes one" in r["printed"] and "a footnote" in r["printed"]),
    # G1: not seen, a style applied to a word in a code block (`in_code`)
    ("G1", "gdoc", "a style applied inside a code block: bold, italic, strikethrough, link, font, colour",
     lambda r: r["verdict"] == "not seen" and r["edit"] in STYLES_DOC and in_code(r)),
    # G2: stopped, everything in the gdoc deleted (D44)
    ("G2", "gdoc", "everything in the gdoc deleted", lambda r: r["verdict"] == "stopped" and r["edit"] == "D44"),
    # G14: md unexpected, an item deleted (D05) or its bullet taken off (D35) in a list, md's line ends not mixed
    ("G14", "gdoc", "an item deleted from, or taken out of, a numbered list: the md keeps its old numbers",
     lambda r: r["verdict"] == "md unexpected" and r["edit"] in ("D05", "D35") and r["target"] == "list item"
     and not _crlf_mixed(r["md_before"])),
    # G3: not seen, a red text colour (D29) not in a code block, or a paragraph indented (D33)
    ("G3", "gdoc", "a red text colour outside a code block, or a paragraph indented",
     lambda r: r["verdict"] == "not seen" and (r["edit"] == "D29" and not in_code(r) or r["edit"] == "D33")),
    # G4: not seen, the break after a paragraph or a line deleted (D20, D07)
    ("G4", "gdoc", "the break between a paragraph and the block after it deleted",
     lambda r: r["verdict"] == "not seen" and r["edit"] in ("D20", "D07")),
    # G5: not seen, any other style (D10, D25-D28) not in a code block
    ("G5", "gdoc", "a style applied outside a code block, which changed the gdoc but not its export",
     lambda r: r["verdict"] == "not seen" and r["edit"] in STYLES_DOC[:-1] and not in_code(r)),
    # G6: conflict, a footnote made (D41)
    ("G6", "gdoc", "a footnote made in the gdoc", lambda r: r["verdict"] == "conflict" and r["edit"] == "D41"),
    # G7: conflict in an HTML or front matter case, not D41
    ("G7", "gdoc", "an edit in or beside HTML (an HTML block, a comment, or a paragraph that holds inline HTML), or "
                   "inside front matter",
     lambda r: r["verdict"] == "conflict" and r["family"] in ("HT", "FM") and r["edit"] != "D41"),
    # G8: conflict in a heading case, not D41
    ("G8", "gdoc", "a paragraph joined to the heading after it, a heading joined to the next line, or a heading made "
                   "normal text",
     lambda r: r["verdict"] == "conflict" and r["family"] == "HD" and r["edit"] != "D41"),
    # G9: every other conflict
    # (until PT-066 plan step 4.2 also a whole code block deleted, text typed at the edge of an empty code block, a
    # paragraph added after a code block left open, a word changed in a link, a table column inserted, a footnote
    # line joined, an edit in a code block left open in an item, CB-397; and row G8, a heading joined or made text)
    ("G9", "gdoc", "a conflict because md2gdoc could not place the gdoc's change in the md: any edit in lines the md "
                   "writes with `&nbsp;`, which Google's export writes as spaces (CB-505); a line added in a table "
                   "cell beside `\\|` in a code span, which the export writes bare (TB-004); a line deleted that holds "
                   "a footnote the md names, `[^named]` (FN-002)",
     lambda r: r["verdict"] == "conflict" and r["family"] not in ("HT", "FM", "HD") and r["edit"] != "D41"),
    # G10: md unexpected, where the md before held a CR and its line ends were not all CRLF
    ("G10", "gdoc", "any gdoc edit, where the md has mixed or old-Mac line ends",
     lambda r: r["verdict"] == "md unexpected" and _crlf_mixed(r["md_before"])),
    # G12: md not changed, a page break (D42) or a section break (D43) inserted
    # (with a footer the break is not the gdoc's last, and the export does not show it: not seen)
    ("G12", "gdoc", "a page break or section break inserted",
     lambda r: r["verdict"] in ("md not changed", "not seen") and r["edit"] in ("D42", "D43")),
    # G13: every other md not changed
    ("G13", "gdoc", "a paragraph joined to the alert or quote after it, or a table cell split in two",
     lambda r: r["verdict"] == "md not changed" and r["edit"] not in ("D42", "D43")),
    # G11: every other md unexpected (today EN-004-D03 alone; its name says that edit)
    ("G11", "gdoc", "a line added after a line of escaped characters: Google's export bolds the added line, the md "
                    "does not",
     lambda r: r["verdict"] == "md unexpected" and not _crlf_mixed(r["md_before"])
     and not (r["edit"] in ("D05", "D35") and r["target"] == "list item")),
)
GROUP_IDS = [g[0] for g in GROUPS]

# Chad's answers of 2026-12-11 (log record PLR-20261211-05), written into a page that has no row of that id yet;
# after that the page's own Answer cells win.
SEED = {"M1": "fix", "M2": "fix", "M4a": "fix", "M4b": "low", "M5": "fix", "M6": "fix", "G1": "low", "G2": "accept",
        "G3": "accept", "G4": "low", "G6": "low", "G7": "low", "G8": "fix", "G9": "fix",
        "G10": "accept"}
# The case families whose missed edits of a row wait for PT-076, after 0.2.0, by PLR-20261215-03 (PT-066, the plan of
# 2026-12-15): HTML, front matter and footnotes; the row keeps its answer for the rest.
MOVED = {"M5": ("HT", "FM"), "M7": ("FN",)}
OUT = ("not run", "no edit")  # verdicts counted with the edits not run, never a miss


def footed(rows: list[dict]) -> list[dict]:
    """Each edit's facts on a gdoc with a footer; those with none where the edit was run on neither."""
    return [r.get("footer", r) for r in rows]


def misses(rows: list[dict], side: str) -> list[dict]:
    return [r for r in rows if r["side"] == side and r["verdict"] not in OUT + ("as expected",)]


def group_of_miss(r: dict) -> str:
    """The one group a missed edit falls in; SystemExit when it falls in none or in two."""
    found = [gid for gid, side, _, rule in GROUPS if side == r["side"] and rule(r)]
    if len(found) != 1:
        raise SystemExit(f"{r['case']}-{r['edit']} ({r['side']} edit, `{r['verdict']}`) falls in "
                         f"{'no group' if not found else 'the groups ' + ', '.join(found)}: change a rule in GROUPS")
    return found[0]


def table_rows(rows: list[dict], side: str) -> list[dict]:
    """The detail rows of one side that miss the goal, grouped by edit kind, target, verdict and group."""
    fam = family_words()
    have = collections.defaultdict(set)  # the families in which each edit kind and target was run
    for r in rows:
        if r["side"] == side and r["verdict"] not in OUT:
            have[(r["kind"], r["target"])].add(r["family"])
    groups = collections.defaultdict(lambda: ([], []))  # the misses with no footer, and those with one
    for n, run in enumerate((rows, footed(rows))):
        for r in misses(run, side):
            groups[(r["kind"], r["target"], r["verdict"], group_of_miss(r))][n].append(r)
    out = []
    for (kind, target, verdict, gid), (bare, foot) in groups.items():
        rs = bare or foot
        fams = sorted({r["family"] for r in rs})
        what, where = named(rs[0]["edit"], kind, target)
        cases = "any case" if set(fams) == have[(kind, target)] and len(fams) > 1 else \
            ", ".join(fam.get(f, f) for f in fams) + " cases"
        name = " ".join(x for x in (what, where) if x) + f" ({cases})"
        ex = min(rs, key=lambda r: (r["size"], r["case"], r["edit"]))
        out.append({"key": key_of(side, kind, target, verdict, gid), "name": name, "verdict": verdict,
                    "count": len(bare), "footer": len(foot), "example": f"{ex['case']}-{ex['edit']}", "group": gid,
                    "what": what,
                    "order": group_of(rs[0])})
    out.sort(key=lambda t: (GROUP_IDS.index(t["group"]), t["order"], -t["count"], t["name"], t["verdict"]))
    keys = [t["key"] for t in out]
    if len(set(keys)) != len(keys):
        raise SystemExit("two rows share a key: make the key longer")
    return out


def group_rows(rows: list[dict], side: str) -> list[dict]:
    """The rows Chad answers: one for each group of the side, in GROUPS's order, with its edits and example."""
    members = collections.defaultdict(lambda: ([], []))  # the misses with no footer, and those with one
    for n, run in enumerate((rows, footed(rows))):
        for r in misses(run, side):
            members[group_of_miss(r)][n].append(r)
    out = []
    for gid, gside, words, _ in GROUPS:
        bare, foot = members.get(gid, ([], []))
        rs = bare or foot
        if gside != side or not rs:  # a group no miss falls in is not shown
            continue
        ex = min(rs, key=lambda r: (r["size"], r["case"], r["edit"]))
        kinds = collections.Counter(named(r["edit"], r["kind"], r["target"])[0] for r in rs)
        typical = "; ".join(k for k, _ in sorted(kinds.items(), key=lambda x: (-x[1], x[0]))[:3])
        out.append({"id": gid, "words": words, "count": len(bare), "footer": len(foot), "typical": typical,
                    "verdicts": ", ".join(f"`{v}`" for v in sorted({r["verdict"] for r in bare + foot})),
                    "example": f"{ex['case']}-{ex['edit']}"})
    return out


def footer_only(rows: list[dict], side: str) -> list[dict]:
    """The edits that meet the goal with no footer and miss it with one, by row, edit and reason."""
    groups = collections.defaultdict(list)
    for r in rows:
        f = r.get("footer", r)
        if r["side"] == side and r["verdict"] == "as expected" and f["verdict"] not in OUT + ("as expected",):
            what, where = named(f["edit"], f["kind"], f["target"])
            why = (f.get("refusal") or "").split(": ")[-1] or "as its row says"
            groups[(group_of_miss(f), what if side == "md" else f"{what} {where}".strip(), why)].append(f)
    out = [{"group": gid, "name": name, "why": why, "count": len(fs),
            "edits": ", ".join(f"{f['case']}-{f['edit']}" for f in fs)} for (gid, name, why), fs in groups.items()]
    return sorted(out, key=lambda t: (GROUP_IDS.index(t["group"]), -t["count"], t["name"], t["why"]))


ANSWER = re.compile(r"^\| *(M\d+[ab]?|G\d+) *\|.*\|([^|\n]*)\|[ \t]*$", re.M)


def answers_of(text: str) -> dict:
    """The Answer cell of each group row the page on disk holds, by row id, an empty one included; the detail below
    `## Detail` has no Answer column and is not read."""
    top = text.split("\n## Detail", 1)[0]
    return {m.group(1): m.group(2).strip() for m in ANSWER.finditer(top)}


GOAL_FILE = ROOT / "chadkit" / "work" / "PT-062.md"
RULE_GDOC = ("the edit reaches the md: the md after the sync reads as the gdoc after the edit, except where the two "
             "already differed before it, and no md line outside the edited block changed.")
RULE_MD = ("the gdoc after the sync reads as the md after the edit, except where the two already differed before it, "
           "and the sync wrote no whole replace, left the md as the edit left it and changed nothing in the gdoc "
           "outside the edited block.")


def goal() -> list[str]:
    """Chad's Updated Goal in chadkit/work/PT-062.md, as it stands there, quoted."""
    text = GOAL_FILE.read_text(encoding="utf-8").split("## Updated Goal by Chad\n", 1)[1]
    text = text.split("\nAlso see", 1)[0].strip("\n")
    return [("> " + line).rstrip() for line in text.split("\n")]


def counts(rows: list[dict], side: str) -> tuple[int, int, int, collections.Counter]:
    rs = [r for r in rows if r["side"] == side]
    run = [r for r in rs if r["verdict"] not in OUT]
    meet = sum(r["verdict"] == "as expected" for r in run)
    return len(run), meet, len(run) - meet, collections.Counter(r["not_run"] for r in rs if r["verdict"] in OUT)


# Why an edit was not run, in the page's words, by what `user_outcome` returned.
NOT_RUN_WORDS = {
    "not modelled: the model's export is not the recorded one": "the model of the gdoc does not export what Google "
                                                                "exported",
    "not modelled: an image in the Doc": "an image in the gdoc, which the model does not hold",
    "not run: a footer in the case's file, which init cuts off and the recorded import holds": "a footer in the "
                                                                                                "case's md",
    "not run: a control character in the file, which R9 refuses before any call (PT-088; `ControlCharacters`)":
        "a control character in the case's md, which md2gdoc refuses before any call to Google",
}

LEGEND = {  # each verdict word the tables may show
    "not seen": "Google's export of the gdoc did not change with the edit, though the gdoc did, so md2gdoc had "
                "nothing to read",
    "md not changed": "the md did not change, though Google's export of the gdoc did",
    "md unexpected": "the md changed otherwise than the edit, or the sync after it was not quiet",
    "gdoc not changed": "the gdoc did not change",
    "gdoc unexpected": "the gdoc changed otherwise than the edit, the sync changed the md above the footer, or the "
                       "sync after it was not quiet",
    "whole replace": "the sync replaced the whole gdoc",
    "footer wrong": "the footer, in the gdoc or the md, is not there once, last and as before but for its time",
    "conflict": "the sync stopped for a person to choose; the md holds both versions",
    "refused": "the sync refused the edit and wrote nothing: md2gdoc wrote it neither in place nor by rewriting the "
               "block that holds it (PD-006), most often because the rewrite needs a request no recorded or live "
               "case proves yet",
    "stopped": "the sync refused, or stopped with an error",
}


def _para(text: str) -> list[str]:
    return textwrap.wrap(text, 120, break_on_hyphens=False, break_long_words=False)


def _bullet(text: str) -> list[str]:
    return textwrap.wrap(text, 120, initial_indent="- ", subsequent_indent="  ", break_on_hyphens=False,
                         break_long_words=False)


def page(rows: list[dict], old: str = "") -> str:
    """The page's text, with each answer of the page on disk kept by its row id (`SEED` where it has none)."""
    kept = {**SEED, **answers_of(old)}
    reasons, table = collections.Counter(), []
    for side in ("gdoc", "md"):
        n, meet, miss, why = counts(rows, side)
        reasons.update(NOT_RUN_WORDS.get(k, k) for k in why.elements())
        unseen = sum(r["verdict"] == "not seen" for r in misses(rows, side))
        table.append(f"| {side} edits | {n} | {meet} | {miss} | {unseen} | {sum(why.values())} |")
    for side in ("gdoc", "md"):
        n, meet, miss, why = counts(footed(rows), side)
        unseen = sum(r["verdict"] == "not seen" for r in misses(footed(rows), side))
        table.append(f"| {side} edits, with a footer | {n} | {meet} | {miss} | {unseen} | {sum(why.values())} |")
    why = "; ".join(f"{k} ({v})" for k, v in sorted(reasons.items(), key=lambda x: (-x[1], x[0])))
    out = ["# Where a sync misses the 0.2.0 goal", ""]
    out += _para("This page is for Chad, deciding what release 0.2.0 fixes. It holds every edit of the round-trip "
                 "record, made in the gdoc or in the md and synced with the commands a user runs, checked against "
                 "the goal of release 0.2.0, in [chadkit/work/PT-062.md](../chadkit/work/PT-062.md):") + [""]
    out += goal() + [""]
    out += _para("A gdoc edit meets the goal when " + RULE_GDOC) + [""]
    out += _para("An md edit meets the goal when " + RULE_MD) + [""]
    out += ["What this rests on:", ""]
    out += _bullet("md2gdoc runs on a model of the gdoc, not on Google: each edit once with no footer and once with "
                   "the footer `init` adds, the `With a footer` columns, judged on the text above it.")
    footers = [f for f in footed(rows) if f.get("footer_wrong")]
    out += _bullet(f"The footer itself was wrong after {len(footers)} syncs." if footers else
                   "The footer was right after every sync: there once, last, in both, with nothing but its time "
                   "changed.")
    left = [f for f in footed(rows) if f["verdict"] == "as expected" and f.get("empties", 0) > 0]
    if left:
        n = sorted({f["empties"] for f in left})
        ex = min(left, key=lambda f: (f["size"], f["case"], f["edit"]))
        out += _bullet(f"The rule does not see empty paragraphs: {len(left)} md edits counted as meeting the goal "
                       f"leave {n[0]}{f' to {n[-1]}' if n[1:] else ''} above the footer that Google's import of the md "
                       f"does not hold, {sum(f['edit'] == 'F41' for f in left)} of them everything in the md deleted "
                       f"({ex['case']}-{ex['edit']}).")
    out += ["- The rule uses md2gdoc's own reading of markdown, so the tool partly judges itself."]
    out += _bullet("A code block, rule or quote md2gdoc writes in its literal form, its lines as plain text, is read "
                   "as that block where the md holds it, as md2gdoc itself reads it back.")
    out += ["- On the md edit side it cannot see colour, font, indent or comments in the gdoc."]
    out += _bullet(f"{sum(reasons.values())} edits were not run: {why}.")
    out += ["- The Edits column counts how many cases the record holds, not how often a person makes that edit."]
    out += _bullet("The gate runs every edit ([test_content.py](test_content.py)) and fails on a loss: a miss that is "
                   "not a refusal, a conflict or a stopped sync and is not listed under its Detail line in "
                   "[missed.json](roundtrip/missed.json), an edit not run for a reason it is not listed under, "
                   "`footer wrong`, or an edit that could not be judged. It fails too when this page or that list is "
                   f"{OUT_OF_DATE}.") + [""]
    out += ["| Edits | Run | Meet the goal | Miss the goal | of which `not seen` | Not run |",
            "| --- | --- | --- | --- | --- | --- |"] + table + [""]
    out += _para("Each row below is one kind of miss. Answer it in its Answer column: `fix`, `accept` or `low`. "
                 "Answers are Chad's, given in session 2026-12-11 (log records PLR-20261211-05 and -07 in "
                 "[chadkit/log.md](../chadkit/log.md)), but M7's, the session's, carried from M5, which held its "
                 "edits until 2026-12-12; an empty cell is not answered yet. Rows are in the order the "
                 "session guesses Chad meets them, most often first, not by count. The detail at the end lists every "
                 "kind of missed edit under its row.") + [""]
    fam, said = family_words(), []
    for gid, fams in MOVED.items():
        mine = [r for r in misses(rows, "md") if group_of_miss(r) == gid]
        went = [r for r in mine if r["family"] in fams]
        if not went:
            continue
        kinds = " and ".join(fam.get(f, f) for f in fams)
        cases = ", ".join(sorted({r["case"] for r in went}))
        answer = f"answered `{kept[gid]}`" if kept.get(gid) else "not answered"
        if len(went) == len(mine):
            said.append(f"{gid}, {answer}: all {len(mine)} of its edits, of {kinds} cases ({cases}), so nothing of it "
                        f"is 0.2.0 work")
        else:
            rest = ", ".join(sorted({r["case"] for r in mine if r["family"] not in fams}))
            said.append(f"{gid}, {answer}: {len(went)} of its {len(mine)} edits, of {kinds} cases ({cases}); its "
                        f"other {len(mine) - len(went)} ({rest}) stay 0.2.0 work")
    if said:
        out += _para("Since 2026-12-15 these edits wait for [chadkit/work/PT-076.md](../chadkit/work/PT-076.md), after "
                     f"0.2.0 (PLR-20261215-03), and each row keeps its answer: {'; '.join(said)}.") + [""]
    shown = sorted({r["verdict"] for side in ("gdoc", "md") for r in misses(rows + footed(rows), side)},
                   key=lambda w: list(LEGEND).index(w) if w in LEGEND else len(LEGEND))
    out += ["What happened:", ""] + [x for w in shown for x in _bullet(f"`{w}`: {LEGEND.get(w, w)}")] + [""]
    out += ["## md edits: each row is why an edit is not written in place", "",
            "| Row | What causes it | What happened | Edits | With a footer | Typical edit | Example | Answer |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for g in group_rows(rows, "md"):
        out.append(f"| {g['id']} | {g['words']} | {g['verdicts']} | {g['count']} | {g['footer']} | {g['typical']} | "
                   f"{g['example']} | {kept.get(g['id'], '')} |")
    out += ["", "## gdoc edits", "", "| Row | Edit, and where | What happened | Edits | With a footer | Example | "
            "Answer |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for g in group_rows(rows, "gdoc"):
        out.append(f"| {g['id']} | {g['words']} | {g['verdicts']} | {g['count']} | {g['footer']} | "
                   f"{g['example']} | {kept.get(g['id'], '')} |")
    out += ["", "## Detail", ""]
    out += _para("Each missed edit by its kind and where it happens, with the row above it falls in.") + [""]
    for side in ("md", "gdoc"):
        out += [f"### {side} edits", "",
                "| Row | Detail id | Edit, and where | What happened | Edits | With a footer | Example |",
                "| --- | --- | --- | --- | --- | --- | --- |"]
        for t in table_rows(rows, side):
            out.append(f"| {t['group']} | {t['key']} | {t['name']} | `{t['verdict']}` | {t['count']} | "
                       f"{t['footer']} | {t['example']} |")
        out.append("")
        only = footer_only(rows, side)
        if only:
            out += [f"### {side} edits that miss the goal only with a footer", "",
                    "| Row | Edit | Why | Edits | Which |", "| --- | --- | --- | --- | --- |"]
            out += [f"| {t['group']} | {t['name']} | {t['why']} | {t['count']} | {t['edits']} |" for t in only] + [""]
    out.append(f"This page was generated by [{COMMAND}](roundtrip/misses.py), see that for more.")
    return "\n".join(out) + "\n"


# ---- the losses (PT-064): what `--check` and tests/test_content.py fail on, beside a page or a list out of date. A
# loud stop (`LOUD`: a refusal, a conflict, a stopped sync) said so, and nothing is lost; any other verdict that is not
# `as expected` is a silent miss: the sync ended and the other side does not hold the edit, or holds more. `missed()`
# lists, beside the page, every miss by its Detail line and every edit not run by its reason, each by its edit id,
# without a footer and with one (MISSED, written with the page). A silent miss not listed under its line, an edit not
# run for a reason it is not listed under, `footer wrong`, and an edit the run could not judge (`UNJUDGED`) are
# losses. The list holds verdicts, not content: an edit listed as missed that loses more text passes.

LOUD = ("refused", "conflict", "stopped")
UNJUDGED = ("crash", "init", "the first sync")  # how `user_outcome` begins its answer when an edit could not be judged
MISSED = HERE / "missed.json"
OUT_OF_DATE = ("out of date; if a loss is reported too, fix that first: writing the page again makes each loss a "
               "counted miss, seen only as a count that rose in the page's diff")


def _groups(r: dict) -> list[str]:
    return [gid for gid, side, _, rule in GROUPS if side == r["side"] and rule(r)]


def _runs(rows: list[dict]):
    """Each edit's facts with no footer, then with one, with the list's column for each."""
    for col, run in (("edits", rows), ("footer", footed(rows))):
        for r in run:
            yield col, r


def missed(rows: list[dict]) -> dict:
    """Every miss by its Detail line's id and every edit not run by its reason, each a list of edit ids without a
    footer (`edits`) and with one (`footer`); SystemExit, as the page's, for a miss in no group."""
    out: dict = {"misses": {}, "not_run": {}}
    for col, r in _runs(rows):
        if r["verdict"] == "as expected":
            continue
        if r["verdict"] in OUT:
            at = out["not_run"].setdefault(r["not_run"], {"edits": [], "footer": []})
        else:
            key = key_of(r["side"], r["kind"], r["target"], r["verdict"], group_of_miss(r))
            at = out["misses"].setdefault(key, {"verdict": r["verdict"], "edits": [], "footer": []})
        at[col].append(f"{r['case']}-{r['edit']}")
    for part in out.values():
        for at in part.values():
            at["edits"].sort()
            at["footer"].sort()
    out["run"] = len(rows)  # every edit of the record, judged or not: fewer in a later run is a loss (`losses`)
    return out


def missed_text(rows: list[dict]) -> str:
    return json.dumps(missed(rows), indent=1, sort_keys=True) + "\n"


def losses(rows: list[dict], held: dict) -> list[str]:
    """The losses of a run's facts against `held`, the list `missed()` gave the page, each said in a line."""
    out, bare = [], {id(r) for r in rows}
    if len(rows) < held.get("run", 0):
        out.append(f"{held['run'] - len(rows)} of the {held['run']} edits of {MISSED.name} are no longer run")
    for col, r in _runs(rows):
        if col == "footer" and id(r) in bare and r["verdict"] in OUT:
            continue  # not run with no footer, so not run with one: `_one` gives it no `footer`, said once
        eid, said = f"{r['case']}-{r['edit']}", " with a footer" if col == "footer" else ""
        v = r["verdict"]
        if v == "as expected":
            continue
        if v in OUT:
            if r["not_run"].startswith(UNJUDGED):
                out.append(f"{eid}{said} could not be judged: {r['not_run']}")
            elif eid not in held.get("not_run", {}).get(r["not_run"], {}).get(col, ()):
                out.append(f"{eid}{said} is now not run ({r['not_run']}), which the page does not count")
            continue
        if v == "footer wrong":
            out.append(f"{eid}{said} `footer wrong`: {r.get('footer_wrong')}")
            continue
        found = _groups(r)
        if v in LOUD:
            continue  # a stop in no group is a page out of date (`new_stops`), not a loss
        if len(found) != 1:
            out.append(f"{eid}{said} `{v}`: a silent miss no row of the page holds")
            continue
        key = key_of(r["side"], r["kind"], r["target"], v, found[0])
        if eid not in held.get("misses", {}).get(key, {}).get(col, ()):
            out.append(f"{eid}{said} `{v}`: a silent miss not listed under {key} in {MISSED.name}")
    return out


def new_stops(rows: list[dict]) -> list[str]:
    """A refusal, a conflict or a stopped sync in no group of GROUPS, or in two: the page is out of date."""
    out = [f"{r['case']}-{r['edit']} `{r['verdict']}` (in {', '.join(_groups(r)) or 'no group'})"
           for _, r in _runs(rows) if r["verdict"] in LOUD and len(_groups(r)) != 1]
    return list(dict.fromkeys(out))


# ---- the run from the command line


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--rows", type=Path, help="the facts per edit, as JSON: a run writes them there; --check and "
                                             "--no-run read them from there when the file exists")
    p.add_argument("--check", action="store_true", help="write nothing (no page, no facts); print each loss and exit "
                                                        "1 on one (`losses`), or when the page or missed.json differs "
                                                        "from what the facts give; runs every edit when --rows names "
                                                        "no file")
    p.add_argument("--only", nargs="*", help="run these cases (CB-001) or case edits (CB-001-D10) alone; the page is "
                                             "not written")
    p.add_argument("--no-run", action="store_true", help="rewrite the page from the facts in --rows, running nothing")
    args = p.parse_args(argv)
    if args.no_run and not (args.rows and args.rows.exists()):
        p.error("--no-run reads the facts of --rows PATH, which must exist")
    if (args.check or args.no_run) and args.rows and args.rows.exists():
        rows = json.loads(args.rows.read_text(encoding="utf-8"))
    else:
        start = time.time()
        only = None
        if args.only:
            only = {tuple(x.rsplit("-", 1)) if x.count("-") == 2 else x for x in args.only}
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["MD2GDOC_CONFIG_DIR"] = tmp + "/config"  # md2gdoc reads and writes no real config
            rows = run_all(only)
        print(f"ran {len(rows)} edits in {time.time() - start:.0f}s")
        if args.rows and not args.check:
            args.rows.parent.mkdir(parents=True, exist_ok=True)
            args.rows.write_text(json.dumps(rows, ensure_ascii=True, indent=0), encoding="utf-8")
    old = PAGE.read_text(encoding="utf-8") if PAGE.exists() else ""
    if args.only:
        print("--only: the page is not written")
        return 0
    if args.check:
        held = json.loads(MISSED.read_text(encoding="utf-8")) if MISSED.exists() else {}
        lost = losses(rows, held)
        for line in lost:
            print(f"loss: {line}")
        stops = new_stops(rows)
        for line in stops:
            print(f"page out of date: a new kind of stop: {line}")
        try:
            same = old == page(rows, old) and MISSED.exists() and MISSED.read_text(encoding="utf-8") == \
                missed_text(rows)
        except SystemExit:  # a miss in no group, said above
            same = False
        print(f"{PAGE.name} and {MISSED.name} are the generator's output" if same else
              f"differ: {PAGE.name} or {MISSED.name} {OUT_OF_DATE}")
        return 0 if same and not lost else 1
    text, listed = page(rows, old), missed_text(rows)
    wrote = []
    if old != text:
        PAGE.write_text(text, encoding="utf-8")
        wrote.append(PAGE.name)
    if not MISSED.exists() or MISSED.read_text(encoding="utf-8") != listed:
        MISSED.write_text(listed, encoding="utf-8")
        wrote.append(MISSED.name)
    print(f"wrote: {', '.join(wrote)}" if wrote else "nothing to write")
    return 0


if __name__ == "__main__":
    sys.exit(main())
