#!/usr/bin/env python3
"""The real-edit replay: the edits of real md files' git history run on the model of a gdoc, offline, and counted by
what md2gdoc does with each (PT-066, "The plan of 2026-12-15", step 2).

    python3 tests/roundtrip/replay.py                  # every mode and both peels, the step 3 lists; half an hour
    python3 tests/roundtrip/replay.py --mode built     # one mode of MODES or PEELS; may be given again
    python3 tests/roundtrip/replay.py --check          # exit 1 when the count of BUILT differs; writes nothing
    python3 tests/roundtrip/replay.py --out PATH       # also each sync's outcome and facts and the lists, as JSON
    MD2GDOC_REPLAY_FILES=PATH python3 tests/roundtrip/replay.py   # also the files outside the repository

The files are this repository's own md files (`OWN`), each read from its git history up to `PIN`, so that the
counts are the same on every build and can be compared. With MD2GDOC_REPLAY_FILES naming a JSON file, a list of
`{"repo": a git checkout, "file": a path in it, "last": a commit}`, the files it names are read too, each up to its
own commit; this script names none of them and keeps none of their text, and of them it prints totals alone, as
"files outside the repository". Where a commit is not in the clone, the file is left out and the reason printed.

Each version of a file is read without its footer and given a last paragraph that stands where the footer would, so
an edit is never last in the gdoc. A version the model of a gdoc cannot build (tests/test_docmodel.py `Doc.parse`:
HTML, an image, a paragraph inside a list item) is `not modelled`, with that construct named (`unbuilt`). Two units:

- **whole commits**, the main count: a file's whole change in one commit, made at once on the version before it, as
  one sync;
- **edits alone**: each changed run of lines between two commits (`difflib`), made alone on the version before it.

Each is planned by md2gdoc on Google's import of the version before it as the model gives it, by the way a push
plans (tests/test_writer.py `planned`), and the batch applied to the model. The outcome: `in place`, `block
rewrite`, `refused` (by cause, `cause`), `format lost` (the batch, applied to the model, leaves a field otherwise
where the edit did not reach, tests/test_writer.py `fields_lost`; split by what: a code span's green taken off, put on
other words, or another field), `closing check failed` (the model's gdoc after the batch does not read as the md),
`nothing to write`, `not modelled`.

The modes (MODES): `https` stands on `built`, and `off`, `rule` and `lenient` each on `https`:

- `built`: md2gdoc as it is;
- `https`: every relative link target written as `https://x.com/` and the target, as if relative links were written;
- `off`: and the proof rule off, `proven()` always true;
- `rule`: and the rule proposed in PD-006, "Proposed 2026-12-15, NOT in force", in place of `proven()`
  (`ProposedRule`), read strictly where it says less. md2gdoc.py is not changed: the rule is put in for the run
  alone;
- `lenient`: the same rule, read the other way where it says less (`ProposedRule`, `lenient`).

In `rule` and `lenient` a refusal is told by what stopped the plan in place (the shape and the rule's clause, or why
in words) and then why the block was not rewritten (`outcome`, `Gate`); a refusal's first shape is often not its
last. The peels (PEELS), whole commits, links as `https`: `peel` under the proposed rule and `peel-proof` under
`proven()` as md2gdoc.py has it. Each commit refused is run again with the shape that refused it allowed, until it is
written or refused for a reason that is no shape (`peel_one`); from the shapes each commit took, the step 3 list
(`step3`): the shapes to send to Google, in the order that frees the most commits for each shape. The `rule` run
also lists the shapes the rule sends that nothing proves (`sent_unproven`), which a live run must try too.

tests/test_replay.py runs `built` over this repository's files, whole commits, and asserts BUILT; with
MD2GDOC_ROUNDTRIP_ALL, every mode and both units over them. Nothing calls Google.
"""

from __future__ import annotations

import argparse
import collections
import contextlib
import difflib
import json
import multiprocessing
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tests"), str(HERE)) if p not in sys.path]

import md2gdoc  # noqa: E402

ENV = "MD2GDOC_REPLAY_FILES"
PIN = "41584d2ec9cdda490e9b0db905d2a40e5e660f4e"  # PT-066 plan step 1 of 2026-12-15, the table rows
OWN = ("chadkit/tasks.md", "README.md", "docs/features.md", "docs/design.md", "docs/setup.md", "docs/agents.md",
       "docs/similar.md", "docs/examples.md", "chadkit/language.md", "chadkit/goals.md")
