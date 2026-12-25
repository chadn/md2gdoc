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
import http.client
import io
import json
import os
import random
import re
import shutil
import signal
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
# its paragraph break; recorder 4's one recording was set aside for those three. Recorder 6, for step 1b: the cases
# have a tier, a run that rests on a read that was not the settled one is no result, `sync` again and `init` say
# whether theirs did, the status file is written when a run dies, a case can be recorded again alone, every Doc
# created is counted in a ledger with a limit, and `hand` stores an edit a person made.
RECORDER = 8
# With the footer on, md2gdoc writes the time into the file and the Doc, and its edit path then rewrites only the
# digits of it that changed since: what it sends depends on the minute. So the footer-on part runs by this clock:
# `init` at the first time, every later command one minute after. Both are as long as a real time and are left as
# they are by the time's mask, so the record holds them and a replay runs by them.
CLOCK = {"init": "0000-00-00 00:00am ZZZ", "later": "0000-00-00 00:01am ZZZ"}
ACCOUNT = "a personal Google account (not Workspace)"
RAW_NAME, TOOL_NAME, CREATE_NAME = "md2gdoc roundtrip raw {}", "md2gdoc roundtrip tool", "md2gdoc roundtrip create"
COMBINED_NAME, HAND_NAME = "md2gdoc roundtrip combined", "md2gdoc roundtrip hand"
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
STOPPED = 6  # the exit code of one that was told to stop: a signal, its parent gone, the token refused, the limit
PARENT = "MD2GDOC_ROUNDTRIP_PARENT"  # set for a process of `--jobs`: the process id of the one that started it
EXTRA_RUNS = 3  # more runs of a scenario whose two runs did not agree, before it is given up as unstable
DOCS_PER_CASE = 3  # Docs a full recording may create for each case, on average; a test counts against it
# Every Doc any recorder command creates is counted in a ledger beside the reused Docs' ids, outside the repository,
# under this name; at the limit no further Doc is created and the command ends (PLR-20261205-01: about 1,000 Docs
# created and trashed for step 1b, smoke runs and samples included).
LEDGER, DOCS_LIMIT = "docs-step-1b.json", 990
# Every try of every call to Google is counted before it is sent, in the ledger of calls (`gate`, PT-080): a file
# beside the reused gdocs' ids, outside the repository, one running total for record.py, hand.py and pilot.py kept
# across runs, whose cap `--calls CAP` sets at its first use and only raises after, at the command's first call. A
# process of `--jobs` finds the ledger by CALLS, and the cap asked and the command's own mark by CALLS_ASKED.
CALLS, CALLS_LEDGER = "MD2GDOC_ROUNDTRIP_CALLS", "calls-recorder.json"
CALLS_ASKED = "MD2GDOC_ROUNDTRIP_CALLS_ASKED"
COMBINED_MOST = 40  # cases in one text of the combined run
UNSETTLED = "tool_reads_equal_settled"


class Unfinished(BaseException):
    """A case whose calls did not all answer, or whose export did not settle: nothing of it is written. A
    BaseException, so no `except Exception` inside md2gdoc swallows it."""


class RecorderFault(BaseException):
    """The recorder's own code failed where md2gdoc was making a call. Not an Exception, so md2gdoc does not take it
    for an error of its own and the run does not keep it as something md2gdoc did: the recorder process ends."""


class Fatal(BaseException):
    """The recorder cannot go on: the token, or an error that is not Google's answer to a request."""


class Stop(Fatal):
    """Every recorder process stops, cleanly, and what is finished is kept: the token did not refresh, the Docs
    limit is reached, the process that started this one is gone, or a signal said so (exit code STOPPED)."""


def write_atomic(path: Path, text: str) -> None:
    """A file written whole or not at all: to a name beside it, then renamed over it."""
    fresh = path.with_name(f"{path.name}.{os.getpid()}.part")
    fresh.write_text(text, encoding="utf-8", newline="\n")
    os.replace(fresh, path)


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
_ID_LISTS = {"suggestedInsertionIds": "OBJECT", "suggestedDeletionIds": "OBJECT"}
# an image's address at Google, which is another one at every read
_PEOPLE = {"displayName": "NAME", "emailAddress": "EMAIL", "email": "EMAIL", "photoLink": "LINK", "me": False,
           "contentUri": "CONTENT_URI"}
# an image's bytes as the export writes them, `<data:image/png;base64,...>`: kept as their length and digest, so a
# change in them shows, the record stays small and no run of base64 reads as an id
_DATA_URI = re.compile(r"(data:[\w/.+-]+;base64,)([A-Za-z0-9+/=]{16,})")


def mask_data(text: str) -> str:
    return _DATA_URI.sub(lambda m: f"{m.group(1)}masked.{len(m.group(2))}.bytes."
                                   f"{hashlib.sha256(m.group(2).encode('ascii')).hexdigest()[:16]}", text)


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


_A_MASK = re.compile(r"(?:HEADING|LIST|OBJECT)_\d+|REVISION_ID|[0_-]+")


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
        if _A_MASK.fullmatch(value):
            return  # a mask already: what is masked twice stays as it is (recorder 8: before it `HEADING_2`, a
            # heading's masked id, was learnt as an id and the style name `HEADING_2` rewritten with it)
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
                if isinstance(value, dict) and (key in _ID_MAPS or key.startswith("suggested")):
                    for k in value:  # a suggestion's changes are kept by its id
                        self._learn(k, _ID_MAPS.get(key, "OBJECT"))
                if key in _ID_LISTS and isinstance(value, list):
                    for k in value:
                        self._learn(k, _ID_LISTS[key])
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
        return mask_time(mask_data(s) if "base64," in s else s)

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


# A masked id: a word and a number. Not the name of a style, which reads the same: `HEADING_2` after
# `"namedStyleType": ` is Google's own word for a heading of the second level (recorder 7: before it a Doc with a
# heading whose masked id had another number than after `init` read as another Doc after every reset).
_NUMBERED = re.compile(r'(?<!"namedStyleType": ")(?<!"namedStyleType":")\b(HEADING|LIST|OBJECT)_\d+\b')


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
    if any(name not in TEXT_REQUESTS for req in requests for name in req):
        # a table, a break, an image or a footnote: the request says what to make, not which text it comes to
        out["text_is_the_request_applied"] = None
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
        "pulled": "pulled, nothing to push, where the scenario's result pushes",
        "unsettled": "the last export it read in the command was not the export the Doc settled on"}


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


def _command(run: dict) -> dict:
    return run.get("sync") or run.get("command") or {}


def _apart(a: str, b: str) -> str:
    """The first line at which two texts differ, as each has it."""
    x, y = a.split("\n"), b.split("\n")
    n = next((i for i, (p, q) in enumerate(zip(x, y)) if p != q), min(len(x), len(y)))
    here = ascii(x[n][:70]) if n < len(x) else "no such line"
    there = ascii(y[n][:70]) if n < len(y) else "no such line"
    return f"line {n + 1} is {here} where the result has {there}"


def rests_on_unsettled(value) -> bool:
    """A run in which the last export md2gdoc read in its command was not the export the Doc settled on."""
    return isinstance(value, dict) and value.get(UNSETTLED) is False


def acted(value: dict, result: dict | None = None) -> list[str]:
    """What md2gdoc did in one run of a scenario that the scenario's result does not show it doing, read from the
    run itself and, with `result`, set against the result two runs agreed on: for the index of the runs in which
    md2gdoc acted on a wrong or one-off answer. First what differs in what the command left, whatever the reason:
    its exit code, how it ended, the file, the state file's two texts, how it says it wrote the Doc. Then the
    ways of acting this function knows by name (`ACTS`). With no result to set it against, only those."""
    out: list[str] = []
    if result is not None:
        a, b = _command(value), _command(result)
        if a.get("exit") != b.get("exit"):
            out.append(f"exit code {a.get('exit')} where the result has {b.get('exit')}")
        if ("crash" in a) != ("crash" in b):
            out.append("md2gdoc raised an exception" if "crash" in a else "ended as a command ends where the result "
                                                                           "has an exception")
        mine, its = (r.get("file_after", {}).get("text") for r in (value, result))
        if mine is not None and its is not None and mine != its:
            out.append("the file it left differs: " + _apart(mine, its))
        mine, its = (r.get("state_after") or r.get("state") or {} for r in (value, result))
        for key in ("snapshot", "local"):
            x, y = (st.get(key, {}).get("text") if isinstance(st.get(key), dict) else None for st in (mine, its))
            if x != y:
                out.append(f"the state file's `{key}` differs: " + (_apart(x, y) if x is not None and y is not None
                                                                    else "one of the two has none"))
        if a.get("wrote") != b.get("wrote"):
            out.append(f"wrote the Doc by {a.get('wrote') or 'nothing'} where the result has "
                       f"{b.get('wrote') or 'nothing'}")
        mine, its = ([(c["call"], digest(c["args"])) for c in x.get("traffic", []) if c["call"] in _CALL_ROUTES]
                     for x in (a, b))
        if mine != its:  # also where it says the same of how it wrote: the same number of requests, other ones
            n = next((k for k, (p, q) in enumerate(zip(mine, its)) if p != q), min(len(mine), len(its)))
            out.append(f"sent the Doc other content: write {n + 1} of {len(mine)}"
                       + (f", `{mine[n][0]}`," if n < len(mine) else "") + f" is not the result's, which made "
                       f"{len(its)}")
    if rests_on_unsettled(value) and not rests_on_unsettled(result):
        out.append(ACTS["unsettled"])
    usual = _acts(result) if result is not None else []
    out += [x for x in _acts(value) if x not in usual]
    if result is not None:
        def stdout(run: dict) -> str:
            return _command(run).get("stdout", {}).get("text", "")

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


