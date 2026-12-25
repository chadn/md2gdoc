# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-055 probe 2: fixture 19, a Doc that holds a table, code, a quote, a rule and an image, with its `documents.get`.

`probe-2-fixture.py <repo-root>`: creates a Doc from the push form of tests/fixtures/19-sealed-blocks.src.md with
the script's `Drive.create`, writes the push form to `.in.md`, the export byte for byte to `.out.md` and the
`documents.get` to `.doc.json` (`documentId` and `revisionId` masked, document and named styles, the title and
the inline objects dropped), and trashes the Doc. Uses the `default` profile's cached token.
"""
import json
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc  # noqa: E402

fixture = ROOT / "tests" / "fixtures" / "19-sealed-blocks"
src = fixture.with_suffix(".src.md").read_text(encoding="utf-8")
sent = md2gdoc.push_form(src)
d = md2gdoc.connect(None)
doc_id = d.create("md2gdoc PT-055 fixture 19", sent, None)["doc_id"]
try:
    out = d.export(doc_id)
    doc = d.get_doc(doc_id)
finally:
    d.api.files().update(fileId=doc_id, body={"trashed": True}).execute()
doc["documentId"] = doc["revisionId"] = "masked"
for key in ("documentStyle", "namedStyles", "inlineObjects", "suggestionsViewMode", "title"):
    doc.pop(key, None)
fixture.with_suffix(".in.md").write_text(sent, encoding="utf-8", newline="\n")
fixture.with_suffix(".out.md").write_text(out, encoding="utf-8", newline="\n")
fixture.with_suffix(".doc.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"{len(sent)} chars in, {len(out)} chars out, {len(doc['body']['content'])} body elements, Doc trashed")
print("keys:", sorted(doc))
