#!/usr/bin/env python3
"""PT-066, the fourth live run: what live.py's stage 7 sends, chosen on the model of a gdoc. Nothing here calls Google.

- G1: the shapes of the step 3 list (live.py `STEP_3_LIST`), each in an excerpt of one of this repository's commits
  (live.py `excerpts`) whose batch sends it. The candidates: each commit a peel of the replay frees (tests/roundtrip/
  replay.py `peel_one`, under the proposed rule and under `proven()`), its excerpts planned with the shapes that commit
  needs allowed (`replay.Gate`); and every commit's excerpts planned with the whole list allowed. A candidate counts
  where md2gdoc's push writes it on the model's import, the closing check and `fields_lost` pass, and the gdoc holds
  the md, and where nothing in it is what an item file may not hold (`private`: what reads as an id, an address or
  a name); it covers the list's shapes its batch sends that `proven()` does not hold. The fewest candidates
  that cover what the candidates cover, each next the one that covers most of what is left; then ordered by the
  list's order, and packed: a gdoc of up to MOST_SYNCS syncs of up to MOST_PICKS excerpts each, a pick put in only
  where, on the model, every sync of the gdoc is written, holds each of its picks' shapes and leaves the gdoc reading
  as the md.
- G3: words made up, one edit each, for each request kind, place and kind of paragraph where the proposed rule sends a
  shape `proven()` does not hold (the looser rule's own sends); where only proven shapes are found there, none.
- G8: the longest run of one file's commits that md2gdoc writes one after another on the model with the list
  allowed, each commit's md the one the commit before it left, MOST_COMMITS at most, the first file in the
  replay's order where two are as long.

Run from the repository root: python3 chadkit/work/PT-066/live8_select.py [--peel PATH] (about ten minutes; with
`--peel`, the peels' needs are read from, or written to, that JSON file). It prints live.py's `G1_GDOCS`,
`G3_EDITS` and `G8_CHAINS`, and what it could not find an edit for."""
import argparse
import json
import multiprocessing
import re
import signal
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tests" / "roundtrip"), str(ROOT / "tests"), str(ROOT)]
import live  # noqa: E402
import md2gdoc  # noqa: E402
import replay  # noqa: E402
import test_writer as W  # noqa: E402

D = W.D
KEPT = md2gdoc.proven
LIST = [s for _, s in live.STEP_3_LIST]
ORDER = {s: n for n, s in enumerate(LIST)}
MOST_PICKS, MOST_SYNCS, MOST_COMMITS, BIGGEST = 8, 3, 10, 6000


def _alarm(*_):
    raise TimeoutError


def written(before: str, after: str, gate, doc=None):
    """On the model, with `gate` as `proven`: the shapes the batch sends that `proven()` does not hold, the batch and
    the model's gdoc after it; None where md2gdoc does not write it clean."""
    doc = doc or D.Doc.parse(before, exact=False)
    if doc is None:
        return None
    get, export = doc.get(), doc.export()
    md2gdoc.proven = gate
    try:
        plan = W.planned(md2gdoc, before, get, export, after)
    finally:
        md2gdoc.proven = KEPT
    if plan is None or isinstance(plan, md2gdoc.Refusal):
        return None
    reqs = plan.requests()
    if md2gdoc._code_mark_sent(reqs):
        return None
    model = D.Doc.of(get, export)
    try:
        model.apply(reqs)
    except (D.Refused, D.Unknown):
        return None
    read = md2gdoc.read_literals(md2gdoc.units(after)[0], md2gdoc.units(model.export())[0])
    if list(zip([md2gdoc.reading(u) for u in read], md2gdoc.held(read))) != plan.expected() or \
            W.fields_lost(get, model.get()) or W.holds(model.export()) != W.holds(after):
        return None
    return sorted({s for s in md2gdoc.request_shapes(get, reqs) if not KEPT(s)}), reqs, model


