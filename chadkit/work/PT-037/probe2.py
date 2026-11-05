# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-037 probe 2, 2026-11-04: does a Doc that once imported a loose list keep writing indented empty paragraphs on
later imports of a tight one? And how does the live Doc's style and list state differ from a fresh Doc's?"""
import json, sys
sys.path.insert(0, "/Users/chad/src/md2gdoc")
import md2gdoc  # noqa: E402

def shape(doc):
    paras = [el["paragraph"] for el in doc["body"]["content"] if "paragraph" in el]
    empties = sum(1 for p in paras if not p.get("bullet") and p.get("paragraphStyle", {}).get("indentStart", {}).get("magnitude")
                  and "".join(e.get("textRun", {}).get("content", "") for e in p["elements"]) == "\n")
    return f"paragraphs {len(paras)} bullets {sum(1 for p in paras if p.get('bullet'))} indented-empty {empties} lists {len(doc.get('lists', {}))}"

def styles(doc):
    ns = {s["namedStyleType"]: s["paragraphStyle"] for s in doc["namedStyles"]["styles"]}
    nt = ns.get("NORMAL_TEXT", {})
    keep = {k: nt[k] for k in ("spaceAbove", "spaceBelow", "lineSpacing", "indentStart", "indentFirstLine") if k in nt}
    lst = next(iter(doc.get("lists", {}).values()), {})
    lvl = lst.get("listProperties", {}).get("nestingLevels", [{}])[0]
    return f"NORMAL_TEXT {keep}; first list level0 {{glyph {lvl.get('glyphType') or lvl.get('glyphSymbol')!r}, indentStart {lvl.get('indentStart')}, indentFirstLine {lvl.get('indentFirstLine')}}}"

d = md2gdoc.connect(None)
live = json.load(open("/Users/chad/src/md2gdoc/chadkit/tasks.md.gdoc.json"))["doc_id"]
doc = d.get_doc(live)
print("live doc:", shape(doc)); print("live doc:", styles(doc))
tight = "- [ ] a\n- [x] b\n- [ ] c\n"
loose = "- [ ] a\n\n- [x] b\n\n- [ ] c\n"
doc_id = d.create("PT-037 probe 2 (scratch)", tight, None)["doc_id"]
try:
    doc = d.get_doc(doc_id); print("fresh, tight:", shape(doc)); print("fresh, tight:", styles(doc))
    d.update(doc_id, loose); doc = d.get_doc(doc_id); print("then loose:", shape(doc)); print("then loose:", styles(doc))
    d.update(doc_id, tight); doc = d.get_doc(doc_id); print("then tight again:", shape(doc)); print("then tight again:", styles(doc))
    d.update(doc_id, "# Tasks\n\nIntro.\n\n" + tight); doc = d.get_doc(doc_id); print("then heading+tight:", shape(doc))
finally:
    d.api.files().update(fileId=doc_id, body={"trashed": True}).execute(); print("scratch doc trashed")
