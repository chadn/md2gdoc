#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "markdown-it-py==4.3.0",
#   "mistune==3.4.0",
# ]
# ///
"""The design measured on the round-trip record: run it, and it prints and writes results.txt beside it.

    uv run tests/roundtrip/design/sim.py

Part 1 carries every applied Doc edit of the raw layer whose export changed into the case's file, by carry.py, and
has judge.py, which reads with another library and shares no code with the carry, say whether each carried file is
wrong; and it looks at how each stop is written into the file. Part 2 plants faults in the carry, by plants.py,
and counts what the check and the judge let through. Part 3 puts two recorded edits of one case together: as two
syncs one after the other, and as two changes found in one sync. Part 4 replays the scenarios where both sides
changed through the carry and the merge. Part 5 asks the rules that need no carry what they would have done with
the recorded commands of release 0.1.0, by stage1.py. Part 6 puts the exports of the write-side pilot recording,
which are real, through the carry: its chains of edits on one unit, every other write read as an edit made in the
Doc, and the literal form of a tick on its way back; those carries are rows for the plants too. The run ends by
holding every number the decision record
states against the numbers printed here, and fails when one is not found, a plant passes or changes nothing, or a
carry is wrong. No call to Google. Of md2gdoc.py two functions are used, both read from the tag v0.1.0 by `git show` and
never from the working tree: the merge the design keeps as it is, in part 4, and release 0.1.0's footer split, which
part 5 measures.
"""

from __future__ import annotations

import collections
import difflib
import json
import multiprocessing
import re
import subprocess
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[2])]

import carry  # noqa: E402
import judge  # noqa: E402
import plants  # noqa: E402
import stage1  # noqa: E402
import store  # noqa: E402
from reader import units  # noqa: E402

ORDINARY = {"D01": "word changed", "D02": "word changed", "D17": "word changed", "D03": "line added",
            "D16": "line added", "D04": "paragraph added", "D08": "paragraph added", "D09": "paragraph added",
            "D05": "line deleted", "D18": "paragraph deleted", "D06": "split", "D19": "split", "D07": "join",
            "D20": "join"}
CLASSES = ("clean", "unchanged", "conflict", "by design", "WRONG")
RECORD = HERE.parents[2] / "chadkit" / "decisions" / "PD-005-one-reader-paired-texts.md"
BOTH = {"F61": "D01", "F62": "D01", "F65": "D01", "F63": "D03", "F64": "D05", "F66": "D09"}
# Numbers the decision record states that no script here computes, each with where it comes from.
GIVEN = {"0.6": "the share of words for a near pair, carry.py's NEAR", "850": "the Docs allowed for step 3",
         "10,000": "the paragraph count warned at init, a guess"}


RELEASE = "v0.1.0"


def release():
    """md2gdoc.py as release 0.1.0 has it, read from the tag and never from the working tree: part 4 uses its
    merge, which the design keeps as it is, and part 5 measures its footer split against the design's rule. A
    proof of the design must not move when the product is built toward the design."""
    if "md2gdoc_release" not in sys.modules:
        source = subprocess.run(["git", "-C", str(HERE.parents[2]), "show", RELEASE + ":md2gdoc.py"],
                                capture_output=True, text=True, check=True).stdout
        module = types.ModuleType("md2gdoc_release")
        sys.modules["md2gdoc_release"] = module
        exec(compile(source, RELEASE + ":md2gdoc.py", "exec"), module.__dict__)
    return sys.modules["md2gdoc_release"]


def load():
    folder = HERE.parent / "record"
    shared = store.shared(folder)
    return {p.stem: store.unpack(json.loads(p.read_text()), shared) for p in sorted(folder.glob("[A-Z]*.json"))}


def text(x):
    return x["text"] if isinstance(x, dict) and "text" in x else x


def edits(record):
    """Every applied Doc edit of the raw layer with a changed export: case, edit, file, last export, new export."""
    for cid, c in record.items():
        o = c.get("raw", {}).get("observed", {})
        if "export" not in o.get("import", {}):
            continue
        for eid, e in o.get("edits", {}).items():
            if "after" in e and "error" not in e and "not_applicable" not in e:
                last, new = text(o["import"]["export"]), text(e["after"]["export"])
                if last != new:
                    yield cid, c, eid, e, text(c["input"]), last, new


def one(file_text, last, new):
    """One carry: its class, the cause when it stopped, the carried text, the way of writing, and what was done
    or, when it stopped, the conflict."""
    try:
        carried, way, state = carry.carry_checked(file_text, last, new)
    except carry.Conflict as x:
        return ("by design" if x.design else "conflict"), x.cause, None, None, x
    wrong = judge.wrong(file_text, last, new, carried)
    if wrong:
        return "WRONG", wrong[0], carried, way, state
    return ("unchanged" if carried == file_text else "clean"), None, carried, way, state


