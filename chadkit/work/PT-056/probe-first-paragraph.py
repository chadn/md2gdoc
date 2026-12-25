# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-056 probe: what a paragraph inserted before the Doc's first paragraph inherits, when several go in.

`probe-first-paragraph.py <repo-root>`: per case one scratch Doc from the push form of OLD; the edit to NEW by
`plan_edits` and `batch_update`, as push sends it; then each paragraph's named style and bullet from
`documents.get`, and whether the export equals the text sent. Every Doc is trashed. Uses the `default` profile's
cached token.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc  # noqa: E402

CASES = [
    ("A paragraph, then a heading, before a list", "- item b\n\nPara 1.\n",
     "Para 1. edited\n\n## Head renamed\n\n- item b\n\nPara 1.\n"),
    ("B paragraph, then a heading, before a paragraph", "Para 1.\n", "Intro.\n\n## New head\n\nPara 1.\n"),
    ("C heading, then a paragraph, before a heading", "## Head\n\nPara 1.\n",
     "## First\n\nIntro.\n\n## Head\n\nPara 1.\n"),
    ("D paragraph, then a list item, before a paragraph", "Para 1.\n", "Mid.\n\n- item x\n\nPara 1.\n"),
    ("E one paragraph before a heading, the case the planner already resets", "## Head\n\nPara 1.\n",
     "Intro.\n\n## Head\n\nPara 1.\n"),
    ("F a heading, a heading, a paragraph, before a heading", "## Head\n\nPara 1.\n",
     "### Sub\n\n## First\n\nIntro.\n\n## Head\n\nPara 1.\n"),
    ("G a paragraph, then an item, before an item of the same list", "- item a\n\nPara 1.\n",
     "Intro.\n\n- item x\n- item a\n\nPara 1.\n"),
    ("H a paragraph, then a fresh numbered list, before a paragraph", "First.\n", "New0.\n\n1. New1\n\nFirst.\n"),
    ("I a box, then a paragraph, before an item of another list", "* First\n", "- [ ] New0\n\nNew1.\n\n* First\n"),
    ("J an open box before a ticked one", "- [x] First\n", "- [ ] New0\n- [x] First\n"),
    ("K an open box after a ticked one", "- [x] First\n", "- [x] First\n- [ ] New0\n"),
]
d = md2gdoc.connect(None)
for name, old, new in CASES:
    doc_id = d.create("md2gdoc PT-056 probe", md2gdoc.push_form(old), None)["doc_id"]
    try:
        doc = d.get_doc(doc_id)
        text = md2gdoc.normalize(d.export(doc_id), old)
        try:
            reqs = md2gdoc.plan_edits(doc, text, new)
        except md2gdoc.Fallback as e:
            print(f"{name}: whole replace ({e.args[0]}), nothing sent")
            continue
        d.batch_update(doc_id, reqs)
        after = md2gdoc.normalize(d.export(doc_id), new)
        print(f"{name}: {len(reqs)} requests, export equals the text sent: {after == new}")
        for el in d.get_doc(doc_id)["body"]["content"][1:]:
            p = el.get("paragraph", {})
            body = "".join(e.get("textRun", {}).get("content", "?") for e in p.get("elements", []))
            print(f"    {p.get('paragraphStyle', {}).get('namedStyleType', '-'):12} "
                  f"{'bullet' if 'bullet' in p else '      '} {body!r}")
        if after != new:
            print("    export: " + repr(after))
    finally:
        d.api.files().update(fileId=doc_id, body={"trashed": True}).execute()
print("every Doc trashed")