MODES = ("built", "https", "off", "rule", "lenient")
PEELS = ("peel", "peel-proof")  # whole commits only, links as `https`: under the proposed rule, and under `proven()`
PEEL_BASE: list = []  # the base a peel's workers put in (`mode_on`)
END = "\n\nThe end line.\n"
TIMEOUT = 120  # seconds a plan may take; none took three on the laptop of 2026-12-16
OUTCOMES = ("in place", "block rewrite", "refused", "format lost", "closing check failed", "nothing to write",
            "not modelled", "timeout", "error")
# What `built` gives over OWN up to PIN, whole commits. A change of md2gdoc that moves it is seen here: run
# `python3 tests/roundtrip/replay.py --mode built --unit whole`, check that each move is the change's, and set this to
# its line `built, this repository's files, whole`
BUILT = {"in place": 60, "block rewrite": 3, "refused": 277, "nothing to write": 1, "not modelled": 1}
# Every mode over OWN up to PIN, as `python3 tests/roundtrip/replay.py` prints them: tests/test_replay.py holds them
# with MD2GDOC_ROUNDTRIP_ALL
ALL = {
    "built whole": BUILT,
    "built edits": {"in place": 144, "block rewrite": 19, "refused": 534, "nothing to write": 3, "not modelled": 4},
    "https whole": {"in place": 76, "block rewrite": 10, "refused": 253, "closing check failed": 1,
                    "nothing to write": 1, "not modelled": 1},
    "https edits": {"in place": 204, "block rewrite": 33, "refused": 459, "closing check failed": 1,
                    "nothing to write": 3, "not modelled": 4},
    "off whole": {"in place": 263, "block rewrite": 13, "refused": 43, "format lost": 18, "closing check failed": 3,
                  "nothing to write": 1, "not modelled": 1},
    "off edits": {"in place": 600, "block rewrite": 20, "refused": 55, "format lost": 19, "closing check failed": 3,
                  "nothing to write": 3, "not modelled": 4},
    "rule whole": {"in place": 134, "block rewrite": 10, "refused": 194, "format lost": 1, "closing check failed": 1,
                   "nothing to write": 1, "not modelled": 1},
    "rule edits": {"in place": 401, "block rewrite": 12, "refused": 280, "format lost": 3, "closing check failed": 1,
                   "nothing to write": 3, "not modelled": 4},
    "lenient whole": {"in place": 135, "block rewrite": 10, "refused": 191, "format lost": 3,
                      "closing check failed": 1, "nothing to write": 1, "not modelled": 1},
    "lenient edits": {"in place": 403, "block rewrite": 11, "refused": 273, "format lost": 9,
                      "closing check failed": 1, "nothing to write": 3, "not modelled": 4}}


# ---- the files and their versions


def git(repo: str, *args: str) -> str:
    out = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    return out.stdout.decode("utf-8", "replace") if out.returncode == 0 else ""


def sources() -> list[dict]:
    """The files the replay reads: OWN up to PIN, then those the list MD2GDOC_REPLAY_FILES names, each marked
    `outside`."""
    out = [{"repo": str(ROOT), "file": f, "last": PIN, "outside": False} for f in OWN]
    path = os.environ.get(ENV)
    if path:
        out += [{"repo": x["repo"], "file": x["file"], "last": x["last"], "outside": True}
                for x in json.loads(Path(path).read_text(encoding="utf-8"))]
    return out


def missing(src: dict) -> str | None:
    """Why a file cannot be read up to its commit, or None: its checkout, or its commit, not here."""
    if not Path(src["repo"]).is_dir():
        return "its checkout is not here"
    if not git(src["repo"], "rev-parse", "--verify", "--quiet", src["last"] + "^{commit}").strip():
        return "its last commit is not in the clone: a pin holds only while its commit is reachable"
    if git(src["repo"], "rev-parse", "--is-shallow-repository").strip() == "true":
        return "the clone is shallow, so its history may be cut short"
    return None