def table(title, rows, out):
    out.append("")
    out.append(title)
    width = max(len(k) for k in rows)
    out.append("  %s  %6s %9s %8s %9s %6s  %s" % (" " * width, *CLASSES, "all"))
    for k in rows:
        r = rows[k]
        out.append("  %s  %6d %9d %8d %9d %6d  %d" % (k.ljust(width), *(r[c] for c in CLASSES), sum(r.values())))


TARGET = re.compile(r"\]\(<?([^)\s>]+)")


def unmarked(marked: str):
    """A marked file with every conflict taken out again, the file's side kept: this file's own reading of the
    markers, not the carry's."""
    out, side = [], 0
    for line in marked.split("\n"):
        if line == "<<<<<<< " + carry.OURS:
            side = 1
        elif side and line == "=======":
            side = 2
        elif side and line.startswith(">>>>>>> " + carry.THEIRS):
            side = 0
        elif side < 2:
            out.append(line)
    return out


def doc_sides(marked: str) -> str:
    out, side = [], 0
    for line in marked.split("\n"):
        if line == "<<<<<<< " + carry.OURS:
            side = 1
        elif side and line == "=======":
            side = 2
        elif side and line.startswith(">>>>>>> " + carry.THEIRS):
            side = 0
        elif side == 2:
            out.append(line)
    return "\n".join(out)


def job_carry(row):
    """Part 1 for one edit: what the tables count."""
    cid, eid, file_text, last, new = row
    got, cause, carried, way, state = one(file_text, last, new)
    n = collections.Counter()
    if way:
        for step, fi, before, after, kept in state[3]:
            if before > 1 and kept:
                n["changed units that were wrapped over lines"] += 1
                n["of those, the wrap kept"] += before == after
    elif state.stops:
        x = state
        N, _ = units(new)
        n["edits with a stopped stretch of units"] += 1
        n["stopped stretches, each written as one conflict"] += x.stretches[0]
        n["edits of more than one stretch"] += x.stretches[1] > 1
        n["conflict blocks written"] += x.marked.count("<<<<<<< " + carry.OURS)
        a, b = unmarked(x.marked.replace("\r\n", "\n")), x.partial.replace("\r\n", "\n").split("\n")
        n["outside its markers the marked file is the carried file, line for line"] += \
            [y for y in a if y.strip()] == [y for y in b if y.strip()]
        googles = {"http://" + t for t in TARGET.findall(file_text) if "://" not in t}
        exported = "\n".join("\n".join(N[k]["src"]) for _, step, i, j, _, _ in x.stops
                             for k in ([i] if step == "insert" else [j] if j is not None else []))
        n["stopped edits whose Doc unit, as exported, holds the file's relative target in Google's spelling"] += \
            bool(set(TARGET.findall(exported)) & googles)
        n["of those, still so between the markers"] += bool(set(TARGET.findall(doc_sides(x.marked))) & googles)
        n["edits stopped that carried another stretch"] += x.partial != file_text
    else:
        n["edits stopped whole (the Doc's body emptied)"] += 1
    try:  # what the check is for: the first way of writing, with the check left out
        (first, want), st = carry.carry(file_text, last, new, carry.MODES[0])
        if not st[6] and carry.check(file_text, first, want, st) is not None:
            n["first way of writing stopped by the check"] += 1
            n["of those, the judge calls the stopped file wrong"] += \
                bool(judge.wrong(file_text, last, new, carry.restore(file_text, first)))
    except carry.Conflict:
        pass
    return cid, eid, got, cause, way, n


