# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-037 probe, 2026-11-04: which text makes the import write an indented empty paragraph after each list item?
One scratch Doc, re-imported per variant through files.update as a push does, read back through documents.get,
trashed at the end. Prints per variant: paragraphs, bullets, indented empty paragraphs, and what each follows."""
import sys
sys.path.insert(0, "/Users/chad/src/md2gdoc")
import md2gdoc  # noqa: E402

def shape(doc):
    paras = [el["paragraph"] for el in doc["body"]["content"] if "paragraph" in el]
    out, prev, bullets = [], None, 0
    for p in paras:
        text = "".join(e.get("textRun", {}).get("content", "") for e in p["elements"])
        if p.get("bullet"):
            bullets += 1
        if not p.get("bullet") and p.get("paragraphStyle", {}).get("indentStart", {}).get("magnitude") and text == "\n":
            out.append((prev or "<start>")[:12].rstrip("\n"))
        prev = text
    return len(paras), bullets, out

src = open("/Users/chad/src/md2gdoc/chadkit/tasks.md").read()
body, footer = md2gdoc.split_footer(src)
lines = body.split("\n")
items = [l for l in lines if l.startswith("- [")]
variants = {
    "full as synced": md2gdoc.push_form(md2gdoc.doc_view(src)),
    "no footer": md2gdoc.push_form(md2gdoc.doc_view(body)),
    "no resolved line": md2gdoc.push_form(md2gdoc.doc_view("\n".join(l for l in lines if not l.startswith("- [-]")))),
    "no backslashes": md2gdoc.push_form(md2gdoc.doc_view(body.replace("\\", ""))),
    "items only": "\n".join(items) + "\n",
    "first 3 items": "\n".join(items[:3]) + "\n",
    "3 short boxes": "- [ ] a\n- [x] b\n- [ ] c\n",
    "3 short boxes, one resolved": "- [ ] a\n- [-] b\n- [ ] c\n",
    "3 short, brackets": "- [ ] PT-001 [PG-01] a\n- [x] PT-002 [PG-01,PG-02] [#tag] b\n- [ ] PT-003 [PG-02] c\n",
    "3 short, one long": "- [ ] a\n- [x] " + "word " * 60 + "\n- [ ] c\n",
    "3 short, backticks": "- [ ] a `code` here\n- [x] b `x.md`\n- [ ] c\n",
    "heading, para, 3 boxes": "# Tasks\n\nSome intro text.\n\n- [ ] a\n- [x] b\n- [ ] c\n",
}
d = md2gdoc.connect(None)
doc_id = d.create("PT-037 probe (scratch)", "x\n", None)["doc_id"]
print("scratch doc", doc_id[:6] + "...")
try:
    for name, text in variants.items():
        d.update(doc_id, text)
        n, b, after = shape(d.get_doc(doc_id))
        print(f"{name:30} paragraphs {n:3} bullets {b:3} indented-empty {len(after):3}  after: {after[:4]}")
finally:
    d.api.files().update(fileId=doc_id, body={"trashed": True}).execute()
    print("scratch doc trashed")
