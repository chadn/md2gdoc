# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-055 probe 3: is a fenced block of one line a paragraph the mapping refuses, as one of several lines is?

`probe-3-one-line-code.py <repo-root>`: one scratch Doc from the push form of a one-line fence between two
paragraphs; prints the push form, each paragraph's text as `documents.get` holds it, the normalized export and
how many sealed blocks each side counts, and trashes the Doc. Uses the `default` profile's cached token.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc  # noqa: E402

SRC = "Before.\n\n```\nx = 1\n```\n\nAfter.\n"
d = md2gdoc.connect(None)
print("push form:", repr(md2gdoc.push_form(SRC)))
doc_id = d.create("md2gdoc PT-055 probe 3", md2gdoc.push_form(SRC), None)["doc_id"]
try:
    doc = d.get_doc(doc_id)
    for el in doc["body"]["content"]:
        if "paragraph" in el:
            print("para", repr("".join(e.get("textRun", {}).get("content", "?") for e in el["paragraph"]["elements"])))
    text = md2gdoc.normalize(d.export(doc_id), SRC)
    print("export:", repr(text))
    print("blocks: Doc", sum(p.kind == "block" for p in md2gdoc._paragraphs(doc)), "text", md2gdoc._blocks(text))
    print("plan:", md2gdoc.plan_edits(doc, text, text.replace("After.", "After, edited.")))
finally:
    d.api.files().update(fileId=doc_id, body={"trashed": True}).execute()
    print("Doc trashed")