def part_carry(record, rows, pool, out):
    by_edit, by_feature, by_kind = (collections.defaultdict(collections.Counter) for _ in range(3))
    total, ordinary = collections.Counter(), collections.Counter()
    causes = collections.defaultdict(list)
    ways, counts = collections.Counter(), collections.Counter()
    names = {eid: e["edit"]["kind"] for _, _, eid, e, _, _, _ in edits(record)}
    same = collections.defaultdict(list)
    for cid, eid, got, cause, way, n in pool.map(job_carry, rows, chunksize=16):
        counts.update(n)
        if cause:
            causes["%s: %s" % (got, cause)].append(cid + " " + eid)
        if got == "unchanged":
            same[eid].append(cid)
        if way:
            ways[way] += 1
        total[got] += 1
        by_edit[eid][got] += 1
        by_feature[record[cid]["feature"]][got] += 1
        if eid in ORDINARY:
            ordinary[got] += 1
            by_kind[ORDINARY[eid]][got] += 1
    out.append("PART 1 - EVERY APPLIED DOC EDIT OF THE RAW LAYER WITH A CHANGED EXPORT, CARRIED INTO THE FILE")
    out.append("  unchanged: the carry passed and the file is byte for byte what it was")
    out.append("  conflict, by design: a stretch of the edit's units was stopped; by design when a rule stops it")
    table("All edits", {"all": total}, out)
    table("Ordinary edits (D01-D09, D16-D20)", dict(by_kind, **{"all ordinary": ordinary}), out)
    n = sum(ordinary.values())
    out.append("  conflicts on ordinary edits: %d of %d, %.1f%%; by design %d; WRONG %d" % (
        ordinary["conflict"], n, 100 * ordinary["conflict"] / n, ordinary["by design"], ordinary["WRONG"]))
    table("By edit", {"%s %s" % (k, names[k][:58]): by_edit[k] for k in sorted(by_edit)}, out)
    table("By feature", {k: by_feature[k] for k in sorted(by_feature)}, out)
    out.append("")
    out.append("Every conflict and stop by cause: count, of ordinary edits, cause, the first three cases")
    for cause, cases in sorted(causes.items(), key=lambda kv: (kv[0].split(":")[0], -len(kv[1]))):
        out.append("  %4d %4d  %s | %s" % (len(cases), sum(c.split()[1] in ORDINARY for c in cases), cause,
                                           ", ".join(cases[:3])))
    out.append("")
    out.append("Unchanged, by edit: " + "; ".join("%s %d (%s)" % (k, len(v), ", ".join(v[:3]))
                                                  for k, v in sorted(same.items())))
    out.append("How the carries that passed were written: " + ", ".join("%s %d" % kv for kv in ways.items()))
    out.append("  words: the changed tokens alone; marks: with the marks around them; unit: the unit's text whole")
    out += ["%s: %d" % kv for kv in sorted(counts.items(), key=lambda kv: kv[0].startswith(("of", "and")))
            if not kv[0].startswith(("of", "and"))]
    for head, tail in (("changed units that were wrapped over lines", "of those, the wrap kept"),
                       ("first way of writing stopped by the check",
                        "of those, the judge calls the stopped file wrong"),
                       ("stopped edits whose Doc unit, as exported, holds the file's relative target in Google's "
                        "spelling", "of those, still so between the markers")):
        out.append("%s: %d; %s: %d" % (head, counts[head], tail, counts[tail]))
    return total, ordinary


def merge(base, a, b):
    """Two changes of one text put into one, by lines; nothing where they touch the same or adjacent lines."""
    B, A, C = base.split("\n"), a.split("\n"), b.split("\n")
    ops = []
    for side in (A, C):
        ops.append([o for o in difflib.SequenceMatcher(None, B, side, autojunk=False).get_opcodes()
                    if o[0] != "equal"])
    if any(not (x[2] < y[1] or y[2] < x[1]) for x in ops[0] for y in ops[1]):
        return None
    out = list(B)
    for i1, i2, new in sorted([(o[1], o[2], A[o[3]:o[4]]) for o in ops[0]] +
                              [(o[1], o[2], C[o[3]:o[4]]) for o in ops[1]], reverse=True):
        out[i1:i2] = new
    return "\n".join(out)


def job_two(item):
    """Part 3 for one case: every ordered pair of its ordinary edits, and every stopped edit beside a clean one."""
    cid, es = item
    n, lost = collections.Counter(), []
    alone = {k: one(*v) for k, v in es.items()}
    for a in es:
        for b in es:
            if a == b or b not in ORDINARY or alone[b][0] != "clean":
                continue
            both = merge(es[a][1], es[a][2], es[b][2])
            if a in ORDINARY and alone[a][0] == "clean":
                if both is None:
                    n["two syncs: the edits touch the same or adjacent lines, no export can be put together"] += 1
                else:  # the file after A, the export after A, then the export with B too
                    got = one(alone[a][2], es[a][2], both)
                    n["two syncs: chains"] += 1
                    n["two syncs: the second sync " + got[0]] += 1
                    if got[0] != "clean":
                        lost.append("%s %s then %s" % (cid, a, b))
                    if a < b:
                        once = one(es[a][0], es[a][1], both)
                        n["one sync, two changes: pairs"] += 1
                        n["one sync, two changes: " + once[0]] += 1
                        n["one sync, two changes: the file is the file two syncs give"] += once[2] == got[2]
            elif alone[a][0] in ("conflict", "by design") and both is not None:
                once = one(es[a][0], es[a][1], both)
                n["one sync, a stopped change and a clean one: pairs"] += 1
                if once[2] is not None:
                    n["one sync, a stopped change and a clean one: carried whole, and not judged wrong"] += \
                        once[0] != "WRONG"
                    lost += ["%s %s with %s" % (cid, a, b)] if once[0] == "WRONG" else []
                elif once[4].stretches[1] < 2 or once[4].stretches[0] == once[4].stretches[1]:
                    n["one sync, a stopped change and a clean one: side by side, one stretch, stopped together"] += 1
                    lost += ["%s %s with %s" % (cid, a, b)] if once[4].partial != es[a][0] else []
                else:
                    n["one sync, a stopped change and a clean one: apart"] += 1
                    if once[4].partial == alone[b][2]:
                        n["one sync, a stopped change and a clean one: apart, and the clean one is carried"] += 1
                    else:
                        lost.append("%s %s with %s" % (cid, a, b))
    return n, lost


