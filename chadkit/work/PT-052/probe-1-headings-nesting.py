# /// script
# requires-python = ">=3.11"
# dependencies = ["google-api-python-client", "google-auth-oauthlib", "google-auth-httplib2"]
# ///
"""PT-052 probe 1: what keeps a heading's id, and what the Docs API can do to a nested list item.

`probe-1-headings-nesting.py <repo-root>`: creates one scratch Doc from markdown, runs each step as one
`batchUpdate`, prints every heading's id and every list paragraph's level after it, the export at the end of each
group, and trashes the Doc. Uses the `default` profile's cached token; never opens a browser.
"""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
sys.path.insert(0, str(ROOT))
import md2gdoc  # noqa: E402

SRC = """# Title

## Alpha

Para one.

## Beta

1. one
    1. sub a
    2. sub b
2. two

## Gamma

Last.
"""

d = md2gdoc.connect(None)
made = d.create("md2gdoc PT-052 probe 1", SRC, None)
doc_id = made["doc_id"]


def paras() -> list[dict]:
    doc = d.get_doc(doc_id)
    out = []
    for el in doc["body"]["content"]:
        if "paragraph" not in el:
            continue
        p = el["paragraph"]
        text = "".join(e.get("textRun", {}).get("content", "") for e in p["elements"]).rstrip("\n")
        style = p.get("paragraphStyle", {})
        b = p.get("bullet")
        out.append({"start": el["startIndex"], "end": el["endIndex"], "text": text,
                    "named": style.get("namedStyleType"), "hid": style.get("headingId"),
                    "list": b and b["listId"], "level": b and b.get("nestingLevel", 0)})
    return out


def show(label: str) -> list[dict]:
    ps = paras()
    print(f"\n== {label}")
    for p in ps:
        if p["hid"]:
            print(f"   heading {p['text']!r:22} {p['named']:10} id {p['hid']}")
        elif p["list"]:
            print(f"   item    {p['text']!r:22} level {p['level']} list {p['list']}")
    return ps


def find(ps: list[dict], text: str) -> dict:
    return next(p for p in ps if p["text"] == text)


def step(label: str, reqs: list[dict]) -> list[dict]:
    try:
        d.batch_update(doc_id, reqs)
    except Exception as e:  # the API's refusal is the measurement
        print(f"\n== {label}: REFUSED {str(e)[:300]}")
        return paras()
    return show(label)


def export(label: str) -> None:
    print(f"\n-- export, {label}\n" + md2gdoc.normalize(d.export(doc_id)))


try:
    ps = show("0 as imported")

    p = find(ps, "Alpha")
    ps = step("A heading text edited in part: insert ' edited' at its end",
              [{"insertText": {"location": {"index": p["end"] - 1}, "text": " edited"}}])

    p = find(ps, "Beta")
    ps = step("B heading text replaced whole: delete all its characters, insert 'Beta2'",
              [{"deleteContentRange": {"range": {"startIndex": p["start"], "endIndex": p["end"] - 1}}},
               {"insertText": {"location": {"index": p["start"]}, "text": "Beta2"}}])

    p = find(ps, "Gamma")
    ps = step("C heading level changed, H2 to H3",
              [{"updateParagraphStyle": {"range": {"startIndex": p["start"], "endIndex": p["end"]},
                                         "paragraphStyle": {"namedStyleType": "HEADING_3"},
                                         "fields": "namedStyleType"}}])

    p = find(ps, "Gamma")
    ps = step("D new heading inserted before Gamma (text + newline at its start, then styled H2)",
              [{"insertText": {"location": {"index": p["start"]}, "text": "Delta\n"}},
               {"updateParagraphStyle": {"range": {"startIndex": p["start"], "endIndex": p["start"] + 6},
                                         "paragraphStyle": {"namedStyleType": "HEADING_2"},
                                         "fields": "namedStyleType"}}])

    p = find(ps, "Para one.")
    ps = step("E prose paragraph edited above the headings (indexes of all below move)",
              [{"insertText": {"location": {"index": p["end"] - 1}, "text": " More."}}])
    export("after A-E")

    p = find(ps, "sub a")
    ps = step("F nested item's text edited in place: insert ' edited' at its end",
              [{"insertText": {"location": {"index": p["end"] - 1}, "text": " edited"}}])

    p = find(ps, "sub b")
    ps = step("G new item after a nested item: insert newline + 'sub c' at its end",
              [{"insertText": {"location": {"index": p["end"] - 1}, "text": "\nsub c"}}])

    p = find(ps, "sub a edited")
    ps = step("H nested item removed: delete its paragraph",
              [{"deleteContentRange": {"range": {"startIndex": p["start"], "endIndex": p["end"]}}}])

    p = find(ps, "two")
    ps = step("I new item after a level-0 item, text led by a tab",
              [{"insertText": {"location": {"index": p["end"] - 1}, "text": "\n\tsub under two"}}])
    export("after F-I")

    # J a whole list written again: delete the list's paragraphs, insert its lines with tabs, one bullet request
    lst = [p for p in ps if p["list"]]
    first, last = lst[0], lst[-1]
    text = "one\n\tsub b\n\tsub c\ntwo\n\tsub under two\n\t\tdeeper\nthree\n"
    ps = step("J list written again: delete its paragraphs, insert lines with tabs, NUMBERED_DECIMAL_ALPHA_ROMAN",
              [{"deleteContentRange": {"range": {"startIndex": first["start"], "endIndex": last["end"]}}},
               {"insertText": {"location": {"index": first["start"]}, "text": text}},
               {"updateParagraphStyle": {"range": {"startIndex": first["start"],
                                                   "endIndex": first["start"] + len(text)},
                                         "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                                         "fields": "namedStyleType"}},
               {"createParagraphBullets": {"range": {"startIndex": first["start"],
                                                     "endIndex": first["start"] + len(text)},
                                           "bulletPreset": "NUMBERED_DECIMAL_ALPHA_ROMAN"}}])
    export("after J")

    before = {p["text"]: p["hid"] for p in ps if p["hid"]}
    d.update(doc_id, md2gdoc.normalize(d.export(doc_id)))
    ps = show("K whole replace: files.update with the Doc's own normalized export")
    after = {p["text"]: p["hid"] for p in ps if p["hid"]}
    for t in before:
        print(f"   {t!r:16} {'KEPT' if before[t] == after.get(t) else 'CHANGED'} {before[t]} -> {after.get(t)}")
    d.update(doc_id, md2gdoc.normalize(d.export(doc_id)))
    ps = show("L whole replace again, same text")
    again = {p["text"]: p["hid"] for p in ps if p["hid"]}
    for t in after:
        print(f"   {t!r:16} {'KEPT' if after[t] == again.get(t) else 'CHANGED'} {after[t]} -> {again.get(t)}")
finally:
    d.api.files().update(fileId=doc_id, body={"trashed": True}).execute()
    print("\nDoc trashed")