def private(text: str) -> bool:
    """Whether the text holds what no item file may (tests/test_live.py `test_nothing_reads_as_an_id_or_an_address`):
    what reads as an id, an address or a name of the record's `ID_SHAPES`."""
    from test_pilot import ID_SHAPES  # noqa: PLC0415
    return bool(live.rt.leaks([text])) or any(x.search(text) for x in ID_SHAPES)


def _named(shapes) -> object:
    named = frozenset(shapes)
    return lambda s: KEPT(s) or s in named


SEEN: list = []


def _candidates(job):
    """A commit's excerpts written on the model, each with the shapes it sends unproven."""
    mode, file, commit, needs, before, after = job
    if mode == "all":
        gate = _named(LIST)
    else:
        gate = replay.Gate(replay.ProposedRule(SEEN[0], KEPT) if mode == "peel" else KEPT,
                           [tuple(x) for x in needs], SEEN[0])
    signal.signal(signal.SIGALRM, _alarm)
    out = []
    for k, (a, b) in enumerate(live.excerpts(before, after)):
        if "](#" in a + b or len(a) > BIGGEST or private(a + b):
            continue  # a link to an anchor md2gdoc refuses; or words an item file may not hold
        signal.alarm(20)
        try:
            got = written(live.packed([a]), live.packed([b]), gate)
            if got and mode != "all":  # the same batch with what it sent named alone
                again = written(live.packed([a]), live.packed([b]), _named(got[0]))
                got = got if again and again[0] == got[0] else None
        except Exception:  # noqa: BLE001 - an excerpt the model does not take is no candidate
            got = None
        finally:
            signal.alarm(0)
        if got and got[0]:
            out.append({"pick": (file, commit[:10], k), "sends": [tuple(s) for s in got[0]], "size": len(a)})
    return out


def pairs() -> dict:
    out = {}
    for f in replay.OWN:
        try:
            live.commit_pair(f, "")
        except ValueError:
            pass
        for h, v in live._PAIRS.get(f, {}).items():
            out[(f, h)] = v
    return out


def needs(path: Path | None) -> dict:
    """Each commit a peel frees, by peel: the shapes it needs."""
    if path and path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    srcs = [s for s in replay.sources() if not s["outside"]]
    out = {}
    for mode in replay.PEELS:
        rows = replay.run(mode, "whole", srcs, None, SEEN[0])
        out[mode] = [[srcs[r[0]]["file"], r[1], r[4]["needs"]] for r in rows
                     if r[2] in replay.WRITTEN and r[4].get("needs")]
    if path:
        path.write_text(json.dumps(out), encoding="utf-8")
    return out


def cover(cands: list[dict]) -> list[dict]:
    left = {s for c in cands for s in c["sends"] if s in ORDER}
    picks = []
    while left:
        best = max(cands, key=lambda c: (len(left & set(c["sends"])), -len(set(c["sends"]) - set(ORDER)),
                                         -c["size"]))
        picks.append(best)
        left -= set(best["sends"])
    return sorted(picks, key=lambda c: min(ORDER[s] for s in c["sends"] if s in ORDER))


def gdoc_takes(syncs: list[list[dict]]) -> bool:
    """Whether the model writes each sync of a gdoc of these picks, each batch sending each of its picks' shapes."""
    picks = [c["pick"] for sync in syncs for c in sync]
    gate = _named({s for sync in syncs for c in sync for s in c["sends"]})
    done: set = set()
    doc = None
    for sync in syncs:
        before = live.pack_text(picks, done)
        done |= {c["pick"] for c in sync}
        got = written(before, live.pack_text(picks, done), gate, doc)
        if got is None or not all(set(c["sends"]) <= set(got[0]) for c in sync):
            return False
        doc = got[2]
    return True


def pack(picks: list[dict]) -> list[list[list[dict]]]:
    gdocs: list = []
    for c in picks:
        for g in gdocs:
            tries = ([[*g[:-1], [*g[-1], c]]] if len(g[-1]) < MOST_PICKS else []) + \
                ([[*g, [c]]] if len(g) < MOST_SYNCS else [])
            ok = next((t for t in tries if gdoc_takes(t)), None)
            if ok:
                g[:] = ok
                break
        else:
            if gdoc_takes([[c]]):
                gdocs.append([[c]])
        print(f"# {c['pick']}: {len(gdocs)} gdocs", file=sys.stderr)
    return gdocs


