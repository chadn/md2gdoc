# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-052 live run: the real commands on a scratch Doc, each push's write path and every heading's id after it.

`live.py <repo-root>`: `init` a file in a temporary folder, then one edit and one `push --json` per step; prints
what the push reported and which heading ids changed, and trashes the Doc. Uses the `default` profile's cached token.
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

SRC = """# Title

## Alpha

Para one.

1. one
    1. sub a
    2. sub b
2. two

## Beta

- dash one
    - dash sub
- dash two

## Boxes

- [ ] box one
- [ ] box two

Last.
"""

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


made = run("init", "--no-footer")
doc_id = made["doc_id"]
seen = ids(doc_id)
print(f"init: exit {made['exit']}, headings {sorted(seen.values())}")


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
          + f"; heading ids kept {kept} of {len(seen)}, now {len(now)}"
          + ("; converter_diff:\n" + obj["converter_diff"] if obj.get("converter_diff") else "; no converter_diff"))
    seen = now


try:
    step("1 a nested item's text, and a new item after a nested item (--edits-only from here on)",
         "    2. sub b\n", "    2. sub b edited\n    3. sub c\n", "--edits-only")
    step("2 a heading's text and level", "## Beta", "### Beta renamed")
    step("3 a numbered, nested list where none is, with bold; a paragraph with bold after a heading",
         "Last.\n", "Last.\n\n1. new one\n    1. new **sub**\n        1. new deep\n2. new two\n")
    step("3b", "## Alpha\n", "## Alpha\n\nAn intro with **bold** and `code`.\n")
    step("4 a child under a numbered item that has none: the list written again",
         "2. two\n", "2. two\n    1. child of two\n")
    step("5 a level changed in that list", "    3. sub c\n2. two\n", "2. sub c\n3. two\n")
    step("5b two changes in one list, a text edit and a child under an item that has none: one rewrite",
         "1. one\n    1. sub a\n    2. sub b edited\n2. sub c\n",
         "1. one changed\n    1. sub a\n    2. sub b edited\n2. sub c\n    1. child of c\n")
    step("6 a paragraph after a nested dash item", "    - dash sub\n", "    - dash sub\n\nProse after the dash sub.\n\n")
    step("7 a plain edit after it: the Doc still maps", "Para one.", "Para one, edited.")
    step("8 a child under a dash item that has none: refused", "- dash two\n", "- dash two\n    - dash child\n")
    step("9 undone, and a box ticked: refused", "- dash two\n    - dash child\n", "- dash two\n")
    step("9b", "- [ ] box one", "- [x] box one")
    step("9c the push again, the option not given: refused, since it is remembered", "Last.", "Last.")
    step("10 the same push with --replace", "Last.", "Last.", "--replace")
    print("\n-- the file at the end\n" + md.read_text(encoding="utf-8"))
    print("-- the Doc's export, normalized\n" + md2gdoc.normalize(d.export(doc_id)))
finally:
    d.api.files().update(fileId=doc_id, body={"trashed": True}).execute()
    print("Doc trashed")
