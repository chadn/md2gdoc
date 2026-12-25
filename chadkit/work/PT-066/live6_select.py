#!/usr/bin/env python3
"""PT-066, the second live run (plan step 6's remainder): which recorded md edits to send to Google, so the fewest
steps prove the request shapes of the most refused edits. Nothing here calls Google.

Every recorded md edit md2gdoc refuses, on the gdoc Google's import made of its case, is planned again with the guard
of the block rewrite off: the batch in place, where `plan_b` gives one, and the block rewrite's. An edit is *unblocked*
once every shape of either batch that `proven` does not hold is measured, each matched. The picks are greedy (the pick
that unblocks the most, then the one that comes nearest to unblocking more), and are then packed into as few gdocs as
hold them: a gdoc is one case's file, or several joined by a blank line, and its steps the picks one after another,
each planned on the model by the writers live.py sends with, kept only where the batch still holds the shapes the
pick stands for, the model applies it and md2gdoc's closing check passes on the model.

Run from the repository root: python3 chadkit/work/PT-066/live6_select.py (about a minute). It prints live.py's
`E1_GDOCS`. It reads md2gdoc's `SHAPES` as they are, so once the run's shapes are admitted it picks what is left; with
`--after N`, it picks what E1's measurements so far leave, for N calls, a shape Google refused held out; with `--count`,
how many of the refused edits the shapes matched in stage 5's item files unblock instead, each judged by misses.py with
those shapes taken as proven."""
import collections
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tests" / "roundtrip"), str(ROOT / "tests"), str(ROOT)]
import live  # noqa: E402
import md2gdoc  # noqa: E402
import misses  # noqa: E402
import pilot  # noqa: E402
import test_writer as W  # noqa: E402

D = W.D
MOST_STEPS, MOST_FILES = 8, 8  # of one gdoc: a step planned on a gdoc many steps old says less of the edit's own
BUDGET = 560  # of the run's 1,000 calls to Google, the rest the recipes' and the literal form's
WORTH_A_GDOC = 2  # the edits a pick unblocks to take a gdoc of its own before the picks that fit beside others
# md2gdoc's own batch for three of the six shapes SHAPES holds from batches made by hand or forced alone (stage 4's
# B4, a rewrite forced): the one recorded md edit whose batch, as md2gdoc plans it, sends all three
BY_HAND = (("LK-559", "F01", "block"),)
REASONS = ("its rewrite needs a request md2gdoc has not yet seen Google apply in that place",
           "in one batch with the rewrite, a request of theirs")
# Two edits whose batch in place, once its shape is admitted, leaves a gdoc that does not read as the file (the model,
# misses.py with every shape taken as proven): never picked in place, and no reason to admit that shape
WRONG_IN_PLACE = {("TB-001", "F12"), ("TB-001", "F38")}


def lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def planned(make, get: dict, export: str) -> list | None:
    """The batch a writer of live.py plans on this gdoc, None where it plans none."""
    live.CURRENT["export"] = export
    try:
        return make(pilot.Doc(get), None)
    except (live.NoPlace, md2gdoc.Whole):
        return None


def wanted(get: dict, reqs: list | None) -> frozenset | None:
    return None if reqs is None else frozenset(s for s in md2gdoc.request_shapes(get, reqs) if not md2gdoc.proven(s))


def refused_edits() -> dict:
    """Each refused md edit with a batch to measure: (case, edit) to {mode: its unproven shapes}; and which of them
    md2gdoc refuses for a shape alone."""
    out, alone = {}, set()
    for cid, eid, side, text, get, export, _, after in W.user_rows():
        if side != "file" or "inlineObjects" in get or \
                any(md2gdoc.split_footer(t, "doc-1")[1] is not None for t in (text, after)):
            continue
        doc = D.Doc.of(get, export)
        if doc.export() != export:
            continue
        before, after = lf(text), lf(after)
        place = planned(live.place_writer(before, after), get, export)
        if place is not None and not wanted(get, place):
            continue
        block = planned(live.block_writer(before, after), get, export)
        got = {m: wanted(get, r) for m, r in (("place", place), ("block", block)) if r is not None}
        if not md2gdoc.BLOCK_GUARD:
            raise RuntimeError("the guard was left off")
        if block is not None and not got["block"]:
            continue  # written by a proven block rewrite
        if (cid, eid) in WRONG_IN_PLACE:
            got.pop("place", None)
        if got:
            out[cid, eid] = got
            if block is not None:
                alone.add((cid, eid))
    return out, alone


def unblocked(edits: dict, proven: frozenset) -> set:
    return {k for k, ways in edits.items() if any(s <= proven for s in ways.values())}