def part_two(record, pool, out):
    by_case = collections.defaultdict(dict)
    for cid, c, eid, e, file_text, last, new in edits(record):
        by_case[cid][eid] = (file_text, last, new)
    n, lost = collections.Counter(), []
    for counts, cases in pool.map(job_two, list(by_case.items()), chunksize=4):
        n.update(counts)
        lost += cases
    out += ["", "PART 3 - TWO RECORDED EDITS OF ONE CASE TOGETHER (the second export is put together by lines)",
            "  two syncs: the file and the last export are what the first sync left; both edits ordinary and clean",
            "  one sync: both changes are in the new export at once"]
    out += ["  %s: %d" % kv for kv in sorted(n.items())]
    out.append("  not as said: %d%s" % (len(lost), (": " + ", ".join(lost[:6])) if lost else ""))
    return len(lost)


def part_both(record, out):
    """The scenarios where the file and the Doc both changed, replayed with no network: the file is the tool
    layer's file as edited, the Doc's change is the raw layer's edit, carried onto the file as it was and merged."""
    md2gdoc = release()
    n, notes = collections.Counter(), []
    for cid, c in record.items():
        mine = c.get("tool", {}).get("observed", {}).get("file_edits", {})
        raw = c.get("raw", {}).get("observed", {})
        for k in sorted(mine):
            if k not in BOTH or mine[k]["edit"]["with_doc"]["id"] != BOTH[k]:
                continue
            e = raw.get("edits", {}).get(BOTH[k])
            if not e or "after" not in e or "error" in e:
                n[k + ": the Doc edit was refused by Google or is not in the raw layer"] += 1
                continue
            local, edited = text(c["input"]), text(mine[k]["file_before_sync"])
            got = one(local, text(raw["import"]["export"]), text(e["after"]["export"]))
            if got[2] is None:
                n[k + ": the carry stopped"] += 1
                continue
            merged, conflicts = md2gdoc.merge3(local, edited, got[2])
            n[k + (": merged, no conflict" if not conflicts else ": a conflict, both versions kept")] += 1
            if k == "F65" and conflicts:
                notes.append(cid)
    out += ["", "PART 4 - BOTH SIDES CHANGED: THE DOC'S EDIT CARRIED ONTO THE FILE AS IT WAS, THEN merge3()",
            "  F61 other places; F62 the same place, other words; F63 a line added in the same place;",
            "  F64 the file changes a line the Doc deletes; F65 the same change on both; F66 both add a last line"]
    out += ["  %s: %d" % kv for kv in sorted(n.items())]
    out.append("  F65 with a conflict: %s" % ", ".join(notes))


def part_side(record, out):
    """What a conflict would put between the markers for a unit whose relative target Google rewrote: the record
    holds no stop on such a unit, so the unit of a carried edit is written as a stop would write it."""
    case = record["LK-573"]
    o = case["raw"]["observed"]
    last, new = text(o["import"]["export"]), text(o["edits"]["D01"]["after"]["export"])
    F, S, N = (units(t)[0] for t in (text(case["input"]), last, new))
    pairs, _ = carry.pair(F, S)
    out += ["", "THE DOC'S SIDE OF A CONFLICT, MADE UP: LK-573 raw D01's unit written as a stop would write it"]
    for step, i, j in carry.align(S, N):
        if step == "change" and i in pairs:
            out.append("      the file's unit:      %s" % " / ".join(F[pairs[i]]["src"]))
            out.append("      the Doc's, exported:  %s" % " / ".join(N[j]["src"]))
            out.append("      between the markers:  %s" % " / ".join(carry.doc_side(F[pairs[i]], S[i], N[j])))


def made_rows(record):
    """Two made-up edits for the plants that no recorded edit can show: a word added in the Doc that needs an
    escape in the file, and a unit moved in the Doc, which the file holds with a `[-]`."""
    para = record["PA-001"]
    last = text(para["raw"]["observed"]["import"]["export"])
    rows = [("made", "a word that needs an escape", text(para["input"]), last,
             last.replace("before", "\\*before\\*", 1))]
    case = record["TL-001"]
    hand = next(h for h in case["hand"]["edits"] if "before" in h and "after" in h)
    lines = text(hand["before"]["export"]).split("\n")
    items = [k for k, x in enumerate(lines) if x.lstrip().startswith("- [")]
    moved = list(lines)
    moved.insert(items[-1], moved.pop(items[0]))
    mine = [re.sub(r"\[[ xX]\]", "[-]", x, count=1) if "Alpha" in x else x for x in text(case["input"]).split("\n")]
    return rows + [("made", "a unit moved", "\n".join(mine), "\n".join(lines), "\n".join(moved))]


