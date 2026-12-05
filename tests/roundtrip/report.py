#!/usr/bin/env python3
"""The README's generated block, from the status file and the case files. Offline; reads the record and writes
nothing but that block of README.md.

    python3 tests/roundtrip/report.py readme [--check]

It is not one of the three files whose SHA-256 every section carries (record.py, cases.py, store.py), so the words
of the block can change without the recorder's state changing. record.py holds an older `generated()` and `readme`
of its own, which this replaces until the next recording.
"""

from __future__ import annotations

import argparse
import sys
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import record as rt  # noqa: E402

README = HERE / "README.md"
START = "<!-- generated from the status file and the case files by the report script's `readme`: start -->"
END = "<!-- generated: end -->"
INDEX = "Runs in which md2gdoc acted on a wrong or one-off answer"
NOT_USUAL = "this stored result is NOT md2gdoc's usual behaviour for this edit"


def records() -> dict:
    return {case_id: rt.load_record(case_id) for case_id in rt.recorded_ids()}


def tool_results(rec: dict):
    """(part, scenario, entry) for every stored result of an md2gdoc command after `init`: the tool layer's, and
    each footer-on run's."""
    parts = [("tool", rec["tool"]["observed"])] if "tool" in rec else []
    parts += [(f"tool_footer {run['run']}", run["observed"]) for run in rec.get("tool_footer", {}).get("runs", [])]
    for part, seen in parts:
        if seen.get("sync_again"):
            yield part, "sync_again", seen["sync_again"]
        for group in ("doc_edits", "file_edits"):
            for edit_id, entry in seen.get(group, {}).items():
                yield part, f"{group}/{edit_id}", entry


def unsettled_results(recs: dict) -> list[dict]:
    """Every stored result that rests on a read that was not the settled one: the last export md2gdoc read in the
    command was not the export the recorder read as settled after it (`tool_last_read_equals_settled` false). Two
    runs agreed on it, so it is the result; it is still what md2gdoc did with a read Google did not stand by. With
    each, the events of the same scenario, which hold the runs that gave something else."""
    out = []
    for case_id, rec in recs.items():
        for part, scenario, entry in tool_results(rec):
            if entry.get("tool_last_read_equals_settled") is not False:
                continue
            layer, _, run = part.partition(" ")
            name = f"{run}: {scenario}" if run else scenario
            others = [e for e in rec["events"] if e["layer"] == layer and e["scenario"] == name
                      and e["kind"] in ("run_differs", "no_two_runs_agree")]
            out.append({"case": case_id, "part": part, "scenario": scenario, "edit": entry["edit"]["kind"],
                        "exit": entry["sync"]["exit"], "md2gdoc": rt._acts(entry),
                        "other_runs": [{"n": e["n"], "run": e["run"],
                                        "exit": e["did"].get("exit") if isinstance(e["did"], dict) else None,
                                        "acted": e["acted"]} for e in others]})
    return out


def _wrap(line: str) -> str:
    if line.startswith(("|", "<!--")) or len(line) <= 120:
        return line
    return textwrap.fill(line, 118, subsequent_indent="  " if line.startswith("- ") else "",
                         break_long_words=False, break_on_hyphens=False)


def generated(status: dict, recs: dict) -> str:
    """The block: the recorder's own lines for the numbers, with the three files linked, and above the index the
    results that rest on a read that was not the settled one."""
    lines = rt.generated(status).split("\n")
    assert lines[0] == rt.START and lines[-1] == rt.END
    first = next(n for n, line in enumerate(lines) if line.startswith("- ") and " cases. Sections: " in line)
    states = status["summary"]["recorder_states"]
    if len(states) == 1:
        s = states[0]
        head = (f"- One recorder state made every section: recorder {s['version']}, SHA-256 opening "
                f"{s['record_py_sha256'][:12]} for [record.py](record.py), {s['cases_py_sha256'][:12]} for "
                f"[cases.py](cases.py), {s['store_py_sha256'][:12]} for [store.py](store.py); a test holds the "
                "three files in the tree to those.")
    else:
        head = f"- {len(states)} recorder states made the sections; a test fails on more than one."
    at = next(n for n, line in enumerate(lines) if line.startswith(INDEX))
    found = unsettled_results(recs)
    odd = ["Stored results that rest on a read that was not the settled one: two runs agreed, and in both the last "
           "export md2gdoc read in the command was not the export the Doc settled on "
           "(`tool_last_read_equals_settled` is false)." + ("" if found else " None."), ""]
    for r in found:
        others = "; ".join(f"`events` {o['n']} (run {o['run']}, exit {o['exit']}, "
                           + ("md2gdoc: " + ", ".join(o["acted"]) if o["acted"] else "nothing odd read")
                           + ")" for o in r["other_runs"]) or "no event holds another run"
        odd.append(f"- {r['case']} {r['part']} {r['scenario']} ({r['edit']}), exit {r['exit']}: "
                   f"{NOT_USUAL}. In the stored result: {'; '.join(r['md2gdoc']) or 'nothing `acted()` knows'}. "
                   f"The run that gave something else: {others}."
                   + (" No such event has anything in `acted`, so the index below has no row for this scenario."
                      if not any(o["acted"] for o in r["other_runs"]) else ""))
        odd.append("")
    body = [START, "", _wrap(head)] + lines[first:at] + [_wrap(line) for line in odd] + lines[at:-1] + [END]
    return "\n".join(body)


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
