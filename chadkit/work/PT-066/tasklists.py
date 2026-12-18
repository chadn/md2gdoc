#!/usr/bin/env python3
"""Which md edits of a task list md2gdoc writes to the gdoc and which it refuses, measured offline on the model of a
gdoc (tests/test_docmodel.py); nothing calls Google. The table "Task lists: what works, what is refused" in
chadkit/work/PT-066.md is read off it, so run it again before that table or a document is written from it:

    python3 chadkit/work/PT-066/tasklists.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")]

import replay  # noqa: E402

TOP, END = "# Tasks\n\nIntro text.\n\n", "\n\nThe end line.\n"
LIST = ["- [x] T1 one.", "- [ ] T2 two.", "- [ ] T3 three.", "- [x] T4 four.", "- [x] T5 five.", "- [ ] T6 six.",
        "- [ ] T7 seven."]
NEW = ["- [ ] T8 new.", "- [ ] T9 new."]


def marked(n: int, mark: str, base=LIST) -> list[str]:
    return base[:n] + [f"- [{mark}]" + base[n][5:]] + base[n + 1:]


def cases(base: list[str]):
    """Each edit: its name, the list before, the list after."""
    yield "a line reworded", base, base[:2] + [base[2] + " More."] + base[3:]
    for a, b in (" x", " -", "- ", "-x", " ?", "? ", "?x", "-?", "?-", "?/", "/?", " /", "/ ", "/x", "/-", "-/"):
        yield f"[{a}] made [{b}]", marked(2, a, base), marked(2, b, base)
    q = marked(2, "?", base)
    yield "a [?] line reworded", q, q[:2] + [q[2] + " More."] + q[3:]
    yield "a [?] line added", base, base[:3] + ["- [?] T8 new."] + base[3:]
    yield "a [?] line deleted", q, q[:2] + q[3:]
    yield "1 task added after a [?] one", q, q[:3] + NEW[:1] + q[3:]
    for m in "?/":
        t = marked(0, m, base[1:])
        yield f"a [{m}] line deleted, the list's first", t, t[1:]
        t = marked(len(base) - 1, m, base)
        yield f"a [{m}] line deleted, the list's last", t, t[:-1]
    s = marked(2, "/", base)
    yield "a [/] line added", base, base[:3] + ["- [/] T8 new."] + base[3:]
    yield "a [/] line deleted", s, s[:2] + s[3:]
    yield "1 task added after a [/] one", s, s[:3] + NEW[:1] + s[3:]
    yield "1 task added after a [-] one", marked(2, "-", base), marked(2, "-", base)[:3] + NEW[:1] + base[3:]
    if base is LIST:
        for b in " -?/":
            for n, where in ((0, "first"), (3, "middle"), (4, "middle, a ticked one before")):
                yield f"[x] made [{b}], {where}", base, marked(n, b, base)
            yield f"[x] made [{b}], last", base[:5], marked(4, b, base[:5])
        yield "1 task added after a ticked one", base, base[:4] + NEW[:1] + base[4:]
        yield "2 tasks added after a ticked one", base, base[:4] + NEW + base[4:]
    yield "1 ticked task added after an open one", base, base[:3] + ["- [x] T8 new."] + base[3:]
    yield "2 tasks added after an open one", base, base[:2] + NEW + base[2:]
    yield "2 tasks added at the list's end, after an open one", base, base + NEW
    yield "1 task added above the list's first", base, NEW[:1] + base
    yield "2 tasks added above the list's first", base, NEW + base
    yield "a task moved up one place, to the top", base, [base[1], base[0]] + base[2:]
    yield "a task moved down one place, inside", base, base[:1] + [base[2], base[1]] + base[3:]
    yield "the last task moved to the top", base, base[-1:] + base[:-1]
    yield "T2 moved down three places", base, base[:1] + base[2:5] + base[1:2] + base[5:]
    yield "T5 moved up two places", base, base[:2] + base[4:5] + base[2:4] + base[5:]
    yield "T3 moved to the bottom", base, base[:2] + base[3:] + base[2:3]
    yield "T3 and T4 moved to the top", base, base[2:4] + base[:2] + base[4:]
    for look, words in (("bold words", "**three**"), ("a code span", "`three`"),
                        ("a link", "[three](https://example.com/x)")):
        f = base[:2] + [base[2].replace("three", words)] + base[3:4]
        yield f"list of four, {look} in the third: the fourth moved to the top", f, f[3:] + f[:3]
        yield f"list of four, {look} in the third: the second moved to the top", f, f[1:2] + f[:1] + f[2:]
    yield "the list's first task deleted", base, base[1:]
    yield "the list's last task deleted", base, base[:-1]
    yield "1 task deleted between two others", base, base[:2] + base[3:]
    yield "2 tasks deleted between two others", base, base[:1] + base[3:]
    yield "a first task put under a heading with no list", base + ["", "## B", "", "## C"], \
        base + ["", "## B", "", NEW[0], "", "## C"]
    yield "the text between two lists deleted", base + ["", "Between.", ""] + NEW, base + NEW


def main() -> None:
    for said, base in (("a ticked box in the list", LIST),
                       ("no ticked box in the list", [x.replace("[x]", "[ ]") for x in LIST])):
        print(f"## {said}")
        for name, before, after in cases(base):
            got, why, _ = replay.outcome(TOP + "\n".join(before) + END, TOP + "\n".join(after) + END)
            print(f"{name:68} {got}{': ' + why if why else ''}")


if __name__ == "__main__":
    main()