def body(text: str, https: bool) -> str:
    """A version of a file as the replay syncs it: no footer, a last paragraph in its place; with `https` every relative
    link target made absolute."""
    t = text.replace("\r\n", "\n")
    try:
        t = md2gdoc.split_footer(t, None)[0]
    except Exception:  # a footer md2gdoc does not read: cut at its first line
        t = re.split(r"\n\W*Read-only Footer For Sync", t)[0]
    if https:
        t = re.sub(r"\]\((?!https?:|mailto:|#)([^)\s]+)\)", r"](https://x.com/\1)", t)
    return t.rstrip("\n") + END


def versions(src: dict, https: bool) -> list[tuple[str, str | None]]:
    """Each commit up to the file's last that changed it, oldest first, with the file's body then; None where the
    commit deleted it or left it empty."""
    out = []
    for h in git(src["repo"], "log", "--reverse", "--format=%H", src["last"], "--", src["file"]).split():
        t = git(src["repo"], "show", f"{h}:{src['file']}")
        out.append((h, body(t, https) if t.strip() else None))
    return out


def jobs(srcs: list[dict], https: bool, unit: str) -> list[tuple]:
    """The syncs to run, each (source index, commit, the md before, the md after): a commit's whole change (`whole`)
    or each changed run of lines alone (`edits`)."""
    out = []
    for n, src in enumerate(srcs):
        prev = None
        for h, t in versions(src, https):
            if prev is not None and t is not None and prev != t:
                if unit == "whole":
                    out.append((n, h, prev, t))
                else:
                    a, b = prev.split("\n"), t.split("\n")
                    for op, i, i2, k, k2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
                        if op != "equal" and any(x.strip() for x in a[i:i2] + b[k:k2]):
                            out.append((n, h, prev, "\n".join(a[:i] + b[k:k2] + a[i2:])))
            prev = t
    return out


# ---- one sync


def unbuilt(text: str) -> str:
    """Why `Doc.parse` makes no gdoc of a file: each construct it does not build, by the same tests, in the words of
    its docstring; HTML inside a list item named apart."""
    found = set()
    for u in md2gdoc.units(text, front_matter=False)[0]:
        kind = u["kind"]
        if kind[0] == "html":
            found.add("an HTML comment" if u["src"][0].lstrip().startswith("<!--") else
                      "HTML inside a list item" if kind[4] else "HTML")
        elif kind[0] == "front":
            found.add("front matter")
        elif any("image" in t[1] for t in u["tokens"]):
            found.add("an image")
        elif kind[0] == "para" and kind[4]:
            found.add("a paragraph inside a list item")
        elif kind[0] in ("para", "item", "code") and kind[3] and not (kind[0] == "para" and kind[3] == 1):
            found.add("a quote of more than words")
        elif kind[0] == "code" and (kind[4] or not u.get("fenced")):
            found.add("an indented code block")
        elif kind[0] not in ("para", "heading", "item", "code", "row", "rule"):
            found.add("a " + kind[0])
    return " and ".join(sorted(found)) or "a list of two characters at one level, or a table of rows of other lengths"


def cause(refusal: md2gdoc.Refusal, shape: tuple | None = None, inplace: str = "") -> str:
    """A refusal by its cause, in md2gdoc's own words with what they quote of the file taken out: the request whose
    shape is not proven and the clause that refused it (`shape`, from `Gate`), where that is why the block is not
    rewritten; else why the block is not rewritten (`Refusal.reason`), never the block's name, which quotes its first
    words. In a mode with a `Gate`, also what stopped the plan in place (`inplace`), which comes first: the block
    layer is tried only where it is stopped."""
    reason = refusal.reason
    if "has not yet seen Google apply" in reason:  # the shape `_shape_said` names: its request first
        name = refusal.detail.split(" ", 1)[0]
        said = f"a request not proven there: {name if name.isidentifier() else 'another'}" + (
            f", {shape[1]}" if shape else "")
    elif "a link to" in reason:
        said = "a link whose target is not http, https or mailto"
    elif reason == md2gdoc.NEW_CODE_BLOCK:
        said = "a new code block, which no request makes"
    elif refusal.cause.key == "mapping" and refusal.block == "the gdoc":
        said = "units that do not pair"
    else:
        said = re.sub(r"[^\w#,' -]", "", re.sub(r"'[^']*'|\"[^\"]*\"|`[^`]*`|\([^)]*\)|\d+", "#", reason))[:90]
        said = said.rstrip(" ,")
    return f"in place: {inplace}; the block: {said}" if inplace else said


