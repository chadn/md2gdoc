#!/usr/bin/env python3
"""PT-066 step 4, row M3 with a footer (2026-12-12): every recorded md edit run twice on the model of a gdoc, as
recorded (`init --no-footer`) and with the footer, the footer made by requests in place of `init`'s whole replace,
which the model cannot apply; prints, for each edit that misses the goal in either run, its row of
tests/test-misses.md without the footer and what the sync did with it, judged on the text above the footer.
Run from the repository root: python3 chadkit/work/PT-066/m3_footer.py (about two minutes)."""
import collections
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tests" / "roundtrip"), str(ROOT / "tests"), str(ROOT)]
import misses as M
W = M._writer(); D = W.D; md2gdoc = W.md2gdoc
orig_update = W.CreatedDrive.update
def update(self, doc_id, markdown):
    body, footer = md2gdoc.split_footer(markdown, "doc-1")
    if footer is None:
        return orig_update(self, doc_id, markdown)
    self.calls.append("update")
    end = self.doc.located()[0][-1][0] + len(self.doc.located()[0][-1][1].text) - 1  # index of the last paragraph's \n
    items = [l.strip("`") for l in footer]
    assert len(items) == 3, footer
    t = [md2gdoc.FOOTER_LABEL] + items
    text = "\n\n" + t[0] + "\n\n" + "\n".join(t[1:])
    reqs = [{"insertText": {"location": {"index": end}, "text": text}}]
    a = end + 2 + len(t[0]) + 2
    b = a + len(t[1]) + 1 + len(t[2]) + 1 + len(t[3])
    reqs.append({"createParagraphBullets": {"range": {"startIndex": a, "endIndex": b},
                                            "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE"}})
    p = a + len(t[1]) + 1
    reqs.append({"updateTextStyle": {"range": {"startIndex": p, "endIndex": p + len(t[2])}, 
                                     "fields": "weightedFontFamily",
                 "textStyle": {"weightedFontFamily": {"fontFamily": "Roboto Mono", "weight": 400}}}})
    l = p + len(t[2]) + 1
    reqs.append({"updateTextStyle": {"range": {"startIndex": l, "endIndex": l + len(t[3])}, "fields": "link",
                 "textStyle": {"link": {"url": t[3]}}}})
    self.doc.apply(reqs)
    self.doc.revision += 1
    return self.doc.revision
W.CreatedDrive.update = update
F = M.Watched()
orig = type(F).run


def no_footer(self, d, *a):
    return orig(self, d, *a)


def footer(self, d, *a):
    return orig(self, d, *[x for x in a if x != "--no-footer"])


def cut(t):
    return md2gdoc.split_footer(t, "doc-1")[0]


def row_of(f):
    if f["verdict"] == "not run":
        return "not run"
    if f["verdict"] == "as expected":
        return "meets"
    return next((g for g, side, _, rule in M.GROUPS if side == "md" and rule(f)), "other " + f["verdict"])


def with_footer(f):
    if f["verdict"] == "not run":
        return "not run"
    if f["whole_replace"]:
        line = [x for x in F.steps[2]["out"].splitlines() if "whole replace" in x] or ["?"]
        return "whole replace: " + line[0].split("whole replace (")[-1].split(" (")[0].split(": ")[0]
    g0, g1, md1 = cut(f["export_before"]), cut(f["export_after"]), cut(f["md_edited"])
    ok = M.reads(g0, cut(f["md_before"]), md1, g1) is None and not M.outside(g0, g1, export=True) and \
        f["quiet_after"]
    return "meets" if ok else "misses, by requests"


moved = collections.Counter()
for row in W.user_rows():
    if row[2] != "file":
        continue
    type(F).run = no_footer
    a = row_of(M.facts(row, F))
    type(F).run = footer
    b = with_footer(M.facts(row, F))
    if a == "M3" or (a, b) != ("meets", "meets") and not (a == b == "not run"):
        moved[(a, b)] += 1
for (a, b), n in sorted(moved.items(), key=lambda x: -x[1]):
    print(f"{n:5} {a:10} -> {b}")