# an address at example.com, .org or .net is a case's own text: RFC 2606 keeps those names for examples
_EMAIL = re.compile(r"[\w.+-]+@(?!example\.(?:com|org|net)\b)[\w-]+\.[A-Za-z]{2,}")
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
        elif where == "DOC_ALL":  # everything but the newline that ends the body, which no request may delete
            lo, hi = (starts[0], ends[-1] - 1) if starts else (1, 1)
            if hi <= lo:
                return None, "the Doc's body is empty"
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
            j = i + len(where)
            if place.get("at") is not None:
                k = where.find(place["at"])
                if k < 0:
                    return None, "`at` is not in the needle"
                i, j = i + k, i + k + len(place["at"])
            lo, hi = starts[i], ends[j - 1]
            scope = edit.get("scope")
            if scope == "block":  # the whole code block: from the mark that opens it to the end of the paragraph
                mark = cases_mod.MARK  # that closes it; a code run, which holds no mark, is its whole paragraph
                a, b = text.rfind(mark, 0, i), text.find(mark, j)
                if a >= 0 and b >= 0:
                    b = text.find("\n", b)
                    b = len(text) - 1 if b < 0 else b
                    lo, hi = starts[a], ends[b]
                    scope = None
                else:
                    scope = "para"
                if hi >= ends[-1]:  # the body's last newline stays
                    hi = ends[-1] - 1
            if scope:  # the line or the paragraph that holds the needle, its end, or the break that ends it
                breaks = "\n" if scope.startswith("para") else "\n" + cases_mod.VT
                a, b = i, max(i, j - 1)
                while a > 0 and text[a - 1] not in breaks:
                    a -= 1
                while b < len(text) - 1 and text[b] not in breaks:
                    b += 1  # the body's last character is a paragraph break, so `b` stops on a break
                if scope in ("line", "para"):
                    lo, hi = starts[a], ends[b]
                elif scope in ("line_end", "para_end"):
                    lo = hi = starts[b]
                elif scope in ("break", "para_break"):
                    lo, hi = starts[b], ends[b]
                else:
                    raise ValueError(f"no scope {scope!r}")
                if scope == "para" and edit.get("scope") == "block" and hi >= ends[-1]:
                    hi = ends[-1] - 1
        used = {"place": n, "needle": where, "start": lo, "end": hi}
        if edit.get("scope"):
            used["scope"] = edit["scope"]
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
    if op == "style":  # a text style on the needle
        return [{"updateTextStyle": {"range": rng, "textStyle": edit["style"], "fields": edit["fields"]}}], used
    if op == "para_style":  # a paragraph style on the paragraph that holds the needle
        return [{"updateParagraphStyle": {"range": rng, "paragraphStyle": edit["style"],
                                          "fields": edit["fields"]}}], used
    if op == "bullets":
        return [{"createParagraphBullets": {"range": rng, "bulletPreset": edit["preset"]}}], used
    if op == "no_bullets":
        return [{"deleteParagraphBullets": {"range": rng}}], used
    if op == "at":  # a request that takes one place: a table, a break, an image, a footnote
        index = lo if place.get("side", "after") == "before" else hi
        used["index"] = index
        return [{edit["request"]: {**edit.get("body", {}), "location": {"index": index}}}], used
    if op == "table":  # a request on the table cell that holds the needle
        cell = table_cell(doc, lo)
        if cell is None:
            return None, "the needle is in no table of the Doc"
        used["cell"] = cell
        return [{edit["request"]: {**edit.get("body", {}), "tableCellLocation": {
            "tableStartLocation": {"index": cell["table"]}, "rowIndex": cell["row"],
            "columnIndex": cell["column"]}}}], used
    raise ValueError(f"no Doc edit op {op!r}")


def table_cell(doc: dict, index: int) -> dict | None:
    """The table of the body and the cell in it that hold a Doc index: the table's start index, the row, the
    column."""
    for el in doc["body"]["content"]:
        if "table" in el and el["startIndex"] <= index < el["endIndex"]:
            for r, row in enumerate(el["table"].get("tableRows", [])):
                for c, cell in enumerate(row.get("tableCells", [])):
                    if cell["startIndex"] <= index < cell["endIndex"]:
                        return {"table": el["startIndex"], "row": r, "column": c}
    return None


TEXT_REQUESTS = ("insertText", "deleteContentRange", "updateTextStyle", "updateParagraphStyle",
                 "createParagraphBullets", "deleteParagraphBullets")


def apply_file_edit(text: str, edit: dict) -> tuple[str | None, str]:
    """The file's text after one file edit, or None and why the edit has no place in this file."""
    where, op = edit["where"], edit["op"]
    if op == "both":  # two edits in one: each made on what the one before it left
        for part in edit["edits"]:
            text, why = apply_file_edit(text, part)
            if text is None:
                return None, why
        return text, ""
    if op == "replace_all":
        return (edit["text"], "") if text != edit["text"] else (None, "the file is already that text")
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
    if op == "insert_para_after_line":  # a blank line, then the text, each with the needle line's quote mark
        return text[:line_end] + "\n" + prefix.rstrip(" \t") + "\n" + prefix + edit["text"] + text[line_end:], ""
    if op == "delete_line":
        return text[:line_start] + text[min(line_end + 1, len(text)):], ""
    if op == "split_line":
        k = where.find(edit["at"])
        if k < 0:
            return None, "`at` is not in the needle"
        at = i + k + len(edit["at"])
        return text[:at] + "\n" + prefix + text[at:], ""
    if op == "delete_block":  # the fenced block that holds the needle, its two fence lines included
        lines = text.split("\n")
        at = text.count("\n", 0, i)
        fence = re.compile(r"[ \t>]*(`{3,}|~{3,})")
        top = next((k for k in range(at, -1, -1) if fence.match(lines[k])), None)
        if top is None or top == at:
            return None, "no fence line opens a block above the needle's line"
        ticks = fence.match(lines[top]).group(1)
        end = next((k for k in range(at + 1, len(lines))
                    if re.fullmatch(r"[ \t>]*" + re.escape(ticks[0]) + "{" + str(len(ticks)) + r",}[ \t]*", lines[k])),
                   None)
        if end is None:
            return None, "no fence line closes the block under the needle's line"
        return "\n".join(lines[:top] + lines[end + 1:]), ""
    if op == "swap_lines":  # the needle's line and the next line, which holds text and is no fence line
        if line_end >= len(text):
            return None, "the needle's line is the file's last"
        next_end = text.find("\n", line_end + 1)
        next_end = len(text) if next_end < 0 else next_end
        other = text[line_end + 1:next_end]
        if not other.strip(" \t>") or other.lstrip(" \t>").startswith(("```", "~~~")):
            return None, "the next line is blank or a fence line"
        return text[:line_start] + other + "\n" + text[line_start:line_end] + text[next_end:], ""
    if op == "move_para_to_end":  # the needle's line, cut with the blank line after it, put at the content's end
        cut = text[:line_start] + text[min(line_end + 1, len(text)):].lstrip("\n")
        if cut == text or not cut.strip():
            return None, "the needle's line is all the file holds"
        return apply_file_edit(cut, {"op": "insert", "where": "FILE_END", "text": "\n" + text[line_start:line_end]
                                     + "\n"})
    if op == "indent_line":  # `by` spaces more before the needle's line, or, below zero, as many fewer
        by = edit["by"]
        if by < 0 and not text[line_start:line_end].startswith(" " * -by):
            return None, "the needle's line has no such indent to take away"
        line = " " * by + text[line_start:line_end] if by > 0 else text[line_start - by:line_end]
        return text[:line_start] + line + text[line_end:], ""
    if op == "join_lines":
        if line_end >= len(text):
            return None, "the needle's line is the file's last"
        rest = text[line_end + 1:]
        after = rest[len(prefix) if rest.startswith(prefix) else 0:]
        if "next" in edit and not after.startswith(edit["next"]):
            return None, "the line the edit names is not the next line"
        if edit.get("next_line") == "text" and (not after.split("\n")[0].strip(" \t>")
                                                or after.lstrip(" \t>").startswith(("```", "~~~"))):
            return None, "the next line is blank or a fence line"
        if prefix and rest.startswith(prefix):
            rest = rest[len(prefix):]
        return text[:line_end] + rest, ""
    if op == "join_next":  # to the next line that holds text: a line of nothing but quote marks and spaces is blank
        k = line_end
        while k < len(text):
            end = text.find("\n", k + 1)
            end = len(text) if end < 0 else end
            if text[k + 1:end].strip(" \t>"):
                break
            k = end
        if k >= len(text) - 1:
            return None, "no text follows the needle's line"
        rest = text[k + 1:]
        return text[:line_end] + rest[len(prefix) if prefix and rest.startswith(prefix) else 0:], ""
    raise ValueError(f"no file edit op {op!r}")


# ---- the record's files; store.py has the form a case's file takes on disk

def record_path(case_id: str) -> Path:
    return RECORD_DIR / f"{case_id}.json"


def load_record(case_id: str, share: bool = False) -> dict | None:
    """A case's record, every pointer followed; None when the case has no file of this format. `share` is for a
    reader that changes nothing (`store.unpack`)."""
    path = record_path(case_id)
    if not path.exists():
        return None
    packed = json.loads(path.read_text(encoding="utf-8"))
    return store.unpack(packed, store.shared(RECORD_DIR), share) if packed.get("format") == FORMAT else None


def recorder_stamp() -> dict:
    return {"version": RECORDER, "record_py_sha256": file_sha256(Path(__file__).resolve()),
            "cases_py_sha256": file_sha256(HERE / "cases.py"), "store_py_sha256": file_sha256(HERE / "store.py")}


def section_input(case: dict, section: str) -> dict:
    """What a section of a case's record was made from, as cases.py has it."""
    out: dict = {"section": section, "markdown": case["markdown"], "tier": case["tier"]}
    if section == "raw":
        out["doc_edits"] = raw_edits(case)
    elif section == "tool":
        out["doc_edits"], out["file_edits"] = case["doc_edits"], case["file_edits"]
    elif section == "tool_footer":
        sample = case["id"] in cases_mod.FOOTER_SAMPLE
        out["doc_edits"], out["file_edits"] = (edits_of(case, "doc_edits", True),
                                               edits_of(case, "file_edits", True)) if sample else ([], [])
    elif section == "tool_fresh":
        out["scenarios"] = list(cases_mod.FRESH_SAMPLE.get(case["id"], ()))
        out["footer_scenarios"] = list(cases_mod.FRESH_FOOTER_SAMPLE.get(case["id"], ()))
    return out


def new_record(case: dict) -> dict:
    return {"format": FORMAT, "id": case["id"], "feature": case["feature"], "title": case["title"],
            "tier": case["tier"], "covers": case["covers"], "input": T(case["markdown"]), "account": ACCOUNT,
            "events": [],
            "earlier_events": [],
            "hand": {"route": "hand", "edits": [],
                     "note": "edits a person makes in the Docs editor; none recorded yet"}}


def save_record(rec: dict) -> None:
    found = leaks(rec)
    if found:
        raise Unfinished(f"a mask missed an id, so nothing is written: {'; '.join(found[:5])}")
    RECORD_DIR.mkdir(parents=True, exist_ok=True)
    text = store.dump_record(rec, store.shared(RECORD_DIR))
    write_atomic(record_path(rec["id"]), text)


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
            file, state = entry["file_after"]["text"], entry.get("state_after")
            for more in ("resolved", "sync_second"):  # each from the file and the state the one before it left
                if more in entry and state is not None:
                    step = entry[more]
                    given = step.get("file_before_sync", {"text": file})["text"]
                    file = step.get("file_after", {"text": given})["text"]
                    yield (f"{label}/{name}/{more}", step["sync"], given, state, file,
                           step.get("state_after", state), later)
                    state = step.get("state_after", state)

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


def reads_settled(traffic: list[dict], before: str | None, after: str | None) -> bool | None:
    """Whether every export a command read was the settled one of its moment: before the command's first write,
    the export that had settled before the command (`before`); after its last write, the export that settled
    after it (`after`). A read between two writes of the command has no settled export to be held to, and is not
    judged; nor is one on a side whose settled export is not known (None). None when no read was judged."""
    writes = [n for n, c in enumerate(traffic) if c["call"] in _CALL_ROUTES and "error" not in c]
    first, last = (writes[0], writes[-1]) if writes else (len(traffic), -1)
    seen = None
    for n, c in enumerate(traffic):
        if c["call"] != "export" or "result" not in c:
            continue
        want = before if n < first else after if n > last else None
        if want is not None:
            seen = (seen is not False) and c["result"]["text"] == want
    return seen


