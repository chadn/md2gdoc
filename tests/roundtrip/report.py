#!/usr/bin/env python3
"""The README's generated block, from the status file and the case files. Offline; reads the record and writes
nothing but that block of README.md. It is the one writer of the block.

    python3 tests/roundtrip/report.py readme [--check]

It is not one of the three files whose SHA-256 every section carries (record.py, cases.py, store.py), so the words
of the block can change without the recorder's state changing. Every number in the block is read from the status
file or counted from the case files here; none is typed.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import cases as cases_mod  # noqa: E402
import record as rt  # noqa: E402

README = HERE / "README.md"
START = "<!-- generated from the status file and the case files by the report script's `readme`: start -->"
END = "<!-- generated: end -->"
INDEX = "Runs in which md2gdoc acted on a wrong or one-off answer"
INDEX_ROWS = 30  # the rows the block shows; the status file holds every one
SECOND_MOST = 24  # the scenarios a line on the second `sync` names
LIST_MOST = 40  # the names a line of the block lists before it says how many more there are

# What a row of the index did, worst first: the order of the rows the block shows.
DAMAGE = (("the file it left differs", "the file"), ("the state file's `snapshot` differs", "the snapshot"),
          ("the state file's `local` differs", "the state's local text"), ("md2gdoc raised", "an exception"),
          ("wrote the Doc by", "how the Doc was written"), ("exit code", "the exit code"))


MARK = "\ue907"  # what a `documents.get` holds where a native code block opens and closes
CLASSES = ("the range holds one of a block's two marks U+E907", "the range holds both marks U+E907 of a block",
           "the range holds its segment's last newline", "the range holds neither")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*([^\n]*)$", re.M)


def _segment(content: list, chars: dict, ends: set) -> None:
    """One segment of a Doc, the body or a table cell: the character at each index, and the index of the
    segment's last newline. In this record a deletion whose range holds one was refused 42 times and applied 6
    times (D44 on TB-001 and TB-558)."""
    last = None
    for element in content:
        if "paragraph" in element:
            for run in element["paragraph"]["elements"]:
                at = run["startIndex"]
                for ch in run.get("textRun", {}).get("content", ""):
                    chars[at] = ch
                    at += 2 if ord(ch) > 0xFFFF else 1  # an index counts UTF-16 code units
            last = element["endIndex"] - 1
        elif "table" in element:
            for row in element["table"]["tableRows"]:
                for cell in row["tableCells"]:
                    _segment(cell["content"], chars, ends)
            last = None
    if last is not None:
        ends.add(last)


def range_class(doc: dict, requests: list) -> str:
    """Which of CLASSES the requests of one Doc edit fall in, read from the `documents.get` before the edit. A
    native code block opens with one U+E907 and closes with another, so the marks of a body pair up in order: a
    deletion whose range takes in one mark of a pair and not the other, one that takes in whole pairs alone, one
    that takes in the last newline of the body or of a table cell, or none of these. The first that holds, in
    that order. The classes say what the recorder sent; what Google did with each is counted, not assumed."""
    chars: dict = {}
    ends: set = set()
    _segment(doc["body"]["content"], chars, ends)
    marks = sorted(k for k, ch in chars.items() if ch == MARK)
    got = 3
    for request in requests:
        rng = request.get("deleteContentRange", {}).get("range")
        if not rng:
            continue
        a, b = rng.get("startIndex", 0), rng["endIndex"]
        pairs = collections.Counter(n // 2 for n, k in enumerate(marks) if a <= k < b)
        got = min(got, 0 if 1 in pairs.values() else 1 if pairs else 2 if any(a <= k < b for k in ends) else 3)
    return CLASSES[got]


def doc_edits(recs: dict, every_footer_run: bool = True):
    """(case, layer, edit id, entry, class) for every Doc edit the record holds with the requests that were sent:
    the raw layer's, the tool layer's, the footer-on runs' (the first run's alone where the status file's counts
    are of one run a case), and the Doc edit made before a file edit (F61 to F66)."""
    for case_id, rec in recs.items():
        parts = [("raw", rec["raw"]["observed"], "import", ("edits",))] if "raw" in rec else []
        if "tool" in rec:
            parts.append(("tool", rec["tool"]["observed"], "init", ("doc_edits", "file_edits")))
        parts += [("tool_footer", run["observed"], "init", ("doc_edits", "file_edits"))
                  for run in rec.get("tool_footer", {}).get("runs", []) if "observed" in run
                  ][:None if every_footer_run else 1]
        for layer, seen, first, groups in parts:
            for group in groups:
                for edit_id, entry in (seen.get(group) or {}).items():
                    made = entry.get("doc_edit", entry) if group == "file_edits" else entry
                    if "requests" in made:
                        before = entry.get("before", seen[first])["documents.get"]
                        yield case_id, layer, edit_id, made, range_class(before, made["requests"])


def google_said(entry: dict) -> str:
    """The words of Google's refusal, out of the stored error."""
    found = re.search(r'returned "(.*?)"\. Details', entry["error"]["message"])
    return f"HTTP {entry['error']['status']}: " + (found.group(1) if found else entry["error"]["message"])


