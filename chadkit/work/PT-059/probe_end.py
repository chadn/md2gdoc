"""PT-059 probe 1, on the model of a gdoc, offline: which blocks added at an md's end a sync writes before the footer.

For each kind of last block of the body, and for lines typed under the footer, each kind of new block is added at the
md's end and `sync` runs on the model (tests/test_writer.py's `Folder` and `ModelDrive`); the row prints the exit, the
way it wrote, and whether the gdoc then reads as the md. A list item added after a list item stands right under it,
no blank line between, as a person adds one. With `--heading ROOT_OF_2031BA9`, probe 2: the same on the build stopped
2026-12-22 (`git archive 2031ba9 md2gdoc.py tests | tar -x -C DIR`), the gdoc's old label first made the heading by
`label_plan`'s requests, and each write run strict and then with every shape taken as proven, the unproven shapes
listed. Calls nothing on Google.

    MD2GDOC_CONFIG_DIR=$(mktemp -d) python3 -I chadkit/work/PT-059/probe_end.py [ROOT] [--heading]

ROOT is the repository whose md2gdoc.py is probed, this one by default.
"""
import sys
from pathlib import Path
from unittest import mock

args = [a for a in sys.argv[1:] if not a.startswith("--")]
HEADING = "--heading" in sys.argv
ROOT = Path(args[0]).resolve() if args else Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")]
import md2gdoc  # noqa: E402
import test_docmodel as D  # noqa: E402
import test_writer as W  # noqa: E402

LINK = "https://docs.google.com/document/d/doc-1/edit"
LAST = {"para": "Omega para.", "item": "- Omega item", "box": "- [ ] Omega task", "ticked": "- [x] Omega done",
        "numbered": "1. Omega first", "heading": "## Omega heading", "table": "| a | b |\n| --- | --- |\n| c | d |",
        "quote": "> Omega quote.", "code": "```\nomega = 1\n```", "rule": "---",
        "image": "![an image](https://example.com/i.png)"}
NEW = {"para": "Delta new words.", "item": "- Delta item", "box": "- [ ] Delta task", "numbered": "1. Delta first",
       "heading": "## Delta heading", "table": "| x | y |\n| --- | --- |\n| z | w |", "quote": "> Delta quote.",
       "code": "```\ndelta = 1\n```"}
LISTS = ("item", "box", "ticked", "numbered")
REAL = md2gdoc.proven


def added(last_kind: str, last: str, new_kind: str, new: str) -> str:
    """The new block's place: right under a list item of the same list kind, else after a blank line."""
    same = last_kind in LISTS and new_kind in LISTS and \
        (last_kind == new_kind or {last_kind, new_kind} <= {"box", "ticked"})
    return new + "\n" if same else ("\n" + new + "\n")


def footer_of(f, level=0):
    lines = md2gdoc.footer_now(f.md, LINK)
    return md2gdoc.Footer(lines, level) if HEADING else lines


def gdoc(body: str, footer):
    """The model's gdoc of `body` and its footer; under --heading the old label made the heading by requests."""
    if not HEADING:
        return D.Doc.parse(md2gdoc.with_footer(body, footer), exact=False), []
    old = md2gdoc.Footer(list(footer), 0)
    doc = D.Doc.parse(md2gdoc.with_footer(body, old), exact=False)
    if doc is None:
        return None, []
    with mock.patch.object(md2gdoc, "proven", lambda s: True):
        plan = md2gdoc.plan_b(doc.get(), doc.export(), md2gdoc._Apart(body, old),
                              md2gdoc._Apart(body, md2gdoc.Footer(list(footer), 2)), {})
        conv = sorted({s for s in md2gdoc.request_shapes(doc.get(), plan.requests()) if not REAL(s)})
    doc.apply(plan.requests())
    return doc, conv


def one(body: str, md_after: str, taken: bool = False, typed: str = ""):
    f = W.Folder(md2gdoc)
    seen = set()

    def rec(s):
        if not REAL(s):
            seen.add(s)
        return True
    try:
        footer = footer_of(f, 2)
        doc, conv = gdoc(body, footer)
        if doc is None:
            return "no model of this gdoc", [], []
        drive = W.ModelDrive(doc)
        md_text = md2gdoc.with_footer(body, footer) + typed if typed else md2gdoc.with_footer(md_after, footer)
        f.put(md_text, md2gdoc.with_footer(body, footer), drive.doc.export(), footer=True)
        patches = [mock.patch.object(md2gdoc, "proven", rec if taken else REAL)]
        if HEADING:
            patches += [mock.patch.object(md2gdoc, "GDOC_LEVEL", 2),
                        mock.patch.object(md2gdoc, "heading_fits", lambda b: True)]
        for p in patches:
            p.start()
        try:
            code, out, err = f.run(drive, "sync")
        finally:
            for p in patches:
                p.stop()
        how = W.block_way(W.way(drive, 0, code), out, err)
        got = md2gdoc.split_footer(drive.doc.export(), "doc-1")[0]
        want = md_after
        same = "" if code else (" reads as the md" if W.holds(got) == W.holds(want) else " reads otherwise")
        why = ""
        if code:
            text = " ".join(err.split())
            why = text[text.find("Not in place:"):][:110] if "Not in place:" in text else text[:110]
        return f"exit {code} {how}{same} {why}".rstrip(), sorted(seen), conv
    finally:
        f.close()


TYPED = "- [ ] T-003 typed under the footer\n"  # a task line a tool appended, as chadkit/tasks.md holds
written = 0
for lk, last in LAST.items():
    body = "Alpha para.\n\n" + last + "\n"
    cases = [(nk, body + added(lk, last, nk, new), "") for nk, new in NEW.items()]
    if lk == "ticked":
        cases.append(("typed under the footer", body + TYPED, TYPED))
    for nk, after, typed in cases:
        res, shapes, conv = one(body, after, typed=typed)
        if res.startswith("exit 0"):
            written += 1
        print(f"last {lk:9} new {nk:9} {res}")
        if HEADING and not res.startswith("exit 0"):
            res2, shapes, _ = one(body, after, True, typed)
            print(f"{'':30}every shape taken: {res2}")
        for sh in shapes:
            print(f"{'':30}unproven {sh}")
    if HEADING:
        print(f"conversion after {lk}: unproven {one(body, body)[2]}")
print(f"{written} written")