def part_tasks(record, out):
    """Made-up task-list edits, named as made up: the Doc's side is the recorded hand edit of a tick and an untick,
    or that export with one line moved or added; the file's side is the case's file with a box made `[-]`."""
    case = record.get("TL-001", {})
    hand = case.get("hand", {}).get("edits") or []
    hand = next((h for h in (hand if isinstance(hand, list) else [hand]) if "before" in h and "after" in h), None)
    out += ["", "MADE-UP TASK-LIST EDITS (synthetic; the Doc's side from the one recorded hand edit)"]
    if not hand:
        out.append("  no hand edit in the record")
        return
    last, ticked, file_text = text(hand["before"]["export"]), text(hand["after"]["export"]), text(case["input"])
    lines = last.split("\n")
    items = [k for k, x in enumerate(lines) if x.lstrip().startswith("- [")]
    moved = list(lines)
    moved.insert(items[-1], moved.pop(items[0]))
    added = lines[:items[-1] + 1] + ["- [ ] Delta task four"] + lines[items[-1] + 1:]
    added[items[-1]] = added[items[-1]].rstrip() + "  "
    resolved = [re.sub(r"\[[ xX]\]", "[-]", x, count=1) if "Alpha" in x else x for x in file_text.split("\n")]
    other = [re.sub(r"\[[ xX]\]", "[-]", x, count=1) if "Gamma" in x else x for x in file_text.split("\n")]
    for name, f, n in (("a tick in the Doc on a box the file holds as [-]", "\n".join(resolved), ticked),
                       ("a tick and an untick in the Doc, another box of the file being [-]", "\n".join(other),
                        ticked),
                       ("a task line added at the list's end in the Doc, the file holding a [-]", "\n".join(other),
                        "\n".join(added)),
                       ("a task line moved down in the Doc, the file holding it as [-]", "\n".join(resolved),
                        "\n".join(moved))):
        got = one(f, last, n)
        shown = [x for x in (got[2] or "").split("\n") if x.lstrip().startswith("- [")]
        out.append("  %s: %s%s" % (name, got[0], (" (" + got[1] + ")") if got[1] else ""))
        out.append("      file before: %s" % " / ".join(x for x in f.split("\n") if x.lstrip().startswith("- [")))
        out.append("      file after:  %s" % " / ".join(shown))


def part_pairs(record, out):
    """How the file's units pair with the import's export: where the words differ, the stand-in reader or Google's
    converter reads the file another way."""
    n = collections.Counter()
    cases = collections.defaultdict(set)
    for cid, c in record.items():
        o = c.get("raw", {}).get("observed", {})
        if "export" not in o.get("import", {}):
            continue
        F, _ = units(text(c["input"]))
        S, _ = units(text(o["import"]["export"]))
        pairs, moved = carry.pair(F, S)
        n["imports"] += 1
        n["units of the files"] += len(F)
        for j, i in pairs.items():
            how = "moved" if j in moved else "same words" if carry.loose(F[i]) == carry.loose(S[j]) else "near words"
            n["paired, " + how] += 1
            n["units not paired by the same words"] += how != "same words"
            if how != "same words":
                cases[how].add(cid)
        for i, u in enumerate(F):
            if i not in pairs.values():
                how = "front matter" if u.get("opaque") else "no words" if not u["text"].strip() else "words"
                n["file unit unpaired, " + how] += 1
                n["units not paired by the same words"] += 1
                cases["file unit unpaired, " + how].add(cid)
        for j in range(len(S)):
            if j not in pairs:
                n["export unit unpaired"] += 1
                cases["export unit unpaired"].add(cid)
    out.append("")
    out.append("PAIRING THE FILE WITH ITS IMPORT'S EXPORT")
    out += ["  %s: %d" % kv for kv in n.items()]
    for how, ids in sorted(cases.items()):
        feats = collections.Counter(i[:2] for i in ids)
        out.append("  %s, %d cases, by case prefix: %s" % (how, len(ids), " ".join("%s %d" % kv for kv in sorted(
            feats.items()))))


PILOT = HERE.parent / "pilot"


def pilot_rows():
    """The write-side pilot recording, run A of each measurement: {row: {name: (file, [(step, export after)])}}, the
    first export being the one before any step. Read here with store.py alone; the recorder is not run."""
    out = {}
    for p in sorted(PILOT.glob("row-[0-9][0-9].json")):
        rec = store.unpack(json.loads(p.read_text()), share=True)
        out[rec["row"]] = {
            name: (text(m["input"]), [(None, text(m["runs"][0]["before"]["export"]))] +
                   [(x["step"], text(x["after"]["export"])) for x in m["runs"][0]["steps"] if "after" in x])
            for name, m in rec["measurements"].items()}
    return out


def chain(name, file_text, exports, n, rows, bad):
    """One sync after each step whose export moved, the file and the last export being what the sync before left;
    a chain ends at its first carry that is not clean."""
    for k in range(1, len(exports)):
        if exports[k][1] == exports[k - 1][1]:
            continue
        if file_text is None:
            n["not run: the chain ended at a step before"] += 1
            continue
        rows.append((name, exports[k][0], file_text, exports[k - 1][1], exports[k][1]))
        got = one(*rows[-1][2:])
        n[got[0]] += 1
        if got[0] not in ("clean", "unchanged"):
            bad.append("%s %s: %s (%s)" % (name, exports[k][0], got[0], got[1]))
        file_text = got[2] if got[0] in ("clean", "unchanged") else None


