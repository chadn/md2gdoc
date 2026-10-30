# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-036 probe, read only, 2026-10-30: which paragraphs of the task list's Doc make the edit path raise `structure`?"""
import json, sys
sys.path.insert(0, "/Users/chad/src/md2gdoc")
import md2gdoc  # noqa: E402
doc_id = json.load(open("/Users/chad/src/md2gdoc/chadkit/tasks.md.gdoc.json"))["doc_id"]
d = md2gdoc.connect(None)
doc = d.get_doc(doc_id)
for el in doc["body"]["content"]:
    if "paragraph" not in el:
        print("non-paragraph element:", [k for k in el if k not in ("startIndex", "endIndex")]); continue
    p = el["paragraph"]
    kinds = [k for e in p["elements"] for k in e if k not in ("startIndex", "endIndex")]
    text = "".join(e.get("textRun", {}).get("content", "") for e in p["elements"])
    named = p.get("paragraphStyle", {}).get("namedStyleType", "NORMAL_TEXT")
    odd = [k for k in kinds if k != "textRun"]
    if odd or "\u000b" in text or (named != "NORMAL_TEXT" and not named.startswith("HEADING_")):
        print(f"{text[:60]!r}: elements {kinds}, style {named}, soft breaks {text.count(chr(11))}")
print("paragraphs:", sum("paragraph" in el for el in doc["body"]["content"]))
for el in doc["body"]["content"]:
    p = el.get("paragraph")
    if p and not p.get("bullet") and p.get("paragraphStyle", {}).get("indentStart", {}).get("magnitude"):
        text = "".join(e.get("textRun", {}).get("content", "") for e in p["elements"])
        print(f"indentStart {p['paragraphStyle']['indentStart']} on {text[:60]!r}")
print("indent check done")
prev = None
places = []
for el in doc["body"]["content"]:
    p = el.get("paragraph")
    if not p:
        continue
    text = "".join(e.get("textRun", {}).get("content", "") for e in p["elements"])
    if not p.get("bullet") and p.get("paragraphStyle", {}).get("indentStart", {}).get("magnitude") and text == "\n":
        places.append(prev[:14] if prev else "<start>")
    prev = text
print("each indented empty paragraph follows:", ", ".join(repr(x) for x in places))
