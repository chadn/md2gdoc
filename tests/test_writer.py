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
  case's file, by R6's way against 0.1.0's recorded outcome. `AsUsersRunIt`: the record's Doc edits and file edits
  through `init`, `sync`, the edit, `sync` and `sync`, as a user runs them with md2gdoc.TAKE_OVER on.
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
import copy
import difflib
import functools
import io
import itertools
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
HOLE_SAID = md2gdoc.HOLE.split("{}")[1]  # how a hole the design names ends its words since PT-087, not "hole W2"
W6_SAID = re.compile(r"in its literal form[^.]*" + re.escape(HOLE_SAID))  # hole W6's words, each beside a literal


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
        # no batch of md2gdoc's puts in the code mark, which Google drops from an insert (PT-066 plan step 6): held
        # here on every run the tests make on the model, the record's every edit among them
        assert not md2gdoc._code_mark_sent(requests), "a batch put in U+E907"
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


def _notes_last(hs: list) -> list:
    """`holds`' units with each footnote definition moved after the rest, in its order."""
    note = [re.match(r"\[\^[^\]\s]+\]:", "".join(t[0] for t in r[1])) is not None and r[0][0] == "para" for r, _ in hs]
    return [u for u, n in zip(hs, note) if not n] + [u for u, n in zip(hs, note) if n]


def left(doc_before: str, file_before: str, file_after: str, doc_after: str) -> str | None:
    """What is wrong with the Doc after a write, compared unit for unit at the level of `held` with what the write
    should leave (the fourth repair, item 5), or None: the file's readings; and beyond them, a unit the file did not
    change holds what the Doc held of it, and a changed one the Doc's own (a code block's language, a list's bullet,
    an image, white space first or last) but the file's where its kind changed, a bullet item made a number too, its
    white space runs the file's where the Doc and the file agreed on them before; a new one what the
    file holds, but a new item's list, which the Doc's list before it gives. So a Doc that held a unit otherwise than
    the file from the start (CB-215: an info string of
    200 characters, which Google drops; LI-001: `-` items Google shows as `*`) is held to its own, never read by
    readings alone. And a Doc that did not read as the file before the write (Google's import made a code block in an
    item one at the left margin, or a line break two paragraphs; or a Doc edit the same sync carried) is held the same
    way, with no fallback to readings alone (the fifth repair, item 5): the Doc's units are paired with the file's
    before the write, one for one where they can be; a unit the file did not change, or a run of the Doc's units that
    stood for the file's unchanged ones, is the Doc's own, reading and all; one the file changed reads as the file's
    after, in the kind the Doc gave it where the file kept its kind; a run of the Doc's that stood for units the file
    changed is the file's units after. A footnote's definition stands last on each side, where Google's export
    writes it whatever the file's order (FN-001). A block the Doc holds in the tool's literal form is read as the
    file's paragraph and block where the file holds them, as md2gdoc reads it (`as_blocks`, PD-005 R6)."""
    got, after, before, doc = (_notes_last(holds(t)) for t in (md2gdoc.as_blocks(doc_after, file_after), file_after,
                                                               file_before, md2gdoc.as_blocks(doc_before, file_before)))
    literal = {md2gdoc.reading(x[1]) for x in md2gdoc._literal_at(md2gdoc.units(file_before)[0],
                                                                  md2gdoc.units(doc_before)[0]).values()}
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
                j = j1 + i - i1
                if i in one and md2gdoc._loose_lost(before[i][1], after[j][1], i, j, rb, ra):
                    # an item kept that lost its blank line with all before it back to no item (the live run's
                    # D7 (a)): the Doc's, tight as the file's
                    rd_, e = doc[one[i]]
                    want.append((rd_, (after[j][1][0], *e[1:])))
                elif i in one and doc[one[i]][0] in literal and doc[one[i]][1] == before[i][1] != after[j][1]:
                    # a block the Doc held in the tool's literal form, as the file held it, whose language a person
                    # changed in the Doc and the sync carried, its reading kept: the file's now (PT-066 step 7)
                    want.append((doc[one[i]][0], after[j][1]))
                elif i in one and before[i][1][0][:1] == ("item",) == after[j][1][0][:1] and \
                        doc[one[i]][1][0] == before[i][1][0] and before[i][1][0][1] != after[j][1][0][1]:
                    # an item whose character alone the file changed, `- a` to `* a`, which the reading does not hold:
                    # the edited unit, the file's now, its blank line the Doc's (PT-066 plan step 6's remainder)
                    rd_, e = doc[one[i]]
                    want.append((rd_, (after[j][1][0], *e[1:])))
                elif i in one:
                    want.append(doc[one[i]])
                elif i in runs and all(x in kept for x in range(i, runs[i][0])):
                    want += runs[i][1]
                want += beside[i]
        elif tag == "replace" and i2 - i1 == j2 - j1:
            for i, (ra_, f1), fresh in zip(range(i1, i2), after[j1:j2], new):
                if i in one:  # the Doc's unit changed: in the Doc's place in a list or a quote, its kind the file's
                    rd_, e = doc[one[i]]
                    f0 = before[i][1] if rb[i] == rd_ else None
                    # (a code block's images are words of its lines, `held` reading them there: the file's)
                    want.append(((ra_[0][:3] + rd_[0][3:] if rb[i][0][3:] == ra_[0][3:] else ra_[0], ra_[1]), (
                        e[0] if rd_[0][:2] == ra_[0][:2] else f1[0],
                        f1[1] if f0 is not None and e[1] == f0[1] else None,
                        f1[2] if ra_[0][0] == "code" == rd_[0][0] else e[2], e[3])))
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


def looser(m=md2gdoc):
    """md2gdoc, or the module `m`, with PD-006's looser rule in force for the block (PROOF_RULE "looser"), as Chad
    may put it back by that word; rejected 2026-12-17, the strict rule is in force."""
    return mock.patch.object(m, "PROOF_RULE", "looser")


def exit_of(how: str) -> tuple[int, str]:
    """The exit a sync written the way `how` ends with: PD-006's refusal exit 3, any other way 0."""
    return (md2gdoc.EXIT_MOVED if how == "refused" else 0), how


def block_way(how: str, out: str, err: str) -> str:
    """`way`, with PD-006's two: a batch that rewrote a block, `block rewrite`, and its refusal, `refused`."""
    if how == "requests" and "a block rewrite of" in out:
        return "block rewrite"
    return "refused" if how == "exit 3" and md2gdoc.BLOCK_REFUSED in err else how


def _block_literal(r: dict, batch: list[dict]) -> bool:
    """Whether a request is a block's literal form as `_new_literal` writes it (PD-005 R6): an insert of a newline,
    then the lines of one code block, rule or quote, its literal form whole, and no request after it in the batch
    acting on the paragraphs it makes, as a new paragraph of the same words (`---` after an item, its bullet taken
    off) has; the requests before it act at later places of the Doc as read (R6, "The batch")."""
    text = r.get("insertText", {}).get("text", "")
    us = md2gdoc.units(text[1:] + "\n")[0] if text.startswith("\n") else []
    if len(us) != 1 or md2gdoc.literal_lines(us[0]) != text[1:].split("\n"):
        return False
    lo = r["insertText"]["location"]["index"]
    hi = lo + len(text.encode("utf-16-le")) // 2
    return not any(lo < (x.get("range") or {}).get("startIndex", -1) <= hi
                   for q in batch[next(k for k, q in enumerate(batch) if q is r) + 1:] for x in q.values())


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
                      re.search(r"\n\[[x-]\] ", r.get("insertText", {}).get("text", "")) or
                      _block_literal(r, last) for r in last)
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
    file has no CR (read as LF by every command), is of 1,500 characters at most (the nine longer files, up to
    900 kB, would make the default run too slow; `Record` takes them), and reads as the export, so that "the Doc reads
    as the file" is the check."""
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


# Recorded cases where a Doc edit made after the write is a conflict by design, not carried: the md holds what the
# gdoc does not in the unit the edit lands in, which R5's carry keeps by a conflict (`_carry_read`, "what only the md
# holds keeps the conflict"). Found by the fuzz of the kind row at PT-066 plan step 6, whose admitting EM-521 and
# ST-004 to `recorded_cases` moved its draws; the same trial (its seed, given this list of cases) faults the same at
# 32fc1ed, run in a worktree of it. Only that conflict is accepted: one, its markers around the row named
# (by its end, since an edit made first may change the row's first word)
KNOWN_CONFLICTS = {"TB-007": "| two | extra |"}  # the md's row with a third cell the gdoc's two columns lack


def _known_conflict(md: str, line: str) -> bool:
    """Whether the md holds one conflict, its markers around a line that ends with `line` on the md's side
    (`KNOWN_CONFLICTS`)."""
    m = re.fullmatch(r"(?s)(.*?)<<<<<<< [^\n]*\n(.*?)\n=======\n(.*?)\n>>>>>>> [^\n]*\n(.*)", md)
    return m is not None and any(x.endswith(line) for x in m.group(2).split("\n")) and \
        "<<<<<<<" not in m.group(1) + m.group(4)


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
    faults, files = [], folder.files()
    try:
        code, out, err = folder.run(drive, "sync")
    except Exception as e:  # noqa: BLE001 - counted, never hidden
        return names, "crash", [f"{type(e).__name__}: {e}"]
    how = block_way(way(drive, 0, code), out, err)
    if module.CONTROL.search(edited):  # a recorded file of a control character: R9 refuses it before any call (PT-088)
        if (code, drive.calls, folder.files()) != (md2gdoc.EXIT_MOVED, [], files) or \
                "holds a control character" not in err:
            faults.append(f"a file of a control character not refused before any call: exit {code} {err[:80]}")
        return names, "refused, a control character", faults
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
            if code3 == 2 and source == "recorded" and cid in KNOWN_CONFLICTS and _known_conflict(
                    folder.md.read_text(encoding="utf-8"), KNOWN_CONFLICTS[cid]):
                return names, how, faults  # the carry's conflict, as designed there (`KNOWN_CONFLICTS`)
            if code3 != 0 or "Edited" not in folder.md.read_text(encoding="utf-8"):
                faults.append(f"a Doc edit made next was not carried: exit {code3} {err3[:80]}")
            elif left(doc_before, edited, folder.md.read_text(encoding="utf-8"), drive.doc.export()):
                faults.append("after the Doc edit, " + left(doc_before, edited, folder.md.read_text(encoding="utf-8"),
                                                            drive.doc.export()))
            before, calls = folder.files(), len(drive.calls)
            code4, out4, _ = folder.run(drive, "sync")
            if code4 != 0 or "in sync" not in out4 or folder.files() != before:
                faults.append("the sync after the carried Doc edit was not quiet")
    elif how == "refused":  # PD-006's refusal: nothing sent to the Doc, the file and the state as they were
        if [c for c in drive.calls if c in WRITES] or folder.files() != files:
            faults.append(f"a refusal wrote: {drive.calls}")
    elif code == 0:
        faults.append("a whole replace, which a run given --replace alone sends since PD-006")
    else:  # a file's change alone, on a Doc the model holds: no conflict, no failed check is right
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
    row from one way to another shows; with MD2GDOC_WRITER_TABLE set it prints the table by row. Every refusal of
    PD-006 is a hole of PD-005 or a part not built, each named in WHOLE in md2gdoc.py, then the block's reason: they
    are the measure of what is left; no sync is a whole replace. A trial whose edit finds no place in its file is not
    counted."""

    N = 7000 if EVERYTHING else 700
    # By the Doc a sync starts from: a recorded case's (its file, Google's import of it), or a generated file's
    # (`Doc.parse`). Before this repair, every Doc was parse's, which then lacked Google's empty paragraphs between
    # blocks: 167 by requests, 2 literal, 245 whole replace, 3 nothing written (ALL: 1,614, 64, 2,571, 27). The
    # fourth repair (item 2: an insert's characters by class) moved most generated syncs that put in words to the
    # whole replace, since the generator's words hold an emoji, a combining mark, a joiner or a letter beyond ASCII,
    # which no recorded insert holds: before it 59 generated and 94 recorded by requests, 57 and 210 whole replace
    # (ALL: 568 and 904, 707 and 2,062). Stage 3a, the live measurements made rules (SHAPES and INSERT_PUNCTUATION
    # from the live run too, a new list's items under one bullet, the untick's pair, a link's address changed, a loose
    # list's first items deleted), moved 33 generated and 4 recorded syncs to requests (ALL: 248 and 54): before it
    # 13 and 88 (ALL: 73 and 842). Stage 3b, the live run's stage 2b made rules (a style or a link taken off and a
    # space a style spans, W11; new paragraphs after a block or first in the Doc, W2; new numbered items, W4; the
    # model's text style rules, M3), moved 4 generated and 49 recorded syncs to requests (ALL: 78 and 550, 2 of
    # them to the literal form): before it 46 and 92 (ALL: 321 and 896)
    # since the fourth live run's shapes, the strict rule in force (before: generated block rewrite 5, refused 51,
    # requests 61; recorded block rewrite 35, literal 6, refused 114, requests 150; under PD-006's looser rule,
    # rejected: generated 0, 46, 71, recorded 36, literal 9, 85, 170)
    WAYS = {"generated block rewrite": 4, "generated literal": 1, "generated nothing written": 1,
            "generated refused": 46, "generated requests": 67, "recorded block rewrite": 34, "recorded literal": 8,
            "recorded refused": 109, "recorded requests": 149}  # recorded 32 and 111 before the live run's L1
    # The eleventh repair moved trials 4312, 5338 and 6490 from a false exit 3 to requests; one recorded trial had
    # moved from requests to the whole replace in a pass after these totals were last run, the exit 3 hiding it.
    # The final breaker review's repair moved 1 recorded sync (ALL: 19) from requests to the whole replace: the
    # Doc's first unit deleted, the empty paragraph after it taken too, beside a block (`FinalBreakerRepair`).
    # PT-066 step 4's M5 moved 1 generated sync (ALL: 12 generated, 12 recorded) from the whole replace to requests:
    # each on a file with a heading right after a code block, which Google's import and `Doc.parse` put in the
    # closing mark's paragraph, now a unit of the Doc's own (`PairedUnits`). PT-066 step 4's plan step 4 (PD-006)
    # made every whole replace a refusal, and its split of an insert's classes from its place moved 6 generated and 2
    # recorded syncs from the whole replace to requests: before it 51 and 140 by requests, 66 and 163 whole replace
    # (ALL: 92 generated and 48 recorded; before it 411 and 1,439, 879 and 1,522). PT-066 plan step 6 (stage 4's
    # shapes, EM-521 and ST-004 read as Google's import and so two more of `recorded_cases`, which moves the draws of
    # the recorded trials) moved recorded ones: 161 refused and 142 by requests before it (ALL: 31 literal, 1,474
    # refused, 1,487 by requests). PT-066 plan step 7 (a new code block, rule or quote in its literal form after a
    # plain paragraph, `rule_literal_block`) moved 3 recorded syncs from refused to the literal form (ALL: 52). Its
    # step 6's remainder (the second live run's shapes by their rule, tests/test_docmodel.py `stage_rule`) moved 4
    # generated and 33 recorded syncs from refused to a block rewrite and 5 recorded ones to requests (ALL: 37, 332 and
    # 33, and 2 to the literal form). The third live run's green at a paragraph's end moved 1 recorded sync of ALL from
    # refused to a block rewrite. A table's rows put in and deleted (`rule_rows`) moved 5 generated and 4 recorded
    # syncs from refused, 6 to requests and 3 to a block rewrite (ALL: 71 and 23, 77 and 17). The fourth live run's
    # shapes, with 15 more recorded trials counted, 3,003 against 2,988 (ALL before: generated 39 block rewrite, 679
    # refused, 572 by requests; recorded 348 block rewrite, 84 literal, 1,020 refused, 1,536 by requests; under PD-006's
    # looser rule, rejected: generated 6, 608, 676; recorded 392, 90, 824, 1,695)
    WAYS_ALL = {"generated block rewrite": 42, "generated literal": 3, "generated nothing written": 25,
                "generated refused": 622, "generated requests": 626, "recorded block rewrite": 383,
                "recorded literal": 91, "recorded nothing written": 2, "recorded refused": 969,
                "recorded refused, a control character": 10,  # 979 refused before R9's refusal (PT-088)
                "recorded requests": 1548}  # recorded 367 and 1,001 before the live run's L1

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

    def test_only_the_named_conflict_is_known(self):
        """`KNOWN_CONFLICTS` accepts one conflict whose md side holds the named row, and no other (gate round 1)."""
        row = KNOWN_CONFLICTS["TB-007"]
        md = f"P.\n\n<<<<<<< api-edited\n| Name | Value |\n{row}\n=======\n| Name | Edited |\n>>>>>>> hand-edited\n"
        self.assertTrue(_known_conflict(md, row))
        self.assertFalse(_known_conflict(md.replace(row, "| one | two |"), row))  # another conflict
        self.assertFalse(_known_conflict(md + md, row))  # two
        self.assertFalse(_known_conflict("P.\n" + row + "\n", row))  # none

    def test_a_unit_s_kind_changed(self):
        table, faults = fuzz(md2gdoc, self.KIND_N, 11, pairs=False, rows=("a unit's kind changed",))
        self.assertEqual(faults[:5], [])
        self.assertGreater(sum(row["requests"] for row in table.values()), self.KIND_N // 10)


def print_table(table: dict) -> None:
    if os.environ.get("MD2GDOC_WRITER_TABLE"):
        ways = ("requests", "literal", "block rewrite", "refused", "whole replace", "nothing written", "exit 2",
                "exit 3", "crash")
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
    """PD-006: a change no request writes in place and no proven block rewrite writes is refused, exit 3, nothing
    sent, its reason said, with or without `edits_only`, which no longer changes how an edit is written; the whole
    replace is a run given --replace alone, which sends the file as written and says nothing first."""
    bad = []
    for argv, edits_only, said, code_wanted in ((("sync",), False, False, 3), (("sync",), True, False, 3),
                                                (("sync", "--replace"), True, False, 0), (("push",), False, False, 3)):
        f = Folder(m)
        try:
            doc = D.Doc.parse(PARAS)
            drive = Watching(doc)
            edited = "> A new first quote.\n\n" + PARAS  # hole W2, and a quote, which no request makes (a heading
            # first is a block rewrite since the fourth live run)
            f.put(edited, PARAS, doc.export(), **({"edits_only": True} if edits_only else {}))
            code, out, err = f.run(drive, *argv)
            if code != code_wanted:
                bad.append(f"{argv} edits_only={edits_only}: exit {code}, not {code_wanted}")
            elif code == 0 and ("a whole replace of the Doc: " + m.HOLE.format("a unit first in the Doc") in
                                getattr(drive, "said", "")) != said:
                bad.append(f"{argv}: announced before the write is {not said}")
            elif code == 0 and drive.sent != edited:
                bad.append(f"{argv}: the whole replace did not send the file as written")
            elif code == 3 and ([c for c in drive.calls if c in WRITES] or
                                 m.HOLE.format("a unit first in the Doc") not in err or m.BLOCK_REFUSED not in err):
                bad.append(f"{argv} edits_only={edits_only}: not PD-006's refusal: {drive.calls} {err[:120]}")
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
    """New words beside a style they must not take (R6, "Styles of new words"; EM-001 raw D01): PD-006's refusal,
    nothing written, never a word written bold that the file has plain."""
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
            if code != 0 and block_way(way(drive, 0, code), out, err) != "refused":
                bad.append(f"{edited!r}: exit {code} {err[:100]}")
            elif code == 0 and drive.known and holds(drive.doc.export()) != holds(edited):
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
        return code, block_way(way(drive, 0, code), out, err), err, drive, f.md.read_bytes().decode("utf-8",
                                                                                                    "surrogatepass")
    finally:
        f.close()


def rule_new_before(m) -> list[str]:
    """New paragraphs after a heading, a code block, a quote or a rule, and first in the Doc, by one insert of their
    words and the empty paragraph after at the start of the paragraph after (the live run's W2, both runs): by
    requests, the Doc as the file. Two new paragraphs there, which no run sent in one insert, PD-006's refusal; after a
    rule, under PD-006's looser rule (rejected), a block rewrite, its shapes proven in other places."""
    bad = []
    for block in ("## **Beta heading**", "```\nbeta = 1\n```", "> Beta quote.", "---", ""):
        before = "Alpha para.\n\n" + (block + "\n\n" if block else "") + "Gamma para.\n"
        for new, want, rule in (("Delta new words.\n\n", "requests", "strict"),
                                ("Delta one.\n\nEpsilon two.\n\n", "refused", "strict"),
                                *((("Delta one.\n\nEpsilon two.\n\n", "block rewrite", "looser"),) if block == "---"
                                  else ())):
            after = before.replace("Alpha para.\n\n", "") if not block else before.replace("Gamma", new + "Gamma")
            if not block:
                after = new + before
            with mock.patch.object(m, "PROOF_RULE", rule):
                code, how, err, drive, _ = synced(m, before, after)
            if (code, how) != exit_of(want) or want != "refused" and holds(drive.doc.export()) != holds(after):
                bad.append(f"{block!r} {new!r} ({rule}): exit {code}, {how}: {err[:120]}")
    return bad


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
    written are whole characters; and synced, the Doc reads as the file wherever the sync wrote by requests, and
    where it did not, PD-006's refusal says so."""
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
                if (code, how) not in ((0, "requests"), exit_of("refused")) or \
                        how == "requests" and holds(drive.doc.export()) != holds(after):
                    bad.append(f"{what}, {place!r} in {name}: exit {code}, {how}: {err[:100]}")
    return bad


def _live_lists(item: str, name: str, before: bool = False) -> list[list[tuple[str, str]]]:
    """For each run of a live measurement (tests/roundtrip/live), the Doc's list items after its first step that
    has a read after it, or with `before` as the run read the Doc before its steps: (words, list id)."""
    out = []
    for run in D.live_items()[item]["measurements"][name]["runs"]:
        read = run["before"] if before else next(s["after"] for s in run["steps"] if "after" in s)
        out.append([("".join(e.get("textRun", {}).get("content", "") for e in el["paragraph"]["elements"]).strip(),
                     el["paragraph"]["bullet"]["listId"]) for el in read["documents.get"]["body"]["content"]
                    if "bullet" in el.get("paragraph", {})])
    return out


def rule_untick(m) -> list[str]:
    """A real tick unticked in the file: R6's pair, the bullet taken off and made again over the item's words, one
    batch, which gives the item a list of its own (the live run's C5, every one of its four, both runs: read here
    from tests/roundtrip/live/item-C5.json). By requests for the first item of a list, the last and a list of one
    (`SHAPES`), and since PT-066 step 4 for one between two boxes (C5, E1 TL-001 F24, the fifth live run's K3; pilot
    12's TL-001, where Google kept the item in its list after a `createParagraphBullets` md2gdoc never sends, is no
    evidence, tests/test_docmodel.py `NOT_MD2GDOC_S`); PD-006's refusal for a nested one, hole W3's: its list's
    rewrite holds a nested item."""
    bad = []
    for name in D.live_items()["C5"]["measurements"]:
        for was, now in zip(_live_lists("C5", name, before=True), _live_lists("C5", name)):
            own = [words for words, lid in now if lid not in {x[1] for x in was}]
            if len(now) != len(was) or len(own) != 1 or len({lid for _, lid in now}) != min(2, len(now)):
                bad.append(f"live {name}: the lists before the untick {was}, after {now}")
    for before, want, says in (("Alpha para.\n\n- [x] Ticked one  \n- [ ] Open two\n\nEnd para.\n", "requests", ""),
                               ("Alpha para.\n\n- [ ] Open one  \n- [x] Ticked two\n\nEnd para.\n", "requests", ""),
                               ("Alpha para.\n\n- [x] Ticked one\n\nEnd para.\n", "requests", ""),
                               ("Alpha para.\n\n- [ ] Open one  \n- [x] Ticked two  \n- [ ] Open three\n\nEnd "
                                "para.\n", "requests", ""),
                               ("Alpha para.\n\n- [ ] Top one  \n  - [x] Nested two\n\nEnd para.\n", "refused",
                                m.HOLE.format("an untick of a nested item"))):
        after = before.replace("[x]", "[ ]")
        code, how, err, drive, _ = synced(m, before, after)
        if (code, how) != exit_of(want) or says not in err or \
                want == "requests" and holds(drive.doc.export()) != holds(after):
            bad.append(f"an untick ({want}, {says}): exit {code}, {how}: {err[:120]}")
    # A real tick that also shows the tool's literal, unticked: hole W1 in place, so its list written again (a block
    # rewrite, its shapes proven since the second live run)
    local = "Alpha para.\n\n- [x] Ticked one  \n- [ ] Open two\n\nEnd para.\n"
    f = Folder(m)
    try:
        drive = ModelDrive(D.Doc.parse("Alpha para.\n\n- [x] \\[x\\] Ticked one  \n- [ ] Open two\n\nEnd para.\n"))
        f.put(local.replace("[x]", "[ ]"), local, drive.doc.export())
        code, out, err = f.run(drive, "sync")
        if (code, block_way(way(drive, 0, code), out, err)) != (0, "block rewrite") or \
                holds(drive.doc.export()) != holds(local.replace("[x]", "[ ]")):
            bad.append(f"an untick beside the tool's literal: exit {code}, {way(drive, 0, code)}: {err[:120]}")
    finally:
        f.close()
    return bad


def rule_new_lists(m) -> list[str]:
    """A new bullet list after the last paragraph, by the live run's D5 (read here from
    tests/roundtrip/live/item-D5.json: one list of the items, every run): `insertText` of two newlines and its items,
    then one `createParagraphBullets` over all of them (stage 1 of the live run found the writer bulleting the first
    alone); `*` items by BULLET_DISC_CIRCLE_SQUARE, one to three of them, `-` items by DASH_PRESET, which D5 (c)
    measured giving `-` for two and three (one is a shape no case proves: PD-006's refusal, but under its looser rule,
    rejected, its shape over one paragraph proven after a paragraph's edge, stage 4); `+` items have no preset measured
    to give `+` (`held`), the refusal. A new box list goes by requests (pilot 14)."""
    bad = []
    for name in ("D5 (a) one item", "D5 (b) two items", "D5 (b) three items"):
        for run in _live_lists("D5", name):
            if len({x[1] for x in run}) != 1 or not 1 <= len(run) <= 3:
                bad.append(f"live {name}: the lists made are {run}")
    with looser(m):
        code, how, err, _, _ = synced(m, PARAS, PARAS + "\n- Delta item four\n")
    if (code, how) != (0, "requests"):
        bad.append(f"one new `-` item under the looser rule: exit {code}, {how}: {err[:120]}")
    for after, want, says in ((PARAS + "\n- Delta item four\n", "refused",
                               "has not yet seen Google apply the request it would need"),
                              (PARAS + "\n- Delta item four  \n- Epsilon item five\n", "requests", ""),
                              (PARAS + "\n- Delta item four  \n- Epsilon item five  \n- Zeta item six\n", "requests",
                               ""),
                              (PARAS + "\n* Delta item four\n", "requests", ""),
                              (PARAS + "\n* Delta item four  \n* Epsilon item five\n", "requests", ""),
                              (PARAS + "\n* Delta item four  \n* Epsilon item five  \n* Zeta item six\n", "requests",
                               ""),
                              (PARAS + "\n+ Delta item four  \n+ Epsilon item five\n", "refused",
                               "a new list of `+` items"),
                              (PARAS + "\n- [ ] Delta task four\n", "requests", "")):
        code, how, err, drive, _ = synced(m, PARAS, after)
        if (code, how) != exit_of(want) or says not in err or \
                want == "requests" and holds(drive.doc.export()) != holds(after):
            bad.append(f"{after[len(PARAS):]!r}: exit {code}, {how}: {err[:120]}")
        elif want == "requests" and len({p.bullet[0] for p in drive.doc.paras() if p.bullet}) != 1:
            bad.append(f"{after[len(PARAS):]!r}: the items are not one list")
    return bad


def rule_front_matter(m) -> list[str]:
    """Front matter, which Google's import reads as markdown (FM-001 raw: `---`, then a heading of its lines), is
    held by the Doc: a change of it is PD-006's refusal, nothing written, whose way out, `sync --replace`, sends the
    file. On the recorded Doc of FM-001's import, each of FM-001's recorded file edits synced, the Doc made by that
    whole replace as Google's import makes it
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
            how = block_way(way(drive, 0, code), out, err)
            first = m.units(edited)[0][0]  # the front matter, read as the markdown it is to Google's import
            changed = first["kind"] != ("front",) or google(first["src"]) != front
            fronts += changed and first["kind"] == ("front",)
            if changed and (code, how) != exit_of("refused") or code not in (0, 3) or code == 3 and (
                    how != "refused" or changed and first["kind"] == ("front",) and "the front matter" not in err):
                bad.append(f"{eid}: exit {code}, {how}: {err[:100]}")
                continue
            if how == "refused":  # a change of the front matter, or any other where the Doc's paragraphs do not
                code, out, err = f.run(drive, "sync", "--replace")  # read as its export's units: its way out
                how = way(drive, 0, code)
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
    """The comments over every whole replace of a state of rules 2 (sync and push given --replace, the one way to it
    since PD-006) and over R9's take-over (TAKE_OVER on): each comment on words the Doc still holds written again at
    them by the profile's user, its replies after it, the old one deleted where Google lets it (Ann's is not: it
    stays, with no anchor); a comment on words the file changed, or on none, stays in the list with no anchor; the
    line after the write says how many were and were not, with the words of each one not placed, as release A's
    `_write` says it. The same sync and push not given --replace are PD-006's refusal: every comment as it was."""
    bad = []
    edited = "> A new first quote.\n\n" + PARAS.replace("Alpha", "Omega")  # hole W2, a quote no request makes, and
    # Alpha's words gone (a heading first is a block rewrite since the fourth live run)
    for argv in (("sync",), ("push",)):
        f = Folder(m)
        try:
            drive = ImportingDrive(D.Doc.parse(PARAS))
            _commented(drive)
            was = json.dumps(drive.comments)
            f.put(edited, PARAS, drive.doc.export())
            code, out, err = f.run(drive, *argv)
            if (code, [c for c in drive.calls if c in WRITES], json.dumps(drive.comments)) != (3, [], was):
                bad.append(f"{argv}: exit {code}, not PD-006's refusal with every comment as it was: {err[:150]}")
        finally:
            f.close()
    for argv in (("sync", "--replace"), ("push", "--replace"), ("take-over",)):
        f = Folder(m)
        on = mock.patch.object(m, "TAKE_OVER", True)
        on.start()
        try:
            drive = ImportingDrive(D.Doc.parse(PARAS))
            if argv == ("take-over",):  # a state of rules 1, as every md2gdoc before release B made one
                f.md.write_text(PARAS, encoding="utf-8")
                with mock.patch.object(m, "TAKE_OVER", False):
                    code, out, err = f.run(drive, "init", "--no-footer")
                _commented(drive)
                code, out, err = f.run(drive, "sync", "--replace")  # the upgrade asked for (PT-089)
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
            put = (f"its {carried} comments put back, {len(unplaced)} not placed (on words the gdoc no longer holds"
                   if argv == ("take-over",) else
                   f"{carried} comments put back, {len(unplaced)} not placed (on words the Doc no longer holds")
            if f"{put}, or on none)" not in said or \
                    f"{len(unplaced)} comments could not be put back; they stay in the Doc's comment list without an " \
                    f"anchor: {'; '.join(repr(t) for t in unplaced)}" not in said:
                bad.append(f"{argv}: the line after the write does not say what became of the comments: {said[:200]}")
        finally:
            on.stop()
            f.close()
    return bad


def rule_link_beside(m) -> list[str]:
    """A link put on words one space from another link, and a link's address changed in place: Google gave the other
    link's words the new address once (LK-001 raw D27), where the model does not; the live run's C6 put a link on
    words one space after a link and changed a link's address over its whole words, and Google gave each link its
    own (read here from tests/roundtrip/live/item-C6.json, both runs), as the model does: both by requests. A link
    put on part of another link, the shape of D27, is never sent: it is written by its paragraph's rewrite, each link
    put on plain words (C6); under PD-006's looser rule (rejected), the old link taken off that part and the new one
    put on the plain words, in place, each proven in other places; in a heading PD-006's refusal."""
    bad = []
    one, two = "https://example.com/page-one", "https://example.com/page-two"
    for name, want in (("C6 a link one space from a link", [one, two]),
                       ("C6 a link's address changed in place", [two])):
        for run in D.live_items()["C6"]["measurements"][name]["runs"]:
            got = [(e["textRun"].get("textStyle", {}).get("link") or {}).get("url") for el in
                   run["steps"][0]["after"]["documents.get"]["body"]["content"]
                   for e in el.get("paragraph", {}).get("elements", []) if "textRun" in e]
            if [u for u in got if u] != want:
                bad.append(f"live {name}: the links after are {got}")
    for before, after, want in (("A line with [alpha link](https://example.com/one) in it.\n",
                                 "A line with [alpha link](https://example.com/two) in it.\n", "requests"),
                                ("A line with alpha [link](https://example.com/one) in it.\n",
                                 "A line with [alpha](https://example.com/two) [link](https://example.com/one) in "
                                 "it.\n",
                                 "requests"),
                                ("A line with [alpha link](https://example.com/one) in it.\n",
                                 "A line with [alpha](https://example.com/one) [link](https://example.com/two) in "
                                 "it.\n",
                                 "block rewrite"),
                                (("looser", "A line with [alpha link](https://example.com/one) in it.\n"),
                                 "A line with [alpha](https://example.com/one) [link](https://example.com/two) in "
                                 "it.\n",
                                 "requests"),
                                # in a heading no case put a link one space from another: LK-001 raw D27's shape
                                ("## **Head alpha [link](https://example.com/one) end**\n",
                                 "## **Head [alpha](https://example.com/two) [link](https://example.com/one) end**\n",
                                 "refused")):
        rule, before = before if isinstance(before, tuple) else ("strict", before)
        before, after = "Para one.\n\n" + before, "Para one.\n\n" + after
        with mock.patch.object(m, "PROOF_RULE", rule):
            code, how, err, drive, _ = synced(m, before, after)
        d27 = ("updateTextStyle", "link on", "para", "part", "plain", "link", "link")
        if (code, how) != exit_of(want) or want != "refused" and holds(drive.doc.export()) != holds(after) or \
                "## " in after and "Google gave the other words the new address" not in err or \
                any(d27 in m.request_shapes(D.Doc.parse(before).get(), b) for b in drive.batches):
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
    ("- Alpha\n\n- Beta\n", "- Alpha\n- Beta\n", True),  # taken out: the item before it kept (not D7 (a))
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
    record's raw layer shows Google's export of the two forms differing on is written, and where no request writes
    it in place, PD-006's refusal says so; the others write nothing. End to end for a code block's language."""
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
    if (code, how) != exit_of("refused") or "a code block's language" not in err:
        bad.append(f"a code block's language: exit {code}, {how}: {err[:100]}")
    # A new item the insert would make an item of the list before it with none of the file's blank line or bullet
    before = "Alpha para.\n\n- One item  \n- Two item\n\nEnd para.\n"
    for put, says in (("+ Three item", "a list's bullet or number"), ("\n- Three item", "a blank line between")):
        code, how, err, drive, _ = synced(m, before, before.replace("Two item\n", f"Two item\n{put}\n"))
        if (code, how) != exit_of("refused") or says not in err:
            bad.append(f"a new item {put!r}: exit {code}, {how}: {err[:100]}")
    return bad


# White space and the characters the reading folds, drops or keeps, each decided by the raw layer (PT-066 step 3,
# release B part 2a, the second repair, item 2): (what, the line before, after, the way, the evidence). `held`: the
# Doc holds it and no request writes it in place; `unproven`: a character no case shows Google keeping (b2-live.txt
# names each to measure); `nothing`: the Doc cannot show it; `requests`: in the reading, written by requests;
# `model`: in the reading, but of a class of character no recorded insert holds (md2gdoc.py `_insert_classes`). Each
# of `held`, `unproven` and `model` is PD-006's refusal, then sent by --replace; `rewritten`: no request writes it in
# place, and its paragraph's rewrite does, its shapes proven since the second live run; `control`: a control
# character, which R9 refuses before any call to Google (PT-088), so the writer never meets it in a file.
TAB, NBSP = "\t", "\u00a0"
WHITE = (
    ("a tab made a space", f"Mid{TAB}word.", "Mid word.", "rewritten", "TX-002 raw: a tab in a line kept"),
    ("a space made a tab", "Mid word.", f"Mid{TAB}word.", "held", "TX-002 raw"),
    ("a space made two", "Mid word.", "Mid  word.", "rewritten", "HT-004 raw: kept"),
    ("a space made a non-breaking one", "Mid word.", f"Mid{NBSP}word.", "rewritten", "TX-005, EN-001 raw: kept"),
    ("a space made a vertical tab", "Mid word.", "Mid\x0bword.", "control", "LE-589 raw: a line break"),
    ("a space made a form feed", "Mid word.", "Mid\x0cword.", "control", "live D1 (a): dropped by the import"),
    ("a space made U+0085", "Mid word.", "Mid\x85word.", "held", "live D1 (a): kept"),
    ("a space made U+2028", "Mid word.", "Mid\u2028word.", "held", "live D1 (a): kept"),
    ("a space made U+2029", "Mid word.", "Mid\u2029word.", "held", "live D1 (a): kept"),
    ("a space made U+2003", "Mid word.", "Mid\u2003word.", "rewritten", "live D1 (a): kept"),
    ("a space made U+202F", "Mid word.", "Mid\u202fword.", "held", "live D1 (a): kept"),
    ("a space made U+3000", "Mid word.", "Mid\u3000word.", "held", "live D1 (a): kept"),
    ("spaces at a paragraph's end", "Mid word.", "Mid word.   ", "nothing", "PA-009, TX-537 raw: dropped"),
    ("a paragraph's next line indented", "Mid\nword.", "Mid\n   word.", "nothing", "PA-004 raw: one line"),
    ("a space made a soft break", "Mid word.", "Mid\nword.", "nothing", "PA-001 raw: one line"),
    ("a space put before a soft break", "Mid\nword.", "Mid \nword.", "nothing", "PA-001, PA-009 raw"),
    ("U+0000 made U+FFFD", "Mid\x00word.", "Mid\ufffdword.", "nothing",
     "TX-008 raw: the import ends the Doc at U+0000, which markdown reads as U+FFFD"),
    # Kept by Google's import, and in no recorded insert (the fourth repair, item 2), `model` until the live run's D1
    # (c) put a format character and a character beyond U+FFFF in a paragraph by insertText, kept: by requests
    ("a zero-width space put in", "Mid word.", "Mid zw\u200bsp word.", "requests", "TX-005 raw, live D1 (c): kept"),
    ("a joiner put in", "Mid word.", "Mid zw\u200dj word.", "requests", "TX-005 raw, live D1 (c): kept"),
    ("direction marks put in", "Mid word.", "Mid a\u200eb\u200fc word.", "requests", "TX-006 raw: kept"),
    ("U+FEFF put in a line", "Mid word.", "Mid bom\ufeffmid word.", "requests", "TX-005 raw: kept"),
    ("a family joined by U+200D put in", "Mid word.", "Mid \U0001F468\u200d\U0001F469\u200d\U0001F467 word.",
     "requests", "TX-006, TX-523 raw, live D1 (c): kept"),
    ("a soft hyphen put in", "Mid word.", "Mid wo\u00adrd.", "requests", "live D2: kept"),
    # the live run's D2 measured England's flag, tags g, b, e, n, g; Scotland's s, c, t are in no case
    ("a flag of tag characters put in", "Mid word.",
     "Mid \U0001F3F4\U000E0067\U000E0062\U000E0073\U000E0063\U000E0074\U000E007F word.", "unproven",
     "no case: live D2 measured other tags"),
    ("U+2061 put in", "Mid word.", "Mid f\u2061x word.", "requests", "live D2: kept"),
    # a symbol no insert of the record or the live run holds: its class, in no shape of SHAPES
    ("a degree sign put in", "Mid word.", "Mid a \u00b0 b word.", "model", "no case: in no insert"),  # a
    # plus-minus sign until the fourth live run put one in (H3)
    ("U+0001 put in", "Mid word.", "Mid a\x01b word.", "control", "CB-310 raw: dropped from code"),
    ("the code mark U+E907 put in", "Mid word.", "Mid a\ue907b word.", "unproven", "TX-566 raw: dropped"),
    ("U+0001 put in a code line", "```\nx = 1\n```", "```\nx = 1\x01\n```", "control", "CB-310 raw: dropped"),
    ("a byte order mark first in the file", "Mid word.", "\ufeffMid word.", "nothing", "TX-009, TX-533 raw: dropped"),
)


def rule_white(m) -> list[str]:
    """Each line of WHITE, between two paragraphs, synced on the model: the way it is written, and for a change the
    Doc holds, PD-006's refusal naming what it writes, then the way out it names, `sync --replace`, after which the
    Doc, as Google's import makes it (`ImportingDrive`), holds the file's white space and the next sync writes
    nothing."""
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
            if want == "control":
                if (code, drive.calls) != (m.EXIT_MOVED, []) or "holds a control character" not in err:
                    bad.append(f"{what}: exit {code}, {drive.calls}: {err[:120]}")
                continue
            how = block_way(way(drive, 0, code), out, err)
            says = {"held": "white space the reading folds", "unproven": "a character no recorded case shows",
                    "model": "has not yet seen Google apply the request", "requests": "", "rewritten": ""}[want]
            if (code, how) != exit_of({"requests": "requests", "rewritten": "block rewrite"}.get(
                    want, "refused")) or says not in err:
                bad.append(f"{what}: exit {code}, {how}: {err[:120]}")
                continue
            if how == "refused" and f.run(drive, "sync", "--replace")[0] != 0:
                bad.append(f"{what}: sync --replace after the refusal")
                continue
            # At held's level where the model's import keeps the run (a tab, U+00A0, spaces); any other it makes one
            # space, which no case measures (b2-live.txt, D1): there the Doc is Google's, read as the file
            same = holds if want in ("requests", "rewritten") or \
                new.replace("Mid", "").replace("word.", "") in (TAB, NBSP, "  ") else readings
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
    not hold it), and the next sync quiet. And a new paragraph's tab, non-breaking space, two spaces or U+2003: by
    requests, as the live run's D1 (d) measured them."""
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
    # A new paragraph's tab, non-breaking space, two spaces or U+2003: in no recorded insert (the fourth repair,
    # item 2); the live run's D1 (d) put each in a new paragraph by insertText and Google kept it (read here from
    # tests/roundtrip/live/item-D1.json, both runs), as the model does: by requests, the Doc holding the file's
    for put in ("New\tpara four.", "New\u00a0para four.", "New  para four.", "New\u2003para four."):
        after = PARAS + "\n" + put + "\n"
        code, how, err, drive, _ = synced(m, PARAS, after)
        if (code, how) != (0, "requests") or holds(drive.doc.export()) != holds(after):
            bad.append(f"a new paragraph {put!r}: exit {code}, {how}: {err[:100]}")
    # Another space character, which D1 (a) shows the import keeping but no insert put in: the class `space` of
    # SHAPES is U+2003's alone, so WRITTEN_WHITE says which, and the rest is PD-006's refusal
    after = PARAS + "\nNew\u2002para four.\n"
    code, how, err, drive, _ = synced(m, PARAS, after)
    if (code, how) != exit_of("refused") or "U+2002 in the white space written" not in err:
        bad.append(f"a new paragraph with U+2002: exit {code}, {how}: {err[:100]}")
    for run in D.live_items()["D1"]["measurements"]["D1 (d) the classes as a new paragraph and a new item"]["runs"]:
        held_ = ["".join(e.get("textRun", {}).get("content", "") for e in el["paragraph"]["elements"])
                 for el in run["steps"][0]["after"]["documents.get"]["body"]["content"] if "paragraph" in el]
        for white in ("\t", "\u00a0", "  ", "\u2003"):
            if held_.count(f"a{white}b\n") != 2:  # a new paragraph and a new item
                bad.append(f"live D1 (d) run {run['run']}: {white!r} not kept in a new paragraph and a new item")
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

    def test_a_unit_the_doc_holds_in_two_is_refused(self):
        """HT-557's Doc, a paragraph Google's import cut in two at a line break: a change of the file's paragraph is
        not written in place (`_cut`), where requests wrote it into the first part and left the second, the Doc then
        holding its last words twice; since PD-006 it is refused, nothing written."""
        mine = "Para.\n\nAlpha line one<br>\nbeta line two\n\nEnd.\n"
        for edit in (("Alpha", "Zeta"), ("Alpha line one<br>\nbeta line two\n\n", "")):
            with self.subTest(edit=edit):
                f = Folder()
                try:
                    doc = D.Doc.parse("Para.\n\nAlpha line one\n\nbeta line two\n\nEnd.\n")
                    drive = ModelDrive(doc)
                    f.put(mine.replace(*edit), mine, doc.export())
                    code, out, err = f.run(drive, "sync")
                    self.assertEqual((code, block_way(way(drive, 0, code), out, err)), exit_of("refused"), err)
                    self.assertIn("the Doc holds in two or more", err)
                finally:
                    f.close()

    def test_a_cut_whose_rest_the_file_holds_beside_it(self):
        """The sixth repair, item 6: the review's plant c1 (`_cut`'s `j not in pairs` dropped) found no input that
        behaved otherwise. This one does, and shows the check wrong: the rest of the cut paragraph reads as the
        file's next paragraph, so `pair` pairs the two and the cut went unseen; requests wrote the file's change
        into the first part and left the rest, the Doc then holding "beta line two" twice where the file holds it
        once, at exit 0. A neighbour of the Doc's paired or not is the rest now: not in place, and since PD-006 not
        by the paragraph's block either (`_rewrite_block`): refused."""
        mine = "Para.\n\nAlpha line one<br>\nbeta line two\n\nbeta line two\n"
        f = Folder()
        try:
            doc = D.Doc.parse("Para.\n\nAlpha line one\n\nbeta line two\n\nbeta line two\n")
            drive = ModelDrive(doc)
            f.put(mine.replace("Alpha", "Zeta"), mine, doc.export())
            code, out, err = f.run(drive, "sync")
            self.assertEqual((code, block_way(way(drive, 0, code), out, err)), exit_of("refused"), err)
            self.assertIn("the Doc holds in two or more", err)
        finally:
            f.close()


def _on_live(item: str, name: str, edited: str, run: int = 0):
    """`sync` of the file `edited` on the model of the Doc a live measurement's run read first (tests/roundtrip/live),
    the measurement's file the state's last text: (exit, the way, stderr, the drive)."""
    m = D.live_items()[item]["measurements"][name]
    read = m["runs"][run]["before"]
    drive = ModelDrive(D.Doc.of(D.get_of(read["documents.get"]), D.text_of(read["export"])))
    f = Folder()
    try:
        f.put(edited, D.text_of(m["input"]), D.text_of(read["export"]))
        code, out, err = f.run(drive, "sync")
        return code, block_way(way(drive, 0, code), out, err), err, drive
    finally:
        f.close()


def _paragraphs(read: dict) -> list[str]:
    return ["".join(e.get("textRun", {}).get("content", "") for e in el["paragraph"]["elements"])
            for el in read["documents.get"]["body"]["content"] if "paragraph" in el]


class LiveRules(unittest.TestCase):
    """The rules the live run's measurements decide (PT-066 step 3, stages 3a and 3b), each read from its item file
    under tests/roundtrip/live, and the writer held to it on the model of the Doc Google made."""

    def test_d7_a_loose_list_s_items_deleted(self):
        """D7 (a): `P.`, `a` and `b` deleted, the loose item `c` after them: Google left `c` a list of its own with
        no empty line, as the model and the closing check have it; the writer deletes them by requests, and its Doc
        is Google's. D7 (b): a loose item deleted, the next stands behind its empty paragraph, the export's blank
        line the Doc's whatever the file says: not in place (`plan_b`'s last rule), PD-006's refusal."""
        m = D.live_items()["D7"]["measurements"]["D7 (a) P., a and b deleted"]
        edited = D.text_of(m["input"]).replace("P.\n\n* a\n* b\n\n", "")
        for k, run in enumerate(m["runs"]):
            google = D.text_of(run["steps"][0]["after"]["export"])
            self.assertNotIn("* a", google)
            self.assertIn("* c", google)
            code, how, err, drive = _on_live("D7", "D7 (a) P., a and b deleted", edited, k)
            self.assertEqual((code, how), (0, "requests"), err)
            self.assertEqual(drive.doc.export(), google)
        m = D.live_items()["D7"]["measurements"]["D7 (b) b deleted"]
        for run in m["runs"]:
            self.assertEqual(D.text_of(run["steps"][0]["after"]["export"]).split("\n")[-3:], ["     ", "     ", "2. c"])
        for edited in (D.text_of(m["input"]).replace("1. b\n", ""), D.text_of(m["input"]).replace("\n\n1. b", "")):
            code, how, err, _ = _on_live("D7", "D7 (b) b deleted", edited)
            self.assertEqual((code, how), exit_of("refused"))
            self.assertIn("blank line", err)

    def test_d8_a_blank_line_between_a_bullet_and_a_box(self):
        """D8 (a): Google's import keeps a blank line between a bullet and a box of one file character, an empty
        paragraph the export writes as an indented blank line (files 1, 3, 4, 5), and none where the file has none
        (file 2). No request was measured writing it, so its change alone was the announced whole replace, as D8b
        ran it, both runs of every file (`held`'s "apart"), and is PD-006's refusal since."""
        ms = D.live_items()["D8"]["measurements"]
        for n in range(1, 6):
            for run in ms[f"D8 (a) {n}"]["runs"]:
                self.assertEqual(_paragraphs(run["before"]).count("\n"), 3 if n != 2 else 2, n)
        for name, m in D.live_items()["D8b"]["measurements"].items():
            for run in m["runs"]:
                self.assertEqual((run["steps"][0]["way"], run["steps"][0]["why"]), (
                    "whole replace", "a change the Doc holds beyond the words and no request writes (a blank line "
                                     "between two items)"), name)
                self.assertTrue(run["steps"][1]["quiet"], name)
        name = "D8 (b) 1 the blank line taken out"
        edited = D.text_of(D.live_items()["D8b"]["measurements"][name]["runs"][0]["steps"][0]["file_before"])
        code, how, err, _ = _on_live("D8b", name, edited)
        self.assertEqual((code, how), exit_of("refused"))
        self.assertIn("a blank line between two items", err)

    def test_d6_white_space_first_or_last_in_a_new_unit(self):
        """D6 (a): white space typed by insertText first and last in a paragraph, a heading, an item, a cell and a
        quote is kept and exported as it stands, as the model gives it; D6 (b): Google's import makes a non-breaking
        space there a plain one and drops a tab and two spaces. The export of such white space reads back in forms
        the closing check does not hold for every unit (a heading's two last spaces after its `**`, an item's two
        first ones in its marker), so a new unit with it is not written in place (`held`), the coarser rule: PD-006's
        refusal; a whole replace, given --replace, makes Google's import of it, which holds none of it as the file
        has it: the reading drops it, so nothing of the file's reading is lost."""
        for run in D.live_items()["D6"]["measurements"]["D6 (b) imported"]["runs"]:
            got = _paragraphs(run["before"])
            for words in (" Alpha para words.\n", "Beta heading words\n", "Gamma item words \n",
                          "Quote words here.\n"):
                self.assertIn(words, got)
        code, how, err, _, _ = synced(md2gdoc, PARAS, PARAS + "\n\u00a0New para four.\n")
        self.assertEqual((code, how), exit_of("refused"))
        self.assertIn("white space at a unit's start or end", err)

    def test_d1_the_white_space_google_keeps(self):
        """D1 (a): Google's import keeps every white space the reading folds that a line can hold (U+0085, U+2028,
        U+2029, U+2000 to U+200A, U+202F, U+205F, U+3000, U+1680, a tab beside a line break) and drops a form feed:
        none is folded to a plain space, so a change of one stays a change of the Doc (WHITE)."""
        for run in D.live_items()["D1"]["measurements"]["D1 (a) imported"]["runs"]:
            got = _paragraphs(run["before"])
            self.assertIn("Q01 ab\n", got)
            for line in ("Q02 a\x85b", "Q03 a\u2028b", "Q04 a\u2029b", "Q06 a\u202fb", "Q07 a\u205fb",
                         "Q08 a\u3000b", "Q09 a\u1680b", "Q10 a\t\x0bb"):
                self.assertIn(line + "\n", got)
            self.assertIn("Q05 " + " ".join("a" + chr(c) + "b" for c in (0x2003, *range(0x2000, 0x2003),
                                                                         *range(0x2004, 0x200B))) + "\n", got)

    def test_m7_a_key_appended_once(self):
        """M7 (a): the `read_gap` line taken out of the config file the first sync wrote; the next command appended
        it with its comment line a second time (both runs). `ensure_config` now gives the file the tool writes, but
        `avoid_whole_replace`, an option added after the live run (PT-063), which it appends as it appends any."""
        m = D.live_items()["M7"]["measurements"]["M7 (a) written, read back, a key lacking"]
        later = f"# {md2gdoc.OPTIONS['avoid_whole_replace'][2]}\navoid_whole_replace: true\n"
        for run in m["runs"]:
            steps = {s["step"]: s for s in run["steps"]}
            own, lacking = D.text_of(steps["write"]["config_after"]), D.text_of(steps["a key lacking"]["config"])
            self.assertEqual(own, md2gdoc.config_text().replace(later + "# avoid_whole_replace: false\n", ""))
            self.assertEqual(D.text_of(steps["read back"]["config_after"]).count("# seconds between"), 2)
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "config.yaml"
                path.write_text(lacking, encoding="utf-8")
                md2gdoc.ensure_config(path)
                self.assertEqual(path.read_text(encoding="utf-8"), own + later)
                path.write_text(lacking + "# a line of the person's own\n", encoding="utf-8")
                md2gdoc.ensure_config(path)
                self.assertTrue(path.read_text(encoding="utf-8").endswith(
                    "# a line of the person's own\n" + later + "# seconds between the two exports of a read, 2 to 60\n"
                    "read_gap: 2\n"))


    # ---- stage 3b: the live run's stage 2b (M1, M2, M3, C4, W1 to W9, W11) made rules

    def _same_as_google(self, item: str, name: str, edited: str | None = None, requests: bool = True) -> None:
        """Each run of a measurement: its file edit (`file_after`, else the export Google gave after its first step)
        synced on the model of the Doc that run read first goes by requests, the Doc then exporting as Google's did
        after that step; with `requests`, the very batch the run sent."""
        m = D.live_items()[item]["measurements"][name]
        for k, run in enumerate(m["runs"]):
            step = run["steps"][0]
            text = edited or (D.text_of(m["file_after"]) if "file_after" in m else
                              D.text_of(step["after"]["export"]) + "\n")
            code, how, err, drive = _on_live(item, name, text, k)
            self.assertEqual((code, how), (0, "requests"), f"{name}: {err}")
            last = [s for s in run["steps"] if "after" in s][-1 if "file_after" in m else 0]
            self.assertEqual(drive.doc.export(), D.text_of(last["after"]["export"]), name)
            if requests:
                sent = list(drive.batches[0])
                if "weightedFontFamily taken off" in name:  # since the third live run, the span's green goes after it
                    reset = sent.pop()["updateTextStyle"]
                    self.assertEqual((reset["textStyle"], reset["fields"]), ({}, ",".join(md2gdoc.RESET_TEXT)), name)
                self.assertEqual(sent, step["requests"], name)

    def _refused(self, item: str, name: str, edited: str, why: str) -> None:
        """PD-006's refusal, which since PT-066's plan step 4 stands where the announced whole replace stood, its
        reason `why` said."""
        code, how, err, _ = _on_live(item, name, edited)
        self.assertEqual((code, how), exit_of("refused"), f"{name}: {err}")
        self.assertIn(why, err, name)

    def test_m1_the_writer_s_combinations(self):
        """M1 (a) to (j): every combination the writer sends in one batch that the record never held, each on two
        cases, both runs: the writer plans the very batch the run sent, and the Doc is Google's after it. M1 (e), the
        untick pair beside the tool's `[x] `, is the model's as Google's (`Proof`), and the writer keeps it the whole
        replace (`_box`)."""
        for name, m in D.live_items()["M1"]["measurements"].items():
            if "file_after" in m:
                self._same_as_google("M1", name)

    def test_c4_a_heading_a_box_list_and_two_paragraphs_beside_a_block(self):
        """C4: `##` put on the paragraph after a heading or a code block and then `###`, a new box list before an
        empty paragraph or a code block, two new paragraphs in one insert: by requests, Google's Doc after each."""
        for name, m in D.live_items()["C4"]["measurements"].items():
            self._same_as_google("C4", name, requests=len(m["runs"][0]["steps"]) == 1)

    def test_w2_new_paragraphs_after_a_block_or_first(self):
        """W2: a new paragraph after a heading, a code block, a table, a quote and a rule, and one first in the Doc,
        each by one insert of its words and the empty paragraph after it at the start of the paragraph after, both
        runs, the Doc Google's (`_new_before`). Not in place: a heading made a paragraph (the run's Doc read otherwise
        than the file after it), written by its block's rewrite; CB-024's code block deleted (Google refused the
        batch, both runs), by the rewrite too; and, PD-006's refusal since, the Doc's last paragraph deleted, and a
        paragraph after an image, which the model does not hold."""
        ms = D.live_items()["W2"]["measurements"]
        for name in ms:
            if name.startswith(("W2 a new paragraph after a", "W2 a paragraph first")) and "image" not in name:
                self._same_as_google("W2", name)
        name = "W2 a heading made a paragraph, HD-001"  # by its block's rewrite since the second live run
        after = D.text_of(ms[name]["file_after"])
        code, how, err, drive = _on_live("W2", name, after)
        self.assertEqual((code, how, holds(drive.doc.export())), (0, "block rewrite", holds(after)), err)
        name = "W2 a code block deleted that a code block follows, CB-024"
        self.assertTrue(all("error" in run["steps"][0] for run in ms[name]["runs"]))
        code, how, err, _ = _on_live("W2", name, D.text_of(ms[name]["file_after"]))  # not that delete: the rewrite,
        self.assertEqual((code, how), (0, "block rewrite"), err)  # which leaves the break before the next block (B1)
        name = "W2 the Doc's last paragraph deleted, PA-001"
        self._refused("W2", name, D.text_of(ms[name]["file_after"]), "the Doc's last paragraph deleted")
        name = "W2 a new paragraph after an image, IM-001"
        code, how, _, _ = _on_live("W2", name, D.text_of(ms[name]["file_after"]))
        self.assertEqual((code, how), exit_of("refused"))
        # a new paragraph before one the file changes too, by the rewrite of both; two new paragraphs in one insert,
        # which no run sent: the refusal
        name = "W2 a new paragraph after a heading, HD-001"
        after = D.text_of(ms[name]["file_after"])
        edited = after.replace("Para after the block.", "Para after the blok.")
        code, how, err, drive = _on_live("W2", name, edited)
        self.assertEqual((code, how, holds(drive.doc.export())), (0, "block rewrite", holds(edited)), err)
        self._refused("W2", name, after.replace("Delta para words.", "Delta para words.\n\nOmega words."),
                    "has not yet seen Google apply the request")

    def test_w2_the_footer_created_or_removed_is_left_as_the_gdoc_has_it(self):
        """W2, the footer created on a Doc with none (item 4 of stage 3b): the requests plan_b planned before stage 3a
        made one list of the first item alone, and the link line, written as plain words, exports escaped
        (`https\\:`), so md2gdoc read no footer after it and its removal planned nothing, both runs. Stage 3a's one
        list of every new item mends the first; the second would need a link put on words no run measured. So the
        footer created and the footer removed were the announced whole replace (`_planned`), and are since PD-006
        the footer's block, refused while its rewrite needs a request no run proves: the gdoc's footer left as it is,
        said so, and the rest of the change written (gate round 1). Since the fourth live run's shapes, the footer
        created is written by its block; its removal is still refused so."""
        m = D.live_items()["W2"]["measurements"]["W2 the footer created on a Doc with none, then removed, PA-001"]
        for run in m["runs"]:
            export = D.text_of(run["steps"][0]["after"]["export"])
            self.assertIn("\nhttps\\://docs.google.com/document/d/", export)
            self.assertEqual(export.count("\n* "), 1)
            self.assertIsNone(md2gdoc.split_footer(export, "0" * 44)[1])
            self.assertEqual([s.get("no_place") is not None for s in run["steps"][1:]], [True, True])
        read = m["runs"][0]["before"]
        text = D.text_of(m["input"])
        for footer, state in ((True, False), (False, True)):
            drive = ModelDrive(D.Doc.of(D.get_of(read["documents.get"]), D.text_of(read["export"])))
            f = Folder()
            try:
                local = md2gdoc.with_footer(text, md2gdoc.footer_now(f.md, "https://docs.google.com/document/d/"
                                                                            "doc-1/edit")) if state else text
                if state:  # the Doc holds the footer as the whole replace wrote it, Google's import of the file
                    drive = ModelDrive(D.Doc.parse(local, exact=False))
                f.put(local.replace("Alpha", "Omega") if not state else text.replace("Alpha", "Omega"), local,
                      drive.doc.export(), footer=footer)
                code, out, err = f.run(drive, "sync")
                if footer:  # created: its block written with the rest
                    self.assertEqual((code, block_way(way(drive, 0, code), out, err)), (0, "block rewrite"), err)
                    self.assertIsNotNone(md2gdoc.split_footer(drive.doc.export(), "doc-1")[1])
                    self.assertIn("Omega", drive.doc.export())
                    continue
                # removed: the footer's block refused (gate round 1), the gdoc's footer left as it is, the rest written
                self.assertEqual((code, way(drive, 0, code)), (0, "requests"), err)
                self.assertIn("the gdoc's footer is left as it is", err)
                self.assertIn("Omega", drive.doc.export())
            finally:
                f.close()

    def test_w4_a_new_numbered_item(self):
        """W4: a new item after the first, before the last and at the end of a `1.` list, a list starting at 5 and a
        `1)` list, by the insert of its words after the numbered item before it, Google numbering it and those after
        it, both runs (the insert at the next item's start the run sent there, the same Doc); an item's words
        changed, by requests as before."""
        for name, m in D.live_items()["W4"]["measurements"].items():
            self._same_as_google("W4", name, requests="before the last" not in name)
        name = "W4 LI-002 a new item at the end"  # a new numbered list: not measured, so refused; PD-006's looser rule
        # (rejected) writes it by a block rewrite, its requests proven elsewhere
        edited = D.text_of(D.live_items()["W4"]["measurements"][name]["input"]) + "\n1. A new list.\n"
        self._refused("W4", name, edited, "a new numbered item")
        with looser():
            code, how, err, drive = _on_live("W4", name, edited)
        self.assertEqual((code, how), (0, "block rewrite"), err)
        self.assertEqual(holds(drive.doc.export()), holds(edited))

    def test_w11_a_style_or_a_link_taken_off(self):
        """W11: bold, italic, strikethrough, the code font and a link taken off words not just inserted, each by the
        one `updateTextStyle` the run sent, both runs, Google's Doc after it. Taken off new words put in their run,
        Google's Doc too where the plan's shapes are proven, else PD-006's refusal (`unproven`): the writer's
        smallest change keeps a letter the run's word replaced, a shape no run sent."""
        for name in D.live_items()["W11"]["measurements"]:
            if "not just inserted" in name:
                self._same_as_google("W11", name)
            else:
                m = D.live_items()["W11"]["measurements"][name]
                code, how, err, drive = _on_live("W11", name, D.text_of(m["runs"][0]["steps"][0]["after"]["export"])
                                                 + "\n")
                if how in ("requests", "block rewrite"):
                    self.assertEqual(code, 0, err)
                    self.assertEqual(drive.doc.export(), D.text_of(m["runs"][0]["steps"][0]["after"]["export"]))
                else:
                    self.assertEqual((code, how), exit_of("refused"), err)
                    self.assertIn("has not yet seen Google apply the request", err)

    def test_held_refused(self):
        """What stage 2b measured not safe, or the model does not hold, is not written in place, PD-006's refusal: an
        item nested or brought out, a new item at another depth and a bullet made a box (W3, both candidates; the
        nested untick, which the run left three open boxes at the first level, is a block rewrite since L3);
        a table's columns (W5: two request kinds the writer does not send, which the model gives as Google
        did since PT-066 step 4's plan step 3; its rows are written, `test_rows_as_the_live_run_wrote_them`);
        a Doc holding a footnote (W8: the footnote's segment
        is not modelled, and the export's definitions are no unit of the Doc's); and a `<br>` in an item or a cell,
        which the reading drops between two words, so requests wrote them as one word and the closing check refused
        the write (exit 3), and Google's import makes it a hard break, which its export of a cell writes as a raw
        U+000B (W8, both runs)."""
        for name, m in D.live_items()["W3"]["measurements"].items():
            edited = D.text_of(m["runs"][0]["steps"][0]["after"]["export"]) + "\n"
            code, how, err, drive = _on_live("W3", name, edited)
            if name.endswith("of a bullet list made a box, leading tabs"):  # every item of it a box, as the run left
                self.assertEqual((code, how, drive.doc.export() + "\n"), (0, "block rewrite", edited), err)  # them
                continue
            if "a nested ticked item unticked" in name:  # the run left three open boxes at the first level, a task list
                # of three items put back into its box, as the fourth live run's L3 proved since PT-066 step 3
                self.assertEqual((code, how, drive.doc.export() + "\n"), (0, "block rewrite", edited), err)
                continue
            self.assertEqual((code, how), exit_of("refused"), name)
        w5 = [s for s in D.live_shared()[1] if s[0].startswith("live W5 ") and "made bold" not in s[0]]
        self.assertEqual(len(w5), 16)
        self.assertTrue(all(D.outcome(s) == "same" for s in w5))
        self.assertEqual({k for s in w5 for r in s[4] for k in r if "Table" in k} & set(md2gdoc.WRITER_KINDS),
                         {"insertTableRow", "deleteTableRow"})
        name = "W5 TB-001 a column added and filled"
        self._refused("W5", name, D.text_of(D.live_items()["W5"]["measurements"][name]["runs"][0]["steps"][0]
                                          ["after"]["export"]).replace(":----", "---") + "\n",
                      md2gdoc.HOLE.format("a column added or deleted"))
        for name in ("W8 a footnote's words changed, FN-001", "W8 a footnote deleted without its paragraph, FN-001"):
            m = D.live_items()["W8"]["measurements"][name]
            code, how, _, _ = _on_live("W8", name, D.text_of(m["runs"][0]["steps"][0]["after"]["export"]) + "\n")
            self.assertEqual((code, how), exit_of("refused"), name)
        m = D.live_items()["W8"]["measurements"]["W8 a hard break in a cell, TB-001"]
        for run in m["runs"]:
            self.assertIn("| alpha cell\x0bsecond line | one |", D.text_of(run["steps"][0]["after"]["export"]))
        self._refused("W8", "W8 a hard break in a cell, TB-001",
                    D.text_of(m["input"]).replace("alpha cell |", "alpha cell<br>second line |"), "a hard break")
        m = D.live_items()["W8"]["measurements"]["W8 a hard break in an item, LI-001"]
        self._refused("W8", "W8 a hard break in an item, LI-001",
                    D.text_of(m["input"]).replace("Alpha item one", "Alpha item one<br>second line"), "a hard break")


    def test_rows_as_the_live_run_wrote_them(self):
        """W5's rows, added and filled and deleted, in two columns and in three: md2gdoc sends the very requests the
        live run sent (a row's words the last cell first), and the Doc is Google's."""
        for name, m in D.live_items()["W5"]["measurements"].items():
            if "row" not in name:
                continue
            step = m["runs"][0]["steps"][0]
            code, how, err, drive = _on_live("W5", name, D.text_of(step["after"]["export"]) + "\n")
            self.assertEqual((code, how), (0, "requests"), err)
            self.assertEqual(drive.batches, [step["requests"]], name)
            self.assertEqual(D.shape(drive.doc.get()), D.shape(D.get_of(step["after"]["documents.get"])), name)


class KnownGapHeadingBold(unittest.TestCase):
    """Words written into a heading whose words are bold are not bold in the Doc: Google gave words put in at a
    delete's place in a heading no bold (the live run's C3 on HD-005, both runs; the model does so since stage 3a),
    and the writer, reading every heading bold as the export writes it, sets none. The export still shows the whole
    heading bold, so the reading, the closing check and the next sync are as the file; the Doc shows the new words
    plain beside bold ones. Pinned so that a change shows."""

    def test_new_words_in_a_bold_heading(self):
        m = D.live_items()["C3"]["measurements"]["C3 HD-005"]
        for run in m["runs"]:
            after = run["steps"][0]["after"]
            self.assertEqual(D.text_of(after["export"]).split("\n")[2], "## **Alpha heading zeta**")
            runs = [(e["textRun"]["content"], e["textRun"].get("textStyle", {}).get("bold")) for el in
                    after["documents.get"]["body"]["content"] for e in el.get("paragraph", {}).get("elements", [])
                    if "Alpha" in e.get("textRun", {}).get("content", "") or e.get("textRun", {}).get("content") ==
                    "zeta"]
            self.assertEqual(runs, [("Alpha heading ", True), ("zeta", None)])
        edited = D.text_of(m["input"]).replace("here", "zeta")
        code, how, err, drive = _on_live("C3", "C3 HD-005", edited)
        self.assertEqual((code, how), (0, "requests"), err)
        self.assertIn("## **Alpha heading zeta**", drive.doc.export())
        zeta = next(p for p in drive.doc.paras() if "zeta" in p.text)
        self.assertEqual([D._style(s).get("bold") for u, s, _ in zeta.atoms if u in "zeta"][-4:], [None] * 4)


class KnownGapDocWhite(unittest.TestCase):
    """Known gap, pinned: a tab or a non-breaking space a person types in the Doc is not carried into the file. The
    reading folds it into a space, so the carry sees no change; the Doc keeps it (`rule_doc_white`), the file keeps
    its space; a whole replace drops it, and PD-006's refusal, which names the whole replace as its way out, says
    so. When it is fixed, this test fails and goes."""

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

    def test_a_whole_replace_drops_it_and_the_refusal_says_so(self):
        """The fifth repair, item 6: a non-breaking space a person typed first or last in a heading, which the
        model's paragraphs read otherwise than its export's units, so a file edit of the heading is not written in
        place (34 of the confirmation review's 240 edge probes): PD-006's refusal, which says how many such
        characters the Doc holds beyond the file, which its way out, `sync --replace`, drops; that sends the file's
        heading without it. A Doc without them says nothing of it. A tab first, under PD-006's looser rule (rejected),
        is kept and the edit written in place."""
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
                if ws == TAB:  # under the looser rule, on a gdoc and a folder of their own
                    g, tabbed = Folder(), ModelDrive(_edged(EDGE_DOC, "Head", ws, side))
                    try:
                        g.put(after, EDGE_DOC, tabbed.doc.export())
                        with looser():
                            code, out, err = g.run(tabbed, "sync")
                    finally:
                        g.close()
                    self.assertEqual((code, block_way(way(tabbed, 0, code), out, err)), (0, "requests"), err)
                    self.assertIn(TAB + "Zfirst one", "".join(p.text for p in tabbed.doc.paras()))
                code, out, err = f.run(drive, "sync")
                self.assertEqual((code, block_way(way(drive, 0, code), out, err)), exit_of("refused"), err)
                self.assertEqual("; the Doc holds 1 tab or non-breaking space character more than the file, which it "
                                 "drops. Not in place: " in err, bool(says), err)
                self.assertEqual(f.run(drive, "sync", "--replace")[0], 0)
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
            self.assertEqual((code, block_way(way(drive, 0, code), out, err)), exit_of("refused"), err)
            self.assertIn("; the Doc holds 1 tab or non-breaking space character more than the file, which it drops",
                          err)
        finally:
            f.close()


class KnownGapDocTab(unittest.TestCase):
    """Known gap, pinned: a tab a person types first in a Doc paragraph is read as an indented code block, since
    Google's export writes it as it stands (`\tAlpha`, which markdown reads as code). Typed since the last sync, the
    sync is a conflict, "the Doc changed what kind of block the unit is", the Doc's side the line with its tab; typed
    before it, a file edit in that paragraph is not written in place, the Doc's paragraphs reading otherwise than
    its export's units (a code against a para): PD-006's refusal, whose way out, `sync --replace`, writes the file's
    line without the tab. When it is fixed, this test fails and goes."""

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
            self.assertEqual((code, block_way(way(drive, 0, code), out, err)), exit_of("refused"), err)
            self.assertIn("(a code against a para)", err)
            self.assertEqual(f.run(drive, "sync", "--replace")[0], 0)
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
    the read and the write is never overwritten, on every path that replaces, a run given --replace since PD-006:
    exit 3, nothing sent; the next sync carries the edit into the file. A change no request writes in place, run
    without --replace, is PD-006's refusal before any write: exit 3, nothing sent."""
    bad = []
    hole = "> A new first quote.\n\n" + PARAS  # hole W2: a quote first in the Doc, which no request makes (a
    # heading first is a block rewrite since the fourth live run)
    for argv, edited in ((("sync",), hole), (("sync", "--replace"), PARAS.replace("Alpha", "Omega")),
                         (("push",), hole), (("push", "--replace"), PARAS.replace("Alpha", "Omega"))):
        f = Folder(m)
        try:
            doc = D.Doc.parse(PARAS)
            drive = PersonDrive(doc)
            f.put(edited, PARAS, doc.export())
            before = md2gdoc.state_path(f.md).read_bytes()
            code, out, err = f.run(drive, *argv)
            if code != 3 or "update" in drive.calls or md2gdoc.state_path(f.md).read_bytes() != before or \
                    (md2gdoc.BLOCK_REFUSED in err) != (argv[-1] != "--replace"):
                bad.append(f"{argv}: exit {code}, {drive.calls.count('update')} replaces: {err[:100]}")
                continue
            if argv == ("sync", "--replace"):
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
    """A column added to a table: hole W5, PD-006's refusal (its table's rewrite is not built), never the first cells
    of each row written."""
    before = "Alpha para.\n\n| a | b |\n| :---- | :---- |\n| c | d |\n\nEnd para.\n"
    after = "Alpha para.\n\n| a | b | x |\n| :---- | :---- | :---- |\n| c | d | y |\n\nEnd para.\n"
    code, how, err, drive, _ = synced(m, before, after)
    if (code, how) != exit_of("refused") or m.HOLE.format("a column added or deleted") not in err:
        return [f"a column added: exit {code}, {how}: {err[:100]}"]
    return []


def rule_kept_apart(m) -> list[str]:
    """A unit deleted between two paragraphs, or two items, that it kept apart (a heading has no empty paragraph
    beside it, so the two would join by a hard break): hole W2; and a new paragraph after bold words, which would
    take their bold (R6, "Styles of new words"): hole W11; each PD-006's refusal until the live run, which says its
    own reason, so a guard that another one shadows still shows."""
    bad = []
    for before, after, says in (
            ("Alpha para one.\n\n# **Head**\n\nBeta para two.\n", "Alpha para one.\n\nBeta para two.\n",
             m.HOLE.format("a unit deleted between two paragraphs or items it kept apart")),
            ("Alpha para **one**\n\nBeta para two.\n", "Alpha para **one**\n\nNew para.\n\nBeta para two.\n",
             m.HOLE.format("new words after a style they must not take"))):
        code, how, err, drive, _ = synced(m, before, after)
        if (code, how) != exit_of("refused") or says not in err:
            bad.append(f"{after!r}: exit {code}, {how}: {err[:120]}")
    return bad


def rule_kind_beside_list(m) -> list[str]:
    """A paragraph after a list, a blank line between, made a box: Google's export writes every box `- [ ]`, so the
    box reads loose after a `-` list and tight after a `*` one, whatever character the file gives it
    (`_exported_mark`). Before the eleventh repair the first was a false exit 3 (fuzz trials 4312, 5338 and 6490 of
    the every-case run), and the second exit 0 with the file read loose and the Doc tight; from the eleventh repair
    they went by requests. Since the final breaker review's repair, which found a box after a box list one empty
    paragraph away a false exit 3 (`FinalBreakerRepair`), no measurement covers a list that near, so it was the
    announced whole replace, and since PD-006 its block's rewrite: refused, nothing written. What the closing check
    expects of such
    a Doc, which the model of a Doc cannot parse, is held directly: a plan with no change expects each unit of its
    export as it reads, the box loose after a `-` list, as the export writes both `-`."""
    bad = []
    for items, made in (("- Beta item  \n- Gamma item", "- [ ] "), ("- Beta item  \n    \n- Gamma item", "- [ ] "),
                        ("- Beta item  \n- Gamma item", "* [ ] "), ("* Beta item  \n* Gamma item", "* [ ] "),
                        ("* Beta item  \n* Gamma item", "- [ ] "), ("- [ ] Beta task  \n- [ ] Gamma task", "* [ ] ")):
        before = f"Alpha para.\n\n{items}\n\nDelta para.\n"
        after = before.replace("Delta para.", made + "Delta para.")
        code, how, err, drive, _ = synced(m, before, after)
        if (code, how) != exit_of("refused") or "a paragraph made an item beside a list it would join" not in err \
                or [c for c in drive.calls if c in WRITES]:
            bad.append(f"{after!r}: exit {code}, {how}: {err[:120]}")
    for export in ("Alpha para.\n\n- Beta item  \n- Gamma item\n\n- [ ] Delta para.",
                   "Alpha para.\n\n* Beta item  \n* Gamma item\n\n- [ ] Delta para."):
        E = m.units(export)[0]
        own = [(r, (h[0][:4], *h[1:]) if h[0][:1] == ("item",) else h) for r, h in zip(map(m.reading, E), m.held(E))]
        if m._Plan(E, {}).expected() != own:
            bad.append(f"{export!r}: a plan with no change expects the Doc otherwise than it reads")
        for made in ("- [ ] ", "* [ ] "):  # and the file's box, by either character, reads as the export's
            text = export.replace("- [ ] ", made) + "\n"
            if m.held(m.units(text)[0])[-1][0][:4] != m.held(E)[-1][0][:4]:
                bad.append(f"{text!r}: the box's blank line read otherwise than in the Doc's export")
    return bad


def rule_footer_link(m) -> list[str]:
    """The footer on a Doc whose last line is the Doc's own address (R8's first clause): a word changed in the file
    writes it, and the footer's time, by requests. The tool writes that line bare and Google's import makes it a
    link, which the export shows as `[address](address)`: read against that, the bare line was a link taken off,
    hole W11, and every such write the whole replace (the live run's M8, read here from
    tests/roundtrip/live/item-M8.json: both measurements, both runs)."""
    bad = []
    for name, m8 in D.live_items()["M8"]["measurements"].items():
        for run in m8["runs"]:
            if run["steps"][0].get("why") != "hole W11 of PD-005: a style or a link taken off words":
                bad.append(f"live {name} run {run['run']}: {run['steps'][0].get('way')} {run['steps'][0].get('why')}")
    f = Folder(m)
    try:
        link = "https://docs.google.com/document/d/doc-1/edit"
        lines = [m.FOOTER_MARK + "2026-01-01 10:00am UTC", f"`{m.repo_path(f.md)}`", link]
        doc_text = m.with_footer(PARAS, lines[:2] + [f"[{link.replace(':', chr(92) + ':')}]({link})"])
        drive = ModelDrive(D.Doc.parse(doc_text, exact=False))
        after = PARAS.replace("Beta para", "Beta line")
        f.put(after, PARAS, drive.doc.export(), footer=True)
        code, out, err = f.run(drive, "sync")
        got = drive.doc.export()
        if (code, way(drive, 0, code)) != (0, "requests") or "Beta line two." not in got or "2026-01-01" in got or \
                f"]({link})" not in got:
            bad.append(f"the footer's link the Doc's own: exit {code}, {way(drive, 0, code)}: {err[:120]}")
    finally:
        f.close()
    return bad


# ---- PD-006's block layer (PT-066 step 4, plan step 4): a change no request writes in place is written by rewriting
# the smallest block that holds it, in one batch, else refused, exit 3, nothing written; the whole replace is reached by
# --replace alone. Of its recipes' shapes, SHAPES holds those the two live runs proved (tests/test_docmodel.py
# `stage_rule`), so a sync of each case below but `BLOCK_PROVEN`'s is a refusal; with every shape taken as proven
# (`_shapes_taken`), the same sync shows the recipe on the model of a Doc

BLOCK_CASES = (  # (what, the file and the Doc before, the file after): each written in place by no request
    ("a list's bullet changed (M4a)", "Alpha para.\n\n- **one** item\n- two item\n\nOmega para.\n",
     "Alpha para.\n\n* **one** item\n* two item\n\nOmega para.\n"),
    ("the gdoc's last paragraph deleted (M3)", "Alpha para.\n\nBeta para.\n", "Alpha para.\n"),
    ("a heading made a paragraph (W2)", "# Alpha head\n\nBeta para.\n", "Alpha head\n\nBeta para.\n"),
    ("everything deleted", "Alpha para.\n\n- one item\n", ""),
)
# Of BLOCK_CASES, those whose rewrite's shapes are all proven since PT-066 plan step 6 (stage 4's B1 CB-001 F41):
# written by the block rewrite as they stand. The others hold a shape no live run sent, or, a whole list made `*`, one
# the rule does not admit (E2 sent it only in steps the model did not take); under PD-006's looser rule (rejected) a
# heading made a paragraph too, its shapes proven in other places (`FourthLiveRun`)
BLOCK_PROVEN = {"everything deleted"}
# A new code block, which no request makes since Google drops the code mark from an insert (PT-066 plan step 6,
# `NEW_CODE_BLOCK`): refused, every shape taken as proven or not; after a heading, where no literal form is measured
# (PT-066 plan step 7: after a plain paragraph it is written in its literal form, `rule_literal_block`)
NEW_CODE = ("a new code block (M6)", "# Alpha head\n\nOmega para.\n",
            "# Alpha head\n\n```\nx = 1\n```\n\nOmega para.\n")


def _shapes_taken(m):
    """Every request shape taken as proven, as plan step 5's live run is to prove the block rewrite's: not a proof,
    a look at what the recipe writes on the model."""
    return mock.patch.object(m, "proven", lambda shape: True)


def rule_block_rewrite(m) -> list[str]:
    """Each of BLOCK_CASES, with every shape taken as proven, is one batch that rewrites its block: exit 0, said as a
    block rewrite, the Doc then reads as the file at the level of `held`, and the next sync is quiet; the batch sets
    back every paragraph and text field the writer never sets (gate round 1, finding 4: RESET_PARAGRAPH, and
    RESET_TEXT) where what the block's text goes into holds any, a bullet or a style, and sends neither where it holds
    none, so that no request is sent that changes nothing."""
    bad = []
    for what, before, after in BLOCK_CASES:
        f = Folder(m)
        try:
            with _shapes_taken(m):
                drive = ModelDrive(D.Doc.parse(before, exact=False))
                f.put(after, before, drive.doc.export())
                code, out, err = f.run(drive, "sync")
                again = f.run(drive, "sync") if code == 0 else (None, "", "")
            sent = [next(iter(r.values())).get("fields") for r in (drive.batches or [[]])[0]]
            if (code, way(drive, 0, code)) != (0, "requests") or "a block rewrite of" not in out or \
                    holds(drive.doc.export()) != holds(after) or again[0] != 0 or "in sync" not in again[1] or \
                    (",".join(m.RESET_PARAGRAPH) in sent, ",".join(m.RESET_TEXT) in sent) != (
                        "list" in what or what == "everything deleted", "list" in what):
                bad.append(f"{what}: exit {code}, {way(drive, 0, code)}: {(out + err)[:160]}; then {again[1][:60]}")
        finally:
            f.close()
    return bad


def rule_block_refused(m) -> list[str]:
    """Each of BLOCK_CASES as it stands, its rewrite's shapes not proven: PD-006's refusal, exit 3, the block and the
    reason named in plain words, no request's shape and no decision's id (gate round 1, finding 7), nothing sent to
    the Doc, the file and the state as they were; those of BLOCK_PROVEN written by the block rewrite. A new code block
    (NEW_CODE) refused the same way, its reason `NEW_CODE_BLOCK`, every shape taken as proven or not."""
    bad = []
    for (what, before, after), taken in [(c, False) for c in BLOCK_CASES] + [(NEW_CODE, False), (NEW_CODE, True)]:
        f = Folder(m)
        try:
            drive = ModelDrive(D.Doc.parse(before, exact=False))
            f.put(after, before, drive.doc.export())
            files = f.files()
            with _shapes_taken(m) if taken else contextlib.nullcontext():
                code, out, err = f.run(drive, "sync")
            if what in BLOCK_PROVEN:
                if code != 0 or "a block rewrite of" not in out or holds(drive.doc.export()) != holds(after):
                    bad.append(f"{what}: exit {code}, {drive.calls}: {(out + err)[:160]}")
                continue
            reason = m.NEW_CODE_BLOCK if what == NEW_CODE[0] else "has not yet seen Google apply in that place"
            if code != 3 or m.BLOCK_REFUSED not in err or reason not in err or \
                    "PD-00" in err or " paragraph, " in err or \
                    [c for c in drive.calls if c in WRITES] or f.files() != files:
                bad.append(f"{what}: exit {code}, {drive.calls}: {(out + err)[:160]}")
        finally:
            f.close()
    return bad


# PT-066 plan step 7: a new code block, rule or quote in its literal form (PD-005 R6, `_new_literal`): its source lines
# as paragraphs of text, by one insert at the end of the plain paragraph before it, where pilot 9 and the live run's W6
# measured it; read back as the md's block where the md holds it (`_literal_at`). Each export as W6 and pilot 9 gave it
LITERAL_BEFORE = "Para before the block.\n\nPara after the block.\n"
LITERAL_CASES = (  # (what, the md after, the export after the sync)
    ("a code block before a paragraph", "Para before the block.\n\n```python\nqq = 1\n```\n\nPara after the block.\n",
     "Para before the block.  \n\\`\\`\\`python  \nqq \\= 1  \n\\`\\`\\`\n\nPara after the block."),
    ("a rule last", LITERAL_BEFORE + "\n---\n", "Para before the block.\n\nPara after the block.  \n\\---"),
    ("a quote last", LITERAL_BEFORE + "\n> Delta quote words\n",
     "Para before the block.\n\nPara after the block.  \n\\> Delta quote words"),
)
LITERAL_REFUSED = (  # (what, the md before, the md after): no literal form measured there, so PD-006's refusal
    ("after a heading", "# Alpha head\n\nOmega para.\n", "# Alpha head\n\n---\n\nOmega para.\n"),
    ("after a code block", "Alpha para.\n\n```\nx = 1\n```\n", "Alpha para.\n\n```\nx = 1\n```\n\n---\n"),
    ("after a style it would take", "Alpha **bold**\n", "Alpha **bold**\n\n---\n"),
    ("after a paragraph of two lines", "Alpha  \nbeta.\n", "Alpha  \nbeta.\n\n---\n"),
    ("a code block holding a blank line", "Alpha para.\n", "Alpha para.\n\n```\nx = 1\n\ny = 2\n```\n"),
    ("a code line opening with a space", "Alpha para.\n", "Alpha para.\n\n```\n x = 1\n```\n"),
    ("a fence of tildes", "Alpha para.\n", "Alpha para.\n\n~~~\nx = 1\n~~~\n"),
    ("a quote two deep", "Alpha para.\n", "Alpha para.\n\n> > deep\n"),
    ("two blocks at once", "Alpha para.\n", "Alpha para.\n\n---\n\n> two\n"),
    ("a rule spelled `***`, never measured", "Alpha para.\n", "Alpha para.\n\n***\n"),
    ("a code line holding a mark pilot 9 and 11 did not measure", "Alpha para.\n", "Alpha para.\n\n```\nf(x)\n```\n"),
)
# A person's edit inside the code block's literal that no longer reads as the md's block, a style or a link on its
# words among them (the gate's review of plan step 7, finding 1): a conflict, the edit on its gdoc side
LITERAL_STOPPED = (  # (what, the edit: a style's field and value on `1` of `qq = 1`, or text typed; the edit's mark)
    ("bold put on a word", ("bold", {"bold": True}), "**1**"),
    ("italic put on a word", ("italic", {"italic": True}), "*1*"),
    ("strikethrough put on a word", ("strikethrough", {"strikethrough": True}), "~~1~~"),
    ("a link put on a word", ("link", {"link": {"url": "https://example.com/"}}), "[1](https://example.com/)"),
    ("`{` typed in a code line", ("qq = 1", "qq = {1"), "{1"),
    ("a blank line put in", ("qq = 1", "qq = 1\n"), "qq \\= 1\n\n"),
    ("the empty paragraph after it deleted", ("```\n\nPara after", "```\nPara after"), "\\`\\`\\`  \nPara after"),
    ("a line typed after the fence", ("```\n\nPara after", "```\nmore words\n\nPara after"), "more words"),
)
# An md edit of a literal or beside it, from LITERAL_MD: (what, what is replaced, by what, whether E4 measured it); any
# other is refused, hole W6 (the gate's review of plan step 7, finding 2)
LITERAL_MD = ("# Head\n\nPara zero.\n\nPara before.\n\n```python\nqq = 1\nrr = 2\n```\n\nPara after.\n\n"
              "Para last.\n")
LITERAL_BESIDE = (
    ("a word of a line changed", "qq = 1", "qq = 7", True),
    ("a word of each line changed", "qq = 1\nrr", "zz = 1\nss", True),
    ("a word of the joined paragraph changed", "Para before.", "Para there.", True),
    ("a word of both changed", "before.\n\n```python\nqq = 1", "there.\n\n```python\nqq = 5", True),
    ("a paragraph put in before the joined paragraph", "Para before.", "New words.\n\nPara before.", True),
    ("a paragraph put in after the literal", "Para after.", "New **words**.\n\nPara after.", True),
    ("the paragraph right before the joined one deleted", "Para zero.\n\n", "", False),  # no empty one before it
    ("the paragraph right after the literal deleted", "Para after.\n\n", "", True),
    ("a paragraph put in between the two", "before.\n\n```", "before.\n\nMid.\n\n```", False),
    ("a heading put in after the literal", "Para after.", "## New\n\nPara after.", False),
    ("an item put in before the joined paragraph", "Para before.", "- New\n\nPara before.", False),
    ("a line added", "rr = 2", "rr = 2\nss = 3", False),
    ("a line deleted", "qq = 1\n", "", False),
    ("a line given a mark no literal was measured with", "qq = 1", "qq = {1}", False),
    ("the fence's word changed", "```python", "```js", False),
    ("the joined paragraph's word made bold", "Para before.", "Para **before**.", False),
    ("the literal deleted", "```python\nqq = 1\nrr = 2\n```\n\n", "", False),
    ("the joined paragraph deleted", "Para before.\n\n", "", False),
    ("both deleted", "Para before.\n\n```python\nqq = 1\nrr = 2\n```\n\n", "", False))


def _gdoc_typed(drive, old: str, new: str) -> None:
    """A person's edit in the gdoc: `old`, text of the body, the first place it stands, made `new`."""
    paras = drive.doc.located()[0]
    at = paras[0][0] + "".join(p.text for _, p, _, _ in paras).index(old)
    drive.doc.apply([{"deleteContentRange": {"range": {"startIndex": at, "endIndex": at + len(old)}}}] +
                    ([{"insertText": {"location": {"index": at}, "text": new}}] if new else []))
    drive.doc.revision += 1


def rule_literal_block(m) -> list[str]:
    """PT-066 plan step 7 (M6). Each of LITERAL_CASES: one insert, said as the literal form, the export as measured,
    the gdoc read as the md (`left`), the md not written, the next sync quiet. Then, from the code block's: a person's
    edit of a code line in the gdoc carried into the md's code block, the next sync quiet; the closing fence deleted
    there a conflict whose gdoc side holds the person's lines; the literal deleted there the md's block deleted; a code
    line changed in the md written in its line (the live run's E4), one added there PD-006's refusal naming hole W6,
    nothing written; a paragraph changed elsewhere in the md
    written by requests, the literal left as it was. The literal typed by a person where the md holds no block is
    carried as text. Each of LITERAL_STOPPED, a gdoc edit inside the literal that no longer reads as the md's block (a
    style or a link on its words never does): a conflict holding the edit on its gdoc side and the md's block on its
    own. Each of LITERAL_BESIDE, an md edit of the literal or beside it: written as E4 measured it, the Doc read as the
    md (`left`), the literal's lines in it, the next sync quiet, or refused, hole W6. Each of
    LITERAL_REFUSED: PD-006's refusal naming no literal form measured there."""
    bad = []
    for what, after, export in LITERAL_CASES:
        code, how, err, drive, md = synced(m, LITERAL_BEFORE, after)
        sent = drive.batches[-1] if drive.batches else []
        if (code, how, md, [next(iter(r)) for r in sent]) != (0, "literal", after, ["insertText"]) or \
                drive.doc.export() != export or left(D.Doc.parse(LITERAL_BEFORE).export(), LITERAL_BEFORE, after,
                                                     drive.doc.export()):
            bad.append(f"{what}: exit {code}, {how}, {drive.doc.export()!r}: {err[:120]}")
    after = LITERAL_CASES[0][1]
    for what, edit, want in (
            ("a code line edited in the gdoc", ("qq = 1", "qq = 2"), (0, after.replace("qq = 1", "qq = 2"))),
            ("the closing fence deleted in the gdoc", ("qq = 1\n```", "qq = 1"), (2, None)),
            ("the literal deleted in the gdoc", ("\n```python\nqq = 1\n```", ""), (0, LITERAL_BEFORE)),
            ("a code line changed in the md", "qq = 3", (0, None)),
            ("a line added in the md", "qq = 1\nrr = 2", (3, None)),
            ("a paragraph changed elsewhere in the md", "Para AFTER", (0, None))):
        f = Folder(m)
        try:
            drive = ModelDrive(D.Doc.parse(LITERAL_BEFORE))
            f.put(after, LITERAL_BEFORE, drive.doc.export())
            f.run(drive, "sync")
            written = drive.doc.export()
            if isinstance(edit, tuple):
                _gdoc_typed(drive, *edit)
            else:
                f.md.write_text(after.replace("qq = 1" if "qq" in edit else "Para after", edit), encoding="utf-8")
            files, calls = f.files(), len(drive.calls)
            code, out, err = f.run(drive, "sync")
            text = f.md.read_text(encoding="utf-8")
            again = f.run(drive, "sync") if code == 0 else (0, "in sync", "")
            if code != want[0] or want[1] is not None and text != want[1] or "in sync" not in again[1]:
                bad.append(f"{what}: exit {code}, {text!r}: {(out + err)[:160]}; then {again[1][:60]}")
            elif code == 2 and ("qq \\= 1" not in text.split("=======")[-1] or "```python" not in text):
                bad.append(f"{what}: the conflict lost a side: {text!r}")
            elif code == 3 and (not W6_SAID.search(err) or m.BLOCK_REFUSED not in err or f.files() != files or
                                [c for c in drive.calls[calls:] if c in WRITES]):
                bad.append(f"{what}: {err[:200]}")
            elif what.endswith("elsewhere in the md") and drive.doc.export() != written.replace("Para after",
                                                                                               "Para AFTER"):
                bad.append(f"{what}: {drive.doc.export()!r}")
        finally:
            f.close()
    f = Folder(m)
    try:  # a person's own text: the literal typed where the md holds no block is words, carried as words
        drive = ModelDrive(D.Doc.parse(LITERAL_BEFORE))
        f.put(LITERAL_BEFORE, LITERAL_BEFORE, drive.doc.export())
        _gdoc_typed(drive, "after the block.", "after the block.\n```python\nqq = 1\n```")
        code, out, err = f.run(drive, "sync")
        text = f.md.read_text(encoding="utf-8")
        if code != 0 or [u["kind"][0] for u in m.units(text)[0]] != ["para", "para"] or "qq" not in text or \
                "in sync" not in f.run(drive, "sync")[1]:
            bad.append(f"the literal typed by a person: exit {code}, {text!r}: {err[:120]}")
    finally:
        f.close()
    for what, edit, mark in LITERAL_STOPPED:
        f = Folder(m)
        try:
            drive = ModelDrive(D.Doc.parse(LITERAL_BEFORE))
            f.put(after, LITERAL_BEFORE, drive.doc.export())
            f.run(drive, "sync")
            if isinstance(edit[1], dict):
                paras = drive.doc.located()[0]
                at = paras[0][0] + "".join(p.text for _, p, _, _ in paras).index("qq = 1") + 5
                drive.doc.apply([{"updateTextStyle": {"range": {"startIndex": at, "endIndex": at + 1},
                                                      "textStyle": edit[1], "fields": edit[0]}}])
                drive.doc.revision += 1
                if m._literal_at(m.units(after)[0], m.units(drive.doc.export())[0]):
                    bad.append(f"{what}: read as the md's block")
            else:
                _gdoc_typed(drive, *edit)
            code, out, err = f.run(drive, "sync")
            text = f.md.read_text(encoding="utf-8")
            if code != 2 or mark not in text.split("=======")[-1] or "```python\nqq = 1\n```" not in text:
                bad.append(f"{what}: exit {code}, {text!r}: {err[:120]}")
        finally:
            f.close()
    plain = LITERAL_MD.replace("```python\nqq = 1\nrr = 2\n```\n\n", "")
    for what, old, new, measured in LITERAL_BESIDE:
        f = Folder(m)
        try:
            drive = ModelDrive(D.Doc.parse(plain, exact=False))
            f.put(LITERAL_MD, plain, drive.doc.export())
            f.run(drive, "sync")
            shown, get = drive.doc.export(), drive.doc.get()
            edited = LITERAL_MD.replace(old, new)
            f.md.write_text(edited, encoding="utf-8")
            files, calls = f.files(), len(drive.calls)
            code, out, err = f.run(drive, "sync")
            if measured:
                again = f.run(drive, "sync")
                if code != 0 or "block rewrite" in out or left(shown, LITERAL_MD, edited, drive.doc.export()) or \
                        "\\`\\`\\`python" not in drive.doc.export() or "in sync" not in again[1] or \
                        f.md.read_text(encoding="utf-8") != edited or \
                        fields_lost(get, drive.doc.get()):
                    bad.append(f"{what}: exit {code}, {drive.doc.export()!r}: {(out + err)[-160:]}; {again[1][:60]}")
            elif code != 3 or (not W6_SAID.search(err) and "language" not in err) or f.files() != files or \
                    [c for c in drive.calls[calls:] if c in WRITES]:
                bad.append(f"{what}: exit {code}: {(out + err)[-160:]}")
        finally:
            f.close()
    for what, before, after in LITERAL_REFUSED:
        f = Folder(m)
        try:
            drive = ModelDrive(D.Doc.parse(before, exact=False))
            f.put(after, before, drive.doc.export())
            files = f.files()
            code, out, err = f.run(drive, "sync")
            if code != 3 or m.BLOCK_REFUSED not in err or "no literal form of it is measured there" not in err or \
                    [c for c in drive.calls if c in WRITES] or f.files() != files:
                bad.append(f"{what}: exit {code}, {drive.calls}: {(out + err)[-200:]}")
        finally:
            f.close()
    return bad


def rule_block_comments(m) -> list[str]:
    """The comments anchored in a block its rewrite deletes, every shape taken as proven, are carried as
    `write_doc()` carries them over a whole replace, for that block only: one on the heading made a paragraph is
    written again at its words, one on the paragraph after it is left as it was."""
    before, after = "# Alpha head\n\nBeta para.\n", "Alpha head\n\nBeta para.\n"
    f = Folder(m)
    try:
        with _shapes_taken(m):
            drive = ModelDrive(D.Doc.parse(before, exact=False))
            drive.comment("Alpha head", "why alpha?", author="Ann")
            drive.comment("Beta", "why beta?", author="Ann")
            f.put(after, before, drive.doc.export())
            code, out, err = f.run(drive, "sync")
        mine = [(c["anchored"], c["content"]) for c in drive.comments if c["author"] == "token user"]
        if code != 0 or "a block rewrite of the heading from 'Alpha head', 1 comments put back" not in out or \
                mine != [("Alpha head", "why alpha?\n\n(carried over a sync; by Ann)")] or \
                sorted(c["content"] for c in drive.comments if c["author"] == "Ann") != ["why alpha?", "why beta?"]:
            return [f"exit {code}, the comments after: {drive.comments}: {(out + err)[:160]}"]
    finally:
        f.close()
    return []


def rule_refusal_writes_neither_side(m) -> list[str]:
    """The gdoc changed too: PD-006's refusal comes before the md is written with the gdoc's change carried, so it
    writes neither side, the state as it was."""
    _, before, after = BLOCK_CASES[0]
    f = Folder(m)
    try:
        drive = ModelDrive(D.Doc.parse(before.replace("Omega para.", "Omega para changed."), exact=False))
        f.put(after, before, D.Doc.parse(before, exact=False).export())
        files = f.files()
        wrote = []  # the md never written, not only put back after (`_put_back`): the refusal found first
        real = m.write_md
        with mock.patch.object(m, "write_md", lambda *a, **k: (wrote.append(a[0]), real(*a, **k))[1]):
            code, out, err = f.run(drive, "sync")
        if (code, f.files(), [c for c in drive.calls if c in WRITES], wrote) != (3, files, [], []) or \
                m.BLOCK_REFUSED not in err:
            return [f"exit {code}, {drive.calls}, md written {len(wrote)}: {err[:160]}"]
    finally:
        f.close()
    return []


def rule_footer_block(m) -> list[str]:
    """The footer added or taken away, which goes to the gdoc with its next write for a change, beside a body that
    ends in a paragraph, a list or a task list (gate round 1, finding 1: a list grew into the footer's block): with
    every shape taken as proven, written by its own block after the gdoc's last unit, the change in place beside it,
    the body's list untouched; as it stands, its block refused, the gdoc's footer left as it is and said so, the
    body's change written, exit 0, and the next sync quiet, so no later sync is locked (finding 2). Since the fourth
    live run's shapes, the footer added after a paragraph is written as it stands."""
    bad = []
    link = "https://docs.google.com/document/d/doc-1/edit"
    for body in ("Alpha para.\n\nBeta para.\n", "Alpha para.\n\n- one item\n- Beta item\n",
                 "Alpha para.\n\n- [ ] one task\n- [ ] Beta task\n"):
        for added, taken in ((True, True), (True, False), (False, True), (False, False)):
            f = Folder(m)
            try:
                footer = m.footer_now(f.md, link)
                doc_text = body if added else m.with_footer(body, m.Footer(footer, 0))  # a gdoc's label (PT-059)
                drive = ModelDrive(D.Doc.parse(doc_text, exact=False))
                after = body.replace("Beta", "Gamma")
                f.put(after, doc_text, drive.doc.export(), footer=added)
                with _shapes_taken(m) if taken else contextlib.nullcontext():
                    code, out, err = f.run(drive, "sync")
                got, got_footer = m.split_footer(drive.doc.export(), "doc-1")
                files, calls = f.files(), len(drive.calls)
                again = f.run(drive, "sync")
                written = taken or added and "- " not in body
                said = ("a block rewrite of the " + ("new " if added else "") + "run of 4 units from 'Read-only "
                        "Footer For Sync'") in out if written else "the gdoc's footer is left as it is" in err
                if code != 0 or holds(got) != holds(after) or not said or \
                        (got_footer is not None) != (added if written else not added) or again[0] != 0 or \
                        f.files() != files or [c for c in drive.calls[calls:] if c in WRITES]:
                    bad.append(f"{body!r} added={added} taken={taken}: exit {code}: {(out + err)[:160]}")
            finally:
                f.close()
    return bad


def rule_remembered(m) -> list[str]:
    """Gate round 1, finding 2: `--no-footer` and `--edits-only` are kept in the state file once the run ends
    without a refusal; a dry run, and a run PD-006 refuses, leave the state file as it was."""
    bad = []
    _, before, after = BLOCK_CASES[0]  # a list's bullet changed: refused (a heading made a paragraph, refused until
    # the fourth live run, is a block rewrite since)
    f = Folder(m)
    try:
        for argv in (("sync", "--no-footer"), ("sync", "--edits-only"), ("sync", "--no-footer", "--dry-run"),
                     ("sync", "--edits-only", "--dry-run")):
            drive = ModelDrive(D.Doc.parse(before, exact=False))
            f.put(after, before, drive.doc.export(), footer=True)
            state = f.state()
            code, out, err = f.run(drive, *argv)
            if (code, f.state()) != (3, state):
                bad.append(f"{argv}: exit {code}, the state file changed: {err[:100]}")
        drive = ModelDrive(D.Doc.parse(PARAS))
        f.put(PARAS.replace("Alpha", "Omega"), PARAS, drive.doc.export(), footer=True)
        state = f.state()
        if (f.run(drive, "sync", "--edits-only", "--no-footer", "--dry-run")[0], f.state()) != (0, state):
            bad.append("a dry run kept a setting")
        code = f.run(drive, "sync", "--edits-only", "--no-footer")[0]
        if (code, f.state().get("footer"), f.state().get("edits_only")) != (0, False, True):
            bad.append(f"a run that ended exit {code} did not keep its settings")
    finally:
        f.close()
    return bad


def rule_insert_classes(m) -> list[str]:
    """PD-006's split, provisional until the live run: an insert's character classes proven apart from its place,
    in a paragraph of the kind that proves them; a tab and a line break only in their own place."""
    bad = []
    for shape, want in ((("insertText", "w letter", "para", "start", "edge", "plain", ""), True),  # SHAPES: `w` there,
                        (("insertText", "w letter,nbsp", "bullet", "start", "edge", "plain", ""), True),  # letters
                        (("insertText", "w mark", "code", "inside", "styled", "styled", ""), False),  # in a para
                        (("insertText", "w tab", "bullet", "start", "edge", "plain", ""), False),  # a tab: its place
                        (("insertText", "w line break", "para", "start", "edge", "plain", ""), False),
                        (("insertText", "w letter", "para", "start", "edge", "edge", "x"), False),  # no such place
                        (("insertText", "\n\nw letter", "para", "end", "plain", "edge", ""), True),  # SHAPES itself
                        # a place proven only by an insert that held a tab is no place for others (gate round 1)
                        (("insertText", "\nw+\n\nw+", "para", "end", "plain", "edge", ""), False),
                        (("insertText", "\nw+\n\nw+ letter", "para", "end", "plain", "edge", ""), False)):
        if m.proven(shape) != want:
            bad.append(f"{shape}: proven {not want}")
    return bad


def _doc_fields(get: dict) -> list[tuple]:
    """Each paragraph of a Doc in order: every field of its style, its bullet as a reader sees it (its level, its
    glyph, its own text style), its characters each with every field of its text style, and what
    holds it: `code`, `cell` or ""."""
    doc, out, code = D.Doc.of(get), [], False
    for _, p, items, _ in doc.located()[0]:
        levels = doc.lists.get(p.bullet[0], {}).get("listProperties", {}).get("nestingLevels", []) if p.bullet else []
        glyph = levels[p.bullet[1]] if p.bullet and p.bullet[1] < len(levels) else {}
        opens = p.text.startswith(D.CODE_MARK)
        out.append(({k: v for k, v in p.style.items() if k != "headingId"},
                    {"level": p.bullet[1], "glyph": glyph.get("glyphSymbol") or glyph.get("glyphType"),
                     "textStyle": D._style(p.bullet[2])} if p.bullet else {},
                    [(u, D._style(ts)) for u, ts, _ in p.atoms],
                    "code" if code or opens else "" if items is doc.body else "cell"))
        code = code != opens
    return out


def _paired(a: list, b: list) -> list[tuple[int, int]]:
    """Which of two lists' equal entries are the same: side by side in order, then, for one moved, those left over
    that stand once in each list's rest. Of difflib alone, nothing of md2gdoc's."""
    out = [(i + n, j + n) for i, j, size in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
           for n in range(size)]
    left = [[k for k in range(len(x)) if k not in {p[side] for p in out}] for side, x in enumerate((a, b))]
    once = [{x[k]: k for k in rest if [x[m] for m in rest].count(x[k]) == 1} for x, rest in zip((a, b), left)]
    return out + [(k, once[1][x]) for x, k in once[0].items() if x in once[1]]


def _shown(v) -> bool:
    """Whether a value of a field differs from nothing set: a length, a colour, a true, a word."""
    return any(_shown(x) for k, x in v.items() if k not in ("unit", "dashStyle")) if isinstance(v, dict) else \
        v not in (None, False, 0, "", "NONE", "START", "LEFT_TO_RIGHT", "NORMAL_TEXT")


WORD_FIELDS = ("backgroundColor", "baselineOffset", "fontSize", "smallCaps", "underline", "foregroundColor",
               "weightedFontFamily")
PARAGRAPH_FIELDS = ("alignment", "direction", "lineSpacing", "shading", "keepWithNext", "keepLinesTogether",
                    "pageBreakBefore", "spaceAbove", "spaceBelow", "borderBottom", "borderTop", "borderLeft",
                    "borderRight", "borderBetween")


def _own(ts: dict) -> dict:
    """What a person alone gives a word: each of WORD_FIELDS but a link's blue and underline, a code span's green and
    the code font, which Google's import and the file give."""
    out = {k: ts[k] for k in WORD_FIELDS if _shown(ts.get(k))}
    if (out.get("weightedFontFamily") or {}).get("fontFamily") == D.MONO:
        out.pop("weightedFontFamily")
    if out.get("foregroundColor") == D.CODE_GREEN:  # on code, or left on words an earlier write took the font off
        out.pop("foregroundColor")
    if ts.get("link"):
        out.pop("underline", None)
        if out.get("foregroundColor") == D.LINK_BLUE:
            out.pop("foregroundColor")
    return out


def fields_lost(doc_before: dict, doc_after: dict) -> set:
    """Each field a write left otherwise where the edit did not reach, as (what, the field, its value before, after),
    read off the two Docs alone, by text and by place, with nothing of md2gdoc's own matching or of its check.

    Of a paragraph that stands in both with the same text and kind, moved or not: every field of it, its bullet and
    its characters. Of any other, each word that is once in both Docs: every field but bold, italic, strikethrough, a
    link and the font where the edit changed one of them; what a person gave it or its paragraph (`_own`,
    PARAGRAPH_FIELDS) it must have still. A word a person formatted that is gone, and a paragraph one formatted all of
    whose words are: the words put in where it stood, between the nearest words before and after it that both Docs
    hold in that order, must have the formatting, one of them at least, or it is lost; where none are, it was deleted
    (for a word, a cell's and the body's stand for each other never).
    As `taken`, what a person alone gives, on a paragraph of new words where no formatted word stood. A code block's
    kept words are `code`. What the export does not show is seen here (`left` sees what it does)."""
    f0, f1 = _doc_fields(doc_before), _doc_fields(doc_after)
    out = set()

    def differ(what, x, y, keys=None):
        out.update((what, k, json.dumps(x.get(k), sort_keys=True), json.dumps(y.get(k), sort_keys=True))
                   for k in (set(x) | set(y) if keys is None else keys) if x.get(k) != y.get(k))

    marks = ("bold", "italic", "strikethrough", "link", "weightedFontFamily")

    def person(code: bool, ts: dict) -> dict:  # in code, its font, size and colours are Google's
        return {k: v for k, v in _own(ts).items() if not code or k not in (
            "weightedFontFamily", "fontSize", "foregroundColor")}

    def kept(what, g, h):  # every field; where the edit changed one of `marks`, what a person alone gives
        same = all(g.get(x) == h.get(x) for x in marks)
        differ(what, g if same else _own(g), h if same else _own(h), None if same else [
            x for x in WORD_FIELDS if x != "weightedFontFamily"])

    texts = [["".join(u for u, _ in p[2]) for p in f] for f in (f0, f1)]
    kinds = [[(t, p[0].get("namedStyleType"), p[1].get("level"), p[3]) for t, p in zip(ts, f)] for ts, f in zip(texts, (
        f0, f1))]
    same_text = [(i, j) for i, j in _paired(*kinds) if texts[0][i].strip(D.CODE_MARK + " \n")]
    done = ({i for i, _ in same_text}, {j for _, j in same_text})
    def signs(chars: list) -> list:  # the punctuation right beside a word
        return list(itertools.takewhile(lambda c: not re.match(r"[\w\s]", c[0]), chars))

    words: tuple = ([], [])  # (the word, its paragraph, its characters' styles, the signs before it and after it)
    for side, f in enumerate((f0, f1)):
        for n, p in enumerate(f):  # a code unit beyond the Basic Multilingual Plane is a letter of its word
            line = "".join("x" if "\ud800" <= u <= "\udfff" or u == "\u200d" else u for u, _ in p[2])
            words[side].extend(("".join(u for u, _ in p[2][m.start():m.end()]), n, [
                ts for _, ts in p[2][m.start():m.end()]], signs(p[2][:m.start()][::-1]), signs(p[2][m.end():]))
                               for m in re.finditer(r"\w+", line))
    count = [collections.Counter(w[0] for w in ws) for ws in words]
    once = [[k for k, w in enumerate(ws) if count[0][w[0]] == count[1][w[0]] == 1] for ws in words]
    pairs = {once[0][i]: once[1][j] for i, j in _paired(*([words[s][k][0] for k in once[s]] for s in (0, 1)))}
    order = [(once[0][i + n], once[1][j + n]) for i, j, size in difflib.SequenceMatcher(None, *(
        [words[s][k][0] for k in once[s]] for s in (0, 1)), autojunk=False).get_matching_blocks() for n in range(size)]
    ends = [(-1, -1), *order, (len(words[0]), len(words[1]))]
    for (i0, j0), (i1, j1) in zip(ends, ends[1:]):  # and a word said more than once, but once on each side between two
        near = [[w[0] for w in ws[a + 1:b]] for ws, a, b in ((words[0], i0, i1), (words[1], j0, j1))]
        same = [[k for k, x in enumerate(t) if near[0].count(x) == near[1].count(x) == 1] for t in near]
        order += [(i0 + 1 + same[0][i + n], j0 + 1 + same[1][j + n]) for i, j, size in difflib.SequenceMatcher(
            None, *([near[s][k] for k in same[s]] for s in (0, 1)), autojunk=False).get_matching_blocks()
            for n in range(size)]
    rest = [k for k, w in enumerate(words[1]) if count[0][w[0]] == 0]  # the words only the edit can have put in

    def own(side: int, k: int) -> tuple:
        """What a person gave a word, by its characters, and its paragraph."""
        _, n, styles, *_ = words[side][k]
        p = (f0, f1)[side][n]
        if p[3] == "code":
            return [person(True, ts) for ts in styles], {}
        return [_own(ts) for ts in styles], {} if p[3] else {
            x: p[0][x] for x in PARAGRAPH_FIELDS if _shown(p[0].get(x))}

    def stood(k: int, end: int, moved: bool = False) -> list[int]:
        """The words put in where the old words `k` to `end` stood; with `moved`, those too that are
        once in each Doc and stood elsewhere, not of a paragraph that moved whole."""
        lo = max((j for i, j in order if i < k), default=-1)
        hi = min((j for i, j in order if i > end), default=len(words[1]))
        return [n for n in range(lo + 1, hi) if n in rest or moved and n in again]

    ordered, stand_in = {j for _, j in order}, set()  # the paragraphs of what stands where formatted text is gone from
    for k, w in enumerate(words[0]):
        if any(map(any, own(0, k))) and not (k in pairs and (w[1], words[1][pairs[k]][1]) in same_text):
            lo = max((j for i, j in order if i < k), default=-1)
            hi = min((j for i, j in order if i > k), default=len(words[1]))
            stand_in |= {words[1][n][1] for n in range(lo + 1, hi) if n not in ordered}
    again = {j for j in set(pairs.values()) - ordered if words[1][j][1] not in done[1]}
    for i, j in same_text:
        (s0, b0, c0, where), (s1, b1, c1, _) = f0[i], f1[j]
        taken = j in stand_in  # put in where formatted text stood, it has that formatting too, as in the editor
        differ("paragraph", s0, s1, [x for x in s0 if _shown(s0[x])] if taken else None)
        differ("bullet", b0, b1)
        for (u, g), (_, h) in zip(c0, c1):
            if taken:
                g, h = person(where == "code", g), person(where == "code", h)
                differ("words", g, h, list(g))
            else:
                kept("code" if where == "code" else "newline" if u == "\n" else "words", g, h)
                if where == "code" and u != "\n":
                    differ("words", person(True, g), person(True, h))

    def stands(n0: int) -> bool:
        """Whether a formatted paragraph of the Doc's is still there, some word of it or in its place in one that has
        its formatting."""
        paragraph = {x: f0[n0][0][x] for x in PARAGRAPH_FIELDS if _shown(f0[n0][0].get(x))}
        line = [i for i, x in enumerate(words[0]) if x[1] == n0]
        there = {words[1][pairs[i]][1] for i in line if i in pairs} | {words[1][j][1] for i, j in order if i in line}
        there |= {words[1][n][1] for n in stood(line[0], line[-1])}
        there |= {words[1][n][1] for i in line for n in stood(i, i)}
        return any(all(f1[n][0].get(x) == v for x, v in paragraph.items()) for n in there)

    for k, m in pairs.items():
        (_, n0, g, *beside0), (_, n1, h, *beside1) = words[0][k], words[1][m]
        code = f0[n0][3] == "code"
        if n0 in done[0]:
            continue
        for x, y in zip(g, h):  # with a code block made words, or words code, what a person set on both
            differ("words", *(person(code or f1[n1][3] == "code", ts) for ts in (x, y))) if code else None
        if code != (f1[n1][3] == "code"):
            continue
        for x, y in itertools.chain(*(zip(*side) for side in zip(beside0, beside1))):
            if x[0] != y[0]:  # each sign's own formatting, to the first that is another
                break
            differ("words", person(code, x[1]), person(code, y[1]), list(person(code, x[1])))
        for x, y in zip(g, h):
            if not _own(y) or _own(x):
                kept("code" if code else "words", x, y)
            elif m in again:  # a plain word that moved, given what stands where it went
                differ("taken", {}, person(code, y))
        was, now = own(0, k)[1], own(1, m)[1]
        if was and not stands(n0):
            differ("paragraph", was, now, list(was))
    def has(n: int, was: str, hand: list, value: dict) -> bool:
        """Whether a word put in has what one it stands for had: all of it, or those of its letters that are the other
        word whole."""
        now, at = own(1, n)[0], words[1][n][0].find(was)
        return all(x == value for x in now) if at < 0 or not all(hand) else value in now[at:at + len(was)]

    filled, in_order = set(), {i for i, _ in order}
    for k, w in enumerate(words[0]):
        if w[1] in done[0] or k in pairs or k in in_order:
            continue
        hand, paragraph = own(0, k)
        line = [i for i, x in enumerate(words[0]) if x[1] == w[1]]
        here = stood(k, k)
        if any(hand):
            filled.update(here)
            value = next(h for h in hand if h)
            here = [n for n in stood(k, k, moved=True) if (f1[words[1][n][1]][3] == "cell") == (f0[w[1]][3] == "cell")]
            # (a word put in a table's cell stands for no word gone from the body, nor one in the body for a cell's: in
            # the editor a cell takes nothing from the text around its table; seed 2027, trial 5611: `w5q` with small
            # capitals deleted with its paragraph, a new table put in after the next one, read as standing there)
            if here and not count[1][w[0]] and not any(has(n, w[0], hand, value) for n in here):
                differ("words", value, {})
        if paragraph and not any(i in pairs and f1[words[1][pairs[i]][1]][3] != "cell" for i in line):
            here = stood(line[0], line[-1])
            filled.update(here)
            if here and not stands(w[1]) and not any(
                    all(own(1, n)[1].get(x) == v for x, v in paragraph.items()) for n in here):
                differ("paragraph", paragraph, {})
    def around(n: int) -> tuple[dict, dict]:
        """What the text beside a new paragraph shares, most of each paragraph's characters, which a person expects it
        to have: of the nearest
        paragraph before it and after it that say something and are no code, or of its list's other items. A heading
        says nothing of body text: where headings alone stand on a side, the second paragraph of the other."""
        sides = [[j for j in side if re.search(r"\w", texts[1][j]) and f1[j][3] != "code" and not all(
            k in rest for k, w in enumerate(words[1]) if w[1] == j)] for side in (range(n - 1, -1, -1), range(
                n + 1, len(f1)))]
        near = []
        for side in (range(n - 1, -1, -1), range(n + 1, len(f1))) if f1[n][1] else ():
            near += [j for j in itertools.takewhile(lambda j: f1[j][1], side) if any(j in x for x in sides)]
        head = [f1[j][0].get("namedStyleType", "NORMAL_TEXT") != "NORMAL_TEXT" for j in range(len(f1))]
        body = [[j for j in side if head[n] or not head[j]] for side in sides]
        near = near or [j for k in (0, 1) for j in body[k][:2 if sides[1 - k] and not body[1 - k] else 1]]
        hands = []
        for j in near:
            each = [_own(ts) for u, ts in f1[j][2] if u.strip() and u != "\ufffc" and (
                ts.get("weightedFontFamily") or {}).get("fontFamily") != D.MONO]
            if each:
                hands.append({x: v for d in each for x, v in d.items() if sum(e.get(x) == v for e in each) * 2 > len(
                    each)})
        lines = [f1[j][0] for j in near if not f1[j][3]]
        return tuple({x: v for x, v in (ds[0] if ds else {}).items() if all(d.get(x) == v for d in ds)}
                     for ds in (hands, lines))

    for n1 in {words[1][n][1] for n in rest}:
        line = [k for k, w in enumerate(words[1]) if w[1] == n1]
        if f1[n1][3] or any(k not in rest or k in filled for k in line):
            continue  # a word of the Doc's is in it, a formatted one stood there, or a new table's cell
        words_, fields = around(n1)
        for k in line:
            hand, paragraph = own(1, k)
            for h in hand:
                differ("taken", {}, {x: v for x, v in h.items() if words_.get(x) != v})
            differ("taken", {}, {x: v for x, v in paragraph.items() if fields.get(x) != v})
    return out


def planned(m, file_before: str, get: dict, export: str, file_after: str):
    """The plan md2gdoc's push makes of a change of the file on a Doc, in place, else by blocks; None where it writes
    nothing, its `Refusal` where it refuses."""
    try:
        plan = m.plan_b(get, export, file_before, file_after, {})
        if plan is not None:
            (m.checked(get, plan) if hasattr(m, "checked") else m.unproven(get, plan.requests()))
        return plan
    except m.Whole as w:
        try:
            return m.plan_blocks(get, export, file_before, file_after, {}, w, (False, False))
        except m.Refusal as r:
            return r


def written_fields(file_before: str, get: dict, export: str, file_after: str, m=md2gdoc) -> tuple[str, set]:
    """How md2gdoc writes a change of the file on a Doc, `requests`, `block rewrite`, `refused` or `nothing written`,
    and the fields its batch left otherwise (`fields_lost`), the batch applied to the model; `rejected` where the
    closing check would not take what the batch leaves, which no batch may be sent for."""
    before, after = (t.replace("\r\n", "\n").replace("\r", "\n") for t in (file_before, file_after))
    plan = planned(m, before, get, export, after)
    if plan is None or isinstance(plan, m.Refusal):
        return "nothing written" if plan is None else "refused", set()
    doc = D.Doc.of(get, export)
    doc.apply(plan.requests())
    read = m.read_literals(m.units(after)[0], m.units(doc.export())[0])
    how = "block rewrite" if plan.blocks else "requests"
    if list(zip([m.reading(u) for u in read], m.held(read))) != plan.expected():
        how += ", rejected"
    return how, fields_lost(get, doc.get())


# What Google gives a bullet or an item made by a request, on a Doc of `Doc.parse` or of an import alike
BULLET_OWN = {("bullet", "textStyle"), ("bullet", "glyph"), ("paragraph", "spacingMode")}
_RED, _SIZE = {"color": {"rgbColor": {"red": 1}}}, {"fontSize": {"magnitude": 20, "unit": "PT"}}
FIELD_TEXT = "Para one.\n\nAlpha beta gamma delta  \nline two.\n\nPara end.\n"
FIELD_TWO = "Alpha beta.\n\nGamma delta.\n\nEnd here.\n"
FIELD_LIST = "Para.\n\n- one alpha\n- two beta\n- three gamma\n- four delta\n\nEnd.\n"
FIELD_SPANS = "Para one.\n\nThe `alpha` line  \nand `beta` too.\n\nPara end.\n"
FIELD_SWAP = ("- one alpha\n- two beta\n", "- two beta\n- one alpha\n")
FIELD_CASES = (  # (what a person set, on which word, its text style, its paragraph's, the md, the edit, written or not)
    ("nothing", "beta", {}, {}, FIELD_TEXT, ("line two", "line three"), True),
    ("a colour", "beta", {"foregroundColor": _RED}, {}, FIELD_TEXT, ("line two", "line three"), True),
    ("a highlight", "beta", {"backgroundColor": _RED}, {}, FIELD_TEXT, ("line two", "line three"), False),
    ("a size", "beta", _SIZE, {}, FIELD_TEXT, ("line two", "line three"), False),
    ("an underline", "beta", {"underline": True}, {}, FIELD_TEXT, ("line two", "line three"), False),
    ("a raised word", "beta", {"baselineOffset": "SUPERSCRIPT"}, {}, FIELD_TEXT, ("line two", "line three"), False),
    ("small capitals", "beta", {"smallCaps": True}, {}, FIELD_TEXT, ("line two", "line three"), False),
    ("a font", "beta", {"weightedFontFamily": {"fontFamily": "Lobster", "weight": 400}}, {}, FIELD_TEXT,
     ("line two", "line three"), False),
    ("a centred paragraph", "beta", {}, {"alignment": "CENTER"}, FIELD_TEXT, ("line two", "line three"), False),
    ("a paragraph's line spacing", "beta", {}, {"lineSpacing": 200}, FIELD_TEXT, ("line two", "line three"), False),
    ("a paragraph's indent", "beta", {}, {"indentStart": {"magnitude": 36, "unit": "PT"}}, FIELD_TEXT,
     ("line two", "line three"), False),
    ("a paragraph's shading", "beta", {}, {"shading": {"backgroundColor": _RED}}, FIELD_TEXT,
     ("line two", "line three"), False),
    ("a size on an item the edit leaves", "four", _SIZE, {}, FIELD_LIST, FIELD_SWAP, True),
    ("a colour on an item moved", "one", {"foregroundColor": _RED}, {}, FIELD_LIST, FIELD_SWAP, True),
    ("a size on an item moved", "one", _SIZE, {}, FIELD_LIST, FIELD_SWAP, False),
    ("nothing, beside code spans", "line", {}, {}, FIELD_SPANS, ("The", "One"), True),
    # a unit edited beside one deleted or put in, and one moved (the gate's review: each was lost in silence)
    ("a highlight, the paragraph after deleted", "beta", {"backgroundColor": _RED}, {}, FIELD_TEXT,
     ("delta  \nline two.\n\nPara end.", "delta  \nline 2."), False),
    ("a centred paragraph, the one after deleted", "beta", {}, {"alignment": "CENTER"}, FIELD_TWO,
     ("beta.\n\nGamma delta.", "beta more."), False),
    ("a highlight, the one after deleted", "beta", {"backgroundColor": _RED}, {}, FIELD_TWO,
     ("beta.\n\nGamma delta.", "beta more."), False),
    ("a colour, the one after deleted", "beta", {"foregroundColor": _RED}, {}, FIELD_TWO,
     ("beta.\n\nGamma delta.", "beta more."), True),
    ("a highlight on the one deleted, a word put in before it", "delta", {"backgroundColor": _RED}, {}, FIELD_TWO,
     ("beta.\n\nGamma delta.", "beta more."), False),  # `more` may stand for `Gamma delta`: not sure, so refused
    ("a highlight on the one deleted", "delta", {"backgroundColor": _RED}, {}, FIELD_TWO,
     ("Alpha beta.\n\nGamma delta.", "ALPHA beta."), True),
    ("a highlight on an item edited, the one before deleted", "beta", {"backgroundColor": _RED}, {}, FIELD_LIST,
     ("- one alpha\n- two beta", "- two beta more"), False),
    ("a highlight on an item edited, one put in after", "beta", {"backgroundColor": _RED}, {}, FIELD_LIST,
     ("- two beta", "- two beta more\n- new"), False),
    # a word's letters in another word are not the word; a word edited at its end is
    # a word put in where a formatted one stood: one for one it takes the colour, as typed over it in place it does;
    # any other field is lost there, so refused, whatever the two words look like (the gate's second round)
    *((f"a colour on a word made {new!r}", old, {"foregroundColor": _RED}, {}, FIELD_TEXT.replace("beta", old),
       (f"{old} gamma delta  \nline two", f"{new} gamma delta  \nline three"), writes) for old, new, writes in (
           ("beta", "great", True), ("recieve", "receive", True), ("teh", "the", True), ("beta", "be ta", False),
           ("beta", "one two", False))),
    *((f"a highlight on {old!r} made {new!r}", old, {"backgroundColor": _RED}, {}, FIELD_TEXT.replace("beta", old),
       (f"{old} gamma delta  \nline two", f"{new} gamma delta  \nline three"), False) for old, new in (
           ("beta", "great"), ("recieve", "receive"), ("organisation", "organization"), ("teh", "the"), ("15", "18"),
           ("2025-12-15", "2025-12-18"), ("beta", "be ta"), ("beta", "one two"))),
    ("a highlight on a word joined to the next", "beta", {"backgroundColor": _RED}, {}, FIELD_TEXT,
     ("beta gamma delta  \nline two", "betagamma delta  \nline three"), False),
    ("a highlight on a word deleted", "beta", {"backgroundColor": _RED}, {}, FIELD_TEXT,
     ("beta gamma delta  \nline two", "gamma delta  \nline three"), True),
    ("a centred paragraph, its every word another", "Draft", {}, {"alignment": "CENTER"},
     "Para one.\n\nDraft  \ncopy\n\nEnd.\n", ("Draft  \ncopy", "Final  \nversion"), False),
    ("a centred paragraph of three lines, its every word another", "beta", {}, {"alignment": "CENTER"}, FIELD_TEXT,
     ("Alpha beta gamma delta  \nline two.", "Some words  \nof other kinds."), False),
    ("a centred paragraph deleted, the one before it edited", "line", {}, {"alignment": "CENTER"},
     "Alpha beta  \ngamma.\n\nThe line here.\n\nEnd here.\n",
     ("Alpha beta  \ngamma.\n\nThe line here.", "ALPHA beta  \ngamma."),
     True),
    # moved into a new table, out of a deleted one
    ("a highlight on a word moved into a new table", "beta", {"backgroundColor": _RED}, {},
     "Alpha beta gamma.\n\nMid.\n\nEnd.\n", ("beta gamma.\n\nMid.\n", "gamma.\n\nMid.\n\n| beta | x |\n| --- | --- |\n"
                                                  "| c | d |\n"), False),
    ("a highlight on a word moved out of a deleted table", "cell", {"backgroundColor": _RED}, {},
     "Para one.\n\n| a | b |\n| --- | --- |\n| cell | d |\n\nMid.\n\nEnd.\n",
     ("| a | b |\n| --- | --- |\n| cell | d |\n\nMid.\n", "Mid.\n\ncell\n"), False),
    ("a highlight in a table deleted", "cell", {"backgroundColor": _RED}, {},
     "Para one.\n\n| a | b |\n| --- | --- |\n| cell | d |\n\nMid.\n",
     ("| a | b |\n| --- | --- |\n| cell | d |\n\n", ""),
     True),
    ("a colour on a word edited at its end", "beta", {"foregroundColor": _RED}, {}, FIELD_TEXT,
     ("beta gamma delta  \nline two", "betas gamma delta  \nline three"), True),
    ("a highlight on a word edited at its end", "beta", {"backgroundColor": _RED}, {}, FIELD_TEXT,
     ("beta gamma delta  \nline two", "betas gamma delta  \nline three"), False),
    ("a highlight on one of two words alike, one deleted", "beta", {"backgroundColor": _RED}, {}, FIELD_TEXT.replace(
        "gamma delta", "beta beta"), ("beta beta beta  \nline two", "beta beta  \nline three"), False),
    ("a highlight on one of three words alike, which of them deleted not sure", "beta", {"backgroundColor": _RED}, {},
     FIELD_TEXT.replace("Alpha beta gamma delta", "beta beta beta"), (
         "beta beta beta  \nline two", "beta beta  \nline three"), False),
    # what the paragraph the new text stands in holds, which no reset takes off
    ("a shaded paragraph deleted after one edited", "delta", {}, {"shading": {"backgroundColor": _RED}},
     "Alpha beta\n\nGamma delta\n", ("beta\n\nGamma delta", "more beta"), False),
    ("nothing, before a code span last in its paragraph", "line", {}, {}, FIELD_SPANS.replace(" too.", ""),
     ("The", "One"), True),  # its green by the third live run (F3)
    ("nothing, beside a list's first item made a number", "two", {}, {}, FIELD_LIST, ("- one", "1. one"), True))


def _formatted(text: str, word: str, fields: dict, style: dict) -> D.Doc:
    """The Doc of a file, `word` in the first paragraph that holds it given `fields` by a person, its paragraph
    `style`."""
    doc = D.Doc.parse(text, exact=False)
    p = next(p for p in doc.paras() if word in p.text)
    k = p.text.index(word)
    p.atoms[k:k + len(word)] = [(u, D.style_key({**D._style(ts), **fields}), o) for u, ts, o in
                                p.atoms[k:k + len(word)]]
    p.style.update(copy.deepcopy(style))
    return doc


FIELD_CODE = "Para one.\n\n```\nx = alpha\ny = beta\nz = gamma\n```\n\nEnd.\n"
FIELD_MOVED = "Draft only.\n\n## Scope\n\nWe ship on Friday.\n\nEnd.\n"
FIELD_ITEMS = "P.\n\n- one\n- two\n\nEnd.\n"
_HIGH, _CENTRE = {"backgroundColor": _RED}, {"alignment": "CENTER"}
SECOND_CASES = (  # the gate's third round, as PLACE_CASES: None for a block's rewrite or a refusal, nothing lost
    ("a highlight in a code block, its line turned round", "beta", _HIGH, {}, FIELD_CODE, (
        "y = beta", "beta = y"), None),
    ("a highlight in a code block, its lines exchanged", "beta", _HIGH, {}, FIELD_CODE, (
        "x = alpha\ny = beta", "y = beta\nx = alpha"), None),
    ("a highlight in a code block written again", "beta", _HIGH, {}, FIELD_CODE, (
        "Para one.\n\n```\nx = alpha\ny = beta", "```\ny = beta\nx = alpha"), None),
    ("a highlight in a code block, another line changed", "beta", _HIGH, {}, FIELD_CODE, (
        "gamma", "delta"), "requests"),
    ("a size in a code block, which is Google's to set", "beta", _SIZE, {}, FIELD_CODE, ("y = beta", "beta = y"),
     "requests"),
    ("a highlighted sign, another line changed", "$", _HIGH, {}, "Pay $100 now  \nline two.\n\nEnd.\n", (
        "two", "three"), None),
    ("a highlighted bracket, another line changed", "(", _HIGH, {}, "Say (maybe) now  \nline two.\n\nEnd.\n", (
        "two", "three"), None),
    ("a centred paragraph moved, a new one in its place", "Quote", {}, _CENTRE,
     "Alpha one two.\n\nQuote text here.\n\nEnd.\n", (
         "Alpha one two.\n\nQuote text here.", "Quote text here.\n\nAlpha one two.\n\nFresh words added now."), None),
    ("a centred paragraph moved and corrected, a new one in its place", "Quote", {}, _CENTRE,
     "Alpha one two.\n\nQuote text here.\n\nEnd.\n", (
         "Alpha one two.\n\nQuote text here.", "Quote text there.\n\nAlpha one two.\n\nFresh words added now."), None),
    ("a highlighted paragraph deleted, a plain one moved to its place", "Draft only.", _HIGH, {}, FIELD_MOVED, (
        FIELD_MOVED, "We ship on Friday.\n\n## Scope\n\nEnd.\n"), None),
    ("a centred paragraph deleted, a plain one moved to its place", "Draft only.", {}, _CENTRE, FIELD_MOVED, (
        FIELD_MOVED, "We ship on Friday.\n\n## Scope\n\nEnd.\n"), None),
    ("a plain paragraph's words put before a highlighted one's", "Draft", _HIGH, {}, FIELD_MOVED, (
        FIELD_MOVED, "We ship on Friday. Draft only.\n\n## Scope\n\nEnd.\n"), None),
    ("a highlighted word corrected, and the one before it", "wrld again", _HIGH, {},
     "Hello wrld again now.\n\nEnd.\n", ("Hello wrld", "Hallo world"), None),
    ("a centred paragraph's words exchanged", "Gamma", {}, _CENTRE, FIELD_TWO, ("Gamma delta.", "delta. Gamma"),
     "requests"),
    ("two words corrected, the first red", "Alpha", {"foregroundColor": _RED}, {}, FIELD_TWO, (
        "Alpha beta.\n\nGamma", "Alphas beta.\n\nDelta"), "requests"),
    ("a code span made plain beside a highlighted word", "gamma", _HIGH, {}, "Alpha `beta` gamma.\n\nEnd.\n", (
        "`beta`", "beta"), "requests"),
    ("a new item after a highlighted last one", "two", _HIGH, {}, FIELD_ITEMS, ("two", "two\n- three"), None),
)
PLACE_CASES = (  # (what, the word, its text style, its paragraph's, the md, the edit, how): what a write in place
    # would lose goes by the block's rewrite where that keeps it, else is refused; typed beside or over it is in place
    ("a word typed beside a highlighted one", "beta", {"backgroundColor": _RED}, {}, FIELD_TWO, ("beta", "beta new"),
     "requests"),
    ("a highlighted word corrected", "beta", {"backgroundColor": _RED}, {}, FIELD_TWO, ("beta", "betta"), "requests"),
    ("a highlighted paragraph moved", "Gamma", {"backgroundColor": _RED}, {}, FIELD_TWO + "\nLast.\n", (
        "Gamma delta.\n\nEnd here.\n\nLast.", "End here.\n\nLast.\n\nGamma delta."), "refused"),
    ("a centred paragraph moved", "Gamma", {}, {"alignment": "CENTER"}, FIELD_TWO + "\nLast.\n", (
        "Gamma delta.\n\nEnd here.\n\nLast.", "End here.\n\nLast.\n\nGamma delta."), "refused"),
    ("a red paragraph made a heading", "Gamma delta.", {"foregroundColor": _RED}, {}, FIELD_TWO, (
        "Gamma", "## Gamma"), None),
    ("a paragraph after a centred one", "beta", {}, {"alignment": "CENTER"}, FIELD_TWO, (
        "beta.", "beta.\n\nNew."), None),
    ("a paragraph after a highlighted word", "beta.", {"backgroundColor": _RED}, {}, FIELD_TWO, (
        "beta.", "beta.\n\nNew."), None))


def sent_fault(m, get: dict, requests: list[dict], after: dict) -> str | None:
    """Where md2gdoc's own reading of what a batch leaves (`_Sent`), which its check of lost formatting rests on, is
    not the Doc `after`: a paragraph's place, text or named style, what a person set on its characters, or one of its
    paragraph's fields a person sets. Leading tabs that bullets take as levels are left as text."""
    ours, theirs = m._Sent(get).apply(requests).paras, m._Sent(after).paras
    for p, q in itertools.zip_longest(ours, theirs):
        if p is None or q is None:
            return "another count of paragraphs"
        a, b = ((x["start"], "".join(c[0] for c in x["all"]), x["named"], [m._set_by_hand(c[1]) for c in x["all"][:-1]])
                for x in (p, q))
        if a != b:
            return f"{a} for {b}"
        for k in () if p["cell"] else PARAGRAPH_FIELDS:
            if _shown(q["style"].get(k)) and p["style"].get(k) != q["style"].get(k):
                return f"{k}: {p['style'].get(k)} for {q['style'].get(k)}"
    return None


def rule_fields(m) -> list[str]:
    """What a person set by hand on words or on a paragraph a block rewrite writes again, and Google's own green on a
    code span, is after it what it was: a colour is put back (the record's D29 proves the request); what no request is
    proven to put back, a highlight, a size, a font, an underline, a centred paragraph, refuses the block, never drops
    it. A list's items the edit did not change are not written again at all, so they keep every field. Each of
    FIELD_CASES; then a code span the edit writes, green as Google's import gives it."""
    bad = []
    for what, word, fields, style, text, edit, writes in FIELD_CASES:
        doc = _formatted(text, word, fields, style)
        how, lost = written_fields(text, doc.get(), doc.export(), text.replace(*edit), m)
        lost = {x for x in lost if x[:2] not in BULLET_OWN}
        if (how, lost) != ("block rewrite" if writes else "refused", set()):
            bad.append(f"{what}: {how}, {sorted(lost)[:2]}")
    for what, word, fields, style, text, edit, want in (*PLACE_CASES, *SECOND_CASES):
        doc = _formatted(text, word, fields, style)
        how, lost = written_fields(text, doc.get(), doc.export(), text.replace(*edit), m)
        lost = {x for x in lost if x[0] != "code"}
        if lost or want is not None and how != want or want is None and how not in ("block rewrite", "refused"):
            bad.append(f"{what}: {how}, {sorted(lost)[:2]}")
    for what, (fields, style) in UNIFORM.items():  # one formatting over the whole gdoc: a new item or paragraph has it
        text, edits = UNIFORM_EDITS
        base = D.Doc.parse(text, exact=False)
        doc = uniform(base.get(), base.export(), fields, style)
        for edit in edits:
            how, lost = written_fields(text, doc.get(), doc.export(), text.replace(*edit), m)
            if how != "requests" or lost:
                bad.append(f"{what} on all the gdoc, {edit}: {how}, {sorted(lost)[:2]}")
    for after in (FIELD_SPANS.replace("The", "One"), FIELD_SPANS.replace("beta", "gamma")):
        doc = D.Doc.parse(FIELD_SPANS)
        try:
            plan = m.plan_blocks(doc.get(), doc.export(), FIELD_SPANS, after, {}, m.Whole("model", "test"),
                                 (False, False))
        except m.Refusal as r:  # the check refusing the green's loss: no block written, so a fault of the writer
            bad.append(f"the green of each code span: refused, {r.reason[:80]}")
            continue
        doc.apply(plan.requests())
        greens = "".join(u for p in doc.paras() for u, ts, _ in p.atoms
                         if D._style(ts).get("foregroundColor") == D.CODE_GREEN)
        if not plan.blocks or plan.passed != plan.requests() or \
                greens != ("alphagamma" if "gamma" in after else "alphabeta"):
            bad.append(f"the green of each code span: {greens!r}")
    return bad


SPAN_JOINED = "Para before.\n\n`span one`\n\nMid `span two` text.\n\nPara after.\n"
SPAN_CASES = (  # (what, the edit, the words of code spans green after, those without)
    ("a span joined to the paragraph before it", (".\n\n`span one`", ".`span one`"), "span one|span two", ""),
    ("a span moved", ("`span one`\n\nMid `span two` text.\n\nPara after.",
                      "Mid `span two` text.\n\nPara after `span one`."), "span one|span two", ""),
    ("a new span in a paragraph", ("Para after", "Para `new` after"), "span one|span two|new", ""),
    ("a new span at a paragraph's end", ("after.", "after `new`"), "span one|span two|new", ""),
    ("a new paragraph opening with a span", ("Para after", "`new` words.\n\nPara after"), "span one|span two|new", ""),
    ("a kept word made a span", ("Para after", "`Para` after"), "span one|span two|Para", ""),
    ("a span changed", ("span two", "span three"), "span one|span three", ""),
    ("a paragraph of one new span", ("Para after.", "`new`\n\nPara after."), "span one|span two|new", ""),
    # its green's shape not proven (a test's `proven` refusing every colour put on, as `proven` refused this one
    # until the fourth live run proved a colour over a paragraph's whole text): written without it, not refused
    ("a paragraph of one new span, its green's shape not proven", ("Para after.", "`new`\n\nPara after."),
     "span one|span two", "new"))


def rule_spans(m) -> list[str]:
    """PT-066 plan step 6's remainder, the third live run (F3, CB-031 F15): a code span a write in place puts in or
    keeps has the green Google's import gives one, as a block rewrite's has; one the gdoc held without it has none; and
    where no request is proven to give it the span is written without it, not refused."""
    bad = []
    for what, edit, green, plain in SPAN_CASES:
        kept = m.proven
        if "not proven" in what:
            m.proven = lambda shape: shape[1] != "foregroundColor on" and kept(shape)
        try:
            bad += _spans_case(m, what, edit, green, plain)
        finally:
            m.proven = kept
    return bad


def _spans_case(m, what: str, edit: tuple, green: str, plain: str) -> list[str]:
    """One of SPAN_CASES, `rule_spans`'s."""
    bad = []
    for bare in (False, True):  # with `span one` as an earlier write left it, without its green
        doc = D.Doc.parse(SPAN_JOINED, exact=False)
        for p in doc.paras() if bare else ():
            if p.text.startswith("span one"):
                p.atoms[:] = [(u, D.style_key({k: v for k, v in D._style(ts).items() if k != "foregroundColor"}), o)
                              for u, ts, o in p.atoms]
        how, lost = written_fields(SPAN_JOINED, doc.get(), doc.export(), SPAN_JOINED.replace(*edit), m)
        if how == "refused":
            bad.append(f"{what}: refused")
            continue
        doc.apply(planned(m, SPAN_JOINED, doc.get(), doc.export(), SPAN_JOINED.replace(*edit)).requests())
        runs: tuple = ([], [])
        for p in doc.paras():
            for code, g in itertools.groupby(p.atoms, key=lambda a: (
                    (D._style(a[1]).get("weightedFontFamily") or {}).get("fontFamily") == D.MONO and a[0] != "\n",
                    D._style(a[1]).get("foregroundColor") == D.CODE_GREEN)):
                if code[0]:
                    runs[not code[1]].append("".join(a[0] for a in g))
        want = [[w for w in x.split("|") if w] for x in (green, plain)]
        if bare:
            want = [[w for w in want[0] if w != "span one"], want[1] + ["span one"]]
        if lost or [sorted(x) for x in runs] != [sorted(x) for x in want]:
            bad.append(f"{what}{', one span bare' if bare else ''}: {how}, green {runs[0]}, not {runs[1]}, "
                       f"{sorted(lost)[:2]}")
    return bad


SECOND_TEXT = "# Title\n\nAlpha beta.\n\nGamma delta.\n\n## Sub\n\nLast one.\n"
SECOND_HEAD = SECOND_TEXT.replace("Gamma delta.", "## New head\n\nGamma delta.")
SPAN_OFF = "Alpha `beta` gamma.\n\nMid `one` and `two` here.\n\nEnd.\n"


def rule_second(m) -> list[str]:
    """The gate of the third live run's build: a second sync of the gdoc md2gdoc itself left. A heading put in a gdoc
    of one formatting has none of it, so it says nothing of the body text a person puts in beside it next; and the
    green a span leaves on its words is no person's colour: the span made again is written, and the green goes with
    the code font, by the reset of the paragraph's whole text where no other colour or span in it stops that, else,
    since the fourth live run, off the words alone (`_greens_mended`, G7's request)."""
    bad = []

    def synced(doc: D.Doc, before: str, after: str, what: str) -> bool:
        how, lost = written_fields(before, doc.get(), doc.export(), after, m)
        lost = {x for x in lost if x[0] != "newline"}
        if how == "refused" or "rejected" in how or lost:
            bad.append(f"{what}: {how}, {sorted(lost)[:2]}")
            return False
        doc.apply(planned(m, before, doc.get(), doc.export(), after).requests())
        return True

    for name, (fields, style) in UNIFORM.items():
        for where, put in (("under", ("## New head\n\n", "## New head\n\nFresh words.\n\n")),
                           ("before", ("## New head", "Fresh words.\n\n## New head"))):
            base = D.Doc.parse(SECOND_TEXT, exact=False)
            doc = uniform(base.get(), base.export(), fields, style)
            if synced(doc, SECOND_TEXT, SECOND_HEAD, f"{name}, a new heading"):
                synced(doc, SECOND_HEAD, SECOND_HEAD.replace(*put), f"{name}, a paragraph {where} the new heading")
    # a highlight on the first paragraph alone, under the title: what is put in between takes none of it
    doc = _formatted(SECOND_TEXT, "Alpha beta.", {"backgroundColor": _RED}, {})
    how, lost = written_fields(SECOND_TEXT, doc.get(), doc.export(), SECOND_TEXT.replace("Alpha", "New.\n\nAlpha"), m)
    if lost:
        bad.append(f"a paragraph between the title and a highlighted one: {how}, {sorted(lost)[:2]}")
    for word, green in (("beta", "onetwo"), ("one", "betatwo")):  # with another span beside it too
        doc = D.Doc.parse(SPAN_OFF, exact=False)
        plain = SPAN_OFF.replace(f"`{word}`", word)
        if synced(doc, SPAN_OFF, plain, f"`{word}` made plain"):
            got = "".join(u for p in doc.paras() for u, ts, _ in p.atoms
                          if D._style(ts).get("foregroundColor") == D.CODE_GREEN)
            if got != green:
                bad.append(f"`{word}` made plain: green on {got}")
            synced(doc, plain, SPAN_OFF, f"`{word}` made plain, then code again")
    return bad


PERSON = (  # what the fuzz sets by hand: (a word's fields, its paragraph's)
    ({"foregroundColor": _RED}, {}), ({"foregroundColor": _RED}, {}), ({"foregroundColor": _RED}, {}),
    ({"backgroundColor": _RED}, {}), (_SIZE, {}), ({"underline": True}, {}), ({"smallCaps": True}, {}),
    ({"weightedFontFamily": {"fontFamily": "Lobster", "weight": 400}}, {}), ({}, {"alignment": "CENTER"}),
    ({}, {"lineSpacing": 200}), ({}, {"shading": {"backgroundColor": _RED}}), ({}, {"keepWithNext": True}),
    ({}, {"spaceAbove": {"magnitude": 24, "unit": "PT"}}),
    ({}, {"borderBottom": {"color": _RED, "width": {"magnitude": 1, "unit": "PT"}, "dashStyle": "SOLID"}}))


def person_file(r: random.Random) -> tuple[str, str]:
    """A file of paragraphs, some of two lines, headings, lists, code blocks and tables, every word but a few its own,
    and the file after one to three edits: a word put in, taken out, made longer or another, a unit or an item
    deleted, put in, moved or exchanged, two joined or one split, a heading made or unmade, a list's character."""
    made = itertools.count(1)

    def word() -> str:
        w = r.choice(("the", "item")) if r.random() < 0.1 else f"w{next(made)}q"
        return r.choice((w,) * 9 + (f"**{w}**", f"*{w}*", f"`{w}`", f"[{w}](https://example.com/x)", w + "."))

    def line(n: int = 5) -> str:
        return " ".join(word() for _ in range(r.randint(1, n)))

    def unit() -> list[str]:
        kind = r.random()
        if kind < 0.5:
            return [line() + (f"  \n{line()}" if r.random() < 0.3 else "")]
        if kind < 0.62:
            return ["#" * r.randint(1, 3) + " " + line(4)]
        if kind < 0.92:
            mark = r.choice(("- ", "- ", "* ", "1. "))
            return ["\n".join(mark.replace("1", str(n + 1)) + line(4) for n in range(r.randint(1, 5)))]
        return [r.choice(("```\nx = 1\ny = 2\n```", f"| {word()} | {word()} |\n| --- | --- |\n| c | d |"))]

    def items(u: str) -> bool:
        return u.startswith(("- ", "* ", "1. "))

    us: list[str] = []
    for _ in range(r.randint(2, 6)):
        new = unit()
        us += ([line()] if us and items(us[-1]) and items(new[0]) else []) + new
    after = list(us)
    for _ in range(r.randint(1, 3)):
        if not after:
            break
        k, what = r.randrange(len(after)), r.random()
        u = after[k]
        cells = [n for n, x in enumerate(after) if x.startswith("|")]
        lines_ = [n for n, x in enumerate(after) if not x.startswith(("|", "```", "#"))]
        if cells and lines_ and r.random() < 0.5:  # a word out of a table's cell into a line, or into one
            n, at = r.choice(cells), r.choice(lines_)
            if r.random() < 0.5:
                cell, *_ = re.findall(r"\w+", after[n])
                after[n], after[at] = after[n].replace(cell, "c", 1), after[at] + " " + cell
            else:
                found = re.findall(r"\bw\d+q\b", after[at])
                if found:
                    after[n] = after[n].replace("| c |", f"| {found[-1]} |")
                    after[at] = after[at].replace(found[-1], "", 1).replace("****", "").replace("``", "")
        elif what < 0.05 and not items(u) and not u.startswith(("```", "|")):  # every word of it another
            after[k] = ("## " if u[0] == "#" else "") + line()
        elif what < 0.08 and any(re.search(r"\w", x) for x in lines_ and [after[lines_[0]]]):  # a word into a new table
            found = re.findall(r"\bw\d+q\b", after[lines_[0]])
            if found:
                after[lines_[0]] = after[lines_[0]].replace(found[0], word(), 1)
                after.insert(r.randint(0, len(after)), f"| {found[0]} | b |\n| --- | --- |\n| c | d |")
        elif u.startswith(("```", "|")) or what < 0.2:
            after.pop(k)
        elif what < 0.3:
            after.insert(k, unit()[0])
        elif what < 0.4:
            after.insert(r.randrange(len(after)), after.pop(k))
        elif what < 0.47 and k + 1 < len(after) and not after[k + 1].startswith(("```", "|", "#", "- ", "* ", "1. ")):
            after[k:k + 2] = [u + " " + after[k + 1]]
        elif what < 0.53 and not items(u) and u[0] != "#" and " " in u:
            after[k:k + 1] = u.split(" ", 1)
        elif what < 0.6 and not items(u):
            after[k] = u.lstrip("# ") if u[0] == "#" else "## " + u.replace("  \n", " ")
        elif items(u) and what < 0.8:
            lines = u.split("\n")
            n, how = r.randrange(len(lines)), r.random()
            if how < 0.35:
                lines.pop(n)
            elif how < 0.65:
                lines.insert(n, lines[0].split(" ")[0] + " " + line(3))
            elif how < 0.85:
                lines.insert(r.randrange(len(lines)), lines.pop(n))
            else:
                lines[n] = r.choice(("* ", "- ", "1. ")) + lines[n].partition(" ")[2]
            if lines and lines[0][0].isdigit():
                lines = [re.sub(r"^\d+", str(n + 1), x) for n, x in enumerate(lines)]
            after[k:k + 1] = ["\n".join(lines)] if lines else []
        if after and what >= 0.6 and r.random() < 0.8:
            k = min(k, len(after) - 1)
            found = [m for m in re.finditer(r"\bw\d+q\b", after[k])]
            if found:
                m, how = r.choice(found), r.random()
                w = m.group(0)
                put = f"{w} {word()}" if how < 0.35 else w + "s" if how < 0.42 else word() if how < 0.55 else \
                    "" if how < 0.65 else w[:2] + "x" + w[2:] if how < 0.72 else w[:-2] + w[-1] + w[-2] if \
                    how < 0.79 else w[:2] + " " + w[2:] if how < 0.86 else w[:-1] + "Z" if how < 0.9 else w
                if how >= 0.9 and after[k][m.end():m.end() + 1] == " ":
                    after[k] = after[k][:m.end()] + after[k][m.end() + 1:]  # joined to the word after it
                after[k] = after[k][:m.start()] + put + after[k][m.end():]
        after = [x.strip() for x in after if re.search(r"\w", x)]
    return tuple("\n\n".join(x) + ("\n" if x else "") for x in (us, after))


def person_trial(m, r: random.Random) -> tuple[str, set, tuple]:
    """One file edited on a Doc a person formatted by hand: how md2gdoc writes it, and what it lost (`fields_lost`)."""
    before, after = person_file(r)
    doc = D.Doc.parse(before, exact=False) if before != after else None
    if doc is None or holds(doc.export()) != holds(before):
        return "none", set(), ()
    paras = [p for p, f in zip(doc.paras(), _doc_fields(doc.get())) if re.search(r"\w", p.text) and f[3] != "code"]
    set_ = []
    for p in r.sample(paras, min(len(paras), r.randint(1, 2))):
        word, (fields, style) = r.choice(list(re.finditer(r"\w+", p.text))), r.choice(PERSON)
        p.atoms[word.start():word.end()] = [(u, D.style_key({**D._style(ts), **fields}), o) for u, ts, o in
                                            p.atoms[word.start():word.end()]]
        p.style.update(copy.deepcopy(style))
        set_.append((word.group(0), fields or style))
    get, export = doc.get(), doc.export()
    plan = planned(m, before, get, export, after)
    if plan is None or isinstance(plan, m.Refusal):
        return "nothing written" if plan is None else "refused for formatting" if "formatting set" in plan.reason else \
            "refused", set(), ()
    if hasattr(m, "_Sent"):  # every batch passed the one check, which reads it as the model of a Doc does
        assert plan.passed == plan.requests(), (before, after)
        sent = D.Doc.of(get, export)
        sent.apply(plan.requests())
        assert sent_fault(m, get, plan.requests(), sent.get()) is None, (before, after, set_, sent_fault(
            m, get, plan.requests(), sent.get()))
    try:
        how, lost = written_fields(before, get, export, after, m)
    except (D.Refused, D.Unknown) as e:
        return "refused by Google", {("batch", str(e), "", "")}, (before, after, set_)

    def told(lost: set) -> set:
        return {x for x in lost if x[:2] not in BULLET_OWN and x[0] not in ("newline", "code")}

    lost = told(lost)
    if lost and plan.blocks:  # what the changes written in place beside the block lose is theirs: what they lose sent
        # alone, and Google's green on, or the formatting taken by, words they put in (their words here in capitals)
        ours, parts = {id(r) for b in plan.blocks for r in b["requests"]}, []
        for keep in (False, True):
            part = D.Doc.of(get, export)
            part.apply([r if id(r) in ours or not keep or "insertText" not in r else {"insertText": {
                **r["insertText"], "text": r["insertText"]["text"].upper()}} for r in plan.requests()
                if keep or id(r) not in ours])
            parts.append(told(fields_lost(get, part.get())))
        person = {x for x in lost if x[2] != "null" and x[2] != json.dumps(D.CODE_GREEN, sort_keys=True)}
        mine = {x for x in lost - parts[0] if x in parts[1] or x in person}
        if not mine:
            return how + ", in place beside it", lost, (before, after, set_)
        lost = mine
    return how, lost, (before, after, set_)


def person_fuzz(m, n: int, seed: int) -> tuple[collections.Counter, list]:
    r, ways, faults = random.Random(seed), collections.Counter(), []
    for k in range(n):
        how, lost, shown = person_trial(m, r)
        ways[how] += 1
        if lost or "rejected" in how:
            faults.append((how, sorted(lost), k, *shown))
    return ways, faults


TABLE_BEFORE = "Para one.\n\nPara two.\n\nPara end.\n"
TABLE = "| Name | Two words |\n| --- | --- |\n| c d | e, f |\n|  | g |\n\n"
TABLE_CASES = (  # (what, the md before, the md after, written or not)
    ("a table made between two paragraphs", TABLE_BEFORE, TABLE_BEFORE.replace("Para two", TABLE + "Para two"), True),
    ("a table made and a word changed elsewhere", TABLE_BEFORE,
     TABLE_BEFORE.replace("Para two", TABLE + "Para two").replace("end", "END"), True),
    ("a table made beside a word changed", TABLE_BEFORE, TABLE_BEFORE.replace("Para two", TABLE + "Para 2"), False),
    ("a table made last", TABLE_BEFORE, TABLE_BEFORE + "\n" + TABLE, False),
    ("a table made after a heading", "# Head\n\nPara.\n", "# Head\n\n" + TABLE + "Para.\n", False),
    ("a table made with a column on the right", TABLE_BEFORE, TABLE_BEFORE.replace(
        "Para two", TABLE.replace("| --- | --- |", "| --- | --: |") + "Para two"), False),
    # bold in the first row, which Google's table has bold whole and its export writes plain: read so
    *((f"a table made, its header's {what}", TABLE_BEFORE, TABLE_BEFORE.replace("Para two", TABLE.replace(
        "Name", cell) + "Para two"), writes) for what, cell, writes in (
            ("word bold", "**Name**", True), ("words partly bold", "a **Name** b", True), ("cell empty", "", True),
            ("word italic", "*Name*", False), ("word code", "`Name`", False), ("word struck", "~~Name~~", False),
            ("word a link", "[Name](https://example.com/x)", False), ("word bold italic", "***Name***", False))),
    # a body cell's words italic, code, struck or a link: refused until the fourth live run, whose cells proved the
    # styles
    *((f"a table made, a cell's {what}", TABLE_BEFORE, TABLE_BEFORE.replace("Para two", TABLE.replace(
        "c d", cell) + "Para two"), writes) for what, cell, writes in (
            ("words bold", "**c d**", True), ("word italic", "a *c* d", True), ("words code", "`c d`", True),
            ("words struck", "~~c d~~", True), ("words a link", "[c d](https://example.com/x)", True),
            ("cell empty", "", True))),
    ("a table deleted", TABLE_BEFORE.replace("Para two", TABLE + "Para two"), TABLE_BEFORE, True),
    ("a table and the paragraph after it deleted", TABLE_BEFORE.replace("Para two", TABLE + "Para two"),
     "Para one.\n\nPara end.\n", False),
    ("a table and the paragraph before it deleted", TABLE_BEFORE.replace("Para end", TABLE + "Para end"),
     "Para one.\n\nPara end.\n", False),
    ("a table deleted before a code block", "# Head\n\n" + TABLE + "```\nx = 1\n```\n", "# Head\n\n```\nx = 1\n```\n",
     False),
    ("a table deleted before a heading", "Para.\n\n" + TABLE + "# Head\n", "Para.\n\n# Head\n", False),
    ("a table deleted last", "Para.\n\n" + TABLE, "Para.\n", False),
    ("everything deleted, a table among it", TABLE_BEFORE.replace("Para two", TABLE + "Para two"), "", True),
    ("the paragraphs before and after a first table deleted", "Para one.\n\n" + TABLE + "Mid.\n\nNext.\n\nEnd.\n",
     TABLE + "Next.\n\nEnd.\n", True),
    ("a table's row deleted", TABLE_BEFORE.replace("Para two", TABLE + "Para two"), TABLE_BEFORE.replace(
        "Para two", TABLE.replace("| c d | e, f |\n", "") + "Para two"), "requests"))


def rule_tables(m) -> list[str]:
    """A table put in between two plain paragraphs, by `insertTable` at the empty one between them and its cells
    filled, and a table deleted with the empty paragraph after it, as the live run's E2 did both (both runs); a whole
    gdoc that holds one deleted (TB-001, TB-558 raw D44). Each of TABLE_CASES written so, the gdoc then read as the md,
    every unit left alone as it was field by field, the next sync quiet; or PD-006's refusal, nothing written: a table
    anywhere else, or one whose column is aligned. A table's rows put in or taken out: `rule_rows`."""
    return _cases(m, TABLE_CASES)


ROWS_MD = "Para one.\n\n| Name | Value |\n| --- | --- |\n| alpha cell | one |\n| beta cell | two |\n" \
    "| gamma cell | three |\n\nPara end.\n"
A_ROW, B_ROW, C_ROW = (x + "\n" for x in ROWS_MD.split("\n")[4:7])
X_ROW, Y_ROW = "| xi cell | four |\n", "| omega cell | five |\n"
BODY = A_ROW + B_ROW + C_ROW
ROW_CASES = (  # (what, the rows before, after, how), each in ROWS_MD
    ("a row added in the middle", BODY, A_ROW + X_ROW + B_ROW + C_ROW, "requests"),
    ("a row added last", BODY, BODY + X_ROW, "requests"),
    ("two rows added in the middle", BODY, A_ROW + X_ROW + Y_ROW + B_ROW + C_ROW, "requests"),
    ("three rows added last", A_ROW, A_ROW + X_ROW + Y_ROW + B_ROW, "requests"),
    ("a row under the header deleted", BODY, B_ROW + C_ROW, "requests"),
    ("a middle row deleted", BODY, A_ROW + C_ROW, "requests"),
    ("two rows deleted", BODY, C_ROW, "requests"),
    ("a row deleted and one added", BODY, B_ROW + C_ROW + X_ROW, "requests"),
    ("a row moved down", BODY, B_ROW + C_ROW + A_ROW, "requests"),
    ("a row added, words changed in the rows beside it", BODY,
     A_ROW.replace("alpha", "ALPHA") + X_ROW + B_ROW.replace("two", "second two") + C_ROW, "requests"),
    ("a row deleted, words changed in the one after it", BODY, B_ROW.replace("beta", "a beta") + C_ROW, "requests"),
    ("a row like the one before it added", BODY, A_ROW + B_ROW + B_ROW + C_ROW, "requests"),
    ("one of three equal rows deleted", A_ROW * 3, A_ROW * 2, "block rewrite"),
    ("a row of styled words", BODY, A_ROW + "| **xi** y | `code` z |\n| *xi* y | ~~code~~ z |\n"
     "| [xi](https://example.com/x) y | **four** |\n" + B_ROW + C_ROW, "requests"),
    ("a row with an empty cell, and one of none", BODY, A_ROW + "|  | four |\n|  |  |\n" + B_ROW + C_ROW, "requests"),
    ("a row of one cell, and one of three", BODY, A_ROW + "| xi |\n| xi | four | five |\n" + B_ROW + C_ROW,
     "requests"),
    ("a row of an escaped pipe", BODY, A_ROW + "| xi \\| y | four |\n" + B_ROW + C_ROW, "requests"),
    ("a row typed with no pipes", BODY, A_ROW + "xi = 4\n" + B_ROW + C_ROW, "requests"),
    ("a row added under a row of one empty cell", "| alpha |  |\n", "| alpha |  |\n" + X_ROW, "requests"),
    # by one row beside it written again: no request was measured under the header, or on the last row
    ("a row added under the header", BODY, X_ROW + BODY, "block rewrite"),
    ("the last row deleted", BODY, A_ROW + B_ROW, "block rewrite"),
    ("the last two rows deleted", BODY, A_ROW, "block rewrite"),
    ("two rows exchanged", A_ROW + B_ROW, B_ROW + A_ROW, "block rewrite"),
    ("the last row put first", BODY, C_ROW + A_ROW + B_ROW, "block rewrite"),
    ("a row split in two", BODY, "| alpha |  |\n| cell | one |\n" + B_ROW + C_ROW, "block rewrite"),
    ("a row added under a row of code", "| `a` b | one |\n" + B_ROW, "| `a` b | one |\n" + X_ROW + B_ROW,
     "block rewrite"),
    # refused: not measured
    ("a row added last under a row of code", "| `a` b | one |\n", "| `a` b | one |\n" + X_ROW, False),
    ("a row added to a table of no rows", "", A_ROW, False),
    ("a table's only row deleted", A_ROW, "", False),
    # (a whole cell of code, and words bold in the middle of a cell, refused until the fourth live run proved the
    # styles over a cell's whole text and part of it: `rule_rows_measured`)
    ("a row of a pipe in code, which the export writes bare", BODY, A_ROW + "| `a\\|b` x | four |\n" + B_ROW + C_ROW,
     False),
    ("a row with an image", BODY, A_ROW + "| ![x](https://example.com/i.png) | four |\n" + B_ROW + C_ROW, False),
    ("a row with a line break", BODY, A_ROW + "| xi<br>y | four |\n" + B_ROW + C_ROW, False),
    ("a row with a non-breaking space at a cell's edge", BODY, A_ROW + "| \xa0xi | four |\n" + B_ROW + C_ROW, False))
ROW_CASES_MEASURED = (  # of ROW_CASES, those the fourth live run's rows write by requests
    ("one of three equal rows deleted", A_ROW * 3, A_ROW * 2, "requests"),
    ("a row added under the header", BODY, X_ROW + BODY, "requests"),
    ("the last row deleted", BODY, A_ROW + B_ROW, "requests"),
    ("the last two rows deleted", BODY, A_ROW, "requests"),
    ("two rows exchanged", A_ROW + B_ROW, B_ROW + A_ROW, "requests"),
    ("the last row put first", BODY, C_ROW + A_ROW + B_ROW, "requests"),
    ("a row added under a row of code", "| `a` b | one |\n" + B_ROW, "| `a` b | one |\n" + X_ROW + B_ROW, "requests"),
    ("a row added last under a row of code", "| `a` b | one |\n", "| `a` b | one |\n" + X_ROW, "requests"),
    ("a row added to a table of no rows", "", A_ROW, False),  # refused: under the header alone Google makes it a
    # second header row (H2 `a row under the header alone`, both runs)
    ("a table's only row deleted", A_ROW, "", "requests"),
    ("a row of a whole cell of code", BODY, A_ROW + "| `xi` | four |\n" + B_ROW + C_ROW, "requests"),
    ("a row of words bold in the middle of a cell", BODY, A_ROW + "| a **xi** b | four |\n" + B_ROW + C_ROW,
     "requests"))
ROW_MORE = (  # the same, each md whole
    ("a row added last and the paragraph after the table changed", ROWS_MD,
     ROWS_MD.replace(C_ROW, C_ROW + X_ROW).replace("Para end", "The end"), "requests"),
    ("the last row deleted and the paragraph after the table changed", ROWS_MD,
     ROWS_MD.replace(C_ROW, "").replace("Para end", "The end"), "block rewrite"),
    ("the last row deleted and a paragraph put in after the table", ROWS_MD,
     ROWS_MD.replace(C_ROW, "").replace("Para end", "A new one.\n\nPara end"), "block rewrite"),
    ("a row added last and a paragraph after the table", ROWS_MD,
     ROWS_MD.replace(C_ROW, C_ROW + X_ROW).replace("Para end", "A new one.\n\nPara end"), "requests"),
    ("a row added and the header's alignment changed", ROWS_MD,
     ROWS_MD.replace("--- |\n", "--: |\n").replace(B_ROW, X_ROW + B_ROW), False),
    ("the last row deleted and the header's alignment changed", ROWS_MD,
     ROWS_MD.replace("--- |\n", "--: |\n").replace(C_ROW, ""), False),
    ("a table made two by a second `| --- |` line", ROWS_MD,
     ROWS_MD.replace(B_ROW, "\n" + B_ROW + "| --- | --- |\n"), False),
    ("two tables made one", ROWS_MD.replace(B_ROW, "\n" + B_ROW + "| --- | --- |\n"),
     ROWS_MD.replace(B_ROW, B_ROW + "| --- | --- |\n"), False),
    ("a row added to the first of two tables", ROWS_MD.replace(B_ROW, B_ROW + "\n| Two | b |\n| --- | --- |\n"),
     ROWS_MD.replace(B_ROW, B_ROW + X_ROW + "\n| Two | b |\n| --- | --- |\n"), "requests"))
ROW_CHAINS = (  # (what, a word a person highlighted, each edit made on the md the sync before left, and its way)
    ("a new row edited, then deleted, then rows added last", "", (
        ((A_ROW, A_ROW + X_ROW), "requests"), (("xi cell", "xi new cell"), "requests"),
        ((X_ROW.replace("xi", "xi new"), ""), "requests"), ((C_ROW, C_ROW + Y_ROW + X_ROW), "requests"),
        ((X_ROW, ""), "block rewrite"), ((A_ROW, X_ROW + A_ROW), "block rewrite"))),
    ("rows added and deleted beside a highlighted one", "alpha", (
        ((B_ROW, B_ROW + X_ROW), "requests"), ((X_ROW, ""), "requests"), ((C_ROW, Y_ROW + C_ROW), "requests"),
        ((B_ROW, ""), "requests"))))


ROW_LOOKS = (  # (what, where it is set, the value each body row gets: one for all, or one each)
    ("a cell background", "cell", ({"backgroundColor": {"color": {"rgbColor": {"red": 1}}}},) * 3),
    ("a cell background each", "cell", tuple({"backgroundColor": {"color": {"rgbColor": {c: 1}}}} for c in (
        "red", "green", "blue"))),
    ("a paragraph alignment", "paragraph", ({"alignment": "CENTER"},) * 3),
    ("a paragraph alignment each", "paragraph", ({"alignment": "CENTER"}, {"alignment": "END"}, {})),
    ("a word colour", "words", ({"foregroundColor": {"color": {"rgbColor": {"red": 1}}}},) * 3),
    ("a word colour each", "words", tuple({"foregroundColor": {"color": {"rgbColor": {c: 1}}}} for c in (
        "red", "green", "blue"))))
ROW_EDITS = (  # (what, the md after, written where every row has the same look)
    ("the last row deleted", ROWS_MD.replace(C_ROW, ""), True),
    ("a row moved down", ROWS_MD.replace(A_ROW, "").replace(C_ROW, C_ROW + A_ROW), True),
    ("two rows exchanged", ROWS_MD.replace(A_ROW + B_ROW, B_ROW + A_ROW), True),
    ("a row added under the header", ROWS_MD.replace(A_ROW, X_ROW + A_ROW), False),
    ("a row added in the middle", ROWS_MD.replace(B_ROW, X_ROW + B_ROW), False),
    ("a middle row deleted", ROWS_MD.replace(B_ROW, ""), True),
    ("the last row deleted, a word changed above it", ROWS_MD.replace(C_ROW, "").replace("beta", "BETA"), True),
    ("a word changed in a cell", ROWS_MD.replace("beta cell", "beta box"), True))
SWAP_HEAD = "Para one.\n\n| Name | Value |\n| --- | --- |\n"
SWAPS = (  # (what, the rows before, after, written without the check: in place or by a block rewrite)
    ("the first and last of five rows exchanged",
     ("beta | item", "beta | one", "item | item", "x3 | alpha", "x1 | alpha"),
     ("x1 | alpha", "beta | one", "item | item", "x3 | alpha", "beta | item"), "in place"),
    ("two rows exchanged with one between, words added", ("alpha cell | one", "beta cell | two", "gamma cell | three"),
     ("gamma cell | three", "beta cell | two", "alpha cell | one two"), "block rewrite"),
    ("a row deleted, the next given more words, one added", ("one | gamma", "the | item"),
     ("the | item yes", "x1 beta | the"), "in place"),
    ("two rows exchanged with two between, words changed", ("beta x2 | item the", "one yes | gamma", "yes | alpha",
                                                            "x1 | the"),
     ("x1 | the", "one yes | gamma", "yes | alpha", "x2 the | beta x3"), "block rewrite"),
    # as near to its own old words as to the other row's, which `_rows_moved` passes: `_rewrite_rows` refuses it
    ("a row grown into a copy of the one above, that one cut short", ("x1 alpha | z", "alpha | z"),
     ("x9 | z", "x1 alpha | z"), "block rewrite"))
ORDINARY = (  # (what, the rows before, after): written, each row a colour of its own
    ("a word changed in a cell", ("alpha cell | one", "beta cell | two"), ("alpha box | one", "beta cell | two")),
    ("a word another row holds added to a row", ("x1 | beta x3", "one | x1 beta", "item one | x1", "one | yes"),
     ("x1 | beta x3", "one | x1 beta yes", "item one | x1", "one | yes the")),
    ("a cell edited wholly to new words", ("alpha | one", "beta | two"), ("alpha | seven", "beta | two")))


def row_looks(m) -> list[str]:
    """What a person set on a table's rows, one look on every body row or one each (`ROW_LOOKS`), through each edit of
    `ROW_EDITS`: every row the md keeps has, after the write, its cells' backgrounds, its paragraphs' alignment and its
    words' colours as before, whichever row of the gdoc now holds its words; or the edit is refused. A look every row
    has is no reason to refuse; one each refuses a row deleted or given another row's words."""
    bad = []

    def looks(get: dict) -> dict:  # each body row's words, and what it holds of the three
        out = {}
        table = next(el["table"] for el in get["body"]["content"] if "table" in el)
        for row in table["tableRows"][1:]:
            cells = row["tableCells"]
            words = tuple("".join(e["textRun"]["content"] for p in c["content"] for e in p["paragraph"]["elements"]
                                  if "textRun" in e).strip() for c in cells)
            out[words] = json.dumps([(c.get("tableCellStyle", {}).get("backgroundColor"),
                                      [p["paragraph"]["paragraphStyle"].get("alignment") for p in c["content"]],
                                      [e["textRun"]["textStyle"].get("foregroundColor") for p in c["content"]
                                       for e in p["paragraph"]["elements"] if "textRun" in e and
                                       e["textRun"]["content"].strip()]) for c in cells], sort_keys=True)
        return out

    for what, where, values in ROW_LOOKS:
        base = D.Doc.parse(ROWS_MD, exact=False)
        get, export = copy.deepcopy(base.get()), base.export()
        table = next(el["table"] for el in get["body"]["content"] if "table" in el)
        for row, value in zip(table["tableRows"][1:], values):
            for cell in row["tableCells"]:
                if where == "cell":
                    cell["tableCellStyle"] = {**cell.get("tableCellStyle", {}), **value}
                for p in cell["content"]:
                    if where == "paragraph":
                        p["paragraph"]["paragraphStyle"].update(value)
                    for e in p["paragraph"]["elements"]:
                        if where == "words" and "textRun" in e:
                            e["textRun"]["textStyle"] = {**e["textRun"].get("textStyle", {}), **value}
        for edit, after, written in ROW_EDITS:
            plan = planned(m, ROWS_MD, get, export, after)
            if plan is None or isinstance(plan, m.Refusal):
                if written and len({json.dumps(v) for v in values}) == 1 and "set in the gdoc" in str(plan.reason):
                    bad.append(f"{what}, {edit}: refused for the look every row has the same")
                continue
            doc = D.Doc.of(get, export)
            doc.apply(plan.requests())
            was, now = looks(get), looks(doc.get())
            # the model holds no cell's own style: each row's comes along with the row, which only a row's own
            # request puts in (none: what the request gives is not measured, `_row_looks`) or deletes
            rows = [row["tableCells"] for row in table["tableRows"]]
            for r in plan.requests():
                (name, body), = r.items()
                if name in ("insertTableRow", "deleteTableRow"):
                    at = body["tableCellLocation"]["rowIndex"]
                    rows[at:at + 1] = ([*rows[at:at + 1], None] if body.get("insertBelow") else [None, *rows[at:at + 1]]
                                       ) if name == "insertTableRow" else []
            now_table = next(el["table"] for el in doc.get()["body"]["content"] if "table" in el)
            for row, cells in zip(now_table["tableRows"], rows):
                for c, old in zip(row["tableCells"], cells or ()):
                    c["tableCellStyle"] = old.get("tableCellStyle", {})
            now = looks({"body": {"content": [{"table": now_table}]}})
            moved = [w for w in was if w in now and was[w] != now[w]]
            if moved:
                bad.append(f"{what}, {edit}: the row {moved[0]} lost its look: {was[moved[0]]} {now[moved[0]]}")
    colours = [{"red": 1}, {"blue": 1}, {"green": 1}, {"red": 0.5}, {"blue": 0.5}]

    def looked(rows: tuple, where: str) -> tuple:  # each row a background of its own, or the first row centred
        text = SWAP_HEAD + "".join(f"| {r} |\n" for r in rows) + "\nPara end.\n"
        base = D.Doc.parse(text, exact=False)
        get = copy.deepcopy(base.get())
        table = next(el["table"] for el in get["body"]["content"] if "table" in el)
        for i, row in enumerate(table["tableRows"][1:]):
            for cell in row["tableCells"]:
                if where == "cell":
                    cell["tableCellStyle"] = {**cell.get("tableCellStyle", {}),
                                              "backgroundColor": {"color": {"rgbColor": colours[i]}}}
                elif not i:
                    cell["content"][0]["paragraph"]["paragraphStyle"]["alignment"] = "CENTER"
        return text, get, base.export()

    for what, rows, after, path in SWAPS:  # a row given another row's words keeps its own look: refused, both paths
        for where in ("cell", "paragraph"):
            text, get, export = looked(rows, where)
            plan = planned(m, text, get, export, SWAP_HEAD + "".join(f"| {r} |\n" for r in after) + "\nPara end.\n")
            if not isinstance(plan, m.Refusal) or "another row's words" not in plan.reason + str(plan.detail):
                bad.append(f"{what} ({path}), a look by {where}: written, its row's look on another row's words")
    for what, rows, after in ORDINARY:
        text, get, export = looked(rows, "cell")
        plan = planned(m, text, get, export, SWAP_HEAD + "".join(f"| {r} |\n" for r in after) + "\nPara end.\n")
        if plan is None or isinstance(plan, m.Refusal):
            bad.append(f"{what}, each row a colour of its own: refused, {getattr(plan, 'reason', '')[:120]}")
    return bad


# The row requests proven before the fourth live run (stage 7), which measured them in more places (G4, H2): the
# rule of a table's rows (`rule_rows`) is held with these alone, so that a row written again beside one put in or
# deleted, which the rows it measures no longer need, stays tested; `rule_rows_measured` holds the stage's
STAGE_6_ROWS = frozenset({("deleteTableRow", "", "body row", "", "", "body row", ""),
                          ("insertTableRow", "below", "body row", "", "", "body row", ""),
                          ("insertTableRow", "below", "body row", "", "", "edge", "")})


def rule_rows(m) -> list[str]:
    """`_rule_rows` with the row requests proven before the fourth live run alone (STAGE_6_ROWS)."""
    kept = m.proven
    m.proven = lambda shape: (shape[0] not in m.ROW_REQUESTS or shape in STAGE_6_ROWS) and kept(shape)
    try:
        return _rule_rows(m)
    finally:
        m.proven = kept


def rule_rows_measured(m) -> list[str]:
    """The fourth live run's rows (G4, H2, both runs): a row put in under the header, last or under a row of code, and
    the last rows deleted, each by its row request, where the rows before measured none and one row beside was written
    again or the change refused; the gdoc then the md's, every unit left alone as it was, the next sync quiet. The
    last row deleted and a paragraph put in after the table, each in place alone and together hole W2, is the
    table's block rewrite with the paragraph in place, as before the run (`plan_blocks` tries one change by its block
    first), not the paragraph's block alone, whose insert no run sent there."""
    cases = [(what, *(ROWS_MD.replace(BODY, x) for x in (before, after)), how)
             for what, before, after, how in ROW_CASES_MEASURED]
    cases.append(("the last row deleted and a paragraph put in after the table", ROWS_MD,
                  ROWS_MD.replace(C_ROW, "").replace("Para end", "A new one.\n\nPara end"), True))
    return _cases(m, cases)


def _rule_rows(m) -> list[str]:
    """A table's rows put in and deleted, each row kept the row it was: by `insertTableRow` below a plain row and
    `deleteTableRow` above another, as TB-001 and TB-558 raw D36 and D37 and the live run's W5 did them; where no such
    request was measured, by one row beside it written again; else PD-006's refusal. Then what a person set."""
    bad = _cases(m, [(what, *(ROWS_MD.replace(BODY, x) for x in (before, after)), how)
                     for what, before, after, how in ROW_CASES] + [*ROW_MORE])
    add, gone = (B_ROW, B_ROW + X_ROW), (B_ROW, "")
    red = {"backgroundColor": _RED}
    for what, word, edits, want in (
            ("a highlight in another row", "alpha", [add], "requests"),
            ("a highlight in the row deleted", "beta", [gone], "requests"),
            ("a highlight in the row above a new one, which goes in under the next", "beta", [add], "block rewrite"),
            ("a highlight in a row moved", "beta", [gone, (C_ROW, C_ROW + B_ROW)], "refused"),
            ("a highlight in the last row, deleted", "gamma", [(C_ROW, "")], "refused"),
            ("a highlight in the row above the last, deleted", "beta", [(C_ROW, "")], "refused"),
            ("a highlight in the first of two equal rows, the last deleted", "beta", [gone], "requests"),
            ("a highlight in the last of two equal rows", "beta", [gone], "refused")):
        text = ROWS_MD.replace(B_ROW, B_ROW * 2) if "equal" in what else ROWS_MD
        doc = _formatted(text, word, red, {})
        if "the last of two" in what:
            first, last = (p for p in doc.paras() if p.text == "beta cell\n")
            first.atoms, last.atoms = last.atoms, first.atoms
        after = text.replace(*edits[0], 1)
        for edit in edits[1:]:
            after = after.replace(*edit)
        how, lost = written_fields(text, doc.get(), doc.export(), after, m)
        if how != want or lost:
            bad.append(f"{what}: {how}, {sorted(lost)[:2]}")
    base = D.Doc.parse(ROWS_MD, exact=False)

    def cells(style: dict) -> dict:  # a person's own style on the cells of the row `beta cell`, which the model does
        get = copy.deepcopy(base.get())  # not hold; or a column's alignment, on every cell
        table = next(el["table"] for el in get["body"]["content"] if "table" in el)
        for row in table["tableRows"]:
            for cell in row["tableCells"]:
                if "alignment" in style:
                    cell["content"][0]["paragraph"]["paragraphStyle"].update(style)
                elif row is table["tableRows"][2]:
                    cell["tableCellStyle"] = style
        return get

    moved = ROWS_MD.replace(BODY, A_ROW + C_ROW + X_ROW + B_ROW + Y_ROW)
    for what, style, after, want in (
            ("a coloured row moved", red, moved, "coloured"),
            ("a row coloured black moved", {"backgroundColor": {"color": {"rgbColor": {}}}}, moved, "coloured"),
            ("a coloured row deleted", red, ROWS_MD.replace(B_ROW, ""), None),
            ("a row added under a coloured one", red, ROWS_MD.replace(B_ROW, B_ROW + X_ROW), None),
            ("a row added last, under a coloured one", red, ROWS_MD.replace(C_ROW, X_ROW), None),
            ("a row deleted, the column centred", {"alignment": "CENTER"}, ROWS_MD.replace(B_ROW, ""), None),
            ("a row added, the column centred", {"alignment": "CENTER"}, ROWS_MD.replace(B_ROW, X_ROW + B_ROW),
             "alignment"),
            ("the last row deleted, the coloured one above it written again", red, ROWS_MD.replace(C_ROW, ""),
             "coloured"),
            ("a row added to a table with merged cells", {"columnSpan": 2}, ROWS_MD.replace(A_ROW, A_ROW + X_ROW),
             "merged cells"),
            ("a row deleted from a table with merged cells", {"rowSpan": 2}, ROWS_MD.replace(A_ROW, ""),
             "merged cells")):
        text = ROWS_MD if after is not moved else ROWS_MD.replace(BODY, BODY + X_ROW + Y_ROW)
        base = D.Doc.parse(text, exact=False)
        plan = planned(m, text, cells(style), base.export(), after)
        why = f"{plan.reason} {plan.cause}" if isinstance(plan, m.Refusal) else None
        if (why is None) != (want is None) or want and {"coloured": "backgroundColor"}.get(want, want) not in (
                why + plan.detail):
            bad.append(f"{what}: {why}")
    base = D.Doc.parse(ROWS_MD, exact=False)
    for after in (ROWS_MD.replace(A_ROW, "").replace(C_ROW, C_ROW + X_ROW + Y_ROW), ROWS_MD.replace(B_ROW, X_ROW * 2)):
        plan, sent = planned(m, ROWS_MD, base.get(), base.export(), after), D.Doc.parse(ROWS_MD, exact=False)
        sent.apply(plan.requests())
        if fault := sent_fault(m, base.get(), plan.requests(), sent.get()):
            bad.append(f"the batch read as the model reads it: {fault}")
    doc = D.Doc.parse(ROWS_MD.replace("| two |", "|  |"), exact=False)  # an empty cell whose newline is bold, as a
    next(el for el in doc.body if isinstance(el, D.Table)).rows[2][1][0].atoms = [
        ("\n", D.style_key({"bold": True}), None)]  # bold word deleted leaves it
    plan = planned(m, ROWS_MD.replace("| two |", "|  |"), doc.get(), doc.export(), ROWS_MD)  # refused, or written
    if not isinstance(plan, m.Refusal):  # plain: the bold taken off, since the fourth live run proved `bold off` over
        doc.apply(plan.requests())  # a cell's whole text (H2)
        if "| two |" not in doc.export():
            bad.append("plain words put in an empty cell whose newline is bold: written, bold in the gdoc")
    # the last row deleted, a copy of a row above it: the row above the last, whose word `item` is underlined, would be
    # deleted and the last given its words, and `item`, which the last row holds already, would lose its underline
    text = ROWS_MD.replace(BODY, "| six | item |\n| nine | item twelve |\n| six | item |\n")
    doc = D.Doc.parse(text, exact=False)
    p = next(p for p in doc.paras() if p.text == "item twelve\n")
    p.atoms[:4] = [(u, D.style_key({**D._style(ts), "underline": True}), o) for u, ts, o in p.atoms[:4]]
    how, lost = written_fields(text, doc.get(), doc.export(), text.replace("| six | item |\n\n", "\n"), m)
    if how != "refused" or lost:
        bad.append(f"a formatted word in the row above the last, the last a copy of another row deleted: {how}, {lost}")
    f = Folder(m)  # a table md2gdoc made (`insertTable`, whose cells' paragraphs differ from the import's), then rows
    try:
        made = "Para one.\n\n| Name | Value |\n| --- | --- |\n" + A_ROW + B_ROW + "\nPara end.\n"
        drive, before = ModelDrive(D.Doc.parse("Para one.\n\nPara end.\n", exact=False)), "Para one.\n\nPara end.\n"
        f.put(before, before, drive.doc.export())
        for after, want in ((made, "block rewrite"), (made.replace(B_ROW, B_ROW + X_ROW), "requests"),
                            (made.replace(B_ROW, X_ROW + B_ROW + X_ROW), "requests"), (made, "block rewrite"),
                            (made.replace(A_ROW, ""), "requests"), (made.replace(A_ROW, X_ROW), "block rewrite")):
            f.md.write_text(after, encoding="utf-8")
            calls = len(drive.calls)
            code, out, err = f.run(drive, "sync")
            how, again = block_way(way(drive, calls, code), out, err), f.run(drive, "sync")
            if (code, how) != (0, want) or again[0] or "in sync" not in again[1]:
                bad.append(f"a table md2gdoc made, then {after.split(chr(10))[4:7]}: exit {code}, {how} {err[-200:]}")
                break
    finally:
        f.close()
    f = Folder(m)  # a row of more cells than the header: the gdoc as Google's import gives it, the md keeps its own
    try:
        after = ROWS_MD.replace(A_ROW, A_ROW + "| xi | four | five |\n")
        drive = ModelDrive(D.Doc.parse(ROWS_MD, exact=False))
        f.put(after, ROWS_MD, drive.doc.export())
        code, out, err = f.run(drive, "sync")
        again = f.run(drive, "sync")
        if code or f.md.read_text(encoding="utf-8") != after or "| xi | four |\n" not in drive.doc.export() or \
                drive.doc.export() != D.Doc.parse(after, exact=False).export() or "in sync" not in again[1]:
            bad.append(f"a row of more cells than the header: exit {code}, {f.md.read_text(encoding='utf-8')!r}")
    finally:
        f.close()
    for what, word, chain in ROW_CHAINS:  # each edit on the gdoc md2gdoc's write before left, the next sync quiet
        f = Folder(m)
        try:
            doc = _formatted(ROWS_MD, word, red, {}) if word else D.Doc.parse(ROWS_MD, exact=False)
            drive, before = ModelDrive(doc), ROWS_MD
            f.put(ROWS_MD, ROWS_MD, drive.doc.export())
            for n, (edit, want) in enumerate(chain):
                after = before.replace(*edit)
                f.md.write_text(after, encoding="utf-8")
                get, calls = drive.doc.get(), len(drive.calls)
                code, out, err = f.run(drive, "sync")
                how, again = block_way(way(drive, calls, code), out, err), f.run(drive, "sync")
                lost = {x for x in fields_lost(get, drive.doc.get()) if x[:2] not in BULLET_OWN}
                bold = [[(r if r[0][0] != "row" else (r[0], tuple((x, st - {"strong"}, y) for x, st, y in r[1])), h)
                         for r, h in holds(x)] for x in (drive.doc.export(), after)]
                if (code, how) != (0, want) or bold[0] != bold[1] or lost or again[0] or "in sync" not in again[1]:
                    bad.append(f"{what}, edit {n + 1}: exit {code}, {how}, {sorted(lost)[:2]} {err[-160:]}")
                    break
                before = after
        finally:
            f.close()
    f = Folder(m)  # comments: of the rows written again, those on the words deleted are carried to where they now are
    try:
        drive = ModelDrive(D.Doc.parse(ROWS_MD, exact=False))
        for word in ("alpha", "cell", "gamma", "three"):  # `cell` in the row written again, and kept
            drive.comment(word, f"why {word}?", author="Ann")
        f.put(ROWS_MD.replace(A_ROW, X_ROW + A_ROW), ROWS_MD, drive.doc.export())
        code, out, err = f.run(drive, "sync")
        mine = [(c["anchored"], c["content"][:10]) for c in drive.comments if c["author"] == "token user"]
        if code != 0 or mine != [("alpha", "why alpha?")]:
            bad.append(f"the comments of the rows: exit {code}, {mine} {(out + err)[:160]}")
        # a word changed in a cell where no smaller request is proven: the cell's words written again in place, its
        # row and the others kept, so a comment on a word of that cell is carried, and one in another cell stays
        # (since the fourth live run proved a cell's words deleted and put in in part, those smaller requests are
        # refused here, for the case)
        text = ROWS_MD.replace(A_ROW, "| alpha xray | one |\n")
        drive = ModelDrive(D.Doc.parse(text, exact=False))
        for word in ("alpha", "one"):
            drive.comment(word, f"why {word}?", author="Ann")
        f.put(text.replace("xray", "yank"), text, drive.doc.export())
        kept = m.proven
        m.proven = lambda shape: not (shape[2] == "cell" and shape[3] in ("part", "inside", "end")) and kept(shape)
        try:
            code, out, err = f.run(drive, "sync")
        finally:
            m.proven = kept
        mine = [(c["anchored"], c["content"][:10]) for c in drive.comments if c["author"] == "token user"]
        how = block_way(way(drive, 0, code), out, err)
        if (code, how) != (0, "block rewrite") or mine != [("alpha", "why alpha?")]:
            bad.append(f"the comments of a cell written again: exit {code}, {mine} {(out + err)[:160]}")
        drive.comments.clear()  # and one under a table, whose rows and cells take indexes no paragraph shows
        drive.comment("end", "why end?", author="Ann")
        for said in m.anchored_comments(drive.get_doc("doc-1", comments=True)):
            doc = D.Doc.parse(ROWS_MD.replace("Para end", "The end"), exact=False)
            at = next(at + p.text.index("end") for at, p, _, _ in doc.located()[0] if "end" in p.text)
            if said["anchored"] != "end" or m._place(doc.get(), said) != (at, at + 3):
                bad.append(f"a comment under a table: {said}, {m._place(doc.get(), said)} for {at}")
    finally:
        f.close()
    f = Folder(m)  # the same over a whole replace: at 4c4d831 its text was read off by the table's indexes, not carried
    try:
        drive = ImportingDrive(D.Doc.parse(ROWS_MD, exact=False))
        drive.comment("end", "why end?", author="Ann")
        f.put(ROWS_MD.replace("alpha", "omega"), ROWS_MD, drive.doc.export())
        code, out, err = f.run(drive, "sync", "--replace")
        mine = [c["anchored"] for c in drive.comments if c["author"] == "token user"]
        if code or mine != ["end"]:
            bad.append(f"a comment under a table over a whole replace: exit {code}, {mine} {(out + err)[-160:]}")
    finally:
        f.close()
    return bad


FIRST_CASES = (
    ("a `-` list's first item made `*`", FIELD_LIST, FIELD_LIST.replace("- one", "* one"), True),
    ("a `-` list's first item made a number", FIELD_LIST, FIELD_LIST.replace("- one", "1. one"), True),
    ("its first item's words changed too", FIELD_LIST, FIELD_LIST.replace("- one", "1. ONE"), False),
    ("a later item made `*`", FIELD_LIST, FIELD_LIST.replace("- two", "* two"), False),
    ("a `*` list's first item made `-`", FIELD_LIST.replace("- ", "* "), FIELD_LIST.replace("- ", "* ").replace(
        "* one", "- one"), False),
    ("the first item made `1)`", FIELD_LIST, FIELD_LIST.replace("- one", "1) one"), False),
    ("the first item made 3.", FIELD_LIST, FIELD_LIST.replace("- one", "3. one"), False),
    ("a paragraph edited and an item put first in the list after it", "Top.\n\none two three.\n\n* four\n* five\n",
     "Top.\n\n*six* two three.\n\n* seven\n* four\n* five\n", False),
    ("a nested list's first item", FIELD_LIST.replace("- two", "  - two"), FIELD_LIST.replace("- two", "  - two")
     .replace("- one", "* one"), False))


def rule_first_item(m) -> list[str]:
    """A list's first item alone made another list, as the live run's E2 did it (both runs): its bullet taken off, then
    one of its own made, so no item that shares the list's id changes, in this list or in the `-` list after it, which
    Google's import gives the same id. Each of FIRST_CASES written so or refused; and no `createParagraphBullets` over
    an item that still has its bullet is ever proven (E2 `numbered`)."""
    bad = _cases(m, tuple((what, before.replace("End.", "End.\n\n- other list\n- its second"),
                           after.replace("End.", "End.\n\n- other list\n- its second"), writes)
                          for what, before, after, writes in FIRST_CASES))
    for kind in ("bullet", "ordered", "box"):
        for preset in ("BULLET_DISC_CIRCLE_SQUARE", "NUMBERED_DECIMAL_ALPHA_ROMAN", "BULLET_CHECKBOX"):
            if m.proven(("createParagraphBullets", preset, kind, "paras", "empty", "empty", "")):
                bad.append(f"bullets made over {kind} items by {preset} are proven")
    return bad


def _cases(m, cases) -> list[str]:
    """Each (what, the md before, after, written or not) synced on the model: written by a block rewrite, or the way
    named, the gdoc read as the md (`holds`), the units left alone as they were field by field, the next sync quiet;
    or refused."""
    bad = []
    for what, before, after, writes in cases:
        f = Folder(m)
        try:
            drive = ModelDrive(D.Doc.parse(before, exact=False))
            f.put(after, before, drive.doc.export())
            get, export, files = drive.doc.get(), drive.doc.export(), f.files()
            code, out, err = f.run(drive, "sync")
            how = block_way(way(drive, 0, code), out, err)
            if not writes:
                if (code, how) != exit_of("refused") or f.files() != files or [c for c in drive.calls if c in WRITES]:
                    bad.append(f"{what}: exit {code}, {how}: {drive.doc.export()!r} {err[:120]}")
                continue
            again = f.run(drive, "sync")
            lost = {x for x in fields_lost(get, drive.doc.get()) if x[:2] not in BULLET_OWN}
            # a table's first row is bold to Google, whose export writes it plain (`_header_reading`)
            bold = [[(r if r[0][0] != "row" else (r[0], tuple((x, st - {"strong"}, link) for x, st, link in r[1])), h)
                     for r, h in holds(x)] for x in (drive.doc.export(), after)]
            if (code, how) != (0, "block rewrite" if writes is True else writes) or bold[0] != bold[1] or lost or \
                    again[0] != 0 or "in sync" not in again[1]:
                bad.append(f"{what}: exit {code}, {how}: {drive.doc.export()!r}, {sorted(lost)[:2]} {err[-160:]}")
        finally:
            f.close()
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
         "several places in one batch": rule_two_places, "a unit's kind changed beside a list": rule_kind_beside_list,
         "the footer's own link": rule_footer_link, "new paragraphs after a block": rule_new_before,
         "a block refused": rule_block_refused, "a block rewritten": rule_block_rewrite,
         "a block's comments": rule_block_comments, "a refusal writes neither side": rule_refusal_writes_neither_side,
         "an insert's classes apart from its place": rule_insert_classes, "the footer's block": rule_footer_block,
         "a setting remembered": rule_remembered, "a block's literal form": rule_literal_block,
         "what the edit did not reach, field by field": rule_fields,
         "the green of a code span written in place": rule_spans,
         "a second sync of the gdoc the first left": rule_second, "a table made and deleted": rule_tables,
         "a table's rows put in and deleted": rule_rows, "what a person set on a table's rows": row_looks,
         "the rows the fourth live run measured": rule_rows_measured,
         "a list's first item made another list": rule_first_item}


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
    "deleteContentRange one too long": ('"endIndex": stop}}}])', '"endIndex": stop + 1}}}])'),
    "updateTextStyle sets the wrong style": ('"em": ("italic", True)', '"em": ("bold", True)'),
    "updateParagraphStyle a level off": ('"paragraphStyle": {"namedStyleType": f"HEADING_{level}"}',
                                         '"paragraphStyle": {"namedStyleType": f"HEADING_{level + 1}"}'),
    "createParagraphBullets the other preset": ('    if a["kind"][2]:\n        return "BULLET_CHECKBOX"',
                                                '    if a["kind"][2]:\n        return "BULLET_DISC_CIRCLE_SQUARE"'),
    "the untick's pair not sent": ('        if ek[2] == "ticked" and ak[2] != "ticked":  # a real tick unticked',
                                   '        if False:  # a real tick unticked'),
    "an untick beside the tool's literal by requests (W1)": ("        if e.get(\"said\") or not words:\n",
                                                             "        if False:\n"),
    # Stage 3a's (the live measurements made rules): a new list's later items, a `-` list's preset, the footer
    "a new list's later items left out of its bullets (stage 1's fault)": (
        '            while last + 1 < len(fix) and fix[last + 1][3] == "joined":', "            while False:"),
    "a new `-` list by the `*` preset": ('    if mark == "-":\n        return DASH_PRESET',
                                         '    if mark == "-":\n        return "BULLET_DISC_CIRCLE_SQUARE"'),
    "the footer's own link written bare (M8)": ("        return footer[:-1] + [doc_footer[-1]]",
                                                "        return footer"),
    "an untick of a nested item by requests (p04)": ('if du["paras"][0]["level"] or a["kind"][4] > 1:',
                                                     'if False:'),
    "a change cut inside a character": ("bo, bn = clusters(old), clusters(new)",
                                        "bo, bn = set(range(len(old) + 1)), set(range(len(new) + 1))"),
    "a change's end not cut back to a character's edge (q03)": (
        "    while j > 0 and (len(old) - j not in bo or len(new) - j not in bn):", "    while False and j > 0:"),
    "a joiner that joins nothing (q04)": ("or cp == 0x200D or before == 0x200D", "or False"),
    "a flag's two indicators read apart (q09)": ("and regional % 2 == 1))", "and regional % 2 == 0))"),
    "no shape guard": ("    unproven(doc, reqs)\n", ""),
    "a link one space from another not seen": ('                over.add("link")', "                pass"),
    "what the Doc holds not checked": (
        "        return _held_differs(x, y) if x != y and not _loose_lost(",
        "        return None if x != y and not _loose_lost("),
    "a blank line lost before an item kept, with an item before it": (
        '    return (i == 0 or j == 0 or rb[i - 1] != ra[j - 1]) and (j == 0 or ra[j - 1][0][0] != "item")',
        "    return True"),
    "a stale revision read off any text": ('return status == 400 and "does not match the latest revision" in message',
                                           'return "revision" in message.lower()'),
    "a column count checked by < (p05)": ('if len(cells) != len(du["paras"]):', 'if len(cells) < len(du["paras"]):'),
    "a unit deleted between two it kept apart (p02)": [('    if before == after and before in ("text", "list"):',
                                                        "    if False:"),  # and the closing guard on the same join,
                                                       # which refuses it in `checked` since the fourth live run
                                                       ("if not plan.literal and _paragraphs_joined(doc, reqs):",
                                                        "if False:")],
    "new words after a style take it (p03)": ("        if before is not None and not cleared and before[1] and any(",
                                              "        if False and before is not None and not cleared and any("),
    "no export before a whole replace (p06)": ("    if not same_export(d.export(doc_id), export):\n"
                                               "        return _finish(", "    if False:\n        return _finish("),
    "the batch from the first place to the last": ("key=lambda x: (-x[0], x[1])", "key=lambda x: (x[0], x[1])"),
    "no closing check": ("    if got != want:\n", "    if False:\n"),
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
    # Stage 3b's: a style taken off by requests (W11), new paragraphs before the unit after a block (W2)
    "a style taken off put on": ('"strong": ("bold", {"bold": False})', '"strong": ("bold", {"bold": True})'),
    "new paragraphs written after the unit after a block": ('    at = p["start"]\n    reqs = [{"insertText"',
                                                            '    at = p["end"]\n    reqs = [{"insertText"'),
    # PT-066 step 4's plan step 4 (PD-006): the block layer, its recipe, its refusal and the split of an insert's
    # classes from its place. No plant takes the style requests that take each field off a block's words: the model
    # clears a style every word of a paragraph holds when its named style is set (pilot 3), and a block's words take
    # one style from the insert, so on the model they change nothing; whether Google needs them is the live run's
    "a block's requests not held to the shapes": ("        if proven(shape):\n            continue\n        owner",
                                                  "        if True:\n            continue\n        owner"),
    "a block's last paragraph break deleted": (
        '        end = D[e1]["paras"][-1]["end"] - 1 if end_at is None else end_at\n',
        '        end = D[e1]["paras"][-1]["end"] if end_at is None else end_at\n'),
    "a block's named styles not set": ("    for s, p in spans:  # 3: each paragraph's named style",
                                       "    for s, p in spans[:0]:  # 3: each paragraph's named style"),
    "a block's list not made": ("        if lst:\n            reqs.append({\"createParagraphBullets\"",
                                "        if False:\n            reqs.append({\"createParagraphBullets\""),
    "a block's comments not carried": ("    comments = _block_comments(d, doc_id, plan.blocks) if plan.blocks else []",
                                       "    comments = []"),
    "a refusal found after the md is written": ("    if file_changed and file_text != text:  # PD-006's refusal",
                                                "    if False:  # PD-006's refusal"),
    "a tab proven apart from its place": ('PLACED_CLASSES = frozenset({"tab", "line break", "control"})',
                                          'PLACED_CLASSES = frozenset({"line break", "control"})'),
    "a place proven by an insert that held a tab": ("and not _insert_parts(k[1])[1] & PLACED_CLASSES]", "]"),
    # gate round 1: a list grown across the footer's first unit; a setting kept by a run refused or a dry run
    "a list grown into the footer's block": ("                        (not footer or (b[0] - 1 >= nb and b[2] - 1 >= "
                                             "na)):", "                        True:"),
    "a setting kept whatever the run's end": ('    if getattr(args, "remembered", None) and (code in (EXIT_OK, '
                                              'EXIT_CONFLICT) or reason == "refused_replace"):',
                                              '    if getattr(args, "remembered", None):'),
    "a dry run keeps a setting": ('    if state_path(md).exists() and not getattr(args, "dry_run", False):\n'
                                  '        args.remembered',
                                  '    if state_path(md).exists():\n        args.remembered'),
    # PT-066 plan step 7: a block's literal form, written where it is measured and read back as the md's block
    "the closing check blind to a block's literal form": (
        "    read = read_literals(units(after)[0], units(new_export)[0])", "    read = units(new_export)[0]"),
    "the carry blind to a block's literal form": ("    snapshot, theirs = literal_texts(base, snapshot, theirs)\n",
                                                  "    pass\n"),
    "a person's edit of a literal not read as its block's": ('        if two is not None and two[1]["kind"] == '
                                                            'x["kind"]:', "        if False:"),
    "a literal after a paragraph of two lines": ('            "\\x0b" in _plain(p["chars"]) or BREAK in texts('
                                                 'plan.expect[k][0][1]):', "            False:"),
    "a literal's lines take the style before them": ('    if p["chars"][-1][1] or p["chars"][-1][2]:\n        no(',
                                                     '    if False:\n        no('),
    "a styled literal read as its block": ("    if any(t[1] or t[2] for t in tokens[lines_at:]) or "
                                           "any(STYLE_MARKS.search(x) for x in src[1:]):", "    if False:"),
    # what E4 did not measure beside a literal: a unit of another kind put in, one between the literal and its
    # paragraph, a delete that leaves the empty paragraph after it, a line added
    "a paragraph put in between a literal and its paragraph": ('            if after_lit == "joined" or nxt is',
                                                               "            if False and nxt is"),
    "a unit beside a literal deleted as any other": (
        '            if any(0 <= j < len(D) and D[j].get("literal") for j in (of[b] - 1, of[b] + 1)):',
        "            if False:"),
    "a line added in a literal": ("now is None or len(was) != len(now) or", "now is None or"),
    # plan step 6's remainder: a code span's green, what a person set, a list's id, a break before a code block
    "a code span written again without its green": (
        '        p["colors"] = [CODE_COLOR if "code" in c[1] and c[2] is None else None for c in p["chars"]]',
        '        p["colors"] = [None for c in p["chars"]]'),
    "a code span written in place without its green": ("    if only is None:  # with `only`",
                                                      "    if False:  # with `only`"),
    "a code span given a green it had not": (
        '            elif was == now and "code" in chars[n][0][1] and', '            elif False and'),
    "a code span's green left on plain words for a person's colour": (
        "    if color and color not in (CODE_COLOR, LINK_COLOR", "    if color and color not in (None, LINK_COLOR"),
    # (the green left where a reset is proven was a plant until the fourth live run: `_greens_mended` takes it off the
    # words alone since, so the reset is no longer the one way; the plant is the mend's now)
    "a code span's green left on words the code font is taken off": (
        "    for p, ns in off:\n        fix += _uncolor_requests(",
        "    for p, ns in ():\n        fix += _uncolor_requests("),
    "a reset that takes a person's formatting too": (
        'if any(ts.get("foregroundColor") for ts in styles) and not any(map(_is_code, styles)) and all(',
        "if True or all("),
    "a heading that speaks for body text": (
        'if x["named"] == "NORMAL_TEXT" or p["named"] != "NORMAL_TEXT"], side))', "], side))"),
    "a code span's green sent where it is not proven": (
        "id(r) in put and not proven(shape)}", "id(r) in put and False}"),
    "a colour a person set dropped": ('                p["colors"][i + n] = c\n', "                pass\n"),
    "the check of lost formatting left out": (
        "    if lost := _formatting_lost(doc, reqs) or _green_lost(doc, reqs) or _inner_link_lost(doc, reqs):",
        "    if lost := None:"),
    "the check not run over a block's rewrite": ("        formatting_kept(doc, plan, reqs)\n    except Whole as w:",
                                                 "        plan.passed = reqs\n    except Whole as w:"),
    "a word put in where a formatted one stood passed over": (
        "if head[i][j] + tail[i + 1][j + 1] + same(i, j) == best}", "if same(i, j) and head[i][j] + tail[i + 1][j + 1] "
                                                                    "+ 1 == best}"),
    "a formatted word moved elsewhere passed over": (
        '        if moved and (any(w["hand"]) or', '        if False and (any(w["hand"]) or'),
    "a paragraph's own formatting passed over": (
        '            all(n["para"].get(q) == v for q, v in w["para"].items())', "            True"),
    "a formatted paragraph moved passed over": [(
        '        if w["para"] and not any(all(x.get(f) == v', '        if False and not any(all(x.get(f) == v'),
        ('or w["para"] and unique', "")],  # and the word held once, which carries its paragraph's formatting too
    # since the fourth live run's every-case fuzz
    "formatting in a code block passed over": ("(_set_in_code if code else _set_by_hand)(ts)",
                                               "({} if code else _set_by_hand(ts))"),
    "a formatted sign at a word's end passed over": ("if c == d or g) and", "if False) and"),
    "a plain word moved beside a formatted one passed over": (
        '        if w and any(all(g.get(f) != v for g in w["hand"])',
        '        if False and any(all(g.get(f) != v for g in w["hand"])'),
    "what all the text beside a new paragraph has taken for a spread": (
        "            hand, para = shared(p)\n", "            hand, para = {}, {}\n"),
    "a block's new text given its neighbour's shading": (
        "    if taken:  # no request of the rewrite takes them off", "    if False:  # no request of the rewrite takes "
        "them off"),
    "a new table's bold header cell expected bold (exit 3 after the write)": (
        "(_header_reading(a) if not n else reading(a), ", "(reading(a), "),
    "the Doc's first unit deleted with the table after it": ('and body[n]["start"] == stop and _group(body[n])',
                                                             "and _group(body[n])"),
    "a new list's item put apart from the items after it": (
        '                    A[j2 - 1]["kind"][0] == "item" == A[j2]["kind"][0]:', "                    False:"),
    "a new row's words put in from the first cell": ("for i, words, _ in reversed(places)",
                                                     "for i, words, _ in places"),
    "a row deleted, the one above it": ('{"index": start}, "rowIndex": r, "columnIndex": 0}}}])',
                                        '{"index": start}, "rowIndex": max(r - 1, 1), "columnIndex": 0}}}])'),
    "rows added or deleted among changed ones not told apart": (
        "self.ops = [x for op in self.ops for x in _row_ops(op, self.B, self.A)]", "self.ops = list(self.ops)"),
    "a table cut in two passed over": ('== "row" and _heads([self.B[i]]) != _heads([self.A[j]]):', '== "" :'),
    "a coloured row moved, its colour lost": ("        if own and word:\n", "        if False:\n"),
    "a highlight in one of two equal rows, deleted": (
        "if (own or any(words)) and twins and hands[k] not in twins:", "if False:"),
    "a cell paragraph of a table md2gdoc made read as a person's": (
        'if MADE_CELL_PARAGRAPH.get(k, ()) != p["style"][k])', "if True)"),
    "a kept row given another row's words passed over": (
        "if owned and (lost := _rows_moved(looks, owned, sent)):", "if False:"),
    "a kept row given another row's words, by any word they share": (
        "        own = max(near(mine, old[k], k[0]), 0.5)", "        own = 0"),
    "rows' looks compared by name, not by value": ('return k, json.dumps(v, sort_keys=True)', 'return k, ""'),
    "a coloured row given another's words": (
        "if hand := sorted(_row_own(plan.looks, *cells[0][\"cell\"][:2])):", "if hand := []:"),
    "a row deleted in place of another, its formatted words passed over": (
        "if len(hands) > 1 and any(", "if False and any("),
    "a table of merged cells given a row": ('raise Whole("W5", "a row added to a table with merged cells")', "pass"),
    "a row's look left out of its shape": ('",".join(sorted(look)) if put else ""', '""'),
    "a pipe in a cell's code span written (exit 3 after the write)": (
        'if "|" in t[0] and "code" in t[1]:', "if False:"),
    "a paragraph put in after a new last row takes its place in the check": (
        "plan.added[n] = rows + plan.added[n]", "plan.added[n] = plan.added[n]"),
    "a comment in a table's cell not seen": ('in _body_elements(body["content"]):', 'in body["content"]:'),
    "a comment under a table placed as if the table took no index": (
        'out += "\\0" * (start - paras[0][0] - len(out)) + text', "out += text"),
    "every comment of a row written again carried, the words kept too": (
        '"cut": cut,  # the comments', '  # the comments'),
    "an empty cell's bold newline passed over": ('if not old and p["cell"] is not None:', "if False:"),
    "a list's first item given its bullet over the one it has": (
        '    reqs = [{"deleteParagraphBullets": {"range": dict(rng)}},\n            {"updateParagraphStyle"',
        '    reqs = [{"updateParagraphStyle"'),
}


def planted(name: str):
    """The module with one plant: in the writer's part, or where the writer's part does not hold it, in the reader's
    (p2, `_inline`'s join of two runs, which `held` reads)."""
    source = (ROOT / "md2gdoc.py").read_text(encoding="utf-8")
    start, end = source.index(WRITER_START), source.index(WRITER_END)
    pairs = PLANTS[name] if isinstance(PLANTS[name], list) else [PLANTS[name]]  # a list: one fault guarded twice
    if any(old not in source[start:end] for old, _ in pairs):
        start, end = 0, len(source)
    part = source[start:end]
    for old, new in pairs:
        assert part.count(old) == 1, (name, part.count(old))
        part = part.replace(old, new)
    module = types.ModuleType("md2gdoc_planted")
    module.__dict__["__file__"] = str(ROOT / "md2gdoc.py")
    exec(compile(source[:start] + part + source[end:], "md2gdoc.py planted: " + name, "exec"), module.__dict__)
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

    def test_footer_false_writes_by_requests_and_keeps_the_gdoc_s_footer(self):
        """`footer: false` with a file and a Doc that hold the footer: the footer is a block of its own (PD-006),
        whose delete no live run has proven yet (hole W2: a footer removed has no measured way), so each file edit
        goes by requests, the gdoc's footer left as it is and said so, the file's taken out; with no footer on
        either side, every edit by requests."""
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
                    ways.append(block_way(way(drive, calls, code), out, err))
                    self.assertEqual(code, 0, err)
                    self.assertIn("the gdoc's footer is left as it is, not taken away", err)
            self.assertEqual(ways, ["requests", "requests", "requests"])
            self.assertIsNone(md2gdoc.split_footer(f.md.read_text(encoding="utf-8"), "doc-1")[1])
            self.assertIsNotNone(md2gdoc.split_footer(drive.doc.export(), "doc-1")[1])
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

    def test_tick_replace_is_not_built(self):
        """`tick: replace` is not built since PD-006 (gate round 1, finding 6): read as the option it is, it is said
        once a run where the writer would use it, and the literal form is written, as `tick: literal` writes it."""
        text = "Alpha para.\n\n- [ ] Beta task  \n- [ ] Gamma task\n\nEnd para.\n"
        for tick in ("literal", "replace"):
            with self.subTest(tick=tick):
                f = Folder()
                try:
                    md2gdoc._WARNED.discard("tick: replace")
                    doc = D.Doc.parse(text)
                    drive = ModelDrive(doc)
                    f.put(text.replace("[ ] Beta", "[x] Beta"), text, doc.export(), tick=tick)
                    code, out, err = f.run(drive, "sync")
                    self.assertEqual((code, way(drive, 0, code)), (0, "literal"), err)
                    self.assertEqual("tick: replace is not built" in err, tick == "replace", err)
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
    form of the unit Google read otherwise kept. Since PD-006 the whole replace is the refusal's way out, a sync
    given --replace."""

    def test_no_loop_and_no_doc_edit_lost(self):
        # a code span that ends with a backtick, which the export writes against its fence (CS-002 raw) and reads
        # otherwise; until the fourth live run a relative link's target stood here, read as the file's since
        text = "Alpha `` see` `` one.\n\nBeta para two.\n\nGamma para three.\n"
        edited = "> A new first quote.\n\n" + text  # hole W2, a quote no request makes
        f = Folder()
        try:
            doc = D.Doc.parse(text, exact=False)
            drive = ImportingDrive(doc)
            f.put(edited, text, doc.export())
            code, out, err = f.run(drive, "sync")
            self.assertEqual((code, block_way(way(drive, 0, code), out, err)), exit_of("refused"), err)
            code, out, err = f.run(drive, "sync", "--replace")
            self.assertEqual((code, way(drive, 0, code)), (0, "whole replace"), err)
            self.assertIn("reads otherwise than the file", err)  # the span's fence, said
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


class HoleNamed(unittest.TestCase):
    """PT-087: a refusal's words no longer name the hole of the design its cause is (W2 to W11); `--json` gives the
    name as `hole`, so an agent or a bug report can tell two apart, and gives none for another cause."""

    def test_the_hole_in_json_alone(self):
        for edited, hole, cause in (("> A new first quote.\n\n" + PARAS, "W2",
                                     md2gdoc.HOLE.format("a unit first in the Doc")),):
            f = Folder()
            try:
                drive = ModelDrive(D.Doc.parse(PARAS))
                f.put(edited, PARAS, drive.doc.export())
                code, out, err = f.run(drive, "sync", "--json")
                obj = json.loads(out)
                self.assertEqual((code, obj["reason"], obj.get("hole"), obj["cause"]),
                                 (3, "refused_block", hole, cause))
                self.assertNotRegex(obj["message"], r"\bhole\b")
            finally:
                f.close()
        self.assertEqual(md2gdoc.hole_of(md2gdoc.Whole("W5", "a column added or deleted")), {"hole": "W5"})
        self.assertEqual(md2gdoc.hole_of(md2gdoc.Whole("model", "x")), {})


class TakeOverGuard(unittest.TestCase):
    """R9's take-over writes the Doc again by the whole replace only while one more export equals the settled read
    (R1): a person's Doc edit made between the read and the write, or during the read, is never overwritten. With
    md2gdoc.TAKE_OVER on, as it is since stage 3c, a Doc as its snapshot is taken over at once (PT-085), its read the
    first and second export, its guard the third: a person typing then sends the run to release A's paths, which
    carry the edit, and the take-over follows them in the same run. A Doc edited since the last sync is merged by
    release A's sync first, its read the third and fourth export, and the take-over follows that sync, its read the
    fifth and sixth, its guard the seventh: a person typing then leaves the state of rules 1, the run says so, and
    the next sync carries the edit by release A's paths and takes the state over. Each sync is given --replace, which
    asks for the upgrade (PT-089): the guard holds all the same."""

    def test_a_person_typing_during_the_take_over(self):
        for at, why in ((3, None), (7, "the Doc changed while it was read"),
                        (5, "the Doc changed since the last sync")):
            with self.subTest(at=at):
                f = Folder()
                try:
                    f.md.write_text(PARAS, encoding="utf-8")
                    drive = PersonDrive(D.Doc.parse(PARAS), at=0)
                    drive.__class__ = type("PersonImporting", (PersonDrive, ImportingDrive), {})
                    with mock.patch.object(md2gdoc, "TAKE_OVER", False):  # the state of rules 1 a user has
                        code, out, err = f.run(drive, "init", "--no-footer")
                    self.assertEqual((code, f.state()["rules"]), (0, 1), err)
                    if why is not None:  # a Doc edit since the last sync: release A's sync runs first
                        located, _ = drive.doc.located()
                        start = next(a for a, p, _, _ in located if p.text.startswith("Gamma"))
                        drive.doc.apply([{"insertText": {"location": {"index": start}, "text": "Doc "}}])
                    drive.at, drive.count = at, 0
                    code, out, err = f.run(drive, "sync", "--replace")  # the upgrade asked for (PT-089)
                    self.assertEqual(code, 0, err)
                    if why is None:  # the guard of the take-over made at once: release A's paths, then the take-over
                        self.assertRegex(out, r"(?m)^upgraded .* to md2gdoc 0\.2\.0's way of syncing: ")
                        self.assertIn("Person Beta", f.md.read_text(encoding="utf-8"))
                        self.assertEqual(f.state()["rules"], 2)
                        self.assertFalse(getattr(drive, "overwritten", False))
                        continue
                    self.assertIn("Doc Gamma", f.md.read_text(encoding="utf-8"))
                    self.assertIn(f"not upgraded to md2gdoc 0.2.0's way of syncing this time: {why}", out)
                    self.assertNotIn("update", drive.calls)
                    self.assertEqual(f.state()["rules"], 1)
                    self.assertIn("Person", drive.doc.export())
                    drive.at = 0
                    code, out, err = f.run(drive, "sync", "--replace")  # release A's paths carry the edit, then
                    # take over
                    self.assertEqual(code, 0, err)
                    self.assertIn("Person Beta", f.md.read_text(encoding="utf-8"))
                    self.assertEqual(f.state()["rules"], 2)
                    self.assertFalse(getattr(drive, "overwritten", False))
                finally:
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


class FinalBreakerRepair(unittest.TestCase):
    """The final breaker review of step 3, its saved cases, each a Doc Google's import makes of `text` (the model,
    `Doc.parse`), a state of rules 2 as `Folder.put` makes one, then `edited` in the file and `docedit` (a word and
    what replaces it) in the Doc, then two syncs. Nothing lost at exit 0, no exit 3, the second sync quiet."""

    def sync_twice(self, text: str, edited: str | None = None, docedit: tuple | None = None, exact: bool = True,
                   argv: tuple = ("sync",)) -> tuple[list, Folder, ImportingDrive]:
        f = Folder()
        self.addCleanup(f.close)
        doc = D.Doc.parse(text, exact=exact)
        drive = ImportingDrive(doc)
        f.put(edited if edited is not None else text, text, doc.export())
        if docedit:
            old, new = docedit
            at, p = next((a, p) for a, p, _, _ in doc.located()[0] if old in p.text)
            i = at + p.text.index(old)
            drive.doc.apply([{"deleteContentRange": {"range": {"startIndex": i, "endIndex": i + len(old)}}},
                             {"insertText": {"location": {"index": i}, "text": new}}])
        ways = []
        for n in range(2 if argv == ("sync",) else 1):
            calls = len(drive.calls)
            code, out, err = f.run(drive, *argv)
            ways.append((code, block_way(way(drive, calls, code), out, err), out + err))
        return ways, f, drive

    def assert_read_as_file(self, f: Folder, drive: ImportingDrive) -> None:
        file_text = f.md.read_text(encoding="utf-8")
        got = [md2gdoc.reading(u) for u in md2gdoc.units(drive.doc.export())[0]]
        self.assertEqual(got, [md2gdoc.reading(u) for u in md2gdoc.units(file_text, front_matter=False)[0]])

    def test_1_front_matter_and_a_rule_in_the_body(self):
        """c6 K1 to K4, c1 C and C2: the Doc's export starts `---`, an empty line, `## **title**`, and a rule in the
        body made everything down to it read as front matter, so a Doc edit there was not seen ("pulled, nothing to
        push", then "in sync") and a later file edit replaced it. An export never reads as front matter now: Google
        puts an empty line after a rule, and front matter is `---` with a line of text right under it (FRONT)."""
        fm = "---\ntitle: Alpha\n---\n\nPara one here.\n\n---\n\nPara two.\n"
        for name, text, edited, exact in (("K1", fm, None, False), ("K2", fm, fm.replace("two.", "two changed."),
                                                                        False),
                                          ("K3", "---\n\nPara one here.\n\n---\n\nPara two.\n", None, True),
                                          ("C", "---\n\nPara one here.\n\n---\n\nOuter para.\n",
                                           "---\n\nPara one here.\n\n---\n\nOuter para changed.\n", True)):
            with self.subTest(name):
                ways, f, drive = self.sync_twice(text, edited, ("here", "Edited"), exact=exact)
                want = (edited or text).replace("here", "Edited")
                self.assertEqual(f.md.read_text(encoding="utf-8"), want)
                self.assertEqual([w[0] for w in ways], [0, 0], ways)
                self.assertIn("in sync", ways[1][2])
                self.assertIn("Para one Edited.", drive.doc.export())
                self.assertEqual(ways[0][1], "nothing written" if edited is None else "requests", ways)
        ways, f, drive = self.sync_twice(fm, None, ("here", "Edited"), exact=False, argv=("pull",))  # K4
        self.assertEqual((ways[0][0], f.md.read_text(encoding="utf-8")), (0, fm.replace("here", "Edited")))
        self.assertIsNone(md2gdoc.FRONT.match("---\n\n## **title: Alpha**\n\nPara one.\n\n---\n\nPara two."))
        self.assertIsNotNone(md2gdoc.FRONT.match(fm))

    def test_2_a_paragraph_made_an_item_one_empty_paragraph_from_a_list(self):
        """c3 G1, G2, G3, G5 and c2 E3: no measurement covers a paragraph made an item with a list one empty
        paragraph away, which the export then joins to it; the W2 guard looks past the empty paragraph
        (`_beside`, `past_empty`), and it is not written in place: PD-006's refusal, each sync alike, nothing
        written, whose way out, `sync --replace`, then writes the file."""
        star = "* wicker velvet  \n* yarrow tundra"
        box = "- [ ] wicker velvet  \n- [ ] yarrow tundra"
        for name, text, edited in (
                ("G1", f"Top para.\n\nyarrow velvet umber.\n\n{star}\n\ntundra marrow.\n",
                 f"Top para.\n\n* yarrow velvet umber.  \n{star}\n\ntundra marrow.\n"),
                ("G2", f"Top para.\n\n{star}\n\nyarrow velvet umber.\n\ntundra marrow.\n",
                 f"Top para.\n\n{star}  \n* yarrow velvet umber.\n\ntundra marrow.\n"),
                ("G3", f"Top para.\n\n{box}\n\nyarrow velvet umber.\n\ntundra marrow.\n",
                 f"Top para.\n\n{box}  \n- [ ] yarrow velvet umber.\n\ntundra marrow.\n"),
                ("G5", f"* aa bb  \n* cc dd\n\nyarrow velvet umber.\n\n{star}\n\ntundra marrow.\n",
                 f"* aa bb  \n* cc dd  \n* yarrow velvet umber.  \n{star}\n\ntundra marrow.\n"),
                ("E3", f"Top para.\n\nyarrow velvet umber.\n\n{star}\n\ntundra marrow.\n",
                 f"Top para.\n\n* zenith nimbus quartz tundra  \n{star}\n\ntundra marrow.\n")):
            with self.subTest(name):
                ways, f, drive = self.sync_twice(text, edited)
                self.assertEqual([w[:2] for w in ways], [exit_of("refused")] * 2, ways)
                self.assertIn("a paragraph made an item beside a list it would join", ways[0][2])
                self.assertEqual(f.md.read_text(encoding="utf-8"), edited)
                self.assertEqual(f.run(drive, "sync", "--replace")[0], 0)
                self.assert_read_as_file(f, drive)

    def test_3_shapes_no_request_order_is_measured_for(self):
        """c1 A and c5 A2, A4: words put first in a paragraph whose first old word gains a style (the new words took
        it); c5 J1: a heading and the code block after it deleted together (the paragraphs around them joined), and
        c4 I and I2, the same with a paragraph put in before them (the new paragraph joined the one after); c2
        F3: two links of one address side by side (the Doc holds one link, one word), with other changes in the
        batch. Each was exit 3 and then a conflict; each was then the announced whole replace, and is PD-006's
        refusal since, each sync alike, nothing written, but A's, which the block's rewrite writes."""
        for name, text, edited, why in (
                ("A", "Alpha para.\n\ntundra velvet.\n", "Alpha para.\n\nZqfile oxbow **tundra** velvet.\n",
                 "words put first in a paragraph whose first word kept gains or loses a style or link"),
                ("A2", "Alpha para.\n\ntundra velvet.\n", "Alpha para.\n\nNew *tundra* velvet.\n",
                 "words put first in a paragraph whose first word kept gains or loses a style or link"),
                ("A4", "Alpha para.\n\ntundra velvet.\n", "Alpha para.\n\nNew `tundra` velvet.\n",
                 "words put first in a paragraph whose first word kept gains or loses a style or link"),
                ("J1", "Alpha para.\n\n### **Head words**\n\n```py\number = 0\n```\n\nOmega para.\n",
                 "Alpha para.\n\nOmega para.\n",
                 "units deleted side by side between two paragraphs or items they kept apart"),
                # c4 I2 and I, the repair after the review of the switch: the same run deleted with a paragraph put
                # in before it was exit 3, the new paragraph joined to the one after the run, then a conflict
                ("I2", "Alpha para.\n\n### **Head words**\n\n```py\number = 0\n```\n\nOmega para.\n",
                 "Alpha para.\n\nNew para words.\n\nOmega para.\n",
                 "units deleted side by side between two paragraphs or items they kept apart"),
                ("I", "zenith tundra nimbus sable marrow.\n\n### **ferrous nimbus oxbow**\n\n```py\number = 0\n"
                 "yarrow = 1\n```\n\nb2 nimbus **marrow quartz** quartz.\n",
                 "pylon yarrow.\n\nzenith tundra nimbus sable marrow.\n\ntundra [marrow](https://example.com/oxbow)!"
                 "\n\nb2 nimbus **marrow quartz** quartz.\n",
                 "units deleted side by side between two paragraphs or items they kept apart"),
                ("F3", "yarrow umber pylon.\n\n```js\nwicker = 0\n```\n\ntundra tundra.\n\n"
                 "pylon tundra yarrow velvet.\n",
                 "yarrow umber pylon.\n\n[tundra](https://example.com/sable)[tundra](https://example.com/sable) "
                 "tundra.\n\npylon tundra yarrow velvet.\n\nzenith quartz nimbus ferrous.\n",
                 "two words side by side of one style and link, which the Doc holds as one word")):
            with self.subTest(name):
                ways, f, drive = self.sync_twice(text, edited)
                if name in ("A", "A2", "A4"):  # since the second live run by the paragraph's rewrite, its shapes proven
                    self.assertEqual([w[:2] for w in ways], [(0, "block rewrite"), (0, "nothing written")], ways)
                    self.assertEqual(holds(drive.doc.export()), holds(edited))
                    continue
                self.assertEqual([w[:2] for w in ways], [exit_of("refused")] * 2, ways)
                self.assertIn(why, ways[0][2])
                self.assertEqual(f.md.read_text(encoding="utf-8"), edited)
        # what still goes by requests beside them: a paragraph and the code block after it (J3), a code block alone
        for text in ("Alpha para.\n\nMid para.\n\n```py\number = 0\n```\n\nOmega para.\n",
                     "Alpha para.\n\n```py\number = 0\n```\n\nOmega para.\n"):
            ways, f, drive = self.sync_twice(text, "Alpha para.\n\nOmega para.\n")
            self.assertEqual([w[:2] for w in ways], [(0, "requests"), (0, "nothing written")], ways)
            self.assertEqual(drive.doc.export(), "Alpha para.\n\nOmega para.")

    def test_4_the_first_paragraph_deleted(self):
        """c1 D: the delete of the Doc's first unit left the empty paragraph after it first, an empty line at the
        Doc's top that the reading passed over; its empty paragraphs go with it now."""
        for text, edited, doc in (("First para.\n\nSecond para.\n\nThird para.\n", "Second para.\n\nThird para.\n",
                                   "Second para.\n\nThird para."),
                                  ("yarrow velvet umber.\n\n* wicker velvet  \n* yarrow tundra\n\ntundra marrow.\n",
                                   "* wicker velvet  \n* yarrow tundra\n\ntundra marrow.\n",
                                   "* wicker velvet  \n* yarrow tundra\n\ntundra marrow.")):
            ways, f, drive = self.sync_twice(text, edited)
            self.assertEqual([w[:2] for w in ways], [(0, "requests"), (0, "nothing written")], ways)
            self.assertEqual(drive.doc.export(), doc)

    def test_5_every_missing_key_s_comment_written_once(self):
        """`ensure_config` passed over the comment line standing last only for the first missing key: with `account`
        and `read_gap` taken out, `read_gap`'s comment stood twice."""
        own = md2gdoc.config_text()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.yaml"
            path.write_text(own.replace("account: default\n", "").replace("read_gap: 2\n", ""), encoding="utf-8")
            md2gdoc.ensure_config(path)
            got = path.read_text(encoding="utf-8")
        self.assertEqual(got.count("# seconds between the two exports of a read"), 1)
        self.assertTrue(got.endswith("# seconds between the two exports of a read, 2 to 60\nread_gap: 2\n"
                                     "# the profile a run logs in with (--account, $MD2GDOC_ACCOUNT)\n"
                                     "account: default\n"), got[-200:])

    def test_9_a_comment_carried_twice_in_one_run_has_one_note(self):
        """Release A's whole replace (a rule added) and the take-over after it in the same run each carry the
        comments: one note, naming the comment's author, not the token's user who wrote the first carry. Since PT-085
        release A's paths run first only where the Doc changed too (a word added in it here); with the Doc as its
        snapshot the take-over is made at once, one whole replace, and the note is the same."""
        for doc_edited, updates in ((True, 2), (False, 1)):
            with self.subTest(doc_edited=doc_edited):
                f = Folder()
                self.addCleanup(f.close)
                drive = ImportingDrive(D.Doc.parse(PARAS))
                f.md.write_text(PARAS, encoding="utf-8")
                with mock.patch.object(md2gdoc, "TAKE_OVER", False):
                    code, out, err = f.run(drive, "init", "--no-footer")
                _commented(drive)
                if doc_edited:
                    located, _ = drive.doc.located()
                    at = next(a for a, p, _, _ in located if p.text.startswith("Gamma")) + len("Gamma para three")
                    drive.doc.apply([{"insertText": {"location": {"index": at}, "text": " more"}}])
                f.md.write_text(PARAS + "\n---\n\nOmega after a rule.\n", encoding="utf-8")
                with mock.patch.object(md2gdoc, "TAKE_OVER", True):
                    code, out, err = f.run(drive, "sync", "--replace")  # the upgrade asked for (PT-089)
                self.assertEqual((code, drive.calls.count("update"), f.state()["rules"]),
                                 (0, updates, md2gdoc.RULES_B), err)
                carried = {c["anchored"]: (c["content"], c["replies"]) for c in drive.comments if c["anchored"]}
                self.assertEqual(carried["Beta"], ("why beta?\n\n(carried over a sync; by Ann)",
                                                   [("token user", "because\n\n(carried over a sync; by Bob)")]))
                self.assertEqual(carried["Alpha"], ("why alpha?\n\n(carried over a sync; by Ann)", []))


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
    how = block_way(way(drive, 0, code), out, err)
    if md2gdoc.CONTROL.search(edited):  # the case's own control character: R9 refuses it before any call (PT-088)
        refused = (code, drive.calls) == (md2gdoc.EXIT_MOVED, []) and "holds a control character" in err
        return "refused, a control character" if refused else f"{how}, a control character not refused"
    if how in ("requests", "literal", "block rewrite") and code == 0:
        if left(export, file_text, folder.md.read_text(encoding="utf-8"), drive.doc.export()):
            return how + ", the Doc not as the file"
    return how


class PairedUnits(unittest.TestCase):
    """PT-066 step 4's M5: the Doc's paragraphs read as its export's units (`doc_units`, `place_units`) on Google's
    recorded import, where they did not: a heading in a code block's closing mark's paragraph (CB-351), a paragraph
    of a space alone (PA-569), the footnotes' texts (FN-001, FN-002) and U+FFFC typed as text (TX-566). And what
    `plan_b` writes there: never a delete of the mark or a footnote's text."""

    @staticmethod
    def made(cid: str) -> tuple[str, dict, str]:
        import test_roundtrip as T
        imp = T.RECORDS[cid]["raw"]["observed"]["import"]
        return D.text_of(T.RECORDS[cid]["input"]), D.get_of(imp["documents.get"]), D.text_of(imp["export"])

    def synced(self, cid: str, old: str, new: str, file_text: str | None = None) -> tuple[str, str, str]:
        """The way a user's sync writes `old` replaced by `new` in the case's file (or `file_text`), on the model of
        Google's import of the case's file, as `user_outcome` runs it: the way, what it printed, the export after."""
        f, get, export = self.made(cid)
        text = f if file_text is None else file_text
        drive = CreatedDrive(D.Doc.of(get, export))
        folder = Folder()
        self.addCleanup(folder.close)
        folder.md.write_text(text, encoding="utf-8")
        self.assertEqual(folder.run(drive, "init", "--no-footer")[0], 0)
        code, out, err = folder.run(drive, "sync")
        self.assertIn("in sync", out)
        folder.md.write_text(text.replace(old, new), encoding="utf-8")
        calls = len(drive.calls)
        code, out, err = folder.run(drive, "sync")
        return block_way(way(drive, calls, code), out, err), out + err, drive.doc.export()

    def test_paired(self):
        for cid in ("CB-351", "CB-358", "HD-551", "TX-580", "PA-569", "FN-001", "FN-002", "TX-566"):
            with self.subTest(cid):
                f, get, export = self.made(cid)
                E, Du = md2gdoc.place_units(get, export)
                self.assertEqual(len(E), len(Du))

    def test_the_heading_after_the_mark(self):
        """A code line, a new paragraph after the heading and words at the heading's end go by requests, the last as
        the live run's M2 CB-351 measured it, both runs (`_skeleton`'s `closing shared`, SHAPES); its level, words
        put first and its delete are not written in place, PD-006's refusal: no recorded shape covers the first, the
        second would take the mark's style, and the delete would join the mark to the paragraph after it."""
        f, get, export = self.made("CB-351")
        heading = md2gdoc.doc_units(get)[2]
        self.assertEqual((heading["kind"], heading["paras"][0]["start"]), ("heading", 56))  # the mark at 55
        for old, new, want, says in (
                ("beta = 2", "beta = 22", "requests", "beta = 22\n"),
                ("## A heading\n", "## A heading\n\nNew para.\n", "requests", "## **A heading**\n\nNew para."),
                ("A heading", "A heading more", "requests", "## **A heading more**"),
                ("## A heading", "### A heading", "refused", "has not yet seen Google apply the request"),
                ("A heading", "The heading", "refused", "words put first in a heading that shares"),
                ("## A heading\n\n", "", "refused", "a heading that shares a code block's closing mark deleted")):
            with self.subTest(new):
                how, printed, got = self.synced("CB-351", old, new)
                self.assertEqual(how, want, printed)
                self.assertIn(says, got if want == "requests" else printed)
                if want == "requests":
                    self.assertIn("\n```\n\n## **A heading", got)

    def test_a_new_paragraph_before_a_heading_after_the_mark(self):
        """`_new_before` never writes before a unit that starts past a closing mark: the mark stands first."""
        f, get, export = self.made("CB-351")
        nxt = {"kind": "para", "paras": [{**md2gdoc.doc_units(get)[2]["paras"][0], "named": "NORMAL_TEXT"}]}
        with self.assertRaisesRegex(md2gdoc.Whole, "before a unit that is no plain paragraph"):
            md2gdoc._new_before(None, 1, nxt, [], [])

    def test_a_new_paragraph_after_a_paragraph_of_spaces(self):
        """PA-569: the file's `&nbsp;` is no unit of the export, yet the Doc holds its paragraph of a space; a new
        paragraph after it, written after the unit before, would stand before that paragraph."""
        how, printed, got = self.synced("PA-569", "&nbsp;\n\n", "&nbsp;\n\nNew one.\n\n")
        self.assertEqual(how, "refused", printed)
        self.assertIn("pairs with none of the Doc's", printed)

    def test_a_new_paragraph_after_a_unit_the_doc_holds_otherwise(self):
        """The file's unit before the new paragraph pairs with none of the Doc's, and the Doc holds a unit there that
        stands for none of the file's: written after the unit before, the paragraph would stand before that unit, a
        silent misordering where the next sync says in sync (the QA gate's judge, at HEAD too). So too where the
        file's unpaired unit holds words the Doc merged into the unit after it (HT-006's summary, HT-013's CDATA)."""
        for cid, old, new in (
                ("TX-586", "## Beta heading {#beta-id}\n\n", "## Beta heading {#beta-id}\n\nZq new para.\n\n"),
                ("TL-005", "- [ ]\n- [x]\n", "- [ ]\n- [x]\n\nZq new para.\n"),
                ("HT-006", "</summary>\n\n", "</summary>\n\nZq new para.\n\n"),
                ("HT-013", "<!DOCTYPE html>\n", "<!DOCTYPE html>\n\nZq new para.\n")):
            with self.subTest(cid):
                f = self.made(cid)[0]
                self.assertIn(old, f)
                how, printed, got = self.synced(cid, old, new)
                self.assertEqual(how, "refused", printed)
                self.assertIn("pairs with none of the Doc's", printed)
        how, printed, got = self.synced("HT-003", "-->\n\nPara after", "-->\n\nZq new para.\n\nPara after")
        self.assertEqual((how, got), ("requests", "Para before the block.\n\nZq new para.\n\nPara after the block."),
                         printed)  # an HTML comment the Doc holds nothing of: the paragraph's place is the same

    def test_a_footnote_is_not_written(self):
        how, printed, got = self.synced("FN-001", "Para before", "Para EDITED")
        self.assertEqual(how, "requests", printed)
        self.assertTrue(got.startswith("Para EDITED the block.") and got.endswith("[^1]: The beta footnote text."), got)
        for old, new, says in (("The beta footnote", "The gamma footnote", "a footnote"),
                               ("A line with an alpha note[^1] in it.\n", "", "a footnote's mark deleted")):
            with self.subTest(says):
                how, printed, got = self.synced("FN-001", old, new)
                self.assertEqual(how, "refused", printed)
                self.assertIn(says, printed)

    def test_a_paragraph_after_the_last_unit_before_the_definitions(self):
        """The file as a pull leaves it, the definition last: a paragraph added after the body's last one goes by
        requests, though the Doc's unit after it is the footnote's text."""
        f, get, export = self.made("FN-001")
        text = f.replace("[^1]: The beta footnote text.\n\n", "") + "\n[^1]: The beta footnote text.\n"
        how, printed, got = self.synced("FN-001", "Para after the block.\n", "Para after the block.\n\nNew para.\n",
                                        text)
        self.assertEqual(how, "requests", printed)
        self.assertTrue(got.endswith("Para after the block.\n\nNew para.\n\n[^1]: The beta footnote text."), got)


class Record(unittest.TestCase):
    """Every recorded file edit of the tool layer, synced on the model of the Doc Google's import made of the
    case's file (rules 2 as the take-over leaves it), against 0.1.0's recorded outcome. Held by (0.1.0's way, the
    writer's way) and with MD2GDOC_ROUNDTRIP_ALL over every edit, else a fixed sample of 300.

    Of the 1,958, since a table's rows are put in and deleted (`rule_rows`): 1,284 by requests, 206 by a block rewrite,
    194 refused, 15 fewer.
    Since the third live run proved the green of a code span at a paragraph's end: 1,275 by requests,
    200 by a block rewrite, 209 refused, 8 fewer.
    Since the second live run's shapes were admitted by their rule (PT-066 plan step 6's remainder,
    tests/test_docmodel.py `stage_rule`), a list's items are rewritten inside their list, a table is deleted, and a
    list's first item made another list: 1,275 by requests, 192 by a block rewrite, 19 by the literal form, 217
    refused, 188 fewer. Since PT-066 plan step 7 (a new code block, rule or quote in its literal form where pilot 9
    and the live run's W6 measured it, `rule_literal_block`): 1,218 by requests, 61 by a block rewrite, 19 by the
    literal
    form, 407 refused (2 of them, CS-001 and CS-503 F06, no change since a line break in a code span is a soft one); it
    moved 5 from refused to the literal form, CB-001, CB-015, CB-391, CB-501 and CB-502 F21.
    Since PT-066 plan step 6 (the live run's stage 4 in the proof; SHAPES and INSERT_PUNCTUATION grown by
    its first group of shapes, `STAGE_4_PROVEN`; and its gate round 1, a space inside one span written with its link,
    which moved LK-007 F03): 1,218 by requests, 61 by a block rewrite, 14 by the literal form, 412 refused; it moved
    126 from refused, LK-007 F03 to requests, and 125 before its gate round 1: 61 to a block rewrite, everything
    deleted (the emptied paragraph made a plain one, B1 CB-001 F41), and 64 to requests, a new paragraph of marks
    (21), a paragraph made a list item (16), a code block's lines (21) and a line after a link, an emphasis or an
    entity line (8), inserts and styles now in SHAPES or of characters now in INSERT_PUNCTUATION (`&`, `\\`, `~`).
    Since PT-066 step 4's plan step 4 (PD-006, `BlockLayer`): 1,153 by requests, 14 by the literal form, 538
    refused, none by the whole replace: every whole
    replace is a refusal, but 3 that go by requests, inserts whose classes of character are proven apart from their
    place (`proven`: HD-002 F03 and F11, HD-004 F03). Since PT-066 step 4's M5 (`PairedUnits`): 1,150 by requests
    and 14 by the literal form, 541 by the whole replace; it moved 19 from the whole replace to requests, the Doc's
    paragraphs now read as its export's units: a heading in a code block's closing
    mark's paragraph (CB-351, CB-358, HD-551 and TX-580 F01 and F03), a paragraph of a space alone (PA-569 F01, F03), a
    footnote's text (FN-001 F02, F04, F08, F09, F10, F12, F30, F38, F40). Since the final breaker review's repair
    (`FinalBreakerRepair`): 1,131 by requests and 14 by the literal form, 560 by the whole replace; it moved 35 from
    requests to the whole replace, each F12 or F38, the file's first paragraph deleted where a code block, a quote or a
    table follows it: the delete now takes the empty paragraph after it too, which left it first in the Doc before (its
    fourth item), and that range beside a block's mark is a shape no recorded case proves.
    Since stage 3b (the live run's stage 2b made rules: the shapes it proves, a style or a link taken
    off by requests and a space a style spans kept so, W11; new paragraphs after a block or first, W2; new numbered
    items, W4; a `<br>` the reading drops the whole replace): 1,166 by requests and 14 by the literal form, 525 by the
    whole replace; before it 997, 14 and 694. Since stage 3a (the live run's measurements made rules: the shapes it
    proves, the punctuation its inserts held, so a comma, a colon, an apostrophe; a code block written line by line,
    C1): 997 by requests and 14 by the literal form, 694 by the whole replace; before it 825, 14 and 866.
    Before stage 3a: 825 by requests and 14
    by the literal form, where 0.1.0 replaced the Doc 462 times; 866 by the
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

    # since the fourth live run's shapes, the strict rule in force (ALL before: of 0.1.0's requests 67 block rewrite,
    # 42 refused, 398 by requests; of its whole replace 116, 123 and 863; under PD-006's looser rule, rejected: 62, 36,
    # 409; 102, 113, 887)
    ALL = {
        ('0.1.0 exit 0 nothing written', 'not modelled: an image in the Doc'): 1,
        ('0.1.0 exit 0 nothing written', 'nothing written'): 35,
        ('0.1.0 exit 0 nothing written', 'requests'): 5,
        ('0.1.0 exit 0 nothing written', 'refused'): 15,
        ('0.1.0 exit 0 requests', 'literal'): 5,
        ('0.1.0 exit 0 requests', 'not modelled: an image in the Doc'): 8,
        ('0.1.0 exit 0 requests', "not modelled: the model's export is not the recorded one"): 4,
        ('0.1.0 exit 0 requests', 'block rewrite'): 69,  # 68 and 40 before the live run's L1
        ('0.1.0 exit 0 requests', 'nothing written'): 17,
        ('0.1.0 exit 0 requests', 'refused'): 39,
        ('0.1.0 exit 0 requests', 'requests'): 399,
        ('0.1.0 exit 0 whole replace', 'block rewrite'): 111,
        ('0.1.0 exit 0 whole replace', 'literal'): 14,
        ('0.1.0 exit 0 whole replace', 'not modelled: an image in the Doc'): 16,
        ('0.1.0 exit 0 whole replace', "not modelled: the model's export is not the recorded one"): 46,
        ('0.1.0 exit 0 whole replace', 'nothing written'): 109,
        ('0.1.0 exit 0 whole replace', 'refused'): 112,  # 114 before R9's refusal took CB-567 F01 and F03 (PT-088)
        ('0.1.0 exit 0 whole replace', 'refused, a control character'): 2,
        ('0.1.0 exit 0 whole replace', 'requests'): 877,
        ('0.1.0 exit 2 nothing written', 'block rewrite'): 23,
        ('0.1.0 exit 2 nothing written', 'exit 2'): 17,
        ('0.1.0 exit 2 nothing written', 'nothing written'): 2,
        ('0.1.0 exit 2 nothing written', 'refused'): 14,
        ('0.1.0 exit 2 nothing written', 'requests'): 18,
    }
    SAMPLE = {
        ('0.1.0 exit 0 nothing written', 'not modelled: an image in the Doc'): 1,
        ('0.1.0 exit 0 nothing written', 'nothing written'): 11,
        ('0.1.0 exit 0 nothing written', 'requests'): 1,
        ('0.1.0 exit 0 nothing written', 'refused'): 2,
        ('0.1.0 exit 0 requests', 'literal'): 1,
        ('0.1.0 exit 0 requests', 'not modelled: an image in the Doc'): 3,
        ('0.1.0 exit 0 requests', 'block rewrite'): 8,  # 7 and 6 before the live run's L1
        ('0.1.0 exit 0 requests', 'refused'): 5,
        ('0.1.0 exit 0 requests', 'requests'): 67,
        ('0.1.0 exit 0 whole replace', 'block rewrite'): 19,
        ('0.1.0 exit 0 whole replace', 'not modelled: an image in the Doc'): 1,
        ('0.1.0 exit 0 whole replace', "not modelled: the model's export is not the recorded one"): 7,
        ('0.1.0 exit 0 whole replace', 'nothing written'): 16,
        ('0.1.0 exit 0 whole replace', 'refused'): 19,  # 20 and 128 until the fourth live run, 18 and 129 under
        ('0.1.0 exit 0 whole replace', 'requests'): 128,  # the looser rule; FT-562 F13 refused (`_after_footer`)
        ('0.1.0 exit 2 nothing written', 'block rewrite'): 2,
        ('0.1.0 exit 2 nothing written', 'exit 2'): 3,
        ('0.1.0 exit 2 nothing written', 'nothing written'): 1,
        ('0.1.0 exit 2 nothing written', 'refused'): 3,
        ('0.1.0 exit 2 nothing written', 'requests'): 2,
    }

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def outcomes() -> dict:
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
        return dict(got)

    def test_the_record(self):
        self.assertEqual(self.outcomes(), self.ALL if EVERYTHING else self.SAMPLE)

    def test_no_sync_calls_the_whole_replace(self):
        """PT-066 plan step 4's done-when (PD-006): no sync of the record calls the whole replace, `files.update`;
        each edit is written in place, by its block's rewrite, or refused."""
        self.assertEqual([k for k in self.outcomes() if "whole replace" in k[1]], [])



class CreatedDrive(ModelDrive):
    """A ModelDrive on which `init` creates the Doc the record's raw layer recorded of the case's file: Google's
    import of the file as written, which is what `init` sends since stage 3c (`sent` holds what it sent)."""

    def __init__(self, doc: D.Doc):
        super().__init__(doc)
        self.created = None

    def create(self, name, markdown, folder):
        self.calls.append("create")
        self.created = markdown
        return {"doc_id": "doc-1", "link": "https://docs.google.com/document/d/doc-1/edit", "version": 1}


def user_rows():
    """The record's edits as a user now meets them, each on the Doc Google's import made of the case's file: every
    Doc edit of the raw layer, made on that Doc, and every file edit of the tool layer (the file as edited). (case,
    edit, `doc` or `file`, the case's file, the import's `documents.get` and export, then for a Doc edit the edit's
    `documents.get` and export, for a file edit the file as edited)."""
    import test_roundtrip as T
    for cid, c in T.RECORDS.items():
        raw = (c.get("raw") or {}).get("observed") or {}
        imp = raw.get("import") or {}
        if "documents.get" not in imp or "export" not in imp:
            continue
        made = (D.text_of(c["input"]), D.get_of(imp["documents.get"]), D.text_of(imp["export"]))
        for eid, e in sorted((raw.get("edits") or {}).items()):
            if isinstance(e, dict) and "error" not in e and "documents.get" in (e.get("after") or {}):
                yield (cid, eid, "doc", *made, D.get_of(e["after"]["documents.get"]), D.text_of(e["after"]["export"]))
        for eid, e in sorted(((c.get("tool") or {}).get("observed") or {}).get("file_edits", {}).items()):
            if "file_before_sync" in e and not (e.get("edit") or {}).get("with_doc"):
                yield cid, eid, "file", *made, None, D.text_of(e["file_before_sync"])


def user_outcome(row, folder: Folder) -> str:
    """The way of the sync after the edit, as `way` names it, and what went otherwise around it."""
    cid, eid, side, file_text, get, export, after_get, after = row
    if md2gdoc.split_footer(file_text, "doc-1")[1] is not None or \
            side == "file" and md2gdoc.split_footer(after, "doc-1")[1] is not None:
        return "not run: a footer in the case's file, which init cuts off and the recorded import holds"
    if "inlineObjects" in get or after_get is not None and "inlineObjects" in after_get:
        return "not modelled: an image in the Doc"
    if md2gdoc.CONTROL.search(file_text) or side == "file" and md2gdoc.CONTROL.search(after):
        return AsUsersRunIt.CONTROL
    doc = D.Doc.of(get, export)
    edited = D.Doc.of(after_get, after) if side == "doc" else None
    if doc.export() != export or edited is not None and edited.export() != after:
        return "not modelled: the model's export is not the recorded one"
    drive = CreatedDrive(doc)
    md2gdoc.state_path(folder.md).unlink(missing_ok=True)
    folder.md.write_bytes(file_text.encode("utf-8", "surrogatepass"))
    try:
        code, out, err = folder.run(drive, "init", "--no-footer")
        sent = file_text.replace("\r\n", "\n").replace("\r", "\n")  # the file read as text, as every command reads it
        if (code, folder.state()["rules"], drive.created) != (0, md2gdoc.RULES_B, sent):
            return f"init: exit {code}"
        calls = len(drive.calls)
        code, out, err = folder.run(drive, "sync")
        if code != 0 or "in sync" not in out or [c for c in drive.calls[calls:] if c in WRITES]:
            return f"the first sync not quiet: exit {code}"
        if side == "doc":
            edited.revision = drive.doc.revision + 1
            drive.doc = edited
        else:
            folder.md.write_bytes(after.encode("utf-8", "surrogatepass"))
        calls = len(drive.calls)
        code, out, err = folder.run(drive, "sync")
        how = block_way(way(drive, calls, code), out, err)
        if code == 0:
            before, calls = folder.files(), len(drive.calls)
            code, out, err = folder.run(drive, "sync")
            if (code, "in sync" in out, folder.files()) != (0, True, before) or \
                    [c for c in drive.calls[calls:] if c in WRITES]:
                how += ", the sync after it not quiet"
    except Exception as e:  # noqa: BLE001 - counted, never hidden
        return f"crash {type(e).__name__}"
    return how


class AsUsersRunIt(unittest.TestCase):
    """The record replayed through the tool as a user now runs it, md2gdoc.TAKE_OVER on (stage 3c): `init`, which
    creates the Doc from the file as written, here the Doc the raw layer recorded of the case's file (`--no-footer`,
    as that import has none); a `sync`, which must be quiet; the edit, a Doc edit of the raw layer made on that Doc or
    a file edit of the tool layer; a `sync`; and a `sync`, which must be quiet. Held by (the edit's side, the way of
    the sync after it: requests, literal, block rewrite, refused, whole replace, nothing written, exit 2 a conflict,
    exit 3), with
    MD2GDOC_ROUNDTRIP_ALL over every edit, else a fixed sample of 300.

    Over every edit, 2026-12-09: of the 2,937 Doc edits, 2,599 are carried with nothing written to the Doc, 60 are a
    conflict (the carry's stops: an image or a footnote made in the Doc, front matter, an HTML block, a check that
    failed) and 73 exit 3 (the Doc emptied of words); before PT-066 plan step 4.2 2,580 and 79: it moved 19 from a
    conflict to nothing written, a stretch the carry stopped written from the Doc's reading (`CarriedByReading`, its
    `MOVED` but LI-002, LI-006, LI-007 and LI-514, which were carried before and are numbered now); of the 1,902
    file edits with no Doc edit beside them, 1,258 go by requests, 203 by a block rewrite, 19 by the literal form, 178
    are PD-006's refusal, none the whole replace, and 154 write nothing (before a table's rows were put in and deleted
    1,249, 197 and 193: it moved 15; before the third live run's shapes 189 and
    201: it moved 8 code spans at a paragraph's end; before the second live run's shapes were
    admitted, PT-066 plan step 6's remainder, 1,193, 61 and 385: it moved 184 from refused, each meeting the goal of
    tests/test-misses.md; before a line break in a code span was read as a soft break 387 and 152; before PT-066 plan
    step 7 14 by the literal form and 392 refused: it moved 5, a new code block after a plain paragraph, each the
    `Record` names; before
    PT-066 plan step 6 1,128 by requests
    and 518 refused: it moved 126, each the `Record` names, rows M1, M2 and M3 of tests/test-misses.md; before PT-066
    step 4's plan step 4 1,125 by requests and 521 by
    the whole replace, each announced: the 3 `Record` names moved to requests, the rest refused; before
    PT-066 step 4's M5 1,106 and 540: the 19 `Record` names; before the final breaker review's repair 1,141 and 505:
    the 35 `Record` names). No crash,
    no `init` other than Google's import of the file, and every sync before the edit and after it quiet. Not run:
    an image in the Doc (82), a model whose export is not the recorded one (174), and a case whose file holds a
    footer (39), which `init` cuts off and the recorded import holds."""

    N = "not modelled: the model's export is not the recorded one"
    FOOTER = "not run: a footer in the case's file, which init cuts off and the recorded import holds"
    IMAGE = "not modelled: an image in the Doc"
    CONTROL = "not run: a control character in the file, which R9 refuses before any call (PT-088; `ControlCharacters`)"
    # since the fourth live run's shapes (ALL before: 1,258 by requests, 203 block rewrite, 178 refused; under PD-006's
    # looser rule, rejected: 1,293, 184, 162)
    # R9's refusal of control characters (PT-088) took 3 of the Doc edits written nothing and 2 refused file edits
    ALL = {("doc", "nothing written"): 2596, ("doc", "exit 2"): 60, ("doc", "exit 3"): 73, ("doc", IMAGE): 57,
           ("doc", N): 124, ("doc", FOOTER): 24, ("doc", CONTROL): 3, ("file", "requests"): 1273,
           ("file", "block rewrite"): 200, ("file", "literal"): 19, ("file", "refused"): 164,
           ("file", "nothing written"): 154, ("file", IMAGE): 25, ("file", N): 50, ("file", FOOTER): 15,
           ("file", CONTROL): 2}
    SAMPLE = {("doc", "nothing written"): 175, ("doc", "exit 2"): 2, ("doc", "exit 3"): 3, ("doc", IMAGE): 3,
              ("doc", CONTROL): 1,  # nothing written before R9's refusal was built (PT-088)
              # requests 73 and block rewrite 7 under PD-006's looser rule (rejected)
              ("doc", N): 10, ("doc", FOOTER): 1, ("file", "requests"): 71, ("file", "block rewrite"): 9,
              ("file", "literal"): 1, ("file", "refused"): 9, ("file", "nothing written"): 10, ("file", IMAGE): 3,
              ("file", N): 1, ("file", FOOTER): 1}

    @staticmethod
    @functools.lru_cache(maxsize=None)
    def outcomes() -> dict:
        rows = list(user_rows())
        if not EVERYTHING:
            rows = random.Random(66).sample(rows, 300)
        folder = Folder()
        got = collections.Counter()
        try:
            for row in rows:
                got[(row[2], user_outcome(row, folder))] += 1
        finally:
            folder.close()
        return dict(got)

    def test_the_record_as_users_run_it(self):
        self.assertEqual(self.outcomes(), self.ALL if EVERYTHING else self.SAMPLE)

    def test_no_sync_calls_the_whole_replace(self):
        """PT-066 plan step 4's done-when (PD-006), as a user runs the record: no sync calls the whole replace."""
        self.assertEqual([k for k in self.outcomes() if "whole replace" in k[1]], [])


UNIFORM = {  # one formatting a person gives all of a gdoc: (its words' fields, its paragraphs')
    "a font": ({"weightedFontFamily": {"fontFamily": "Georgia", "weight": 400}}, {}),
    "a size": ({"fontSize": {"magnitude": 12, "unit": "PT"}}, {}), "a colour": ({"foregroundColor": _RED}, {}),
    "a line spacing": ({}, {"lineSpacing": 150}), "justified": ({}, {"alignment": "JUSTIFIED"})}
UNIFORM_EDITS = (FIELD_MOVED + "\n- one\n- two\n\nLast.\n", (
    ("- two", "- new\n- two"), ("- two", "- two\n- new"), ("End.", "New words.\n\nEnd."),
    ("Last.", "Last.\n\nNew words."), ("We ship", "We all ship"), ("End.\n\n", ""),
    ("We ship on Friday.", "New words stand here.")))
UNIFORM_ALL = {"a font, a size and a colour": ({k: v for f, _ in UNIFORM.values() for k, v in f.items()}, {}),
               "a line spacing, justified": ({}, {k: v for _, f in UNIFORM.values() for k, v in f.items()})}


def uniform(get: dict, export: str, fields: dict, style: dict) -> D.Doc:
    """A Doc with one formatting over all its text, but the code font left on code, and a code block's paragraphs."""
    doc, code = D.Doc.of(get, export), False
    for p in doc.paras():
        opens = p.text.startswith(D.CODE_MARK)
        inside, code = code or opens, code != opens
        if not inside:
            p.style.update(copy.deepcopy(style))
        p.atoms[:] = [(u, ts if inside or "weightedFontFamily" in D._style(ts) else D.style_key(
            {**D._style(ts), **fields}), o) for u, ts, o in p.atoms]
    return doc


def not_uniform(doc: D.Doc, fields: dict, style: dict) -> list[str]:
    """The words of such a Doc that have not its formatting, code aside."""
    out, code = [], False
    for p in doc.paras():
        opens = p.text.startswith(D.CODE_MARK)
        inside, code = code or opens, code != opens
        for w in () if inside else re.finditer(r"\w+", p.text):
            styles = [D._style(ts) for _, ts, _ in p.atoms[w.start():w.end()]]
            if any(ts.get(k) != v for ts in styles for k, v in fields.items() if (
                    ts.get("weightedFontFamily") or {}).get("fontFamily") != D.MONO) or \
                    any(p.style.get(k) != v for k, v in style.items()):
                out.append(w.group(0))
    return out


def second_edits(before: str, after: str) -> dict[str, str]:
    """What a person does next in a file whose edit `before` to `after` is synced: it undone; a paragraph put in right
    after the unit it changed; one word of that unit changed. Only those that read as just that (`units`)."""
    out, lines = {"undone": before}, after.split("\n")
    changed = [(j1, j2) for tag, _, _, j1, j2 in difflib.SequenceMatcher(
        None, before.split("\n"), lines, autojunk=False).get_opcodes() if tag != "equal"]
    was = [md2gdoc.reading(u) for u in md2gdoc.units(after)[0]]
    end = max(changed[-1][1], 1) if changed else len(lines)

    def one(text: str, put: int) -> bool:
        now = [md2gdoc.reading(u) for u in md2gdoc.units(text)[0]]
        ops = [x for x in difflib.SequenceMatcher(None, was, now, autojunk=False).get_opcodes() if x[0] != "equal"]
        return len(ops) == 1 and (ops[0][2] - ops[0][1], ops[0][4] - ops[0][3]) == (1 - put, 1)

    for k in range(end, len(lines) + 1):  # the first place after it where a paragraph stands by itself
        text = "\n".join([*lines[:k], *([""] if k and lines[k - 1].strip() else []), "Second words here.",
                          *([""] if k < len(lines) and lines[k].strip() else []), *lines[k:]])
        text += "" if text.endswith("\n") else "\n"
        if (k == len(lines) or not lines[k - 1].strip() or not lines[k].strip()) and one(text, 1):
            out["a paragraph after it"] = text
            break
    for j in (j for j1, j2 in changed for j in range(j1, j2)):
        for w in re.finditer(r"(?<![\w/:.#&])[A-Za-z]{3,}(?![\w/:])", lines[j]):
            text = "\n".join([*lines[:j], lines[j][:w.start()] + "Secondly" + lines[j][w.end():], *lines[j + 1:]])
            if one(text, 0):
                return {**out, "a word of it changed": text}
    return out


def second_syncs(m, rows, changed=lambda get, export: (get, export)) -> tuple[dict, list]:
    """Each recorded md edit `m` writes, then each of `second_edits` on the gdoc that left: how many written, refused
    and wrong (Google refuses it, the closing check would, or the gdoc lost what the edit did not reach, `fields_lost`),
    by the second edit; and each with its way, and why where it is not written. `changed`: the gdoc each starts from."""
    ways: dict = collections.defaultdict(collections.Counter)
    out = []
    for cid, eid, side, before, get, export, _, after in rows:
        if side != "file" or "inlineObjects" in get or any(
                md2gdoc.split_footer(t, "doc-1")[1] is not None for t in (before, after)) or \
                D.Doc.of(get, export).export() != export:
            continue
        before, after = (t.replace("\r\n", "\n").replace("\r", "\n") for t in (before, after))
        get, export = changed(get, export)
        plan = planned(m, before, get, export, after)
        if not isinstance(plan, m._Plan):
            continue
        doc = D.Doc.of(get, export)
        try:
            doc.apply(plan.requests())
            left = doc.get(), doc.export()
        except (D.Refused, D.Unknown):
            continue
        for what, text in second_edits(before, after).items():
            try:
                how, lost = written_fields(after, *left, text, m)
                lost = {x[:2] for x in lost if x[0] not in ("newline", "code") and x[:2] not in BULLET_OWN}
                why = "rejected by the closing check" if "rejected" in how else f"loses {sorted(lost)}" if lost else ""
            except (D.Refused, D.Unknown) as e:
                how, why = "requests", f"Google: {e}"
            way = "wrong" if why else {"refused": "refused", "nothing written": "nothing to write"}.get(how, "written")
            ways[what][way] += 1
            if way == "refused":
                r = planned(m, after, *left, text)
                why = f"{r.reason} | {r.cause}" if hasattr(r, "cause") else r.reason
            out.append((cid, eid, what, way, why))
    return {k: dict(v) for k, v in ways.items()}, out


class SecondSync(unittest.TestCase):
    """Every recorded md edit md2gdoc writes, then three more edits of its file, each on the gdoc that write left
    (`second_edits`): nothing wrong at exit 0, and as many written as are. With MD2GDOC_ROUNDTRIP_ALL each edit, in
    the gdoc as Google's import gives it and in one of one font; else one edit of twelve."""

    def test_a_second_edit_on_the_gdoc_the_first_left(self):
        rows = list(user_rows())
        got = {}
        fields, style = UNIFORM["a font"]

        def font(get, export):
            doc = uniform(get, export, fields, style)
            return doc.get(), doc.export()

        for what, changed in (("as imported", lambda get, export: (get, export)), ("one font", font)):
            got[what], out = second_syncs(md2gdoc, rows if EVERYTHING else rows[::12], changed)
            self.assertEqual([x for x in out if x[3] == "wrong"][:3], [], what)
        self.assertEqual(got, self.ALL if EVERYTHING else self.SAMPLE)

    # since the fourth live run's shapes, more written and fewer refused, none wrong (the sample's counts before: 102
    # and 28, 104 and 25, 112; 94 and 28, 99 and 22, 104; ALL's: 1,153 and 327, 1,140 and 318, 1,244 and 3; 1,039 and
    # 317, 1,037 and 301, 1,124 and 2)
    SAMPLE = {"as imported": {"undone": {"written": 105, "refused": 26},
                              "a paragraph after it": {"written": 105, "refused": 25},
                              "a word of it changed": {"written": 113}},
              "one font": {"undone": {"written": 99, "refused": 24},  # 97 and 26 before PT-066 step 4
                           "a paragraph after it": {"written": 100, "refused": 22},
                           "a word of it changed": {"written": 105}}}
    ALL = {"as imported": {"undone": {"written": 1176, "refused": 316},  # 1169 and 319, 1144, 1254 before L1
                           "a paragraph after it": {"written": 1147, "refused": 323},
                           "a word of it changed": {"written": 1258, "refused": 1}},
           "one font": {"undone": {"written": 1075, "refused": 291},
                        "a paragraph after it": {"written": 1041, "refused": 307},
                        "a word of it changed": {"written": 1136}}}


class Uniform(unittest.TestCase):
    """The gate's third round: in a gdoc a person gave one font, size, colour, line spacing or justification over all
    its text, every recorded md edit md2gdoc writes in place in the gdoc without it is written in place there too, a
    new paragraph or item taking what all the text around it has, but REFUSED's."""

    # Not written in place where the words are formatted, since the write would lose that, and HEAD's did:
    # - a heading's first word changed: Google gives words put in at a heading's start no style of their own;
    # - a paragraph made a heading, or a heading none: the named style takes off what all its words hold;
    # - a link taken off: Google takes the words' colour with it
    # (and code spans moved, CB-031 F22, their colour left off, until the gate's review of step 3 left G1's first syncs
    # no evidence: since then a block rewrite in the gdoc as imported too)
    REFUSED = {*((c, "F01") for c in (
        "HD-001", "HD-002", "HD-003", "HD-004", "HD-005", "HD-006", "HD-007", "HD-011", "HD-515", "HD-539", "HD-560",
        "HD-578", "LK-574", "TX-533", "TX-535", "TX-537")), *((c, "F30") for c in (
            "AL-001", "BQ-001", "CB-001", "CB-501", "CS-001", "EM-001", "EN-001", "FM-001", "FN-001", "FT-001",
            "HD-001", "HT-001", "LI-001", "LK-001", "MA-001", "PA-001", "ST-001", "TB-001", "TH-001", "TL-001",
            "TX-001")), ("HD-001", "F32"), ("HD-001", "F70"), ("HD-515", "F32"),
        ("LK-006", "F03"), ("LK-574", "F03")}
    # and, whatever the formatting, a row added to a table, refused at HEAD too: a row was measured put in below a plain
    # row alone (`_row_looks`)
    ROWS = {("TB-001", "F03"), ("TB-001", "F11"), ("TB-005", "F03"), ("TB-552", "F03"), ("TB-558", "F03"),
            ("TB-558", "F11"), ("TB-576", "F03"),
            # and rows the fourth live run measured beside plain rows alone (G4, H2: under the header, deleted last),
            # written in place since in the gdoc as imported and still not in one of a font, a size or a colour
            ("TB-001", "F06"), ("TB-001", "F37"), ("TB-003", "F03"), ("TB-558", "F06"), ("TB-558", "F37"),
            ("TB-575", "F03")}

    def test_every_recorded_edit_in_a_gdoc_of_one_formatting(self):
        faults, ways = {}, {}
        for what, (fields, style) in (UNIFORM if EVERYTHING else UNIFORM_ALL).items():
            got, count = set(), collections.Counter()
            for cid, eid, side, before, get, export, _, after in user_rows():
                if side != "file" or "inlineObjects" in get or any(
                        md2gdoc.split_footer(t, "doc-1")[1] is not None for t in (before, after)) or \
                        D.Doc.of(get, export).export() != export:
                    continue
                before, after = (t.replace("\r\n", "\n").replace("\r", "\n") for t in (before, after))
                plain = planned(md2gdoc, before, get, export, after)
                doc = uniform(get, export, fields, style)
                plan = planned(md2gdoc, before, doc.get(), doc.export(), after)
                written = isinstance(plan, md2gdoc._Plan)
                count["written" if written else "nothing to write" if plan is None else "refused"] += 1
                if isinstance(plain, md2gdoc._Plan) and not plain.blocks and not (written and not plan.blocks):
                    got.add((cid, eid))
                if written:
                    self.assertEqual(plan.passed, plan.requests())
                    sent = D.Doc.of(doc.get(), doc.export())
                    sent.apply(plan.requests())
                    had = collections.Counter(re.findall(r"\w+", "".join(p.text for p in doc.paras())))
                    has = collections.Counter(re.findall(r"\w+", "".join(p.text for p in sent.paras())))
                    if lost := [w for w in not_uniform(sent, fields, style) if 0 < has[w] <= had[w]]:
                        faults[what, cid, eid] = lost[:3]
            ways[what] = dict(count)
            if EVERYTHING:  # one format at a time: fewer of them
                self.assertLessEqual(got, self.ROWS | (set() if style else self.REFUSED), what)
            else:
                self.assertEqual(got, self.ROWS | (set() if style else self.REFUSED), what)
        self.assertEqual(faults, {})
        self.assertEqual(ways, self.WAYS_ALL if EVERYTHING else self.WAYS)

    # since the fourth live run's shapes (before: 1353 and 305, 1381 and 277; ALL: 1356 a font and a size, 1368 a
    # colour, 1381 a line spacing and justified; under PD-006's looser rule, rejected: 1379 and 279, 1411 and 247)
    # since PT-066 step 4: 1358 and 300, 1385 and 273 before
    WAYS = {"a font, a size and a colour": {"written": 1361, "nothing to write": 154, "refused": 297},
            "a line spacing, justified": {"written": 1388, "nothing to write": 154, "refused": 270}}
    WAYS_ALL = {what: {"written": w, "nothing to write": 154, "refused": 1658 - w} for what, w in (
        ("a font", 1366), ("a size", 1364), ("a colour", 1409), ("a line spacing", 1388), ("justified", 1388))}


class Fields(unittest.TestCase):
    """PT-066 plan step 6's remainder, part 1: the goal allows a change of formatting only in and around an edit, and
    the export shows no colour, size or indent, so neither the closing check nor `left` sees one lost (the gate's
    review found it: CS-503 F01's block rewrite dropped the green of each code span the edit did not touch). The model
    holds these fields as Google answered them (tests/test_docmodel.py `test_every_field_of_every_step`)."""

    BULLET = {("bullet", "textStyle")}
    GLYPH = BULLET | {("bullet", "glyph")}
    # Every recorded md edit that leaves a field otherwise where it did not reach, a code block's syntax colours aside.
    # By a block rewrite: a list taken off and made again, since a paragraph beside it joined it or its kind changed
    # with it, gets its preset's arrow for `-` (or, F33 and F34, its first item alone, whose character the edit
    # changed), a bullet that says it is not underlined and, where it was loose, the spacing of a tight one. In place,
    # older than the block's rewrite: an untick's bullet. LI-001 F15 since the live run's L1 proved a paragraph made by
    # a split (a line joined to the list's paragraph, its list made again); TL-001 F24 since L3 proved a task list of
    # three items or more written back by its block
    KNOWN = {("CB-018", "F15"): GLYPH | {("paragraph", "spacingMode")}, ("CB-507", "F15"): GLYPH | {
                 ("paragraph", "spacingMode")}, ("FT-001", "F15"): GLYPH, ("FT-001", "F33"): GLYPH,
             ("FT-001", "F34"): GLYPH, ("LI-001", "F15"): GLYPH, ("LI-001", "F33"): GLYPH, ("LI-001", "F34"): GLYPH,
             ("LI-512", "F36"): GLYPH,
             ("LI-002", "F07"): BULLET, ("TL-001", "F07"): BULLET, ("TL-001", "F24"): BULLET,
             ("TL-513", "F24"): BULLET, ("TL-517", "F24"): BULLET}  # LI-002 F07 written
    # in place under PD-006's looser rule (rejected), its list kept; TL-517 F24, an untick between two boxes, since
    # PT-066 step 4
    # The edits of a code block's lines that leave another syntax colour on a word they kept: `_code` writes the lines
    # one by one in their places, so a line put in, taken out or moved gives the words of those after it the colours
    # of the line that stood there. Older than the block's rewrite; not known is whether Google colours them again.
    # One more since the fourth live run: an edit refused before is written so
    SYNTAX = 215

    def test_the_fields_of_what_an_edit_did_not_reach(self):
        """Every recorded md edit md2gdoc writes, on Google's import of its file: each field of each paragraph that
        stands in both, and of each word that does, is after the batch what it was before, but KNOWN's and SYNTAX's;
        and no batch leaves what the closing check would reject."""
        got, ways, syntax = {}, collections.Counter(), 0
        for cid, eid, side, file_text, get, export, _, after in user_rows():
            if side != "file" or "inlineObjects" in get or any(
                    md2gdoc.split_footer(t, "doc-1")[1] is not None for t in (file_text, after)) or \
                    D.Doc.of(get, export).export() != export:
                continue
            how, lost = written_fields(file_text, get, export, after)
            plan = planned(md2gdoc, *(t.replace("\r\n", "\n").replace("\r", "\n") if isinstance(t, str) else t
                                      for t in (file_text, get, export, after)))
            if isinstance(plan, md2gdoc._Plan):  # no block, and no write in place, round the one check
                self.assertEqual(plan.passed, plan.requests(), (cid, eid))
            ways[how] += 1
            syntax += any(x[0] == "code" for x in lost)
            if any(x[0] != "code" for x in lost):
                got[(cid, eid)] = {x[:2] for x in lost if x[0] != "code"}
        self.assertEqual(got, self.KNOWN)
        self.assertEqual(syntax, self.SYNTAX)
        # since PT-066 step 4, TL-001 and TL-517 F24, an untick between two boxes, and TL-001 F37, an open task swapped
        # with a ticked one (`_ticks_kept`) (before: 1289, 201, 168); since the fourth live run's shapes (before: 1277,
        # 203, 178; under PD-006's looser rule, rejected: 1312, 184, 162)
        self.assertEqual(dict(ways), {"requests": 1292, "block rewrite": 200, "refused": 166, "nothing written": 154})

    N = 40000 if EVERYTHING else 5000
    # since the fourth live run's shapes, the strict rule in force (before: block rewrite 454, refused 3204, refused
    # for formatting 377, requests 599; under PD-006's looser rule, rejected: 571, 2665, 405, 993), and the checks its
    # every-case fuzz asked for (a word moved alone, a paragraph moved over a formatted one, a formatted word moved and
    # corrected, two paragraphs side by side, a header row's bold). Of these 5000 trials 16 that a5918f3 wrote with
    # nothing seen lost the build refuses: 14 for a code block's lines deleted from its mark, held since Google was
    # found refusing that shape alone (HELD_SHAPES); trial 2066, `w1q` moved alone into a cell from a paragraph a
    # person gave a line spacing, which no longer follows it; and trial 3709, an underlined `w7q` deleted with its
    # paragraph and `w17q` put in a new item, read as moved and corrected
    # Since PT-066 step 4 (a task list's writes the fifth live run measured): block rewrite 533, refused 2964, refused
    # for formatting 404, requests 733, against 536, 2990, 406 and 702; and 530, 3007, 395 before the live run's L1
    WAYS = {"a code span's green": 0, "block rewrite": 533, "none": 366, "refused": 2964,
            "refused for formatting": 404, "requests": 733}
    WAYS_ALL = {"a code span's green": 0, "block rewrite": 4119, "none": 2683, "refused": 23922,
                "refused for formatting": 3393, "requests": 5883}  # before the fourth live run: a code span's green 9,
    # block rewrite 3495, refused 25827, refused for formatting 3185, requests 4810; under PD-006's looser rule,
    # rejected: 0, 4400, 21412, 3443, 8062

    def test_the_joined_span_of_the_third_live_run(self):
        """F3: md2gdoc wrote CB-031 F15, a span joined to the paragraph before it, in place beside three block rewrites
        with the code font and no green. On the gdoc Google held then, the batch planned now gives it."""
        m, = D.live_items()["F3"]["measurements"].values()
        sent = next(s for s in D.live_shared()[1] if s[0].startswith("live F3 "))
        md = D.text_of(m["runs"][0]["steps"][0]["file_before"])
        plan = planned(md2gdoc, D.text_of(m["input"]), sent[2], sent[3], md)
        self.assertEqual(len(plan.blocks), 4)  # 3 until the fourth live run: its blocks are cut otherwise since
        for batch, green in ((sent[4], ""), (plan.requests(), "span line one")):
            doc = D.Doc.of(sent[2], sent[3])
            doc.apply(batch)
            p, = (p for p in doc.paras() if p.text.startswith("Para before the block.span line one"))
            self.assertEqual("".join(u for u, ts, _ in p.atoms if D._style(ts).get(
                "foregroundColor") == D.CODE_GREEN).rstrip("\n"), green)

    def test_the_batch_read_as_the_model_reads_it(self):
        """`_Sent`, on which the check rests, against the Doc Google left after every recorded and live batch of the
        writer's kinds the model gives as Google did: the same paragraphs, text, named styles and hand-set fields, but
        where bullets took leading tabs as levels, which the writer never sends."""
        seen = 0
        for s in D.recorded()[1] + D.live_shared()[1]:
            if D.outcome(s) != "same" or not {k for r in s[4] for k in r} <= set(md2gdoc.WRITER_KINDS) or \
                    "footnotes" in s[2] or any("\t" in r.get("insertText", {}).get("text", "") for r in s[4]):
                continue
            seen += 1
            if fault := sent_fault(md2gdoc, s[2], s[4], s[5]):
                self.fail(f"{s[0]} {s[1]}: {fault}")
        self.assertGreater(seen, 3400)

    def test_nothing_is_sent_that_did_not_pass_the_check(self):
        """`push_b` sends the requests the one check passed and no others: a plan of any path that comes to it without
        having passed is an error, the gdoc and the files as they were."""
        # one in place, one a block's rewrite
        for after in ("Alpha para.\n\nBeta CHANGED.\n", "Alpha para  \nof two lines.\n\nBeta para.\n"):
            f = Folder()
            try:
                before = "Alpha para.\n\nBeta para.\n"
                drive = ModelDrive(D.Doc.parse(before))
                f.put(after, before, drive.doc.export())
                files = f.files()
                with mock.patch.object(md2gdoc, "formatting_kept", lambda doc, plan, reqs: None), \
                        self.assertRaisesRegex(RuntimeError, "did not pass the check"):
                    f.run(drive, "sync")
                self.assertEqual((f.files(), [c for c in drive.calls if c in WRITES]), (files, []))
                self.assertEqual(f.run(drive, "sync")[0], 0)
            finally:
                f.close()

    def test_the_fuzz_of_a_person_s_formatting(self):
        """Files of every kind of unit, one or two of their words or paragraphs formatted by hand in the Doc (`PERSON`:
        a colour, a highlight, a size, an underline, small capitals, a font; centring, line spacing, shading, a
        border, a space before, kept with the next), then one to three edits of the file (`person_file`: units
        deleted, put in, moved, joined and split, words changed beside them). No block rewrite loses or spreads one,
        and no write in place, the one check passing both; no batch of any path leaves what the closing check would
        reject or Google refuses; and each passed the check, which read it as the model does. Left, and counted: the
        green of a code span that is all its paragraph's text, a request no case proves there (`_span_colors`)."""
        ways, faults = person_fuzz(md2gdoc, self.N, 66)
        green = json.dumps(D.CODE_GREEN, sort_keys=True)
        self.assertEqual([f for f in faults if f[0] not in ("requests", "block rewrite, in place beside it") or
                          not re.search(r"(?m)^`[^`\n]*`$", f[4]) or
                          {x[:3] for x in f[1]} != {("words", "foregroundColor", green)}][:3], [])
        ways["a code span's green"] = len(faults)
        self.assertEqual(dict(ways), self.WAYS_ALL if EVERYTHING else self.WAYS)


class BlockLayer(unittest.TestCase):
    """PD-006 as PT-066's plan step 4 builds it, beside its rules (`a block refused`, `a block rewritten`, `a block's
    comments`, `a refusal writes neither side`, `the footer's block`, `a setting remembered`): a dry run says the
    refusal; the whole replace reached by --replace alone."""

    def setUp(self):
        self.f = Folder()
        self.addCleanup(self.f.close)

    def test_a_dry_run_says_the_refusal(self):
        _, before, after = BLOCK_CASES[0]
        for argv in (("sync", "--dry-run"), ("push", "--dry-run")):
            drive = ModelDrive(D.Doc.parse(before, exact=False))
            self.f.put(after, before, drive.doc.export())
            files = self.f.files()
            code, out, err = self.f.run(drive, *argv, "--json")
            said = json.loads(out)
            self.assertEqual((code, said["reason"], self.f.files()), (3, "refused_block", files), argv)
            self.assertEqual(said["block"], "the list of 2 items from 'one item'")

    def test_only_replace_sends_the_whole_replace(self):
        for what, before, after in BLOCK_CASES + (NEW_CODE,):
            for argv, sent in ((("sync",), False), (("sync", "--replace"), True), (("push",), False),
                               (("push", "--replace"), True)):
                drive = ModelDrive(D.Doc.parse(before, exact=False))
                self.f.put(after, before, drive.doc.export())
                code, out, err = self.f.run(drive, *argv)
                self.assertEqual((code, "update" in drive.calls), (0 if sent or what in BLOCK_PROVEN else 3, sent),
                                 (what, argv, err))


class AvoidWholeReplace(unittest.TestCase):
    """PLR-20261221-03 (PT-063): `avoid_whole_replace`, true by default, keeps PD-006's refusal; false, from the config
    file or the state file, the state file's first, makes the whole replace in its place, as --replace makes it, and
    says so: which change, why, that the option made it, how to turn that off. Only `refused_block` is changed."""

    CASE = BLOCK_CASES[0]  # a list's bullet changed: refused by default
    SAID = "since avoid_whole_replace is false"

    def setUp(self):
        self.f = Folder()
        self.addCleanup(self.f.close)
        self.addCleanup(md2gdoc.CONFIG.clear)
        self.cfg = Path(self.f.tmp.name) / "cfg"
        self.cfg.mkdir()
        for patch in (mock.patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": str(self.cfg)}),
                      mock.patch.object(md2gdoc, "uses_config", lambda drive: True),  # the config file read
                      mock.patch.object(md2gdoc, "ensure_config", lambda path: None)):  # as written here, no more
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("MD2GDOC_ACCOUNT", None)

    def scene(self, config=None, **state):
        """The case's file and gdoc, and a config file that sets `avoid_whole_replace` to `config`, or none."""
        path = self.cfg / md2gdoc.CONFIG_FILE
        path.unlink(missing_ok=True)
        if config is not None:
            path.write_text(f"# mine\navoid_whole_replace: {config}\n", encoding="utf-8")
        _, before, after = self.CASE
        drive = ModelDrive(D.Doc.parse(before, exact=False))
        self.f.put(after, before, drive.doc.export(), **state)
        return drive

    def test_the_default_refuses_and_false_replaces(self):
        for config, state, replaced in ((None, {}, False), ("true", {}, False), ("false", {}, True),
                                        ("false", {"avoid_whole_replace": True}, False),
                                        ("true", {"avoid_whole_replace": False}, True),
                                        (None, {"avoid_whole_replace": False}, True)):
            for verb in ("sync", "push"):
                drive = self.scene(config, **state)
                files = self.f.files()
                code, out, err = self.f.run(drive, verb, "--json")
                got = json.loads(out)
                why = (config, state, verb)
                self.assertEqual(("update" in drive.calls, "batch_update" in drive.calls), (replaced, False), why)
                if not replaced:
                    self.assertEqual((code, got["reason"], self.f.files()), (3, "refused_block", files), why)
                    self.assertNotIn(self.SAID, got["message"], why)
                    continue
                self.assertEqual((code, got["reason"], got["write"], got["pushed"]), (0, verb + "ed", "replace", True),
                                 why)
                self.assertEqual(got["why"], str(md2gdoc.Whole("option")), why)
                self.assertEqual(got["refusal"]["block"], "the list of 2 items from 'one item'", why)
                self.assertEqual(set(got["refusal"]) - {"shape"}, {"block", "cause", "why"}, why)  # as refused_block
                for words in (self.SAID, "the list of 2 items from 'one item'", "could not be rewritten",
                              "`avoid_whole_replace: true` in config.yaml", "was replaced"):
                    self.assertIn(words, got["message"], why)
                self.assertEqual(drive.sent.rstrip("\n"), self.CASE[2].rstrip("\n"), why)
                self.assertEqual(self.f.run(drive, "sync")[0], 0, why)  # then in sync

    def test_replace_still_replaces_either_way(self):
        for config in ("true", "false"):
            drive = self.scene(config)
            code, out, err = self.f.run(drive, "sync", "--replace", "--json")
            got = json.loads(out)
            self.assertEqual((code, got["write"], got["why"], "refusal" in got), (0, "replace", "a run given --replace",
                                                                                   False), config)

    def test_a_dry_run_says_it_would_replace_and_writes_nothing(self):
        for argv in (("sync", "--dry-run"), ("push", "--dry-run")):
            drive = self.scene("false")
            files = self.f.files()
            code, out, err = self.f.run(drive, *argv, "--json")
            got = json.loads(out)
            self.assertEqual((code, got["write"], got["refusal"]["block"]),
                             (0, "replace", "the list of 2 items from 'one item'"), argv)
            self.assertIn("would be replaced", got["message"])
            self.assertEqual((self.f.files(), [c for c in drive.calls if c in WRITES]), (files, []), argv)

    def test_another_refusal_is_not_made_a_replace(self):
        # an edits-only file refuses whatever the option says
        drive = self.scene("false", edits_only=True)
        code, out, err = self.f.run(drive, "sync", "--json")
        self.assertEqual((code, json.loads(out)["reason"], "update" in drive.calls), (3, "refused_block", False))
        # the gdoc changed between the read and the whole replace the option makes: refused, and since sync wrote
        # the md first, said so
        drive = self.scene("false")
        drive.doc = D.Doc.parse("Alpha para, changed in gdoc.\n\n- **one** item\n- two item\n\nOmega para.\n",
                                exact=False)
        with mock.patch.object(md2gdoc, "same_export", lambda a, b: False):
            code, out, err = self.f.run(drive, "sync", "--json")
        got = json.loads(out)
        self.assertEqual((code, got["reason"], "update" in drive.calls, got["written"]),
                         (3, "refused_doc_changed", False, True))
        self.assertIn("case.md was written by this run, case.md.gdoc.json is as it was", got["message"])
        # the gdoc emptied of words since the last sync
        drive = self.scene("false")
        drive.doc = D.Doc.parse("", exact=False)
        code, out, err = self.f.run(drive, "sync", "--json")
        self.assertEqual((code, json.loads(out)["reason"], "update" in drive.calls), (3, "refused_doc_emptied", False))

    def test_the_default_refusal_is_as_before(self):
        """Pinned from the release before the option (HEAD f3c372f gave these same words, exit and fields)."""
        drive = self.scene()
        code, out, err = self.f.run(drive, "sync", "--json")
        got = json.loads(out)
        self.assertEqual((code, sorted(got)), (3, ["block", "cause", "command", "doc_id", "dry_run", "exit", "file",
                                                   "link", "message", "pushed", "reason", "shape", "suggestions",
                                                   "why", "written"]))
        self.assertEqual(got["message"].replace(str(self.f.md), "X"), (
            "sync refused: md2gdoc cannot yet write this change to the gdoc without risking the gdoc's other content. "
            "The block it is in, the list of 2 items from 'one item', could not be rewritten either: its rewrite needs "
            "a request md2gdoc has not yet seen Google apply in that place. Nothing was written and case.md.gdoc.json "
            "is as it was; `md2gdoc sync --replace X` writes the whole md to the gdoc instead, its comments put back. "
            "Not in place: a change the Doc holds beyond the words and no request writes (a list's bullet or number)"))

    def test_a_gdoc_edit_survives_the_replace(self):
        """The gdoc changed too: its edit is carried into the md, and the whole replace sends the md holding it."""
        drive = self.scene("false")
        drive.doc = D.Doc.parse("Alpha para, changed in gdoc.\n\n- **one** item\n- two item\n\nOmega para.\n",
                                exact=False)
        code, out, err = self.f.run(drive, "sync", "--json")
        self.assertEqual((code, json.loads(out)["write"]), (0, "replace"))
        want = "Alpha para, changed in gdoc.\n\n* **one** item\n* two item\n\nOmega para.\n"
        self.assertEqual((drive.sent, self.f.md.read_text(encoding="utf-8")), (want, want))

    def test_an_edits_only_md_refuses_and_says_why(self):
        for argv in (("sync",), ("sync", "--dry-run"), ("push",), ("push", "--dry-run")):
            drive = self.scene("false", edits_only=True)
            files = self.f.files()
            code, out, err = self.f.run(drive, *argv, "--json")
            got = json.loads(out)
            self.assertEqual((code, got["reason"], self.f.files(), [c for c in drive.calls if c in WRITES]),
                             (3, "refused_block", files, []), argv)
            self.assertIn("avoid_whole_replace is false, but case.md.gdoc.json or config.yaml says `edits_only`, "
                          "which holds that whole replace back; set `edits_only` to false", got["message"], argv)

    def test_the_prose_of_a_replace_the_option_made(self):
        drive = self.scene("false")
        code, out, err = self.f.run(drive, "sync")
        self.assertEqual(code, 0)
        self.assertEqual(out, "synced https://docs.google.com/document/d/doc-1/edit by a whole replace (avoid_whole_"
                              "replace is false, and the change can be written neither in place nor by its block's "
                              "rewrite)\n")
        self.assertTrue(err.startswith("md2gdoc cannot yet write this change to the gdoc by edits"), err)
        self.assertIn("So the whole gdoc was replaced by the md, its comments put back, since avoid_whole_replace is "
                      "false; to refuse such a change instead, set `avoid_whole_replace: true` in config.yaml, or "
                      "`\"avoid_whole_replace\": true` in case.md.gdoc.json for this file alone", err)

    def test_an_unattended_run_logs_the_whole_replace(self):
        drive = self.scene("false")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = md2gdoc.main(["auto", str(self.f.md), "--run"], drive=lambda a, s, login=True: drive)
        log = self.cfg / "default" / md2gdoc.AUTO_LOG
        (line,) = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual((code, line["exit"], line["reason"], "update" in drive.calls), (0, 0, "synced", True))
        self.assertIn(self.SAID, line["message"])
        self.assertIn("by a whole replace", line["message"])

    def test_the_option_in_the_config_file(self):
        got, warnings = md2gdoc.read_config("avoid_whole_replace: false\n")
        self.assertEqual((got, warnings), ({"avoid_whole_replace": "false"}, []))
        self.assertIn("\navoid_whole_replace: true\n# avoid_whole_replace: false\n", md2gdoc.config_text())


class CodeKept(unittest.TestCase):
    """PT-066 plan step 6: Google drops the code mark U+E907 an insert carries (the live run's B1), so the block
    rewrite never makes a code block: a block holding one of the file's keeps the gdoc's, its marks where they stand
    and its lines written between them as R6 writes them (`_rewrite_around_code`); a new code block is refused
    by the block rewrite (`NEW_CODE_BLOCK`), called here directly: a sync writes one after a plain paragraph in its
    literal form before reaching it (`rule_literal_block`, PT-066 plan step 7); and no batch puts the mark in
    (`_code_mark_sent`, held on every run by `ModelDrive`)."""

    BEFORE = "Para before the block.\n\n```python\nalpha = 1\nbeta = 2\n```\n\nPara after the block.\n"

    def plan(self, after: str):
        doc = D.Doc.parse(self.BEFORE, exact=False)
        with mock.patch.object(md2gdoc, "BLOCK_GUARD", False):  # the recipe itself, its shapes aside
            return doc, md2gdoc.plan_blocks(doc.get(), doc.export(), self.BEFORE, after, {},
                                            md2gdoc.Whole("model", "a test"), (False, False))

    def test_a_code_block_s_lines_written_between_its_marks(self):
        after = self.BEFORE.replace("Para before", "Para CHANGED").replace("alpha = 1\n", "alpha = 1\nADDED = 3\n")
        doc, plan = self.plan(after)
        self.assertEqual([b["name"] for b in plan.kept_code], ["the code block from 'alpha = 1'"])
        self.assertFalse(md2gdoc._code_mark_sent(plan.requests()))
        doc.apply(plan.requests())
        self.assertEqual(doc.export(), after.rstrip("\n"))  # the language kept with the marks
        read = md2gdoc.units(doc.export())[0]
        self.assertEqual(list(zip([md2gdoc.reading(u) for u in read], md2gdoc.held(read))), plan.expected())

    def test_a_kept_code_block_s_comments_stay(self):
        """Gate round 1 of plan step 6, finding 1: the code block a rewrite keeps is written in place, as `_change`
        writes one, so a comment on its lines is left where it is, never deleted and written again, and the output
        names only the block rewritten; a refusal still names the code block (`kept_code`)."""
        before = "# Alpha head\n\n```\nalpha = 1\nbeta = 2\n```\n\nOmega para.\n"
        after = "Alpha head\n\n```\nalpha = 1\nCHANGED = 2\n```\n\nOmega para.\n"
        f = Folder()
        self.addCleanup(f.close)
        with _shapes_taken(md2gdoc):
            drive = ModelDrive(D.Doc.parse(before, exact=False))
            drive.comment("alpha = 1", "why alpha?", author="Ann")
            f.put(after, before, drive.doc.export())
            code, out, err = f.run(drive, "sync")
        self.assertEqual(code, 0, err)
        self.assertIn("a block rewrite of the heading from 'Alpha head'", out)
        self.assertNotIn("code block", out)
        self.assertEqual(drive.comments, [{"id": "c1", "author": "Ann", "content": "why alpha?",
                                           "anchored": "alpha = 1", "replies": []}])
        self.assertFalse({"insert_comment", "delete_comment", "reply"} & set(drive.calls))
        doc = D.Doc.parse(before, exact=False)
        with mock.patch.object(md2gdoc, "BLOCK_GUARD", True), \
                mock.patch.object(md2gdoc, "proven", lambda shape: shape[2] != "code"):
            with self.assertRaises(md2gdoc.Refusal) as said:
                md2gdoc.plan_blocks(doc.get(), doc.export(), before, after, {}, md2gdoc.Whole("model", "a test"),
                                    (False, False))
        self.assertEqual(said.exception.block, "the code block from 'alpha = 1'")

    def test_a_new_code_block_is_refused(self):
        for after in (self.BEFORE + "\n```\nnew = 1\n```\n",
                      self.BEFORE.replace("Para after the block.", "Para after.\n\n```\nnew = 1\n```")):
            with self.assertRaises(md2gdoc.Refusal) as said:
                self.plan(after)
            self.assertEqual(said.exception.reason, md2gdoc.NEW_CODE_BLOCK)

    def test_a_language_changed_is_named_so_and_a_new_block_too(self):
        """Gate round 1 of plan step 6, finding 9: the md's code blocks are paired with the gdoc's by their lines; one
        whose lines are the same and whose language changed is refused as that, one whose lines and language both
        differ is a new block (`NEW_CODE_BLOCK`), not a language changed (CB-001 F15)."""
        for after, reason in ((self.BEFORE.replace("```python", "```js").replace("Para before", "Para CHANGED"),
                               "a code block's language changed, which no request sets"),
                              (self.BEFORE.replace("```python\nalpha = 1\nbeta = 2", "```js\nother = 9"),
                               md2gdoc.NEW_CODE_BLOCK)):
            with self.assertRaises(md2gdoc.Refusal) as said:
                self.plan(after)
            self.assertEqual(said.exception.reason, reason, after)

    def test_no_batch_puts_the_mark_in(self):
        doc = D.Doc.parse("Mid word.\n")
        with self.assertRaises(md2gdoc.Whole):
            md2gdoc.unproven(doc.get(), [{"insertText": {"location": {"index": 5}, "text": "a\ue907b"}}])
        with self.assertRaises(md2gdoc.Refusal) as said:
            md2gdoc._block_paras(md2gdoc.units("```\nx = 1\n```\n")[0], md2gdoc.held(md2gdoc.units(
                "```\nx = 1\n```\n")[0]), lambda why: (_ for _ in ()).throw(md2gdoc.Refusal("b", why,
                                                                                         md2gdoc.Whole("model"))))
        self.assertEqual(said.exception.reason, md2gdoc.NEW_CODE_BLOCK)


class DeletedWhole(unittest.TestCase):
    """Gate round 1 of plan step 6, finding 4: a block deleted whole leaves the empty paragraphs Google's import of the
    md holds between the units beside it (`Doc.parse`), its delete taking the gdoc's empty paragraphs before it and
    after it (the live run's B8 CB-024 F22); where the import holds none, two code blocks or a heading beside, or the
    gdoc's first unit deleted before a paragraph, it is refused, every shape taken as proven; a block last in the gdoc
    leaves the gdoc's last paragraph empty (PD-006, M3)."""

    SAME = (("a middle paragraph", "A para.\n\nB para.\n\nC para.\n", "A para.\n\nC para.\n"),
            ("CB-024's code block first", "```\na = 1\n```\n```\nc = 1\n```\n", "```\nc = 1\n```\n"),
            ("everything", "A para.\n\nB para.\n", ""))
    REFUSED = (("a paragraph between two code blocks", "```\na = 1\n```\n\nB para.\n\n```\nc = 1\n```\n",
                "```\na = 1\n```\n\n```\nc = 1\n```\n"),
               ("a paragraph before a heading", "A para.\n\nB para.\n\n# Head\n", "A para.\n\n# Head\n"),
               ("the first paragraph", "A para.\n\nB para.\n", "B para.\n"))

    def plan(self, before, after):
        doc = D.Doc.parse(before, exact=False)
        with mock.patch.object(md2gdoc, "BLOCK_GUARD", False):
            plan = md2gdoc.plan_blocks(doc.get(), doc.export(), before, after, {}, md2gdoc.Whole("model", "a test"),
                                       (False, False))
        doc.apply(plan.requests())
        return [p.text for p in doc.paras()]

    def test_the_import_s_empty_paragraphs(self):
        for what, before, after in self.SAME:
            self.assertEqual(self.plan(before, after), [p.text for p in D.Doc.parse(after, exact=False).paras()]
                             if after else ["\n"], what)
        for what, before, after in self.REFUSED:
            with self.assertRaises(md2gdoc.Refusal, msg=what) as said:
                self.plan(before, after)
            self.assertIn("would leave an empty paragraph Google's import of the md does not hold",
                          said.exception.reason)
        self.assertEqual(self.plan("A para.\n\nB para.\n", "A para.\n"), ["A para.\n", "\n"])  # M3


class SpacesInSpans(unittest.TestCase):
    """Gate round 1 of plan step 6, findings 2 and 3: a space inside one span of the file's, a style's or a link's,
    takes it, as Google's import gives it (EM-001, ST-001, TX-523 raw; the live run's B8 LK-001 F03), and a space
    between two spans is plain, as no record shows otherwise (CB-395 and CS-008 raw show it plain between two code
    spans); the writer in place and the block rewrite alike, each held to `Doc.parse`, the model of Google's import,
    which `Proof.test_parse_is_google_s_import` holds to the record."""

    CASES = ("[alpha link](https://x.com) end", "[a](https://x.com) [b](https://x.com) end", "**a** **b** end",
             "**a b** end", "*one* *two* end", "~~one two~~ end")

    def test_both_writers_as_google_s_import(self):
        before = "Alpha.\n"
        for words in self.CASES:
            after = f"Alpha.\n\n{words}\n"
            google = [p.atoms for p in D.Doc.parse(after, exact=False).paras()]
            for how in ("in place", "rewrite"):
                with self.subTest(words, how=how):
                    doc = D.Doc.parse(before)
                    if how == "in place":
                        plan = md2gdoc.plan_b(doc.get(), doc.export(), before, after, {})
                    else:
                        with mock.patch.object(md2gdoc, "BLOCK_GUARD", False):
                            plan = md2gdoc.plan_blocks(doc.get(), doc.export(), before, after, {},
                                                       md2gdoc.Whole("model", "a test"), (False, False))
                    doc.apply(plan.requests())
                    self.assertEqual([p.atoms for p in doc.paras()], google)
        self.assertEqual(D.Doc.parse("Alpha.\n\n[alpha link](https://x.com) end\n").export(),
                         "Alpha.\n\n[alpha link](https://x.com) end")
        self.assertEqual(D.Doc.parse("Alpha.\n\n[a](https://x.com) [b](https://x.com) end\n", exact=False).export(),
                         "Alpha.\n\n[a](https://x.com) [b](https://x.com) end")
        spaces = [t for t in md2gdoc._import_spaces(md2gdoc.units("[a](https://x.com) [b](https://x.com)\n")[0][0])
                  if t[0] == " "]
        self.assertEqual(spaces, [(" ", frozenset(), None)])

    def test_a_line_break_in_a_code_span_is_a_soft_break(self):
        """CS-001 F06: a code span split over two lines, the second indented, holds the one space it held before, as
        any soft break does (CommonMark drops a paragraph line's indent), so it is no change of the gdoc; two spaces
        the file writes on one line are."""
        before = "A line with `alpha code` in it.\n"
        for code, white in (("alpha\n code", False), ("alpha\ncode", False), ("alpha  \n  code", False),
                            ("alpha  code", True)):
            with self.subTest(code):
                after = before.replace("alpha code", code)
                read = [md2gdoc.units(t)[0] for t in (before, after)]
                self.assertEqual(*[[md2gdoc.reading(u) for u in us] for us in read])
                self.assertEqual(md2gdoc.held(read[0]) != md2gdoc.held(read[1]), white)
                if not white:
                    doc = D.Doc.parse(before)
                    self.assertIsNone(md2gdoc.plan_b(doc.get(), doc.export(), before, after, {}))  # no write


class RefusedByGoogle(unittest.TestCase):
    """A batch Google refuses for what it holds (the live run's B1 CB-001 F15, before plan step 6: exit 3, and the
    second sync sent the same batch and was refused again): exit 3 and nothing written on either side, the file put
    back where the sync had carried the gdoc's change into it before the batch; the next sync, nothing having
    changed, plans the same batch and is refused the same way, one batch a run, never a loop. PT-066 plan step 6's
    decision: a refusal stays a refusal while nothing changed; marking it in the state so the next run sends nothing
    would write the state on a refusal, which PD-006's refusal never does, and the batch Google refuses whole costs
    one call and writes nothing."""

    def test_after_a_stale_revision_the_file_as_the_run_found_it(self):
        """Gate round 1 of plan step 6, finding 8: the first batch refused as stale (R1: the run begins again, reading
        the file its first attempt wrote, the gdoc's change carried into it), the second refused for what it holds:
        the file is put back byte for byte as the run found it, not as the first attempt left it."""
        text = "Alpha one.\r\n\r\nBeta two.\r\n\r\nGamma three.\r\n"
        doc = D.Doc.parse(text.replace("\r\n", "\n"))
        snapshot = doc.export()
        doc.apply([{"deleteContentRange": {"range": {"startIndex": 1, "endIndex": 6}}},
                   {"insertText": {"location": {"index": 1}, "text": "Delta"}}])
        drive = ModelDrive(doc)
        said = iter(("The required revision ID 'X' does not match the latest revision.",
                     "Invalid requests[0].insertText: refused for the test"))

        def refused(doc_id, requests, revision_id=None):
            drive.calls.append("batch_update")
            raise HttpError(400, next(said))
        drive.batch_update = refused
        f = Folder()
        self.addCleanup(f.close)
        f.put(text.replace("Gamma", "Omega"), text, snapshot)
        files = f.files()
        code, out, err = f.run(drive, "sync", "--json")
        self.assertEqual((code, json.loads(out)["reason"], json.loads(out)["written"]), (3, "refused_requests", False))
        self.assertEqual((f.files(), drive.calls.count("batch_update")), (files, 2))

    def scene(self, said, between=None):
        """A sync whose gdoc and md both changed, the gdoc's change carried into the md before the batch; each batch
        refused with the next of `said`, `between(folder)` run as it is refused, a person's save."""
        text = "Alpha one.\n\nBeta two.\n\nGamma three.\n"
        doc = D.Doc.parse(text)
        snapshot = doc.export()
        doc.apply([{"deleteContentRange": {"range": {"startIndex": 1, "endIndex": 6}}},
                   {"insertText": {"location": {"index": 1}, "text": "Delta"}}])
        drive = ModelDrive(doc)
        f = Folder()
        self.addCleanup(f.close)
        said = iter(said)

        def refused(doc_id, requests, revision_id=None):
            drive.calls.append("batch_update")
            if between:
                between(f)
            raise HttpError(400, next(said))
        drive.batch_update = refused
        f.put(text.replace("Gamma", "Omega"), text, snapshot)
        return f, drive

    STALE = "The required revision ID 'X' does not match the latest revision."

    def test_a_person_s_save_is_never_put_back(self):
        """The judge of plan step 6, finding 2: a file a person saved after md2gdoc wrote it, before Google's 400
        (case one), or between two attempts of the retry rule (case two, the second attempt reading and writing it
        again), is left as it stands, and the message says it was written and changed since."""
        def save(f):
            f.md.write_bytes(f.md.read_bytes().replace(b"Beta", b"A person's word"))
        for said, between in ((["refused for the test"], save),
                              ([self.STALE, "refused for the test"], lambda f, n=iter((1, 0)): next(n) and save(f))):
            f, drive = self.scene(said, between)
            state = f.files()[1]
            code, out, err = f.run(drive, "sync", "--json")
            got = json.loads(out)
            self.assertEqual((code, got["reason"], got["written"]), (3, "refused_requests", True))
            self.assertIn("A person's word", f.md.read_text(encoding="utf-8"))
            self.assertIn("changed since, so left as it stands", got["message"])
            self.assertEqual(f.files()[1], state)

    def test_a_refusal_after_a_stale_retry_puts_the_file_back(self):
        """The judge of plan step 6, finding 3: the first attempt wrote the md and its batch was stale; the second is
        PD-006's refusal before any write: the md put back as the run found it, "Nothing was written" true; and where
        a person saved it between the two, left as it stands and said so."""
        for between in (None, lambda f: f.md.write_bytes(f.md.read_bytes().replace(b"Beta", b"A person's word"))):
            f, drive = self.scene([self.STALE], between)
            files = f.files()
            real, calls = md2gdoc._planned, []

            def planned(*a, **k):  # the second attempt's plan refused, as PD-006 refuses one
                calls.append(1)
                if len(calls) <= 2:  # the first attempt's, its preview's and its push's
                    return real(*a, **k)
                raise md2gdoc.Refusal("the paragraph", "a test", md2gdoc.Whole("model", "a test"))
            with mock.patch.object(md2gdoc, "_planned", planned):
                code, out, err = f.run(drive, "sync", "--json")
            got = json.loads(out)
            self.assertEqual((code, got["reason"], drive.calls.count("batch_update")), (3, "refused_block", 1))
            if between is None:
                self.assertEqual((f.files(), got["written"]), (files, False))
                self.assertIn("Nothing was written and", got["message"])
            else:
                self.assertIn("A person's word", f.md.read_text(encoding="utf-8"))
                self.assertEqual((got["written"], f.files()[1]), (True, files[1]))
                self.assertIn("changed since, so left as it stands", got["message"])

    def test_neither_side_written_and_the_next_sync_the_same(self):
        text = "Alpha one.\n\nBeta two.\n\nGamma three.\n"
        doc = D.Doc.parse(text)
        snapshot = doc.export()
        doc.apply([{"deleteContentRange": {"range": {"startIndex": 1, "endIndex": 6}}},
                   {"insertText": {"location": {"index": 1}, "text": "Delta"}}])  # the gdoc's edit
        drive = ModelDrive(doc)
        refuse = types.SimpleNamespace(n=0)

        def refused(doc_id, requests, revision_id=None):
            drive.calls.append("batch_update")
            refuse.n += 1
            raise HttpError(400, "Invalid requests[0].insertText: refused for the test")
        drive.batch_update = refused
        f = Folder()
        self.addCleanup(f.close)
        edited = text.replace("Gamma", "Omega")  # the md's edit
        f.put(edited, text, snapshot)
        files, revision = f.files(), doc.revision
        for n in (1, 2):
            code, out, err = f.run(drive, "sync", "--json")
            said = json.loads(out)
            self.assertEqual((code, said["reason"], said["written"]), (3, "refused_requests", False))
            self.assertEqual((f.files(), doc.revision, refuse.n), (files, revision, n))
        drive.batch_update = types.MethodType(ModelDrive.batch_update, drive)  # Google takes it: both edits written
        code, out, err = f.run(drive, "sync")
        self.assertEqual(code, 0, err)
        self.assertEqual(f.md.read_text(encoding="utf-8"), "Delta one.\n\nBeta two.\n\nOmega three.\n")
        self.assertEqual(drive.doc.export(), "Delta one.\n\nBeta two.\n\nOmega three.")


class CarriedByReading(unittest.TestCase):
    """PT-066 plan step 4.2, rows G8, G9 and G14 of tests/test-misses.md, as a user runs them (`user_outcome`): a
    stretch the carry stops is written from the gdoc's reading where nothing only the md holds is lost so
    (`_by_reading`), and a numbered list takes the gdoc's numbers where the md's were the gdoc's before
    (`_renumbered`). Each of the 25 edits it moved syncs with nothing written to the gdoc, the next sync quiet, and
    meets the goal by the page's own rule (`gdoc_edit`); some md as it then stands. Then the guards, on the carry
    alone: what only the md holds keeps the conflict, and a list the md numbers its own way keeps its numbers."""

    MOVED = {  # G14
        "LI-002-D05", "LI-002-D35", "LI-006-D05", "LI-007-D05", "LI-514-D05", "LI-514-D35",
        # G8
        "HD-001-D20", "HD-001-D31", "HD-002-D07", "HD-002-D20", "HD-002-D31", "HD-515-D20",
        # G9
        "CB-016-D14", "CB-016-D91", "CB-023-D23", "CB-027-D09", "CB-031-D23", "CB-397-D01", "CB-397-D03",
        "FN-001-D07", "LK-003-D01", "LK-005-D01", "LK-006-D01", "TB-001-D38", "TB-558-D38"}
    MD = {
        "LI-002-D05": "Para before the block.\n\n1. Beta item two\n2. Gamma item three\n\nPara after the block.\n",
        "LI-007-D05": "Para before the block.\n\n5. Beta item two\n\nPara after the block.\n",
        "HD-002-D07": "Para before the block.\n\n# Alpha heading herePara after the block.\n",
        "CB-023-D23": "Para before the block.\n\nPara after the block.\n",  # the gdoc's empty line between them
        "CB-027-D09": "Para before the block.\n\n```python\nalpha = 1\nbeta = 2\ngamma = 3\n```\n\nENDLINE here.\n",
        "CB-397-D01": "Para before the block.\n\n- Item one holds a block:\n\n  ```python\n  CHANGED = 1\n  beta = 2\n"
                      "  gamma = 3\n\n- Item two.\n\nPara after the block.\n",
        "FN-001-D07": "Para before the block.\n\nA line with an alpha note[^1] in it.  \nPara after the block.\n\n"
                      "[^1]: The beta footnote text.\n",
        "LK-005-D01": "Para before the block.\n\nA line with CHANGED [link](https://example.com/page-one "
                      "\"The title\") in it.\n\nPara after the block.\n",
        "TB-001-D38": "Para before the block.\n\n| Name |  | Value |\n| --- | --- | --- |\n| alpha cell |  | one |\n"
                      "| gamma cell |  | three |\n\nPara after the block.\n",
    }

    def test_each_edit_moved_meets_the_goal_as_users_run_it(self):
        sys.path.insert(0, str(ROOT / "tests" / "roundtrip"))
        import misses  # noqa: PLC0415 - the page's own rule
        rows = [r for r in user_rows() if r[2] == "doc" and f"{r[0]}-{r[1]}" in self.MOVED]
        self.assertEqual({f"{r[0]}-{r[1]}" for r in rows}, self.MOVED)
        folder = Folder()
        try:
            for row in rows:
                name = f"{row[0]}-{row[1]}"
                with self.subTest(name):
                    self.assertEqual(user_outcome(row, folder), "nothing written")
                    md = folder.md.read_text(encoding="utf-8")
                    self.assertEqual(misses.gdoc_edit(row[5], row[7], row[3], md, 0)["verdict"], "as expected")
                    if name in self.MD:
                        self.assertEqual(md, self.MD[name])
        finally:
            folder.close()

    def test_what_only_the_md_holds_keeps_the_conflict(self):
        heading = ("Para before the block.\n\n## Alpha heading here\n\nPara after the block.\n",
                   "Para before the block.\n\n## **Alpha heading here**\n\nPara after the block.",
                   "Para before the block.Alpha heading here  \nPara after the block.")
        md2gdoc._carry_read(*heading, alone=True)  # HD-001 D20 is carried
        with self.assertRaises(md2gdoc.Conflict):  # but not where the md changed too: the merge holds it to that
            md2gdoc._carry_read(*heading)
        with self.assertRaises(md2gdoc.Conflict):  # a comment in the stretch, which the gdoc does not hold
            md2gdoc._carry_read(heading[0].replace("block.\n\n#", "block. <!-- a note -->\n\n#"), *heading[1:],
                                alone=True)
        with self.assertRaises(md2gdoc.Conflict):  # a link's relative target, which Google's export makes absolute,
            # where the carry cannot write the change (LK-005's, a title on the link)
            md2gdoc._carry_read("P.\n\nA line with [alpha link](page.md \"The title\") in it.\n",
                                "P.\n\nA line with [alpha link](https://example.com/page.md) in it.",
                                "P.\n\nA line with CHANGED [link](https://example.com/page.md) in it.", alone=True)

    def test_a_list_numbered_its_own_way_keeps_its_numbers(self):
        last = "P.\n\n1. Alpha  \n2. Beta  \n3. Gamma\n\nQ."
        new = "P.\n\n1. Beta  \n2. Gamma\n\nQ."
        self.assertEqual(md2gdoc._carry_read("P.\n\n1. Alpha\n1. Beta\n1. Gamma\n\nQ.\n", last, new, alone=True),
                         "P.\n\n1. Beta\n1. Gamma\n\nQ.\n")
        crlf = "P.\r\n\r\n1. Alpha\r\n2. Beta\r\n3. Gamma\r\n\r\nQ.\r\n"
        self.assertEqual(md2gdoc._carry_read(crlf, last, new, alone=True),
                         "P.\r\n\r\n1. Beta\r\n2. Gamma\r\n\r\nQ.\r\n")  # the md's own line ends
        self.assertEqual(md2gdoc._carry_read(crlf, last, new),  # the md changed too: its numbers stay (the review's
                         "P.\r\n\r\n2. Beta\r\n3. Gamma\r\n\r\nQ.\r\n")  # finding 1, `CarriedByReadingReview`)



def _links(get: dict) -> list:
    """Every link of a `documents.get`, in order, as (its words, its target)."""
    import live  # noqa: PLC0415
    return [(e["textRun"]["content"], e["textRun"]["textStyle"]["link"].get("url")) for p in live.every_paragraph(get)
            for e in p["elements"] if e.get("textRun", {}).get("textStyle", {}).get("link")]


def _greens(get: dict) -> list:
    """Every run of a `documents.get` outside a code block where the code font and the code green part: (its words,
    `code` where it is code with no colour, `green` where it is green with no code font)."""
    import live  # noqa: PLC0415
    out, block = [], False
    for p in live.every_paragraph(get):
        runs = [e["textRun"] for e in p["elements"] if "textRun" in e]
        opens = bool(runs) and runs[0]["content"].startswith(D.CODE_MARK)
        if not (block or opens):
            for r in runs:
                ts = r.get("textStyle", {})
                code, color = md2gdoc._is_code(ts), ts.get("foregroundColor")
                if r["content"].strip() and (code and not color or not code and color == md2gdoc.CODE_COLOR):
                    out.append((r["content"], "code" if code else "green"))
        block = block != opens
    return out


def _synced(before: str, after: str, drive_class=None) -> tuple:
    """`synced`, the gdoc Google's import of an md in any form (`Doc.parse`, not only in the export's)."""
    f = Folder(md2gdoc)
    try:
        doc = D.Doc.parse(before, exact=False)
        assert doc is not None, before
        drive = (drive_class or ModelDrive)(doc)
        f.put(after, before, doc.export())
        code, out, err = f.run(drive, "sync")
        return code, block_way(way(drive, 0, code), out, err), err, drive, f.md.read_text(encoding="utf-8")
    finally:
        f.close()


class FourthLiveRun(unittest.TestCase):
    """PT-066, the plan of 2026-12-15, step 3: what the build after the fourth live run (stage 7) writes, and each
    guard of what no request shape names, through `sync` on the model of a gdoc."""

    PARA = "Para before.\n\n{}\n\nPara after.\n"

    def test_relative_and_anchor_links_are_written(self):
        """A paragraph holding a relative or an `#anchor` link edited beside it, and the link made new: written in
        place, the gdoc holding the target as Google holds it (G5, H4), the md as it was; the closing check reads the
        export's `http://docs/setup.md` and `../x.md` as the md's own targets. A person's `http://docs/setup.md` stays
        that, in the gdoc and in the md; each form measured by request (G5, H4, J, L1)."""
        for target in ("docs/setup.md", "../x.md", "./x.md", "/x", "x.md#part", "folder/", "#alpha-heading-words",
                       "http://docs/setup.md"):
            for before, after in ((f"See [the setup]({target}) for more.",
                                   f"See [the setup]({target}) for more words."),
                                  ("Plain line of words.", f"[Plain]({target}) line of words.")):
                before, after = self.PARA.format(before), self.PARA.format(after)
                with self.subTest(target=target, after=after):
                    code, how, err, drive, text = _synced(before, after)
                    self.assertEqual((code, how), (0, "requests"), err)
                    self.assertEqual(text, after)
                    self.assertEqual({u for _, u in _links(drive.doc.get())}, {md2gdoc.doc_target(target)})
                    self.assertEqual(md2gdoc.doc_target(target), D._google_url(target))
                    if "See" in before:  # the link kept is not written again: its target read as the gdoc's
                        self.assertFalse([r for b in drive.batches for r in b if "link" in json.dumps(r)])

    def test_a_pull_keeps_how_the_md_spells_a_link(self):
        """A gdoc edit beside a relative link, the export showing `http://` before it: the md keeps `docs/setup.md`;
        and a person's own `http://docs/setup.md` stays that, never made `docs/setup.md`."""
        for mine in ("docs/setup.md", "http://docs/setup.md", "../x.md"):
            file = f"P.\n\nSee [the setup]({mine}) for more.\n"
            last = D.Doc.parse(file, exact=False).export().rstrip("\n")  # the export spells the target its way
            shown = re.search(r"\]\((.*)\)", last).group(1)
            new = f"P.\n\nSee [the setup]({shown}) for more words."
            self.assertEqual(md2gdoc._carry_read(file, last, new, alone=True),
                             f"P.\n\nSee [the setup]({mine}) for more words.\n", mine)

    def test_the_anchor_google_adds_to_a_heading(self):
        """G5 `a link to the heading by its id`, both runs: Google's export adds `{#alpha-heading-words}` to the heading
        a link names by its id; md2gdoc reads the export without it, where the gdoc's own text holds none, so the
        heading reads as the md's; a heading whose own words end so keeps them; an export read again is the same
        read with or without it (`same_export`)."""
        import pilot  # noqa: PLC0415
        m = D.live_items()["G5"]["measurements"]["G5 a relative link and an anchor link"]
        for run in m["runs"]:
            step = next(s for s, _, _ in pilot.states(run) if s["step"] == "a link to the heading by its id")
            export, get = step["after"]["export"]["text"], step["after"]["documents.get"]
            self.assertIn("## **Alpha heading words** {#alpha-heading-words}", export)
            read = md2gdoc.anchors_dropped(export, get)
            self.assertIn("## **Alpha heading words**\n", read)
            self.assertIn("[Last line](#alpha-heading-words)", read)
            self.assertEqual(read, export.replace(" {#alpha-heading-words}", ""))
            self.assertTrue(md2gdoc.same_export(export, read))
            self.assertEqual(md2gdoc.anchors_dropped(export, None), export)
        own = D.Doc.parse("P.\n\n## Words {#mine}\n\nQ.\n", exact=False)
        self.assertEqual(md2gdoc.anchors_dropped(own.export(), own.get()), own.export())

    def test_a_sync_reads_the_heading_as_the_md_s(self):
        """A gdoc whose export adds `{#alpha-heading-words}` to its heading, as Google's does where a link names the
        heading by its id (G5), and whose own text holds none: `sync` with nothing changed is in sync, and an md edit
        elsewhere is written, the md never given the anchor. Without `anchors_dropped` at the settled read, the
        heading reads as changed in the gdoc, and the pull carries the anchor into the md."""
        class Anchored(ModelDrive):
            def export(self, doc_id):
                return re.sub(r"(?m)^(## .*)$", r"\1 {#alpha-heading-words}", super().export(doc_id))
        md = "Para.\n\n## Alpha heading words\n\nSome words.\n\nEnd.\n"
        for after in (md, md.replace("Some words.", "Some more words.")):
            code, how, err, drive, text = _synced(md, after, Anchored)
            self.assertEqual(code, 0, err)
            self.assertEqual(text, after)
            self.assertNotIn("{#", drive.doc.export())
        with mock.patch.object(md2gdoc, "anchors_dropped", lambda export, doc, every=False: export):
            code, how, err, drive, text = _synced(md, md, Anchored)
        self.assertIn("{#alpha-heading-words}", text)

    def test_a_replace_reads_the_anchored_export_as_the_settled_one(self):
        """`sync --replace` on a gdoc whose export adds `{#alpha-heading-words}` to its heading (G5): the export read
        again before `files.update` is the settled read, the anchor aside (`same_export`), so the replace is written;
        with plain equality it is refused as a gdoc changed while writing, exit 3."""
        class Anchored(ModelDrive):
            def export(self, doc_id):
                return re.sub(r"(?m)^(## .*)$", r"\1 {#alpha-heading-words}", super().export(doc_id))
        md = "Para.\n\n## Alpha heading words\n\nSome words.\n\nEnd.\n"
        after = md.replace("Some words.", "Some more words.")
        for plain in (False, True):
            f = Folder(md2gdoc)
            try:
                doc = D.Doc.parse(md, exact=False)
                f.put(after, md, doc.export())
                with mock.patch.object(md2gdoc, "same_export", (lambda a, b: a == b) if plain else md2gdoc.same_export):
                    code, _, err = f.run(Anchored(doc), "sync", "--replace")
            finally:
                f.close()
            self.assertEqual(code, 3 if plain else 0, err)
            if plain:
                self.assertIn("the Doc changed while writing", err)

    def test_a_paragraph_or_a_heading_after_the_footer_refuses_it_too(self):
        """The code judge of step 3, F2: FT-562 F13 with a person's paragraph, or a heading, after the footer in place
        of its task line, a prose line split in two: the footer's block is refused as for the task line, the gdoc's
        footer and the words after it left as they are (`_after_footer`, the footer found by the gdoc's own id).
        Found without the id, the footer was rewritten with the words left after it while the md held them above it;
        a5918f3 refused all three, for the list beside the footer."""
        foot = ("Read-only Footer For Sync\n\n* md2gdoc sync last change: 0000-00-00 00:00am ZZZ\n* `notes/file.md`\n"
                "* https://docs.google.com/document/d/doc-1/edit\n")
        keep = md2gdoc._after_footer
        for extra in ("- [ ] Beta task appended after the footer\n", "\nA person's own words after the footer.\n",
                      "\n## A person's heading after the footer\n"):
            for idless in (False, True):
                before = "Para before the block.\n\n- [ ] Alpha task one\n\n" + foot + extra
                f = Folder()
                try:
                    drive = ModelDrive(D.Doc.parse(before, exact=False))
                    f.put(before.replace("Para before the block.", "Para before\n the block."), before,
                          drive.doc.export(), footer=True)
                    with mock.patch.object(md2gdoc, "_after_footer", (lambda e, own=None: keep(e)) if idless else keep):
                        code, out, err = f.run(drive, "sync")
                finally:
                    f.close()
                with self.subTest(extra=extra, idless=idless):
                    if idless and not extra.startswith("- "):
                        self.assertEqual(code, 0, err)  # the fault: written, the footer rewritten above the words
                    else:
                        self.assertEqual(code, 3, err)
                        self.assertIn("The block it is in, the footer, could not be rewritten", err)

    def test_words_after_the_footer_refuse_the_footer_s_block(self):
        """FT-562 F13 synced as the record runs it: the gdoc holds a task line appended after its footer, and the
        edit's block reaches the footer; refused (`_after_footer`). Without the guard its block is rewritten and the
        gdoc is not as the file."""
        row = next(r for r in record_rows() if r[:2] == ("FT-562", "F13"))
        f = Folder()
        try:
            self.assertEqual(record_outcome(md2gdoc, row, f), "refused")
            with mock.patch.object(md2gdoc, "_after_footer", lambda export, own=None: False):
                self.assertEqual(record_outcome(md2gdoc, row, f), "block rewrite, the Doc not as the file")
        finally:
            f.close()

    def test_a_row_under_the_header_alone_is_refused(self):
        """H2 `a row under the header alone`, both runs: `insertTableRow` below a table's header row, which has no row
        under it, gives a second header row (`tableHeader` true), as no md asks; refused, nothing sent. Under a header
        with body rows the new row is put in above the first of them (H2 `rows put in or deleted`, both runs), a body
        row on Google and in the model."""
        alone = "P.\n\n| Name | Value |\n| --- | --- |\n\nQ.\n"
        with mock.patch.object(md2gdoc, "proven", lambda shape: True):  # its guard alone, whatever SHAPES holds
            code, how, err, drive, _ = _synced(alone, alone.replace("| --- | --- |\n",
                                                                    "| --- | --- |\n| xi | four |\n"))
        self.assertEqual((code, how), (3, "refused"), err)
        self.assertFalse(drive.batches)
        body = "P.\n\n| Name | Value |\n| --- | --- |\n| alpha | one |\n\nQ.\n"
        code, how, err, drive, text = _synced(body, body.replace("| --- | --- |\n", "| --- | --- |\n| xi | four |\n"))
        self.assertEqual((code, how), (0, "requests"), err)
        rows = [r["insertTableRow"] for b in drive.batches for r in b if "insertTableRow" in r]
        self.assertEqual([(r["insertBelow"], r["tableCellLocation"]["rowIndex"]) for r in rows], [(False, 1)])
        table = next(el["table"] for el in drive.doc.get()["body"]["content"] if "table" in el)
        self.assertEqual([(r.get("tableRowStyle") or {}).get("tableHeader") for r in table["tableRows"]],
                         [True, None, None])
        model = D.Doc.parse(alone, exact=False)  # and the model gives Google's second header row
        start = next(el["startIndex"] for el in model.get()["body"]["content"] if "table" in el)
        model.apply([{"insertTableRow": {"insertBelow": True, "tableCellLocation": {
            "tableStartLocation": {"index": start}, "rowIndex": 0, "columnIndex": 0}}}])
        table = next(el["table"] for el in model.get()["body"]["content"] if "table" in el)
        self.assertEqual([(r.get("tableRowStyle") or {}).get("tableHeader") for r in table["tableRows"]], [True, True])

    def test_an_insert_in_a_box_is_held_to_its_place(self):
        """Which pieces of a box split keep its tick goes by the insert's place (H1): an insert in a box not proven
        in its own place is refused by the rule, lenient or not, though one in another place of a box is proven."""
        shape = ("insertText", "w", "box", "end", "styled", "edge", "")
        self.assertFalse(md2gdoc.proven_strictly(shape))
        self.assertTrue(any(k[0] == "insertText" and k[2] == "box" and md2gdoc.rule_key(k) == md2gdoc.rule_key(shape)
                            for k in md2gdoc.SHAPES))
        for lenient in (False, True):
            self.assertEqual(md2gdoc.refused_by_rule(shape, lenient), "an insert in a box, not in a proven place")

    def test_an_insert_is_like_a_seen_one_whatever_its_characters(self):
        """The rule's key of an insert is its newlines and words, not its classes of character (`rule_key`): an
        insert holding every class one seen otherwise held is like it, whatever more it holds; one without them not."""
        a = ("insertText", "w", "para", "start", "edge", "plain", "")
        c = ("insertText", "w punctuation", "para", "inside", "plain", "plain", "")
        self.assertEqual(md2gdoc.rule_key(a), md2gdoc.rule_key(c))
        self.assertFalse(md2gdoc.proven_strictly(c))
        plain = ("insertText", "w", "para", "end", "link", "link", "")  # sent by the rule alone
        self.assertFalse(md2gdoc.proven_strictly(plain))
        self.assertEqual(md2gdoc.refused_by_rule(plain, seen=frozenset({c})), "")  # but not one without its classes
        self.assertEqual(md2gdoc.refused_by_rule(c, seen=frozenset({a})), "like a shape seen refused or done otherwise")

    def test_only_measured_link_targets_are_sent(self):
        """A link put on by request only to a target of a form a request was measured putting on (`TARGET_FORMS`),
        each character of it one measured in its part: https and http hosts of any case, an IPv4 one, `localhost`, a
        port, a user part, a path, a query and a fragment of sub-delimiters, `:`, `@` and escapes, an `#anchor`, the
        targets with no scheme, mailto with addresses and headers (the record, G5, the J items, L1, L2); a character
        no part may hold, `|`, `^`, a broken escape, md2gdoc's reader escapes as the md's own link does
        (`%7C`, `%5E`, `%25`), a form measured; any other refused: ftp, tel, `C:/x`, `a:b`, an empty target, `//host`,
        `?q` alone, an IPv6 host, whose `[ ]` the reader keeps."""
        for target, sent in (("https://x.com/a", True), ("docs/setup.md", True), ("#sec", True), ("../x.md", True),
                             ("design.md", True), ("folder/", True), ("/x", True), ("x.md#part", True),
                             ("x.md?q=1", True), ("a%20b.md", True), ("https://x.com/a%20b?q=1#f", True),
                             ("http://example.com/a?b=1#c", True), ("mailto:a@example.com", True),
                             ("mailto:a@example.com?subject=Hi", True),
                             ("mailto:a@example.com?cc=b@example.com", True), ("https://example.com:8080/x", True),
                             ("https://medium.com/@user/post", True), ("http://localhost:8000/", True),
                             ("https://Example.COM/x", True), ("#my.anchor", True), ("docs/a,b.md", True),
                             ("https://[::1]/x", False), ("https://example.com/a|b", True),
                             ("https://example.com/a^b", True), ("https://example.com/a%zz", True),
                             ("", False), ("ftp://x.com/f", False), ("tel:+15551234", False), ("C:/x/y.md", False),
                             ("a:b", False), ("//host/x", False), ("?q=1", False)):
            before, after = self.PARA.format("Plain words here."), self.PARA.format(f"[Plain]({target}) words here.")
            with self.subTest(target=target):
                code, how, err, drive, _ = _synced(before, after)
                self.assertEqual((code, how == "refused"), (0, False) if sent else (3, True), err)
                self.assertEqual(bool(_links(drive.doc.get())), sent)

    def test_new_code_words_in_a_cell_keep_their_green(self):
        """A cell's smallest rewrite can leave new code words without the green, no request proven to give it there,
        and the write is then refused; where the green is owed, the cell is written whole (`_fill`), green and all.
        Under the strict rule docs/features.md at 9f1ce0722a, whole commit and single edit, is so written by its block,
        and refused with the smallest rewrite taken. Under PD-006's looser rule (rejected), chadkit/language.md at
        8527450621 and docs/features.md at 5aff49e4db likewise; language.md at bc6df1e047 is refused there for another
        request, two spaces put in a cell, which only G1's first syncs sent. Read from git history up to the replay's
        pin: skipped where the clone does not hold it (a shallow clone, or `main`'s squashed releases)."""
        import replay as R  # noqa: PLC0415
        if why := R.missing({"repo": str(ROOT), "file": "docs/features.md", "last": R.PIN, "outside": False}):
            self.skipTest(f"this repository's history up to {R.PIN[:10]}: {why}")
        keep = md2gdoc._cell_again

        def smallest(doc, p, words):  # `_cell_again` as it was: the smallest rewrite wherever its requests are proven
            reqs = md2gdoc._rewrite(p, words, False)
            return reqs if all(md2gdoc.proven(x) for x in md2gdoc.request_shapes(doc, reqs)) else keep(doc, p, words)
        for rule, file, commit, way in (("strict", "docs/features.md", "9f1ce0722a", "block rewrite"),
                                        ("looser", "chadkit/language.md", "bc6df1e047", "refused"),
                                        ("looser", "chadkit/language.md", "8527450621", "block rewrite"),
                                        ("looser", "docs/features.md", "5aff49e4db", "block rewrite")):
            src = {"repo": str(ROOT), "file": file, "last": R.PIN, "outside": False}
            pairs = R.versions(src, True)
            k = next(n for n, (h, _) in enumerate(pairs) if h.startswith(commit))
            with self.subTest(commit=commit, rule=rule), mock.patch.object(md2gdoc, "PROOF_RULE", rule):
                got = R.outcome(pairs[k - 1][1], pairs[k][1])
                self.assertEqual(got[0], way)
                if way == "refused":
                    self.assertEqual(got[1], "a request not proven there: insertText")
                else:  # and with the smallest rewrite taken though the green is then owed: refused
                    with mock.patch.object(md2gdoc, "_cell_again", smallest):
                        self.assertEqual(R.outcome(pairs[k - 1][1], pairs[k][1])[0], "refused")

    def test_what_no_request_writes_in_the_footer_refuses_the_footer_alone(self):
        """A footer created with the next write, whose block's rewrite raises Whole for what no request writes there
        (a link target `sendable_target` refuses, made here by a style request refused over the footer's words, since a
        footer holds no link): the Whole is the footer's Refusal, by the block's name and footer flag, so the footer
        is left as it is and said so and the body's change written, exit 0. As a refusal of "the gdoc", without the
        flag, the whole sync is refused."""
        keep = md2gdoc._style_requests

        def styles(start, chars):
            if "Footer" in "".join(c[0] for c in chars):
                raise md2gdoc.Whole("unproven", "a link to `x`, a kind of target no request was measured writing")
            return keep(start, chars)
        for flagged in (True, False):
            f = Folder()
            try:
                body = "Alpha para.\n\nBeta para.\n"
                drive = ModelDrive(D.Doc.parse(body, exact=False))
                f.put(body.replace("Beta", "Gamma"), body, drive.doc.export(), footer=True)
                label = md2gdoc._block_label
                with mock.patch.object(md2gdoc, "_style_requests", styles), mock.patch.object(
                        md2gdoc, "_block_label", label if flagged else lambda *a: ("the gdoc", False)):
                    code, out, err = f.run(drive, "sync")
            finally:
                f.close()
            got, footer = md2gdoc.split_footer(drive.doc.export(), "doc-1")
            if flagged:
                self.assertEqual(code, 0, err)
                self.assertIn("the gdoc's footer is left as it is", err)
                self.assertIn("Gamma para.", got)
                self.assertIsNone(footer)
            else:
                self.assertEqual(code, 3, err)

    def test_a_link_to_a_heading_by_its_id_is_not_written_over(self):
        """G5's gdoc after its link by `headingId`, which no md target names: an md edit of that paragraph would put
        the address `#alpha-heading-words` in its place; refused (`_inner_link_lost`). Without the guard it is
        written."""
        import pilot  # noqa: PLC0415
        m = D.live_items()["G5"]["measurements"]["G5 a relative link and an anchor link"]
        step = next(s for s, _, _ in pilot.states(m["runs"][0]) if s["step"] == "a link to the heading by its id")
        get = step["after"]["documents.get"]
        export = md2gdoc.anchors_dropped(step["after"]["export"]["text"], get)
        after = export.replace("of words here.\n\nPara after", "of more words here.\n\nPara after") + "\n"
        self.assertNotEqual(after, export + "\n")
        with self.assertRaises(md2gdoc.Whole) as caught:
            plan = md2gdoc.plan_b(get, export, export + "\n", after, {})
            md2gdoc.checked(get, plan)
        self.assertIn("a link to a heading or a bookmark", str(caught.exception))
        with mock.patch.object(md2gdoc, "_inner_link_lost", lambda doc, reqs: None):
            md2gdoc.checked(get, md2gdoc.plan_b(get, export, export + "\n", after, {}))

    def test_the_code_span_green_stays_with_the_code_font(self):
        """Words written after a code span take its green with its font (the insert's style); the font is taken off
        them, and the green with it (`_greens_mended`, G7's request); a code span written in a new row keeps its
        green, the row's reset never taking it (`_span_colors`); no run of the gdoc after is code without green or
        green without code. Before the build: README.md at 5aff49e4db put the green on `, ` and `and`."""
        cases = (("Para.\n\nAlpha `pull`, `sync` and more.\n\nEnd.\n",
                  "Para.\n\nAlpha `pull`, `push`, `sync` and more words.\n\nEnd.\n"),
                 ("Para.\n\n| a | b |\n| :---- | :---- |\n| `x.log` | y |\n\nEnd.\n",
                  "Para.\n\n| a | b |\n| :---- | :---- |\n| `x.log` | y |\n| `a.log`, `b.out` | z |\n\nEnd.\n"),
                 ("Para.\n\nAlpha `beta` gamma.\n\nEnd.\n", "Para.\n\nAlpha beta gamma words.\n\nEnd.\n"))
        for before, after in cases:
            with self.subTest(after=after):
                code, how, err, drive, _ = _synced(before, after)
                self.assertEqual(code, 0, err)
                self.assertEqual(_greens(drive.doc.get()), [])
        before, after = cases[0]  # under the looser rule, which writes it in place: without the mend, the check
        # refuses it in place and a block rewrite writes it; without the check too, it is written in place, green on
        # words that are not code (under the strict rule it is a block rewrite either way: `test_the_green_check`
        # holds the check alone)
        with looser(), mock.patch.object(md2gdoc, "_greens_mended", lambda doc, plan: None):
            self.assertEqual(_synced(before, after)[:2], (0, "block rewrite"))
            with mock.patch.object(md2gdoc, "_green_lost", lambda doc, reqs: None):
                code, how, err, drive, _ = _synced(before, after)
        self.assertEqual(code, 0, err)
        self.assertEqual({what for _, what in _greens(drive.doc.get())}, {"green"})

    def test_the_green_check(self):
        """`_formatting_lost`'s part for the green (`_green_lost`): an insert after a code span that leaves its words
        green, with the font taken off them, is a loss; so is the green taken off a code span that stays code."""
        doc = D.Doc.parse("Para.\n\nAlpha `beta` gamma.\n\nEnd.\n", exact=False)
        get = doc.get()
        at = get["body"]["content"][3]["startIndex"] + len("Alpha beta")
        put = [{"insertText": {"location": {"index": at}, "text": " new"}},
               {"updateTextStyle": {"range": {"startIndex": at, "endIndex": at + 4}, "textStyle": {},
                                    "fields": "weightedFontFamily"}}]
        self.assertIn("put on words that are not code", md2gdoc._green_lost(get, put))
        off = [{"updateTextStyle": {"range": {"startIndex": at - 4, "endIndex": at}, "textStyle": {},
                                    "fields": "foregroundColor"}}]
        self.assertIn("taken off a code span", md2gdoc._green_lost(get, off))
        self.assertIsNone(md2gdoc._green_lost(get, put + [{"updateTextStyle": {
            "range": {"startIndex": at, "endIndex": at + 4}, "textStyle": {}, "fields": "foregroundColor"}}]))
        plan = types.SimpleNamespace(passed=None)
        with self.assertRaises(md2gdoc.Whole):
            md2gdoc.formatting_kept(get, plan, put)

    def test_a_code_span_edged_by_a_backtick(self):
        """`` `` ` = _ `` `` put in by an md edit (README.md at cbe2833652): Google's export writes a span's fence
        against its words (CS-002 raw, ``` ``alpha`tick`` ```), which then reads otherwise, so the gdoc after the write
        would fail the closing check; refused before anything is written (`_edge_backtick`), exit 3. Without the guard
        it is written, then fails the check."""
        before = "Para one.\n\nMarks here.\n\nPara two.\n"
        after = before.replace("Marks here.", "Marks `` ` = _ `` here.")
        code, how, err, drive, text = _synced(before, after)
        self.assertEqual((code, how), exit_of("refused"), err)
        self.assertIn("backtick", err)
        self.assertEqual(drive.doc.export(), D.Doc.parse(before, exact=False).export())
        with mock.patch.object(md2gdoc, "_edge_backtick", lambda t: False):
            code, how, err, drive, text = _synced(before, after)
        self.assertEqual(code, 3, err)
        self.assertIn("does not read as the file", err)
        code, how, err, drive, text = _synced(before, before.replace("Para two.", "Para two words."))
        self.assertEqual((code, how), (0, "requests"), err)

    def test_new_boxes_beside_a_ticked_box(self):
        """Two items or more put in by one insert beside a ticked box: Google ticks every piece but the last after
        its start (G1 gdoc 1, H1 `Gnew`, `Hnew`) and every piece but the first at it (H1 `Inew`), states no request
        shape names. After it md2gdoc puts each in by an insert of its own (the fifth live run's K1, both runs), each
        then open; at its start, above a list's first, still refused. Written as one insert, which the model ticks as
        Google did, the write after a ticked box fails the closing check."""
        b, e = "Para before.\n\n", "\nPara after.\n"
        for before, after in ((b + "- [x] Gone\n- [ ] Gtwo\n" + e,
                               b + "- [x] Gone\n- [ ] Gnew one\n- [ ] Gnew two\n- [ ] Gtwo\n" + e),
                              (b + "- [ ] Hone\n- [x] Htwo\n" + e,
                               b + "- [ ] Hone\n- [x] Htwo\n- [ ] Hnew one\n- [ ] Hnew two\n" + e)):
            with self.subTest(after=after):
                code, how, err, drive, text = _synced(before, after)
                self.assertEqual((code, how), (0, "requests"), err)
                self.assertEqual(len([r for r in drive.batches[0] if "insertText" in r]), 2)
                self.assertEqual(holds(drive.doc.export()), holds(after))
        before = b + "- [x] Ione\n- [ ] Itwo\n" + e
        after = b + "- [ ] Inew one\n- [ ] Inew two\n- [x] Ione\n- [ ] Itwo\n" + e
        code, how, err, drive, text = _synced(before, after)
        self.assertEqual((code, how), exit_of("refused"), err)
        self.assertEqual(drive.doc.export(), D.Doc.parse(before, exact=False).export())
        code, how, err, _, _ = _synced(b + "- [x] Aone\n- [ ] Atwo\n" + e,
                                      b + "- [x] Aone\n- [ ] Anew\n- [ ] Atwo\n" + e)
        self.assertEqual((code, how), (0, "requests"), err)
        before = b + "- [x] Gone\n- [ ] Gtwo\n" + e
        after = b + "- [x] Gone\n- [ ] Gnew one\n- [ ] Gnew two\n- [ ] Gtwo\n" + e
        real = md2gdoc._new_units

        def unguarded(plan, k, e_, du, new, *rest, **kw):
            if e_ is not None and e_["kind"][:1] == ("item",) and e_["kind"][2] == "ticked":
                e_ = {**e_, "kind": e_["kind"][:2] + ("open",) + e_["kind"][3:]}
            return real(plan, k, e_, du, new, *rest, **kw)
        with mock.patch.object(md2gdoc, "_new_units", unguarded):
            code, how, err, _, _ = _synced(before, after)
        self.assertEqual(code, 3, err)
        self.assertIn("does not read as the file", err)

    def test_a_word_moved_and_another_cut_over_it(self):
        """The every-case fuzz of a person's formatting, trial 33536: `w1q`, a paragraph a person spaced above, moved to
        the md's end and `w8q …` moved up into its place. Written in place, the batch keeps `w1q`'s `w` and `1q` inside
        `w8q` and `w11q` and puts `w1q w13q` in at the end: the spacing stays with `w8q`'s words and leaves `w1q`.
        `_formatting_lost` holds `w1q`, which the gdoc holds once, to its paragraph's spacing where it moved: that
        batch is refused, and the build refuses the edit, nothing lost."""
        before = "w1q\n\n*w2q* w3q  \n[w4q](https://example.com/x) *w5q* w6q w7q\n\nw8q *the* w9q `w10q` **w11q**\n\n" \
            "* w12q\n"
        after = "w8q *the* w9q `w10q` **w11q**\n\n*w2q* w3q  \n[w4q](https://example.com/x) *w5q* w6q w7q\n\n" \
            "* w12q\n\nw1q w13q\n"
        doc = D.Doc.parse(before, exact=False)
        next(p for p in doc.paras() if p.text == "w1q\n").style["spaceAbove"] = {"magnitude": 24, "unit": "PT"}
        self.assertEqual(written_fields(before, doc.get(), doc.export(), after, md2gdoc), ("refused", set()))
        sent = [  # the batch the build planned before the check held a word moved alone (`w1q`, the gdoc's once)
            {"insertText": {"location": {"index": 58}, "text": "\nw1q w13q"}},
            {"updateParagraphStyle": {"range": {"startIndex": 59, "endIndex": 68}, "paragraphStyle": {
                "namedStyleType": "NORMAL_TEXT"}, "fields": "namedStyleType"}},
            {"deleteParagraphBullets": {"range": {"startIndex": 59, "endIndex": 68}}},
            {"deleteContentRange": {"range": {"startIndex": 31, "endIndex": 53}}},
            {"updateTextStyle": {"range": {"startIndex": 2, "endIndex": 4}, "textStyle": {"bold": True},
                                 "fields": "bold"}},
            {"insertText": {"location": {"index": 2}, "text": "8q the w9q w10q w1"}}]
        self.assertIn("'w1q'", md2gdoc._formatting_lost(doc.get(), sent))

    def test_a_copied_word_over_a_cell_a_person_formatted(self):
        """The every-case fuzz of a person's formatting, trial 21631: a cell a person kept with the next, its word `c`
        made `w1q`, the header cell's, which becomes `w1q w9q`: that paragraph moved into the cell, and written in place
        `w1q` takes the cell's `keepWithNext`, a person's field on words not typed over hers. `_formatting_lost` refuses
        that batch (`_moved_paragraph`); the build, which writes a header's words bold since, needs a request not
        proven there and refuses the edit."""
        before = "| w1q | `w2q` |\n| --- | --- |\n| c | d |\n\nw3q  \n`w4q` [w5q](https://example.com/x)\n\n" \
            "## w6q item w7q w8q\n"
        after = "| w1q w9q | `w2q` |\n| --- | --- |\n| w1q | d |\n\nw3q  \n`w4q` [w5q](https://example.com/x)\n"
        doc = D.Doc.parse(before, exact=False)
        next(p for p in doc.paras() if p.text == "c\n").style["keepWithNext"] = True
        self.assertEqual(written_fields(before, doc.get(), doc.export(), after, md2gdoc), ("refused", set()))
        sent = [  # the batch the build planned before a header row's words were written bold: the check refuses it
            {"deleteContentRange": {"range": {"startIndex": 35, "endIndex": 51}}},
            {"updateParagraphStyle": {"range": {"startIndex": 35, "endIndex": 36}, "paragraphStyle": {
                "namedStyleType": "NORMAL_TEXT"}, "fields": "namedStyleType"}},
            {"deleteContentRange": {"range": {"startIndex": 16, "endIndex": 17}}},
            {"insertText": {"location": {"index": 16}, "text": "w1q"}},
            {"insertText": {"location": {"index": 8}, "text": " w9q"}}]
        self.assertIn("another paragraph's words", md2gdoc._formatting_lost(doc.get(), sent))

    def test_a_header_row_edited_keeps_its_bold(self):
        """A table's first row, which Google holds bold whole: a word of it changed, plain or bold in the md, is
        written bold and no bold is taken off the others (the every-case fuzz of a person's formatting, seed 7, trial
        4142: since the fourth live run proved a style over a cell's whole text, the header's other words were
        unbolded, and `**the**` failed the closing check)."""
        before = "item\n\n| w1q | w2q |\n| --- | --- |\n| c | d |\n"
        for after in (before.replace("w2q", "the"), before.replace("w2q", "**the**")):
            with self.subTest(after=after):
                code, how, err, drive, _ = _synced(before, after)
                self.assertEqual((code, how), (0, "requests"), err)
                head = [p for p in drive.doc.paras() if p.text in ("w1q\n", "the\n")]
                self.assertTrue(all(D._style(ts).get("bold") for p in head for _, ts, o in p.atoms[:-1]))
                self.assertFalse([b for batch in drive.batches for b in batch if '"bold": false' in json.dumps(b)])
        # and words put at a header cell's end take its bold from the words before them, as Google gives it (R6), no
        # bold set on them, which no case proves there (docs/features.md at ade70cb74f, which a5918f3 wrote in place)
        before = "Para.\n\n| Change | Whole replace |\n| --- | --- |\n| a | b |\n"
        code, how, err, drive, _ = _synced(before, before.replace("replace |", "replace (rules 1) |"))
        self.assertEqual((code, how), (0, "requests"), err)
        self.assertEqual([list(b) for batch in drive.batches for b in batch], [["insertText"]])

    def test_two_paragraphs_left_side_by_side(self):
        """The every-case fuzz of a person's formatting, seed 7, trial 24593: a heading made a paragraph after a list
        item, the paragraph that stood right under the heading then right under it with no empty one between, which
        the export reads as one, so the closing check failed after the write. Refused in place (`_paragraphs_joined`),
        so its block is rewritten; without that, written in place and failing the check. Its requests are sent as
        proven here, since G1's first syncs no longer prove one of them, so that the guard alone decides."""
        before = "* w1q **w2q**\n* `w3q` w4q w5q w6q\n\n### w7q w8q `the`\n\n[w9q](https://example.com/x) `w10q` " \
            "**w11q** w12q w13q\n"
        after = "* w1q **w2q**\n\nw7q w8q `the`\n\n[w9q](https://example.com/x) `w10q` **w11q** w12q w13q\n"
        doc = D.Doc.parse(before, exact=False)
        with mock.patch.object(md2gdoc, "proven", lambda shape: True):
            self.assertEqual(written_fields(before, doc.get(), doc.export(), after, md2gdoc)[0], "block rewrite")
            with mock.patch.object(md2gdoc, "_paragraphs_joined", lambda doc, reqs: False):
                self.assertIn("rejected", written_fields(before, doc.get(), doc.export(), after, md2gdoc)[0])

    def test_a_word_moved_alone_out_of_a_formatted_paragraph(self):
        """The every-case fuzz of a person's formatting, seed 7, trial 29909: `w2q`, which the gdoc holds once, moved
        alone from an item a person gave a border into a cell: the border is its paragraph's, which stands, and the
        word leaves it; `_formatting_lost` holds a word held once to its paragraph's formatting: refused."""
        before = "w1q\n\n- the the w2q.\n\n| w3q | `w4q` |\n| --- | --- |\n| c | d |\n\n**w5q**\n"
        after = "w1q\n\n- the the .\n\n| w3q | `w4q` |\n| --- | --- |\n| w2q | d |\n\n**w5q**\n"
        doc = D.Doc.parse(before, exact=False)
        next(p for p in doc.paras() if p.text.startswith("the the")).style["borderBottom"] = {
            "color": {"color": {"rgbColor": {"red": 1}}}, "width": {"magnitude": 1, "unit": "PT"}, "dashStyle": "SOLID"}
        self.assertEqual(written_fields(before, doc.get(), doc.export(), after, md2gdoc), ("refused", set()))

    def test_a_formatted_word_moved_and_corrected(self):
        """The every-case fuzz of a person's formatting, seed 2027, trial 33514: `w1q`, underlined and once in the gdoc,
        deleted with its paragraph, and `w1x6q` put in a new item: a word moved and corrected, which two texts cannot
        tell from a delete and a new word. a5918f3 wrote it, the underline gone; `_formatting_lost` holds such a word,
        its paragraph gone and a new word much like it put in, to its formatting: that batch and the edit refused."""
        before = "w1q w2q w3q\n\n1. item\n2. **w4q** w5q `w6q` **w7q**\n3. w8q w9q **w10q** item\n"
        after = "1. item\n2. w1x6q the item\n3. **w4q** w5q `w6q` **w7q**\n4. w8q w9q **w10q** item\n"
        doc = D.Doc.parse(before, exact=False)
        p = next(doc.paras())
        p.atoms[:3] = [(u, D.style_key({**D._style(ts), "underline": True}), o) for u, ts, o in p.atoms[:3]]
        self.assertEqual(written_fields(before, doc.get(), doc.export(), after, md2gdoc), ("refused", set()))
        sent = [{"insertText": {"location": {"index": 18}, "text": "\nw1x6q the item"}},
                {"deleteContentRange": {"range": {"startIndex": 1, "endIndex": 14}}}]
        self.assertIn("'w1q'", md2gdoc._formatting_lost(doc.get(), sent))

    def test_a_cell_aligned_by_hand(self):
        """The every-case fuzz of a person's formatting since the fourth live run: a cell a person centred, its column
        else aligned as the md's, its word moved into a paragraph and another cell's word into it. Its centring is a
        person's (`_own_alignments`: a column Google's import aligns alike), held by `_formatting_lost`: refused, where
        without it the write moves the centring to the other word."""
        before = "# w1q\n\n`w2q` the w3q\n\n*w4q* w5q\n\n| w6q | w7q |\n| --- | --- |\n| c | d |\n"
        after = "# w1q\n\n`w2q` the w6q\n\n*w4q* w5q\n\n| c | w7q |\n| --- | --- |\n| w3q | d |\n"
        doc = D.Doc.parse(before, exact=False)
        next(p for p in doc.paras() if p.text.startswith("w6q")).style["alignment"] = "CENTER"
        self.assertEqual(written_fields(before, doc.get(), doc.export(), after, md2gdoc), ("refused", set()))
        with mock.patch.object(md2gdoc, "_own_alignments", lambda paras: None):
            how, lost = written_fields(before, doc.get(), doc.export(), after, md2gdoc)
        self.assertEqual((how, {x[:2] for x in lost}), ("requests", {("paragraph", "alignment")}))

    def test_a_new_row_s_look(self):
        """A row put last under a row whose first cell opens bold, italic, struck or in code font, its last word
        plain (G4, H2, both runs): the new cell's words take the look of that cell's first character from Google, and
        md2gdoc takes off what the md does not give them (`_row_takes`, `_fill`), the gdoc then the md's, the code
        span's green with the font. Without `_row_takes`, reading the look off the cell's newline, plain, the new
        words keep the style and the write fails the closing check."""
        for row in ("| **bold** x | y |", "| *it* x | y |", "| `code` x | y |", "| ~~s~~ x | y |"):
            before = "Para.\n\n| a | b |\n| :---- | :---- |\n" + row + "\n\nEnd.\n"
            after = before.replace(row + "\n", row + "\n| plain | words |\n")
            with self.subTest(row=row):
                code, how, err, drive, text = _synced(before, after)
                self.assertEqual((code, how), (0, "requests"), err)
                self.assertEqual(holds(drive.doc.export()), holds(after))
                self.assertEqual(_greens(drive.doc.get()), [])
                with mock.patch.object(md2gdoc, "_row_takes", lambda p: md2gdoc._styles_of(p["newline"])):
                    code, how, err, drive, text = _synced(before, after)
                self.assertEqual(code, 3, err)
                self.assertIn("does not read as the file", err)


def _ticks(export: str) -> list[tuple[bool, str]]:
    """Each box of an export: whether it is ticked, and its words."""
    return [(m.group(1) == "x", m.group(2).rstrip()) for m in re.finditer(r"(?m)^[-*] \[([ x])\] (.*)$", export)]


class TaskListsStepFour(unittest.TestCase):
    """PT-066, the plan of 2026-12-15, step 4: the writes of a task list the fifth live run (stage 8, K1 to K4, both
    runs) measured as the model gives them, through `sync` on the model of a gdoc: each written in place, every request
    of a shape SHAPES holds, a second sync quiet, and no box's tick moves."""

    B, E = "Para before.\n\n", "\nPara after.\n"
    LIST = "- [x] Tone ticked\n- [ ] Ttwo open\n- [x] Tthree ticked\n- [x] Tfour ticked\n- [ ] Tfive open\n"

    def sync_twice(self, before: str, after: str) -> tuple:
        f = Folder(md2gdoc)
        self.addCleanup(f.close)
        doc = D.Doc.parse(before, exact=False)
        drive = ModelDrive(doc)
        f.put(after, before, doc.export())
        ways = []
        for _ in range(2):
            calls = len(drive.calls)
            code, out, err = f.run(drive, "sync")
            ways.append((code, block_way(way(drive, calls, code), out, err), err))
        return ways, drive

    def written(self, before: str, after: str, ticks: list[tuple[bool, str]]) -> ModelDrive:
        """`after` written in place by requests or with the tool's literal tick, a second sync quiet, the gdoc's
        boxes `ticks`, every request of a shape SHAPES holds."""
        before, after = self.B + before + self.E, self.B + after + self.E
        ways, drive = self.sync_twice(before, after)
        self.assertEqual(ways[0][0], 0, ways[0][2])
        self.assertIn(ways[0][1], ("requests", "literal"), ways)
        self.assertEqual(ways[1][:2], (0, "nothing written"), ways)
        self.assertEqual(holds(drive.doc.export()), holds(after))
        self.assertEqual(_ticks(drive.doc.export()), ticks)
        self.assertEqual([x for x in md2gdoc.request_shapes(D.Doc.parse(before, exact=False).get(), drive.batches[0])
                          if x not in md2gdoc.SHAPES], [])
        return drive

    def test_tasks_added_after_a_ticked_one(self):
        """Two or more tasks put in right after a ticked one: one insert each, a newline and its words at the ticked
        box's end, the last first, so each is the open item one newline makes (H1); 2, 3 and 8 tasks, between two
        ticked boxes, at the list's end, some ticked in the md (an open box and the literal `[x] `), words with code,
        a link and bold, and another edit elsewhere in the same sync."""
        new = [f"Tnew{n} words" for n in range(1, 9)]
        rows = self.LIST.splitlines(keepends=True)

        def boxes(lines):
            return [(m.group(1) == "x", m.group(2)) for line in lines for m in [re.match(r"- \[([ x])\] (.*)", line)]]
        for name, at, adds in (("two after the first", 1, new[:2]), ("three between two ticked", 3, new[:3]),
                               ("eight between two ticked", 3, new), ("two at the list's end", 4, new[:2])):
            with self.subTest(name):
                base = rows[:4] if at == 4 else rows  # the list's last a ticked one
                after = base[:at] + [f"- [ ] {w}\n" for w in adds] + base[at:]
                drive = self.written("".join(base), "".join(after), boxes(after))
                batch = drive.batches[0]
                inserts = [r["insertText"] for r in batch if "insertText" in r]
                self.assertEqual([i["text"] for i in inserts], [f"\n{w}" for w in reversed(adds)])
                self.assertEqual(len({i["location"]["index"] for i in inserts}), 1)
        after = rows[:3] + ["- [x] Tnew1 ticked\n", "- [ ] Tnew2 open\n", "- [x] Tnew3 ticked\n"] + rows[3:]
        self.written(self.LIST, "".join(after), boxes(rows[:3]) + [(False, "\\[x\\] Tnew1 ticked"),
                                                                     (False, "Tnew2 open"),
                                                                     (False, "\\[x\\] Tnew3 ticked")] +
                     boxes(rows[3:]))
        styled = ["- [ ] Tnew1 `code` words\n", "- [ ] Tnew2 [a link](https://example.com/x) words\n",
                  "- [ ] Tnew3 **bold** words\n"]
        after = "".join(rows[:1] + styled + rows[1:]).replace("Tfive open", "Tfive open again")
        self.written(self.LIST, after, [(True, "Tone ticked"), (False, "Tnew1 `code` words"),
                                        (False, "Tnew2 [a link](https://example.com/x) words"),
                                        (False, "Tnew3 **bold** words")] + boxes(rows[1:4]) +
                     [(False, "Tfive open again")])

    def test_tasks_added_after_an_open_one_are_one_insert(self):
        """Where it worked before, after an open task, or one task after a ticked one, what is sent is the same:
        one insert."""
        rows = self.LIST.splitlines(keepends=True)
        for at, adds in ((2, ["- [ ] Tnew1 a\n", "- [ ] Tnew2 b\n"]), (1, ["- [ ] Tnew1 a\n"])):
            before, after = self.B + self.LIST + self.E, self.B + "".join(rows[:at] + adds + rows[at:]) + self.E
            ways, drive = self.sync_twice(before, after)
            with self.subTest(at=at):
                self.assertEqual(ways[0][:2], (0, "requests"), ways)
                self.assertEqual(len([r for r in drive.batches[0] if "insertText" in r]), 1)

    def test_tasks_deleted_inside_a_list(self):
        """One or more tasks deleted between two others of one list with a ticked box: written by the delete of
        each, the ticks on either side kept; also open above and ticked below, and the reverse."""
        rows = self.LIST.splitlines(keepends=True)
        for name, gone in (("an open one between two ticked", (1,)), ("a ticked one, ticked above, open below", (3,)),
                           ("two between ticked ones", (1, 2)), ("three", (1, 2, 3))):
            with self.subTest(name):
                after = [r for n, r in enumerate(rows) if n not in gone]
                self.written(self.LIST, "".join(after), [(m.group(1) == "x", m.group(2)) for line in after
                                                         for m in [re.match(r"- \[([ x])\] (.*)", line)]])

    def test_a_task_moved_inside_a_list(self):
        """A task moved inside a list with a ticked box, neither from nor to its top: its delete and its insert, the
        ones above; an open task moved down past two, after a ticked one. An open task and a ticked one swapped, which
        the matcher reads as the ticked one moved, is read as the open one moved (`_ticks_kept`), the real tick kept,
        down and up; without it the ticked one is written again, its tick the literal `[x] ` (pilot rows 6 and 10)."""
        rows = self.LIST.splitlines(keepends=True)

        def boxes(lines):
            return [(m.group(1) == "x", m.group(2)) for line in lines for m in [re.match(r"- \[([ x])\] (.*)", line)]]
        for order in ((0, 2, 3, 1, 4), (0, 2, 1, 3, 4), (0, 1, 2, 4, 3), (0, 1, 4, 2, 3)):
            with self.subTest(order=order):
                after = [rows[n] for n in order]
                self.written(self.LIST, "".join(after), boxes(after))
        after = [rows[n] for n in (0, 2, 1, 3, 4)]
        with mock.patch.object(md2gdoc, "_ticks_kept", lambda *a: None):
            self.written(self.LIST, "".join(after), [(True, "Tone ticked"), (False, "\\[x\\] Tthree ticked"),
                                                     (False, "Ttwo open"), (True, "Tfour ticked"),
                                                     (False, "Tfive open")])

    def test_the_guard_of_a_delete_inside_a_list_keeps_what_it_kept(self):
        """The delete inside a list is let through only inside one list of bullets or boxes at the first level: an item
        deleted between two lists of other kinds, a numbered item, a nested one and an item with a nested one after it
        are written as before the build, by the block rewrite or refused, never in place; and without
        `_inside_one_list` a ticked list's middle task deleted is refused again."""
        for name, before, after, how in (
                ("numbered", "1. Alpha\n2. Beta\n3. Gamma\n", "1. Alpha\n2. Gamma\n", "block rewrite"),
                ("nested beside it", "- [ ] Alpha\n- [x] Beta\n  - [ ] Beta child\n- [ ] Gamma\n",
                 "- [ ] Alpha\n  - [ ] Beta child\n- [ ] Gamma\n", "refused"),
                ("nested above it", "- [ ] Alpha\n  - [x] Alpha child\n- [ ] Beta\n- [ ] Gamma\n",
                 "- [ ] Alpha\n  - [x] Alpha child\n- [ ] Gamma\n", "refused"),
                ("a box between bullets", "- Alpha\n- [x] Beta\n- Gamma\n", "- Alpha\n- Gamma\n", "block rewrite")):
            with self.subTest(name):
                ways, _ = self.sync_twice(self.B + before + self.E, self.B + after + self.E)
                self.assertEqual(ways[0][:2], exit_of(how), ways)
        rows = self.LIST.splitlines(keepends=True)
        with mock.patch.object(md2gdoc, "_inside_one_list", lambda *a: False):
            ways, _ = self.sync_twice(self.B + self.LIST + self.E, self.B + "".join(rows[:1] + rows[2:]) + self.E)
        self.assertEqual(ways[0][:2], exit_of("refused"), ways)

    def test_an_untick_between_two_boxes(self):
        """A really ticked box made `[ ]` or `[-]` between two others, ticked or open: R6's pair, its bullet taken off
        and made again over its text (C5, E1 TL-001 F24, K3, both runs); the item stays a box in its place, its
        neighbours keep their ticks, and only what Google gives a bullet made by a request changes (BULLET_OWN)."""
        rows = self.LIST.splitlines(keepends=True)
        for n in (2, 3):
            for mark, said in ((" ", ""), ("-", "\\[-\\] ")):
                with self.subTest(item=n, mark=mark):
                    after = rows[:n] + [rows[n].replace("[x]", f"[{mark}]")] + rows[n + 1:]
                    want = [(m.group(1) == "x", m.group(2)) for line in rows
                            for m in [re.match(r"- \[([ x])\] (.*)", line)]]
                    want[n] = (False, said + want[n][1])
                    drive = self.written(self.LIST, "".join(after), want)
                    self.assertEqual(md2gdoc.request_shapes(D.Doc.parse(self.B + self.LIST + self.E,
                                                                        exact=False).get(), drive.batches[0])[-2:],
                                     [("deleteParagraphBullets", "", "box", "text", "box", "box", ""),
                                      ("createParagraphBullets", "BULLET_CHECKBOX", "para", "text", "box", "box", "")])
                    b = self.B + self.LIST + self.E
                    self.assertEqual({x[:2] for x in fields_lost(D.Doc.parse(b, exact=False).get(),
                                                                  drive.doc.get())} - BULLET_OWN, set())


class FooterLabel(unittest.TestCase):
    """PT-059, step 1: the footer's label is the heading `## Read-only Footer - DO NOT EDIT BELOW`, the paragraph
    `Read-only Footer For Sync` before it, which is still read and is written as the heading at the md's next write
    for an edit, on each side; each side keeps the level of its own heading label, a heading a person made in the
    gdoc too."""

    LINK = "https://docs.google.com/document/d/doc-1/edit"
    FOOT = [md2gdoc.FOOTER_MARK + "2026-01-01 10:00am UTC", "`notes/case.md`", LINK]
    PARA = "Alpha para.\n\nBeta para.\n"

    def setUp(self):
        here = mock.patch.object(md2gdoc, "repo_path", lambda md: "notes/case.md")  # the footer's path as written
        here.start()
        self.addCleanup(here.stop)

    def footed(self, body: str, level: int = 0, foot=None) -> str:
        return md2gdoc.with_footer(body, md2gdoc.Footer(foot or self.FOOT, level))

    def folder(self, md_text: str, local: str, doc: D.Doc) -> tuple[Folder, ModelDrive]:
        f = Folder()
        self.addCleanup(f.close)
        drive = ModelDrive(doc)
        f.put(md_text, local, doc.export(), footer=True)
        return f, drive

    def test_the_label_s_levels(self):
        """The new words a heading of level 1 to 5 are the footer, in the md's form and in the export's, bold and its
        hyphen escaped, and the level is read; level 6 is not, with this gdoc's own address under it too (the footer's
        rule, round 4); the new words alone as a paragraph are, LABEL_PLAIN. The old words as a paragraph are, level
        0, and as a heading are body text where the gdoc's id is not known (FT-564). `with_footer` writes level 2 for
        a plain list, the level a `Footer` holds, and the old paragraph for level 0."""
        body = "Some words.\n"
        items = "".join(f"* {x}\n" for x in self.FOOT)
        for level in range(1, 7):
            for label in (md2gdoc.FOOTER_LABEL, "**Read-only Footer \\- DO NOT EDIT BELOW**"):
                text = body + "\n" + "#" * level + " " + label + "\n\n" + items
                for own in (None, "doc-1"):
                    got, footer = md2gdoc.split_footer(text, own)
                    with self.subTest(level=level, label=label, own=own):
                        if level <= 5:
                            self.assertEqual((got, footer, footer.level), (body, self.FOOT, level))
                        else:  # a heading of level 6 is no label, with this gdoc's own address under it or not
                            self.assertEqual((got, footer), (text, None))
        for label, level in ((md2gdoc.FOOTER_LABEL, md2gdoc.LABEL_PLAIN), (md2gdoc.FOOTER_LABEL_OLD, 0),
                             ("## " + md2gdoc.FOOTER_LABEL_OLD, None)):
            footer = md2gdoc.split_footer(body + "\n" + label + "\n\n" + items)[1]
            self.assertEqual(None if footer is None else footer.level, level, label)
        self.assertEqual(md2gdoc.with_footer(body, self.FOOT), body + "\n## " + md2gdoc.FOOTER_LABEL + "\n\n" + items)
        self.assertEqual(self.footed(body, 4), body + "\n#### " + md2gdoc.FOOTER_LABEL + "\n\n" + items)
        self.assertEqual(self.footed(body), body + "\n" + md2gdoc.FOOTER_LABEL_OLD + "\n\n" + items)
        for level in (0, 1, 2, 5):
            self.assertTrue(md2gdoc._ends_in_footer(md2gdoc.units(self.footed(body, level))[0]), level)
        self.assertFalse(md2gdoc._ends_in_footer(md2gdoc.units(
            body + "\n###### " + md2gdoc.FOOTER_LABEL + "\n\n" + items)[0]))

    def test_both_sides_get_the_heading_at_their_next_write_for_an_edit(self):
        """An md and a gdoc with the old label, and a body edit in the md: the gdoc written by requests alone, in one
        batch with its label made the heading; the md written with the heading; one footer on each side, and the next
        sync quiet. A pull of no edit leaves the md as it is, its old label too; a sync with nothing changed writes
        nothing, the gdoc's old label kept. Both sides with the old label and an edit in the gdoc: the md written,
        the heading in it; the gdoc, not written, keeps its old label until an md edit writes it."""
        before = self.footed(self.PARA)
        f, drive = self.folder(before, before, D.Doc.parse(before, exact=False))
        for argv in (("pull",), ("sync",)):
            raw = f.md.read_bytes()
            code, out, err = f.run(drive, *argv)
            self.assertEqual((code, f.md.read_bytes(), [c for c in drive.calls if c in WRITES]), (0, raw, []), err)
        f.md.write_text(before.replace("Beta para.", "Beta para edited."), encoding="utf-8", newline="\n")
        code, out, err = f.run(drive, "sync")
        self.assertEqual(code, 0, err)
        self.assertEqual([c for c in drive.calls if c in WRITES], ["batch_update"])
        text, export = f.md.read_text(encoding="utf-8"), drive.doc.export()
        self.assertIn("Beta para edited.", export)
        self.assertEqual(md2gdoc.split_footer(text, "doc-1")[1].level, 2)
        self.assertIn("\n\n## " + md2gdoc.FOOTER_LABEL + "\n\n* " + md2gdoc.FOOTER_MARK, text)
        self.assertEqual(md2gdoc.split_footer(export, "doc-1")[1].level, 2)
        for side in (text, export):
            self.assertEqual((side.count(md2gdoc.FOOTER_MARK), side.count("Read-only Footer")), (1, 1))
        self.assertIn("in sync", f.run(drive, "sync")[1])
        f, drive = self.folder(before, before, D.Doc.parse(before, exact=False))
        drive.doc.apply([{"insertText": {"location": {"index": 1}, "text": "New "}}])
        n = len(drive.calls)
        code, out, err = f.run(drive, "sync")
        self.assertEqual((code, [c for c in drive.calls[n:] if c in WRITES]), (0, []), err)
        text, export = f.md.read_text(encoding="utf-8"), drive.doc.export()
        self.assertTrue(text.startswith("New Alpha"), text)
        self.assertEqual((md2gdoc.split_footer(text, "doc-1")[1].level,
                          md2gdoc.split_footer(export, "doc-1")[1].level), (2, 0))
        self.assertIn("in sync", f.run(drive, "sync")[1])
        f.md.write_text(text.replace("Beta para.", "Beta para edited."), encoding="utf-8", newline="\n")
        self.assertEqual(f.run(drive, "sync")[0], 0)
        self.assertEqual(md2gdoc.split_footer(drive.doc.export(), "doc-1")[1].level, 2)
        self.assertIn("in sync", f.run(drive, "sync")[1])

    def test_a_pull_reads_the_heading_label_as_the_export_gives_it(self):
        """A gdoc whose label is a heading, as Google's import of the md gives it (no empty paragraph between it and
        its list, FT-564), and an edit in it: the pull writes the md with one footer, its label at the md's own
        level, and the next sync is quiet."""
        md_text = self.footed(self.PARA, 3)
        doc = D.Doc.parse(self.footed(self.PARA, 2), exact=False)
        self.assertIn("## **Read-only Footer \\- DO NOT EDIT BELOW**\n", doc.export())
        doc.apply([{"insertText": {"location": {"index": 1}, "text": "New "}}])
        f, drive = self.folder(md_text, md_text, D.Doc.parse(self.footed(self.PARA, 2), exact=False))
        drive.doc = doc
        code, out, err = f.run(drive, "pull")
        self.assertEqual(code, 0, err)
        text = f.md.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("New Alpha para."), text)
        self.assertEqual((text.count(md2gdoc.FOOTER_MARK), md2gdoc.split_footer(text, "doc-1")[1].level), (1, 3))
        self.assertIn("\n### " + md2gdoc.FOOTER_LABEL + "\n", text)
        code, out, err = f.run(drive, "sync")
        self.assertEqual(code, 0, err)
        self.assertIn("in sync", out)

    def test_each_side_keeps_its_own_level(self):
        """A level 3 in the md and a level 2 in the gdoc, the heading a person made there, both stay over two syncs,
        each writing a change, the md's and then the gdoc's; the sync after each is quiet, a level that differs being
        no change."""
        md_text = self.footed(self.PARA, 3)
        f, drive = self.folder(md_text.replace("Beta para.", "Beta para changed."), md_text,
                               D.Doc.parse(self.footed(self.PARA, 2), exact=False))
        code, out, err = f.run(drive, "sync")
        self.assertEqual(code, 0, err)
        self.assertEqual([c for c in drive.calls if c in WRITES], ["batch_update"])
        self.assertIn("Beta para changed.", drive.doc.export())
        self.assertIn("\n## **Read-only Footer \\- DO NOT EDIT BELOW**\n", drive.doc.export())
        self.assertIn("\n### " + md2gdoc.FOOTER_LABEL + "\n", f.md.read_text(encoding="utf-8"))
        self.assertIn("in sync", f.run(drive, "sync")[1])
        drive.doc.apply([{"insertText": {"location": {"index": 1}, "text": "New "}}])
        code, out, err = f.run(drive, "sync")
        self.assertEqual(code, 0, err)
        text = f.md.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("New Alpha para.") and "\n### " + md2gdoc.FOOTER_LABEL + "\n" in text, text)
        self.assertIn("\n## **Read-only Footer \\- DO NOT EDIT BELOW**\n", drive.doc.export())
        self.assertIn("in sync", f.run(drive, "sync")[1])

    def test_a_word_typed_after_the_heading_leaves_one_footer(self):
        """Gate finding 3 of 2026-12-22, through the commands: ` QQFOOT` typed after the heading label in the md, then
        `sync`; in a gdoc whose label is the heading, then `sync`, and then `pull`; each side ends with one footer, the
        body as it was, and the next sync is quiet, as D80 and F80 run for the old label."""
        head = "## " + md2gdoc.FOOTER_LABEL
        md_text = self.footed(self.PARA, 2)
        for side in ("md", "gdoc"):
            for command in (("sync",) if side == "md" else ("sync", "pull")):
                with self.subTest(side=side, command=command):
                    gdoc_text = self.footed(self.PARA, 2 if side == "gdoc" else 0)
                    doc = D.Doc.parse(gdoc_text, exact=False)
                    if side == "gdoc":
                        at = next(a + len(p.text) - 1 for a, p, _, _ in doc.located()[0]
                                  if p.text.startswith(md2gdoc.FOOTER_LABEL))
                        doc.apply([{"insertText": {"location": {"index": at}, "text": " QQFOOT"}}])
                    f, drive = self.folder(md_text.replace(head, head + " QQFOOT") if side == "md" else md_text,
                                           md_text, D.Doc.parse(gdoc_text, exact=False))
                    drive.doc = doc
                    code, out, err = f.run(drive, command)
                    self.assertEqual(code, 0, err)
                    text, export = f.md.read_text(encoding="utf-8"), drive.doc.export()
                    for got in (text, export):
                        self.assertEqual(got.count(md2gdoc.FOOTER_MARK), 1, got)
                        self.assertEqual(md2gdoc.split_footer(got, "doc-1")[0], self.PARA)
                    self.assertNotIn("QQFOOT", md2gdoc.split_footer(text, "doc-1")[0])
                    self.assertIn("in sync", f.run(drive, "sync")[1])

    def test_a_line_typed_between_the_label_and_its_first_item(self):
        """The plan review of 2026-12-25, finding 7: a line typed between the label and its first item, in the md
        under the heading, or in the gdoc under its old label, is body, as a line typed under the footer is: one footer
        on each side, the line kept above the md's footer, and the next sync quiet. Then three paragraphs added at the
        md's end, one sync each: the gdoc puts each where its body ends, under the typed line, and still reads its
        footer, however many lines then stand between the label and its first item; each sync after quiet."""
        for side in ("md", "gdoc"):
            with self.subTest(side=side):
                md_text, gdoc_text = self.footed(self.PARA, 2), self.footed(self.PARA)
                label = ("## " if side == "md" else "") + (md2gdoc.FOOTER_LABEL if side == "md" else
                                                           md2gdoc.FOOTER_LABEL_OLD)
                typed = (md_text if side == "md" else gdoc_text).replace(label + "\n", label + "\n\nTyped between.\n")
                self.assertEqual(md2gdoc.split_footer(typed, "doc-1"),
                                 (self.PARA + "\nTyped between.\n", self.FOOT))
                f, drive = self.folder(typed if side == "md" else md_text, md_text,
                                       D.Doc.parse(gdoc_text, exact=False))
                if side == "gdoc":
                    drive.doc = D.Doc.parse(typed, exact=False)
                code, out, err = f.run(drive, "sync")
                self.assertEqual(code, 0, err)
                text, export = f.md.read_text(encoding="utf-8"), drive.doc.export()
                for got in (text, export):
                    self.assertEqual(got.count(md2gdoc.FOOTER_MARK), 1, got)
                    self.assertEqual(md2gdoc.split_footer(got, "doc-1")[0], self.PARA + "\nTyped between.\n", got)
                self.assertTrue(text.startswith(self.PARA + "\nTyped between.\n\n## "), text)
                self.assertIn("in sync", f.run(drive, "sync")[1])
                body = self.PARA + "\nTyped between.\n"
                for k in range(3):
                    md_body, footer = md2gdoc.split_footer(f.md.read_text(encoding="utf-8"), "doc-1")
                    body = md_body + f"\nNew para {('one', 'two', 'three')[k]}.\n"
                    f.md.write_text(md2gdoc.with_footer(body, footer), encoding="utf-8", newline="\n")
                    code, out, err = f.run(drive, "sync")
                    self.assertEqual((code, err), (0, ""), k)
                    export = drive.doc.export()
                    self.assertEqual(export.count(md2gdoc.FOOTER_MARK), 1, export)
                    self.assertEqual(md2gdoc.split_footer(export, "doc-1")[0], body, export)
                    self.assertIn("in sync", f.run(drive, "sync")[1])


OWN_LINK = "https://docs.google.com/document/d/doc-1/edit"
OTHER_LINK = "https://docs.google.com/document/d/other-doc/edit"


def _tok(n: int) -> str:
    """A word of letters alone, so no export escapes it: Zab, Zac, ..."""
    out = ""
    for _ in range(3):
        n, r = divmod(n, 26)
        out += "abcdefghijklmnopqrstuvwxyz"[r]
    return "Z" + out


def footer_text(r: random.Random, n: int, own: bool = True) -> tuple[str, str, bool]:
    """A footer for the generator: its text, its kind, and whether it is whole, the tool's as written. Its label the
    old paragraph, a heading of level 1 to 5, or the new words alone; mutated or not: the label deleted, reworded or
    duplicated, the items reordered or one deleted, a line typed between label and items, lines appended after."""
    level = r.choice([0, 0, 1, 2, 2, 3, 4, 5, md2gdoc.LABEL_PLAIN])
    link = OWN_LINK if own else OTHER_LINK
    items = [md2gdoc.FOOTER_MARK + "2026-01-01 10:00am UTC", "`notes/case.md`", link]
    text = md2gdoc.with_footer("", md2gdoc.Footer(items, level))
    label = text.split("\n", 1)[0]
    how = r.choice(["whole"] * 6 + ["deleted", "reworded", "duplicated", "reordered", "item deleted", "between",
                                    "appended", "after the link", "before the link", "code between"])
    if how == "deleted":
        text = text.replace(label + "\n\n", "")
    elif how == "reworded":
        text = text.replace(label, "## Read-only footer, do not edit", 1)
    elif how == "duplicated":
        text = label + "\n\n" + text
    elif how == "reordered":
        lines = text.rstrip("\n").split("\n")
        lines[-3:] = [lines[-2], lines[-3], lines[-1]]
        text = "\n".join(lines) + "\n"
    elif how == "item deleted":
        lines = text.rstrip("\n").split("\n")
        del lines[-1 - r.randrange(3)]
        text = "\n".join(lines) + "\n"
    elif how == "between":
        text = text.replace(label + "\n", label + f"\n\n{_tok(n)} typed between.\n", 1)
    elif how == "after the link":
        text = text.rstrip("\n") + f" {_tok(n)} typed after the link\n"
    elif how == "before the link":
        text = text.replace("* " + link, f"* {_tok(n)} typed before {link}", 1)
    elif how == "code between":
        text = text.replace(label + "\n", label + f"\n\n```\n{_tok(n)} code between\n```\n", 1)
    elif how == "appended":
        text += f"- [ ] {_tok(n)} appended about {r.choice([md2gdoc.FOOTER_LABEL, md2gdoc.FOOTER_LABEL_OLD])}\n"
    return text, f"{level} {how}", how == "whole"


def footer_case(r: random.Random) -> dict:
    """One text of random pieces, with the facts the property test holds it to."""
    pieces, kinds, n = [], [], r.randrange(10 ** 6)
    tokens = []
    for _ in range(r.randrange(0, 7)):
        n += 1
        t = _tok(n)
        piece = r.choice([
            f"Para {t} words.",
            f"- [ ] {t} the paragraph {md2gdoc.FOOTER_LABEL_OLD} quoted",
            f"- [x] {t} the heading {md2gdoc.FOOTER_LABEL} quoted",
            f"- [ ] {t} both {md2gdoc.FOOTER_LABEL_OLD} and {md2gdoc.FOOTER_LABEL}",
            f"## {t} {md2gdoc.FOOTER_LABEL}",
            f"```\n{t} code\n## {md2gdoc.FOOTER_LABEL}\n```",
            f"```\n{t} code\n{md2gdoc.FOOTER_LABEL_OLD}\n```",
            f"> {t} quoted {md2gdoc.FOOTER_LABEL_OLD}",
            f"> ## {t} {md2gdoc.FOOTER_LABEL}",
            f"MENTION {t} {md2gdoc.FOOTER_LABEL} in passing.",
            f"## {md2gdoc.FOOTER_LABEL} {t} typed after",
            f"{md2gdoc.FOOTER_LABEL_OLD} {t} typed after"])
        pieces.append(piece)
        kinds.append("body")
        tokens.append(t)
    unclosed = r.random() < 0.08
    if unclosed:
        n += 1
        pieces.append(f"```\n{_tok(n)} open code")
        kinds.append("open")
        tokens.append(_tok(n))
    footers = r.choice([0, 1, 1, 1, 2])
    whole_last = False
    for k in range(footers):
        n += 1
        own = r.random() < 0.85
        text, kind, whole = footer_text(r, n, own)
        pieces.append(text.rstrip("\n"))
        kinds.append(("footer", kind, whole, own))
        whole_last = whole and own and k == footers - 1
        if footers == 2 and k == 0 and r.random() < 0.5:
            n += 1
            pieces.append(f"Para {_tok(n)} between footers.")
            kinds.append("body")
            tokens.append(_tok(n))
    text = "".join(p + "\n" * r.choice([1, 2, 2, 3]) for p in pieces)
    if r.random() < 0.1:
        text = text.rstrip("\n")
    return {"text": text, "kinds": kinds, "tokens": tokens, "whole_last": whole_last,
            "whole_last_any": bool(footers) and kinds[-1][2] if footers else False, "unclosed": unclosed}


def _base_md2gdoc():
    """md2gdoc as on `dev_tasks` before PT-059 (7ff7b53), from git, for the old label's answers; None where git or
    that commit is not there (a shallow clone)."""
    import importlib.util
    import subprocess
    try:
        source = subprocess.run(["git", "show", "7ff7b53:md2gdoc.py"], cwd=ROOT, capture_output=True, text=True,
                                check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    folder = tempfile.mkdtemp()
    path = Path(folder) / "md2gdoc_base.py"
    path.write_text(source, encoding="utf-8", newline="\n")
    spec = importlib.util.spec_from_file_location("md2gdoc_base", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FooterRule(unittest.TestCase):
    """The QA gate's round 3 (PT-059): `_footer_at` and `split_footer` held to the footer's rule over generated texts,
    seeded, deterministic: (a) no exception; (b) nothing dropped, the body's lines and the claimed label and items
    the input's lines in order; (c) no label in a quote, none in code but with its items right under it and the
    gdoc's id; (d) the claimed items the footer's three, its link; (e) one whole footer at the end found; (f) texts of
    old-label footers alone, none mutated, read as release 0.2.0 reads them. Then a few hundred through `sync` and
    `pull` on the model, on each side: no traceback, and every line of the body kept on both sides or nothing
    written."""

    N = 3000
    COMMANDS = 150

    def setUp(self):
        here = mock.patch.object(md2gdoc, "repo_path", lambda md: "notes/case.md")
        here.start()
        self.addCleanup(here.stop)

    def check(self, case: dict, own: str | None, base=None) -> str | None:
        text = case["text"]
        lines = text.rstrip("\n").split("\n")
        at = md2gdoc._footer_at(lines, own)
        body, footer = md2gdoc.split_footer(text, own)
        if at is None:
            self.assertIsNone(footer)
            self.assertEqual(body, text)
            if case["whole_last"] and own and (case["kinds"][-1][1].split()[0] in ("0", "1", "2", "3", "4", "5", "-1")):
                return "a whole footer at the end, this gdoc's, not found"
            return None
        start, end, texts = at
        items = [i for i in range(start + 1, end) if lines[i].strip()][-3:]
        code = md2gdoc._code_lines(lines)
        if len(items) != 3 or [lines[i].split(" ", 1)[1].rstrip() for i in items] != texts:
            return f"the items claimed are not three lines: {items}"
        if md2gdoc._QUOTE_START.match(lines[start]):
            return "a label in a quote"
        right_under = items == [i for i in range(start + 1, len(lines)) if lines[i].strip()][:3]
        first = (texts[2].split() or [""])[0].replace("\\", "")  # the link that opens the third item
        mine = bool(own) and "/d/" + own in first  # else the rule without the id
        if not mine and not (md2gdoc._label_alone(lines[start]) and right_under and
                             code.isdisjoint([start, *items])):
            return "a footer without this gdoc's link that the rule without the id does not take"
        if start in code and not right_under:
            return "a label in code with lines between it and its items"
        if not right_under and (not md2gdoc._label_alone(lines[start]) or not code.isdisjoint(range(start, end))):
            return "lines between a label that may hold none"
        if not texts[0].startswith(md2gdoc.FOOTER_MARK.rstrip()) or "http" not in first:
            return f"items that are not the footer's: {texts}"
        # every word of the claimed lines accounted for: the label's words, and words after them only on a line the
        # label's words open (D80, F80); the items' texts, the third opened by the link, words after it the only ones
        # the next write drops
        label = lines[start]
        if not md2gdoc._label_alone(label) and not md2gdoc._label_opens(label):
            return f"a label line whose label's words do not open it: {label!r}"
        for i, t in zip(items, texts):
            if not lines[i].rstrip().endswith(t) or lines[i].split(None, 1)[0] not in ("*", "-", "+"):
                return f"an item's words not all its text: {lines[i]!r}"
        kept = [lines[i] for i, x in enumerate(lines) if x.strip() and i not in (start, *items)]
        if [x for x in body.rstrip("\n").split("\n") if x.strip()] != kept:
            return "a line of the body dropped or moved"
        if base is not None:
            old = base.split_footer(text, own)
            if (old[0], old[1]) != (body, list(footer)):
                return f"other than release 0.2.0: {old[1]} {list(footer)}"
        return None

    def test_the_rule_over_generated_texts(self):
        r = random.Random(59)
        base = _base_md2gdoc()
        bad, counts = [], collections.Counter()
        for _ in range(self.N):
            case = footer_case(r)
            old_only = all(k == "body" or k[0] == "footer" and k[1] == "0 whole" for k in case["kinds"])
            for own in (None, "doc-1"):
                try:
                    said = self.check(case, own, base if old_only else None)
                except Exception as e:  # noqa: BLE001 - (a): any exception is a fault of the rule
                    said = f"{type(e).__name__}: {e}"
                counts[own, said is None] += 1
                if said:
                    bad.append(f"{said}: own={own} {case['text']!r}")
        self.assertEqual(sorted(collections.Counter(b.split(": own=")[0][:70] for b in bad).items())[:8], [], bad[:3])
        self.assertEqual(sum(counts.values()), 2 * self.N)
        if base is None:
            self.skipTest("(f) not run: 7ff7b53 is not in this clone")

    def test_reviewer_inputs(self):
        """The round 3 inputs: no exception, no footer where none is, and the code block's label line kept."""
        for text in ("Intro.\n\n- [ ] T1 about Read-only Footer For Sync\n",
                     "Intro.\n\nThe label is Read-only Footer - DO NOT EDIT BELOW.\n",
                     "Read-only Footer For Sync QQ\n"):
            for own in (None, "doc-1"):
                self.assertEqual(md2gdoc.split_footer(text, own), (text, None))
        foot = md2gdoc.with_footer("", md2gdoc.Footer([md2gdoc.FOOTER_MARK + "2026", "`x.md`", OWN_LINK], 2))
        appended = "Body.\n\n" + foot + "- [ ] T202 about Read-only Footer - DO NOT EDIT BELOW\n"
        body, footer = md2gdoc.split_footer(appended, "doc-1")
        self.assertEqual((body, footer is not None),
                         ("Body.\n\n- [ ] T202 about Read-only Footer - DO NOT EDIT BELOW\n", True))
        f = Folder()  # and through `sync`: the line a tool appended after the footer goes above it, both sides
        self.addCleanup(f.close)
        lines = md2gdoc.footer_now(f.md, OWN_LINK)
        start = md2gdoc.with_footer("Body.\n", lines)
        doc = D.Doc.parse(md2gdoc.with_footer("Body.\n", md2gdoc.Footer(lines, 0)), exact=False)
        doc.apply(md2gdoc.label_plan("doc-1", doc.export(), doc.get(), 2).requests())  # as `init` leaves it
        drive = ModelDrive(doc)
        f.put(start + "- [ ] T202 about Read-only Footer - DO NOT EDIT BELOW\n", start, drive.doc.export(), footer=True)
        code, out, err = f.run(drive, "sync")
        self.assertEqual(code, 0, err)
        for side in (f.md.read_text(encoding="utf-8"), drive.doc.export()):
            self.assertIn("T202 about", side)
            self.assertEqual(side.count(md2gdoc.FOOTER_MARK), 1)
        items = foot.split("\n", 2)[2]
        for kept in ("## Zofa Read-only Footer - DO NOT EDIT BELOW", "MENTION Zab in passing. Read-only Footer \\- DO "
                     "NOT EDIT BELOW", "QQFOOT " + md2gdoc.FOOTER_LABEL_OLD):  # words before the label's: body
            text = "Para.\n\n" + kept + "\n\n" + items
            self.assertEqual(md2gdoc.split_footer(text, "doc-1"), (text, None), kept)
        f = Folder()  # Google's import joined a paragraph in front of a plain label: the line stays body on both
        self.addCleanup(f.close)  # sides, the gdoc's footer is left as it is, said, and none is stacked on it
        md = "Para one.\n\nMENTION Zab in passing.\n" + md2gdoc.with_footer(
            "", md2gdoc.Footer(md2gdoc.footer_now(f.md, OWN_LINK), md2gdoc.LABEL_PLAIN))
        doc = D.Doc.parse(md, exact=False)
        self.assertIn("in passing. Read-only Footer", doc.export())
        drive = ModelDrive(doc)
        f.put(md.replace("Para one.", "Para two."), md, doc.export(), footer=True)
        for n in range(2):
            code, out, err = f.run(drive, "sync")
            self.assertEqual(code, 0, err)
            for side in (f.md.read_text(encoding="utf-8"), drive.doc.export()):
                self.assertIn("MENTION Zab in passing.", side)
                self.assertEqual(side.count(md2gdoc.FOOTER_MARK), 1, side)
        fenced = "Para.\n\n```\nC106 code\n## Read-only Footer - DO NOT EDIT BELOW\n```\n\n" + \
            foot.replace("## Read-only Footer - DO NOT EDIT BELOW\n\n", "")
        self.assertEqual(md2gdoc.split_footer(fenced, "doc-1"), (fenced, None))

    def test_generated_texts_through_sync_and_pull(self):
        r = random.Random(590)
        ran, bad = collections.Counter(), []
        for _ in range(self.COMMANDS):
            case = footer_case(r)
            if not case["text"].strip():
                continue
            for side in ("md", "gdoc"):
                for command in ("sync", "pull"):
                    f = Folder()
                    self.addCleanup(f.close)
                    foot = md2gdoc.footer_now(f.md, OWN_LINK)
                    base_text = md2gdoc.with_footer("Base para.\n", foot)
                    doc = D.Doc.parse(case["text"] if side == "gdoc" else base_text, exact=False)
                    if doc is None:
                        ran["no model"] += 1
                        continue
                    drive = ModelDrive(doc)
                    f.put(case["text"] if side == "md" else base_text, base_text,
                          D.Doc.parse(base_text, exact=False).export(), footer=True)
                    before = (f.md.read_bytes(), drive.doc.export())
                    try:
                        code, out, err = f.run(drive, command)
                    except Exception as e:  # noqa: BLE001 - a traceback is the fault
                        bad.append(f"{side} {command}: {type(e).__name__}: {e} {case['text']!r}")
                        continue
                    ran[side, command, code] += 1
                    after = (f.md.read_bytes(), drive.doc.export())
                    if after == before:
                        continue
                    md, export = f.md.read_text(encoding="utf-8"), re.sub(r"[\\*]", "", drive.doc.export())
                    lost = [t for t in case["tokens"] if t not in md or t not in export]
                    if lost and code == 0:
                        # D80 and F80, the rule's one exception to keeping every line: words typed after the label's
                        # words on the label's own line, its three items right under it, go when the footer is next
                        # written, as release 0.2.0 drops them
                        read = before[0].decode("utf-8") if side == "md" else before[1]
                        lines = read.rstrip("\n").split("\n")
                        at = md2gdoc._footer_at(lines, "doc-1")
                        if at is not None and md2gdoc._label_opens(lines[at[0]]) and \
                                all(t in lines[at[0]][md2gdoc._FOOTER_OPENS.match(lines[at[0]]).end():] for t in lost):
                            ran["words after the label's words, D80"] += 1
                            continue
                        third = lines[at[1] - 1] if at is not None else ""
                        if at is not None and all(t in third.split(None, 2)[2:3][0] if third.split(None, 2)[2:]
                                                  else False for t in lost):
                            ran["words after the link on the third item"] += 1
                            continue
                        bad.append(f"{side} {command} exit {code}: lost {lost}: {case['text']!r}")
        self.assertEqual(bad[:5], [])
        self.assertGreater(sum(v for k, v in ran.items() if k != "no model"), self.COMMANDS)


class FooterNeverTakesTheBody(unittest.TestCase):
    """The QA gate's round 2 (PT-059): whatever is done to the footer's label line, on either side, deleted, reworded,
    duplicated, moved to the top or left a paragraph, with lines of the body above it that mention either label's
    words, through `sync` and through `pull`, twice: no line of the body is ever dropped from the md or the gdoc.
    Where the footer cannot be read, the run refuses or leaves the footer alone; lines that only mention a label's
    words are never taken for the label (`_label_alone`)."""

    LINK = "https://docs.google.com/document/d/doc-1/edit"
    LINES = ("# Notes Heading", "Para Alef words.", "- [x] PTOLD the paragraph Read-only Footer For Sync, then items",
             "- [ ] PTNEW the label becomes the heading Read-only Footer - DO NOT EDIT BELOW, level two",
             "Para Bet words.", "MENTIONED Read-only Footer - DO NOT EDIT BELOW in a paragraph", "Para Gimel words.")
    LABEL = "## " + md2gdoc.FOOTER_LABEL
    OPS = {"deleted": lambda t, l: t.replace(l + "\n\n", ""),
           "reworded": lambda t, l: t.replace(l, "## Read-only footer, do not edit"),
           "duplicated": lambda t, l: t.replace(l + "\n", l + "\n\n" + l + "\n"),
           "moved to the top": lambda t, l: l + "\n\n" + t.replace(l + "\n\n", ""),
           "left a paragraph": lambda t, l: t.replace(l, md2gdoc.FOOTER_LABEL)}

    def setUp(self):
        here = mock.patch.object(md2gdoc, "repo_path", lambda md: "notes/case.md")
        here.start()
        self.addCleanup(here.stop)

    @staticmethod
    def words(line: str) -> str:
        return re.sub(r"[^A-Za-z ]", "", line).split()[1] if line.startswith("- [") else \
            re.sub(r"[^A-Za-z ]", "", line).split()[0]

    def test_no_line_of_the_body_is_dropped(self):
        body = "\n\n".join(self.LINES[:2]) + "\n\n" + "\n".join(self.LINES[2:4]) + "\n\n" + \
            "\n\n".join(self.LINES[4:]) + "\n"
        tokens = [self.words(x) for x in self.LINES]
        ran = collections.Counter()
        for side in ("md", "gdoc"):
            for name, op in self.OPS.items():
                for command in ("sync", "pull"):
                    with self.subTest(side=side, op=name, command=command):
                        f = Folder()
                        self.addCleanup(f.close)
                        foot = md2gdoc.footer_now(f.md, self.LINK)
                        whole = md2gdoc.with_footer(body, md2gdoc.Footer(foot, 2))
                        changed = op(whole, self.LABEL)
                        self.assertNotEqual(changed, whole)
                        doc = D.Doc.parse(changed if side == "gdoc" else whole, exact=False)
                        drive = ModelDrive(doc)
                        f.put(changed if side == "md" else whole, whole,
                              D.Doc.parse(whole, exact=False).export(), footer=True)
                        for n in range(2):
                            code, out, err = f.run(drive, command)
                            self.assertIn(code, (0, 2, 3), err)
                            ran[code] += 1
                            md, export = f.md.read_text(encoding="utf-8"), drive.doc.export()
                            for token in tokens:
                                self.assertIn(token, md, f"run {n + 1}: {err}")
                                self.assertIn(token, re.sub(r"[\\*]", "", export), f"run {n + 1}: {err}")
        self.assertEqual(sum(ran.values()), 2 * 2 * len(self.OPS) * 2)

    def test_words_typed_after_the_link_keep_the_file_syncing(self):
        """The QA gate's round 4: words typed after the footer's link, at the gdoc's end where the cursor lands, or at
        the md's: the line stays the footer's third item, its link opening it, and the words go at the footer's next
        write (docs/limits.md); then a task ticked and a line a tool appends after the footer, every sync exit 0, one
        footer on each side, the sync after quiet. On a body as chadkit/tasks.md holds it: task lists under headings,
        lines that quote both labels."""
        body = "# Tasks\n\n## Open\n\n" + "".join(f"- [ ] PT-{100 + n} task {n}\n" for n in range(12)) + \
            "- [ ] PT-059 the label becomes the heading Read-only Footer - DO NOT EDIT BELOW\n\n## Done\n\n" + \
            "- [x] PT-047 the paragraph Read-only Footer For Sync, then items\n" + \
            "".join(f"- [x] PT-{200 + n} done {n}\n" for n in range(6))
        for side in ("gdoc", "md"):
            with self.subTest(side=side):
                f = Folder()
                self.addCleanup(f.close)
                whole = md2gdoc.with_footer(body, md2gdoc.Footer(md2gdoc.footer_now(f.md, self.LINK), 0))
                doc = D.Doc.parse(whole, exact=False)
                doc.apply(md2gdoc.label_plan("doc-1", doc.export(), doc.get(), 2).requests())  # as `init` leaves it
                drive = ModelDrive(doc)
                md = md2gdoc.with_footer(body, md2gdoc.split_footer(whole, "doc-1")[1])
                md = md.replace(md2gdoc.FOOTER_LABEL_OLD + "\n\n*", "## " + md2gdoc.FOOTER_LABEL + "\n\n*")
                f.put(md, md, drive.doc.export(), footer=True)
                if side == "gdoc":
                    end = drive.doc.get()["body"]["content"][-1]["endIndex"] - 1
                    drive.doc.apply([{"insertText": {"location": {"index": end}, "text": " typed words"}}])
                else:
                    f.md.write_text(md.rstrip("\n") + " typed words\n", encoding="utf-8", newline="\n")
                for step in ("typed", "ticked", "appended"):
                    if step == "ticked":
                        text = f.md.read_text(encoding="utf-8").replace("- [ ] PT-059", "- [x] PT-059", 1)
                        f.md.write_text(text, encoding="utf-8", newline="\n")
                    if step == "appended":
                        f.md.write_text(f.md.read_text(encoding="utf-8") + "- [ ] PT-094 appended after\n",
                                        encoding="utf-8", newline="\n")
                    code, out, err = f.run(drive, "sync")
                    self.assertEqual(code, 0, f"{step}: {err}")
                    for got in (f.md.read_text(encoding="utf-8"), drive.doc.export()):
                        self.assertEqual(got.count(md2gdoc.FOOTER_MARK), 1, f"{step}: {got[-400:]}")
                        self.assertIn("PT-059 the label", got)
                    self.assertIn("in sync", f.run(drive, "sync")[1], step)
                for got in (f.md.read_text(encoding="utf-8"), drive.doc.export()):
                    self.assertNotIn("typed words", got)  # dropped at the footer's next write
                    self.assertIn("PT-094 appended after", got)
                self.assertIn("- [x] PT-059", f.md.read_text(encoding="utf-8"))  # the gdoc's tick its literal form

    def test_a_label_left_a_paragraph_is_read_without_the_gdoc_s_id(self):
        """`init` reads an md's footer without the gdoc's id: its label the new words alone as a paragraph is read
        (LABEL_PLAIN), so `init` writes no second footer; the words beside other words are not."""
        items = "".join(f"* {x}\n" for x in md2gdoc.footer_now(Path("x.md"), self.LINK))
        self.assertTrue(md2gdoc._label_opens("##### " + md2gdoc.FOOTER_LABEL + " QQFOOT"))
        self.assertFalse(md2gdoc._label_opens("###### " + md2gdoc.FOOTER_LABEL + " QQFOOT"))  # levels 1 to 5 alone
        for label, read in ((md2gdoc.FOOTER_LABEL, True), ("Note: " + md2gdoc.FOOTER_LABEL, False)):
            body, footer = md2gdoc.split_footer("Alpha para.\n\n" + label + "\n\n" + items)
            self.assertEqual((footer is not None, getattr(footer, "level", None)),
                             (read, md2gdoc.LABEL_PLAIN if read else None), label)


# PT-059, step 2: the shapes a write beside the gdoc's heading label sends that SHAPES does not hold, on the model;
# the live run's stage 9 proves them (tests/roundtrip/live.py, `STAGE_9`), and until it has, `proven` refuses them
HEADING_LABEL_SHAPES = frozenset({
    ("insertText", "\nw\n", "empty", "start", "edge", "edge", ""),  # a paragraph right above the heading label, at
    # the empty paragraph there: after a table, a quote, a rule, or a heading a sync wrote under a paragraph
    ("insertText", "w\n\n", "heading", "start", "edge", "plain", ""),  # a paragraph right above the heading label
    # with no empty one there, at the label's start: after a heading of the import or one a sync wrote right under a
    # heading (N1a's), or first in the gdoc. Neither insert names the label after it: once in SHAPES, both read as
    # proven at any empty paragraph's or heading's start, though `_label_next`'s recipe alone sends them
    ("updateParagraphStyle", "normal", "heading", "paras", "heading", "heading", ""),  # it made a paragraph again,
    ("updateParagraphStyle", "normal", "heading", "paras", "edge", "heading", ""),  # after a heading, first
    ("insertTable", "", "empty", "text", "para", "heading", ""),  # a table right above the label after a paragraph
})


class FooterHeading(unittest.TestCase):
    """PT-059: the heading label in the gdoc, `GDOC_LEVEL` 2, the default since the live run's stage 9. The old label
    made the heading in the batch of the gdoc's next write for an edit, and by `init` and `--replace` after their
    whole replace, which sends the old label; every write at the body's end that release 0.2.0 makes before the old
    label made before the heading, by the recipes of `_new_before` and `_new_table` where it stands right above it,
    each shape of HEADING_LABEL_SHAPES in SHAPES since that run. Where a label's change is not proven, the gdoc's
    label is kept and the rest written (the safety net, `_planned`)."""

    LINK = "https://docs.google.com/document/d/doc-1/edit"
    LAST = {"para": "Omega para.", "item": "- Omega item", "box": "- [ ] Omega task", "ticked": "- [x] Omega done",
            "numbered": "1. Omega first", "heading": "## Omega heading",
            "table": "| a | b |\n| --- | --- |\n| c | d |", "quote": "> Omega quote.", "code": "```\nomega = 1\n```",
            "rule": "---"}
    NEW = {"para": "Delta new words.", "item": "- Delta item", "box": "- [ ] Delta task", "numbered": "1. Delta first",
           "heading": "## Delta heading", "table": "| x | y |\n| --- | --- |\n| z | w |", "quote": "> Delta quote.",
           "code": "```\ndelta = 1\n```"}
    # probe 1 of the work file: what release 0.2.0 writes at the body's end before the old label, the 21 with TYPED
    WRITTEN = {"para": ("para", "item", "box", "heading", "table", "quote", "code"), "item": ("para", "item"),
               "box": ("para", "box"), "ticked": ("para", "box"), "numbered": ("numbered",),
               "heading": ("para", "heading"), "table": ("para",), "quote": ("para",), "code": ("para",),
               "rule": ("para",)}
    LISTS = ("item", "box", "ticked", "numbered")
    TYPED = "- [ ] T-003 typed under the footer\n"  # a task line a tool appended, as chadkit/tasks.md holds

    def setUp(self):
        here = mock.patch.object(md2gdoc, "repo_path", lambda md: "notes/case.md")  # the footer's path as written
        here.start()
        self.addCleanup(here.stop)

    def test_the_run_s_shapes_are_proven(self):
        """Stage 9's shapes, each sent and applied in both runs of a measurement as the model gave it, are in SHAPES
        (tests/roundtrip/live/item-N1a.json, item-N1c.json, item-N2.json), and the gdoc's label is the heading by
        default."""
        self.assertEqual(md2gdoc.GDOC_LEVEL, 2)
        self.assertLessEqual(HEADING_LABEL_SHAPES, md2gdoc.SHAPES)

    def added(self, lk: str, nk: str) -> str:
        same = lk in self.LISTS and nk in self.LISTS and (lk == nk or {lk, nk} <= {"box", "ticked"})
        return self.NEW[nk] + "\n" if same else "\n" + self.NEW[nk] + "\n"

    def converted(self, body: str, foot: list[str]) -> D.Doc:
        """The gdoc of `body` as 0.2.0 leaves it, the old label imported, then made the heading by `label_plan`."""
        doc = D.Doc.parse(md2gdoc.with_footer(body, md2gdoc.Footer(foot, 0)), exact=False)
        plan = md2gdoc.label_plan("doc-1", doc.export(), doc.get(), 2)
        if plan is not None:
            doc.apply(plan.requests())
        return doc

    def sync(self, f: Folder, drive, *argv) -> tuple:
        n = len(drive.calls)
        code, out, err = f.run(drive, "sync", *argv)
        return code, way(drive, n, code), out, err

    def check_written(self, f: Folder, drive, code, how, err, what, level: int = 2):
        """Exit 0, the gdoc as the md, one footer on each side, the gdoc's label at `level`, the heading but where it
        stays the old label (`_code_last`), the next sync quiet."""
        self.assertEqual(code, 0, f"{what}: {err}")
        text, export = f.md.read_text(encoding="utf-8"), drive.doc.export()
        body = md2gdoc.split_footer(text, "doc-1")[0]
        self.assertEqual(holds(md2gdoc.as_blocks(md2gdoc.split_footer(export, "doc-1")[0], body)), holds(body), what)
        for side in (text, export):
            self.assertEqual(side.count(md2gdoc.FOOTER_MARK), 1, what)
        self.assertEqual(md2gdoc.split_footer(text, "doc-1")[1].level, 2, what)
        self.assertEqual(md2gdoc.split_footer(export, "doc-1")[1].level, level, what)
        self.assertIn("in sync", f.run(drive, "sync")[1], what)

    def test_the_writes_at_the_body_s_end(self):
        """The 21 of probe 1, the task line typed under the footer among them, each on a gdoc whose old label was made
        the heading, then a paragraph added under the new block by a second sync where 0.2.0 writes one: each
        written, the gdoc as the md, its label the heading (after a code block the old label until the write after),
        the sync after it quiet: 40 syncs."""
        written = 0
        for lk, last in self.LAST.items():
            body = "Alpha para.\n\n" + last + "\n"
            for nk in self.WRITTEN[lk] + (("typed",) if lk == "ticked" else ()):
                what = f"{lk} then {nk}"
                with self.subTest(what):
                    f = Folder()
                    self.addCleanup(f.close)
                    foot = md2gdoc.footer_now(f.md, self.LINK)
                    doc = self.converted(body, foot)
                    drive = ModelDrive(doc)
                    start = md2gdoc.with_footer(body, foot)
                    md_text = start + self.TYPED if nk == "typed" else \
                        md2gdoc.with_footer(body + self.added(lk, nk), foot)
                    f.put(md_text, start, doc.export(), footer=True)
                    code, how, out, err = self.sync(f, drive)
                    # after a code block the old label stays, then is made the heading by the write after it
                    self.check_written(f, drive, code, how, err, what, 0 if lk == "code" else 2)
                    written += 1
                    if nk in ("numbered", "typed"):  # 0.2.0 writes no paragraph after a numbered item
                        continue
                    text = f.md.read_text(encoding="utf-8")
                    new, footer = md2gdoc.split_footer(text, "doc-1")
                    f.md.write_text(md2gdoc.with_footer(new + "\nENDLINE here.\n", footer), encoding="utf-8",
                                    newline="\n")
                    code, how, out, err = self.sync(f, drive)
                    self.check_written(f, drive, code, how, err, what + ", then a paragraph under it")
                    written += 1
        self.assertEqual(written, 40)

    def test_the_conversion_after_each_last_block(self):
        """The old label made the heading in the batch of a word changed above it, and in that of the time line
        alone, after each kind of last block and under no body, every shape proven; but after a code block, where the
        heading would stop a later delete of the block (`_code_last`), the old label kept, the rest written as before
        PT-059. The gdoc then reads its footer, its time the new one."""
        foot = [md2gdoc.FOOTER_MARK + "2026-01-01 10:00am UTC", "`notes/case.md`", self.LINK]
        new = [md2gdoc.FOOTER_MARK + "2026-01-02 11:00am UTC", *foot[1:]]
        for lk, last in (*self.LAST.items(), ("nothing", "")):
            body = "Alpha para.\n\n" + last + "\n" if last else ""
            for edit in ("a word", "the time"):
                what = f"after {lk}, {edit}"
                after = body.replace("Alpha", "Alpha changed") if edit == "a word" else body
                if edit == "a word" and not body:
                    continue
                with self.subTest(what):
                    doc = D.Doc.parse(md2gdoc.with_footer(body, md2gdoc.Footer(foot, 0)), exact=False)
                    get, export = doc.get(), doc.export()
                    f = Folder()
                    self.addCleanup(f.close)
                    f.put(body, body, export)
                    state = f.state()
                    plan, kept = md2gdoc._planned(types.SimpleNamespace(), state, export, get, body, after,
                                                  md2gdoc.split_footer(export, "doc-1")[1],
                                                  md2gdoc.Footer(new, 2))
                    self.assertEqual(kept, "", what)
                    shapes = md2gdoc.request_shapes(get, plan.requests())
                    self.assertTrue(all(md2gdoc.proven(x) for x in shapes), (what, shapes))
                    doc.apply(plan.requests())
                    got, footer = md2gdoc.split_footer(doc.export(), "doc-1")
                    self.assertEqual((holds(got), [x.replace("\\", "") for x in footer]), (holds(after), new), what)
                    self.assertEqual(footer.level, 0 if lk == "code" else 2, what)

    def test_the_time_line_on_the_item_right_under_the_heading(self):
        """Gate step 0's gap: the time line's change on the first item right under the heading label, in the layout
        Google's import of the heading gives (no empty paragraph between), and in the one the conversion leaves: its
        shapes proven, the gdoc's footer then the new one."""
        foot = [md2gdoc.FOOTER_MARK + "2026-01-01 10:00am UTC", "`notes/case.md`", self.LINK]
        new = [md2gdoc.FOOTER_MARK + "2026-01-02 11:00am UTC", *foot[1:]]
        body = "Alpha para.\n\nBeta para.\n"
        for layout in ("import", "converted"):
            with self.subTest(layout):
                doc = D.Doc.parse(md2gdoc.with_footer(body, md2gdoc.Footer(foot, 2)), exact=False) \
                    if layout == "import" else self.converted(body, foot)
                get, export = doc.get(), doc.export()
                after = body.replace("Beta", "Gamma")
                plan = md2gdoc.plan_b(get, export, md2gdoc._Apart(body, md2gdoc.Footer(foot, 2)),
                                      md2gdoc._Apart(after, md2gdoc.Footer(new, 2)), {})
                md2gdoc.checked(get, plan)
                shapes = md2gdoc.request_shapes(get, plan.requests())
                self.assertTrue(all(md2gdoc.proven(x) for x in shapes), shapes)
                doc.apply(plan.requests())
                got, footer = md2gdoc.split_footer(doc.export(), "doc-1")
                self.assertEqual((got, [x.replace("\\", "") for x in footer]), (after, new))

    def test_init_and_replace_send_the_old_label_and_make_it_the_heading(self):
        """Every whole replace sends the old label (`sent_label`), the heading's import being laid out otherwise
        (CB-351); `init` and `sync --replace` then make it the heading by `label_plan`'s proven requests, one batch,
        the gdoc read again, its state the read after; after a code block, where that is not proven, the old label
        stays. The md holds the heading; the next sync is quiet."""
        code_body = "Alpha para.\n\n```\ncode line\n```\n"
        for body in (code_body, "Alpha.\n\n```\nopen\n", "Alpha para.\n\nBeta para.\n", "Alpha para.\n\n- one\n",
                     "> A quote.\n", "P.\n\n| a | b |\n| --- | --- |\n| c | d |\n", ""):
            with self.subTest(body=body):
                foot = [md2gdoc.FOOTER_MARK + "2026-01-01 10:00am UTC", "`notes/case.md`", self.LINK]
                for footer in (foot, md2gdoc.Footer(foot, 3), md2gdoc.Footer(foot, 0)):
                    sent = md2gdoc.to_send(body, footer)
                    self.assertEqual(sent.count(md2gdoc.FOOTER_LABEL_OLD + "\n"), 1, body)
                    self.assertNotIn(md2gdoc.FOOTER_LABEL, sent)
                    self.assertEqual(md2gdoc.split_footer(sent, "doc-1")[1], foot)
                    self.assertEqual(md2gdoc.closed_text(md2gdoc.with_footer(body, footer), "doc-1"), sent)
                f = Folder()
                self.addCleanup(f.close)
                f.md.write_text(body, encoding="utf-8", newline="\n")
                drive = ImportingDrive(D.Doc.parse("x\n", exact=False))
                code, out, err = f.run(drive, "init")
                self.assertEqual(code, 0, err)
                heading = body.strip() and body != code_body and not body.endswith("open\n")
                self.assertEqual([c for c in drive.calls if c in WRITES], ["create", "update"] + ["batch_update"] *
                                 bool(heading) if body.strip() else ["create", "update", "batch_update"])
                export, text = drive.doc.export(), f.md.read_text(encoding="utf-8")
                self.assertEqual(md2gdoc.split_footer(export, "doc-1")[1].level,
                                 2 if heading or not body.strip() else 0)
                self.assertEqual(md2gdoc.split_footer(text, "doc-1")[1].level, 2)
                self.assertEqual(f.state()["snapshot"], md2gdoc.split_footer(export, "doc-1")[0])  # the read after
                self.assertIn("in sync", f.run(drive, "sync")[1])
                if not body.strip():
                    continue
                n = len(drive.calls)
                f.md.write_text(md2gdoc.with_footer(md2gdoc.split_footer(text, "doc-1")[0] + "\nZeta para.\n",
                                                    md2gdoc.split_footer(text, "doc-1")[1]), encoding="utf-8",
                                newline="\n")
                code, out, err = f.run(drive, "sync", "--replace")
                self.assertEqual(code, 0, err)
                self.assertEqual([c for c in drive.calls[n:] if c in WRITES][:1], ["update"])
                self.assertEqual(md2gdoc.split_footer(drive.doc.export(), "doc-1")[1].level,  # under a paragraph,
                                 0 if body.endswith("open\n") else 2)  # but in the block still open
                self.assertIn("in sync", f.run(drive, "sync")[1])

    def test_every_writing_command_leaves_the_heading_on_both_sides(self):
        """Gate finding 2 of 2026-12-22, on the default settings, no patch of the label: `init`, then an edit written
        by `sync`, by `push`, a gdoc edit by `pull`, an edit by `auto --run`, and `sync --replace`; after each, the md
        and the gdoc each end with one footer whose label is the heading of level 2, and the next sync is quiet."""
        f = Folder()
        self.addCleanup(f.close)
        f.md.write_text("Alpha para.\n\nBeta para.\n", encoding="utf-8", newline="\n")
        drive = ImportingDrive(D.Doc.parse("x\n", exact=False))

        def both(what):
            for side in (f.md.read_text(encoding="utf-8"), drive.doc.export()):
                footer = md2gdoc.split_footer(side, "doc-1")[1]
                self.assertEqual((side.count(md2gdoc.FOOTER_MARK), getattr(footer, "level", None)), (1, 2), what)
            self.assertIn("in sync", f.run(drive, "sync")[1], what)

        def edit(old, new):
            f.md.write_text(f.md.read_text(encoding="utf-8").replace(old, new), encoding="utf-8", newline="\n")
        self.assertEqual(f.run(drive, "init")[0], 0)
        both("init")
        for argv, old, new in ((("sync",), "Beta", "Gamma"), (("push",), "Gamma", "Delta")):
            edit(old, new)
            self.assertEqual(f.run(drive, *argv)[0], 0, argv)
            both(argv[0])
        at = next(a for a, p, _, _ in drive.doc.located()[0] if p.text.startswith("Alpha"))
        drive.doc.apply([{"insertText": {"location": {"index": at}, "text": "New "}}])
        self.assertEqual(f.run(drive, "pull")[0], 0)
        self.assertTrue(f.md.read_text(encoding="utf-8").startswith("New Alpha"))
        both("pull")
        edit("Delta", "Epsilon")
        out, err = io.StringIO(), io.StringIO()
        cfg = tempfile.TemporaryDirectory()  # `auto --run` logs its run in the profile's folder: a folder of its own
        self.addCleanup(cfg.cleanup)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": cfg.name}):
            code = md2gdoc.main(["auto", str(f.md), "--run"], drive=lambda account, scope, login=True: drive)
        self.assertEqual(code, 0, err.getvalue())
        both("auto --run")
        edit("Epsilon", "Zeta")
        self.assertEqual(f.run(drive, "sync", "--replace")[0], 0)
        both("sync --replace")

    def test_the_heading_label_and_control_characters(self):
        """PT-088 beside PT-059: an md with the heading label and a form feed in its body is refused before any call
        to Google, exit 3, nothing written; a gdoc's line break U+000B, carried into an md whose label is the
        heading, is made a space there (`controls_taken`), the label kept, one footer, the next sync quiet."""
        md = md2gdoc.with_footer("Alpha para.\n\nBeta para.\n", md2gdoc.footer_now(Path("x.md"), self.LINK))
        f = Folder()
        self.addCleanup(f.close)
        doc = self.converted("Alpha para.\n\nBeta para.\n", md2gdoc.split_footer(md, "doc-1")[1])
        drive = ModelDrive(doc)
        f.put(md.replace("Beta para.", "Beta\x0cpara."), md, doc.export(), footer=True)
        before = (f.files(), doc.export())
        code, out, err = f.run(drive, "sync", "--json")
        self.assertEqual((code, json.loads(out)["reason"]), (3, "refused_control_chars"), err)
        self.assertEqual(((f.files(), drive.doc.export()), drive.calls), (before, []))
        f.md.write_text(md, encoding="utf-8", newline="\n")
        at = next(a for a, p, _, _ in drive.doc.located()[0] if p.text.startswith("Beta"))
        drive.doc.apply([{"insertText": {"location": {"index": at + 4}, "text": "\x0bnew"}}])
        code, out, err = f.run(drive, "sync")
        self.assertEqual(code, 0, err)
        text = f.md.read_text(encoding="utf-8")
        self.assertIsNone(md2gdoc.CONTROL.search(text), repr(text))
        self.assertIn("new", md2gdoc.split_footer(text, "doc-1")[0])
        self.assertEqual((text.count(md2gdoc.FOOTER_MARK), md2gdoc.split_footer(text, "doc-1")[1].level), (1, 2))
        self.assertIn("in sync", f.run(drive, "sync")[1])

    def test_a_body_heading_of_the_label_s_words_gets_no_recipe(self):
        """A heading in the body with the label's words, the footer below it or none: `_label_next` reads it as no
        label, since the footer's items do not follow it, so a paragraph put in right above it after a quote or first
        in the gdoc is refused as before PT-059, exit 3, nothing written, never by the label's recipes."""
        head = "## " + md2gdoc.FOOTER_LABEL + "\n\nGamma para.\n"
        for pre in ("Alpha para.\n\n> A quote.\n\n", ""):
            for footer in (True, False):
                with self.subTest(pre=pre, footer=footer):
                    f = Folder()
                    self.addCleanup(f.close)
                    foot = md2gdoc.footer_now(f.md, self.LINK)
                    before, after = pre + head, pre + "Delta new words.\n\n" + head
                    if footer:
                        before, after = (md2gdoc.with_footer(x, foot) for x in (before, after))
                    doc = D.Doc.parse(before, exact=False)
                    du = [u for u in md2gdoc.doc_units(doc.get()) if u["kind"] == "heading"][0]
                    self.assertFalse(md2gdoc._label_next(du, doc.get()))
                    drive = ModelDrive(doc)
                    f.put(after, before, doc.export(), footer=footer)
                    exported = drive.doc.export()
                    code, out, err = f.run(drive, "sync")
                    self.assertEqual((code, drive.batches, drive.doc.export()), (3, [], exported), err)
        doc = self.converted("Alpha para.\n", md2gdoc.footer_now(Path("x.md"), self.LINK))
        label = [u for u in md2gdoc.doc_units(doc.get()) if u["kind"] == "heading"][-1]
        self.assertTrue(md2gdoc._label_next(label, doc.get()))  # the footer's own, its items after it

    def test_a_label_left_a_paragraph_is_made_the_heading_again(self):
        """The label's words left a paragraph, no heading, as Google might leave them after the delete of everything
        above the footer (unmeasured) or a person does: read as the footer (LABEL_PLAIN), and made the heading again at
        that side's next write for an edit, in the gdoc by requests every one proven, under a body; under none, where
        the first paragraph put in moves it, at the write after that; a sync with nothing changed writes nothing."""
        for body in ("Alpha para.\n\nBeta para.\n", ""):
            with self.subTest(body=body):
                f = Folder()
                self.addCleanup(f.close)
                foot = md2gdoc.footer_now(f.md, self.LINK)
                plain = md2gdoc.with_footer(body, md2gdoc.Footer(foot, md2gdoc.LABEL_PLAIN))
                self.assertEqual(md2gdoc.split_footer(plain, "doc-1")[1].level, md2gdoc.LABEL_PLAIN)
                doc = D.Doc.parse(plain, exact=False)
                drive = ModelDrive(doc)
                f.put(plain, plain, doc.export(), footer=True)
                self.assertIn("in sync", f.run(drive, "sync")[1])
                self.assertEqual(drive.batches, [])
                for new in ((body or "Gamma para.\n").replace("Beta", "Gamma"), "Gamma para.\n\nDelta para.\n")[
                        :1 if body else 2]:
                    md, footer = md2gdoc.split_footer(f.md.read_text(encoding="utf-8"), "doc-1")
                    f.md.write_text(md2gdoc.with_footer(new, footer), encoding="utf-8", newline="\n")
                    get = drive.doc.get()
                    code, out, err = f.run(drive, "sync")
                    self.assertEqual(code, 0, err)
                    shapes = md2gdoc.request_shapes(get, drive.batches[-1])
                    self.assertTrue(all(md2gdoc.proven(x) for x in shapes), shapes)
                for side in (f.md.read_text(encoding="utf-8"), drive.doc.export()):
                    self.assertEqual(md2gdoc.split_footer(side, "doc-1")[1].level, 2, side)
                self.assertIn("in sync", f.run(drive, "sync")[1])

    def test_a_file_group_keeps_each_file_s_level(self):
        """`write_group`: a file group's joined text written back, each file's footer with its own path; a file that
        holds a heading label of another level keeps it, one that holds the old label gets the joined text's heading
        when it is written, and one whose body did not change keeps its bytes, old label and all."""
        with tempfile.TemporaryDirectory() as tmp:
            md, b, c = (Path(tmp) / n for n in ("a.md", "b.md", "c.md"))
            state = {"doc_id": "doc-1", "files": ["b.md", "c.md"]}
            foot = [md2gdoc.FOOTER_MARK + "2026-01-01 10:00am UTC", "`x.md`", self.LINK]
            for path, body, level in ((md, "Alpha para.\n", 2), (b, "Beta para.\n", 4), (c, "Gamma para.\n", 0)):
                path.write_text(md2gdoc.with_footer(body, md2gdoc.Footer(foot, level)), encoding="utf-8", newline="\n")
            kept = c.read_bytes()
            joined = md2gdoc.read_group(md, state)
            body, footer = md2gdoc.split_footer(joined, "doc-1")
            new = [md2gdoc.FOOTER_MARK + "2026-01-02 11:00am UTC", *foot[1:]]
            self.assertTrue(md2gdoc.write_group(md, md2gdoc.with_footer(body.replace("Beta", "Beta two").replace(
                "Alpha", "Alpha two"), md2gdoc.Footer(new, 2)), state))
            levels = [md2gdoc.split_footer(p.read_text(encoding="utf-8"), "doc-1")[1].level for p in (md, b)]
            self.assertEqual(levels, [2, 4])
            self.assertEqual(c.read_bytes(), kept)
            c.write_text(c.read_text(encoding="utf-8").replace("Gamma", "Gamma two"), encoding="utf-8", newline="\n")
            joined = md2gdoc.read_group(md, state)
            body, _ = md2gdoc.split_footer(joined, "doc-1")
            md2gdoc.write_group(md, md2gdoc.with_footer(body.replace("Gamma two", "Gamma three"),
                                                        md2gdoc.Footer(new, 2)), state)
            self.assertEqual(md2gdoc.split_footer(c.read_text(encoding="utf-8"), "doc-1")[1].level, 2)

    def test_a_label_batch_google_refuses_is_said(self):
        """`init`'s batch that makes the old label the heading, refused by Google (400, 429, 503) or cut by the
        network: the gdoc keeps the old label, exit 0, the state saved, the refusal said among the warnings and in
        `--json`'s `label_refused`, the next sync quiet."""
        class Refuses(ImportingDrive):
            def batch_update(self, doc_id, requests, revision_id=None):
                self.calls.append("batch_update")
                raise self.error
        for error, argv in ((HttpError(400, "Invalid requests[0].updateParagraphStyle"), ()),
                            (HttpError(400, "Invalid requests[0].updateParagraphStyle"), ("--json",)),
                            (HttpError(429, "Quota exceeded"), ()), (HttpError(503, "Backend Error"), ("--json",)),
                            (ConnectionResetError("Connection reset by peer"), ())):
            with self.subTest(error=str(error), argv=argv):
                f = Folder()
                self.addCleanup(f.close)
                f.md.write_text("Alpha para.\n\nBeta para.\n", encoding="utf-8", newline="\n")
                drive = Refuses(D.Doc.parse("x\n", exact=False))
                drive.error = error
                code, out, err = f.run(drive, "init", *argv)
                self.assertEqual(code, 0, err)
                self.assertEqual([c for c in drive.calls if c in WRITES], ["create", "update", "batch_update"])
                self.assertEqual(f.state()["rules"], md2gdoc.RULES_B)  # the state saved
                said = json.loads(out)["label_refused"]["message"] if argv else err
                self.assertIn(str(error), said)
                if not argv:
                    self.assertIn("the gdoc's footer label is left the old one", err)
                self.assertEqual(md2gdoc.split_footer(drive.doc.export(), "doc-1")[1].level, 0)
                self.assertIn("in sync", f.run(drive, "sync")[1])


if __name__ == "__main__":
    unittest.main()