def whole_said(w: md2gdoc.Whole) -> str:
    """Why md2gdoc does not write a change in place, by WHOLE's words without what they name of the file."""
    return re.sub(r"\s*\(?\{\}\)?", "", md2gdoc.WHOLE[w.key]).rstrip(" :,")


GREEN = json.dumps(md2gdoc.CODE_COLOR, sort_keys=True)


def lost_as(lost: set) -> str:
    """What a batch left otherwise: a code span's green taken off, put on other words, or another field."""
    greens = [x for x in lost if x[1] == "foregroundColor" and GREEN in (x[2], x[3])]
    if any(GREEN in x[2] and GREEN not in x[3] for x in greens):
        return "green taken off"
    return "green put on" if greens else "other"


WRITERS_PROVEN = md2gdoc.proven  # as md2gdoc.py has it, before any mode puts another in its place


def outcome(before: str, after: str) -> tuple[str, str, dict]:
    """What md2gdoc does with the change from `before` to `after` on Google's import of `before`, planned as a push
    plans it (tests/test_writer.py `planned`): the outcome; for `refused`, `format lost` and `not modelled`, why; and,
    where `proven()` is a `Gate`, the facts a mode with a rule keeps: what stopped the plan in place (`in place`: the
    shape and the clause, or why in words), the shape that stopped the block layer (`block`), and of a batch written,
    the shapes in it that `proven()` as md2gdoc.py has it does not take (`sent unproven`)."""
    import test_docmodel as D  # noqa: PLC0415 - loads the model where a run needs it
    import test_writer as W  # noqa: PLC0415

    doc = D.Doc.parse(before, exact=False)
    if doc is None:
        return "not modelled", unbuilt(before), {}
    get, export = doc.get(), doc.export()
    gate = md2gdoc.proven if isinstance(md2gdoc.proven, Gate) else None
    facts: dict = {}

    def named(what: str):
        """The shape the gate refused last, where md2gdoc names it as why: (shape, clause), or None."""
        if gate is None or gate.shape is None:
            return None
        if what == md2gdoc._shape_said(gate.shape) or "beside another link" in what and gate.shape[1] == "link on":
            return gate.shape, gate.said
        return None

    if gate:
        gate.shape = None
    try:
        plan = md2gdoc.plan_b(get, export, before, after, {})
        if plan is None:
            return "nothing to write", "", facts
        md2gdoc.checked(get, plan)
    except md2gdoc.Whole as w:
        stop = named(w.what) if w.key == "model" else None
        inplace = ""
        if gate:
            facts["in place"] = [list(stop[0]), stop[1]] if stop else whole_said(w)
            inplace = f"{stop[1]}, {stop[0][0]}" if stop else whole_said(w)
            gate.shape = None
        try:
            plan = md2gdoc.plan_blocks(get, export, before, after, {}, w, (False, False))
        except md2gdoc.Refusal as r:
            shape = named(r.detail) if "has not yet seen Google apply" in r.reason else None
            if shape:
                facts["block"] = [list(shape[0]), shape[1]]
            return "refused", cause(r, shape, inplace), facts
    if gate:
        facts["sent unproven"] = sorted(list(x) for x in set(md2gdoc.request_shapes(get, plan.requests()))
                                        if not WRITERS_PROVEN(x))
    model = D.Doc.of(get, export)
    model.apply(plan.requests())
    read = md2gdoc.read_literals(md2gdoc.units(after)[0], md2gdoc.units(model.export())[0])
    if list(zip([md2gdoc.reading(u) for u in read], md2gdoc.held(read))) != plan.expected():
        return "closing check failed", "", facts
    lost = W.fields_lost(get, model.get())
    if lost:
        return "format lost", lost_as(lost), facts
    return ("block rewrite" if plan.blocks else "in place"), "", facts


def _alarm(*_):
    raise TimeoutError


def run_one(job: tuple) -> tuple[str, str, dict]:
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(TIMEOUT)
    try:
        return outcome(job[2], job[3])
    except TimeoutError:
        return "timeout", "", {}
    except Exception as e:  # counted, never raised: a fault of one sync stops no other
        return "error", type(e).__name__, {}
    finally:
        signal.alarm(0)


# ---- the proposed rule


ITEMS = ("bullet", "ordered", "box")  # the kinds of a paragraph that is a list item (`_skeleton`)
ROWS = ("insertTableRow", "deleteTableRow")