def boxes(t) -> str:
    return " / ".join(x.rstrip() for x in (t or "").split("\n") if x.lstrip().startswith("- ["))


def part_pilot(out):
    """Part 6: the pilot's exports, which are real, as the Doc's side. Returns the carries as rows for the plants,
    and how many were judged wrong."""
    pilot = pilot_rows()
    status = json.loads((PILOT / "_status.json").read_text())
    out += ["", "PART 6 - THE WRITE-SIDE PILOT'S EXPORTS, WHICH ARE REAL, AS THE DOC'S SIDE (tests/roundtrip/pilot/)",
            "  measurements: %d, each on two Docs; Docs created: %d; run A of each is read here" % (
                sum(len(v) for v in pilot.values()), status["docs_created"])]
    ids = collections.Counter()
    for p in sorted(PILOT.glob("row-[0-9][0-9].json")):
        for m in store.unpack(json.loads(p.read_text()), share=True)["measurements"].values():
            for x in (x for run in m["runs"] for x in run["steps"] if "error" in x):
                ids["batches sent with a stale requiredRevisionId and refused with HTTP %d" % x["error"]["status"]] += 1
            for x in (x for run in m["runs"] for x in run["steps"] if "revision_id" in x.get("after", {})):
                rev = x["after"]["revision_id"]
                if x["kind"] == "later":
                    ids["waits with nothing written"] += 1
                    ids["of those, the revision id is the one read before"] += \
                        rev["is_the_one_read_before_the_step"] is True
                elif rev["is_the_one_in_the_reply"] is not None:
                    ids["applied batches: %s" % x["kind"]] += 1
                    ids["of those, the next documents.get holds the reply's revision id: %s" % x["kind"]] += \
                        rev["is_the_one_in_the_reply"] is True
    out += ["  the revision id a batchUpdate's reply gives, against the documents.get read after it, both runs:"]
    out += ["    %s: %d" % kv for kv in sorted(ids.items())]
    rows, wrong = [], 0
    n, once, bad, late = collections.Counter(), collections.Counter(), [], []
    for name, (file_text, exports) in pilot[7].items():
        chain(name, file_text, exports, n, rows, bad)
        for k in range(1, len(exports)):
            if exports[k][1] != exports[0][1]:
                got = one(file_text, exports[0][1], exports[k][1])
                once[got[0]] += 1
                late += ["%s %s: %s (%s)" % (name, exports[k][0], got[0], got[1])] * (got[0] != "clean")
    out += ["", "Row 7, real chains of edits on one unit: D17, D03, D06 (the split falls inside a word), D01",
            "  one sync after each edit: " + ", ".join("%s %d" % kv for kv in sorted(n.items())),
            "  carries: %d; not clean: %d%s" % (sum(n[c] for c in CLASSES), len(bad),
                                                ": " + "; ".join(bad) if bad else ""),
            "  one sync that meets the first two, three or four edits together: " +
            ", ".join("%s %d" % kv for kv in sorted(once.items())),
            "  carries: %d; not clean: %d%s" % (sum(once.values()), len(late), ": " + "; ".join(late) if late else "")]
    wrong += n["WRONG"] + once["WRONG"]
    out += ["", "Every other write of the pilot, read as an edit made in the Doc and carried into the case's file,",
            "one sync after each write (a chain ends at its first carry that is not clean):",
            "  %-4s %6s %9s %8s %9s %6s  %s" % ("row", *CLASSES, "not run")]
    every = []
    for row in sorted(pilot):
        if row == 7:
            continue
        n, bad = collections.Counter(), []
        for name, (file_text, exports) in pilot[row].items():
            chain(name, file_text, exports, n, rows, bad)
        out.append("  %-4d %6d %9d %8d %9d %6d  %d" % (row, *(n[c] for c in CLASSES), n[
            "not run: the chain ended at a step before"]))
        every += ["row %d %s" % (row, x) for x in bad]
        wrong += n["WRONG"]
    out += ["  not clean, each one:"] + ["    " + x for x in every]

    def after(name, row, step=None):
        return next(e for s, e in pilot[row][name][1] if s == step)

    def made(t, old, new):
        assert old in t, old
        return t.replace(old, new, 1)

    tl = pilot[1]["TL-001 literal tick"][0]
    word = pilot[1]["one-word literal tick"][0]
    ticked, resolved = made(tl, "- [ ] Alpha", "- [x] Alpha"), made(tl, "- [ ] Gamma", "- [-] Gamma")
    e0, e1 = after("TL-001 literal tick", 1), after("TL-001 literal tick", 1, "tick")
    real = after("TL-001 whole replace", 6, "tick")
    l1, l2 = after("TL-001 literal form", 6, "resolve"), after("TL-001 literal form", 6, "move a ticked line")
    w0, w1 = after("one-word literal tick", 1), after("one-word literal tick", 1, "tick")
    both = made(e1, "- [ ] \\[x\\] Alpha", "- [x] \\[x\\] Alpha")
    own = made(tl, "- [ ] Alpha", "- [ ] [x] Alpha")
    T = "- [x] Beta task two / - [ ] Gamma task three"
    cases = (  # the file, the Doc's last export, its new one; then the class and the file's task lines expected
        ("the file's tick is in the Doc as the literal form; that text is deleted in the Doc (row 1, untick)",
         ticked, e1, e0, "clean", "- [ ] Alpha task one / " + T),
        ("the same on a list of one-word items (row 1)", made(word, "- [ ] Alpha", "- [x] Alpha"), w1, w0,
         "clean", "- [ ] Alpha / - [x] Beta / - [ ] Gamma"),
        ("the literal form in the Doc; the Doc then holds a real tick and no text (row 6, tick by a whole replace)",
         ticked, e1, real, "unchanged", "- [x] Alpha task one / " + T),
        ("the literal form in the Doc; a word of that item changed in the Doc (made up from row 1's export)",
         ticked, e1, made(e1, "Alpha task one", "Alpha CHANGED one"), "clean", "- [x] Alpha CHANGED one / " + T),
        ("the literal form in the Doc; a word of the item after it changed (made up from row 1's export)",
         ticked, e1, made(e1, "Beta task two", "Beta CHANGED two"), "clean",
         "- [x] Alpha task one / - [x] Beta CHANGED two / - [ ] Gamma task three"),
        ("the literal form in the Doc; a person ticks the real box and the text stays (made up from row 1's "
         "export; hole W1)", ticked, e1, both, "unchanged", "- [x] Alpha task one / " + T),
        ("a real tick and the tool's text both in the Doc; a person unticks the box (made up; hole W1)",
         ticked, both, e1, "clean", "- [ ] Alpha task one / " + T),
        ("`[-] ` as text in the Doc for the file's `[-]`; that text is deleted in the Doc (row 6's two exports, "
         "turned)", resolved, l1, e0, "clean", "- [ ] Alpha task one / - [x] Beta task two / - [ ] Gamma task three"),
        ("`[-] ` as text in the Doc for the file's `[-]`; a word of the item before it changed (made up from row "
         "6's export)", resolved, l1, made(l1, "Beta task two", "Beta CHANGED two"), "clean",
         "- [ ] Alpha task one / - [x] Beta CHANGED two / - [-] Gamma task three"),
        ("a person's own words: the Doc gains `[x] ` in an open box's item and the file's box is open, so it is "
         "text (row 1, tick)", tl, e0, e1, "clean", "- [ ] \\[x\\] Alpha task one / " + T),
        ("a person's own words: the Doc gains `[-] ` the same way (row 6, resolve)", tl, e0, l1, "clean",
         "- [ ] Alpha task one / - [x] Beta task two / - [ ] \\[-\\] Gamma task three"),
        ("a person's own words: the file itself holds `[x] ` as text in an open box; the Doc deletes it (the "
         "attack's case B2, row 1's exports)", own, e1, e0, "clean", "- [ ] Alpha task one / " + T),
        ("a person's own words: the same file; a word of that item changed in the Doc (made up)", own, e1,
         made(e1, "Alpha task one", "Alpha CHANGED one"), "clean", "- [ ] [x] Alpha CHANGED one / " + T),
        ("a person's own words: the same file; a person ticks the real box and deletes that text in the Doc (made "
         "up; hole W1)", own, e1, made(e0, "- [ ] Alpha", "- [x] Alpha"), "clean", "- [x] Alpha task one / " + T),
    )
    out += ["", "The literal form of a tick on its way back: the file, the Doc's last export and its new one.",
            "`\\[x\\]` behind a box is the tool's literal only where the file holds that line in that state; each case",
            "states the outcome it must have, and the run fails on another.",
            "  pairing of the file with the export that holds a literal tick, units not paired by the same words: "
            "%d of %d (TL-001), %d of %d (one-word items)" % tuple(
                x for f, e in ((ticked, e1), (made(word, "- [ ] Alpha", "- [x] Alpha"), w1))
                for F, S in [(units(f)[0], carry.resolve(units(f)[0], units(e)[0], [])[0])]
                for x in (len(F) - sum(carry.loose(F[i]) == carry.loose(S[j]) for j, i in carry.pair(F, S)[0].items()),
                          len(F)))]
    for name, f, last, new, cls, lines in cases:
        rows.append(("tick", name[:60], f, last, new))
        got = one(f, last, new)
        ok = got[0] == cls and boxes(got[2]) == lines
        wrong += not ok
        out += ["  %s: %s%s%s" % (name, got[0], (" (" + got[1] + ")") if got[1] else "",
                                 "" if ok else "  NOT AS EXPECTED: %s, %s" % (cls, lines)),
                "      the Doc before:  %s" % boxes(last), "      the Doc after:   %s" % boxes(new),
                "      file before:     %s" % boxes(f), "      file after:      %s" % boxes(got[2])]
        text = carry.stale(f, last, new)
        out += ["      the tool's text to take out of the Doc: %s" % " / ".join(x.rstrip() for x in text)] * bool(text)
    para, block = pilot[9]["PA-001 literal blocks"][0], "```python\nqq = 1\nqq_two = 2\n```\n\n"
    mine = made(para, "Alpha line one", block + "Alpha line one")
    own = made(after("PA-001 literal blocks", 9, "a code block"), "block.  \n", "block.\n\n")
    out += ["", "A literal code block on its way back (made up from row 9's export: an empty line put before the "
            "literal's lines, as two newlines give; the file holds the block as a fence)"]
    for name, new in (("a word changed beside it", made(own, "Alpha line one", "Alpha CHANGED one")),
                      ("a word changed inside it", made(own, "qq \\= 1", "qq \\= 9")),
                      ("its lines deleted in the Doc", own[:own.index("\\`")] + own[own.index("Alpha line"):])):
        got = one(mine, own, new)
        wrong += got[0] == "WRONG"
        out.append("  %s: %s%s" % (name, got[0], (" (" + got[1] + ")") if got[1] else ""))
        if got[4] is not None and got[2] is None:
            out += ["      | " + x for x in got[4].marked.split("\n")]
    return rows, wrong


