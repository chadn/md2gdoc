#!/usr/bin/env python3
"""PT-079: what a refusal costs over repeated syncs, offline, on the model of a gdoc.

    python3 chadkit/work/PT-079/held.py                 # this repository's files, as tests/roundtrip/replay.py reads
    MD2GDOC_REPLAY_FILES=PATH python3 chadkit/work/PT-079/held.py            # also the files outside the repository
    python3 chadkit/work/PT-079/held.py --edits PATH    # PATH: `replay.py --mode built --unit edits --out PATH`
    python3 chadkit/work/PT-079/held.py --list          # also each sync refused alone: its day, commit and cause

Each commit of a file is one sync, as in the replay. `alone`: the gdoc holds the version before the commit, which
is the replay's own count, and what a person gets who runs `sync --replace` after every refusal. `left behind`: a
refused sync leaves the gdoc where it was, so the next sync carries every commit since the last one written. A
version the model does not build is taken as written and counted apart. With --edits: of the edits of each commit
refused alone, how many are written when made alone (one that needs no write counts), the most a sync that held back
only the refused block could carry.
Nothing calls Google; about four minutes."""

import argparse
import collections
import json
import multiprocessing
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")]

import replay  # noqa: E402

WRITTEN = ("in place", "block rewrite", "nothing to write")


def one(job):
    """One file's syncs: (commit, outcome alone, why, outcome with the gdoc left behind, why)."""
    n, src = job
    rows, gdoc, prev = [], None, None
    for commit, text in replay.versions(src, False):
        if text is None:
            gdoc = prev = None
            continue
        if prev is None:
            gdoc = text
        elif prev != text:
            alone = replay.outcome(prev, text)
            if gdoc == prev:
                held = alone
            else:
                held = ("nothing to write", "", {}) if gdoc == text else replay.outcome(gdoc, text)
            rows.append((commit, alone[0], alone[1], held[0], held[1]))
            if held[0] != "refused":
                gdoc = text
        prev = text
    return n, rows


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--edits", type=Path)
    p.add_argument("--list", action="store_true")
    args = p.parse_args()
    srcs = [s for s in replay.sources() if not replay.missing(s)]
    with multiprocessing.get_context("fork").Pool() as pool:
        got = dict(pool.map(one, list(enumerate(srcs)), chunksize=1))
    alone_of = collections.defaultdict(collections.Counter)
    if args.edits:
        for row in json.loads(args.edits.read_text())["runs"]["built edits"]:
            alone_of[(row[0], row[1])][row[2]] += 1
    outside = 0
    for n, src in enumerate(srcs):
        rows = got[n]
        if src["outside"]:
            outside += 1
        name = f"outside the repository, file {outside}" if src["outside"] else src["file"]
        a = collections.Counter(r[1] for r in rows)
        h = collections.Counter(r[3] for r in rows)
        ended = sum(1 for x, y in zip(rows, rows[1:]) if x[3] == "refused" and y[3] != "refused")
        line = (f"{name}: syncs {len(rows)}; alone, refused {a['refused']}, not modelled {a['not modelled']}; "
                f"left behind, refused {h['refused']}, not modelled {h['not modelled']}, refusals that ended {ended}")
        if args.edits:
            c = collections.Counter()
            none = 0
            for r in rows:
                if r[1] == "refused":
                    e = alone_of[(n, r[0])]
                    w = sum(e[k] for k in WRITTEN)
                    c["edits"] += sum(e.values())
                    c["written"] += w
                    none += not w
            line += (f"; edits of the commits refused alone {c['edits']}, written alone {c['written']}, "
                     f"commits with none {none}")
        print(line)
        if args.list:
            for r in rows:
                if r[1] == "refused":
                    day = replay.git(src["repo"], "log", "-1", "--format=%cs", r[0]).strip()
                    print(f"    {day} {r[0][:10]} {r[2]}")


if __name__ == "__main__":
    main()