def lower_side_dropped(text: str) -> str:
    """A file with conflict markers resolved by hand the simplest way: of each marked block the upper side, the
    file's, is kept, and the three marker lines and the lower side, the Doc's, go."""
    out, state = [], "text"
    for line in text.split("\n"):
        if line == f"<<<<<<< {md2gdoc.OURS}":
            state = "upper"
        elif line == "=======" and state == "upper":
            state = "lower"
        elif line == f">>>>>>> {md2gdoc.THEIRS}" and state == "lower":
            state = "text"
        elif state != "lower":
            out.append(line)
    return "\n".join(out)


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


def docs_counted() -> dict:
    path = pool_dir() / LEDGER
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"created": 0, "by_record_folder": {}}


def count_doc() -> None:
    """Count one Doc about to be created, in the ledger every recorder process shares; at DOCS_LIMIT none is
    created and the recorder ends. Counted before the call, so a Doc whose answer was lost is counted too."""
    with _locked(pool_dir() / "ledger.lock"):
        ledger = docs_counted()
        if ledger["created"] >= DOCS_LIMIT:
            raise Stop(f"{ledger['created']} Docs created so far for step 1b, the limit is {DOCS_LIMIT} "
                        f"({pool_dir() / LEDGER}): no further Doc is created")
        ledger["created"] += 1
        folder = "the repository's record" if RECORD_DIR == HERE / "record" else "another folder (a smoke run)"
        ledger["by_record_folder"][folder] = ledger["by_record_folder"].get(folder, 0) + 1
        fresh = (pool_dir() / LEDGER).with_name(f"{LEDGER}.{os.getpid()}")
        fresh.write_text(json.dumps(ledger, indent=1) + "\n", encoding="utf-8")
        os.replace(fresh, pool_dir() / LEDGER)


# ---- the ledger of calls: every try of every call counted before it is sent (PT-080; live.py's, moved here)

def _ledger_read(path: Path, caps: dict | None = None) -> dict:
    """The ledger as it is; one not yet made holds `caps`, its caps at its first use."""
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"caps": dict(caps or {}), "calls": 0, "by_call": {}, "gdocs": {}}


def _ledger_change(path: Path, change, caps: dict | None = None) -> dict:
    with _locked(path.with_name(path.name + ".lock")):
        led = _ledger_read(path, caps)
        change(led)
        write_atomic(path, json.dumps(led, indent=1) + "\n")
        return led


def owed(led: dict) -> int:
    """The calls the ledger keeps back: one for each gdoc not trashed yet and one for each not yet checked in the
    trash, and three for the listing by name at the end (live.py's `Capped`); one for each gdoc alive that `Live.call`
    counts (record.py's, hand.py's and pilot.py's)."""
    gd = led["gdocs"].values()
    return sum(1 for g in gd if not g.get("trashed")) + sum(1 for g in gd if "in_trash" not in g) + 3 + \
        led.get("alive", 0)


def gate(path: Path, name: str, n: int = 1, pending: bool = False) -> None:
    """One call to Google counted before it is sent, `n` where one try sends `n` requests; refused, the run
    stopping, where it would pass a cap, and the ledger then unchanged. A trash and a check of the trash are refused
    only past the cap itself, what `owed` keeps back being theirs, and a listing by name only past what is kept back
    for those two, since the three kept for it are its own. A ledger with no cap of calls refuses every call; one with
    no cap of gdocs has none. With `pending`, a `files.create` counted is a gdoc alive from that moment, in the same
    change, so no other process spends what is kept back for it while the create is on its way."""
    def change(led: dict) -> None:
        free = name.startswith("files.update (trash)") or name.startswith("files.get (trashed)")
        kept = owed(led) - (3 if name == "files.list" else 0)
        need = n + (0 if free else kept + (2 if name == "files.create" else 0))
        if led["calls"] + need > led["caps"].get("calls", 0):
            raise Stop(f"{led['calls']} calls made of the cap of {led['caps'].get('calls', 0)}, {owed(led)} kept back "
                       f"for the trash and its check: `{name}` is not sent")
        if name == "files.create":  # counted as sent, so a gdoc whose answer was lost is counted too
            most = led["caps"].get("gdocs")
            if most is not None and led.get("creates_sent", 0) >= most:
                raise Stop(f"{led.get('creates_sent', 0)} gdocs made of the cap of {most}: none is created")
            led["creates_sent"] = led.get("creates_sent", 0) + 1
            if pending:
                led["alive"] = led.get("alive", 0) + 1
        led["calls"] += n
        led["by_call"][name] = led["by_call"].get(name, 0) + n
    _ledger_change(path, change)


def use_calls(most: int) -> Path:
    """The ledger of calls this command and every process it starts count in, `CALLS_LEDGER` beside the reused
    gdocs' ids, named in the environment by CALLS; the cap `most` and the command's own mark by CALLS_ASKED. Nothing
    is written here: the cap is set or raised at the command's first call (`Live.count`, `raise_caps`), so a command
    its own checks refuse leaves it as it was. The cap counts tries, not HTTP requests: the client libraries may
    send again below a try."""
    if most < 1:
        raise SystemExit("--calls CAP: CAP is 1 or more")
    path = pool_dir() / CALLS_LEDGER
    os.environ[CALLS] = str(path)
    os.environ[CALLS_ASKED] = f"{most} {os.getpid()}.{time.time_ns()}"
    return path


def raise_caps(path: Path, asked: dict, first: dict | None = None, mark: str | None = None) -> dict:
    """The caps `asked` into the ledger: at its first use as asked, `first` the caps of a new ledger that are not;
    after it a cap is only raised, never lowered, so a run stopped and run again has what is left of it and no fresh
    budget. One line is said for each cap set or changed, old and new, and for each asked below the one stored,
    which holds. With `mark`, done once for it: the processes of one command say it once."""
    said: list[str] = []

    def change(led: dict) -> None:
        if mark is not None and led.get("asked") == mark:
            return
        new = not path.exists()
        for key, most in asked.items():
            old = None if new else led["caps"].get(key)
            if old is None or most > old:
                led["caps"][key] = most
                said.append(f"the cap of {key} set to {most:,}" if old is None else
                            f"the cap of {key} raised from {old:,} to {most:,}")
            elif most < old:
                said.append(f"the cap of {key} asked, {most:,}, is below the one stored, {old:,}, which holds")
        if mark is not None:
            led["asked"] = mark
    led = _ledger_change(path, change, first)
    for line in said:  # to the real stderr: stdout and stderr may be md2gdoc's, being kept for the record
        print(f"{path.name}: {line}; {led['calls']:,} calls counted so far", file=sys.__stderr__, flush=True)
    return led


def cmd_recount(args) -> int:
    """The gdocs alive in the ledger of calls counted again from the lists of gdocs not trashed the pool keeps
    (`*-docs-alive.json`, pilot.py's and live.py's), with no call to Google: for a ledger whose count stayed high
    after a process was killed or a gdoc was trashed another way. The reused gdocs of `pool.json` are kept, never
    trashed, so none is counted. It holds the recorder's lock, so it refuses while a recorder command runs."""
    one_recorder()
    path = pool_dir() / CALLS_LEDGER
    if not path.exists():
        raise SystemExit(f"record.py: no ledger of calls {path.name} yet: nothing to count again")
    lists = sorted(pool_dir().glob("*-docs-alive.json"))
    now = sum(len(json.loads(p.read_text(encoding="utf-8"))) for p in lists)
    was: list[int] = []
    _ledger_change(path, lambda led: (was.append(led.get("alive", 0)), led.__setitem__("alive", now)))
    print(f"gdocs alive in {path.name}: {was[0]} before, {now} now, from "
          f"{', '.join(p.name for p in lists) or 'no list'}")
    return 0


_AGAIN = (429, 500, 502, 503, 504)


def passing(e: Exception) -> str | None:
    """What kind of answer that may not come again an exception is: Google's 429 or 5xx, its rate limit as a 403,
    or no answer at all; None for an answer to the request itself, a 400 or a 404."""
    status = getattr(getattr(e, "resp", None), "status", None)
    if type(e).__name__ == "HttpError":
        limited = status == 403 and ("ateLimit" in str(e) or "quota" in str(e).lower())
        return f"HTTP {status}" if status in _AGAIN or limited else None
    # OSError takes in the socket's and the TLS layer's errors and a timeout; http.client's are those of an answer
    # cut short or a connection in the wrong state (IncompleteRead, BadStatusLine, ResponseNotReady ...)
    if isinstance(e, (OSError, TimeoutError, http.client.HTTPException)) or "httplib2" in type(e).__module__ \
            or "Transport" in type(e).__name__:
        return f"no answer ({type(e).__name__})"
    return None


def parent_gone() -> bool:
    """A process of `--jobs` whose parent has ended: it makes no further call, so it cannot write to a reused Doc
    under a recorder started after it."""
    return os.environ.get(PARENT) not in (None, str(os.getppid()))


class Live:
    """The calls to Google, the Docs API writes paced over every recorder process, all of them counted. One of the
    recorder's own calls is tried again on 429, 5xx or no answer, and `last_tries` says how often; a call md2gdoc
    makes is never tried again here (`again=False`): md2gdoc gets Google's answer as its own Drive would give it."""

    # Every try is counted in the ledger of calls before it is sent (`count`, PT-080): with no ledger named, a Live
    # stops before any call. The ledger is this, else the one the environment names by CALLS.
    ledger: Path | None = None

    def __init__(self):
        self.ledger = self.ledger or (Path(os.environ[CALLS]) if os.environ.get(CALLS) else None)
        if self.ledger is None:  # before the token is read, so no call of any kind is made
            raise Stop("no ledger of calls is named: a command that calls Google is given --calls CAP, the cap on "
                       "the running total of calls that record.py, hand.py and pilot.py share")
        try:
            self.d = md2gdoc.connect(None, login=False)  # no browser: a token that does not refresh stops the run
        except SystemExit as e:
            raise Stop(f"{e}: the cases finished so far are kept, and `run` goes on from them") from None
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
        if parent_gone() and "trash" not in name:
            raise Stop("the recorder process that started this one has ended; no further call is made")
        for attempt in range(TRIES):
            self.count(name)
            if write:
                self._pace()
            self.calls[name] += 1
            self.last_tries["n"] += 1
            try:
                got = fn()
            except Exception as e:
                status = getattr(getattr(e, "resp", None), "status", None)
                refused = name == "files.create" and isinstance(status, int) and 400 <= status < 500
                if _is_http(e) and (refused or name == "files.update (trash)" and status == 404):
                    self.count(name, answered=True, refused=True)  # no gdoc made, a 5xx may have; one already gone
                if type(e).__name__ == "RefreshError":
                    raise Stop(f"the token did not refresh ({e}); log in by hand, then run again: the cases "
                               "finished so far are kept, and `run` goes on from them") from None
                if isinstance(e, UnicodeDecodeError):  # Drive.export decodes strictly
                    raise Unfinished(f"{name}: Google's answer is not UTF-8 ({e.reason} at byte {e.start})") from None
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
            else:
                self.count(name, answered=True)
                return got
        raise Unfinished(f"{name}: no answer after {TRIES} tries")

    def count(self, name: str, answered: bool = False, refused: bool = False) -> None:
        """Before each try: the try counted in the ledger of calls under its lock (`gate`), refused with Stop where it
        would pass the cap; init's `files.create` answered in place counts 2, for the update and the lookup it sends.
        The command's first try sets or raises the cap it asked for (`raise_caps`). A `files.create` counted is a gdoc
        alive at once; refused by Google with a 4xx, it is none, and a trash answered, or answered 404, is one fewer:
        each a call `owed` keeps back. A create answered 5xx or with no answer stays counted, since it may have made
        one. A fake of Google, and `Capped` of live.py, which counts its own, count nothing here. A fault of the
        ledger's own is the recorder's, never an answer of Google's for md2gdoc to meet."""
        try:
            if not answered:
                asked = os.environ.get(CALLS_ASKED)
                if asked and self.__dict__.get("asked") != asked:
                    most, mark = asked.split(" ", 1)
                    raise_caps(self.ledger, {"calls": int(most)}, mark=mark)
                    self.asked = asked
                gate(self.ledger, name, 2 if name == "files.update (for init's files.create)" else 1, pending=True)
            elif name == "files.update (trash)" or name == "files.create" and refused:
                _ledger_change(self.ledger, lambda led: led.__setitem__("alive", max(0, led.get("alive", 0) - 1)))
        except Exception as e:
            raise RecorderFault(f"the ledger of calls: {type(e).__name__}: {e}") from e

    # the Drive class's own methods, by the names the record uses for them
    def export(self, doc_id: str) -> str:
        return self.call("files.export", lambda: self.d.export(doc_id))

    def update(self, doc_id: str, markdown: str) -> int:
        return self.call("files.update", lambda: self.d.update(doc_id, markdown))

    def create(self, name: str, markdown: str) -> dict:
        count_doc()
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
            write_atomic(path, json.dumps(pool, indent=1) + "\n")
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
    edit is held against no request: of it `landed` says only whether the Doc's text is as it was."""
    if "error" not in entry:
        return doc_landing(before, after, entry["used"], entry["requests"])
    out = doc_landing(before, after, entry["used"], [])
    out["refused_and_the_text_is_as_before"] = out.pop("text_is_the_request_applied")
    return out