class ProposedRule:
    """PD-006, "Proposed 2026-12-15, NOT in force", as a stand-in for `proven()`: a request is sent where a shape the
    record or a live run proved matches it in fields 1 to 3 and 7 (its kind, what it carries, the kind of paragraph,
    what its range covers), whatever fields 4 to 6 say (where in the paragraph, what stands before and after it); an
    insert by its newlines and words and each character class by INSERT_CLASSES. A shape `proven()` takes is sent.
    The exceptions: a range's extent (field 4) matches only the same extent; a `createParagraphBullets` beside a list
    item, an insert of a class of PLACED_CLASSES, and a table's row are sent only in a proven shape; a
    `createParagraphBullets` over an item never. What Google was seen to refuse or do otherwise (`seen`) stays
    refused, and so does every shape that matches one of them in fields 1 to 3 and 7.

    The session's readings where PD-006 says less (PT-066, "Step 2 of the plan of 2026-12-15 built"): "proven" is
    SHAPES, what `proven()` takes, not HELD_SHAPES or a stage's shape its rule did not admit; every request but an
    insert has a range or a place by its extent in field 4 (`part`, `text`, `paras`), so only an insert's field 4 is
    free; a table's row request is held to its proven shapes, since its fields 4 to 6 name the rows around it, not a
    place in a paragraph; an insert is matched against the inserts that hold no class of PLACED_CLASSES, as
    INSERT_CLASSES is; and what was seen refused or done otherwise refuses by fields 1 to 3 and 7, as a proof is
    taken by them. Of these readings only the last moves a count: with it, 56 proven shapes get no freedom of place
    (`lenient` refuses 3 whole commits fewer). The closing check on the model and `_formatting_lost` are the
    writer's own: `_formatting_lost` runs on every plan (`checked`), and a batch the closing check on the model would
    reject is counted as `closing check failed`, which under the rule is not sent.

    With `lenient`, the other reading of the two last: a table's row matched in fields 1 to 3 and 7 like any request
    (what it puts in or deletes, above or below, header or body row, the look it may take), and only the very shapes
    seen otherwise refused (mode `lenient`)."""

    def __init__(self, seen=frozenset(), proven=None, lenient: bool = False):
        self.proven = proven or md2gdoc.proven  # the writer's own, kept before any run puts this in its place
        self.seen, self.lenient = frozenset(seen), lenient
        split = [k for k in md2gdoc.SHAPES if k[0] == "insertText" and
                 not md2gdoc._insert_parts(k[1])[1] & md2gdoc.PLACED_CLASSES]
        self.inserts = {(md2gdoc._insert_parts(k[1])[0], k[2], k[6]) for k in split}
        self.others = {self.key(k) for k in md2gdoc.SHAPES if k[0] != "insertText"}
        self.kinds = {(*k[:3], k[6]) for k in md2gdoc.SHAPES}
        self.seen_keys = set() if lenient else {self.key(k) for k in self.seen}

    @staticmethod
    def key(shape: tuple) -> tuple:
        """Fields 1 to 3 and 7, and for a request other than an insert or a row its extent, field 4."""
        return (*shape[:3], shape[6]) if shape[0] in ("insertText", *ROWS) else (*shape[:4], shape[6])

    def why(self, shape: tuple) -> str:
        """Why the rule refuses a shape, by its clause; "" where it is sent."""
        if self.proven(shape):
            return ""
        name = shape[0]
        if name == "createParagraphBullets" and shape[2] in ITEMS:
            return "bullets over a list item"
        if name == "createParagraphBullets" and (shape[4] in ITEMS or shape[5] in ITEMS):
            return "bullets beside a list item, not in a proven place"
        if name in ROWS and not self.lenient:
            return "a table's row, not in a proven place"
        if shape in self.seen:
            return "seen refused or done otherwise"
        if self.key(shape) in self.seen_keys:
            return "like a shape seen refused or done otherwise"
        if name != "insertText":
            if self.key(shape) in self.others:
                return ""
            return "proven with another extent alone" if (*shape[:3], shape[6]) in self.kinds else \
                "not proven in any place"
        text, classes = md2gdoc._insert_parts(shape[1])
        if classes & md2gdoc.PLACED_CLASSES:
            return "a tab, a line break or a control character, not in a proven place"
        if (text, shape[2], shape[6]) not in self.inserts:
            return "its newlines and words not proven in that kind of paragraph"
        if not all((shape[2], c) in md2gdoc.INSERT_CLASSES for c in classes):
            return "a class of character not proven in that kind of paragraph"
        return ""

    def __call__(self, shape: tuple) -> bool:
        return not self.why(shape)


