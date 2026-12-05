#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "google-api-python-client",
#   "google-auth-oauthlib",
#   "google-auth-httplib2",
# ]
# ///
"""The live recorder of the round-trip record (PT-066, plan step 1); tests/roundtrip/README.md says how to run it.

It writes what Google and md2gdoc did with each case of cases.py, never what they should do. Two layers:

  raw   Google alone. The case's bytes go to a Doc by `files.update` (or `files.create`), the `text/markdown` export
        is read, and each Doc edit is made through the Docs API on a fresh import. Nothing of md2gdoc's text layer
        is called: no push_form(), normalize(), read_md() or diff(). md2gdoc gives connect() and the Drive class.
  tool  md2gdoc as a user runs it, through md2gdoc.main(argv), in a temporary folder outside the repository: `init`,
        `sync`, a Doc edit then `sync`, a file edit then `sync`. Every call the tool makes to Google is kept, so
        ReplayDrive can answer the same calls offline.

Every scenario, an import, an edit, a command, is run twice and written only when two runs agree byte for byte. A
run that gave something else is not thrown away: it is an event in the case's file.
"""

from __future__ import annotations

import argparse
import collections
import contextlib
import copy
import datetime
import hashlib
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
for _p in (str(ROOT), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import md2gdoc  # noqa: E402
import cases as cases_mod  # noqa: E402
import store  # noqa: E402
from store import canonical  # noqa: E402

# Another folder for the record, for a test that plants a wrong result in a copy
RECORD_DIR = Path(os.environ.get("MD2GDOC_ROUNDTRIP_RECORD") or HERE / "record")
STATUS_FILE = RECORD_DIR / "_status.json"
COMBINED_FILE = RECORD_DIR / "_combined.json"
COVERAGE_FILE = RECORD_DIR / "_coverage.json"
FORMAT = 2
# Raised on any change to what is recorded. Recorder 1 made the pilot's first pass, 2026-12-04. Recorder 2 ran the
# footer-on part by the real clock; recorder 3 ran it by CLOCK. Recorder 4 says where each edit landed, what md2gdoc
# did in a run that differs, keeps a scenario's other scenarios when one stays unstable, and has the edits renamed.
# Recorder 5 is recorder 4 with F07 held to a next line that is code, D18 to a whole paragraph, and D91 named for
# its paragraph break; recorder 4's one recording was set aside for those three.
RECORDER = 5
# With the footer on, md2gdoc writes the time into the file and the Doc, and its edit path then rewrites only the
# digits of it that changed since: what it sends depends on the minute. So the footer-on part runs by this clock:
# `init` at the first time, every later command one minute after. Both are as long as a real time and are left as
# they are by the time's mask, so the record holds them and a replay runs by them.
CLOCK = {"init": "0000-00-00 00:00am ZZZ", "later": "0000-00-00 00:01am ZZZ"}
ACCOUNT = "a personal Google account (not Workspace)"
RAW_NAME, TOOL_NAME, CREATE_NAME = "md2gdoc roundtrip raw {}", "md2gdoc roundtrip tool", "md2gdoc roundtrip create"
COMBINED_NAME = "md2gdoc roundtrip combined"
BETWEEN = "md2gdoc roundtrip between two runs\n"
FILE_NAME = "case.md"
ROUTES = {"update": "files.update", "create": "files.create"}
LAYERS = ("raw", "raw_create", "tool", "tool_footer", "tool_fresh")
API_EDIT = "Docs API edit"
API_REFUSED = "Docs API edit, refused by Google"
IN_PLACE_OF_CREATE = "files.update on the run's Doc, in place of files.create"

PACE = 1.1  # seconds between two Docs API writes, over every recorder process: the API allows about 60 a minute
GAP = 2.05  # seconds between two reads of the export while it settles
MAX_READS = 12  # reads of the export before a case is given up as unfinished
TRIES = 7  # tries of one of the recorder's own calls that Google answers with 429 or 5xx, or does not answer
WAITS = (5, 10, 20, 40, 60, 60)  # seconds before each further try
RECORDER_FAULT = 5  # the exit code of a recorder process that ended on a fault of the recorder's own
EXTRA_RUNS = 3  # more runs of a scenario whose two runs did not agree, before it is given up as unstable
DOCS_PER_CASE = 3  # Docs a full recording may create for each case, on average; `budget` counts against it


class Unfinished(BaseException):
    """A case whose calls did not all answer, or whose export did not settle: nothing of it is written. A
    BaseException, so no `except Exception` inside md2gdoc swallows it."""


class RecorderFault(BaseException):
    """The recorder's own code failed where md2gdoc was making a call. Not an Exception, so md2gdoc does not take it
    for an error of its own and the run does not keep it as something md2gdoc did: the recorder process ends."""


class Fatal(BaseException):
    """The recorder cannot go on: the token, or an error that is not Google's answer to a request."""


class UnrecordedInput(BaseException):
    """ReplayDrive was called with input the round-trip record does not hold. A BaseException, so no `except
    Exception` inside md2gdoc swallows it."""


# ---- text: odd characters, masks, digests. No network below until `Live`.

ODD = {"\t": "tab", "\u000b": "U+000B vertical tab", "\u00a0": "U+00A0 no-break space", "\ue907": "U+E907",
       "\r": "CR"}


def odd_chars(text: str) -> list[str]:
    """The characters of a text a reader would not see, by name, with the lines they are on (lines end at LF)."""
    lines = text.split("\n")
    out: list[str] = []
    seen: dict[str, list[int]] = collections.defaultdict(list)
    for n, line in enumerate(lines, 1):
        for ch in line:
            if ch in ODD or ord(ch) < 32 or ord(ch) > 126:
                seen[ch].append(n)
    for ch, where in seen.items():
        name = ODD.get(ch, f"U+{ord(ch):04X}")
        out.append(f"{name}: {len(where)} on line{'s' if len(set(where)) > 1 else ''} "
                   f"{', '.join(str(n) for n in sorted(set(where)))}")
    trailing = [f"{n} ({len(line) - len(line.rstrip(' '))})" for n, line in enumerate(lines, 1)
                if line.endswith(" ")]
    if trailing:
        out.append(f"trailing spaces on lines (count): {', '.join(trailing)}")
    if text and not text.endswith("\n"):
        out.append("no newline at the end")
    return out


def T(text: str) -> dict:
    """A stored text: the string, every byte, and its odd characters by name."""
    return {"text": text, "odd": odd_chars(text)}


def is_text(node) -> bool:
    return isinstance(node, dict) and set(node) == {"text", "odd"}


# a real time; one of year 0000 is the mask or CLOCK already
_FOOTER_TIME = re.compile(r"(?<=" + re.escape(md2gdoc.FOOTER_MARK) +
                          r")(?!0000-)(\d{4}-\d\d-\d\d \d\d:\d\d)([ap]m)((?: \S+)?)")
_ID_KEYS = {"documentId": "DOC", "revisionId": "REVISION_ID", "requiredRevisionId": "REVISION_ID",
            "headingId": "HEADING", "listId": "LIST", "inlineObjectId": "OBJECT", "objectId": "OBJECT",
            "footnoteId": "OBJECT", "headerId": "OBJECT", "footerId": "OBJECT", "commentId": "OBJECT",
            "anchorId": "OBJECT", "suggestedInsertionId": "OBJECT"}
_ID_MAPS = {"lists": "LIST", "inlineObjects": "OBJECT", "positionedObjects": "OBJECT", "footnotes": "OBJECT",
            "headers": "OBJECT", "footers": "OBJECT", "namedRanges": "OBJECT", "commentAnchors": "OBJECT"}
_PEOPLE = {"displayName": "NAME", "emailAddress": "EMAIL", "email": "EMAIL", "photoLink": "LINK", "me": False}


def id_shape(doc_id: str) -> str:
    """A document id with every letter and digit replaced by 0: its length and where its `_` and `-` are, which is
    all of it that md2gdoc's edit path reads (a `_` next to a `-` in the footer's link is not a line it writes)."""
    return re.sub(r"[A-Za-z0-9]", "0", doc_id)


def doc_token(doc_id: str, shape: bool = False) -> str:
    """The mask of a document id, as long as the id, so an index into a text that holds the Doc's link stays true.
    With `shape` the id's `_` and `-` stay where they are; without, the mask is zeros only, so two Docs' masks are
    equal."""
    return id_shape(doc_id) if shape else "0" * len(doc_id)


def mask_time(text: str) -> str:
    """The footer's date and time masked at the same length: digits 0, `am`, the zone's letters Z."""
    return _FOOTER_TIME.sub(lambda m: re.sub(r"\d", "0", m.group(1)) + "am" + re.sub(r"\S", "Z", m.group(3)), text)


class Masker:
    """Masks what differs from run to run or names the account: document ids, revision ids, heading, list and object
    ids, names and emails, the footer's time, this machine's paths. One per scenario, so the nth list is LIST_n.
    `shape` keeps a document id's `_` and `-` in its mask."""

    def __init__(self, *paths: tuple[str, str], shape: bool = False):
        self.ids: dict[str, str] = {}
        self.counts: collections.Counter = collections.Counter()
        self.paths = sorted(paths, key=lambda p: -len(p[0]))
        self.shape = shape

    def learn_doc(self, doc_id: str) -> str:
        return self.ids.setdefault(doc_id, doc_token(doc_id, self.shape))

    def _learn(self, value: str, kind: str) -> None:
        if not isinstance(value, str) or len(value) < 6 or value in self.ids:
            return  # an id too short to be told from text is left as it is
        if kind == "DOC":
            self.ids[value] = doc_token(value, self.shape)
        elif kind == "REVISION_ID":
            self.ids[value] = kind
        else:
            self.counts[kind] += 1
            self.ids[value] = f"{kind}_{self.counts[kind]}"

    def _walk_learn(self, node) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in _ID_KEYS:
                    self._learn(value, _ID_KEYS[key])
                if key in _ID_MAPS and isinstance(value, dict):
                    for k in value:
                        self._learn(k, _ID_MAPS[key])
                self._walk_learn(value)
        elif isinstance(node, list):
            for value in node:
                self._walk_learn(value)

    def text(self, s: str) -> str:
        for raw in sorted(self.ids, key=len, reverse=True):
            escaped = raw.replace("_", "\\_")  # as the markdown export writes an id inside a link's text
            if escaped != raw and escaped in s:
                s = s.replace(escaped, self.ids[raw].replace("_", "\\_"))
            if raw in s:
                s = s.replace(raw, self.ids[raw])
        for raw, token in self.paths:
            if raw in s:
                s = s.replace(raw, token)
        return mask_time(s)

    def _walk_mask(self, node):
        if isinstance(node, dict):
            return {self.text(k): (_PEOPLE[k] if k in _PEOPLE else self._walk_mask(v)) for k, v in node.items()}
        if isinstance(node, list):
            return [self._walk_mask(v) for v in node]
        if isinstance(node, str):
            return self.text(node)
        return node

    def mask(self, node):
        self._walk_learn(node)
        return self._walk_mask(node)


_DROPPED = ("documentStyle", "namedStyles")


def slim_doc(doc: dict, masker: Masker) -> dict:
    """A `documents.get` as the record keeps it: masked, the title dropped (it is the test Doc's name), the document
    style and the named styles dropped wherever they sit, as in tests/fixtures/*.doc.json, and their digest kept in
    their place so a change in them still shows."""
    masked = masker.mask(doc)
    dropped: list = []

    def walk(node):
        if isinstance(node, dict):
            for key in _DROPPED:
                if key in node:
                    dropped.append({key: node.pop(key)})
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(masked)
    masked.pop("title", None)
    masked["dropped_styles_sha256"] = digest(dropped)
    return masked


def compared(obj):
    """An observation as two runs are compared: without the keys that open with an underscore, which hold what
    may differ between two honest runs (how many reads the export took to settle, how a scenario was started)."""
    if isinstance(obj, dict):
        return {k: compared(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [compared(v) for v in obj]
    return obj


def digest(obj) -> str:
    return hashlib.sha256(canonical(compared(obj)).encode("ascii")).hexdigest()


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def differences(a, b, path: str = "") -> list[str]:
    """Every place two observations differ, by path; for two strings, the first character that moved."""
    if isinstance(a, dict) and isinstance(b, dict):
        out: list[str] = []
        for key in list(a) + [k for k in b if k not in a]:
            if key.startswith("_"):
                continue
            here = f"{path}/{key}"
            if key not in a or key not in b:
                out.append(f"{here}: only in the {'first' if key in a else 'second'}")
            else:
                out.extend(differences(a[key], b[key], here))
        return out
    if isinstance(a, list) and isinstance(b, list):
        out = [f"{path}: {len(a)} items, then {len(b)}"] if len(a) != len(b) else []
        for i, (x, y) in enumerate(zip(a, b)):
            out.extend(differences(x, y, f"{path}[{i}]"))
        return out
    if a == b and type(a) is type(b):
        return []
    if isinstance(a, str) and isinstance(b, str):
        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        return [f"{path}: differs from character {i} (lengths {len(a)} and {len(b)}): "
                f"{a[i:i + 40]!a} then {b[i:i + 40]!a}"]
    return [f"{path}: {a!a} then {b!a}"[:300]]


_NUMBERED = re.compile(r"\b(HEADING|LIST|OBJECT)_\d+\b")


def renumbered(doc: dict) -> dict:
    """A masked `documents.get` with its heading, list and object ids numbered in the order its body has them.
    A mask numbers them in the order one scenario met them, which is not the same order after an `init` that read
    the Doc on the way; two Docs that differ in that alone are the same Doc."""
    order: dict[str, str] = {}
    for m in _NUMBERED.finditer(json.dumps(doc.get("body"))):
        order.setdefault(m.group(0), f"{m.group(1)}_{len(order) + 1}")
    text = _NUMBERED.sub(lambda m: order.get(m.group(0), m.group(0)), json.dumps(doc))
    return json.loads(text)


def paragraphs(text: str) -> list[str]:
    """A text as its paragraphs, or a file's text as its lines, each with the newline that ends it."""
    return re.findall(r"[^\n]*\n|[^\n]+$", text)


def landing(before: list[str], after: list[str], touched: tuple[int, int] | None = None) -> dict:
    """Where an edit landed: the paragraphs (or lines) that changed, before and after, and the place of the first.
    With `touched`, the first and last paragraph the edit was made in, those are in it even when their text did
    not change, as under a bold."""
    p = 0
    while p < min(len(before), len(after)) and before[p] == after[p]:
        p += 1
    if touched is not None:
        p = min(p, touched[0])
    s = 0
    while s < min(len(before), len(after)) - p and before[-1 - s] == after[-1 - s]:
        s += 1
    if touched is not None:
        s = max(0, min(s, len(before) - 1 - touched[1]))
    return {"at": p, "before": before[p:len(before) - s], "after": after[p:len(after) - s]}


def requests_applied(text: str, starts: list[int], ends: list[int], requests: list[dict]) -> str:
    """A Doc's text after insertText and deleteContentRange requests, by their indexes; a style request changes no
    text. For telling whether Google changed more text than it was sent."""
    def pos(index: int) -> int:  # the place in `text` of a Doc index
        for i, at in enumerate(starts):
            if at >= index:
                return i
        return len(text)

    for req in requests:
        if "insertText" in req:
            i = pos(req["insertText"]["location"]["index"])
            new = req["insertText"]["text"]
            text = text[:i] + new + text[i:]
            width = [2 if ord(ch) > 0xFFFF else 1 for ch in new]
            first = req["insertText"]["location"]["index"]
            at, new_starts = first, []
            for w in width:
                new_starts.append(at)
                at += w
            starts = starts[:i] + new_starts + [x + sum(width) for x in starts[i:]]
        elif "deleteContentRange" in req:
            r = req["deleteContentRange"]["range"]
            i, j = pos(r["startIndex"]), pos(r["endIndex"])
            text = text[:i] + text[j:]
            starts = starts[:i] + [x - (r["endIndex"] - r["startIndex"]) for x in starts[j:]]
    return text


def doc_landing(before: dict, after: dict, used: dict, requests: list[dict]) -> dict:
    """Where a Doc edit landed, from the `documents.get` before and after it: `landing` of the two texts'
    paragraphs, and whether the text after is the text before with the requests applied and nothing more."""
    text, starts, ends = doc_text(before)
    now_text = doc_text(after)[0]
    units = paragraphs(text)
    bounds, at = [], 0
    for unit in units:
        bounds.append((at, at + len(unit)))
        at += len(unit)

    def unit_of(index: int) -> int:
        i = next((k for k, x in enumerate(starts) if x >= index), len(text) - 1)
        return next((n for n, (lo, hi) in enumerate(bounds) if lo <= i < hi), len(units) - 1)

    first = unit_of(used["start"])
    last = unit_of(max(used["start"], used["end"] - 1))
    out = landing(units, paragraphs(now_text), (first, last))
    out["text_is_the_request_applied"] = requests_applied(text, starts, ends, requests) == now_text
    # the rest of the Doc: every element of the body outside the paragraphs above, styles and lists included,
    # indexes counted from the element's own start, against the Doc before; what else Google changed is named
    lo = sum(len(u) for u in units[:out["at"]])
    hi = lo + sum(len(u) for u in out["before"])
    start = starts[lo] if lo < len(starts) else (ends[-1] if ends else 1)
    end = ends[hi - 1] if hi > lo else start
    old, new = (_elements(d) for d in (before, after))
    p = 0
    while p < min(len(old), len(new)) and old[p][1] == new[p][1]:
        p += 1
    s = 0
    while s < min(len(old), len(new)) - p and old[-1 - s][1] == new[-1 - s][1]:
        s += 1
    more = [_element_text(el) for el, _ in old[p:len(old) - s]
            if el["endIndex"] <= start or el.get("startIndex", 0) >= end]
    out["rest_equals_before"] = not more
    if more:
        out["changed_outside_those_paragraphs"] = more
    return out


def _elements(doc: dict) -> list[tuple[dict, str]]:
    """Each element of a Doc's body with its canonical text, indexes counted from the element's own start, and
    the numbers of the masked heading, list and object ids left out: two reads of one Doc may number them apart."""
    return [(el, _NUMBERED.sub(r"\1", store.canonical(store._shift(el, -el.get("startIndex", 0)))))
            for el in doc["body"]["content"]]


def _element_text(el: dict) -> str:
    if "paragraph" not in el:
        return "(" + ", ".join(k for k in el if k not in ("startIndex", "endIndex")) + ")"
    return "".join(e.get("textRun", {}).get("content", "") for e in el["paragraph"]["elements"])


SPANLESS = "an export read in the command has none of the code's backticks, which the settled export has"
ACTS = {"refused": "push refused, exit code 3", "conflict": "a conflict, exit code 2",
        "file": "the file took a line from an export without the code's backticks",
        "snapshot": "an export without the code's backticks was stored as the snapshot",
        "warned": "warned that the Doc holds a different text",
        "pulled": "pulled, nothing to push, where the scenario's result pushes"}


def _acts(value: dict) -> list[str]:
    """What one run shows md2gdoc doing with what it read: see `acted`."""
    command = value.get("sync") or value.get("command")
    if not isinstance(command, dict) or "traffic" not in command:
        return []
    out: list[str] = []
    settled = value.get("export_after", {}).get("text", "")
    reads = [c["result"]["text"] for c in command["traffic"]
             if c["call"] == "export" and is_text(c.get("result"))]
    bare = [t for t in reads if not re.search(r"(?<!\\)`", t) and "`" in settled]
    if bare:
        out.append(SPANLESS)
    if command.get("exit") == 3:
        out.append(ACTS["refused"])
    if command.get("exit") == 2:
        out.append(ACTS["conflict"])
    lines = {line for t in bare for line in t.split("\n") if "\\" in line}
    if lines & set(value.get("file_after", {}).get("text", "").split("\n")):
        out.append(ACTS["file"])
    snapshot = (value.get("state_after") or {}).get("snapshot", {}).get("text", "")
    if lines & set(snapshot.split("\n")):
        out.append(ACTS["snapshot"])
    if "the Doc holds a different text" in command.get("stderr", {}).get("text", ""):
        out.append(ACTS["warned"])
    return out


def acted(value: dict, result: dict | None = None) -> list[str]:
    """What md2gdoc did in one run of a scenario that the scenario's result does not show it doing, read from the
    run itself and, with `result`, set against the result two runs agreed on: for the index of the runs in which
    md2gdoc acted on a wrong or one-off answer. With no result to set it against, all the run shows."""
    out = _acts(value)
    if result is not None:
        usual = _acts(result)
        out = [a for a in out if a not in usual]

        def stdout(run: dict) -> str:
            return (run.get("sync") or run.get("command") or {}).get("stdout", {}).get("text", "")

        if "nothing to push" in stdout(value) and "nothing to push" not in stdout(result):
            out.append(ACTS["pulled"])
    return out


def cause_of(base: dict, odd: dict) -> str:
    """Why one run of a scenario gave another result than the run it is compared with, as far as the two runs
    show it. Google's answer, when the first thing that differs is something Google sent: a read of the recorder's
    before the command, an answer to the same call with the same input inside it, or, the command being the same
    throughout, a read after it. Not known otherwise: when md2gdoc sent something else after the same answers, or
    when either run did not end as a command ends."""
    for run in (base, odd):
        command = run.get("sync") or run.get("command") or {}
        if "crash" in command:
            return "not known: a run compared here did not end as a command ends (`crash`)"
    for key in ("before", "export_after_edit", "documents.get_after_edit", "error", "requests"):
        if digest(compared(base.get(key))) != digest(compared(odd.get(key))):
            return f"Google's answer: `{key}`, read or answered before the command, differs"
    a = (base.get("sync") or base.get("command") or {}).get("traffic", [])
    b = (odd.get("sync") or odd.get("command") or {}).get("traffic", [])
    for n, (x, y) in enumerate(zip(a, b)):
        if (x["call"], digest(x["args"])) != (y["call"], digest(y["args"])):
            return f"not known: call {n} of the command is another call, or has another input, after the same answers"
        if digest(compared(x)) != digest(compared(y)):
            return f"Google's answer: call {n} of the command, `{x['call']}`, was answered differently"
    if len(a) != len(b):
        return "not known: the command made another number of calls after the same answers"
    if digest(compared(base)) != digest(compared(odd)):
        return "Google's answer: the command and its calls are the same, what was read after it differs"
    return "not known: the two runs differ only in what is not compared"


def places(differs: list[str]) -> list[str]:
    return [d.split(": ")[0] for d in differs]


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}")
_LONG = re.compile(r"[A-Za-z0-9_-]{25,}")  # a document id is 44 characters, a revision id longer
# a link whose id is not the mask (its underscores escaped or not), the word that stands for it where two Docs'
# runs are compared, or the mask cut short where a difference quotes 40 characters
_DOC_LINK = re.compile(r"docs\.google\.com/document/d/(?!(?:[0_\\-]+|DOC)(?:/|'|$))")
_NOT_TEXT = re.compile(r"sha256$|^digest$|^commit$|^store$")  # hex digests, by their keys; the store's own keys


def _looks_like_id(token: str) -> bool:
    """A long token of mixed case with a digit, as Google's ids are; a mask is zeros, `_` and `-` and has no letter."""
    return any(c.isdigit() for c in token) and any(c.isupper() for c in token) and any(c.islower() for c in token)


def leaks(node, path: str = "") -> list[str]:
    """What in a JSON value reads as an id, an email address, an unmasked Doc link or a home folder, by path. The
    recorder writes nothing that trips this, and the tests run it over every file of the record."""
    out: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            if _NOT_TEXT.search(key) and not isinstance(value, (dict, list)):
                continue
            if key != "store":
                out.extend(leaks(key, f"{path}/{key}"))
            out.extend(leaks(value, f"{path}/{key}"))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            out.extend(leaks(value, f"{path}[{i}]"))
    elif isinstance(node, str):
        if _EMAIL.search(node):
            out.append(f"{path}: an email address")
        if any(_looks_like_id(m) for m in _LONG.findall(node)):
            out.append(f"{path}: reads as an id")
        if _DOC_LINK.search(node):
            out.append(f"{path}: a Doc's link that is not masked")
        if "/Users/" in node or "/home/" in node:
            out.append(f"{path}: a home folder's path")
    return out


# ---- edits, as data from cases.py

def doc_text(doc: dict) -> tuple[str, list[int], list[int]]:
    """The Doc's text in reading order, with each character's start and end index in the Doc (UTF-16 units)."""
    chars: list[str] = []
    starts: list[int] = []
    ends: list[int] = []

    def walk(content: list) -> None:
        for el in content:
            if "paragraph" in el:
                for e in el["paragraph"]["elements"]:
                    at = e["startIndex"]
                    text = e["textRun"]["content"] if "textRun" in e else "\ufffc" * (e["endIndex"] - at)
                    for ch in text:
                        width = 2 if ord(ch) > 0xFFFF else 1
                        chars.append(ch)
                        starts.append(at)
                        ends.append(at + width)
                        at += width
            elif "table" in el:
                for row in el["table"].get("tableRows", []):
                    for cell in row.get("tableCells", []):
                        walk(cell.get("content", []))
            elif "tableOfContents" in el:
                walk(el["tableOfContents"].get("content", []))

    walk(doc["body"]["content"])
    return "".join(chars), starts, ends


def _find(text: str, needle: str, nth: int) -> int:
    at = -1
    for _ in range(nth):
        at = text.find(needle, at + 1)
        if at < 0:
            return -1
    return at


_PLACE = ("where", "at", "side", "text", "nth")


def edit_places(edit: dict) -> list[tuple[dict, str | None]]:
    """The places an edit is tried at, in order: its own, then each of `alts`, as (the edit's fields there, the
    alternative's note)."""
    own = {k: edit[k] for k in _PLACE if k in edit}
    return [(own, None)] + [({**own, **{k: v for k, v in alt.items() if k != "note"}}, alt.get("note"))
                            for alt in edit.get("alts", [])]


def plan_doc_edit(doc: dict, edit: dict) -> tuple[list[dict] | None, dict | str]:
    """The batchUpdate requests of one Doc edit and the place used (which needle, which of the edit's places, the
    Doc indexes it gave); or None and why the edit has no place in this Doc."""
    text, starts, ends = doc_text(doc)
    op = edit["op"]
    used: dict = {}
    for n, (place, note) in enumerate(edit_places(edit)):
        where = place["where"]
        if where == "DOC_START":
            lo = hi = starts[0] if starts else 1
        elif where in ("DOC_END", "DOC_LAST"):
            lo = hi = ends[-1] - 1 if ends else 1  # before the newline that ends the body, which nothing may follow
            label = text.find(md2gdoc.FOOTER_LABEL) if where == "DOC_END" else -1
            if label > 0:  # the end of the content: before the line end of the last line that holds text above it
                k = label - 1
                while k > 0 and text[k - 1] == "\n":
                    k -= 1
                lo = hi = starts[k]
        else:
            i = _find(text, where, place.get("nth", 1))
            if i < 0:
                continue
            if edit.get("whole") and i > 0 and text[i - 1] != "\n":
                continue  # the edit is of a whole paragraph, and here the needle is the end of a longer one
            j = i + len(where)
            if place.get("at") is not None:
                k = where.find(place["at"])
                if k < 0:
                    return None, "`at` is not in the needle"
                i, j = i + k, i + k + len(place["at"])
            lo, hi = starts[i], ends[j - 1]
        used = {"place": n, "needle": where, "start": lo, "end": hi}
        if place.get("at") is not None:
            used["at"] = place["at"]
        if note:
            used["note"] = note
        break
    else:
        mark = cases_mod.MARK
        if all(mark in p["where"] for p, _ in edit_places(edit)) and mark not in text:
            return None, "the Doc's text holds no U+E907, the mark this edit is made at"
        return None, "the needle is not in the Doc's text"
    if op == "insert":
        index = lo if place.get("side", "after") == "before" else hi
        used["index"] = index
        return [{"insertText": {"location": {"index": index}, "text": place["text"]}}], used
    rng = {"startIndex": lo, "endIndex": hi}
    if op == "delete":
        return [{"deleteContentRange": {"range": rng}}], used
    if op == "replace":
        return [{"deleteContentRange": {"range": rng}},
                {"insertText": {"location": {"index": lo}, "text": place["text"]}}], used
    if op == "bold":
        return [{"updateTextStyle": {"range": rng, "textStyle": {"bold": True}, "fields": "bold"}}], used
    raise ValueError(f"no Doc edit op {op!r}")


def apply_file_edit(text: str, edit: dict) -> tuple[str | None, str]:
    """The file's text after one file edit, or None and why the edit has no place in this file."""
    where, op = edit["where"], edit["op"]
    if where == "FILE_START":
        return edit["text"] + text, ""
    if where == "FILE_LAST":
        return text + edit["text"], ""
    if where == "FILE_END":  # the end of the content: above the footer where the file holds one
        label = text.find("\n" + md2gdoc.FOOTER_LABEL + "\n")
        if label < 0:
            return text + edit["text"], ""
        end = len(text[:label + 1].rstrip("\n")) + 1
        return text[:end] + edit["text"] + text[end:], ""
    i = _find(text, where, edit.get("nth", 1))
    if i < 0:
        return None, "the needle is not in the file's text"
    j = i + len(where)
    line_start = text.rfind("\n", 0, i) + 1
    line_end = text.find("\n", j)
    line_end = len(text) if line_end < 0 else line_end
    # the needle line's indent or quote mark, which a new line beside it takes too; never text of the line itself
    prefix = re.match(r"[ \t>]*", text[line_start:i]).group(0)
    if op == "replace":
        return text[:i] + edit["text"] + text[j:], ""
    if op == "insert":
        at = i if edit.get("side", "after") == "before" else j
        return text[:at] + edit["text"] + text[at:], ""
    if op == "delete":
        return text[:i] + text[j:], ""
    if op == "insert_line_after":
        return text[:line_end] + "\n" + prefix + edit["text"] + text[line_end:], ""
    if op == "delete_line":
        return text[:line_start] + text[min(line_end + 1, len(text)):], ""
    if op == "split_line":
        k = where.find(edit["at"])
        if k < 0:
            return None, "`at` is not in the needle"
        at = i + k + len(edit["at"])
        return text[:at] + "\n" + prefix + text[at:], ""
    if op == "join_lines":
        if line_end >= len(text):
            return None, "the needle's line is the file's last"
        rest = text[line_end + 1:]
        after = rest[len(prefix) if rest.startswith(prefix) else 0:]
        if "next" in edit and not after.startswith(edit["next"]):
            return None, "the line the edit names is not the next line"
        if edit.get("next_line") == "code" and (not after.split("\n")[0].strip()
                                                or after.lstrip().startswith(("```", "~~~"))):
            return None, "the next line is blank or a fence line, not a code line"
        if prefix and rest.startswith(prefix):
            rest = rest[len(prefix):]
        return text[:line_end] + rest, ""
    if op == "join_next":  # every line break between the needle's line and the next character that is not one
        k = line_end
        while k < len(text) and text[k] == "\n":
            k += 1
        if k >= len(text):
            return None, "no text follows the needle's line"
        return text[:line_end] + text[k:], ""
    raise ValueError(f"no file edit op {op!r}")


# ---- the record's files; store.py has the form a case's file takes on disk

def record_path(case_id: str) -> Path:
    return RECORD_DIR / f"{case_id}.json"


def load_record(case_id: str) -> dict | None:
    """A case's record, every pointer followed; None when the case has no file of this format."""
    path = record_path(case_id)
    if not path.exists():
        return None
    packed = json.loads(path.read_text(encoding="utf-8"))
    return store.unpack(packed, store.shared(RECORD_DIR)) if packed.get("format") == FORMAT else None


def recorder_stamp() -> dict:
    return {"version": RECORDER, "record_py_sha256": file_sha256(Path(__file__).resolve()),
            "cases_py_sha256": file_sha256(HERE / "cases.py"), "store_py_sha256": file_sha256(HERE / "store.py")}


def section_input(case: dict, section: str) -> dict:
    """What a section of a case's record was made from, as cases.py has it."""
    out: dict = {"section": section, "markdown": case["markdown"]}
    if section == "raw":
        out["doc_edits"] = case["doc_edits"]
    elif section == "tool":
        out["doc_edits"], out["file_edits"] = case["doc_edits"], case["file_edits"]
    elif section == "tool_footer":
        sample = case["id"] in cases_mod.FOOTER_SAMPLE
        out["doc_edits"], out["file_edits"] = (edits_of(case, "doc_edits", True),
                                               edits_of(case, "file_edits", True)) if sample else ([], [])
    elif section == "tool_fresh":
        out["scenarios"] = list(cases_mod.FRESH_SCENARIOS)
        out["footer_scenarios"] = list(cases_mod.FRESH_FOOTER_SCENARIOS) \
            if case["id"] in cases_mod.FRESH_FOOTER_SAMPLE else []
    return out


def new_record(case: dict) -> dict:
    return {"format": FORMAT, "id": case["id"], "feature": case["feature"], "title": case["title"],
            "covers": cases_mod.COVERS[case["id"]], "input": T(case["markdown"]), "account": ACCOUNT, "events": [],
            "earlier_events": [],
            "hand": {"route": "hand", "edits": [],
                     "note": "edits a person makes in the Docs editor; none recorded yet"}}


def save_record(rec: dict) -> None:
    found = leaks(rec)
    if found:
        raise Unfinished(f"a mask missed an id, so nothing is written: {'; '.join(found[:5])}")
    RECORD_DIR.mkdir(parents=True, exist_ok=True)
    text = store.dump_record(rec, store.shared(RECORD_DIR))
    record_path(rec["id"]).write_text(text, encoding="utf-8", newline="\n")


def write_case(case: dict, sections: dict | None = None, events: list | None = None) -> None:
    """Write sections of a case into its file and add events to it, keeping the file's other sections, every
    event it holds and its hand edits. A section given as None is removed."""
    old = load_record(case["id"]) or {}
    rec = new_record(case)
    rec["events"] = list(old.get("events", []))
    rec["earlier_events"] = list(old.get("earlier_events", []))
    rec["hand"] = old.get("hand", rec["hand"])
    for name in LAYERS:
        if name in old:
            rec[name] = old[name]
    for name, body in (sections or {}).items():
        if body is None:
            rec.pop(name, None)
        else:
            rec[name] = {"route": body["route"], "md2gdoc": tool_commit(), "recorder": recorder_stamp(),
                         "input_sha256": digest(section_input(case, name)), **body}
    for event in events or []:
        rec["events"].append({"n": len(rec["events"]) + 1, **event})
    hand = rec.pop("hand")
    rec["hand"] = hand  # last, after the sections
    save_record(rec)


def tool_commit() -> dict:
    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)

    return {"commit": git("rev-parse", "HEAD").stdout.strip(),
            "md2gdoc_py_differs_from_commit": git("diff", "--quiet", "HEAD", "--", "md2gdoc.py").returncode != 0}


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---- the replay fake: the Drive methods md2gdoc calls, answered from one recorded command and from nothing else

class ReplayHttpError(Exception):
    """Google's recorded refusal of a call, raised again; named so md2gdoc reads it as it reads the real one."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.resp = type("resp", (), {"status": status})()


ReplayHttpError.__name__ = "HttpError"


class ReplayDrive:
    """Answers each call with what Google answered when the command was recorded, in the recorded order, and only
    when the call's input is the recorded input, byte for byte after the same masks; any other input raises
    UnrecordedInput, which names it. A recorded call names its Doc `DOC`: the fake takes the id `init` was given, or
    `doc_id`, the one the state file holds, and refuses any other."""

    def __init__(self, traffic: list[dict], doc_id: str | None = None):
        self.left = copy.deepcopy(list(traffic))
        self.masker = Masker()
        self.doc_id = doc_id

    def _next(self, call: str, args: dict):
        args = self.masker.mask(args)
        if "doc_id" in args:
            if self.doc_id is not None and args["doc_id"] != self.doc_id:
                raise UnrecordedInput(f"{call} was called for the Doc {args['doc_id']!a}, not the case's")
            args["doc_id"] = "DOC"
        if not self.left:
            raise UnrecordedInput(f"{call} was called after the last recorded call, with {args!a}")
        want = self.left[0]
        if want["call"] != call or canonical(want["args"]) != canonical(args):
            where = differences(want["args"], args, "args") if want["call"] == call else []
            raise UnrecordedInput(
                f"{call} was called with input the round-trip record does not hold: {args!a}; the recorded call "
                f"at this place is {want['call']} with {want['args']!a}" + (f"; {'; '.join(where)}" if where else ""))
        self.left.pop(0)
        if "error" in want:
            raise ReplayHttpError(want["error"]["status"], want["error"]["message"])
        return copy.deepcopy(want["result"])

    @staticmethod
    def _version(value) -> int:
        return 1 if value == "VERSION" else value

    def create(self, name, markdown, folder):
        r = self._next("create", {"name": name, "markdown": T(markdown), "folder": folder})
        self.doc_id = r["doc_id"]
        return {**r, "version": self._version(r["version"])}

    def export(self, doc_id):
        return self._next("export", {"doc_id": doc_id})["text"]

    def update(self, doc_id, markdown):
        return self._version(self._next("update", {"doc_id": doc_id, "markdown": T(markdown)}))

    def version(self, doc_id):
        return self._version(self._next("version", {"doc_id": doc_id}))

    def get_doc(self, doc_id, comments=False):
        return self._next("get_doc", {"doc_id": doc_id, "comments": comments})["documents.get"]

    def batch_update(self, doc_id, requests, revision_id=None):
        return self._next("batch_update", {"doc_id": doc_id, "requests": requests, "revision_id": revision_id})

    def insert_comment(self, doc_id, start, end, content):
        return self._next("insert_comment", {"doc_id": doc_id, "start": start, "end": end, "content": content})

    def reply(self, doc_id, comment_id, content):
        return self._next("reply", {"doc_id": doc_id, "comment_id": comment_id, "content": content})

    def delete_comment(self, doc_id, comment_id):
        return self._next("delete_comment", {"doc_id": doc_id, "comment_id": comment_id})

    def lookup(self, doc_id):
        r = self._next("lookup", {"doc_id": doc_id})
        return {**r, "version": self._version(r["version"])}


def run_tool(argv: list[str], drive) -> dict:
    """One md2gdoc command as its command line entry runs it, in the current folder: exit code, stdout, stderr.
    What cli() does around main() is done here too: a message raised as SystemExit and a Google error are one line
    on stderr and exit 1. Any other exception is the tool crashing, kept as `crash`."""
    out, err = io.StringIO(), io.StringIO()
    crash = None
    code: int | None
    old = sys.argv
    sys.argv = ["md2gdoc.py", *argv]
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = md2gdoc.main(argv, drive=lambda account, scope=None: drive)
            except SystemExit as e:
                if isinstance(e.code, str):
                    print(e.code, file=sys.stderr)
                    code = 1
                else:
                    code = e.code or 0
            except Exception as e:
                if type(e).__name__ == "HttpError":
                    print(f"md2gdoc: Google error: {e}", file=sys.stderr)
                    code = 1
                else:
                    frames = traceback.extract_tb(e.__traceback__)
                    crash = {"type": type(e).__name__, "message": str(e),
                             "in": [f"{Path(f.filename).name}:{f.name}" for f in frames
                                    if Path(f.filename).name == "md2gdoc.py"]}
                    code = None
    finally:
        sys.argv = old
    result = {"argv": argv, "exit": code, "stdout": out.getvalue(), "stderr": err.getvalue()}
    if crash:
        result["crash"] = crash
    return result


def plain_state(node: dict) -> dict:
    """A stored state file as md2gdoc wrote it: each stored text as its string, the masked version a number."""
    return {**{k: (v["text"] if is_text(v) else v) for k, v in node.items()}, "version": 1}


def stored_state(md: Path, masker: Masker) -> dict | None:
    """The state file beside `md` as the record keeps it: the version masked, each of its texts a stored text."""
    path = md2gdoc.state_path(md)
    if not path.exists():
        return None
    state = json.loads(path.read_text(encoding="utf-8"))
    state["version"] = "VERSION"
    state = masker.mask(state)
    for key in ("snapshot", "local"):
        if isinstance(state.get(key), str):
            state[key] = T(state[key])
    return state


def footer_time(text: str) -> str | None:
    """The footer's time as a recorded text holds it, masked."""
    m = re.search(re.escape(md2gdoc.FOOTER_MARK) + r"(\S+ \S+(?: Z+)?)", text)
    return m.group(1) if m else None


def replay_command(folder: Path, command: dict, file_before: str, state_before: dict | None,
                   when: str | None = None) -> dict:
    """One recorded md2gdoc command run again in `folder` against ReplayDrive, from the file and the state file
    the record holds: what it gave, as the record would hold it, and the recorded calls it did not make. `when` is
    the footer's time as the record has it, masked, which the footer written here takes."""
    md = folder / FILE_NAME
    md.write_bytes(file_before.encode("utf-8", errors="surrogateescape"))
    path = md2gdoc.state_path(md)
    if state_before is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(json.dumps(plain_state(state_before)), encoding="utf-8")
    fake = ReplayDrive(command["traffic"], state_before["doc_id"] if state_before else None)
    back, real = os.getcwd(), md2gdoc.footer_now
    if when is not None:
        md2gdoc.footer_now = lambda md, link: [md2gdoc.FOOTER_MARK + when, *real(md, link)[1:]]
    try:
        os.chdir(folder)
        got = run_tool(command["argv"], fake)
    finally:
        os.chdir(back)
        md2gdoc.footer_now = real
    masker = Masker()
    return {"exit": got["exit"], "stdout": got["stdout"], "stderr": got["stderr"], "crash": got.get("crash"),
            "file": masker.text(md.read_bytes().decode("utf-8", errors="surrogateescape")),
            "state": stored_state(md, masker), "left": fake.left}


def tool_commands(rec: dict):
    """Every md2gdoc command a case's record holds that ReplayDrive can run again, as (label, command, the file
    before it, the state file before it, the file after it, the state file after it or None where the record does
    not keep it, the footer's time)."""
    def part(label: str, seen: dict, clock: dict | None = None):
        init = seen["init"]
        when = footer_time(init["file_after"]["text"])  # recorder 2: the real time, masked, in every command
        later = clock["later"] if clock else when
        yield (f"{label}/init", init["command"], rec["input"]["text"], None, init["file_after"]["text"],
               init["state"], clock["init"] if clock else when)
        if seen.get("init_failed"):
            return
        entries = [("sync_again", seen.get("sync_again"))]
        for key in ("doc_edits", "file_edits"):
            entries += [(f"{key}/{edit_id}", entry) for edit_id, entry in seen.get(key, {}).items()]
        for name, entry in entries:
            command = entry.get("command") or entry.get("sync") if entry else None
            if not command:
                continue
            start = entry.get("file_before_sync", init["file_after"])["text"]
            yield (f"{label}/{name}", command, start, init["state"], entry["file_after"]["text"],
                   entry.get("state_after"), later)

    if "tool" in rec:
        yield from part("tool", rec["tool"]["observed"])
    for n, run in enumerate(rec.get("tool_footer", {}).get("runs", []), 1):
        yield from part(f"tool_footer/run {n}", run["observed"], rec["tool_footer"].get("clock"))


_HOW = re.compile(r" by (?:(\d+) edits|a whole replace \(([^)]*)\))")


def wrote_of(stdout: str) -> dict | None:
    """How a command says it wrote the Doc, from its output: by edits, or by a whole replace and why."""
    how = _HOW.search(stdout)
    if not how:
        return None
    return {"how": "edits", "requests": int(how.group(1))} if how.group(1) else \
        {"how": "a whole replace", "why": how.group(2)}


_CALL_ROUTES = {"create": "files.create", "update": "files.update", "batch_update": API_EDIT,
                "insert_comment": API_EDIT, "reply": API_EDIT, "delete_comment": API_EDIT}


def route_of(traffic: list[dict]) -> list[str]:
    """The writes a command made, in order, from the calls it made that Google did not refuse."""
    return [IN_PLACE_OF_CREATE if c.get("_answered_by") else _CALL_ROUTES[c["call"]]
            for c in traffic if c["call"] in _CALL_ROUTES and "error" not in c]


def last_export(traffic: list[dict]) -> str | None:
    """The last export a command read, when no write of its own came after it."""
    text = None
    for c in traffic:
        if c["call"] == "export" and "result" in c:
            text = c["result"]["text"]
        elif c["call"] in _CALL_ROUTES and "error" not in c:
            text = None
    return text


_WORD = re.compile(r"[A-Za-z0-9]{2,}")


def words_missing(doc: dict, export: str) -> list[str]:
    """The words of a Doc's text, runs of two or more letters and digits, that its export does not hold in the same
    order: none, when the two agree on the text both hold. Read without any function of md2gdoc."""
    have = _WORD.findall(export)
    at, missing = 0, []
    for word in _WORD.findall(doc_text(doc)[0]):
        try:
            at = have.index(word, at) + 1
        except ValueError:
            missing.append(word)
    return missing


def edit_outcome(entry: dict) -> str:
    """What became of an edit: applied, refused by Google, or not applicable."""
    if "not_applicable" in entry:
        return "not applicable"
    return "refused by Google" if "error" in entry else "applied"


# ---- live: everything below calls Google

def pool_dir() -> Path:
    """Where the test Docs' ids and the pacing file are kept: beside the profiles, never in the repository."""
    return md2gdoc.config_dir() / "roundtrip"


@contextlib.contextmanager
def _locked(path: Path):
    import fcntl

    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            f.seek(0)
            yield f
        finally:
            f.flush()  # what was written reaches the file before the next process may read it
            fcntl.flock(f, fcntl.LOCK_UN)


_ONE: list = []


def one_recorder() -> None:
    """Hold the lock one recorder command holds while it runs; a second one ends at once."""
    import fcntl

    pool_dir().mkdir(parents=True, exist_ok=True)
    f = open(pool_dir() / "recorder.lock", "a+", encoding="utf-8")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise SystemExit("record.py: another recorder command is running; one at a time") from None
    _ONE.append(f)  # held until the process ends


_AGAIN = (429, 500, 502, 503, 504)


def passing(e: Exception) -> str | None:
    """What kind of answer that may not come again an exception is: Google's 429 or 5xx, its rate limit as a 403,
    or no answer at all; None for an answer to the request itself, a 400 or a 404."""
    status = getattr(getattr(e, "resp", None), "status", None)
    if type(e).__name__ == "HttpError":
        limited = status == 403 and ("ateLimit" in str(e) or "quota" in str(e).lower())
        return f"HTTP {status}" if status in _AGAIN or limited else None
    if isinstance(e, (OSError, TimeoutError)) or "httplib2" in type(e).__module__ or "Transport" in type(e).__name__:
        return f"no answer ({type(e).__name__})"
    return None


class Live:
    """The calls to Google, the Docs API writes paced over every recorder process, all of them counted. One of the
    recorder's own calls is tried again on 429, 5xx or no answer, and `last_tries` says how often; a call md2gdoc
    makes is never tried again here (`again=False`): md2gdoc gets Google's answer as its own Drive would give it."""

    def __init__(self):
        self.d = md2gdoc.connect(None, login=False)  # no browser: a token that does not refresh stops the run
        self.calls: collections.Counter = collections.Counter()
        self.retries = 0
        self.created = 0
        self.last_export: dict[str, str] = {}
        self.last_tries: dict = {"n": 1, "failed": []}
        self.transients: list[dict] = []
        self.on_create = lambda: None  # a process of `--jobs` writes its count down here, for the parent
        self.made: list[str] = []  # the Docs this process created and has not trashed yet

    def _pace(self) -> None:
        """Wait for this process's turn to write to the Docs API. The time of the last write is in a file every
        recorder process reads; it is read and written under a lock, and written by a rename, so no process reads
        half of it."""
        path = pool_dir() / "pace"
        with _locked(pool_dir() / "pace.lock"):
            try:
                last = float(path.read_text(encoding="utf-8").strip() or 0)
            except (OSError, ValueError):
                last = 0.0
            wait = last + PACE - time.time()
            if wait > 0:
                time.sleep(wait)
            fresh = path.with_name(f"pace.{os.getpid()}")
            fresh.write_text(repr(time.time()), encoding="utf-8")
            os.replace(fresh, path)

    def call(self, name: str, fn, write: bool = False, again: bool = True):
        """`fn()` answered, or Unfinished. An HttpError that is Google's answer to the request itself (a 400, a 404)
        is raised as it is: for the tool it is something to observe. With `again=False` every exception is."""
        failed: list[str] = []
        self.last_tries = {"n": 0, "failed": failed}
        for attempt in range(TRIES):
            if write:
                self._pace()
            self.calls[name] += 1
            self.last_tries["n"] += 1
            try:
                return fn()
            except Exception as e:
                status = getattr(getattr(e, "resp", None), "status", None)
                if type(e).__name__ == "RefreshError":
                    raise Fatal(f"the token did not refresh ({e}); log in by hand, then run again") from None
                kind = passing(e)
                if kind is None and type(e).__name__ != "HttpError":
                    raise Fatal(f"{name}: {type(e).__name__}: {e}") from e
                if kind is None:
                    if write and failed:  # the first try may have been applied before its answer was lost
                        raise Unfinished(f"{name}: refused ({status}) on a second try of a write") from None
                    raise
                failed.append(kind)
                if not again:
                    raise
                self.retries += 1
                if attempt < TRIES - 1:
                    # to the real stderr: stdout and stderr may be md2gdoc's, being kept for the record
                    print(f"    {name}: {kind}, waiting {WAITS[attempt]}s", file=sys.__stderr__, flush=True)
                    time.sleep(WAITS[attempt])
        raise Unfinished(f"{name}: no answer after {TRIES} tries")

    # the Drive class's own methods, by the names the record uses for them
    def export(self, doc_id: str) -> str:
        return self.call("files.export", lambda: self.d.export(doc_id))

    def update(self, doc_id: str, markdown: str) -> int:
        return self.call("files.update", lambda: self.d.update(doc_id, markdown))

    def create(self, name: str, markdown: str) -> dict:
        made = self.call("files.create", lambda: self.d.create(name, markdown, None))
        self.created += 1
        self.made.append(made["doc_id"])
        self.on_create()
        return made

    def get_doc(self, doc_id: str) -> dict:
        return self.call("documents.get", lambda: self.d.get_doc(doc_id))

    def batch_update(self, doc_id: str, requests: list[dict], revision_id: str | None) -> dict:
        return self.call("documents.batchUpdate", lambda: self.d.batch_update(doc_id, requests, revision_id), True)

    def trash(self, doc_id: str) -> None:
        self.call("files.update (trash)", lambda: self.d.api.files().update(
            fileId=doc_id, body={"trashed": True}, fields="id", supportsAllDrives=True).execute())
        if doc_id in self.made:
            self.made.remove(doc_id)
            self.on_create()

    def sweep(self, doc_ids: list[str]) -> int:
        """Trash the Docs a recorder process of this run created and did not trash before it ended: these ids and
        no other Doc, whatever its name."""
        n = 0
        for doc_id in doc_ids:
            try:
                self.trash(doc_id)
                n += 1
            except Exception as e:
                if not _is_http(e):
                    raise
        return n

    def pool_doc(self, name: str) -> str:
        """The id of the reused test Doc of this name, made on first use; kept outside the repository."""
        with _locked(pool_dir() / "pool.lock"):
            path = pool_dir() / "pool.json"
            pool = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            doc_id = pool.get(name)
            if doc_id:
                try:
                    self.last_export[doc_id] = self.export(doc_id)
                    return doc_id
                except Exception as e:
                    if getattr(getattr(e, "resp", None), "status", None) != 404:
                        raise
            doc_id = self.create(name, "md2gdoc roundtrip: a test Doc, overwritten by tests/roundtrip/record.py\n")
            pool[name] = doc_id["doc_id"]
            path.write_text(json.dumps(pool, indent=1) + "\n", encoding="utf-8")
            return pool[name]

    def settle(self, doc_id: str, what: str, present: str | None = None, absent: str | None = None,
               differs_from: str | None = None, equals: str | None = None) -> tuple[str, dict]:
        """The export once it has settled after `what`: two reads GAP apart that agree and show what was written
        (`present` in it, `absent` not in it, other than `differs_from`, equal to `equals`); with nothing to look
        for, three reads that agree. Every read that was not the settled one is kept in `transients`."""
        checked = any(x is not None for x in (present, absent, differs_from, equals))
        need = 2 if checked else 3
        before, retries = self.last_export.get(doc_id), self.retries
        prev, same, reads, t0 = None, 0, [], time.time()
        for n in range(1, MAX_READS + 1):
            text = self.export(doc_id)
            reads.append((round(time.time() - t0, 1), text))
            same = same + 1 if text == prev else 1
            ok = ((present is None or present in text) and (absent is None or absent not in text)
                  and (differs_from is None or text != differs_from) and (equals is None or text == equals))
            if ok and same >= need:
                odd = [(i, at, t) for i, (at, t) in enumerate(reads, 1) if t != text]
                for i, at, t in odd:
                    self.transients.append({"after": what, "read": i, "of": n, "seconds_after_first_read": at,
                                            "text": t, "is_export_before": t == before})
                self.last_export[doc_id] = text
                return text, {"reads": n, "differing": len(odd), "tried_again": self.retries - retries,
                              "check": "the write is seen" if checked else "three equal reads"}
            prev = text
            time.sleep(GAP)
        for i, (at, t) in enumerate(reads, 1):
            self.transients.append({"after": what, "read": i, "of": MAX_READS, "seconds_after_first_read": at,
                                    "text": t, "is_export_before": t == before, "never_settled": True})
        raise Unfinished(f"the export did not settle in {MAX_READS} reads after {what}")


def _is_http(e: Exception) -> bool:
    return type(e).__name__ == "HttpError"


def _http(e: Exception, masker: Masker) -> dict:
    return {"status": getattr(getattr(e, "resp", None), "status", None), "message": masker.text(str(e))}


class Events:
    """The events of one case's layer, gathered while it runs and written with the case."""

    def __init__(self, live: Live, layer: str):
        self.live, self.layer, self.items = live, layer, []

    def add(self, kind: str, scenario: str, run: str, cause: str, **fields) -> None:
        fields.setdefault("acted", [])  # what md2gdoc did in the run that the result does not show
        self.items.append({"at": now(), "recorder": RECORDER, "layer": self.layer, "scenario": scenario, "run": run,
                           "kind": kind, "cause": cause, **fields})

    def reads(self, scenario: str, run: str, masker: Masker) -> None:
        """The reads of the export since the last call that were not the settled one, each an event."""
        for t in self.live.transients:
            saw = {"equals": "the export read before the write"} if t["is_export_before"] else \
                {"export": T(masker.text(t["text"]))}
            self.add("transient_read", scenario, run, "Google's answer: an export read while the Doc settled",
                     sent=f"files.export, read {t['read']} of {t['of']} after {t['after']}, "
                          f"{t['seconds_after_first_read']}s after the first", saw=saw,
                     did="nothing: the recorder read again" + ("; the export never settled"
                                                               if t.get("never_settled") else ""))
        self.live.transients.clear()


def make_doc_edit(live: Live, doc_id: str, doc: dict, edit: dict, masker: Masker) -> tuple[dict, str | None]:
    """One Doc edit through the Docs API on the Doc whose `documents.get` is `doc`: what was sent and what Google
    answered, then the settled export."""
    reqs, used = plan_doc_edit(doc, edit)
    if reqs is None:
        return {"not_applicable": used}, None
    entry: dict = {"used": used, "requests": reqs}
    try:
        live.batch_update(doc_id, reqs, doc.get("revisionId"))
    except Exception as e:
        if not _is_http(e):
            raise
        entry["error"] = _http(e, masker)
    entry["_tries"] = dict(live.last_tries)
    check = {} if "error" in entry else edit.get("check", {})
    text, how = live.settle(doc_id, "the Doc edit", present=check.get("present"), absent=check.get("absent"))
    entry["_settle"] = how
    return entry, text


def landed_in_doc(entry: dict, before: dict, after: dict) -> dict:
    """`landed` of a Doc edit that was sent: where it landed, between the two masked `documents.get`. A refused
    edit sent nothing that was applied."""
    return doc_landing(before, after, entry["used"], [] if "error" in entry else entry["requests"])


def edits_of(case: dict, side: str, footer: bool = False) -> list[dict]:
    """A case's edits of one side; with the footer on, for a case of the sample, the footer's own edits too."""
    more = {"doc_edits": cases_mod.FOOTER_DOC_EDITS, "file_edits": cases_mod.FOOTER_FILE_EDITS}[side]
    return case[side] + (more if footer and case["id"] in cases_mod.FOOTER_SAMPLE else [])


def _did(command: dict | None) -> dict | str:
    if not command:
        return "no md2gdoc command ran"
    return {k: command[k] for k in ("argv", "exit", "stdout", "stderr", "crash") if k in command}


def agreed(values: list) -> int | None:
    """The first of the values that another one equals, by its place; None when no two agree."""
    seen = [digest(v) for v in values]
    return next((i for i, d in enumerate(seen) if seen.count(d) > 1), None)


def settle_runs(values: list[tuple[str, dict]], again, events: Events, scenario: str) -> tuple[dict | None, int]:
    """The value two runs of a scenario agree on, running it again (`again()` gives (run's name, value)) up to
    EXTRA_RUNS times while no two do; every run that gave something else becomes an event. Returns the value, or
    None when no two runs agreed, and how many runs it took."""
    while agreed([v for _, v in values]) is None and len(values) < 2 + EXTRA_RUNS:
        values.append(again())
    at = agreed([v for _, v in values])
    for n, (run, value) in enumerate(values):
        if at is not None and digest(value) == digest(values[at][1]):
            continue
        base = values[at][1] if at is not None else values[0][1]
        differs = differences(base, value) if n or at is not None else []
        cause = cause_of(base, value) if at is not None else \
            "not known: no two runs of the scenario agree, so there is no result to compare a run with"
        events.add("run_differs" if at is not None else "no_two_runs_agree", scenario, run, cause,
                   sent=value.get("edit", {}).get("kind", scenario), places=places(differs)[:40],
                   saw=value, did=_did(value.get("sync") or value.get("command")),
                   acted=acted(value, values[at][1] if at is not None else None),
                   start=value.get("_start", {}).get("how"))
    return (values[at][1] if at is not None else None), len(values)


# ---- the raw layer

class RawRun:
    """One run of a case on the raw layer, on a reused Doc: the import and its export, then each Doc edit on a
    fresh import."""

    def __init__(self, live: Live, case: dict, slot: int, name: str, events: Events):
        self.live, self.case, self.name, self.events = live, case, name, events
        self.doc_id = live.pool_doc(RAW_NAME.format(slot))
        self.first: dict | None = None
        self.first_text: str | None = None
        self.unused: tuple | None = None  # a fresh import no edit has touched yet

    def _import(self, scenario: str) -> tuple[dict, dict, Masker]:
        """A fresh import: (what the record keeps of it, the `documents.get` as Google gave it, its masker). The
        export is read as settled once it is no longer the one read before the import, unless the edit before it
        left the export as the import's."""
        live, doc_id = self.live, self.doc_id
        before = live.last_export.get(doc_id)
        live.update(doc_id, self.case["markdown"])
        tries = dict(live.last_tries)
        text, how = live.settle(doc_id, "the import", differs_from=before if before != self.first_text else None)
        masker = Masker()
        masker.learn_doc(doc_id)
        doc = live.get_doc(doc_id)
        state = {"export": T(masker.text(text)), "documents.get": slim_doc(doc, masker), "_settle": how,
                 "_tries": tries}
        for _ in range(3):  # a read that still shows the Doc before the import is read again
            if self.first is None or digest(state) == digest(self.first):
                break
            time.sleep(GAP)
            masker = Masker()
            masker.learn_doc(doc_id)
            doc = live.get_doc(doc_id)
            state = {"export": T(masker.text(live.settle(doc_id, "the import")[0])),
                     "documents.get": slim_doc(doc, masker), "_settle": how, "_tries": tries}
        self.events.reads(scenario, self.name, masker)
        return state, doc, masker

    def start(self) -> dict:
        """The first import. The reused Doc first takes a text no case holds, so the case's first export is never
        taken for what the Doc held before it."""
        self.live.update(self.doc_id, BETWEEN)
        self.live.settle(self.doc_id, "the text between two runs", present=BETWEEN.strip())
        self.live.transients.clear()
        self.first = self.first_text = None
        state, doc, masker = self._import("import")
        self.first, self.first_text, self.unused = state, self.live.last_export[self.doc_id], (state, doc, masker)
        return {"route": [ROUTES["update"]], **state}

    def edit(self, edit: dict) -> dict:
        scenario = f"edits/{edit['id']}"
        state, doc, masker = self.unused or self._import(scenario)
        self.unused = None
        entry: dict = {"edit": edit, "before_equals_import": digest(state) == digest(self.first)}
        if not entry["before_equals_import"]:
            entry["before"] = state
        made, text = make_doc_edit(self.live, self.doc_id, doc, edit, masker)
        entry.update(made)
        entry["route"] = [ROUTES["update"]] + ([] if text is None else [API_REFUSED if "error" in made else API_EDIT])
        if text is None:
            self.unused = (state, doc, masker)
        else:
            entry["after"] = {"export": T(masker.text(text)),
                              "documents.get": slim_doc(self.live.get_doc(self.doc_id), masker)}
            entry["landed"] = landed_in_doc(entry, state["documents.get"], entry["after"]["documents.get"])
        self.events.reads(scenario, self.name, masker)
        print(f"    raw {self.case['id']} {self.name} {edit['id']}", flush=True)
        return entry


def raw_case(live: Live, case: dict, slot: int, events: Events, once: bool = False) -> tuple[dict | None, dict]:
    """The raw layer of a case: two runs, then each scenario two runs did not agree on run again. Returns what was
    observed, None when a scenario stayed unstable, and how the runs went. `once` makes one run, for `drift`."""
    runs, times, results = [], [], collections.defaultdict(list)
    for name in ("A",) if once else ("A", "B"):
        t0, run = now(), RawRun(live, case, slot, name, events)
        results["import"].append((name, run.start()))
        for edit in case["doc_edits"]:
            results[f"edits/{edit['id']}"].append((name, run.edit(edit)))
        runs.append(run)
        times.append({"started": t0, "finished": now()})
    last = runs[-1]
    observed: dict = {"route": ROUTES["update"], "edits": {}}
    how: dict = {"scenarios": len(results), "agreed_in_two_runs": 0, "runs_of_the_others": {}, "unstable": []}
    by_id = {e["id"]: e for e in case["doc_edits"]}
    for key, values in results.items():
        if once:
            value, n = values[0][1], 2
        elif key == "import":
            value, n = settle_runs(values, lambda: (f"{last.name}, again", last.start()), events, key)
        else:
            edit = by_id[key.split("/")[1]]
            value, n = settle_runs(values, lambda: (f"{last.name}, again", last.edit(edit)), events, key)
        how["agreed_in_two_runs"] += n == 2
        if n > 2:
            how["runs_of_the_others"][key] = n
        if value is None:
            how["unstable"].append(key)
        elif key == "import":
            observed["import"] = value
        else:
            observed["edits"][key.split("/")[1]] = value
    how["times"] = times
    return observed, how  # a scenario that stayed unstable is left out of `observed` and named in `how`


def raw_create_run(live: Live, case: dict, events: Events, name: str) -> dict:
    """The import alone through files.create, on a Doc made for it and trashed."""
    made = live.create(CREATE_NAME, case["markdown"])
    try:
        masker = Masker()
        masker.learn_doc(made["doc_id"])
        text, how = live.settle(made["doc_id"], "files.create")
        events.reads("import", name, masker)
        return {"route": ROUTES["create"], "import": {"route": [ROUTES["create"]], "export": T(masker.text(text)),
                                                      "documents.get": slim_doc(live.get_doc(made["doc_id"]), masker),
                                                      "_settle": how}}
    finally:
        live.trash(made["doc_id"])


# ---- the tool layer

class Proxy:
    """Stands where md2gdoc's Drive stands and passes every call to the real one, keeping the call and its answer.
    No call is tried again: an error is md2gdoc's to meet, and `passing` lists the ones that may not come again.
    With `on`, a Doc that exists, `create` is answered by files.update on that Doc, so no Doc is created."""

    def __init__(self, live: Live, masker: Masker, on: str | None = None):
        self.live, self.masker, self.on = live, masker, on
        self.traffic: list[dict] = []
        self.doc_id: str | None = on
        self.writes: list[tuple[str, object]] = []  # what was written to the Doc, as sent, for a reset
        self.passing: list[dict] = []

    def _do(self, call: str, args: dict, fn, name: str, write: bool = False, shape=lambda r: r, **more):
        shown = self.masker.mask(args)
        if "doc_id" in shown:
            shown["doc_id"] = "DOC"
        try:
            if write:
                self.live._pace()
        except Exception as e:
            raise RecorderFault(f"pacing a write: {type(e).__name__}: {e}") from e
        try:
            r = self.live.call(name, fn, False, again=False)
        except Exception as e:
            kind = passing(e)
            if _is_http(e):
                self.traffic.append({"call": call, "args": shown, "error": _http(e, self.masker), "_tries": 1})
            if kind:
                self.passing.append({"call": call, "kind": kind, "message": self.masker.text(str(e))[:300]})
            raise
        try:
            self.traffic.append({"call": call, "args": shown, "result": self.masker.mask(shape(r)), "_tries": 1,
                                 **more})
        except Exception as e:
            raise RecorderFault(f"keeping the answer to {call}: {type(e).__name__}: {e}") from e
        return r

    def take(self) -> list[dict]:
        out, self.traffic = self.traffic, []
        return out

    def create(self, name, markdown, folder):
        d = self.live.d

        def shape(r):
            self.doc_id = r["doc_id"]
            self.masker.learn_doc(r["doc_id"])
            self.writes.append(("update", markdown))
            return {**r, "version": "VERSION"}

        def in_place():
            d.update(self.on, markdown)
            return d.lookup(self.on)

        args = {"name": name, "markdown": T(markdown), "folder": folder}
        if self.on:
            return self._do("create", args, in_place, "files.update (for init's files.create)", shape=shape,
                            _answered_by=IN_PLACE_OF_CREATE)
        made = self._do("create", args, lambda: d.create(name, markdown, folder), "files.create", shape=shape)
        self.live.created += 1
        self.live.made.append(made["doc_id"])
        self.live.on_create()
        return made

    def export(self, doc_id):
        return self._do("export", {"doc_id": doc_id}, lambda: self.live.d.export(doc_id), "files.export", shape=T)

    def update(self, doc_id, markdown):
        r = self._do("update", {"doc_id": doc_id, "markdown": T(markdown)},
                     lambda: self.live.d.update(doc_id, markdown), "files.update", shape=lambda r: "VERSION")
        self.writes.append(("update", markdown))
        return r

    def version(self, doc_id):
        return self._do("version", {"doc_id": doc_id}, lambda: self.live.d.version(doc_id), "files.get",
                        shape=lambda r: "VERSION")

    def get_doc(self, doc_id, comments=False):
        return self._do("get_doc", {"doc_id": doc_id, "comments": comments},
                        lambda: self.live.d.get_doc(doc_id, comments), "documents.get",
                        shape=lambda r: {"documents.get": slim_doc(r, self.masker)})

    def batch_update(self, doc_id, requests, revision_id=None):
        r = self._do("batch_update", {"doc_id": doc_id, "requests": requests, "revision_id": revision_id},
                     lambda: self.live.d.batch_update(doc_id, requests, revision_id), "documents.batchUpdate",
                     write=True)
        self.writes.append(("batch_update", copy.deepcopy(requests)))
        return r

    def insert_comment(self, doc_id, start, end, content):
        return self._do("insert_comment", {"doc_id": doc_id, "start": start, "end": end, "content": content},
                        lambda: self.live.d.insert_comment(doc_id, start, end, content), "documents.batchUpdate",
                        write=True)

    def reply(self, doc_id, comment_id, content):
        return self._do("reply", {"doc_id": doc_id, "comment_id": comment_id, "content": content},
                        lambda: self.live.d.reply(doc_id, comment_id, content), "documents.batchUpdate", write=True)

    def delete_comment(self, doc_id, comment_id):
        return self._do("delete_comment", {"doc_id": doc_id, "comment_id": comment_id},
                        lambda: self.live.d.delete_comment(doc_id, comment_id), "documents.batchUpdate", write=True)

    def lookup(self, doc_id):
        return self._do("lookup", {"doc_id": doc_id}, lambda: self.live.d.lookup(doc_id), "files.get",
                        shape=lambda r: {**r, "version": "VERSION"})


class Interrupted(Exception):
    """A scenario in which md2gdoc met an answer of Google's that may not come again; it is run again."""


class ToolRun:
    """One run of a case on the tool layer, in a temporary folder of its own, on one Doc: the Doc md2gdoc's own
    `init` creates. Each scenario after the first starts from a reset: the Doc given again what `init` wrote to it,
    the file and the state file put back byte for byte as `init` left them."""

    def __init__(self, live: Live, case: dict, name: str, events: Events):
        self.live, self.case, self.name, self.events = live, case, name, events
        self.tmp = Path(tempfile.mkdtemp(prefix="md2gdoc-roundtrip-")).resolve()
        self.md = self.tmp / FILE_NAME
        self.doc_id: str | None = None
        self.clock: str | None = None  # the time md2gdoc's footer takes in the next command; None, the real one
        self.base: dict[str, dict] = {}  # by part, `plain` (--no-footer) or `footer`: the state right after init

    def close(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)
        if self.doc_id:
            self.live.trash(self.doc_id)
            self.doc_id = None

    def masker(self, part: str) -> Masker:
        m = Masker((str(self.tmp), "TMP"), (str(ROOT), "REPO"), (str(Path.home()), "HOME"), shape=part == "footer")
        if self.doc_id:
            m.learn_doc(self.doc_id)
        return m

    def command(self, argv: list[str], proxy: Proxy) -> dict:
        """One md2gdoc command through the proxy, in the run's folder, as the record keeps it."""
        back, real = os.getcwd(), md2gdoc.footer_now
        if self.clock is not None:
            md2gdoc.footer_now = lambda md, link: [md2gdoc.FOOTER_MARK + self.clock, *real(md, link)[1:]]
        try:
            os.chdir(self.tmp)
            r = run_tool(argv, proxy)
        finally:
            os.chdir(back)
            md2gdoc.footer_now = real
        m = proxy.masker
        traffic = proxy.take()
        cmd = {"argv": r["argv"], "exit": r["exit"], "stdout": T(m.text(r["stdout"])),
               "stderr": T(m.text(r["stderr"])), "route": route_of(traffic), "traffic": traffic}
        wrote = wrote_of(r["stdout"])
        if wrote:
            cmd["wrote"] = wrote
        if "crash" in r:
            cmd["crash"] = m.mask(r["crash"])
        return cmd

    def file(self, masker: Masker) -> dict:
        return T(masker.text(self.md.read_bytes().decode("utf-8", errors="surrogateescape")))

    def init(self, part: str) -> dict:
        """`init` on the case's file, with `--no-footer` for the part `plain`. The run's first `init` creates its
        Doc; a later one, for the other part, has its files.create answered by files.update on that Doc."""
        live, masker = self.live, self.masker(part)
        proxy = Proxy(live, masker, on=self.doc_id)
        self.clock = CLOCK["init"] if part == "footer" else None
        self.md.write_bytes(self.case["markdown"].encode("utf-8"))
        md2gdoc.state_path(self.md).unlink(missing_ok=True)
        command = self.command(["init", FILE_NAME, "--name", TOOL_NAME] + ([] if part == "footer" else ["--no-footer"]),
                               proxy)
        self.doc_id = self.doc_id or proxy.doc_id
        init: dict = {"command": command, "file_after": self.file(masker), "state": stored_state(self.md, masker)}
        if proxy.passing:
            self.events.add("error_in_command", f"{part}/init", self.name,
                            "Google's answer: " + proxy.passing[0]["kind"],
                            sent=proxy.passing, saw=proxy.passing[0]["message"], did=_did(command))
            raise Interrupted(f"init met {proxy.passing[0]['kind']}")
        if not proxy.doc_id or command["exit"] != 0:
            init["init_failed"] = True
            return init
        ok = part == "footer" and md2gdoc.FOOTER_LABEL in init["file_after"]["text"]
        text, how = live.settle(self.doc_id, "init", present=md2gdoc.FOOTER_LABEL if ok else None)
        doc = live.get_doc(self.doc_id)
        init.update({"export_after": T(masker.text(text)), "documents.get": slim_doc(doc, masker), "_settle": how})
        self.events.reads(f"{part}/init", self.name, masker)
        self.base[part] = {"file": self.md.read_bytes(), "state": md2gdoc.state_path(self.md).read_bytes(),
                           "export": text, "doc": doc, "slim": init["documents.get"], "writes": proxy.writes,
                           "init": init}
        return init

    def reset(self, part: str, masker: Masker, scenario: str) -> tuple[dict, dict, dict]:
        """The Doc, the file and the state file as `init` left them: (how it went, the Doc's `documents.get` as
        Google gives it, the same as the record keeps it). The Doc takes again every write `init` made, the first as
        files.update; its export must then be the one read after `init`."""
        live, base = self.live, self.base[part]
        for kind, sent in base["writes"]:
            if kind == "update":
                live.update(self.doc_id, sent)
            else:
                live.batch_update(self.doc_id, sent, None)
        try:
            _, how = live.settle(self.doc_id, "the reset", equals=base["export"])
        except Unfinished:
            self.events.reads(scenario, self.name, masker)
            raise Unfinished(f"{scenario}: after a reset the export is not the one read after init") from None
        for n in range(4):  # a read that still shows the Doc before the reset is read again
            doc = live.get_doc(self.doc_id)
            slim = slim_doc(doc, self.masker(part))
            if digest(slim) == digest(base["slim"]):
                break
            time.sleep(GAP)
        self.md.write_bytes(base["file"])
        md2gdoc.state_path(self.md).write_bytes(base["state"])
        self.events.reads(scenario, self.name, masker)
        return {"how": "reset", "writes": ["files.update" if k == "update" else API_EDIT for k, _ in base["writes"]],
                "_settle": how}, doc, slim

    def scenario(self, part: str, key: str, fresh: bool) -> dict:
        """One scenario from the state right after `init`: `sync` again; or a Doc edit, then `sync`; or a file
        edit, then `sync`. `fresh` says nothing came between `init` and it, so nothing is reset."""
        live, base, masker = self.live, self.base[part], self.masker(part)
        proxy = Proxy(live, masker, on=self.doc_id)
        self.clock = CLOCK["later"] if part == "footer" else None
        if fresh:
            start, doc, slim = {"how": "init, nothing in between"}, base["doc"], base["slim"]
        else:
            start, doc, slim = self.reset(part, masker, key)
        masker.mask(doc)  # the Doc's ids in the order the reset's Doc has them, as the scenario's masks
        out: dict = {"_start": start,
                     "before_equals_init": digest(renumbered(slim)) == digest(renumbered(base["slim"]))}
        if not out["before_equals_init"]:
            out["before"] = {"documents.get": slim}
            self.events.add("reset_differs", key, self.name, "Google's answer: the Doc after a reset",
                            sent="every write init made, again", places=places(differences(base["slim"], slim))[:40],
                            saw="the export read after init, and another `documents.get`: `before` in the scenario",
                            did="no md2gdoc command had run")
        side, _, edit_id = key.partition("/")
        if key == "sync_again":
            before = self.md.read_bytes()
            sync = self.command(["sync", FILE_NAME], proxy)
            out.update({"command": sync, "reports_in_sync": sync["stdout"]["text"].startswith("in sync"),
                        "file_changed": self.md.read_bytes() != before, "file_after": self.file(masker),
                        "state_after": stored_state(self.md, masker)})
        else:
            edit = next(e for e in edits_of(self.case, side, part == "footer") if e["id"] == edit_id)
            out["edit"] = edit
            done = True
            if side == "doc_edits":
                made, text = make_doc_edit(live, self.doc_id, doc, edit, masker)
                out.update(made)
                done = text is not None
                if done:
                    out["export_after_edit"] = T(masker.text(text))
                    out["documents.get_after_edit"] = {"documents.get": slim_doc(live.get_doc(self.doc_id), masker)}
                    out["landed"] = landed_in_doc(out, slim,
                                                  out["documents.get_after_edit"]["documents.get"])
            else:
                was = self.md.read_bytes().decode("utf-8", errors="surrogateescape")
                new, why = apply_file_edit(was, edit)
                done = new is not None
                if done:
                    self.md.write_bytes(new.encode("utf-8", errors="surrogateescape"))
                    out["file_before_sync"] = self.file(masker)
                    out["landed"] = landing(paragraphs(masker.text(was)), paragraphs(out["file_before_sync"]["text"]))
                else:
                    out["not_applicable"] = why
            if done:
                out["sync"] = self.command(["sync", FILE_NAME], proxy)
                out["file_after"] = self.file(masker)
                out["state_after"] = stored_state(self.md, masker)
                text, how = live.settle(self.doc_id, "sync")
                out.update({"export_after": T(masker.text(text)),
                            "documents.get": slim_doc(live.get_doc(self.doc_id), masker), "_settle": how})
                read = last_export(out["sync"]["traffic"])
                if read is not None:
                    out["tool_last_read_equals_settled"] = read == out["export_after"]["text"]
                mine = [] if side != "doc_edits" else [API_REFUSED if "error" in out else API_EDIT]
                out["route"] = base["init"]["command"]["route"] + mine + out["sync"]["route"]
        self.events.reads(key, self.name, masker)
        if proxy.passing:
            command = out.get("sync") or out.get("command")
            self.events.add("error_in_command", key, self.name, "Google's answer: " + proxy.passing[0]["kind"],
                            sent=proxy.passing, saw=proxy.passing[0]["message"], did=_did(command))
            raise Interrupted(f"{key} met {proxy.passing[0]['kind']}")
        print(f"    tool {self.case['id']} {self.name} {part} {key}", flush=True)
        return out

    def attempt(self, part: str, key: str, fresh: bool = False) -> dict:
        """A scenario, run again from a reset while md2gdoc meets an answer that may not come again."""
        for n in range(1 + EXTRA_RUNS):
            try:
                return self.scenario(part, key, fresh and n == 0)
            except Interrupted as e:
                print(f"    tool {self.case['id']} {self.name} {part} {key}: {e}; run again", flush=True)
        raise Unfinished(f"{key}: md2gdoc met an error of Google's in each of {1 + EXTRA_RUNS} runs")


def scenario_keys(case: dict, edits: bool = True, footer: bool = False) -> list[str]:
    if not edits:
        return ["sync_again"]
    return ["sync_again"] + [f"doc_edits/{e['id']}" for e in edits_of(case, "doc_edits", footer)] \
        + [f"file_edits/{e['id']}" for e in edits_of(case, "file_edits", footer)]


def first_keys(case: dict) -> tuple[str, str]:
    """The scenario each of the two runs makes right after `init`, with no reset: another one in each run, and
    another pair from case to case, so over the cases every kind of scenario is run on a newly created Doc in one
    run and on a reset Doc in the other."""
    keys = scenario_keys(case)
    at = list(cases_mod.BY_ID).index(case["id"]) % len(keys)
    return keys[at], keys[(at + len(keys) // 2) % len(keys)]


def _observed(route: str, init: dict, values: dict) -> dict:
    out: dict = {"route": route, "init": init, "init_failed": bool(init.get("init_failed")),
                 "sync_again": values.get("sync_again"), "doc_edits": {}, "file_edits": {}}
    for key, value in values.items():
        side, _, edit_id = key.partition("/")
        if edit_id and value is not None:  # None: a scenario no two runs agreed on, named in `agreement`
            out[side][edit_id] = value
    return out


PLAIN_ROUTE = "md2gdoc: init --no-footer (files.create), then sync"
FOOTER_ROUTE = f"md2gdoc: init, the footer on ({IN_PLACE_OF_CREATE}), then sync"


def neutral(node, shape: str):
    """An observation with the document id's mask replaced by one word, so two Docs' runs can be compared."""
    if isinstance(node, dict):
        return {k: neutral(v, shape) for k, v in node.items()}
    if isinstance(node, list):
        return [neutral(v, shape) for v in node]
    if isinstance(node, str):
        return node.replace(shape.replace("_", "\\_"), "DOC").replace(shape, "DOC")
    return node


def tool_inits(live: Live, case: dict, events: Events, runs: list[ToolRun]) -> dict:
    """Two runs whose `init --no-footer` agree, each on the Doc its `init` created; a third Doc is created only
    when the first two inits differ. The runs are added to `runs` as they are made, so the caller trashes them."""
    def one(name: str) -> tuple[ToolRun, dict]:
        run = ToolRun(live, case, name, events)
        runs.append(run)
        try:
            return run, run.init("plain")
        except Interrupted as e:
            raise Unfinished(f"init: {e}") from None

    made = [one("A"), one("B")]
    if digest(made[0][1]) != digest(made[1][1]):
        made.append(one("C"))
    at = agreed([init for _, init in made])
    for n, (run, init) in enumerate(made):
        if at is None or digest(init) != digest(made[at][1]):
            base = made[at][1] if at is not None else made[0][1]
            differs = differences(base, init)
            events.add("run_differs" if at is not None else "no_two_runs_agree", "init", run.name,
                       cause_of(base, init) if at is not None else "not known: no two runs of `init` agree",
                       sent="init --no-footer", places=places(differs)[:40], saw=init, did=_did(init["command"]),
                       acted=acted(init, made[at][1] if at is not None else None), start="a newly created Doc")
    if at is None:
        raise Unfinished("init: no two of three runs agree")
    good = [run for run, init in made if digest(init) == digest(made[at][1])][:2]
    for run, _ in made:
        if run not in good:
            run.close()
    runs[:] = good
    return made[at][1]


def tool_case(live: Live, case: dict, events: Events, footer_events: Events, once: bool = False,
              on_plain=lambda observed, how: None) -> dict:
    """The tool layer of a case. Returns {"tool": (observed, how), "tool_footer": body or None}; `on_plain` is
    given the part without the footer as soon as it is done, so a fault in the footer-on part does not lose it."""
    runs: list[ToolRun] = []
    try:
        if once:
            run = ToolRun(live, case, "A", events)
            runs.append(run)
            try:
                init = run.init("plain")
            except Interrupted as e:
                raise Unfinished(f"init: {e}") from None
        else:
            init = tool_inits(live, case, events, runs)
        how: dict = {"scenarios": 1, "agreed_in_two_runs": 1, "runs_of_the_others": {}, "unstable": [], "times": []}
        if init.get("init_failed"):
            on_plain(_observed(PLAIN_ROUTE, init, {}), how)
            return {"tool": (_observed(PLAIN_ROUTE, init, {}), how), "tool_footer": None}
        keys, firsts = scenario_keys(case), first_keys(case)
        results: dict = {key: [] for key in keys}
        for run, first in zip(runs, firsts):
            t0 = now()
            for key in [first] + [k for k in keys if k != first]:
                results[key].append((run.name, run.attempt("plain", key, fresh=key == first)))
            how["times"].append({"started": t0, "finished": now()})
        last, values = runs[-1], {}
        for key in keys:
            if once:
                value, n = results[key][0][1], 2
            else:
                value, n = settle_runs(results[key], lambda: (f"{last.name}, again", last.attempt("plain", key)),
                                       events, key)
            how["scenarios"] += 1
            how["agreed_in_two_runs"] += n == 2
            if n > 2:
                how["runs_of_the_others"][key] = n
            if value is None:
                how["unstable"].append(key)
            values[key] = value
        how["first_after_init"] = {run.name: {"scenario": first, "agreed_with_the_reset_run": first
                                              not in how["runs_of_the_others"]}
                                   for run, first in zip(runs, firsts)}
        plain = _observed(PLAIN_ROUTE, init, values)
        on_plain(plain, how)
        return {"tool": (plain, how), "tool_footer": tool_footer(live, case, runs, footer_events)}
    finally:
        for run in runs:
            run.close()


def tool_footer(live: Live, case: dict, runs: list[ToolRun], events: Events) -> dict:
    """The footer on, as md2gdoc has it by default, on each run's Doc: `init`, `sync` again and, for a case of the
    sample, every edit. The two Docs' ids differ and md2gdoc's write path depends on the id, so the two runs need
    not agree: both are kept, each with its id's shape. A scenario the two disagree on is run again on each Doc
    until two runs on that Doc agree."""
    keys = scenario_keys(case, edits=case["id"] in cases_mod.FOOTER_SAMPLE, footer=True)
    out: dict = {"route": FOOTER_ROUTE, "sample": case["id"] in cases_mod.FOOTER_SAMPLE, "clock": dict(CLOCK),
                 "runs": []}
    shapes = [id_shape(run.doc_id) for run in runs]
    for run in runs:
        run.events = events
    inits, results, times = [], {key: [] for key in keys}, []
    for run in runs:
        t0 = now()
        for n in range(1 + EXTRA_RUNS):
            try:
                inits.append(run.init("footer"))
                break
            except Interrupted:
                continue
        else:
            raise Unfinished("init with the footer on met an error of Google's in every run")
        if not inits[-1].get("init_failed"):
            for key in keys:
                results[key].append([(run.name, run.attempt("footer", key, fresh=key == "sync_again"))])
        times.append({"started": t0, "finished": now()})
    again: dict = {}
    unsettled: list[str] = []
    if len(runs) == 2:
        for key, (a, b) in ((k, v) for k, v in results.items() if len(v) == 2):
            if digest(neutral(a[0][1], shapes[0])) == digest(neutral(b[0][1], shapes[1])):
                continue
            for run, values in zip(runs, (a, b)):
                values.append((f"{run.name}, again", run.attempt("footer", key)))
                value, n = settle_runs(values, lambda: (f"{run.name}, again", run.attempt("footer", key)), events,
                                       f"{run.name}: {key}")
                again[f"{run.name}: {key}"] = n
                if value is None:  # kept as the run's first gave it, and said
                    unsettled.append(f"{run.name}: {key}")
                values[:] = [(run.name, value if value is not None else values[0][1])]
    for n, run in enumerate(runs):
        values = {key: v[n][0][1] for key, v in results.items() if len(v) > n}
        out["runs"].append({"run": run.name, "id_shape": shapes[n], **times[n],
                            "observed": _observed(FOOTER_ROUTE, inits[n], values)})
    if len(runs) == 2:
        differs = differences(neutral(out["runs"][0]["observed"], shapes[0]),
                              neutral(out["runs"][1]["observed"], shapes[1]))
        out.update({"differ": bool(differs), "differences": differs[:60], "runs_again": again,
                    "no_two_runs_agreed": unsettled})
    return out


def tool_fresh(live: Live, case: dict, events: Events) -> dict:
    """The scenarios of FRESH_SCENARIOS, each on a Doc of its own that `init` has just created, compared with what
    the record holds for the same scenario from a reset Doc; and, for a case of FRESH_FOOTER_SAMPLE, the scenarios
    of FRESH_FOOTER_SCENARIOS with the footer on, where this `init` creates the Doc itself, compared with each of
    the two footer-on runs, the id's mask taken out of both."""
    rec = load_record(case["id"]) or {}
    out: dict = {"route": "md2gdoc: init (files.create) for every scenario, then sync", "observed": {}}
    todo = [("plain", key) for key in cases_mod.FRESH_SCENARIOS if key in scenario_keys(case)]
    if case["id"] in cases_mod.FRESH_FOOTER_SAMPLE:
        todo += [("footer", key) for key in cases_mod.FRESH_FOOTER_SCENARIOS if key in scenario_keys(case)]
    for part, key in todo:
        run = ToolRun(live, case, "fresh", events)
        try:
            for n in range(1 + EXTRA_RUNS):
                try:
                    init = run.init(part)
                    break
                except Interrupted:
                    run.close()
                    run = ToolRun(live, case, "fresh", events)
            else:
                raise Unfinished("init met an error of Google's in every run")
            value = None if init.get("init_failed") else run.attempt(part, key, fresh=True)
            shape = id_shape(run.doc_id) if run.doc_id else ""
        finally:
            run.close()
        side, _, edit_id = key.partition("/")
        if part == "plain":
            seen = [rec["tool"]["observed"]] if "tool" in rec else []
        else:
            seen = [neutral(r["observed"], r["id_shape"]) for r in rec.get("tool_footer", {}).get("runs", [])]
            init, value = neutral(init, shape), neutral(value, shape)
        entry: dict = {"at": now(), "compared": bool(seen)}
        if part == "footer":  # with the footer on the id's shape decides what md2gdoc sends: a difference from
            entry["id_shape"] = shape  # both recorded runs may be this Doc's id and not the reset
        each = []
        for one in seen:
            was = one[side].get(edit_id) if edit_id else one.get(key)
            # with the footer on, the recorded `init` did not create its Doc: its first call is not compared
            ours, theirs = (init, one["init"]) if part == "plain" else (_but_create(init), _but_create(one["init"]))
            if part == "footer" and was is not None and value is not None:  # `route` opens with init's
                was, got = {k: v for k, v in was.items() if k != "route"}, \
                    {k: v for k, v in value.items() if k != "route"}
            else:
                got = value
            each.append(differences(theirs, ours, "/init") + (
                differences(was, got, f"/{key}") if was is not None and got is not None else []))
        if seen:
            differs = min(each, key=len)
            entry.update({"equals_the_reset_result": not differs, "differences": differs[:40]})
        if not entry.get("equals_the_reset_result"):
            entry["init"], entry["scenario"] = init, value
        out["observed"][key if part == "plain" else f"footer/{key}"] = entry
    return out


def _but_create(init: dict) -> dict:
    """An `init` without what says how its `create` was answered, and without the route that follows from it."""
    out = copy.deepcopy(init)
    out["command"].pop("route", None)
    for call in out["command"]["traffic"]:
        call.pop("_answered_by", None)
    return out


# ---- the commands

def sections_of(case: dict, layer: str, route: str, fresh: bool) -> list[str]:
    """The sections a run asked for this way writes for a case."""
    if fresh:
        return ["tool_fresh"] if "tool" in case["layers"] else []
    if route == "create":
        return ["raw_create"] if "raw" in case["layers"] and layer in ("raw", "both") else []
    out = ["raw"] if layer in ("raw", "both") and "raw" in case["layers"] else []
    return out + (["tool", "tool_footer"] if layer in ("tool", "both") and "tool" in case["layers"] else [])


def _body(observed: dict, how: dict) -> dict:
    return {"route": observed["route"], "runs": how.pop("times"), "digest": digest(observed), "agreement": how,
            "observed": observed}


def drift_of(rec: dict, section: str, got) -> list[str]:
    """Every place one more run of a section differs from the record."""
    if section == "tool_footer":
        new = neutral(got["runs"][0]["observed"], got["runs"][0]["id_shape"])
        each = [differences(neutral(r["observed"], r["id_shape"]), new) for r in rec[section]["runs"]]
        return min(each, key=len) if each else ["no run recorded"]
    return differences(compared(rec[section]["observed"]), compared(got))


def work(ids: list[str], layer: str, route: str, slot: int, drift: bool, fresh: bool,
         report_to: Path | None = None) -> dict:
    """Record (or, for `drift`, only compare) the cases named; returns the report the parent process joins. With
    `report_to` the report so far is written there after every Doc created and every section, so a process that
    ends with an error still says what it created and what it wrote."""
    live = Live()
    report: dict = {"cases": {}, "drift": {}, "events": 0}

    def so_far() -> dict:
        report.update({"calls": dict(live.calls), "retries": live.retries, "created": live.created,
                       "left": list(live.made)})
        if report_to is not None:
            report_to.write_text(json.dumps(report), encoding="utf-8")
        return report

    live.on_create = so_far

    def done(case: dict, section: str, body: dict | None, how: dict | None, events: Events, t0: float) -> None:
        label = f"{case['id']} {section}"
        if drift:
            rec = load_record(case["id"])
            if not rec or section not in rec:
                print(f"{label}: not recorded, so nothing to compare", flush=True)
            elif body is not None:
                report["drift"][label] = drift_of(rec, section, body if section == "tool_footer" else body["observed"])
                print(f"{label}: {len(report['drift'][label])} differences from the record", flush=True)
            return
        # a section is written with the scenarios that agreed; only one whose single scenario did not is left out
        unstable = how["unstable"] if body is None else \
            body.get("agreement", {}).get("unstable", []) + body.get("no_two_runs_agreed", [])
        status = "unstable" if unstable else "finished"
        report["cases"][label] = {"status": status, **({"unstable": unstable} if unstable else {})}
        report["events"] += len(events.items)
        write_case(case, {section: body} if body is not None else None, events.items)
        events.items = []
        so_far()
        print(f"{label}: {status} in {round(time.time() - t0)}s, {len(events.items)} events", flush=True)

    for case_id in ids:
        case = cases_mod.BY_ID[case_id]
        wanted = sections_of(case, layer, route, fresh)
        for section in [s for s in wanted if s != "tool_footer"]:
            t0, events, more = time.time(), Events(live, section), Events(live, "tool_footer")
            try:
                if section == "raw":
                    observed, how = raw_case(live, case, slot, events, once=drift)
                    done(case, section, _body(observed, how) if observed else None, how, events, t0)
                elif section == "raw_create":
                    runs, times = [], []
                    for name in ("A",) if drift else ("A", "B"):
                        t = now()
                        runs.append(raw_create_run(live, case, events, name))
                        times.append({"started": t, "finished": now()})
                    same = len(runs) == 1 or digest(runs[0]) == digest(runs[1])
                    if not same:
                        events.add("run_differs", "import", "B", "Google's answer: an export or the Doc differs",
                                   sent="files.create", places=places(differences(runs[0], runs[1])), saw=runs[1],
                                   did=_did(None), acted=[], start="a newly created Doc")
                    how = {"scenarios": 1, "agreed_in_two_runs": int(same), "runs_of_the_others": {},
                           "unstable": [] if same else ["import"], "times": times}
                    done(case, section, _body(runs[0], how) if same else None, how, events, t0)
                elif section == "tool_fresh":
                    done(case, section, tool_fresh(live, case, events), None, events, t0)
                else:
                    got = tool_case(live, case, events, more, once=drift,
                                    on_plain=lambda observed, how: done(
                                        case, "tool", _body(observed, dict(how)) if observed else None, how,
                                        events, t0))
                    if got["tool_footer"] is not None:
                        done(case, "tool_footer", got["tool_footer"], None, more, t0)
            except (Unfinished, Exception) as e:
                if not isinstance(e, Unfinished) and not _is_http(e):
                    raise
                for name in [section] + (["tool_footer"] if section == "tool" else []):
                    if f"{case_id} {name}" not in (report["drift"] if drift else report["cases"]):
                        report["cases"][f"{case_id} {name}"] = {"status": "unfinished", "why": str(e)}
                if not drift:
                    write_case(case, None, events.items + more.items)
                    report["events"] += len(events.items) + len(more.items)
                print(f"{case_id} {section}: unfinished: {e}", flush=True)
    return so_far()


def spread(ids: list[str], args, drift: bool) -> dict:
    """Run `work` here, or over `--jobs` processes of this script, each with its own reused Doc; one report."""
    started = time.time()
    fresh = bool(getattr(args, "fresh", False))
    if args.slot is not None:  # a child: do the work, hand the report to the parent
        return work(ids, args.layer, args.route, args.slot, drift, fresh, Path(args.report))
    jobs = max(1, min(args.jobs, len(ids)))
    if jobs == 1:
        reports = [work(ids, args.layer, args.route, 0, drift, fresh)]
    else:
        scratch = Path(tempfile.mkdtemp(prefix="md2gdoc-roundtrip-report-"))
        procs = []
        for slot in range(jobs):
            cmd = [sys.executable, str(Path(__file__).resolve()), "drift" if drift else "run", "--only",
                   *ids[slot::jobs], "--layer", args.layer, "--route", args.route, "--slot", str(slot),
                   "--report", str(scratch / f"{slot}.json")] + (["--fresh"] if fresh else [])
            procs.append(subprocess.Popen(cmd))
        ended = [p.wait() for p in procs]
        reports = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(scratch.glob("*.json"))]
        shutil.rmtree(scratch, ignore_errors=True)
        dead = [slot for slot, code in enumerate(ended) if code != 0]
        if RECORDER_FAULT in ended:
            print("a recorder process ended on a fault of the recorder's own: nothing more is run; fix it and "
                  "record again", file=sys.stderr)
        elif dead:
            # a process that ended early for another reason: its cases not yet reported are run here, once
            have = {label for r in reports for label in (r["drift"] if drift else r["cases"])}
            rest = [i for slot in dead for i in ids[slot::jobs]
                    if any(f"{i} {x}" not in have for x in sections_of(cases_mod.BY_ID[i], args.layer, args.route,
                                                                      fresh))]
            print(f"{len(dead)} recorder processes ended early; their cases not yet written are run again here: "
                  f"{', '.join(rest) or 'none'}", file=sys.stderr)
            if rest:
                reports.append(work(rest, args.layer, args.route, dead[0], drift, fresh))
    report: dict = {"cases": {}, "drift": {}, "calls": collections.Counter(), "retries": 0, "created": 0,
                    "events": 0, "fault": jobs > 1 and RECORDER_FAULT in ended}
    left: list[str] = []
    for r in reports:
        report["cases"].update(r["cases"])
        report["drift"].update(r["drift"])
        report["calls"].update(r["calls"])
        left += r.get("left", [])
        for key in ("retries", "created", "events"):
            report[key] += r[key]
    report["swept"] = Live().sweep(left) if left else 0  # only the Docs this run's own processes left
    report["calls"] = dict(sorted(report["calls"].items()))
    report["seconds"] = round(time.time() - started)
    return report


def load_status() -> dict:
    if STATUS_FILE.exists():
        status = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        if status.get("format") == FORMAT:
            return status
    return {"format": FORMAT, "cases": {}, "runs": []}


def recorded_ids() -> list[str]:
    return sorted(p.stem for p in RECORD_DIR.glob("*.json") if not p.name.startswith("_"))


def shared_store() -> dict:
    return store.shared(RECORD_DIR)


def summary(status: dict | None = None, records: dict | None = None) -> dict:
    """What the record's files hold, counted: the cases, the events by kind, each edit kind's outcomes by layer,
    the scenarios that needed more than two runs, the record's size."""
    out: dict = {"cases": 0, "sections": collections.Counter(), "events": collections.Counter(),
                 "events_by_cause": collections.Counter(), "edit_outcomes": {}, "more_than_two_runs": {},
                 "first_after_init": {"compared": 0, "agreed_with_the_reset_run": 0, "differed": [],
                                      "not_applicable_so_nothing_compared": 0},
                 "fresh_sample": {"compared": 0, "equal_to_the_reset_result": 0, "differed": []},
                 "fresh_sample_footer_on": {"compared": 0, "equal_to_the_reset_result": 0, "differed": []},
                 "footer_runs": {"cases": 0, "the_two_runs_differ": []},
                 "earlier_events": {"events": 0, "by_recorder": collections.Counter(),
                                    "by_cause": collections.Counter()},
                 "md2gdoc_acted_on_a_one_off_answer": [], "no_two_runs_agreed": [],
                 "create_sample": {"compared": 0, "same_export_and_doc_as_files_update": [], "differ": []}}
    states: set = set()
    outcomes: dict = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for case_id in recorded_ids():
        rec = records[case_id] if records is not None else load_record(case_id)
        if rec is None:
            continue
        out["cases"] += 1
        for event in rec["events"]:
            out["events"][event["kind"]] += 1
            out["events_by_cause"][event["cause"].split(":")[0]] += 1
        for event in rec.get("earlier_events", []):
            out["earlier_events"]["events"] += 1
            out["earlier_events"]["by_recorder"][f"recorder {event['recorder']}"] += 1
            out["earlier_events"]["by_cause"][event["cause"].split(":")[0]] += 1
        for name in ("events", "earlier_events"):
            for event in rec.get(name, []):
                if event.get("acted") and event["kind"] in ("run_differs", "no_two_runs_agree"):
                    did = event["did"] if isinstance(event["did"], dict) else {}
                    exits = did["exit"] if "exit" in did else sorted(
                        {v["exit"] for v in did.values() if isinstance(v, dict) and "exit" in v}, key=str)
                    out["md2gdoc_acted_on_a_one_off_answer"].append({
                        "case": case_id, "in": name, "n": event["n"], "recorder": event["recorder"],
                        "layer": event["layer"], "scenario": event["scenario"], "run": event["run"],
                        "exit": exits, "cause": event["cause"].split(":")[0], "md2gdoc": event["acted"]})
        if "raw" in rec and "raw_create" in rec:
            a, b = rec["raw"]["observed"].get("import"), rec["raw_create"]["observed"]["import"]
            same = a is not None and a["export"] == b["export"] and \
                digest(renumbered(a["documents.get"])) == digest(renumbered(b["documents.get"]))
            out["create_sample"]["compared"] += 1
            out["create_sample"]["same_export_and_doc_as_files_update" if same else "differ"].append(case_id)
        for section in LAYERS:
            if section not in rec:
                continue
            out["sections"][section] += 1
            body = rec[section]
            states.add(tuple(sorted(body["recorder"].items())))
            for key in body.get("agreement", {}).get("unstable", []) + body.get("no_two_runs_agreed", []):
                out["no_two_runs_agreed"].append(f"{case_id} {section} {key}")
            for key, n in body.get("agreement", {}).get("runs_of_the_others", {}).items():
                out["more_than_two_runs"][f"{case_id} {section} {key}"] = n
            for run, first in body.get("agreement", {}).get("first_after_init", {}).items():
                side, _, edit_id = first["scenario"].partition("/")
                if edit_id and "not_applicable" in body["observed"][side][edit_id]:
                    out["first_after_init"]["not_applicable_so_nothing_compared"] += 1
                    continue
                out["first_after_init"]["compared"] += 1
                if first["agreed_with_the_reset_run"]:
                    out["first_after_init"]["agreed_with_the_reset_run"] += 1
                else:
                    out["first_after_init"]["differed"].append(f"{case_id} run {run} {first['scenario']}")
            if section == "tool_fresh":
                for key, entry in body["observed"].items():
                    part = out["fresh_sample_footer_on" if key.startswith("footer/") else "fresh_sample"]
                    if entry["compared"]:
                        part["compared"] += 1
                        if entry["equals_the_reset_result"]:
                            part["equal_to_the_reset_result"] += 1
                        else:
                            part["differed"].append(f"{case_id} {key}" + (
                                f" (this Doc's id shape {entry['id_shape']})" if "id_shape" in entry else ""))
            if section == "tool_footer":
                out["footer_runs"]["cases"] += 1
                if body.get("differ"):
                    out["footer_runs"]["the_two_runs_differ"].append(case_id)
            seen = [body["observed"]] if "observed" in body else [r["observed"] for r in body.get("runs", [])][:1]
            for observed in seen if section in ("raw", "tool", "tool_footer") else []:
                groups = [observed.get("edits", {})] if section == "raw" else \
                    [observed.get("doc_edits", {}), observed.get("file_edits", {})]
                for group in groups:
                    for edit_id, entry in group.items():
                        outcomes[section][f"{edit_id} {entry['edit']['kind']} ({entry['edit']['target']})"][
                            edit_outcome(entry)] += 1
    out["edit_outcomes"] = {section: {kind: dict(sorted(c.items())) for kind, c in sorted(kinds.items())}
                            for section, kinds in sorted(outcomes.items())}
    for key in ("sections", "events", "events_by_cause"):
        out[key] = dict(sorted(out[key].items()))
    for key in ("by_recorder", "by_cause"):
        out["earlier_events"][key] = dict(sorted(out["earlier_events"][key].items()))
    out["recorder_states"] = [dict(state) for state in sorted(states)]
    files = [p for p in RECORD_DIR.rglob("*.json") if p.name != STATUS_FILE.name]
    size = sum(p.stat().st_size for p in files)
    out["size"] = {"files": len(files), "bytes": size,
                   "bytes_per_case": round(size / out["cases"]) if out["cases"] else 0}
    return out


def _docs(run: dict) -> int:
    # a Doc trashed after a process ended early was created by it: counted too
    return run.get("docs_created", 0)


def save_status(status: dict) -> None:
    status["cases"] = dict(sorted(status["cases"].items()))
    runs = status["runs"]
    fresh = sum(_docs(r) for r in runs if r.get("fresh"))
    smoke = sum(_docs(r) for r in runs if r.get("beside_the_recording"))
    created = sum(_docs(r) for r in runs) - fresh - smoke
    earlier = sum(r["docs_created"] for r in status.get("earlier_recordings", []))
    cases = len(cases_mod.CASES)
    status["docs"] = {
        "limit_per_case": DOCS_PER_CASE, "cases": cases,
        "this_recording": {"created": created, "per_case": round(created / cases, 2),
                           "by_the_fresh_samples_beside_it": fresh},
        "smoke_runs_before_it": smoke, "earlier_recordings": earlier,
        "all_the_status_file_counts": created + fresh + smoke + earlier}
    status["summary"] = summary(status)
    RECORD_DIR.mkdir(parents=True, exist_ok=True)
    STATUS_FILE.write_text(store.lines(status, 0, 4) + "\n", encoding="utf-8", newline="\n")


def cmd_run(args) -> int:
    fresh = bool(args.fresh)
    default = cases_mod.FRESH_SAMPLE if fresh else cases_mod.CREATE_SAMPLE if args.route == "create" else \
        [c["id"] for c in cases_mod.CASES]
    ids = args.only or list(default)
    unknown = [i for i in ids if i not in cases_mod.BY_ID]
    if unknown:
        raise SystemExit(f"record.py: no such case: {', '.join(unknown)}")
    started = now()
    report = spread(ids, args, drift=False)
    if args.slot is not None:
        return 0
    for case_id in ids:  # a case whose recorder process ended before it reported
        for section in sections_of(cases_mod.BY_ID[case_id], args.layer, args.route, fresh):
            report["cases"].setdefault(f"{case_id} {section}", {"status": "unfinished",
                                                                "why": ENDED_FIRST})
    status = load_status()
    for label, result in sorted(report["cases"].items()):
        case_id, section = label.split(" ")
        status["cases"].setdefault(case_id, {})[section] = result
    for case_id in ids:  # the events as this run left them: a later change to them fails a test
        rec = load_record(case_id)
        if rec is not None:
            status.setdefault("events_sha256", {})[case_id] = events_digest(rec)
    by = collections.defaultdict(list)
    for label, result in sorted(report["cases"].items()):
        by[result["status"]].append(label)
    status["runs"].append({
        "command": "run " + " ".join(f"--{k} {v}" for k, v in (("layer", args.layer), ("route", args.route),
                                                              ("jobs", args.jobs))) + (" --fresh" if fresh else ""),
        "recorder": RECORDER, "cases": len(ids), "started": started, "seconds": report["seconds"],
        "calls": report["calls"], "tried_again": report["retries"], "docs_created": report["created"],
        "docs_trashed_after_a_process_ended_early": report["swept"], "events": report["events"],
        "fresh": fresh, "a_recorder_fault_ended_it": bool(report.get("fault")),
        "finished": len(by["finished"]), "unstable": by["unstable"], "unfinished": by["unfinished"]})
    save_status(status)
    for name in ("finished", "unstable", "unfinished"):
        print(f"{name}: {len(by[name])}" + (f" ({', '.join(by[name])})" if by[name] and name != "finished" else ""))
    print(f"{sum(report['calls'].values())} calls to Google in {report['seconds']}s, {report['retries']} tried "
          f"again; {report['created']} Docs created, {report['swept']} left by a process that ended early "
          f"trashed; {report['events']} events")
    if report.get("fault"):
        return RECORDER_FAULT
    return 0 if not by["unstable"] and not by["unfinished"] else 4


def cmd_drift(args) -> int:
    if args.slot is not None:
        spread(args.only, args, drift=True)
        return 0
    seed = args.seed if args.seed is not None else int(time.time())
    have = recorded_ids()
    ids = args.only or sorted(random.Random(seed).sample(have, min(args.sample, len(have))))
    print(f"drift: seed {seed}; cases {', '.join(ids)}; the record's results are not changed", flush=True)
    started = now()
    report = spread(ids, args, drift=True)
    moved = 0
    for label, where in sorted(report["drift"].items()):
        moved += len(where)
        print(f"{label}: {'no difference from the record' if not where else f'{len(where)} places moved'}")
        for place in where:
            print(f"  {place}")
    missing = [f"{i} {s}" for i in ids for s in sections_of(cases_mod.BY_ID[i], args.layer, args.route, False)
               if f"{i} {s}" not in report["drift"]]
    if missing:
        print(f"not finished, so not compared: {', '.join(missing)}")
    print(f"{moved} places moved over {len(report['drift'])} sections of {len(ids)} cases; "
          f"{sum(report['calls'].values())} calls to Google in {report['seconds']}s; {report['created']} Docs created")
    status = load_status()
    status["runs"].append({
        "command": f"drift --layer {args.layer} --route {args.route} --jobs {args.jobs} --seed {seed}",
        "recorder": RECORDER, "cases": len(ids), "started": started, "seconds": report["seconds"],
        "calls": report["calls"], "tried_again": report["retries"], "docs_created": report["created"],
        "docs_trashed_after_a_process_ended_early": report["swept"], "sections_compared": len(report["drift"]),
        "places_moved": {k: v[:20] for k, v in sorted(report["drift"].items()) if v}, "not_compared": missing})
    save_status(status)
    return 0 if not moved and not missing else 4


_PART = re.compile(r"^#{1,6} (?:\*\*)?([A-Z]+-\d+)(?:\*\*)?[ \t]*$", re.M)


def split_combined(export: str) -> dict[str, str]:
    """The combined export's text under each case's heading, up to the next case's heading."""
    marks = list(_PART.finditer(export))
    return {m.group(1): export[m.end():marks[n + 1].start() if n + 1 < len(marks) else len(export)]
            for n, m in enumerate(marks)}


def cmd_combined(args) -> int:
    chosen = [c for c in cases_mod.CASES if "raw" in c["layers"]]
    text = cases_mod.combined(chosen)
    live = Live()
    doc_id = live.pool_doc(COMBINED_NAME)
    exports, times, started, t0 = [], [], now(), time.time()
    for _ in range(2):
        t = now()
        live.update(doc_id, BETWEEN)
        between, _how = live.settle(doc_id, "the text between two runs", present=BETWEEN.strip())
        live.update(doc_id, text)
        exports.append(live.settle(doc_id, "the import", differs_from=between)[0])
        times.append({"started": t, "finished": now()})
    out: dict = {"format": FORMAT, "route": "files.update", "account": ACCOUNT, "md2gdoc": tool_commit(),
                 "recorder": recorder_stamp(), "input_sha256": digest(T(text)),
                 "runs": times, "digests": [digest(T(e)) for e in exports], "input": T(text),
                 "transient_reads": [{"after": t["after"], "read": t["read"], "of": t["of"],
                                      "is_export_before": t["is_export_before"]} for t in live.transients]}
    other: list[str] = ["no result: the two runs of the combined text differ"]
    if exports[0] != exports[1]:
        out["unstable"] = differences(exports[0], exports[1], "export")
        print(f"combined: unstable, the two exports differ: {out['unstable'][0]}")
    else:
        parts = split_combined(exports[0])
        out["export"] = T(exports[0])
        out["cases"] = {}
        for c in chosen:
            rec = load_record(c["id"])
            alone = rec["raw"]["observed"]["import"]["export"]["text"] if rec and "raw" in rec else None
            part = parts.get(c["id"])
            entry: dict = {"heading_found": part is not None, "alone_recorded": alone is not None}
            if part is not None:
                entry["part"] = T(part)
            if part is not None and alone is not None:
                # the blank lines between a heading and a case are the combining's, so they are not compared
                entry["equals_alone"] = part.strip("\n") == alone.strip("\n")
            out["cases"][c["id"]] = entry
        same = [i for i, e in out["cases"].items() if e.get("equals_alone")]
        other = [i for i, e in out["cases"].items() if not e.get("equals_alone")]
        print(f"combined: {len(same)} cases as alone; {len(other)} differ or were not found: {', '.join(other)}")
    RECORD_DIR.mkdir(parents=True, exist_ok=True)
    COMBINED_FILE.write_text(json.dumps(out, indent=1, ensure_ascii=True) + "\n", encoding="utf-8", newline="\n")
    status = load_status()
    status["runs"].append({"command": "combined", "recorder": RECORDER, "cases": len(chosen), "started": started,
                           "seconds": round(time.time() - t0), "calls": dict(live.calls),
                           "tried_again": live.retries, "docs_created": live.created, "differ": other})
    save_status(status)
    print(f"{sum(live.calls.values())} calls to Google")
    return 0


_RETRY_LINE = re.compile(r"^    [\w. ()]+: \w+, waiting \d+s\n", re.M)


PACE_FAULT = "could not convert string to float"
OWN_FAULT = ("the recorder's own fault: two of its processes wrote its pacing file at once, and the next read of it "
             "raised inside a call md2gdoc was making; neither Google's answer nor md2gdoc's doing")


def as_earlier(event: dict, by: dict, result: dict | None = None) -> dict:
    """An event of a recording that is over, as the next one keeps it: with the recorder state that saw it, what
    md2gdoc did in it, and its cause as the event itself shows it. Recorder 1's events, the clock's and the
    numbering's keep the cause they have, which was read from what is no longer in the record."""
    out = {k: v for k, v in event.items() if k != "n"}
    out["recorded_by"] = by
    if out.get("recorder", 0) >= 4:  # its cause and `acted` were read from the runs themselves when it was made
        return out
    saw = out.get("saw")
    runs = [saw] if isinstance(saw, dict) and ("sync" in saw or "command" in saw) else \
        [v for v in saw.values() if isinstance(v, dict)] if isinstance(saw, dict) else []
    out["acted"] = sorted({a for run in runs for a in acted(run, result)})
    if out.get("recorder") == 1 or out.get("kind") != "run_differs":
        return out
    did = out.get("did") if isinstance(out.get("did"), dict) else {}
    if PACE_FAULT in str((did.get("crash") or {}).get("message")):
        out["cause"], out["acted"] = OWN_FAULT, []
    elif out["cause"].startswith(("the clock", "the recorder's own fault")):
        pass
    elif "/sync/crash" in out.get("places", []):
        out["cause"] = ("not known: this run ended as a command ends; the runs it was compared with include one in "
                        "which the recorder's own fault raised, so `places` says nothing about this run")
    elif any(re.search(r"/traffic\[\d+\]/(result|error)", place) for place in out.get("places", [])):
        out["cause"] = "Google's answer: a call of the command was answered differently than in the run compared"
    else:
        out["cause"] = "not known: no answer of Google's is among the places that differ"
    return out


def _result_of(rec: dict, event: dict) -> dict | None:
    """The result the record holds for the scenario of an event, where it holds one: what two runs agreed on."""
    side, _, edit_id = event.get("scenario", "").rpartition(": ")[2].partition("/")
    try:
        if event.get("layer") == "tool_footer":
            run = event["scenario"].partition(": ")[0]
            seen = next(r["observed"] for r in rec["tool_footer"]["runs"] if r["run"] == run)
        else:
            seen = rec[event["layer"]]["observed"]
        found = seen[side][edit_id] if edit_id else seen[side]
        return found if isinstance(found, dict) else None
    except (KeyError, StopIteration, TypeError):
        return None


def events_digest(rec: dict) -> str:
    return digest({"events": rec.get("events", []), "earlier_events": rec.get("earlier_events", [])})


def cmd_begin(args) -> int:
    """Begin a recording: every section is removed, every event becomes an earlier event with the recorder state
    that saw it, and the status file's runs are set aside under `earlier_recordings`. No call to Google."""
    one_recorder()
    records = {case_id: load_record(case_id) for case_id in recorded_ids()}
    spans = []  # (start, end, the recorder's stamp) of every run a section names
    for rec in records.values():
        for name in LAYERS:
            for run in (rec.get(name) or {}).get("runs", []):
                spans.append((run["started"], run["finished"], rec[name]["recorder"]))
    (RECORD_DIR / store.SHARED_FILE).unlink(missing_ok=True)
    for path in (COMBINED_FILE, COVERAGE_FILE):
        path.unlink(missing_ok=True)
    status = load_status()
    status["events_sha256"] = {}
    for case_id, rec in records.items():
        earlier = list(rec.get("earlier_events", []))
        for event in rec.get("events", []):
            by = next((stamp for start, end, stamp in spans if start <= event["at"] <= end), None)
            earlier.append(as_earlier(event, by or {"version": event.get("recorder"),
                                                    "note": "no run a section named covers its time"},
                                      _result_of(rec, event)))
        if case_id not in cases_mod.BY_ID:
            record_path(case_id).unlink()
            continue
        new = new_record(cases_mod.BY_ID[case_id])
        new["earlier_events"] = [{"n": n, **{k: v for k, v in e.items() if k != "n"}} for n, e in enumerate(earlier, 1)]
        new["hand"] = rec.get("hand", new["hand"])
        save_record(new)
        status["events_sha256"][case_id] = events_digest(new)
    if status["runs"]:
        status.setdefault("earlier_recordings", []).append({
            "set_aside": now(), "why": args.why, "docs_created": sum(_docs(r) for r in status["runs"]),
            "runs": status["runs"]})
    status["runs"], status["cases"] = [], {}
    save_status(status)
    print(f"{len(records)} case files emptied of their sections; their events kept as earlier events")
    return 0


def cmd_events(args) -> int:
    """List the events the record holds: this recording's, then the earlier recordings'."""
    for case_id in args.only or recorded_ids():
        rec = load_record(case_id) or {}
        for name in ("events", "earlier_events"):
            for event in rec.get(name, []):
                did = event["did"] if isinstance(event["did"], dict) else {}
                exits = [did["exit"]] if "exit" in did else [v.get("exit") for v in did.values()
                                                             if isinstance(v, dict)]
                print(f"{case_id} {name} #{event['n']} {event['at']} recorder {event['recorder']} {event['layer']} "
                      f"{event['scenario']} run {event['run']}: {event['kind']}; exit {exits}; {event['cause'][:90]}"
                      + (f"; md2gdoc: {'; '.join(event['acted'])}" if event.get("acted") else ""))
    return 0


START = "<!-- generated by the recorder's `readme` command from the status file: start -->"
END = "<!-- generated: end -->"


def generated(status: dict) -> str:
    """The README's block of numbers, every one read from the status file."""
    s, d, runs = status["summary"], status["docs"], status["runs"]
    out = [START, ""]
    states = s["recorder_states"]
    if len(states) == 1:
        out.append(f"- One recorder state made every section: recorder {states[0]['version']}, `record.py` "
                   f"{states[0]['record_py_sha256'][:12]}, `cases.py` {states[0]['cases_py_sha256'][:12]}, `store.py` "
                   f"{states[0]['store_py_sha256'][:12]} (the first characters of each SHA-256).")
    else:
        out.append(f"- {len(states)} recorder states made the sections; a test fails on more than one.")
    out.append(f"- {s['cases']} cases. Sections: " + ", ".join(f"{k} {v}" for k, v in s["sections"].items()) + ".")
    out.append("- Scenarios no two runs agreed on, left out of the results: "
               + (", ".join(s["no_two_runs_agreed"]) or "none") + ".")
    out.append("- Scenarios that took more than two runs: "
               + (", ".join(f"{k} ({n})" for k, n in s["more_than_two_runs"].items()) or "none") + ".")
    calls = sum(sum(r.get("calls", {}).values()) for r in runs)
    minutes = round(sum(r.get("seconds") or 0 for r in runs) / 60)
    again = sum(r.get("tried_again") or 0 for r in runs)
    out.append(f"- {calls} calls to Google in {minutes} minutes of recorder runs; {again} of the recorder's own "
               "calls tried again.")
    t = d["this_recording"]
    out.append(f"- Docs created by this recording: {t['created']}, {t['per_case']} a case, the limit "
               f"{d['limit_per_case']}; beside it {t['by_the_fresh_samples_beside_it']} by the fresh samples and "
               f"{d['smoke_runs_before_it']} by the smoke runs before it; {d['earlier_recordings']} by the earlier "
               f"recordings; {d['all_the_status_file_counts']} in all.")
    out.append("- Events of this recording: " + (", ".join(f"{k} {v}" for k, v in s["events"].items()) or "none")
               + ". By cause: " + (", ".join(f"{k} {v}" for k, v in s["events_by_cause"].items()) or "none") + ".")
    e = s["earlier_events"]
    out.append(f"- Events of earlier recordings, kept: {e['events']}. "
               + ", ".join(f"{k} {v}" for k, v in e["by_recorder"].items()) + ". By cause: "
               + ", ".join(f"{k} {v}" for k, v in e["by_cause"].items()) + ".")
    f, x, g = s["first_after_init"], s["fresh_sample"], s["fresh_sample_footer_on"]
    out.append(f"- A reset Doc against a new one. First after `init`: {f['compared']} compared, "
               f"{f['agreed_with_the_reset_run']} agreed at once"
               + (f", differed: {', '.join(f['differed'])}" if f["differed"] else "")
               + f"; {f['not_applicable_so_nothing_compared']} were edits with no place. Fresh sample: "
               f"{x['equal_to_the_reset_result']} of {x['compared']} equal"
               + (f", differed: {', '.join(x['differed'])}" if x["differed"] else "")
               + f". Fresh sample with the footer on: {g['equal_to_the_reset_result']} of {g['compared']} equal"
               + (f", differed: {', '.join(g['differed'])}" if g["differed"] else "") + ".")
    out.append(f"- Footer on, the two Docs of a case: {s['footer_runs']['cases']} cases, differing once the id's mask "
               "is out: " + (", ".join(s["footer_runs"]["the_two_runs_differ"]) or "none") + ".")
    c = s["create_sample"]
    out.append(f"- `files.create` against `files.update`, the import alone: {c['compared']} cases compared; same "
               f"export and Doc: {', '.join(c['same_export_and_doc_as_files_update']) or 'none'}; differ: "
               f"{', '.join(c['differ']) or 'none'}.")
    for r in runs:
        if r["command"].startswith("drift"):
            moved = sum(len(v) for v in r["places_moved"].values())
            out.append(f"- `{r['command']}`: {r['sections_compared']} sections of {r['cases']} cases compared, "
                       f"{moved} places moved" + (f" ({', '.join(r['places_moved'])})" if moved else "")
                       + (f"; not compared: {', '.join(r['not_compared'])}" if r["not_compared"] else "") + ".")
        if r["command"] == "combined":
            out.append(f"- The combined run: {r['cases']} cases in one text; differing from the export alone: "
                       f"{', '.join(r.get('differ', [])) or 'none'}.")
    z = s["size"]
    out.append(f"- {z['bytes']} bytes in {z['files']} files, {z['bytes_per_case']} a case.")
    out += ["", "Runs in which md2gdoc acted on a wrong or one-off answer (`in` says which list of the case's file "
            "holds the event):", "",
            "| Case | Event | Recorder | Layer, scenario, run | Exit | Cause | What md2gdoc did |",
            "| --- | --- | --- | --- | --- | --- | --- |"]
    for a in s["md2gdoc_acted_on_a_one_off_answer"]:
        out.append(f"| {a['case']} | `{a['in']}` {a['n']} | {a['recorder']} | {a['layer']}, {a['scenario']}, "
                   f"{a['run']} | {a['exit']} | {a['cause']} | {'; '.join(a['md2gdoc'])} |")
    out += ["", "Each edit by layer, as applied / refused by Google / not applicable:", "",
            "| Edit | raw | tool | tool, footer on |", "| --- | --- | --- | --- |"]
    rows: dict = {}
    for layer in ("raw", "tool", "tool_footer"):
        for name, count in s["edit_outcomes"].get(layer, {}).items():
            rows.setdefault(name, {})[layer] = count

    def cell(count: dict | None) -> str:
        return "-" if count is None else \
            f"{count.get('applied', 0)} / {count.get('refused by Google', 0)} / {count.get('not applicable', 0)}"

    for name in sorted(rows, key=lambda n: (n[0], int(re.search(r"\d+", n).group()))):
        r = rows[name]
        out.append(f"| {name} | {cell(r.get('raw'))} | {cell(r.get('tool'))} | {cell(r.get('tool_footer'))} |")
    wrapped = [line if line.startswith(("|", "<!--")) or len(line) <= 120 else
               textwrap.fill(line, 118, subsequent_indent="  " if line.startswith("- ") else "",
                             break_long_words=False, break_on_hyphens=False) for line in out]
    return "\n".join(wrapped + ["", END])


README = HERE / "README.md"


def readme_with(text: str, block: str) -> str:
    a, b = text.index(START), text.index(END) + len(END)
    return text[:a] + block + text[b:]


def cmd_readme(args) -> int:
    text = README.read_text(encoding="utf-8")
    new = readme_with(text, generated(load_status()))
    if args.check:
        return 0 if new == text else 1
    README.write_text(new, encoding="utf-8", newline="\n")
    print("the README's generated block is " + ("as it was" if new == text else "written again"))
    return 0


TRACED = ("push_form", "normalize", "_fold_code_runs", "replay", "plan_edits")


def cmd_coverage(args) -> int:
    """Which lines of the five functions of md2gdoc.py the plan names each case reaches, when every md2gdoc command
    its record holds is run again offline, and which lines no case reaches."""
    codes = {name: getattr(md2gdoc, name).__code__ for name in TRACED}
    source = Path(md2gdoc.__file__).read_text(encoding="utf-8").split("\n")

    def lines_of(code) -> set[int]:
        found = {line for _, _, line in code.co_lines() if line is not None and line != code.co_firstlineno}
        for const in code.co_consts:
            if hasattr(const, "co_lines"):
                found |= lines_of(const)
        return found

    every = {name: lines_of(code) for name, code in codes.items()}
    owner = {line: name for name, lines in every.items() for line in lines}
    reached: dict = {name: collections.defaultdict(set) for name in TRACED}
    hit: set[int] = set()

    def tracer(frame, event, arg):
        if frame.f_code.co_filename != md2gdoc.__file__:
            return None
        if event == "line" and frame.f_lineno in owner:
            hit.add(frame.f_lineno)
        return tracer

    for case_id in recorded_ids():
        rec = load_record(case_id)
        if rec is None:
            continue
        hit.clear()
        for _label, command, before, state, _after, _state_after, when in tool_commands(rec):
            with tempfile.TemporaryDirectory() as tmp:
                sys.settrace(tracer)
                try:
                    replay_command(Path(tmp).resolve(), command, before, state, when)
                except UnrecordedInput:
                    pass
                finally:
                    sys.settrace(None)
        for line in hit:
            reached[owner[line]][line].add(case_id)
    out: dict = {"md2gdoc": tool_commit(), "recorder": recorder_stamp(),
                 "note": "lines reached when each recorded md2gdoc command is run again offline; a line is a "
                         "statement's first line, so a branch is the line it starts on", "functions": {}, "cases": {}}
    for name in TRACED:
        missed = sorted(every[name] - set(reached[name]))
        out["functions"][name] = {
            "lines": len(every[name]), "reached": len(reached[name]),
            "not_reached": [{"line": n, "source": source[n - 1].strip()} for n in missed]}
        for line, ids in reached[name].items():
            for case_id in ids:
                out["cases"].setdefault(case_id, {}).setdefault(name, []).append(line)
    for case_id, by in out["cases"].items():
        out["cases"][case_id] = {name: len(lines) for name, lines in sorted(by.items())}
    out["cases"] = dict(sorted(out["cases"].items()))
    COVERAGE_FILE.write_text(store.lines(out, 0, 4) + "\n", encoding="utf-8", newline="\n")
    for name, f in out["functions"].items():
        print(f"{name}: {f['reached']} of {f['lines']} lines reached; not reached: "
              f"{', '.join(str(m['line']) for m in f['not_reached']) or 'none'}")
    return 0


def cmd_repack(args) -> int:
    """Write record/_shared.json, the values two or more case files hold, and every case file again to point at
    it. No call to Google, and no value of the record changes: only where a file keeps it."""
    records = [rec for rec in (load_record(case_id) for case_id in recorded_ids()) if rec is not None]
    shared = store.build_shared(records)
    (RECORD_DIR / store.SHARED_FILE).write_text(store.dump_shared(shared), encoding="utf-8", newline="\n")
    for rec in records:
        save_record(rec)
    save_status(load_status())
    size = load_status()["summary"]["size"]
    print(f"{len(records)} case files, {len(shared)} shared values; {size['bytes']} bytes in {size['files']} files, "
          f"{size['bytes_per_case']} a case")
    return 0


def cmd_show(args) -> int:
    """A case's record, or the part of it under a path, with every pointer followed."""
    node = load_record(args.case)
    if node is None:
        raise SystemExit(f"record.py: no record of {args.case}")
    for step in [s for s in (args.path or "").split("/") if s]:
        node = node[int(step)] if isinstance(node, list) else node[step]
    print(json.dumps(node, indent=1, ensure_ascii=True))
    return 0


def case_state(case: dict, status: dict) -> str:
    rec = load_record(case["id"]) or {}
    said = status["cases"].get(case["id"], {})
    parts = []
    for layer in case["layers"]:
        last = said.get(layer, {}).get("status")
        parts.append(f"{layer} " + ("recorded" if layer in rec and last in (None, "finished") else
                                    last if last and last != "finished" else "not run"))
    return ", ".join(parts) + f"; {len(rec.get('events', []))} events"


def cmd_list(args) -> int:
    status = load_status()
    for c in cases_mod.CASES:
        print(f"{c['id']}  {c['title']}  [{len(c['doc_edits'])} Doc edits, {len(c['file_edits'])} file edits; "
              f"{case_state(c, status)}]")
    return 0


ENDED_FIRST = "the recorder process ended first"


def cmd_status(args) -> int:
    """Count the record again and rewrite the status file's summary; no call to Google. `--uncounted N` adds an
    entry for Docs created beside the recording, by a smoke run into another folder, with `--why`."""
    status = load_status()
    if args.uncounted:
        if not args.why:
            raise SystemExit("--uncounted needs --why: which run, and how the number is known")
        status["runs"].append({"command": f"status --uncounted {args.uncounted}", "recorder": RECORDER,
                               "started": now(), "docs_created": args.uncounted, "why": args.why,
                               "beside_the_recording": True})
    for case_id, sections in status["cases"].items():  # a section its process wrote and never reported
        rec = load_record(case_id) or {}
        for section, said in sections.items():
            if section in rec and said.get("why") == ENDED_FIRST:
                sections[section] = {"status": "finished",
                                     "note": "written before its recorder process ended with an error"}
    save_status(status)
    print(json.dumps({"docs": status["docs"], "summary": status["summary"]}, indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record what Google Docs and md2gdoc do with each case, live.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, fn in (("run", cmd_run), ("drift", cmd_drift)):
        p = sub.add_parser(name, help="record cases, every scenario twice" if name == "run" else
                           "run recorded cases again, once, and report every byte that moved; no result is changed")
        p.add_argument("--only", nargs="+", metavar="ID", help="these cases only")
        p.add_argument("--layer", choices=("raw", "tool", "both"), default="both")
        p.add_argument("--route", choices=("update", "create"), default="update",
                       help="how the raw layer's bytes reach the Doc: files.update on a reused Doc with every edit, "
                            "or files.create with the import alone, for the cases of CREATE_SAMPLE, the Doc trashed")
        p.add_argument("--jobs", type=int, default=1, help="recorder processes, each with its own reused Doc")
        p.add_argument("--slot", type=int, help=argparse.SUPPRESS)
        p.add_argument("--report", help=argparse.SUPPRESS)
        if name == "run":
            p.add_argument("--fresh", action="store_true",
                           help="the tool layer's FRESH_SCENARIOS for the cases of FRESH_SAMPLE, each on a Doc of "
                                "its own, newly created, compared with the recorded result from a reset Doc")
        if name == "drift":
            p.add_argument("--sample", type=int, default=5, metavar="N", help="how many recorded cases")
            p.add_argument("--seed", type=int, help="the sample's seed (default: the clock's, printed)")
        p.set_defaults(fn=fn)
    sub.add_parser("combined", help="all cases in one Doc, each compared with itself alone").set_defaults(
        fn=cmd_combined)
    sub.add_parser("list", help="the cases and what is recorded of each").set_defaults(fn=cmd_list)
    p = sub.add_parser("events", help="the events the record holds: a run that gave another result, an error "
                                      "md2gdoc met, a read of the export that was not the settled one")
    p.add_argument("--only", nargs="+", metavar="ID", help="these cases only")
    p.set_defaults(fn=cmd_events)
    p = sub.add_parser("begin", help="begin a recording: remove every section, keep every event as an earlier one, "
                                     "set the status file's runs aside; offline")
    p.add_argument("--why", required=True, help="why the recording before this one is set aside")
    p.set_defaults(fn=cmd_begin)
    p = sub.add_parser("readme", help="write the status file's numbers into the README's generated block; offline")
    p.add_argument("--check", action="store_true", help="write nothing; exit 1 when the block is stale")
    p.set_defaults(fn=cmd_readme)
    sub.add_parser("coverage", help="which lines of push_form, normalize, _fold_code_runs, replay and plan_edits "
                                    "the recorded commands reach, offline").set_defaults(fn=cmd_coverage)
    p = sub.add_parser("status", help="count the record again into the status file, offline")
    p.add_argument("--uncounted", type=int, default=0, metavar="N",
                   help="add N Docs created beside the recording, by a smoke run, to the status file")
    p.add_argument("--why", help="with --uncounted: which run, and how the number is known")
    p.set_defaults(fn=cmd_status)
    sub.add_parser("repack", help="keep once, in record/_shared.json, each value two or more case files hold; "
                                  "offline, and no value changes").set_defaults(fn=cmd_repack)
    p = sub.add_parser("show", help="a case's record, or a part of it, every pointer followed")
    p.add_argument("case")
    p.add_argument("path", nargs="?", help="such as tool/observed/doc_edits/D01")
    p.set_defaults(fn=cmd_show)
    args = parser.parse_args(argv)
    live = args.command in ("run", "drift", "combined") and getattr(args, "slot", None) is None
    try:
        if live:
            one_recorder()
        return args.fn(args)
    except Fatal as e:
        raise SystemExit(f"record.py: {e}") from None
    except RecorderFault as e:
        print(f"record.py: a fault of the recorder's own: {e}", file=sys.stderr)
        return RECORDER_FAULT


if __name__ == "__main__":
    sys.exit(main())
