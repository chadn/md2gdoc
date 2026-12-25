# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-052 probe 4: where a span's style lands when a fresh list's tabs are removed.

`probe-4-fresh-styles.py <repo-root>`: one scratch Doc; the edit path's own requests for a nested numbered list
with a bold word at a line's end and one mid-line, sent as planned; then a paragraph with a bold word put in
after a heading, where the named style is set after the spans.
Prints the requests, each list paragraph's text runs and the export, and trashes the Doc.
"""
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc  # noqa: E402

SRC = "# Title\n\nLast.\n\nEnd.\n"
d = md2gdoc.connect(None)
doc_id = d.create("md2gdoc PT-052 probe 4", SRC, None)["doc_id"]


def show(label: str) -> None:
    print(f"\n== {label}")
    for el in d.get_doc(doc_id)["body"]["content"]:
        p = el.get("paragraph")
        if p and "bullet" in p:
            runs = [(e["textRun"]["content"], "B" if e["textRun"]["textStyle"].get("bold") else "-")
                    for e in p["elements"]]
            print(f"   level {p['bullet'].get('nestingLevel', 0)} {runs}")
    print("-- export\n" + md2gdoc.normalize(d.export(doc_id)))


try:
    old = md2gdoc.normalize(d.export(doc_id))
    new = old.replace("Last.\n", "Last.\n\n1. one\n    1. end **bold**\n    2. a **mid** word\n        1. deep\n2. two\n")
    reqs = md2gdoc.plan_edits(d.get_doc(doc_id), old, new)
    print(json.dumps(reqs, indent=1))
    d.batch_update(doc_id, reqs)
    show("A the requests as planned")
    old = md2gdoc.normalize(d.export(doc_id))
    new = old.replace("# Title\n", "# Title\n\nAn intro with **bold** after the heading.\n")
    reqs = md2gdoc.plan_edits(d.get_doc(doc_id), old, new)
    print([next(iter(r)) for r in reqs])
    d.batch_update(doc_id, reqs)
    for el in d.get_doc(doc_id)["body"]["content"]:
        p = el.get("paragraph")
        if p and "intro" in p["elements"][0]["textRun"]["content"]:
            print("   intro runs", [(e["textRun"]["content"], bool(e["textRun"]["textStyle"].get("bold")))
                                    for e in p["elements"]])
    show("B a paragraph with bold put in after a heading, the line-by-line way")
finally:
    d.api.files().update(fileId=doc_id, body={"trashed": True}).execute()
    print("\nDoc trashed")