STOPS = ("bullets over a list item", "seen refused or done otherwise")  # what Google was seen to do otherwise


class Gate:
    """`proven()` as a mode with a rule puts it in: `base`, a `ProposedRule` or the writer's own `proven()`, with the
    shapes `allow` adds (the peel's); it keeps the shape it refused last and why (`shape`, `said`), so that a refusal
    can be told by the shape that caused it. Over the writer's own `proven()`, a shape is refused as `not proven`, or by
    a clause of STOPS where it is one, as `ProposedRule` says it."""

    def __init__(self, base, allow=(), seen=frozenset()):
        self.base, self.allow, self.seen = base, frozenset(allow), frozenset(seen)
        self.shape, self.said = None, ""

    def why(self, shape: tuple) -> str:
        if shape in self.allow:
            return ""
        if isinstance(self.base, ProposedRule):
            return self.base.why(shape)
        if self.base(shape):
            return ""
        if shape[0] == "createParagraphBullets" and shape[2] in ITEMS:
            return STOPS[0]
        return STOPS[1] if shape in self.seen else "not proven"

    def __call__(self, shape: tuple) -> bool:
        why = self.why(shape)
        if why:
            self.shape, self.said = shape, why
        return not why


def seen_otherwise() -> frozenset:
    """The shapes Google was seen to refuse or to write otherwise than the model: of the record and the live run
    (tests/test_docmodel.py `record_shapes`), those Google refused alone and those the model gives otherwise; and of
    the live run's stages 4 on, those `stage_rule` keeps out as refused, differs or wrong. Some seconds: the record
    is read."""
    import test_docmodel as D  # noqa: PLC0415

    _, steps, refused = D.recorded()
    _, live, live_refused = D.live_shared()
    _, wrong, _, refusals = D.record_shapes(steps + live, refused + live_refused)
    staged = {k for k, clause in D.stage_rule().items() if clause in ("refused", "differs", "wrong")}
    return frozenset({k for k, n in wrong.items() if n} | set(refusals) | staged)


@contextlib.contextmanager
def mode_on(mode: str, seen=frozenset()):
    """md2gdoc with the mode's `proven` put in, for the run alone; a peel's base put in `PEEL_BASE` for its workers."""
    kept = md2gdoc.proven
    if mode == "off":
        md2gdoc.proven = lambda shape: True
    elif mode in ("rule", "lenient"):
        md2gdoc.proven = Gate(ProposedRule(seen, kept, mode == "lenient"))
    elif mode in PEELS:
        PEEL_BASE[:] = [ProposedRule(seen, kept) if mode == "peel" else kept, seen]
    try:
        yield
    finally:
        md2gdoc.proven = kept


# ---- the peel


def peel_one(job: tuple, base, seen=frozenset()) -> tuple[str, str, dict]:
    """One sync peeled: run under `Gate(base)`; while it is refused for a shape, that shape allowed and run again; the
    shape the block layer names first, else the one that stopped the plan in place. It ends written (clean, format
    lost, or closing check failed) or refused for a reason that is no shape, or for a shape of a clause of STOPS,
    which Google was seen to do otherwise and no live run should send. Kept under `needs`: the shapes it took, in the
    order allowed."""
    kept, allow = md2gdoc.proven, []
    try:
        for _ in range(40):
            md2gdoc.proven = Gate(base, allow, seen)
            got, why, facts = run_one(job)
            if got != "refused":
                break
            nxt = facts.get("block") or (facts.get("in place") if isinstance(facts.get("in place"), list) else None)
            if not nxt or nxt[1] in STOPS or tuple(nxt[0]) in allow:
                break
            allow.append(tuple(nxt[0]))
    finally:
        md2gdoc.proven = kept
    return got, why, {**facts, "needs": [list(x) for x in allow]}


def _peel(job: tuple) -> tuple[str, str, dict]:
    return peel_one(job, *PEEL_BASE)


WRITTEN = ("in place", "block rewrite")


