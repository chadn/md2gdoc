#!/usr/bin/env python3
"""PT-066, the third live run: which of the recorded md edits md2gdoc writes since cd46a6a to send to Google by its own
`sync`, so the fewest gdocs hold every distinct batch. Nothing here calls Google.

An edit counts where md2gdoc of bd1500c (read from git) refuses it and today's writes it, on the gdoc Google's import
made of its case: 184. Two edits are the same batch where md2gdoc reads the same request shapes, in the same order, in
both (`request_shapes`); one edit stands for each. The picks, longest batch first, are packed into gdocs: a gdoc is
one case's file, or several joined by a blank line; a step is one `sync` after up to MOST_EDITS of the picks, each in
another case's part. A pick is put in a step only where, on the model, the batch md2gdoc plans for the whole step
passes its checks, holds the pick's shapes unbroken and in order, and leaves a gdoc that reads as the file.

Run from the repository root: python3 chadkit/work/PT-066/live7_select.py (some minutes). It prints live.py's
`F1_GDOCS`; with `--all`, each distinct batch with the edits that share it."""
import importlib.util
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tests" / "roundtrip"), str(ROOT / "tests"), str(ROOT)]
import live  # noqa: E402
import md2gdoc  # noqa: E402
import test_writer as W  # noqa: E402

D = W.D
BEFORE = "bd1500c"
MOST_EDITS, MOST_STEPS, MOST_FILES = 16, 5, 20


def earlier():
    """md2gdoc as it was at BEFORE."""
    text = subprocess.run(["git", "-C", str(ROOT), "show", f"{BEFORE}:md2gdoc.py"], capture_output=True, text=True,
                          check=True).stdout
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "md2gdoc_before.py"
        path.write_text(text, encoding="utf-8")
        spec = importlib.util.spec_from_file_location("md2gdoc_before", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


def lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def newly_written() -> dict:
    """Each distinct batch of the edits written since BEFORE, its shapes in order: the edits that send it."""
    was, out = earlier(), {}
    for cid, eid, side, text, get, export, _, after in W.user_rows():
        if side != "file" or "inlineObjects" in get or \
                any(md2gdoc.split_footer(t, "doc-1")[1] is not None for t in (text, after)) or \
                D.Doc.of(get, export).export() != export:
            continue
        text, after = lf(text), lf(after)
        plan = W.planned(md2gdoc, text, get, export, after)
        if isinstance(plan, md2gdoc._Plan) and isinstance(W.planned(was, text, get, export, after), was.Refusal):
            out.setdefault(tuple(md2gdoc.request_shapes(get, plan.requests())), []).append((cid, eid))
    return out


def holds(shapes: list, part: tuple) -> bool:
    return any(tuple(shapes[k:k + len(part)]) == part for k in range(len(shapes) - len(part) + 1))


def first_doc(files: tuple):
    """The gdoc of these files: Google's recorded import of one, the model's of several joined."""
    if len(files) > 1:
        return D.Doc.parse(live.joined(files, []), exact=False)
    imp = live.rt.load_record(files[0], share=True)["raw"]["observed"]["import"]
    return D.Doc.of(D.get_of(imp["documents.get"]), D.text_of(imp["export"]))


def takes(files: tuple, steps: list) -> bool:
    """Whether the model takes the steps one after another, each batch holding each of its picks' own."""
    doc, done = first_doc(files), []
    if doc is None or W.holds(doc.export()) != W.holds(live.joined(files, [])) and len(files) > 1:
        return False
    for step in steps:
        try:
            before, done = live.joined(files, done), [*done, *(p[:2] for p in step)]
            after = live.joined(files, done)
            get, export = doc.get(), doc.export()
            plan = W.planned(md2gdoc, before, get, export, after)
            if not isinstance(plan, md2gdoc._Plan):
                return False
            shapes = md2gdoc.request_shapes(get, plan.requests())
            if not all(holds(shapes, p[2]) for p in step):
                return False
            doc.apply(plan.requests())
        except (ValueError, D.Refused, D.Unknown):
            return False  # two edits of one case on the same lines, or a batch the model does not take
        read = md2gdoc.read_literals(md2gdoc.units(after)[0], md2gdoc.units(doc.export())[0])
        if list(zip([md2gdoc.reading(u) for u in read], md2gdoc.held(read))) != plan.expected():
            return False
    return True


def packed(batches: dict) -> list[tuple]:
    gdocs: list[tuple] = []

    def ways(files: tuple, cid: str) -> list[tuple]:
        if cid in files:
            return [files]
        return [(*files, cid), (cid, *files)] if len(files) < MOST_FILES else []

    def fits(shapes: tuple, edits: list) -> bool:
        for n, (files, steps) in enumerate(gdocs):
            for cid, eid in edits[:4]:
                pick = (cid, eid, shapes)
                for way in ways(files, cid):
                    for k in range(len(steps) + (len(steps) < MOST_STEPS)):
                        if k < len(steps) and (len(steps[k]) >= MOST_EDITS or any(p[0] == cid for p in steps[k])):
                            continue
                        new = [*steps[:k], [*(steps[k] if k < len(steps) else []), pick], *steps[k + 1:]]
                        if takes(way, new):
                            gdocs[n] = (way, new)
                            return True
        return False

    for shapes, edits in sorted(batches.items(), key=lambda kv: (-len(kv[0]), kv[1])):
        if not fits(shapes, edits):
            gdocs.append(((edits[0][0],), [[(*edits[0], shapes)]]))
        print(f"# {edits[0]}: {len(gdocs)} gdocs", file=sys.stderr)
    return gdocs


def main() -> None:
    batches = newly_written()
    if sys.argv[1:] == ["--all"]:
        for shapes, edits in batches.items():
            print(len(shapes), " ".join(f"{c}-{e}" for c, e in edits))
        return
    gdocs = packed(batches)
    print("F1_GDOCS = (")
    for files, steps in gdocs:
        shown = tuple(tuple(p[:2] for p in step) for step in steps)
        print("\n".join(textwrap.wrap(f"({files!r}, {shown!r}),", 120, initial_indent="    ",
                                      subsequent_indent="     ")))
    print(f")\n# {len(batches)} distinct batches of {sum(map(len, batches.values()))} edits, {len(gdocs)} gdocs, "
          f"{sum(len(s) for _, s in gdocs)} syncs")


if __name__ == "__main__":
    main()