NUMBER = re.compile(r"(?<![\w.,-])\d[\d,]*(?:\.\d+)?%?(?![\w-])")
NOT_COUNTS = re.compile(r"\A---\n.*?\n---\n|`[^`\n]*`|https?://\S+|\]\([^)]*\)|\b[A-Z]{1,3}-?\d[\w-]*|U\+[0-9A-F]+"
                        r"|\b\d+\.\d+\.\d+\b|\b\d{4}-\d\d-\d\d\b|\nRelated:[^\n]*", re.S)


def numbers(body: str):
    return {x.rstrip(".,").replace(",", "") for x in NUMBER.findall(body)}


def record_says(total, ordinary, out):
    """The decision record's numbers held against the numbers printed here. Its two rows of measured properties
    must be the rows computed. Every other number it states, of two digits or more or a share, must be a number
    this run printed, or one of GIVEN; ids, dates, addresses and code are no counts."""
    out += ["", "THE DECISION RECORD'S NUMBERS AGAINST THESE"]
    bad = 0
    body = RECORD.read_text() if RECORD.exists() else ""
    for label, counts in (("All edits", total), ("Ordinary edits", ordinary)):
        mine = [counts[c] for c in CLASSES] + [sum(counts.values())]
        m = re.search(r"(?m)^\| %s[^|]*\|(.*)\|\s*$" % label, body)
        said = [int(x.strip().replace(",", "")) for x in m.group(1).split("|")] if m else None
        out.append("  %s: the record %s, computed %s%s" % (label, said, mine, "" if said == mine else "  DIFFERENT"))
        bad += said != mine
    printed = numbers("\n".join(out)) | {x.replace(",", "") for x in GIVEN}
    stated = sorted(x for x in numbers(NOT_COUNTS.sub(" ", body)) if len(x.rstrip("%")) > 1)
    missing = [x for x in stated if x not in printed]
    out.append("  numbers the record states: %d; not printed by this run and not given: %d%s" % (
        len(stated), len(missing), (": " + ", ".join(missing)) if missing else ""))
    out += ["  given, computed by no script: %s (%s)" % kv for kv in GIVEN.items()]
    return bad + len(missing)