PLACE_TEXTS = ("Alpha beta gamma delta", "Alpha [beta](https://example.com/b) gamma delta", "Alpha `beta` gamma delta",
               "Alpha *beta* gamma delta", "[Alpha](https://example.com/a) beta gamma delta",
               "Alpha beta gamma [delta](https://example.com/d)", "Alpha beta gamma `delta`",
               "Alpha [beta](https://example.com/b)gamma delta", "Alpha `beta`gamma delta", "Alpha **beta**gamma delta")
PLACE_KINDS = {"delete": "deleteContentRange", "insert": "insertText", "code": "weightedFontFamily on",
               "green": "foregroundColor on", "link": "link on", "bold": "bold on"}


def _place_of(s: tuple) -> str:
    b, a = s[4], s[5]
    return "start" if b == "edge" != a else "end" if a == "edge" != b else "beside a link" if "link" in (b, a) else \
        "beside a styled word" if "styled" in (b, a) else "inside"


def places() -> list[tuple]:
    """G3's edits: for each request kind, place and kind of paragraph, the first made-up edit whose shape there the
    proposed rule sends and `proven()` does not hold."""
    rule = replay.ProposedRule(SEEN[0], KEPT)
    found: dict = {}
    for kind in ("para", "bullet", "cell"):
        for text in PLACE_TEXTS:
            for stop in ("", "."):
                old = text + stop
                w = old.split(" ")
                for k in range(len(w)):
                    edits = [("delete", " ".join(w[:k] + w[k + 1:])), ("insert", " ".join(w[:k] + ["new"] + w[k:])),
                             ("insert", " ".join(w[:k + 1] + ["new"] + w[k + 1:]))]
                    m = re.fullmatch(r"(.*?[`)*]?)([A-Za-z]+)(\.?)", w[k])
                    if m and m.group(2) != "new":
                        for name, f in (("code", "`{}`"), ("link", "[{}](https://example.com/n)"), ("bold", "**{}**")):
                            edits.append((name, " ".join(w[:k] + [m.group(1) + f.format(m.group(2)) + m.group(3)] +
                                                         w[k + 1:])))
                    for name, new in edits:
                        if "``" in new or "****" in new or new == old:
                            continue
                        a, b = live.packed([live.one_place(kind, old)]), live.packed([live.one_place(kind, new)])
                        got = written(a, b, lambda s: KEPT(s) or rule(s))
                        if not got:
                            continue
                        for s in got[0]:
                            for req, field in PLACE_KINDS.items():
                                if field in s[:2] and (req != "insert" or name == "insert") and \
                                        (req not in ("code", "green") or name == "code"):
                                    found.setdefault((req, _place_of(s), kind), (name, old, new))
    out = []
    for (req, place, kind), (name, old, new) in sorted(found.items()):
        if (name, kind, old, new) not in {(e[0], e[2], e[3], e[4]) for e in out}:
            out.append((name, place, kind, old, new))
    return out


def chains(cap_size: int = 30000) -> list[tuple]:
    """G8: the longest run of one file's commits md2gdoc writes one after another on the model, the list allowed."""
    gate = _named(LIST)
    best = None
    for f in replay.OWN:
        pairs_ = list(live._PAIRS.get(f, {}).items())
        run, sends, doc = [], set(), None
        last = None
        for h, (a, b) in pairs_:
            if len(a) > cap_size:
                break
            if run and a != last:
                if best is None or len(run) > len(best[1]):
                    best = (f, list(run), set(sends))
                run, sends, doc = [], set(), None
            last = b
            got = written(a, b, gate, doc if run else None)
            if got is None:
                if best is None or len(run) > len(best[1]):
                    best = (f, list(run), set(sends))
                run, sends, doc = [], set(), None
                continue
            run.append(h[:10])
            sends |= set(got[0])
            doc = got[2]
            if len(run) == MOST_COMMITS:
                break
        if best is None or len(run) > len(best[1]):
            best = (f, list(run), set(sends))
        if best and len(best[1]) == MOST_COMMITS:
            break
    return [(best[0], tuple(best[1]), tuple(sorted(ORDER[s] for s in best[2])))] if best else []


