# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-052 probe 2: a list written fresh by requests, nested, in each kind, and what it exports as.

`probe-2-fresh-lists.py <repo-root>`: one scratch Doc; each step inserts lines led by one tab per level before a
paragraph or heading, styles a span while the tabs are still text, resets the named style, and makes one
`createParagraphBullets` over the run. Prints the list paragraphs and the export after each step, then trashes the
Doc. Uses the `default` profile's cached token; never opens a browser.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc  # noqa: E402

SRC = """# Title

Para one.

## Beta

Para two.

1. one
    1. sub a
2. two

Last.
"""

d = md2gdoc.connect(None)
doc_id = d.create("md2gdoc PT-052 probe 2", SRC, None)["doc_id"]


def paras() -> list[dict]:
    out = []
    for el in d.get_doc(doc_id)["body"]["content"]:
        if "paragraph" not in el:
            continue
        p = el["paragraph"]
        text = "".join(e.get("textRun", {}).get("content", "") for e in p["elements"]).rstrip("\n")
        style = p.get("paragraphStyle", {})
        b = p.get("bullet")
        out.append({"start": el["startIndex"], "end": el["endIndex"], "text": text,
                    "named": style.get("namedStyleType"), "hid": style.get("headingId"),
                    "indent": style.get("indentStart", {}).get("magnitude"),
                    "list": b and b["listId"], "level": b and b.get("nestingLevel", 0)})
    return out


def show(label: str) -> None:
    print(f"\n== {label}")
    for p in paras():
        if p["hid"]:
            print(f"   heading {p['text']!r:26} id {p['hid']}")
        elif p["list"]:
            print(f"   item    {p['text']!r:26} level {p['level']} list {p['list']}")
        elif p["indent"]:
            print(f"   para    {p['text']!r:26} indentStart {p['indent']}")
    print("-- export\n" + md2gdoc.normalize(d.export(doc_id)))


def find(text: str) -> dict:
    return next(p for p in paras() if p["text"] == text)


def fresh(label: str, before: str, lines: list[tuple[int, str]], preset: str, bold: tuple[int, int, int] | None = None):
    """Insert `lines` (level, text) before the paragraph `before`, one bullet request over them."""
    at = find(before)["start"]
    text = "".join("\t" * lvl + t + "\n" for lvl, t in lines)
    reqs = [{"insertText": {"location": {"index": at}, "text": text}},
            {"updateParagraphStyle": {"range": {"startIndex": at, "endIndex": at + len(text)},
                                      "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                                      "fields": "namedStyleType"}},
            {"updateTextStyle": {"range": {"startIndex": at, "endIndex": at + len(text) - 1}, "textStyle": {},
                                 "fields": "bold,italic,strikethrough,link,weightedFontFamily"}}]
    if bold:  # (line index, from, to) in the line's own text, placed with the tabs still in the Doc
        k, a, b = bold
        off = at + sum(lvl + len(t) + 1 for lvl, t in lines[:k]) + lines[k][0]
        reqs.append({"updateTextStyle": {"range": {"startIndex": off + a, "endIndex": off + b},
                                         "textStyle": {"bold": True}, "fields": "bold"}})
    reqs.append({"createParagraphBullets": {"range": {"startIndex": at, "endIndex": at + len(text)},
                                            "bulletPreset": preset}})
    try:
        d.batch_update(doc_id, reqs)
    except Exception as e:
        print(f"\n== {label}: REFUSED {str(e)[:300]}")
        return
    show(label)


try:
    show("0 as imported")
    fresh("A numbered, nested, before a paragraph, a bold word in a nested line",
          "Para one.", [(0, "n one"), (1, "n sub bold word"), (2, "n deep"), (0, "n two")],
          "NUMBERED_DECIMAL_ALPHA_ROMAN", (1, 6, 10))
    fresh("B star bullets, nested, before a heading",
          "Beta", [(0, "s one"), (1, "s sub"), (0, "s two")], "BULLET_DISC_CIRCLE_SQUARE")
    fresh("C checkboxes, nested, before a paragraph",
          "Para two.", [(0, "c one"), (1, "c sub"), (0, "c two")], "BULLET_CHECKBOX")
    fresh("D numbered with ) preset, before the last paragraph",
          "Last.", [(0, "p one"), (1, "p sub"), (0, "p two")], "NUMBERED_DECIMAL_ALPHA_ROMAN_PARENS")

    p = find("sub a")
    d.batch_update(doc_id, [{"deleteParagraphBullets": {"range": {"startIndex": p["start"], "endIndex": p["end"]}}}])
    show("E an existing nested item made prose: deleteParagraphBullets on it")

    p = find("n deep")
    d.batch_update(doc_id, [{"insertText": {"location": {"index": p["end"] - 1}, "text": "\nn after deep"}}])
    show("F new item after the fresh list's level-2 item")
finally:
    d.api.files().update(fileId=doc_id, body={"trashed": True}).execute()
    print("\nDoc trashed")