def main():
    record = load()
    out = []
    rows = [(cid, eid, f, s, n) for cid, _, eid, _, f, s, n in edits(record)]
    with multiprocessing.Pool() as pool:
        total, ordinary = part_carry(record, rows, pool, out)
        part_pairs(record, out)
        tail = []
        real, wrong = part_pilot(tail)
        planted, passed = plants.report(plants.run(rows + made_rows(record) + real))
        out += ["", "PART 2 (every edit of part 1; two made-up ones, a word that needs an escape and a unit moved; "
                "and the %d carries of part 6)" % len(real)]
        out += planted[1:]
        lost = part_two(record, pool, out)
    part_both(record, out)
    part_side(record, out)
    part_tasks(record, out)
    md2gdoc = release()
    out += ["", "PART 5 - THE RULES THAT NEED NO CARRY, ON THE RECORDED COMMANDS OF RELEASE 0.1.0",
            "  (md2gdoc.py is read from the tag %s for parts 4 and 5, never from the working tree)" % RELEASE, ""]
    for lines in (stage1.rule_read(record), stage1.rule_sides(record),
                  stage1.rule_footer(record, md2gdoc.split_footer), stage1.rule_markers(record)):
        out += lines
    out += tail
    differ = record_says(total, ordinary, out)
    (HERE / "results.txt").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    if differ or passed or total["WRONG"] or lost or wrong:
        sys.exit("FAILED: %d numbers of the record differ or are not printed, %d plants passed both or changed "
                 "nothing, %d carries WRONG, %d pairs of edits not as said, %d carries of the pilot's exports WRONG"
                 % (differ, passed, total["WRONG"], lost, wrong))


if __name__ == "__main__":
    main()