def refused_for_no_such_reason(recs: dict) -> list[str]:
    """Each class of range over every edit and layer, as applied and refused, and every refusal whose range holds
    both marks of a block or none of the three things, named with the case, the layer and Google's words."""
    by: dict = collections.defaultdict(list)
    seen: dict = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for case_id, layer, edit_id, entry, kind in doc_edits(recs):
        if not entry["requests"] or not any("deleteContentRange" in r for r in entry["requests"]):
            if "error" in entry:
                by[(kind, edit_id, layer, entry["edit"]["kind"], google_said(entry))].append(case_id)
            continue
        seen[kind]["refused" if "error" in entry else "applied"][edit_id] += 1
        if "error" in entry and kind in (CLASSES[1], CLASSES[3]):
            by[(kind, edit_id, layer, entry["edit"]["kind"], google_said(entry))].append(case_id)
    out = ["- What became of a deletion by the class of its range, over every edit, the raw layer, the tool layer "
           "and both footer-on runs of a case. This is a count of what the record holds, not a rule of the API's:"]
    for kind in CLASSES:
        both = seen.get(kind, {})
        out.append(f"  - Where {kind}: " + "; ".join(
            f"{what} {sum(both.get(what, {}).values())}"
            + (" (" + ", ".join(f"{e} {n}" for e, n in sorted(both[what].items())) + ")" if both.get(what) else "")
            for what in ("applied", "refused")) + ".")
    out.append(f"- Edits Google refused where {CLASSES[1]} or where {CLASSES[3]}, and an insertion Google refused: "
               f"{sum(len(v) for v in by.values())}" + (", each named here with Google's words:" if by else "."))
    for (kind, edit_id, layer, what, said), ids in sorted(by.items(), key=lambda kv: kv[0][1:]):
        out.append(f"  - {edit_id} ({what}), {layer}, {len(ids)}, {kind.replace('the range', 'its range')}: `{said}`: "
                   f"{', '.join(ids)}.")
    return out


def info_strings(recs: dict) -> dict:
    """{info string in the file: {info string in the raw export: [cases]}}, of the cases whose file holds one
    fenced block indented at most three spaces, a fence line with an info string and a bare closing one, and
    whose export holds one too. Read from the import's export alone."""
    table: dict = collections.defaultdict(lambda: collections.defaultdict(list))
    for case_id, rec in recs.items():
        if "raw" not in rec:
            continue
        sent = [m.group(2).strip() for m in FENCE.finditer(rec["input"]["text"])]
        got = [m.group(2).strip() for m in FENCE.finditer(rec["raw"]["observed"]["import"]["export"]["text"])]
        if len(sent) == 2 and len(got) == 2 and sent[0] and not sent[1] and not got[1]:
            table[sent[0]][got[0]].append(case_id)
    return table


def info_string_lines(recs: dict) -> list[str]:
    table = info_strings(recs)
    out = ["", "The info string of a fence, in the file and in the raw layer's export, of the "
           f"{sum(len(v) for t in table.values() for v in t.values())} cases whose file and whose export hold "
           "one fenced block with one (a test computes this table again from the exports, and fails where one info "
           "string comes back two ways):", "", "| In the file | In the export | Cases |", "| --- | --- | --- |"]
    for sent in sorted(table, key=lambda k: (-sum(len(v) for v in table[k].values()), k)):
        for got, ids in sorted(table[sent].items()):
            shown = sent.encode("ascii", "backslashreplace").decode()  # the README is ASCII
            shown = shown if len(shown) <= 40 else shown[:37] + "..."
            out.append(f"| `{shown.replace('|', chr(92) + '|').replace('`', chr(39))}` | "
                       + (f"`{got}`" if got else "none") + f" | {len(ids)} |")
    return out