def raw_edits(case: dict) -> list[dict]:
    """The Doc edits the raw layer makes: all but those that are about the md2gdoc command that follows."""
    return [e for e in case["doc_edits"] if "command" not in e]


def edits_of(case: dict, side: str, footer: bool = False) -> list[dict]:
    """A case's edits of one side; with the footer on, for a case of the sample, the footer's own edits too."""
    more = {"doc_edits": cases_mod.FOOTER_DOC_EDITS, "file_edits": cases_mod.FOOTER_FILE_EDITS}[side]
    return case[side] + (more if footer and case["id"] in cases_mod.FOOTER_SAMPLE else [])


def _did(command: dict | None) -> dict | str:
    if not command:
        return "no md2gdoc command ran"
    return {k: command[k] for k in ("argv", "exit", "stdout", "stderr", "crash") if k in command}


def agreed(values: list) -> int | None:
    """The first of the values that another one equals, by its place; None when no two agree. A run that rests on
    a read that was not the settled one is never one of the two."""
    seen = [None if rests_on_unsettled(v) else digest(v) for v in values]
    return next((i for i, d in enumerate(seen) if d is not None and seen.count(d) > 1), None)


NOT_SETTLED = ("Google's answer: the last export md2gdoc read in the command was not the export the Doc settled on, "
               "so the run is no result")


