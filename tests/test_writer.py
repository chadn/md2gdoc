"""Release B of PD-005, part 2, offline: R6's writer, proven on the model of a Doc (tests/test_docmodel.py).

The writer (`plan_b`, `push_b` in md2gdoc.py) writes a file's change into the Doc by the first way R6's table gives
its row: requests a measurement shows, the literal form, or the announced whole replace. Nothing here calls Google.
The model applies the writer's requests as Google applied the record's and the pilot's, where `Proof` there holds it
to them, and exports the Doc as Google exported it; a whole replace leaves a Doc the model does not know, so a test
ends at that write and counts it.

- `Fuzz`: two syncs of three start from a recorded case: its file, and the `documents.get` and export Google's import
  of it gave (`recorded_cases`); the third from a file of every block kind the generator writes and the Doc
  `Doc.parse` makes of it, which tests/test_docmodel.py holds to Google's import for each of those kinds. A file
  edit of each row of R6's table, and two or three at once, synced on the model; the words hold characters of
  several UTF-16 units (an emoji, a combining mark, a joiner, a flag, a selector). After each sync that writes by
  requests: the Doc is as the file, unit for unit, at the level of `held` (`holds`, `left`); the file is as the
  edit left it; a second sync writes nothing (state, file, Doc); a Doc edit made next is carried by `sync` with no
  conflict, and the sync after it is quiet.
  No exception but the tool's own exits. The table counts the syncs by their Doc's source and the way they wrote.
- `Record`: every recorded file edit of the tool layer, on the model of the Doc the raw layer's import made of the
  case's file, by R6's way against 0.1.0's recorded outcome.
- `Plants`: one fault for each request kind and each rule of R6 the writer keeps (the order of a batch, the closing
  check, the announcement, the retry, the guard before a whole replace, whole characters, what the Doc holds, the
  shapes the record proves), each caught by this file's default run.
- `Rules`: the rules one at a time, among them a change of a character of several units written out by hand
  (`CLUSTER_CASES`), white space and the characters the reading folds or keeps (`WHITE`), what the Doc holds
  beyond the reading (`HELD`), each of it kept beside a file's change and checked after the write (`KEPT`), white
  space a person typed in the Doc (`rule_doc_white`), front matter on FM-001's recorded Doc, and the comments over
  every whole replace (`ModelDrive` keeps comments as release A's fake Drive does); `AfterAWholeReplace`,
  `TakeOverGuard`, `Config`, `SameReading`; three known gaps pinned, `KnownGapDocWhite`, `KnownGapDocTab` and
  `KnownGapFrontHeading`.

With MD2GDOC_ROUNDTRIP_ALL the fuzz runs ten times as many files and the record every edit; without it, a sample.
"""

from __future__ import annotations

import collections
import contextlib
import io
import json
import os
import random
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [p for p in (str(ROOT), str(ROOT / "tests"), str(ROOT / "tests" / "roundtrip")) if p not in sys.path]

import md2gdoc  # noqa: E402
import test_docmodel as D  # noqa: E402

md2gdoc.READ_GAP = 0
EVERYTHING = bool(os.environ.get("MD2GDOC_ROUNDTRIP_ALL"))
WRITES = ("update", "batch_update", "create")


class HttpError(Exception):
    """As googleapiclient's: `resp.status` and the message."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.resp = types.SimpleNamespace(status=status)


class ModelDrive:
    """A Drive whose Doc is the model: `export` and `documents.get` are the model's, a batch is applied to it, all or
    nothing, and refused as Google refuses it (a stale revision, a range Google refuses). A whole replace leaves a
    Doc the model does not know: `known` is then False, and its export is the markdown sent.

    Its comments are as release A's fake Drive keeps them (tests/test_cli.py `FakeDrive`): each anchored to words
    of the Doc, found where they first stand, or to none; a whole replace leaves every comment in the list with no
    anchor; one written by the profile's own user can be deleted, another's is refused with a 403."""

    def __init__(self, doc: D.Doc):
        self.doc, self.calls, self.batches, self.sent, self.known = doc, [], [], None, True
        self.comments: list[dict] = []

    def export(self, doc_id):
        self.calls.append("export")
        return self.doc.export() if self.known else self.sent

    def comment(self, anchored, content, author="A Reader", replies=()):
        """A comment a person made in the Docs editor: on the words `anchored`, or on none."""
        self.made = getattr(self, "made", 0) + 1
        self.comments.append({"id": f"c{self.made}", "author": author, "content": content,
                              "anchored": anchored, "replies": list(replies)})
        return self.comments[-1]["id"]

    def _paras(self):
        return [(at, p.text) for at, p, _, _ in self.doc.located()[0]] if self.known else []

    def get_doc(self, doc_id, comments=False):
        self.calls.append("get_doc")
        get = self.doc.get() if self.known else {"body": {"content": []}, "revisionId": "rev-unknown"}
        if not comments:
            return get
        anchors, threads = {}, []
        for c in self.comments:
            at = next(((a + t.index(c["anchored"])) for a, t in self._paras() if c["anchored"] and c["anchored"] in t),
                      None)
            if at is not None:
                anchors[f"anchor-{c['id']}"] = {"ranges": [{"startIndex": at, "endIndex": at + len(c["anchored"])}]}
            threads.append({"commentId": c["id"], "status": "OPEN", "anchorId": f"anchor-{c['id']}",
                            "headPost": {"author": {"displayName": c["author"]}, "content": c["content"]},
                            "replies": [{"author": {"displayName": a}, "content": t} for a, t in c["replies"]]})
        return {"tabs": [{"documentTab": {"body": get["body"], "commentAnchors": anchors}}], "comments": threads}

    def insert_comment(self, doc_id, start, end, content):
        self.calls.append("insert_comment")
        at, text = next((a, t) for a, t in self._paras() if a <= start < a + len(t))
        return self.comment(text[start - at:end - at], content, author="token user")

    def reply(self, doc_id, comment_id, content):
        self.calls.append("reply")
        next(c for c in self.comments if c["id"] == comment_id)["replies"].append(("token user", content))

    def delete_comment(self, doc_id, comment_id):
        self.calls.append("delete_comment")
        c = next(c for c in self.comments if c["id"] == comment_id)
        if c["author"] != "token user":
            raise HttpError(403, "The caller does not have permission to delete this comment")
        self.comments.remove(c)

    def _replaced(self):
        for c in self.comments:  # Google keeps a comment over a whole replace, its words gone
            c["anchored"] = None

    def version(self, doc_id):
        return self.doc.revision

    def batch_update(self, doc_id, requests, revision_id=None):
        self.calls.append("batch_update")
        if revision_id and revision_id != f"rev-{self.doc.revision}":
            raise HttpError(400, "The required revision ID 'X' does not match the latest revision.")
        try:
            self.doc.apply(requests)
        except D.Refused as e:
            raise HttpError(400, f"Invalid requests: {e}") from None
        self.batches.append(requests)
        return {"writeControl": {"requiredRevisionId": f"rev-{self.doc.revision}"}}

    def update(self, doc_id, markdown):
        self.calls.append("update")
        self.sent, self.known = markdown, False
        self.doc.revision += 1
        self._replaced()
        return self.doc.revision


def readings(text: str) -> list:
    return [md2gdoc.reading(u) for u in md2gdoc.units(text)[0]]


def holds(text: str, front_matter: bool = True) -> list:
    """A text's units at the level of `held`: each unit's reading and what a Doc holds of it beyond its words, white
    space runs, a code block's language, a list's bullet and the rest. "The Doc is as the file" compares these: a
    write that loses a tab or a non-breaking space reads the same and is caught here. Not `held`'s "apart", a
    blank line between a bullet and a box of one file character, the file's alone (the twelfth repair)."""
    us = md2gdoc.units(text, front_matter=front_matter)[0]
    return list(zip([md2gdoc.reading(u) for u in us], [(h[0][:4], *h[1:]) if h[0][:1] == ("item",) else h
                                                        for h in md2gdoc.held(us)]))


def left(doc_before: str, file_before: str, file_after: str, doc_after: str) -> str | None:
    """What is wrong with the Doc after a write, compared unit for unit at the level of `held` with what the write
    should leave (the fourth repair, item 5), or None: the file's readings; and beyond them, a unit the file did not
    change holds what the Doc held of it, and a changed one the Doc's own (a code block's language, a list's bullet,
    an image, white space first or last) but the file's where its kind changed, its white space runs the file's where
    the Doc and the file agreed on them before; a new one what the file holds, but a new item's list, which the Doc's
    list before it gives. So a Doc that held a unit otherwise than the file from the start (CB-215: an info string of
    200 characters, which Google drops; LI-001: `-` items Google shows as `*`) is held to its own, never read by
    readings alone. And a Doc that did not read as the file before the write (Google's import made a code block in an
    item one at the left margin, or a line break two paragraphs; or a Doc edit the same sync carried) is held the same
    way, with no fallback to readings alone (the fifth repair, item 5): the Doc's units are paired with the file's
    before the write, one for one where they can be; a unit the file did not change, or a run of the Doc's units that
    stood for the file's unchanged ones, is the Doc's own, reading and all; one the file changed reads as the file's
    after, in the kind the Doc gave it where the file kept its kind; a run of the Doc's that stood for units the file
    changed is the file's units after."""
    got, after, before, doc = holds(doc_after), holds(file_after), holds(file_before), holds(doc_before)
    rd, rb, ra = [r for r, _ in doc], [r for r, _ in before], [r for r, _ in after]
    one: dict = {}  # a unit of the file's before the write: the Doc's unit it stood as, one for one
    runs: dict = {}  # the first of the file's units a run of the Doc's stood for: (the end, the Doc's run)
    beside: dict = collections.defaultdict(list)  # the Doc's units with none of the file's, after the file's unit
    for tag, i1, i2, j1, j2 in md2gdoc.matcher(rb, rd).get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            one.update(zip(range(i1, i2), range(j1, j2)))
        elif i1 == i2:
            beside[i1 - 1] += doc[j1:j2]
        else:
            runs[i1] = (i2, doc[j1:j2])
    kept = {i for tag, i1, i2, _, _ in md2gdoc.matcher(rb, ra).get_opcodes() if tag == "equal" for i in range(i1, i2)}
    want: list = list(beside[-1])
    for tag, i1, i2, j1, j2 in md2gdoc.matcher(rb, ra).get_opcodes():
        new = [(r, (None if h[0][:1] == ("item",) else h[0], *h[1:])) for r, h in after[j1:j2]]
        if tag != "equal" and want and want[-1] in beside[i1 - 1]:
            # the Doc's own units here that the file's new ones hold too: a Doc edit the same sync carried (F63)
            while want and want[-1][0] in [r for r, _ in new] and want[-1] in beside[i1 - 1]:
                want.pop()
        if tag == "equal":
            for i in range(i1, i2):
                if i in one:
                    want.append(doc[one[i]])
                elif i in runs and all(x in kept for x in range(i, runs[i][0])):
                    want += runs[i][1]
                want += beside[i]
        elif tag == "replace" and i2 - i1 == j2 - j1:
            for i, (ra_, f1), fresh in zip(range(i1, i2), after[j1:j2], new):
                if i in one:  # the Doc's unit changed: in the Doc's place in a list or a quote, its kind the file's
                    rd_, e = doc[one[i]]
                    f0 = before[i][1] if rb[i] == rd_ else None
                    want.append(((ra_[0][:3] + rd_[0][3:] if rb[i][0][3:] == ra_[0][3:] else ra_[0], ra_[1]), (
                        e[0] if rd_[0][0] == ra_[0][0] else f1[0], f1[1] if f0 is not None and e[1] == f0[1] else None,
                        e[2], e[3])))
                elif i in runs and runs[i][0] == i + 1 and \
                        [h[0][0] for h, _ in runs[i][1]].count(ra_[0][0]) == 1:
                    # one unit of the file's the Doc holds as several (CB-369: an item and the code block it held
                    # at the left margin): the one of its kind changed, the others its own
                    for rd_, e in runs[i][1]:
                        want.append(((ra_[0][:3] + rd_[0][3:], ra_[1]), (None, None, e[2], e[3])) if
                                    rd_[0][0] == ra_[0][0] else (rd_, e))
                else:
                    want.append(fresh)
                want += beside[i]
        else:
            want += new
            for i in range(i1, i2):
                want += beside[i]
    if [r for r, _ in got] != [r for r, _ in want]:
        return "the Doc does not read as the file" if rb == rd else "the Doc does not read as the write should leave it"
    for k, ((_, w), (_, g)) in enumerate(zip(want, got)):
        for x, y in zip(w, g):
            if x is not None and x != y:
                return f"the Doc does not hold what the write should leave: unit {k + 1}, {y!r} for {x!r}"
    return None


class Folder:
    """A file and its state file of rules 2 in a folder of their own, and a command run on them."""

    def __init__(self, module=md2gdoc):
        self.tmp = tempfile.TemporaryDirectory()
        self.md = Path(self.tmp.name) / "case.md"
        self.m = module

    def close(self):
        self.tmp.cleanup()

    def put(self, file_text: str, local: str, snapshot: str, **more) -> None:
        self.md.write_bytes(file_text.encode("utf-8", "surrogatepass"))
        state = {"doc_id": "doc-1", "link": "https://docs.google.com/document/d/doc-1/edit", "version": 1,
                 "snapshot": md2gdoc.split_footer(snapshot, "doc-1")[0], "rules": md2gdoc.RULES_B,
                 "local": md2gdoc.split_footer(local.replace("\r\n", "\n").replace("\r", "\n"), "doc-1")[0],
                 "footer": False, **more}
        md2gdoc.state_path(self.md).write_text(json.dumps(state), encoding="utf-8")

    def run(self, drive, *argv) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = self.m.main([argv[0], str(self.md), *argv[1:]], drive=lambda account, scope: drive)
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else 1
                err.write(str(e.code))
        return code, out.getvalue(), err.getvalue()

    def files(self) -> tuple[bytes, bytes]:
        return self.md.read_bytes(), md2gdoc.state_path(self.md).read_bytes()

    def state(self) -> dict:
        return json.loads(md2gdoc.state_path(self.md).read_text(encoding="utf-8"))


def way(drive: ModelDrive, calls: int, code) -> str:
    """How a sync wrote the Doc: by requests, the literal form among them, the whole replace, or not at all."""
    made = drive.calls[calls:]
    if code not in (0,):
        return f"exit {code}"
    if "update" in made:
        return "whole replace"
    if "batch_update" in made:
        last = drive.batches[-1] if drive.batches else []
        literal = any(re.match(r"^\[[x-]\] $", r.get("insertText", {}).get("text", "")) or
                      re.search(r"\n\[[x-]\] ", r.get("insertText", {}).get("text", "")) for r in last)
        return "literal" if literal else "requests"
    return "nothing written"


# ---- The files of the fuzz: every block kind of the record, in the form Google exports it

WORDS = ("alpha", "beta", "gamma", "delta", "omega", "kappa", "sigma", "theta", "lambda", "zeta",
         # characters of several UTF-16 units or code points, which a change must never cut (a Docs index is a
         # UTF-16 unit; Google refuses to delete half of a surrogate pair)
         "smile\U0001F600", "cafe\u0301", "fam\U0001F468\u200d\U0001F469\u200d\U0001F467", "flag\U0001F1EB\U0001F1F7",
         "heart\u2764\ufe0f", "na\u00efve")
CLUSTERS = (("\U0001F600", "\U0001F601"), ("e\u0301", "e\u0300"), ("\U0001F467", "\U0001F466"),
            ("\U0001F1F7", "\U0001F1EE"), ("\u2764\ufe0f", "\u2764\ufe0e"), ("\u00ef", "i\u0308"))


def words(r: random.Random, n: int | None = None, styled: bool = True) -> str:
    out = []
    for k in range(n or r.randint(2, 5)):
        w = r.choice(WORDS) + (str(r.randint(1, 9)) + "x" if r.random() < 0.2 else "")
        if styled and r.random() < 0.15 and not (out and out[-1][-1] in "*~`)"):
            w = r.choice(("**{}**", "*{}*", "~~{}~~", "`{}`", "[{}](https://example.com/" + w + ")")).format(w)
        out.append(w)
    return " ".join(out).capitalize() if not out[0].startswith(("*", "~", "`", "[")) else " ".join(out)


def block(r: random.Random, kind: str) -> str:
    if kind == "para":
        return words(r) + "."
    if kind == "heading":
        return "#" * r.randint(1, 3) + " **" + words(r, styled=False) + "**"
    if kind in ("bullet", "star"):
        mark = "-" if kind == "bullet" else "*"
        return "  \n".join(f"{mark} {words(r)}" for _ in range(r.randint(1, 4)))
    if kind == "box":
        return "  \n".join(f"- [{r.choice(' x')}] {words(r)}" for _ in range(r.randint(1, 4)))
    if kind == "numbered":
        return "  \n".join(f"{n}. {words(r)}" for n in range(1, r.randint(2, 4)))
    if kind == "nested":
        return f"- {words(r)}  \n  - {words(r)}  \n- {words(r)}"
    if kind == "code":
        info = r.choice(("", "py", "js"))
        return f"```{info}\n" + "\n".join(f"{r.choice(WORDS)} = {n}" for n in range(r.randint(1, 4))) + "\n```"
    if kind == "table":
        cols = r.randint(2, 3)
        rows = ["| " + " | ".join(words(r, 2, False) for _ in range(cols)) + " |" for _ in range(r.randint(2, 3))]
        return "\n".join(rows[:1] + ["| " + " | ".join(":----" for _ in range(cols)) + " |"] + rows[1:])
    if kind == "quote":
        return "> " + words(r) + "."
    if kind == "rule":
        return "---"
    raise ValueError(kind)


KINDS = ("para", "heading", "bullet", "star", "box", "numbered", "nested", "code", "table", "quote", "rule")


_CASES: list = []