def combined_lines() -> list[str]:
    """The combined run, read from its own file: the status file has no run for it, since it was made in a record
    folder of its own after the recording."""
    if not rt.COMBINED_FILE.exists():
        return ["- The combined run: none in this recording."]
    combined = json.loads(rt.COMBINED_FILE.read_text(encoding="utf-8"))
    same, differ, lost = [], [], []
    for group in combined["groups"]:
        for case_id, entry in group.get("cases", {}).items():
            (lost if not entry["heading_found"] else same if entry.get("equals_alone") else differ).append(case_id)
    unstable = [g["group"] for g in combined["groups"] if "unstable" in g]
    out = [f"- The combined run: {len(same) + len(differ) + len(lost)} cases in {len(combined['groups'])} texts of at "
           f"most {combined['cases_in_one_text_at_most']} cases. The case's part of the export equals the export it "
           f"gave alone: {len(same)}. It differs: {len(differ)}: {', '.join(differ) or 'none'}. The case's heading "
           f"was not found in the export, so no part was compared: {len(lost)}: {', '.join(lost) or 'none'}. Texts "
           f"whose two runs differ: {', '.join(unstable) or 'none'}. Left out, a case that is itself only at a "
           f"file's start or swallows what follows: {', '.join(sorted(combined['left_out'])) or 'none'}."]
    if combined.get("scope_left_out"):
        out.append("  - Not in its scope: " + "; ".join(f"{k} ({v})" for k, v in combined["scope_left_out"].items())
                   + ". " + combined["made"]["how"] + ".")
    return out


def holes_lines() -> list[str]:
    out = ["", "What no case holds (`HOLES` in [cases.py](cases.py)):", ""]
    out += [f"- {text}".replace("record/_coverage.json", "[record/\\_coverage.json](record/_coverage.json)")
            .replace("(`record.py hand`)", "(the recorder's `hand`)") for text in cases_mod.HOLES]
    out += ["", "The list is the frozen file's: its line on hand edits names steps and a command that "
            "[hand.py](hand.py) has since superseded."]
    out += ["", "Sections of [docs/features.md](../../docs/features.md) no case stands for (`SECTION_HOLES`):", ""]
    out += [f"- {name}: {why}" for name, why in cases_mod.SECTION_HOLES.items()]
    out += ["", "Rows of its converter table no case stands for (`ROW_HOLES`):", ""]
    out += [f"- {name}: {why}" for name, why in cases_mod.ROW_HOLES.items()]
    return out


def records() -> dict:
    """Every case's record, for reading only (`store.unpack` with `share`)."""
    return {case_id: rt.load_record(case_id, share=True) for case_id in rt.recorded_ids()}


def tool_results(rec: dict):
    """(part, scenario, entry) for every stored result of an md2gdoc command: `init`, the `sync` after it and each
    edit's, of the tool layer and of each footer-on run."""
    parts = [("tool", rec["tool"]["observed"])] if "tool" in rec else []
    parts += [(f"tool_footer {run['run']}", run["observed"]) for run in rec.get("tool_footer", {}).get("runs", [])
              if "observed" in run]
    for part, seen in parts:
        if seen.get("init"):
            yield part, "init", seen["init"]
        if seen.get("sync_again"):
            yield part, "sync_again", seen["sync_again"]
        for group in ("doc_edits", "file_edits"):
            for edit_id, entry in seen.get(group, {}).items():
                yield part, f"{group}/{edit_id}", entry


def unsettled_results(recs: dict) -> list[str]:
    """Every stored result that rests on a read that was not the settled one: the last export md2gdoc read in the
    command was not the export the recorder read as settled after it. The recorder runs such a scenario again and
    stores none as a result, so this is empty, and a test fails when it is not."""
    return [f"{case_id} {part} {scenario}" for case_id, rec in recs.items()
            for part, scenario, entry in tool_results(rec) if rt.rests_on_unsettled(entry)]


def _text(entry: dict, key: str) -> str:
    value = entry.get(key)
    return value.get("text", "") if isinstance(value, dict) else ""


