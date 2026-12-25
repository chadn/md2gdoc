#!/usr/bin/env python3
"""PT-066 step 3, the test that decided the proof rule (2026-12-17): the fourth live run's shapes held out of the
commits they were picked from, the real-edit replay run under the strict rule and PD-006's looser rule alike. Nothing
here calls Google.

- Leave one file out: for each of this repository's md files (tests/roundtrip/replay.py `OWN`), every shape the fourth
  live run (stage 7) alone admitted whose clean steps are all built from that file's own commits (G1 and H3 syncs that
  hold an excerpt of it, its J chain) is taken out of SHAPES, and with it out of INSERT_PLACES and INSERT_CLASSES
  (`md2gdoc.use_shapes`); that file's whole commits and single edits are then replayed under both rules with the same
  reduced SHAPES. A clean step is one of stage 7 neither in LEFT_WRONG nor in GDOC_NOT_THE_MODEL_S
  (tests/test_docmodel.py).
- Split by time: every commit of those files up to the replay's pin, oldest first; the shapes all of whose clean steps
  hold a commit of the later half taken out, and the later half's commits replayed.

For each rule: written clean (in place or by a block rewrite), refused, format lost, closing check failed; how many of
the looser rule's extra clean writes send a shape nothing proves; and the syncs the looser rule loses formatting in or
fails the closing check of where the strict rule does not. The bar set before the run: the looser rule stays only if,
left one file out, it writes at least 10 more of the whole commits clean than the strict rule, with no format lost or
failed closing check the strict rule does not have.

Run from the repository root: python3 chadkit/work/PT-066/holdout.py [--json PATH] (some minutes on every core;
with `--json`, every count is also written there)."""
import argparse
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tests" / "roundtrip"), str(ROOT / "tests"), str(ROOT)]

import md2gdoc  # noqa: E402
import replay as R  # noqa: E402
import test_docmodel as T  # noqa: E402
import live  # noqa: E402

CLEAN = ("in place", "block rewrite")
FILE = r"((?:chadkit|docs)/[\w.-]+\.md|README\.md) ([0-9a-f]{10})"


def evidence() -> tuple[set, dict]:
    """The shapes stage 7 alone admitted, and for each the sources, (file, full commit), of each clean step that sent
    it; a step built from no file of the repository has none."""
    six, seven = T.stage_rule(6), T.stage_rule(7)
    later = {k for k, c in seven.items() if c == "admitted" and six.get(k) != "admitted"}
    stage = {n: r["stage"] for n, r in T.live_items().items()}
    whats = {(f"live {name} {mname} {run.get('run')}", s["step"]): s.get("what", "")
             for name, rec in T.live_items().items() for mname, m in rec["measurements"].items()
             for run in m.get("runs", []) for s in run.get("steps", [])}
    chains = {item: (f, set(cs)) for item, f, cs in live.J_CHAINS}
    full = {h[:10]: h for f in R.OWN for h in R.git(str(ROOT), "log", "--format=%H", R.PIN, "--", f).split()}

    def sources(st) -> set:
        item = st[0].split(" ")[1]
        if item in chains:
            f, cs = chains[item]
            c = st[1].split(" ")[-1]
            return {(f, full.get(c, c))} if c in cs else {(f, full.get(h, h)) for h in cs}
        if item in ("G1", "H3"):
            return {(f, full.get(c, c)) for f, c in re.findall(FILE, whats.get((st[0], st[1]), ""))}
        return set()

    clean = collections.defaultdict(list)
    for st in T.live_shared()[1]:
        if stage[st[0].split(" ")[1]] == 7 and not T._named_step(st[0], st[1], T.LEFT_WRONG | T.GDOC_NOT_THE_MODEL_S):
            for k in set(md2gdoc.request_shapes(st[2], st[4])) & later:
                clean[k].append(sources(st))
    return later, clean


def dropped(later: set, clean: dict, out) -> set:
    """The shapes each of whose clean steps holds a source `out` says yes to."""
    return {k for k in later if clean[k] and all(any(out(s) for s in srcs) for srcs in clean[k])}