def recorded_cases() -> list:
    """Every case of the record whose Doc the raw layer's import gave, as (case, its file, the recorded
    `documents.get`, the recorded export): where the model's exporter gives that export, the Doc holds no image, the
    file has no CR (`KnownGapLineEnds`), is of 1,500 characters at most (the nine longer files, up to 900 kB, would
    make the default run too slow; `Record` takes them), and reads as the export, so that "the Doc reads as the file"
    is the check."""
    if not _CASES:
        import test_roundtrip as T
        docs, _, _ = D.recorded()
        for cid, where, get, export in docs:
            if where != "import":
                continue
            text = D.text_of(T.RECORDS[cid]["input"])
            if "inlineObjects" not in get and "\r" not in text and len(text) <= 1500 and \
                    D.Doc.of(get, export).export() == export and readings(export) == readings(text):
                _CASES.append((cid, text, get, export))
    return _CASES


def a_file(r: random.Random) -> tuple[str, D.Doc] | None:
    """A file of four to seven blocks, a paragraph first and last, and the model's Doc that exports as it: drawn
    again, five times at most, where the model's export would write it otherwise (two styled words side by side
    are one span to the export)."""
    for _ in range(5):
        kinds = ["para"] + [r.choice(KINDS) for _ in range(r.randint(2, 5))] + ["para"]
        text = "\n\n".join(block(r, k) for k in kinds) + "\n"
        doc = D.Doc.parse(text)
        if doc is not None:
            return text, doc
    return None


# ---- The file edits: one for each row of R6's table

def _units(text):
    us, lines = md2gdoc.units(text)
    return us, lines


def _pick(r, us, *kinds, depth=None):
    got = [u for u in us if u["kind"][0] in kinds and (depth is None or u["kind"][4] == depth)]
    return r.choice(got) if got else None


def _join(lines):
    return "\n".join(lines)


def edit_words(r, text):
    us, lines = _units(text)
    u = _pick(r, us, "para", "heading", "item", "row")
    if u is None:
        return None
    k = u["map"][0] if u["kind"][0] != "row" else u["map"][1] - 1
    ws = [m for m in re.finditer(r"(?<![\w`*~\[(/])[a-z]+\d?(?![\w`*~\])])", lines[k])]
    if not ws:
        return None
    m = r.choice(ws)
    lines[k] = lines[k][:m.start()] + r.choice(("CHANGED", "new words", "x")) + lines[k][m.end():]
    return _join(lines)


def edit_style_on(r, text):
    us, lines = _units(text)
    u = _pick(r, us, "para", "item")
    if u is None:
        return None
    k = u["map"][0]
    ws = [m for m in re.finditer(r"(?<=[ ])[a-z]+(?=[ .]|$)", lines[k])]
    if not ws:
        return None
    m = r.choice(ws)
    wrap = r.choice(("**{}**", "*{}*", "~~{}~~", "`{}`", "[{}](https://example.com/on)"))
    lines[k] = lines[k][:m.start()] + wrap.format(m.group(0)) + lines[k][m.end():]
    return _join(lines)


def edit_style_off(r, text):
    us, lines = _units(text)
    cands = [(k, m) for u in us if u["kind"][0] in ("para", "item") for k in [u["map"][0]]
             for m in re.finditer(r"\*\*(\w+)\*\*|(?<!\*)\*(\w+)\*(?!\*)|~~(\w+)~~", lines[k])]
    if not cands:
        return None
    k, m = r.choice(cands)
    lines[k] = lines[k][:m.start()] + next(g for g in m.groups() if g) + lines[k][m.end():]
    return _join(lines)


def edit_code(r, text):
    us, lines = _units(text)
    u = _pick(r, us, "code")
    if u is None:
        return None
    a, b = u["map"][0] + 1, u["map"][1] - 1
    k = r.randrange(a, b) if b > a else a
    how = r.choice(("change", "add", "delete", "first"))
    if how == "change" and b > a:
        lines[k] = lines[k].replace("=", "= 10 +", 1)
    elif how == "add":
        lines.insert(k + 1 if b > a else a, "added = 7")
    elif how == "delete" and b - a > 1:
        del lines[k]
    elif how == "first" and b - a > 1:
        del lines[a]
    else:
        return None
    return _join(lines)


def _drop(lines, a, b):
    """Lines a to b taken out with one blank line beside them."""
    if b < len(lines) and lines[b] == "":
        b += 1
    elif a > 0 and lines[a - 1] == "":
        a -= 1
    return lines[:a] + lines[b:]


def edit_delete(r, text):
    us, lines = _units(text)
    u = _pick(r, us, "para", "heading", "code", "quote", "rule") or None
    items = [x for x in us if x["kind"][0] == "item"]
    if r.random() < 0.4 and items:
        x = r.choice(items)
        if any(y["map"][0] > x["map"][0] and y["map"][0] < x["map"][1] for y in items) or x["kind"][4] > 1:
            return None
        return _join(lines[:x["map"][0]] + lines[x["map"][1]:])
    if u is None or u is us[0] or u is us[-1]:
        return None
    return _join(_drop(lines, *u["map"]))


def _after(lines, k, new):
    return _join(lines[:k] + new + lines[k:])


def edit_new_para(r, text, after=("para",)):
    us, lines = _units(text)
    u = _pick(r, us, *after)
    if u is None or u["kind"][3] or u["kind"][4]:
        return None
    k = u["map"][1]
    if u["kind"][0] == "item":
        k = max(x["map"][1] for x in us if x["kind"][0] == "item" and x["map"][0] >= u["map"][0]
                and all(y["kind"][0] == "item" for y in us if u["map"][0] <= y["map"][0] <= x["map"][0]))
    return _after(lines, k, ["", words(r, styled=False) + " new."])


def edit_new_para_elsewhere(r, text):
    return edit_new_para(r, text, ("heading", "code", "row", "rule"))


def edit_new_first(r, text):
    return "New first paragraph.\n\n" + text


def edit_new_item(r, text):
    us, lines = _units(text)
    u = _pick(r, us, "item", depth=1)
    if u is None:
        return None
    src = lines[u["map"][0]]
    m = re.match(r"^([-*]|\d+\.) (\[[ x-]\] )?", src)
    if not m:
        return None
    lead = m.group(1) if not m.group(1)[0].isdigit() else "9."
    box = "" if not m.group(2) else f"[{r.choice(' x')}] "
    if any(x["map"][0] == u["map"][1] and x["kind"][4] > 1 for x in us):
        return None
    return _after(lines, u["map"][1], [f"{lead} {box}{words(r, styled=False)} new"])


def edit_new_heading(r, text):
    us, lines = _units(text)
    u = _pick(r, us, "para", "heading")
    if u is None or u["kind"][3]:
        return None
    return _after(lines, u["map"][1], ["", "#" * r.randint(1, 3) + " New heading " + r.choice(WORDS)])


def edit_kind(r, text):
    """A paragraph made a heading, a heading's level, a heading made a paragraph, a paragraph made an item, an item
    made a paragraph."""
    us, lines = _units(text)
    how = r.choice(("para heading", "level", "heading para", "para item", "item para"))
    if how in ("para heading", "para item"):
        u = _pick(r, us, "para")
        if u is None or u["kind"][3] or u["map"][1] - u["map"][0] > 1 or u is us[0] and how == "para item":
            return None
        k = u["map"][0]
        lines[k] = ("## " if how == "para heading" else r.choice(("- ", "- [ ] "))) + lines[k]
        return _join(lines)
    if how in ("level", "heading para"):
        u = _pick(r, us, "heading")
        if u is None:
            return None
        k = u["map"][0]
        lines[k] = ("#" + lines[k]) if how == "level" else lines[k].lstrip("#").strip()
        return _join(lines)
    u = _pick(r, us, "item", depth=1)
    if u is None:
        return None
    k = u["map"][0]
    rest = re.sub(r"^([-*]|\d+\.) (\[[ x-]\] )?", "", lines[k])
    return _join(lines[:k] + ["", rest.rstrip(), ""] + lines[k + 1:])


def edit_nested(r, text):
    us, lines = _units(text)
    u = _pick(r, us, "item", depth=1)
    if u is None or u["map"][0] == 0:
        return None
    k = u["map"][0]
    if not lines[k - 1].lstrip().startswith(("-", "*", "1", "2", "3")):
        return None
    lines[k] = "  " + lines[k]
    return _join(lines)


def edit_move(r, text):
    us, lines = _units(text)
    paras = [u for u in us if u["kind"][0] == "para" and not u["kind"][3] and u["map"][1] - u["map"][0] == 1]
    if len(paras) < 2:
        return None
    a, b = r.sample(paras, 2)
    line = lines[a["map"][0]]
    out = lines[:a["map"][0]] + lines[a["map"][1]:]
    out = _drop(lines, *a["map"])
    k = next(n for n, x in enumerate(out) if x == lines[b["map"][0]]) + 1
    return _join(out[:k] + ["", line] + out[k:])


def edit_tick(r, text):
    us, lines = _units(text)
    boxes = [u for u in us if u["kind"][0] == "item" and u["kind"][2]]
    if not boxes:
        return None
    u = r.choice(boxes)
    k = u["map"][0]
    state = u["kind"][2]
    to = r.choice([s for s in (" ", "x", "-") if {"open": " ", "ticked": "x", "resolved": "-"}[state] != s])
    lines[k] = re.sub(r"\[[ xX-]\]", f"[{to}]", lines[k], count=1)
    return _join(lines)


def edit_row(r, text):
    us, lines = _units(text)
    rows = [u for u in us if u["kind"][0] == "row"]
    if len(rows) < 2:
        return None
    u = r.choice(rows[1:])
    k = u["map"][1] - 1
    if r.random() < 0.5:
        return _join(lines[:k] + lines[k + 1:])
    cols = lines[k].count("|") - 1
    return _after(lines, k + 1, ["| " + " | ".join("new" for _ in range(cols)) + " |"])


def edit_new_block(r, text):
    us, lines = _units(text)
    u = _pick(r, us, "para")
    if u is None or u["kind"][3]:
        return None
    new = r.choice((["", "```", "fresh = 1", "```"], ["", "---"], ["", "> A new quote."]))
    return _after(lines, u["map"][1], new)


def edit_note_image(r, text):
    us, lines = _units(text)
    u = _pick(r, us, "para")
    if u is None or u["kind"][3]:
        return None
    k = u["map"][1] - 1
    if r.random() < 0.5:
        lines[k] = lines[k] + "[^9]"
        return _join(lines) + "\n[^9]: A new note.\n"
    lines[k] = lines[k] + " ![an image](https://example.com/i.png)"
    return _join(lines)


def edit_cluster(r, text):
    """A character of several UTF-16 units or code points made another that shares its first units."""
    found = [(a, b) for a, b in CLUSTERS if a in text]
    if not found:
        return None
    a, b = r.choice(found)
    k = r.choice([m.start() for m in re.finditer(re.escape(a), text)])
    return text[:k] + b + text[k + len(a):]


ROWS = {  # R6's rows, by the edit that makes one
    "words in a paragraph, heading, item or cell": edit_words,
    "a style or a link put on words": edit_style_on,
    "a style taken off words": edit_style_off,
    "a code block's lines": edit_code,
    "a unit deleted": edit_delete,
    "a new paragraph after a paragraph or an item": lambda r, t: edit_new_para(r, t, ("para", "item")),
    "a new paragraph after a heading, code, table or rule": edit_new_para_elsewhere,
    "a new paragraph first in the Doc": edit_new_first,
    "a new list item or box": edit_new_item,
    "a new heading": edit_new_heading,
    "a unit's kind changed": edit_kind,
    "an item nested": edit_nested,
    "a unit moved": edit_move,
    "a box ticked, unticked or resolved": edit_tick,
    "a table row added or deleted": edit_row,
    "a new code block, rule or quote": edit_new_block,
    "a new footnote or image": edit_note_image,
    "a character of several units changed": edit_cluster,
}


def doc_edit(r: random.Random, doc: D.Doc) -> list | None:
    """A word changed in the Doc as a person would: a delete and an insert at one paragraph of text. A word with no
    link and no character beside it linked: a link's words changed in the Doc are a stop of R5 where the file writes
    the link as an autolink, one of the carry's measured conflicts, which says nothing of the writer."""
    located, _ = doc.located()
    cands = []
    for at, p, items, k in located:
        text = "".join(a[0] for a in p.atoms)  # one character a UTF-16 unit: an offset is an index
        if not text.strip() or D.CODE_MARK in text or any(a[2] is not None for a in p.atoms):
            continue
        linked = [bool(D._style(a[1]).get("link")) for a in p.atoms]
        for m in re.finditer(r"[A-Za-z]{4,}", text):
            if not any(linked[max(m.start() - 1, 0):m.end() + 1]):
                cands.append((at, m))
    if not cands:
        return None
    at, m = r.choice(cands)
    return [{"deleteContentRange": {"range": {"startIndex": at + m.start(), "endIndex": at + m.end()}}},
            {"insertText": {"location": {"index": at + m.start()}, "text": "Edited"}}]


def edited_by(r: random.Random, text: str, rows: tuple) -> str | None:
    edited = text
    for name in rows:
        new = ROWS[name](r, edited)
        if new is None:
            return None
        edited = new if new.endswith("\n") else new + "\n"
    return None if edited == text else edited


def trial(module, r: random.Random, rows: tuple, folder: Folder, source: str = "generated") -> tuple[str, str, list]:
    """One file, one edit or more, synced on the model; what went wrong, if anything, is in the list. The file and
    its Doc are a recorded case's, its file and the `documents.get` and export Google's import gave (`recorded`), the
    case drawn again up to eight times for one the edits find a place in; or a file of the generator's and the Doc
    `Doc.parse` makes of it as Google's import would (`generated`), only of kinds `Proof` holds it to the record on."""
    names = " + ".join(rows)
    if source == "recorded":
        for _ in range(8):
            cid, text, get, export = r.choice(recorded_cases())
            edited = edited_by(r, text, rows)
            if edited is not None:
                break
        else:
            return names, "not applicable", []
        doc, snapshot = D.Doc.of(get, export), export
    else:
        made = a_file(r)
        if made is None:
            return "", "no file", []
        text, doc = made
        snapshot = doc.export()
        edited = edited_by(r, text, rows)
        if edited is None:
            return names, "not applicable", []
    drive = ModelDrive(doc)
    folder.put(edited, text, snapshot, footer=md2gdoc.split_footer(text, "doc-1")[1] is not None)
    faults = []
    try:
        code, out, err = folder.run(drive, "sync")
    except Exception as e:  # noqa: BLE001 - counted, never hidden
        return names, "crash", [f"{type(e).__name__}: {e}"]
    how = way(drive, 0, code)
    if code == 0 and how != "whole replace":
        if folder.md.read_bytes().decode("utf-8", "surrogatepass") != edited:
            faults.append("the file was written")
        wrong = left(snapshot, text, edited, drive.doc.export())
        if wrong:
            faults.append(wrong)
        before, calls = folder.files(), len(drive.calls)
        code2, out2, _ = folder.run(drive, "sync")
        if code2 != 0 or "in sync" not in out2 or folder.files() != before or \
                [c for c in drive.calls[calls:] if c in WRITES]:
            faults.append("a second sync was not quiet")
        reqs = doc_edit(r, drive.doc)
        if reqs is not None:
            doc_before = drive.doc.export()
            drive.doc.apply(reqs)
            code3, _, err3 = folder.run(drive, "sync")
            if code3 != 0 or "Edited" not in folder.md.read_text(encoding="utf-8"):
                faults.append(f"a Doc edit made next was not carried: exit {code3} {err3[:80]}")
            elif left(doc_before, edited, folder.md.read_text(encoding="utf-8"), drive.doc.export()):
                faults.append("after the Doc edit, " + left(doc_before, edited, folder.md.read_text(encoding="utf-8"),
                                                            drive.doc.export()))
            before, calls = folder.files(), len(drive.calls)
            code4, out4, _ = folder.run(drive, "sync")
            if code4 != 0 or "in sync" not in out4 or folder.files() != before:
                faults.append("the sync after the carried Doc edit was not quiet")
    elif code == 0:
        if "a whole replace of the Doc: " not in err:
            faults.append("a whole replace not announced")
    else:  # a file's change alone, on a Doc the model holds: no conflict, no refusal, no failed check is right
        faults.append(f"exit {code}: {err[:120]}")
    return names, how, faults


def fuzz(module, n: int, seed: int, pairs: bool = True, rows: tuple | None = None) -> tuple[dict, list]:
    """`n` trials: each row of R6 alone, and every third trial two rows at once, every ninth three; two trials of
    three on a recorded case's Doc, the third on a generated file. The table counts by (source, rows) the way each
    sync wrote. `rows` keeps the trials to those rows."""
    r = random.Random(seed)
    folder = Folder(module)
    table: dict = collections.defaultdict(collections.Counter)
    faults = []
    try:
        names = list(rows or ROWS)
        for k in range(n):
            many = 1 if not pairs or k % 3 else 3 if k % 9 == 0 else 2
            rows = (names[k % len(names)],) if many == 1 else tuple(r.sample(names, many))
            source = "generated" if k % 3 == 2 else "recorded"
            name, how, bad = trial(module, random.Random(r.random()), rows, folder, source)
            if how in ("no file", "not applicable"):
                continue
            table[(source, name)][how] += 1
            if bad:
                faults.append((k, name, how, bad))
    finally:
        folder.close()
    return table, faults