def after_the_sync(recs: dict) -> list[str]:
    """Lines on what the commands after an edit did, counted from the case files: the exit codes, the second
    `sync`, the scenarios with an edit on both sides, `pull` and `push` alone."""
    exits: collections.Counter = collections.Counter()
    second: collections.Counter = collections.Counter()
    not_quiet: dict = collections.defaultdict(list)
    both: dict = collections.defaultdict(collections.Counter)
    alone: dict = collections.defaultdict(collections.Counter)
    for case_id, rec in recs.items():
        for part, scenario, entry in tool_results(rec):
            if "/" not in scenario or "sync" not in entry:
                continue
            edit_id = scenario.split("/")[1]
            code = entry["sync"].get("exit")
            exits[code] += 1
            marked = rt.md2gdoc.OURS in _text(entry, "file_after")
            if "doc_edit" in entry or "resolved" in entry:
                then = entry.get("resolved", {}).get("sync", {}).get("exit")
                both[edit_id][f"exit {code}" + (", markers in the file" if marked else "")
                              + (f", then exit {then} with the markers out" if "resolved" in entry else "")] += 1
            if entry["sync"].get("argv", ["sync"])[0] != "sync":
                alone[f"{edit_id} `{entry['sync']['argv'][0]}`"][f"exit {code}"] += 1
            again = entry.get("sync_second")
            if again:
                same = again.get("after_equals_before", {})
                quiet = again.get("reports_in_sync") and all(same.values())
                second["in sync, nothing changed" if quiet else "something else"] += 1
                if not quiet and part == "tool":
                    changed = [k for k, v in same.items() if not v]
                    not_quiet[f"exit {again['sync'].get('exit')}"
                              + (", changed the " + " and the ".join(changed) if changed else ", changed nothing")
                              ].append(f"{case_id} {edit_id}")
    out = ["- The command after an edit, by exit code, every stored result of the tool layer and of the footer-on "
           "runs: " + (", ".join(f"exit {k} {v}" for k, v in sorted(exits.items(), key=str)) or "none") + "."]
    out.append("- The second `sync`, run after every edit's command: "
               + (", ".join(f"{k} {v}" for k, v in second.most_common()) or "none")
               + ". On the plain tool layer, those that were not `in sync` or changed something, by what they did"
               + (": " if not_quiet else ": none."))
    for what, names in sorted(not_quiet.items(), key=lambda kv: -len(kv[1])):
        out.append(f"  - {what}: {len(names)}: " + ", ".join(names[:SECOND_MOST])
                   + (f" and {len(names) - SECOND_MOST} more" if len(names) > SECOND_MOST else "") + ".")
    for edit_id in sorted(both):
        out.append(f"- {edit_id}, an edit on both sides before one `sync`: "
                   + ", ".join(f"{k}: {v}" for k, v in both[edit_id].most_common()) + ".")
    for name in sorted(alone):
        out.append(f"- {name} alone after an edit: " + ", ".join(f"{k}: {v}" for k, v in alone[name].most_common())
                   + ".")
    return out


def damage(row: dict) -> tuple:
    """How bad a row of the index is, for its order: what of DAMAGE the run left, the worst first."""
    did = " ".join(row["md2gdoc"])
    return tuple(0 if text in did else 1 for text, _name in DAMAGE)


def kinds_of(rows: list[dict]) -> dict:
    """The rows of the index counted by what differed. A row is counted once for each thing."""
    out: collections.Counter = collections.Counter()
    for row in rows:
        named = False
        for text, name in DAMAGE:
            if any(text in did for did in row["md2gdoc"]):
                out[name] += 1
                named = True
        for did in row["md2gdoc"]:
            if not any(text in did for text, _name in DAMAGE):
                out[did.split(":")[0]] += 1
                named = True
        if not named:
            out["nothing named"] += 1
    return dict(out.most_common())


def some(names, most: int = LIST_MOST) -> str:
    names = list(names)
    if not names:
        return "none"
    return ", ".join(names[:most]) + (f" and {len(names) - most} more (the status file has all)"
                                      if len(names) > most else "")


def _wrap(line: str) -> str:
    if line.startswith(("|", "<!--")) or len(line) <= 120:
        return line
    return textwrap.fill(line, 118, subsequent_indent="    " if line.startswith("  - ") else
                         "  " if line.startswith("- ") else "",
                         break_long_words=False, break_on_hyphens=False)


