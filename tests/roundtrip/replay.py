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

The modes (MODES): `https` stands on `built`, and `off`, `rule`, `lenient` and `strict` each on `https`:

- `built`: md2gdoc as it is, the strict proof rule in force (PROOF_RULE; PD-006's looser rule rejected 2026-12-17);
- `https`: every relative link target written as `https://x.com/` and the target, as step 2 measured before relative
  links were written;
- `off`: and the proof rule off, `proven()` always true;
- `rule`: and PD-006's looser rule (`ProposedRule`, which reads `md2gdoc.refused_by_rule`), the outcomes `https`'s,
  each refusal told by its clause;
- `lenient`: the same rule, read the other way where PD-006 says less (`ProposedRule`, `lenient`);
- `strict`: and the strict rule in force, SHAPES alone (`md2gdoc.proven_strictly`), each refusal told by its shape.

In `rule`, `lenient` and `strict` a refusal is told by what stopped the plan in place (the shape and the rule's
clause, or why in words) and then why the block was not rewritten (`outcome`, `Gate`); a refusal's first shape is
often not its last. The peels (PEELS), whole commits, links as `https`: `peel` under the rule and `peel-proof` under
`proven_strictly()`. Each commit refused is run again with the shape that refused it allowed, until it is
written or refused for a reason that is no shape (`peel_one`); from the shapes each commit took, the step 3 list
(`step3`): the shapes to send to Google, in the order that frees the most commits for each shape. The `rule` run
also lists the shapes the rule sends that SHAPES does not hold (`sent_unproven`).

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
MODES = ("built", "https", "off", "rule", "lenient", "strict")
PEELS = ("peel", "peel-proof")  # whole commits only, links as `https`: under the rule, and under `proven_strictly()`
PEEL_BASE: list = []  # the base a peel's workers put in (`mode_on`)
END = "\n\nThe end line.\n"
TIMEOUT = 120  # seconds a plan may take; none took three on the laptop of 2026-12-16
OUTCOMES = ("in place", "block rewrite", "refused", "format lost", "closing check failed", "nothing to write",
            "not modelled", "timeout", "error")
# What `built` gives over OWN up to PIN, whole commits. A change of md2gdoc that moves it is seen here: run
# `python3 tests/roundtrip/replay.py --mode built --unit whole`, check that each move is the change's, and set this to
# its line `built, this repository's files, whole`
BUILT = {"in place": 254, "block rewrite": 20, "refused": 66, "nothing to write": 1, "not modelled": 1}
# Every mode over OWN up to PIN, as `python3 tests/roundtrip/replay.py` prints them: tests/test_replay.py holds them
# with MD2GDOC_ROUNDTRIP_ALL
ALL = {
    "built whole": BUILT,
    "built edits": {"in place": 579, "block rewrite": 24, "refused": 93, "format lost": 1, "nothing to write": 3,
        "not modelled": 4},
    "https whole": {"in place": 254, "block rewrite": 20, "refused": 66, "nothing to write": 1, "not modelled": 1},
    "https edits": {"in place": 579, "block rewrite": 24, "refused": 93, "format lost": 1, "nothing to write": 3,
        "not modelled": 4},
    "off whole": {"in place": 287, "block rewrite": 12, "refused": 39, "format lost": 1, "closing check failed": 1,
        "nothing to write": 1, "not modelled": 1},
    "off edits": {"in place": 630, "block rewrite": 16, "refused": 48, "format lost": 2, "closing check failed": 1,
        "nothing to write": 3, "not modelled": 4},
    "rule whole": {"in place": 271, "block rewrite": 14, "refused": 55, "nothing to write": 1, "not modelled": 1},
    "rule edits": {"in place": 606, "block rewrite": 16, "refused": 74, "format lost": 1, "nothing to write": 3,
        "not modelled": 4},
    "lenient whole": {"in place": 271, "block rewrite": 14, "refused": 53, "format lost": 2, "nothing to write": 1,
        "not modelled": 1},
    "lenient edits": {"in place": 607, "block rewrite": 15, "refused": 70, "format lost": 5, "nothing to write": 3,
        "not modelled": 4},
    "strict whole": {"in place": 254, "block rewrite": 20, "refused": 66, "nothing to write": 1, "not modelled": 1},
    "strict edits": {"in place": 579, "block rewrite": 24, "refused": 93, "format lost": 1, "nothing to write": 3,
        "not modelled": 4}}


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
        said = "a link to a kind of target no request was measured writing"  # (`md2gdoc.sendable_target`)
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


WRITERS_PROVEN = md2gdoc.proven_strictly  # SHAPES alone, which no mode replaces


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
    timed = hasattr(signal, "SIGALRM")  # Windows has no SIGALRM: there a sync runs to its end, with no time limit
    if timed:
        signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(TIMEOUT)
    try:
        return outcome(job[2], job[3])
    except TimeoutError:
        return "timeout", "", {}
    except Exception as e:  # counted, never raised: a fault of one sync stops no other
        return "error", type(e).__name__, {}
    finally:
        if timed:
            signal.alarm(0)


# ---- the rule


ITEMS = md2gdoc.ITEM_KINDS  # the kinds of a paragraph that is a list item (`_skeleton`)
ROWS = md2gdoc.ROW_REQUESTS


class ProposedRule:
    """PD-006's looser rule of 2026-12-15, rejected 2026-12-17 (`md2gdoc.refused_by_rule`, PROOF_RULE "looser",
    one implementation), as a callable that says why it refuses: a request is sent where a shape of SHAPES matches it
    in fields 1 to 3 and 7, whatever fields 4 to 6 say, with its exceptions. Its readings where PD-006 says less, as
    the replay chose them at step 2 of the plan (PT-066, "Step 2 of the plan of 2026-12-15 built"): "proven" is
    SHAPES; every request but an insert or a row has its extent in field 4 matched; a table's row is held to its
    proven shapes; an insert is matched against the inserts that hold no class of PLACED_CLASSES; what was seen
    refused or done otherwise, md2gdoc's SEEN_OTHERWISE unless `seen` is given, refuses every shape that matches it in
    the fields the rule reads. With `lenient`, the other reading of the two last, for mode `lenient` alone: a table's
    row matched like any request, and only the very shapes seen otherwise refused."""

    def __init__(self, seen=None, lenient: bool = False):
        self.seen = None if seen is None else frozenset(seen)
        self.keys = None if seen is None else frozenset(md2gdoc.rule_key(k) for k in self.seen)
        self.lenient = lenient

    @staticmethod
    def key(shape: tuple) -> tuple:
        """Fields 1 to 3 and 7, and for a request other than an insert or a row its extent, field 4."""
        return md2gdoc.rule_key(shape)

    def why(self, shape: tuple) -> str:
        """Why the rule refuses a shape, by its clause; "" where it is sent."""
        return md2gdoc.refused_by_rule(shape, self.lenient, self.seen, self.keys)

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
    """The shapes Google was seen to refuse or to write otherwise than the model: md2gdoc's SEEN_OTHERWISE, which
    tests/test_docmodel.py holds equal to the evidence (`seen_otherwise` there)."""
    return md2gdoc.SEEN_OTHERWISE


@contextlib.contextmanager
def mode_on(mode: str, seen=frozenset()):
    """md2gdoc with the mode's `proven` put in, for the run alone; a peel's base put in `PEEL_BASE` for its workers."""
    kept = md2gdoc.proven
    if mode == "off":
        md2gdoc.proven = lambda shape: True
    elif mode in ("rule", "lenient"):
        md2gdoc.proven = Gate(ProposedRule(seen or None, mode == "lenient"))
    elif mode == "strict":
        md2gdoc.proven = Gate(md2gdoc.proven_strictly, seen=seen)
    elif mode in PEELS:
        PEEL_BASE[:] = [ProposedRule(seen or None) if mode == "peel" else md2gdoc.proven_strictly, seen]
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
    seen = seen_otherwise() if {"rule", "lenient", "strict", *PEELS} & set(modes) else frozenset()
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
