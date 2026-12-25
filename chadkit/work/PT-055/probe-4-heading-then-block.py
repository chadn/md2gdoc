# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-055 probe 4: a block right after a heading and right before one, and an item removed beside a block.

`probe-4-heading-then-block.py <repo-root>`: one scratch Doc from the push form of the markdown below; prints each
body element's kind and text, whether the Doc maps to its export (an empty plan), then pushes one edit that
removes the item before the code and renames a heading that has a table under it, by `plan_edits` and
`batch_update`, prints the export after it against the text sent, and trashes the Doc. Uses the `default` profile's
cached token.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc  # noqa: E402

SRC = """# Title

| a |
| --- |
| 1 |

## Code

```
x = 1
y = 2
```

## Quote

> quoted

## List

- one
- two

```
z = 3
```

## Rule

---

## Table last

| b |
| --- |
| 2 |

## End

Last.
"""
d = md2gdoc.connect(None)
doc_id = d.create("md2gdoc PT-055 probe 4", md2gdoc.push_form(SRC), None)["doc_id"]
try:
    doc = d.get_doc(doc_id)
    for el in doc["body"]["content"][1:]:
        text = "".join(e.get("textRun", {}).get("content", "?") for e in el.get("paragraph", {}).get("elements", []))
        print("table" if "table" in el else "para ", repr(text))
    text = md2gdoc.normalize(d.export(doc_id), SRC)
    print("maps:", md2gdoc.plan_edits(doc, text, text) == [], "| export equals source:", text == SRC)
    new = text.replace("- one\n- two\n", "- one\n").replace("# Title", "# Title renamed").replace("## Code", "## Code now")
    reqs = md2gdoc.plan_edits(doc, text, new)
    d.batch_update(doc_id, reqs)
    after = md2gdoc.normalize(d.export(doc_id), SRC)
    print("edit:", [next(iter(r)) for r in reqs], "| export equals the text sent:", after == new)
finally:
    d.api.files().update(fileId=doc_id, body={"trashed": True}).execute()
    print("Doc trashed")