def picks(edits: dict) -> list[tuple]:
    """(case, edit, mode), the most worth first, until every edit is unblocked."""
    batches = {}
    for (cid, eid), ways in edits.items():
        for mode, shapes in ways.items():
            batches.setdefault(shapes, []).append((cid, eid, mode))
    have, out = frozenset(), []
    missing = lambda ways, p: min(len(s - p) for s in ways.values())  # noqa: E731
    while len(done := unblocked(edits, have)) < len(edits):
        left = [w for k, w in edits.items() if k not in done]

        def worth(shapes):
            near = sum((1 + missing(w, have | shapes)) ** -2 - (1 + missing(w, have)) ** -2 for w in left)
            return len(unblocked(edits, have | shapes)) - len(done) + 1.5 * near
        best = max(sorted(batches, key=lambda s: batches[s]), key=worth)
        out.append((*batches[best][0], best - have))
        have |= best
    return out


def simulate(files: tuple, steps: list) -> bool:
    """Whether the model takes the steps one after another on the gdoc of these files, each batch holding the shapes
    its pick stands for and passing the closing check."""
    first = live._case(files[0])
    if len(files) == 1:
        imp = live.rt.load_record(files[0], share=True)["raw"]["observed"]["import"]
        doc = D.Doc.of(D.get_of(imp["documents.get"]), D.text_of(imp["export"]))
    else:
        doc = D.Doc.parse(live.joined(files, []), exact=False)
    if doc is None:
        return False
    before = live.joined(files, []) if len(files) > 1 else lf(first)
    for n in range(len(steps)):
        cid, eid, mode, shapes = steps[n]
        try:
            after = live.joined(files, [s[:2] for s in steps[:n + 1]])
        except ValueError:
            return False  # two edits of one case on the same lines
        get, export = doc.get(), doc.export()
        live.CURRENT["plan"] = None
        make = {"place": live.place_writer, "block": live.block_writer}[mode]
        try:
            reqs = planned(make(before, after), get, export)
            if reqs is None or not shapes <= wanted(get, reqs):
                return False
            doc.apply(reqs)
        except Exception:  # noqa: BLE001 - a batch the model does not take is not packed
            return False
        if doc.export() == export or live.closing_of(live.CURRENT["plan"], doc.export()) != "passed":
            return False
        before = after
    return True


def calls(gdocs: list) -> int:
    """The calls to Google the gdocs take, each made twice: its create, trash and check, four for a read, and for each
    step its batch and a read (live.py, stage 4's ledger)."""
    return sum(2 * (7 + 5 * len(steps)) for _, steps in gdocs)


def packed(chosen: list, edits: dict) -> list[tuple]:
    """The picks in gdocs, (files, steps), under BUDGET: each pick put where it fits first, in a gdoc of its own
    case's file, then beside other files; one that fits none takes a gdoc of its own, at once where it unblocks
    WORTH_A_GDOC edits or more or is BY_HAND's, else after every other pick, the most worth
    first, while the budget lasts."""
    gdocs, later, have = [], [], frozenset()

    def fits(pick) -> bool:
        for n in sorted(range(len(gdocs)), key=lambda n: pick[0] not in gdocs[n][0]):
            files, steps = gdocs[n]
            if len(steps) >= MOST_STEPS or pick[0] not in files and len(files) >= MOST_FILES:
                continue
            ways = [files] if pick[0] in files else [files[:k] + (pick[0],) + files[k:] for k in
                                                     range(len(files), -1, -1)]
            if found := next((f for f in ways if simulate(f, [*steps, pick])), None):
                gdocs[n] = (found, [*steps, pick])
                return True
        return False

    def alone(pick) -> bool:
        if not simulate((pick[0],), [pick]):
            print(f"# {pick[:3]} does not go through the model on its own gdoc: left out", file=sys.stderr)
            return False
        gdocs.append(((pick[0],), [pick]))
        return True

    for pick in chosen:
        more = len(unblocked(edits, have | pick[3])) - len(unblocked(edits, have))
        if calls(gdocs) + 10 <= BUDGET and fits(pick) or \
                (more >= WORTH_A_GDOC or pick[:3] in BY_HAND) and calls(gdocs) + 24 <= BUDGET and alone(pick):
            have |= pick[3]
        else:
            later.append(pick)
    for pick in later:
        if calls(gdocs) + 10 <= BUDGET and fits(pick):
            continue
        if calls(gdocs) + 24 <= BUDGET:
            alone(pick)
    return gdocs