def case_counts(recs: dict) -> list[str]:
    """The recorded cases by feature and tier, as table lines."""
    by: dict = collections.defaultdict(collections.Counter)
    for case_id, rec in recs.items():
        by[rec["feature"]][rec.get("tier", "none")] += 1
        if "tool" not in cases_mod.BY_ID[case_id]["layers"]:
            by[rec["feature"]]["raw layer alone"] += 1
    lines = ["| Feature | Cases | FULL | CORE | IMPORT | Of those, on the raw layer alone |",
             "| --- | --- | --- | --- | --- | --- |"]
    total: collections.Counter = collections.Counter()
    for feature in [f for f in cases_mod.FEATURES if f in by]:
        c = by[feature]
        n = c["FULL"] + c["CORE"] + c["IMPORT"] + c["none"]
        lines.append(f"| {feature} | {n} | {c['FULL']} | {c['CORE']} | {c['IMPORT']} | {c['raw layer alone']} |")
        total.update(c)
        total["all"] += n
    lines.append(f"| all | {total['all']} | {total['FULL']} | {total['CORE']} | {total['IMPORT']} | "
                 f"{total['raw layer alone']} |")
    return lines


def generated(status: dict, recs: dict) -> str:
    """The block: every number read from the status file, or counted here from the case files."""
    s, d, runs = status["summary"], status["docs"], status["runs"]
    out = [START, ""]
    states = s["recorder_states"]
    if len(states) == 1:
        x = states[0]
        out.append(f"- One recorder state made every section: recorder {x['version']}, SHA-256 opening "
                   f"{x['record_py_sha256'][:12]} for [record.py](record.py), {x['cases_py_sha256'][:12]} for "
                   f"[cases.py](cases.py), {x['store_py_sha256'][:12]} for [store.py](store.py); a test holds the "
                   "three files in the tree to those, [record.py](record.py) since 2026-12-22 to the file PT-080's cap "
                   "on calls left, its syntax tree showing that only the cap's parts differ from the file that made "
                   "the record.")
    else:
        out.append(f"- {len(states)} recorder states made the sections; a test fails on more than one.")
    out.append(f"- {s['cases']} cases" + (f", of a scope of {len(status['scope'])}" if status.get("scope") else "")
               + ". By tier: " + ", ".join(f"{k} {v}" for k, v in s["tiers"].items()) + ". Sections: "
               + ", ".join(f"{k} {v}" for k, v in s["sections"].items()) + f". Hand edits: {s['hand_edits']}.")
    out.append("- Stored results that rest on a read that was not the settled one: "
               f"{some(unsettled_results(recs))}. The recorder runs such a scenario again; a test fails on one.")
    left = [f"{case_id} {name} ({part.get('why', 'no reason kept')})" for case_id, parts in status["cases"].items()
            for name, part in parts.items() if part.get("status") != "finished"]
    out.append(f"- Sections not finished, so not in the record: {len(left)}" + (": " + some(left) if left else "")
               + ".")
    out.append(f"- Scenarios no two runs agreed on, left out of the results: {some(s['no_two_runs_agreed'])}.")
    more = s["more_than_two_runs"]
    out.append(f"- Scenarios that took more than two runs: {len(more)}"
               + (": " + some(f"{k} ({n})" for k, n in more.items()) if more else "") + ".")
    never = [f"{case_id} ({part.get('why')})" for case_id, parts in status["cases"].items()
             for name, part in parts.items() if name == "raw" and part.get("status") != "finished"]
    out.append(f"- Imports on the raw layer that never finished, so that the record holds no import of the case: "
               f"{len(never)}" + (": " + ", ".join(never) if never else "") + ". The reason is the recorder's last "
               "word on it; what Google answered on each try is not in the record. Imports that finished with "
               f"Google's refusal stored: {some(s['imports_google_refused'])}. Cases whose `init` ended with an "
               f"error and is stored so: {some(s['inits_that_failed'])}.")
    calls = sum(sum(r.get("calls", {}).values()) for r in runs)
    minutes = round(sum(r.get("seconds") or 0 for r in runs) / 60)
    again = sum(r.get("tried_again") or 0 for r in runs)
    out.append(f"- {calls} calls to Google in {minutes} minutes of recorder runs; {again} of the recorder's own "
               "calls tried again.")
    t, ledger = d["this_recording"], d.get("ledger_of_step_1b") or {}
    made: collections.Counter = collections.Counter()
    for r in runs:
        made["the fresh samples" if r.get("fresh") else "`drift`" if r["command"].startswith("drift")
             else "the hand edits" if r.get("hand") else "`run`"] += r.get("docs_created") or 0
    out.append(f"- Docs the runs listed in the status file say they created: {sum(made.values())}: "
               + ", ".join(f"{k} {v}" for k, v in made.items()) + f". The status file's `this_recording.created` is "
               f"{t['created']}, the runs that are no fresh sample (a hand edit's Doc is among them once one is "
               f"stored), {t['per_case']} a case of {s['cases']}, the "
               f"limit {d['limit_per_case']}; {d['earlier_recordings']} by the earlier recordings. The count kept "
               f"for all of step 1b, outside the record, which also holds the smoke runs: {ledger.get('created')} "
               f"of {d['ledger_limit']}"
               + "".join(f"; {k}: {v}" for k, v in (ledger.get("by_record_folder") or {}).items()) + ".")
    out.append("- Events of this recording: " + (", ".join(f"{k} {v}" for k, v in s["events"].items()) or "none")
               + ". By cause: " + (", ".join(f"{k} {v}" for k, v in s["events_by_cause"].items()) or "none") + ".")
    e = s["earlier_events"]
    out.append(f"- Events of earlier recordings, kept: {e['events']}"
               + ("" if not e["events"] else ". " + ", ".join(f"{k} {v}" for k, v in e["by_recorder"].items())
                  + ". By cause: " + ", ".join(f"{k} {v}" for k, v in e["by_cause"].items())) + ".")
    f, x, g = s["first_after_init"], s["fresh_sample"], s["fresh_sample_footer_on"]
    out.append(f"- A reset Doc against a new one. First after `init`: {f['compared']} compared, "
               f"{f['agreed_with_the_reset_run']} agreed at once"
               + (f", differed: {some(f['differed'])}" if f["differed"] else "")
               + f"; {f['not_applicable_so_nothing_compared']} were edits with no place and "
               f"{f['one_scenario_so_no_reset_run']} had no run from a reset to compare. Fresh sample: "
               f"{x['equal_to_the_reset_result']} of {x['compared']} equal"
               + (f", differed: {some(x['differed'])}" if x["differed"] else "")
               + f". Fresh sample with the footer on: {g['equal_to_the_reset_result']} of {g['compared']} equal"
               + (f", differed: {some(g['differed'])}" if g["differed"] else "") + ".")
    out.append(f"- Footer on, the two Docs of a case: {s['footer_runs']['cases']} cases, differing once the id's mask "
               f"is out: {some(s['footer_runs']['the_two_runs_differ'])}.")
    c = s["create_sample"]
    out.append(f"- `files.create` against `files.update`, the import alone: {c['compared']} cases compared; same "
               f"export and Doc: {some(c['same_export_and_doc_as_files_update'])}; differ: {some(c['differ'])}.")
    for r in runs:
        if r["command"].startswith("drift"):
            moved = sum(len(v) for v in r["places_moved"].values())
            out.append(f"- `{r['command']}`: {r['sections_compared']} sections of {r['cases']} cases compared, "
                       f"{moved} places moved" + (f" ({some(r['places_moved'])})" if moved else "")
                       + (f"; not compared: {some(r['not_compared'])}" if r["not_compared"] else "") + ".")
    out += combined_lines()
    more_than_sent = s["edits_where_google_changed_more_than_it_was_sent"]
    out.append(f"- Edits after which the Doc held more or other than the request applied: {len(more_than_sent)}"
               + (": " + some(more_than_sent) if more_than_sent else "") + ".")
    out += refused_for_no_such_reason(recs)
    out += after_the_sync(recs)
    z = s["size"]
    out.append(f"- {z['bytes']} bytes in {z['files']} files, {z['bytes_per_case']} a case.")
    out += ["", "The recorded cases by feature and tier:", ""] + case_counts(recs)
    rows = sorted(s["md2gdoc_acted_on_a_one_off_answer"], key=lambda r: (damage(r), r["case"], r["n"]))
    kinds = kinds_of(rows)
    where = collections.Counter(r["in"] for r in rows)
    out += ["", f"{INDEX}: {len(rows)}, {where['events']} of this recording and {where['earlier_events']} of the "
            "earlier ones, each a run whose file, state, exit or way of writing the Doc is not the "
            "result's. By what differed, a run counted once for each: "
            + (", ".join(f"{k} {v}" for k, v in kinds.items()) or "none") + ". "
            + (f"The {INDEX_ROWS} that left most behind, of {len(rows)}; the status file's summary holds all "
               if len(rows) > INDEX_ROWS else "All of them ")
            + "(`in` says which list of the case's file holds the event):", "",
            "| Case | Event | Layer, scenario, run | Exit | Cause | What md2gdoc did |",
            "| --- | --- | --- | --- | --- | --- |"]
    for a in rows[:INDEX_ROWS]:
        did = "; ".join(a["md2gdoc"]).replace("|", "\\|")
        out.append(f"| {a['case']} | `{a['in']}` {a['n']} | {a['layer']}, {a['scenario']}, {a['run']} | "
                   f"{a['exit']} | {a['cause']} | {did} |")
    out += ["", "Each edit by layer, as applied / refused by Google / not applicable, the wordings of one edit added "
            "up (the status file's `edit_outcomes` has each). An edit whose requests fall in more than one class of "
            "range has a row for each class, counted from the requests the case files hold and the Doc before "
            "each; `-` for a class is an edit with one class, or a file edit. The column of the footer-on runs "
            "counts the first of a case's two runs, as the status file does:", "",
            "| Edit | Class of the range | raw | tool | tool, footer on |", "| --- | --- | --- | --- | --- |"]
    by_edit: dict = {}
    wordings: dict = collections.defaultdict(collections.Counter)
    for layer in ("raw", "tool", "tool_footer"):
        for name, count in s["edit_outcomes"].get(layer, {}).items():
            edit_id, _, kind = name.partition(" ")
            by_edit.setdefault(edit_id, {}).setdefault(layer, collections.Counter()).update(count)
            wordings[edit_id][kind.split(" (")[0]] += sum(count.values())
    by_class: dict = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for _case, layer, edit_id, entry, kind in doc_edits(recs, every_footer_run=False):
        if edit_id in by_edit and edit_id.startswith("D"):
            by_class[edit_id][kind][(layer, "refused by Google" if "error" in entry else "applied")] += 1

    def cell(count: dict | None) -> str:
        return "-" if count is None else \
            f"{count.get('applied', 0)} / {count.get('refused by Google', 0)} / {count.get('not applicable', 0)}"

    for edit_id in sorted(by_edit, key=lambda n: (n[0], int(n[1:]))):
        r, kinds = by_edit[edit_id], wordings[edit_id]
        kind = kinds.most_common(1)[0][0] + (f" (and {len(kinds) - 1} wordings more, by the unit)"
                                             if len(kinds) > 1 else "")
        classes = by_class.get(edit_id, {})
        if len(classes) < 2:
            only = next(iter(classes), "-")
            out.append(f"| {edit_id} {kind} | {only if only != CLASSES[3] else '-'} | {cell(r.get('raw'))} | "
                       f"{cell(r.get('tool'))} | {cell(r.get('tool_footer'))} |")
            continue
        for name in [c for c in CLASSES if c in classes]:
            cells = []
            for layer in ("raw", "tool", "tool_footer"):
                if layer not in r:
                    cells.append("-")
                    continue
                # an edit with no place has no range: it is counted on the row of the last class
                no_place = r[layer].get("not applicable", 0) if name == CLASSES[3] else 0
                cells.append(f"{classes[name][(layer, 'applied')]} / {classes[name][(layer, 'refused by Google')]} "
                             f"/ {no_place}")
            out.append(f"| {edit_id} {kind} | {name} | " + " | ".join(cells) + " |")
    out += info_string_lines(recs)
    out += holes_lines()
    return "\n".join([_wrap(line) for line in out] + ["", END])


def readme_with(text: str, block: str) -> str:
    a, b = text.index(START), text.index(END) + len(END)
    return text[:a] + block + text[b:]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the round-trip README's generated block; offline.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("readme", help="write the block; with --check write nothing and exit 1 when it is stale")
    p.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    text = README.read_text(encoding="utf-8")
    new = readme_with(text, generated(rt.load_status(), records()))
    if args.check:
        return 0 if new == text else 1
    README.write_text(new, encoding="utf-8", newline="\n")
    print("the README's generated block is " + ("as it was" if new == text else "written again"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