class Fuzz(unittest.TestCase):
    """The seeded fuzz. Its totals by the way each sync wrote are held, so that a change of the writer that moves a
    row from one way to another shows; with MD2GDOC_WRITER_TABLE set it prints the table by row. Every whole replace
    is a hole of PD-005 or a part not built, each named in WHOLE in md2gdoc.py: they are the measure of what is
    left. A trial whose edit finds no place in its file is not counted."""

    N = 7000 if EVERYTHING else 700
    # By the Doc a sync starts from: a recorded case's (its file, Google's import of it), or a generated file's
    # (`Doc.parse`). Before this repair, every Doc was parse's, which then lacked Google's empty paragraphs between
    # blocks: 167 by requests, 2 literal, 245 whole replace, 3 nothing written (ALL: 1,614, 64, 2,571, 27). The
    # fourth repair (item 2: an insert's characters by class) moved most generated syncs that put in words to the
    # whole replace, since the generator's words hold an emoji, a combining mark, a joiner or a letter beyond ASCII,
    # which no recorded insert holds: before it 59 generated and 94 recorded by requests, 57 and 210 whole replace
    # (ALL: 568 and 904, 707 and 2,062).
    WAYS = {"generated literal": 1, "generated nothing written": 1, "generated requests": 13,
            "generated whole replace": 104, "recorded literal": 2, "recorded requests": 88,
            "recorded whole replace": 216}
    # The eleventh repair moved trials 4312, 5338 and 6490 from a false exit 3 to requests; one recorded trial had
    # moved from requests to the whole replace in a pass after these totals were last run, the exit 3 hiding it
    WAYS_ALL = {"generated literal": 3, "generated nothing written": 25, "generated requests": 73,
                "generated whole replace": 1217, "recorded literal": 25, "recorded requests": 842,
                "recorded whole replace": 2125}

    def test_the_fuzz(self):
        table, faults = fuzz(md2gdoc, self.N, 66)
        self.assertEqual(faults[:5], [])
        ways = collections.Counter()
        for (source, _), row in table.items():
            ways.update({f"{source} {how}": n for how, n in row.items()})
        print_table(table)
        self.assertEqual(dict(ways), self.WAYS_ALL if EVERYTHING else self.WAYS)

    # A unit's kind changed beside a list is about one trial in a hundred of its row's to go wrong: the default run's
    # 700 trials reached none of the three false exit 3 the every-case run found (the eleventh repair), so the row
    # runs on its own as well, one trial of three on a generated file, seeded apart from the run above
    KIND_N = 800

    def test_a_unit_s_kind_changed(self):
        table, faults = fuzz(md2gdoc, self.KIND_N, 11, pairs=False, rows=("a unit's kind changed",))
        self.assertEqual(faults[:5], [])
        self.assertGreater(sum(row["requests"] for row in table.values()), self.KIND_N // 10)


def print_table(table: dict) -> None:
    if os.environ.get("MD2GDOC_WRITER_TABLE"):
        ways = ("requests", "literal", "whole replace", "nothing written", "exit 2", "exit 3", "crash")
        print("\n" + " | ".join(["source", "row"] + list(ways)))
        for key in sorted(table):
            print(" | ".join(list(key) + [str(table[key].get(w, 0)) for w in ways]))


# ---- R6's rules one at a time, each a function of the module so that a plant can be run through it

PARAS = "Alpha para one.\n\nBeta para two.\n\nGamma para three.\n"


class OtherWriterDrive(ModelDrive):
    """Another writer edits the Doc right before each of the first `times` batches: the batch then carries a revision
    the Doc no longer has, and is refused (pilot 8)."""

    def __init__(self, doc, times: int):
        super().__init__(doc)
        self.times = times

    def batch_update(self, doc_id, requests, revision_id=None):
        if self.times:
            self.times -= 1
            located, _ = self.doc.located()
            start = next(a for a, p, _, _ in located if p.text.startswith(("Gamma", "Delta")))
            self.doc.apply([{"deleteContentRange": {"range": {"startIndex": start, "endIndex": start + 5}}},
                            {"insertText": {"location": {"index": start}, "text": "Delta"}}])
        return super().batch_update(doc_id, requests, revision_id)


def rule_retry(m) -> list[str]:
    """PD-005, R1, the retry rule: a batch refused as stale begins the sync again, which carries the other writer's
    change and writes the file's; three times at most, then exit 3 with nothing of the push written."""
    bad = []
    for times, want in ((1, 0), (2, 0), (4, 3)):
        f = Folder(m)
        try:
            doc = D.Doc.parse(PARAS)
            drive = OtherWriterDrive(doc, times)
            f.put(PARAS.replace("Alpha", "Omega"), PARAS, doc.export())
            code, out, err = f.run(drive, "sync")
            text = f.md.read_text(encoding="utf-8")
            if code != want:
                bad.append(f"{times} refusals: exit {code}, not {want}: {err[:100]}")
            elif want == 0 and not ("Omega" in text and "Delta" in text and
                                    holds(drive.doc.export()) == holds(text)):
                bad.append(f"{times} refusals: the two changes not both in the file and the Doc")
            elif want == 3 and "Omega" in drive.doc.export():
                bad.append("the push written after the last refusal")
        finally:
            f.close()
    return bad


class WrongDrive(ModelDrive):
    """Google applies the batch and changes words the batch did not touch, as one revision: what the closing check
    is for."""

    def batch_update(self, doc_id, requests, revision_id=None):
        reply = super().batch_update(doc_id, requests, revision_id)
        located, _ = self.doc.located()
        for at, p, items, k in located:
            if p.text.startswith("Gamma"):
                p.atoms = [(u.upper(), s, o) for u, s, o in p.atoms]
        return reply


def rule_closing_check(m) -> list[str]:
    """After the write the Doc must read as the file on every unit: else exit 3, the unit named, the state as it
    was."""
    f = Folder(m)
    try:
        doc = D.Doc.parse(PARAS)
        drive = WrongDrive(doc)
        f.put(PARAS.replace("Alpha", "Omega"), PARAS, doc.export())
        before = md2gdoc.state_path(f.md).read_bytes()
        code, out, err = f.run(drive, "sync")
        bad = []
        if code != md2gdoc.EXIT_MOVED or "GAMMA" not in err:
            bad.append(f"a Doc that does not read as the file after the write: exit {code} {err[:80]}")
        if md2gdoc.state_path(f.md).read_bytes() != before:
            bad.append("the state moved after a failed check")
        return bad
    finally:
        f.close()


class Watching(ModelDrive):
    """Keeps what stderr held when the whole replace was sent."""

    def update(self, doc_id, markdown):
        self.said = sys.stderr.getvalue()
        return super().update(doc_id, markdown)


def rule_announcement(m) -> list[str]:
    """Each whole replace but a run given --replace is said, with its reason, before it is sent; under `edits_only`
    it is exit 3, nothing written; a run given --replace sends the file as written and says nothing first."""
    bad = []
    for argv, edits_only, said, code_wanted in ((("sync",), False, True, 0), (("sync",), True, False, 3),
                                                (("sync", "--replace"), True, False, 0), (("push",), False, True, 0)):
        f = Folder(m)
        try:
            doc = D.Doc.parse(PARAS)
            drive = Watching(doc)
            edited = "A new first paragraph.\n\n" + PARAS
            f.put(edited, PARAS, doc.export(), **({"edits_only": True} if edits_only else {}))
            code, out, err = f.run(drive, *argv)
            if code != code_wanted:
                bad.append(f"{argv} edits_only={edits_only}: exit {code}, not {code_wanted}")
            elif code == 0 and ("a whole replace of the Doc: hole W2" in getattr(drive, "said", "")) != said:
                bad.append(f"{argv}: announced before the write is {not said}")
            elif code == 0 and drive.sent != edited:
                bad.append(f"{argv}: the whole replace did not send the file as written")
            elif code == 3 and "update" in drive.calls:
                bad.append("a whole replace sent under edits_only")
        finally:
            f.close()
    return bad


class Refusing(ModelDrive):
    def batch_update(self, doc_id, requests, revision_id=None):
        self.calls.append("batch_update")
        raise HttpError(400, "Invalid requests[0].insertText: The insertion index must be inside the bounds")


class NoDocsApi(ModelDrive):
    def get_doc(self, doc_id, comments=False):
        raise HttpError(403, "accessNotConfigured: Google Docs API has not been used in project")


def rule_refusals(m) -> list[str]:
    """A batch refused for another reason than a stale revision is exit 3 naming its first request, the state as it
    was; a state of rules 2 with the Docs API off is exit 1 naming the API."""
    bad = []
    for drive_class, want, says in ((Refusing, 3, "insertText"), (NoDocsApi, 1, "Docs API")):
        f = Folder(m)
        try:
            doc = D.Doc.parse(PARAS)
            drive = drive_class(doc)
            f.put(PARAS.replace("Alpha", "Omega"), PARAS, doc.export())
            before = md2gdoc.state_path(f.md).read_bytes()
            code, out, err = f.run(drive, "sync")
            if code != want or says not in err + out:
                bad.append(f"{drive_class.__name__}: exit {code} {err[:100]}")
            if md2gdoc.state_path(f.md).read_bytes() != before:
                bad.append(f"{drive_class.__name__}: the state moved")
        finally:
            f.close()
    return bad


def rule_dry_run(m) -> list[str]:
    """A dry run plans and says how it would write, and writes nothing."""
    f = Folder(m)
    try:
        doc = D.Doc.parse(PARAS)
        drive = ModelDrive(doc)
        f.put(PARAS.replace("Alpha", "Omega"), PARAS, doc.export())
        before = f.files()
        code, out, err = f.run(drive, "sync", "--dry-run", "--json")
        got = json.loads(out)
        bad = []
        if (code, got.get("write"), got.get("requests")) != (0, "edits", 2) or f.files() != before or \
                [c for c in drive.calls if c in WRITES]:
            bad.append(f"a dry run: {code} {got.get('write')} {got.get('requests')}")
        return bad
    finally:
        f.close()


def rule_inherited(m) -> list[str]:
    """New words beside a style they must not take (R6, "Styles of new words"; EM-001 raw D01): the whole replace,
    announced, never a word written bold that the file has plain."""
    bad = []
    text = "Alpha **bold** tail.\n\nBeta para.\n"
    for edited in ("Alpha **bold** NEW tail.\n\nBeta para.\n", "Alpha **bold**ly tail.\n\nBeta para.\n",
                   "Alpha NEW tail.\n\nBeta para.\n"):
        f = Folder(m)
        try:
            doc = D.Doc.parse(text)
            drive = ModelDrive(doc)
            f.put(edited, text, doc.export())
            code, out, err = f.run(drive, "sync")
            if code != 0:
                bad.append(f"{edited!r}: exit {code} {err[:100]}")
            elif drive.known and holds(drive.doc.export()) != holds(edited):
                bad.append(f"{edited!r}: the Doc does not read as the file")
        finally:
            f.close()
    return bad


def rule_emptied(m) -> list[str]:
    """The one whole stop (R5): a Doc emptied of words is exit 3, naming `pull --force` and `sync --replace`; a sync
    given --replace then sends the file as written, said by nothing first, and the next sync is quiet."""
    f = Folder(m)
    try:
        doc = D.Doc.parse(PARAS)
        drive = ModelDrive(doc)
        f.put(PARAS, PARAS, doc.export())
        located, end = drive.doc.located()
        drive.doc.apply([{"deleteContentRange": {"range": {"startIndex": 1, "endIndex": end - 1}}}])
        bad = []
        code, out, err = f.run(drive, "sync")
        if code != 3 or "sync --replace" not in err or [c for c in drive.calls if c in WRITES]:
            bad.append(f"an emptied Doc: exit {code} {err[:100]}")
        code, out, err = f.run(drive, "sync", "--replace")
        if code != 0 or drive.sent != PARAS or "a whole replace of the Doc" in err:
            bad.append(f"sync --replace on an emptied Doc: exit {code} {err[:100]}")
        if f.state()["local"] != PARAS:
            bad.append("sync --replace: the state does not hold the file")
        return bad
    finally:
        f.close()


def synced(m, before: str, after: str, *argv, drive_class=None, **state) -> tuple:
    """`before` the file and the Doc (parse's), `after` the file edited, then `sync` (or `argv`): (exit, the way it
    wrote, stderr, the drive, the folder's file after)."""
    f = Folder(m)
    try:
        doc = D.Doc.parse(before)
        assert doc is not None, before
        drive = (drive_class or ModelDrive)(doc)
        f.put(after, before, doc.export(), **state)
        code, out, err = f.run(drive, *(argv or ("sync",)))
        return code, way(drive, 0, code), err, drive, f.md.read_bytes().decode("utf-8", "surrogatepass")
    finally:
        f.close()


def rule_new_box(m) -> list[str]:
    """A new task list after the last paragraph: `insertText` of two newlines and its words, then
    `createParagraphBullets` with `BULLET_CHECKBOX` (pilot 14, on a paragraph): an open box by requests."""
    after = PARAS + "\n- [ ] Delta task four\n"
    code, how, err, drive, _ = synced(m, PARAS, after)
    if (code, how) != (0, "requests") or holds(drive.doc.export()) != holds(after):
        return [f"a new box after the last paragraph: exit {code}, {how}: {err[:100]}"]
    return []


# A character of several UTF-16 units or code points changed, each written out by hand: (what, the old character's
# code points, the new one's, the range the delete must take in UTF-16 units from the old character's first unit,
# the code points the insert must put there). No value here is computed by md2gdoc: a change cut inside a character
# shows as another range, whichever function cut it.
CLUSTER_CASES = (
    ("a high surrogate differs, the low one the same: U+1F600 is D83D DE00, U+1FA00 is D83E DE00",
     (0x1F600,), (0x1FA00,), (0, 2), (0x1FA00,)),
    ("a low surrogate differs, the high one the same: U+1F601 is D83D DE01",
     (0x1F600,), (0x1F601,), (0, 2), (0x1F601,)),
    ("a family joined by U+200D, its last member changed: eight units, the last two differ",
     (0x1F468, 0x200D, 0x1F469, 0x200D, 0x1F467), (0x1F468, 0x200D, 0x1F469, 0x200D, 0x1F466), (0, 8),
     (0x1F468, 0x200D, 0x1F469, 0x200D, 0x1F466)),
    ("a family joined by U+200D, its first member changed: the units after it the same",
     (0x1F468, 0x200D, 0x1F469, 0x200D, 0x1F467), (0x1F469, 0x200D, 0x1F469, 0x200D, 0x1F467), (0, 8),
     (0x1F469, 0x200D, 0x1F469, 0x200D, 0x1F467)),
    ("a flag made another sharing its first indicator: FR made FI",
     (0x1F1EB, 0x1F1F7), (0x1F1EB, 0x1F1EE), (0, 4), (0x1F1EB, 0x1F1EE)),
    ("a flag made another sharing its second indicator: CA made UA",
     (0x1F1E8, 0x1F1E6), (0x1F1FA, 0x1F1E6), (0, 4), (0x1F1FA, 0x1F1E6)),
    ("three flags in a row, the middle one changed: FR DE IT made FR DK IT",
     (0x1F1EB, 0x1F1F7, 0x1F1E9, 0x1F1EA, 0x1F1EE, 0x1F1F9), (0x1F1EB, 0x1F1F7, 0x1F1E9, 0x1F1F0, 0x1F1EE, 0x1F1F9),
     (4, 8), (0x1F1E9, 0x1F1F0)),
    ("a base letter kept, its combining mark changed: U+0301 made U+0300",
     (0x65, 0x301), (0x65, 0x300), (0, 2), (0x65, 0x300)),
    ("a variation selector added: U+2764 made U+2764 U+FE0F",
     (0x2764,), (0x2764, 0xFE0F), (0, 1), (0x2764, 0xFE0F)),
)
# Where the character stands: first, inside and last in its line; in a paragraph, a list item, a table cell and a
# code block's line, each file in the form Google's export writes it
CLUSTER_PLACES = ("{} after", "before {} after", "before {}")
CLUSTER_UNITS = {"a paragraph": "Alpha para.\n\n{}\n\nEnd para.\n",
                 "a list item": "Alpha para.\n\n- {}  \n- Other item\n\nEnd para.\n",
                 "a table cell": "Alpha para.\n\n| a | b |\n| :---- | :---- |\n| {} | d |\n\nEnd para.\n",
                 "a code line": "Alpha para.\n\n```\n{}\nz = 1\n```\n\nEnd para.\n"}


def _chars(points) -> str:
    return "".join(chr(c) for c in points)


def rule_clusters(m) -> list[str]:
    """A change never cuts a character of several UTF-16 units or code points (CLUSTER_CASES, at every place of
    CLUSTER_PLACES in every unit of CLUSTER_UNITS): the requests planned are exactly the delete of the range written
    out by hand and the insert of its code points, so a surrogate pair is never cut (Google refuses it) and the words
    written are whole characters; and synced, the Doc reads as the file wherever the sync wrote by requests, and a
    whole replace is announced."""
    bad = []
    for what, old, new, (a, b), put in CLUSTER_CASES:
        for name, unit in CLUSTER_UNITS.items():
            for place in CLUSTER_PLACES:
                before, after = unit.format(place.format(_chars(old))), unit.format(place.format(_chars(new)))
                doc = D.Doc.parse(before)
                at, p = next((x, q) for x, q, _, _ in doc.located()[0] if _chars(old) in q.text)
                start = at + len(D.units16(p.text[:p.text.index(_chars(old))]))
                want = [{"deleteContentRange": {"range": {"startIndex": start + a, "endIndex": start + b}}},
                        {"insertText": {"location": {"index": start + a}, "text": _chars(put)}}]
                try:
                    got = m.plan_b(doc.get(), doc.export(), before, after, {}).requests()
                except m.Whole as w:
                    got = f"a whole replace: {w}"
                if got != want:
                    bad.append(f"{what}, {place!r} in {name}: planned {got}")
                    continue
                code, how, err, drive, _ = synced(m, before, after)
                if code != 0 or how == "requests" and holds(drive.doc.export()) != holds(after) or \
                        how == "whole replace" and "a whole replace of the Doc: " not in err:
                    bad.append(f"{what}, {place!r} in {name}: exit {code}, {how}: {err[:100]}")
    return bad


def rule_untick(m) -> list[str]:
    """A real tick unticked in the file: R6 writes it by the bullet taken off and made again, which the model is not
    proven on (pilot 12: Google kept the item in its list once and gave it a list of its own twice): the announced
    whole replace until a live run measures it; a nested one is hole W3's."""
    bad = []
    for before, says in (("Alpha para.\n\n- [x] Ticked one  \n- [ ] Open two\n\nEnd para.\n",
                          "an untick of a real tick"),
                         ("Alpha para.\n\n- [ ] Top one  \n  - [x] Nested two\n\nEnd para.\n", "hole W3")):
        after = before.replace("[x]", "[ ]")
        code, how, err, drive, _ = synced(m, before, after)
        if (code, how) != (0, "whole replace") or says not in err:
            bad.append(f"an untick ({says}): exit {code}, {how}: {err[:120]}")
    return bad


def rule_new_lists(m) -> list[str]:
    """Every new bullet list goes by the announced whole replace, none of its ways measured: a list of `-` items,
    createParagraphBullets giving `*` (`_bulleted`); one `*` item, createParagraphBullets with an empty paragraph
    before it being in no recorded case; a `*` list of two items or more, the shape of its one insert (`\\n\\nw+`)
    being in none either. A new box list goes by requests (pilot 14). Each a hole the live run measures (b2-live.txt,
    D5)."""
    bad = []
    for after, want, says in ((PARAS + "\n- Delta item four\n", "whole replace", "a new list of `-` items"),
                              (PARAS + "\n* Delta item four\n", "whole replace",
                               "createParagraphBullets BULLET_DISC_CIRCLE_SQUARE on a para paragraph, text, between "
                               "empty"),
                              (PARAS + "\n* Delta item four  \n* Epsilon item five\n", "whole replace",
                               "insertText \\n\\nw+"),
                              (PARAS + "\n- [ ] Delta task four\n", "requests", "")):
        code, how, err, drive, _ = synced(m, PARAS, after)
        if (code, how) != (0, want) or says not in err or \
                want == "requests" and holds(drive.doc.export()) != holds(after):
            bad.append(f"{after[len(PARAS):]!r}: exit {code}, {how}: {err[:120]}")
    return bad


def rule_front_matter(m) -> list[str]:
    """Front matter, which Google's import reads as markdown (FM-001 raw: `---`, then a heading of its lines), is
    held by the Doc: a change of it goes by the announced whole replace. On the recorded Doc of FM-001's import, each
    of FM-001's recorded file edits synced, the Doc made by the whole replace as Google's import makes it
    (`ImportingDrive`, `Doc.parse` held to FM-001's import): the Doc then reads as the file read as Google reads it,
    with no word that it reads otherwise; a second sync writes nothing; a word changed in a paragraph of the Doc is
    carried into the file with no conflict; and the sync after that is quiet."""
    import test_roundtrip as T
    c = T.RECORDS["FM-001"]
    imp = c["raw"]["observed"]["import"]
    text = D.text_of(c["input"])
    def google(src):
        return [m.reading(u) for u in m.units("\n".join(src) + "\n", front_matter=False)[0]]

    front = google(m.units(text)[0][0]["src"])
    bad, fronts = [], 0
    for eid, e in sorted(c["tool"]["observed"]["file_edits"].items()):
        edited = D.text_of(e.get("file_before_sync") or "")
        if not edited or "Para after the block." not in edited:
            continue
        f = Folder(m)
        try:
            drive = ImportingDrive(D.Doc.of(D.get_of(imp["documents.get"]), D.text_of(imp["export"])))
            f.put(edited, text, D.text_of(imp["export"]))
            code, out, err = f.run(drive, "sync")
            how = way(drive, 0, code)
            first = m.units(edited)[0][0]  # the front matter, read as the markdown it is to Google's import
            changed = first["kind"] != ("front",) or google(first["src"]) != front
            fronts += changed and first["kind"] == ("front",)
            if code != 0 or changed and (how != "whole replace" or "a whole replace of the Doc" not in err or
                                         first["kind"] == ("front",) and "the front matter" not in err):
                bad.append(f"{eid}: exit {code}, {how}: {err[:100]}")
                continue
            if how == "whole replace" and "reads otherwise" in err or \
                    holds(drive.doc.export()) != holds(edited, front_matter=False):
                bad.append(f"{eid}: the Doc does not read as the file after the write")
            files, calls = f.files(), len(drive.calls)
            code, out, err = f.run(drive, "sync")
            if code != 0 or "in sync" not in out or f.files() != files or \
                    [x for x in drive.calls[calls:] if x in WRITES]:
                bad.append(f"{eid}: a second sync was not quiet: {code} {out[:60]} {err[:60]}")
            at = next(a + len(D.units16(p.text[:p.text.index("Para after")]))
                      for a, p, _, _ in drive.doc.located()[0] if "Para after" in p.text)
            drive.doc.apply([{"deleteContentRange": {"range": {"startIndex": at, "endIndex": at + 4}}},
                             {"insertText": {"location": {"index": at}, "text": "Edited"}}])
            code, out, err = f.run(drive, "sync")
            if code != 0 or "Edited after the block." not in f.md.read_text(encoding="utf-8"):
                bad.append(f"{eid}: a Doc edit made next was not carried: exit {code} {err[:100]}")
            code, out, err = f.run(drive, "sync")
            if "in sync" not in out:
                bad.append(f"{eid}: the sync after the carried Doc edit was not quiet: {out[:60]}")
        finally:
            f.close()
    return bad if fronts == 6 else bad + [f"{fronts} edits of the front matter's reading, of FM-001's 6"]


def _commented(drive):
    """Four open comments as a Doc's readers leave them: two on words a whole replace keeps, one by Ann with Bob's
    reply and one by the profile's own user; one on words the file changed; one on no words."""
    drive.comment("Beta", "why beta?", author="Ann", replies=[("Bob", "because")])
    drive.comment("Gamma", "a note of mine", author="token user")
    drive.comment("Alpha", "why alpha?", author="Ann")
    drive.comment(None, "on the whole Doc", author="Cy")


def rule_comments(m) -> list[str]:
    """The comments over every whole replace of a state of rules 2 (sync and push, each announced and each given
    --replace) and over R9's take-over (TAKE_OVER on): each comment on words the Doc still holds written again at
    them by the profile's user, its replies after it, the old one deleted where Google lets it (Ann's is not: it
    stays, with no anchor); a comment on words the file changed, or on none, stays in the list with no anchor; the
    announcement says the comments are carried, and the line after the write says how many were and were not, with
    the words of each one not placed, as release A's `_write` says it."""
    bad = []
    edited = "A new first paragraph.\n\n" + PARAS.replace("Alpha", "Omega")  # hole W2, and Alpha's words gone
    for argv in (("sync",), ("sync", "--replace"), ("push",), ("push", "--replace"), ("take-over",)):
        f = Folder(m)
        on = mock.patch.object(m, "TAKE_OVER", argv == ("take-over",))
        on.start()
        try:
            drive = ImportingDrive(D.Doc.parse(PARAS))
            if argv == ("take-over",):
                f.md.write_text(PARAS, encoding="utf-8")
                code, out, err = f.run(drive, "init", "--no-footer")
                _commented(drive)
                code, out, err = f.run(drive, "sync")
                carried, unplaced = 3, ["on the whole Doc"]
            else:
                _commented(drive)
                f.put(edited, PARAS, drive.doc.export())
                code, out, err = f.run(drive, *argv)
                carried, unplaced = 2, ["Alpha", "on the whole Doc"]
            said = out + err
            new = [(c["anchored"], c["author"], c["content"], c["replies"]) for c in drive.comments if c["anchored"]]
            want = [("Beta", "token user", "why beta?\n\n(carried over a sync; by Ann)",
                     [("token user", "because\n\n(carried over a sync; by Bob)")]),
                    ("Gamma", "token user", "a note of mine\n\n(carried over a sync; by token user)", [])]
            if argv == ("take-over",):
                want.insert(0, ("Alpha", "token user", "why alpha?\n\n(carried over a sync; by Ann)", []))
            left = sorted((c["author"], c["content"]) for c in drive.comments if not c["anchored"])
            if code != 0 or "update" not in drive.calls or sorted(new) != sorted(want) or \
                    left != [("Ann", "why alpha?"), ("Ann", "why beta?"), ("Cy", "on the whole Doc")]:
                bad.append(f"{argv}: exit {code}, the comments after: {new} and {left}: {said[:150]}")
                continue
            if argv[-1] != "--replace" and "its 4 open comments are written again where their words still stand" \
                    not in err:
                bad.append(f"{argv}: the announcement does not say the comments are carried: {err[:150]}")
            if f"{carried} comments carried, {len(unplaced)} not placed (on words the Doc no longer holds, or on " \
                    f"none)" not in said or \
                    f"{len(unplaced)} comments could not be carried; they stay in the Doc's comment list without an " \
                    f"anchor: {'; '.join(repr(t) for t in unplaced)}" not in said:
                bad.append(f"{argv}: the line after the write does not say what became of the comments: {said[:200]}")
        finally:
            on.stop()
            f.close()
    return bad


def rule_link_beside(m) -> list[str]:
    """A link put on words one space from another link, or a link's address changed: Google gave the other link's
    words the new address (LK-001 raw D27), where the model does not; the announced whole replace (a changed
    address is also a link taken off, hole W11)."""
    bad = []
    for before, after in (("A line with [alpha link](https://example.com/one) in it.\n",
                           "A line with [alpha link](https://example.com/two) in it.\n"),
                          ("A line with alpha [link](https://example.com/one) in it.\n",
                           "A line with [alpha](https://example.com/two) [link](https://example.com/one) in it.\n")):
        code, how, err, drive, _ = synced(m, "Para one.\n\n" + before, "Para one.\n\n" + after)
        if (code, how) != (0, "whole replace") or not ("LK-001 raw D27" in err or "hole W11" in err and
                                                       "[alpha link]" in before):  # changed: a link taken off
            bad.append(f"{after!r}: exit {code}, {how}: {err[:120]}")
    return bad


HELD = (  # (the file before, after, whether the Doc holds the change: the raw layer's export of the two forms)
    ("```py\nx = 1\n```\n", "```js\nx = 1\n```\n", True),  # CB-001 raw: "```py"; the record: `js` is "```js"
    ("```python\nx = 1\n```\n", "```perl\nx = 1\n```\n", True),  # no case holds `perl`: not known
    ("```python\nx = 1\n```\n", "```py\nx = 1\n```\n", False),  # CB-001 raw and the record: both "```py"
    ("```python\nx = 1\n```\n", "```Python\nx = 1\n```\n", False),
    ("```text\nx = 1\n```\n", "```ruby\nx = 1\n```\n", False),  # the record: both give no language
    ("```foolang\nx = 1\n```\n", "```barlang\nx = 1\n```\n", True),  # neither in the record: not known
    ("```\nx = 1\n```\n", "```foolang\nx = 1\n```\n", True),  # none to one the record does not hold
    ("A ![alt](https://example.com/a.png) here.\n", "A ![alt](https://example.com/b.png) here.\n", True),  # IM-001
    ("5. Alpha\n6. Beta\n", "1. Alpha\n2. Beta\n", True),  # LI-007 raw: "5."
    ("1. Alpha\n2. Beta\n", "1) Alpha\n2) Beta\n", True),  # LI-006 raw: "1)"
    ("- Alpha\n- Beta\n", "* Alpha\n* Beta\n", True),  # LI-004 raw `*`, LI-001 raw `-`
    ("- Alpha\n- Beta\n", "- Alpha\n\n- Beta\n", True),  # LI-008 raw: an empty line in the list
    ("| a | b |\n| :- | :- |\n| c | d |\n", "| a | b |\n| :-: | -: |\n| c | d |\n", True),  # TB-002 raw
    ("| a | b |\n| --- | --- |\n| c | d |\n", "| a | b |\n| :-- | :-- |\n| c | d |\n", False),  # CB-346 raw
    ("A nb\u00a0sp here.\n", "A nb sp here.\n", True),  # TX-005 raw: U+00A0 kept
    ("A word <!-- a note --> and more.\n", "A word and more.\n", True),  # HT-004 raw: "word  and", two spaces
    ("---\ntitle: Alpha\n---\n\nPara.\n", "---\ntitle: Beta\n---\n\nPara.\n", True),  # FM-001 raw: a heading
    ("---\ntitle: Alpha one\n---\n\nPara.\n", "---\ntitle: Alpha\n one\n---\n\nPara.\n", False),  # its lines one
    ("A [link](https://example.com \"one\") here.\n", "A [link](https://example.com \"two\") here.\n", False),  # EN-006
    ("A *word* here.\n", "A _word_ here.\n", False),  # EM-002 raw: `_beta italic_` is `*beta italic*`
    ("A \\# here.\n", "A # here.\n", False),  # EN-002 raw `\\#` and EN-004 raw `a#b` both exported `\\#`
    ("A &amp; here.\n", "A & here.\n", False),  # EN-001 raw: `&amp;` is `&`
    ("- [x] Alpha\n", "- [X] Alpha\n", False),  # TL-003 raw: `[x]`
    ("Alpha\n=====\n", "# Alpha\n", False),  # TX-565 raw: a heading underlined by `=` is `#`
    ("A line one\nand two.\n", "A line one and two.\n", False),  # PA-001 raw: one line
)


def rule_held(m) -> list[str]:
    """A file change the reading does not see is "nothing to push" only where the Doc could not show it: each the
    record's raw layer shows Google's export of the two forms differing on is written, by the whole replace where no
    request writes it, announced as such; the others write nothing. End to end for a code block's language."""
    bad = []
    for before, after, holds in HELD:
        try:
            m.plan_b({}, "", before, after, {})
            got = False
        except m.Whole as w:
            got = w.key == "held"
        if got != holds:
            bad.append(f"{before!r} to {after!r}: {'written' if got else 'nothing'}")
    before = "Alpha para.\n\n```py\nx = 1\n```\n\nEnd para.\n"
    code, how, err, drive, _ = synced(m, before, before.replace("py", "js"))
    if (code, how) != (0, "whole replace") or "a code block's language" not in err:
        bad.append(f"a code block's language: exit {code}, {how}: {err[:100]}")
    # A new item the insert would make an item of the list before it with none of the file's blank line or bullet
    before = "Alpha para.\n\n- One item  \n- Two item\n\nEnd para.\n"
    for put, says in (("+ Three item", "a list's bullet or number"), ("\n- Three item", "a blank line between")):
        code, how, err, drive, _ = synced(m, before, before.replace("Two item\n", f"Two item\n{put}\n"))
        if (code, how) != (0, "whole replace") or says not in err:
            bad.append(f"a new item {put!r}: exit {code}, {how}: {err[:100]}")
    return bad


# White space and the characters the reading folds, drops or keeps, each decided by the raw layer (PT-066 step 3,
# release B part 2a, the second repair, item 2): (what, the line before, after, the way, the evidence). `held`: the
# Doc holds it and no request writes it, so the announced whole replace; `unproven`: a character no case shows
# Google keeping, the announced whole replace (b2-live.txt names each to measure); `nothing`: the Doc cannot show
# it; `requests`: in the reading, written by requests; `model`: in the reading, but of a class of character no
# recorded insert holds, the announced whole replace (md2gdoc.py `_insert_classes`).
TAB, NBSP = "\t", "\u00a0"
WHITE = (
    ("a tab made a space", f"Mid{TAB}word.", "Mid word.", "held", "TX-002 raw: a tab in a line kept"),
    ("a space made a tab", "Mid word.", f"Mid{TAB}word.", "held", "TX-002 raw"),
    ("a space made two", "Mid word.", "Mid  word.", "held", "HT-004 raw: kept"),
    ("a space made a non-breaking one", "Mid word.", f"Mid{NBSP}word.", "held", "TX-005, EN-001 raw: kept"),
    ("a space made a vertical tab", "Mid word.", "Mid\x0bword.", "held", "LE-589 raw: a line break"),
    ("a space made a form feed", "Mid word.", "Mid\x0cword.", "held", "no case in a line: b2-live.txt"),
    ("a space made U+0085", "Mid word.", "Mid\x85word.", "held", "no case in a line: b2-live.txt"),
    ("a space made U+2028", "Mid word.", "Mid\u2028word.", "held", "no case in a line: b2-live.txt"),
    ("a space made U+2029", "Mid word.", "Mid\u2029word.", "held", "no case in a line: b2-live.txt"),
    ("a space made U+2003", "Mid word.", "Mid\u2003word.", "held", "no case in a line: b2-live.txt"),
    ("a space made U+202F", "Mid word.", "Mid\u202fword.", "held", "no case in a line: b2-live.txt"),
    ("a space made U+3000", "Mid word.", "Mid\u3000word.", "held", "no case in a line: b2-live.txt"),
    ("spaces at a paragraph's end", "Mid word.", "Mid word.   ", "nothing", "PA-009, TX-537 raw: dropped"),
    ("a paragraph's next line indented", "Mid\nword.", "Mid\n   word.", "nothing", "PA-004 raw: one line"),
    ("a space made a soft break", "Mid word.", "Mid\nword.", "nothing", "PA-001 raw: one line"),
    ("a space put before a soft break", "Mid\nword.", "Mid \nword.", "nothing", "PA-001, PA-009 raw"),
    ("U+0000 made U+FFFD", "Mid\x00word.", "Mid\ufffdword.", "nothing",
     "TX-008 raw: the import ends the Doc at U+0000, which markdown reads as U+FFFD"),
    # Kept by Google's import, but in no recorded insert (the fourth repair, item 2): `model` until b2-live.txt D1
    ("a zero-width space put in", "Mid word.", "Mid zw\u200bsp word.", "model", "TX-005 raw: kept"),
    ("a joiner put in", "Mid word.", "Mid zw\u200dj word.", "model", "TX-005 raw: kept"),
    ("direction marks put in", "Mid word.", "Mid a\u200eb\u200fc word.", "model", "TX-006 raw: kept"),
    ("U+FEFF put in a line", "Mid word.", "Mid bom\ufeffmid word.", "model", "TX-005 raw: kept"),
    ("a family joined by U+200D put in", "Mid word.", "Mid \U0001F468\u200d\U0001F469\u200d\U0001F467 word.",
     "model", "TX-006, TX-523 raw: kept"),
    ("a soft hyphen put in", "Mid word.", "Mid wo\u00adrd.", "unproven", "no case: b2-live.txt"),
    ("a flag of tag characters put in", "Mid word.",
     "Mid \U0001F3F4\U000E0067\U000E0062\U000E0073\U000E0063\U000E0074\U000E007F word.", "unproven",
     "no case: b2-live.txt"),
    ("U+2061 put in", "Mid word.", "Mid f\u2061x word.", "unproven", "no case: b2-live.txt"),
    ("U+0001 put in", "Mid word.", "Mid a\x01b word.", "unproven", "CB-310 raw: dropped from code"),
    ("the code mark U+E907 put in", "Mid word.", "Mid a\ue907b word.", "unproven", "TX-566 raw: dropped"),
    ("U+0001 put in a code line", "```\nx = 1\n```", "```\nx = 1\x01\n```", "unproven", "CB-310 raw: dropped"),
    ("a byte order mark first in the file", "Mid word.", "\ufeffMid word.", "nothing", "TX-009, TX-533 raw: dropped"),
)


def rule_white(m) -> list[str]:
    """Each line of WHITE, between two paragraphs, synced on the model: the way it is written, and for a change the
    Doc holds, the whole replace announced with what it writes, after which the Doc, as Google's import makes it
    (`ImportingDrive`), holds the file's white space and the next sync writes nothing."""
    bad = []
    for what, old, new, want, _ in WHITE:
        before, after = ((x[:1] if x[:1] == "\ufeff" else "") + "Alpha para.\n\n" + x.removeprefix("\ufeff") +
                         "\n\nEnd para.\n" for x in (old, new))
        if want == "nothing":
            try:
                got = "nothing" if m.plan_b({}, "", before, after, {}) is None else "requests"
            except m.Whole as w:
                got = w.key
            if got != want:
                bad.append(f"{what}: {got}")
            continue
        f = Folder(m)
        try:
            drive = ImportingDrive(D.Doc.parse(before))
            f.put(after, before, drive.doc.export())
            code, out, err = f.run(drive, "sync")
            how = way(drive, 0, code)
            says = {"held": "white space the reading folds", "unproven": "a character no recorded case shows",
                    "model": "a request no recorded case proves", "requests": ""}[want]
            if (code, how) != (0, "requests" if want == "requests" else "whole replace") or says not in err:
                bad.append(f"{what}: exit {code}, {how}: {err[:120]}")
                continue
            # At held's level where the model's import keeps the run (a tab, U+00A0, spaces); any other it makes one
            # space, which no case measures (b2-live.txt, D1): there the Doc is Google's, read as the file
            same = holds if want == "requests" or new.replace("Mid", "").replace("word.", "") in (TAB, NBSP, "  ") \
                else readings
            if want != "unproven" and same(drive.doc.export()) != same(after):
                bad.append(f"{what}: the Doc does not read as the file")
            if want == "held" and new.replace("Mid", "").replace("word.", "") in (TAB, NBSP) and \
                    new not in drive.doc.export():
                bad.append(f"{what}: the Doc does not hold the file's white space")
            before_files, calls = f.files(), len(drive.calls)
            code, out, err = f.run(drive, "sync")
            if code != 0 or "in sync" not in out or f.files() != before_files or \
                    [c for c in drive.calls[calls:] if c in WRITES]:
                bad.append(f"{what}: the next sync was not quiet: {code} {out[:60]} {err[:60]}")
        finally:
            f.close()
    return bad


# What the Doc holds beyond the reading (`held`), one attribute at a time (PT-066 step 3, release B part 2a, the
# third repair, item 4): (what, the Doc's text as the model holds it, a view of its export for what the model does
# not hold itself or None, the file's edit beside the attribute in its unit or the unit after, the attribute lost
# from the export as seen). Each is (b) written by requests with the attribute kept (`rule_held_kept`), and (c) the
# same write with the attribute lost by a planted fault of Google's, which the closing check must catch
# (`rule_held_checked`); (a), a file change OF it reaching the Doc, is HELD's and WHITE's.
TAB_DOC = "Alpha para.\n\nMid\tword one.\n\nEnd para.\n"
NBSP_DOC = "Alpha para.\n\nMid word one.\n\nEnd para.\n"
TWO_DOC = "Alpha para.\n\nMid  word one.\n\nEnd para.\n"  # HT-004 raw: two spaces kept
CODE_DOC = "Alpha para.\n\n```py\nx = 1\n```\n\nEnd para.\n"
TABLE_DOC = "Alpha para.\n\n| a | b |\n| :---- | :---- |\n| c | d |\n\nEnd para.\n"
FM = "FM-001"  # the recorded Doc of FM-001's import: its front matter a rule and a heading
EDGE_DOC = ("Alpha para.\n\nMid word one.\n\n## **Head one**\n\n* One item here  \n* Two item here\n\n| a | b |\n"
            "| :---- | :---- |\n| Cell c | d |\n\n> Quote one words.\n\nEnd para.\n")


def _centred(text: str) -> str:
    return text.replace(":---- |", ":---: |")


KEPT = (
    ("a tab, its unit written", TAB_DOC, None, ("one", "two"), lambda x: x.replace("\t", " ")),
    ("a tab, the unit after written", TAB_DOC, None, ("End para", "End line"), lambda x: x.replace("\t", " ")),
    ("a non-breaking space, its unit written", NBSP_DOC, None, ("one", "two"), lambda x: x.replace(" ", " ")),
    ("a non-breaking space, the unit after written", NBSP_DOC, None, ("End para", "End line"),
     lambda x: x.replace(" ", " ")),
    ("two spaces, their unit written", TWO_DOC, None, ("one", "two"), lambda x: x.replace("Mid  ", "Mid ")),
    ("two spaces, the unit after written", TWO_DOC, None, ("End para", "End line"),
     lambda x: x.replace("Mid  ", "Mid ")),
    ("a code block's language, a line written", CODE_DOC, None, ("x = 1", "y = 1"),
     lambda x: x.replace("```py", "```")),
    ("a code block's language, the unit after written", CODE_DOC, None, ("End para", "End line"),
     lambda x: x.replace("```py", "```js")),
    ("a table's alignment, a cell written", TABLE_DOC, _centred, ("| c |", "| e |"),
     lambda x: x.replace(":---: |", ":---- |")),
    ("a list's bullet `+`, an item written", "Alpha para.\n\n+ One item  \n+ Two item\n\nEnd para.\n", None,
     ("Two item", "Second item"), lambda x: x.replace("+ ", "* ")),
    ("a number's delimiter `)`, an item written", "Alpha para.\n\n1) One item  \n2) Two item\n\nEnd para.\n", None,
     ("Two item", "Second item"), lambda x: x.replace(") ", ". ")),
    ("a list's start number, an item written", "Alpha para.\n\n5. One item  \n6. Two item\n\nEnd para.\n", None,
     ("Two item", "Second item"), lambda x: x.replace("5. ", "1. ").replace("6. ", "2. ")),
    ("a blank line between items, an item written", "Alpha para.\n\n- One item  \n    \n- Two item\n\nEnd para.\n",
     None, ("Two item", "Second item"), lambda x: x.replace("item  \n    \n- ", "item  \n- ")),
    ("the front matter's rule and heading, the paragraph after written", FM, None,
     ("Para after the block", "Para after the edit"), lambda x: x.replace("tags: beta", "tags: gamma")),
    # White space first or last in a unit, which the reading drops (`held`'s edges; the fourth repair, item 1), in
    # the Doc and, as a full pull writes the Doc's export, in the file: each kind that holds text, start and end
    ("a non-breaking space first in a paragraph, its unit written", ("edge", EDGE_DOC, "Mid", NBSP, "start"), None,
     ("one", "two"), lambda x: x.replace(NBSP + "Mid", "Mid")),
    ("a tab last in a paragraph, its unit written", ("edge", EDGE_DOC, "Mid", TAB, "end"), None,
     ("one", "two"), lambda x: x.replace("two." + TAB, "two.")),
    ("a non-breaking space last in a paragraph, the unit after written", ("edge", EDGE_DOC, "Mid", NBSP, "end"),
     None, ("End para", "End line"), lambda x: x.replace("one." + NBSP, "one.")),
    # A heading's words written by requests no shape of SHAPES proves beside such white space (bold words, b2-live.txt
    # C3), nor a cell's but at its start: those are written by the unit after
    ("a tab first in a heading, the unit after written", ("edge", EDGE_DOC, "Head", TAB, "start"), None,
     ("One item", "One thing"), lambda x: x.replace("# " + TAB, "# ")),
    ("a tab last in a heading, the unit after written", ("edge", EDGE_DOC, "Head", TAB, "end"), None,
     ("One item", "One thing"), lambda x: x.replace("**" + TAB, "**")),
    ("a non-breaking space first in an item, its unit written", ("edge", EDGE_DOC, "Two item", NBSP, "start"),
     None, ("Two item", "Second item"), lambda x: x.replace(NBSP + "Second", "Second")),
    ("a tab last in an item, its unit written", ("edge", EDGE_DOC, "Two item", TAB, "end"), None,
     ("Two item", "Second item"), lambda x: x.replace("here" + TAB, "here")),
    ("a non-breaking space first in a cell, the unit after written", ("edge", EDGE_DOC, "Cell c", NBSP, "start"),
     None, ("Quote one", "Quote two"), lambda x: x.replace(NBSP + "Cell", "Cell")),
    ("a tab last in a cell, its row written", ("edge", EDGE_DOC, "Cell c", TAB, "end"), None,
     ("Cell c", "Room c"), lambda x: x.replace("c" + TAB, "c")),
    ("a non-breaking space first in a quote, its unit written", ("edge", EDGE_DOC, "Quote", NBSP, "start"), None,
     ("Quote one", "Quote two"), lambda x: x.replace(NBSP + "Quote", "Quote")),
    ("a tab last in a quote, its unit written", ("edge", EDGE_DOC, "Quote", TAB, "end"), None,
     ("Quote one", "Quote two"), lambda x: x.replace("words." + TAB, "words.")),
)


class ViewDrive(ModelDrive):
    """The model's Doc with its export seen through `view`, for what the model does not hold itself (a centred
    column); after the first batch through `then`: a Doc that lost what it held, which the closing check must
    catch."""

    def __init__(self, doc, view=None, then=None):
        super().__init__(doc)
        self.view = view or (lambda x: x)
        self.then = then or self.view

    def export(self, doc_id):
        text = super().export(doc_id)
        return (self.then if self.batches else self.view)(text) if self.known else text


def _kept_doc(base):
    """The model's Doc of `base` and the file it is of: FM-001's recorded import and file for FM; for ("edge", text,
    word, white space, "start" or "end"), the Doc of the text with the white space typed first or last in the unit
    of `word` (`_edged`), and its export as the file, as a full pull writes it."""
    if isinstance(base, tuple):
        doc = _edged(*base[1:])
        return doc, doc.export() + "\n"
    if base == FM:
        import test_roundtrip as T
        imp = T.RECORDS[FM]["raw"]["observed"]["import"]
        return D.Doc.of(D.get_of(imp["documents.get"]), D.text_of(imp["export"])), \
            D.text_of(T.RECORDS[FM]["input"])
    doc = D.Doc.parse(base)
    assert doc is not None, base
    return doc, base


def rule_held_kept(m) -> list[str]:
    """(b) Each attribute of KEPT stays in the Doc when the file changes words beside it, in its unit or the next:
    written by requests, the Doc then as the file at the level of `held` (seen through the view where the model does
    not hold it), and the next sync quiet. And a new paragraph's tab, non-breaking space, two spaces or another space
    character: the announced whole replace, each named."""
    bad = []
    for what, base, view, (old, new), _ in KEPT:
        doc, text = _kept_doc(base)
        before = view(text) if view else text
        after = before.replace(old, new, 1)
        f = Folder(m)
        try:
            drive = ViewDrive(doc, view)
            f.put(after, before, drive.export("doc-1"))
            code, out, err = f.run(drive, "sync")
            if (code, way(drive, 0, code)) != (0, "requests") or \
                    holds(drive.export("doc-1")) != holds(after, front_matter=base != FM):
                bad.append(f"{what}: exit {code}, {way(drive, 0, code)}, the Doc after "
                           f"{drive.export('doc-1')[:80]!r}: {err[:80]}")
                continue
            files, calls = f.files(), len(drive.calls)
            code, out, err = f.run(drive, "sync")
            if code != 0 or "in sync" not in out or f.files() != files or \
                    [c for c in drive.calls[calls:] if c in WRITES]:
                bad.append(f"{what}: the next sync was not quiet: {code} {out[:60]} {err[:60]}")
        finally:
            f.close()
    # A new paragraph's tab, non-breaking space or two spaces: no recorded insert holds one (the fourth repair, item
    # 2), so the announced whole replace naming the class; another space character, the one no case shows kept
    for put, says in (("New\tpara four.", r"insertText \n\nw tab"), ("New para four.", r"insertText \n\nw nbsp"),
                      ("New  para four.", r"insertText \n\nw spaces"),
                      ("New para four.", "U+2003 in the white space written")):
        after = PARAS + "\n" + put + "\n"
        code, how, err, drive, _ = synced(m, PARAS, after)
        if (code, how) != (0, "whole replace") or says not in err:
            bad.append(f"a new paragraph {put!r}: exit {code}, {how}: {err[:100]}")
    return bad


def rule_held_checked(m) -> list[str]:
    """(c) The closing check compares every unit at the level of `held`: each attribute of KEPT lost from the Doc by
    the write, in the unit written or in the one beside it, is exit 3 naming the unit, the state as it was."""
    bad = []
    for what, base, view, (old, new), lose in KEPT:
        doc, text = _kept_doc(base)
        before = view(text) if view else text
        f = Folder(m)
        try:
            drive = ViewDrive(doc, view, lambda x, v=view or (lambda y: y), lose=lose: lose(v(x)))
            f.put(before.replace(old, new, 1), before, drive.export("doc-1"))
            state = md2gdoc.state_path(f.md).read_bytes()
            code, out, err = f.run(drive, "sync")
            if code != 3 or "does not read as the file after the write: unit" not in err or \
                    md2gdoc.state_path(f.md).read_bytes() != state:
                bad.append(f"{what} lost: exit {code}, {way(drive, 0, code)}: {err[:100]}")
        finally:
            f.close()
    return bad


def _typed(text: str, at_word: str, ws: str) -> D.Doc:
    """The model's Doc of `text`, with the space after `at_word` made `ws` by a person in the Doc."""
    doc = D.Doc.parse(text)
    at = next(a + len(D.units16(p.text[:p.text.index(at_word)])) for a, p, _, _ in doc.located()[0]
              if at_word in p.text) + len(D.units16(at_word))
    doc.apply([{"deleteContentRange": {"range": {"startIndex": at, "endIndex": at + 1}}},
               {"insertText": {"location": {"index": at}, "text": ws}}])
    return doc


def _edged(text: str, word: str, ws: str, side: str) -> D.Doc:
    """The model's Doc of `text`, with `ws` typed by a person first or last in the paragraph that holds `word`."""
    doc = D.Doc.parse(text)
    a, p = next((a, p) for a, p, _, _ in doc.located()[0] if word in p.text)
    at = a if side == "start" else a + len(D.units16(p.text)) - 1
    doc.apply([{"insertText": {"location": {"index": at}, "text": ws}}])
    return doc


def rule_doc_white(m) -> list[str]:
    """White space the Doc holds and the file does not: a tab, a non-breaking space or two spaces a person typed in
    the Doc, which the carry reads as a space, so the file keeps one (KnownGapDocWhite). A file edit in that unit
    that does not reach it leaves it in the Doc, whether the person typed it before the last sync or since, in one
    sync with the file's edit; an edit that covers it writes the file's text, with no conflict, since R5's carry
    folds the Doc's white space into a space and so sees no change of the Doc there (KnownGapDocWhite), not by R7's
    same-reading rule. And the same first and last in a paragraph, an item, a quote and a cell (`held`'s edges)."""
    bad = []
    text = "Alpha beta gamma.\n\nPara two words.\n"
    for ws in ("\t", " ", "  "):
        for edit, typed_since, keeps in ((("gamma", "delta"), False, True), (("beta", "zeta"), False, True),
                                         (("gamma", "delta"), True, True), (("beta ", ""), False, False)):
            f = Folder(m)
            try:
                if typed_since:  # both sides changed in one sync: the Doc's white space, the file's words
                    snapshot = D.Doc.parse(text).export()
                    doc = _typed(text, "Alpha", ws)
                else:
                    doc = _typed(text, "Alpha", ws)
                    snapshot = doc.export()
                drive = ModelDrive(doc)
                after = text.replace(*edit)
                f.put(after, text, snapshot)
                code, out, err = f.run(drive, "sync")
                line = drive.doc.export().split("\n")[0]
                want = after.split("\n")[0].replace("Alpha ", "Alpha" + ws) if keeps else after.split("\n")[0]
                if (code, way(drive, 0, code)) != (0, "requests") or line != want or \
                        f.md.read_text(encoding="utf-8") != after:
                    bad.append(f"{ws!r}, {edit}, typed since the last sync: {typed_since}: exit {code}, "
                               f"{way(drive, 0, code)}, the Doc's line {line!r}: {err[:80]}")
                    continue
                files = f.files()
                code, out, err = f.run(drive, "sync")
                if code != 0 or "in sync" not in out or f.files() != files:
                    bad.append(f"{ws!r}, {edit}: the next sync was not quiet: {code} {out[:60]}")
            finally:
                f.close()
    # The same first and last in each kind of unit that holds text (the fourth repair, item 1): a file edit of a
    # word changed in it keeps the white space, a non-breaking space or spaces first, a tab, a non-breaking space or
    # spaces last, where the Doc holds it; a heading's and a cell's but its last are KEPT's, written by the unit after
    starts, ends = ((NBSP, "start"), ("  ", "start")), ((TAB, "end"), (NBSP, "end"), ("  ", "end"))
    for (word, now), (old, new), places in ((("Mid", "Mid"), ("one", "two"), starts + ends),
                                            (("Two item", "Second item"), ("Two item", "Second item"), starts + ends),
                                            (("Quote", "Quote"), ("Quote one", "Quote two"), starts + ends),
                                            (("Cell c", "Room c"), ("Cell c", "Room c"), ends)):
        for ws, side in places:
            f = Folder(m)
            try:
                drive = ModelDrive(_edged(EDGE_DOC, word, ws, side))
                after = EDGE_DOC.replace(old, new, 1)
                f.put(after, EDGE_DOC, drive.doc.export())
                code, out, err = f.run(drive, "sync")
                want = _edged(after, now, ws, side).export()
                if (code, way(drive, 0, code)) != (0, "requests") or drive.doc.export() != want or \
                        f.md.read_text(encoding="utf-8") != after:
                    bad.append(f"{ws!r} at the {side} of {word!r}: exit {code}, {way(drive, 0, code)}, the Doc "
                               f"{drive.doc.export()[:120]!r}: {err[:80]}")
                    continue
                files = f.files()
                code, out, err = f.run(drive, "sync")
                if code != 0 or "in sync" not in out or f.files() != files:
                    bad.append(f"{ws!r} at the {side} of {word!r}: the next sync was not quiet: {code} {out[:60]}")
            finally:
                f.close()
    return bad


class Left(unittest.TestCase):
    """`left`, by which the fuzz and the record hold the Doc after a write (the fourth repair, item 5): where the Doc
    held a unit otherwise than the file before the write, its own is held after it, where comparing readings, as
    the comparison did before, saw nothing."""

    def test_the_doc_s_own_where_it_differed_from_the_file(self):
        for what, doc_before, file_before, edit, lost in (
                ("a list's bullet", "Alpha para.\n\n* One item  \n* Two item\n\nEnd para.\n",
                 "Alpha para.\n\n- One item\n- Two item\n\nEnd para.\n", ("Two item", "Two thing"), ("* ", "- ")),
                ("white space first in a paragraph", f"Alpha para.\n\n{NBSP}Mid word one.\n\nEnd para.\n",
                 "Alpha para.\n\nMid word one.\n\nEnd para.\n", ("one", "two"), (NBSP, "")),
                ("a code block's language", CODE_DOC, CODE_DOC.replace("```py", "```python"), ("x = 1", "y = 1"),
                 ("```py", "```"))):
            with self.subTest(what=what):
                file_after, kept = file_before.replace(*edit), doc_before.replace(*edit)
                self.assertIsNone(left(doc_before, file_before, file_after, kept))
                self.assertIn("does not hold what the write should leave",
                              left(doc_before, file_before, file_after, kept.replace(*lost)) or "")
                self.assertEqual(readings(kept.replace(*lost)), readings(file_after))


    def test_a_doc_that_read_otherwise_than_the_file_before_the_write(self):
        """The fifth repair, item 5: no fallback to readings where the Doc and the file read otherwise before the
        write. A unit the file did not change, which Google's import made otherwise (CB-369: a code block in an
        item put at the left margin), is held to the Doc's own; one the Doc holds in two paragraphs (HT-557: a
        line break), the file's change written to one of them and the other left, is caught."""
        doc = "Para.\n\n- \n\n```py\nalpha = 1\n```\n\nEnd.\n"
        mine = "Para.\n\n- ```python\n  alpha = 1\n  ```\n\nEnd.\n"
        self.assertIsNone(left(doc, mine, mine.replace("End.", "End two."), doc.replace("End.", "End two.")))
        self.assertIsNotNone(left(doc, mine, mine.replace("End.", "End two."), mine.replace("End.", "End two.")))
        doc = "Para.\n\nAlpha line one\n\nbeta line two\n\nEnd.\n"
        mine = "Para.\n\nAlpha line one<br>\nbeta line two\n\nEnd.\n"
        wrong = "Para.\n\nZeta line one beta line two\n\nbeta line two\n\nEnd.\n"
        self.assertIn("does not read as the write should leave it",
                      left(doc, mine, mine.replace("Alpha", "Zeta"), wrong) or "")

    def test_a_unit_the_doc_holds_in_two_is_the_whole_replace(self):
        """HT-557's Doc, a paragraph Google's import cut in two at a line break: a change of the file's paragraph is
        the announced whole replace (`_cut`), where requests wrote it into the first part and left the second, the
        Doc then holding its last words twice."""
        mine = "Para.\n\nAlpha line one<br>\nbeta line two\n\nEnd.\n"
        for edit in (("Alpha", "Zeta"), ("Alpha line one<br>\nbeta line two\n\n", "")):
            with self.subTest(edit=edit):
                f = Folder()
                try:
                    doc = D.Doc.parse("Para.\n\nAlpha line one\n\nbeta line two\n\nEnd.\n")
                    drive = ModelDrive(doc)
                    f.put(mine.replace(*edit), mine, doc.export())
                    code, out, err = f.run(drive, "sync")
                    self.assertEqual((code, way(drive, 0, code)), (0, "whole replace"), err)
                    self.assertIn("the Doc holds in two or more", err)
                finally:
                    f.close()

    def test_a_cut_whose_rest_the_file_holds_beside_it(self):
        """The sixth repair, item 6: the review's plant c1 (`_cut`'s `j not in pairs` dropped) found no input that
        behaved otherwise. This one does, and shows the check wrong: the rest of the cut paragraph reads as the
        file's next paragraph, so `pair` pairs the two and the cut went unseen; requests wrote the file's change
        into the first part and left the rest, the Doc then holding "beta line two" twice where the file holds it
        once, at exit 0. A neighbour of the Doc's paired or not is the rest now: the announced whole replace."""
        mine = "Para.\n\nAlpha line one<br>\nbeta line two\n\nbeta line two\n"
        f = Folder()
        try:
            doc = D.Doc.parse("Para.\n\nAlpha line one\n\nbeta line two\n\nbeta line two\n")
            drive = ModelDrive(doc)
            f.put(mine.replace("Alpha", "Zeta"), mine, doc.export())
            code, out, err = f.run(drive, "sync")
            self.assertEqual((code, way(drive, 0, code)), (0, "whole replace"), err)
            self.assertIn("the Doc holds in two or more", err)
        finally:
            f.close()


class KnownGapDocWhite(unittest.TestCase):
    """Known gap, pinned: a tab or a non-breaking space a person types in the Doc is not carried into the file. The
    reading folds it into a space, so the carry sees no change; the Doc keeps it (`rule_doc_white`), the file keeps
    its space; a whole replace drops it, and its announcement says so. When it is fixed, this test fails and goes."""

    def test_a_tab_typed_in_the_doc_stays_out_of_the_file(self):
        text = "Alpha beta gamma.\n\nPara two words.\n"
        for ws in ("\t", " "):
            f = Folder()
            try:
                doc = D.Doc.parse(text)
                drive = ModelDrive(doc)
                f.put(text, text, doc.export())
                drive.doc = _typed(text, "Alpha", ws)
                code, out, err = f.run(drive, "sync")
                self.assertEqual(code, 0, err)
                self.assertEqual(f.md.read_text(encoding="utf-8"), text)
                self.assertIn("Alpha" + ws + "beta", drive.doc.export())
            finally:
                f.close()

    def test_a_whole_replace_drops_it_and_says_so(self):
        """The fifth repair, item 6: a non-breaking space a person typed first or last in a heading, which the
        model's paragraphs read otherwise than its export's units, so a file edit of the heading is the whole
        replace (34 of the confirmation review's 240 edge probes), sends the file's heading without it; the
        announcement says how many such characters the Doc holds beyond the file. A Doc without them says nothing
        of it."""
        for ws, side, says in ((NBSP, "start", 1), (NBSP, "end", 1), (TAB, "start", 1), (None, None, 0)):
            f = Folder()
            try:
                doc = _edged(EDGE_DOC, "Head", ws, side) if ws else D.Doc.parse(EDGE_DOC)
                drive = ModelDrive(doc)
                after = EDGE_DOC.replace("Head one", "Zfirst one", 1)
                f.put(after, EDGE_DOC, doc.export())
                if ws is None:
                    after = after.replace("Mid word one.", "Mid word one.\n\n```\nnew\n```")  # a new code block
                    f.md.write_text(after, encoding="utf-8")
                code, out, err = f.run(drive, "sync")
                self.assertEqual((code, way(drive, 0, code)), (0, "whole replace"), err)
                line = next(x for x in err.splitlines() if x.startswith("a whole replace of the Doc: "))
                self.assertEqual(line.endswith("; the Doc holds 1 tab or non-breaking space character more than the "
                                               "file, which it drops"), bool(says), line)
                self.assertEqual(drive.sent, after)
                self.assertNotIn(ws or NBSP, drive.sent)
            finally:
                f.close()

    def test_a_tab_the_file_holds_elsewhere_hides_none(self):
        """The sixth repair, item 5: the count was the Doc's against the file's over the whole text, so a tab the
        file holds in another unit hid the one typed in the Doc's heading; it is counted unit by unit now."""
        f = Folder()
        try:
            doc = _edged(EDGE_DOC, "Head", TAB, "start")
            drive = ModelDrive(doc)
            after = EDGE_DOC.replace("Head one", "Zfirst one", 1).replace("Mid word one.", f"Mid{TAB}word one.")
            f.put(after, EDGE_DOC, doc.export())
            code, out, err = f.run(drive, "sync")
            self.assertEqual((code, way(drive, 0, code)), (0, "whole replace"), err)
            self.assertIn("; the Doc holds 1 tab or non-breaking space character more than the file, which it drops",
                          err)
        finally:
            f.close()


class KnownGapDocTab(unittest.TestCase):
    """Known gap, pinned: a tab a person types first in a Doc paragraph is read as an indented code block, since
    Google's export writes it as it stands (`\tAlpha`, which markdown reads as code). Typed since the last sync, the
    sync is a conflict, "the Doc changed what kind of block the unit is", the Doc's side the line with its tab; typed
    before it, a file edit in that paragraph is the announced whole replace, the Doc's paragraphs reading otherwise
    than its export's units (a code against a para), which writes the file's line without the tab. When it is fixed,
    this test fails and goes."""

    TEXT = "Alpha beta gamma.\n\nPara two words.\n"

    def test_typed_since_the_last_sync(self):
        f = Folder()
        try:
            doc = D.Doc.parse(self.TEXT)
            drive = ModelDrive(doc)
            f.put(self.TEXT.replace("beta", "zeta"), self.TEXT, doc.export())
            drive.doc = _edged(self.TEXT, "Alpha", TAB, "start")
            code, out, err = f.run(drive, "sync")
            self.assertEqual(code, md2gdoc.EXIT_CONFLICT, err)
            self.assertIn("the Doc changed what kind of block the unit is", err)
            self.assertIn("=======\n\tAlpha beta gamma.\n>>>>>>>", f.md.read_text(encoding="utf-8"))
        finally:
            f.close()

    def test_typed_before_the_last_sync(self):
        f = Folder()
        try:
            drive = ModelDrive(_edged(self.TEXT, "Alpha", TAB, "start"))
            f.put(self.TEXT.replace("beta", "zeta"), self.TEXT, drive.doc.export())
            code, out, err = f.run(drive, "sync")
            self.assertEqual((code, way(drive, 0, code)), (0, "whole replace"), err)
            self.assertIn("(a code against a para)", err)
            self.assertEqual(drive.sent, self.TEXT.replace("beta", "zeta"))
        finally:
            f.close()


class KnownGapFrontHeading(unittest.TestCase):
    """Known gap, pinned: a Doc edit inside the heading Google's import made of the front matter (FM-001 raw) is a
    conflict (R5's stop before the first unit both sides share), whose Doc side is that heading as a line of
    markdown, `## Named: Alpha title tags: beta`, which a person keeping it would send as a heading. When it is
    fixed, this test fails and goes."""

    def test_an_edit_in_the_front_matter_s_heading(self):
        doc, text = _kept_doc(FM)
        f = Folder()
        try:
            drive = ModelDrive(doc)
            f.put(text, text, doc.export())
            at, p = next((a, p) for a, p, _, _ in doc.located()[0] if "title" in p.text)
            i = at + p.text.index("title")
            drive.doc.apply([{"deleteContentRange": {"range": {"startIndex": i, "endIndex": i + 5}}},
                             {"insertText": {"location": {"index": i}, "text": "Named"}}])
            code, out, err = f.run(drive, "sync")
            self.assertEqual(code, 2, err)
            got = f.md.read_text(encoding="utf-8")
            self.assertIn("=======\n## Named: Alpha title tags: beta\n>>>>>>>", got)
            self.assertTrue(got.startswith("---\ntitle: Alpha title\ntags: beta\n---\n"))
        finally:
            f.close()


class StatusDrive(ModelDrive):
    def __init__(self, doc, status: int, message: str):
        super().__init__(doc)
        self.status, self.message = status, message

    def batch_update(self, doc_id, requests, revision_id=None):
        self.calls.append("batch_update")
        raise HttpError(self.status, self.message)


def rule_stale_only(m) -> list[str]:
    """Only Google's refusal of a stale revision (HTTP 400, "... does not match the latest revision.", pilot 8)
    begins a sync again; another refusal that names a revision is exit 3 naming the request, and an error of
    another status is raised, each after one batch."""
    bad = []
    for status, message, want in (
            (400, "Invalid requests[0].deleteContentRange: the revision of the range is out of bounds", 3),
            (503, "The service is unavailable; the required revision ID does not match the latest revision.",
             "raised")):
        f = Folder(m)
        try:
            doc = D.Doc.parse(PARAS)
            drive = StatusDrive(doc, status, message)
            f.put(PARAS.replace("Alpha", "Omega"), PARAS, doc.export())
            try:
                code = f.run(drive, "sync")[0]
            except HttpError:
                code = "raised"
            if code != want or drive.calls.count("batch_update") != 1:
                bad.append(f"{status} {message[:40]!r}: {code}, {drive.calls.count('batch_update')} batches")
        finally:
            f.close()
    return bad


class PersonDrive(ModelDrive):
    """A person types in the Doc right before the `at`-th export of each run: after the settled read, before the
    write (W7), where `at` is the guard's export."""

    def __init__(self, doc, at: int = 3):
        super().__init__(doc)
        self.at, self.count = at, 0

    def export(self, doc_id):
        self.count += 1
        if self.count == self.at and self.known:
            located, _ = self.doc.located()
            start = next(a for a, p, _, _ in located if p.text.startswith("Beta"))
            self.doc.apply([{"insertText": {"location": {"index": start}, "text": "Person "}}])
        return super().export(doc_id)

    def update(self, doc_id, markdown):
        if "Person" not in markdown:
            self.overwritten = True
        return super().update(doc_id, markdown)


def rule_replace_guard(m) -> list[str]:
    """Before every whole replace one more export must equal the settled read (R1); a person's edit made between
    the read and the write is never overwritten, on every path that replaces: exit 3, nothing sent; the next sync
    carries the edit into the file."""
    bad = []
    hole = "A new first paragraph.\n\n" + PARAS  # hole W2: a unit first in the Doc
    for argv, edited in ((("sync",), hole), (("sync", "--replace"), PARAS.replace("Alpha", "Omega")),
                         (("push",), hole), (("push", "--replace"), PARAS.replace("Alpha", "Omega"))):
        f = Folder(m)
        try:
            doc = D.Doc.parse(PARAS)
            drive = PersonDrive(doc)
            f.put(edited, PARAS, doc.export())
            before = md2gdoc.state_path(f.md).read_bytes()
            code, out, err = f.run(drive, *argv)
            if code != 3 or "update" in drive.calls or md2gdoc.state_path(f.md).read_bytes() != before:
                bad.append(f"{argv}: exit {code}, {drive.calls.count('update')} replaces")
                continue
            if argv[0] == "sync":
                drive.at = 0  # nobody types now
                code, out, err = f.run(drive, *argv)
                if code != 0 or "Person" not in f.md.read_text(encoding="utf-8") or getattr(drive, "overwritten", 0):
                    bad.append(f"{argv} again: exit {code}, the person's edit lost: {err[:100]}")
        finally:
            f.close()
    return bad


def rule_two_places(m) -> list[str]:
    """One batch writes changes at several places from the last place to the first (R6, "The batch"), so that no
    change moves the indexes another acts at: words put in the first paragraph and a new paragraph after the last,
    by requests, and the Doc then as the file. The fuzz held it until the fourth repair moved most of its generated
    syncs to the whole replace (item 2); here it is held on its own."""
    after = PARAS.replace("Alpha para", "Alpha and more para") + "\nNew para four.\n"
    code, how, err, drive, _ = synced(m, PARAS, after)
    if (code, how) != (0, "requests") or holds(drive.doc.export()) != holds(after):
        return [f"two places in one batch: exit {code}, {how}: {err[:100]}"]
    return []


def rule_columns(m) -> list[str]:
    """A column added to a table: hole W5, the announced whole replace, never the first cells of each row written."""
    before = "Alpha para.\n\n| a | b |\n| :---- | :---- |\n| c | d |\n\nEnd para.\n"
    after = "Alpha para.\n\n| a | b | x |\n| :---- | :---- | :---- |\n| c | d | y |\n\nEnd para.\n"
    code, how, err, drive, _ = synced(m, before, after)
    if (code, how) != (0, "whole replace") or "hole W5" not in err:
        return [f"a column added: exit {code}, {how}: {err[:100]}"]
    return []


def rule_kept_apart(m) -> list[str]:
    """A unit deleted between two paragraphs, or two items, that it kept apart (a heading has no empty paragraph
    beside it, so the two would join by a hard break): hole W2, announced; and a new paragraph after bold words,
    which would take their bold (R6, "Styles of new words"): hole W11, announced. Each whole replace says its own
    reason, so a guard that another one shadows still shows."""
    bad = []
    for before, after, says in (
            ("Alpha para one.\n\n# **Head**\n\nBeta para two.\n", "Alpha para one.\n\nBeta para two.\n", "hole W2"),
            ("Alpha para **one**\n\nBeta para two.\n", "Alpha para **one**\n\nNew para.\n\nBeta para two.\n",
             "hole W11")):
        code, how, err, drive, _ = synced(m, before, after)
        if (code, how) != (0, "whole replace") or says not in err:
            bad.append(f"{after!r}: exit {code}, {how}: {err[:120]}")
    return bad


def rule_kind_beside_list(m) -> list[str]:
    """A paragraph after a list, a blank line between, made a box: by requests, the Doc then as the file at the level
    of `held`, and the closing check agrees. Google's export writes every box `- [ ]`, so the box reads loose after a
    `-` list and tight after a `*` one, whatever character the file gives it (`_exported_mark`). Before the eleventh
    repair the first was a false exit 3 (fuzz trials 4312, 5338 and 6490 of the every-case run), and the second
    exit 0 with the file read loose and the Doc tight."""
    bad = []
    for items, made in (("- Beta item  \n- Gamma item", "- [ ] "), ("- Beta item  \n    \n- Gamma item", "- [ ] "),
                        ("- Beta item  \n- Gamma item", "* [ ] "), ("* Beta item  \n* Gamma item", "* [ ] "),
                        ("* Beta item  \n* Gamma item", "- [ ] "), ("- [ ] Beta task  \n- [ ] Gamma task", "* [ ] ")):
        before = f"Alpha para.\n\n{items}\n\nDelta para.\n"
        after = before.replace("Delta para.", made + "Delta para.")
        code, how, err, drive, _ = synced(m, before, after)
        if (code, how) != (0, "requests") or holds(drive.doc.export()) != holds(after):
            bad.append(f"{after!r}: exit {code}, {how}: {err[:120]}")
    return bad


RULES = {"the styles of new words": rule_inherited, "units kept apart": rule_kept_apart, "a Doc emptied": rule_emptied,
         "the retry": rule_retry,
         "the closing check": rule_closing_check, "the announcement": rule_announcement, "a refusal": rule_refusals,
         "a dry run": rule_dry_run, "a new box": rule_new_box, "whole characters": rule_clusters,
         "an untick": rule_untick, "a link beside a link": rule_link_beside, "what the Doc holds": rule_held,
         "white space and the characters the reading folds": rule_white, "a new bullet list": rule_new_lists,
         "front matter": rule_front_matter, "the comments over a whole replace": rule_comments,
         "a stale revision only": rule_stale_only, "the guard before a whole replace": rule_replace_guard,
         "a column added": rule_columns, "what the Doc holds, kept beside a change": rule_held_kept,
         "what the Doc holds, checked after the write": rule_held_checked,
         "white space the Doc holds and the file does not": rule_doc_white,
         "several places in one batch": rule_two_places, "a unit's kind changed beside a list": rule_kind_beside_list}


class Rules(unittest.TestCase):
    def test_each_rule(self):
        for name, rule in RULES.items():
            with self.subTest(rule=name):
                self.assertEqual(rule(md2gdoc), [])


# ---- The plants: one fault for each request kind and each rule of R6, each caught by this file's default run

WRITER_START, WRITER_END = "# ---- R6's writer (PD-005)", "# ---- The config file (PD-005"
PLANTS = {
    "insertText at the next index": ('reqs.append({"insertText": {"location": {"index": start + i}, ',
                                     'reqs.append({"insertText": {"location": {"index": start + i + 1}, '),
    "deleteContentRange one too long": ('"endIndex": end["end"]}}}])', '"endIndex": end["end"] + 1}}}])'),
    "updateTextStyle sets the wrong style": ('"em": ("italic", True)', '"em": ("bold", True)'),
    "updateParagraphStyle a level off": ('"paragraphStyle": {"namedStyleType": f"HEADING_{level}"}',
                                         '"paragraphStyle": {"namedStyleType": f"HEADING_{level + 1}"}'),
    "createParagraphBullets the other preset": ('+ 1}, "bulletPreset": "BULLET_CHECKBOX" if',
                                                '+ 1}, "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE" if'),
    "the untick by requests again": ('raise Whole("model", "an untick of a real tick',
                                     '(lambda *a: None)("model", "an untick of a real tick'),
    "an untick of a nested item by requests (p04)": ('if du["paras"][0]["level"] or a["kind"][4] > 1:',
                                                     'if False:'),
    "a change cut inside a character": ("bo, bn = clusters(old), clusters(new)",
                                        "bo, bn = set(range(len(old) + 1)), set(range(len(new) + 1))"),
    "a change's end not cut back to a character's edge (q03)": (
        "    while j > 0 and (len(old) - j not in bo or len(new) - j not in bn):", "    while False and j > 0:"),
    "a joiner that joins nothing (q04)": ("or cp == 0x200D or before == 0x200D", "or False"),
    "a flag's two indicators read apart (q09)": ("and regional % 2 == 1))", "and regional % 2 == 0))"),
    "no shape guard": ("        unproven(doc, plan.requests())\n", "        pass\n"),
    "a link one space from another not seen": ('                over.add("link")', "                pass"),
    "what the Doc holds not checked": ("                if x != y:\n                    raise Whole(\"held\"",
                                       "                if False:\n                    raise Whole(\"held\""),
    "a stale revision read off any text": ('return status == 400 and "does not match the latest revision" in message',
                                           'return "revision" in message.lower()'),
    "a column count checked by < (p05)": ('if len(cells) != len(du["paras"]):', 'if len(cells) < len(du["paras"]):'),
    "a unit deleted between two it kept apart (p02)": ('    if before == after and before in ("text", "list"):',
                                                       "    if False:"),
    "new words after a style take it (p03)": ("        if before is not None and not cleared and before[1] and any(",
                                              "        if False and before is not None and not cleared and any("),
    "no export before a whole replace (p06)": ("    if d.export(doc_id) != export:\n        return _finish(",
                                               "    if False:\n        return _finish("),
    "the batch from the first place to the last": ("key=lambda x: (-x[0], x[1])", "key=lambda x: (x[0], x[1])"),
    "no closing check": ("    if got != want:\n", "    if False:\n"),
    "no announcement": ('        announce(args, out, f"a whole replace of the Doc: {why}{_carrying(comments)}"\n'
                        '                            f"{_white_lost(split_footer(export, doc_id)[0], after)}")',
                        "        pass"),
    "no retry": ("            raise Stale() from e", '            return _finish(args, out, EXIT_MOVED, "stale")'),
    "no revision sent": ('reply = d.batch_update(doc_id, reqs, doc.get("revisionId"))',
                         'reply = d.batch_update(doc_id, reqs, None)'),
    "new words take any style": ("    out = []\n    if i > 0:\n        styles, link",
                                 "    return []\n    if i > 0:\n        styles, link"),
    # The third repair's: what the Doc holds, written and checked at `held`'s level, and two the review found
    "an unknown language read as none (p3)": ('CODE_LANGUAGE[info] if info in CODE_LANGUAGE else ("not known", info)',
                                              'CODE_LANGUAGE.get(info, "")'),
    "two space runs side by side read as one space (p2)": ("runs[-1] += r  # two runs", "pass  # two runs"),
    "the closing check by readings alone": ("got = list(zip([reading(u) for u in read], held(read)))",
                                            "got = [(reading(u), w[1]) for u, w in zip(read, plan.expected())]"),
    "a changed unit's white space written as one space": ("    tokens = _with_runs(a, runs)\n",
                                                          '    tokens = list(a["tokens"])\n'),
    "the Doc's own white space not kept": ("                out[sa[ka]] = rd[sd[to_doc[kb]]]", "                pass"),
    "a new unit's white space written as one space": ("words = _chars_of(_with_runs(a, runs), heading)",
                                                      'words = _chars_of(a["tokens"], heading)'),
    "any white space written by requests": ('if c.isspace() and c not in WRITTEN_WHITE and c != "\\n":', "if False:"),
    "a new item of another bullet joins the list": ("            if h[0] != mine:\n", "            if False:\n"),
    # The fourth repair's: white space first or last in a unit kept and checked (item 1), an insert's content by
    # class (item 2)
    "the Doc's white space first or last not kept": ("    return chars[:i] + words + chars[j:]", "    return words"),
    "held blind to white space first or last": ("out.append((extra, spaces, images, _edges(u)))",
                                                "out.append((extra, spaces, images, ()))"),
    "an insert's classes of character not named": ('    return shape + (" " + classes if classes else "")',
                                                   "    return shape"),
    # The eleventh repair's: a box of one list with the item before it by the character the export writes
    "a box's blank line expected by held's none": ("mark(p) != mark((r, h)):", "p[1][0][1] != h[0][1]:"),
    "a box's blank line read by the file's character": ("    family = _exported_mark(kind, own)  #",
                                                        "    family = own  #"),
}


def planted(name: str):
    """The module with one plant: in the writer's part, or where the writer's part does not hold it, in the reader's
    (p2, `_inline`'s join of two runs, which `held` reads)."""
    source = (ROOT / "md2gdoc.py").read_text(encoding="utf-8")
    start, end = source.index(WRITER_START), source.index(WRITER_END)
    old, new = PLANTS[name]
    if old not in source[start:end]:
        start, end = 0, len(source)
    part = source[start:end]
    assert part.count(old) == 1, (name, part.count(old))
    module = types.ModuleType("md2gdoc_planted")
    module.__dict__["__file__"] = str(ROOT / "md2gdoc.py")
    exec(compile(source[:start] + part.replace(old, new) + source[end:], "md2gdoc.py planted: " + name, "exec"),
         module.__dict__)
    module.READ_GAP = 0
    return module


def caught(module) -> list[str]:
    """What the default run finds wrong with a module: the rules, to the first that finds a fault, then the fuzz."""
    for name, rule in RULES.items():
        found = [f"{name}: {x}" for x in rule(module)]
        if found:
            return found
    table, faults = fuzz(module, 400, 66)
    return [f"fuzz: {f[1]}: {f[3]}" for f in faults[:3]]


class Plants(unittest.TestCase):
    def test_every_plant_is_caught(self):
        missed = []
        for name in PLANTS:
            with self.subTest(plant=name):
                if not caught(planted(name)):
                    missed.append(name)
        self.assertEqual(missed, [])
        self.assertEqual(caught(md2gdoc), [], "and the module as it is is caught by nothing")


# ---- The config file, R7's same-reading rule, a crash between the Doc's write and the state's

class Config(unittest.TestCase):
    """PD-005, "The config file" (PLR-20261207-03): one `config.yaml` in the config directory, every option with its
    default and each other value commented out; read by the script itself; a line it cannot take is a warning, never
    an exit; a flag, then the environment, then the state file, then the config file, then the default."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "cfg"
        env = mock.patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": str(self.dir)})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(md2gdoc.CONFIG.clear)
        self.addCleanup(setattr, md2gdoc, "READ_GAP", md2gdoc.READ_GAP)  # configure() sets it from the file

    def test_the_file_written_lists_every_option_with_its_default(self):
        md2gdoc.ensure_config(self.dir / md2gdoc.CONFIG_FILE)
        text = (self.dir / md2gdoc.CONFIG_FILE).read_text(encoding="utf-8")
        got, warnings = md2gdoc.read_config(text)
        self.assertEqual(warnings, [])
        self.assertEqual(got, {name: default for name, (_, default, _) in md2gdoc.OPTIONS.items()})
        for name in ("tick", "read_gap", "account", "scope", "footer", "edits_only"):
            self.assertIn(f"\n{name}: ", text)
        self.assertIn("# tick: replace", text)

    def test_an_option_that_would_change_nothing_is_not_offered(self):
        """`new_block`, `footnote` and `image` choose between ways the writer does not have (the literal form of a
        block; requests for a footnote or an image): not listed, and a line setting one is a warning, not read."""
        md2gdoc.ensure_config(self.dir / md2gdoc.CONFIG_FILE)
        text = (self.dir / md2gdoc.CONFIG_FILE).read_text(encoding="utf-8")
        for name in ("new_block", "footnote", "image"):
            self.assertNotIn(name, text)
            got, warnings = md2gdoc.read_config(f"{name}: replace\n")
            self.assertEqual(got, {})
            self.assertEqual(len(warnings), 1)
            self.assertIn("not built yet", warnings[0])
            self.assertNotIn(name, md2gdoc.settings(types.SimpleNamespace(), {name: "replace"}))

    def test_an_upgrade_appends_what_is_missing_and_touches_no_other_line(self):
        path = self.dir / md2gdoc.CONFIG_FILE
        path.parent.mkdir(parents=True)
        path.write_text("# mine\ntick: replace   # my choice\n", encoding="utf-8")
        md2gdoc.ensure_config(path)
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# mine\ntick: replace   # my choice\n"))
        self.assertEqual(text.count("\ntick:"), 1)
        self.assertEqual(md2gdoc.read_config(text)[0]["tick"], "replace")
        self.assertIn("\nread_gap: 2\n", text)

    def test_the_subset_read_and_every_other_line_a_warning(self):
        got, warnings = md2gdoc.read_config(
            "---\n# a comment\n\ntick: \"replace\"\nfooter: 'false' # quoted\nread_gap: 1\nedits_only: maybe\n"
            "colour: blue\n- a list\nkey: [1, 2]\nscope: drive\n...\n")
        self.assertEqual(got, {"tick": "replace", "footer": "false", "scope": "drive"})
        self.assertEqual([w.split(":")[0] for w in warnings], ["config.yaml line 6", "config.yaml line 7",
                                                               "config.yaml line 8", "config.yaml line 9",
                                                               "config.yaml line 10"])

    def test_read_gap_takes_seconds_from_2_to_60(self):
        for value in ("inf", "-inf", "nan", "-3", "1.9", "1e400", "61", "two", ""):
            got, warnings = md2gdoc.read_config(f"read_gap: {value}\n")
            self.assertEqual(got, {}, value)
            self.assertIn("from 2 to 60", warnings[0], value)
        for value in ("2", "2.5", "60"):
            self.assertEqual(md2gdoc.read_config(f"read_gap: {value}\n"), ({"read_gap": value}, []))

    def test_a_state_file_s_own_value_is_read_by_the_same_rules(self):
        """A per-file key of FILE.gdoc.json its option does not take is a warning, once a run, and not used: the
        config file's value or the default stands."""
        md2gdoc.CONFIG.update(tick="replace")
        args = types.SimpleNamespace(no_footer=False, edits_only=False, replace=False, dry_run=True)
        for state, call, want in (({"tick": "bogus"}, lambda st: md2gdoc.settings(args, st)["tick"], "replace"),
                                  ({"tick": False}, lambda st: md2gdoc.settings(args, st)["tick"], "replace"),
                                  ({"footer": "false"}, lambda st: md2gdoc.footer_wanted(args, st), True),
                                  ({"edits_only": "true"}, lambda st: md2gdoc.edits_only(args, st, self.dir / "x.md"),
                                   False)):
            md2gdoc._WARNED.clear()
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(call(state), want, state)
                call(state)
            self.assertEqual(err.getvalue().count("state file's"), 1, state)

    def test_the_precedence_built_is_the_one_help_states(self):
        """A flag of the run, then $MD2GDOC_ACCOUNT, then the state file's key, then the config file, then the
        default, each option at the places it has."""
        self.assertIn("A flag of the run comes first, then $MD2GDOC_ACCOUNT, then the\n                       "
                      "state file's own key, then this file, then the default", md2gdoc.HELP)
        path = self.dir / md2gdoc.CONFIG_FILE
        path.parent.mkdir(parents=True)
        path.write_text("account: cfg\nscope: drive\nfooter: false\nedits_only: true\ntick: replace\n",
                        encoding="utf-8")
        for flag, env, want in ((None, "", "cfg"), (None, "envacct", None), ("flagacct", "envacct", "flagacct")):
            args = types.SimpleNamespace(command="sync", dry_run=False, account=flag, scope=None)
            with mock.patch.dict(os.environ, {"MD2GDOC_ACCOUNT": env}):
                md2gdoc.CONFIG.clear()
                md2gdoc.configure(args)
            self.assertEqual(args.account, want)  # None: the environment's, which connect() reads
        self.assertEqual(args.scope, "drive")
        args = types.SimpleNamespace(command="sync", dry_run=False, account=None, scope="drive.file")
        md2gdoc.configure(args)
        self.assertEqual(args.scope, "drive.file")
        run = types.SimpleNamespace(no_footer=False, edits_only=False, replace=False, dry_run=True)
        self.assertEqual((md2gdoc.footer_wanted(run, {}), md2gdoc.footer_wanted(run, {"footer": True})), (False, True))
        md = self.dir / "x.md"
        self.assertEqual((md2gdoc.edits_only(run, {}, md), md2gdoc.edits_only(run, {"edits_only": False}, md)),
                         (True, False))
        self.assertEqual((md2gdoc.settings(run, {})["tick"], md2gdoc.settings(run, {"tick": "literal"})["tick"]),
                         ("replace", "literal"))
        flagged = types.SimpleNamespace(no_footer=True, edits_only=True, replace=False, dry_run=True)
        self.assertEqual((md2gdoc.footer_wanted(flagged, {"footer": True}), md2gdoc.edits_only(flagged, {}, md)),
                         (False, True))
        md2gdoc.CONFIG.clear()
        self.assertEqual((md2gdoc.footer_wanted(run, {}), md2gdoc.edits_only(run, {}, md),
                          md2gdoc.settings(run, {})["tick"]), (True, False, "literal"))

    def test_footer_false_replaces_once_then_writes_by_requests(self):
        """`footer: false` with a file and a Doc that hold the footer: the first file edit takes it out of both by
        one announced whole replace (hole W2: a footer removed has no measured way); each edit after goes by
        requests; with no footer on either side, every edit by requests."""
        link = "https://docs.google.com/document/d/doc-1/edit"
        f = Folder()
        try:
            text = md2gdoc.with_footer(PARAS, md2gdoc.footer_now(f.md, link))
            doc = D.Doc.parse(text, exact=False)
            drive = ImportingDrive(doc)
            f.put(text.replace("Alpha", "Omega"), text, doc.export())
            state = f.state()
            del state["footer"]  # the file's own setting is none: the config file's rules
            md2gdoc.state_path(f.md).write_text(json.dumps(state), encoding="utf-8")
            with mock.patch.object(md2gdoc, "uses_config", lambda drive: True), \
                    mock.patch.object(md2gdoc, "configure", lambda args: md2gdoc.CONFIG.update(footer="false")):
                ways = []
                for was, word in (("", ""), ("Beta", "Sigma"), ("Gamma", "Kappa")):
                    if was:
                        f.md.write_text(f.md.read_text(encoding="utf-8").replace(was, word, 1), encoding="utf-8")
                    calls = len(drive.calls)
                    code, out, err = f.run(drive, "sync")
                    self.assertEqual(code, 0, err)
                    ways.append(way(drive, calls, code))
            self.assertEqual(ways, ["whole replace", "requests", "requests"])
            self.assertIsNone(md2gdoc.split_footer(f.md.read_text(encoding="utf-8"), "doc-1")[1])
            self.assertIsNone(md2gdoc.split_footer(drive.doc.export(), "doc-1")[1])
        finally:
            f.close()
        f = Folder()  # and with no footer on either side, every edit by requests
        try:
            doc = D.Doc.parse(PARAS)
            drive = ImportingDrive(doc)
            f.put(PARAS.replace("Alpha", "Omega"), PARAS, doc.export())
            state = f.state()
            del state["footer"]
            md2gdoc.state_path(f.md).write_text(json.dumps(state), encoding="utf-8")
            with mock.patch.object(md2gdoc, "uses_config", lambda drive: True), \
                    mock.patch.object(md2gdoc, "configure", lambda args: md2gdoc.CONFIG.update(footer="false")):
                ways = []
                for was, word in (("", ""), ("Beta", "Sigma"), ("Gamma", "Kappa")):
                    if was:
                        f.md.write_text(f.md.read_text(encoding="utf-8").replace(was, word, 1), encoding="utf-8")
                    calls = len(drive.calls)
                    code, out, err = f.run(drive, "sync")
                    ways.append(way(drive, calls, code))
            self.assertEqual(ways, ["requests", "requests", "requests"])
        finally:
            f.close()

    def test_tick_replace_writes_a_tick_by_the_whole_replace(self):
        text = "Alpha para.\n\n- [ ] Beta task  \n- [ ] Gamma task\n\nEnd para.\n"
        for tick, how in (("literal", "literal"), ("replace", "whole replace")):
            with self.subTest(tick=tick):
                f = Folder()
                try:
                    doc = D.Doc.parse(text)
                    drive = ModelDrive(doc)
                    f.put(text.replace("[ ] Beta", "[x] Beta"), text, doc.export(), tick=tick)
                    code, out, err = f.run(drive, "sync")
                    self.assertEqual((code, way(drive, 0, code)), (0, how), err)
                finally:
                    f.close()

    def test_main_reads_and_writes_it_only_where_google_is_called(self):
        """A test's fake Drive never reads the user's config file nor writes one; the real Drive's run does, but a
        dry run and `status` write none."""
        self.assertFalse(md2gdoc.uses_config(lambda account, scope: None))
        self.assertTrue(md2gdoc.uses_config(md2gdoc.connect))
        md2gdoc.configure(types.SimpleNamespace(command="status", dry_run=False, account=None, scope=None))
        self.assertFalse((self.dir / md2gdoc.CONFIG_FILE).exists())
        md2gdoc.configure(types.SimpleNamespace(command="sync", dry_run=True, account=None, scope=None))
        self.assertFalse((self.dir / md2gdoc.CONFIG_FILE).exists())
        args = types.SimpleNamespace(command="sync", dry_run=False, account=None, scope=None)
        md2gdoc.configure(args)
        self.assertTrue((self.dir / md2gdoc.CONFIG_FILE).exists())
        (self.dir / md2gdoc.CONFIG_FILE).write_text("account: work\nread_gap: 3\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"MD2GDOC_ACCOUNT": ""}):
            md2gdoc.configure(args)
        self.assertEqual((args.account, md2gdoc.READ_GAP), ("work", 3.0))
        flag = types.SimpleNamespace(command="sync", dry_run=False, account="home", scope=None)
        md2gdoc.configure(flag)
        self.assertEqual(flag.account, "home", "a flag of the run comes first")


class ImportingDrive(ModelDrive):
    """A whole replace leaves the Doc that `Doc.parse` makes of the markdown sent, Google's import as `Proof` holds
    parse to it: a relative link's address given `http://` (LK-009 raw) among what reads otherwise than the file."""

    def update(self, doc_id, markdown):
        self.calls.append("update")
        self.sent = markdown
        revision = self.doc.revision + 1
        self.doc = D.Doc.parse(markdown, exact=False)
        self.doc.revision = revision
        self._replaced()
        return revision

    def create(self, name, markdown, folder):
        self.calls.append("create")
        self.doc = D.Doc.parse(markdown, exact=False)
        return {"doc_id": "doc-1", "link": "https://docs.google.com/document/d/doc-1/edit", "version": 1}


class AfterAWholeReplace(unittest.TestCase):
    """After a whole replace whose Doc reads otherwise than the file, which is a warning and not exit 3 (Google's
    import is not the file, and the state then holds each side as it is): the next sync finds neither side changed
    and writes nothing, never a second replace, and a Doc edit made after is carried into the file, the file's own
    form of the unit Google read otherwise kept."""

    def test_no_loop_and_no_doc_edit_lost(self):
        text = "Alpha [see](other.md) one.\n\nBeta para two.\n\nGamma para three.\n"
        edited = "A new first paragraph.\n\n" + text  # hole W2
        f = Folder()
        try:
            doc = D.Doc.parse(text, exact=False)
            drive = ImportingDrive(doc)
            f.put(edited, text, doc.export())
            code, out, err = f.run(drive, "sync")
            self.assertEqual((code, way(drive, 0, code)), (0, "whole replace"), err)
            self.assertIn("reads otherwise than the file", err)  # the link's `http://`, said
            for _ in range(2):
                before, calls = f.files(), len(drive.calls)
                code, out, err = f.run(drive, "sync")
                self.assertEqual((code, err), (0, ""))
                self.assertIn("in sync", out)
                self.assertEqual((f.files(), [c for c in drive.calls[calls:] if c in WRITES]), (before, []))
            located, _ = drive.doc.located()
            at = next(a for a, p, _, _ in located if p.text.startswith("Gamma"))
            drive.doc.apply([{"deleteContentRange": {"range": {"startIndex": at, "endIndex": at + 5}}},
                             {"insertText": {"location": {"index": at}, "text": "Edited"}}])
            calls = len(drive.calls)
            code, out, err = f.run(drive, "sync")
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(f.md.read_text(encoding="utf-8"), edited.replace("Gamma", "Edited"))
            self.assertEqual([c for c in drive.calls[calls:] if c in WRITES], [])
            code, out, err = f.run(drive, "sync")
            self.assertIn("in sync", out)
        finally:
            f.close()


class TakeOverGuard(unittest.TestCase):
    """R9's take-over writes the Doc again by the whole replace only while one more export equals the settled read
    (R1): a person's Doc edit made between the read and the write is never overwritten; the state stays rules 1."""

    def test_a_person_typing_during_the_take_over(self):
        f = Folder()
        on = mock.patch.object(md2gdoc, "TAKE_OVER", True)
        on.start()
        try:
            f.md.write_text(PARAS, encoding="utf-8")
            drive = PersonDrive(D.Doc.parse(PARAS), at=0)
            drive.__class__ = type("PersonImporting", (PersonDrive, ImportingDrive), {})
            code, out, err = f.run(drive, "init", "--no-footer")
            self.assertEqual((code, f.state()["rules"]), (0, 1), err)
            drive.at, drive.count = 3, 0  # the take-over's own export
            code, out, err = f.run(drive, "sync")
            self.assertEqual(code, 0, err)
            self.assertNotIn("update", drive.calls)
            self.assertEqual(f.state()["rules"], 1)
            self.assertIn("Person", drive.doc.export())
            drive.at = 0
            code, out, err = f.run(drive, "sync")  # release A's paths carry the person's edit
            self.assertEqual(code, 0, err)
            self.assertIn("Person Beta", f.md.read_text(encoding="utf-8"))
        finally:
            on.stop()
            f.close()


class SameReading(unittest.TestCase):
    """R7's first addition: a place both sides changed, whose two versions read the same, is no conflict."""

    def test_two_versions_that_read_the_same(self):
        base = "Alpha para.\n\nBeta para.\n"
        mine = "Alpha para.\n\nBeta **new** para.\n"
        theirs = "Alpha para.\n\nBeta __new__ para.\n"
        merged, n = md2gdoc.same_reading_kept(*md2gdoc.merge3(base, mine, theirs))
        self.assertEqual((merged, n), (mine, 0))
        merged, n = md2gdoc.same_reading_kept(*md2gdoc.merge3(base, mine, theirs.replace("new", "other")))
        self.assertEqual(n, 1)
        self.assertIn("<<<<<<<", merged)

    def test_a_crash_between_the_doc_s_write_and_the_state_s_merges_at_the_next_sync(self):
        """The Doc is written, the read after it fails, the state stays: the next sync finds the file's change and
        the same change in the Doc, merges them, writes nothing more, and ends in sync."""
        f = Folder()
        try:
            doc = D.Doc.parse(PARAS)
            drive = ModelDrive(doc)
            edited = PARAS.replace("Beta para", "Beta CHANGED para")
            f.put(edited, PARAS, doc.export())
            before = md2gdoc.state_path(f.md).read_bytes()
            export = drive.export

            def fails(doc_id):
                if drive.batches:
                    raise TimeoutError("the read after the write")
                return export(doc_id)

            drive.export = fails
            with self.assertRaises(TimeoutError):
                f.run(drive, "sync")
            self.assertEqual(md2gdoc.state_path(f.md).read_bytes(), before)
            self.assertIn("CHANGED", drive.doc.export())
            drive.export = export
            calls = len(drive.calls)
            code, out, err = f.run(drive, "sync")
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(f.md.read_text(encoding="utf-8"), edited)
            self.assertEqual([c for c in drive.calls[calls:] if c in WRITES], [])
            code, out, err = f.run(drive, "sync")
            self.assertIn("in sync", out)
        finally:
            f.close()


# ---- The record: every file edit of the tool layer through the writer on the model

def record_rows():
    """(case, edit, its kind, the file after the edit, the case's file, the model's Doc of the raw layer's import, or
    of the raw layer's Doc edit made first for F61 to F66, and 0.1.0's outcome: its exit and how it wrote)."""
    import test_roundtrip as T
    for cid, c in T.RECORDS.items():
        raw = (c.get("raw") or {}).get("observed") or {}
        imp = raw.get("import") or {}
        if "documents.get" not in imp:
            continue
        for eid, e in sorted(((c.get("tool") or {}).get("observed") or {}).get("file_edits", {}).items()):
            s = e.get("sync")
            if "file_before_sync" not in e or not isinstance(s, dict):
                continue
            calls = [x.get("call") for x in s.get("traffic", []) if isinstance(x, dict)]
            was = (s.get("exit"), "whole replace" if "update" in calls else "requests" if "batch_update" in calls
                   else "nothing written")
            at = imp
            if (e.get("edit") or {}).get("with_doc"):
                d = (raw.get("edits") or {}).get(e["edit"]["with_doc"]["id"]) or {}
                if "after" not in d or "error" in d or "documents.get" not in d["after"]:
                    continue
                at = d["after"]
            yield cid, eid, e["edit"].get("kind", ""), D.text_of(e["file_before_sync"]), D.text_of(c["input"]), \
                D.get_of(at["documents.get"]), D.text_of(at["export"]), D.text_of(imp["export"]), was


def record_outcome(module, row, folder: Folder) -> str:
    cid, eid, kind, edited, file_text, get, export, imported, was = row
    if "inlineObjects" in get:
        return "not modelled: an image in the Doc"
    doc = D.Doc.of(get, export)
    if doc.export() != export:
        return "not modelled: the model's export is not the recorded one"
    drive = ModelDrive(doc)
    folder.put(edited, file_text, imported, footer=md2gdoc.split_footer(file_text, "doc-1")[1] is not None)
    try:
        code, out, err = folder.run(drive, "sync")
    except Exception as e:  # noqa: BLE001 - counted, never hidden
        return f"crash {type(e).__name__}"
    how = way(drive, 0, code)
    if how in ("requests", "literal") and code == 0:
        if left(export, file_text, folder.md.read_text(encoding="utf-8"), drive.doc.export()):
            return how + ", the Doc not as the file"
    return how


class Record(unittest.TestCase):
    """Every recorded file edit of the tool layer, synced on the model of the Doc Google's import made of the
    case's file (rules 2 as the take-over leaves it), against 0.1.0's recorded outcome. Held by (0.1.0's way, the
    writer's way) and with MD2GDOC_ROUNDTRIP_ALL over every edit, else a fixed sample of 300.

    Of the 1,958: 825 by requests and 14 by the literal form, where 0.1.0 replaced the Doc 462 times; 866 by the
    whole replace, each announced with its reason; 161 write nothing, the Doc showing no change (a soft break, an
    HTML block's blank line, a link's title), where 0.1.0 replaced the Doc 107 times; 17 conflicts, each 0.1.0's too
    (F62, both sides changed one line); 75 the model does not hold (an image, or an export it does not give). No
    exit 3, and no Doc that reads otherwise than the file after a write by requests, compared since the third repair
    at the level of `held` (white space and all), which moved no count; since the fifth repair with no fallback to
    readings where the Doc read otherwise than the file before the write (`left`), which held 126 of them by
    readings alone. The fifth repair moved 2 from requests to the whole replace, HT-557 F01 and F03: Google's import
    cut the file's paragraph in two at its line break, and requests wrote the change into one part and left the
    other, the Doc then holding its last words twice (`_cut`). The fourth repair moved 8 from requests to
    the whole replace, an insert of a class of character no recorded insert holds (`_insert_classes`): a comma, an
    apostrophe or another punctuation mark (AL-001 F15, EM-521 F01 and F03, EN-001 F03, TX-003 F01 and F03), a
    symbol (MA-001 F03), a letter beyond ASCII (TX-001 F03). Before the second repair: 837 by
    requests, 845 whole replace, 170 nothing; it moved 9 from nothing to the whole replace, 6 of FM-001's edits of its
    front matter, which the Doc holds as a rule and a heading, and 3 that put two spaces in a line or a code span (a
    line joined to the next, CS-001, CS-503 F06 and LI-512 F07), which no case shows Google folding; and 2 from
    requests, a tab put in a line (TX-002 F03), which the Doc keeps, and two spaces (PA-002 F07). Before the first
    repair: 1,197 by requests, 454 whole replace, 201 nothing; it moved 360 from requests to the whole replace, 274
    of them a code block written line by line, whose delete of a whole line's text or of a line with the break before
    it no recorded case proves (the record deletes in the first line, after its mark), 23 a code span put on words
    at a paragraph's end, 17 a paragraph made a `-` item, which createParagraphBullets makes `*`, 15 words added at
    the end of an item, a heading or a quote, 9 a heading's level, 4 an untick of a real tick, the rest other shapes
    no case proves; and 31 that wrote nothing then replaced, a code block's language (27) and a list's bullet or
    number (4)."""

    ALL = {
        ('0.1.0 exit 0 nothing written', 'not modelled: an image in the Doc'): 1,
        ('0.1.0 exit 0 nothing written', 'nothing written'): 35,
        ('0.1.0 exit 0 nothing written', 'requests'): 4,
        ('0.1.0 exit 0 nothing written', 'whole replace'): 16,
        ('0.1.0 exit 0 requests', 'literal'): 5,
        ('0.1.0 exit 0 requests', 'not modelled: an image in the Doc'): 8,
        ('0.1.0 exit 0 requests', "not modelled: the model's export is not the recorded one"): 4,
        ('0.1.0 exit 0 requests', 'nothing written'): 17,
        ('0.1.0 exit 0 requests', 'requests'): 351,
        ('0.1.0 exit 0 requests', 'whole replace'): 156,
        ('0.1.0 exit 0 whole replace', 'literal'): 9,
        ('0.1.0 exit 0 whole replace', 'not modelled: an image in the Doc'): 16,
        ('0.1.0 exit 0 whole replace', "not modelled: the model's export is not the recorded one"): 46,
        ('0.1.0 exit 0 whole replace', 'nothing written'): 107,
        ('0.1.0 exit 0 whole replace', 'requests'): 453,
        ('0.1.0 exit 0 whole replace', 'whole replace'): 656,
        ('0.1.0 exit 2 nothing written', 'exit 2'): 17,
        ('0.1.0 exit 2 nothing written', 'nothing written'): 2,
        ('0.1.0 exit 2 nothing written', 'requests'): 17,
        ('0.1.0 exit 2 nothing written', 'whole replace'): 38,
    }
    SAMPLE = {
        ('0.1.0 exit 0 nothing written', 'not modelled: an image in the Doc'): 1,
        ('0.1.0 exit 0 nothing written', 'nothing written'): 11,
        ('0.1.0 exit 0 nothing written', 'whole replace'): 3,
        ('0.1.0 exit 0 requests', 'literal'): 1,
        ('0.1.0 exit 0 requests', 'not modelled: an image in the Doc'): 3,
        ('0.1.0 exit 0 requests', 'requests'): 58,
        ('0.1.0 exit 0 requests', 'whole replace'): 22,
        ('0.1.0 exit 0 whole replace', 'not modelled: an image in the Doc'): 1,
        ('0.1.0 exit 0 whole replace', "not modelled: the model's export is not the recorded one"): 7,
        ('0.1.0 exit 0 whole replace', 'nothing written'): 16,
        ('0.1.0 exit 0 whole replace', 'requests'): 60,
        ('0.1.0 exit 0 whole replace', 'whole replace'): 106,
        ('0.1.0 exit 2 nothing written', 'exit 2'): 3,
        ('0.1.0 exit 2 nothing written', 'nothing written'): 1,
        ('0.1.0 exit 2 nothing written', 'requests'): 2,
        ('0.1.0 exit 2 nothing written', 'whole replace'): 5,
    }

    def test_the_record(self):
        rows = list(record_rows())
        if not EVERYTHING:
            rows = random.Random(66).sample(rows, 300)
        folder = Folder()
        got = collections.Counter()
        try:
            for row in rows:
                got[(f"0.1.0 exit {row[8][0]} {row[8][1]}", record_outcome(md2gdoc, row, folder))] += 1
        finally:
            folder.close()
        self.assertEqual(dict(got), self.ALL if EVERYTHING else self.SAMPLE)


if __name__ == "__main__":
    unittest.main()
