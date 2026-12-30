#!/usr/bin/env python3
"""What works and what is refused: for each kind of md edit md2gdoc refuses today, the edits refused and the similar
edits it writes, run offline on the model of a gdoc (tests/test_docmodel.py) by the replay's `outcome()`
(tests/roundtrip/replay.py); nothing calls Google. It writes docs/limits.md.

    python3 tests/roundtrip/limits.py            # print each change with its outcome and md2gdoc's cause
    python3 tests/roundtrip/limits.py --write    # write docs/limits.md
    python3 tests/roundtrip/limits.py --check    # write nothing; exit 1 when docs/limits.md differs from the run

A topic holds items, each one line of the page in plain words and the changes that show it, each made alone on a
small md (`HEAD`, the topic's lines, `TAIL`) that Google's import gives as the gdoc. An item is in one class:

- **Works**: written, in place or by its block written again (`in place`, `block rewrite`), or nothing to write
  where the gdoc already reads as the md; the gdoc then reads as Google's import of the md would;
- **Works, looks different**: written, but the gdoc's export differs from Google's import of the md, as a `[x]`
  completed task written as an open box with the text `[x]`, or a bullet is drawn as an arrow; the note says how;
- **Refused**: md2gdoc writes nothing (`refused`), with md2gdoc's own cause;
- **Not tested**: the model of a gdoc cannot build the md (`not modelled`), with what it cannot build.

`format lost` (a setting changed where the edit did not reach) counts as written, and its item must carry a note
that says what changed and declare the fields the note answers for (`lost`). An item whose changes fall in two
classes, one written that looks different with no note, or one whose write leaves a field otherwise that it does not
declare, stops the run: the item is then worded too broadly. A topic where nothing is refused is left off the page.
tests/test_limits.py holds the page to the run.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tests"), str(HERE)) if p not in sys.path]

import md2gdoc  # noqa: E402
import replay  # noqa: E402

PAGE = ROOT / "docs" / "limits.md"
HEAD = "# Notes\n\nIntro text.\n\n"
TAIL = "\n\nAfter text.\n\nThe end line.\n"
CLASSES = ("Works", "Works, looks different", "Refused", "Not tested")
WIDTH = 120


class Item:
    """One line of the page: its words, the changes that show it, each (md lines before, after, formatting a person
    set in the gdoc or None); for an item written that looks different, or whose write changes a setting the edit did
    not ask for, the note that says how, and `lost`, the fields (`fields_lost`'s what and field) the note answers for;
    `whole` where each change is of a whole md, not of lines between `HEAD` and `TAIL`."""

    def __init__(self, words: str, changes: list, note: str = "", lost=frozenset(), whole: bool = False,
                 aside: str = ""):
        self.words, self.changes, self.note, self.lost, self.whole = words, changes, note, frozenset(lost), whole
        self.aside = aside  # said after md2gdoc's quoted cause, where its words mislead


def item(words: str, *changes, note: str = "", hand=None, lost=frozenset(), whole: bool = False,
         aside: str = "") -> Item:
    return Item(words, [(b, a, hand) for b, a in changes], note, lost, whole, aside)


# What a list written again, or a bullet made again, sets that the edit did not ask for: the bullet's underline off and
# the paragraph's list spacing, neither of which shows (`fields_lost`); and a bullet's character where the edit changes
# it
SETTINGS = {("bullet", "textStyle"), ("paragraph", "spacingMode")}
GLYPH = {("bullet", "glyph")}
ARROW = json.dumps("\u2794")  # the preset's arrow, drawn for a `-` bullet made again
ONE_SETTING = "its bullet gets an underline setting and its paragraph a list-spacing setting of their own, which do " \
              "not show"
ALL_SETTINGS = "the list is written again, and each item's bullet gets an underline setting and its paragraph a " \
               "list-spacing setting of their own, which do not show"


# ---- formatting a person set in the gdoc


HIGHLIGHT = {"backgroundColor": {"color": {"rgbColor": {"red": 1.0, "green": 1.0, "blue": 0.0}}}}
FONT = ""  # `hand` for one font set on the whole gdoc, as in a gdoc a person set in Georgia


@contextlib.contextmanager
def by_hand(words: str | None):
    """The model's gdoc of the md before, with `words`, their first place in it, highlighted as a person would in the
    Docs editor, or with `FONT` the font Georgia set on all its text; nothing where `words` is None. `Doc.parse` is
    put back after."""
    import test_docmodel as D  # noqa: PLC0415

    if words is None:
        yield
        return
    real = D.Doc.parse

    def parse(text: str, exact: bool = True):
        doc = real(text, exact)
        if doc is None:
            return doc
        content = doc.get()["body"]["content"]
        if words == FONT:
            doc.apply([{"updateTextStyle": {"range": {"startIndex": content[1]["startIndex"],
                                                       "endIndex": content[-1]["endIndex"] - 1},
                                             "textStyle": {"weightedFontFamily": {"fontFamily": "Georgia"}},
                                             "fields": "weightedFontFamily"}}])
            return doc
        if words not in text:
            return doc
        at = _index(content, words)
        doc.apply([{"updateTextStyle": {"range": {"startIndex": at, "endIndex": at + len(words)},
                                         "textStyle": HIGHLIGHT, "fields": "backgroundColor"}}])
        return doc

    D.Doc.parse = parse
    try:
        yield
    finally:
        D.Doc.parse = real


def _index(content: list, words: str) -> int | None:
    """Where `words` first stand in a gdoc's body, in tables too."""
    for el in content:
        for run in el.get("paragraph", {}).get("elements", []):
            text = run.get("textRun", {}).get("content", "")
            if words in text:
                return run["startIndex"] + text.index(words)
        for row in el.get("table", {}).get("tableRows", []):
            for cell in row["tableCells"]:
                if (at := _index(cell["content"], words)) is not None:
                    return at
    return None


# ---- one change

ASKS = "has not yet seen Google apply"  # the words of md2gdoc's causes that name a request not proven
SEP = "\x1f"  # between a cause and the request it names


def _said(refusal, shape=None, inplace="") -> str:
    """A refusal's cause in md2gdoc's own words, as the message gives them, and where it names a request not proven,
    that request's name after `SEP`, from the refusal's detail as the replay reads it (`replay.cause`)."""
    if ASKS not in refusal.reason:
        return refusal.reason
    name = refusal.detail.split(" ", 1)[0]
    return refusal.reason + SEP + (name if name.isidentifier() else "another")


@contextlib.contextmanager
def _own_cause():
    """The replay's `outcome()` with a refusal's cause as `_said` gives it."""
    kept = replay.cause
    replay.cause = _said
    try:
        yield
    finally:
        replay.cause = kept


def judge(before: str, after: str, hand: str | None = None, head: str = HEAD,
          tail: str = TAIL) -> tuple[str, str, str, frozenset]:
    """A change of the lines `before` to `after`, between `head` and `tail`: its class, the replay's outcome, the
    cause where refused or what the model cannot build where not tested, and, written, the fields the write left
    otherwise where the edit did not reach (`fields_lost`, by what and field). Written, it looks different where the
    gdoc's export then differs from Google's import of the md, or a bullet is drawn as the preset's arrow."""
    import test_docmodel as D  # noqa: PLC0415
    import test_writer as W  # noqa: PLC0415

    b, a = head + before + tail, head + after + tail
    with by_hand(hand), _own_cause():
        got, why, _ = replay.outcome(b, a)
        if got == "refused":
            return "Refused", got, why, frozenset()
        if got == "not modelled":
            return "Not tested", got, why, frozenset()
        if got not in ("in place", "block rewrite", "nothing to write", "format lost"):
            raise SystemExit(f"limits: {got} {why}: {before!r} -> {after!r}")
        doc = D.Doc.parse(b, exact=False)
        get, export = doc.get(), doc.export()
        plan = W.planned(md2gdoc, b, get, export, a)
        model = D.Doc.of(get, export)
        if plan is not None:
            model.apply(plan.requests())
        want = D.Doc.parse(a, exact=False).export()  # with what a person set, where the md after still holds it
    lost = W.fields_lost(get, model.get())
    if plan is None:  # nothing written: the gdoc must already read as the md, as md2gdoc reads both
        def read(text: str) -> list:
            us = md2gdoc.units(text)[0]
            return list(zip([md2gdoc.reading(u) for u in us], md2gdoc.held(us)))
        if read(export) != read(a):
            raise SystemExit(f"limits: nothing written, yet the gdoc does not read as the md: {before!r} -> {after!r}")
        return "Works", got, "", frozenset()
    same = model.export() == want and not any(
        x[:2] == ("bullet", "glyph") and x[3] == ARROW for x in lost)
    return ("Works" if same else "Works, looks different"), got, "", frozenset(x[:2] for x in lost)


# ---- the topics

# Task lists: seven tasks, three of them `[x]` completed (T1, T4, T5), and the same list with none
TASKS = ["- [x] T1 one.", "- [ ] T2 two.", "- [ ] T3 three.", "- [x] T4 four.", "- [x] T5 five.", "- [ ] T6 six.",
         "- [ ] T7 seven."]
OPEN = [x.replace("[x]", "[ ]") for x in TASKS]
NEW = ["- [ ] T8 new.", "- [ ] T9 new."]


def j(lines: list[str]) -> str:
    return "\n".join(lines)


def mark(lines: list[str], n: int, m: str) -> list[str]:
    return lines[:n] + [f"- [{m}]" + lines[n][5:]] + lines[n + 1:]


def both(f) -> list[tuple]:
    """A change made on the list with `[x]` completed tasks and on the list with none."""
    return [f(TASKS), f(OPEN)]


def task_lists() -> list[Item]:
    def swap_marks(a: str, b: str):
        return [(j(mark(base, 2, a)), j(mark(base, 2, b))) for base in (TASKS, OPEN)]

    def moved_top(base):
        return [(j(base), j([base[1], base[0]] + base[2:])), (j(base), j(base[-1:] + base[:-1])),
                (j(base), j(base[2:4] + base[:2] + base[4:]))]

    def styled_four(base, look):
        f = base[:2] + [base[2].replace("three", look)] + base[3:4]
        return f

    looks = ("**three**", "`three`", "[three](https://example.com/x)")
    out = [
        item("A task reworded, whatever its mark.",
             *both(lambda b: (j(b), j(b[:2] + [b[2] + " More."] + b[3:]))),
             *both(lambda b: (j(mark(b, 2, "?")), j(mark(b, 2, "?")[:2] + ["- [?] T3 three. More."] + b[3:]))),
             *both(lambda b: (j(mark(b, 2, "/")), j(mark(b, 2, "/")[:2] + ["- [/] T3 three. More."] + b[3:])))),
        item("A `[-]` resolved task made `[ ]` open.", *swap_marks("-", " ")),
        item("A `[ ]` open task made `[x]` completed, or a `[-]` resolved task made `[x]` completed.",
             *swap_marks(" ", "x"), *swap_marks("-", "x"),
             note="the gdoc shows an open box with the text `[x]` before the task's words, since no request sets a "
                  "box done"),
        item("A `[ ]` open task made `[-]` resolved.", *swap_marks(" ", "-"),
             note="the gdoc shows an open box with the text `[-]` before the task's words"),
        item("A `[?]` waiting task made `[/]` in progress, or the other way.", *swap_marks("?", "/"),
             *swap_marks("/", "?")),
        item("A `[x]` completed task made `[-]` resolved, first, last or between two others.",
             (j(TASKS), j(mark(TASKS, 0, "-"))), (j(TASKS), j(mark(TASKS, 3, "-"))),
             (j(TASKS), j(mark(TASKS, 4, "-"))), (j(TASKS[:5]), j(mark(TASKS[:5], 4, "-"))),
             note="the gdoc shows an open box with the text `[-]` before the task's words"),
        item("A `[x]` completed task made `[ ]` open, first, last or between two others.",
             (j(TASKS), j(mark(TASKS, 0, " "))), (j(TASKS), j(mark(TASKS, 3, " "))),
             (j(TASKS), j(mark(TASKS, 4, " "))), (j(TASKS[:5]), j(mark(TASKS[:5], 4, " "))),
             note=ONE_SETTING, lost=SETTINGS),
        item("One task added after a `[x]` completed task, or two; one added after a `[-]` resolved task.",
             (j(TASKS), j(TASKS[:4] + NEW[:1] + TASKS[4:])), (j(TASKS), j(TASKS[:4] + NEW + TASKS[4:])),
             *both(lambda b: (j(mark(b, 2, "-")), j(mark(b, 2, "-")[:3] + NEW[:1] + b[3:])))),
        item("One or two open tasks added after an open task, between two others or at the end of the list.",
             *both(lambda b: (j(b), j(b[:2] + NEW + b[2:]))), *both(lambda b: (j(b), j(b + NEW)))),
        item("A `[x]` completed task added after an open task.",
             *both(lambda b: (j(b), j(b[:3] + ["- [x] T8 new."] + b[3:]))),
             note="the gdoc shows an open box with the text `[x]` before the task's words"),
        item("A task deleted: the first of the list, the last, or one or two between two others.",
             *both(lambda b: (j(b), j(b[1:]))), *both(lambda b: (j(b), j(b[:-1]))),
             *both(lambda b: (j(b), j(b[:2] + b[3:]))), *both(lambda b: (j(b), j(b[:1] + b[3:])))),
        item("A `[?]` waiting or `[/]` in progress task deleted, first or last in the list.",
             *[(j(mark(b[1:], 0, m)), j(b[2:])) for b in (TASKS, OPEN) for m in "?/"],
             *[(j(mark(b, len(b) - 1, m)), j(b[:-1])) for b in (TASKS, OPEN) for m in "?/"]),
        item("An open task moved down one place or three, up two places but not to the top, or to the bottom.",
             *both(lambda b: (j(b), j(b[:1] + [b[2], b[1]] + b[3:]))),
             *both(lambda b: (j(b), j(b[:1] + b[2:5] + b[1:2] + b[5:]))),
             (j(OPEN), j(OPEN[:2] + OPEN[4:5] + OPEN[2:4] + OPEN[5:])),
             *both(lambda b: (j(b), j(b[:2] + b[3:] + b[2:3])))),
        item("A `[x]` completed task moved up or down inside the list, not to the top.",
             (j(TASKS), j(TASKS[:2] + TASKS[4:5] + TASKS[2:4] + TASKS[5:])),
             (j(TASKS), j(TASKS[1:4] + TASKS[:1] + TASKS[4:])),
             note="the gdoc shows the moved task as an open box with the text `[x]` before its words"),
        item("In a list with no `[x]` completed task: one or two tasks added above the first; a task moved to the "
             "top, one or two at once, where neither the moved task nor any it passes holds bold words, a code span "
             "or a link.",
             (j(OPEN), j(NEW[:1] + OPEN)), (j(OPEN), j(NEW + OPEN)), *moved_top(OPEN)),
        item("In a list with no `[x]` completed task, four tasks long, the third holding bold words, a code span or "
             "a link: the second task moved to the top, past none of them.",
             *[(j(f), j(f[1:2] + f[:1] + f[2:])) for f in (styled_four(OPEN, x) for x in looks)]),
        item("In a list with no `[x]` completed task: a `[?]` waiting or `[/]` in progress task made `[ ]` open, or "
             "deleted between two others.",
             *[(j(mark(OPEN, 2, m)), j(OPEN)) for m in "?/"],
             *[(j(mark(OPEN, 2, m)), j(OPEN[:2] + OPEN[3:])) for m in "?/"],
             note=ALL_SETTINGS, lost=SETTINGS),
        item("In a list that holds a `[x]` completed task: one or two tasks added above the first; a task moved to "
             "the top, one or two at once.",
             (j(TASKS), j(NEW[:1] + TASKS)), (j(TASKS), j(NEW + TASKS)), *moved_top(TASKS),
             *[(j(f), j(f[1:2] + f[:1] + f[2:])) for f in (styled_four(TASKS, x) for x in looks)]),
        item("In a list that holds a `[x]` completed task: a `[?]` waiting or `[/]` in progress task made `[ ]` "
             "open, or deleted between two others.",
             *[(j(mark(TASKS, 2, m)), j(TASKS)) for m in "?/"],
             *[(j(mark(TASKS, 2, m)), j(TASKS[:2] + TASKS[3:])) for m in "?/"]),
        item("In a list with no `[x]` completed task, four tasks long, the third holding bold words, a code span or "
             "a link: the fourth task moved to the top, past it, or the third itself moved to the top.",
             *[(j(f), j(f[3:] + f[:3])) for f in (styled_four(OPEN, x) for x in looks)],
             *[(j(f), j(f[2:3] + f[:2] + f[3:])) for f in (styled_four(OPEN, x) for x in looks)]),
        item("A `[ ]` open or `[-]` resolved task made `[?]` waiting or `[/]` in progress.",
             *swap_marks(" ", "?"), *swap_marks(" ", "/"), *swap_marks("-", "?"), *swap_marks("-", "/")),
        item("A `[?]` waiting or `[/]` in progress task made `[x]` completed or `[-]` resolved.",
             *swap_marks("?", "x"), *swap_marks("/", "x"), *swap_marks("?", "-"), *swap_marks("/", "-")),
        item("A `[x]` completed task made `[?]` waiting or `[/]` in progress, anywhere in the list.",
             *[(j(TASKS), j(mark(TASKS, n, m))) for n in (0, 3, 4) for m in "?/"],
             *[(j(TASKS[:5]), j(mark(TASKS[:5], 4, m))) for m in "?/"]),
        item("A `[?]` waiting or `[/]` in progress task added between two others, or a task added right after one.",
             *both(lambda b: (j(b), j(b[:3] + ["- [?] T8 new."] + b[3:]))),
             *both(lambda b: (j(b), j(b[:3] + ["- [/] T8 new."] + b[3:]))),
             *[(j(mark(b, 2, m)), j(mark(b, 2, m)[:3] + NEW[:1] + b[3:])) for b in (TASKS, OPEN) for m in "?/"]),
        item("The first task put under a heading that has no list.",
             *both(lambda b: (j(b + ["", "## B", "", "## C"]), j(b + ["", "## B", "", NEW[0], "", "## C"])))),
        item("The paragraph between two task lists deleted, so that the lists meet.",
             *both(lambda b: (j(b + ["", "Between.", ""] + NEW), j(b + NEW)))),
        item("After the list's last task, a `[x]` completed one: two new tasks, a new paragraph, or a new task and a "
             "paragraph after it.",
             (j(TASKS[:5]), j(TASKS[:5] + NEW)), (j(TASKS[:5]), j(TASKS[:5] + ["", "Para."])),
             (j(TASKS[:5]), j(TASKS[:5] + NEW[:1] + ["", "Para."]))),
        item("After the list's last task, a `[x]` completed one: a new task and a heading after it, a heading and a "
             "task under it, or a task, a paragraph and a task.",
             (j(TASKS[:5]), j(TASKS[:5] + NEW[:1] + ["", "## New"])),
             (j(TASKS[:5]), j(TASKS[:5] + ["", "## New", ""] + NEW[:1])),
             (j(TASKS[:5]), j(TASKS[:5] + NEW[:1] + ["", "Para.", ""] + NEW[1:]))),
    ]
    return out


# Lists with sub-bullets: PT-083's, a list of three top bullets, the first two with sub-bullets
def sub_bullets() -> list[Item]:
    kinds = []
    for top in ("-", "*", "1."):
        sub = "*" if top == "*" else "-"
        ind = "   " if top == "1." else "  "
        kinds.append((top, sub, ind,
                      [f"{top} one", f"{ind}{sub} one a", f"{ind}{sub} one b", f"{top} two", f"{ind}{sub} two a",
                       f"{top} three"]))

    def each(f) -> list[tuple]:
        return [(j(base), j(f(base, top, sub, ind))) for top, sub, ind, base in kinds]

    def ins(n, line):
        return lambda b, top, sub, ind: b[:n] + [line(top, sub, ind)] + b[n:]

    def dele(*ns):
        return lambda b, top, sub, ind: [x for k, x in enumerate(b) if k not in ns]

    def put(n, line):
        return lambda b, top, sub, ind: b[:n] + [line(top, sub, ind)] + b[n + 1:]

    def ends_sub(f):  # the list whose last top bullet has a sub-bullet
        return [(j(base + [f"{ind}{sub} three a"]), j(f(base + [f"{ind}{sub} three a"], top, sub, ind)))
                for top, sub, ind, base in kinds]

    return [
        item("A top bullet or a sub-bullet reworded; bold added in a sub-bullet.",
             *each(put(3, lambda t, s, i: f"{t} two changed")), *each(put(1, lambda t, s, i: f"{i}{s} one a changed")),
             *each(put(1, lambda t, s, i: f"{i}{s} one **a**"))),
        item("A top bullet added at the end of the list, where the last top bullet has no sub-bullets.",
             *each(lambda b, t, s, i: b + [f"{t} four"])),
        item("The last top bullet deleted, where it has no sub-bullets.", *each(dele(5))),
        item("A sub-bullet added after another or between two, or before a bullet's first sub-bullet.",
             *each(ins(3, lambda t, s, i: f"{i}{s} one c")), *each(ins(2, lambda t, s, i: f"{i}{s} one ab")),
             *each(ins(1, lambda t, s, i: f"{i}{s} one 0"))),
        item("The first sub-bullet added under a top bullet that had none.",
             *each(lambda b, t, s, i: b + [f"{i}{s} three a"])),
        item("A sub-bullet deleted, one of two or the only one.", *each(dele(2)), *each(dele(4))),
        item("A top bullet added at the start of the list or in the middle.",
             *each(ins(0, lambda t, s, i: f"{t} zero")), *each(ins(3, lambda t, s, i: f"{t} one-half"))),
        item("A top bullet added at the end of the list, where the last top bullet has a sub-bullet.",
             *ends_sub(lambda b, t, s, i: b + [f"{t} four"])),
        item("A top bullet deleted together with its sub-bullets.", *each(lambda b, t, s, i: b[3:])),
        item("Two sub-bullets swapped.", *each(lambda b, t, s, i: [b[0], b[2], b[1]] + b[3:])),
        item("A sub-bullet made a top bullet, or a top bullet made a sub-bullet.",
             *each(put(2, lambda t, s, i: f"{t} one b")), *each(put(5, lambda t, s, i: f"{i}{s} three"))),
        item("A third level added under a sub-bullet.", *each(ins(2, lambda t, s, i: f"{i}{i}{s} deep"))),
    ]


L3 = "- one\n- two\n- three"
N3 = "1. one\n2. two\n3. three"
N5 = "5. one\n6. two\n7. three"
P3 = "+ one\n+ two\n+ three"
LOOSE = "- one\n\n- two\n\n- three"
TWO_LISTS = "- a\n- b\n\n* c\n* d"
BETWEEN = "Para.\n\nNext."
KINDS = ("-", "*", "+", ".")


def item_of(kind: str, n: int, words: str) -> str:
    """A list item of `kind`, a bullet's character or `.` for a number, `n` the number's place from 0."""
    return f"{n + 1}. {words}" if kind == "." else f"{kind} {words}"


def flat(kind: str) -> list[str]:
    return [item_of(kind, n, w) for n, w in enumerate(("one", "two", "three"))]


def renumber(kind: str, lines: list[str], start: int = 0) -> list[str]:
    """Numbered items numbered again from `start`, as a person keeps them; other items as they are."""
    if kind != ".":
        return lines
    return [item_of(kind, start + n, x.split(" ", 1)[1]) for n, x in enumerate(lines)]


def lists() -> list[Item]:
    return [
        item("An item reworded, or added in the middle or at the end, in a `-`, `*`, `+` or numbered list; an item "
             "deleted, the first or another, in a `-`, `*` or `+` list.",
             *[(j(x), j(y)) for k in KINDS for x in [flat(k)]
               for y in (x[:1] + [x[1] + " x"] + x[2:], x[:1] + [item_of(k, 1, "new")] + renumber(k, x[1:], 2),
                         x + [item_of(k, 3, "four")])],
             *[(j(flat(k)), j(flat(k)[:1] + flat(k)[2:])) for k in "-*+"],
             *[(j(flat(k)), j(flat(k)[1:])) for k in "-*+"]),
        item("In a numbered list: an item deleted, the first or another.",
             (j(flat(".")), j(renumber(".", flat(".")[1:]))),
             (j(flat(".")), j(renumber(".", flat(".")[:1] + flat(".")[2:]))), note=ALL_SETTINGS, lost=SETTINGS),
        item("In a `-`, `*` or numbered list: two items swapped; in a `-` or `*` list: an item added at the start.",
             *[(j(flat(k)), j(renumber(k, [flat(k)[1], flat(k)[0]] + flat(k)[2:], 0))) for k in ("-", "*", ".")],
             *[(j(flat(k)), j([item_of(k, 0, "new")] + flat(k))) for k in ("-", "*")]),
        item("In a numbered list: an item added at the start.", (N3, "1. new\n2. one\n3. two\n4. three")),
        item("In a `+` list: an item added at the start, or two items swapped.",
             (P3, "+ new\n" + P3), (P3, "+ two\n+ one\n+ three")),
        item("A new `-` or numbered list put between two paragraphs, of one item or more; a list deleted.",
             (BETWEEN, BETWEEN.replace("Next.", "- a\n- b\n\nNext.")),
             (BETWEEN, BETWEEN.replace("Next.", "- a\n\nNext.")),
             (BETWEEN, BETWEEN.replace("Next.", "1. a\n2. b\n\nNext.")), (L3, "")),
        item("A new `*` list put between two paragraphs.", (BETWEEN, BETWEEN.replace("Next.", "* a\n* b\n\nNext."))),
        item("A new `+` list put between two paragraphs.", (BETWEEN, BETWEEN.replace("Next.", "+ a\n+ b\n\nNext."))),
        item("A new paragraph put right after a heading.", ("## S\n\nNext.", "## S\n\nNew.\n\nNext.")),
        item("A new `-` or numbered list put right after a heading.", ("## S\n\nNext.", "## S\n\n- a\n- b\n\nNext."),
             ("## S\n\nNext.", "## S\n\n1. a\n2. b\n\nNext.")),
        item("A new `-` or numbered list put after a paragraph, right before a heading.",
             ("One.\n\n## S\n\nNext.", "One.\n\n- a\n- b\n\n## S\n\nNext."),
             ("One.\n\n## S\n\nNext.", "One.\n\n1. a\n2. b\n\n## S\n\nNext.")),
        item("A paragraph made a list item.", ("One.\n\nTwo.\n\nThree.", "One.\n\n- Two.\n\nThree.")),
        item("A list item in the middle made a paragraph.", (L3, "- one\n\ntwo\n\n- three")),
        item("The first item alone of a `-` list made a `*` item.", (L3, "* one\n- two\n- three"),
             note=ONE_SETTING, lost=SETTINGS | GLYPH),
        item("Every item of a `-` or `*` list of three made a numbered item.", (L3, N3), (L3.replace("-", "*"), N3),
             note=ALL_SETTINGS, lost=SETTINGS | GLYPH),
        item("Every item of a numbered list of two made a `-` item.", ("1. one\n2. two", "- one\n- two"),
             note="the list is written again, and the gdoc shows its bullets as arrows, not dashes",
             lost=SETTINGS | GLYPH),
        item("Every item of a numbered list of three or more made a `-` item.", (N3, L3),
             (N3 + "\n4. four", L3 + "\n- four")),
        item("Every item of a `-` list made a `*` item.", (L3, L3.replace("-", "*"))),
        item("A list item in the middle made a heading.", (L3, "- one\n\n## two\n\n- three")),
        item("An empty item added to a list.", (L3, "- one\n-\n- two\n- three")),
        item("In a list with a blank line between its items: an item reworded.",
             (LOOSE, "- one\n\n- two x\n\n- three")),
        item("In a list with a blank line between its items: an item added, at the end or in the middle.",
             (LOOSE, LOOSE + "\n\n- four"), (LOOSE, "- one\n\n- new\n\n- two\n\n- three")),
        item("A blank line put between two items of a list.", (L3, "- one\n\n- two\n- three")),
        item("In a numbered list that starts past 1: an item reworded, or added in the middle.",
             (N5, "5. one\n6. two x\n7. three"), (N5, "5. one\n6. new\n7. two\n8. three")),
        item("In a numbered list that starts past 1: an item added at the start.",
             (N5, "5. new\n6. one\n7. two\n8. three")),
        item("A numbered list made to start past 1.", (N3, "3. one\n4. two\n5. three")),
        item("Where a `-` list and a `*` list stand one after the other with only a blank line between: an item "
             "reworded or added at the end of the second, or added at the start of the first.",
             (TWO_LISTS, "- a\n- b\n\n* c x\n* d"), (TWO_LISTS, TWO_LISTS + "\n* e"),
             (TWO_LISTS, "- n\n" + TWO_LISTS)),
        item("Where a `-` list and a `*` or numbered list stand one after the other with only a blank line between: "
             "an item added at the start of the second.",
             (TWO_LISTS, "- a\n- b\n\n* new\n* c\n* d"), ("- a\n- b\n\n1. c\n2. d", "- a\n- b\n\n1. n\n2. c\n3. d")),
        item("The last item alone of a `-` list made a `*` item.", (L3, "- one\n- two\n* three")),
        item("A new paragraph put right after a list; a new heading put right after a paragraph.",
             (L3 + "\n\nPara.", L3 + "\n\nNew.\n\nPara."), ("Para.\n\nNext.", "Para.\n\n## H\n\nNext.")),
        item("A new heading put right after a list, a task list too, with or without a paragraph after it.",
             (L3 + "\n\nPara.", L3 + "\n\n## H\n\nPara."), (L3, L3 + "\n\n## H"),
             ("- [ ] a\n- [ ] b\n\nPara.", "- [ ] a\n- [ ] b\n\n## H\n\nPara."),
             ("- [x] a\n- [ ] b\n\nPara.", "- [x] a\n- [ ] b\n\n## H\n\nPara.")),
    ]


def row(*cells: str) -> str:
    return "| " + " | ".join(cells) + " |"


def table(*rows: str, head: str = "| A | B |", sep: str = "|---|---|") -> str:
    return "\n".join([head, sep, *rows])


R1, R2, R3 = row("1", "2"), row("3", "4"), row("5", "6")
T3 = table(R1, R2, R3)


def tables() -> list[Item]:
    between = "Para.\n\nNext."
    return [
        item("A cell's words changed; the header's words changed.",
             (T3, table(R1, row("3", "4x"), R3)), (T3, table(R1, R2, R3, head="| A | Bx |"))),
        item("A row added at the end, in the middle or right under the header; a row deleted, first, middle or "
             "last; two rows swapped.",
             (T3, table(R1, R2, R3, row("7", "8"))), (T3, table(R1, row("n", "n"), R2, R3)),
             (T3, table(row("n", "n"), R1, R2, R3)), (T3, table(R1, R3)), (T3, table(R2, R3)), (T3, table(R1, R2)),
             (T3, table(R2, R1, R3))),
        item("A row added together with a cell or the header changed.",
             (T3, table(R1, row("3", "4x"), R3, row("7", "8"))),
             (T3, table(R1, R2, R3, row("7", "8"), head="| A | Bx |"))),
        item("A row added under the header of a table that has a header and no other row.",
             (table(), table(R1))),
        item("A column made `:--` (left-aligned) or back, alone or with a row added, in a table of one row or three.",
             (T3, table(R1, R2, R3, sep="|:--|---|")), (table(R1), table(R1, sep="|:--|---|")),
             (table(R1, R2, R3, sep="|:--|---|"), T3), (T3, table(R1, R2, R3, row("7", "8"), sep="|:--|---|"))),
        item("In a table with a centred column: a cell's words changed, or a row added.",
             (table(R1, R2, R3, sep="|:-:|---|"), table(R1, row("3x", "4"), R3, sep="|:-:|---|")),
             (table(R1, R2, R3, sep="|:-:|---|"), table(R1, R2, R3, row("7", "8"), sep="|:-:|---|"))),
        item("A column made `:-:` (centred) or `--:` (right-aligned), or back, alone, in a table of one row or three.",
             (T3, table(R1, R2, R3, sep="|:-:|---|")), (T3, table(R1, R2, R3, sep="|---|--:|")),
             (table(R1), table(R1, sep="|:-:|---|")), (table(R1), table(R1, sep="|---|--:|")),
             (table(R1, R2, R3, sep="|--:|---|"), T3), (table(R1, sep="|:-:|---|"), table(R1)),
             aside="md2gdoc's words; no row changed"),
        item("A column made `:-:` (centred) or `--:` (right-aligned) together with a row added or a cell changed.",
             (T3, table(R1, R2, R3, row("7", "8"), sep="|---|--:|")),
             (T3, table(R1, row("3x", "4"), R3, sep="|:-:|---|"))),
        item("A column added.", (T3, table(row("1", "2", "x"), row("3", "4", "x"), row("5", "6", "x"),
                                       head="| A | B | C |", sep="|---|---|---|"))),
        item("A cell's words changed to start with a non-breaking space.", (T3, table(R1, row("\u00a03", "4"), R3))),
        item("A table deleted whole between two paragraphs.", ("Para.\n\n" + T3 + "\n\nNext.", "Para.\n\nNext.")),
        item("A table deleted together with the paragraph before it.", ("Para.\n\n" + T3, "")),
        item("A table deleted that stands right before a code block.", (T3 + "\n\n```\nx\n```", "```\nx\n```")),
        item("A new table put between two paragraphs, with or without `:--` (left) alignment, a short row or a long "
             "one.",
             (between, "Para.\n\n" + T3 + "\n\nNext."), (between, "Para.\n\n" + table(R1, sep="|:--|:--|") +
                                                         "\n\nNext."),
             (between, "Para.\n\n" + table("| 1 |") + "\n\nNext."),
             (between, "Para.\n\n" + table(row("1", "2", "3")) + "\n\nNext.")),
        item("A new table put right after a heading.", ("## H\n\nNext.", "## H\n\n" + T3 + "\n\nNext.")),
        item("A new table put right after another table, with a paragraph after it.",
             ("Para.\n\n" + T3 + "\n\nNext.", "Para.\n\n" + T3 + "\n\n" + T3 + "\n\nNext.")),
        item("A new table with a column centred or right-aligned.",
             (between, "Para.\n\n" + table(R1, sep="|:-:|--:|") + "\n\nNext.")),
        item("A new table whose cell starts with a non-breaking space.",
             (between, "Para.\n\n" + table(row("\u00a01", "2")) + "\n\nNext.")),
        item("A new table put in together with a new paragraph after it.",
             (between, "Para.\n\n" + T3 + "\n\nNew para.\n\nNext.")),
        item("A paragraph made a table, or a table made a paragraph.",
             ("Para.\n\nMid.\n\nNext.", "Para.\n\n" + T3 + "\n\nNext."),
             ("Para.\n\n" + T3 + "\n\nNext.", "Para.\n\nNot a table.\n\nNext.")),
    ]


CODE = "Para.\n\n```py\nx = 1\ny = 2\n```\n\nNext para."
CODE_HEADING = ("Para.\n\n```\nx\n```\n\n## H\n\nText.", "Para.\n\n```\nx\n```\n## H\n\nText.")


def code_blocks() -> list[Item]:
    two = "Para.\n\nNext para."
    return [
        item("A code line changed, added or deleted.", (CODE, CODE.replace("y = 2", "y = 3")),
             (CODE, CODE.replace("y = 2", "y = 2\nz = 3")), (CODE, CODE.replace("\ny = 2", ""))),
        item("A code block deleted, or moved down past a paragraph.", (CODE, two),
             ("A.\n\n```\nx\n```\n\nB.\n\nC.", "A.\n\nB.\n\n```\nx\n```\n\nC.")),
        item("A paragraph next to a code block changed, added or deleted.",
             (CODE, CODE.replace("Para.", "Para changed.")), (CODE, CODE.replace("Next para.", "Next para x.")),
             (CODE, CODE.replace("Para.\n\n", "Para.\n\nNew para.\n\n")), (CODE, CODE.replace("Para.\n\n", ""))),
        item("A new code block put right after a plain paragraph, its lines only letters, digits, spaces and "
             "`` ` = _ - > # * + . [ ] ``.",
             (two, "Para.\n\n```\nx = 1\n```\n\nNext para."),
             note="it is written in its literal form, the fences and the code as plain text joined to the paragraph "
                  "before it, with no code block"),
        item("A new code block put right after a plain paragraph, its lines holding other characters, as `(`.",
             (two, "Para.\n\n```\nx = (1)\n```\n\nNext para.")),
        item("A new code block put right after a heading or a list.",
             ("## H\n\nNext para.", "## H\n\n```\nx = 1\n```\n\nNext para."),
             ("- a\n- b\n\nNext para.", "- a\n- b\n\n```\nx = 1\n```\n\nNext para.")),
        item("A code block's language changed, added or removed, its lines left as they were.",
             (CODE, CODE.replace("```py", "```js")), (CODE, CODE.replace("```py", "```"))),
        item("A code block's language changed to another name Google gives the same, as `sh` to `bash` or `js` to "
             "`javascript`: nothing needs writing.",
             (CODE.replace("```py", "```sh"), CODE.replace("```py", "```bash")),
             (CODE.replace("```py", "```js"), CODE.replace("```py", "```javascript"))),
        item("A code block's language changed together with a line of it.",
             (CODE, CODE.replace("```py", "```js").replace("y = 2", "y = 3"))),
        item("A code block's opening fence deleted, so that its lines become a paragraph.",
             (CODE, CODE.replace("```py\n", ""))),
        item("A code block's closing fence deleted, so that the rest of the md becomes code.",
             (CODE, "Para.\n\n```py\nx = 1\ny = 2\nNext para.\n```")),
        item("A tab put in a code line.", (CODE, CODE.replace("y = 2", "y =\t2"))),
        item("Where a heading follows a code block, with or without a blank line between: a code line changed, or "
             "the heading reworded.",
             *[(h, h.replace("\nx\n", "\nx2\n")) for h in CODE_HEADING],
             *[(h, h.replace("## H", "## H2")) for h in CODE_HEADING]),
        item("Where a heading follows a code block, with or without a blank line between: the heading's level "
             "changed.", *[(h, h.replace("## H", "### H")) for h in CODE_HEADING]),
        item("Where a heading follows a code block, with or without a blank line between: the heading deleted.",
             *[(h, h.replace("## H\n\n", "\n")) for h in CODE_HEADING]),
        item("Where a heading follows a code block, with or without a blank line between: the code block deleted.",
             *[(h, "Para.\n\n## H\n\nText.") for h in CODE_HEADING]),
        item("Where a heading follows a code block, with or without a blank line between: the code block and the "
             "heading deleted.", *[(h, "Para.\n\nText.") for h in CODE_HEADING]),
        item("Where a heading follows a code block, with or without a blank line between: a paragraph put between "
             "them.", *[(h, "Para.\n\n```\nx\n```\n\nNew.\n\n## H\n\nText.") for h in CODE_HEADING]),
        item("Where a paragraph follows a code block: the code block deleted, or the paragraph deleted.",
             ("Para.\n\n```\nx\n```\n\nMid.\n\n## H\n\nText.", "Para.\n\nMid.\n\n## H\n\nText."),
             ("Para.\n\n```\nx\n```\n\nMid.\n\n## H\n\nText.", "Para.\n\n```\nx\n```\n\n## H\n\nText.")),
    ]


QUOTE = "Para.\n\n> A quote.\n\nNext para."


def quotes_and_rules() -> list[Item]:
    two = "Para.\n\nNext para."
    rule = "Para.\n\n---\n\nNext para."
    return [
        item("A quote reworded or deleted; a paragraph next to it changed, added or deleted.",
             (QUOTE, QUOTE.replace("A quote.", "A quote changed.")), (QUOTE, two),
             (QUOTE, QUOTE.replace("Para.\n\n", "Para.\n\nNew.\n\n")), (QUOTE, QUOTE.replace("Para.\n\n", "")),
             (QUOTE, "Para x.\n\n> A quote x.\n\nNext para.")),
        item("A new quote put right after a plain paragraph.", (two, QUOTE),
             note="it is written in its literal form, `> A quote.` as plain text joined to the paragraph before it"),
        item("A new quote put right after a heading.", ("## H\n\nNext para.", "## H\n\n> A quote.\n\nNext para.")),
        item("A second paragraph added inside a quote.", (QUOTE, QUOTE.replace("> A quote.", "> A quote.\n>\n> Two."))),
        item("A paragraph made a quote, or a quote made a paragraph.", (QUOTE.replace("> A quote.", "Plain."), QUOTE),
             (QUOTE, QUOTE.replace("> A quote.", "A quote."))),
        item("A horizontal rule deleted, or written `***` in place of `---`; a paragraph next to one changed.",
             (rule, two), (rule, rule.replace("---", "***")), (rule, "Para x.\n\n---\n\nNext para y.")),
        item("A new `---` horizontal rule put right after a plain paragraph.", (two, rule),
             note="it is written in its literal form, `---` as plain text joined to the paragraph before it"),
        item("A new `***` or `___` horizontal rule put right after a plain paragraph.",
             (two, rule.replace("---", "***")), (two, rule.replace("---", "___"))),
        item("A new horizontal rule put right after a heading.", ("## H\n\nNext para.", "## H\n\n---\n\nNext para.")),
    ]


PARAS = "One para.\n\nTwo para.\n\nThree para."


def paragraphs() -> list[Item]:
    P = PARAS

    def two(words: str) -> tuple:
        return P, P.replace("Two para.", words)

    return [
        item("A paragraph reworded, added, deleted, joined to the one before it, split in two, or moved.",
             two("Second para."), two("Two para.\n\nNew para."), (P, "One para.\n\nThree para."),
             (P, "One para. Two para.\n\nThree para."), two("Two\n\npara."),
             (P, "Two para.\n\nOne para.\n\nThree para.")),
        item("Bold, italic, strikethrough or a code span added to a word.", two("**Two** para."), two("*Two* para."),
             two("~~Two~~ para."), two("`Two` para.")),
        item("A heading reworded, its level changed, added, deleted, or made a paragraph; a paragraph made a heading.",
             ("## H\n\n" + P, "## H2\n\n" + P), ("## H\n\n" + P, "### H\n\n" + P), two("## New\n\nTwo para."),
             ("## H\n\n" + P, P), ("## H\n\n" + P, "H\n\n" + P), two("## Two para.")),
        item("A new heading put first in the md, above the one that was first.",
             ("# T\n\nA.\n\nB.\n", "# New\n\n# T\n\nA.\n\nB.\n"), whole=True),
        item("A new paragraph or list put last in the md.", ("# T\n\nA.\n\nB.\n", "# T\n\nA.\n\nB.\n\nC.\n"),
             ("# T\n\nA.\n\nB.\n", "# T\n\nA.\n\nB.\n\n- c\n- d\n"), whole=True),
        item("A heading emptied, or a new heading with no words.", ("## H\n\nNext.", "##\n\nNext."),
             two("Two para.\n\n##\n\nNew.")),
        item("A line break inside a paragraph, made by two spaces or a `\\` at the end of a line.",
             two("Two  \npara."), two("Two\\\npara.")),
        item("A line break inside a paragraph made by `<br>`.", two("Two<br>para."), two("Two para.\n\nNew<br>line.")),
        item("A paragraph whose words start or end with a non-breaking space.", two("\u00a0Two para."),
             two("Two para.\u00a0")),
        item("A non-breaking space put between two words of a paragraph; a new paragraph holding a tab.",
             two("Two\u00a0para."), two("Two para.\n\nA\ttab.")),
        item("A tab put between two words of a paragraph the gdoc already holds.", two("Two\tpara.")),
        item("A code span that starts or ends with a backtick character added to a paragraph.",
             two("`` `Two `` para.")),
    ]


def links() -> list[Item]:
    def two(words: str) -> tuple:
        return PARAS, PARAS.replace("Two", words)

    return [
        item("A link added to `https://` or `http://`, to an `#anchor`, to a relative path as `docs/a.md`, or to "
             "`mailto:`; an address in `<` `>`; a link's title.",
             two("[Two](https://example.com/)"), two("[Two](http://example.com/)"), two("[Two](#one-para)"),
             two("[Two](docs/a.md)"), two("[Two](mailto:a@example.com)"), two("<https://example.com/>"),
             two('[Two](https://example.com/ "t")')),
        item("A link added whose host name has a port, is a number, or has a letter outside ASCII.",
             two("[Two](https://example.com:8080/)"), two("[Two](https://127.0.0.1/)"),
             two("[Two](https://b\u00fccher.example/)")),
        item("A link put on a heading's words.", ("## S\n\nN.", "## [S](https://example.com/)\n\nN.")),
        item("A link's address changed.", (PARAS.replace("Two", "[Two](https://example.com/)"),
                                           PARAS.replace("Two", "[Two](https://example.org/)"))),
        item("A link added to another scheme, as `ftp:` or `tel:`.", two("[Two](ftp://example.com/)"),
             two("[Two](tel:123)")),
        item("A link added with an empty address, `//host`, `?q` alone or an IPv6 host.", two("[Two]()"),
             two("[Two](//example.com/x)"), two("[Two](?q=1)"), two("[Two](http://[::1]/)")),
        item("A link added whose host name holds an `_`.", two("[Two](https://a_b.example.com/)")),
    ]


def html() -> list[Item]:
    P = PARAS
    return [
        item("Inline HTML, as `<b>`, or an HTML comment inside a line.", (P, P.replace("Two", "<b>Two</b>")),
             (P, P.replace("Two", "Two <!-- c --> and"))),
        item("An HTML comment or an HTML block added on lines of its own.",
             (P, P.replace("Two para.", "<!-- c -->\n\nTwo para.")),
             (P, P.replace("Two para.", "<div>x</div>\n\nTwo para."))),
        item("Any change in an md that holds an HTML comment or an HTML block on lines of its own.",
             (P.replace("Two para.", "<!-- c -->\n\nTwo para."), P.replace("Two para.", "<!-- c -->\n\nTwo x.")),
             (P.replace("Two para.", "<div>x</div>\n\nTwo para."), P.replace("Two para.", "<div>x</div>\n\nTwo x."))),
    ]


def images() -> list[Item]:
    P = PARAS
    img = "![a](https://example.com/a.png)"
    return [
        item("An image added.", (P, P.replace("Two", img))),
        item("Any change in an md that holds an image.",
             (P.replace("Two", img + " Two"), P.replace("Two", img + " Two x"))),
    ]


FRONT = "---\ntitle: x\n---\n\n"


def front_matter() -> list[Item]:
    """Front matter stands first in the md, so these changes are of the whole md."""
    body = HEAD + PARAS + TAIL
    return [
        item("A paragraph changed in an md that has front matter.",
             (FRONT + body, FRONT + body.replace("Two para.", "Two para x.")), whole=True),
        item("Front matter added or changed.", (body, FRONT + body), (FRONT + body, FRONT.replace("x", "y") + body),
             whole=True),
        item("Front matter deleted.", (FRONT + body, body), whole=True),
    ]


def formatting() -> list[Item]:
    P = "One para.\n\nTwo para here.\n\nThree para."
    L = "- one\n- two\n- three"
    F = "## Old heading\n\nSome text.\n\nMore text."
    return [
        item("A word changed in a paragraph that holds a highlighted word, or the highlighted word deleted.",
             (P, P.replace("here", "there")), (P, P.replace("Two ", "")), hand="Two"),
        item("A highlighted word moved inside its paragraph, or its paragraph joined to the one before.",
             (P, P.replace("Two para here", "para here Two")), (P, "One para. Two para here.\n\nThree para."),
             hand="Two"),
        item("An item added at the start of a list that holds a highlighted word.", (L, "- new\n" + L), hand="two"),
        item("Two items swapped in a list, one of them holding a highlighted word.", (L, "- two\n- one\n- three"),
             hand="two"),
        item("In a gdoc whose text is all in one font: a paragraph reworded.",
             (F, F.replace("Some text", "Some other text")), hand=FONT),
        item("In a gdoc whose text is all in one font: a heading's first word changed, or its level.",
             (F, F.replace("Old heading", "New heading")), (F, F.replace("## Old", "### Old")), hand=FONT),
    ]


TOPICS = [
    ("Task lists", "A task list is a list of `- [ ]` lines, its marks `[ ]` open, `[x]` completed, `[-]` resolved, "
                   "`[?]` waiting and `[/]` in progress. In these lists every `[x]` line stands over a box the gdoc "
                   "shows done, as Google's import makes it; md2gdoc's messages call that a ticked box. Each change "
                   "was made on a list of seven tasks that holds three `[x]` completed tasks and on the same list "
                   "with none.", task_lists),
    ("Lists with sub-bullets", "A _sub-bullet_ is a list item indented under another item; a _top bullet_ is an item "
                               "that is not indented. Each change was made on a list of three top bullets, the first "
                               "two with sub-bullets and the last with none, as a `-` list, a `*` list and a "
                               "numbered list with `-` sub-bullets.", sub_bullets),
    ("Lists", "Lists with no sub-bullets and no task marks.", lists),
    ("Tables", "Each change was made on a table of a header and three rows, or where said on none.", tables),
    ("Code blocks", "Each change was made on a fenced code block of two lines between two paragraphs, or where said "
                    "on none.", code_blocks),
    ("Quotes and horizontal rules", "", quotes_and_rules),
    ("Paragraphs and headings", "", paragraphs),
    ("Links", "Each link was put on a word of a paragraph.", links),
    ("HTML", "", html),
    ("Images", "", images),
    ("Front matter", "Front matter is the block between two `---` lines at the very top of an md.", front_matter),
    ("Formatting a person set in the gdoc", "Two kinds were tested, each set on the model of a gdoc as a person "
                                            "sets it in the Docs editor: one word highlighted, and one font (Georgia) "
                                            "set on all the gdoc's text.", formatting),
]


def run_item(it: Item) -> list[tuple]:
    """Each change of an item judged: (class, outcome, cause, fields lost), with the change."""
    head, tail = ("", "") if it.whole else (HEAD, TAIL)
    return [(*judge(b, a, hand, head, tail), (b, a, hand)) for b, a, hand in it.changes]


# ---- the run and the page


def plain(cause: str) -> str:
    """A cause without what it quotes of the md, a link's target or a word, so that one cause reads the same for
    every change: `...` in its place."""
    return re.sub(r"\('[^']*': ", "('...': ", re.sub(r"`[^`]*`", "`...`", cause))


def results() -> list[tuple]:
    """Each topic: (title, intro, [(item, class, causes)]); an item whose changes fall in two classes, or one written
    otherwise with no note, stops the run."""
    out, wrong = [], []
    for title, intro, make in TOPICS:
        rows = []
        for it in make():
            got = run_item(it)
            classes = {g[0] for g in got}
            if len(classes) != 1:
                lines = "\n".join(f"    {g[0]}: {g[1]} {g[2]}: {g[4][0]!r} -> {g[4][1]!r}" for g in got)
                wrong.append(f"{title}: {it.words!r} falls in {sorted(classes)}:\n{lines}")
                continue
            cls = classes.pop()
            lost = frozenset().union(*(g[3] for g in got))
            if (cls == "Works, looks different" or lost) and not it.note:
                wrong.append(f"{title}: {it.words!r} is written otherwise but has no note")
            if lost - it.lost:
                wrong.append(f"{title}: {it.words!r} leaves {sorted(lost - it.lost)} otherwise, which its note does "
                             "not declare")
            if cls == "Works" and it.note and not lost:
                wrong.append(f"{title}: {it.words!r} has a note but is written as the md")
            causes = list(dict.fromkeys(plain(g[2]) for g in got if cls in ("Refused", "Not tested")))
            rows.append((it, cls, causes))
        out.append((title, intro, rows))
    if wrong:
        raise SystemExit("limits: an item is worded too broadly or lacks its note:\n" + "\n".join(wrong))
    return out


def wrap(text: str, first: str, rest: str) -> list[str]:
    """`text` in lines of at most WIDTH, never broken inside a code span."""
    guarded = re.sub(r"(`+)(.+?)\1", lambda m: m.group(0).replace(" ", "\x00"), text)
    lines = textwrap.wrap(guarded, WIDTH, initial_indent=first, subsequent_indent=rest, break_long_words=False,
                          break_on_hyphens=False)
    return [x.replace("\x00", " ") for x in lines]


OPENING = """\
# What works and what is refused

For each kind of md edit that md2gdoc refuses today, this page lists the edits refused and the similar edits it
writes, so that what to fix can be chosen. It does not list every edit that works. It holds for an md synced
md2gdoc 0.2.0's way, which `init` makes now; an md last synced by md2gdoc 0.1.0 and not yet upgraded to 0.2.0's way
is refused, while `avoid_whole_replace` is true, until `md2gdoc sync --replace FILE` upgrades it, and is otherwise
written by the whole replace instead ([features.md](features.md), "Which push writes what"). It covers edits made
in the md and written to the gdoc only; an edit made in the gdoc and pulled into the md is not on it.

- _Works_: the sync writes the change to the gdoc without writing the whole gdoc again, whether it changes the one
  line or writes that list, table or run of paragraphs again.
- _Works, looks different_: written, but the gdoc then shows it otherwise than Google's import of the md would.
- _Refused_: the sync writes nothing, and one way out is `md2gdoc sync --replace FILE`, which writes the whole gdoc
  again, as a sync does itself where `avoid_whole_replace` is false: its version history no longer shows what
  changed, formatting set in the gdoc is lost, each comment is written again as a new one, and every heading gets a
  new link ([README](../README.md#usage)). The other way out is
  to undo the edit, or to make it in smaller steps where a similar edit works. Under each item, md2gdoc's own cause,
  with what it quotes of the md as `...`, and where the cause is a request not yet seen working there, that
  request's name.
- _Not tested_: the model of a gdoc cannot build that md, so the edit was not run.

Every line is what md2gdoc does on the model of a gdoc, offline ([tests/test_docmodel.py](../tests/test_docmodel.py)),
not confirmed on Google. Each edit was made alone on a short md: a heading, a paragraph, the lines the topic names,
and two paragraphs after them. This page is written by [tests/roundtrip/limits.py](../tests/roundtrip/limits.py), run
from the repository's root with `--write`, which stops when one item's edits fall into two classes: the item is then
reworded or split. After a change to md2gdoc, write it again, since [tests/test_limits.py](../tests/test_limits.py)
fails until then.
"""

CLOSING = """\

## Control characters

An md that holds U+0000 or any other character below U+0020 but a tab, LF and CR, a vertical tab or a form feed
among them, is refused whole before any call to Google, whatever the edit: `init`, `push`, `sync` and
`md2gdoc auto FILE --run` write nothing on either side, since Google's import drops such a character or makes a
vertical tab a line break. `pull` and `status` are not refused, and `status` says the next sync would be. This holds
for an md last synced by md2gdoc 0.1.0 too. md2gdoc writes none into an md itself: where Google's export of the gdoc
holds a vertical tab, as it gives a line break typed in a code block or a table cell, it becomes a line break in code
and a space elsewhere, so only a character a person typed into the md is refused. A line break typed in a gdoc's
table cell becomes a space at any whole replace of the gdoc, the upgrade included, since an md cannot hold a line
break inside a table cell.

- md2gdoc says: "sync refused: notes.md holds a control character on lines 12, 30 and 41, the first U+000B; Google's
  import drops such a character or makes it a line break, so nothing was sent and nothing written"

It names up to five lines of each md. It then prints a command that makes a vertical tab or a form feed a space and
removes every other such character, a tab, LF and CR kept, and changes the md in place. On macOS and Linux it is
this, with the md's path:

```sh
perl -pi -e 'tr/\\x0b\\x0c/  /; tr/\\x00-\\x08\\x0e-\\x1f//d' notes.md
```

On Windows, which may have no perl, it prints a line for cmd that runs the Python md2gdoc runs on and does the same;
in PowerShell, where that Python's path stands in double quotes, put `& ` before the line. Where a vertical tab stood
for a line break, as in a code block, put the line break there instead.

## Not covered

No line above answers for these, since the model of a gdoc does not build them or no edit here reached them:

- A later edit to a block written in its literal form: a code block, quote or horizontal rule put right after a
  paragraph, which the gdoc holds as plain text, and any edit to it or beside it afterwards.
- Footnotes: the model writes a footnote as plain text, so no line here can be trusted for an md that holds one.
- Paragraph formatting set in the gdoc, such as a centred title or a changed line spacing.
- An edit at the md's end while the gdoc holds the footer, and words typed in the gdoc after the footer.
- Words typed after the footer's label on its own line, on either side, are dropped when the footer is next written,
  since the footer is md2gdoc's own, read-only, as release 0.2.0 drops them; so are words typed after the footer's
  link, the gdoc's last line, where a click at the gdoc's end puts the cursor.
- Backspace at the start of the footer's label in a gdoc joins the label onto the last line of the body: nothing is
  lost, but every later sync says "the gdoc's footer is left as it is" until the label stands on a line of its own
  again (press Enter before it) or `md2gdoc sync --replace FILE` runs.
- A line typed in the gdoc between the footer's label and its first item: the content stays whole and one footer on
  each side, but each paragraph added at the md's end then lands in the gdoc under the label, after that line, until
  someone moves the typed line above the label or runs `md2gdoc sync --replace FILE`.
- The footer's label in a gdoc whose body ends in a code block: it stays the old paragraph `Read-only Footer For Sync`,
  since a heading right under the block would make a later delete of the block refused, and becomes the heading
  `## Read-only Footer - DO NOT EDIT BELOW` at a write after the body ends in another block. A gdoc whose label a
  person gave another level keeps that level.
- An image the gdoc holds already, which no md here held. On Google, an image that is the md's last block, right
  above the footer, makes every edit of the md refused, exit 3, "the Doc's paragraphs do not read as its export's
  units" (the live run's stage 9, N2's image, both runs; the same under the old label before PT-059).
- Formatting set in the gdoc on a table's row, when the row is deleted, moved or given another row's words.
- In a gdoc whose text is all in one font, a heading's last word changed or a new heading added: written, but whether
  it then reads back bold is not known, since the model and Google may differ on what style an inserted word takes.
- An edit made in the gdoc and pulled into the md.
"""


def page(res: list[tuple]) -> str:
    out = OPENING.rstrip("\n").split("\n")
    for title, intro, rows in res:
        if not any(cls in ("Refused", "Not tested") for _, cls, _ in rows):
            continue
        out += ["", f"## {title}"]
        if intro:
            out += [""] + wrap(intro, "", "")
        for cls in CLASSES:
            mine = [(it, causes) for it, c, causes in rows if c == cls]
            if not mine:
                continue
            out += ["", f"**{cls}**", ""]
            for it, causes in mine:
                words = it.words
                if it.note and cls == "Works, looks different":
                    words = f"{words.rstrip('.')}: {it.note}."
                elif it.note:
                    words = f"{words.rstrip('.')} ({it.note})."
                out += wrap(words, "- ", "  ")
                for cause in causes:
                    said, _, request = cause.partition(SEP)
                    said = said.rstrip(".")
                    out += wrap(f'md2gdoc says: "{said}"' + (f" (request:\x00`{request}`)" if request else "") +
                                (f" ({it.aside})" if it.aside else "")
                                if cls == "Refused" else
                                f"The model of a gdoc does not build an md that holds {said}.", "  - ", "    ")
    return "\n".join(out) + "\n" + CLOSING


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = p.add_mutually_exclusive_group()
    g.add_argument("--write", action="store_true", help="write docs/limits.md")
    g.add_argument("--check", action="store_true", help="exit 1 when docs/limits.md differs from the run")
    args = p.parse_args(argv)
    res = results()
    text = page(res)
    if args.write:
        PAGE.write_text(text, encoding="utf-8")
        return 0
    if args.check:
        if not PAGE.exists() or PAGE.read_text(encoding="utf-8") != text:
            print(f"limits: {PAGE.relative_to(ROOT)} is not what the run gives; write it again with "
                  "`python3 tests/roundtrip/limits.py --write`")
            return 1
        return 0
    for title, _, rows in res:
        print(f"== {title}")
        for it, cls, causes in rows:
            print(f"{cls:24} {it.words}" + "".join(f"\n{'':24}   {c}" for c in causes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