def replayed(shapes, srcs: list[dict], unit: str, pick=None) -> dict:
    """The syncs of `unit` over `srcs` under each rule, with SHAPES made `shapes` for the run."""
    full = md2gdoc.SHAPES
    md2gdoc.use_shapes(shapes)
    try:
        return {mode: [r for r in R.run(mode, unit, srcs, seen=md2gdoc.SEEN_OTHERWISE) if pick is None or pick(r)]
                for mode in ("strict", "rule")}
    finally:
        md2gdoc.use_shapes(full)


def tally(rows: dict) -> dict:
    out = {}
    for mode, name in (("strict", "strict"), ("rule", "looser")):
        c = collections.Counter(r[2] for r in rows[mode])
        out[name] = {"clean": c["in place"] + c["block rewrite"], "refused": c["refused"],
                     "format lost": c["format lost"], "closing check failed": c["closing check failed"],
                     "other": sum(v for k, v in c.items() if k not in (*CLEAN, "refused", "format lost",
                                                                         "closing check failed"))}
    strict = [r[2] in CLEAN for r in rows["strict"]]
    extra = [r for r, s in zip(rows["rule"], strict) if r[2] in CLEAN and not s]
    out["looser extra clean"] = len(extra)
    out["of them sending a shape nothing proves"] = sum(bool(r[4].get("sent unproven")) for r in extra)
    out["strict clean, looser not"] = sum(s and r[2] not in CLEAN for r, s in zip(rows["rule"], strict))
    bad = ("format lost", "closing check failed")
    out["looser bad, strict not"] = [[r[1][:10], r[2]] for r, s in zip(rows["rule"], rows["strict"])
                                     if r[2] in bad and s[2] not in bad]
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--json", help="write every count there too")
    args = p.parse_args(argv)
    later, clean = evidence()
    result = {"stage 7 shapes": len(later), "leave one file out": {}, "split by time": {}}
    every = {u: {"strict": [], "rule": []} for u in ("whole", "edits")}
    for f in R.OWN:
        src = {"repo": str(ROOT), "file": f, "last": R.PIN, "outside": False}
        gone = dropped(later, clean, lambda s, f=f: s[0] == f)
        result["leave one file out"][f] = {"taken out": len(gone)}
        for unit in ("whole", "edits"):
            rows = replayed(md2gdoc.SHAPES - gone, [src], unit)
            for mode in rows:
                every[unit][mode] += rows[mode]
            result["leave one file out"][f][unit] = tally(rows)
    for unit in ("whole", "edits"):
        result["leave one file out"]["every file, " + unit] = tally(every[unit])
    order = R.git(str(ROOT), "log", "--reverse", "--format=%H", R.PIN, "--", *R.OWN).split()
    late = set(order[len(order) // 2:])
    gone = dropped(later, clean, lambda s: s[1] in late)
    split = result["split by time"]
    split.update({"commits": len(order), "later half": len(late), "taken out": len(gone)})
    srcs = [{"repo": str(ROOT), "file": f, "last": R.PIN, "outside": False} for f in R.OWN]
    for unit in ("whole", "edits"):
        split[unit] = tally(replayed(md2gdoc.SHAPES - gone, srcs, unit, pick=lambda r: r[1] in late))
    loo = result["leave one file out"]
    for unit in ("whole", "edits"):
        t = loo["every file, " + unit]
        print(f"leave one file out, {unit}: strict {t['strict']}, looser {t['looser']}; looser extra clean "
              f"{t['looser extra clean']} ({t['of them sending a shape nothing proves']} sending a shape nothing "
              f"proves), looser bad where strict is not: {t['looser bad, strict not']}")
    for unit in ("whole", "edits"):
        t = split[unit]
        print(f"split by time, {unit} ({len(late)} later commits): strict {t['strict']}, looser {t['looser']}; "
              f"looser extra clean {t['looser extra clean']}, looser bad where strict is not: "
              f"{t['looser bad, strict not']}")
    w = loo["every file, whole"]
    met = w["looser"]["clean"] - w["strict"]["clean"] >= 10 and not w["looser bad, strict not"] and \
        not loo["every file, edits"]["looser bad, strict not"]
    print("the bar:", "met" if met else "not met")
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