def count() -> None:
    """How many refused edits stage 5's shapes unblock: each refused edit run by misses.py's `facts` with those shapes
    taken as proven, the rest as they are; first the shapes matched in every measurement that sent them, then with
    those besides whose every miss is a step the model gives the same paragraphs, styles and lists for and another
    export alone; last with those besides whose other misses are batches the model does not take, which say nothing
    of the shape, and which a batch the model gives as Google did holds too."""
    edits, alone = refused_edits()
    ms = {n: m for item in live.STAGE_5 for n, m in (live.load_item(item) or {"measurements": {}})[
        "measurements"].items()}
    groups = live.shape_groups(ms)
    for group, shapes in groups.items():
        print(f"{len(shapes):5} shapes {group}")
    strict = frozenset(groups[live.SHAPE_GROUPS[0]])
    said: dict = {}  # each shape to what the model makes of every step that sent it
    for m in ms.values():
        states = {step["step"]: (step, before) for step, before, _ in pilot.states(m["runs"][0])}
        for name, shapes in m.get("shapes_not_proven_when_sent", []):
            step, before = states[name]
            answer = "refused" if "error" in step else live._step_model(before, step)
            for s in shapes:
                said.setdefault(tuple(s), set()).add(
                    "same" if answer == live.SAME else "export" if answer.startswith("the model gives the same Doc")
                    else "silent" if answer.startswith("the model does not take") else answer)
    export = frozenset(s for s, got in said.items() if got <= {"same", "export"})
    silent = frozenset(s for s, got in said.items() if got <= {"same", "export", "silent"} and "same" in got)
    for s, got in said.items():
        if got - {"same", "export", "silent"}:
            print(f"refused or otherwise: {s}: {sorted(got)}")
    was = md2gdoc.proven
    for label, matched in (("every measurement that sent it", strict), ("it or missed for the export alone",
                                                                      strict | export),
                           ("it or sent besides in a batch the model does not take", strict | export | silent)):
        print(f"matched in {label}: {len(matched)} shapes")
        md2gdoc.proven = lambda shape, matched=matched: was(shape) or shape in matched
        try:
            rows = [r for r in misses.run_all(set(edits)) if r["side"] == "md" and (r["case"], r["edit"]) in edits]
        finally:
            md2gdoc.proven = was
        for name, of in (("refused for a shape alone", alone), ("refused otherwise, their batch in place unproven",
                                                                set(edits) - alone)):
            mine = [r for r in rows if (r["case"], r["edit"]) in of]
            print(f"  of {len(of)} edits {name}: {dict(collections.Counter(r['verdict'] for r in mine))}")
            print(textwrap.fill("not as expected: " + " ".join(
                f"{r['case']}-{r['edit']}:{r['verdict']}" for r in mine if r["verdict"] != "as expected"), 120,
                initial_indent="    ", subsequent_indent="      "))


def measured() -> tuple[frozenset, frozenset]:
    """Of the batches E1 has sent: the shapes of those Google applied and the model gives the same paragraphs, styles
    and lists for, and the shapes not proven of those Google refused."""
    good, bad = set(), set()
    for m in (live.load_item("E1") or {"measurements": {}})["measurements"].values():
        sent = {step: {tuple(x) for x in shapes} for step, shapes in m["shapes_not_proven_when_sent"]}
        for step, before, _ in pilot.states(m["runs"][0]):
            if "reply" in step and "the same Doc" in live._step_model(before, step):
                good |= sent[step["step"]]
            elif "error" in step:
                bad |= sent[step["step"]]
    return frozenset(good), frozenset(bad - good)


def main() -> None:
    global BUDGET
    if sys.argv[1:] == ["--count"]:
        return count()
    edits, alone = refused_edits()
    if sys.argv[1:2] == ["--after"]:
        BUDGET = int(sys.argv[2])
        good, bad = measured()
        edits = {k: {m: s - good for m, s in ways.items() if not s & bad} for k, ways in edits.items()}
        edits = {k: ways for k, ways in edits.items() if ways and all(ways.values())}
        alone &= set(edits)
    chosen = picks(edits)
    print(f"# {len(alone)} edits refused for a shape alone, {len(edits) - len(alone)} more with a batch in place "
          f"refused for one; {len(chosen)} picks prove every shape")
    have = frozenset()
    chosen = [(*k, edits[k[:2]][k[2]]) for k in BY_HAND if k[:2] in edits] + [p for p in chosen if p[:3] not in BY_HAND]
    gdocs = packed(chosen, edits)
    print("E1_GDOCS = (")
    for files, steps in gdocs:
        have |= frozenset().union(*(s[3] for s in steps))
        print("\n".join(textwrap.wrap(f"({files!r}, {tuple(s[:3] for s in steps)!r}),", 120, initial_indent="    ",
                                      subsequent_indent="     ")))
    print(f")\n# {len(gdocs)} gdocs, {sum(len(s) for _, s in gdocs)} steps, "
          f"{calls(gdocs)} calls: {len(unblocked(edits, have) & alone)} of "
          f"the {len(alone)}, {len(unblocked(edits, have) - alone)} of the rest, if every shape matches")


if __name__ == "__main__":
    main()