def step3(rows: list[tuple]) -> dict:
    """The step 3 list from a peel's rows: the shapes to prove, a commit freed where it ends written clean and every
    shape it needs is chosen. Each next step is the one shape, or the set of shapes one commit still needs (a group,
    one step), that with those before it frees the most commits for each shape it adds, the smaller first where two
    free as many for each. With the ends: commits written clean at once, freed, written after shapes but losing
    formatting or failing the closing check, and refused for a reason no shape is, by why."""
    sets = [frozenset(map(tuple, r[4]["needs"])) for r in rows if r[2] in WRITTEN and r[4].get("needs")]
    chosen: set = set()
    steps, left = [], list(sets)
    while left:
        def frees(group) -> int:
            return sum(x <= chosen | group for x in left)
        singles = [frozenset({x}) for x in sorted({x for need in left for x in need - chosen}, key=repr)]
        groups = sorted({need - chosen for need in left} - set(singles), key=lambda g: (len(g), sorted(map(repr, g))))
        group = max(singles + groups, key=lambda g: (frees(g) / len(g), -len(g), frees(g)))
        chosen |= group
        before, left = len(left), [x for x in left if not x <= chosen]
        steps.append({"shapes": sorted(list(x) for x in group), "frees": before - len(left),
                      "freed": len(sets) - len(left)})
    ends = collections.Counter(
        ("freed" if r[4].get("needs") else "written at once") if r[2] in WRITTEN else
        r[2] + (" after shapes" if r[4].get("needs") else "") for r in rows)
    refused = collections.Counter(r[3].split("; the block: ")[-1] + (
        f", after shapes: {len(r[4]['needs'])}" if r[4].get("needs") else "") for r in rows if r[2] == "refused")
    return {"steps": steps, "ends": dict(ends), "refused": dict(refused.most_common())}


def sent_unproven(rows: list[tuple]) -> list:
    """The shapes the rule sends that `proven()` as md2gdoc.py has it does not take, each with the number of commits
    written that send it, most first."""
    c = collections.Counter(tuple(x) for r in rows for x in r[4].get("sent unproven", ()))
    return [[list(k), n] for k, n in sorted(c.items(), key=lambda x: (-x[1], repr(x[0])))]


def shape_said(shape) -> str:
    """A shape as a line: its seven fields, an empty one as `-`."""
    return " | ".join(str(x).replace("\n", "\\n") or "-" for x in shape)


# ---- the run


def run(mode: str, unit: str, srcs: list[dict], processes: int | None = None, seen=frozenset()) -> list[tuple]:
    """Each sync of `unit` over `srcs` in `mode`: (source index, commit, outcome, why, facts); a peel's of whole
    commits alone."""
    js = jobs(srcs, mode != "built", "whole" if mode in PEELS else unit)
    one = _peel if mode in PEELS else run_one
    with mode_on(mode, seen):
        if processes == 1:
            got = [one(j) for j in js]
        else:
            ctx = multiprocessing.get_context("fork")  # the workers inherit the mode's `proven`
            with ctx.Pool(processes or os.cpu_count()) as pool:
                got = pool.map(one, js, chunksize=1 if mode in PEELS else 2)
    return [(j[0], j[1], *g) for j, g in zip(js, got)]


def totals(rows: list[tuple]) -> dict:
    c = collections.Counter(r[2] for r in rows)
    return {k: c[k] for k in OUTCOMES if c[k]}


def report(mode: str, unit: str, srcs: list[dict], rows: list[tuple]) -> list[str]:
    """The lines a run prints: for this repository's files and for the files outside the repository apart, the
    totals by outcome and by why; never a file's name or text of the files outside the repository."""
    out = []
    for outside, said in ((False, "this repository's files"), (True, "files outside the repository")):
        mine = [r for r in rows if srcs[r[0]]["outside"] == outside]
        if not mine:
            continue
        out.append(f"{mode}, {said}, {unit}: {len(mine)} {json.dumps(totals(mine))}")
        why = collections.Counter((r[2], r[3]) for r in mine if r[3])
        out += [f"    {n} {what}: {detail}" for (what, detail), n in sorted(why.items(), key=lambda x: (-x[1], x[0]))]
    return out