def settle_runs(values: list[tuple[str, dict]], again, events: Events, scenario: str) -> tuple[dict | None, int]:
    """The value two runs of a scenario agree on, running it again (`again()` gives (run's name, value)) up to
    EXTRA_RUNS times while no two do; every run that gave something else becomes an event. A run in which the
    last export md2gdoc read was not the settled one counts for nothing, whatever it agrees with: it is an event,
    and the scenario is run again. Returns the value, or None when no two runs agreed, and how many runs it took."""
    while agreed([v for _, v in values]) is None and len(values) < 2 + EXTRA_RUNS:
        values.append(again())
    at = agreed([v for _, v in values])
    result = values[at][1] if at is not None else None
    for n, (run, value) in enumerate(values):
        fluke = rests_on_unsettled(value)
        if result is not None and not fluke and digest(value) == digest(result):
            continue
        base = result if result is not None else values[0][1]
        differs = differences(base, value) if n or result is not None else []
        if fluke:
            kind, cause = "rests_on_unsettled_read", NOT_SETTLED
        elif result is not None:
            kind, cause = "run_differs", cause_of(result, value)
        else:
            kind = "no_two_runs_agree"
            cause = "not known: no two runs of the scenario agree, so there is no result to compare a run with"
        events.add(kind, scenario, run, cause,
                   sent=value.get("edit", {}).get("kind", scenario), places=places(differs)[:40],
                   saw=value, did=_did(_command(value) or None), acted=acted(value, result),
                   start=value.get("_start", {}).get("how"))
    return result, len(values)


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
        self.refused: dict | None = None  # Google's refusal of the import itself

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
        self.refused = None
        try:
            state, doc, masker = self._import("import")
        except Exception as e:  # Google's answer to the bytes themselves, a 400: what there is to record of them
            if not _is_http(e):
                raise
            masker = Masker()
            masker.learn_doc(self.doc_id)
            self.refused = {"error": _http(e, masker), "_tries": dict(self.live.last_tries)}
            return {"route": [], **self.refused}
        self.first, self.first_text, self.unused = state, self.live.last_export[self.doc_id], (state, doc, masker)
        return {"route": [ROUTES["update"]], **state}

    def edit(self, edit: dict) -> dict:
        scenario = f"edits/{edit['id']}"
        if self.refused is not None:
            return {"edit": edit, "before_equals_import": True, "route": [],
                    "not_applicable": "Google refused the import, so there is no Doc to edit"}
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
        for edit in raw_edits(case):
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
    if how["runs_of_the_others"]:
        times[-1]["finished"] = now()  # the runs made again were made on the last run's Doc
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
        try:
            count_doc()  # at the limit it raises Stop, which is no Exception and so passes through here
        except Exception as e:
            raise RecorderFault(f"counting a Doc: {type(e).__name__}: {e}") from e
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
        read = reads_settled(command["traffic"], None, init["export_after"]["text"])
        if read is not None:
            init[UNSETTLED] = read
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
        want = renumbered(base["slim"])
        for n in range(1, 5):  # a read that still shows the Doc before the reset is read again
            doc = live.get_doc(self.doc_id)
            slim = slim_doc(doc, self.masker(part))
            if digest(renumbered(slim)) == digest(want):
                break
            self.events.add("transient_read", scenario, self.name,
                            "Google's answer: a `documents.get` read after a reset that was not the Doc after `init`",
                            sent=f"documents.get, read {n} of at most 4 after the reset",
                            saw={"differs_from_the_doc_after_init_at":
                                 places(differences(want, renumbered(slim)))[:20]},
                            did="nothing: the recorder read again" if n < 4 else
                                "nothing: the scenario starts from this Doc, and holds it as `before`")
            if n < 4:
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
            text, how = live.settle(self.doc_id, "sync")
            out.update({"export_after": T(masker.text(text)),
                        "documents.get": slim_doc(live.get_doc(self.doc_id), masker), "_settle": how})
            read = reads_settled(sync["traffic"], masker.text(base["export"]), out["export_after"]["text"])
            if read is not None:
                out[UNSETTLED] = read
            out["route"] = base["init"]["command"]["route"] + sync["route"]
        else:
            edit = next(e for e in edits_of(self.case, side, part == "footer") if e["id"] == edit_id)
            out["edit"] = edit
            done = True
            settled = masker.text(base["export"])  # the export that had settled before the command
            mine: list[str] = []
            doc_edit = edit if side == "doc_edits" else edit.get("with_doc")
            if doc_edit:  # a Doc edit; for a file edit that names one (`with_doc`), made before the file's
                made, text = make_doc_edit(live, self.doc_id, doc, doc_edit, masker)
                at = out if side == "doc_edits" else out.setdefault("doc_edit", {"edit": doc_edit})
                at.update(made)
                done = text is not None
                if done:
                    at["export_after_edit"] = T(masker.text(text))
                    at["documents.get_after_edit"] = {"documents.get": slim_doc(live.get_doc(self.doc_id), masker)}
                    at["landed"] = landed_in_doc(at, slim, at["documents.get_after_edit"]["documents.get"])
                    settled = at["export_after_edit"]["text"]
                    mine = [API_REFUSED if "error" in at else API_EDIT]
                elif side != "doc_edits":
                    out["not_applicable"] = "the Doc edit made first has no place: " + made["not_applicable"]
            if done and side == "file_edits":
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
                out["sync"] = self.command([edit.get("command", "sync"), FILE_NAME], proxy)
                out["file_after"] = self.file(masker)
                out["state_after"] = stored_state(self.md, masker)
                text, how = live.settle(self.doc_id, "sync")
                out.update({"export_after": T(masker.text(text)),
                            "documents.get": slim_doc(live.get_doc(self.doc_id), masker), "_settle": how})
                read = reads_settled(out["sync"]["traffic"], settled, out["export_after"]["text"])
                out["route"] = base["init"]["command"]["route"] + mine + out["sync"]["route"]
                last = out
                if edit.get("resolve") and f"<<<<<<< {md2gdoc.OURS}" in out["file_after"]["text"]:
                    # the markers taken out as a person would, the file's side kept; then `sync`
                    marked = self.md.read_bytes().decode("utf-8", errors="surrogateescape")
                    self.md.write_bytes(lower_side_dropped(marked).encode("utf-8", errors="surrogateescape"))
                    out["resolved"], last = self.sync_more(proxy, masker, out, "the markers resolved")
                    read = self._both(read, out["resolved"].pop("_reads"))
                # a second `sync` with nothing changed in between: in sync or not, and what it left
                out["sync_second"], _ = self.sync_more(proxy, masker, last, "a second sync")
                read = self._both(read, out["sync_second"].pop("_reads"))
                if read is not None:
                    out[UNSETTLED] = read
        self.events.reads(key, self.name, masker)
        if proxy.passing:
            command = out.get("sync") or out.get("command")
            self.events.add("error_in_command", key, self.name, "Google's answer: " + proxy.passing[0]["kind"],
                            sent=proxy.passing, saw=proxy.passing[0]["message"], did=_did(command))
            raise Interrupted(f"{key} met {proxy.passing[0]['kind']}")
        print(f"    tool {self.case['id']} {self.name} {part} {key}", flush=True)
        return out

    @staticmethod
    def _both(a: bool | None, b: bool | None) -> bool | None:
        return b if a is None else a if b is None else a and b

    def sync_more(self, proxy: Proxy, masker: Masker, before: dict, what: str) -> tuple[dict, dict]:
        """One more `sync` in a scenario, after the one `before` holds: the command, whether it says in sync, the
        file it was given where that is not the file the sync before left, and the file, the state and the export
        after it, each only where it is not what the sync before left. Returns that, and the three whole."""
        live = self.live
        out: dict = {}
        given = self.file(masker)
        if given != before["file_after"]:
            out["file_before_sync"] = given
        out["sync"] = sync = self.command(["sync", FILE_NAME], proxy)
        out["reports_in_sync"] = sync["stdout"]["text"].startswith("in sync")
        file, state = self.file(masker), stored_state(self.md, masker)
        if sync["route"]:  # it wrote the Doc
            text, out["_settle"] = live.settle(self.doc_id, what)
        else:
            text = live.export(self.doc_id)
        text = masker.text(text)
        same = {"file": file == given, "state": state == before["state_after"],
                "export": text == before["export_after"]["text"]}
        out["after_equals_before"] = same
        if not same["file"]:
            out["file_after"] = file
        if not same["state"]:
            out["state_after"] = state
        if not same["export"]:
            out["export_after"] = T(text)
            out["documents.get"] = slim_doc(live.get_doc(self.doc_id), masker)
        out["_reads"] = reads_settled(sync["traffic"], before["export_after"]["text"], text)
        return out, {"file_after": file, "state_after": state, "export_after": T(text)}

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
    return keys[at], keys[(at + max(1, len(keys) // 2)) % len(keys)]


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
    if agreed([init for _, init in made]) is None:
        made.append(one("C"))
    at = agreed([init for _, init in made])
    result = made[at][1] if at is not None else None
    for run, init in made:
        fluke = rests_on_unsettled(init)
        if result is not None and not fluke and digest(init) == digest(result):
            continue
        base = result if result is not None else made[0][1]
        if fluke:
            kind, cause = "rests_on_unsettled_read", NOT_SETTLED
        elif result is not None:
            kind, cause = "run_differs", cause_of(result, init)
        else:
            kind, cause = "no_two_runs_agree", "not known: no two runs of `init` agree"
        events.add(kind, "init", run.name, cause, sent="init --no-footer",
                   places=places(differences(base, init))[:40], saw=init, did=_did(init["command"]),
                   acted=acted(init, result), start="a newly created Doc")
    if result is None:
        raise Unfinished("init: no two of three runs agree on a read that was the settled one")
    good = [run for run, init in made if not rests_on_unsettled(init) and digest(init) == digest(result)][:2]
    close_runs(live, [run for run, _ in made if run not in good])
    runs[:] = good
    return result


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
        if how["runs_of_the_others"]:
            how["times"][-1]["finished"] = now()  # the runs made again were made on the last run's Doc
        # None: the case has one scenario, both runs made it right after `init`, and no run started from a reset
        how["first_after_init"] = {run.name: {"scenario": first, "agreed_with_the_reset_run": None
                                              if firsts[0] == firsts[1] else first not in how["runs_of_the_others"]}
                                   for run, first in zip(runs, firsts)}
        plain = _observed(PLAIN_ROUTE, init, values)
        on_plain(plain, how)
        footer = tool_footer(live, case, runs, footer_events) if "tool_footer" in case_sections(case) else None
        return {"tool": (plain, how), "tool_footer": footer}
    finally:
        close_runs(live, runs)


def close_runs(live: Live, runs: list) -> None:
    """Trash each run's Doc. A Doc that could not be trashed stays in `live.made`, which the parent sweeps: it
    never costs the section that was just finished."""
    for run in runs:
        try:
            run.close()
        except Exception as e:
            print(f"    a Doc was not trashed here ({type(e).__name__}); the run's end trashes it", file=sys.__stderr__,
                  flush=True)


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
    inits, results, times = [], {key: {} for key in keys}, []
    for run in runs:
        t0 = now()
        for n in range(1 + EXTRA_RUNS):
            try:
                init = run.init("footer")
            except Interrupted:
                continue
            if rests_on_unsettled(init):
                events.add("rests_on_unsettled_read", f"{run.name}: init", run.name if not n else f"{run.name}, again",
                           NOT_SETTLED, sent="init, the footer on", places=[], saw=init, did=_did(init["command"]),
                           acted=acted(init), start=IN_PLACE_OF_CREATE)
                continue
            inits.append(init)
            break
        else:
            raise Unfinished("init with the footer on met an error of Google's, or rested on a read that was not the "
                             "settled one, in every run")
        if not inits[-1].get("init_failed"):
            for key in keys:
                results[key][run.name] = [(run.name, run.attempt("footer", key, fresh=key == "sync_again"))]
        times.append({"started": t0, "finished": now()})
    again: dict = {}
    unsettled: list[str] = []
    if len(runs) == 2:
        for key, (a, b) in ((k, list(v.values())) for k, v in results.items() if len(v) == 2):
            if digest(neutral(a[0][1], shapes[0])) == digest(neutral(b[0][1], shapes[1])) \
                    and not rests_on_unsettled(a[0][1]) and not rests_on_unsettled(b[0][1]):
                continue
            for run, values in zip(runs, (a, b)):
                values.append((f"{run.name}, again", run.attempt("footer", key)))
                value, n = settle_runs(values, lambda: (f"{run.name}, again", run.attempt("footer", key)), events,
                                       f"{run.name}: {key}")
                again[f"{run.name}: {key}"] = n
                if value is None:  # no result: left out of the run's `observed`, and said
                    unsettled.append(f"{run.name}: {key}")
                values[:] = [(run.name, value)]
        if again:
            for t in times:
                t["finished"] = now()  # with the runs made again on its Doc
    for n, run in enumerate(runs):
        # by the run's name: a run whose `init` failed has no scenario, and takes none of the other run's
        values = {key: v[run.name][0][1] for key, v in results.items()
                  if run.name in v and v[run.name][0][1] is not None}
        out["runs"].append({"run": run.name, "id_shape": shapes[n], **times[n],
                            "observed": _observed(FOOTER_ROUTE, inits[n], values)})
    if len(runs) == 2:
        differs = differences(neutral(out["runs"][0]["observed"], shapes[0]),
                              neutral(out["runs"][1]["observed"], shapes[1]))
        out.update({"differ": bool(differs), "differences": differs[:60], "runs_again": again,
                    "no_two_runs_agreed": unsettled})
    return out


def tool_fresh(live: Live, case: dict, events: Events) -> dict:
    """The case's scenarios of FRESH_SAMPLE, each on a Doc of its own that `init` has just created, compared with
    what the record holds for the same scenario from a reset Doc; and its scenarios of FRESH_FOOTER_SAMPLE with
    the footer on, where this `init` creates the Doc itself, compared with each of the two footer-on runs, the
    id's mask taken out of both."""
    rec = load_record(case["id"]) or {}
    out: dict = {"route": "md2gdoc: init (files.create) for every scenario, then sync", "observed": {}}
    todo = [("plain", key) for key in cases_mod.FRESH_SAMPLE.get(case["id"], ()) if key in scenario_keys(case)]
    todo += [("footer", key) for key in cases_mod.FRESH_FOOTER_SAMPLE.get(case["id"], ())
             if key in scenario_keys(case, footer=True)]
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

def case_sections(case: dict) -> list[str]:
    """The sections a case's layers give it in a full recording, the samples aside. The footer-on part is run on
    the Docs the tool layer made, so it costs no Doc; a case says with `footer` whether it has it."""
    out = ["raw"] if "raw" in case["layers"] else []
    if "tool" in case["layers"]:
        out += ["tool", "tool_footer"] if case["footer"] else ["tool"]
    return out


def sections_of(case: dict, layer: str, route: str, fresh: bool) -> list[str]:
    """The sections a run asked for this way writes for a case."""
    if fresh:
        return ["tool_fresh"] if "tool" in case["layers"] else []
    if route == "create":
        return ["raw_create"] if "raw" in case["layers"] and layer in ("raw", "both") else []
    return [s for s in case_sections(case) if layer == "both" or s.startswith(layer)]


# What a section's new run sets aside with it: a result compared with the section when it was made.
WITH_IT = {"raw": ["raw"], "raw_create": ["raw_create"], "tool": ["tool", "tool_footer", "tool_fresh"],
           "tool_fresh": ["tool_fresh"]}
AGAIN_NOTE = "its section was run again by the same state of the recorder, and this is an event of the run before"


def set_aside(case: dict, section: str) -> None:
    """Before a section is run again: what the record holds of it is removed, and its events become earlier events,
    so that the file never holds a result beside the events of another run of it. The other cases are not touched."""
    old = load_record(case["id"])
    names = WITH_IT[section]
    if not old or not (any(n in old for n in names) or any(e["layer"] in names for e in old["events"])):
        return
    moved = [e for e in old["events"] if e["layer"] in names]
    kept = [e for e in old["events"] if e["layer"] not in names]
    earlier = old.get("earlier_events", []) + [
        {**{k: v for k, v in e.items() if k != "n"}, "recorded_by": recorder_stamp(), "set_aside": AGAIN_NOTE}
        for e in moved]
    rec = new_record(case)
    rec["events"] = [{**e, "n": n} for n, e in enumerate(kept, 1)]
    rec["earlier_events"] = [{"n": n, **{k: v for k, v in e.items() if k != "n"}} for n, e in enumerate(earlier, 1)]
    hand = old.get("hand", rec.pop("hand"))
    rec.pop("hand", None)
    for name in LAYERS:
        if name in old and name not in names:
            rec[name] = old[name]
    rec["hand"] = hand
    save_record(rec)


def scrub(text: str) -> str:
    """A message of Google's or of Python's for the status file: nothing in it that reads as an id or an address."""
    text = _LONG.sub(lambda m: "ID" if _looks_like_id(m.group(0)) else m.group(0), str(text))
    for raw, token in ((str(Path.home()), "HOME"),):
        text = text.replace(raw, token)
    return _EMAIL.sub("EMAIL", text)[:600]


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
        if report_to is not None:  # by a rename, so the parent never reads half of it
            fresh = report_to.with_name(report_to.name + ".part")
            fresh.write_text(json.dumps(report), encoding="utf-8")
            os.replace(fresh, report_to)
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
        count = len(events.items)
        report["events"] += count
        write_case(case, {section: body} if body is not None else None, events.items)
        events.items = []
        so_far()
        print(f"{label}: {status} in {round(time.time() - t0)}s, {count} events", flush=True)

    so_far()
    try:
        _work(ids, layer, route, slot, drift, fresh, live, report, done, so_far)
    finally:
        so_far()  # whatever ended the process, what it created and wrote is said
    return report


def _work(ids: list[str], layer: str, route: str, slot: int, drift: bool, fresh: bool, live: Live, report: dict,
          done, so_far) -> None:
    for case_id in ids:
        case = cases_mod.BY_ID[case_id]
        wanted = sections_of(case, layer, route, fresh)
        for section in [s for s in wanted if s != "tool_footer"]:
            t0, events, more = time.time(), Events(live, section), Events(live, "tool_footer")
            if not drift:
                set_aside(case, section)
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
                for name in [section] + (["tool_footer"] if section == "tool" and "tool_footer" in wanted else []):
                    if f"{case_id} {name}" not in (report["drift"] if drift else report["cases"]):
                        report["cases"][f"{case_id} {name}"] = {"status": "unfinished", "why": scrub(e)}
                if not drift:
                    write_case(case, None, events.items + more.items)
                    report["events"] += len(events.items) + len(more.items)
                so_far()
                print(f"{case_id} {section}: unfinished: {scrub(e)}", flush=True)


def join_reports(scratch: Path) -> dict:
    """One report from those the recorder processes have written so far, each whole as far as it goes."""
    report: dict = {"cases": {}, "drift": {}, "calls": collections.Counter(), "retries": 0, "created": 0,
                    "events": 0, "left": []}
    for path in sorted(scratch.glob("*.json")):
        try:
            r = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        report["cases"].update(r.get("cases", {}))
        report["drift"].update(r.get("drift", {}))
        report["calls"].update(r.get("calls", {}))
        report["left"] += r.get("left", [])
        for key in ("retries", "created", "events"):
            report[key] += r.get(key, 0)
    report["calls"] = dict(sorted(report["calls"].items()))
    return report


def stop_all(procs: list) -> None:
    """End recorder processes: asked first, so each trashes the Docs it made, then killed."""
    for proc in procs:
        if proc.poll() is None:
            proc.terminate()
    until = time.time() + 60
    for proc in procs:
        try:
            proc.wait(timeout=max(1, until - time.time()))
        except subprocess.TimeoutExpired:
            proc.kill()


def spread(ids: list[str], args, drift: bool, scratch: Path, on_case=lambda case_id: None) -> dict:
    """Run the cases over `--jobs` recorder processes, one case to a process, each process on the reused Doc of
    its slot; one report, joined from the files under `scratch` each process keeps as it goes. `on_case` is called
    as each case's process ends. A process that ends on a fault of the recorder's own, or that was told to stop,
    ends every other at once. One that ends early for another reason has its case handed out once more; a case
    whose process ends early twice is left unfinished and named in `faulted`, and the run goes on."""
    started = time.time()
    fresh = bool(getattr(args, "fresh", False))
    queue, free = list(ids), list(range(max(1, min(args.jobs, len(ids)))))
    tries: collections.Counter = collections.Counter()
    running: dict[int, tuple] = {}
    faulted: dict[str, str] = {}
    ended = None  # RECORDER_FAULT or STOPPED, once a process ends with it
    env = {**os.environ, PARENT: str(os.getpid())}
    try:
        while (queue and ended is None) or running:
            while queue and free and ended is None:
                case_id, slot = queue.pop(0), free.pop(0)
                cmd = [sys.executable, str(Path(__file__).resolve()), "drift" if drift else "run", "--only", case_id,
                       "--layer", args.layer, "--route", args.route, "--slot", str(slot),
                       "--report", str(scratch / f"{case_id}.{tries[case_id]}.json")] + (["--fresh"] if fresh else [])
                running[slot] = (subprocess.Popen(cmd, env=env), case_id)
            time.sleep(0.5)
            for slot, (proc, case_id) in list(running.items()):
                code = proc.poll()
                if code is None:
                    continue
                del running[slot]
                free.append(slot)
                if code in (RECORDER_FAULT, STOPPED):
                    if ended is None:
                        ended = code
                        print("a recorder process ended " + ("on a fault of the recorder's own" if code ==
                              RECORDER_FAULT else "because it was told to stop (the token, the limit or a signal)")
                              + f" at {case_id}: every other is stopped now, and no further case is started",
                              file=sys.stderr, flush=True)
                        stop_all([p for p, _ in running.values()])
                elif code != 0 and ended is not None:
                    queue.insert(0, case_id)  # ended by the stop, not by itself: not started, as far as it got
                    continue
                elif code != 0:
                    tries[case_id] += 1
                    if tries[case_id] < 2:
                        print(f"the recorder process of {case_id} ended early (exit {code}); the case is handed out "
                              "once more", file=sys.stderr, flush=True)
                        queue.append(case_id)
                        continue
                    faulted[case_id] = f"its recorder process ended early twice, the second time with exit {code}"
                    print(f"{case_id}: {faulted[case_id]}; left unfinished, the run goes on", file=sys.stderr,
                          flush=True)
                on_case(case_id)
    finally:
        stop_all([p for p, _ in running.values()])
    report = join_reports(scratch)
    report.update({"fault": ended == RECORDER_FAULT, "stopped": ended == STOPPED, "faulted": faulted,
                   "not_started": queue, "seconds": round(time.time() - started)})
    return report


def check_state() -> None:
    """A recording is one state of record.py, cases.py and store.py from `begin` on: a command that writes to the
    record, or compares with it, ends here when the three files are not the ones `begin` saw."""
    began = load_status().get("recorder")
    if began != recorder_stamp():
        raise SystemExit("record.py: " + ("no recording was begun in this folder" if began is None else
                                          "record.py, cases.py or store.py changed since `begin`")
                         + ": run `begin` first; a change to the recorder means every case is recorded again")


def scope_ids() -> list[str]:
    """The cases this folder's recording is of: all of cases.py, or those `begin --scope` named (a smoke run)."""
    scope = load_status().get("scope")
    return [c["id"] for c in cases_mod.CASES if scope is None or c["id"] in scope]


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
                                      "not_applicable_so_nothing_compared": 0, "one_scenario_so_no_reset_run": 0},
                 "fresh_sample": {"compared": 0, "equal_to_the_reset_result": 0, "differed": []},
                 "fresh_sample_footer_on": {"compared": 0, "equal_to_the_reset_result": 0, "differed": []},
                 "footer_runs": {"cases": 0, "the_two_runs_differ": []},
                 "earlier_events": {"events": 0, "by_recorder": collections.Counter(),
                                    "by_cause": collections.Counter()},
                 "md2gdoc_acted_on_a_one_off_answer": [], "no_two_runs_agreed": [],
                 "tiers": collections.Counter(), "hand_edits": 0, "imports_google_refused": [],
                 "inits_that_failed": [], "results_that_rest_on_an_unsettled_read": [],
                 "edits_where_google_changed_more_than_it_was_sent": [],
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
                if event.get("acted") and event["kind"] in ("run_differs", "no_two_runs_agree",
                                                            "rests_on_unsettled_read"):
                    did = event["did"] if isinstance(event["did"], dict) else {}
                    exits = did["exit"] if "exit" in did else sorted(
                        {v["exit"] for v in did.values() if isinstance(v, dict) and "exit" in v}, key=str)
                    out["md2gdoc_acted_on_a_one_off_answer"].append({
                        "case": case_id, "in": name, "n": event["n"], "recorder": event["recorder"],
                        "layer": event["layer"], "scenario": event["scenario"], "run": event["run"],
                        "kind": event["kind"], "exit": exits, "cause": event["cause"].split(":")[0],
                        "md2gdoc": event["acted"]})
        out["tiers"][rec.get("tier", "none")] += 1
        out["hand_edits"] += len(rec.get("hand", {}).get("edits", []))
        if "error" in (rec.get("raw", {}).get("observed", {}).get("import") or {}):
            out["imports_google_refused"].append(case_id)
        if rec.get("tool", {}).get("observed", {}).get("init_failed"):
            out["inits_that_failed"].append(case_id)
        for part, seen in ([("tool", rec["tool"]["observed"])] if "tool" in rec else []) + [
                (f"tool_footer {r['run']}", r["observed"]) for r in rec.get("tool_footer", {}).get("runs", [])]:
            entries = [("init", seen["init"]), ("sync_again", seen.get("sync_again") or {})]
            entries += [(f"{g}/{k}", v) for g in ("doc_edits", "file_edits") for k, v in seen.get(g, {}).items()]
            for key, entry in entries:
                if rests_on_unsettled(entry):
                    out["results_that_rest_on_an_unsettled_read"].append(f"{case_id} {part} {key}")
                landed = entry.get("landed", {})
                if landed.get("text_is_the_request_applied") is False or landed.get("rest_equals_before") is False:
                    out["edits_where_google_changed_more_than_it_was_sent"].append(f"{case_id} {part} {key}")
        for edit_id, entry in rec.get("raw", {}).get("observed", {}).get("edits", {}).items():
            landed = entry.get("landed", {})
            if landed.get("text_is_the_request_applied") is False or landed.get("rest_equals_before") is False:
                out["edits_where_google_changed_more_than_it_was_sent"].append(f"{case_id} raw edits/{edit_id}")
        if "raw" in rec and "raw_create" in rec:
            a, b = rec["raw"]["observed"].get("import"), rec["raw_create"]["observed"]["import"]
            same = a is not None and a.get("export") == b.get("export") and "export" in b and \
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
                if first["agreed_with_the_reset_run"] is None:
                    out["first_after_init"]["one_scenario_so_no_reset_run"] += 1
                    continue
                if edit_id and "not_applicable" in body["observed"][side].get(edit_id, {}):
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
    for key in ("sections", "events", "events_by_cause", "tiers"):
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


def save_status(status: dict, count: bool = True) -> None:
    """Write the status file. With `count` false the summary, which reads every case file, is left as it was: a
    run does that as each case ends, and counts at its end; `record.py status` counts at any time."""
    status["cases"] = dict(sorted(status["cases"].items()))
    runs = status["runs"]
    fresh = sum(_docs(r) for r in runs if r.get("fresh"))
    smoke = sum(_docs(r) for r in runs if r.get("beside_the_recording"))
    created = sum(_docs(r) for r in runs) - fresh - smoke
    earlier = sum(r["docs_created"] for r in status.get("earlier_recordings", []))
    cases = len(status["scope"]) if status.get("scope") else len(cases_mod.CASES)
    ledger = docs_counted() if (pool_dir() / LEDGER).exists() else (status.get("docs") or {}).get("ledger_of_step_1b")
    status["docs"] = {
        "limit_per_case": DOCS_PER_CASE, "cases": cases, "ledger_of_step_1b": ledger, "ledger_limit": DOCS_LIMIT,
        "this_recording": {"created": created, "per_case": round(created / cases, 2),
                           "by_the_fresh_samples_beside_it": fresh},
        "smoke_runs_before_it": smoke, "earlier_recordings": earlier,
        "all_the_status_file_counts": created + fresh + smoke + earlier}
    if count or "summary" not in status:
        status["summary"] = summary(status)
    RECORD_DIR.mkdir(parents=True, exist_ok=True)
    write_atomic(STATUS_FILE, store.lines(status, 0, 4) + "\n")


def _recorded(case_id: str, sections: list[str], status: dict) -> bool:
    """Whether every one of these sections of a case was finished by this recording: the status file says so and
    the case's file holds each that the run wrote."""
    said = status["cases"].get(case_id, {})
    if not sections or any(said.get(x, {}).get("status") not in ("finished", "unstable") for x in sections):
        return False
    rec = load_record(case_id) or {}
    return all(x in rec or said[x]["status"] == "unstable" for x in sections)


def cmd_run(args) -> int:
    fresh = bool(args.fresh)
    if args.slot is not None:  # a process of `--jobs`: do the work, the parent reads the report file
        work(args.only, args.layer, args.route, args.slot, False, fresh, Path(args.report))
        return 0
    check_state()
    default = [i for i in scope_ids() if i in ({*cases_mod.FRESH_SAMPLE, *cases_mod.FRESH_FOOTER_SAMPLE} if fresh
                                               else cases_mod.CREATE_SAMPLE if args.route == "create"
                                               else cases_mod.BY_ID)]
    ids = args.only or default
    unknown = [i for i in ids if i not in cases_mod.BY_ID]
    if unknown:
        raise SystemExit(f"record.py: no such case: {', '.join(unknown)}")
    status = load_status()
    for run in status["runs"]:  # a run that ended with no word: killed, or the machine went down
        if run.pop("in_progress", None):
            run["died"] = "the run ended without saying why: killed, or the machine stopped"
    if not args.again:  # a case this recording has finished is not made again: so a run that died is run again
        have = [i for i in ids if _recorded(i, sections_of(cases_mod.BY_ID[i], args.layer, args.route, fresh),
                                            status)]
        ids = [i for i in ids if i not in have]
        if have:
            print(f"{len(have)} cases are finished and kept (`--again` records them again); {len(ids)} to record",
                  flush=True)
    started, t0 = now(), time.time()
    entry = {"command": "run " + " ".join(f"--{k} {v}" for k, v in (("layer", args.layer), ("route", args.route),
                                                                    ("jobs", args.jobs)))
             + (" --fresh" if fresh else "") + (" --again" if args.again else "")
             + (" --only " + " ".join(args.only) if args.only and len(args.only) <= 12 else
                f" --only ({len(args.only)} cases)" if args.only else ""),
             "recorder": RECORDER, "cases": len(ids), "started": started, "fresh": fresh, "in_progress": True}
    status["runs"].append(entry)
    save_status(status, count=False)
    scratch = Path(tempfile.mkdtemp(prefix="md2gdoc-roundtrip-report-"))

    def into_status(case_ids: list[str], report: dict, last: bool = False, died: str | None = None) -> dict:
        """What the run has done so far, into the status file: these cases' sections and the digest of their
        events, and the run's own entry. Written as each case ends, so a run that is killed keeps its cases."""
        status = load_status()
        for case_id in case_ids:
            for section in sections_of(cases_mod.BY_ID[case_id], args.layer, args.route, fresh):
                why = report.get("faulted", {}).get(case_id, ENDED_FIRST)
                result = report["cases"].get(f"{case_id} {section}", {"status": "unfinished", "why": why})
                status["cases"].setdefault(case_id, {})[section] = result
                for name in WITH_IT.get(section, [])[1:]:  # set aside with it, and not made again by this run
                    if f"{case_id} {name}" not in report["cases"]:
                        status["cases"][case_id].pop(name, None)
            rec = load_record(case_id)
            if rec is not None:  # the events as this run left them: a later change to them fails a test
                status.setdefault("events_sha256", {})[case_id] = events_digest(rec)
        mine = next(r for r in status["runs"] if r.get("started") == started and r["command"] == entry["command"])
        by = collections.defaultdict(list)
        for label, result in sorted(report["cases"].items()):
            by[result["status"]].append(label)
        mine.update({"seconds": round(time.time() - t0), "calls": report["calls"], "tried_again": report["retries"],
                     "docs_created": report["created"], "events": report["events"],
                     "finished": len(by["finished"]), "unstable": by["unstable"], "unfinished": by["unfinished"]})
        if last:
            mine.pop("in_progress", None)
            mine.update({"docs_trashed_after_a_process_ended_early": report.get("swept", 0),
                         "a_recorder_fault_ended_it": bool(report.get("fault")),
                         "stopped": bool(report.get("stopped")), "faulted": report.get("faulted", {}),
                         "not_started": report.get("not_started", []), **({"died": died} if died else {})})
        save_status(status, count=last)
        return by

    report, died = None, None
    try:
        report = spread(ids, args, drift=False, scratch=scratch,
                        on_case=lambda case_id: into_status([case_id], join_reports(scratch)))
    except BaseException as e:  # the status file is written whatever ended the run
        died = f"{type(e).__name__}: {scrub(e)}"
        raise
    finally:
        if report is None:
            report = {**join_reports(scratch), "fault": False, "seconds": round(time.time() - t0)}
        try:
            report["swept"] = Live().sweep(report["left"]) if report["left"] else 0  # only this run's own Docs
        except BaseException as e:
            report["swept"], died = 0, (died or "") + f"; the Docs left were not trashed: {type(e).__name__}"
        # at a death only the cases that reported are written: one cut off mid-way stays as it was, to be run again
        said = {label.split(" ")[0] for label in report["cases"]}
        by = into_status([i for i in ids if died is None and not report.get("stopped") or i in said], report,
                         last=True, died=died)
        shutil.rmtree(scratch, ignore_errors=True)
    for name in ("finished", "unstable", "unfinished"):
        print(f"{name}: {len(by[name])}" + (f" ({', '.join(by[name])})" if by[name] and name != "finished" else ""))
    for case_id, why in report.get("faulted", {}).items():
        print(f"a fault at {case_id}: {why}")
    print(f"{sum(report['calls'].values())} calls to Google in {report['seconds']}s, {report['retries']} tried "
          f"again; {report['created']} Docs created, {report['swept']} left by a process that ended early "
          f"trashed; {report['events']} events; {docs_counted()['created']} Docs in the ledger of step 1b")
    if report.get("fault"):
        return RECORDER_FAULT
    if report.get("stopped"):
        return STOPPED
    return 0 if not by["unstable"] and not by["unfinished"] else 4


def cmd_token(args) -> int:
    """Ask Google for a new access token with the stored refresh token, and write nothing: whether a run started
    now can refresh. The OAuth app is in Testing status, where a refresh token lasts seven days from the login."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    token = md2gdoc.profile_dir(None) / md2gdoc.TOKEN_FILE
    if not token.exists():
        raise SystemExit(f"record.py: no token file {token.name}: log in with md2gdoc first")
    creds = Credentials.from_authorized_user_file(token)
    try:
        creds.refresh(Request())
    except Exception as e:
        raise SystemExit(f"record.py: the token did not refresh ({type(e).__name__}: {scrub(e)}); log in by hand "
                         "with md2gdoc before a recording is begun") from None
    age = round((time.time() - token.stat().st_mtime) / 3600, 1)
    print(f"the token refreshed; the token file was last written {age} hours ago (at a login or a refresh: the "
          "file does not say which, so it does not say when the seven days end)")
    return 0


def cmd_drift(args) -> int:
    if args.slot is not None:
        work(args.only, args.layer, args.route, args.slot, True, False, Path(args.report))
        return 0
    check_state()
    seed = args.seed if args.seed is not None else int(time.time())
    # the sample is of the cases that have a section of the layer asked for
    have = [i for i in recorded_ids() if i in cases_mod.BY_ID
            and sections_of(cases_mod.BY_ID[i], args.layer, args.route, False)]
    ids = args.only or sorted(random.Random(seed).sample(have, min(args.sample, len(have))))
    print(f"drift: seed {seed}; cases {', '.join(ids)}; the record's results are not changed", flush=True)
    started = now()
    scratch = Path(tempfile.mkdtemp(prefix="md2gdoc-roundtrip-report-"))
    try:
        report = spread(ids, args, drift=True, scratch=scratch)
        report["swept"] = Live().sweep(report["left"]) if report["left"] else 0
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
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
        "command": f"drift --layer {args.layer} --route {args.route} --jobs {args.jobs} --seed {seed} "
                   f"--sample {len(ids)}",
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
    """Every raw-layer case again, in texts of up to COMBINED_MOST cases (`cases.combined_groups`), each case
    under a heading of its own: whether its part of the export is the export it gave alone."""
    check_state()
    scope = set(scope_ids())
    groups, left_out = cases_mod.combined_groups([c for c in cases_mod.CASES if c["id"] in scope], COMBINED_MOST)
    live = Live()
    doc_id = live.pool_doc(COMBINED_NAME)
    started, t0 = now(), time.time()
    out: dict = {"format": FORMAT, "route": "files.update", "account": ACCOUNT, "md2gdoc": tool_commit(),
                 "recorder": recorder_stamp(), "cases_in_one_text_at_most": COMBINED_MOST,
                 "left_out": left_out, "groups": []}
    same, other, unstable = [], [], []
    for name, chosen in groups:
        text = cases_mod.combined(chosen)
        exports, times = [], []
        for _ in range(2):
            t = now()
            live.update(doc_id, BETWEEN)
            between, _how = live.settle(doc_id, "the text between two runs", present=BETWEEN.strip())
            live.update(doc_id, text)
            # an image comes back as its bytes, which no record keeps (`mask_data`)
            exports.append(mask_data(live.settle(doc_id, "the import", differs_from=between)[0]))
            times.append({"started": t, "finished": now()})
        group: dict = {"group": name, "input_sha256": digest(T(text)), "runs": times,
                       "digests": [digest(T(e)) for e in exports], "input": T(text),
                       "transient_reads": [{"after": t["after"], "read": t["read"], "of": t["of"],
                                            "is_export_before": t["is_export_before"]} for t in live.transients]}
        live.transients.clear()
        if exports[0] != exports[1]:
            group["unstable"] = differences(exports[0], exports[1], "export")
            unstable.append(name)
            print(f"combined {name}: unstable, the two exports differ: {group['unstable'][0]}", flush=True)
        else:
            parts = split_combined(exports[0])
            group["export"] = T(exports[0])
            group["cases"] = {}
            for c in chosen:
                rec = load_record(c["id"])
                alone = (rec["raw"]["observed"].get("import") or {}).get("export", {}).get("text") \
                    if rec and "raw" in rec else None
                part = parts.get(c["id"])
                entry: dict = {"heading_found": part is not None, "alone_recorded": alone is not None}
                if part is not None:
                    entry["part"] = T(part)
                if part is not None and alone is not None:
                    # the blank lines between a heading and a case are the combining's, so they are not compared
                    entry["equals_alone"] = part.strip("\n") == alone.strip("\n")
                group["cases"][c["id"]] = entry
                (same if entry.get("equals_alone") else other).append(c["id"])
            print(f"combined {name}: {len(chosen)} cases", flush=True)
        out["groups"].append(group)
    print(f"combined: {len(same)} cases as alone; {len(other)} differ or were not found: {', '.join(other)}; "
          f"groups whose two runs differ: {', '.join(unstable) or 'none'}; left out: {len(left_out)}")
    RECORD_DIR.mkdir(parents=True, exist_ok=True)
    write_atomic(COMBINED_FILE, store.lines(out, 0, 5) + "\n")
    status = load_status()
    status["runs"].append({"command": "combined", "recorder": RECORDER, "cases": len(same) + len(other),
                           "groups": len(groups), "started": started,
                           "seconds": round(time.time() - t0), "calls": dict(live.calls),
                           "tried_again": live.retries, "docs_created": live.created, "differ": other,
                           "unstable_groups": unstable, "left_out": sorted(left_out)})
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
    status["recorder"] = recorder_stamp()  # the state every later command of this recording must be
    status.pop("scope", None)
    if args.scope:
        unknown = [i for i in args.scope if i not in cases_mod.BY_ID]
        if unknown:
            raise SystemExit(f"record.py: no such case: {', '.join(unknown)}")
        status["scope"] = sorted(args.scope)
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
    write_atomic(RECORD_DIR / store.SHARED_FILE, store.dump_shared(shared))
    for rec in records:
        save_record(rec)
    save_status(load_status())
    size = load_status()["summary"]["size"]
    print(f"{len(records)} case files, {len(shared)} shared values; {size['bytes']} bytes in {size['files']} files, "
          f"{size['bytes_per_case']} a case")
    return 0


def hand_entry(step_id: str, step: dict, layer: str, before: dict, after: dict, rec: dict) -> dict:
    """What the record keeps of an edit a person made in the Docs editor: the Doc and its export before and after,
    the paragraphs whose text changed, the elements that changed in anything, and how the result compares with the
    Docs API edit the step names, where it names one and the record holds it. `hand_only` says the result is not
    one the record has from the API: it differs from that edit's, or no API edit does what the step does."""
    a, b = before["documents.get"], after["documents.get"]
    old, new = _elements(a), _elements(b)
    lead = 0
    while lead < min(len(old), len(new)) and old[lead][1] == new[lead][1]:
        lead += 1
    tail = 0
    while tail < min(len(old), len(new)) - lead and old[-1 - tail][1] == new[-1 - tail][1]:
        tail += 1
    entry: dict = {"step": step_id, "kind": step["kind"], "do": step["do"], "at": now(), "layer": layer,
                   "route": ["files.update" if layer == "raw" else "files.create", "hand edit"],
                   "recorder": recorder_stamp(), "md2gdoc": tool_commit(), "before": before, "after": after,
                   "landed": landing(paragraphs(doc_text(a)[0]), paragraphs(doc_text(b)[0])),
                   "elements_changed": {"before": [_element_text(el) for el, _ in old[lead:len(old) - tail]],
                                        "after": [_element_text(el) for el, _ in new[lead:len(new) - tail]]},
                   "export_changed": before["export"] != after["export"]}
    api = step.get("api")
    entry["compared_with"] = None
    if api:
        seen = rec.get(layer, {}).get("observed", {})
        was = seen.get("edits" if layer == "raw" else "doc_edits", {}).get(api)
        theirs = None if was is None else was.get("after", {}).get("export") if layer == "raw" else \
            was.get("export_after_edit")
        if theirs is not None:
            entry["compared_with"] = f"{layer} {api} ({was['edit']['kind']})"
            entry["equals_the_api_edit_s_export"] = theirs == after["export"]
    entry["hand_only"] = not entry.get("equals_the_api_edit_s_export", False)
    return entry


def cmd_hand(args) -> int:
    """One edit made by a person in the Docs editor (`cases.HAND_STEPS`): the case goes to a Doc, the command says
    what to do and waits, then reads the Doc again and stores both under `hand` in the case's file. On the tool
    layer the Doc is the one `init --no-footer` creates, and `sync` runs after the edit. Nothing here makes the
    edit: with no change in the Doc, nothing is stored."""
    check_state()
    case, step = cases_mod.BY_ID.get(args.case), cases_mod.HAND_STEPS.get(args.step)
    if case is None or step is None:
        raise SystemExit(f"record.py: no such case or step; the steps: {', '.join(cases_mod.HAND_STEPS)}")
    rec = load_record(case["id"])
    if rec is None:
        raise SystemExit(f"record.py: {case['id']} is not recorded; a hand edit is stored in a recorded case's file")
    live, started, t0 = Live(), now(), time.time()
    events = Events(live, "hand")
    run = None
    try:
        if args.layer == "raw":
            doc_id = live.pool_doc(HAND_NAME)
            live.update(doc_id, BETWEEN)
            between, _ = live.settle(doc_id, "the text between two runs", present=BETWEEN.strip())
            live.update(doc_id, case["markdown"])
            text, _ = live.settle(doc_id, "the import", differs_from=between)
            masker = Masker()
            masker.learn_doc(doc_id)
        else:
            run = ToolRun(live, case, "hand", events)
            init = run.init("plain")
            if init.get("init_failed"):
                raise SystemExit("record.py: `init` failed for this case, so there is no Doc to edit")
            doc_id, masker, text = run.doc_id, run.masker("plain"), run.base["plain"]["export"]
        before = {"export": T(masker.text(text)), "documents.get": slim_doc(live.get_doc(doc_id), masker)}
        print(f"\n{case['id']}, step {args.step}: {step['kind']}\n\nOpen https://docs.google.com/document/d/"
              f"{doc_id}/edit and do exactly this:\n")
        for n, line in enumerate(step["do"], 1):
            print(textwrap.fill(f"{n}. {line}", 100, subsequent_indent="   "))
        input("\nPress Enter here when it is done (Ctrl-C stores nothing). ")
        text, _ = live.settle(doc_id, "the hand edit")
        after = {"export": T(masker.text(text)), "documents.get": slim_doc(live.get_doc(doc_id), masker)}
        if digest(renumbered(before["documents.get"])) == digest(renumbered(after["documents.get"])) \
                and before["export"] == after["export"]:
            print("The Doc is as it was before: nothing is stored. Was the edit made in this Doc?")
            return 4
        entry = hand_entry(args.step, step, args.layer, before, after, rec)
        if run is not None:
            proxy = Proxy(live, masker, on=doc_id)
            entry["sync"] = run.command(["sync", FILE_NAME], proxy)
            entry["file_after"], entry["state_after"] = run.file(masker), stored_state(run.md, masker)
            text, _ = live.settle(doc_id, "sync")
            entry["export_after"] = T(masker.text(text))
            entry["documents.get_after_sync"] = slim_doc(live.get_doc(doc_id), masker)
            read = reads_settled(entry["sync"]["traffic"], None, entry["export_after"]["text"])
            if read is not None:
                entry[UNSETTLED] = read
    finally:
        if run is not None:
            run.close()
    live.transients.clear()
    rec["hand"]["edits"].append(entry)
    rec["hand"]["note"] = "edits a person made in the Docs editor, each run once and dated; no test runs them again"
    save_record(rec)
    status = load_status()
    status["runs"].append({"command": f"hand {case['id']} {args.step} --layer {args.layer}", "recorder": RECORDER,
                           "cases": 1, "started": started, "seconds": round(time.time() - t0),
                           "calls": dict(live.calls), "tried_again": live.retries, "docs_created": live.created,
                           "hand": True})
    save_status(status)
    print(f"stored under `hand` in {record_path(case['id']).name}: text changed in {len(entry['landed']['before'])} "
          f"paragraphs, to {len(entry['landed']['after'])}; compared with {entry['compared_with'] or 'no API edit'}; "
          f"hand-only: {entry['hand_only']}")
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
    calls_help = ("the cap on the running total of calls to Google that record.py, hand.py and pilot.py share and keep "
                  "across runs, every try counted before it is sent, in a ledger outside the repository: set at its "
                  "first use, only raised after, at the command's first call (`use_calls`)")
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
        p.add_argument("--calls", type=int, metavar="CAP", help=calls_help)
        if name == "run":
            p.add_argument("--again", action="store_true",
                           help="record again the cases this recording has finished")
            p.add_argument("--fresh", action="store_true",
                           help="the scenarios FRESH_SAMPLE and FRESH_FOOTER_SAMPLE name, each on a Doc of "
                                "its own, newly created, compared with the recorded result from a reset Doc")
        if name == "drift":
            p.add_argument("--sample", type=int, default=5, metavar="N", help="how many recorded cases")
            p.add_argument("--seed", type=int, help="the sample's seed (default: the clock's, printed)")
        p.set_defaults(fn=fn)
    p = sub.add_parser("combined", help="all cases in one Doc, each compared with itself alone")
    p.add_argument("--calls", type=int, metavar="CAP", help=calls_help)
    p.set_defaults(fn=cmd_combined)
    sub.add_parser("list", help="the cases and what is recorded of each").set_defaults(fn=cmd_list)
    p = sub.add_parser("events", help="the events the record holds: a run that gave another result, an error "
                                      "md2gdoc met, a read of the export that was not the settled one")
    p.add_argument("--only", nargs="+", metavar="ID", help="these cases only")
    p.set_defaults(fn=cmd_events)
    p = sub.add_parser("begin", help="begin a recording: remove every section, keep every event as an earlier one, "
                                     "set the status file's runs aside; offline")
    p.add_argument("--why", required=True, help="why the recording before this one is set aside")
    p.add_argument("--scope", nargs="+", metavar="ID", help="record these cases only: a smoke run, in another folder")
    p.set_defaults(fn=cmd_begin)
    sub.add_parser("coverage", help="which lines of push_form, normalize, _fold_code_runs, replay and plan_edits "
                                    "the recorded commands reach, offline").set_defaults(fn=cmd_coverage)
    p = sub.add_parser("status", help="count the record again into the status file, offline")
    p.add_argument("--uncounted", type=int, default=0, metavar="N",
                   help="add N Docs created beside the recording, by a smoke run, to the status file")
    p.add_argument("--why", help="with --uncounted: which run, and how the number is known")
    p.set_defaults(fn=cmd_status)
    sub.add_parser("repack", help="keep once, in record/_shared.json, each value two or more case files hold; "
                                  "offline, and no value changes").set_defaults(fn=cmd_repack)
    p = sub.add_parser("hand", help="store an edit a person makes in the Docs editor: says what to do, waits, "
                                    "reads the Doc before and after")
    p.add_argument("case")
    p.add_argument("step", help="a key of cases.HAND_STEPS")
    p.add_argument("--layer", choices=("raw", "tool"), default="raw",
                   help="raw: the case's bytes in a reused Doc; tool: the Doc `init` creates, and `sync` after the "
                        "edit")
    p.add_argument("--calls", type=int, metavar="CAP", help=calls_help)
    p.set_defaults(fn=cmd_hand)
    p = sub.add_parser("show", help="a case's record, or a part of it, every pointer followed")
    p.add_argument("case")
    p.add_argument("path", nargs="?", help="such as tool/observed/doc_edits/D01")
    p.set_defaults(fn=cmd_show)
    sub.add_parser("recount", help="count the gdocs alive in the ledger of calls again from the pool's lists of gdocs "
                                   "not trashed, offline").set_defaults(fn=cmd_recount)
    sub.add_parser("token", help="ask Google for a new access token and write nothing: can a run started now "
                                 "refresh").set_defaults(fn=cmd_token)
    args = parser.parse_args(argv)
    live = args.command in ("run", "drift", "combined", "hand") and getattr(args, "slot", None) is None
    if live and args.calls is None:  # a process of `--jobs` counts in its parent's ledger, named by CALLS
        raise SystemExit(f"record.py: {args.command} calls Google, so it is given --calls CAP, the cap on the running "
                         "total of calls that record.py, hand.py and pilot.py share")

    def stop(signum, frame):  # SIGTERM or SIGHUP: an exception, so every `finally` runs and what is done is kept
        raise Stop(f"signal {signal.Signals(signum).name}")

    if args.command in ("run", "drift", "combined", "hand"):
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, stop)
    try:
        if live:
            one_recorder()
            use_calls(args.calls)
        return args.fn(args)
    except Stop as e:
        print(f"record.py: stopped: {e}", file=sys.stderr)
        return STOPPED
    except Fatal as e:
        raise SystemExit(f"record.py: {e}") from None
    except RecorderFault as e:
        print(f"record.py: a fault of the recorder's own: {e}", file=sys.stderr)
        return RECORDER_FAULT


if __name__ == "__main__":
    sys.exit(main())
