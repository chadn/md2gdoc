# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-055 probe 1: what a table, a code block, a quote, a rule and an image are in `documents.get`, beside the
lines the normalized export gives them.

`probe-1-blocks.py <repo-root>`: creates one scratch Doc from the push form of the markdown below, prints every
body element (kind, indexes, named style, indent, bullet, text) and the normalized export with line numbers, and
trashes the Doc. Uses the `default` profile's cached token; never opens a browser.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc  # noqa: E402

PIXEL = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5E"
         "rkJggg==")
SRC = f"""# Title

Para before the table.

| a | b |
| --- | --- |
| 1 | 2 |

Para after the table.

- item one
- item two

```py
x = 1

y = 2
```

Para after the code.

> a quote line
> its second line

Para after the quote.

---

## Beta

1. one
2. two

| c |
| --- |
| 3 |

- [ ] box after a table

![alt]({PIXEL})

Last.
"""

d = md2gdoc.connect(None)
doc_id = d.create("md2gdoc PT-055 probe 1", md2gdoc.push_form(SRC), None)["doc_id"]
try:
    doc = d.get_doc(doc_id)
    for n, el in enumerate(doc["body"]["content"]):
        where = f"{el.get('startIndex', 0):4}-{el['endIndex']:4}"
        if "paragraph" in el:
            p = el["paragraph"]
            style = p.get("paragraphStyle", {})
            parts = []
            for e in p["elements"]:
                if "textRun" in e:
                    font = e["textRun"].get("textStyle", {}).get("weightedFontFamily", {}).get("fontFamily", "")
                    parts.append(repr(e["textRun"]["content"]) + (f"<{font}>" if font else ""))
                else:
                    parts.append("[" + ",".join(k for k in e if k not in ("startIndex", "endIndex")) + "]")
            b = p.get("bullet")
            print(f"{n:2} para  {where} {style.get('namedStyleType'):12}"
                  f" indent {style.get('indentStart', {}).get('magnitude')}"
                  f" bullet {b and b.get('nestingLevel', 0)} {' '.join(parts)}")
        else:
            kind = next(k for k in el if k not in ("startIndex", "endIndex"))
            print(f"{n:2} {kind:5} {where}")
    print("-- normalized export")
    for n, line in enumerate(md2gdoc.normalize(d.export(doc_id), SRC).split("\n")):
        print(f"{n:2} {line[:70]!r}")
finally:
    d.api.files().update(fileId=doc_id, body={"trashed": True}).execute()
    print("\nDoc trashed")