def green(off: list[tuple], other: list[tuple]) -> dict:
    """What another mode does with each sync that, with the proof rule off, changes a code span's green: by what the
    green did there, the other mode's outcomes. The rows of two runs over the same files and unit pair one for one."""
    out: dict = collections.defaultdict(collections.Counter)
    for a, b in zip(off, other):
        assert a[:2] == b[:2]
        if a[2] == "format lost" and a[3].startswith("green"):
            out[a[3]][b[2] if b[2] != "format lost" else f"format lost, {b[3]}"] += 1
    return {k: dict(v) for k, v in sorted(out.items())}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--mode", action="append", choices=MODES + PEELS, help="the modes to run; all when not given")
    p.add_argument("--unit", choices=("whole", "edits", "both"), default="both")
    p.add_argument("--check", action="store_true", help="run `built` over this repository's files, whole commits, "
                                                        "and exit 1 when it differs from BUILT")
    p.add_argument("--out", type=Path, help="write each sync's outcome there, as JSON; for a file outside the "
                                            "repository it holds the file's place in the list and the commit")
    p.add_argument("--processes", type=int)
    args = p.parse_args(argv)
    srcs = [s for s in sources() if not (args.check and s["outside"])]
    for s in srcs:
        if why := missing(s):
            print(f"left out: {'a file outside the repository' if s['outside'] else s['file']}: {why}")
    srcs = [s for s in srcs if not missing(s)]
    if args.check:
        got = totals(run("built", "whole", srcs, args.processes))
        if got != BUILT:
            print(f"built, this repository's files, whole commits: {json.dumps(got)}; BUILT holds {json.dumps(BUILT)}")
            return 1
        return 0
    modes = args.mode or list(MODES + PEELS)
    seen = seen_otherwise() if {"rule", "lenient", *PEELS} & set(modes) else frozenset()
    results: dict = {}
    for mode in modes:
        for unit in ("whole",) if mode in PEELS else ("whole", "edits") if args.unit == "both" else (args.unit,):
            start = time.time()
            rows = run(mode, unit, srcs, args.processes, seen)
            results[f"{mode} {unit}"] = rows
            print("\n".join(report(mode, unit, srcs, rows)), f"({time.time() - start:.0f}s)", flush=True)
    for unit in ("whole", "edits"):
        for mode in ("rule", "lenient"):
            if f"off {unit}" in results and f"{mode} {unit}" in results:
                off, other = results[f"off {unit}"], results[f"{mode} {unit}"]
                for outside, said in ((False, "this repository's files"), (True, "files outside the repository")):
                    pick = [n for n, r in enumerate(off) if srcs[r[0]]["outside"] == outside]
                    if got := green([off[n] for n in pick], [other[n] for n in pick]):
                        print(f"code-span green with the proof rule off, then {mode}, {said}, {unit}: "
                              f"{json.dumps(got)}")
    lists = {}
    for mode in PEELS:
        if f"{mode} whole" in results:
            rows = results[f"{mode} whole"]
            for outside, said in ((False, "this repository's files"), (True, "files outside the repository")):
                got = step3([r for r in rows if srcs[r[0]]["outside"] == outside])
                lists[f"{mode}, {said}"] = got
                print(f"step 3 list, {mode}, {said}: {json.dumps(got['ends'])}")
                if outside:  # shapes hold no text, but of these files the totals alone are printed
                    print(f"    {len(got['steps'])} steps free {got['steps'][-1]['freed'] if got['steps'] else 0}")
                    continue
                for n, st in enumerate(got["steps"], 1):
                    print(f"    {n}. frees {st['frees']}, {st['freed']} in all: " +
                          "; ".join(shape_said(x) for x in st["shapes"]))
                print("    no shape frees: " + json.dumps(got["refused"]))
    if "rule whole" in results:
        mine = [r for r in results["rule whole"] if not srcs[r[0]]["outside"]]
        sent = sent_unproven(mine)
        lists["sent unproven, rule, this repository's files"] = sent
        print(f"shapes the rule sends that nothing proves, this repository's files: {len(sent)} in "
              f"{sum(bool(r[4].get('sent unproven')) for r in mine)} commits")
        for shape, n in sent:
            print(f"    {n} {shape_said(shape)}")
    if args.out:
        args.out.write_text(json.dumps({"sources": [{"file": s["file"], "last": s["last"]} if not s["outside"] else
                                                    {"outside": n} for n, s in enumerate(srcs)],
                                        "runs": results, "lists": lists}), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
