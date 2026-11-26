# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-055 live run: the real commands on a scratch Doc that holds a table, code, a quote, a rule and an image; each
push's write path, every heading's id and the Doc's sealed blocks after it.

`live.py <repo-root>`: `init` fixture 19's source in a temporary folder, then one edit and one `push --json` per
step; prints what the push reported, which heading ids changed and how many body elements the mapping does not read
(tables and refused paragraphs), and trashes the Doc. Uses the `default` profile's cached token.
"""
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc  # noqa: E402

SRC = (ROOT / "tests" / "fixtures" / "19-sealed-blocks.src.md").read_text(encoding="utf-8")

d = md2gdoc.connect(None)
tmp = Path(tempfile.mkdtemp())
md = tmp / "live.md"
md.write_text(SRC, encoding="utf-8")


def run(*argv: str) -> dict:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = md2gdoc.main([*argv, str(md), "--json"])
    obj = json.loads(buf.getvalue())
    obj["exit"] = code
    return obj


def ids(doc_id: str) -> dict:
    out = {}
    for el in d.get_doc(doc_id)["body"]["content"]:
        style = el.get("paragraph", {}).get("paragraphStyle", {})
        if style.get("headingId"):
            out[style["headingId"]] = "".join(e.get("textRun", {}).get("content", "")
                                              for e in el["paragraph"]["elements"]).strip()
    return out


def blocks(doc_id: str) -> str:
    paras = md2gdoc._paragraphs(d.get_doc(doc_id))
    return f"{sum(p.kind == 'block' for p in paras)} blocks among {len(paras)}"


made = run("init", "--no-footer")
doc_id = made["doc_id"]
seen = ids(doc_id)
print(f"init: exit {made['exit']}, headings {sorted(seen.values())}, {blocks(doc_id)}")


def step(label: str, old: str, new: str, *options: str) -> None:
    global seen
    text = md.read_text(encoding="utf-8")
    assert old in text, old
    md.write_text(text.replace(old, new), encoding="utf-8")
    obj = run("push", *options)
    now = ids(doc_id)
    kept = sum(1 for k in seen if k in now)
    how = obj.get("write") or obj["reason"]
    print(f"\n== {label}\n   exit {obj['exit']}, {how}"
          + (f" ({obj['why']})" if obj.get("why") else "")
          + (f", {obj['requests']} requests" if obj.get("requests") else "")
          + f"; heading ids kept {kept} of {len(seen)}, now {len(now)}; {blocks(doc_id)}"
          + ("; converter_diff:\n" + obj["converter_diff"] if obj.get("converter_diff") else "; no converter_diff"))
    seen = now


try:
    step("1 the paragraph before a table edited (--edits-only from here on)",
         "Para before the table.", "Para before the table, **edited**.", "--edits-only")
    step("2 the paragraph after a table edited", "Para after the table.", "Para after it.")
    step("3 an item added to the list before the code block", "- item two\n", "- item two\n- item three\n")
    step("4 a paragraph added between a paragraph and the table after it",
         "edited**.\n", "edited**.\n\nA new paragraph.\n")
    step("5 a heading renamed and a level changed, after a rule", "## Beta", "### Beta renamed")
    step("6 a child under a numbered item, the list before a table: the list rewrite", "2. two\n", "    1. two\n")
    step("7 the checkbox after a table edited, and the last paragraph", "box after a table\n", "box after the table\n")
    step("7b", "Last.", "Last one.")
    step("8 a paragraph and its blank line removed, two paragraphs before the table",
         "\nA new paragraph.\n", "")
    step("9 a paragraph added at the end, after the image", "Last one.\n", "Last one.\n\nThe very last.\n")
    step("10 a table cell changed: refused", "| 1 | 2 |", "| 1 | 3 |")
    step("11 undone, and a line of code changed: refused", "| 1 | 3 |", "| 1 | 2 |")
    step("11b", "x = 1", "x = 2")
    step("12 undone, and a table added: refused", "x = 2", "x = 1")
    step("12b", "The very last.\n", "The very last.\n\n| z |\n| --- |\n| 9 |\n")
    step("13 the same push with --replace", "Last one.", "Last one.", "--replace")
    step("14 an edit after the replace: the Doc still maps", "Para after it.", "Para after the table.")
    print("\n-- the file at the end\n" + md.read_text(encoding="utf-8"))
    print("-- the Doc's export, normalized\n" + md2gdoc.normalize(d.export(doc_id)))
finally:
    d.api.files().update(fileId=doc_id, body={"trashed": True}).execute()
    print("Doc trashed")
