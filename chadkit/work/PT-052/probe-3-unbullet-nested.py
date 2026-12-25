# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-052 probe 3: a nested item's bullet removed, and the indent it leaves.

`probe-3-unbullet-nested.py <repo-root>`: one scratch Doc. A: a paragraph inserted after a nested item, its inherited
bullet removed, as the edit path does today. B: the same, with the indents reset in the same batch. Prints each
paragraph's indent and the export, then trashes the Doc. Uses the `default` profile's cached token.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc  # noqa: E402

SRC = "# Title\n\n1. one\n    1. sub a\n\nLast.\n\n- [ ] box\n    - [ ] sub box\n\nEnd.\n"
d = md2gdoc.connect(None)
doc_id = d.create("md2gdoc PT-052 probe 3", SRC, None)["doc_id"]


def paras() -> list[dict]:
    out = []
    for el in d.get_doc(doc_id)["body"]["content"]:
        if "paragraph" in el:
            p = el["paragraph"]
            s = p.get("paragraphStyle", {})
            out.append({"start": el["startIndex"], "end": el["endIndex"],
                        "text": "".join(e.get("textRun", {}).get("content", "") for e in p["elements"]).rstrip("\n"),
                        "bullet": "bullet" in p, "indentStart": s.get("indentStart"),
                        "indentFirstLine": s.get("indentFirstLine")})
    return out


def show(label: str) -> None:
    print(f"\n== {label}")
    for p in paras():
        print(f"   {p['text']!r:16} bullet {p['bullet']!s:5} indentStart {p['indentStart']} "
              f"indentFirstLine {p['indentFirstLine']}")
    print("-- export\n" + md2gdoc.normalize(d.export(doc_id)))


def after(text: str, new: str, reset: bool) -> None:
    p = next(p for p in paras() if p["text"] == text)
    at = p["end"] - 1
    rng = {"startIndex": at + 1, "endIndex": at + 1 + len(new) + 1}
    reqs = [{"insertText": {"location": {"index": at}, "text": "\n" + new}},
            {"deleteParagraphBullets": {"range": rng}}]
    if reset:
        zero = {"magnitude": 0, "unit": "PT"}
        reqs.append({"updateParagraphStyle": {"range": rng, "paragraphStyle": {"indentStart": zero,
                                                                              "indentFirstLine": zero},
                                              "fields": "indentStart,indentFirstLine"}})
    d.batch_update(doc_id, reqs)


try:
    show("0 as imported")
    after("sub a", "prose after sub a", False)
    show("A paragraph after a nested numbered item, bullet removed")
    after("sub box", "prose after sub box", True)
    show("B paragraph after a nested box, bullet removed and indents set to 0")
finally:
    d.api.files().update(fileId=doc_id, body={"trashed": True}).execute()
    print("\nDoc trashed")