def remainder() -> None:
    """The second run's G1 excerpts (live.py `H3_GDOCS`): those of the first run's syncs 2 and 3, which did not run,
    and those of its syncs 1 whose batch puts a row in, each written on the model as md2gdoc plans it now, the list
    and a new row's resets allowed; packed as G1's, up to 4 syncs of up to 10 excerpts in a gdoc."""
    gate = lambda s: KEPT(s) or s in ORDER or live.row_reset(s)  # noqa: E731
    later = [tuple(p) for syncs, _ in live.G1_GDOCS for sync in syncs[1:] for p in sync]
    first = [tuple(p) for syncs, _ in live.G1_GDOCS for p in syncs[0]]
    cands = []
    for p in later + first:
        a, b = live.excerpt(*p)
        if private(a + b):
            print(f"# left out, it holds what an item file may not: {p}")
            continue
        got = written(live.packed([a]), live.packed([b]), gate)
        if got is None:
            print(f"# left out, not written on the model now: {p}")
            continue
        rows = any("insertTableRow" in r for r in got[1])
        if p in first and not rows:
            continue
        cands.append({"pick": p, "sends": [tuple(x) for x in got[0]], "size": len(a)})
    global MOST_PICKS, MOST_SYNCS
    MOST_PICKS, MOST_SYNCS = 10, 4
    gdocs = pack(cands)
    print("H3_GDOCS = (")
    for g in gdocs:
        names = sorted({s for sync in g for c in sync for s in c["sends"]})
        shown = repr((tuple(tuple(c["pick"] for c in sync) for sync in g), tuple(names))) + ","
        print("\n".join(textwrap.wrap(shown, 116, initial_indent="    ", subsequent_indent="     ")))
    print(")")
    print(f"# {len(cands)} picks in {len(gdocs)} gdocs, {sum(len(g) for g in gdocs)} syncs")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--peel", type=Path)
    p.add_argument("--remainder", action="store_true", help="the second run's H3 alone")
    args = p.parse_args()
    if args.remainder:
        return remainder()
    SEEN.append(replay.seen_otherwise())
    every = pairs()
    jobs = [(mode, f, h, n, *every[(f, h)]) for mode, rows in needs(args.peel).items() for f, h, n in rows]
    jobs += [("all", f, h, [], a, b) for (f, h), (a, b) in every.items()]
    with multiprocessing.get_context("fork").Pool() as pool:
        cands = [c for got in pool.map(_candidates, jobs, chunksize=1) for c in got]
    picks = cover(cands)
    gdocs = pack(picks)
    print("G1_GDOCS = (")
    for g in gdocs:
        names = sorted({ORDER[s] for sync in g for c in sync for s in c["sends"]})
        shown = repr((tuple(tuple(c["pick"] for c in sync) for sync in g), tuple(names))) + ","
        print("\n".join(textwrap.wrap(shown, 116, initial_indent="    ", subsequent_indent="     ")))
    print(")")
    found = {s for g in gdocs for sync in g for c in sync for s in c["sends"]}
    print(f"# {len(cands)} candidates, {len(picks)} picks, {sum(len(s) for g in gdocs for s in g)} packed in "
          f"{len(gdocs)} gdocs; {len(found & set(ORDER))} of {len(LIST)} shapes")
    for group, s in live.STEP_3_LIST:
        if s not in found:
            print(f"# no edit found: {group} {replay.shape_said(s)}")
    print("G3_EDITS = (")
    for e in places():
        print("\n".join(textwrap.wrap(repr(e) + ",", 116, initial_indent="    ", subsequent_indent="     ")))
    print(")")
    print("G8_CHAINS = (")
    for c in chains():
        print("\n".join(textwrap.wrap(repr(c) + ",", 116, initial_indent="    ", subsequent_indent="     ")))
    print(")")


if __name__ == "__main__":
    main()
